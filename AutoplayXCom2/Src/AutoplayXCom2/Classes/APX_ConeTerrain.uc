/** Read-only evidence for one successful cone scan and one endpoint inspection.
 * All amounts refer to a possible world event. No HP, collapse, safe tile or
 * probability follows from a positive or empty observation.
 */
class APX_ConeTerrain extends Object
    dependson(XComWorldData, X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase);

const FragileOnly = 1;
const CheckCollision = 2;
const EachLocation = 4;

/** One conditional event per source, regardless of repeated effect lists.
 * Cover is directional, -1 unknown, 0 absent, 1 low, 2 high.
 */
struct WorldOffer
{
    var int SourceID, OnHit, OnMiss, Cover, Flags;
    var float Radius;
};

var private APX_ConeReplies Scan;
var private XComGameState_Unit Observer;
var private TTile Destination;
var private array<WorldOffer> Offers;
var private bool bReady, bFragileFloor;
// FloorKind is -1 unknown, 0 no destructible flag, 1 destructible.
// FloorID requires corroboration. LowerZ is -1 without an observed lower floor.
var privatewrite int FloorKind, FloorID, LowerZ;
var privatewrite int Missing, MaxOnHit, MaxOnMiss, PossibleBlastID;
var privatewrite bool bReadyBlast, bExposedFloor, bExposedCover;

/** Validate a live support against its actual state. A generic actor, a
 * pending transition or an invulnerability exception leaves identity open.
 */
private function int ReadSupport()
{
    local XComDestructibleActor Support;
    local XComGameState_Destructible SupportState;

    Support = XComDestructibleActor(`XWORLD.GetFloorTileActor(Destination));
    if (Support == none || Support.bDeleteMe || Support.ObjectID <= 0
        || Support.Toughness == none || Support.Toughness.bInvincible || Support.IsInState('_DamageStarted')
        || !class'APX_ExplosiveCoverKnowledge'.static.FutureBlastStillPossible(Support.Health,
            Support.IsInState('_Destroyed'), Support.IsInState('Dead'), Support.IsInState('_DestructionStarted')))
        return 0;
    SupportState = XComGameState_Destructible(`XCOMHISTORY.GetGameStateForObjectID(Support.ObjectID));
    if (SupportState == none || SupportState.bRemoved || SupportState.ObjectID != Support.ObjectID
        || SupportState.Health != Support.Health || SupportState.GetVisualizer() != Support)
        return 0;
    bFragileFloor = Support.Toughness.bFragile;
    return Support.ObjectID;
}

/** Inspect at most eight consecutive levels in the same column. A hidden
 * level ends the search. Even the nearest floor need not be a legal landing.
 */
private function int ReadLowerZ()
{
    local TTile Probe;
    local int Depth;

    Probe = Destination;
    for (Depth = 0; Depth < 8; ++Depth)
    {
        if (Probe.Z <= 0)
            break;
        Probe.Z -= 1;
        if (!class'APX_FullIntel'.static.CanPlanAtTile(Observer, Probe))
            break;
        if (`XWORLD.IsFloorTile(Probe))
            return Probe.Z;
    }
    return -1;
}

/** Keep the native floor flag separate from support identity and elevation. */
private function ReadFloor()
{
    FloorKind = -1;
    LowerZ = -1;
    if (!`XWORLD.IsFloorTile(Destination))
        return;
    FloorKind = 0;
    if (`XWORLD.TileHasFloorThatIsDestructible(Destination))
    {
        FloorKind = 1;
        FloorID = ReadSupport();
    }
    LowerZ = ReadLowerZ();
}

/** The current direction applies only to a stationary strike. A possible
 * approach does not identify a future origin or a particular cover object.
 */
private function int DirectionalCover(XComGameState_Unit Enemy, int Position)
{
    local vector FromPoint, ToPoint;
    local float Angle;
    local ECoverType CoverType;

    if (Position != 1 || FloorKind < 0)
        return -1;
    FromPoint = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
    ToPoint = `XWORLD.GetPositionFromTileCoordinates(Destination);
    CoverType = `XWORLD.GetCoverTypeForTarget(FromPoint, ToPoint, Angle);
    if (CoverType == CT_Standing)
        return 2;
    if (CoverType == CT_MidLevel)
        return 1;
    if (CoverType == CT_None)
        return 0;
    return -1;
}

/** Nominal effect plus the declared source template, excluding private
 * ammunition. Reject unsupported values before adding the two components.
 */
private static function int WorldAmount(X2Effect_ApplyWeaponDamage Impact, X2WeaponTemplate Weapon)
{
    local int Amount;

    Amount = Impact.EnvironmentalDamageAmount;
    if (Amount < 0 || Amount > 65535)
        return -1;
    if (Weapon != none && !Impact.bIgnoreBaseDamage)
    {
        if (Weapon.iEnvironmentDamage < 0 || Weapon.iEnvironmentDamage > 65535)
            return -1;
        Amount += Weapon.iEnvironmentDamage;
    }
    return Amount;
}

/** Read the main hit and ordinary eHit_Miss branches independently. The
 * required future location and collision lists remain conditional. The
 * validated #514 effect is shared by the primary and multi-target arrays.
 */
private static function bool ReadWorld(XComGameState_Ability Ability, X2WeaponTemplate Weapon,
    out WorldOffer Offer)
{
    local X2AbilityTemplate Template;
    local X2Effect_ApplyWeaponDamage Impact;
    local int Amount;

    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityTargetEffects.Length != 1)
        return false;
    Impact = X2Effect_ApplyWeaponDamage(Template.AbilityTargetEffects[0]);
    if (Impact == none)
        return false;
    Amount = WorldAmount(Impact, Weapon);
    Offer.Radius = Ability.GetAbilityRadius();
    if (Amount < 0 || !(Offer.Radius >= 0.0 && Offer.Radius <= 16.0 * class'XComWorldData'.const.WORLD_StepSize))
        return false;
    if (Impact.bApplyToWorldOnHit && Offer.Radius > 0.0)
        Offer.OnHit = Amount;
    if (Impact.bApplyToWorldOnMiss)
        Offer.OnMiss = Amount;
    if (Template.bFragileDamageOnly)
        Offer.Flags += FragileOnly;
    if (Template.bCheckCollision)
        Offer.Flags += CheckCollision;
    if (Impact.bApplyWorldEffectsForEachTargetLocation)
        Offer.Flags += EachLocation;
    return true;
}

/**
 * Check an additional installed, unarmed attacker against the XY envelope.
 * Return 1 for a possible direct strike, 2 with world damage and zero for
 * no witness. A different level never proves a path or a certain escape.
 */
static function int LandingWitness(XComGameState_Unit Enemy, TTile Tile)
{
    local XComGameState_Ability Strike;
    local WorldOffer Offer;
    local float Reach;
    local int Low, High, Pierce;

    Reach = class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy, Strike);
    if (Reach <= 0.0 || Square(float(Tile.X - Enemy.TileLocation.X))
        + Square(float(Tile.Y - Enemy.TileLocation.Y)) > Square(Reach)
        || !class'APX_ConeReplies'.static.InstalledStrike(`XCOMHISTORY, Enemy, Strike)
        || Strike.SourceWeapon.ObjectID != 0 || Strike.GetSourceWeapon() != none
        || !class'APX_MeleeReplies'.static.ConeDamage(Strike.GetMyTemplate(), none, Low, High, Pierce))
        return 0;
    if (ReadWorld(Strike, none, Offer) && (Offer.OnHit > 0 || Offer.OnMiss > 0))
        return 2;
    return 1;
}

/** Retain per-ID evidence and the strongest single event per outcome.
 * Exposure requires a candidate surface. The actual damage footprint is unknown.
 */
private function Observe(int Index)
{
    local XComGameState_Unit Enemy;
    local XComGameState_Ability Ability;
    local X2WeaponTemplate Weapon;
    local int Position;
    local WorldOffer Offer;

    Ability = Scan.StrikeAt(Index, Enemy, Weapon, Position);
    if (Ability == none || !ReadWorld(Ability, Weapon, Offer))
    {
        ++Missing;
        return;
    }
    Offer.SourceID = Enemy.ObjectID;
    Offer.Cover = DirectionalCover(Enemy, Position);
    Offers.AddItem(Offer);
    MaxOnHit = Max(MaxOnHit, Offer.OnHit);
    MaxOnMiss = Max(MaxOnMiss, Offer.OnMiss);
    if (Offer.OnHit > 0 || Offer.OnMiss > 0)
    {
        if (FloorID > 0 && ((Offer.Flags & FragileOnly) == 0 || bFragileFloor))
            bExposedFloor = true;
        if (Offer.Cover > 0)
            bExposedCover = true;
    }
}

/** Charge one shared inspection, including any incomplete result. A false
 * return invalidates every output. Ready boxes and possible dormant triggers
 * belong to the shared scenery reader, independently of any specific cone.
 * PossibleBlastID is positive for one witness, -1 unresolved, 0 no witness.
 */
function bool Evaluate(XComGameState_Unit Soldier, TTile Tile, APX_ConeReplies Replies,
    APX_ExplosiveCoverKnowledge Snapshot, out int RemainingCoverChecks)
{
    local array<TTile> Bounds;
    local int Index;

    bReady = false;
    if (Scan != none || Replies == none || Snapshot == none || RemainingCoverChecks <= 0
        || `XWORLD == none || !Replies.Matches(Soldier, Tile)
        || !class'APX_FullIntel'.static.CanPlanAtTile(Soldier, Tile))
        return false;
    Scan = Replies;
    Destination = Tile;
    Observer = Soldier;
    RemainingCoverChecks = class'APX_ExplosiveCoverKnowledge'.static.RemainingInspectionBudget(RemainingCoverChecks);
    if (!class'APX_ExplosiveCoverKnowledge'.static.ReadExitBounds(Observer, Snapshot, Bounds))
        return false;
    PossibleBlastID = class'APX_ExplosiveCoverKnowledge'.static.PossibleBlastSource(Observer, Tile, Snapshot);
    if (PossibleBlastID == -2 || !Scan.Matches(Observer, Destination))
        return false;
    bReadyBlast = class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Tile, Bounds);
    ReadFloor();
    Missing = Scan.Missing;
    for (Index = 0; Index < Scan.Standing + Scan.Approaching; ++Index)
    {
        Observe(Index);
    }
    bReady = Scan.Matches(Observer, Destination);
    return bReady;
}

/** Return one nominal amount or -1 if unknown. Radius is in world units.
 * Flags describe the area options, never evaluated future input tiles.
 */
function int ExposureFor(int SourceID, bool bMiss, out int CoverLevel, out float Radius, out int Flags)
{
    local int Index;

    CoverLevel = -1;
    Radius = -1.0;
    Flags = 0;
    if (!bReady || !Scan.Matches(Observer, Destination))
        return -1;
    Index = Offers.Find('SourceID', SourceID);
    if (Index == INDEX_NONE)
        return -1;
    CoverLevel = Offers[Index].Cover;
    Radius = Offers[Index].Radius;
    Flags = Offers[Index].Flags;
    if (bMiss)
        return Offers[Index].OnMiss;
    return Offers[Index].OnHit;
}
