/** Observe ready blasts and estimate future scenery damage for one decision.
 * Read only declared capabilities, observed geometry and nominal costs.
 */
class APX_ExplosiveCoverKnowledge extends Object
    dependson(X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase);

/** One queried destination within EnemyOpportunity. Zero means no supported move. */
struct ApproachRoute
{
    var TTile Destination;
    var int MoveAP;
};

// Owned by one synchronous controller decision; empty results also spend the scan.
// Only the controller initializes tactical offers. Recorder-only calls cannot enable them.
var APX_EnvironmentTarget Environment;
var private XComGameStateHistory SnapshotHistory;
var private XComGameState SnapshotFrame;
var private int SnapshotIndex, SnapshotPlayerID;
var private array<TTile> SnapshotBounds;

// One aligned record per dormant radial event. Each bounds pair has one
// object ID, source tile and nominal damage. Events of a prop stay adjacent.
var private array<TTile> FutureBounds, FutureOrigins;
var private array<int> FutureIDs, CheckedIDs, ThreatenedIDs, UnresolvedIDs;
var private array<float> FutureDamage;
var private array<StateObjectReference> Contacts;
var private int RemainingPaths, RemainingAbilities;
var private bool bContactsRead;

/** Return the current local XCOM owner for this observer, or zero if this
 * unit or its tactical world cannot supply current player-visible evidence.
 */
static function int ReadyExplosionPlayerID(XComGameState_Unit Observer, XComGameStateHistory History)
{
    local int PlayerID;

    if (History == none || `XWORLD == none || `TACTICALRULES == none
        || Observer == none || Observer.bRemoved || Observer.bRemovedFromPlay
        || Observer.ObjectID <= 0 || Observer.GetTeam() != eTeam_XCom
        || History.GetGameStateForObjectID(Observer.ObjectID) != Observer)
        return 0;
    PlayerID = Observer.GetAssociatedPlayerID();
    if (PlayerID <= 0 || PlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID())
        return 0;
    return PlayerID;
}

/** Copy the local player's positive blast boxes into one planner's working set.
 * A standalone caller gets a fresh bounded read. Within a decision the first
 * valid observer pays for the scan, even if no ready object was found. A changed
 * history or owner cannot inherit that evidence or reset its inspection budget.
 */
static function ReadDecisionExplosionBounds(XComGameState_Unit Observer,
    out array<TTile> Bounds, optional APX_ExplosiveCoverKnowledge Snapshot)
{
    local XComGameStateHistory History;
    local int PlayerID;

    if (Snapshot == none)
    {
        CollectReadyExplosionBounds(Observer, Bounds);
        return;
    }
    Bounds.Length = 0;
    History = `XCOMHISTORY;
    PlayerID = ReadyExplosionPlayerID(Observer, History);
    if (PlayerID <= 0)
        return;
    if (Snapshot.SnapshotHistory == none)
    {
        Snapshot.SnapshotHistory = History;
        Snapshot.SnapshotIndex = History.GetCurrentHistoryIndex();
        Snapshot.SnapshotFrame = History.GetGameStateFromHistory(Snapshot.SnapshotIndex);
        Snapshot.SnapshotPlayerID = PlayerID;
        Snapshot.RemainingPaths = 12;
        Snapshot.RemainingAbilities = 512;
        CollectReadyExplosionBounds(Observer, Snapshot.SnapshotBounds, Snapshot);
    }
    if (Snapshot.SnapshotHistory == `XCOMHISTORY && Snapshot.SnapshotPlayerID == PlayerID
        && Snapshot.SnapshotIndex == History.GetCurrentHistoryIndex())
        Bounds = Snapshot.SnapshotBounds;
}

/** Read the decision's ready blast boxes for a last exit. An empty set
 * from a stale or foreign snapshot cannot clear a landing.
 */
static function bool ReadExitBounds(XComGameState_Unit Observer,
    APX_ExplosiveCoverKnowledge Snapshot, out array<TTile> Bounds)
{
    Bounds.Length = 0;
    if (Snapshot == none)
        return false;
    ReadDecisionExplosionBounds(Observer, Bounds, Snapshot);
    return Snapshot.SnapshotHistory != none && Snapshot.SnapshotHistory == `XCOMHISTORY
        && Snapshot.SnapshotIndex == Snapshot.SnapshotHistory.GetCurrentHistoryIndex()
        && Snapshot.SnapshotPlayerID > 0
        && Snapshot.SnapshotPlayerID == ReadyExplosionPlayerID(Observer, Snapshot.SnapshotHistory);
}

/** Native radial bounds include both endpoints on each axis. */
static function bool BlastExtentsContain(int X, int Y, int Z,
    int MinX, int MinY, int MinZ, int MaxX, int MaxY, int MaxZ)
{
    return X >= MinX && X <= MaxX && Y >= MinY && Y <= MaxY
        && Z >= MinZ && Z <= MaxZ;
}

/** Ignore wreckage, including actors midway through destruction. */
static function bool FutureBlastStillPossible(int Health, bool bDestroyed,
    bool bDead, bool bDestructionStarted)
{
    return Health > 0 && !bDestroyed && !bDead && !bDestructionStarted;
}

/** Return the destructible ID referenced by both ends of a current stock fuse.
 * Zero means the effect supplies no evidence of a pending detonation.
 */
static function int ActiveDestructionFuseTarget(XComGameState_Effect EffectState)
{
    local int TargetID;

    if (EffectState == none || EffectState.bRemoved || EffectState.iTurnsRemaining <= 0
        || EffectState.ApplyEffectParameters.EffectRef.LookupType != TELT_PersistantEffect
        || EffectState.ApplyEffectParameters.EffectRef.SourceTemplateName != 'X2Effect_DelayedDestruction')
        return 0;
    TargetID = EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID;
    if (TargetID <= 0 || EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID != TargetID
        || X2Effect_DelayedDestruction(EffectState.GetX2Effect()) == none)
        return 0;
    return TargetID;
}

/** Collect unique object IDs from at most 256 current effect states.
 * The history iterator is not asked for removed or historical instances.
 */
static function CollectDestructionFuseIDs(XComGameStateHistory History, out array<int> FuseIDs)
{
    local XComGameState_Effect EffectState;
    local int Checked, TargetID;

    FuseIDs.Length = 0;
    if (History == none)
        return;
    foreach History.IterateByClassType(class'XComGameState_Effect', EffectState)
    {
        if (Checked >= 256)
            break;
        ++Checked;
        TargetID = ActiveDestructionFuseTarget(EffectState);
        if (TargetID > 0 && FuseIDs.Find(TargetID) == INDEX_NONE)
            FuseIDs.AddItem(TargetID);
    }
}

/** Resolve positive detonation evidence for a currently observable destructible.
 * Check the native visibility of its object or tile, since some scenery is not
 * a unit target. A dormant observable prop can contribute forecast data only
 * when the caller provides a decision snapshot and a separate event budget.
 */
static function XComDestructibleActor ReadReadyExplosiveActor(
    XComGameState_Destructible ObjectState, int PlayerID, bool bHasFuse,
    optional APX_ExplosiveCoverKnowledge Snapshot, optional out int RemainingFutureEvents)
{
    local XComDestructibleActor Destructible;
    local TTile ObjectTile;

    if (ObjectState == none || ObjectState.bRemoved || ObjectState.Health <= 0
        || ObjectState.ObjectID <= 0 || PlayerID <= 0)
        return none;
    Destructible = XComDestructibleActor(ObjectState.GetVisualizer());
    if (Destructible == none || Destructible.bDeleteMe || Destructible.ObjectID != ObjectState.ObjectID
        || !FutureBlastStillPossible(Destructible.Health,
            Destructible.IsInState('_Destroyed'), Destructible.IsInState('Dead'),
            Destructible.IsInState('_DestructionStarted')))
        return none;
    ObjectTile = ObjectState.TileLocation;
    if (!class'X2TacticalVisibilityHelpers'.static.CanSquadSeeTarget(PlayerID, ObjectState.ObjectID)
        && (`XWORLD == none || `XWORLD.IsTileOutOfRange(ObjectTile)
            || !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(PlayerID, ObjectTile)))
        return none;
    // Pristine actors with alternate annihilation events use a different action list.
    if ((!Destructible.bDamaged && Destructible.AnnihilatedEvents.Length > 0)
        || Destructible.DestroyedEvents.Length > 64)
        return none;
    if (bHasFuse || (Destructible.Toughness != none && Destructible.IsReadyToExplode()))
        return Destructible;
    if (Snapshot != none && RemainingFutureEvents > 0 && Destructible.Toughness != none
        && (!Destructible.Toughness.bInvincible || Destructible.Toughness.bSuccumbsToDamage)
        && !`XWORLD.IsTileOutOfRange(ObjectTile) && Destructible.HasRadialDamage())
        AppendReadyExplosionBounds(Destructible, Snapshot.FutureBounds, RemainingFutureEvents,
            Snapshot, ObjectTile);
    return none;
}

/** Append native inclusive XYZ boxes, as min/max tile pairs, for enabled
 * destruction actions that damage units. Charge the budget per inspected event.
 * Only the separate dormant list uses the optional metadata destination.
 */
static function AppendReadyExplosionBounds(XComDestructibleActor Destructible,
    out array<TTile> Bounds, out int RemainingEvents,
    optional APX_ExplosiveCoverKnowledge Future, optional TTile Origin)
{
    local XComDestructibleActor_Action_RadialDamage RadialEvent;
    local TTile MinTile, MaxTile;
    local int Index;

    if (Destructible == none)
        return;
    for (Index = 0; Index < Destructible.DestroyedEvents.Length && RemainingEvents > 0; ++Index)
    {
        --RemainingEvents;
        RadialEvent = XComDestructibleActor_Action_RadialDamage(Destructible.DestroyedEvents[Index].Action);
        if (RadialEvent == none || !RadialEvent.bEnabled || RadialEvent.UnitDamage <= 0.0)
            continue;
        RadialEvent.GetBlastExtents(MinTile, MaxTile);
        if (MinTile.X > MaxTile.X || MinTile.Y > MaxTile.Y || MinTile.Z > MaxTile.Z)
            continue;
        Bounds.AddItem(MinTile);
        Bounds.AddItem(MaxTile);
        if (Future != none)
        {
            Future.FutureIDs.AddItem(Destructible.ObjectID);
            Future.FutureDamage.AddItem(RadialEvent.UnitDamage);
            Future.FutureOrigins.AddItem(Origin);
        }
    }
}

/** Snapshot observed ready explosions for the current local XCOM planner.
 * Read at most 256 current destructible states and 64 events per list.
 * The output contains positive evidence only and expires with this decision.
 */
static function CollectReadyExplosionBounds(XComGameState_Unit Observer, out array<TTile> Bounds,
    optional APX_ExplosiveCoverKnowledge Snapshot)
{
    local XComGameStateHistory History;
    local XComGameState_Destructible ObjectState;
    local XComDestructibleActor Destructible;
    local array<int> FuseIDs, SeenIDs;
    local int HistoryIndex, PlayerID, Checked, RemainingEvents, RemainingFutureEvents;

    Bounds.Length = 0;
    History = `XCOMHISTORY;
    PlayerID = ReadyExplosionPlayerID(Observer, History);
    if (PlayerID <= 0)
        return;

    HistoryIndex = History.GetCurrentHistoryIndex();
    CollectDestructionFuseIDs(History, FuseIDs);
    RemainingEvents = 64;
    if (Snapshot != none)
        RemainingFutureEvents = 64;
    foreach History.IterateByClassType(class'XComGameState_Destructible', ObjectState)
    {
        if (Checked >= 256 || (RemainingEvents == 0 && RemainingFutureEvents == 0))
            break;
        ++Checked;
        if (ObjectState == none || SeenIDs.Find(ObjectState.ObjectID) != INDEX_NONE)
            continue;
        SeenIDs.AddItem(ObjectState.ObjectID);
        Destructible = ReadReadyExplosiveActor(ObjectState, PlayerID,
            FuseIDs.Find(ObjectState.ObjectID) != INDEX_NONE, Snapshot, RemainingFutureEvents);
        if (Destructible != none)
            AppendReadyExplosionBounds(Destructible, Bounds, RemainingEvents);
    }
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
        Bounds.Length = 0;
}

/** Test the exact proposed landing tile against the observed native boxes. */
static function bool IsInReadyExplosionBounds(TTile Tile, const out array<TTile> Bounds)
{
    local TTile MinTile, MaxTile;
    local int Index;

    for (Index = 0; Index + 1 < Bounds.Length; Index += 2)
    {
        MinTile = Bounds[Index];
        MaxTile = Bounds[Index + 1];
        if (BlastExtentsContain(Tile.X, Tile.Y, Tile.Z,
            MinTile.X, MinTile.Y, MinTile.Z, MaxTile.X, MaxTile.Y, MaxTile.Z))
            return true;
    }
    return false;
}

/** Charge a single endpoint lookup without allowing negative budgets. */
static function int RemainingInspectionBudget(int RemainingChecks)
{
    return Max(0, RemainingChecks - 1);
}

/** Charge one endpoint inspection. CoverIssue explains a conservative
 * fallback without a second query. A measured risk leaves it empty.
 */
static function float InspectRiskAtTile(XComGameState_Unit UnitState, TTile Tile,
    const out array<StateObjectReference> VisibleEnemies, out int RemainingCoverChecks,
    optional APX_ExplosiveCoverKnowledge Snapshot, optional out string CoverIssue)
{
    CoverIssue = "";
    if (UnitState == none || `XWORLD == none || `XCOMHISTORY == none)
        return 0.0;
    if (VisibleEnemies.Length == 0 && !class'APX_FullIntel'.default.EnableFullIntel)
        return 0.0;
    if (RemainingCoverChecks <= 0)
    {
        CoverIssue = "cover_budget";
        return 42.0;
    }
    RemainingCoverChecks = RemainingInspectionBudget(RemainingCoverChecks);
    return RiskAtTile(UnitState, Tile, VisibleEnemies, Snapshot, false, CoverIssue);
}

/** Cap the soft cost of one object, using nominal damage and own health. */
static function float ExplosiveCoverPenalty(float NativeUnitDamage,
    bool bPossibleCoverDetonation, float HealthFraction)
{
    if (!bPossibleCoverDetonation || NativeUnitDamage <= 0.0)
        return 0.0;
    return FMin(42.0, 12.0 + FMin(18.0, NativeUnitDamage * 2.0)
        + (1.0 - FClamp(HealthFraction, 0.0, 1.0)) * 12.0);
}

/** Count declared damage only if this effect can affect the world on hit
 * or miss. The result is unknown and unit application flags are independent.
 * Ammo bonuses and directional hits on the attacker are outside this model.
 */
static function bool DamagesScenery(const out array<X2Effect> Effects, X2WeaponTemplate Weapon)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage Hit;
    local X2Effect_ApplyDirectionalWorldDamage Directional;
    local int Amount;

    if (Effects.Length > 16)
        return false;
    foreach Effects(Effect)
    {
        if (Effect == none || (!Effect.bApplyToWorldOnHit && !Effect.bApplyToWorldOnMiss))
            continue;
        Hit = X2Effect_ApplyWeaponDamage(Effect);
        if (Hit != none)
        {
            Amount = Hit.EnvironmentalDamageAmount;
            if (!Hit.bIgnoreBaseDamage && Weapon != none)
                Amount += Weapon.iEnvironmentDamage;
            if (Amount > 0)
                return true;
        }
        Directional = X2Effect_ApplyDirectionalWorldDamage(Effect);
        if (Directional != none && !Directional.bHitSourceTile)
        {
            Amount = Directional.EnvironmentalDamageAmount;
            if (Directional.bUseWeaponEnvironmentalDamage && Weapon != none)
                Amount = Weapon.iEnvironmentDamage;
            if (Amount > 0)
                return true;
        }
    }
    return false;
}

/** Return a nominal reach in world units for an offensive cone or direct
 * attack. A zero result means there is no supported way to affect this prop.
 */
static function float SceneryReach(XComGameState_Unit Enemy, X2AbilityTemplate Template,
    X2WeaponTemplate Weapon)
{
    local X2AbilityMultiTarget_Cone Cone;
    local X2AbilityTarget_Cursor Cursor;
    local X2AbilityToHitCalc_StandardAim Aim;
    local float Sight;

    if (Template == none || Template.Hostility != eHostility_Offensive
        || !class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template))
        return 0.0;
    Cone = X2AbilityMultiTarget_Cone(Template.AbilityMultiTargetStyle);
    Cursor = X2AbilityTarget_Cursor(Template.AbilityTargetStyle);
    if (Cone != none && Cursor != none && !Cone.bUseWeaponRangeForLength
        && !Cursor.bRestrictToWeaponRange && Cursor.FixedAbilityRange > 0
        && DamagesScenery(Template.AbilityMultiTargetEffects, Weapon))
        return FMin(Cone.ConeLength, float(Cursor.FixedAbilityRange));
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Aim == none || Aim.bReactionFire || Aim.bIndirectFire || Aim.bMeleeAttack
        || Aim.bMultiTargetOnly || Template.AbilityMultiTargetStyle != none
        || X2AbilityTarget_Single(Template.AbilityTargetStyle) == none
        || Weapon == none || Weapon.iRange == 0 || Weapon.iRange < -1
        || !DamagesScenery(Template.AbilityTargetEffects, Weapon))
        return 0.0;
    Sight = Enemy.GetVisibilityRadius() * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER;
    if (Weapon.iRange > 0)
        Sight = FMin(Sight, Weapon.iRange * class'XComWorldData'.const.WORLD_StepSize);
    return Sight;
}

/** Test one line to the object's source tile. A clear line is only an
 * opportunity for collateral damage, never a native target or hit result.
 */
static function bool InSceneryReach(TTile FromTile, TTile Origin, float Reach)
{
    local GameRulesCache_VisibilityInfo Visibility;
    local float DistanceSq;

    DistanceSq = (Square(float(Origin.X - FromTile.X)) + Square(float(Origin.Y - FromTile.Y)))
        * class'XComWorldData'.const.WORLD_StepSizeSquared
        + Square(float(Origin.Z - FromTile.Z) * class'XComWorldData'.const.WORLD_FloorHeight);
    return Reach > 0.0 && DistanceSq > 0.0 && DistanceSq <= Square(Reach)
        && `XWORLD.CanSeeTileToTile(FromTile, Origin, Visibility);
}

/** Sample a same-level approach just inside the action's range. Round
 * toward the prop, then check the actual distance and line separately.
 */
static function TTile ApproachTile(TTile Start, TTile Origin, float Reach)
{
    local float Distance, Fraction;
    local TTile Destination;

    Destination = Origin;
    Distance = Sqrt(Square(float(Start.X - Origin.X)) + Square(float(Start.Y - Origin.Y)));
    if (Distance > 1.0)
    {
        Fraction = FMin(Distance - 1.0, Reach / class'XComWorldData'.const.WORLD_StepSize) / Distance;
        Destination.X += int(float(Start.X - Origin.X) * Fraction);
        Destination.Y += int(float(Start.Y - Origin.Y) * Fraction);
    }
    return Destination;
}

/** One enemy, object and standard turn share the same move and AP pool.
 * Remember failed queries too. Return -1 on interruption, never store it.
 */
private static function int ApproachMovePoints(XComGameState_Unit Observer, XComGameState_Unit Enemy,
    XComGameState_Ability Move, TTile Destination, int Points, APX_ExplosiveCoverKnowledge Snapshot,
    out array<ApproachRoute> Routes)
{
    local ApproachRoute Previous, Sample;
    local array<TTile> Path;
    local float PathCost;
    local int MovePoints, Status;

    if (Snapshot.SnapshotHistory != `XCOMHISTORY
        || Snapshot.SnapshotIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
        return -1;
    foreach Routes(Previous)
    {
        if (Previous.Destination == Destination)
            return Previous.MoveAP;
    }
    if (Snapshot.RemainingPaths <= 0)
        return -1;
    --Snapshot.RemainingPaths;
    Status = class'APX_FlankRoute'.static.Read(Observer, Enemy, Snapshot.SnapshotIndex,
        Enemy.TileLocation, Destination, Path, PathCost, Snapshot.Contacts);
    if (Snapshot.SnapshotHistory != `XCOMHISTORY
        || Snapshot.SnapshotIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
        return -1;
    Sample.Destination = Destination;
    Sample.MoveAP = 0;
    if (Status == class'APX_FlankForecast'.const.Supported)
    {
        Status = class'APX_FlankForecast'.static.ReadMovementCost(Enemy, Move, PathCost, Points, MovePoints);
        if (Status == class'APX_FlankForecast'.const.Supported && MovePoints > 0)
            Sample.MoveAP = MovePoints;
    }
    Routes.AddItem(Sample);
    return Sample.MoveAP;
}

/** Recheck reach and follow-up cost for each action. Reach is in world units,
 * MaxTravel in tiles. Return 1 if affordable, 0 to continue, -1 to stop.
 */
private static function int ReadApproachFrom(XComGameState_Unit Observer, XComGameState_Unit Enemy,
    XComGameState_Ability Move, TTile Origin, TTile Destination, float Reach, float MaxTravel,
    int Points, int Required, APX_ExplosiveCoverKnowledge Snapshot, out array<ApproachRoute> Routes)
{
    local int MovePoints;

    if (Destination == Origin || Destination == Enemy.TileLocation
        || FMax(Abs(Destination.X - Enemy.TileLocation.X), Abs(Destination.Y - Enemy.TileLocation.Y)) > MaxTravel
        || !class'APX_FullIntel'.static.CanPlanAtTile(Observer, Destination)
        || !InSceneryReach(Destination, Origin, Reach))
        return 0;
    MovePoints = ApproachMovePoints(Observer, Enemy, Move, Destination, Points, Snapshot, Routes);
    if (MovePoints < 0)
        return -1;
    if (MovePoints > 0 && MovePoints < Points && Required <= Points - MovePoints)
        return 1;
    return 0;
}

/** Try the original approach first, then its eight same-level neighbors.
 * Stop at the first opportunity (1) or interruption (-1). Zero means
 * none of these samples supports the action on a fresh standard turn.
 */
private static function int ApproachOpportunity(XComGameState_Unit Observer, XComGameState_Unit Enemy,
    XComGameState_Ability Move, TTile Origin, float Reach, int Points, int Required,
    APX_ExplosiveCoverKnowledge Snapshot, out array<ApproachRoute> Routes)
{
    local TTile Anchor, Candidate;
    local float MaxTravel;
    local int Index, Status;

    if (Move == none || Points <= 1 || Required >= Points || Enemy.TileLocation.Z != Origin.Z)
        return 0;
    // Plain edges cost at least one per tile along the longest axis.
    MaxTravel = Enemy.GetCurrentStat(eStat_Mobility) * (Points - Max(1, Required));
    Anchor = ApproachTile(Enemy.TileLocation, Origin, Reach);
    Status = ReadApproachFrom(Observer, Enemy, Move, Origin, Anchor, Reach, MaxTravel,
        Points, Required, Snapshot, Routes);
    if (Status != 0)
        return Status;
    for (Index = 0; Index < 9; ++Index)
    {
        if (Index == 4)
            continue;
        Candidate = Anchor;
        Candidate.X += (Index % 3) - 1;
        Candidate.Y += (Index / 3) - 1;
        Status = ReadApproachFrom(Observer, Enemy, Move, Origin, Candidate, Reach, MaxTravel,
            Points, Required, Snapshot, Routes);
        if (Status != 0)
            return Status;
    }
    return 0;
}

/** Inspect each owned declaration once per contact and object. Try all
 * standing actions before spending native paths on independent follow-ups.
 */
static function int EnemyOpportunity(XComGameState_Unit Observer, XComGameState_Unit Enemy,
    TTile Origin, APX_ExplosiveCoverKnowledge Snapshot)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Ability, Move;
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;
    local array<float> Ranges;
    local array<int> Costs;
    local array<ApproachRoute> Routes;
    local int Points, Required, Status, Index;
    local float Reach;

    Points = class'X2CharacterTemplateManager'.default.StandardActionsPerTurn;
    if (Points <= 0 || Points > 8 || Enemy.Abilities.Length > 64)
        return -1;
    foreach Enemy.Abilities(Ref)
    {
        if (Snapshot.RemainingAbilities <= 0)
            return -1;
        --Snapshot.RemainingAbilities;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, Snapshot.SnapshotIndex));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID)
            continue;
        Template = Ability.GetMyTemplate();
        if (class'APX_FlankForecast'.static.SupportsPlainMove(Template)
            && class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template))
        {
            Move = Ability;
            continue;
        }
        if (Template == none || Template.Hostility != eHostility_Offensive)
            continue;
        Weapon = class'APX_FlankForecast'.static.SourceTemplate(Enemy, Ability, Snapshot.SnapshotIndex);
        Reach = SceneryReach(Enemy, Template, Weapon);
        if (!(Reach > 0.0 && Reach < 100000.0))
            continue;
        Status = class'APX_FlankForecast'.static.ReadCost(Template, Weapon, 0, Required);
        if (Status != class'APX_FlankForecast'.const.Supported || Required > Points)
            continue;
        if (InSceneryReach(Enemy.TileLocation, Origin, Reach))
            return 1;
        Ranges.AddItem(Reach);
        Costs.AddItem(Required);
    }
    for (Index = 0; Index < Ranges.Length; ++Index)
    {
        Status = ApproachOpportunity(Observer, Enemy, Move, Origin, Ranges[Index], Points, Costs[Index],
            Snapshot, Routes);
        if (Status != 0)
            return Status;
    }
    return 0;
}

/** Use the local player's authorized contact list once per decision.
 * Keep budget exhaustion distinct from a supported trigger.
 */
static function int ObjectOpportunity(XComGameState_Unit Observer, int ObjectID, TTile Origin,
    APX_ExplosiveCoverKnowledge Snapshot)
{
    local XComGameState_Unit Enemy;
    local StateObjectReference Ref;
    local int Checked, Result, Status;

    if (Snapshot.ThreatenedIDs.Find(ObjectID) != INDEX_NONE)
        return 1;
    if (Snapshot.UnresolvedIDs.Find(ObjectID) != INDEX_NONE)
        return -1;
    if (Snapshot.CheckedIDs.Find(ObjectID) != INDEX_NONE)
        return 0;
    if (!Snapshot.bContactsRead)
    {
        class'APX_FullIntel'.static.GetKnownEnemies(Observer, Snapshot.Contacts);
        Snapshot.bContactsRead = true;
    }
    foreach Snapshot.Contacts(Ref)
    {
        if (Checked >= 32)
        {
            Result = -1;
            break;
        }
        ++Checked;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID,
            eReturnType_Reference, Snapshot.SnapshotIndex));
        if (Enemy == none || Enemy.bRemoved || Enemy.bRemovedFromPlay || !Enemy.IsAlive()
            || Enemy.IsIncapacitated() || !Observer.IsEnemyUnit(Enemy))
            continue;
        Status = EnemyOpportunity(Observer, Enemy, Origin, Snapshot);
        if (Status == 1)
        {
            Snapshot.ThreatenedIDs.AddItem(ObjectID);
            return 1;
        }
        if (Status < 0)
            Result = -1;
    }
    if (Result < 0)
        Snapshot.UnresolvedIDs.AddItem(ObjectID);
    else
        Snapshot.CheckedIDs.AddItem(ObjectID);
    return Result;
}

/** Return one possible dormant trigger covering an already charged endpoint.
 * The caller reads ready bounds first. Require the exact frame even after a
 * reload at the same index. -2 invalid snapshot, -1 unresolved, 0 no witness.
 * The authorized contact may be unrelated to the particular cone under study.
 */
static function int PossibleBlastSource(XComGameState_Unit Observer, TTile Tile,
    APX_ExplosiveCoverKnowledge Snapshot)
{
    local TTile Low, High;
    local int Index, LastID, Result, Status;

    if (Snapshot == none || Snapshot.SnapshotHistory == none || Snapshot.SnapshotHistory != `XCOMHISTORY
        || Snapshot.SnapshotIndex != Snapshot.SnapshotHistory.GetCurrentHistoryIndex()
        || Snapshot.SnapshotFrame == none || Snapshot.SnapshotPlayerID <= 0
        || Snapshot.SnapshotPlayerID != ReadyExplosionPlayerID(Observer, Snapshot.SnapshotHistory)
        || Snapshot.SnapshotHistory.GetGameStateFromHistory(Snapshot.SnapshotIndex) != Snapshot.SnapshotFrame)
        return -2;
    for (Index = 0; Index < Snapshot.FutureIDs.Length; ++Index)
    {
        if (Snapshot.FutureIDs[Index] == LastID)
            continue;
        Low = Snapshot.FutureBounds[Index * 2];
        High = Snapshot.FutureBounds[Index * 2 + 1];
        if (!BlastExtentsContain(Tile.X, Tile.Y, Tile.Z, Low.X, Low.Y, Low.Z, High.X, High.Y, High.Z))
            continue;
        LastID = Snapshot.FutureIDs[Index];
        Status = ObjectOpportunity(Observer, LastID, Snapshot.FutureOrigins[Index], Snapshot);
        if (Status == 1)
            return LastID;
        if (Status < 0)
            Result = -1;
    }
    return Result;
}

/** Combine overlapping events of one prop, then take the worst single
 * prop. Flag an unresolved forecast, including cached work limits, only
 * when it supplies the conservative endpoint penalty.
 */
static function float FutureRisk(XComGameState_Unit Observer, TTile Tile,
    APX_ExplosiveCoverKnowledge Snapshot, bool bStanding, optional out string CoverIssue)
{
    local TTile Low, High;
    local int Index, ObjectID, Status;
    local float HealthFraction, Damage, Worst;

    CoverIssue = "";
    HealthFraction = Observer.GetCurrentStat(eStat_HP) / FMax(1.0, Observer.GetMaxStat(eStat_HP));
    for (Index = 0; Index < Snapshot.FutureIDs.Length; ++Index)
    {
        Low = Snapshot.FutureBounds[Index * 2];
        High = Snapshot.FutureBounds[Index * 2 + 1];
        ObjectID = Snapshot.FutureIDs[Index];
        if (BlastExtentsContain(Tile.X, Tile.Y, Tile.Z, Low.X, Low.Y, Low.Z, High.X, High.Y, High.Z))
            Damage += Snapshot.FutureDamage[Index];
        if (Index + 1 < Snapshot.FutureIDs.Length && Snapshot.FutureIDs[Index + 1] == ObjectID)
            continue;
        if (Damage > 0.0)
        {
            Status = ObjectOpportunity(Observer, ObjectID, Snapshot.FutureOrigins[Index], Snapshot);
            if (Status < 0 && !bStanding)
            {
                CoverIssue = "explosive_cover_limit";
                return 42.0;
            }
            Worst = FMax(Worst, ExplosiveCoverPenalty(Damage, Status == 1, HealthFraction));
        }
        Damage = 0.0;
    }
    return Worst;
}

/** Reuse the same decision geometry for the path and its origin.
 * Distinguish stale or unavailable data from an unresolved forecast and
 * from a positive opportunity, even when their movement costs coincide.
 */
static function float RiskAtTile(XComGameState_Unit UnitState, TTile Tile,
    const out array<StateObjectReference> VisibleEnemies, optional APX_ExplosiveCoverKnowledge Snapshot,
    optional bool bStanding, optional out string CoverIssue)
{
    local array<TTile> Bounds;
    local float Risk;

    CoverIssue = "";
    if (Snapshot == none)
        Snapshot = new class'APX_ExplosiveCoverKnowledge';
    if (Snapshot.SnapshotHistory == none)
        ReadDecisionExplosionBounds(UnitState, Bounds, Snapshot);
    if (Snapshot.SnapshotHistory != none && Snapshot.SnapshotHistory == `XCOMHISTORY
        && Snapshot.SnapshotIndex == `XCOMHISTORY.GetCurrentHistoryIndex()
        && Snapshot.SnapshotPlayerID == ReadyExplosionPlayerID(UnitState, `XCOMHISTORY))
    {
        // The movement planner already vetoes ready *landings*. Its route
        // readers may cross the same box before the pending detonation.
        if (bStanding && IsInReadyExplosionBounds(Tile, Snapshot.SnapshotBounds))
            return 42.0;
        if (VisibleEnemies.Length == 0 && !class'APX_FullIntel'.default.EnableFullIntel)
            return 0.0;
        Risk = FutureRisk(UnitState, Tile, Snapshot, bStanding, CoverIssue);
        if (Snapshot.SnapshotHistory == `XCOMHISTORY
            && Snapshot.SnapshotIndex == `XCOMHISTORY.GetCurrentHistoryIndex())
            return Risk;
    }
    if (bStanding)
        return 0.0;
    CoverIssue = "explosive_cover_unavailable";
    return 42.0;
}

/** Score remaining at the origin only when evidence supports the danger. */
static function float StandingRisk(XComGameState_Unit Observer,
    const out array<StateObjectReference> VisibleEnemies, APX_ExplosiveCoverKnowledge Snapshot)
{
    return RiskAtTile(Observer, Observer.TileLocation, VisibleEnemies, Snapshot, true);
}
