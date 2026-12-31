// Runtime-only diagnostic observer. Never changes state, rolls RNG or issues orders.
// Records the local squad, visible contacts and public mission/scoring facts.
class APX_MissionRecorder extends Object config(AutoplayXCom2)
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures,
        X2GameRulesetVisibilityDataStructures, XComGameState,
        X2StrategyGameRulesetDataStructures, X2ChallengeModeDataStructures, XComGameState_AIUnitData);

var config int MaxRecords;
var config int MaxHistoryFramesPerObserve;

struct RecordedUnit
{
    var int UnitID;
    var string Snapshot;
    var string StatSnapshot;
    var string EffectScope, EffectRoster;
    var array<string> EffectRows;
    var string EquipmentSnapshot;
    var array<string> ItemReadings;
    var int EquipmentHistory;
    var array<int> EquippedIDs;
    var array<string> AbilityRows;
    var int AbilityBatch;
    var int CheckBatch;
    var array<string> CheckRows;
    var int AbilityDepth;
    var array<string> RevivalChecks;
    var string Knowledge;
};

var private array<RecordedUnit> Units;
var private array<int> PreviousVisibleIDs;
var private int OwnerPlayerID;
var private int Sequence;
var private int Decision;
var private int HistoryCursor;
var private int LastNativeDamageHistory;
var private int LastPsiGap;
var private APX_HazardKnowledge PsiBombWitness;
var private string SessionID;
var private string LastPhase;
var private string PreparedChoiceFields;
// A prepared move can return only once. The deferred receipt contains no live unit or path.
var private int PreparedMoveUnitID, PendingMoveDecision;
var private string PendingMoveFields;
// At most one decision's optional OW diagnostics, never terminal records.
var private array<string> PendingRoutineKinds, PendingRoutineDetails;
var private array<string> PendingEnvironmentTargets;
var private string PendingEnvironmentChoice;
var private bool bStarted;
var private bool bFinished;
var private bool bLimitReported, bReducedScans;
var private bool bDamageLimitReached;
var private bool bEndPending;
var private int LastEndHistory;
var private string RecordedMissionType;
var private string LastGameScore;
var private string LastHUDScore;
var private int RecordedLadderID;
var private int RecordedLadderIndex;
var private int RecordedLadderRung;
var private int LastRelayScanTurn;
var private int LastPatrolObservationTurn;
var private int LastPatrolWindowTurn;
var private XComGameStateHistory RecordedHistory;
var private XComGameState RecordedStartFrame;
var private X2TacticalGameRuleset RecordedRules;
var private int RecordedBattleID;
var private int RecordedStartStateIndex;
var private int RecordingStartHistory;
var private int LastObservedMissionHistory;
var private int LastCommittedObservation;
// Losses and score revisions can precede the more expensive native result scan.
var private int ReconciledHistory;
// An empty notification is a performance hint only. Discard it on a shorter or different view.
var private XComGameState EmptyDeltaHead;
// Empty notifications may run ahead of the readable history. Never drain to this index.
var private int PendingNotificationIndex;
var private XComGameState ConfirmedFrame;
var private bool bRecordingEpochInvalid;
// Only the first interruption and the most recent validation are retained.
var private string FirstContextFields;
var private string CurrentContextIssue;
var private int ContextObservedHistory;
var private bool bHasLadderScore;
var private bool bTerminalScoreWritten;
var private bool bWaitingForTerminalScore;
var private float TerminalScoreElapsed, UntilTerminalScoreProbe;
const TerminalScoreWaitSeconds = 30.0;
const TerminalScoreProbeSeconds = 0.5;
var private array<string> RecordedScoreKeys;
var private array<string> RecordedScoreRules;
var private int CombatCheckCount;
var private array<string> CompletedObjectiveIDs;
var private array<string> FailedObjectiveIDs;
var private array<int> RescuedCivilianIDs;
var private APX_MissionScore NativeScoreProbe;
var private APX_PinionsKnowledge PinionsKnowledge;

function string Safe(string Value)
{
    Value = Repl(Value, "|", "/");
    Value = Repl(Value, Chr(13), " ");
    Value = Repl(Value, Chr(10), " ");
    return Value;
}

/** Keep the last tenth (at most 512 slots) for damage evidence and its gaps. */
private function int DetailLimit()
{
    local int Ceiling;

    Ceiling = Clamp(MaxRecords, 100, 100000);
    return Ceiling - Min(512, Ceiling / 10);
}

/** The one notice is outside the shared record count, as are final score and close. */
private function ReportDetailLimit()
{
    if (bLimitReported)
        return;
    bLimitReported = true;
    WriteRecord("limit", "|max_records=" $ MaxRecords $ "|detail_limit=" $ DetailLimit()
        $ "|damage_reserve=" $ (Clamp(MaxRecords, 100, 100000) - DetailLimit()));
}

/** Reserve the final slot for the first omitted observation. Sequence includes
 * one limit notice by then. Never infer the number of unrecorded hits.
 */
private function EmitDamage(string EventName, int HistoryIndex, string Fields)
{
    if (!bStarted || bFinished || bRecordingEpochInvalid || bDamageLimitReached
        || bTerminalScoreWritten)
        return;
    if (EventName != "unit_loss" && EventName != "damage_result"
        && EventName != "bleedout_death" && EventName != "damage_history_gap")
        return;
    if (Sequence >= DetailLimit())
        ReportDetailLimit();
    if (Sequence >= Clamp(MaxRecords, 100, 100000))
    {
        bDamageLimitReached = true;
        WriteRecord("damage_history_gap", "|history=" $ HistoryIndex
            $ "|reason=damage_record_limit|omitted=" $ EventName);
        return;
    }
    WriteRecord(EventName, Fields);
}

/** Write a bounded detail record or the closing event from Finish.
 * The closing allowance does not restore detail logging or advance the cursor.
 */
function Emit(string EventName, string Fields, optional bool bTerminal, optional int OriginalDecision)
{
    if (!bStarted || bFinished)
        return;
    if (bTerminal && EventName != "end" && EventName != "recording_context_lost")
        return;
    if (!bTerminal && (bLimitReported || Sequence >= DetailLimit()))
    {
        ReportDetailLimit();
        return;
    }
    // A stop marker may arrive while the move reply is waiting on a stable view.
    if (PendingMoveFields != "" && (EventName == "marker" || EventName == "candidate")
        && Sequence + 1 >= DetailLimit())
        return;
    WriteRecord(EventName, Fields, OriginalDecision);
}

/** Keep emission order monotonic and associate a deferred reply with its original decision. */
private function WriteRecord(string EventName, string Fields, optional int OriginalDecision)
{
    if (OriginalDecision <= 0)
        OriginalDecision = Decision;
    ++Sequence;
    `log("APXREC|v=1|session=" $ SessionID $ "|seq=" $ Sequence
        $ "|event=" $ Safe(EventName) $ "|decision=" $ OriginalDecision $ Fields, true, 'AutoplayXCom2');
}

/** Spend the separate one-record allowance for the closing native score. */
private function EmitTerminalScore(string Fields)
{
    if (!bStarted || bFinished || bTerminalScoreWritten)
        return;
    bTerminalScoreWritten = true;
    WriteRecord("game_score", Fields);
}

/** Bind a single session to the current history and capture the starting
 * cursor. A missing battle supplies no confirmed identity or valid boundary.
 */
function Start(int PlayerID)
{
    local XComGameState_BattleData BattleData;
    local int Year, Month, DayOfWeek, Day, Hour, Minute, Second, Millisecond;
    local string Mission;

    if (bStarted || `XCOMHISTORY == none)
        return;
    OwnerPlayerID = PlayerID;
    GetSystemTime(Year, Month, DayOfWeek, Day, Hour, Minute, Second, Millisecond);
    SessionID = string(Year) $ "-" $ Month $ "-" $ Day $ "_" $ Hour
        $ "-" $ Minute $ "-" $ Second $ "-" $ Millisecond $ "_" $ PlayerID;
    RecordedHistory = `XCOMHISTORY;
    HistoryCursor = RecordedHistory.GetCurrentHistoryIndex();
    RecordedStartStateIndex = RecordedHistory.FindStartStateIndex();
    if (RecordedStartStateIndex >= 0 && RecordedStartStateIndex <= HistoryCursor)
        RecordedStartFrame = RecordedHistory.GetGameStateFromHistory(RecordedStartStateIndex);
    RecordedRules = class'APX_MissionScore'.static.CurrentTacticalScoreRules();
    PendingNotificationIndex = INDEX_NONE;
    LastNativeDamageHistory = HistoryCursor;
    LastPsiGap = INDEX_NONE;
    RecordingStartHistory = HistoryCursor;
    LastObservedMissionHistory = INDEX_NONE;
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    Mission = "unknown";
    if (BattleData != none)
    {
        Mission = BattleData.MapData.ActiveMission.sType;
        RecordedBattleID = BattleData.ObjectID;
        if (RecordedBattleID > 0 && HistoryCursor >= 0)
        {
            LastObservedMissionHistory = HistoryCursor;
            ConfirmedFrame = RecordedHistory.GetGameStateFromHistory(HistoryCursor);
        }
    }
    if (BattleData == none)
        NoteRecordingIssue("battle_data_missing", HistoryCursor, false);
    RecordedMissionType = Mission;
    LastRelayScanTurn = -1; // include turn zero on a late F8/start.
    LastPatrolObservationTurn = -1;
    LastPatrolWindowTurn = INDEX_NONE;
    bStarted = true;
    Emit("start", "|player=" $ PlayerID $ "|mission=" $ Safe(Mission)
        $ "|difficulty=" $ `TacticalDifficultySetting $ "|history=" $ HistoryCursor
        $ "|revision=mission-report-v208|full_intel_enabled=" $ class'APX_FullIntel'.default.EnableFullIntel
        $ "|formation_area_radius_tiles=" $ class'APX_MissionPlanner'.default.SquadAreaRiskRadiusTiles
        $ "|formation_area_weight=" $ class'APX_MissionPlanner'.default.SquadAreaRiskWeight
        $ "|concealment_risk_penalty=" $ class'APX_ConcealmentPlanner'.default.ConcealmentRiskPenalty
        $ "|concealment_los_limit=" $ class'APX_ConcealmentPlanner'.default.MaxNativeLOSChecksPerInspection);
    // F8 starts observation, not the mission. Even turn one may already have
    // processed damage, objectives or native starting allowances.
    Emit("scoring_coverage", "|complete=false|reason=recording_begins_at_f8"
        $ "|history=" $ HistoryCursor);
    RegisterScoreObservers();
    Observe("start");
}

/** Observe committed frames and UI events without invoking native award helpers. */
function RegisterScoreObservers()
{
    local X2EventManager EventManager;
    local Object Listener;

    RecordedHistory.RegisterOnNewGameStateDelegate(OnCommittedMissionFrame);
    EventManager = `XEVENTMGR;
    if (EventManager == none)
        return;
    Listener = self;
    EventManager.RegisterForEvent(Listener, 'MissionObjectiveMarkedCompleted',
        OnObjectiveCompleted, ELD_OnStateSubmitted);
    EventManager.RegisterForEvent(Listener, 'MissionObjectiveMarkedFailed',
        OnObjectiveFailed, ELD_OnStateSubmitted);
    // This native failure handler interrupts later listeners. Capture read-only
    // at the immediate window with higher priority; never interrupt it ourselves.
    // Actual native delivery must still be confirmed in a game report.
    EventManager.RegisterForEvent(Listener, 'ChallengeObjectiveFailed',
        OnChallengeObjectiveFailed, ELD_Immediate, 1000);
    EventManager.RegisterForEvent(Listener, 'CivilianRescued',
        OnCivilianRescued, ELD_OnStateSubmitted);
}

/** Detach from the originally observed history even if the live world has changed. */
function UnregisterScoreObservers()
{
    local X2EventManager EventManager;
    local Object Listener;

    if (RecordedHistory != none)
        RecordedHistory.UnRegisterOnNewGameStateDelegate(OnCommittedMissionFrame);
    if (NativeScoreProbe != none)
    {
        NativeScoreProbe.Cleanup();
        NativeScoreProbe = none;
    }
    EventManager = `XEVENTMGR;
    if (EventManager == none)
        return;
    Listener = self;
    EventManager.UnRegisterFromEvent(Listener, 'MissionObjectiveMarkedCompleted');
    EventManager.UnRegisterFromEvent(Listener, 'MissionObjectiveMarkedFailed');
    EventManager.UnRegisterFromEvent(Listener, 'ChallengeObjectiveFailed');
    EventManager.UnRegisterFromEvent(Listener, 'CivilianRescued');
}

/**
 * Reject stale delegates before reading losses. Check the trusted boundary
 * even for duplicates because a smaller current index can signal a reload.
 */
private function bool IsCommittedMissionFrame(XComGameState HistoryState)
{
    return HistoryState != none && !bDamageLimitReached && IsRecordingMission(true, HistoryState)
        && HistoryState.HistoryIndex > Max(RecordingStartHistory, HistoryCursor)
        && HistoryState.HistoryIndex > LastCommittedObservation;
}

/** Record only measured changes to a living squad member. Death requires
 * the native predicate, independently of HP, removal and score penalties.
 */
private function bool RecordCommittedLoss(XComGameState_Unit BeforeUnit,
    XComGameState_Unit Target, int HistoryIndex)
{
    local float PreviousHP, CurrentHP;
    local bool bDead;

    if (BeforeUnit == none || BeforeUnit.ObjectID != Target.ObjectID
        || BeforeUnit.GetAssociatedPlayerID() != OwnerPlayerID || !BeforeUnit.IsAlive())
        return false;
    PreviousHP = BeforeUnit.GetCurrentStat(eStat_HP);
    CurrentHP = Target.GetCurrentStat(eStat_HP);
    bDead = Target.IsDead() && !Target.IsAlive();
    if (CurrentHP >= PreviousHP && !bDead)
        return false;
    EmitDamage("unit_loss", HistoryIndex, "|scope=friendly|id=" $ Target.ObjectID
        $ "|history=" $ HistoryIndex $ "|turn=" $ TurnAtHistory(HistoryIndex)
        $ "|hp_before=" $ PreviousHP $ "|hp=" $ CurrentHP
        $ "|shield_before=" $ BeforeUnit.GetCurrentStat(eStat_ShieldHP)
        $ "|shield=" $ Target.GetCurrentStat(eStat_ShieldHP)
        $ "|alive_before=true|alive=" $ Target.IsAlive() $ "|dead=" $ bDead);
    return true;
}

/** Inspect only the delta. A missing adjacent state cannot prove an HP change.
 * Fresh native hits also schedule the usual drain for shield-only damage.
 */
private function bool RecordCommittedLosses(XComGameState HistoryState)
{
    local XComGameState_Unit Target, BeforeUnit;
    local int Visited, PreviousIndex, LastResult;
    local bool bDrain;

    PreviousIndex = HistoryState.HistoryIndex - 1;
    if (PreviousIndex < RecordingStartHistory || PreviousIndex < 0
        || RecordedHistory.GetGameStateFromHistory(PreviousIndex) == none)
        return false;
    foreach HistoryState.IterateByClassType(class'XComGameState_Unit', Target)
    {
        if (bDamageLimitReached)
            break;
        if (++Visited > 256)
        {
            EmitDamage("damage_history_gap", HistoryState.HistoryIndex, "|history=" $ HistoryState.HistoryIndex $ "|reason=loss_unit_budget");
            break;
        }
        if (Target.ObjectID <= 0 || Target.GetAssociatedPlayerID() != OwnerPlayerID
            || Target.GetTeam() != eTeam_XCom || Target.GetMyTemplate() == none
            || Target.GetMyTemplate().bIsCosmetic)
            continue;
        BeforeUnit = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
            Target.ObjectID, eReturnType_Reference, PreviousIndex));
        if (RecordCommittedLoss(BeforeUnit, Target, HistoryState.HistoryIndex))
            bDrain = true;
        LastResult = Target.DamageResults.Length - 1;
        if (LastResult >= 0 && HistoryState.GetContext() != none
            && Target.DamageResults[LastResult].Context == HistoryState.GetContext())
            bDrain = true;
    }
    return bDrain;
}

/** A committed winner can follow an outgoing action. Capture incoming
 * attempts even on a miss, while leaving ordinary outgoing orders to polling.
 */
private function bool NeedsCommittedResults(XComGameState HistoryState)
{
    local XComGameState_BattleData BattleData;
    local XComGameStateContext_Ability Context;
    local StateObjectReference TargetRef;
    local int HistoryIndex, Visited;

    BattleData = XComGameState_BattleData(HistoryState.GetGameStateForObjectID(RecordedBattleID));
    if (BattleData != none && BattleData.VictoriousPlayer.ObjectID > 0)
        return true;
    Context = XComGameStateContext_Ability(HistoryState.GetContext());
    HistoryIndex = HistoryState.HistoryIndex;
    if (Context == none || Context.InputContext.SourceObject.ObjectID <= 0
        || IsOwnUnitAcrossResult(Context.InputContext.SourceObject.ObjectID, HistoryIndex, HistoryIndex - 1))
        return false;
    if (IsOwnUnitAcrossResult(Context.InputContext.PrimaryTarget.ObjectID, HistoryIndex, HistoryIndex - 1))
        return true;
    foreach Context.InputContext.MultiTargets(TargetRef)
    {
        if (++Visited > 256)
            break;
        if (IsOwnUnitAcrossResult(TargetRef.ObjectID, HistoryIndex, HistoryIndex - 1))
            return true;
    }
    return false;
}

/**
 * Return the first unexamined delta without trusting an empty callback as a
 * permanent boundary. Never look up a slot beyond the current validated view.
 */
private function int NextMissionDelta(int HeadIndex)
{
    local int First;

    First = Max(RecordingStartHistory, ReconciledHistory) + 1;
    if (EmptyDeltaHead != none && EmptyDeltaHead.HistoryIndex >= First
        && EmptyDeltaHead.HistoryIndex <= HeadIndex
        && RecordedHistory.GetGameStateFromHistory(EmptyDeltaHead.HistoryIndex) == EmptyDeltaHead)
        First = EmptyDeltaHead.HistoryIndex + 1;
    EmptyDeltaHead = none;
    return First;
}

/**
 * Pin the frame that actually supplied evidence, which may precede the
 * notification. Never move a previously confirmed boundary backwards.
 */
private function ConfirmObservedDelta(XComGameState Frame)
{
    LastCommittedObservation = Max(LastCommittedObservation, Frame.HistoryIndex);
    if (Frame.HistoryIndex > LastObservedMissionHistory)
    {
        LastObservedMissionHistory = Frame.HistoryIndex;
        ConfirmedFrame = Frame;
    }
    if (PendingNotificationIndex <= Frame.HistoryIndex)
        PendingNotificationIndex = INDEX_NONE;
}

/** Record the skipped prefix and the first missing slot in the accepted
 * window. Neither condition certifies a particular loss or its source.
 */
private function ReportDeltaGaps(int First, int ScanStart, int FirstMissing)
{
    if (ScanStart > First)
        EmitDamage("damage_history_gap", First, "|history=" $ First $ "|last=" $ (ScanStart - 1)
            $ "|reason=loss_frame_budget");
    if (FirstMissing != INDEX_NONE && FirstMissing <= ReconciledHistory)
        EmitDamage("damage_history_gap", FirstMissing, "|history=" $ FirstMissing $ "|reason=loss_frame_missing");
}

/**
 * Read adjacent squad HP and native score changes in order before publishing
 * a newer snapshot. Prioritize a bounded tail after missed callbacks.
 * The caller validates Head. Return the last frame requiring a detailed
 * damage read, including for shield-only hits. A score alone does not drain.
 */
private function XComGameState ReconcileMissionDeltas(XComGameState Head, optional bool bNotification)
{
    local XComGameState Frame, Published, DrainHead;
    local int First, ScanStart, Index, PriorSequence, FirstMissing;

    if (Head == none || bDamageLimitReached || Head.HistoryIndex <= Max(RecordingStartHistory, ReconciledHistory))
        return none;
    FirstMissing = INDEX_NONE;
    First = NextMissionDelta(Head.HistoryIndex);
    ScanStart = Max(First, Head.HistoryIndex - Clamp(MaxHistoryFramesPerObserve, 16, 2048) + 1);
    for (Index = ScanStart; Index <= Head.HistoryIndex && !bDamageLimitReached; ++Index)
    {
        if (Index == Head.HistoryIndex)
            Frame = Head;
        else
            Frame = RecordedHistory.GetGameStateFromHistory(Index);
        if (Frame == none || Frame.HistoryIndex != Index)
        {
            if (FirstMissing == INDEX_NONE)
                FirstMissing = Index;
            continue;
        }
        PriorSequence = Sequence;
        if (RecordCommittedLosses(Frame))
            DrainHead = Frame;
        if (!bLimitReported)
            RecordScoreDeltas(Frame);
        if (Sequence != PriorSequence)
            Published = Frame;
    }
    if (bNotification && Published == none)
    {
        // Unpublished slots remain revocable. Never cache a partial scan.
        if (FirstMissing == INDEX_NONE && First == ScanStart)
            EmptyDeltaHead = Head;
        return DrainHead;
    }
    if (bNotification)
    {
        ConfirmObservedDelta(Published);
        ReconciledHistory = Published.HistoryIndex;
    }
    else if (!bDamageLimitReached)
        ReconciledHistory = Head.HistoryIndex;
    if (!bDamageLimitReached)
        ReportDeltaGaps(First, ScanStart, FirstMissing);
    return DrainHead;
}

/** History notifies after insertion, before deferred score listeners may
 * submit another delta. Keep score revisions independently of the cursor.
 * Never invoke the controller, tactical previews or final score getter here.
 */
private function OnCommittedMissionFrame(XComGameState HistoryState)
{
    local XComGameState DrainHead;
    local int PriorSequence, PriorCursor;

    if (!IsCommittedMissionFrame(HistoryState))
        return;
    DrainHead = ReconcileMissionDeltas(HistoryState, true);
    if (bDamageLimitReached)
        return;
    if (!bLimitReported && NeedsCommittedResults(HistoryState))
        DrainHead = HistoryState;
    if (DrainHead == none)
        return;
    PriorSequence = Sequence;
    PriorCursor = HistoryCursor;
    RecordResults(DrainHead);
    if (Sequence != PriorSequence || HistoryCursor != PriorCursor)
        ConfirmObservedDelta(DrainHead);
}

function int TurnAtHistory(int HistoryIndex)
{
    local XComGameState_Player PlayerState;

    PlayerState = XComGameState_Player(`XCOMHISTORY.GetGameStateForObjectID(
        OwnerPlayerID, eReturnType_Reference, HistoryIndex));
    return PlayerState != none ? PlayerState.PlayerTurnCount : -1;
}

/** Compare numeric boundaries and battle IDs only after validating the
 * history reference. Return an empty string on success.
 */
static function string RecordingEpochMismatch(int StartStateIndex,
    int CurrentStartStateIndex, int MinimumHistory, int CurrentHistory,
    int BattleID, int CurrentBattleID)
{
    if (StartStateIndex != CurrentStartStateIndex)
        return "start_index_changed";
    if (CurrentHistory < MinimumHistory)
        return "history_rewound";
    if (BattleID <= 0)
        return "recorded_battle_missing";
    if (BattleID != CurrentBattleID)
        return "battle_id_changed";
    return "";
}

/** Freeze the first failed probe before the cursor or the world can change.
 * The observed index belongs to the live history and is never a drain limit.
 * Missing inputs alone do not latch the permanent identity veto.
 */
private function NoteRecordingIssue(string Cause, int ObservedIndex, bool bInvalid)
{
    if (bRecordingEpochInvalid)
        return;
    if (FirstContextFields == "")
        FirstContextFields = "|context_first=" $ Cause
            $ "|context_first_valid=" $ LastObservedMissionHistory
            $ "|context_first_cursor=" $ HistoryCursor
            $ "|context_first_observed=" $ ObservedIndex
            $ "|context_first_notification=" $ PendingNotificationIndex;
    CurrentContextIssue = Cause;
    ContextObservedHistory = ObservedIndex;
    if (bInvalid)
        bRecordingEpochInvalid = true;
}

/** Append bounded evidence to the one existing closing record. A recovered
 * gap does not invalidate a later match, and a detail limit is not a gap.
 */
private function string RecordingContextFields()
{
    local string Status, FinalCause;
    local int ObservedIndex;

    if (FirstContextFields == "")
        return "";
    Status = "unavailable";
    FinalCause = CurrentContextIssue;
    ObservedIndex = ContextObservedHistory;
    if (bRecordingEpochInvalid)
        Status = "invalid";
    else if (CurrentContextIssue == "")
    {
        Status = "recovered";
        FinalCause = "same_mission";
        ObservedIndex = LastObservedMissionHistory;
    }
    return FirstContextFields $ "|context_status=" $ Status $ "|context_final=" $ FinalCause
        $ "|context_last_valid=" $ LastObservedMissionHistory $ "|context_observed=" $ ObservedIndex;
}

/** Reject a missing or replaced history before any battle lookup.
 * Only the live index may be logged for a different object. INDEX_NONE
 * means that even this diagnostic index was unavailable.
 */
private function bool HasRecordingHistory()
{
    if (`XCOMHISTORY == none)
    {
        NoteRecordingIssue("history_missing", INDEX_NONE, false);
        return false;
    }
    if (RecordedHistory == none)
    {
        NoteRecordingIssue("recorded_history_missing", `XCOMHISTORY.GetCurrentHistoryIndex(), false);
        return false;
    }
    if (RecordedHistory != `XCOMHISTORY)
    {
        NoteRecordingIssue("history_changed", `XCOMHISTORY.GetCurrentHistoryIndex(), true);
        return false;
    }
    return true;
}

/** Require the original object at a trusted index. An absent view may
 * return later, but a different object at the same index seals this session.
 */
private function bool MatchesRecordingFrame(int FrameIndex, XComGameState Expected,
    int CurrentHistory, string Failure)
{
    local XComGameState Actual;

    if (Expected == none || FrameIndex < 0 || FrameIndex > CurrentHistory)
    {
        NoteRecordingIssue("frame_unavailable", CurrentHistory, false);
        return false;
    }
    Actual = RecordedHistory.GetGameStateFromHistory(FrameIndex);
    if (Actual == none)
    {
        NoteRecordingIssue("frame_unavailable", CurrentHistory, false);
        return false;
    }
    if (Actual != Expected)
    {
        NoteRecordingIssue(Failure, CurrentHistory, true);
        return false;
    }
    return true;
}

/** Validate the prefix before probing the live head. An interrupt may still
 * be removed by the ruleset. It cannot authorize publication or a new boundary.
 */
private function XComGameState StableRecordingHead(int CurrentHistory)
{
    local XComGameState Head;

    if (!MatchesRecordingFrame(RecordedStartStateIndex, RecordedStartFrame,
        CurrentHistory, "start_frame_changed")
        || !MatchesRecordingFrame(LastObservedMissionHistory, ConfirmedFrame,
            CurrentHistory, "confirmed_frame_changed"))
        return none;
    if (CurrentHistory == LastObservedMissionHistory)
        Head = ConfirmedFrame;
    else
        Head = RecordedHistory.GetGameStateFromHistory(CurrentHistory);
    if (Head == none)
    {
        NoteRecordingIssue("frame_unavailable", CurrentHistory, false);
        return none;
    }
    if (Head.GetContext() != none && Head.GetContext().InterruptionStatus == eInterruptionStatus_Interrupt)
    {
        NoteRecordingIssue("tentative_interrupt", CurrentHistory, false);
        return none;
    }
    return Head;
}

/** Only an independent read or a published delta can advance the trusted
 * boundary. Never ask the history for a notification above the current view.
 */
function bool IsRecordingMission(optional bool bAllowTerminal, optional XComGameState Notification)
{
    local XComGameState_BattleData BattleData;
    local XComGameState Head;
    local int CurrentHistory;
    local string Mismatch;

    if (!bStarted || bFinished || bRecordingEpochInvalid || !HasRecordingHistory())
        return false;
    if (RecordedRules != none && (RecordedRules.BuildingLatentGameState || RecordedRules.IsDoingLatentSubmission()))
    {
        NoteRecordingIssue("latent_update", INDEX_NONE, false);
        return false;
    }
    BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    CurrentHistory = `XCOMHISTORY.GetCurrentHistoryIndex();
    if (BattleData == none)
    {
        NoteRecordingIssue("battle_data_missing", CurrentHistory, false);
        return false;
    }
    Mismatch = RecordingEpochMismatch(RecordedStartStateIndex, `XCOMHISTORY.FindStartStateIndex(),
        Max(RecordingStartHistory, LastObservedMissionHistory), CurrentHistory,
        RecordedBattleID, BattleData.ObjectID);
    if (Mismatch == "" && CurrentHistory < HistoryCursor)
        Mismatch = "history_rewound";
    if (Mismatch == "" && BattleData.MapData.ActiveMission.sType != RecordedMissionType)
        Mismatch = "mission_type_changed";
    if (Mismatch != "")
    {
        NoteRecordingIssue(Mismatch, CurrentHistory, true);
        return false;
    }
    Head = StableRecordingHead(CurrentHistory);
    if (Head == none)
        return false;
    if (Notification != none && (Notification.HistoryIndex != CurrentHistory || Notification != Head))
        return false;
    if (CurrentHistory < PendingNotificationIndex)
        NoteRecordingIssue("notification_receded", CurrentHistory, false);
    CurrentContextIssue = "";
    if (Notification != none)
        PendingNotificationIndex = CurrentHistory;
    else
    {
        ConfirmedFrame = Head;
        LastObservedMissionHistory = CurrentHistory;
        PendingNotificationIndex = INDEX_NONE;
        FlushMoveReceipt();
    }
    return bAllowTerminal || !bLimitReported;
}

function EventListenerReturn OnObjectiveCompleted(Object EventData, Object EventSource,
    XComGameState GameState, Name Event, Object CallbackData)
{
    local SeqAct_DisplayMissionObjective DisplayAction;
    local XComGameState_ObjectivesList ObjectiveList;
    local ObjectiveDisplayInfo Info;
    local string ObjectiveID, ObjectiveName;
    local int HistoryIndex;
    local bool bFound;

    if (!IsRecordingMission() || GameState == none)
        return ELR_NoInterrupt;
    DisplayAction = SeqAct_DisplayMissionObjective(EventSource);
    ObjectiveList = XComGameState_ObjectivesList(EventData);
    if (DisplayAction == none || ObjectiveList == none)
        return ELR_NoInterrupt;
    foreach ObjectiveList.ObjectiveDisplayInfos(Info)
    {
        if (Info.MissionType == RecordedMissionType && Info.TextPoolIndex == DisplayAction.TextPoolIndex
            && Info.LineIndex == DisplayAction.LineIndex && Info.GroupID == DisplayAction.GroupID
            && Info.ShowCompleted && Info.ShowCheckBox && !Info.HideInTactical)
        {
            ObjectiveName = Info.DisplayLabel;
            bFound = true;
            break;
        }
    }
    // A matching visible completed checkbox is required; do not reveal hidden
    // objectives or assign completion to unrelated strategy/UI notifications.
    if (!bFound)
        return ELR_NoInterrupt;
    ObjectiveID = RecordedMissionType $ ":" $ DisplayAction.TextPoolIndex $ ":"
        $ DisplayAction.LineIndex $ ":" $ DisplayAction.GroupID;
    if (CompletedObjectiveIDs.Find(ObjectiveID) != INDEX_NONE)
        return ELR_NoInterrupt;
    CompletedObjectiveIDs.AddItem(ObjectiveID);
    RecordObjectiveScoreRule(DisplayAction, ObjectiveID);
    HistoryIndex = GameState.HistoryIndex;
    Emit("objective_completed", "|source=mission_ui_event|objective_id=" $ Safe(ObjectiveID)
        $ "|objective_name=" $ Safe(ObjectiveName) $ "|turn=" $ TurnAtHistory(HistoryIndex)
        $ "|completion_turn=" $ TurnAtHistory(HistoryIndex) $ "|history=" $ HistoryIndex);
    return ELR_NoInterrupt;
}

// A failed displayed checkbox is a UI fact, not proof that a required mission
// objective failed. The payload has no required/optional classification.
// Preserve that uncertainty without changing Kismet or native scoring.
function EventListenerReturn OnObjectiveFailed(Object EventData, Object EventSource,
    XComGameState GameState, Name Event, Object CallbackData)
{
    local SeqAct_DisplayMissionObjective DisplayAction;
    local XComGameState_ObjectivesList ObjectiveList;
    local ObjectiveDisplayInfo Info;
    local string ObjectiveID, ObjectiveName;
    local int HistoryIndex;
    local bool bFound;

    if (!IsRecordingMission() || GameState == none)
        return ELR_NoInterrupt;
    DisplayAction = SeqAct_DisplayMissionObjective(EventSource);
    ObjectiveList = XComGameState_ObjectivesList(EventData);
    if (DisplayAction == none || ObjectiveList == none)
        return ELR_NoInterrupt;
    foreach ObjectiveList.ObjectiveDisplayInfos(Info)
    {
        if (Info.MissionType == RecordedMissionType
            && Info.TextPoolIndex == DisplayAction.TextPoolIndex
            && Info.LineIndex == DisplayAction.LineIndex
            && Info.GroupID == DisplayAction.GroupID
            && Info.ShowFailed && Info.ShowCheckBox && !Info.HideInTactical)
        {
            ObjectiveName = Info.DisplayLabel;
            bFound = true;
            break;
        }
    }
    if (!bFound)
        return ELR_NoInterrupt;
    ObjectiveID = RecordedMissionType $ ":" $ DisplayAction.TextPoolIndex $ ":"
        $ DisplayAction.LineIndex $ ":" $ DisplayAction.GroupID;
    if (FailedObjectiveIDs.Find(ObjectiveID) != INDEX_NONE)
        return ELR_NoInterrupt;
    FailedObjectiveIDs.AddItem(ObjectiveID);
    HistoryIndex = GameState.HistoryIndex;
    Emit("objective_failed", "|source=mission_ui_event|critical=false|criticality=unknown|objective_id=" $ Safe(ObjectiveID)
        $ "|objective_name=" $ Safe(ObjectiveName)
        $ "|turn=" $ TurnAtHistory(HistoryIndex) $ "|history=" $ HistoryIndex);
    return ELR_NoInterrupt;
}

// Challenge failure may have no public display checkbox. Native
// X2TacticalGameRuleset.OnChallengeObjectiveFailed handles the true fail;
// we only capture that same event, never call FailBattle ourselves.
function EventListenerReturn OnChallengeObjectiveFailed(Object EventData,
    Object EventSource, XComGameState GameState, Name Event, Object CallbackData)
{
    local int HistoryIndex;
    local string ObjectiveID;

    if (!IsRecordingMission())
        return ELR_NoInterrupt;
    ObjectiveID = RecordedMissionType $ ":challenge_objective";
    if (FailedObjectiveIDs.Find(ObjectiveID) != INDEX_NONE)
        return ELR_NoInterrupt;
    FailedObjectiveIDs.AddItem(ObjectiveID);
    HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    Emit("objective_failed", "|source=challenge_native_event|critical=true"
        $ "|objective_id=" $ Safe(ObjectiveID)
        $ "|turn=" $ TurnAtHistory(HistoryIndex)
        $ "|history=" $ HistoryIndex);
    return ELR_NoInterrupt;
}

function EventListenerReturn OnCivilianRescued(Object EventData, Object EventSource,
    XComGameState GameState, Name Event, Object CallbackData)
{
    local XComGameState_Unit Rescuer, Civilian;
    local array<StateObjectReference> VisibleObjects;
    local int CivilianID;

    if (!IsRecordingMission() || GameState == none)
        return ELR_NoInterrupt;
    // Stock TriggerEvent sends the rescuer as data and the rescued civilian
    // as source. Only the recording player's rescues belong in this ledger.
    Rescuer = XComGameState_Unit(EventData);
    Civilian = XComGameState_Unit(EventSource);
    if (Rescuer == none || Civilian == none || Rescuer.GetAssociatedPlayerID() != OwnerPlayerID
        || RescuedCivilianIDs.Find(Civilian.ObjectID) != INDEX_NONE)
        return ELR_NoInterrupt;
    RescuedCivilianIDs.AddItem(Civilian.ObjectID);
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleObjectsForPlayer(
        OwnerPlayerID, VisibleObjects, , GameState.HistoryIndex);
    if (Civilian.GetAssociatedPlayerID() == OwnerPlayerID
        || VisibleObjects.Find('ObjectID', Civilian.ObjectID) != INDEX_NONE)
        CivilianID = Civilian.ObjectID;
    Emit("civilian_rescued", "|source=mission_event|civilian_id=" $ CivilianID
        $ "|rescuer=" $ Rescuer.ObjectID $ "|turn=" $ TurnAtHistory(GameState.HistoryIndex)
        $ "|history=" $ GameState.HistoryIndex);
    return ELR_NoInterrupt;
}

/** Compare the native ladder's object and stage to the session already recorded. */
private function bool MatchesRecordedLadder(XComGameState_LadderProgress Ladder)
{
    return Ladder != none && Ladder.ObjectID == RecordedLadderID
        && Ladder.LadderIndex == RecordedLadderIndex && Ladder.LadderRung == RecordedLadderRung;
}

/** Record an ordinary native score under the detail cap. Finish owns the terminal snapshot. */
function RecordGameScore(string Phase)
{
    local XComGameState_LadderProgress Ladder;
    local string Fields, ScorePhase;
    local int MissionPoints;
    local bool bPointsKnown;

    if (Phase == "finish" || `XCOMHISTORY == none || !IsRecordingMission())
        return;
    Ladder = XComGameState_LadderProgress(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_LadderProgress', true));
    if (Ladder == none || (bHasLadderScore && !MatchesRecordedLadder(Ladder)))
        return;
    bHasLadderScore = true;
    RecordedLadderID = Ladder.ObjectID;
    RecordedLadderIndex = Ladder.LadderIndex;
    RecordedLadderRung = Ladder.LadderRung;
    RecordBaseScoreRules();
    Fields = "|source=legacy_runtime|ladder_index=" $ Ladder.LadderIndex
        $ "|ladder_rung=" $ Ladder.LadderRung $ "|cumulative_score=" $ Ladder.CumulativeScore;
    if (NativeScoreProbe == none)
        NativeScoreProbe = new(self) class'APX_MissionScore';
    bPointsKnown = NativeScoreProbe.ReadNativeMissionPoints(MissionPoints);
    Fields $= "|mission_points_known=" $ bPointsKnown $ "|mission_final=False";
    if (bPointsKnown)
        Fields $= "|mission_points=" $ MissionPoints;
    if (Fields == LastGameScore && Phase != "start")
        return;
    ScorePhase = "observe";
    if (Phase == "start")
        ScorePhase = Phase;
    Emit("game_score", Fields $ "|phase=" $ ScorePhase
        $ "|history=" $ `XCOMHISTORY.GetCurrentHistoryIndex());
    LastGameScore = Fields;
}

/** Emit one terminal score, verified against the committed end and original
 * ladder baseline. Return the settlement identity to attach to the outcome. */
private function string RecordTerminalGameScore(bool bNativeTacticalEnd, XComGameState_BattleData BattleData,
    int NativeEndIndex)
{
    local XComGameState_LadderProgress Ladder;
    local string Fields, ReadStatus, Settlement;
    local int StartingPoints, HistoryIndex;
    local bool bPointsKnown;

    if (!bHasLadderScore || !IsRecordingMission(true))
        return "";
    HistoryIndex = RecordedHistory.GetCurrentHistoryIndex();
    Fields = "|source=legacy_runtime|ladder_index=" $ RecordedLadderIndex
        $ "|ladder_rung=" $ RecordedLadderRung;
    ReadStatus = "tactical_end_unverified";
    if (bNativeTacticalEnd && BattleData != none && BattleData.VictoriousPlayer.ObjectID != 0)
    {
        ReadStatus = "unsafe";
        if (class'APX_MissionScore'.static.CanReadScoreNow())
        {
            ReadStatus = "settlement_unverified";
            if (NativeEndIndex >= 0)
            {
                ReadStatus = "ladder_unverified";
                Ladder = XComGameState_LadderProgress(RecordedHistory.GetSingleGameStateObjectForClass(
                    class'XComGameState_LadderProgress', true));
                if (MatchesRecordedLadder(Ladder))
                {
                    Fields $= "|cumulative_score=" $ Ladder.CumulativeScore;
                    ReadStatus = "baseline_unavailable";
                    bPointsKnown = class'APX_MissionScore'.static.ReadLadderStartingPoints(
                        RecordedHistory, RecordedStartStateIndex, BattleData, Ladder, StartingPoints);
                    if (bPointsKnown)
                    {
                        Fields $= "|mission_points="
                            $ class'APX_MissionScore'.static.MissionPoints(Ladder.CumulativeScore, StartingPoints);
                        ReadStatus = "points_known";
                        Settlement = "|terminal_score_evidence=committed_legacy_settlement"
                            $ "|settlement_ladder_id=" $ RecordedLadderID $ "|settlement_battle_id=" $ RecordedBattleID
                            $ "|settlement_stage=" $ RecordedLadderIndex $ ":" $ RecordedLadderRung
                            $ "|settlement_start_history=" $ RecordedStartStateIndex
                            $ "|settlement_end_history=" $ NativeEndIndex $ "|settlement_read_history=" $ HistoryIndex;
                    }
                }
            }
        }
    }
    EmitTerminalScore(Fields $ "|mission_points_known=" $ bPointsKnown $ "|mission_final=" $ bPointsKnown
        $ "|phase=finish|history=" $ HistoryIndex $ "|terminal_score_status=" $ ReadStatus $ Settlement);
    return Settlement;
}

// Native Get* APIs expose installed configuration without granting any points.
// A stale recorder must never read the next ladder rung's configuration.
function XComChallengeModeManager RuntimeScoreManager()
{
    local XComGameState_LadderProgress Ladder;
    local XComChallengeModeManager Manager;

    if (!bHasLadderScore || !IsRecordingMission())
        return none;
    Manager = `CHALLENGEMODE_MGR;
    if (Manager == none)
        return none;
    Ladder = XComGameState_LadderProgress(`XCOMHISTORY.GetSingleGameStateObjectForClass(
        class'XComGameState_LadderProgress', true));
    if (!MatchesRecordedLadder(Ladder))
        return none;
    return Manager;
}

function EmitScoreRule(string Fields)
{
    // Full configuration is the key: revising a rule must remain observable,
    // while repeated observations in later history frames need no duplicate.
    if (RecordedScoreRules.Find(Fields) != INDEX_NONE)
        return;
    RecordedScoreRules.AddItem(Fields);
    Emit("score_rule", "|source=legacy_runtime" $ Fields
        $ "|history=" $ `XCOMHISTORY.GetCurrentHistoryIndex());
}

function RecordBaseScoreRules()
{
    local XComChallengeModeManager Manager;
    local ChallengeSoldierScoring Soldier;
    local ChallengeTimeScoring TimeRule;

    Manager = RuntimeScoreManager();
    if (Manager == none)
        return;
    Manager.GetSoldierScoring(Soldier);
    EmitScoreRule("|kind=soldier|uninjured_bonus=" $ Soldier.UninjuredBonus
        $ "|survival_bonus=" $ Soldier.WoundedBonus $ "|rescued_bonus=" $ Soldier.RescuedCivilianBonus);
    Manager.GetTimeScoring(TimeRule);
    EmitScoreRule("|kind=time|points_per_interval=" $ TimeRule.PointsPerInterval
        $ "|interval_seconds=" $ TimeRule.IntervalInSeconds);
}

function RecordVisibleEnemyScoreRule(XComGameState_Unit UnitState)
{
    local XComChallengeModeManager Manager;
    local ChallengeEnemyScoring Enemy;

    if (UnitState == none || UnitState.GetMyTemplate() == none)
        return;
    Manager = RuntimeScoreManager();
    if (Manager == none)
        return;
    Manager.GetEnemyScoring(Enemy, string(UnitState.GetMyTemplateName()));
    EmitScoreRule("|kind=enemy|template=" $ UnitState.GetMyTemplateName()
        $ "|starting_points=" $ Enemy.StartingPoints $ "|min_points=" $ Enemy.MinPoints
        $ "|decrease_per_turn=" $ Enemy.DecreasePerTurn $ "|turn_offset=" $ Enemy.TurnOffset
        $ "|spawned_points=" $ Enemy.SpawnedPoints $ "|reinforcement_points=" $ Enemy.ReinforcementPoints
        $ "|disabled_points=" $ Enemy.DisabledPoints $ "|min_disabled_points=" $ Enemy.MinDisabledPoints);
}

function RecordObjectiveScoreRule(SeqAct_DisplayMissionObjective DisplayAction, string ObjectiveID)
{
    local XComChallengeModeManager Manager;
    local ChallengeObjectiveScoring Objective;

    if (DisplayAction == none)
        return;
    Manager = RuntimeScoreManager();
    if (Manager == none)
        return;
    Manager.GetObjectiveScoring(Objective, RecordedMissionType, DisplayAction.TextPoolIndex,
        DisplayAction.GroupID, DisplayAction.LineIndex);
    EmitScoreRule("|kind=objective|mission=" $ Safe(RecordedMissionType)
        $ "|objective_id=" $ Safe(ObjectiveID)
        $ "|text_pool_index=" $ DisplayAction.TextPoolIndex
        $ "|group_id=" $ DisplayAction.GroupID $ "|line_index=" $ DisplayAction.LineIndex
        $ "|starting_points=" $ Objective.StartingPoints $ "|min_points=" $ Objective.MinPoints
        $ "|decrease_per_turn=" $ Objective.DecreasePerTurn $ "|turn_offset=" $ Objective.TurnOffset);
}

/** Store each native score revision once, even when the detail cursor catches up later. */
function RecordScoreDeltas(XComGameState HistoryState)
{
    local XComGameState_ChallengeScore ScoreState;
    local string ScoreKey;

    foreach HistoryState.IterateByClassType(class'XComGameState_ChallengeScore', ScoreState)
    {
        if (bLimitReported)
            break;
        if (ScoreState.ObjectID <= 0)
            continue;
        // Native award helpers may revise an existing object. Keep each history
        // observation without treating its fields as a summable award ledger.
        ScoreKey = HistoryState.HistoryIndex $ ":" $ ScoreState.ObjectID;
        if (RecordedScoreKeys.Find(ScoreKey) != INDEX_NONE)
            continue;
        Emit("score_delta", "|source=game_runtime|score_id=" $ ScoreState.ObjectID
            $ "|scoring_type=" $ string(ScoreState.ScoringType)
            $ "|added_points=" $ ScoreState.AddedPoints $ "|ladder_bonus=" $ ScoreState.LadderBonus
            $ "|history=" $ HistoryState.HistoryIndex
            $ "|turn=" $ TurnAtHistory(HistoryState.HistoryIndex));
        if (!bLimitReported)
            RecordedScoreKeys.AddItem(ScoreKey);
    }
}

// Preserve the exact displayed value, including the comparison marker and
// missing-value glyph. A fresh recorder observes its first value after F8.
function RecordHUDScore(string DisplayText)
{
    local string Fields;

    if (!bStarted || bFinished || DisplayText == LastHUDScore)
        return;
    if (!IsRecordingMission())
        return;
    LastHUDScore = DisplayText;
    Fields = "|display=" $ Safe(DisplayText);
    if (Left(DisplayText, 1) == "~")
        Fields $= "|comparison_profile=" $ class'APX_LegacyObservedV3'.static.GetProfileID()
            $ "|comparison_status=partial|rate_source=installed_ladder_config"
            $ "|native_parity_proven=false|event_coverage_proven=false";
    Emit("hud_score", Fields);
}

/** Attach the native boundary to a manual/autoplay stop so delayed results can be ordered. */
function Marker(string Kind, string Details)
{
    local string Clock;
    local int CurrentHistory;

    // Spend the tail on actions, outcomes, damage and objectives. Keep the
    // independent structured combat checks and every stop diagnostic.
    if (MaxRecords >= 20000 && Sequence * 3 >= Clamp(MaxRecords, 100, 100000)
        && (Kind == "wait" || Kind == "grenade_scan" || Kind == "offensive_reposition_scan"))
    {
        if (!bReducedScans)
        {
            bReducedScans = true;
            Emit("marker", "|kind=diagnostic_budget|details=scan_summaries_suspended");
        }
        return;
    }
    if (Kind == "autoplay_stop" && IsRecordingMission())
    {
        CurrentHistory = RecordedHistory.GetCurrentHistoryIndex();
        Clock = "|history=" $ CurrentHistory $ "|turn=" $ TurnAtHistory(CurrentHistory);
    }
    Emit("marker", "|kind=" $ Safe(Kind) $ "|details=" $ Safe(Details) $ Clock);
}

/** Freeze optional OW details until the current controller decision returns.
 * One window, one summary, at most 16 route details. No ordinary slot or
 * limit notification is consumed by queueing.
 */
function QueueRoutineOverwatchMarker(string Kind, string Details)
{
    if (!bStarted || bFinished || bLimitReported || PendingRoutineKinds.Length >= 18)
        return;
    PendingRoutineKinds.AddItem(Kind);
    PendingRoutineDetails.AddItem(Details);
}

/** Emit optional OW records only after existing decision records had priority.
 * Leave at least one ordinary slot for the next existing record (including
 * a later native end-turn confirmation). Drop overflow silently; only the
 * unchanged Emit path reports the normal detail cap. Never carry the queue
 * into another decision, even if the epoch changed or the report finished.
 */
function FlushRoutineOverwatchMarkers()
{
    local int Index;

    if (PendingRoutineKinds.Length > 0 && Sequence + 1 < DetailLimit()
        && IsRecordingMission())
    {
        for (Index = 0; Index < PendingRoutineKinds.Length; ++Index)
        {
            if (Sequence + 1 >= DetailLimit())
                break;
            Marker(PendingRoutineKinds[Index], PendingRoutineDetails[Index]);
        }
    }
    PendingRoutineKinds.Length = 0;
    PendingRoutineDetails.Length = 0;
}

/** Share a small diagnostic budget across all soldiers in this decision.
 * The native offer is read before the game can change its order or object HP.
 */
function ObserveEnvironmentTargets(XComGameState_Unit Soldier, int HistoryIndex)
{
    if (PendingEnvironmentTargets.Length >= 16 || Sequence + 1 >= DetailLimit()
        || Soldier == none || Soldier.GetAssociatedPlayerID() != OwnerPlayerID
        || !IsRecordingMission() || LastObservedMissionHistory != HistoryIndex)
        return;
    class'APX_EnvironmentTarget'.static.Scan(Soldier, HistoryIndex, PendingEnvironmentTargets);
}

/** Freeze one decision-level result without disclosing any hidden blocker. */
function NoteEnvironmentChoice(int HistoryIndex, string Reason)
{
    PendingEnvironmentChoice = "|history=" $ HistoryIndex $ "|reason=" $ Reason;
}

/** Keep submission, stop and end-turn records ahead of optional forecasts.
 * Drop the queue on rollback, transition, detail exhaustion or teardown.
 */
function FlushEnvironmentTargets()
{
    local string Fields;

    if ((PendingEnvironmentTargets.Length > 0 || PendingEnvironmentChoice != "") && IsRecordingMission())
    {
        if (PendingEnvironmentChoice != "" && Sequence + 1 < DetailLimit())
            Emit("environment_choice", PendingEnvironmentChoice);
        foreach PendingEnvironmentTargets(Fields)
        {
            if (Sequence + 1 >= DetailLimit())
                break;
            Emit("environment_target", Fields);
        }
    }
    PendingEnvironmentTargets.Length = 0;
    PendingEnvironmentChoice = "";
}

/** Stamp the decision itself even if no order is submitted. A later receipt
 * remains tied to its initial decision while an unavailable turn stays unknown.
 */
function BeginDecision()
{
    PreparedChoiceFields = "";
    PreparedMoveUnitID = 0;
    ++Decision;
    if (IsRecordingMission())
        Emit("decision", "|turn=" $ TurnAtHistory(LastObservedMissionHistory)
            $ "|history=" $ LastObservedMissionHistory);
    else if (!bRecordingEpochInvalid && !bLimitReported)
        Emit("decision", "|turn=-1|history=-1");
    Observe("decision");
}

function int UnitIndex(int UnitID)
{
    local int Index;
    local RecordedUnit Entry;
    Index = Units.Find('UnitID', UnitID);
    if (Index != INDEX_NONE)
        return Index;
    Entry.UnitID = UnitID;
    Units.AddItem(Entry);
    return Units.Length - 1;
}

/** Select exactly one declared difficulty from the loaded templates. Repeated
 * references to the same object are harmless, distinct matching objects are ambiguous. */
private static function X2CharacterTemplate UniqueDifficultyTemplate(name CharacterName,
    int Difficulty, const out array<X2DataTemplate> Variants, out string Status)
{
    local X2DataTemplate Entry;
    local X2CharacterTemplate Candidate, Selected;
    local int Mask;

    Status = "unavailable";
    if (Difficulty < 0 || Difficulty > `MAX_DIFFICULTY_INDEX || Variants.Length > 16)
        return none;
    Mask = class'X2DataTemplate'.const.BITFIELD_GAMEAREA_Rookie * (1 << Difficulty);
    foreach Variants(Entry)
    {
        Candidate = X2CharacterTemplate(Entry);
        if (Candidate == none || Candidate.DataName != CharacterName
            || (Candidate.TemplateAvailability & class'X2DataTemplate'.const.BITFIELD_GAMEAREA_ALL_DIFFICULTIES) != Mask)
            continue;
        if (Selected != none && Selected != Candidate)
        {
            Status = "ambiguous";
            return none;
        }
        Selected = Candidate;
    }
    if (Selected != none)
        Status = "variant";
    return Selected;
}

/** Find the tactical comparison without refreshing any template cache. */
private static function X2CharacterTemplate StatComparisonTemplate(X2CharacterTemplate Character,
    int Difficulty, out string Status)
{
    local X2CharacterTemplateManager Manager;
    local array<X2DataTemplate> Variants;

    Status = "unavailable";
    if (Character == none || Character.DataName == '' || Difficulty < 0 || Difficulty > `MAX_DIFFICULTY_INDEX)
        return none;
    if (!Character.bShouldCreateDifficultyVariants)
    {
        if ((Character.TemplateAvailability & (class'X2DataTemplate'.const.BITFIELD_GAMEAREA_Rookie * (1 << Difficulty))) == 0)
            return none;
        Status = "shared";
        return Character;
    }
    Manager = class'X2CharacterTemplateManager'.static.GetCharacterTemplateManager();
    if (Manager == none)
        return none;
    Manager.FindDataTemplateAllDifficulties(Character.DataName, Variants);
    return UniqueDifficultyTemplate(Character.DataName, Difficulty, Variants, Status);
}

/** Store one scalar from each independent source. Missing context is never numeric zero. */
private static function string StatComparison(XComGameState_Unit Subject, X2CharacterTemplate Character,
    X2CharacterTemplate Variant, ECharStatType Stat)
{
    local string Compared;

    Compared = "?";
    if (Variant != none)
        Compared = string(Variant.GetCharacterBaseStat(Stat));
    return string(Character.GetCharacterBaseStat(Stat)) $ "," $ Compared
        $ "," $ Subject.GetBaseStat(Stat) $ "," $ Subject.GetCurrentStat(Stat);
}

/** Compare returned template, tactical variant, individual base and live values.
 * Armor here is a stat, distinct from the unit flag's mitigation calculation. */
private static function string StatFields(XComGameState_Unit Subject, string Scope, int Difficulty)
{
    local X2CharacterTemplate Character, Variant;
    local string Status;

    Character = Subject.GetMyTemplate();
    if (Character == none)
        return "";
    Variant = StatComparisonTemplate(Character, Difficulty, Status);
    return "|scope=" $ Scope $ "|template=" $ Character.DataName $ "|difficulty=" $ Difficulty
        $ "|comparison=" $ Status
        $ "|stat_hp=" $ StatComparison(Subject, Character, Variant, eStat_HP)
        $ "|stat_offense=" $ StatComparison(Subject, Character, Variant, eStat_Offense)
        $ "|stat_defense=" $ StatComparison(Subject, Character, Variant, eStat_Defense)
        $ "|stat_mobility=" $ StatComparison(Subject, Character, Variant, eStat_Mobility)
        $ "|stat_critchance=" $ StatComparison(Subject, Character, Variant, eStat_CritChance)
        $ "|stat_dodge=" $ StatComparison(Subject, Character, Variant, eStat_Dodge)
        $ "|stat_will=" $ StatComparison(Subject, Character, Variant, eStat_Will)
        $ "|stat_psioffense=" $ StatComparison(Subject, Character, Variant, eStat_PsiOffense)
        $ "|stat_armormitigation=" $ StatComparison(Subject, Character, Variant, eStat_ArmorMitigation)
        $ "|stat_hackdefense=" $ StatComparison(Subject, Character, Variant, eStat_HackDefense)
        $ "|stat_detectionradius=" $ StatComparison(Subject, Character, Variant, eStat_DetectionRadius)
        $ "|stat_shieldhp=" $ StatComparison(Subject, Character, Variant, eStat_ShieldHP);
}

/** Record only changed stat vectors from the current owned or visible unit loop. */
private function RecordStatChange(XComGameState_Unit Subject, int Index, string Scope)
{
    local string Fields;
    local int HistoryIndex;

    if (!bStarted || bFinished || bTerminalScoreWritten || bLimitReported || bRecordingEpochInvalid
        || RecordedHistory == none || RecordedHistory != `XCOMHISTORY || Subject == none
        || Index < 0 || Index >= Units.Length || Subject.ObjectID != Units[Index].UnitID)
        return;
    HistoryIndex = RecordedHistory.GetCurrentHistoryIndex();
    if (HistoryIndex < 0 || RecordedHistory.GetGameStateForObjectID(Subject.ObjectID) != Subject)
        return;
    Fields = StatFields(Subject, Scope, `TacticalDifficultySetting);
    if (Fields == "" || Fields == Units[Index].StatSnapshot || RecordedHistory != `XCOMHISTORY
        || RecordedHistory.GetCurrentHistoryIndex() != HistoryIndex)
        return;
    Emit("unit_stats", "|unit=" $ Subject.ObjectID $ "|history=" $ HistoryIndex $ Fields $ "|sealed=1");
    if (!bLimitReported)
        Units[Index].StatSnapshot = Fields;
}

/** Read dynamic changes from the effect state, preserving operation and application rule. */
private static function string ObservedModifiers(XComGameState_Effect Active)
{
    local int Index;
    local string Result;

    if (Active.StatChanges.Length > 12)
        return "?";
    Result = "s";
    for (Index = 0; Index < Active.StatChanges.Length; ++Index)
    {
        Result $= "/" $ Active.StatChanges[Index].StatType $ ":" $ Active.StatChanges[Index].StatAmount
            $ ":" $ Active.StatChanges[Index].ModOp $ ":" $ Active.StatChanges[Index].ApplicationRule;
        if (Len(Result) > 360)
            return "?";
    }
    return Result;
}

/** Preserve application references without resolving them as actors in a later attack. */
private function string EffectObservation(int TargetID, int EffectID)
{
    local XComGameState_Effect Active;
    local X2Effect_Persistent Definition;
    local string Fields;

    Active = XComGameState_Effect(RecordedHistory.GetGameStateForObjectID(EffectID));
    if (Active == none || Active.bRemoved || Active.ObjectID != EffectID
        || Active.ApplyEffectParameters.TargetStateObjectRef.ObjectID != TargetID)
        return "";
    Definition = Active.GetX2Effect();
    if (Definition == none)
        return "";
    Fields = "|effect=" $ EffectID $ "|effect_name=" $ Safe(string(Definition.EffectName))
        $ "|effect_class=" $ Definition.Class.Name
        $ "|applied_by=" $ Active.ApplyEffectParameters.SourceStateObjectRef.ObjectID
        $ "|via_ability=" $ Active.ApplyEffectParameters.AbilityStateObjectRef.ObjectID
        $ "|via_item=" $ Active.ApplyEffectParameters.ItemStateObjectRef.ObjectID
        $ "|ticks_left=" $ Active.iTurnsRemaining $ "|infinite=" $ Definition.bInfiniteDuration
        $ "|tick_rule=" $ Definition.WatchRule $ "|stacks=" $ Active.iStacks;
    if (Len(Fields) > 320)
        return "";
    return Fields $ "|changes=" $ ObservedModifiers(Active);
}

/** Build an explicit list of verified effect instances. An incomplete list
 * cannot certify removal of a previously seen instance. */
private function string ReadEffectRoster(XComGameState_Unit Subject, out array<string> Rows)
{
    local int Index, EffectID;
    local array<int> Seen;
    local string IDs, Fields;
    local bool bComplete;

    Rows.Length = 0;
    IDs = "i";
    bComplete = Subject.AffectedByEffects.Length <= 64;
    for (Index = 0; Index < Min(64, Subject.AffectedByEffects.Length); ++Index)
    {
        EffectID = Subject.AffectedByEffects[Index].ObjectID;
        if (EffectID <= 0 || Seen.Find(EffectID) != INDEX_NONE)
        {
            bComplete = false;
            continue;
        }
        Seen.AddItem(EffectID);
        Fields = EffectObservation(Subject.ObjectID, EffectID);
        if (Fields == "")
        {
            bComplete = false;
            continue;
        }
        Rows.AddItem(Fields);
        IDs $= "/" $ EffectID;
    }
    return "|complete=" $ bComplete $ "|instances=" $ IDs;
}

/** Sample the same unit loop and committed frame as live stats. Scope changes
 * force a new roster and baseline. Neither ticks nor effects are executed. */
private function RecordActiveEffects(XComGameState_Unit Subject, int Index, string Scope)
{
    local int HistoryIndex;
    local string Roster, Header, Fields;
    local array<string> Rows;

    if (!class'APX_FullIntel'.default.EnableFullIntel || !bStarted || bFinished || bTerminalScoreWritten
        || bLimitReported || bRecordingEpochInvalid || RecordedHistory == none || RecordedHistory != `XCOMHISTORY
        || Subject == none || Index < 0 || Index >= Units.Length || Subject.ObjectID != Units[Index].UnitID)
        return;
    HistoryIndex = RecordedHistory.GetCurrentHistoryIndex();
    if (HistoryIndex < 0 || RecordedHistory.GetGameStateForObjectID(Subject.ObjectID) != Subject)
        return;
    Roster = "|scope=" $ Scope $ ReadEffectRoster(Subject, Rows);
    if (RecordedHistory != `XCOMHISTORY || HistoryIndex != RecordedHistory.GetCurrentHistoryIndex())
        return;
    Header = "|unit=" $ Subject.ObjectID $ "|history=" $ HistoryIndex;
    if (Roster != Units[Index].EffectRoster)
        Emit("effect_roster", Header $ Roster $ "|sealed=1");
    foreach Rows(Fields)
    {
        if (bLimitReported)
            return;
        if (Scope != Units[Index].EffectScope || Units[Index].EffectRows.Find(Fields) == INDEX_NONE)
            Emit("effect_observation", Header $ "|scope=" $ Scope $ Fields $ "|sealed=1");
    }
    if (!bLimitReported)
    {
        Units[Index].EffectScope = Scope;
        Units[Index].EffectRoster = Roster;
        Units[Index].EffectRows = Rows;
    }
}

/** Record the current unit and optional observed delayed-field detail in the existing snapshot. */
function RecordUnit(XComGameState_Unit UnitState, bool bFriendly, bool bForce,
    optional string DelayedFieldDiagnostic)
{
    local XComGameState_Item Weapon;
    local UnitValue SpawnedValue, KilledValue;
    local int Index, ActionPoints, Ammo;
    local string Fields, Scope;
    local bool bScoreEligible, bLadderKilled;

    if (UnitState == none || UnitState.GetMyTemplate() == none
        || UnitState.GetMyTemplate().bIsCosmetic)
        return;
    ActionPoints = -1;
    Ammo = -1;
    Scope = "visible_enemy";
    if (bFriendly)
    {
        Scope = "friendly";
        ActionPoints = UnitState.NumActionPoints();
        Weapon = UnitState.GetItemInSlot(eInvSlot_PrimaryWeapon);
        if (Weapon != none)
            Ammo = Weapon.Ammo;
    }
    Fields = "|id=" $ UnitState.ObjectID $ "|scope=" $ Scope
        $ "|template=" $ UnitState.GetMyTemplateName()
        $ "|x=" $ UnitState.TileLocation.X $ "|y=" $ UnitState.TileLocation.Y
        $ "|z=" $ UnitState.TileLocation.Z $ "|hp=" $ UnitState.GetCurrentStat(eStat_HP)
        $ "|max_hp=" $ UnitState.GetMaxStat(eStat_HP)
        $ "|shield=" $ UnitState.GetCurrentStat(eStat_ShieldHP)
        $ "|ap=" $ ActionPoints $ "|ammo=" $ Ammo
        $ "|alive=" $ UnitState.IsAlive() $ "|incapacitated=" $ UnitState.IsIncapacitated()
        $ "|removed=" $ UnitState.bRemovedFromPlay;
    if (!bFriendly)
        Fields $= DelayedFieldDiagnostic;
    if (bFriendly)
    {
        // Mirror the stock ladder's soldier eligibility checks on owned units
        // only. Enemy metrics remain limited to their ordinary visible state.
        bScoreEligible = UnitState.GetPreviousTeam() == eTeam_XCom && !UnitState.bMissionProvided
            && !UnitState.GetUnitValue('NewSpawnedUnit', SpawnedValue);
        bLadderKilled = UnitState.GetUnitValue('LadderKilledScored', KilledValue);
        Fields $= "|concealed=" $ UnitState.IsConcealed()
            $ "|bleeding_out=" $ UnitState.IsBleedingOut()
            $ "|bleeding_turns_remaining=" $ UnitState.GetBleedingOutTurnsRemaining()
            $ "|panicked=" $ UnitState.IsPanicked()
            $ "|mind_controlled=" $ UnitState.IsMindControlled()
            $ "|unconscious=" $ UnitState.IsUnconscious()
            $ "|poisoned=" $ UnitState.IsPoisoned()
            $ "|poison_cloud=" $ class'APX_HazardKnowledge'.static.IsKnownPoisonCloudAtTile(
                UnitState, UnitState.TileLocation)
            $ "|poison_cloud_harmful=" $ class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState)
            $ "|score_eligible=" $ bScoreEligible $ "|highest_hp=" $ UnitState.HighestHP
            $ "|lowest_hp=" $ UnitState.LowestHP $ "|ladder_killed_scored=" $ bLadderKilled;
    }
    Index = UnitIndex(UnitState.ObjectID);
    if (bForce || Units[Index].Snapshot != Fields)
    {
        Emit("unit", Fields);
        Units[Index].Snapshot = Fields;
    }
    RecordStatChange(UnitState, Index, Scope);
    RecordActiveEffects(UnitState, Index, Scope);
    if (bFriendly)
    {
        RecordEquipment(UnitState, Index);
        RecordItemDetails(UnitState, Index);
    }
    else
        Units[Index].ItemReadings.Length = 0;
    if (bFriendly && UnitState.IsAbleToAct())
        RecordAvailability(UnitState, Index);
    else if (bFriendly && Units[Index].AbilityBatch > 0)
        AvailabilityGap(Index, "unable_to_act");
}

// Called only from the current native visible-enemy list. These are installed
// template parameters and public unit stats, not AP, cooldown or AI readiness.
function RecordEnemyKnowledge(XComGameState_Unit Enemy)
{
    local XComGameState_Item Weapon;
    local X2CharacterTemplate Character;
    local string Fields, WeaponName, Immunities, ConeDetail;
    local name ImmuneType;
    local int Index, Flags, WeaponAim, MindControlTurns;
    local float Weight, TargetWeight, DirectWeight, MeanDamage;

    if (Enemy == none || Enemy.GetMyTemplate() == none)
        return;
    Character = Enemy.GetMyTemplate();
    Weapon = Enemy.GetPrimaryWeapon();
    WeaponName = "unknown";
    if (Weapon != none)
        WeaponName = string(Weapon.GetMyTemplateName());
    foreach Character.ImmuneTypes(ImmuneType)
    {
        if (Immunities != "")
            Immunities $= ",";
        Immunities $= string(ImmuneType);
    }
    DirectWeight = class'APX_EnemyKnowledge'.static.AttackTargetThreat(
        Enemy, WeaponAim, MindControlTurns, Flags, MeanDamage, ConeDetail);
    Weight = class'APX_EnemyKnowledge'.static.WeaponThreatWeight(MeanDamage, Enemy.GetCurrentStat(eStat_Offense));
    TargetWeight = class'APX_EnemyKnowledge'.static.TargetThreatValue(Weight,
        (Flags & class'APX_EnemyKnowledge'.const.Capability_Control) != 0,
        (Flags & class'APX_EnemyKnowledge'.const.Capability_Area) != 0,
        (Flags & class'APX_EnemyKnowledge'.const.Capability_Support) != 0,
        Enemy.GetTeam() == eTeam_TheLost);
    Fields = "|source=visible_template|enemy=" $ Enemy.ObjectID
        $ "|template=" $ Enemy.GetMyTemplateName() $ "|primary_weapon=" $ Safe(WeaponName)
        $ "|weapon_mean_damage=" $ MeanDamage
        $ "|weapon_aim=" $ WeaponAim $ "|mind_control_nominal_turns=" $ MindControlTurns
        $ "|direct_kill_threat=" $ DirectWeight $ ConeDetail
        $ "|aim=" $ Enemy.GetCurrentStat(eStat_Offense)
        $ "|mobility=" $ Enemy.GetCurrentStat(eStat_Mobility)
        $ "|armor=" $ Enemy.GetArmorMitigationForUnitFlag()
        $ "|base_hp=" $ Character.GetCharacterBaseStat(eStat_HP)
        $ "|base_aim=" $ Character.GetCharacterBaseStat(eStat_Offense)
        $ "|base_defense=" $ Character.GetCharacterBaseStat(eStat_Defense)
        $ "|base_mobility=" $ Character.GetCharacterBaseStat(eStat_Mobility)
        $ "|base_will=" $ Character.GetCharacterBaseStat(eStat_Will)
        $ "|base_dodge=" $ Character.GetCharacterBaseStat(eStat_Dodge)
        $ "|base_armor=" $ Character.GetCharacterBaseStat(eStat_ArmorMitigation)
        $ "|base_psi=" $ Character.GetCharacterBaseStat(eStat_PsiOffense)
        $ "|base_hack_defense=" $ Character.GetCharacterBaseStat(eStat_HackDefense)
        $ "|base_detection=" $ Character.GetCharacterBaseStat(eStat_DetectionRadius)
        $ "|base_crit=" $ Character.GetCharacterBaseStat(eStat_CritChance)
        $ "|can_take_cover=" $ Character.bCanTakeCover
        $ "|robotic=" $ Character.bIsRobotic
        $ "|tech_vulnerable=" $ Character.bWeakAgainstTechLikeRobot
        $ "|immune_types=" $ Safe(Immunities)
        $ "|threat_weight=" $ Weight $ "|target_threat=" $ TargetWeight
        $ "|capabilities=" $ Flags
        $ "|melee_counter_possible=" $ class'APX_EnemyKnowledge'.static.HasMeleeCounter(Enemy);
    Index = UnitIndex(Enemy.ObjectID);
    if (Units[Index].Knowledge != Fields)
    {
        Emit("enemy_knowledge", Fields);
        Units[Index].Knowledge = Fields;
    }
}

/** Record only changed Revival slots for this actor. A missing offer clears
 * its previous observations. No patient lookup or duplicate activation check.
 * Input is bounded by the decision-local observer and copied by value.
 */
function RecordRevivalChecks(int UnitID, const out array<string> Checks)
{
    local int Index, Slot;

    if (!bStarted || bFinished || bLimitReported || bRecordingEpochInvalid || UnitID <= 0)
        return;
    Index = Units.Find('UnitID', UnitID);
    if (Index == INDEX_NONE)
    {
        if (Checks.Length == 0)
            return;
        Index = UnitIndex(UnitID);
    }
    for (Slot = 0; Slot < Checks.Length && !bLimitReported; ++Slot)
    {
        if (Slot >= Units[Index].RevivalChecks.Length || Units[Index].RevivalChecks[Slot] != Checks[Slot])
            Marker("revival_evaluation", "unit=" $ UnitID @ Checks[Slot]);
    }
    Units[Index].RevivalChecks = Checks;
}

/** End this unit's chain once per failed observation. -1 means unknown,
 * zero means never observed. A confirmed empty list has a positive sequence.
 */
private function AvailabilityGap(int Index, string Cause)
{
    if (Units[Index].AbilityBatch == -1)
        return;
    Units[Index].AbilityBatch = -1;
    Units[Index].AbilityRows.Length = 0;
    Emit("ability_gap", "|unit=" $ Units[Index].UnitID $ "|reason=" $ Cause);
}

/** Encode ordered target slots and their additional refs, including a zero
 * primary for free aim. Read only the offer, never resolve targets in history.
 * An empty result means the offer cannot be represented within the limit.
 */
private function string AvailabilityTargets(const out AvailableAction Action)
{
    local AvailableTarget Target;
    local StateObjectReference Extra;
    local int References;
    local string IDs;

    if (Action.AvailableTargets.Length > 128)
        return "";
    References = Action.AvailableTargets.Length;
    IDs = "t";
    foreach Action.AvailableTargets(Target)
    {
        if (Target.PrimaryTarget.ObjectID < 0 || Target.AdditionalTargets.Length > 128 - References)
            return "";
        References += Target.AdditionalTargets.Length;
        IDs = IDs $ "/" $ Target.PrimaryTarget.ObjectID;
        foreach Target.AdditionalTargets(Extra)
        {
            if (Extra.ObjectID <= 0)
                return "";
            IDs = IDs $ "+" $ Extra.ObjectID;
        }
    }
    return IDs;
}

/** Collect only verified references from this unit's current inventory.
 * Missing rows in a partial snapshot never establish that an item was removed.
 */
private function string EquipmentFields(XComGameState_Unit UnitState, int Index)
{
    local XComGameState_Item Item;
    local int Slot, ItemID;
    local string Gear, TemplateName, Token;
    local bool bComplete;
    local array<int> Seen;

    Gear = "g";
    bComplete = UnitState.InventoryItems.Length <= 48;
    for (Slot = 0; Slot < Min(48, UnitState.InventoryItems.Length); ++Slot)
    {
        ItemID = UnitState.InventoryItems[Slot].ObjectID;
        if (ItemID <= 0 || Seen.Find(ItemID) != INDEX_NONE)
        {
            bComplete = false;
            continue;
        }
        Seen.AddItem(ItemID);
        Item = XComGameState_Item(RecordedHistory.GetGameStateForObjectID(ItemID));
        if (Item == none || Item.bRemoved || Item.ObjectID != ItemID || Item.InventorySlot == eInvSlot_Unknown)
        {
            bComplete = false;
            continue;
        }
        if (!class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped(Item.InventorySlot))
            continue;
        if (Item.OwnerStateObject.ObjectID != UnitState.ObjectID || Item.GetMyTemplate() == none
            || Item.GetMyTemplateName() == '')
        {
            bComplete = false;
            continue;
        }
        TemplateName = string(Item.GetMyTemplateName());
        Token = "/" $ ItemID $ ":" $ string(Item.InventorySlot) $ ":" $ int(Item.bMergedOut) $ ":" $ TemplateName;
        if (InStr(TemplateName, "/") != INDEX_NONE || InStr(TemplateName, ":") != INDEX_NONE
            || Safe(TemplateName) != TemplateName || Len(Gear) + Len(Token) > 600)
        {
            bComplete = false;
            continue;
        }
        Gear = Gear $ Token;
        // MergeAmmoAsNeeded retains the extra item but suppresses its independent offer.
        if (!Item.bMergedOut)
            Units[Index].EquippedIDs.AddItem(ItemID);
    }
    return "|complete=" $ bComplete $ "|gear=" $ Gear;
}

/** Refresh the verified set even when no new log record is needed. */
private function RecordEquipment(XComGameState_Unit UnitState, int Index)
{
    local string Fields;
    local int HistoryIndex;

    if (!bStarted || bFinished || bLimitReported || bRecordingEpochInvalid
        || UnitState == none || Index < 0 || Index >= Units.Length || Units[Index].UnitID != UnitState.ObjectID
        || UnitState.GetAssociatedPlayerID() != OwnerPlayerID || UnitState.GetTeam() != eTeam_XCom)
        return;
    Units[Index].EquippedIDs.Length = 0;
    HistoryIndex = INDEX_NONE;
    Fields = "";
    if (RecordedHistory != none && RecordedHistory == `XCOMHISTORY)
    {
        HistoryIndex = RecordedHistory.GetCurrentHistoryIndex();
        if (HistoryIndex >= 0 && RecordedHistory.GetGameStateForObjectID(UnitState.ObjectID) == UnitState)
            Fields = EquipmentFields(UnitState, Index);
        if (RecordedHistory != `XCOMHISTORY || RecordedHistory.GetCurrentHistoryIndex() != HistoryIndex)
            Fields = "";
    }
    if (Fields == "")
    {
        HistoryIndex = INDEX_NONE;
        Units[Index].EquippedIDs.Length = 0;
        Fields = "|complete=false|gear=g";
    }
    Units[Index].EquipmentHistory = HistoryIndex;
    if (Fields == Units[Index].EquipmentSnapshot)
        return;
    Emit("equipment", "|unit=" $ UnitState.ObjectID $ "|history=" $ HistoryIndex $ Fields $ "|sealed=1");
    if (!bLimitReported)
        Units[Index].EquipmentSnapshot = Fields;
}

/** Reject separator collisions before building the bounded item payload. */
private function bool FactToken(string Value)
{
    return Value != "" && Len(Value) <= 96 && Safe(Value) == Value
        && InStr(Value, "/") == INDEX_NONE && InStr(Value, ":") == INDEX_NONE;
}

/** Preserve the spread, extra-point probability, critical bonus and mitigation fields as declared. */
private static function string ItemDamage(WeaponDamageValue Damage)
{
    return string(Damage.Damage) $ ":" $ Damage.Spread $ ":" $ Damage.PlusOne
        $ ":" $ Damage.Crit $ ":" $ Damage.Pierce $ ":" $ Damage.Shred $ ":" $ Damage.Rupture;
}

/** Record installed names without invoking upgrade callbacks or populating the item's cache. */
private function string InstalledParts(XComGameState_Item Item)
{
    local X2ItemTemplateManager Manager;
    local X2WeaponUpgradeTemplate Upgrade;
    local array<name> Names;
    local name Part;
    local string Result;

    Names = Item.GetMyWeaponUpgradeTemplateNames();
    if (Names.Length > 16)
        return "?";
    Manager = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
    Result = "u";
    foreach Names(Part)
    {
        if (Part == '')
            continue;
        if (!FactToken(string(Part)))
            return "?";
        Result $= "/" $ Part;
        Upgrade = none;
        if (Manager != none)
            Upgrade = X2WeaponUpgradeTemplate(Manager.FindItemTemplate(Part));
        if (Upgrade == none || Upgrade.DataName != Part || !FactToken(string(Upgrade.BonusDamage.Tag)))
            Result $= ":?";
        else
            Result $= ":" $ Upgrade.AimBonus $ ":" $ Upgrade.CritBonus $ ":" $ Upgrade.ClipSizeBonus
                $ ":" $ Upgrade.FreeFireChance $ ":" $ Upgrade.NumFreeReloads $ ":" $ Upgrade.FreeKillChance
                $ ":" $ Upgrade.BonusDamage.Tag $ ":" $ ItemDamage(Upgrade.BonusDamage);
    }
    return Result;
}

/** Keep target predicates as declarations. Immunity and other conditions still require a real attack. */
private static function string AmmoPredicate(X2Condition Condition)
{
    local X2Condition_UnitProperty Property;

    if (Condition == none)
        return "any";
    if (Condition.Class != class'X2Condition_UnitProperty')
        return "?";
    Property = X2Condition_UnitProperty(Condition);
    return "unit" $ int(Property.ExcludeRobotic) $ int(Property.ExcludeOrganic)
        $ int(Property.IncludeWeakAgainstTechLikeRobot) $ int(Property.FailOnNonUnits);
}

/** Preserve distinct conditional alternatives, granted abilities and UI declarations.
 * Some rounds supply a passive ability instead of a damage modifier. */
private function string AmmoFields(X2AmmoTemplate Ammo)
{
    local int Index;
    local name AbilityName;
    local string Result;

    if (Ammo.DamageModifiers.Length > 8 || Ammo.Abilities.Length > 16 || Ammo.UIStatMarkups.Length > 8)
        return "|kind=ammo|modifiers=?";
    Result = "|kind=ammo|clip_delta=" $ Ammo.ModClipSize $ "|bypass_shields=" $ Ammo.bBypassShields $ "|modifiers=m";
    for (Index = 0; Index < Ammo.DamageModifiers.Length; ++Index)
    {
        if (!FactToken(string(Ammo.DamageModifiers[Index].DamageValue.DamageType)))
            return "|kind=ammo|modifiers=?";
        Result $= "/" $ AmmoPredicate(Ammo.DamageModifiers[Index].TargetCondition)
            $ ":" $ Ammo.DamageModifiers[Index].DamageValue.DamageType
            $ ":" $ ItemDamage(Ammo.DamageModifiers[Index].DamageValue);
    }
    Result $= "|grants=a";
    foreach Ammo.Abilities(AbilityName)
    {
        if (!FactToken(string(AbilityName)))
            return "|kind=ammo|modifiers=?";
        Result $= "/" $ AbilityName;
    }
    Result $= "|markup=s";
    for (Index = 0; Index < Ammo.UIStatMarkups.Length; ++Index)
    {
        Result $= "/" $ Ammo.UIStatMarkups[Index].StatType $ ":" $ Ammo.UIStatMarkups[Index].StatModifier;
    }
    return Result;
}

/** Report the actual PCS roll, before campaign bonuses and the Beta Strike HP multiplier. */
private static function string ImplantFields(XComGameState_Item Item)
{
    local int Index;
    local string Result;

    if (Item.StatBoosts.Length > 16)
        return "|kind=pcs|boosts=?";
    Result = "|kind=pcs|boosts=s";
    for (Index = 0; Index < Item.StatBoosts.Length; ++Index)
    {
        Result $= "/" $ Item.StatBoosts[Index].StatType $ ":" $ Item.StatBoosts[Index].Boost;
    }
    return Result;
}

/** Collect item facts only for a currently verified, equipped reference. */
private function string EquippedDetails(XComGameState_Item Item, int ItemID, int OwnerID)
{
    local X2WeaponTemplate Weapon;
    local X2AmmoTemplate Ammo;
    local string Fields, Identity;

    if (Item == none || Item.bRemoved || Item.bMergedOut || Item.ObjectID != ItemID
        || Item.OwnerStateObject.ObjectID != OwnerID || Item.GetMyTemplate() == none
        || !FactToken(string(Item.GetMyTemplateName())))
        return "";
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    Ammo = X2AmmoTemplate(Item.GetMyTemplate());
    Identity = "|item=" $ ItemID $ "|template=" $ Item.GetMyTemplateName();
    if (Item.InventorySlot == eInvSlot_CombatSim)
        Fields = ImplantFields(Item);
    else if (Ammo != none)
        Fields = AmmoFields(Ammo);
    else if (Weapon != none)
        Fields = "|kind=weapon|base_damage=" $ ItemDamage(Weapon.BaseDamage)
            $ "|aim=" $ Weapon.Aim $ "|crit=" $ Weapon.CritChance $ "|clip=" $ Weapon.iClipSize
            $ "|remaining=" $ Item.Ammo $ "|loaded=" $ Item.LoadedAmmo.ObjectID $ "|parts=" $ InstalledParts(Item);
    else
        return "";
    if (Len(Fields) > 560)
        Fields = "|kind=unavailable";
    return Identity $ Fields;
}

/** Reuse the current inventory validation. Emit changed items only after confirming
 * that the same history still owns the collection. Cleared slots cannot hide re-equipping. */
private function RecordItemDetails(XComGameState_Unit Subject, int Index)
{
    local int HistoryIndex, ItemID;
    local string Fields;
    local array<string> Readings;

    if (!bStarted || bFinished || bTerminalScoreWritten || bLimitReported || bRecordingEpochInvalid
        || RecordedHistory == none || RecordedHistory != `XCOMHISTORY || Subject == none
        || Index < 0 || Index >= Units.Length || Subject.ObjectID != Units[Index].UnitID
        || OwnerPlayerID <= 0 || Subject.GetAssociatedPlayerID() != OwnerPlayerID || Subject.GetTeam() != eTeam_XCom)
        return;
    HistoryIndex = Units[Index].EquipmentHistory;
    if (HistoryIndex < 0 || HistoryIndex != RecordedHistory.GetCurrentHistoryIndex()
        || RecordedHistory.GetGameStateForObjectID(Subject.ObjectID) != Subject || Units[Index].EquippedIDs.Length > 48)
    {
        Units[Index].ItemReadings.Length = 0;
        return;
    }
    foreach Units[Index].EquippedIDs(ItemID)
    {
        Fields = EquippedDetails(XComGameState_Item(RecordedHistory.GetGameStateForObjectID(ItemID)),
            ItemID, Subject.ObjectID);
        if (Fields != "")
            Readings.AddItem(Fields);
    }
    if (RecordedHistory != `XCOMHISTORY || HistoryIndex != RecordedHistory.GetCurrentHistoryIndex())
        return;
    foreach Readings(Fields)
    {
        if (Units[Index].ItemReadings.Find(Fields) == INDEX_NONE)
            Emit("item_details", "|unit=" $ Subject.ObjectID $ "|history=" $ HistoryIndex $ Fields $ "|sealed=1");
        if (bLimitReported)
            return;
    }
    Units[Index].ItemReadings = Readings;
}

/** 0 means no explicit reference. -1 means unresolved, never an item ID. */
private function string EquipmentSources(int Index, int HistoryIndex, XComGameState_Ability Ability)
{
    local int WeaponID, AmmoID;

    if (Ability.OwnerStateObject.ObjectID != Units[Index].UnitID)
        return "|source_weapon_id=-1|source_ammo_id=-1";
    WeaponID = Ability.SourceWeapon.ObjectID;
    AmmoID = Ability.SourceAmmo.ObjectID;
    if (WeaponID != 0 && (HistoryIndex != Units[Index].EquipmentHistory
        || Units[Index].EquippedIDs.Find(WeaponID) == INDEX_NONE))
        WeaponID = -1;
    if (AmmoID != 0 && (HistoryIndex != Units[Index].EquipmentHistory
        || Units[Index].EquippedIDs.Find(AmmoID) == INDEX_NONE))
        AmmoID = -1;
    // GetLoadedAmmoTemplate can match a type without identifying a specific grenade.
    if (AmmoID == 0 && Ability.GetMyTemplate() != none && Ability.GetMyTemplate().bUseLaunchedGrenadeEffects)
        AmmoID = -1;
    return "|source_weapon_id=" $ WeaponID $ "|source_ammo_id=" $ AmmoID;
}

/** Keep the result of an actual native slot check, including non-winners.
 * A rejection carries no target reference. Cache identical results within
 * one availability batch, never across soldiers or newly reported lists.
 */
function RecordCombatCheck(XComGameState_Unit Subject, XComGameState_Ability Ability, int HistoryIndex,
    int Slot, string Rejection, optional float Value = -10000.0)
{
    local int Index;
    local string Fields, Header;

    if (!bStarted || bFinished || bTerminalScoreWritten || bRecordingEpochInvalid || bLimitReported
        || Sequence + 2 >= DetailLimit() || Decision <= 0 || RecordedHistory == none || RecordedHistory != `XCOMHISTORY
        || HistoryIndex < 0 || RecordedHistory.GetCurrentHistoryIndex() != HistoryIndex
        || Subject == none || Subject.GetAssociatedPlayerID() != OwnerPlayerID || Subject.GetTeam() != eTeam_XCom
        || Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Subject.ObjectID
        || RecordedHistory.GetGameStateForObjectID(Subject.ObjectID) != Subject
        || RecordedHistory.GetGameStateForObjectID(Ability.ObjectID) != Ability)
        return;
    Index = Units.Find('UnitID', Subject.ObjectID);
    if (Index == INDEX_NONE || Units[Index].AbilityBatch <= 0 || Units[Index].EquipmentHistory != HistoryIndex)
        return;
    if (Units[Index].CheckBatch != Units[Index].AbilityBatch)
    {
        Units[Index].CheckBatch = Units[Index].AbilityBatch;
        Units[Index].CheckRows.Length = 0;
    }
    Fields = "|ability_id=" $ Ability.ObjectID $ "|slot=" $ Slot $ "|stage=" $ Rejection
        $ EquipmentSources(Index, HistoryIndex, Ability);
    if (Value > -1000.0)
        Fields $= "|gate=qualified|score=" $ Value;
    else
        Fields $= "|gate=" $ Rejection;
    if (Units[Index].CheckRows.Find(Fields) != INDEX_NONE || CombatCheckCount > 768)
        return;
    Header = "|unit=" $ Subject.ObjectID $ "|history=" $ HistoryIndex $ "|batch=" $ Units[Index].AbilityBatch;
    if (CombatCheckCount == 768)
    {
        Emit("combat_check_limit", Header $ "|sealed=1");
        ++CombatCheckCount;
        return;
    }
    Emit("combat_check", Header $ Fields $ "|sealed=1");
    if (!bLimitReported)
    {
        ++CombatCheckCount;
        Units[Index].CheckRows.AddItem(Fields);
    }
}

/** Link one free-aim scan to the owner's current availability batch.
 * The batch may have been emitted in an earlier decision if unchanged.
 * Revalidate the live objects and equipment frame without re-reading the
 * cache. An empty payload marks the local offer limit once per scan.
 */
function RecordGrenadeOffer(XComGameState_Unit UnitState, XComGameState_Ability Ability,
    int HistoryIndex, string PointFields)
{
    local int Index;
    local name AbilityName;
    local string Fields;

    if (!bStarted || bFinished || bLimitReported || bRecordingEpochInvalid || Decision <= 0
        || RecordedHistory == none || RecordedHistory != `XCOMHISTORY || HistoryIndex < 0
        || HistoryIndex != RecordedHistory.GetCurrentHistoryIndex()
        || UnitState == none || UnitState.GetAssociatedPlayerID() != OwnerPlayerID
        || UnitState.GetTeam() != eTeam_XCom || RecordedHistory.GetGameStateForObjectID(UnitState.ObjectID) != UnitState
        || Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID
        || RecordedHistory.GetGameStateForObjectID(Ability.ObjectID) != Ability)
        return;
    Index = Units.Find('UnitID', UnitState.ObjectID);
    if (Index == INDEX_NONE || Units[Index].AbilityBatch <= 0 || Units[Index].EquipmentHistory != HistoryIndex)
        return;
    AbilityName = Ability.GetMyTemplateName();
    if (AbilityName != 'ThrowGrenade' && AbilityName != 'LaunchGrenade')
        return;
    Fields = "|unit=" $ UnitState.ObjectID $ "|history=" $ HistoryIndex $ "|batch=" $ Units[Index].AbilityBatch;
    if (PointFields == "")
    {
        Emit("grenade_limit", Fields $ "|sealed=1");
        return;
    }
    Emit("grenade_offer", Fields $ "|ability_id=" $ Ability.ObjectID $ "|ability=" $ AbilityName
        $ EquipmentSources(Index, HistoryIndex, Ability) $ PointFields $ "|sealed=1");
}

/** One comparison key and wire payload for one native ability instance.
 * Include diagnostics even when availability and target count stay identical.
 */
private function string AvailabilityFields(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, const out AvailableAction Action, string IDs)
{
    return "|ability_id=" $ Ability.ObjectID $ "|ability=" $ Safe(string(Ability.GetMyTemplateName()))
        $ "|code=" $ Safe(string(Action.AvailableCode)) $ "|input=" $ Action.bInputTriggered
        $ "|freeaim=" $ Action.bFreeAim $ "|targets=" $ Action.AvailableTargets.Length
        $ "|target_index=" $ Action.AvailableTargetCurrIndex $ "|target_ids=" $ IDs
        $ "|handler=" $ AbilityHandler(UnitState, Ability.GetMyTemplateName(), Ability)
        $ class'APX_CombatPlanner'.static.DescribeStasisAvailability(UnitState, Ability)
        $ class'APX_CombatPlanner'.static.DescribeRevivalAvailability(UnitState, Ability);
}

/** An unchanged scan is silent, including after a checkpoint is due. */
private function bool SameAvailability(int Index, const out array<string> Rows)
{
    local int Slot;

    if (Units[Index].AbilityBatch <= 0 || Units[Index].AbilityRows.Length != Rows.Length)
        return false;
    for (Slot = 0; Slot < Rows.Length; ++Slot)
    {
        if (Units[Index].AbilityRows[Slot] != Rows[Slot])
            return false;
    }
    return true;
}

/** Publish a slot map followed immediately by one row per x in native order.
 * Numeric slots reuse a complete row from this unit's previous batch. Only
 * commit the next baseline after all details fit the ordinary record budget.
 */
private function WriteAvailability(int Index, int HistoryIndex, const out array<string> Rows)
{
    local int Slot, PriorSlot, PriorBatch, Batch;
    local array<int> Changed;
    local string SlotMap, ActorFields;

    if (SameAvailability(Index, Rows))
        return;
    PriorBatch = Max(0, Units[Index].AbilityBatch);
    if (Units[Index].AbilityDepth >= 31 || Rows.Length == 0)
        PriorBatch = 0;
    SlotMap = "s";
    for (Slot = 0; Slot < Rows.Length; ++Slot)
    {
        PriorSlot = INDEX_NONE;
        if (PriorBatch > 0)
        {
            if (Slot < Units[Index].AbilityRows.Length && Units[Index].AbilityRows[Slot] == Rows[Slot])
                PriorSlot = Slot;
            else
                PriorSlot = Units[Index].AbilityRows.Find(Rows[Slot]);
        }
        if (PriorSlot == INDEX_NONE)
        {
            Changed.AddItem(Slot);
            SlotMap = SlotMap $ ",x";
        }
        else
            SlotMap = SlotMap $ "," $ PriorSlot;
    }
    if (Changed.Length == Rows.Length)
        PriorBatch = 0;
    ActorFields = "|unit=" $ Units[Index].UnitID;
    Emit("ability_set", ActorFields $ "|history=" $ HistoryIndex $ "|base=" $ PriorBatch
        $ "|slots=" $ SlotMap $ "|sealed=1");
    Batch = Sequence;
    foreach Changed(Slot)
    {
        if (bLimitReported)
            return;
        Emit("ability", ActorFields $ "|batch=" $ Batch $ "|slot=" $ Slot $ Rows[Slot] $ "|sealed=1");
    }
    if (bLimitReported)
        return;
    Units[Index].AbilityBatch = Batch;
    Units[Index].AbilityRows = Rows;
    if (PriorBatch == 0)
        Units[Index].AbilityDepth = 0;
    else
        Units[Index].AbilityDepth += 1;
}

/** Called for an owned actor by Observe through RecordUnit in a validated
 * session. Never turn a failed, partial or stale cache into a removal.
 */
function RecordAvailability(XComGameState_Unit UnitState, int Index)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local XComGameState_Ability Ability;
    local int HistoryIndex;
    local array<int> Seen;
    local array<string> Rows;
    local string IDs, Detail;

    if (!bStarted || bFinished || bLimitReported || bRecordingEpochInvalid
        || UnitState == none || Index < 0 || Index >= Units.Length || Units[Index].UnitID != UnitState.ObjectID
        || UnitState.GetAssociatedPlayerID() != OwnerPlayerID || UnitState.GetTeam() != eTeam_XCom)
        return;
    // Stop only between complete batches. Invalidate once per unit so a
    // stale AA_Success cannot be joined to any subsequent action.
    if (MaxRecords >= 20000 && Sequence * 2 >= Clamp(MaxRecords, 100, 100000))
    {
        AvailabilityGap(Index, "diagnostic_budget");
        return;
    }
    if (RecordedHistory == none || `XCOMHISTORY != RecordedHistory || `TACTICALRULES == none)
    {
        AvailabilityGap(Index, "context");
        return;
    }
    HistoryIndex = RecordedHistory.GetCurrentHistoryIndex();
    if (!`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != UnitState.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex)
    {
        AvailabilityGap(Index, "cache");
        return;
    }
    if (Cache.AvailableActions.Length > 128)
    {
        AvailabilityGap(Index, "offer_limit");
        return;
    }
    foreach Cache.AvailableActions(Action)
    {
        if (Action.AbilityObjectRef.ObjectID <= 0 || Seen.Find(Action.AbilityObjectRef.ObjectID) != INDEX_NONE)
        {
            AvailabilityGap(Index, "instance");
            return;
        }
        Ability = XComGameState_Ability(RecordedHistory.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.ObjectID != Action.AbilityObjectRef.ObjectID)
        {
            AvailabilityGap(Index, "instance");
            return;
        }
        Seen.AddItem(Ability.ObjectID);
        IDs = AvailabilityTargets(Action);
        if (IDs == "")
        {
            AvailabilityGap(Index, "target_refs");
            return;
        }
        Detail = AvailabilityFields(UnitState, Ability, Action, IDs)
            $ EquipmentSources(Index, HistoryIndex, Ability);
        if (Len(Detail) > 672)
        {
            AvailabilityGap(Index, "row_limit");
            return;
        }
        Rows.AddItem(Detail);
    }
    if (`XCOMHISTORY != RecordedHistory || RecordedHistory.GetCurrentHistoryIndex() != HistoryIndex)
    {
        AvailabilityGap(Index, "history_changed");
        return;
    }
    WriteAvailability(Index, HistoryIndex, Rows);
}

/** Label the planner responsible for the cached native ability.
 * The label identifies the handler even when it rejects the current offer. */
function string AbilityHandler(XComGameState_Unit UnitState, name AbilityName,
    XComGameState_Ability Ability)
{
    if (class'APX_CombatPlanner'.static.GetActionReason(UnitState, AbilityName, Ability)
        != "outside_combat_allowlist")
        return "combat";
    if (AbilityName == 'StandardMove')
        return "movement";
    if (AbilityName == 'Loot')
        return "loot";
    if (AbilityName == 'ThrowGrenade' || AbilityName == 'LaunchGrenade')
        return "grenade";
    if (Ability != none && Ability.GetMyTemplate() != none
        && Ability.GetMyTemplate().TargetingMethod == class'X2TargetingMethod_MimicBeacon')
        return "decoy";
    if (AbilityName == 'Evac' || AbilityName == 'PlaceEvacZone')
        return "evacuation";
    if (class'APX_MissionPlanner'.static.IsObjectiveAbility(AbilityName)
        || AbilityName == 'Interact' || AbilityName == 'Interact_OpenChest'
        || AbilityName == 'Hack' || AbilityName == 'Hack_Chest'
        || AbilityName == 'Knockout' || AbilityName == 'CarryUnit')
        return "mission";
    return "unhandled";
}

// Diagnostic only: no relay ID is guessed and no target is submitted.
// Sample once each XCOM turn in the timed transmitter mission. BerserkerMP
// may have no valid ranged weapon: report actual native target availability.
function RecordSabotageRelayCandidates(int Turn)
{
    local XComGameState_Unit Soldier;
    local XComGameState_Destructible TargetObject;
    local XComGameState_Ability Ability;
    local GameRulesCache_Unit UnitCache;
    local AvailableAction Action;
    local AvailableTarget Target;
    local XComDestructibleActor Visualizer;
    local int UnitsScanned, UnitsChecked, ActionsChecked, TargetsChecked, ObjectsChecked, Shown;
    local string Fields;

    if (!IsRecordingMission() || RecordedMissionType != "SabotageTransmitter"
        || `TACTICALRULES == none
        || `XCOMHISTORY == none || `XWORLD == none)
        return;
    Emit("relay_scan", "|phase=begin|turn=" $ Turn
        $ "|scope=diagnostics_only|classification=unverified");
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Destructible', TargetObject)
    {
        if (++ObjectsChecked > 256 || Shown >= 20)
            break;
        if (TargetObject == none || TargetObject.bRemoved || TargetObject.Health <= 0
            || !TargetObject.IsTargetable(eTeam_XCom)
            || `XWORLD.IsTileOutOfRange(TargetObject.TileLocation))
            continue;
        Visualizer = XComDestructibleActor(`XCOMHISTORY.GetVisualizer(TargetObject.ObjectID));
        if (Visualizer != none && (Visualizer.bDeleteMe
            || Visualizer.ObjectID != TargetObject.ObjectID))
            Visualizer = none;
        Fields = "|turn=" $ Turn $ "|id=" $ TargetObject.ObjectID
            $ "|hp=" $ TargetObject.Health
            $ "|x=" $ TargetObject.TileLocation.X
            $ "|y=" $ TargetObject.TileLocation.Y
            $ "|z=" $ TargetObject.TileLocation.Z
            $ "|main_objective=" $ class'Helpers'.static.IsObjectiveTarget(TargetObject.ObjectID)
            $ "|actor=" $ Safe(string(Visualizer))
            $ "|type=unverified_destructible";
        if (Visualizer != none)
        {
            Fields $= "|actor_class=" $ Safe(string(Visualizer.Class))
                $ "|archetype=" $ Safe(PathName(Visualizer.ObjectArchetype));
            // Once-per-turn evidence for the melee relay guard, rather than
            // a per-candidate log flood. This is not a secondary-blast solver.
            if (class'APX_CombatPlanner'.static.IsTransmitterRelay(TargetObject))
                Fields $= "|damaged_events=" $ Visualizer.DamagedEvents.Length
                    $ "|destroyed_events=" $ Visualizer.DestroyedEvents.Length
                    $ "|annihilated_events=" $ Visualizer.AnnihilatedEvents.Length
                    $ "|radial_event_lists_clear="
                    $ class'APX_CombatPlanner'.static.RelayHasNoRadialEvent(TargetObject);
        }
        else
            Fields $= "|actor_class=unknown|archetype=unknown";
        Emit("relay_object_candidate", Fields);
        ++Shown;
    }
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)
    {
        if (++UnitsScanned > 256 || UnitsChecked >= 8
            || ActionsChecked >= 128 || TargetsChecked >= 192)
            break;
        if (Soldier == none || Soldier.bRemoved || Soldier.bRemovedFromPlay
            || !Soldier.IsAlive() || !Soldier.IsAbleToAct()
            || Soldier.GetTeam() != eTeam_XCom
            || Soldier.GetAssociatedPlayerID() != OwnerPlayerID)
            continue;
        ++UnitsChecked;
        if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), UnitCache))
            continue;
        foreach UnitCache.AvailableActions(Action)
        {
            if (++ActionsChecked > 128 || TargetsChecked >= 192)
                break;
            Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
                Action.AbilityObjectRef.ObjectID));
            if (Ability == none || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
                || class'APX_CombatPlanner'.default.AttackAbilities.Find(
                    Ability.GetMyTemplateName()) == INDEX_NONE)
                continue;
            foreach Action.AvailableTargets(Target)
            {
                if (++TargetsChecked > 192)
                    break;
                TargetObject = XComGameState_Destructible(
                    `XCOMHISTORY.GetGameStateForObjectID(Target.PrimaryTarget.ObjectID));
                if (TargetObject == none || TargetObject.bRemoved || TargetObject.Health <= 0)
                    continue;
                Emit("relay_action_target", "|turn=" $ Turn
                    $ "|unit=" $ Soldier.ObjectID
                    $ "|ability=" $ Ability.GetMyTemplateName()
                    $ "|code=" $ Action.AvailableCode
                    $ "|native_available=" $ (Action.AvailableCode == 'AA_Success')
                    $ "|target=" $ TargetObject.ObjectID
                    $ "|hp=" $ TargetObject.Health
                    $ "|main_objective=" $ class'Helpers'.static.IsObjectiveTarget(TargetObject.ObjectID)
                    $ "|hostile=" $ Soldier.TargetIsEnemy(TargetObject.ObjectID));
            }
        }
    }
    Emit("relay_scan", "|phase=end|turn=" $ Turn
        $ "|objects_scanned=" $ Min(ObjectsChecked, 256)
        $ "|objects_reported=" $ Shown
        $ "|units_scanned=" $ Min(UnitsScanned, 256)
        $ "|units=" $ UnitsChecked
        $ "|actions_checked=" $ Min(ActionsChecked, 128)
        $ "|targets_checked=" $ Min(TargetsChecked, 192));
}

// Read only the authorized stored target; future tactical use is unknown.
function RecordCurrentPatrolWaypoints(int Turn)
{
    local XComGameState_AIGroup Group;
    local XComGameState_Player LocalPlayer;
    local TTile TargetTile;
    local vector Midpoint;
    local int Seen, Waypoints, HostileMembers, MemberBudget, RemainingMemberChecks;

    if (!IsRecordingMission() || !class'APX_FullIntel'.default.EnableFullIntel
        || `XCOMHISTORY == none || `XWORLD == none || `TACTICALRULES == none
        || OwnerPlayerID != `TACTICALRULES.GetLocalClientPlayerObjectID())
        return;
    LocalPlayer = XComGameState_Player(`XCOMHISTORY.GetGameStateForObjectID(OwnerPlayerID));
    if (LocalPlayer == none || LocalPlayer.GetTeam() != eTeam_XCom)
        return;
    MemberBudget = Clamp(class'APX_PatrolKnowledge'.default.MaxMemberReferencesPerObservation, 1, 256);
    RemainingMemberChecks = MemberBudget;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_AIGroup', Group)
    {
        if (Seen >= Clamp(class'APX_PatrolKnowledge'.default.MaxGroupsPerObservation, 1, 48)
            || RemainingMemberChecks <= 0)
            break;
        ++Seen;
        if (!class'APX_PatrolKnowledge'.static.GetCurrentPatrolWaypoint(
            Group, OwnerPlayerID, TargetTile, Midpoint, HostileMembers,
            RemainingMemberChecks))
            continue;
        ++Waypoints;
        Emit("patrol_group", "|turn=" $ Turn
            $ "|group=" $ Group.ObjectID
            $ "|members=" $ HostileMembers
            $ "|target_x=" $ TargetTile.X
            $ "|target_y=" $ TargetTile.Y
            $ "|target_z=" $ TargetTile.Z
            $ "|mid_x=" $ Midpoint.X
            $ "|mid_y=" $ Midpoint.Y
            $ "|mid_z=" $ Midpoint.Z
            $ "|is_stored_current_target=true|target_usage=unknown"
            $ "|next_waypoint_unknown=true");
    }
    Emit("patrol_scan", "|turn=" $ Turn
        $ "|groups_checked=" $ Seen
        $ "|current_waypoints=" $ Waypoints
        $ "|member_refs_checked=" $ (MemberBudget - RemainingMemberChecks)
        $ "|member_budget_exhausted=" $ string(RemainingMemberChecks <= 0)
        $ "|future_route=unknown");
}

/** List the local living units holding standard rifle or pistol Overwatch reserves at one native frame. */
function bool CollectPatrolReserves(int HistoryIndex, out string Armed)
{
    local XComGameState_Unit Soldier;
    local int Checked;

    Armed = "";
    foreach RecordedHistory.IterateByClassType(class'XComGameState_Unit', Soldier,
        eReturnType_Reference, false, HistoryIndex)
    {
        if (++Checked > 256)
            return false;
        if (Soldier.GetAssociatedPlayerID() != OwnerPlayerID || Soldier.GetTeam() != eTeam_XCom
            || Soldier.bRemovedFromPlay
            || !Soldier.IsAlive())
            continue;
        if (Soldier.NumReserveActionPoints(class'X2CharacterTemplateManager'.default.OverwatchReserveActionPoint) <= 0
            && Soldier.NumReserveActionPoints(class'X2CharacterTemplateManager'.default.PistolOverwatchReserveActionPoint) <= 0)
            continue;
        if (Armed != "")
            Armed $= ",";
        Armed $= string(Soldier.ObjectID);
    }
    return true;
}

/** Log a patrol-specific order after acceptance; its history index precedes native dispatch. */
function RecordPatrolArm(int GroupID, int SourceID, name AbilityName, int Turn, int HistoryIndex)
{
    if (GroupID <= 0 || SourceID <= 0 || Turn < 0 || !IsRecordingMission())
        return;
    Emit("patrol_arm", "|group=" $ GroupID $ "|source=" $ SourceID $ "|ability=" $ string(AbilityName)
        $ "|turn=" $ Turn $ "|history=" $ HistoryIndex);
}

/** Record the historical squad reserves at an accepted opener or confirmed wait, including unavailable rosters. */
function RecordPatrolWindow(int GroupID, int Turn, int HistoryIndex, name Kind)
{
    local string Armed;
    local bool bComplete;

    if (GroupID <= 0 || Turn < 0 || !IsRecordingMission())
        return;
    if (HistoryIndex >= RecordingStartHistory && HistoryIndex <= RecordedHistory.GetCurrentHistoryIndex()
        && RecordedHistory.GetGameStateFromHistory(HistoryIndex) != none && TurnAtHistory(HistoryIndex) == Turn)
        bComplete = CollectPatrolReserves(HistoryIndex, Armed);
    if (Armed == "")
        Armed = "none";
    Emit("patrol_window", "|group=" $ GroupID $ "|turn=" $ Turn $ "|history=" $ HistoryIndex
        $ "|kind=" $ string(Kind) $ "|armed=" $ Armed $ "|complete=" $ string(bComplete));
    LastPatrolWindowTurn = Turn;
}

/** Emit a watermark only when the result reader has passed an observed patrol window's native player turn. */
function RecordPatrolDrain()
{
    local int DrainedTurn;

    if (LastPatrolWindowTurn < 0)
        return;
    DrainedTurn = TurnAtHistory(HistoryCursor);
    if (DrainedTurn <= LastPatrolWindowTurn)
        return;
    Emit("patrol_drain", "|turn=" $ DrainedTurn $ "|history=" $ HistoryCursor);
    LastPatrolWindowTurn = INDEX_NONE;
}

/** Send changed public Blazing Pinions observations through the detail budget. */
private function RecordPinionsObservation(const out array<StateObjectReference> VisibleEnemies)
{
    local array<string> Reports;
    local string Report;

    if (bLimitReported)
        return;
    if (PinionsKnowledge == none)
        PinionsKnowledge = new(self) class'APX_PinionsKnowledge';
    PinionsKnowledge.Observe(OwnerPlayerID, HistoryCursor, VisibleEnemies, Reports);
    foreach Reports(Report)
        Emit("pinions_field", "|history=" $ RecordedHistory.GetCurrentHistoryIndex() $ Report);
}

/** Record public witness movement and linked detonations in the normal detail budget. */
private function RecordPsiBombFrame(XComGameState Frame, int BeforeIndex)
{
    local array<string> Moves, Outcomes;
    local string Report, Clock;

    PsiBombWitness.ObserveRecordedDetonationFrame(OwnerPlayerID, RecordedHistory, Frame,
        BeforeIndex, LastPsiGap, Moves, Outcomes);
    if (Moves.Length == 0 && Outcomes.Length == 0)
        return;
    Clock = "|history=" $ Frame.HistoryIndex $ "|turn=" $ TurnAtHistory(Frame.HistoryIndex);
    foreach Moves(Report)
        Emit("psi_bomb_move", Clock $ Report);
    foreach Outcomes(Report)
        Emit("psi_bomb_result", Clock $ Report);
}

/** Read stable past losses before current roster statistics, then collect detailed results. */
function Observe(string Phase)
{
    local XComGameState_Unit UnitState;
    local XComGameState_Player PlayerState;
    local array<StateObjectReference> VisibleEnemies;
    local array<StateObjectReference> DetonationProbeUnits;
    local array<int> VisibleIDs;
    local StateObjectReference EnemyRef;
    local string PhaseState, DelayedFieldDiagnostic, PsiWitnessReport;
    local int Index, PhaseHistoryIndex, DelayedSourcesRead, DelayedPreviewQueries;

    if (bDamageLimitReached || !IsRecordingMission(true))
        return;
    // Historical pairs must precede the live HP snapshot to avoid counting the same drop twice.
    ReconcileMissionDeltas(ConfirmedFrame);
    if (!bLimitReported)
        RecordGameScore(Phase);
    if (bLimitReported)
    {
        RecordResults();
        return;
    }
    PlayerState = XComGameState_Player(`XCOMHISTORY.GetGameStateForObjectID(OwnerPlayerID));
    PhaseState = "|phase=" $ Safe(Phase);
    if (PlayerState != none)
    {
        PhaseState $= "|turn=" $ PlayerState.PlayerTurnCount;
        if (class'APX_FullIntel'.default.EnableFullIntel
            && PlayerState.PlayerTurnCount != LastPatrolObservationTurn)
        {
            LastPatrolObservationTurn = PlayerState.PlayerTurnCount;
            RecordCurrentPatrolWaypoints(LastPatrolObservationTurn);
        }
        if (RecordedMissionType == "SabotageTransmitter"
            && PlayerState.PlayerTurnCount != LastRelayScanTurn)
        {
            LastRelayScanTurn = PlayerState.PlayerTurnCount;
            RecordSabotageRelayCandidates(LastRelayScanTurn);
        }
    }
    if (`TACTICALRULES != none)
        PhaseState $= "|active_team=" $ string(`TACTICALRULES.GetUnitActionTeam());
    if (PhaseState != LastPhase)
    {
        // Both the record and the rescue reader use the same history epoch.
        PhaseHistoryIndex = RecordedHistory.GetCurrentHistoryIndex();
        Emit("phase", PhaseState $ "|history=" $ PhaseHistoryIndex
            $ "|history_drained=" $ HistoryCursor
            $ class'APX_CivilianRescueKnowledge'.static.DescribeRescuePressure(
                RecordedHistory, PhaseHistoryIndex));
        LastPhase = PhaseState;
    }
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', UnitState)
    {
        if (bLimitReported)
            break;
        if (UnitState.GetAssociatedPlayerID() == OwnerPlayerID
            && UnitState.GetTeam() == eTeam_XCom)
        {
            RecordUnit(UnitState, true, false);
            if (DetonationProbeUnits.Length < 8 && UnitState.IsAlive()
                && !UnitState.bRemovedFromPlay && UnitState.GetMyTemplate() != none
                && !UnitState.GetMyTemplate().bIsCosmetic)
                DetonationProbeUnits.AddItem(UnitState.GetReference());
        }
    }
    if (bLimitReported)
    {
        RecordResults();
        return;
    }
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
        OwnerPlayerID, VisibleEnemies);
    DelayedPreviewQueries = 2; // Shared across witnessed active fields in this observation.
    if (PsiBombWitness == none)
        PsiBombWitness = new(self) class'APX_HazardKnowledge';
    foreach VisibleEnemies(EnemyRef)
    {
        if (bLimitReported)
            break;
        UnitState = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (UnitState == none || UnitState.GetMyTemplate().bIsCosmetic)
            continue;
        VisibleIDs.AddItem(UnitState.ObjectID);
        // One bounded current read per visible source, no additional record.
        DelayedFieldDiagnostic = "|pending_detonation=unknown_budget";
        if (DelayedSourcesRead < 32)
        {
            ++DelayedSourcesRead;
            PsiWitnessReport = "";
            DelayedFieldDiagnostic = class'APX_HazardKnowledge'.static.DescribePendingDetonation(
                OwnerPlayerID, UnitState, DelayedPreviewQueries, DetonationProbeUnits, PsiBombWitness, PsiWitnessReport);
            if (PsiWitnessReport != "")
                Emit("psi_bomb_mark", "|history=" $ RecordedHistory.GetCurrentHistoryIndex() $ PsiWitnessReport);
        }
        RecordUnit(UnitState, false, PreviousVisibleIDs.Find(UnitState.ObjectID) == INDEX_NONE,
            DelayedFieldDiagnostic);
        RecordVisibleEnemyScoreRule(UnitState);
        RecordEnemyKnowledge(UnitState);
    }
    for (Index = 0; Index < PreviousVisibleIDs.Length; ++Index)
    {
        if (VisibleIDs.Find(PreviousVisibleIDs[Index]) == INDEX_NONE)
            Emit("visibility_lost", "|id=" $ PreviousVisibleIDs[Index]);
    }
    PreviousVisibleIDs = VisibleIDs;
    RecordResults();
    if (bLimitReported)
        return;
    RecordPinionsObservation(VisibleEnemies);
    RecordPatrolDrain();
}

function bool IsOwnUnitAt(int ObjectID, int HistoryIndex)
{
    local XComGameState_Unit UnitState;
    UnitState = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        ObjectID, eReturnType_Reference, HistoryIndex));
    return UnitState != none && UnitState.GetAssociatedPlayerID() == OwnerPlayerID;
}

// Never pass -1 to the history getter as a previous frame: native -1 means
// CURRENT. The recorder's validated mission start is also a hard boundary.
static function int ResultPreviousHistoryIndex(int ResultHistoryIndex, int StartStateIndex)
{
    if (StartStateIndex < 0 || ResultHistoryIndex <= 0)
        return -1;
    if (ResultHistoryIndex <= StartStateIndex)
        return -1;
    return ResultHistoryIndex - 1;
}

static function bool ResultInvolvesLocalUnit(bool bOwnSourceAfter,
    bool bOwnSourceBefore, bool bOwnTargetEither)
{
    return bOwnSourceAfter || bOwnSourceBefore || bOwnTargetEither;
}

function bool IsOwnUnitAcrossResult(int ObjectID, int ResultHistoryIndex,
    int BeforeHistoryIndex)
{
    if (ObjectID <= 0 || ResultHistoryIndex < 0 || `XCOMHISTORY == none)
        return false;
    if (IsOwnUnitAt(ObjectID, ResultHistoryIndex))
        return true;
    return BeforeHistoryIndex >= 0
        && BeforeHistoryIndex >= RecordedStartStateIndex
        && BeforeHistoryIndex < ResultHistoryIndex
        && IsOwnUnitAt(ObjectID, BeforeHistoryIndex);
}

/**
 * Classify the observed one-point stock shot cost in consecutive friendly states.
 * Return 1 for the expected Overwatch reserve, 2 for a pistol's Return Fire
 * point, and 0 when a refund, simultaneous changes or absent deltas are ambiguous.
 */
static function int ClassifyReserveChange(int BeforeOW, int AfterOW, int BeforeReturn, int AfterReturn)
{
    if (BeforeOW - AfterOW == 1 && BeforeReturn == AfterReturn)
        return 1;
    if (BeforeOW == AfterOW && BeforeReturn - AfterReturn == 1)
        return 2;
    return 0;
}

/** Identify the point type actually spent by the shot; inspect only the local shooter's states. */
function string ShotReserveSpent(name AbilityName, int SourceID, int BeforeIndex, int ResultIndex)
{
    local XComGameState_Unit BeforeUnit, AfterUnit;
    local name ReserveType;
    local int BeforeReturn, AfterReturn, Evidence;

    BeforeUnit = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
        SourceID, eReturnType_Reference, BeforeIndex));
    AfterUnit = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
        SourceID, eReturnType_Reference, ResultIndex));
    if (BeforeUnit == none || AfterUnit == none
        || BeforeUnit.GetAssociatedPlayerID() != OwnerPlayerID || AfterUnit.GetAssociatedPlayerID() != OwnerPlayerID)
        return "unknown";
    ReserveType = class'X2CharacterTemplateManager'.default.OverwatchReserveActionPoint;
    if (AbilityName == 'PistolOverwatchShot')
    {
        ReserveType = class'X2CharacterTemplateManager'.default.PistolOverwatchReserveActionPoint;
        BeforeReturn = BeforeUnit.NumReserveActionPoints(class'X2CharacterTemplateManager'.default.ReturnFireActionPoint);
        AfterReturn = AfterUnit.NumReserveActionPoints(class'X2CharacterTemplateManager'.default.ReturnFireActionPoint);
    }
    Evidence = ClassifyReserveChange(BeforeUnit.NumReserveActionPoints(ReserveType),
        AfterUnit.NumReserveActionPoints(ReserveType), BeforeReturn, AfterReturn);
    if (Evidence == 1)
        return "spent";
    if (Evidence == 2)
        return "other";
    return "unknown";
}

/** Confirm that the complete old roster died and no new members appeared in the result state. */
function bool IsPatrolEliminated(XComGameState_AIGroup BeforeGroup, int ResultIndex)
{
    local XComGameState_AIGroup AfterGroup;
    local XComGameState_Unit Member;
    local StateObjectReference Ref;

    AfterGroup = XComGameState_AIGroup(RecordedHistory.GetGameStateForObjectID(
        BeforeGroup.ObjectID, eReturnType_Reference, ResultIndex));
    if (AfterGroup == none || AfterGroup.m_arrMembers.Length > 24)
        return false;
    foreach AfterGroup.m_arrMembers(Ref)
        if (BeforeGroup.m_arrMembers.Find('ObjectID', Ref.ObjectID) == INDEX_NONE)
            return false;
    foreach BeforeGroup.m_arrMembers(Ref)
    {
        Member = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, ResultIndex));
        if (Member == none || !Member.IsDead())
            return false;
    }
    return true;
}

/** Report the visible primary target's group, or only its verified extinction for other friendly actions. */
function string ReactionGroupField(int TargetID, int BeforeIndex, int ResultIndex, optional bool bOnlyElimination)
{
    local XComGameState_Unit Target, AfterTarget;
    local XComGameState_AIGroup Group;

    if (TargetID <= 0)
        return bOnlyElimination ? "" : "|target_group=0";
    AfterTarget = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
        TargetID, eReturnType_Reference, ResultIndex));
    if (bOnlyElimination && (AfterTarget == none || !AfterTarget.IsDead()))
        return "";
    Target = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
        TargetID, eReturnType_Reference, BeforeIndex));
    if (Target == none || Target.GetAssociatedPlayerID() == OwnerPlayerID || Target.GroupMembershipID <= 0)
        return bOnlyElimination ? "" : "|target_group=0";
    Group = XComGameState_AIGroup(RecordedHistory.GetGameStateForObjectID(
        Target.GroupMembershipID, eReturnType_Reference, BeforeIndex));
    if (Group == none || Group.bRemoved || Group.m_arrMembers.Length > 24
        || Group.m_arrMembers.Find('ObjectID', TargetID) == INDEX_NONE)
        return bOnlyElimination ? "" : "|target_group=0";
    if (Target.IsAlive() && AfterTarget != none && AfterTarget.IsDead()
        && IsPatrolEliminated(Group, ResultIndex))
        return "|target_group=" $ Group.ObjectID $ "|patrol_targets_remaining=0";
    if (bOnlyElimination)
        return "";
    return "|target_group=" $ Group.ObjectID;
}

/** Report resolved friendly reaction costs and any observed final direct-target kill in full-intel mode. */
function string PatrolReactionFields(bool bOwnAction, name AbilityName, int SourceID, int TargetID,
    int BeforeIndex, int ResultIndex)
{
    local bool bStockReaction;

    if (!bOwnAction || !class'APX_FullIntel'.default.EnableFullIntel)
        return "";
    bStockReaction = AbilityName == 'OverwatchShot' || AbilityName == 'PistolOverwatchShot'
        || AbilityName == 'LongWatchShot';
    if ((!bStockReaction && TargetID <= 0) || BeforeIndex < 0 || BeforeIndex < RecordedStartStateIndex
        || BeforeIndex + 1 != ResultIndex || RecordedHistory.GetGameStateFromHistory(BeforeIndex) == none)
        return bStockReaction ? "|target_group=0|ow_reserve=unknown" : "";
    if (!bStockReaction)
        return ReactionGroupField(TargetID, BeforeIndex, ResultIndex, true);
    return ReactionGroupField(TargetID, BeforeIndex, ResultIndex) $ "|ow_reserve="
        $ ShotReserveSpent(AbilityName, SourceID, BeforeIndex, ResultIndex);
}

/** Join native damage with the existing ability report by exact frame and target. */
private static function string DamageGroupKey(int HistoryIndex, int TargetID)
{
    return string(HistoryIndex) $ ":" $ TargetID;
}

/** Keep generalized injury types even when the perpetrator or ability is hidden. */
private static function bool IsPublicDamageType(name DamageType)
{
    return DamageType == 'Poison' || DamageType == 'Acid' || DamageType == 'Fire'
        || DamageType == 'Bleeding' || DamageType == 'Falling' || DamageType == 'Explosion'
        || DamageType == 'NonFlammableExplosion' || DamageType == 'Psi' || DamageType == 'Melee'
        || DamageType == 'Electrical' || DamageType == 'Knockback'
        || DamageType == 'DefaultProjectile' || DamageType == 'Projectile_Conventional';
}

/** Format types from the victim's result. Custom or source-specific names
 * require the same disclosure as the ability itself. */
private function string NativeDamageTypes(const out array<name> Types, bool bSourceDisclosed)
{
    local int Index;
    local string Names;
    local bool bRedacted;

    for (Index = 0; Index < Min(Types.Length, 16); ++Index)
    {
        if (!bSourceDisclosed && !IsPublicDamageType(Types[Index]))
        {
            bRedacted = true;
            continue;
        }
        if (Names != "")
            Names $= ",";
        Names $= Repl(Safe(string(Types[Index])), ",", "/");
    }
    return "|damage_types=" $ Names $ "|damage_types_redacted=" $ bRedacted
        $ "|damage_types_truncated=" $ (Types.Length > 16);
}

/** Prove that the damage came from a child of the exact effect being ticked.
 * Stock tick data copies the original application, changing the child index. */
private static function bool MatchesTickDamage(const out EffectAppliedData Hit,
    const out EffectAppliedData Applied, int TargetID)
{
    return Hit.TargetStateObjectRef.ObjectID == TargetID && Applied.TargetStateObjectRef.ObjectID == TargetID
        && Hit.SourceStateObjectRef.ObjectID == Applied.SourceStateObjectRef.ObjectID
        && Hit.AbilityStateObjectRef.ObjectID == Applied.AbilityStateObjectRef.ObjectID
        && Hit.ItemStateObjectRef.ObjectID == Applied.ItemStateObjectRef.ObjectID
        && Hit.EffectRef.SourceTemplateName != '' && Hit.EffectRef.SourceTemplateName == Applied.EffectRef.SourceTemplateName
        && Hit.EffectRef.LookupType == Applied.EffectRef.LookupType
        && Hit.EffectRef.TemplateEffectLookupArrayIndex == Applied.EffectRef.TemplateEffectLookupArrayIndex;
}

/** Format publicly observable status evidence without exposing a hidden caster or template.
 * A last tick can remove its own effect, so use the effect object in the committed frame. */
private function string TickedDamageStatusFields(const out DamageResult Damage, int TargetID, bool bSourceDisclosed)
{
    local XComGameStateContext_TickEffect TickContext;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent Status;
    local name StatusName;
    local int Slot;

    TickContext = XComGameStateContext_TickEffect(Damage.Context);
    EffectState = TickedEffectInFrame(TickContext);
    if (EffectState == none || !MatchesTickDamage(Damage.SourceEffect, EffectState.ApplyEffectParameters, TargetID))
        return "";
    Slot = Damage.SourceEffect.EffectRef.ApplyOnTickIndex;
    if (Slot < 0 || Slot >= TickContext.arrTickSuccess.Length || TickContext.arrTickSuccess[Slot] != 'AA_Success')
        return "";
    Status = EffectState.GetX2Effect();
    if (Status == none || Slot >= Status.ApplyOnTick.Length || Status.ApplyOnTick[Slot] == none
        || !Status.ApplyOnTick[Slot].bAppliesDamage)
        return "";
    StatusName = Status.EffectName;
    if (StatusName == '' || (!bSourceDisclosed && StatusName != class'X2StatusEffects'.default.PoisonedName
        && StatusName != class'X2StatusEffects'.default.BurningName && StatusName != class'X2StatusEffects'.default.AcidBurningName))
        return "";
    return "|tick_status=" $ Safe(string(StatusName)) $ "|tick_effect_id=" $ TickContext.TickedEffect.ObjectID;
}

/** Resolve the exact native effect object revised by the tick, even when it expires. */
private static function XComGameState_Effect TickedEffectInFrame(XComGameStateContext_TickEffect TickContext)
{
    if (TickContext == none || TickContext.AssociatedState == none || TickContext.TickedEffect.ObjectID <= 0)
        return none;
    return XComGameState_Effect(TickContext.AssociatedState.GetGameStateForObjectID(TickContext.TickedEffect.ObjectID));
}

/** Record an observed exchange with the local player's controller, never
 * the cause of the exchange or eligibility to issue orders. */
private function RecordOwnershipChange(XComGameState_Unit BeforeUnit, XComGameState_Unit Target, int HistoryIndex)
{
    local int OldOwner, NewOwner;

    if (!class'APX_FullIntel'.default.EnableFullIntel || bLimitReported || bTerminalScoreWritten
        || BeforeUnit == none || Target == none || Target.ObjectID <= 0 || BeforeUnit.ObjectID != Target.ObjectID)
        return;
    OldOwner = BeforeUnit.GetAssociatedPlayerID();
    NewOwner = Target.GetAssociatedPlayerID();
    if (OldOwner <= 0 || NewOwner <= 0 || OldOwner == NewOwner
        || (OldOwner != OwnerPlayerID && NewOwner != OwnerPlayerID)
        || !BeforeUnit.IsAlive() || !Target.IsAlive() || BeforeUnit.bRemovedFromPlay || Target.bRemovedFromPlay)
        return;
    Emit("unit_control", "|history=" $ HistoryIndex $ "|turn=" $ TurnAtHistory(HistoryIndex)
        $ "|unit=" $ Target.ObjectID $ "|owner_before=" $ OldOwner $ "|owner_after=" $ NewOwner
        $ "|mind_controlled_before=" $ BeforeUnit.IsMindControlled()
        $ "|mind_controlled_after=" $ Target.IsMindControlled());
}

/** Require the same living enemy on both sides of the committed frame.
 * Report only a net HP increase at a stable maximum, never a forecast. */
private function bool EnemyHealthIncreased(XComGameState_Unit BeforeUnit, XComGameState_Unit Target)
{
    return BeforeUnit != none && Target != none && Target.ObjectID > 0 && BeforeUnit.ObjectID == Target.ObjectID
        && Target.GetAssociatedPlayerID() > 0 && Target.GetAssociatedPlayerID() != OwnerPlayerID
        && BeforeUnit.GetAssociatedPlayerID() == Target.GetAssociatedPlayerID()
        && (Target.GetTeam() == eTeam_Alien || Target.GetTeam() == eTeam_TheLost)
        && BeforeUnit.GetTeam() == Target.GetTeam() && !BeforeUnit.IsMindControlled() && !Target.IsMindControlled()
        && BeforeUnit.IsAlive() && Target.IsAlive() && !BeforeUnit.bRemovedFromPlay && !Target.bRemovedFromPlay
        && BeforeUnit.GetCurrentStat(eStat_HP) > 0 && Target.GetCurrentStat(eStat_HP) > BeforeUnit.GetCurrentStat(eStat_HP)
        && BeforeUnit.GetMaxStat(eStat_HP) == Target.GetMaxStat(eStat_HP)
        && Target.GetCurrentStat(eStat_HP) <= Target.GetMaxStat(eStat_HP);
}

/** Read the tick's own committed effect and its original source. Ordinary detail
 * output only, with no visibility override, effect invocation or damage reserve. */
private function RecordEnemyRegeneration(XComGameState_Unit BeforeUnit, XComGameState_Unit Target,
    XComGameStateContext_TickEffect TickContext, int HistoryIndex)
{
    local XComGameState_Effect EffectState;
    local X2Effect_Regeneration Regen;

    if (!class'APX_FullIntel'.default.EnableFullIntel || bLimitReported || bTerminalScoreWritten
        || TickContext == none || TickContext.InterruptionStatus == eInterruptionStatus_Interrupt
        || TickContext.AssociatedState == none || TickContext.AssociatedState.HistoryIndex != HistoryIndex
        || !EnemyHealthIncreased(BeforeUnit, Target))
        return;
    EffectState = TickedEffectInFrame(TickContext);
    if (EffectState == none || EffectState.ObjectID != TickContext.TickedEffect.ObjectID
        || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Target.ObjectID
        || EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID <= 0)
        return;
    Regen = X2Effect_Regeneration(EffectState.GetX2Effect());
    if (Regen == none || Regen.Class != class'X2Effect_Regeneration' || Regen.HealAmount <= 0
        || Target.GetCurrentStat(eStat_HP) - BeforeUnit.GetCurrentStat(eStat_HP) > Regen.HealAmount)
        return;
    Emit("enemy_regeneration", "|history=" $ HistoryIndex $ "|turn=" $ TurnAtHistory(HistoryIndex)
        $ "|target=" $ Target.ObjectID $ "|target_scope=enemy|source=" $ EffectState.ApplyEffectParameters.SourceStateObjectRef.ObjectID
        $ "|tick_effect_id=" $ EffectState.ObjectID $ "|tick_class=X2Effect_Regeneration|nominal_hp=" $ Regen.HealAmount
        $ "|max_hp=" $ Target.GetMaxStat(eStat_HP) $ ObservedTargetHealthFields(BeforeUnit, Target));
}

/** Observe stock terminal bleeding separately from hits, which log via TakeDamage.
 * Require adjacent friendly states and the expired native instance in this frame. */
private function RecordBleedoutDeath(XComGameState_Unit Target, XComGameState_Unit BeforeUnit,
    XComGameStateContext_TickEffect TickContext, int HistoryIndex)
{
    local XComGameState_Effect EffectState;

    if (BeforeUnit == none || !BeforeUnit.IsBleedingOut() || !BeforeUnit.IsAlive()
        || Target.IsBleedingOut() || Target.IsAlive() || Target.GetCurrentStat(eStat_HP) != 0)
        return;
    EffectState = TickedEffectInFrame(TickContext);
    if (EffectState == none || !EffectState.bRemoved || EffectState.iTurnsRemaining != 0
        || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Target.ObjectID
        || X2Effect_BleedingOut(EffectState.GetX2Effect()) == none)
        return;
    EmitDamage("bleedout_death", HistoryIndex, "|history=" $ HistoryIndex $ "|turn=" $ TurnAtHistory(HistoryIndex)
        $ "|target=" $ Target.ObjectID $ "|target_scope=friendly|damage_group=" $ DamageGroupKey(HistoryIndex, Target.ObjectID)
        $ "|bleedout_effect_id=" $ TickContext.TickedEffect.ObjectID $ ObservedTargetHealthFields(BeforeUnit, Target));
}

/** Compare a native hit with a unit-affecting blast in its committed area frame.
 * Prefer a direct event reference, then an immediate object reference. Exact
 * recipient evidence is usable only for a sole compatible event and hit. */
private static function int EnvironmentReferenceStrength(const out DamageResult Damage,
    XComGameState_EnvironmentDamage EventState, int TargetID, bool bSingleHit)
{
    local int SourceID;

    SourceID = Damage.SourceEffect.SourceStateObjectRef.ObjectID;
    if (SourceID > 0 && SourceID == EventState.ObjectID)
        return 3;
    if (SourceID > 0 && SourceID == EventState.DamageSource.ObjectID)
        return 2;
    if (bSingleHit && EventState.DamageTarget.ObjectID == TargetID
        && (SourceID == 0 || SourceID == EventState.DamageCause.ObjectID)
        && EventState.DamageTypeTemplateName != '' && Damage.DamageTypes.Find(EventState.DamageTypeTemplateName) != INDEX_NONE)
        return 1;
    return 0;
}

/** Check historic gameplay visibility of a destructible without using full intel.
 * The preceding committed frame is useful when an explosion removes visibility. */
private function bool ObservedEnvironmentObject(int ObjectID, int HistoryIndex)
{
    local X2GameRulesetVisibilityManager VisibilityMgr;
    local array<StateObjectReference> Viewers;
    local int FrameIndex, ViewerIndex;

    VisibilityMgr = class'X2TacticalVisibilityHelpers'.static.GetVisibilityMgr();
    if (VisibilityMgr == none)
        return false;
    for (FrameIndex = HistoryIndex; FrameIndex >= Max(RecordingStartHistory, HistoryIndex - 1); --FrameIndex)
    {
        if (RecordedHistory.GetGameStateFromHistory(FrameIndex) == none
            || XComGameState_Destructible(RecordedHistory.GetGameStateForObjectID(
                ObjectID, eReturnType_Reference, FrameIndex)) == none)
            continue;
        Viewers.Length = 0;
        VisibilityMgr.GetAllViewersOfTarget(ObjectID, Viewers, class'XComGameState_Unit', FrameIndex,
            class'X2TacticalVisibilityHelpers'.default.GameplayVisibleFilter);
        for (ViewerIndex = 0; ViewerIndex < Min(Viewers.Length, 64); ++ViewerIndex)
        {
            if (IsOwnUnitAt(Viewers[ViewerIndex].ObjectID, FrameIndex))
                return true;
        }
    }
    return false;
}

/** Disclose the initiating unit only when owned or visible in the hit frame. */
private function string EnvironmentCauseFields(int CauseID, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies)
{
    if (CauseID <= 0)
        return "|environment_cause_scope=unattributed";
    if (IsOwnUnitAt(CauseID, HistoryIndex))
        return "|environment_cause_scope=friendly|environment_cause=" $ CauseID;
    if (VisibleEnemies.Find('ObjectID', CauseID) != INDEX_NONE)
        return "|environment_cause_scope=visible_enemy|environment_cause=" $ CauseID;
    return "|environment_cause_scope=unseen_other";
}

/** Follow only the submitted parent of the exact blast. Do not search nearby
 * actions or visualization blocks. All intervening states must still exist.
 */
private function XComGameState EnvironmentParent(XComGameState Blast)
{
    local XComGameState Parent, Frame;
    local int Index;

    Parent = Blast.ParentGameState;
    if (Parent == none || Parent.HistoryIndex <= 0 || Parent.HistoryIndex <= RecordingStartHistory
        || Parent.HistoryIndex >= Blast.HistoryIndex || Blast.HistoryIndex - Parent.HistoryIndex > 8
        || RecordedStartFrame == none || RecordedStartStateIndex < 0
        || RecordedHistory.GetGameStateFromHistory(RecordedStartStateIndex) != RecordedStartFrame
        || !IsRecordingMission(true))
        return none;
    for (Index = Blast.HistoryIndex - 1; Index >= Parent.HistoryIndex - 1; --Index)
    {
        Frame = RecordedHistory.GetGameStateFromHistory(Index);
        if (Frame == none || Frame.HistoryIndex != Index
            || (Index == Parent.HistoryIndex && Frame != Parent))
            return none;
    }
    return Parent;
}

/** Require the same object to go from positive health to zero in this
 * exact delta. An object already destroyed before the action is insufficient.
 */
private function bool DestroyedInParent(XComGameState Parent, XComGameState_Destructible ObjectState)
{
    local XComGameState_Destructible Changed, Previous;

    Changed = XComGameState_Destructible(Parent.GetGameStateForObjectID(ObjectState.ObjectID));
    if (Changed == none || Changed.Health != 0 || Changed.ObjectID != ObjectState.ObjectID
        || Changed.ActorId.ActorName == '' || Changed.ActorId.ActorName != ObjectState.ActorId.ActorName
        || Changed.ActorId.OuterName != ObjectState.ActorId.OuterName
        || Changed.ActorId.Location != ObjectState.ActorId.Location)
        return false;
    Previous = XComGameState_Destructible(RecordedHistory.GetGameStateForObjectID(
        ObjectState.ObjectID, eReturnType_Reference, Parent.HistoryIndex - 1));
    return Previous != none && Previous.Health > 0 && Previous.ObjectID == Changed.ObjectID
        && Previous.ActorId.ActorName == Changed.ActorId.ActorName
        && Previous.ActorId.OuterName == Changed.ActorId.OuterName
        && Previous.ActorId.Location == Changed.ActorId.Location;
}

/** If the exact source has left history, use the same ID from the parent
 * destruction delta. The usual hit or adjacent visibility check still applies.
 */
private function XComGameState_Destructible EarlierBlastObject(XComGameState Blast, int ObjectID)
{
    local XComGameState Parent;
    local XComGameState_Destructible ObjectState;

    if (ObjectID <= 0 || RecordedHistory.GetGameStateForObjectID(
        ObjectID, eReturnType_Reference, Blast.HistoryIndex) != none)
        return none;
    Parent = EnvironmentParent(Blast);
    if (Parent == none)
        return none;
    ObjectState = XComGameState_Destructible(Parent.GetGameStateForObjectID(ObjectID));
    if (ObjectState == none || ObjectState.ObjectID != ObjectID || !DestroyedInParent(Parent, ObjectState))
        return none;
    return ObjectState;
}

/** Select one parent event affecting this object, by direct target or the
 * SDK's actor identity query. Competing events and exhausted budgets veto it.
 */
private function XComGameState_EnvironmentDamage DestructionEvent(XComGameState Parent,
    XComGameState_Destructible ObjectState)
{
    local XComGameState_EnvironmentDamage EventState, Match;
    local int Visited;

    if (!DestroyedInParent(Parent, ObjectState))
        return none;
    foreach Parent.IterateByClassType(class'XComGameState_EnvironmentDamage', EventState)
    {
        if (++Visited > 64)
            return none;
        if (EventState.DamageTarget.ObjectID > 0)
        {
            if (EventState.DamageTarget.ObjectID != ObjectState.ObjectID)
                continue;
        }
        else if (!EventState.IsAffectedDestructibleActor(ObjectState.ActorId))
            continue;
        if (Match != none || EventState.ObjectID <= 0)
            return none;
        Match = EventState;
    }
    return Match;
}

/** Resolve an action only from its own environment event. A parent relationship
 * alone does not identify a unit or make an interrupted ability a resolved hit.
 */
private static function bool MatchesDestructionAction(XComGameStateContext_Ability Context,
    XComGameState_EnvironmentDamage TriggerEvent)
{
    local int ActorID;

    if (Context == none || TriggerEvent == none
        || Context.InterruptionStatus == eInterruptionStatus_Interrupt
        || Context.InputContext.AbilityRef.ObjectID <= 0 || Context.InputContext.AbilityTemplateName == '')
        return false;
    ActorID = Context.InputContext.SourceObject.ObjectID;
    return ActorID > 0 && TriggerEvent.DamageSource.ObjectID == ActorID
        && (TriggerEvent.DamageCause.ObjectID == 0 || TriggerEvent.DamageCause.ObjectID == ActorID);
}

/** Disclose a linked action only when the actor was public at the action
 * and remains public at the blast. Never fill a hidden cause from full intel.
 */
private function string EnvironmentTriggerFields(XComGameState Blast, XComGameState_Destructible ObjectState,
    XComGameState_EnvironmentDamage BlastEvent, const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState Parent;
    local XComGameStateContext_Ability Context;
    local XComGameState_EnvironmentDamage TriggerEvent;
    local array<StateObjectReference> EarlierEnemies;
    local int ActorID;

    Parent = EnvironmentParent(Blast);
    if (Parent == none)
        return "";
    Context = XComGameStateContext_Ability(Parent.GetContext());
    if (Context == none || Context.AssociatedState != Parent)
        return "";
    TriggerEvent = DestructionEvent(Parent, ObjectState);
    if (!MatchesDestructionAction(Context, TriggerEvent) || TriggerEvent.ObjectID == BlastEvent.ObjectID)
        return "";
    ActorID = Context.InputContext.SourceObject.ObjectID;
    if (BlastEvent.DamageCause.ObjectID > 0 && BlastEvent.DamageCause.ObjectID != ActorID)
        return "|environment_cause_scope=conflicting";
    if (!IsOwnUnitAt(ActorID, Blast.HistoryIndex) && VisibleEnemies.Find('ObjectID', ActorID) == INDEX_NONE)
        return "|environment_cause_scope=unseen_other";
    if (!IsOwnUnitAt(ActorID, Parent.HistoryIndex))
    {
        class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
            OwnerPlayerID, EarlierEnemies, Parent.HistoryIndex);
        if (EarlierEnemies.Find('ObjectID', ActorID) == INDEX_NONE)
            return "";
    }
    return EnvironmentCauseFields(ActorID, Blast.HistoryIndex, VisibleEnemies)
        $ "|environment_trigger_history=" $ Parent.HistoryIndex
        $ "|environment_trigger_event=" $ TriggerEvent.ObjectID
        $ "|environment_trigger_ability=" $ Safe(string(Context.InputContext.AbilityTemplateName))
        $ "|environment_trigger_ability_id=" $ Context.InputContext.AbilityRef.ObjectID;
}

/** Keep an independently witnessed explosion when the initiating action
 * is missing. Reveal neither the object nor the parent when the object is hidden.
 */
private function string EnvironmentMatchFields(XComGameState Blast, XComGameState_EnvironmentDamage Match,
    XComGameState_Destructible MatchObject, int Strength, const out array<StateObjectReference> VisibleEnemies)
{
    local string Link, CauseFields;

    if (MatchObject == none)
        MatchObject = EarlierBlastObject(Blast, Match.DamageSource.ObjectID);
    if (MatchObject == none)
        return "|environment_link=object_missing";
    if (Match.ObjectID <= 0 || MatchObject.ObjectID != Match.DamageSource.ObjectID)
        return "|environment_link=reference_mismatch";
    if (!ObservedEnvironmentObject(MatchObject.ObjectID, Blast.HistoryIndex))
        return "|environment_link=hidden_object";
    Link = "target_ref";
    if (Strength == 3)
        Link = "event_ref";
    else if (Strength == 2)
        Link = "object_ref";
    CauseFields = EnvironmentTriggerFields(Blast, MatchObject, Match, VisibleEnemies);
    if (CauseFields == "")
        CauseFields = EnvironmentCauseFields(Match.DamageCause.ObjectID, Blast.HistoryIndex, VisibleEnemies);
    return "|environment_link=" $ Link $ "|environment_event=" $ Match.ObjectID
        $ "|environment_object=" $ MatchObject.ObjectID
        $ "|environment_object_name=" $ Safe(string(MatchObject.ActorId.ActorName))
        $ CauseFields;
}

/** Describe an unflagged radial event separately from proof of unit damage.
 * Count ties before checking visibility. Never infer an actor from this trace. */
private function string RadialTraceFields(const out DamageResult Damage, XComGameState_EnvironmentDamage Candidate,
    int TraceCount, int TargetID, int HistoryIndex, bool bSingleHit)
{
    local XComGameState PreviousFrame;
    local XComGameState_Destructible ObjectState;
    local int SourceID, ObjectID;
    local string Evidence;

    if (TraceCount == 0)
        return "|radial_trace=reference_mismatch";
    if (TraceCount > 1 || !bSingleHit)
        return "|radial_trace=ambiguous";
    if (HistoryIndex <= 0 || HistoryIndex <= RecordingStartHistory)
        return "|radial_trace=history_gap";
    PreviousFrame = RecordedHistory.GetGameStateFromHistory(HistoryIndex - 1);
    if (PreviousFrame == none || PreviousFrame.HistoryIndex != HistoryIndex - 1
        || !IsOwnUnitAt(TargetID, HistoryIndex - 1))
        return "|radial_trace=history_gap";
    if (Candidate == none || Candidate.ObjectID <= 0 || Candidate.DamageSource.ObjectID <= 0
        || Candidate.DamageTypeTemplateName == '' || Damage.DamageTypes.Length == 0)
        return "|radial_trace=incomplete";
    SourceID = Damage.SourceEffect.SourceStateObjectRef.ObjectID;
    ObjectID = Candidate.DamageSource.ObjectID;
    if (Candidate.ObjectID == TargetID || ObjectID == TargetID || ObjectID == Candidate.ObjectID
        || Damage.SourceEffect.TargetStateObjectRef.ObjectID < 0
        || (Candidate.DamageTarget.ObjectID != 0 && Candidate.DamageTarget.ObjectID != TargetID)
        || Damage.DamageTypes.Find(Candidate.DamageTypeTemplateName) == INDEX_NONE)
        return "|radial_trace=reference_mismatch";
    ObjectState = XComGameState_Destructible(RecordedHistory.GetGameStateForObjectID(
        ObjectID, eReturnType_Reference, HistoryIndex));
    if (ObjectState == none || ObjectState.ObjectID != ObjectID || ObjectState.ActorId.ActorName == '')
        return "|radial_trace=object_missing";
    if (!ObservedEnvironmentObject(ObjectID, HistoryIndex))
        return "|radial_trace=hidden_object";

    Evidence = "same_frame";
    if (SourceID == Candidate.ObjectID)
        Evidence = "event_ref";
    else if (SourceID == ObjectID)
        Evidence = "object_ref";
    else if (Candidate.DamageTarget.ObjectID == TargetID)
        Evidence = "target_type";
    return "|radial_trace=" $ Evidence $ "|radial_event=" $ Candidate.ObjectID
        $ "|radial_object=" $ ObjectID $ "|radial_object_name=" $ Safe(string(ObjectState.ActorId.ActorName));
}

/** Distinguish missing evidence from conflicts without disclosing any IDs. */
private static function string UnresolvedEnvironmentFields(int Radial,
    int CompatibleTargets, int PotentialObjects, int Conflicts)
{
    if (Radial == 0)
        return "|environment_link=no_radial_event";
    if (CompatibleTargets == 0 || Conflicts == CompatibleTargets)
        return "|environment_link=reference_mismatch";
    if (PotentialObjects == 0)
        return "|environment_link=object_missing";
    if (CompatibleTargets > 1)
        return "|environment_link=ambiguous";
    return "|environment_link=candidate";
}

/** Rank only unit-affecting blasts in the exact damage context. A stronger
 * unresolved reference must not be stolen by a weaker visible candidate.
 */
private function string EnvironmentDamageFields(const out DamageResult Damage, int TargetID,
    int HistoryIndex, bool bSingleHit, const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_EnvironmentDamage EventState, Match, TraceEvent;
    local XComGameState_Destructible ObjectState, MatchObject;
    local int Visited, Potential, PotentialObjects, Strength, BestStrength, BestCount;
    local int Radial, UnitEvents, Conflicts, SourceID, TraceCount;

    if (Damage.Context == none || Damage.Context.AssociatedState == none
        || Damage.Context.AssociatedState.HistoryIndex != HistoryIndex || HistoryIndex <= RecordingStartHistory
        || bRecordingEpochInvalid || RecordedHistory == none || RecordedHistory != `XCOMHISTORY
        || RecordedHistory.GetGameStateFromHistory(HistoryIndex) != Damage.Context.AssociatedState
        || Damage.Context.AssociatedState.GetContext() != Damage.Context)
        return "|environment_link=unmatched";
    if (TargetID <= 0 || (Damage.SourceEffect.TargetStateObjectRef.ObjectID > 0
        && Damage.SourceEffect.TargetStateObjectRef.ObjectID != TargetID))
        return "|environment_link=reference_mismatch";
    SourceID = Damage.SourceEffect.SourceStateObjectRef.ObjectID;
    foreach Damage.Context.AssociatedState.IterateByClassType(class'XComGameState_EnvironmentDamage', EventState)
    {
        if (++Visited > 64)
            return "|environment_link=entry_budget";
        if (!EventState.bRadialDamage)
            continue;
        ++Radial;
        if (!EventState.bDamagesUnits)
        {
            // Without a source every radial event competes, including hidden ones.
            if (SourceID == 0 || (SourceID > 0 && (SourceID == EventState.ObjectID
                || SourceID == EventState.DamageSource.ObjectID)))
            {
                ++TraceCount;
                TraceEvent = EventState;
            }
            continue;
        }
        ++UnitEvents;
        if (EventState.DamageTarget.ObjectID > 0 && EventState.DamageTarget.ObjectID != TargetID)
            continue;
        ++Potential;
        Strength = EnvironmentReferenceStrength(Damage, EventState, TargetID, bSingleHit);
        if (SourceID > 0 && Strength == 0 && SourceID != EventState.DamageCause.ObjectID)
            ++Conflicts;
        ObjectState = none;
        if (EventState.DamageSource.ObjectID > 0)
            ObjectState = XComGameState_Destructible(RecordedHistory.GetGameStateForObjectID(
                EventState.DamageSource.ObjectID, eReturnType_Reference, HistoryIndex));
        if (ObjectState != none)
            ++PotentialObjects;
        if (Strength > BestStrength)
        {
            BestStrength = Strength;
            BestCount = 1;
            Match = EventState;
            MatchObject = ObjectState;
        }
        else if (Strength > 0 && Strength == BestStrength)
            ++BestCount;
    }
    if (Radial > 0 && UnitEvents == 0)
        return "|environment_link=no_unit_event" $ RadialTraceFields(Damage, TraceEvent, TraceCount,
            TargetID, HistoryIndex, bSingleHit);
    if (BestCount > 1 || (Potential > 1 && BestStrength == 1))
        return "|environment_link=ambiguous";
    if (Match == none)
        return UnresolvedEnvironmentFields(Radial, Potential, PotentialObjects, Conflicts);
    return EnvironmentMatchFields(Damage.Context.AssociatedState, Match, MatchObject, BestStrength, VisibleEnemies);
}

/** Check only the action actor in the verified adjacent frame. Never reuse
 * this observation for another actor, another target's visibility or planning. */
private function int PreviousVisibleActor(XComGameStateContext_Ability Context, int HistoryIndex,
    int BeforeHistoryIndex, const out array<StateObjectReference> VisibleEnemies)
{
    local int ActorID;
    local array<StateObjectReference> PreviousEnemies;

    if (Context == none || Context.InterruptionStatus == eInterruptionStatus_Interrupt
        || BeforeHistoryIndex < 0 || BeforeHistoryIndex < RecordingStartHistory
        || BeforeHistoryIndex != HistoryIndex - 1 || RecordedHistory != `XCOMHISTORY)
        return 0;
    ActorID = Context.InputContext.SourceObject.ObjectID;
    if (ActorID <= 0 || VisibleEnemies.Find('ObjectID', ActorID) != INDEX_NONE
        || IsOwnUnitAt(ActorID, HistoryIndex))
        return 0;
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
        OwnerPlayerID, PreviousEnemies, BeforeHistoryIndex);
    if (PreviousEnemies.Find('ObjectID', ActorID) != INDEX_NONE)
        return ActorID;
    return 0;
}

/** Require the same resolved action, source, ability instance and affected
 * target. A carried effect in the same frame cannot borrow its actor. */
static function bool MatchesDamageAction(const out DamageResult Damage, int TargetID)
{
    local XComGameStateContext_Ability Context;

    Context = XComGameStateContext_Ability(Damage.Context);
    return Context != none && Context.InterruptionStatus != eInterruptionStatus_Interrupt
        && Context.InputContext.SourceObject.ObjectID > 0
        && Damage.SourceEffect.SourceStateObjectRef.ObjectID == Context.InputContext.SourceObject.ObjectID
        && Context.InputContext.AbilityRef.ObjectID > 0
        && Damage.SourceEffect.AbilityStateObjectRef.ObjectID == Context.InputContext.AbilityRef.ObjectID
        && Context.InputContext.AbilityTemplateName != ''
        && Damage.SourceEffect.AbilityInputContext.AbilityTemplateName == Context.InputContext.AbilityTemplateName
        && TargetID > 0 && Damage.SourceEffect.TargetStateObjectRef.ObjectID == TargetID
        && (Context.InputContext.PrimaryTarget.ObjectID == TargetID
            || Context.InputContext.MultiTargets.Find('ObjectID', TargetID) != INDEX_NONE);
}

/** Record one new native result. The source of a delayed effect comes from
 * that result's metadata, even if the frame itself is an ability context. */
private function EmitNativeDamage(const out DamageResult Damage, int TargetID,
    int HistoryIndex, int ResultIndex, string ContextKind, string HealthFields, bool bSingleHit,
    const out array<StateObjectReference> VisibleEnemies, int PreviousActorID)
{
    local int SourceID;
    local string SourceScope, SourceFields, EnvironmentFields, Group, SourceEvidence;
    local bool bSourceDisclosed, bDirectResult;

    SourceID = Max(0, Damage.SourceEffect.SourceStateObjectRef.ObjectID);
    SourceScope = "unattributed";
    SourceEvidence = "missing";
    if (SourceID > 0)
    {
        SourceScope = "unseen_other";
        SourceEvidence = "masked";
        bDirectResult = (Damage.DamageAmount > 0 || Damage.ShieldHP > 0)
            && MatchesDamageAction(Damage, TargetID);
        if (IsOwnUnitAt(SourceID, HistoryIndex))
        {
            SourceScope = "friendly";
            SourceEvidence = "friendly";
            bSourceDisclosed = true;
        }
        else if (VisibleEnemies.Find('ObjectID', SourceID) != INDEX_NONE)
        {
            SourceScope = "visible_enemy";
            SourceEvidence = "visible_at_result";
            bSourceDisclosed = true;
        }
        else if (bDirectResult && SourceID == PreviousActorID)
        {
            SourceScope = "visible_enemy";
            SourceEvidence = "visible_before";
            // Only identify the actor and action. Keep item, effect and custom types redacted.
            SourceFields = "|ability=" $ Safe(string(Damage.SourceEffect.AbilityInputContext.AbilityTemplateName));
        }
        else
            SourceID = 0;
    }
    if (bSourceDisclosed)
    {
        SourceFields = "|ability=" $ Safe(string(Damage.SourceEffect.AbilityInputContext.AbilityTemplateName))
            $ "|ability_id=" $ Damage.SourceEffect.AbilityStateObjectRef.ObjectID
            $ "|item_id=" $ Damage.SourceEffect.ItemStateObjectRef.ObjectID;
        if (Damage.SourceEffect.EffectRef.SourceTemplateName != '')
        {
            SourceFields $= "|effect_template=" $ Safe(string(Damage.SourceEffect.EffectRef.SourceTemplateName))
                $ "|effect_lookup=" $ string(Damage.SourceEffect.EffectRef.LookupType)
                $ "|effect_index=" $ Damage.SourceEffect.EffectRef.TemplateEffectLookupArrayIndex
                $ "|effect_tick_index=" $ Damage.SourceEffect.EffectRef.ApplyOnTickIndex;
        }
    }
    if (SourceID > 0 && bDirectResult)
        SourceFields $= "|direct_result=True";
    if (ContextKind == "area_damage")
        EnvironmentFields = EnvironmentDamageFields(Damage, TargetID, HistoryIndex, bSingleHit, VisibleEnemies);
    Group = DamageGroupKey(HistoryIndex, TargetID);
    EmitDamage("damage_result", HistoryIndex, "|history=" $ HistoryIndex $ "|turn=" $ TurnAtHistory(HistoryIndex)
        $ "|target=" $ TargetID $ "|target_scope=friendly|damage_group=" $ Group
        $ "|damage_key=" $ Group $ ":" $ ResultIndex $ "|result_index=" $ ResultIndex
        $ "|damage_context=" $ ContextKind $ "|source=" $ SourceID $ "|source_scope=" $ SourceScope
        $ "|source_evidence=" $ SourceEvidence
        $ "|native_hp_damage=" $ Damage.DamageAmount $ "|native_shield_absorbed=" $ Damage.ShieldHP
        $ "|native_mitigated=" $ Damage.MitigationAmount $ "|native_shred=" $ Damage.Shred
        $ "|immune=" $ Damage.bImmuneToAllDamage $ "|free_kill=" $ Damage.bFreeKill
        $ NativeDamageTypes(Damage.DamageTypes, bSourceDisclosed) $ SourceFields $ EnvironmentFields
        $ TickedDamageStatusFields(Damage, TargetID, bSourceDisclosed) $ HealthFields);
}

/** Walk only the newest entries appended in this context. Native effects
 * can retain earlier entries, clear the list, or merge their own same-frame
 * hits. The remaining records in the committed frame define this suffix. */
private static function int NativeDamageSuffixStart(XComGameState_Unit Target,
    XComGameStateContext FrameContext, int Limit)
{
    local int First, Earliest;

    First = Target.DamageResults.Length;
    Earliest = Max(0, First - Limit);
    while (First > Earliest && Target.DamageResults[First - 1].Context == FrameContext)
    {
        --First;
    }
    return First;
}

/** Write the bounded suffix for one friendly target. Report net frame health
 * only for a complete singleton suffix with an adjacent observed unit state. */
private function RecordNativeUnitDamage(XComGameState_Unit Target, XComGameState_Unit BeforeUnit,
    XComGameStateContext FrameContext, int HistoryIndex, string ContextKind,
    const out array<StateObjectReference> VisibleEnemies, int PreviousActorID, out int RemainingHits)
{
    local int First, Index;
    local string HealthFields;
    local bool bPartial, bSingleHit;
    local DamageResult Damage;

    First = NativeDamageSuffixStart(Target, FrameContext, Min(64, RemainingHits));
    bPartial = First > 0 && Target.DamageResults[First - 1].Context == FrameContext;
    bSingleHit = !bPartial && Target.DamageResults.Length - First == 1;
    if (bSingleHit && BeforeUnit != none)
        HealthFields = "|health_delta_scope=frame" $ ObservedTargetHealthFields(BeforeUnit, Target);
    for (Index = First; Index < Target.DamageResults.Length && !bDamageLimitReached; ++Index)
    {
        Damage = Target.DamageResults[Index];
        EmitNativeDamage(Damage, Target.ObjectID, HistoryIndex, Index,
            ContextKind, HealthFields, bSingleHit, VisibleEnemies, PreviousActorID);
        --RemainingHits;
    }
    if (bPartial && !bDamageLimitReached)
        EmitDamage("damage_history_gap", HistoryIndex, "|history=" $ HistoryIndex $ "|target=" $ Target.ObjectID $ "|reason=entry_budget");
}

/** Read the item in the previous committed state, before cleanup clears
 * CosmeticUnitRef. Never infer ownership from a position or attached unit.
 */
private function int CosmeticOwnerAt(int CosmeticID, int HistoryIndex)
{
    local XComGameState_Item Item;
    local int Visited, LinkedID;

    if (HistoryIndex < 0 || CosmeticID <= 0)
        return 0;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Item', Item, eReturnType_Reference, false, HistoryIndex)
    {
        if (++Visited > 256)
            return 0;
        if (Item.CosmeticUnitRef.ObjectID != CosmeticID)
            continue;
        if (LinkedID > 0 || Item.OwnerStateObject.ObjectID <= 0)
            return 0;
        LinkedID = Item.OwnerStateObject.ObjectID;
    }
    return LinkedID;
}

/** Preserve exact source references for a single fresh damage result, even if
 * the victim is hostile. HP belongs to the whole frame. Never sum result
 * amounts to reconstruct health, or guess the source for multiple hits.
 */
private function RecordImpactDelta(XComGameState_Unit BeforeUnit, XComGameState_Unit Target,
    XComGameStateContext FrameContext, int HistoryIndex, string ContextKind, int LastResult)
{
    local int SourceRef, FreshCount;
    local string Detail;

    if (!class'APX_FullIntel'.default.EnableFullIntel || bLimitReported || bTerminalScoreWritten
        || BeforeUnit == none || Target.ObjectID <= 0 || Target.ObjectID != BeforeUnit.ObjectID
        || FrameContext.InterruptionStatus == eInterruptionStatus_Interrupt
        || Target.GetAssociatedPlayerID() != BeforeUnit.GetAssociatedPlayerID()
        || Target.GetTeam() != BeforeUnit.GetTeam() || Target.IsMindControlled() || BeforeUnit.IsMindControlled()
        || (Target.GetAssociatedPlayerID() != OwnerPlayerID && Target.GetTeam() != eTeam_Alien
            && Target.GetTeam() != eTeam_TheLost))
        return;
    if (LastResult >= 0 && Target.DamageResults[LastResult].Context == FrameContext)
    {
        FreshCount = 1;
        if (LastResult > 0 && Target.DamageResults[LastResult - 1].Context == FrameContext)
            FreshCount = 2; // at least two
        else
            SourceRef = Target.DamageResults[LastResult].SourceEffect.SourceStateObjectRef.ObjectID;
    }
    // Include gains even during mission cleanup. A positive delta alone cannot identify a healer.
    if (FreshCount == 0 && Target.GetCurrentStat(eStat_HP) == BeforeUnit.GetCurrentStat(eStat_HP))
        return;
    Detail = "|history=" $ HistoryIndex $ "|target=" $ Target.ObjectID
        $ "|context_class=" $ FrameContext.Class.Name $ "|removed=" $ string(Target.bRemovedFromPlay)
        $ "|local_owner=" $ string(Target.GetAssociatedPlayerID() == OwnerPlayerID)
        $ "|damage_context=" $ ContextKind $ "|hits_lower_bound=" $ FreshCount
        $ "|source_ref=" $ SourceRef $ "|hp_before=" $ BeforeUnit.GetCurrentStat(eStat_HP)
        $ "|hp_after=" $ Target.GetCurrentStat(eStat_HP)
        $ "|from_x=" $ BeforeUnit.TileLocation.X $ "|from_y=" $ BeforeUnit.TileLocation.Y
        $ "|from_z=" $ BeforeUnit.TileLocation.Z $ "|x=" $ Target.TileLocation.X
        $ "|y=" $ Target.TileLocation.Y $ "|z=" $ Target.TileLocation.Z;
    if (Target.GetMyTemplate() != none)
        Detail = Detail $ "|template=" $ Target.GetMyTemplateName()
            $ "|cosmetic=" $ string(Target.GetMyTemplate().bIsCosmetic);
    // EndTacticalHealthMod uses the tactical extrema, base HP and
    // missing HP on entry. Keep these separate from a real healing result.
    Detail = Detail $ "|lowest_hp=" $ Target.LowestHP $ "|highest_hp=" $ Target.HighestHP
        $ "|base_hp=" $ Target.GetBaseStat(eStat_HP) $ "|entry_missing_hp=" $ BeforeUnit.MissingHP;
    if (Target.GetMyTemplate() != none && Target.GetMyTemplate().bIsCosmetic)
        Detail = Detail $ "|cosmetic_owner=" $ CosmeticOwnerAt(Target.ObjectID, HistoryIndex - 1);
    Emit("impact_delta", Detail);
}

/** Record committed environment IDs and their native parent independently
 * of the visible damage ledger. A position or a shared parent is not proof.
 */
private function RecordTerrainFrame(XComGameState Frame)
{
    local XComGameState_EnvironmentDamage Subject;
    local XComGameState_Destructible Piece;
    local XComGameStateContext_Ability AbilityContext;
    local XComGameStateContext_Falling Fall;
    local XComGameState_Unit Mover;
    local XComGameState Parent;
    local int Visited, ParentIndex;
    local string Detail, Prefix;

    if (!class'APX_FullIntel'.default.EnableFullIntel || bLimitReported || bTerminalScoreWritten
        || Frame.GetContext() == none || Frame.GetContext().InterruptionStatus == eInterruptionStatus_Interrupt)
        return;
    ParentIndex = INDEX_NONE;
    if (Frame.ParentGameState != none)
    {
        Parent = EnvironmentParent(Frame);
        if (Parent != none)
            ParentIndex = Parent.HistoryIndex;
    }
    Prefix = "|history=" $ Frame.HistoryIndex $ "|parent_history=" $ ParentIndex;
    Fall = XComGameStateContext_Falling(Frame.GetContext());
    if (Fall != none)
    {
        Detail = Prefix $ "|target=" $ Fall.FallingUnit.ObjectID $ "|x=" $ Fall.StartLocation.X
            $ "|y=" $ Fall.StartLocation.Y $ "|z=" $ Fall.StartLocation.Z;
        Emit("fall_origin", Detail);
    }
    AbilityContext = XComGameStateContext_Ability(Frame.GetContext());
    if (AbilityContext != none && AbilityContext.InputContext.AbilityTemplateName == 'StandardMove')
    {
        Mover = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
            AbilityContext.InputContext.SourceObject.ObjectID, eReturnType_Reference, Frame.HistoryIndex));
        if (Mover != none && Mover.GetMyTemplate() != none)
        {
            Detail = Prefix $ "|source=" $ Mover.ObjectID $ "|template=" $ Mover.GetMyTemplateName()
                $ "|owner=" $ Mover.GetAssociatedPlayerID() $ "|cosmetic=" $ Mover.GetMyTemplate().bIsCosmetic
                $ "|ability_id=" $ AbilityContext.InputContext.AbilityRef.ObjectID
                $ "|x=" $ Mover.TileLocation.X $ "|y=" $ Mover.TileLocation.Y $ "|z=" $ Mover.TileLocation.Z;
            Detail = Detail $ "|context_route=" $ MoveContextRoute(AbilityContext, Mover.ObjectID);
            Emit("move_actor", Detail);
        }
    }
    foreach Frame.IterateByClassType(class'XComGameState_EnvironmentDamage', Subject)
    {
        if (++Visited > 64 || bLimitReported)
        {
            Emit("terrain_gap", Prefix);
            return;
        }
        Detail = Prefix $ "|terrain_event=" $ Subject.ObjectID
            $ "|source_ref=" $ Subject.DamageSource.ObjectID $ "|cause_ref=" $ Subject.DamageCause.ObjectID
            $ "|target=" $ Subject.DamageTarget.ObjectID $ "|damages_units=" $ Subject.bDamagesUnits
            $ "|radial=" $ Subject.bRadialDamage $ "|x=" $ Subject.HitLocationTile.X
            $ "|y=" $ Subject.HitLocationTile.Y $ "|z=" $ Subject.HitLocationTile.Z;
        Emit("terrain_event", Detail);
    }
    foreach Frame.IterateByClassType(class'XComGameState_Destructible', Piece)
    {
        if (++Visited > 64 || bLimitReported)
        {
            Emit("terrain_gap", Prefix);
            return;
        }
        if (Piece.Health <= 0 && DestroyedInParent(Frame, Piece))
        {
            Detail = Prefix $ "|object_id=" $ Piece.ObjectID;
            Emit("terrain_destroyed", Detail);
        }
    }
}

/** Report the source's availability at the history analyzed by the AI.
 * The observer can name a downed ally even when no soldier has just moved.
 */
private function string AlertSourceFields(int SourceID, int AnalyzedIndex, int FrameIndex)
{
    local XComGameState_Unit Subject;

    if (SourceID <= 0 || AnalyzedIndex < 0 || AnalyzedIndex > FrameIndex)
        return "";
    Subject = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(SourceID, eReturnType_Reference, AnalyzedIndex));
    if (Subject == none || Subject.ObjectID != SourceID || Subject.bRemoved)
        return "";
    return "|source_incapacitated=" $ string(Subject.IsIncapacitated())
        $ "|source_unconscious=" $ string(Subject.IsUnconscious());
}

/** Preserve every matching alert record, including simultaneous observers.
 * A script, allied notification or missing source is not proof of a player trigger.
 */
private function RecordAlertFrame(XComGameState Frame, int BeforeIndex)
{
    local XComGameState_AIUnitData Observer, Previous;
    local AlertData Entry;
    local int Index;
    local string Detail;

    if (bLimitReported || !class'APX_FullIntel'.default.EnableFullIntel || BeforeIndex < 0)
        return;
    foreach Frame.IterateByClassType(class'XComGameState_AIUnitData', Observer)
    {
        if (Observer.m_iUnitObjectID <= 0 || Observer.RedAlertCause == eAC_None)
            continue;
        Previous = XComGameState_AIUnitData(RecordedHistory.GetGameStateForObjectID(
            Observer.ObjectID, eReturnType_Reference, BeforeIndex));
        if (Previous != none && Previous.RedAlertCause == Observer.RedAlertCause)
            continue;
        Detail = "|history=" $ Frame.HistoryIndex $ "|observer=" $ Observer.m_iUnitObjectID
            $ "|cause=" $ string(Observer.RedAlertCause) $ "|known_before=" $ string(Previous != none)
            $ "|entries=" $ Observer.GetAlertCount();
        Emit("red_alert_change", Detail);
        for (Index = 0; Index < Min(Observer.GetAlertCount(), 32); ++Index)
        {
            Entry = Observer.GetAlertData(Index);
            if (Entry.AlertCause == Observer.RedAlertCause)
                Emit("red_alert_evidence", Detail $ "|source=" $ Entry.AlertSourceUnitID
                    $ "|analyzed_history=" $ Entry.HistoryIndex $ "|slot=" $ Index
                    $ AlertSourceFields(Entry.AlertSourceUnitID, Entry.HistoryIndex, Frame.HistoryIndex));
        }
    }
}

/** Read the delta frame once, including non-ability contexts. Matching the
 * exact native context excludes carried entries even after F8 or a reset. */
private function RecordNativeDamageFrame(XComGameState HistoryState, int BeforeHistoryIndex)
{
    local XComGameStateContext FrameContext;
    local XComGameState_Unit Target, BeforeUnit;
    local array<StateObjectReference> VisibleEnemies;
    local bool bSawVisibility, bCheckedBeforeFrame, bHasBeforeFrame, bHasFreshDamage;
    local int HistoryIndex, Visited, RemainingHits, LastResult, PreviousActorID;
    local string ContextKind;

    HistoryIndex = HistoryState.HistoryIndex;
    if (bDamageLimitReached || (!bLimitReported && HistoryIndex != HistoryCursor)
        || HistoryIndex <= LastNativeDamageHistory || HistoryIndex <= RecordingStartHistory)
        return;
    LastNativeDamageHistory = HistoryIndex;
    FrameContext = HistoryState.GetContext();
    if (FrameContext == none)
        return;
    ContextKind = "other";
    if (XComGameStateContext_Falling(FrameContext) != none)
        ContextKind = "falling";
    else if (XComGameStateContext_TickEffect(FrameContext) != none)
        ContextKind = "effect_tick";
    else if (XComGameStateContext_AreaDamage(FrameContext) != none)
        ContextKind = "area_damage";
    else if (XComGameStateContext_Ability(FrameContext) != none)
        ContextKind = "ability";
    RemainingHits = 128;
    foreach HistoryState.IterateByClassType(class'XComGameState_Unit', Target)
    {
        if (bDamageLimitReached)
            break;
        if (++Visited > 256)
        {
            EmitDamage("damage_history_gap", HistoryIndex, "|history=" $ HistoryIndex $ "|reason=changed_unit_budget");
            break;
        }
        LastResult = Target.DamageResults.Length - 1;
        bHasFreshDamage = LastResult >= 0 && Target.DamageResults[LastResult].Context == FrameContext;
        if (!bHasFreshDamage && ContextKind != "effect_tick"
            && (bLimitReported || !class'APX_FullIntel'.default.EnableFullIntel))
            continue;
        if (!bCheckedBeforeFrame)
        {
            bHasBeforeFrame = BeforeHistoryIndex >= RecordingStartHistory && BeforeHistoryIndex >= 0
                && RecordedHistory.GetGameStateFromHistory(BeforeHistoryIndex) != none;
            bCheckedBeforeFrame = true;
        }
        BeforeUnit = none;
        if (bHasBeforeFrame)
            BeforeUnit = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
                Target.ObjectID, eReturnType_Reference, BeforeHistoryIndex));
        if (BeforeHistoryIndex == HistoryIndex - 1 && FrameContext.InterruptionStatus != eInterruptionStatus_Interrupt)
        {
            RecordOwnershipChange(BeforeUnit, Target, HistoryIndex);
            RecordImpactDelta(BeforeUnit, Target, FrameContext, HistoryIndex, ContextKind, LastResult);
        }
        if (!bHasFreshDamage && ContextKind != "effect_tick")
            continue;
        if (!bHasFreshDamage && BeforeHistoryIndex == HistoryIndex - 1)
            RecordEnemyRegeneration(BeforeUnit, Target, XComGameStateContext_TickEffect(FrameContext), HistoryIndex);
        if (Target.GetAssociatedPlayerID() != OwnerPlayerID
            && (BeforeUnit == none || BeforeUnit.GetAssociatedPlayerID() != OwnerPlayerID))
            continue;
        if (!bHasFreshDamage)
        {
            RecordBleedoutDeath(Target, BeforeUnit, XComGameStateContext_TickEffect(FrameContext), HistoryIndex);
            continue;
        }
        if (RemainingHits <= 0)
        {
            EmitDamage("damage_history_gap", HistoryIndex, "|history=" $ HistoryIndex $ "|reason=frame_entry_budget");
            break;
        }
        if (!bSawVisibility)
        {
            class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
                OwnerPlayerID, VisibleEnemies, HistoryIndex);
            if (bHasBeforeFrame && ContextKind == "ability")
                PreviousActorID = PreviousVisibleActor(XComGameStateContext_Ability(FrameContext),
                    HistoryIndex, BeforeHistoryIndex, VisibleEnemies);
            bSawVisibility = true;
        }
        RecordNativeUnitDamage(Target, BeforeUnit, FrameContext, HistoryIndex,
            ContextKind, VisibleEnemies, PreviousActorID, RemainingHits);
    }
}

/** Only a living local combatant can be a squad target immediately before an attack. */
private function bool IsHunkerSquadMember(XComGameState_Unit Soldier)
{
    return Soldier != none && Soldier.GetAssociatedPlayerID() == OwnerPlayerID
        && Soldier.GetTeam() == eTeam_XCom && Soldier.IsAlive() && !Soldier.bRemovedFromPlay
        && !Soldier.IsCivilian() && Soldier.GetMyTemplate() != none && !Soldier.GetMyTemplate().bIsCosmetic;
}

/** Record the real stance and fire transition only on a resolved local self-cast. */
private function string HunkerActivationFields(int SourceID, int BeforeIndex, int ResultIndex)
{
    local XComGameState_Unit BeforeUnit, AfterUnit;

    BeforeUnit = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
        SourceID, eReturnType_Reference, BeforeIndex));
    AfterUnit = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
        SourceID, eReturnType_Reference, ResultIndex));
    if (!IsHunkerSquadMember(BeforeUnit) || !IsHunkerSquadMember(AfterUnit))
        return "|hunker_after=unknown";
    return "|hunker_after=" $ AfterUnit.IsHunkeredDown()
        $ "|burning_before=" $ BeforeUnit.IsBurning() $ "|burning_after=" $ AfterUnit.IsBurning();
}

/** One bounded pre-impact snapshot per incoming action, including attacks on partners.
 * Missing or oversized snapshots cannot certify that the effect expired.
 */
private function string HunkerRosterAt(int BeforeIndex)
{
    local XComGameState_Unit Soldier;
    local int Checked;
    local string Roster;

    foreach RecordedHistory.IterateByClassType(class'XComGameState_Unit', Soldier,
        eReturnType_Reference, false, BeforeIndex)
    {
        if (++Checked > 256)
            return "unknown";
        if (!IsHunkerSquadMember(Soldier) || !Soldier.IsHunkeredDown())
            continue;
        if (Roster != "")
            Roster $= ",";
        Roster $= string(Soldier.ObjectID);
    }
    if (Roster == "")
        return "none";
    return Roster;
}

/** Use the visible source's own installed template. Redacted sources never reach this lookup. */
private function string VisibleDefenseRule(XComGameStateContext_Ability Context, int ResultIndex, bool bSecondary)
{
    local XComGameState_Ability Ability;

    Ability = XComGameState_Ability(RecordedHistory.GetGameStateForObjectID(
        Context.InputContext.AbilityRef.ObjectID, eReturnType_Reference, ResultIndex));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != Context.InputContext.SourceObject.ObjectID
        || Ability.GetMyTemplateName() != Context.InputContext.AbilityTemplateName)
        return "unclassified";
    return class'APX_HunkerDefense'.static.HunkerDefenseRule(Ability.GetMyTemplate(), bSecondary,
        class'XComGameStateContext_Ability'.static.IsHitResultMiss(Context.ResultContext.HitResult));
}

/** Extend existing resolved rows after redaction. The primary carries one
 * roster even for a cursor ability with only secondary friendly targets.
 */
private function string HunkerResultFields(XComGameStateContext_Ability Context, string SourceScope,
    int TargetID, int BeforeIndex, int ResultIndex, bool bSecondary)
{
    local XComGameState_Unit BeforeUnit;
    local string Fields;

    if (SourceScope == "friendly" && (bSecondary || Context.InputContext.AbilityTemplateName != 'HunkerDown'
        || TargetID != Context.InputContext.SourceObject.ObjectID))
        return "";
    if (BeforeIndex < 0 || BeforeIndex < RecordingStartHistory || BeforeIndex + 1 != ResultIndex
        || RecordedHistory.GetGameStateFromHistory(BeforeIndex) == none)
        return "|hunker_frame=unknown";
    if (SourceScope == "friendly")
        return HunkerActivationFields(TargetID, BeforeIndex, ResultIndex);
    if (!bSecondary)
    {
        Fields $= "|hunker_roster=" $ HunkerRosterAt(BeforeIndex);
        if (Context.InputContext.MultiTargets.Length > Context.ResultContext.MultiTargetHitResults.Length)
            Fields $= "|incomplete_targets=true";
    }
    if (TargetID <= 0)
        return Fields;
    BeforeUnit = XComGameState_Unit(RecordedHistory.GetGameStateForObjectID(
        TargetID, eReturnType_Reference, BeforeIndex));
    if (!IsHunkerSquadMember(BeforeUnit))
        return Fields $ "|squad_target=false";
    Fields $= "|squad_target=true";
    if (SourceScope != "visible_enemy")
        return Fields $ "|defense_test=unclassified";
    return Fields $ "|defense_test=" $ VisibleDefenseRule(Context, ResultIndex, bSecondary);
}

/** After truncation only read native damage in the validated window.
 * Keep HistoryCursor at the last complete detail frame. LastNativeDamageHistory
 * also covers any hits read before truncation partway through a frame.
 */
private function RecordReservedDamage(XComGameState Head, int Budget)
{
    local XComGameState Frame;
    local int First, ScanStart, Index, FirstMissing;

    if (!bLimitReported || bDamageLimitReached || bRecordingEpochInvalid || Head == none || Budget <= 0)
        return;
    First = Max(HistoryCursor, LastNativeDamageHistory) + 1;
    ScanStart = Max(First, Head.HistoryIndex - Budget + 1);
    if (ScanStart > First)
        EmitDamage("damage_history_gap", First, "|history=" $ First $ "|last=" $ (ScanStart - 1)
            $ "|reason=native_frame_budget");
    FirstMissing = INDEX_NONE;
    for (Index = ScanStart; Index <= Head.HistoryIndex && !bDamageLimitReached; ++Index)
    {
        if (Index == Head.HistoryIndex)
            Frame = Head;
        else
            Frame = RecordedHistory.GetGameStateFromHistory(Index);
        if (Frame == none || Frame.HistoryIndex != Index)
        {
            if (FirstMissing == INDEX_NONE)
                FirstMissing = Index;
            LastNativeDamageHistory = Index;
            continue;
        }
        RecordNativeDamageFrame(Frame, ResultPreviousHistoryIndex(Index, RecordedStartStateIndex));
    }
    if (FirstMissing != INDEX_NONE)
        EmitDamage("damage_history_gap", FirstMissing, "|history=" $ FirstMissing $ "|reason=native_frame_missing");
}

/** Drain at most the validated head of the poll or delegate. Older score
 * observations outside the recent loss window still come through this cursor.
 */
private function RecordResults(optional XComGameState NotificationHead)
{
    local XComGameState HistoryState;
    local XComGameStateContext_Ability Context;
    local array<StateObjectReference> VisibleEnemies, BeforeActionEnemies;
    local StateObjectReference TargetRef;
    local int EndIndex, SourceID, TargetID, TargetIndex, BeforeHistoryIndex, GapStart, FirstDetail, Budget;
    local bool bOwnAction, bOwnActionBefore, bOwnTarget, bPrimaryOwnTarget, bSourceVisible;
    local string AbilityName, SourceScope, AbilityIdentity;

    if (bDamageLimitReached)
        return;
    if (bRecordingEpochInvalid || !HasRecordingHistory())
        return;
    if (NotificationHead == none)
        NotificationHead = ConfirmedFrame;
    if (NotificationHead == none || NotificationHead.HistoryIndex > RecordedHistory.GetCurrentHistoryIndex())
        return;
    if (NotificationHead == ConfirmedFrame && NotificationHead.HistoryIndex > ReconciledHistory)
        ReconcileMissionDeltas(ConfirmedFrame);
    Budget = Clamp(MaxHistoryFramesPerObserve, 16, 2048);
    if (bLimitReported)
    {
        RecordReservedDamage(NotificationHead, Budget);
        return;
    }
    FirstDetail = HistoryCursor;
    GapStart = INDEX_NONE;
    EndIndex = Min(Min(`XCOMHISTORY.GetCurrentHistoryIndex(), NotificationHead.HistoryIndex),
        HistoryCursor + Budget);
    while (HistoryCursor < EndIndex && !bLimitReported)
    {
        ++HistoryCursor;
        HistoryState = `XCOMHISTORY.GetGameStateFromHistory(HistoryCursor);
        if (HistoryState == none)
        {
            LastPsiGap = HistoryCursor;
            if (GapStart == INDEX_NONE)
                GapStart = HistoryCursor;
            continue;
        }
        if (GapStart != INDEX_NONE)
        {
            Emit("patrol_history_gap", "|first=" $ GapStart $ "|last=" $ (HistoryCursor - 1));
            GapStart = INDEX_NONE;
        }
        if (!bLimitReported)
            RecordScoreDeltas(HistoryState);
        if (!bLimitReported && PinionsKnowledge != none)
            PinionsKnowledge.ObserveFrame(HistoryState);
        BeforeHistoryIndex = ResultPreviousHistoryIndex(HistoryCursor, RecordedStartStateIndex);
        RecordAlertFrame(HistoryState, BeforeHistoryIndex);
        RecordTerrainFrame(HistoryState);
        RecordNativeDamageFrame(HistoryState, BeforeHistoryIndex);
        if (bLimitReported)
            break;
        if (PsiBombWitness != none)
            RecordPsiBombFrame(HistoryState, BeforeHistoryIndex);
        if (bLimitReported)
            break;
        Context = XComGameStateContext_Ability(HistoryState.GetContext());
        if (Context == none)
            continue;
        SourceID = Context.InputContext.SourceObject.ObjectID;
        TargetID = Context.InputContext.PrimaryTarget.ObjectID;
        bOwnAction = IsOwnUnitAt(SourceID, HistoryCursor);
        bOwnActionBefore = false;
        if (!bOwnAction && BeforeHistoryIndex >= 0)
            bOwnActionBefore = IsOwnUnitAt(SourceID, BeforeHistoryIndex);
        // Mind control can transfer a friendly target to the enemy in this
        // very frame. Relevance and target redaction must retain its own-side
        // observation before the transfer, including secondary targets.
        bPrimaryOwnTarget = IsOwnUnitAcrossResult(TargetID, HistoryCursor, BeforeHistoryIndex);
        bOwnTarget = bPrimaryOwnTarget;
        foreach Context.InputContext.MultiTargets(TargetRef)
            bOwnTarget = bOwnTarget || IsOwnUnitAcrossResult(
                TargetRef.ObjectID, HistoryCursor, BeforeHistoryIndex);
        // Never dump unrelated enemy actions or the positions of unseen units.
        if (!ResultInvolvesLocalUnit(bOwnAction, bOwnActionBefore, bOwnTarget))
            continue;
        VisibleEnemies.Length = 0;
        BeforeActionEnemies.Length = 0;
        class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
            OwnerPlayerID, VisibleEnemies, HistoryCursor);
        if (bOwnAction && BeforeHistoryIndex >= 0)
            class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
                OwnerPlayerID, BeforeActionEnemies, BeforeHistoryIndex);
        bSourceVisible = bOwnAction || VisibleEnemies.Find('ObjectID', SourceID) != INDEX_NONE;
        SourceScope = "unseen_other";
        if (bOwnAction)
            SourceScope = "friendly";
        else if (bSourceVisible)
            SourceScope = "visible_enemy";
        AbilityName = "unseen_attack";
        if (bSourceVisible)
            AbilityName = string(Context.InputContext.AbilityTemplateName);
        else
            SourceID = 0;
        AbilityIdentity = "";
        if (bOwnAction && Context.InputContext.AbilityRef.ObjectID > 0)
            AbilityIdentity = "|ability_id=" $ Context.InputContext.AbilityRef.ObjectID;
        // Preserve friendly targets; redact enemy target IDs no longer visible.
        if (!bPrimaryOwnTarget
            && VisibleEnemies.Find('ObjectID', TargetID) == INDEX_NONE)
        {
            if (BeforeActionEnemies.Find('ObjectID', TargetID) == INDEX_NONE)
                TargetID = 0;
        }
        if (Context.InterruptionStatus == eInterruptionStatus_Interrupt)
        {
            Emit("interrupted", "|history=" $ HistoryCursor $ "|source=" $ SourceID
                $ "|source_scope=" $ SourceScope
                $ "|target=" $ TargetID $ "|ability=" $ Safe(AbilityName) $ AbilityIdentity);
            continue;
        }
        Emit("result", "|history=" $ HistoryCursor $ "|source=" $ SourceID
            $ "|turn=" $ TurnAtHistory(HistoryCursor)
            $ "|source_scope=" $ SourceScope
            $ "|target=" $ TargetID $ "|ability=" $ Safe(AbilityName) $ AbilityIdentity
            $ "|hit=" $ string(Context.ResultContext.HitResult)
            $ "|chance=" $ Context.ResultContext.CalculatedHitChance
            $ "|interruption=" $ string(Context.InterruptionStatus)
            $ PatrolReactionFields(bOwnAction, Context.InputContext.AbilityTemplateName, SourceID, TargetID,
                BeforeHistoryIndex, HistoryCursor)
            $ HunkerResultFields(Context, SourceScope, TargetID, BeforeHistoryIndex, HistoryCursor, false)
            $ TargetHealthFields(TargetID, HistoryCursor));
        for (TargetIndex = 0; TargetIndex < Context.InputContext.MultiTargets.Length; ++TargetIndex)
        {
            TargetID = Context.InputContext.MultiTargets[TargetIndex].ObjectID;
            if (!IsOwnUnitAcrossResult(TargetID, HistoryCursor, BeforeHistoryIndex)
                && VisibleEnemies.Find('ObjectID', TargetID) == INDEX_NONE
                && BeforeActionEnemies.Find('ObjectID', TargetID) == INDEX_NONE)
                continue;
            if (TargetIndex >= Context.ResultContext.MultiTargetHitResults.Length)
                continue;
            Emit("result_target", "|history=" $ HistoryCursor $ "|source=" $ SourceID
                $ "|turn=" $ TurnAtHistory(HistoryCursor)
                $ "|source_scope=" $ SourceScope
                $ "|target=" $ TargetID $ "|ability=" $ Safe(AbilityName) $ AbilityIdentity
                $ "|target_index=" $ TargetIndex
                $ "|hit=" $ string(Context.ResultContext.MultiTargetHitResults[TargetIndex])
                $ HunkerResultFields(Context, SourceScope, TargetID, BeforeHistoryIndex, HistoryCursor, true)
                $ TargetHealthFields(TargetID, HistoryCursor));
        }
    }
    // A detail rejected inside the last frame means it was not fully drained.
    if (bLimitReported)
        --HistoryCursor;
    if (GapStart != INDEX_NONE)
        Emit("patrol_history_gap", "|first=" $ GapStart $ "|last=" $ HistoryCursor);
    // A partial frame can already have supplied native results. Charge it once.
    if (bLimitReported)
        RecordReservedDamage(NotificationHead, Budget - (Max(HistoryCursor, LastNativeDamageHistory) - FirstDetail));
}

/** Add exact adjacent health observations and a join key for a friendly
 * ability result. The key identifies a group, never one hit within it. */
function string TargetHealthFields(int TargetID, int HistoryIndex)
{
    local XComGameState_Unit BeforeUnit, AfterUnit;
    local string GroupField;

    if (TargetID <= 0 || HistoryIndex <= 0)
        return "";
    BeforeUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        TargetID, eReturnType_Reference, HistoryIndex - 1));
    AfterUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
        TargetID, eReturnType_Reference, HistoryIndex));
    if ((BeforeUnit != none && BeforeUnit.GetAssociatedPlayerID() == OwnerPlayerID)
        || (AfterUnit != none && AfterUnit.GetAssociatedPlayerID() == OwnerPlayerID))
        GroupField = "|target_scope=friendly|damage_group=" $ DamageGroupKey(HistoryIndex, TargetID);
    if (BeforeUnit == none || AfterUnit == none)
        return GroupField;
    return ObservedTargetHealthFields(BeforeUnit, AfterUnit) $ GroupField;
}

/** Format a known adjacent health pair shared by the ability and damage trace. */
private static function string ObservedTargetHealthFields(XComGameState_Unit BeforeUnit, XComGameState_Unit AfterUnit)
{
    return "|target_hp_before=" $ BeforeUnit.GetCurrentStat(eStat_HP)
        $ "|target_hp_after=" $ AfterUnit.GetCurrentStat(eStat_HP)
        $ "|target_alive_after=" $ AfterUnit.IsAlive()
        $ "|target_incapacitated_after=" $ AfterUnit.IsIncapacitated()
        $ "|target_bleeding_out_after=" $ AfterUnit.IsBleedingOut()
        $ "|target_shield_before=" $ BeforeUnit.GetCurrentStat(eStat_ShieldHP)
        $ "|target_shield_after=" $ AfterUnit.GetCurrentStat(eStat_ShieldHP);
}

/** Count visible links on the native area list. These are potential effects
 * of killing each source, separate from the per-target lethal floor. */
private static function CountAreaLinks(XComGameState_Unit Soldier, AvailableTarget Target,
    out int Released, out int Linked)
{
    local array<int> Seen;
    local StateObjectReference Ref;
    local int Friends, Zombies;
    local XComGameState_Unit Enemy;

    Released = 0;
    Linked = 0;
    foreach Target.AdditionalTargets(Ref)
    {
        if (Seen.Length >= 64)
            break;
        if (Seen.Find(Ref.ObjectID) != INDEX_NONE)
            continue;
        Seen.AddItem(Ref.ObjectID);
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || !Soldier.IsEnemyUnit(Enemy))
            continue;
        class'APX_CombatPlanner'.static.GetKnownSourceBenefits(Soldier, Enemy, Friends, Zombies);
        Released += Friends;
        Linked += Zombies;
    }
}

/** Freeze the current actor, action and target evidence before activation.
 * Prefer this decision's verified stationary shot slot. Other sources keep
 * the native preview read and the same raw pre-armor field meanings. */
function string ActionFields(XComGameState_Unit UnitState, string Kind,
    AvailableAction Action, int TargetIndex, float Score, optional APX_TargetAlternative Review)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit TargetUnit;
    local ShotBreakdown Breakdown;
    local WeaponDamageValue MinDamage, MaxDamage;
    local int TargetID, Chance, AllowsShield, ReleasedAllies, LinkedEnemies;
    local int ComboAbilityID, ComboTargetID, ComboFocus, ComboMargin;
    local float RetainedAttackValue;
    local bool bHasAPCombo;
    local array<StateObjectReference> VisibleEnemies;
    local string AbilityName, Reason, AbilityIdentity;

    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Action.AbilityObjectRef.ObjectID));
    AbilityIdentity = "";
    if (Ability != none && !Ability.bRemoved && Ability.ObjectID > 0
        && Ability.ObjectID == Action.AbilityObjectRef.ObjectID && Ability.OwnerStateObject.ObjectID == UnitState.ObjectID
        && UnitState.GetAssociatedPlayerID() == OwnerPlayerID && UnitState.GetTeam() == eTeam_XCom)
        AbilityIdentity = "|ability_id=" $ Action.AbilityObjectRef.ObjectID;
    AbilityName = "unknown";
    Reason = "unknown";
    Chance = -1;
    if (Ability != none)
    {
        AbilityName = string(Ability.GetMyTemplateName());
        Reason = class'APX_CombatPlanner'.static.GetActionReason(UnitState, Ability.GetMyTemplateName(), Ability);
        if (Ability.GetMyTemplateName() == 'ThrowGrenade' || Ability.GetMyTemplateName() == 'LaunchGrenade')
            Reason = "explosive_area_attack";
        if (class'APX_ActionEconomy'.static.IsSupportedPreparation(Ability.GetMyTemplateName()))
        {
            class'APX_MissionPlanner'.static.GetVisibleThreats(UnitState, VisibleEnemies);
            ComboFocus = 0;
            ComboMargin = -1;
            if (Review != none)
            {
                ComboFocus = Review.ComboFocusID;
                ComboMargin = Review.ComboCivilianMargin;
            }
            bHasAPCombo = class'APX_ActionEconomy'.static.GetRetainedAttack(UnitState, Ability,
                VisibleEnemies, ComboAbilityID, ComboTargetID, RetainedAttackValue, none, ComboFocus, ComboMargin);
        }
    }
    if (TargetIndex >= 0 && TargetIndex < Action.AvailableTargets.Length)
    {
        TargetID = Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID;
        if (TargetID == 0 && Reason == "explosive_area_attack")
            CountAreaLinks(UnitState, Action.AvailableTargets[TargetIndex], ReleasedAllies, LinkedEnemies);
        TargetUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
        if (Ability != none && Ability.GetMyTemplate() != none && TargetUnit != none
            && Ability.GetMyTemplate().AbilityToHitCalc != none)
        {
            if (Review != none && (Ability.GetMyTemplateName() == 'StandardShot'
                || Ability.GetMyTemplateName() == 'SniperStandardFire' || Ability.GetMyTemplateName() == 'PistolStandardShot'))
                Chance = Review.ReadPreview(UnitState, Action, TargetIndex, MinDamage, MaxDamage);
            if (Chance < 0)
            {
                Chance = Ability.GetShotBreakdown(Action.AvailableTargets[TargetIndex], Breakdown);
                Ability.GetDamagePreview(Action.AvailableTargets[TargetIndex].PrimaryTarget,
                    MinDamage, MaxDamage, AllowsShield);
            }
            class'APX_CombatPlanner'.static.GetKnownSourceBenefits(UnitState, TargetUnit,
                ReleasedAllies, LinkedEnemies);
        }
    }
    return "|kind=" $ Safe(Kind) $ "|unit=" $ UnitState.ObjectID
        $ "|ability=" $ Safe(AbilityName) $ AbilityIdentity $ "|reason=" $ Safe(Reason) $ "|target=" $ TargetID
        $ "|target_index=" $ TargetIndex $ "|score=" $ Score $ "|chance=" $ Chance
        $ "|raw_min_damage=" $ MinDamage.Damage $ "|raw_max_damage=" $ MaxDamage.Damage
        $ "|ap_combo_available=" $ bHasAPCombo
        $ "|ap_combo_followup_ability_id=" $ ComboAbilityID $ "|ap_combo_followup_target=" $ ComboTargetID
        $ "|ap_combo_retained_attack_value=" $ RetainedAttackValue
        $ "|ap_combo_model=current_legal_attack_after_stationary_preparation"
        $ "|known_released_allies=" $ ReleasedAllies $ "|known_linked_enemies=" $ LinkedEnemies;
}

/** Emit the candidate's existing native preview without the final comparison. */
function CandidateAction(XComGameState_Unit UnitState, string Kind,
    AvailableAction Action, int TargetIndex, float Score, optional APX_TargetAlternative Review)
{
    Emit("candidate", ActionFields(UnitState, Kind, Action, TargetIndex, Score, Review));
}

/** Describe a candidate or selected route while its AP and tactical context are still current. */
/** Encode XYZ without dropping height. Never present a truncated path as complete. */
static function string RouteTiles(array<TTile> Tiles)
{
    local TTile Step;
    local string Route;

    if (Tiles.Length < 2)
        return "missing";
    if (Tiles.Length > 48)
        return "over_limit";
    Route = "p";
    foreach Tiles(Step)
    {
        Route = Route $ "/" $ Step.X $ "," $ Step.Y $ "," $ Step.Z;
    }
    return Route;
}

/** Read the unit's own SDK path, excluding autonomous Gremlin movement.
 * Context path and committed location are separate facts on interruption. */
private static function string MoveContextRoute(XComGameStateContext_Ability Context, int ActorID)
{
    local int Index, Found;

    Found = -1;
    if (Context.InputContext.MovementPaths.Length > 16)
        return "over_limit";
    for (Index = 0; Index < Context.InputContext.MovementPaths.Length; ++Index)
    {
        if (Context.InputContext.MovementPaths[Index].MovingUnitRef.ObjectID != ActorID)
            continue;
        if (Found >= 0)
            return "ambiguous";
        Found = Index;
    }
    if (Found < 0)
        return "missing";
    return RouteTiles(Context.InputContext.MovementPaths[Found].MovementTiles);
}

/** Record the candidate path at evaluation time alongside its projected destination. */
function string MoveFields(XComGameState_Unit UnitState, const out array<TTile> Path, float Score)
{
    local array<StateObjectReference> VisibleEnemies;
    local TTile Destination;
    local float CurrentRisk, CandidateRisk, SupportScore, BestAttackNow, BestAttackAfterMove;
    local float NativeAttackValue, ProjectedAttackValue;
    local int ForecastTarget, NativeChance, ProjectedChance;
    local bool bHasForecast;

    if (Path.Length == 0)
        return "|kind=move|unit=" $ UnitState.ObjectID $ "|score=" $ Score $ "|path_tiles=0";
    Destination = Path[Path.Length - 1];
    class'APX_MissionPlanner'.static.GetVisibleThreats(UnitState, VisibleEnemies);
    CurrentRisk = class'APX_MissionPlanner'.static.ExposureRisk(UnitState, UnitState.TileLocation, VisibleEnemies);
    CandidateRisk = class'APX_MissionPlanner'.static.ExposureRisk(UnitState, Destination, VisibleEnemies);
    SupportScore = class'APX_MissionPlanner'.static.SquadPositionScore(UnitState, Destination);
    class'APX_MissionPlanner'.static.GetMoveAttackOptions(UnitState, VisibleEnemies,
        BestAttackNow, BestAttackAfterMove);
    bHasForecast = class'APX_RepositionPlanner'.static.EvaluateDestination(UnitState, Destination,
        ForecastTarget, NativeChance, ProjectedChance, NativeAttackValue, ProjectedAttackValue);
    return "|kind=move|unit=" $ UnitState.ObjectID $ "|score=" $ Score
        $ "|planned_route=" $ RouteTiles(Path)
        $ "|path_tiles=" $ Path.Length $ "|x=" $ Path[Path.Length - 1].X
        $ "|y=" $ Path[Path.Length - 1].Y $ "|z=" $ Path[Path.Length - 1].Z
        $ "|ap_before=" $ UnitState.NumActionPoints() $ "|visible_threats=" $ VisibleEnemies.Length
        $ "|current_risk=" $ CurrentRisk $ "|candidate_risk=" $ CandidateRisk
        $ "|support_score=" $ SupportScore
        $ "|current_poison_cloud=" $ class'APX_HazardKnowledge'.static.IsKnownPoisonCloudAtTile(
            UnitState, UnitState.TileLocation)
        $ "|destination_poison_cloud=" $ class'APX_HazardKnowledge'.static.IsKnownPoisonCloudAtTile(
            UnitState, Destination)
        $ "|needs_poison_escape=" $ class'APX_HazardKnowledge'.static.NeedsPoisonEscape(UnitState)
        $ "|offensive_forecast=" $ bHasForecast $ "|forecast_target=" $ ForecastTarget
        $ "|native_chance_now=" $ NativeChance $ "|projected_chance=" $ ProjectedChance
        $ "|projected_attack_value=" $ ProjectedAttackValue
        $ "|forecast_model=bounded_geometry"
        $ "|best_attack_now=" $ BestAttackNow $ "|best_attack_after_move_ap=" $ BestAttackAfterMove
        $ "|potential_attack_loss=" $ FMax(0.0, BestAttackNow - BestAttackAfterMove);
}

function CandidateMove(XComGameState_Unit UnitState, const out array<TTile> Path, float Score)
{
    Emit("candidate", MoveFields(UnitState, Path, Score));
}

// Capture the preview before dispatch. Activation can replace the global rules
// cache or consume ammunition; its post-action preview is not decision evidence.
/** Freeze the selected attack comparison and reload facts on the same record
 * before native submission. Other action types supply empty TargetFields.
 */
function PrepareChosenAction(XComGameState_Unit UnitState, AvailableAction Action,
    int TargetIndex, float Score, optional string TargetFields, optional APX_TargetAlternative Review)
{
    local XComGameState_Ability Ability;

    PreparedChoiceFields = ActionFields(UnitState, "action", Action, TargetIndex, Score, Review);
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    PreparedChoiceFields $= class'APX_CombatPlanner'.static.DescribeReloadReserve(UnitState, Ability);
    PreparedChoiceFields $= TargetFields;
}

// Freeze the chosen center and each known affected unit, not the last center
// considered by the area planner. These records are previews; chosen.accepted
// and subsequent result_target records establish submission and actual damage.
function PrepareChosenArea(XComGameState_Unit UnitState, AvailableAction Action,
    int TargetIndex, float Score, vector AimLocation, const out array<vector> Locations)
{
    local vector Impact;
    local int PreviewTargets;

    if (UnitState == none || UnitState.GetAssociatedPlayerID() != OwnerPlayerID)
        return;
    PreparedChoiceFields = ActionFields(UnitState, "area", Action, TargetIndex, Score)
        $ "|aim_x=" $ AimLocation.X $ "|aim_y=" $ AimLocation.Y $ "|aim_z=" $ AimLocation.Z;
    if (Locations.Length == 1)
    {
        Impact = Locations[0];
        PreparedChoiceFields $= "|impact_x=" $ Impact.X $ "|impact_y=" $ Impact.Y $ "|impact_z=" $ Impact.Z;
    }
    PreviewTargets = RecordAreaTargetPreviews(UnitState, Action, TargetIndex);
    PreparedChoiceFields $= "|preview_targets=" $ PreviewTargets;
}

function int RecordAreaTargetPreviews(XComGameState_Unit UnitState,
    AvailableAction Action, int TargetIndex)
{
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local XComGameState_Item SourceWeapon, Ammo;
    local X2GrenadeTemplate Grenade;
    local AvailableTarget SelectedTarget;
    local array<StateObjectReference> VisibleUnits;
    local StateObjectReference TargetRef;
    local XComGameState_Unit TargetUnit;
    local array<X2Effect> Effects;
    local X2Effect Effect;
    local WeaponDamageValue MinDamage, MaxDamage, EmptyDamage;
    local float RawMin, RawMax, MinTotal, MaxTotal, Armor;
    local int AllowsShield, Count, CurrentHistory;
    local bool bOwnTarget, bFalloff;
    local string Scope;

    if (UnitState == none || UnitState.GetAssociatedPlayerID() != OwnerPlayerID
        || TargetIndex < 0 || TargetIndex >= Action.AvailableTargets.Length)
        return 0;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID
        || (Ability.GetMyTemplateName() != 'ThrowGrenade' && Ability.GetMyTemplateName() != 'LaunchGrenade'))
        return 0;
    Template = Ability.GetMyTemplate();
    SourceWeapon = Ability.GetSourceWeapon();
    if (Template == none || SourceWeapon == none)
        return 0;
    Ammo = Ability.GetSourceAmmo();
    if (Ammo != none)
        Grenade = X2GrenadeTemplate(Ammo.GetMyTemplate());
    else if (Template.bUseLaunchedGrenadeEffects)
        Grenade = X2GrenadeTemplate(SourceWeapon.GetLoadedAmmoTemplate(Ability));
    else if (Template.bUseThrownGrenadeEffects)
        Grenade = X2GrenadeTemplate(SourceWeapon.GetMyTemplate());
    if (Grenade == none || (Grenade.DataName != 'FragGrenade' && Grenade.DataName != 'AlienGrenade'))
        return 0;
    if (Template.bUseLaunchedGrenadeEffects)
        Effects = Grenade.LaunchedGrenadeEffects;
    else
        Effects = Grenade.ThrownGrenadeEffects;
    SelectedTarget = Action.AvailableTargets[TargetIndex];
    CurrentHistory = `XCOMHISTORY.GetCurrentHistoryIndex();
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleObjectsForPlayer(OwnerPlayerID, VisibleUnits);
    bFalloff = `SecondWaveEnabled('ExplosiveFalloff');
    foreach SelectedTarget.AdditionalTargets(TargetRef)
    {
        if (Count >= 64)
            break;
        // Test visibility before reading target health, armor or effects.
        bOwnTarget = IsOwnUnitAt(TargetRef.ObjectID, CurrentHistory);
        if (!bOwnTarget && VisibleUnits.Find('ObjectID', TargetRef.ObjectID) == INDEX_NONE)
            continue;
        TargetUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetRef.ObjectID));
        if (TargetUnit == none || TargetUnit.GetMyTemplate().bIsCosmetic)
            continue;
        RawMin = 0.0;
        RawMax = 0.0;
        MinTotal = 0.0;
        MaxTotal = 0.0;
        Armor = TargetUnit.GetArmorMitigationForUnitFlag();
        foreach Effects(Effect)
        {
            if (Effect == none)
                continue;
            MinDamage = EmptyDamage;
            MaxDamage = EmptyDamage;
            AllowsShield = 0;
            // Grenades use secondary effects. Ability.GetDamagePreview on the
            // empty primary target would misleadingly report zero damage.
            Effect.GetDamagePreview(TargetRef, Ability, false, MinDamage, MaxDamage, AllowsShield);
            RawMin += MinDamage.Damage;
            RawMax += MaxDamage.Damage;
            if (X2Effect_ApplyWeaponDamage(Effect) != none
                && X2Effect_ApplyWeaponDamage(Effect).bIgnoreArmor)
            {
                MinTotal += MinDamage.Damage;
                MaxTotal += MaxDamage.Damage;
            }
            else
            {
                MinTotal += class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
                    MinDamage.Damage, Armor, MinDamage.Pierce, 1);
                MaxTotal += class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
                    MaxDamage.Damage, Armor, MaxDamage.Pierce, 1);
            }
        }
        // The stock preview omits explosive falloff. Preserve the raw preview
        // and flag its limitation; do not present its minimum as a safe floor.
        if (bFalloff)
            MinTotal = 0.0;
        Scope = bOwnTarget ? "friendly" : "visible";
        Emit("area_target_preview", "|source=" $ UnitState.ObjectID $ "|target=" $ TargetRef.ObjectID
            $ "|ability=" $ Ability.GetMyTemplateName() $ "|target_scope=" $ Scope
            $ "|target_hp=" $ TargetUnit.GetCurrentStat(eStat_HP)
            $ "|target_shield=" $ TargetUnit.GetCurrentStat(eStat_ShieldHP)
            $ "|preview_raw_min_damage=" $ RawMin $ "|preview_raw_max_damage=" $ RawMax
            $ "|preview_min_damage=" $ MinTotal $ "|preview_max_damage=" $ MaxTotal
            $ "|explosive_falloff=" $ bFalloff);
        ++Count;
    }
    return Count;
}

/** Freeze the selected route, turn and AP against one verified pre-submission head.
 * A new validated preparation also flushes any older pending reply first.
 */
function PrepareChosenMove(XComGameState_Unit UnitState, const out array<TTile> Path, float Score)
{
    PreparedMoveUnitID = 0;
    if (UnitState == none || UnitState.ObjectID <= 0 || UnitState.GetAssociatedPlayerID() != OwnerPlayerID
        || Path.Length < 2 || !IsRecordingMission())
        return;
    PreparedChoiceFields = MoveFields(UnitState, Path, Score)
        $ "|turn=" $ TurnAtHistory(LastObservedMissionHistory)
        $ "|history_before=" $ LastObservedMissionHistory;
    PreparedMoveUnitID = UnitState.ObjectID;
    if (Sequence + 1 < DetailLimit())
        RecordMoveThreatPreviews(UnitState, Path);
}

/** Nominate one same-height side step relative to the main approach axis. */
static function bool NominateFlankProbeTile(TTile EnemyTile, TTile TargetTile, out TTile FiringTile)
{
    local int DeltaX, DeltaY;

    FiringTile = EnemyTile;
    DeltaX = TargetTile.X - EnemyTile.X;
    DeltaY = TargetTile.Y - EnemyTile.Y;
    if (EnemyTile.Z != TargetTile.Z || (DeltaX == 0 && DeltaY == 0))
        return false;
    if (Abs(DeltaX) >= Abs(DeltaY))
        FiringTile.Y += (DeltaY < 0 ? -1 : 1);
    else
        FiringTile.X += (DeltaX < 0 ? -1 : 1);
    return true;
}

/** Record diagnostic costs and the measurement outcome for a modifier candidate.
 * An incomplete ordinary-edge scan leaves both measured sums unknown.
 */
private static function string DescribeFlankModifierCosts(float SolverCost, float PlainCost,
    float ModifierSum, name MeasurementReason)
{
    local string Fields;

    if (SolverCost <= 0.0)
        return "";
    Fields = "|flank_modifier_solver_cost=" $ SolverCost
        $ "|flank_modifier_measurement_reason=" $ MeasurementReason;
    if (PlainCost <= 0.0)
        return Fields $ "|flank_modifier_plain_cost=unknown|flank_modifier_sum=unknown";
    return Fields $ "|flank_modifier_plain_cost=" $ PlainCost $ "|flank_modifier_sum=" $ ModifierSum;
}

/** Freeze one speculative enemy move and shot as fields on the existing threat record.
 * Include a cached traversal count only when a stable route read rejected that list.
 */
private function string DescribeFlankProbe(XComGameState_Unit UnitState,
    XComGameState_Unit Enemy, TTile Destination, const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameStateHistory History;
    local XComWorldData World;
    local XComGameState_Ability Move, Shot;
    local TTile FiringTile, Origin;
    local array<TTile> Path;
    local int HistoryIndex, Rebuilds, RouteStatus, ShotStatus, Assessment;
    local int EffectFlags, ShotCoverLevel, PostMoveAP, RejectedTraversalCount;
    local float PathCost, DiagnosticSolverCost, DiagnosticPlainCost, DiagnosticModifierSum;
    local name RouteReason, DiagnosticMeasurementReason;
    local string TraversalEvidence;

    History = `XCOMHISTORY;
    World = `XWORLD;
    if (History == none || World == none)
        return "";
    HistoryIndex = History.GetCurrentHistoryIndex();
    Rebuilds = World.NumRebuilds;
    Origin = Enemy.TileLocation;
    if (!NominateFlankProbeTile(Origin, Destination, FiringTile))
        return "|flank_probe=unsupported_geometry";
    if (!class'APX_FlankForecast'.static.FindProbeActions(
            UnitState, Enemy, HistoryIndex, VisibleEnemies, Move, Shot))
        return "|flank_probe=unsupported_actions";
    PathCost = 0.0;
    DiagnosticSolverCost = 0.0;
    DiagnosticPlainCost = 0.0;
    DiagnosticModifierSum = 0.0;
    DiagnosticMeasurementReason = '';
    RejectedTraversalCount = -1;
    RouteReason = 'snapshot_unconfirmed';
    EffectFlags = 0;
    ShotCoverLevel = class'APX_FlankForecast'.const.Unknown;
    PostMoveAP = class'APX_FlankForecast'.const.Unknown;
    RouteStatus = class'APX_FlankRoute'.static.Read(
        UnitState, Enemy, HistoryIndex, Origin, FiringTile, Path, PathCost, VisibleEnemies, RouteReason,
        DiagnosticSolverCost, DiagnosticPlainCost, DiagnosticModifierSum, DiagnosticMeasurementReason,
        RejectedTraversalCount);
    ShotStatus = class'APX_FlankForecast'.static.ReadDirectShot(
        UnitState, Enemy, Shot, HistoryIndex, FiringTile, Destination, VisibleEnemies);
    Assessment = class'APX_FlankForecast'.static.Assess(
        UnitState, Enemy, Move, Shot, HistoryIndex, FiringTile, Destination,
        Path, PathCost, RouteStatus, ShotStatus, EffectFlags, ShotCoverLevel, VisibleEnemies, PostMoveAP);
    if (History != `XCOMHISTORY || HistoryIndex != History.GetCurrentHistoryIndex()
        || World != `XWORLD || World.NumRebuilds != Rebuilds)
        return "|flank_probe=stale";
    TraversalEvidence = "";
    if (RejectedTraversalCount >= 0)
        TraversalEvidence = "|flank_rejected_traversal_count=" $ RejectedTraversalCount;

    return "|flank_probe=nominal_adjacent|flank_history=" $ HistoryIndex
        $ "|flank_x=" $ FiringTile.X $ "|flank_y=" $ FiringTile.Y $ "|flank_z=" $ FiringTile.Z
        $ "|flank_move_ability=" $ Move.ObjectID $ "|flank_shot_ability=" $ Shot.ObjectID
        $ "|flank_route_status=" $ RouteStatus $ "|flank_route_reason=" $ RouteReason
        $ "|flank_path_cost=" $ PathCost
        $ "|flank_shot_status=" $ ShotStatus $ "|flank_assessment=" $ Assessment
        $ "|flank_ap_after_move=" $ PostMoveAP $ "|flank_shot_cover=" $ ShotCoverLevel
        $ DescribeFlankModifierCosts(DiagnosticSolverCost, DiagnosticPlainCost, DiagnosticModifierSum,
            DiagnosticMeasurementReason)
        $ TraversalEvidence;
}

/** Optional traces for the selected route only. Keep the last ordinary slot
 * available for the native response, even with multiple visible enemies.
 */
function RecordMoveThreatPreviews(XComGameState_Unit UnitState, const out array<TTile> Path)
{
    local array<StateObjectReference> VisibleEnemies;
    local StateObjectReference EnemyRef;
    local XComGameState_Unit Enemy;
    local TTile CurrentTile, DestinationTile, EnemyTile;
    local vector CurrentLocation, DestinationLocation, EnemyLocation;
    local GameRulesCache_VisibilityInfo CurrentVisibility, DestinationVisibility;
    local float Angle, MeleeReach, Weight, TargetWeight;
    local string CurrentCover, DestinationCover, FlankFields;
    local bool bCurrentLOS, bDestinationLOS, bCurrentDefaultView, bDestinationDefaultView;
    local bool bMayProbeFlank;
    local int Count, MarkedAimBonus;

    if (UnitState == none || UnitState.GetAssociatedPlayerID() != OwnerPlayerID || Path.Length < 2)
        return;
    MarkedAimBonus = class'APX_EnemyKnowledge'.static.KnownMarkedAimBonus(UnitState);
    TargetWeight = class'APX_EnemyKnowledge'.static.TargetStatusWeight(UnitState);
    CurrentTile = UnitState.TileLocation;
    DestinationTile = Path[Path.Length - 1];
    CurrentLocation = `XWORLD.GetPositionFromTileCoordinates(CurrentTile);
    DestinationLocation = `XWORLD.GetPositionFromTileCoordinates(DestinationTile);
    bMayProbeFlank = !UnitState.IsConcealed() && IsRecordingMission();
    class'APX_MissionPlanner'.static.GetVisibleThreats(UnitState, VisibleEnemies);
    foreach VisibleEnemies(EnemyRef)
    {
        if (Count >= 64 || Sequence + 1 >= DetailLimit())
            break;
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(UnitState, Enemy, VisibleEnemies))
            continue;
        EnemyTile = Enemy.TileLocation;
        EnemyLocation = `XWORLD.GetPositionFromTileCoordinates(EnemyTile);
        CurrentCover = string(`XWORLD.GetCoverTypeForTarget(EnemyLocation, CurrentLocation, Angle));
        DestinationCover = string(`XWORLD.GetCoverTypeForTarget(EnemyLocation, DestinationLocation, Angle));
        bCurrentLOS = `XWORLD.CanSeeTileToTile(EnemyTile, CurrentTile, CurrentVisibility);
        bDestinationLOS = `XWORLD.CanSeeTileToTile(EnemyTile, DestinationTile, DestinationVisibility);
        // Stock Bind validation uses bVisibleFromDefault from this query but
        // explicitly checks cover separately: tile LOS does not fill TargetCover.
        bCurrentDefaultView = bCurrentLOS && CurrentVisibility.bVisibleFromDefault;
        bDestinationDefaultView = bDestinationLOS && DestinationVisibility.bVisibleFromDefault;
        MeleeReach = class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy);
        Weight = class'APX_EnemyKnowledge'.static.ThreatWeight(Enemy);
        FlankFields = "";
        if (bMayProbeFlank && (bCurrentLOS || bDestinationLOS)
            && Sequence < DetailLimit() && !Enemy.IsMeleeOnly()
            && Enemy.GetMyTemplate().UnitSize == 1 && Enemy.GetMyTemplate().bCanUse_eTraversal_Normal
            && !Enemy.GetMyTemplate().bCanUse_eTraversal_Flying)
        {
            bMayProbeFlank = false;
            FlankFields = DescribeFlankProbe(UnitState, Enemy, DestinationTile, VisibleEnemies);
        }
        Emit("move_threat_preview", "|source=" $ UnitState.ObjectID $ "|enemy=" $ Enemy.ObjectID
            $ "|enemy_template=" $ Enemy.GetMyTemplateName() $ "|melee_only=" $ Enemy.IsMeleeOnly()
            $ "|melee_threat_reach=" $ MeleeReach $ "|threat_weight=" $ Weight
            $ "|marked_aim_bonus=" $ MarkedAimBonus $ "|target_status_weight=" $ TargetWeight
            $ "|current_distance=" $ class'APX_MissionPlanner'.static.TileDistance(CurrentTile, EnemyTile)
            $ "|destination_distance=" $ class'APX_MissionPlanner'.static.TileDistance(DestinationTile, EnemyTile)
            $ "|current_threat_risk=" $ class'APX_MissionPlanner'.static.ThreatRiskAtTile(UnitState, Enemy, CurrentTile, MeleeReach, Weight)
            $ "|destination_threat_risk=" $ class'APX_MissionPlanner'.static.ThreatRiskAtTile(UnitState, Enemy, DestinationTile, MeleeReach, Weight)
            $ "|current_cover=" $ CurrentCover $ "|destination_cover=" $ DestinationCover
            $ "|current_los=" $ bCurrentLOS $ "|destination_los=" $ bDestinationLOS
            $ "|current_default_view=" $ bCurrentDefaultView
            $ "|destination_default_view=" $ bDestinationDefaultView $ FlankFields);
        ++Count;
    }
}

function ChosenAction(XComGameState_Unit UnitState, AvailableAction Action,
    int TargetIndex, float Score, bool bAccepted)
{
    if (PreparedChoiceFields == "")
        PreparedChoiceFields = "|kind=action|unit=" $ UnitState.ObjectID
            $ "|score=" $ Score $ "|preview_missing=true";
    Emit("chosen", PreparedChoiceFields $ "|accepted=" $ bAccepted);
}

/** Publish at most one stored response after all recording identity checks.
 * Replaying this diagnostic never calls a game action or reconstructs its AP.
 */
private function FlushMoveReceipt()
{
    if (PendingMoveFields == "")
        return;
    Emit("chosen", PendingMoveFields, false, PendingMoveDecision);
    PendingMoveFields = "";
    PendingMoveDecision = 0;
}

/** Consume the frozen preview exactly once. The native boolean describes
 * submission only. A transient view delays the receipt until a stable poll.
 */
function ChosenMove(XComGameState_Unit UnitState, const out array<TTile> Path,
    float Score, bool bAccepted, string MovePlanner, optional string ContactEvidence)
{
    local string ContactFields;

    if (PreparedMoveUnitID <= 0 || UnitState == none || PreparedMoveUnitID != UnitState.ObjectID
        || PreparedChoiceFields == "" || PendingMoveFields != "" || bFinished || bLimitReported)
        return;
    PreparedMoveUnitID = 0;
    if (ContactEvidence != "")
        ContactFields = "|route_contact_assessment=" $ Safe(ContactEvidence);
    PendingMoveDecision = Decision;
    PendingMoveFields = PreparedChoiceFields $ "|move_planner=" $ MovePlanner $ "|accepted=" $ bAccepted
        $ ContactFields $ "|move_response=native_return";
    PreparedChoiceFields = "";
    // A successful identity check flushes the reply immediately.
    if (!IsRecordingMission() && !bRecordingEpochInvalid && PendingMoveFields != "")
        PendingMoveFields $= "|response_deferred=true";
}

/** Keep the existing controller tick available while the native end settles. */
function bool AwaitingTerminalScore()
{
    return bWaitingForTerminalScore && !bFinished;
}

/** Rate-limit the waiting period in controller seconds. Teardown can close
 * immediately even if the final score window never opened. */
private function bool TerminalScoreProbeDue(string Reason, float DeltaTime)
{
    local float Elapsed;

    if (!bWaitingForTerminalScore || Reason != "tactical_game_ended")
        return true;
    Elapsed = FMax(0.0, DeltaTime);
    TerminalScoreElapsed += Elapsed;
    UntilTerminalScoreProbe -= Elapsed;
    if (UntilTerminalScoreProbe > 0.0 && TerminalScoreElapsed < TerminalScoreWaitSeconds)
        return false;
    UntilTerminalScoreProbe = TerminalScoreProbeSeconds;
    return true;
}

/** Close the original session without consulting a replacement world's
 * winner, score or pending frames. Keep the legacy event and reason intact.
 */
private function CloseLostRecording()
{
    local string Unverified;

    if (!bStarted || bFinished)
        return;
    if (PendingMoveFields != "")
        Unverified = "|unverified_move_decision=" $ PendingMoveDecision;
    PendingMoveFields = "";
    Emit("recording_context_lost", "|reason=history_or_mission_changed"
        $ "|history=" $ HistoryCursor $ "|details_truncated=" $ bLimitReported
        $ "|damage_reserve_exhausted=" $ bDamageLimitReached
        $ Unverified $ RecordingContextFields(), true);
    UnregisterScoreObservers();
    bFinished = true;
}

/**
 * Retry a temporary view on the existing terminal clock. A real rollback,
 * teardown or timeout must still close once without borrowing another result.
 */
private function bool DeferRecordingClose(string Reason)
{
    if (Reason != "tactical_game_ended" || bRecordingEpochInvalid
        || TerminalScoreElapsed >= TerminalScoreWaitSeconds)
        return false;
    if (CurrentContextIssue != "latent_update" && CurrentContextIssue != "tentative_interrupt"
        && CurrentContextIssue != "frame_unavailable")
        return false;
    bWaitingForTerminalScore = true;
    UntilTerminalScoreProbe = TerminalScoreProbeSeconds;
    return true;
}

/** Close exactly once in the original epoch, with a separate native score snapshot and outcome.
 * Preserve the actual number of pending detail frames, including after the cap.
 */
function Finish(string Reason, optional float DeltaTime)
{
    local XComGameState_BattleData BattleData;
    local string Outcome, Settlement;
    local int PendingHistory, NativeEndIndex;
    local bool bNativeTacticalEnd;

    if (!bStarted || bFinished || !TerminalScoreProbeDue(Reason, DeltaTime))
        return;
    if (!IsRecordingMission(true))
    {
        if (!DeferRecordingClose(Reason))
            CloseLostRecording();
        return;
    }
    if (`XCOMHISTORY != none)
    {
        PendingHistory = Max(0, `XCOMHISTORY.GetCurrentHistoryIndex() - HistoryCursor);
        BattleData = XComGameState_BattleData(`XCOMHISTORY.GetSingleGameStateObjectForClass(
            class'XComGameState_BattleData', true));
    }
    bNativeTacticalEnd = Reason == "tactical_game_ended";
    NativeEndIndex = INDEX_NONE;
    if (bHasLadderScore && (bNativeTacticalEnd || (bWaitingForTerminalScore && Reason == "controller_destroyed")))
    {
        NativeEndIndex = class'APX_MissionScore'.static.CommittedLegacyEndIndex(
            RecordedRules, RecordedHistory, RecordedStartFrame, RecordedStartStateIndex, BattleData);
        if (bNativeTacticalEnd && NativeEndIndex < 0 && TerminalScoreElapsed < TerminalScoreWaitSeconds)
        {
            bWaitingForTerminalScore = true;
            UntilTerminalScoreProbe = TerminalScoreProbeSeconds;
            return;
        }
        if (NativeEndIndex >= 0)
        {
            bNativeTacticalEnd = true;
            Reason = "tactical_game_ended";
        }
    }
    // HasTacticalGameEnded can become true while the last action and winner
    // are still being committed. The controller retries Finish on later ticks.
    // Wait for authoritative battle data instead of freezing a partial snapshot
    // and treating the default false bLocalPlayerWon value as a loss.
    if (bNativeTacticalEnd && !bHasLadderScore
        && (BattleData == none || BattleData.VictoriousPlayer.ObjectID == 0))
    {
        if (!bEndPending || LastEndHistory != HistoryCursor + PendingHistory)
        {
            bEndPending = true;
            LastEndHistory = HistoryCursor + PendingHistory;
            Observe("ending");
            Emit("ending", "|reason=" $ Safe(Reason) $ "|outcome=unknown"
                $ "|history=" $ LastEndHistory);
        }
        return;
    }
    // At timeout and on teardown do not reopen tactical detail polling while
    // the same native score safety gate is still closed.
    if (!bWaitingForTerminalScore || class'APX_MissionScore'.static.CanReadScoreNow())
        Observe("finish");
    else if (bLimitReported)
        RecordResults();
    // A detail callback may have invalidated the recording during Observe.
    // Revalidate before deriving pending frames or attaching a native result.
    if (!IsRecordingMission(true))
    {
        if (!DeferRecordingClose(Reason))
            CloseLostRecording();
        return;
    }
    PendingHistory = Max(0, LastObservedMissionHistory - HistoryCursor);
    Settlement = RecordTerminalGameScore(bNativeTacticalEnd, BattleData, NativeEndIndex);
    if (CurrentContextIssue != "")
    {
        if (!DeferRecordingClose(Reason))
            CloseLostRecording();
        return;
    }
    Outcome = "unknown";
    if (BattleData != none && BattleData.VictoriousPlayer.ObjectID != 0)
        Outcome = BattleData.bLocalPlayerWon ? "win" : "loss";
    Emit("end", "|reason=" $ Safe(Reason) $ "|outcome=" $ Outcome
        $ "|history=" $ HistoryCursor $ "|history_pending=" $ PendingHistory
        $ "|details_truncated=" $ bLimitReported
        $ "|damage_reserve_exhausted=" $ bDamageLimitReached $ Settlement $ RecordingContextFields(), true);
    UnregisterScoreObservers();
    bFinished = true;
}
