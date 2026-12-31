// Bounded concealed ambush and first-contact preparation with stock previews.
// This planner never transfers units to an AI player or runs an enemy tree.
class APX_SquadPlanner extends Object config(AutoplayXCom2)
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures,
        X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase);

var config int MaxCandidateTiles;
var config int MaxPreparationActionsPerTurn;

/** A single soldier's strongest legal arm before spending a visibility query.
 * These records live only on the squad planner created for this decision. */
struct ContactArm
{
    var XComGameState_Unit Soldier;
    var AvailableAction Action;
    var int Slot, PointCost, WeaponID;
    var float Value;
};

var APX_Controller ContactDriver;
var int ContactHistory, ContactOwner, ContactEnemy, ContactBudget, ContactScout;
var private int ContactUsed;
var private int ContactReady, ContactSkipped, ContactUnknown, ContactDropped;
var string ContactGate;
var private array<int> ContactPartners;
var private array<ContactArm> ContactArms;
var private array<string> ContactNotes;
var private ContactArm FirstReady;

/** Sample at most twelve exclusions or lane results without reserving more log slots. */
private function NoteContact(int UnitID, string Reason, optional int AbilityID, optional int WeaponID)
{
    if (ContactNotes.Length >= 12)
    {
        ++ContactDropped;
        return;
    }
    ContactNotes.AddItem(UnitID $ "," $ AbilityID $ "," $ WeaponID $ "," $ Reason);
}

/** Return the first known veto before reading a soldier's current action cache. */
private function string PartnerBlock(XComGameState_Unit Soldier)
{
    if (Soldier.bRemoved || `XCOMHISTORY.GetGameStateForObjectID(Soldier.ObjectID) != Soldier)
        return "stale_unit";
    if (!Soldier.IsAbleToAct() || Soldier.IsConcealed())
        return "unavailable";
    if (Soldier.NumActionPoints() <= 0)
        return "ap";
    if (Soldier.NumAllReserveActionPoints() > 0)
        return "reserved";
    if (ContactDriver.HasAmbushStationaryHazard(Soldier))
        return "hazard";
    return "";
}

/** Validate a stock reaction for this contact before ranking it. An arm is
 * self-targeted. Enemy is only the predicted recipient of a future reaction. */
private function string ContactArmBlock(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    const out AvailableAction Candidate, XComGameState_Ability Ability, int Slot, int PointCost,
    out float Value)
{
    local XComGameState_Ability Shot;
    local X2WeaponTemplate Weapon;

    if (PointCost < 1 || PointCost > Soldier.NumActionPoints() || PointCost >= 100)
        return "cost";
    if (!ContactDriver.CanUseAction(Soldier, Candidate, Slot))
        return "repeat";
    Shot = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Ability);
    if (Shot == none || Shot.bRemoved || Ability.SourceWeapon.ObjectID <= 0
        || Shot.SourceWeapon.ObjectID != Ability.SourceWeapon.ObjectID
        || Shot.GetSourceWeapon() == none || Shot.GetMyTemplate() == none)
        return "weapon";
    Weapon = X2WeaponTemplate(Shot.GetSourceWeapon().GetMyTemplate());
    if (Weapon == none || Weapon.BaseDamage.Damage <= 0)
        return "weapon";
    if (Shot.GetMyTemplate().AbilityCosts.Length > 16)
        return "cost_limit";
    if (!HasAmbushShotAmmo(Soldier, Shot))
        return "ammo";
    if (!AmbushMoveTargetAllowed(Shot, Soldier, Enemy))
        return "target";
    Value = float(Weapon.BaseDamage.Damage) / float(PointCost);
    return AmbushRangeBlock(Shot, Soldier, Enemy, Soldier.TileLocation);
}

/** Insert one prequalified arm per distinct partner. IDs resolve equal value
 * independently of roster order. No native cache is read during sorting. */
function CollectContactPartner(XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local ContactArm Entry, Existing;
    local string Block;
    local int Rank;

    if (ContactPartners.Find(Soldier.ObjectID) != INDEX_NONE)
        return;
    ContactPartners.AddItem(Soldier.ObjectID);
    Block = PartnerBlock(Soldier);
    if (Block != "")
    {
        NoteContact(Soldier.ObjectID, Block);
        return;
    }
    if (!FindOverwatch(Soldier, Entry.Action, Entry.Slot, Entry.PointCost, Enemy, self, Entry.Value, Entry.WeaponID))
        return;
    Entry.Soldier = Soldier;
    foreach ContactArms(Existing)
    {
        if (Entry.Value > Existing.Value || (Entry.Value == Existing.Value
            && Soldier.ObjectID < Existing.Soldier.ObjectID))
            break;
        ++Rank;
    }
    ContactArms.InsertItem(Rank, Entry);
}

/** Discard a roster prefix whose winner could depend on iteration order. */
function IncompleteContactRoster()
{
    ContactSkipped = ContactArms.Length;
    ContactGate = "roster_limit";
}

/** Spend at most one query for an eligible partner. Only a clear lane
 * counts, and the first one in rank order is the strongest confirmed arm. */
private function string CheckContactLane(const out ContactArm Entry, XComGameState_Unit Enemy, out int RemainingLOS)
{
    local int Status;

    if (ContactUsed >= ContactBudget)
    {
        ++ContactSkipped;
        return "budget";
    }
    Status = ReadAmbushVisibility(Entry.Soldier, Enemy, Entry.Soldier.TileLocation, RemainingLOS);
    if (Status != -2)
        ++ContactUsed;
    if (Status < 0)
    {
        ++ContactUnknown;
        return "unknown";
    }
    if (Status == 0)
        return "blocked";
    if (ContactReady == 0)
        FirstReady = Entry;
    ++ContactReady;
    return "ready";
}

/** Choose one arm only for two confirmed partners in this decision.
 * The route and the nominal weapon value have different units. */
function bool CompareContactArms(XComGameState_Unit Enemy, out int RemainingLOS)
{
    local ContactArm Entry;
    local string Reason;

    foreach ContactArms(Entry)
    {
        Reason = CheckContactLane(Entry, Enemy, RemainingLOS);
        NoteContact(Entry.Soldier.ObjectID, Reason, Entry.Action.AbilityObjectRef.ObjectID, Entry.WeaponID);
    }
    if (!ContactDriver.CurrentFireDecision(ContactHistory, ContactOwner))
        ContactGate = "changed";
    else if (ContactPartners.Length == 0)
        ContactGate = "no_partners";
    else if (ContactArms.Length == 0)
        ContactGate = "no_offer";
    else if (ContactReady >= 2)
        ContactGate = "two_lanes";
    else if (ContactSkipped > 0)
        ContactGate = "budget";
    else if (ContactUnknown > 0)
        ContactGate = "unknown";
    else
        ContactGate = "below_two";
    return ContactGate == "two_lanes";
}

/** Copy one self order only after selection. Never retain a follow-up command. */
function GetContactOrder(out XComGameState_Unit Soldier, out AvailableAction Action, out int Slot, out float Value)
{
    Soldier = FirstReady.Soldier;
    Action = FirstReady.Action;
    Slot = FirstReady.Slot;
    Value = FirstReady.Value;
}

/** Preserve the route score and best confirmed arm in their own units.
 * Prepared records the comparison only, never submission or reaction fire. */
function string DescribeContact(int ScoutID, TTile Destination, float RouteScore, bool bPrepared)
{
    local string Detail, Sample;
    local int BestID;

    if (FirstReady.Soldier != none)
        BestID = FirstReady.Soldier.ObjectID;
    Detail = "scout=" $ ScoutID @ "route_score=" $ RouteScore @ "support_lanes=" $ ContactReady
        @ "arm_ap=" $ FirstReady.PointCost @ "nominal_damage_per_ap=" $ FirstReady.Value
        @ "prepared=" $ string(bPrepared) @ "history=" $ ContactHistory @ "owner=" $ ContactOwner
        @ "contact=" $ ContactEnemy @ "gate=" $ ContactGate @ "partners=" $ ContactPartners.Length
        @ "eligible=" $ ContactArms.Length @ "budget=" $ ContactBudget @ "used=" $ ContactUsed
        @ "skipped=" $ ContactSkipped @ "unknown=" $ ContactUnknown @ "dropped=" $ ContactDropped
        @ "best=" $ BestID @ "arm=" $ FirstReady.Action.AbilityObjectRef.ObjectID @ "weapon=" $ FirstReady.WeaponID
        @ "destination=" $ Destination.X $ "," $ Destination.Y $ "," $ Destination.Z;
    foreach ContactNotes(Sample)
    {
        Detail = Detail @ "probe=" $ Sample;
    }
    return Detail;
}

/** Keep the existing per-turn ceiling on concealed preparation. */
static function bool CanPrepare(bool bSquadConcealed, bool bOffensive,
    int PreparationCount, int PreparationLimit)
{
    return bSquadConcealed && bOffensive && PreparationCount < PreparationLimit;
}

/** Retain the patrol planner's legacy AP prefilter. */
static function bool CanStageMove(int StandardAP, int ReactionCost, bool bUsefulShot)
{
    return StandardAP >= 2 && StandardAP > ReactionCost && !bUsefulShot;
}

static function bool DetectedOnTile(bool bClearLOS, float DistanceSquared,
    float SightRadius, float DetectionRadius, bool bIgnoresDetectionDistance)
{
    if (!bClearLOS || DistanceSquared > SightRadius * SightRadius)
        return false;
    return bIgnoresDetectionDistance || DistanceSquared <= DetectionRadius * DetectionRadius;
}

static function bool IsLocalSoldier(XComGameState_Unit UnitState, int PlayerID)
{
    return UnitState != none && UnitState.GetAssociatedPlayerID() == PlayerID
        && UnitState.GetTeam() == eTeam_XCom && UnitState.IsAlive()
        && !UnitState.IsIncapacitated() && !UnitState.IsCivilian()
        && UnitState.GetMyTemplate() != none && !UnitState.GetMyTemplate().bIsCosmetic && !UnitState.bRemovedFromPlay;
}

static function bool SquadIsConcealed(int PlayerID)
{
    local XComGameState_Unit Soldier;
    local int Count;

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (!IsLocalSoldier(Soldier, PlayerID))
            continue;
        ++Count;
        if (!Soldier.IsSquadConcealed())
            return false;
    }
    return Count > 1;
}

// A concealed first shot is not a coordinated ambush when the other soldiers
// cannot cover the same pod. Keep this as a soft score penalty, never a new
// gameplay action or a hard ban on legal attacks.
static function float OpeningSupportPenalty(int ReadySupport, bool bConcealed,
    bool bUrgent, bool bOpenerExposed)
{
    if (!bConcealed || bUrgent)
        return 0.0;
    if (bOpenerExposed)
        return float(Max(0, 2 - ReadySupport)) * 18.0 + 10.0;
    return float(Max(0, 2 - ReadySupport)) * 18.0;
}

static function bool OpeningReactionReserveReady(int OrdinaryPoints, int PistolPoints,
    bool bOrdinaryShotAffordable, bool bPistolShotAffordable)
{
    return (OrdinaryPoints > 0 && bOrdinaryShotAffordable)
        || (PistolPoints > 0 && bPistolShotAffordable);
}

// Only our own installed reaction abilities and their current native costs.
// CanActivateAbility would reject a concealed overwatcher until the opener
// reveals the squad. Cost readiness is a potential, not a future target check.
static function bool HasAffordableOpeningReaction(XComGameState_Unit Soldier,
    name AbilityName, optional XComGameState_Unit Enemy)
{
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability;

    AbilityRef = Soldier.FindAbility(AbilityName);
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(AbilityRef.ObjectID));
    return Ability != none && !Ability.bRemoved && Ability.ObjectID == AbilityRef.ObjectID
        && Ability.OwnerStateObject.ObjectID == Soldier.ObjectID
        && Ability.GetMyTemplate() != none
        && Ability.GetMyTemplate().CanAfford(Ability, Soldier) == 'AA_Success'
        && (Enemy == none || (HasAmbushShotAmmo(Soldier, Ability)
            && IsAmbushReactionTarget(Ability, Soldier, Enemy)));
}

/** Match the actual retained reserve type to a funded reaction and, when supplied, the chosen threat. */
static function bool HasReadyOpeningOverwatch(XComGameState_Unit Soldier,
    optional XComGameState_Unit Enemy)
{
    local int OrdinaryPoints, PistolPoints;

    if (Soldier == none)
        return false;
    OrdinaryPoints = Soldier.NumReserveActionPoints(
        class'X2CharacterTemplateManager'.default.OverwatchReserveActionPoint);
    PistolPoints = Soldier.NumReserveActionPoints(
        class'X2CharacterTemplateManager'.default.PistolOverwatchReserveActionPoint);
    if (OrdinaryPoints <= 0 && PistolPoints <= 0)
        return false;
    // Suppression, KillZone and ReserveInterrupt have distinct conditions;
    // their reserve points do not establish an ordinary reaction lane.
    return OpeningReactionReserveReady(OrdinaryPoints, PistolPoints,
        HasAffordableOpeningReaction(Soldier, 'OverwatchShot', Enemy)
            || HasAffordableOpeningReaction(Soldier, 'LongWatchShot', Enemy),
        HasAffordableOpeningReaction(Soldier, 'PistolOverwatchShot', Enemy));
}

/** Count a current shot on this hostile or an already funded reaction.
 * The option to arm still requires another action and earns no credit yet.
 * Inspect at most six distinct partners, stopping after two witnesses.
 * A volley before regeneration needs an immediate shot, never a reserve.
 */
static function int CountRangedOpeningSupport(XComGameState_Unit Opener,
    XComGameState_Unit Enemy, optional bool bCurrentOnly)
{
    local XComGameState_Unit Friend;
    local GameRulesCache_VisibilityInfo Visibility;
    local int Scanned, Count;
    local array<int> Seen;
    local float SightDistance;
    local bool bReadyOverwatch;

    if (Opener == none || Enemy == none || `XWORLD == none || `TACTICALRULES == none)
        return 0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Friend)
    {
        ++Scanned;
        if (Scanned > 96 || Seen.Length >= 6)
            break;
        if (Friend == none || Friend.ObjectID == Opener.ObjectID
            || !IsLocalSoldier(Friend, Opener.GetAssociatedPlayerID())
            || !Friend.IsAbleToAct() || Seen.Find(Friend.ObjectID) != INDEX_NONE)
            continue;
        Seen.AddItem(Friend.ObjectID);
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Friend, Friend.TileLocation))
            continue;
        if (bCurrentOnly && Friend.IsConcealed())
            continue;
        bReadyOverwatch = !bCurrentOnly && ReadAmbushReactionConcealment(Friend) == 'revealed'
            && HasReadyOpeningOverwatch(Friend, Enemy);
        if (Friend.NumActionPoints() <= 0 && !bReadyOverwatch)
            continue;
        SightDistance = `METERSTOUNITS(Friend.GetVisibilityRadius());
        Visibility.DefaultTargetDist = -1.0;
        if (SightDistance <= 0.0 || !`XWORLD.CanSeeTileToTile(Friend.TileLocation,
            Enemy.TileLocation, Visibility)
            || Visibility.DefaultTargetDist < 0.0 || Visibility.DefaultTargetDist > Square(SightDistance))
            continue;
        if (bReadyOverwatch || HasCurrentOpeningShot(Friend, Enemy))
            ++Count;
        if (Count >= 2)
            break;
    }
    return Count;
}

// Only ordinary legal ranged openers. Do not apply this to the Berserker
// melee objective, healing, mission interactions, or already revealed squads.
static function float UnsupportedOpeningPenaltyForAction(
    XComGameState_Unit Opener, AvailableAction Candidate, int TargetIndex)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;
    local vector EnemyPosition, OpenerPosition;
    local float Angle;
    local ECoverType Cover;
    local name AbilityName;

    if (Opener == none || !Opener.IsConcealed()
        || !SquadIsConcealed(Opener.GetAssociatedPlayerID())
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || TargetIndex < 0 || TargetIndex >= Candidate.AvailableTargets.Length
        || Candidate.AvailableCode != 'AA_Success')
        return 0.0;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Candidate.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != Opener.ObjectID)
        return 0.0;
    AbilityName = Ability.GetMyTemplateName();
    if (AbilityName != 'StandardShot' && AbilityName != 'PistolStandardShot'
        && AbilityName != 'SniperStandardFire')
        return 0.0;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        Candidate.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID));
    if (Enemy == none || !Opener.IsEnemyUnit(Enemy))
        return 0.0;
    EnemyPosition = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
    OpenerPosition = `XWORLD.GetPositionFromTileCoordinates(Opener.TileLocation);
    Cover = `XWORLD.GetCoverTypeForTarget(EnemyPosition, OpenerPosition, Angle);
    return OpeningSupportPenalty(CountRangedOpeningSupport(Opener, Enemy),
        true, false, Cover == CT_None);
}

/** Keep explicit native denials distinct from an absent or malformed arm. */
private static function string ContactOfferVeto(name Code)
{
    if (Code == 'AA_CannotAfford_ActionPoints')
        return "cost";
    if (Code == 'AA_CannotAfford_AmmoCost')
        return "ammo";
    if (Code == 'AA_CannotAfford_Charges')
        return "charges";
    return "offer";
}

/** Read the native cache once. Patrol and concealed preparations minimize
 * AP. A revealed opening keeps the best nominal damage/AP for a later LOS
 * comparison, with the smaller ability ID resolving exact ties. */
static function bool FindOverwatch(XComGameState_Unit Soldier,
    out AvailableAction Action, out int TargetIndex, out int PointCost,
    optional XComGameState_Unit Enemy, optional APX_SquadPlanner Opening,
    optional out float ReactionValue, optional out int WeaponID)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Ability, Reaction;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints APCost;
    local int SelfIndex, CostPoints;
    local float Value;
    local string Block;
    local bool bSawArm, bDenied;

    ReactionValue = 0.0;
    PointCost = 100;
    TargetIndex = INDEX_NONE;
    if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || (Opening != none && (Enemy == none || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID
            || Cache.LastUpdateHistoryIndex != Opening.ContactHistory)))
    {
        if (Opening != none)
            Opening.NoteContact(Soldier.ObjectID, "cache");
        return false;
    }
    if (Opening != none && Cache.AvailableActions.Length > 80)
    {
        Opening.NoteContact(Soldier.ObjectID, "offer_limit");
        return false;
    }
    foreach Cache.AvailableActions(Candidate)
    {
        // Only the contact diagnostic needs an identity for a denied native offer.
        bDenied = Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim;
        if (Opening == none && bDenied)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.GetMyTemplate() == none
            || class'APX_CombatPlanner'.default.OverwatchAbilities.Find(Ability.GetMyTemplateName()) == INDEX_NONE)
            continue;
        bSawArm = true;
        if (bDenied || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
            || (Opening != none && (Ability.bRemoved || Ability.ObjectID != Candidate.AbilityObjectRef.ObjectID)))
        {
            if (Opening != none)
                Opening.NoteContact(Soldier.ObjectID, ContactOfferVeto(Candidate.AvailableCode),
                    Candidate.AbilityObjectRef.ObjectID, Ability.SourceWeapon.ObjectID);
            continue;
        }
        SelfIndex = class'APX_CombatPlanner'.static.FindSelfTarget(Candidate, Soldier.ObjectID);
        if (Candidate.AvailableTargets.Length > 0 && SelfIndex == INDEX_NONE)
        {
            if (Opening != none)
                Opening.NoteContact(Soldier.ObjectID, "self_target", Ability.ObjectID, Ability.SourceWeapon.ObjectID);
            continue;
        }
        if (Enemy != none && Opening == none)
        {
            Reaction = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Ability);
            if (!HasAmbushShotAmmo(Soldier, Reaction) || !IsAmbushReactionTarget(Reaction, Soldier, Enemy))
                continue;
        }
        CostPoints = 1;
        foreach Ability.GetMyTemplate().AbilityCosts(Cost)
        {
            APCost = X2AbilityCost_ActionPoints(Cost);
            if (APCost != none)
                CostPoints = Max(CostPoints, APCost.GetPointCost(Ability, Soldier));
        }
        if (Opening != none)
        {
            Block = Opening.ContactArmBlock(Soldier, Enemy, Candidate, Ability, SelfIndex, CostPoints, Value);
            if (Block != "")
            {
                Opening.NoteContact(Soldier.ObjectID, Block, Ability.ObjectID, Ability.SourceWeapon.ObjectID);
                continue;
            }
            if (Value < ReactionValue || (Value == ReactionValue && Ability.ObjectID >= Action.AbilityObjectRef.ObjectID))
                continue;
            ReactionValue = Value;
            WeaponID = Ability.SourceWeapon.ObjectID;
        }
        else if (CostPoints >= PointCost)
            continue;
        Action = Candidate;
        TargetIndex = SelfIndex;
        PointCost = CostPoints;
    }
    if (Opening != none && !bSawArm)
        Opening.NoteContact(Soldier.ObjectID, "no_offer");
    return PointCost < 100;
}

static function bool IsDestructiveTraversal(name TraversalName)
{
    return TraversalName == 'eTraversal_BreakWindow' || TraversalName == 'eTraversal_KickDoor'
        || TraversalName == 'eTraversal_BreakWall' || TraversalName == 'eTraversal_Phasing';
}

static function bool PreparationPathIsSafe(XComGameState_Unit Soldier,
    const out array<TTile> Path, optional out int RemainingConcealmentChecks)
{
    local array<PathPoint> Points;
    local PathPoint Point;
    local TTile Tile;
    local int Index;
    local float StartSupport;
    local string ConcealmentReason;

    if (Soldier == none || Path.Length < 2)
        return false;
    StartSupport = class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Soldier.TileLocation);
    class'X2PathSolver'.static.GetPathPointsFromPath(Soldier, Path, Points);
    if (Points.Length < 2)
        return false;
    // A setup action is optional. Avoid creating a new sight line even
    // when Challenge exempts destruction from breaking concealment directly.
    if (Soldier.IsConcealed())
    {
        foreach Points(Point)
        {
            if (Point.Phasing || IsDestructiveTraversal(name(string(Point.Traversal))))
                return false;
        }
    }
    for (Index = 1; Index < Path.Length; ++Index)
    {
        Tile = Path[Index];
        if (!class'APX_MissionPlanner'.static.IsKnownCombatTile(Tile)
            || (!class'APX_FullIntel'.default.EnableFullIntel
                && !class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
                    Soldier.GetAssociatedPlayerID(), Tile))
            || class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Tile)
            || Tile.Z > Soldier.TileLocation.Z + 1
            || !class'APX_MissionPlanner'.static.IsSupportedAdvanceStep(StartSupport,
                class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Tile)))
            return false;
    }
    // A preparation route must be assessed rather than assumed safe. The
    // common estimator alone handles detectors/traversal and SDK exceptions;
    // it uses the same controller-owned work budget as ordinary movement.
    if (Soldier.IsConcealed()
        && class'APX_ConcealmentPlanner'.static.InspectPathRisk(
            Soldier, Path, ConcealmentReason, RemainingConcealmentChecks))
        return false;
    return true;
}

// Preparing a shot while concealed must still leave a reasonable position
// after the opener reveals the squad. This is a bounded planner allowance,
// not a claim about native hit probability or unseen enemy intentions.
static function bool PreparationRiskAllowed(float CurrentRisk, float CandidateRisk)
{
    return CandidateRisk <= FMax(0.0, CurrentRisk) + FMax(6.0, CurrentRisk * 0.25);
}

/** Test the exact native target of an armed or currently available reaction. */
private static function bool IsAmbushReactionTarget(XComGameState_Ability Shot,
    XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    return Shot != none && Shot.GetMyTemplate() != none
        && Shot.GetMyTemplate().AbilityTargetStyle != none
        && Shot.GetMyTemplate().AbilityTargetStyle.Class == class'X2AbilityTarget_Single'
        && class'APX_CombatPlanner'.static.IsCurrentReactionTarget(
            Shot.GetMyTemplate(), Shot, Soldier, Enemy);
}

/** Read ammo costs without requiring reserve AP that an arm has yet to
 * create. A verified stock reserve cost plus one ammo cost is mandatory
 * when the caller relies on that pair to avoid an otherwise required stop.
 */
static function bool HasAmbushShotAmmo(XComGameState_Unit Soldier,
    XComGameState_Ability Shot, optional bool bRequireStockPair)
{
    local X2AbilityCost Cost;
    local bool bHasAmmoCost;

    if (Shot == none || Shot.GetMyTemplate() == none || Shot.GetMyTemplate().AbilityCosts.Length > 16
        || Shot.SourceWeapon.ObjectID <= 0
        || Shot.GetSourceWeapon() == none)
        return false;
    bHasAmmoCost = false;
    foreach Shot.GetMyTemplate().AbilityCosts(Cost)
    {
        if (X2AbilityCost_Ammo(Cost) != none)
        {
            if (Cost.CanAfford(Shot, Soldier) != 'AA_Success')
                return false;
            bHasAmmoCost = true;
        }
    }
    return !bRequireStockPair || (bHasAmmoCost && Shot.GetMyTemplate().AbilityCosts.Length == 2);
}

/** Restrict move forecasts to the stock direct-fire templates with understood movement rules. */
private static function bool IsAmbushDirectShot(name AbilityName)
{
    return AbilityName == 'StandardShot' || AbilityName == 'PistolStandardShot'
        || AbilityName == 'SniperStandardFire';
}

/** Match a selected native target without guessing about other contacts or compound orders. */
private static function int SingleAmbushTargetID(AvailableAction Action, int TargetIndex)
{
    if (Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered || Action.bFreeAim
        || TargetIndex < 0 || TargetIndex >= Action.AvailableTargets.Length
        || Action.AvailableTargets[TargetIndex].AdditionalTargets.Length != 0)
        return 0;
    return Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID;
}

/** Check the selected opening and resolve its current squad-visible hostile target. */
private static function XComGameState_Unit ReadAmbushTarget(XComGameState_Unit Opener,
    AvailableAction OpeningAction, int OpeningTargetIndex)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;
    local array<StateObjectReference> SquadEnemies;
    local int TargetID;

    TargetID = SingleAmbushTargetID(OpeningAction, OpeningTargetIndex);
    if (TargetID <= 0)
        return none;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        OpeningAction.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != Opener.ObjectID
        || Ability.GetMyTemplate() == none || Ability.GetMyTemplate().Hostility != eHostility_Offensive
        || X2AbilityTarget_Single(Ability.GetMyTemplate().AbilityTargetStyle) == none)
        return none;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (Enemy == none || Enemy.GetMyTemplate() == none
        || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Opener, Enemy))
        return none;
    class'APX_MissionPlanner'.static.GetImmediateThreats(Opener, SquadEnemies);
    if (!class'APX_CombatPlanner'.static.IsVisibleHostile(Opener, Enemy, SquadEnemies))
        return none;
    return Enemy;
}

/** A native direct shot must already list this exact target. No remote
 * preview, support action or unspent AP alone can establish that fact.
 */
static function bool HasCurrentOpeningShot(XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local XComGameState_Ability Shot;
    local int Index;

    if (Soldier.NumActionPoints() <= 0 || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.AvailableActions.Length > 128
        || Cache.LastUpdateHistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
        return false;
    foreach Cache.AvailableActions(Action)
    {
        if (Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered || Action.bFreeAim
            || Action.AvailableTargets.Length > 64)
            continue;
        Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
        if (Shot == none || Shot.bRemoved || Shot.ObjectID != Action.AbilityObjectRef.ObjectID
            || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID || Shot.GetMyTemplate() == none
            || !IsAmbushDirectShot(Shot.GetMyTemplateName())
            || !HasAmbushShotAmmo(Soldier, Shot)
            || Shot.GetMyTemplate().CanAfford(Shot, Soldier) != 'AA_Success')
            continue;
        for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
        {
            if (SingleAmbushTargetID(Action, Index) == Enemy.ObjectID)
                return true;
        }
    }
    return false;
}

/** Find a native legal shot on the opener's hostile or configured support for the opener. */
private static function string ReadAmbushCurrentRole(XComGameState_Unit Soldier,
    XComGameState_Unit Opener, XComGameState_Unit Enemy, const out GameRulesCache_Unit Cache)
{
    local AvailableAction Candidate;
    local XComGameState_Ability Ability;
    local int Index, RoleTarget;
    local bool bSupport;
    local name AbilityName;

    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.ObjectID != Candidate.AbilityObjectRef.ObjectID
            || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID || Candidate.AvailableTargets.Length > 64
            || Ability.GetMyTemplate() == none
            || X2AbilityTarget_Single(Ability.GetMyTemplate().AbilityTargetStyle) == none)
            continue;
        AbilityName = Ability.GetMyTemplateName();
        if (IsAmbushDirectShot(AbilityName) && (!HasAmbushShotAmmo(Soldier, Ability)
            || Ability.GetMyTemplate().CanAfford(Ability, Soldier) != 'AA_Success'))
            continue;
        bSupport = class'APX_CombatPlanner'.default.SupportAbilities.Find(AbilityName) != INDEX_NONE;
        if (!bSupport && (Ability.GetMyTemplate().Hostility != eHostility_Offensive
            || X2AbilityToHitCalc_StandardAim(Ability.GetMyTemplate().AbilityToHitCalc) == none
            || X2AbilityToHitCalc_StandardAim(Ability.GetMyTemplate().AbilityToHitCalc).bMeleeAttack))
            continue;
        RoleTarget = Enemy.ObjectID;
        if (bSupport)
            RoleTarget = Opener.ObjectID;
        for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)
        {
            if (SingleAmbushTargetID(Candidate, Index) != RoleTarget)
                continue;
            if (bSupport)
                return "support:" $ AbilityName;
            return "shot:" $ AbilityName;
        }
    }
    return "";
}

/** Check supported target conditions independent of the origin tile. Visibility is sampled after movement. */
private static function bool AmbushMoveTargetAllowed(XComGameState_Ability Shot,
    XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local X2Condition Condition;
    local X2Condition_Visibility Visibility;

    if (Shot == none || Shot.GetMyTemplate() == none || Shot.GetMyTemplate().AbilityTargetStyle == none
        || Shot.GetMyTemplate().AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
        return false;
    foreach Shot.GetMyTemplate().AbilityTargetConditions(Condition)
    {
        Visibility = X2Condition_Visibility(Condition);
        if (Visibility != none)
        {
            if (Visibility.bNoEnemyViewers || Visibility.bRequireMatchCoverType
                || Visibility.bRequireNotMatchCoverType || Visibility.bActAsSquadsight
                || Visibility.bVisibleToAnyAlly || Visibility.bExcludeGameplayVisible
                || Visibility.RequireGameplayVisibleTags.Length != 0)
                return false;
        }
        else if (Condition == none
            || (Condition.Class != class'X2Condition_UnitProperty'
                && Condition.Class != class'X2Condition_UnitEffects'
                && Condition.Class != class'X2Condition_EverVigilant')
            || Condition.MeetsCondition(Enemy) != 'AA_Success'
            || Condition.MeetsConditionWithSource(Enemy, Soldier) != 'AA_Success'
            || Condition.AbilityMeetsCondition(Shot, Enemy) != 'AA_Success')
            return false;
    }
    return true;
}

/** Check post-move typed AP for each owned stock shot or its exact linked reaction arming action. */
private static function CollectAmbushMoveShots(XComGameState_Unit Soldier,
    XComGameState_Unit Enemy, const out GameRulesCache_Unit Cache, bool bCanArm,
    out array<XComGameState_Ability> Shots, out string Reason)
{
    local AvailableAction Candidate;
    local XComGameState_Ability Ability, Shot;
    local array<name> Points;
    local name AbilityName;
    local bool bLacksAP, bLacksAmmo;

    Shots.Length = 0;
    Reason = "post_move_ap";
    if (!class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, Points) || Points.Length == 0)
        return;
    Reason = "no_legal_role";
    foreach Cache.AvailableActions(Candidate)
    {
        if ((Candidate.AvailableCode != 'AA_Success' && Candidate.AvailableCode != 'AA_NoTargets')
            || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
            || Ability.GetMyTemplate() == none)
            continue;
        AbilityName = Ability.GetMyTemplateName();
        Shot = Ability;
        if (!IsAmbushDirectShot(AbilityName))
        {
            if (!bCanArm || Candidate.AvailableCode != 'AA_Success'
                || class'APX_CombatPlanner'.default.OverwatchAbilities.Find(AbilityName) == INDEX_NONE
                || (Candidate.AvailableTargets.Length > 0
                    && class'APX_CombatPlanner'.static.FindSelfTarget(Candidate, Soldier.ObjectID) == INDEX_NONE))
                continue;
            Shot = class'APX_CombatPlanner'.static.ResolveStockReactionShot(Soldier, Ability);
        }
        if (Ability.GetMyTemplate().CheckShooterConditions(Ability, Soldier) != 'AA_Success'
            || !AmbushMoveTargetAllowed(Shot, Soldier, Enemy))
            continue;
        if (!class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Ability, Soldier, Points))
        {
            bLacksAP = true;
            continue;
        }
        if (!HasAmbushShotAmmo(Soldier, Shot) || (Shot != Ability && !HasAmbushShotAmmo(Soldier, Ability)))
        {
            bLacksAmmo = true;
            continue;
        }
        Shots.AddItem(Shot);
    }
    if (Shots.Length > 0)
        Reason = "move_candidate";
    else if (bLacksAmmo)
        Reason = "post_move_ammo";
    else if (bLacksAP)
        Reason = "post_move_ap";
}

/** Read geometry once for this source, tile and enemy. Return 1 for a
 * clear lane, 0 for a block, -1 for an inconclusive query, -2 for no query. */
private static function int ReadAmbushVisibility(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    TTile Tile, out int RemainingLOS)
{
    local GameRulesCache_VisibilityInfo Visibility;

    if (RemainingLOS <= 0 || `TACTICALRULES.VisibilityMgr == none)
        return -2;
    --RemainingLOS;
    Visibility.SourceID = Soldier.ObjectID;
    Visibility.TargetID = Enemy.ObjectID;
    if (!`TACTICALRULES.VisibilityMgr.GetVisibilityInfoFromRemoteLocation(
            Soldier.ObjectID, Tile, Enemy.ObjectID, Visibility))
        return -1;
    if (!Visibility.bClearLOS || !Visibility.bVisibleDefaultToDefault || Visibility.bBeyondSightRadius
        || Visibility.bConcealedTrace || Visibility.DefaultTargetDist < 0.0
        || Visibility.DefaultTargetDist > Square(`METERSTOUNITS(Soldier.GetVisibilityRadius())))
        return 0;
    return 1;
}

/** Test a single weapon's range and native target style at the given tile.
 * An empty veto does not establish visibility or a future hit. */
private static function string AmbushRangeBlock(XComGameState_Ability Shot,
    XComGameState_Unit Soldier, XComGameState_Unit Enemy, TTile Tile)
{
    local float MinRange, MaxRange;

    Shot.GetValidWeaponRange(MinRange, MaxRange);
    if (MaxRange <= 0.0)
        MaxRange = `METERSTOUNITS(Soldier.GetVisibilityRadius());
    if (MinRange < 0.0 || MaxRange <= MinRange
        || !class'Helpers'.static.IsUnitInRangeFromLocations(
            Soldier, Enemy, Tile, Enemy.TileLocation, MinRange, MaxRange))
        return "range";
    if (!X2AbilityTarget_Single(Shot.GetMyTemplate().AbilityTargetStyle).
        ValidatePrimaryTargetOptionFromRemoteLocation(Soldier, Tile, Enemy))
        return "target";
    return "";
}

/** Sample actual direct LOS once per tile and test the weapon range of each funded shot. */
private static function XComGameState_Ability ReadAmbushMoveLane(XComGameState_Unit Soldier,
    XComGameState_Unit Enemy, TTile Tile, const out array<XComGameState_Ability> Shots,
    out int RemainingLOS, out int ProbeStatus)
{
    local XComGameState_Ability Shot;

    ProbeStatus = ReadAmbushVisibility(Soldier, Enemy, Tile, RemainingLOS);
    if (ProbeStatus <= 0)
        return none;
    foreach Shots(Shot)
    {
        if (AmbushRangeBlock(Shot, Soldier, Enemy, Tile) == "")
            return Shot;
    }
    return none;
}

/** Search the existing bounded map positions for one safe blue path with a usable opening lane. */
private static function bool ChoosePreparationMove(XComGameState_Unit Soldier, XComGameState_Unit Opener,
    XComGameState_Unit Enemy, const out array<XComGameState_Ability> Shots, out array<TTile> Path,
    out int RemainingConcealmentChecks, out int RemainingLOS, out string Reason,
    optional APX_ContactEnvelope Reveal)
{
    local XGUnit Visualizer;
    local array<TTile> Tiles, CandidatePath, RoutePath;
    local array<StateObjectReference> VisibleEnemies;
    local array<float> MeleeThreatReaches, ThreatWeights;
    local XComGameState_Ability Shot;
    local TTile Tile;
    local int Index, Sample, SampleCount, ProbeStatus;
    local float Cost, Value, BestValue, CurrentSupport, CurrentRisk, CandidateRisk, Mobility;

    Path.Length = 0;
    Reason = "no_safe_lane";
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none
        || Soldier.UnitSize != 1 || Enemy.UnitSize != 1 || RemainingConcealmentChecks <= 0)
    {
        Reason = "route_data_unavailable";
        return false;
    }
    Mobility = Visualizer.GetMobility();
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Mobility);
    if (Soldier != Opener
        && class'APX_MissionPlanner'.static.ChooseRoutePrefix(Soldier, Visualizer, Opener.TileLocation, RoutePath))
        Tiles.InsertItem(0, RoutePath[RoutePath.Length - 1]);
    SampleCount = Min(Tiles.Length, Clamp(default.MaxCandidateTiles, 1, 128));
    BestValue = -10000.0;
    CurrentSupport = class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Soldier.TileLocation);
    class'APX_MissionPlanner'.static.GetVisibleThreats(Soldier, VisibleEnemies);
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, VisibleEnemies, MeleeThreatReaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, VisibleEnemies, ThreatWeights);
    CurrentRisk = class'APX_MissionPlanner'.static.ExposureRisk(
        Soldier, Soldier.TileLocation, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
    for (Sample = 0; Sample < SampleCount; ++Sample)
    {
        Index = Sample * Max(0, Tiles.Length - 1) / Max(1, SampleCount - 1);
        Tile = Tiles[Index];
        Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
        if (Tile == Soldier.TileLocation || Cost <= 0.0 || Cost > Mobility
            || Tile.Z > Soldier.TileLocation.Z + 1
            || !class'APX_MissionPlanner'.static.IsSupportedAdvanceDestination(CurrentSupport,
                class'APX_MissionPlanner'.static.NearestSupportDistance(Soldier, Tile)))
            continue;
        CandidateRisk = class'APX_MissionPlanner'.static.ExposureRisk(
            Soldier, Tile, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
        if (!PreparationRiskAllowed(CurrentRisk, CandidateRisk))
            continue;
        if (Reveal != none && !Reveal.SafeAfterOpening(Soldier.ObjectID, Tile))
        {
            Reason = "other_group_or_unknown";
            continue;
        }
        Shot = ReadAmbushMoveLane(Soldier, Enemy, Tile, Shots, RemainingLOS, ProbeStatus);
        if (ProbeStatus < 0)
        {
            Path.Length = 0;
            Reason = "route_los_unavailable";
            return false;
        }
        if (Shot == none)
            continue;
        Value = class'APX_MissionPlanner'.static.PositionScore(Soldier, Tile, Tile,
            true, VisibleEnemies, MeleeThreatReaches, ThreatWeights) - Cost * 0.25;
        if (Value <= BestValue)
            continue;
        if (RemainingConcealmentChecks <= 0)
        {
            Path.Length = 0;
            Reason = "route_safety_budget";
            return false;
        }
        CandidatePath.Length = 0;
        if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
            || CandidatePath.Length < 2 || CandidatePath[0] != Soldier.TileLocation
            || CandidatePath[CandidatePath.Length - 1] != Tile
            || class'APX_MissionPlanner'.static.ReadDetonationPathAP(
                Visualizer.m_kReachableTilesCache, CandidatePath, Mobility, 1) != 1
            || !PreparationPathIsSafe(Soldier, CandidatePath, RemainingConcealmentChecks))
            continue;
        BestValue = Value;
        Path = CandidatePath;
        Reason = "move:" $ Shot.GetMyTemplateName();
    }
    return Path.Length > 1;
}

/** Read whether another soldier's opening will expose this reaction shooter.
 * Match the squad reveal rule for individual concealment and active effects.
 * A confirmed retaining effect suffices. Unreadable effects otherwise leave the result unknown.
 */
private static function name ReadAmbushReactionConcealment(XComGameState_Unit Soldier)
{
    local StateObjectReference EffectRef;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent EffectTemplate;
    local bool bIncomplete;

    if (!Soldier.IsIndividuallyConcealed())
        return 'revealed';
    if (Soldier.AffectedByEffects.Length > 64)
        return 'unknown';
    foreach Soldier.AffectedByEffects(EffectRef)
    {
        EffectState = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(EffectRef.ObjectID));
        if (EffectState == none)
        {
            bIncomplete = true;
            continue;
        }
        if (EffectState.bRemoved)
            continue;
        EffectTemplate = EffectState.GetX2Effect();
        if (EffectTemplate == none)
            bIncomplete = true;
        else if (EffectTemplate.RetainIndividualConcealment(EffectState, Soldier))
            return 'retained';
    }
    if (bIncomplete)
        return 'unknown';
    return 'revealed';
}

/** Model the branch in which a legal offensive action breaks concealment.
 * The native preview considers the weapon and loaded ammo. Conditional
 * retention (kill, miss) is not resolved by sampling an attack. The acting
 * unit loses concealment first. Individual retention applies to others only.
 */
static function APX_ContactEnvelope ReviewReveal(XComGameState_Unit Opener,
    AvailableAction Action, int TargetIndex, const out array<StateObjectReference> KnownUnits,
    bool bComplete, int HistoryIndex)
{
    local XComGameState_Unit Soldier, Enemy;
    local XComGameState_Ability Ability;
    local APX_ContactEnvelope Reveal;
    local int TargetID, OwnerID;

    if (Opener == none || !Opener.IsConcealed() || !class'APX_FullIntel'.default.EnableFullIntel
        || `XCOMHISTORY == none || `TACTICALRULES == none || `XWORLD == none
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || `XCOMHISTORY.GetGameStateForObjectID(Opener.ObjectID) != Opener)
        return none;
    OwnerID = Opener.GetAssociatedPlayerID();
    if (OwnerID != `TACTICALRULES.GetLocalClientPlayerObjectID() || !IsLocalSoldier(Opener, OwnerID))
        return none;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.bRemoved || Ability.GetMyTemplate() == none
        || Ability.OwnerStateObject.ObjectID != Opener.ObjectID
        || Ability.GetMyTemplate().Hostility != eHostility_Offensive)
        return none;
    if (TargetIndex >= 0 && TargetIndex < Action.AvailableTargets.Length)
        TargetID = Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID;
    if (!Ability.MayBreakConcealmentOnActivation(TargetID))
        return none;
    if (TargetID > 0)
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    Reveal = new class'APX_ContactEnvelope';
    Reveal.BeginFields(Opener, KnownUnits, bComplete, HistoryIndex, true);
    Reveal.SetOpeningTarget(Enemy);
    Reveal.ObserveReveal(Opener, 'revealed');
    if (Opener.IsSquadConcealed())
    {
        foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
        {
            if (Soldier.ObjectID != Opener.ObjectID && Soldier.GetAssociatedPlayerID() == OwnerID
                && Soldier.GetTeam() == eTeam_XCom && Soldier.IsAlive() && !Soldier.bRemovedFromPlay
                && !Soldier.IsCivilian() && Soldier.GetMyTemplate() != none && !Soldier.GetMyTemplate().bIsCosmetic
                && Soldier.IsConcealed())
                Reveal.ObserveReveal(Soldier, ReadAmbushReactionConcealment(Soldier));
        }
    }
    return Reveal;
}

/** Find a single safe blue correction before committing a reserve or firing.
 * A participant must retain an affordable direct shot on the same enemy.
 * For the opener require the very same ability. Replan on the next frame.
 */
private static function XComGameState_Unit RepairOpening(APX_ContactEnvelope Reveal,
    XComGameState_Unit Opener, int OpeningAbilityID, XComGameState_Unit Enemy, int HistoryIndex,
    out array<TTile> Path, out int RemainingConcealmentChecks, out int RemainingLOS, out string Reason)
{
    local XComGameState_Unit Soldier;
    local GameRulesCache_Unit Cache;
    local array<XComGameState_Ability> Shots;
    local int Index;

    Path.Length = 0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (!Reveal.NeedsRevealMove(Soldier.ObjectID) || !IsLocalSoldier(Soldier, Opener.GetAssociatedPlayerID())
            || !Soldier.IsAbleToAct() || Soldier.NumActionPoints() < 2 || Soldier.NumAllReserveActionPoints() > 0
            || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier)
            || class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Soldier.TileLocation)
            || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
            || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex
            || Cache.AvailableActions.Length > 128)
            continue;
        CollectAmbushMoveShots(Soldier, Enemy, Cache, false, Shots, Reason);
        if (Soldier == Opener)
        {
            for (Index = Shots.Length - 1; Index >= 0; --Index)
            {
                if (Shots[Index].ObjectID != OpeningAbilityID)
                    Shots.Remove(Index, 1);
            }
        }
        if (Shots.Length == 0 || !ChoosePreparationMove(Soldier, Opener, Enemy, Shots, Path,
            RemainingConcealmentChecks, RemainingLOS, Reason, Reveal))
            continue;
        if (`XCOMHISTORY.GetCurrentHistoryIndex() == HistoryIndex && Reveal.NeedsRevealMove(Soldier.ObjectID))
            return Soldier;
        Path.Length = 0;
        return none;
    }
    return none;
}

/** Describe exclusions separately from missing native previews. */
private static function string AmbushExclusion(XComGameState_Unit Soldier)
{
    if (!Soldier.IsAlive() || Soldier.bRemovedFromPlay)
        return "unavailable:removed_or_dead";
    if (Soldier.GetMyTemplate() == none)
        return "unknown:unit_template";
    if (Soldier.IsCivilian() || Soldier.GetMyTemplate().bIsCosmetic)
        return "unavailable:noncombatant";
    if (!Soldier.IsAbleToAct() || Soldier.IsIncapacitated())
        return "unavailable:disabled";
    return "";
}

/** Assess the whole opening once and propose at most one action for another soldier.
 * Retained individual concealment rules out a stock reaction, while native shots and support can still count.
 */
static function bool ChoosePreparation(int PlayerID, XComGameState_Unit Opener,
    out XComGameState_Unit PreparedUnit, out AvailableAction PreparedAction,
    out int PreparedTargetIndex, out array<TTile> PreparedPath, out float PreparedScore,
    bool bSquadOverwatchSafe, out int RemainingConcealmentChecks,
    AvailableAction OpeningAction, int OpeningTargetIndex, string OpenReason,
    int ReactionLimit, out int RemainingLOS, out string Evidence, optional APX_ContactEnvelope Reveal)
{
    local XComGameState_Unit Soldier, Enemy, ArmUnit, MoveUnit;
    local array<XComGameState_Unit> OtherMovers;
    local GameRulesCache_Unit Cache;
    local AvailableAction ArmAction, CandidateAction, EmptyAction;
    local array<XComGameState_Ability> MoveShots;
    local int HistoryIndex, SelfIndex, PointCost, ArmIndex, Available, Ready, Unknown, Armed, Armable, Index;
    local string Details, Role, MoveReason;
    local name ReactionReveal;
    local bool bCanReact, bCanArm;

    PreparedUnit = none;
    PreparedAction = EmptyAction;
    PreparedTargetIndex = INDEX_NONE;
    PreparedPath.Length = 0;
    PreparedScore = -10000.0;
    Evidence = "available=0 ready=0 outcome=opening_data_unavailable";
    if (Opener == none || `XCOMHISTORY == none || `TACTICALRULES == none)
        return false;
    HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    Enemy = ReadAmbushTarget(Opener, OpeningAction, OpeningTargetIndex);
    if (Enemy == none)
        return false;
    Available = 1;
    Ready = 1;
    Details = "unit=" $ Opener.ObjectID $ ":opener";
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (Soldier.GetAssociatedPlayerID() != PlayerID || Soldier.GetTeam() != eTeam_XCom
            || Soldier.ObjectID == Opener.ObjectID)
            continue;
        Role = AmbushExclusion(Soldier);
        ReactionReveal = 'not_checked';
        if (Role == "")
        {
            ReactionReveal = ReadAmbushReactionConcealment(Soldier);
            bCanReact = ReactionReveal == 'revealed';
            bCanArm = bSquadOverwatchSafe && bCanReact;
            if (bCanReact && HasReadyOpeningOverwatch(Soldier, Enemy))
                Role = "reaction_reserved";
            else if (bCanReact && Soldier.NumAllReserveActionPoints() > 0 && Soldier.NumActionPoints() == 0)
                Role = "unavailable:reserve_without_lane";
            else if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
                || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex
                || Cache.AvailableActions.Length > 128)
                Role = "unknown:action_cache";
            else
            {
                Role = ReadAmbushCurrentRole(Soldier, Opener, Enemy, Cache);
                if (Role == "" && bCanArm && Soldier.NumAllReserveActionPoints() == 0
                    && !class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Soldier.TileLocation)
                    && FindOverwatch(Soldier, CandidateAction, SelfIndex, PointCost, Enemy))
                {
                    Role = "arm_available";
                    ++Armable;
                    if (OpenReason == "" && ArmUnit == none)
                    {
                        ArmUnit = Soldier;
                        ArmAction = CandidateAction;
                        ArmIndex = SelfIndex;
                    }
                }
                if (Role == "")
                {
                    Role = "no_legal_role";
                    if (Soldier.NumActionPoints() == 0)
                        Role = "unavailable:ap_spent";
                    if (OpenReason == "" && Soldier.NumAllReserveActionPoints() == 0
                        && Soldier.NumActionPoints() >= 2 && class'APX_MissionPlanner'.static.HasLegalMove(Soldier))
                    {
                        if (MoveUnit == none)
                        {
                            CollectAmbushMoveShots(Soldier, Enemy, Cache, bCanArm, MoveShots, Role);
                            if (MoveShots.Length > 0)
                                MoveUnit = Soldier;
                        }
                        else if (OtherMovers.Length < 7)
                            OtherMovers.AddItem(Soldier);
                    }
                }
                else if (Role != "arm_available")
                    ++Ready;
            }
            if (Role == "reaction_reserved")
            {
                ++Ready;
                ++Armed;
            }
            if (Role != "unknown:action_cache" && Role != "unavailable:ap_spent"
                && Role != "unavailable:reserve_without_lane")
                ++Available;
        }
        if (Role == "unknown:unit_template" || Role == "unknown:action_cache" || ReactionReveal == 'unknown')
            ++Unknown;
        Details = Details @ "unit=" $ Soldier.ObjectID $ ":" $ Role;
        if (ReactionReveal == 'retained')
            Details = Details @ "reaction=" $ Soldier.ObjectID $ ":concealment_retained";
        else if (ReactionReveal == 'unknown')
            Details = Details @ "reaction=" $ Soldier.ObjectID $ ":concealment_unknown";
    }
    Evidence = "target=" $ Enemy.ObjectID @ "available=" $ Available @ "ready=" $ Ready
        @ "unknown=" $ Unknown @ "reserved=" $ Armed @ "armable=" $ Armable @ Details @ "outcome=";
    if (OpenReason != "" || Unknown > 0 || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
    {
        if (OpenReason == "")
            OpenReason = "incomplete";
        Evidence $= OpenReason;
        return false;
    }
    if (Reveal != none)
    {
        PreparedUnit = RepairOpening(Reveal, Opener, OpeningAction.AbilityObjectRef.ObjectID, Enemy,
            HistoryIndex, PreparedPath, RemainingConcealmentChecks, RemainingLOS, MoveReason);
        if (PreparedUnit != none)
        {
            PreparedScore = 30.0;
            Evidence $= "avoid_reveal:" $ PreparedUnit.ObjectID @ "move_role=" $ MoveReason;
            return true;
        }
        if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        {
            Evidence $= "history_changed";
            return false;
        }
    }
    if (ReactionLimit >= 0 && Armed >= ReactionLimit)
    {
        ArmUnit = none;
        for (Index = MoveShots.Length - 1; Index >= 0; --Index)
        {
            if (!IsAmbushDirectShot(MoveShots[Index].GetMyTemplateName()))
                MoveShots.Remove(Index, 1);
        }
        if (MoveShots.Length == 0 && OtherMovers.Length == 0)
        {
            Evidence $= "patrol_reaction_limit";
            return false;
        }
    }
    if (ArmUnit != none)
    {
        PreparedUnit = ArmUnit;
        PreparedAction = ArmAction;
        PreparedTargetIndex = ArmIndex;
        PreparedScore = 25.0;
        Evidence $= "arm:" $ ArmUnit.ObjectID;
        return true;
    }
    if (MoveUnit == none)
    {
        Evidence $= "no_gain";
        return false;
    }
    // A blocked soldier is not proof that the rest have no staging tile.
    // Share both budgets and stop at the first successful one-AP correction.
    OtherMovers.InsertItem(0, MoveUnit);
    MoveReason = "route_los_unavailable";
    if (RemainingConcealmentChecks <= 0)
        MoveReason = "route_safety_budget";
    foreach OtherMovers(Soldier)
    {
        if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
            || RemainingLOS <= 0 || RemainingConcealmentChecks <= 0)
            break;
        if (Soldier != MoveUnit)
        {
            if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
                || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex
                || Cache.AvailableActions.Length > 128)
                break;
            bCanArm = bSquadOverwatchSafe && ReadAmbushReactionConcealment(Soldier) == 'revealed'
                && (ReactionLimit < 0 || Armed < ReactionLimit);
            CollectAmbushMoveShots(Soldier, Enemy, Cache, bCanArm, MoveShots, Role);
        }
        if (MoveShots.Length == 0)
            continue;
        MoveUnit = Soldier;
        if (!ChoosePreparationMove(Soldier, Opener, Enemy, MoveShots, PreparedPath,
            RemainingConcealmentChecks, RemainingLOS, MoveReason, Reveal)
            || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        {
            PreparedPath.Length = 0;
            continue;
        }
        PreparedUnit = Soldier;
        PreparedScore = 30.0;
        Evidence $= "move:" $ Soldier.ObjectID @ "move_role=" $ MoveReason;
        return true;
    }
    Evidence $= "opening" @ "move_unit=" $ MoveUnit.ObjectID @ "move_reason=" $ MoveReason;
    return false;
}
