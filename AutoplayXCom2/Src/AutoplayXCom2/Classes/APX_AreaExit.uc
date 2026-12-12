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

var private array<BlockedImpact> Entries;
var private BlockedImpact Current;
var XComGameState_Unit Source, Mover;
var array<TTile> Path, BlastTiles;
var bool bSoleConflict;
var float SafeRadius, MoveScore, AreaScore, OriginRisk, EndRisk;
var string Outcome;

/** Record at most six distinct rejected centers across all actors. Only
 * current local squad members may be considered for movement.
 */
function Remember(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    vector Impact, int BlockerID, string Reason)
{
    local XComGameState_Unit Ally;
    local BlockedImpact Entry;
    local int PlayerID;

    if (Entries.Length >= 6 || `TACTICALRULES == none || `XCOMHISTORY == none
        || Soldier == none || Ability == none || BlockerID <= 0
        || BlockerID == Soldier.ObjectID || Soldier.IsConcealed()
        || (Reason != "protected_unit_in_blast" && Reason != "protected_unit_near_blast"))
        return;
    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    Ally = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(BlockerID));
    if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Ally, PlayerID)
        || !Ally.IsAbleToAct() || Ally.IsConcealed() || !Soldier.IsFriendlyUnit(Ally)
        || class'Helpers'.static.IsObjectiveTarget(BlockerID))
        return;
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
    if (Source == Mover || !class'APX_SquadPlanner'.static.IsLocalSoldier(Source, PlayerID)
        || !class'APX_SquadPlanner'.static.IsLocalSoldier(Mover, PlayerID)
        || !Source.IsFriendlyUnit(Mover) || Source.IsConcealed() || Mover.IsConcealed()
        || !Routes.ReadRetainedMove(Current.MoverID, Path, MoveScore)
        || !class'APX_AidTiming'.static.IsBlue(Mover, Path))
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
    Outcome = "other_or_unknown_conflict";
    if (Planner.BlastIsSafe(Source, Ability, Radius, Current.Impact, self) || !bSoleConflict)
        return false;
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

/** Require a strict improvement over the concrete order in both comparisons. */
static function bool PreferExit(float MoveValue, float FutureValue, float WinningScore)
{
    return MoveValue > 2.0 && FutureValue > WinningScore
        && ComparisonValue(MoveValue, FutureValue) > WinningScore;
}

/** Report only the local participants and already observed landing tile.
 * A comparison precedes dispatch. The separate chosen/result records
 * establish whether a move was submitted and resolved.
 */
function string Describe()
{
    local TTile Tile;

    Tile = `XWORLD.GetTileCoordinatesFromPosition(Current.Impact);
    return "source=" $ Current.SourceID @ "blocker=" $ Current.MoverID
        @ "ability_id=" $ Current.AbilityID @ "rejected=" $ Current.Reason
        @ "impact=" $ Tile.X $ "," $ Tile.Y $ "," $ Tile.Z
        @ "sole=" $ string(bSoleConflict) @ "comparison=" $ Outcome
        @ "origin_risk=" $ OriginRisk @ "end_risk=" $ EndRisk
        @ "move_value=" $ MoveScore @ "area_estimate=" $ AreaScore;
}
