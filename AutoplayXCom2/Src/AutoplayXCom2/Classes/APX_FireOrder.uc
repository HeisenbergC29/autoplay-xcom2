/** Choose between already approved stationary shots for one decision.
 * The controller retains all competing actions, priorities and submission.
 */
class APX_FireOrder extends Object
    dependson(X2GameRuleset, XComGameState_Ability);

/** One exact link after the combat and repeat filters. Value is the original
 * single action score, never the projected value of a second action.
 */
struct QualifiedShot
{
    var int SoldierID, AbilityID, TargetID;
    var float Value;
};

var private XComGameState_Unit First, Second;
var private int ActorCount, Winners, XID, YID, BaseRow, ProposedRow;
var private array<QualifiedShot> Rows;
var private bool bIncomplete, bCompared;
var private APX_ShotOffers Offers;
var private float Gain, Lead;
var private string Gate;

// Receipt of one accepted action. No previous target choice or odds.
var XComGameStateContext_Ability Previous;
var int PartnerID, BeforeIndex;

// Valid only after a successful resolution in this decision.
var XComGameState_Unit ChosenUnit;
var AvailableAction ChosenAction;
var int ChosenSlot;
var float ChosenValue;

/** Count all able local actors with AP, including non-shooters. A third
 * invalidates the pair. IsAbleToAct alone does not establish remaining AP.
 */
function CountActor(XComGameState_Unit Soldier)
{
    if (Soldier.ActionPoints.Length == 0)
        return;
    ++ActorCount;
    if (ActorCount == 1)
        First = Soldier;
    else if (ActorCount == 2)
        Second = Soldier;
}

/** Locate a unique previously approved link. Capture rejects duplicates. */
private function int FindRow(int SoldierID, int AbilityID, int TargetID)
{
    local int Index;

    for (Index = 0; Index < Rows.Length; ++Index)
    {
        if (Rows[Index].SoldierID == SoldierID && Rows[Index].AbilityID == AbilityID
            && Rows[Index].TargetID == TargetID)
            return Index;
    }
    return -1;
}

/** Join the exact slot checked by ChooseAction to the per-target use budget. */
private function bool Qualify(APX_Controller Driver, APX_TargetAlternative Review,
    XComGameState_Unit Soldier, const out AvailableAction Action, int Slot)
{
    local QualifiedShot Row;

    Row.SoldierID = Soldier.ObjectID;
    Row.AbilityID = Action.AbilityObjectRef.ObjectID;
    Row.TargetID = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    Row.Value = Review.DirectValue(Row.AbilityID, Slot, Row.TargetID);
    if (Row.Value <= 2.0 || !Driver.CanUseAction(Soldier, Action, Slot)
        || FindRow(Row.SoldierID, Row.AbilityID, Row.TargetID) >= 0)
        return false;
    Rows.AddItem(Row);
    return true;
}

/** Collect at most four links from the winning ordinary ability of each
 * active soldier. No new previews, path searches or scoring here.
 */
function Capture(APX_Controller Driver, APX_TargetAlternative Review, XComGameState_Unit Soldier,
    const out AvailableAction Action, int Slot)
{
    local XComGameState_Ability Ability;
    local int Index;

    if (bIncomplete || ActorCount > 2 || Soldier.ActionPoints.Length == 0)
        return;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Review == none || Ability == none || (Ability.GetMyTemplateName() != 'StandardShot'
        && Ability.GetMyTemplateName() != 'PistolStandardShot') || !Action.bInputTriggered || Action.bFreeAim
        || Slot < 0 || Slot >= Action.AvailableTargets.Length || Action.AvailableTargets.Length > 2
        || Rows.Length + Action.AvailableTargets.Length > 4)
    {
        bIncomplete = true;
        return;
    }
    for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
    {
        if (!Qualify(Driver, Review, Soldier, Action, Index))
        {
            bIncomplete = true;
            return;
        }
    }
    ++Winners;
}

/** Preserve existing mission, rescue and hazard priorities. */
private function bool ProtectedActor(APX_Controller Driver, XComGameState_Unit Soldier)
{
    return Soldier == none || Soldier.IsConcealed() || Driver.HasAmbushStationaryHazard(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier);
}

/** Keep all source-release and linked-victim priorities outside this model.
 * Only query the two squad-visible targets from the controller's snapshot.
 */
private function bool ProtectedTarget(int TargetID)
{
    local XComGameState_Unit Enemy;
    local int Released, Linked;

    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (Enemy == none || class'APX_CombatPlanner'.static.ReadBindReleaseThreshold(First, Enemy) > 0)
        return true;
    class'APX_CombatPlanner'.static.GetKnownSourceBenefits(First, Enemy, Released, Linked);
    return Released > 0 || Linked > 0;
}

/** Require a later committed result of this controller's exact opening.
 * Resolve both actors and the spent ability again in the current history.
 */
private function bool AfterOpening(XComGameState Frame)
{
    local int ResultIndex;
    local XComGameState_Ability Spent;

    if (Previous == none || Previous.AssociatedState == none || PartnerID != First.ObjectID
        || (Previous.InterruptionStatus != eInterruptionStatus_None
            && Previous.InterruptionStatus != eInterruptionStatus_Resume))
        return false;
    ResultIndex = Previous.AssociatedState.HistoryIndex;
    if (ResultIndex <= BeforeIndex || ResultIndex > Frame.HistoryIndex
        || `XCOMHISTORY.GetGameStateFromHistory(ResultIndex) != Previous.AssociatedState
        || Previous.AssociatedState.GetContext() != Previous)
        return false;
    Second = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Previous.InputContext.SourceObject.ObjectID));
    Spent = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Previous.InputContext.AbilityRef.ObjectID));
    return Offers.CompareReply(Frame, First, Second, Spent, XID, YID);
}

/** Require full agreement with the one native scan, even for weaker shots. */
private function bool Compare(XComGameState Frame)
{
    local QualifiedShot Row;

    Offers = new(self) class'APX_ShotOffers';
    if (ActorCount == 2)
    {
        if (!Offers.Scan(Frame, First, Second) || !Offers.ComparePair(XID, YID))
            return false;
    }
    else if (!AfterOpening(Frame))
        return false;
    foreach Rows(Row)
    {
        if (!Offers.MatchesShot(Rows.Length, Row.SoldierID, Row.AbilityID, Row.TargetID))
            return false;
    }
    return true;
}

/** Resolve by ID, never by the earlier slot. Permit an exact permutation
 * only, rejecting extra, duplicated or disappeared targets.
 */
private function int CurrentSlot(const out AvailableAction Action, const out QualifiedShot Row)
{
    local int Index, Slot, OtherID, Expected;
    local QualifiedShot Entry;

    Expected = 0;
    foreach Rows(Entry)
    {
        if (Entry.SoldierID == Row.SoldierID)
            ++Expected;
    }
    if (Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered || Action.bFreeAim
        || Action.AvailableTargets.Length != Expected)
        return -1;
    Slot = -1;
    for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
    {
        OtherID = Action.AvailableTargets[Index].PrimaryTarget.ObjectID;
        if (FindRow(Row.SoldierID, Row.AbilityID, OtherID) < 0
            || Action.AvailableTargets[Index].AdditionalTargets.Length != 0)
            return -1;
        if (OtherID == Row.TargetID)
        {
            if (Slot >= 0)
                return -1;
            Slot = Index;
        }
    }
    return Slot;
}

/** Look up exactly one copy in the current cache. Never retain old slots. */
private function bool LoadAction(int HistoryIndex, const out QualifiedShot Row)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local bool bFound;

    if (`TACTICALRULES == none || !`TACTICALRULES.GetGameRulesCache_Unit(ChosenUnit.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Row.SoldierID || Cache.LastUpdateHistoryIndex != HistoryIndex
        || Cache.AvailableActions.Length > 128 || Cache.AvailableActions.Length != ChosenUnit.Abilities.Length)
        return false;
    bFound = false;
    foreach Cache.AvailableActions(Action)
    {
        if (Action.AbilityObjectRef.ObjectID != Row.AbilityID)
            continue;
        if (bFound)
            return false;
        bFound = true;
        ChosenAction = Action;
    }
    return bFound;
}

/** Recheck the selected soldier's one current native action without new
 * damage or aim previews. Never send a stale or synthetic action.
 */
private function bool Resolve(APX_Controller Driver, int HistoryIndex, const out QualifiedShot Row)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;

    ChosenUnit = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Row.SoldierID));
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Row.AbilityID));
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Row.TargetID));
    if (ChosenUnit == none || (ChosenUnit != First && ChosenUnit != Second) || !ChosenUnit.IsAbleToAct()
        || ChosenUnit.IsMindControlled() || ChosenUnit.bRemoved || ChosenUnit.ObjectID != Row.SoldierID
        || Enemy == none || Enemy.ObjectID != Row.TargetID || !Enemy.IsAlive() || Enemy.bRemoved
        || Ability == none || Ability.bRemoved || Ability.GetMyTemplate() == none
        || Ability.ObjectID != Row.AbilityID || Ability.OwnerStateObject.ObjectID != Row.SoldierID
        || !LoadAction(HistoryIndex, Row) || !Offers.MatchesShot(Rows.Length, Row.SoldierID, Row.AbilityID, Row.TargetID))
        return false;
    ChosenSlot = CurrentSlot(ChosenAction, Row);
    ChosenValue = Row.Value;
    return ChosenSlot >= 0 && Driver.CanUseAction(ChosenUnit, ChosenAction, ChosenSlot)
        && class'APX_ShotOffers'.static.EndsAction(ChosenUnit, Ability)
        && Ability.CanActivateAbility(ChosenUnit) == 'AA_Success'
        && Ability.GetMyTemplate().CheckTargetConditions(Ability, ChosenUnit, Enemy) == 'AA_Success';
}

/** Retrieve a flexible net score in planner points for this comparison only. */
private function bool ReadNetScore(int Index, out float Score)
{
    local float KillX, KillY, Loss, Risk;

    return Offers.ReadPlan(Rows[Index].SoldierID, Rows[Index].TargetID, 'flexible', KillX, KillY, Loss, Risk, Score);
}

/** Preserve a tied or already best opening. Require one full planner point
 * over the actual baseline in addition to the unique-leader tolerance.
 */
private function int SelectRow(int FocusID)
{
    local int SoldierID, AbilityID, TargetID;
    local float ProposedScore, BaseScore;

    Gate = "tie";
    if (!Offers.Recommend(SoldierID, AbilityID, TargetID, Lead))
        return BaseRow;
    ProposedRow = FindRow(SoldierID, AbilityID, TargetID);
    if (ProposedRow < 0 || !ReadNetScore(ProposedRow, ProposedScore) || !ReadNetScore(BaseRow, BaseScore))
    {
        Gate = "unknown";
        return BaseRow;
    }
    Gain = ProposedScore - BaseScore;
    if (BaseRow == ProposedRow)
        Gate = "already_best";
    else if (FocusID > 0 && Rows[BaseRow].TargetID == FocusID && TargetID != FocusID)
        Gate = "focus_priority";
    else if (Gain < 1.0)
        Gate = "small_gain";
    else
    {
        Gate = "change";
        return ProposedRow;
    }
    return BaseRow;
}

/** Identify the exact, unmodified winner of the ordinary squad competition. */
private function int Baseline(XComGameState_Unit Soldier, const out AvailableAction Action, int Slot, float Value)
{
    local int Index;

    if (Soldier == none || Slot < 0 || Slot >= Action.AvailableTargets.Length)
        return -1;
    Index = FindRow(Soldier.ObjectID, Action.AbilityObjectRef.ObjectID, Action.AvailableTargets[Slot].PrimaryTarget.ObjectID);
    if (Index < 0 || Abs(Rows[Index].Value - Value) > 0.001)
        return -1;
    return Index;
}

/** Run once after the ordinary squad winner is known. False leaves that
 * order untouched. A changed history always requires a new decision.
 */
function bool Evaluate(APX_Controller Driver, APX_TargetAlternative Review, XComGameState Frame,
    const out array<StateObjectReference> Visible, bool bPriority, int FocusID, XComGameState_Unit Soldier,
    const out AvailableAction Action, int Slot, float Value)
{
    local int Choice;
    local QualifiedShot SelectedShot;

    ProposedRow = -1;
    BaseRow = Baseline(Soldier, Action, Slot, Value);
    Gate = "scope";
    if (Frame == none || Visible.Length != 2 || ActorCount < 1 || ActorCount > 2
        || (ActorCount == 1 && Previous == none))
        return false;
    XID = Visible[0].ObjectID;
    YID = Visible[1].ObjectID;
    Gate = "incomplete";
    if (bIncomplete || Winners != ActorCount || Rows.Length < ActorCount + 1 || BaseRow < 0)
        return false;
    Gate = "priority";
    if (bPriority || ProtectedActor(Driver, First) || (ActorCount == 2 && ProtectedActor(Driver, Second))
        || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(First)
        || ProtectedTarget(XID) || ProtectedTarget(YID))
        return false;
    Gate = "unpriced";
    if (!Compare(Frame))
        return false;
    bCompared = true;
    Choice = SelectRow(FocusID);
    // WOTC requires an addressable local for the const out row.
    SelectedShot = Rows[Choice];
    if (!Resolve(Driver, Frame.HistoryIndex, SelectedShot))
    {
        Gate = "recheck";
        bCompared = false;
        return false;
    }
    Review.BindWinner(ChosenUnit, ChosenAction, ChosenSlot, ChosenValue);
    return true;
}

/** Return a partner ID for a confirmed two-soldier opening only. */
function int PartnerFor(int SelectedID)
{
    if (!bCompared || ActorCount != 2 || ChosenUnit == none || ChosenUnit.ObjectID != SelectedID)
        return 0;
    if (SelectedID == First.ObjectID)
        return Second.ObjectID;
    return First.ObjectID;
}

/** A failed final cache check invalidates the slot even if history did not advance. */
function bool NeedsRetry()
{
    return Gate == "recheck";
}

/** Compact, bounded evidence for each policy. Missing is distinct from zero. */
private function string Outcome(const out QualifiedShot Row, name Policy)
{
    local float KillX, KillY, Loss, Risk, Score;

    if (!Offers.ReadPlan(Row.SoldierID, Row.TargetID, Policy, KillX, KillY, Loss, Risk, Score))
        return "-";
    return Score $ "/" $ Risk;
}

/** Emit at most four approved links, indexed in capture order. The chosen
 * record separately reports what the engine actually received and accepted.
 */
function string Describe(int HistoryIndex)
{
    local string Detail;
    local QualifiedShot Row;

    Detail = "history=" $ HistoryIndex @ "actors=" $ ActorCount @ "gate=" $ Gate
        @ "x=" $ XID @ "y=" $ YID @ "base=" $ BaseRow @ "proposal=" $ ProposedRow
        @ "gain=" $ Gain @ "lead=" $ Lead;
    if (ActorCount == 1 && Previous != none)
        Detail = Detail @ "source=fresh_reply after=" $ BeforeIndex;
    else
        Detail = Detail @ "source=opening";
    foreach Rows(Row)
    {
        Detail = Detail @ "shot=" $ Row.SoldierID $ "/" $ Row.AbilityID $ "/" $ Row.TargetID $ "/" $ Row.Value;
        if (bCompared || NeedsRetry())
        {
            if (ActorCount == 2)
                Detail = Detail @ "focus=" $ Outcome(Row, 'focus') @ "split=" $ Outcome(Row, 'split');
            Detail = Detail @ "flexible=" $ Outcome(Row, 'flexible');
        }
    }
    return Detail;
}
