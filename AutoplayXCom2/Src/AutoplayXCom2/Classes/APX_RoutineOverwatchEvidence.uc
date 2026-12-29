/** Read-only evidence for accepted Overwatch orders in one native
 * player-turn window. No scoring, action submission, patrol or recorder state.
 * Unknown is deliberately different from a verified window without a reaction.
 */
class APX_RoutineOverwatchEvidence extends Object;

var private XComGameStateHistory WindowHistory;
var private int WindowStart, WindowBattle, WindowPlayer, WindowTurn, LastHistory;
var private int QuietStreak, CompletedEvidence, CompletedTurn, CompletedOrders;
var private bool bWindowInvalid, bOutsideRoutine;
/** Individually confirmed unspent orders from just the preceding player turn. */
var private array<int> SilentSources;
/** Keep individual outcomes for one completed turn even when combat
 * correctly suppresses the aggregate idle streak. Never retain a target.
 */
var private array<int> PriorActors, PriorArms, PriorStates;
var private int PriorIndex;
var private XComGameState PriorBoundary;
var private array<int> PendingSources, PendingAbilities, PendingHistories;
var private array<name> PendingNames;

/** Discard pending observations; never change game state or a patrol ticket. */
function ClearOrders()
{
    PendingSources.Length = 0;
    PendingAbilities.Length = 0;
    PendingHistories.Length = 0;
    PendingNames.Length = 0;
}

/** OFF, new battle and rewind start an independent observation epoch. */
function ResetTracking()
{
    ClearOrders();
    WindowHistory = none;
    WindowStart = INDEX_NONE;
    WindowBattle = 0;
    WindowPlayer = 0;
    WindowTurn = INDEX_NONE;
    LastHistory = INDEX_NONE;
    QuietStreak = 0;
    CompletedEvidence = -2;
    CompletedTurn = INDEX_NONE;
    CompletedOrders = 0;
    PriorActors.Length = 0;
    PriorArms.Length = 0;
    PriorStates.Length = 0;
    PriorIndex = INDEX_NONE;
    PriorBoundary = none;
    SilentSources.Length = 0;
    bOutsideRoutine = false;
    bWindowInvalid = false;
}

/** Contact or preparation breaks the calm squad streak, not individual observations. */
function ExcludeFromStreak()
{
    QuietStreak = 0;
    bOutsideRoutine = true;
}

/** Rejection or corrupt identity invalidates pending evidence for the entire turn. */
function InvalidateTurn()
{
    ClearOrders();
    SilentSources.Length = 0;
    QuietStreak = 0;
    bWindowInvalid = true;
}

/** A read is attempted at most once on an observed new own turn. The reader
 * itself verifies the native End/Begin boundary. A skipped counter or an
 * incomplete window breaks the streak; -2 means no eligible orders.
 */
function bool AdvanceWindow(XComGameStateHistory History, int PlayerID, int Turn)
{
    local XComGameState_BattleData Battle;
    local int CurrentHistory, Start, BattleID;
    local bool bCompleted;

    if (History == none || History != `XCOMHISTORY || PlayerID <= 0 || Turn < 1)
    {
        ResetTracking();
        return false;
    }
    Battle = XComGameState_BattleData(History.GetSingleGameStateObjectForClass(
        class'XComGameState_BattleData', true));
    if (Battle == none)
    {
        ResetTracking();
        return false;
    }
    BattleID = Battle.ObjectID;
    CurrentHistory = History.GetCurrentHistoryIndex();
    Start = History.FindStartStateIndex();
    if (Start < 0 || BattleID <= 0 || CurrentHistory < Start
        || PlayerTurnAt(History, PlayerID, CurrentHistory) != Turn)
    {
        ResetTracking();
        return false;
    }
    if (WindowHistory != History || WindowStart != Start || WindowBattle != BattleID
        || WindowPlayer != PlayerID || CurrentHistory < LastHistory || Turn < WindowTurn)
    {
        ResetTracking();
        WindowHistory = History;
        WindowStart = Start;
        WindowBattle = BattleID;
        WindowPlayer = PlayerID;
        WindowTurn = Turn;
    }
    if (Turn != WindowTurn)
    {
        CompletedTurn = WindowTurn;
        CompletedOrders = PendingSources.Length;
        PriorActors = PendingSources;
        PriorArms = PendingAbilities;
        PriorStates.Length = 0;
        PriorIndex = CurrentHistory;
        PriorBoundary = History.GetGameStateFromHistory(CurrentHistory);
        CompletedEvidence = -2;
        SilentSources.Length = 0;
        if (bWindowInvalid || Turn != WindowTurn + 1)
            CompletedEvidence = -1;
        else if (CompletedOrders > 0)
            CompletedEvidence = ReadCompletedWindow(History, WindowStart, WindowBattle,
                WindowPlayer, WindowTurn, PendingSources, PendingAbilities, PendingNames, PendingHistories,
                SilentSources, PriorStates);
        if (bOutsideRoutine)
        {
            CompletedEvidence = -1;
            CompletedOrders = 0;
        }
        QuietStreak = NextStreak(QuietStreak, CompletedEvidence, !bWindowInvalid,
            Turn == WindowTurn + 1);
        ClearOrders();
        WindowTurn = Turn;
        bWindowInvalid = false;
        bOutsideRoutine = false;
        bCompleted = true;
    }
    LastHistory = CurrentHistory;
    return bCompleted;
}

/** Store only accepted arming submissions with the predispatch identity.
 * No pending record is made for a rejected submission. Unsupported/duplicate
 * orders conservatively break the window instead of truncating evidence.
 */
function NoteAccepted(int PlayerID, int Turn, int SourceID, int AbilityID,
    name ArmName, int BeforeHistory)
{
    if (bWindowInvalid)
        return;
    if (WindowHistory == none || WindowHistory != `XCOMHISTORY
        || PlayerID != WindowPlayer || Turn != WindowTurn
        || BeforeHistory < LastHistory || BeforeHistory < WindowStart
        || SourceID <= 0 || AbilityID <= 0 || ArmFamily(ArmName) == 0
        || PendingSources.Length >= 32 || PendingSources.Find(SourceID) != INDEX_NONE
        || !EpochMatches(WindowHistory, WindowStart, WindowBattle, WindowPlayer)
        || WindowHistory.GetCurrentHistoryIndex() < BeforeHistory)
    {
        InvalidateTurn();
        return;
    }
    PendingSources.AddItem(SourceID);
    PendingAbilities.AddItem(AbilityID);
    PendingNames.AddItem(ArmName);
    PendingHistories.AddItem(BeforeHistory);
    LastHistory = WindowHistory.GetCurrentHistoryIndex();
}

/** Report each accepted arm separately. One spent reserve does not prove a
 * partner fired. Silence is not a native refusal code or a claim of no LOS.
 */
function string WindowDetail()
{
    local int Index;
    local string Detail, Outcome;

    Detail = "";
    if (CompletedOrders <= 0 || CompletedOrders != PriorActors.Length)
        return Detail;
    for (Index = 0; Index < PriorActors.Length; ++Index)
    {
        Outcome = "unknown";
        if (Index < PriorStates.Length && PriorStates[Index] == 2)
            Outcome = "reaction";
        else if (Index < PriorStates.Length && PriorStates[Index] == 1
            && SilentSources.Find(PriorActors[Index]) != INDEX_NONE)
            Outcome = "unused";
        Detail = Detail @ "arm_" $ PriorActors[Index] $ "=" $ PriorArmID(PriorActors[Index]) $ "_" $ Outcome;
    }
    return Detail;
}

/** Current diagnostic count, never an action score or permission. */
function int Streak()
{
    return QuietStreak;
}

/** Previous completed observation status: -2 no orders, -1 unknown, 0 none, 1 reaction. */
function int Evidence()
{
    return CompletedEvidence;
}

/** Own turn of the last resolved window. */
function int EvidenceTurn()
{
    return CompletedTurn;
}

/** Number of accepted orders supplied to the most recent window. */
function int EvidenceOrders()
{
    return CompletedOrders;
}

/** Only an unbroken calm turn contributes to the old squad diagnostic. */
function bool IsTracking()
{
    return WindowHistory != none && !bWindowInvalid && !bOutsideRoutine;
}

/** Require this actor's preceding completed window and the current native decision epoch. */
function bool HadSilentOrder(int PlayerID, int Turn, int SourceID, int HistoryIndex)
{
    return !bWindowInvalid && SourceID > 0 && PlayerID == WindowPlayer && Turn == WindowTurn
        && CompletedTurn == Turn - 1 && SilentSources.Find(SourceID) != INDEX_NONE
        && HistoryIndex == LastHistory && EpochMatches(WindowHistory, WindowStart, WindowBattle, PlayerID)
        && WindowHistory.GetCurrentHistoryIndex() == HistoryIndex
        && PriorBoundary != none && PriorIndex >= WindowStart && PriorIndex <= HistoryIndex
        && WindowHistory.GetGameStateFromHistory(PriorIndex) == PriorBoundary
        && PendingSources.Find(SourceID) == INDEX_NONE;
}

/** Identify the accepted arm of this exact soldier on the previous turn.
 * Never infer an order from another soldier or a repeated decision.
 */
function int PriorArmID(int SourceID)
{
    local int Slot;

    Slot = PriorActors.Find(SourceID);
    if (Slot == INDEX_NONE || Slot >= PriorArms.Length)
        return 0;
    return PriorArms[Slot];
}

/** Return 1 for verified unused reserve, 2 for a reaction, -1 for
 * incomplete evidence or -2 for no accepted order. A changed history
 * invalidates evidence even at an unchanged turn and frame index.
 */
function int PriorArmResult(int PlayerID, int Turn, int SourceID, int HistoryIndex)
{
    local int Slot;

    if (bWindowInvalid || CompletedTurn != Turn - 1 || Turn != WindowTurn
        || PlayerID != WindowPlayer || HistoryIndex != LastHistory
        || !EpochMatches(WindowHistory, WindowStart, WindowBattle, PlayerID)
        || WindowHistory.GetCurrentHistoryIndex() != HistoryIndex
        || PriorBoundary == none || PriorIndex < WindowStart || PriorIndex > HistoryIndex
        || WindowHistory.GetGameStateFromHistory(PriorIndex) != PriorBoundary
        || PendingSources.Find(SourceID) != INDEX_NONE)
        return -1;
    Slot = PriorActors.Find(SourceID);
    if (Slot == INDEX_NONE)
        return -2;
    if (Slot >= PriorStates.Length || PriorArmID(SourceID) <= 0)
        return -1;
    if (PriorStates[Slot] == 2)
        return 2;
    if (PriorStates[Slot] == 1 && HadSilentOrder(PlayerID, Turn, SourceID, HistoryIndex))
        return 1;
    return -1;
}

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
    local int Family, BeforeReserve, AfterReserve, BeforeReturn, AfterReturn, ShotEvidence;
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
    ShotEvidence = ClassifyShot(BeforeReserve, AfterReserve, BeforeReturn, AfterReturn);
    if (ShotEvidence == 1)
        return 2;
    if (ShotEvidence == 0)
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

/** Correlate accepted arm orders with a complete native own-turn window.
 * Caller supplies parallel arrays frozen BEFORE each successful submission (not
 * candidates, rejections or manual actions). One order per source
 * is supported; duplicates, gaps, ambiguous results, rewind/mission change,
 * custom reserve types or >2048 frames produce Unknown (-1). No enemy stats read.
 * Returns 0 only after all arms are confirmed and no matching reaction occurred;
 * 1 after a confirmed reaction within the complete window. The caller must
 * separately exclude contact/staging and reset its streak when autoplay is OFF.
 * Publish individual non-reactions only after verifying the entire boundary.
 * A partner's shot or uncertain reserve cannot consume this actor's order.
 */
static function int ReadCompletedWindow(XComGameStateHistory History,
    int EpochStart, int BattleID, int PlayerID, int ArmTurn,
    const out array<int> Sources, const out array<int> Abilities,
    const out array<name> ArmNames, const out array<int> OrderHistories,
    out array<int> UnusedSources, out array<int> ResolvedStates)
{
    local XComGameState Frame;
    local XComGameStateContext_TacticalGameRule Rule;
    local XComGameStateContext_Ability Context;
    local array<int> States;
    local int Index, Earlier, FirstHistory, EndHistory, Cursor, SourceIndex;
    local bool bOwnTurnEnded, bOwnNextTurn, bReaction, bUnknown;

    UnusedSources.Length = 0;
    ResolvedStates.Length = 0;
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
        if (SourceIndex == INDEX_NONE || States[SourceIndex] < 0)
            continue;
        States[SourceIndex] = ObserveOrderFrame(History, Context, Cursor, PlayerID,
            Sources[SourceIndex], Abilities[SourceIndex], ArmNames[SourceIndex],
            OrderHistories[SourceIndex], States[SourceIndex], bOwnTurnEnded);
    }
    if (!bOwnNextTurn)
        return -1;
    ResolvedStates = States;
    for (Index = 0; Index < States.Length; ++Index)
    {
        if (States[Index] <= 0)
            bUnknown = true;
        if (States[Index] == 1)
            UnusedSources.AddItem(Sources[Index]);
        if (States[Index] == 2)
            bReaction = true;
    }
    if (bUnknown)
        return -1;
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
