/**
 * Read the native required civilian-rescue objective and its saved counter.
 * The current contract covers the installed ChallengeTerror family. This
 * observer never enumerates civilian units, interprets localized text,
 * changes timers, submits state, or makes a tactical decision.
 */
class APX_CivilianRescueKnowledge extends Object
    dependson(X2StrategyGameRulesetDataStructures);

/** -1 unknown, 0 no supported unmet rescue objective, 1 open, 2 completed.
 * The installed TLE definitions identify the family and required objective;
 * a map name, optional VIP rescue, or a displayed timer is not that evidence.
 * Unsupported civilian-target missions remain unknown, not pressure-free.
 */
static function int RescueObjectivePhase(XComGameState_BattleData BattleData)
{
    local int Index, Matches, Phase;

    if (BattleData == none || BattleData.bMissionAborted
        || BattleData.MapData.ActiveMission.sType == ""
        || BattleData.MapData.ActiveMission.MissionObjectives.Length < 1
        || BattleData.MapData.ActiveMission.MissionObjectives.Length > 64)
        return -1;

    if (BattleData.MapData.ActiveMission.MissionFamily != "ChallengeTerror")
    {
        if (BattleData.MapData.ActiveMission.CiviliansAreAlienTargets)
            return -1;
        for (Index = 0; Index < BattleData.MapData.ActiveMission.MissionObjectives.Length; ++Index)
        {
            if (BattleData.MapData.ActiveMission.MissionObjectives[Index].ObjectiveName == 'Rescue'
                || BattleData.MapData.ActiveMission.MissionObjectives[Index].ObjectiveName == 'SaveCivilians'
                || BattleData.MapData.ActiveMission.MissionObjectives[Index].ObjectiveName == 'Rescue_T1')
                return -1;
        }
        return 0;
    }

    if (!BattleData.MapData.ActiveMission.CiviliansAreAlienTargets)
        return -1;
    for (Index = 0; Index < BattleData.MapData.ActiveMission.MissionObjectives.Length; ++Index)
    {
        if (BattleData.MapData.ActiveMission.MissionObjectives[Index].ObjectiveName != 'Rescue')
            continue;
        ++Matches;
        if (!BattleData.MapData.ActiveMission.MissionObjectives[Index].bIsStrategyObjective)
            return -1;
        Phase = 1;
        if (BattleData.MapData.ActiveMission.MissionObjectives[Index].bCompleted)
            Phase = 2;
    }
    if (Matches != 1)
        return -1;
    return Phase;
}

/** Identify the native mission counter by its exact stable identity, not text.
 * The stock sequence action writes CounterLabel with the current mission type.
 * The civilian image tuple distinguishes it from evidence/crate counters.
 */
static function bool IsCivilianCounter(ObjectiveDisplayInfo Info, string MissionType)
{
    return MissionType != "" && Info.MissionType == MissionType
        && Info.DisplayLabel == class'XComGameState_ObjectivesList'.const.CounterDisplayLabel
        && !Info.HideInTactical && !Info.GPObjective && !Info.bIsDarkEvent
        && Info.CounterHaveImage == class'UIUtilities_Image'.const.ObjectivesListCounter_Civilians_Rescued
        && Info.CounterAvailableImage == class'UIUtilities_Image'.const.ObjectivesListCounter_Civilians_Available
        && Info.CounterLostImage == class'UIUtilities_Image'.const.ObjectivesListCounter_Civilians_Dead;
}

/** Return unmet count, or -1 for an invalid/unavailable required count.
 * A displayed quota reached does not itself complete the native objective.
 */
static function int RemainingRescues(int Required, int Rescued)
{
    if (Required <= 0 || Rescued < 0)
        return -1;
    return Max(0, Required - Rescued);
}

/** Read one unambiguous current mission counter. All outputs are unknown (-1)
 * on failure. Available/lost are independent native display quantities, not
 * a verified roster or forecast; missing optional quantities remain -1.
 */
static function bool ReadCivilianCounter(XComGameState_ObjectivesList ObjectiveList,
    string MissionType, out int Required, out int Rescued, out int Available,
    out int Lost, out int Remaining, out string Reason)
{
    local ObjectiveDisplayInfo Info, SelectedInfo;
    local int Matches;

    Required = -1;
    Rescued = -1;
    Available = -1;
    Lost = -1;
    Remaining = -1;
    Reason = "counter_unavailable";
    if (ObjectiveList == none || ObjectiveList.ObjectiveDisplayInfos.Length > 128)
        return false;
    foreach ObjectiveList.ObjectiveDisplayInfos(Info)
    {
        if (!IsCivilianCounter(Info, MissionType))
            continue;
        ++Matches;
        SelectedInfo = Info;
    }
    if (Matches == 0)
        return false;
    Reason = "counter_ambiguous";
    if (Matches != 1)
        return false;
    // Display flags can be script-driven and are NOT native objective outcome.
    Reason = "counter_conflicting_display";
    if (SelectedInfo.ShowCompleted || SelectedInfo.ShowFailed)
        return false;
    Reason = "counter_invalid_counts";
    Remaining = RemainingRescues(SelectedInfo.CounterHaveMin, SelectedInfo.CounterHaveAmount);
    if (Remaining < 0)
        return false;
    Required = SelectedInfo.CounterHaveMin;
    Rescued = SelectedInfo.CounterHaveAmount;
    Available = Max(-1, SelectedInfo.CounterAvailableAmount);
    Lost = Max(-1, SelectedInfo.CounterLostAmount);
    Reason = "native_counter";
    return true;
}

/** Read the current history only, without a stale snapshot or cache.
 * Return -1 unknown, 0 no verified unmet quota, 1 confirmed unmet quota.
 * ObjectivePhase is independent: -1 unknown, 0 no supported rescue,
 * 1 native pending, 2 native completed. All unverified counts are -1.
 * Completed or absent objectives do not require a counter to clear pressure.
 * A pending objective with an unavailable counter is UNKNOWN, not absent.
 */
static function int ReadRescuePressure(XComGameStateHistory History, int HistoryIndex,
    out int ObjectivePhase, out int Required, out int Rescued, out int Available,
    out int Lost, out int Remaining, out string Reason)
{
    local XComGameState_BattleData BattleData, CandidateBattle;
    local XComGameState_ObjectivesList ObjectiveList, CandidateList;
    local bool bRead;

    ObjectivePhase = -1;
    Required = -1;
    Rescued = -1;
    Available = -1;
    Lost = -1;
    Remaining = -1;
    Reason = "history_unavailable";
    if (History == none || History != `XCOMHISTORY || HistoryIndex < 0
        || History.GetCurrentHistoryIndex() != HistoryIndex)
        return -1;
    Reason = "battle_unavailable";
    foreach History.IterateByClassType(class'XComGameState_BattleData', CandidateBattle)
    {
        if (BattleData != none)
        {
            Reason = "battle_ambiguous";
            return -1;
        }
        BattleData = CandidateBattle;
    }
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
    {
        Reason = "history_changed";
        return -1;
    }
    if (BattleData == none)
        return -1;
    ObjectivePhase = RescueObjectivePhase(BattleData);
    Reason = "objective_unknown";
    if (ObjectivePhase < 0)
        return -1;
    if (ObjectivePhase == 0)
    {
        Reason = "no_supported_rescue";
        return 0;
    }
    if (ObjectivePhase == 2)
    {
        Reason = "native_completed";
        return 0;
    }

    Reason = "counter_unavailable";
    foreach History.IterateByClassType(class'XComGameState_ObjectivesList', CandidateList)
    {
        if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
        {
            ObjectivePhase = -1;
            Reason = "history_changed";
            return -1;
        }
        if (ObjectiveList != none)
        {
            Reason = "counter_list_ambiguous";
            return -1;
        }
        ObjectiveList = CandidateList;
    }
    bRead = ReadCivilianCounter(ObjectiveList, BattleData.MapData.ActiveMission.sType,
        Required, Rescued, Available, Lost, Remaining, Reason);
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
    {
        ObjectivePhase = -1;
        Required = -1;
        Rescued = -1;
        Available = -1;
        Lost = -1;
        Remaining = -1;
        Reason = "history_changed";
        return -1;
    }
    if (!bRead)
        return -1;
    if (Remaining == 0)
    {
        Reason = "quota_met_native_pending";
        return 0;
    }
    Reason = "quota_unmet_native_pending";
    return 1;
}

/** Append stable numeric fields to the existing phase record, not another
 * event. Unknown values stay explicit, even when native counters are absent.
 * This is observational and is not read by a tactical planner.
 */
static function string DescribeRescuePressure(XComGameStateHistory History, int HistoryIndex)
{
    local int PressureStatus, ObjectivePhase, Required, Rescued, Available, Lost, Remaining;
    local string Reason;

    PressureStatus = ReadRescuePressure(History, HistoryIndex,
        ObjectivePhase, Required, Rescued, Available, Lost, Remaining, Reason);
    return "|rescue_pressure=" $ PressureStatus $ "|rescue_phase=" $ ObjectivePhase
        $ "|rescue_required=" $ Required $ "|rescue_have=" $ Rescued
        $ "|rescue_available=" $ Available $ "|rescue_lost=" $ Lost
        $ "|rescue_remaining=" $ Remaining $ "|rescue_reason=" $ Reason;
}
