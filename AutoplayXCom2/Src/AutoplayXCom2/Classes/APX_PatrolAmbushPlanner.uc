// Bounded, source-backed patrol setup. Current waypoint is an observation,
// next-turn paths are VARIANTS (uncertain), not predicted native AI choices.
// State stays runtime-local and is reset at OFF, rewind and battle changes.
class APX_PatrolAmbushPlanner extends Object config(AutoplayXCom2)
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures,
        X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase);

var config bool EnablePatrolAmbush;
var config int MaxSetupTurns;
var config int MaxSetupActions;
var config int MaxReactionSupport;
var config int MaxPositionSamples;
var config float MaxPatrolDistanceTiles;
var config float MinimumApproachGainTiles;
var config float WeakRevealedOpenerThreshold;

var private XComGameStateHistory OwnedHistory;
var private int OwnedStartIndex, OwnedBattleID, OwnedPlayerID;
var private int LastHistory, GroupID, StartTurn, LastTurn;
var private TTile Waypoint;
var private int PreparedMoves, OrderedReactions;
// Count native-confirmed whole-squad waits, not turns since the patrol was detected.
var private int PendingWaitTurn, ConfirmedWaits, LastCountedWaitTurn;
/** Native group budgets survive changes in which patrol is nearest to the scout. */
struct PatrolWaitHistory
{
    var int PatrolID, Waits, LastWaitTurn;
};
var private array<PatrolWaitHistory> WaitHistory;
var private name Phase;
var private bool bExpired;

// Single-turn progression and future target hypotheses do not grant a
// movement trigger, future LOS or a shot against a hidden group.
static function bool CanStage(bool bEnabled, bool bUrgent, bool bCombatContact,
    bool bNativePath, int StandardAP, int Actions, int Limit, int Elapsed, int MaxTurns)
{
    return bEnabled && !bUrgent && !bCombatContact && bNativePath && StandardAP >= 2 && Actions < Limit && Elapsed >= 0 && Elapsed < MaxTurns;
}

static function bool CanDeferOpener(bool bNativeOpener, bool bUrgent,
    bool bRevealed, float DirectShotScore, int ReadySupport,
    int Ordered, int MaxSupport, float WeakRevealedThreshold)
{
    if (!bNativeOpener || bUrgent || ReadySupport < 2 || Ordered >= MaxSupport)
        return false;
    if (!bRevealed)
        return true;
    return DirectShotScore <= WeakRevealedThreshold;
}

/** Rank a legal staging tile by sampled lines, cover and independent safety costs. */
static function float VariantPositionScore(float Progress, int CoveredLanes,
    bool bDirectionalCover, float PositionBenefit, float ExposureIncrease,
    int ContactStatus, float UnknownPenalty, optional float ExplosiveCoverRisk)
{
    local float Value;

    if (Progress <= 0.0 || CoveredLanes <= 0 || ContactStatus == 1)
        return -10000.0;
    Value = 30.0 + FMin(14.0, Progress * 3.0)
        + float(Clamp(CoveredLanes, 0, 3)) * 8.0
        + FClamp(PositionBenefit, -16.0, 12.0)
        - FMax(0.0, ExposureIncrease) * 1.5;
    // Cover breaks otherwise equal positions, but is worth less than one additional lane.
    if (bDirectionalCover)
        Value += 4.0;
    if (ContactStatus < 0)
        Value -= FClamp(UnknownPenalty, 0.0, 30.0);
    // A useful firing lane does not remove independent scenery danger.
    // The common inspector also penalizes an uninspected endpoint.
    Value -= FMax(0.0, ExplosiveCoverRisk);
    return Value;
}

/** Discard observations, pending waits and patrol budgets at an epoch boundary or OFF. */
function Reset()
{
    OwnedHistory = none;
    OwnedStartIndex = INDEX_NONE;
    OwnedBattleID = 0;
    OwnedPlayerID = 0;
    LastHistory = INDEX_NONE;
    GroupID = 0;
    StartTurn = INDEX_NONE;
    LastTurn = INDEX_NONE;
    PreparedMoves = 0;
    OrderedReactions = 0;
    PendingWaitTurn = INDEX_NONE;
    ConfirmedWaits = 0;
    LastCountedWaitTurn = INDEX_NONE;
    WaitHistory.Length = 0;
    Phase = 'none';
    bExpired = false;
}

/**
 * Locate the last player-controlled snapshot before this player's native turn ended.
 * If the bounded history scan cannot recover it, the armed roster is unknown.
 */
function int FindWaitRosterHistory(int CurrentHistory)
{
    local int Index, ScanEnd;
    local XComGameState Frame;
    local XComGameStateContext_TacticalGameRule Rule;

    if (OwnedHistory == none || PendingWaitTurn < 0 || LastHistory < 0)
        return INDEX_NONE;
    ScanEnd = Min(CurrentHistory, LastHistory + 256);
    for (Index = LastHistory + 1; Index <= ScanEnd; ++Index)
    {
        Frame = OwnedHistory.GetGameStateFromHistory(Index);
        if (Frame == none)
            continue;
        Rule = XComGameStateContext_TacticalGameRule(Frame.GetContext());
        if (Rule != none && Rule.GameRuleType == eGameRule_PlayerTurnEnd
            && Rule.PlayerRef.ObjectID == OwnedPlayerID)
            return Index - 1;
    }
    return INDEX_NONE;
}

/** A later local turn confirms one previously armed turn after the epoch check in Refresh. */
static function bool IsPendingTurnComplete(int PendingTurn, int PreviousTurn, int CurrentTurn)
{
    return PendingTurn >= 0 && PendingTurn == PreviousTurn && CurrentTurn > PreviousTurn;
}

/** Restore the selected group's completed waits when the nearest verified patrol changes. */
function SelectWaitBudget(int NewGroupID)
{
    local int Index;

    PendingWaitTurn = INDEX_NONE;
    Index = WaitHistory.Find('PatrolID', NewGroupID);
    if (Index == INDEX_NONE)
    {
        ConfirmedWaits = 0;
        LastCountedWaitTurn = INDEX_NONE;
    }
    else
    {
        ConfirmedWaits = WaitHistory[Index].Waits;
        LastCountedWaitTurn = WaitHistory[Index].LastWaitTurn;
    }
}

/** Observe the scout's current patrol and advance native turn evidence within its mission epoch. */
function bool Refresh(XComGameState_Unit Scout, int Turn,
    StateObjectReference PatrolGroup, TTile CurrentWaypoint,
    bool bSnapshotComplete, bool bUrgent, out string Reason,
    optional APX_MissionRecorder Recorder)
{
    local XComGameState_BattleData Battle;
    local int HistoryIndex, StartIndex, Index;
    local XComGameState_AIGroup Group;
    local array<StateObjectReference> CurrentEnemies;
    local bool bNewEpoch;

    Reason = "unavailable";
    if (!EnablePatrolAmbush || Scout == none || `XCOMHISTORY == none
        || !class'APX_FullIntel'.default.EnableFullIntel)
    {
        Reset();
        return false;
    }
    HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    StartIndex = `XCOMHISTORY.FindStartStateIndex();
    Battle = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (Battle == none)
    {
        Reset();
        return false;
    }
    bNewEpoch = OwnedHistory != `XCOMHISTORY
        || OwnedStartIndex != StartIndex
        || OwnedBattleID != Battle.ObjectID
        || OwnedPlayerID != Scout.GetAssociatedPlayerID()
        || HistoryIndex < LastHistory || Turn < LastTurn;
    if (bNewEpoch)
        Reset();
    else if (IsPendingTurnComplete(PendingWaitTurn, LastTurn, Turn))
        NoteWaitConfirmed(LastTurn, Recorder, FindWaitRosterHistory(HistoryIndex), "next_local_turn");
    OwnedHistory = `XCOMHISTORY;
    OwnedStartIndex = StartIndex;
    OwnedBattleID = Battle.ObjectID;
    OwnedPlayerID = Scout.GetAssociatedPlayerID();
    LastHistory = HistoryIndex;
    LastTurn = Turn;

    if (bUrgent)
    {
        PendingWaitTurn = INDEX_NONE;
        Phase = 'abort';
        bExpired = true;
        Reason = "urgent_mission_preempts";
        return false;
    }
    if (!bSnapshotComplete || PatrolGroup.ObjectID <= 0)
    {
        PendingWaitTurn = INDEX_NONE;
        // Green-alert membership can disappear precisely when the squad
        // makes actual contact. Preserve ONLY a native-visible current
        // member of the previously verified group as an opening candidate.
        // No cached future waypoint is promoted into a new AI decision.
        if (GroupID > 0 && !bExpired && Turn - StartTurn >= 0
            && ConfirmedWaits < Clamp(MaxSetupTurns, 1, 3))
        {
            Group = XComGameState_AIGroup(
                `XCOMHISTORY.GetGameStateForObjectID(GroupID));
            if (Group != none && !Group.bRemoved
                && Group.m_arrMembers.Length <= 24)
            {
                class'APX_MissionPlanner'.static.GetImmediateThreats(
                    Scout, CurrentEnemies);
                if (CurrentEnemies.Length <= 24)
                {
                    for (Index = 0; Index < CurrentEnemies.Length; ++Index)
                    {
                        if (Group.m_arrMembers.Find('ObjectID',
                            CurrentEnemies[Index].ObjectID) != INDEX_NONE)
                        {
                            Phase = 'contact'; // A legal opener remains possible here.
                            Reason = "verified_group_entered_contact";
                            return true;
                        }
                    }
                }
            }
        }
        if (GroupID > 0)
        {
            Phase = 'abort';
            bExpired = true; // No rearming same uncertain waypoint.
        }
        Reason = "patrol_evidence_unknown";
        return false;
    }
    Group = XComGameState_AIGroup(
        `XCOMHISTORY.GetGameStateForObjectID(PatrolGroup.ObjectID));
    if (Group == none || Group.bRemoved)
    {
        PendingWaitTurn = INDEX_NONE;
        Reason = "patrol_missing";
        Phase = 'abort';
        bExpired = true;
        return false;
    }
    if (GroupID != Group.ObjectID)
    {
        // A different verified native group starts a different ambush episode.
        GroupID = Group.ObjectID;
        Waypoint = CurrentWaypoint;
        StartTurn = Turn;
        PreparedMoves = 0;
        OrderedReactions = 0;
        SelectWaitBudget(GroupID);
        Phase = 'approach';
        bExpired = false;
    }
    else if (CurrentWaypoint != Waypoint)
    {
        // A waypoint update is NOT a new patrol. Keep the squad-wide wait
        // budget and prior accepted actions; the current route is unknown.
        Waypoint = CurrentWaypoint;
    }
    if (bExpired || ConfirmedWaits >= Clamp(MaxSetupTurns, 1, 3)
        || ((PreparedMoves == 0 && OrderedReactions == 0)
            && Turn - StartTurn >= Clamp(MaxSetupTurns, 1, 3)))
    {
        Phase = 'abort';
        bExpired = true;
        Reason = "setup_wait_limit";
        return false;
    }
    Reason = string(Phase);
    return Phase != 'open' && Phase != 'abort';
}

function name CurrentPhase()
{
    return Phase;
}

// An observed green waypoint alone (phase=approach) must NOT block route
// tempo. Only an actually submitted staging move or reaction does.
function bool HasActiveStaging()
{
    return EnablePatrolAmbush && !bExpired && GroupID > 0
        && (Phase == 'setup' || Phase == 'armed')
        && (PreparedMoves > 0 || OrderedReactions > 0);
}

/** Whether accepted staging or arming permits another voluntary squad handoff. */
static function bool CanWaitWindow(bool bEnabled, bool bWindowExpired,
    bool bStaged, bool bArmed, int Moves, int Reactions,
    int WaitsCompleted, int MaxTurns)
{
    return bEnabled && !bWindowExpired && (bStaged || bArmed)
        && (Moves > 0 || Reactions > 0) && WaitsCompleted >= 0
        && WaitsCompleted < Clamp(MaxTurns, 1, 3);
}

/** Return whether accepted staging for the current verified patrol can still request a wait. */
function bool CanWaitForContact()
{
    return CanWaitWindow(EnablePatrolAmbush, bExpired,
        Phase == 'setup', Phase == 'armed',
        PreparedMoves, OrderedReactions, ConfirmedWaits,
        MaxSetupTurns);
}

/**
 * Return the new capped wait count when native evidence matches the pending patrol turn.
 */
static function int CountConfirmedWait(int AlreadyWaited, int PendingTurn, int RequestedTurn)
{
    if (PendingTurn < 0 || RequestedTurn != PendingTurn)
        return Clamp(AlreadyWaited, 0, 3);
    return Clamp(AlreadyWaited + 1, 0, 3);
}

/** Remember an accepted reserve or deliberate handoff once in this local player turn. */
function NoteWaitRequested(int Turn)
{
    if (CanWaitForContact() && Turn >= StartTurn && Turn >= 0 && Turn > LastCountedWaitTurn)
        PendingWaitTurn = Turn;
}

/**
 * Consume one eligible squad turn once when a native handoff or a later local turn
 * is observed. RosterHistory selects the pre-handoff state for reserve evidence.
 */
function bool NoteWaitConfirmed(int RequestedTurn, APX_MissionRecorder Recorder,
    int RosterHistory, string Evidence)
{
    local int Index;
    local PatrolWaitHistory Budget;

    if (PendingWaitTurn < 0 || PendingWaitTurn != RequestedTurn)
        return false;
    ConfirmedWaits = CountConfirmedWait(ConfirmedWaits, PendingWaitTurn, RequestedTurn);
    LastCountedWaitTurn = RequestedTurn;
    PendingWaitTurn = INDEX_NONE;
    Budget.PatrolID = GroupID;
    Budget.Waits = ConfirmedWaits;
    Budget.LastWaitTurn = RequestedTurn;
    Index = WaitHistory.Find('PatrolID', GroupID);
    if (Index == INDEX_NONE)
        WaitHistory.AddItem(Budget);
    else
        WaitHistory[Index] = Budget;
    if (Recorder != none)
    {
        Recorder.Marker("patrol_ambush_wait_confirmed", "group=" $ GroupID
            @ "completed=" $ ConfirmedWaits @ "turn=" $ RequestedTurn
            @ "evidence=" $ Evidence);
        Recorder.RecordPatrolWindow(GroupID, RequestedTurn, RosterHistory, 'wait');
    }
    return true;
}

/** Current completed squad waits, independent of individual soldiers' actions. */
function int ConfirmedWaitCount()
{
    return ConfirmedWaits;
}

function int CurrentGroupID()
{
    return GroupID;
}

/** Retain the patrol reaction limit for a concealed coordinator arm on the active patrol. */
function int OpeningReactionSlots()
{
    return Max(0, Clamp(MaxReactionSupport, 1, 3) - OrderedReactions);
}

function TTile GetWaypointTile()
{
    return Waypoint;
}

/** Mark the accepted staging turn so stock AP exhaustion can end it without a mod ticket. */
function NoteSubmitted(bool bMove, bool bReaction, bool bOpener, bool bArmedOverwatch)
{
    if (bOpener)
    {
        PendingWaitTurn = INDEX_NONE;
        Phase = 'open';
        bExpired = true;
    }
    else if (bReaction)
    {
        ++OrderedReactions;
        if (Phase != 'contact')
        {
            Phase = 'armed';
            NoteWaitRequested(LastTurn);
        }
    }
    else if (bMove)
    {
        ++PreparedMoves;
        Phase = 'setup';
    }
    else if (bArmedOverwatch && HasActiveStaging())
        NoteWaitRequested(LastTurn);
}

/** Recognize the last accepted opener once its state belongs to this ready local turn. */
function bool HasResolvedOpening(XComGameStateContext_Ability Opener,
    XComGameState_BattleData Battle, int PlayerID, int Turn, int HistoryIndex)
{
    local int OpeningIndex;

    // Called at the controller's existing local action/visualizer gate,
    // before Refresh can replace the opening phase with another patrol.
    if (Phase != 'open' || Opener == none || Opener.AssociatedState == none
        || Battle == none || `XCOMHISTORY == none || OwnedHistory != `XCOMHISTORY
        || OwnedBattleID != Battle.ObjectID || OwnedStartIndex != `XCOMHISTORY.FindStartStateIndex()
        || OwnedPlayerID != PlayerID || LastTurn != Turn
        || HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || (Opener.InterruptionStatus != eInterruptionStatus_None
            && Opener.InterruptionStatus != eInterruptionStatus_Resume))
        return false;
    OpeningIndex = Opener.AssociatedState.HistoryIndex;
    return OpeningIndex > LastHistory && OpeningIndex <= HistoryIndex
        && `XCOMHISTORY.GetGameStateFromHistory(OpeningIndex) == Opener.AssociatedState;
}

/** Rebuild the proposed four-step-or-shorter blue route in the current native cache. */
private static function bool IsNativeShortCoverPath(XComGameState_Unit Soldier, const out array<TTile> Path)
{
    local XGUnit Visualizer;
    local array<TTile> NativePath;
    local float Cost;
    local int Step;

    if (Path.Length < 2 || Path.Length > 5 || Path[0] != Soldier.TileLocation
        || Path[Path.Length - 1] == Soldier.TileLocation)
        return false;
    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Path[Path.Length - 1]);
    if (Cost < 0.0 || Cost > Visualizer.GetMobility()
        || !Visualizer.m_kReachableTilesCache.BuildPathToTile(Path[Path.Length - 1], NativePath)
        || NativePath.Length != Path.Length)
        return false;
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (NativePath[Step] != Path[Step])
            return false;
    }
    return NativePath[0] == Path[0];
}

/** Require a cover improvement relative to a current ranged contact's actual tile. */
private static function bool GainsDirectionalCover(XComGameState_Unit Soldier, TTile Destination,
    const out array<StateObjectReference> VisibleEnemies)
{
    local StateObjectReference EnemyRef;
    local XComGameState_Unit Enemy;

    foreach VisibleEnemies(EnemyRef)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (Enemy != none && !Enemy.IsMeleeOnly()
            && class'APX_MissionPlanner'.static.AdvanceCoverLevel(Soldier, Destination, Enemy.TileLocation)
                > class'APX_MissionPlanner'.static.AdvanceCoverLevel(Soldier, Soldier.TileLocation, Enemy.TileLocation))
            return true;
    }
    return false;
}

/** Qualify the normal planner's chosen endpoint against the post-reaction snapshot. */
static function bool QualifiesPostOpeningCoverMove(XComGameState_Unit Soldier,
    const out array<TTile> Path, int PlayerID, int HistoryIndex,
    out int RemainingLOS, out int RemainingCoverChecks, out int RemainingConcealmentChecks,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local array<StateObjectReference> VisibleEnemies;
    local array<float> MeleeThreatReaches, ThreatWeights;
    local TTile Destination;
    local float CurrentRisk;
    local int RequiredLOS;

    if (`XCOMHISTORY == none || `XWORLD == none || `TACTICALRULES == none
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex
        || !class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, PlayerID)
        || !Soldier.IsAbleToAct() || Soldier.IsConcealed() || Soldier.NumActionPoints() <= 0
        || Soldier.GetMyTemplate().UnitSize != 1
        || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier)
        || !IsNativeShortCoverPath(Soldier, Path))
        return false;
    Destination = Path[Path.Length - 1];
    class'APX_MissionPlanner'.static.GetImmediateThreats(Soldier, VisibleEnemies);
    if (VisibleEnemies.Length == 0 || VisibleEnemies.Length > 8)
        return false;
    // Charge for origin, endpoint and every checked path step before using
    // the existing exposure policy. A failed budget cannot confirm cover.
    RequiredLOS = (Path.Length + 1) * VisibleEnemies.Length;
    if (RemainingLOS < RequiredLOS || RemainingCoverChecks < Path.Length - 1
        || !GainsDirectionalCover(Soldier, Destination, VisibleEnemies)
        || !class'APX_SquadPlanner'.static.PreparationPathIsSafe(Soldier, Path, RemainingConcealmentChecks))
        return false;
    RemainingLOS -= RequiredLOS;
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, VisibleEnemies, MeleeThreatReaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, VisibleEnemies, ThreatWeights);
    CurrentRisk = class'APX_MissionPlanner'.static.ExposureRisk(
        Soldier, Soldier.TileLocation, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
    return class'APX_MissionPlanner'.static.ExposureRisk(
        Soldier, Destination, VisibleEnemies, MeleeThreatReaches, ThreatWeights) < CurrentRisk
        && class'APX_MissionPlanner'.static.BlueRouteExposureSafe(
            Soldier, Path, VisibleEnemies, MeleeThreatReaches, ThreatWeights, CurrentRisk)
        && class'APX_MissionPlanner'.static.BlueRouteExplosiveSafe(
            Soldier, Path, VisibleEnemies, RemainingCoverChecks, ExplosionSnapshot)
        && `XCOMHISTORY.GetCurrentHistoryIndex() == HistoryIndex;
}

// A directional LOS check to one possible approach tile gives one geometric
// lane, not a selected enemy path, native reaction trigger or legal attack.
// Shared budget is depleted for ALL candidate locations and all own soldiers.
static function int CountVariantLanes(XComGameState_Unit Soldier,
    TTile Position, TTile Target, out int RemainingLOS)
{
    local TTile Variant;
    local GameRulesCache_VisibilityInfo Visibility;
    local int Index, Lanes;
    local float SightSq;

    if (Soldier == none || `XWORLD == none)
        return 0;
    SightSq = Square(`METERSTOUNITS(Soldier.GetVisibilityRadius()));
    for (Index = 0; Index < 3; ++Index)
    {
        Variant = Target;
        if (Index == 1)
            Variant.X += 2;
        if (Index == 2)
            Variant.Y += 2;
        if (`XWORLD.IsTileOutOfRange(Variant))
            continue;
        if (RemainingLOS <= 0)
            return 0; // The entire confidence estimate is now unknown.
        --RemainingLOS;
        if (`XWORLD.CanSeeTileToTile(Position, Variant, Visibility)
            && Visibility.DefaultTargetDist <= SightSq)
            ++Lanes;
    }
    return Lanes;
}

// Only a blue-range, native-reachable setup that improves at least one
// corridor. No target is generated by hypotheses, and no blind overwatch.
// Normal objective, deadline, evac, bleeding, combat still have priority.
function bool ChooseApproach(XComGameState_Unit Soldier,
    const out array<StateObjectReference> KnownUnits,
    const out array<StateObjectReference> KnownInteractives,
    bool bSnapshotComplete, string SnapshotReason,
    out int RemainingDetectors, out int RemainingTiles, out int RemainingLOS,
    out array<TTile> Path, out float Score, out string Reason,
    optional out int RemainingConcealmentChecks,
    optional out int RemainingCoverChecks,
    optional APX_ExplosiveCoverKnowledge ExplosionSnapshot)
{
    local XGUnit Visualizer;
    local array<TTile> Tiles, CandidatePath;
    local array<StateObjectReference> VisibleEnemies;
    local array<float> MeleeThreatReaches, ThreatWeights;
    local AvailableAction OW;
    local XComGameState_Ability OverwatchAbility;
    local array<name> AfterBluePoints;
    local TTile Tile;
    local vector Source, Destination;
    local float Cost, Progress, NowDistance, NextDistance;
    local float PositionGain, RiskNow, RiskThere, CandidateScore, Angle, CoverRisk;
    local int Sample, Index, ContactStatus, Lanes, OWTargetIndex, OWCost;
    local bool bCovered;
    local string ContactReason;

    Path.Length = 0;
    Score = -10000.0;
    Reason = "inactive";
    if (Phase != 'approach' && Phase != 'setup')
        return false;
    if (Soldier == none || Soldier.GetMyTemplate() == none
        || Soldier.GetMyTemplate().UnitSize != 1
        || !class'APX_SquadPlanner'.static.IsLocalSoldier(
            Soldier, OwnedPlayerID) || !Soldier.IsAbleToAct()
        || Soldier.NumAllReserveActionPoints() > 0
        || !class'APX_MissionPlanner'.static.HasLegalMove(Soldier)
        || !class'APX_SquadPlanner'.static.FindOverwatch(
            Soldier, OW, OWTargetIndex, OWCost))
        return false;
    if (!CanStage(EnablePatrolAmbush, false, false, true,
        Soldier.NumActionPoints(), PreparedMoves,
        Clamp(MaxSetupActions, 1, 8), ConfirmedWaits,
        Clamp(MaxSetupTurns, 1, 3))
        || !class'APX_SquadPlanner'.static.CanStageMove(
            Soldier.NumActionPoints(), OWCost, false))
        return false;
    // Two ordinary AP is not proof that a specific OW template can still
    // afford its allowed AP types AFTER the real blue-move cost. This
    // source-only projection is conservative; dispatch still revalidates.
    OverwatchAbility = XComGameState_Ability(
        `XCOMHISTORY.GetGameStateForObjectID(OW.AbilityObjectRef.ObjectID));
    if (OverwatchAbility == none
        || !class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(
            Soldier, AfterBluePoints)
        || !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(
            OverwatchAbility, Soldier, AfterBluePoints))
        return false;

    Visualizer = XGUnit(Soldier.GetVisualizer());
    if (Visualizer == none || Visualizer.m_kReachableTilesCache == none)
        return false;
    Visualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();
    Visualizer.m_kReachableTilesCache.GetAllPathableTiles(Tiles, Visualizer.GetMobility());
    NowDistance = class'APX_MissionPlanner'.static.TileDistance(Soldier.TileLocation, Waypoint);
    if (NowDistance < 4.0 || NowDistance > FMax(8.0, MaxPatrolDistanceTiles))
        return false;
    class'APX_MissionPlanner'.static.GetImmediateThreats(Soldier, VisibleEnemies);
    if (VisibleEnemies.Length > 0)
        return false;
    // FullIntel can list distant hostiles. They shape risk but must not
    // suppress all staging as though native squad-visible contact existed.
    class'APX_MissionPlanner'.static.GetVisibleThreats(Soldier, VisibleEnemies);
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(
        Soldier, VisibleEnemies, MeleeThreatReaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(
        Soldier, VisibleEnemies, ThreatWeights);
    RiskNow = class'APX_MissionPlanner'.static.ExposureRisk(
        Soldier, Soldier.TileLocation, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
    Source = `XWORLD.GetPositionFromTileCoordinates(Waypoint);
    Sample = Min(Tiles.Length, Clamp(MaxPositionSamples, 1, 48));
    for (Index = 0; Index < Sample; ++Index)
    {
        Tile = Tiles[Index * Max(0, Tiles.Length - 1) / Max(1, Sample - 1)];
        if (Tile == Soldier.TileLocation
            || Tile.Z > Soldier.TileLocation.Z + 1)
            continue;
        Cost = Visualizer.m_kReachableTilesCache.GetPathCostToTile(Tile);
        if (Cost < 0.0 || Cost > Visualizer.GetMobility())
            continue;
        NextDistance = class'APX_MissionPlanner'.static.TileDistance(Tile, Waypoint);
        Progress = NowDistance - NextDistance;
        if (Progress < FMax(1.0, MinimumApproachGainTiles) || NextDistance < 4.0)
            continue;
        Destination = `XWORLD.GetPositionFromTileCoordinates(Tile);
        bCovered = `XWORLD.GetCoverTypeForTarget(Source, Destination, Angle) != CT_None;
        RiskThere = class'APX_MissionPlanner'.static.ExposureRisk(
            Soldier, Tile, VisibleEnemies, MeleeThreatReaches, ThreatWeights);
        if (!class'APX_SquadPlanner'.static.PreparationRiskAllowed(RiskNow, RiskThere))
            continue;
        CandidatePath.Length = 0;
        if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, CandidatePath)
            || !class'APX_SquadPlanner'.static.PreparationPathIsSafe(
                Soldier, CandidatePath, RemainingConcealmentChecks))
            continue;
        ContactStatus = class'APX_ContactEnvelope'.static.AssessRoute(
            Soldier, CandidatePath, KnownUnits, KnownInteractives,
            bSnapshotComplete, SnapshotReason, 0, RemainingDetectors,
            RemainingTiles, RemainingLOS, ContactReason);
        if (ContactStatus == 1)
            continue;
        Lanes = CountVariantLanes(Soldier, Tile, Waypoint, RemainingLOS);
        CoverRisk = class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(
            Soldier, Tile, VisibleEnemies, RemainingCoverChecks, ExplosionSnapshot);
        PositionGain = class'APX_MissionPlanner'.static.SquadPositionScore(Soldier, Tile)
            - class'APX_MissionPlanner'.static.SquadPositionScore(
                Soldier, Soldier.TileLocation);
        CandidateScore = VariantPositionScore(Progress, Lanes, bCovered,
            PositionGain, RiskThere - RiskNow, ContactStatus,
            class'APX_ContactEnvelope'.static.PathStatusPenalty(-1), CoverRisk);
        CandidateScore -= Cost * 0.25;
        if (CandidateScore <= Score)
            continue;
        Path = CandidatePath;
        Score = CandidateScore;
        Reason = ContactStatus < 0 ? "setup_variant_unknown" : "setup_current_clear";
        Reason = Reason @ "lanes=" $ Lanes @ "directional_cover=" $ string(bCovered);
    }
    return Path.Length > 1;
}

// An opener MUST be the native legal shot against a member of this stored
// current group, never merely an estimated corridor or a fake target.
function bool IsActualOpener(AvailableAction Candidate, int TargetIndex,
    XComGameState_Unit Soldier)
{
    local XComGameState_Ability Ability;
    local XComGameState_AIGroup Group;
    local int EnemyID;

    if (GroupID <= 0 || Soldier == none
        || Candidate.AvailableCode != 'AA_Success'
        || TargetIndex < 0 || TargetIndex >= Candidate.AvailableTargets.Length)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Candidate.AbilityObjectRef.ObjectID));
    Group = XComGameState_AIGroup(`XCOMHISTORY.GetGameStateForObjectID(GroupID));
    if (Ability == none || Group == none
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Ability.GetMyTemplate() == none
        || Ability.GetMyTemplate().Hostility != eHostility_Offensive
        || (Ability.GetMyTemplateName() != 'StandardShot'
            && Ability.GetMyTemplateName() != 'PistolStandardShot'
            && Ability.GetMyTemplateName() != 'SniperStandardFire'))
        return false;
    EnemyID = Candidate.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID;
    return Group.m_arrMembers.Find('ObjectID', EnemyID) != INDEX_NONE;
}

// Readiness is a current real native action; projected lanes are only hints.
// This method cannot create an enemy target or bypass available-action checks.
function bool ChooseReactionSupport(int PlayerID, XComGameState_Unit Opener,
    AvailableAction NativeOpener, int OpenerTarget, float DirectScore,
    out XComGameState_Unit Supporter, out AvailableAction Reaction,
    out int ReactionTarget, out float ReactionScore, out int RemainingLOS)
{
    local XComGameState_Unit Soldier, Enemy;
    local XComGameState_Player PlayerState;
    local XGPlayer PlayerVisualizer;
    local XGUnit MemberVisualizer;
    local XGSquad Squad;
    local XComGameState_AIGroup Group;
    local XComGameState_Ability Ability;
    local AvailableAction Candidate;
    local array<StateObjectReference> VisibleEnemies;
    local int Cost, TargetIndex, MemberIndex, MemberCount, Eligible, AlreadyArmed;
    local bool bRevealed;
    local GameRulesCache_VisibilityInfo Visibility;
    local float SightRange;

    Supporter = none;
    ReactionTarget = INDEX_NONE;
    ReactionScore = -10000.0;
    if (Phase == 'abort' || Phase == 'open' || GroupID <= 0 || Opener == none
        || OpenerTarget < 0 || OpenerTarget >= NativeOpener.AvailableTargets.Length)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        NativeOpener.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != Opener.ObjectID
        || Ability.GetMyTemplate() == none
        || Ability.GetMyTemplate().Hostility != eHostility_Offensive
        || (Ability.GetMyTemplateName() != 'StandardShot'
            && Ability.GetMyTemplateName() != 'PistolStandardShot'
            && Ability.GetMyTemplateName() != 'SniperStandardFire'))
        return false;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        NativeOpener.AvailableTargets[OpenerTarget].PrimaryTarget.ObjectID));
    Group = XComGameState_AIGroup(`XCOMHISTORY.GetGameStateForObjectID(GroupID));
    if (Enemy == none || Enemy.GetMyTemplate() == none
        || Enemy.GetMyTemplate().UnitSize != 1
        || Group == none
        || Group.m_arrMembers.Find('ObjectID', Enemy.ObjectID) == INDEX_NONE)
        return false;
    bRevealed = !class'APX_SquadPlanner'.static.SquadIsConcealed(PlayerID);
    class'APX_MissionPlanner'.static.GetVisibleThreats(Opener, VisibleEnemies);
    if (!class'APX_CombatPlanner'.static.IsVisibleHostile(
        Opener, Enemy, VisibleEnemies))
        return false;
    // Read the local player's existing roster, not all history units. Enemy
    // and civilian counts must not disable an otherwise complete squad scan.
    PlayerState = XComGameState_Player(
        `XCOMHISTORY.GetGameStateForObjectID(PlayerID));
    if (PlayerState == none || PlayerState.GetTeam() != eTeam_XCom
        || `TACTICALRULES == none
        || PlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID()
        || Opener.GetAssociatedPlayerID() != PlayerID)
        return false;
    PlayerVisualizer = XGPlayer(PlayerState.GetVisualizer());
    if (PlayerVisualizer == none || PlayerVisualizer.ObjectID != PlayerID
        || PlayerVisualizer.m_kSquad == none)
        return false;
    Squad = PlayerVisualizer.m_kSquad;
    if (Squad.m_kPlayer != PlayerVisualizer)
        return false;
    MemberCount = Squad.GetNumMembers();
    if (MemberCount <= 0 || MemberCount > 24)
        return false;
    // Native action cache on real, currently visible target, never a future
    // activation assumption. Two useful lanes required before spending OW AP.
    for (MemberIndex = 0; MemberIndex < MemberCount; ++MemberIndex)
    {
        MemberVisualizer = Squad.GetMemberAt(MemberIndex);
        if (MemberVisualizer == none || MemberVisualizer.ObjectID <= 0)
            continue;
        Soldier = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            MemberVisualizer.ObjectID));
        if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, PlayerID)
            || Soldier.GetMyTemplate().UnitSize != 1
            || Soldier.ObjectID == Opener.ObjectID || !Soldier.IsAbleToAct())
            continue;
        if (RemainingLOS <= 0)
            return false;
        --RemainingLOS;
        SightRange = `METERSTOUNITS(Soldier.GetVisibilityRadius());
        if (!`XWORLD.CanSeeTileToTile(Soldier.TileLocation, Enemy.TileLocation, Visibility)
            || Visibility.DefaultTargetDist > Square(SightRange))
            continue;
        if (class'APX_SquadPlanner'.static.HasReadyOpeningOverwatch(Soldier))
        {
            ++Eligible;
            ++AlreadyArmed;
            continue;
        }
        if (!class'APX_SquadPlanner'.static.FindOverwatch(
                Soldier, Candidate, TargetIndex, Cost))
            continue;
        ++Eligible;
        if (Supporter == none)
        {
            Supporter = Soldier;
            Reaction = Candidate;
            ReactionTarget = TargetIndex;
        }
    }
    if (!CanDeferOpener(true, class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Opener)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Opener),
        bRevealed, DirectScore, Eligible, Max(OrderedReactions, AlreadyArmed),
        Clamp(MaxReactionSupport, 1, 3), WeakRevealedOpenerThreshold)
        || Supporter == none)
        return false;
    ReactionScore = DirectScore + 1.0;
    return true;
}
