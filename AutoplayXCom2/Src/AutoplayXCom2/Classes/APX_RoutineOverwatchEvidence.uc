/** Read-only evidence for ordinary, accepted Overwatch orders in one native
 * player-turn window. No scoring, action submission, patrol or recorder state.
 * Unknown is deliberately different from a verified window without a reaction.
 */
class APX_RoutineOverwatchEvidence extends Object;

/** Supported stock arming families: 1 = rifle/long watch, 2 = pistol, 0 = unknown. */
static function int ArmFamily(name ArmName)
{
    if (ArmName == 'Overwatch' || ArmName == 'SniperRifleOverwatch' || ArmName == 'LongWatch')
        return 1;
    if (ArmName == 'PistolOverwatch')
        return 2;
    return 0;
}

/** Stock reaction family; native pistol Return Fire must be distinguished by its spent point. */
static function int ReactionFamily(name ReactionName)
{
    if (ReactionName == 'OverwatchShot' || ReactionName == 'LongWatchShot')
        return 1;
    if (ReactionName == 'PistolOverwatchShot')
        return 2;
    return 0;
}

/** Return a local XCOM unit at the exact history index; never inspect hostile reserves. */
static function XComGameState_Unit OwnedUnitAt(XComGameStateHistory History,
    int SourceID, int PlayerID, int HistoryIndex)
{
    local XComGameState_Unit Soldier;

    Soldier = XComGameState_Unit(History.GetGameStateForObjectID(
        SourceID, eReturnType_Reference, HistoryIndex));
    if (Soldier == none || Soldier.GetAssociatedPlayerID() != PlayerID
        || Soldier.GetTeam() != eTeam_XCom)
        return none;
    return Soldier;
}

/** Read the native player's counter at a specific committed frame. */
static function int PlayerTurnAt(XComGameStateHistory History, int PlayerID, int HistoryIndex)
{
    local XComGameState_Player PlayerState;

    PlayerState = XComGameState_Player(History.GetGameStateForObjectID(
        PlayerID, eReturnType_Reference, HistoryIndex));
    if (PlayerState == none)
        return -1;
    return PlayerState.PlayerTurnCount;
}

/** Distinguish an actual matching reserved point spent from a separate pistol Return Fire.
 * Return 1 for the expected point, 0 for an unrelated Return Fire, -1 if ambiguous.
 */
static function int ClassifyShot(int BeforeReserve, int AfterReserve,
    int BeforeReturn, int AfterReturn)
{
    if (BeforeReserve - AfterReserve == 1 && BeforeReturn == AfterReturn)
        return 1;
    if (BeforeReserve == AfterReserve && BeforeReturn - AfterReturn == 1)
        return 0;
    return -1;
}

/** Confirm an arming or reaction result using the local shooter's native state delta.
 * State 0 = pending accepted order, 1 = armed, 2 = reaction observed, -1 = unknown.
 * An interrupted matching context cannot establish a complete result.
 */
static function int ObserveOrderFrame(XComGameStateHistory History,
    XComGameStateContext_Ability Context, int HistoryIndex, int PlayerID,
    int SourceID, int AbilityID, name ArmName, int OrderHistory,
    int State, bool bOwnTurnEnded)
{
    local XComGameState_Unit BeforeUnit, AfterUnit;
    local name ReserveType, ReturnType;
    local int Family, BeforeReserve, AfterReserve, BeforeReturn, AfterReturn, Evidence;
    local bool bArm, bReaction;

    if (HistoryIndex <= OrderHistory || State == 2)
        return State;
    Family = ArmFamily(ArmName);
    bArm = Context.InputContext.AbilityRef.ObjectID == AbilityID
        && Context.InputContext.AbilityTemplateName == ArmName;
    bReaction = ReactionFamily(Context.InputContext.AbilityTemplateName) == Family;
    if (!bArm && !bReaction)
        return State;
    if (bArm && (State != 0 || bOwnTurnEnded))
        return -1;
    if (bReaction && State != 1)
        return -1;
    if (Context.InterruptionStatus == eInterruptionStatus_Interrupt)
        return -1;
    BeforeUnit = OwnedUnitAt(History, SourceID, PlayerID, HistoryIndex - 1);
    AfterUnit = OwnedUnitAt(History, SourceID, PlayerID, HistoryIndex);
    if (BeforeUnit == none || AfterUnit == none)
        return -1;
    ReserveType = class'X2CharacterTemplateManager'.default.OverwatchReserveActionPoint;
    if (Family == 2)
        ReserveType = class'X2CharacterTemplateManager'.default.PistolOverwatchReserveActionPoint;
    BeforeReserve = BeforeUnit.NumReserveActionPoints(ReserveType);
    AfterReserve = AfterUnit.NumReserveActionPoints(ReserveType);
    if (bArm)
    {
        if (AfterReserve > BeforeReserve)
            return 1;
        return -1;
    }
    if (Family == 2)
    {
        ReturnType = class'X2CharacterTemplateManager'.default.ReturnFireActionPoint;
        BeforeReturn = BeforeUnit.NumReserveActionPoints(ReturnType);
        AfterReturn = AfterUnit.NumReserveActionPoints(ReturnType);
    }
    Evidence = ClassifyShot(BeforeReserve, AfterReserve, BeforeReturn, AfterReturn);
    if (Evidence == 1)
        return 2;
    if (Evidence == 0)
        return 1;
    return -1;
}

/** Check the caller's frozen mission/history identity before any window scan. */
static function bool EpochMatches(XComGameStateHistory History,
    int EpochStart, int BattleID, int PlayerID)
{
    local XComGameState_BattleData BattleData;

    if (History == none || History != `XCOMHISTORY || EpochStart < 0
        || BattleID <= 0 || PlayerID <= 0 || History.FindStartStateIndex() != EpochStart)
        return false;
    BattleData = XComGameState_BattleData(History.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    return BattleData != none && BattleData.ObjectID == BattleID;
}

/** Correlate accepted ordinary arm orders with a complete native own-turn window.
 * Caller supplies parallel arrays frozen BEFORE each successful submission (not
 * candidates, rejections, manual actions or patrol orders). One order per source
 * is supported; duplicates, gaps, ambiguous results, rewind/mission change,
 * custom reserve types or >2048 frames produce Unknown (-1). No enemy stats read.
 * Returns 0 only after all arms are confirmed and no matching reaction occurred;
 * 1 after a confirmed reaction within the complete window. The caller must
 * separately exclude contact/staging and reset its streak when autoplay is OFF.
 */
static function int ReadCompletedWindow(XComGameStateHistory History,
    int EpochStart, int BattleID, int PlayerID, int ArmTurn,
    const out array<int> Sources, const out array<int> Abilities,
    const out array<name> ArmNames, const out array<int> OrderHistories)
{
    local XComGameState Frame;
    local XComGameStateContext_TacticalGameRule Rule;
    local XComGameStateContext_Ability Context;
    local array<int> States;
    local int Index, Earlier, FirstHistory, EndHistory, Cursor, SourceIndex;
    local bool bOwnTurnEnded, bOwnNextTurn, bReaction;

    if (!EpochMatches(History, EpochStart, BattleID, PlayerID) || ArmTurn < 1
        || Sources.Length <= 0 || Sources.Length > 32
        || Sources.Length != Abilities.Length || Sources.Length != ArmNames.Length
        || Sources.Length != OrderHistories.Length)
        return -1;
    EndHistory = History.GetCurrentHistoryIndex();
    FirstHistory = OrderHistories[0];
    if (FirstHistory < EpochStart || FirstHistory >= EndHistory
        || EndHistory - FirstHistory > 2048
        || PlayerTurnAt(History, PlayerID, EndHistory) != ArmTurn + 1)
        return -1;
    for (Index = 0; Index < Sources.Length; ++Index)
    {
        if (Sources[Index] <= 0 || Abilities[Index] <= 0 || ArmFamily(ArmNames[Index]) == 0
            || OrderHistories[Index] < FirstHistory || OrderHistories[Index] >= EndHistory
            || History.GetGameStateFromHistory(OrderHistories[Index]) == none
            || PlayerTurnAt(History, PlayerID, OrderHistories[Index]) != ArmTurn
            || OwnedUnitAt(History, Sources[Index], PlayerID, OrderHistories[Index]) == none)
            return -1;
        for (Earlier = 0; Earlier < Index; ++Earlier)
        {
            if (Sources[Earlier] == Sources[Index])
                return -1;
        }
        States.AddItem(0);
    }
    for (Cursor = FirstHistory + 1; Cursor <= EndHistory; ++Cursor)
    {
        Frame = History.GetGameStateFromHistory(Cursor);
        if (Frame == none)
            return -1;
        Rule = XComGameStateContext_TacticalGameRule(Frame.GetContext());
        if (Rule != none && Rule.PlayerRef.ObjectID == PlayerID)
        {
            if (Rule.GameRuleType == eGameRule_PlayerTurnEnd)
            {
                if (bOwnTurnEnded || PlayerTurnAt(History, PlayerID, Cursor) != ArmTurn)
                    return -1;
                bOwnTurnEnded = true;
            }
            if (Rule.GameRuleType == eGameRule_PlayerTurnBegin)
            {
                if (!bOwnTurnEnded || PlayerTurnAt(History, PlayerID, Cursor) != ArmTurn + 1)
                    return -1;
                bOwnNextTurn = true;
                break;
            }
        }
        Context = XComGameStateContext_Ability(Frame.GetContext());
        if (Context == none)
            continue;
        SourceIndex = Sources.Find(Context.InputContext.SourceObject.ObjectID);
        if (SourceIndex == INDEX_NONE)
            continue;
        States[SourceIndex] = ObserveOrderFrame(History, Context, Cursor, PlayerID,
            Sources[SourceIndex], Abilities[SourceIndex], ArmNames[SourceIndex],
            OrderHistories[SourceIndex], States[SourceIndex], bOwnTurnEnded);
        if (States[SourceIndex] < 0)
            return -1;
    }
    if (!bOwnNextTurn)
        return -1;
    for (Index = 0; Index < States.Length; ++Index)
    {
        if (States[Index] == 0)
            return -1;
        if (States[Index] == 2)
            bReaction = true;
    }
    if (bReaction)
        return 1;
    return 0;
}

/** Saturating count of consecutive verified routine windows without reactions.
 * A contact, real patrol setup, rejected/unknown/no-order window, OFF, or new
 * mission must break the sequence. Three completed windows never alter legality.
 */
static function int NextStreak(int PreviousStreak, int Evidence, bool bRoutine,
    bool bConsecutive)
{
    if (!bRoutine || !bConsecutive || Evidence != 0)
        return 0;
    return Min(3, Max(0, PreviousStreak) + 1);
}
