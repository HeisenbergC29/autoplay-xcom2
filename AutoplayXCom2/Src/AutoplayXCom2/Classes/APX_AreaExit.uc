/** Examine a bounded set of rejected impacts after the whole squad has
 * proposed its ordinary moves. This object exists only inside MakeDecision.
 * No throw, target payload or follow-up order survives the decision.
 */
class APX_AreaExit extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures);

/** One observed, rejected landing, never an available area order. */
struct BlockedImpact
{
    var int SourceID, MoverID, AbilityID;
    var vector Impact;
    var string Reason;
};

/** One local path or its first rejection, independent of the order in
 * which the mover and area user contributed to this squad decision.
 */
struct ExitRoute
{
    var int UnitID;
    var array<TTile> Tiles;
    var float Value;
    var string Reason;
};

var private array<ExitRoute> ExitRoutes;
var private XComWorldData CapturedWorld;
var private int CapturedRebuilds;
var private string FirstVeto;
var private bool bObserved;
var string Gate;
var float Incumbent;
var bool bCompared, bLastPointRoute;
var private array<BlockedImpact> Entries;
var private BlockedImpact Current;
var XComGameState_Unit Source, Mover;
var array<TTile> Path, BlastTiles;
var bool bSoleConflict;
var float SafeRadius, MoveScore, AreaScore, OriginRisk, EndRisk;
var string Outcome;

/** Pair observations with one world revision. The controller checks the
 * committed history frame separately, including same-index replacement.
 */
function Begin()
{
    CapturedWorld = `XWORLD;
    if (CapturedWorld != none)
        CapturedRebuilds = CapturedWorld.NumRebuilds;
}

/** Never mix a retained route with a landing from rebuilt geometry. */
function bool CurrentWorld()
{
    return CapturedWorld != none && CapturedWorld == `XWORLD
        && CapturedWorld.NumRebuilds == CapturedRebuilds;
}

/** Preserve the first rejection even when there will be no center to load.
 * Do not disclose a hidden blocker or its position.
 */
private function Decline(string Reason)
{
    if (FirstVeto == "")
        FirstVeto = Reason;
}

/** Report the first pre-comparison veto separately from per-center results. */
function string GateEvidence()
{
    local string Detail;

    if (!bObserved || (Gate == "" && FirstVeto == ""))
        return "";
    Detail = "centers=" $ Entries.Length;
    if (FirstVeto != "")
        Detail = Detail @ "first_rejection=" $ FirstVeto;
    if (Gate != "")
        Detail = Detail @ "gate=" $ Gate;
    return Detail;
}

/** Only an ordinary current last point can justify revisiting a move that
 * lost on its own. Do not spend or manufacture an action point.
 */
private static function bool LastPoint(XComGameState_Unit Soldier)
{
    return Soldier != none && Soldier.ActionPoints.Length == 1
        && Soldier.NumActionPoints() == 1 && Soldier.NumActionPointsForMoving() == 1;
}

/** Keep at most one observation per squad member. Only a native combat
 * path admitted by the same controller gates as Aid may enter this copy.
 * The signed value already includes the opportunity cost of moving.
 */
function NoteRoute(XComGameState_Unit Soldier, const out array<TTile> CandidatePath,
    float Score, string Reason)
{
    local ExitRoute Route;

    if (Soldier == none || Gate != "" || ExitRoutes.Length >= 16
        || ExitRoutes.Find('UnitID', Soldier.ObjectID) != INDEX_NONE)
        return;
    Route.UnitID = Soldier.ObjectID;
    Route.Reason = Reason;
    if (Reason == "")
    {
        if (Score > 2.0)
            return;
        if (CandidatePath.Length < 2 || CandidatePath.Length > 32
            || CandidatePath[0] != Soldier.TileLocation || CandidatePath[CandidatePath.Length - 1] == CandidatePath[0])
            Route.Reason = "invalid_path";
        else if (!LastPoint(Soldier))
            Route.Reason = "not_last_point";
        else
        {
            Route.Tiles = CandidatePath;
            Route.Value = Score;
        }
    }
    ExitRoutes.AddItem(Route);
}

/** Read the area-only offer when ordinary retention declined it. Recheck
 * AP and origin. Load still validates the native blue move before use.
 */
private function bool LoadLastPoint()
{
    local int Slot;

    Slot = ExitRoutes.Find('UnitID', Mover.ObjectID);
    if (Slot == INDEX_NONE)
        return false;
    Outcome = ExitRoutes[Slot].Reason;
    if (Outcome != "")
        return false;
    Outcome = "stale_last_point";
    if (!LastPoint(Mover) || ExitRoutes[Slot].Tiles.Length < 2
        || ExitRoutes[Slot].Tiles[0] != Mover.TileLocation)
        return false;
    Path = ExitRoutes[Slot].Tiles;
    MoveScore = ExitRoutes[Slot].Value;
    bLastPointRoute = true;
    return true;
}

/** Record at most six distinct rejected centers across all actors. Only
 * current local squad members may be considered for movement.
 */
function Remember(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    vector Impact, int BlockerID, string Reason)
{
    local XComGameState_Unit Ally;
    local BlockedImpact Entry;
    local int PlayerID;

    if (Reason != "protected_unit_in_blast" && Reason != "protected_unit_near_blast")
        return;
    bObserved = true;
    if (Gate != "")
        return;
    if (Entries.Length >= 6)
    {
        Decline("center_limit");
        return;
    }
    if (`TACTICALRULES == none || `XCOMHISTORY == none || Soldier == none || Ability == none
        || BlockerID <= 0 || BlockerID == Soldier.ObjectID || Soldier.IsConcealed())
    {
        Decline("not_reviewable");
        return;
    }
    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    Ally = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(BlockerID));
    if (Ally == none || Ally.GetAssociatedPlayerID() != PlayerID || !Soldier.IsFriendlyUnit(Ally)
        || class'Helpers'.static.IsObjectiveTarget(BlockerID))
    {
        Decline("protected");
        return;
    }
    if (Ally.IsDead())
    {
        Decline("protected_body");
        return;
    }
    if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Ally, PlayerID)
        || !Ally.IsAbleToAct() || Ally.IsConcealed() || Ally.NumActionPointsForMoving() <= 0)
    {
        Decline("unavailable_mover");
        return;
    }
    foreach Entries(Entry)
    {
        if (Entry.SourceID == Soldier.ObjectID && Entry.AbilityID == Ability.ObjectID
            && Entry.MoverID == BlockerID && VSizeSq(Entry.Impact - Impact) < 1.0)
            return;
    }
    Entry.SourceID = Soldier.ObjectID;
    Entry.MoverID = BlockerID;
    Entry.AbilityID = Ability.ObjectID;
    Entry.Impact = Impact;
    Entry.Reason = Reason;
    Entries.AddItem(Entry);
}

/** Return the number of bounded observations for the controller loop. */
function int Count()
{
    return Entries.Length;
}

/** Resolve current participants, the previously offered route and the
 * source's own native free-aim action. Never recreate a rejected target.
 */
function bool Load(int Index, APX_AidTiming Routes, out AvailableAction Action)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local int PlayerID;

    Path.Length = 0;
    BlastTiles.Length = 0;
    bSoleConflict = false;
    bCompared = false;
    bLastPointRoute = false;
    MoveScore = 0.0;
    AreaScore = 0.0;
    OriginRisk = 0.0;
    EndRisk = 0.0;
    Outcome = "no_route";
    if (Index < 0 || Index >= Entries.Length || Routes == none || `TACTICALRULES == none || `XCOMHISTORY == none)
        return false;
    Current = Entries[Index];
    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    Source = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Current.SourceID));
    Mover = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Current.MoverID));
    Outcome = "unavailable_participant";
    if (Source == Mover || !class'APX_SquadPlanner'.static.IsLocalSoldier(Source, PlayerID)
        || !class'APX_SquadPlanner'.static.IsLocalSoldier(Mover, PlayerID)
        || !Source.IsFriendlyUnit(Mover) || Source.IsConcealed() || Mover.IsConcealed()
        || !Mover.IsAbleToAct() || class'Helpers'.static.IsObjectiveTarget(Current.MoverID))
        return false;
    Outcome = "no_route";
    if (!Routes.ReadRetainedMove(Current.MoverID, Path, MoveScore) && !LoadLastPoint())
        return false;
    Outcome = "not_blue";
    if (!class'APX_AidTiming'.static.IsBlue(Mover, Path))
        return false;
    Outcome = "source_unavailable";
    if (!Source.IsAbleToAct() || Source.NumActionPoints() <= 0
        || !`TACTICALRULES.GetGameRulesCache_Unit(Source.GetReference(), Cache)
        || Cache.AvailableActions.Length > 128)
        return false;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AbilityObjectRef.ObjectID == Current.AbilityID
            && Candidate.AvailableCode == 'AA_Success' && Candidate.bInputTriggered && Candidate.bFreeAim)
        {
            Action = Candidate;
            Outcome = "controller_gate";
            return true;
        }
    }
    return false;
}

/** Compare full tile coordinates without relying on struct-array Find. */
static function bool ContainsTile(const out array<TTile> Tiles, TTile Candidate)
{
    local TTile Tile;

    foreach Tiles(Tile)
    {
        if (Tile == Candidate)
            return true;
    }
    return false;
}

/** Test all projected occupied tiles against the native set and the same
 * horizontal safety margin as FootprintNearImpact, including other floors.
 */
function bool ClearsFootprint(TTile Destination)
{
    local array<TTile> Occupied;
    local TTile Tile;
    local vector Delta;

    if (!bSoleConflict || Mover == none || `XWORLD == none || BlastTiles.Length == 0
        || !(SafeRadius > 0.0) || `XWORLD.IsTileOutOfRange(Destination))
        return false;
    Mover.GetVisibilityForLocation(Destination, Occupied);
    if (Occupied.Length == 0 || Occupied.Length > 32 || !ContainsTile(Occupied, Destination))
        return false;
    foreach Occupied(Tile)
    {
        if (`XWORLD.IsTileOutOfRange(Tile) || ContainsTile(BlastTiles, Tile))
            return false;
        Delta = `XWORLD.GetPositionFromTileCoordinates(Tile) - Current.Impact;
        Delta.Z = 0.0;
        if (!(VSizeSq(Delta) > Square(SafeRadius)))
            return false;
    }
    return true;
}

/** Estimate current value only after an exhaustive, still-rejected area
 * review. Use native target filtering and the normal limited-item scoring.
 * No target or location is returned for activation.
 */
function bool ReadValue(APX_AreaAttackPlanner Planner, AvailableAction Action,
    const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Ability Ability;
    local X2GrenadeTemplate Grenade;
    local X2AbilityMultiTarget_Radius Radius;
    local AvailableTarget Target;
    local array<vector> Locations;

    Outcome = "source_unavailable";
    if (!Planner.GetSupportedGrenade(Source, Action, Ability, Grenade, Radius)
        || Ability.ObjectID != Current.AbilityID || Ability.CanActivateAbility(Source) != 'AA_Success')
        return false;
    if (Planner.BlastIsSafe(Source, Ability, Radius, Current.Impact, Grenade, self) || !bSoleConflict)
    {
        Outcome = Planner.ImpactVeto();
        return false;
    }
    Outcome = "destination_in_area";
    if (!ClearsFootprint(Path[Path.Length - 1]))
        return false;
    Outcome = "target_filter";
    Ability.GatherAdditionalAbilityTargetsForLocation(Current.Impact, Target);
    if (Target.PrimaryTarget.ObjectID != 0 || Target.AdditionalTargets.Length == 0
        || Target.AdditionalTargets.Length > 64
        || Radius.CheckFilteredMultiTargets(Ability, Target) != 'AA_Success')
        return false;
    Ability.GatherAbilityTargetLocationsForLocation(Current.Impact, Target, Locations);
    if (Locations.Length != 1)
        return false;
    Outcome = "insufficient_value";
    AreaScore = Planner.ScoreBlast(Source, Ability, Grenade, Target, VisibleEnemies);
    return AreaScore > 2.0;
}

/** A safer endpoint must lower ordinary exposure without extra transit
 * exposure, a fresh landing hazard or a newly blocked path. Share the
 * existing route budgets and explosion snapshot for this decision.
 */
function bool SaferRoute(APX_ExplosiveCoverKnowledge ExplosionSnapshot,
    out int RemainingConcealment, out int RemainingCover)
{
    local array<StateObjectReference> Threats;
    local array<TTile> Bounds;
    local TTile Destination;
    local float ExtraRisk;

    Outcome = "path_unsafe";
    Destination = Path[Path.Length - 1];
    class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(Mover, Bounds, ExplosionSnapshot);
    if (class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Destination, Bounds)
        || !class'APX_MissionPlanner'.static.CheckTimedObjectPath(Mover, Path, ExtraRisk,
            RemainingConcealment, RemainingCover, ExplosionSnapshot) || ExtraRisk > 0.0)
        return false;
    class'APX_MissionPlanner'.static.GetVisibleThreats(Mover, Threats);
    if (Threats.Length == 0 || Threats.Length > 64)
        return false;
    OriginRisk = class'APX_MissionPlanner'.static.ExposureRisk(Mover, Mover.TileLocation, Threats);
    EndRisk = class'APX_MissionPlanner'.static.ExposureRisk(Mover, Destination, Threats);
    Outcome = "no_safety_gain";
    return EndRisk >= 0.0 && EndRisk < OriginRisk;
}

/** Rank both competing exits and the incumbent in action-value units.
 * A possible follow-up contributes at most 30. Never add it to dispatch.
 */
static function float ComparisonValue(float MoveValue, float FutureValue)
{
    return MoveValue + FMin(30.0, 0.5 * FutureValue);
}

/** The checked sequence, including the signed move cost, must be
 * constructive and strictly beat the incumbent. Keep the follow-up cap.
 */
static function bool PreferExit(float MoveValue, float FutureValue, float WinningScore)
{
    return FutureValue > WinningScore
        && ComparisonValue(MoveValue, FutureValue) > FMax(2.0, WinningScore);
}

/** Report only the local participants and already observed landing tile.
 * A comparison precedes dispatch. The separate chosen/result records
 * establish whether a move was submitted and resolved.
 */
function string Describe()
{
    local TTile Tile;
    local string Detail;

    Detail = "last_point_route=" $ string(bLastPointRoute) @ "winner_before=" $ Incumbent;
    if (bCompared)
        Detail = Detail @ "sequence_value=" $ ComparisonValue(MoveScore, AreaScore);
    Tile = `XWORLD.GetTileCoordinatesFromPosition(Current.Impact);
    return "source=" $ Current.SourceID @ "blocker=" $ Current.MoverID
        @ "ability_id=" $ Current.AbilityID @ "rejected=" $ Current.Reason
        @ "impact=" $ Tile.X $ "," $ Tile.Y $ "," $ Tile.Z
        @ "sole=" $ string(bSoleConflict) @ "comparison=" $ Outcome
        @ "origin_risk=" $ OriginRisk @ "end_risk=" $ EndRisk
        @ "move_value=" $ MoveScore @ "area_estimate=" $ AreaScore @ Detail;
}
