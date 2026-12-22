/** Collect a bounded set of direct shots during one native combat scan.
 * The controller creates this object only for the last combatant. Retain
 * scalar identities and planner values, never a dispatchable order.
 */
class APX_StandingShot extends Object
    dependson(X2GameRuleset);

/** One target's leading native slot before the controller's opening penalty. */
struct ShotOffer
{
    var int TargetID, AbilityID, Slot;
    var float PlannerScore, KillChance;
};

var private array<ShotOffer> Offers;
var private ShotOffer Selected;
var private APX_Controller Driver;
var private int ActorID, Frame, StrikeID, StrikeIndex, StrikeTarget;

/** Match the exact cache owner and epoch used by the planner. An invalid
 * cache disables collection without changing normal action selection.
 */
function BeginScan(int UnitID, const out GameRulesCache_Unit Cache, int HistoryIndex)
{
    Offers.Length = 0;
    Selected.AbilityID = 0;
    StrikeID = 0;
    ActorID = UnitID;
    Frame = HistoryIndex;
    Driver = APX_Controller(Outer);
    if (Driver == none || UnitID <= 0 || Cache.UnitObjectRef.ObjectID != UnitID
        || Cache.LastUpdateHistoryIndex != Frame || !Driver.IsCurrentAidDecision(Frame))
        Driver = none;
}

/** Record the identity only when a validated moving melee attack takes
 * the lead. A later winner must match all three fields at handoff.
 */
function NoteStrike(int AbilityID, int Slot, int TargetID)
{
    StrikeID = AbilityID;
    StrikeIndex = Slot;
    StrikeTarget = TargetID;
}

/** Called only for a legal, visible single-target shot at the current tile.
 * Resolve ties by native order. Check the controller's own action limit
 * before replacing a usable offer. More than eight different targets would
 * exceed the last-soldier comparison budget, so discard the entire set.
 */
function NoteShot(XComGameState_Unit Soldier, const out AvailableAction Action,
    int Slot, float PlannerScore, float KillChance)
{
    local ShotOffer Offer;
    local int Index;

    if (Driver == none || Soldier == none || Soldier.ObjectID != ActorID
        || Slot < 0 || Slot >= Action.AvailableTargets.Length)
        return;
    Offer.TargetID = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    Index = Offers.Find('TargetID', Offer.TargetID);
    if (Index != INDEX_NONE && PlannerScore <= Offers[Index].PlannerScore)
        return;
    if (!Driver.CanUseAction(Soldier, Action, Slot))
        return;

    Offer.AbilityID = Action.AbilityObjectRef.ObjectID;
    Offer.Slot = Slot;
    Offer.PlannerScore = PlannerScore;
    Offer.KillChance = KillChance;
    if (Index != INDEX_NONE)
        Offers[Index] = Offer;
    else if (Offers.Length < 8)
        Offers.AddItem(Offer);
    else
    {
        Offers.Length = 0;
        Driver = none;
    }
}

/** A later shot, support action or different target can overtake a strike.
 * Keep at most one matching offer when the native scan completes.
 */
function EndScan(const out AvailableAction Winner, int Slot)
{
    local int Index;

    Selected.AbilityID = 0;
    if (Driver != none && StrikeID > 0 && Winner.AbilityObjectRef.ObjectID == StrikeID
        && Slot == StrikeIndex && Slot >= 0 && Slot < Winner.AvailableTargets.Length
        && Winner.AvailableTargets[Slot].PrimaryTarget.ObjectID == StrikeTarget
        && Winner.AvailableTargets[Slot].AdditionalTargets.Length == 0)
    {
        Index = Offers.Find('TargetID', StrikeTarget);
        if (Index != INDEX_NONE)
            Selected = Offers[Index];
    }
    Offers.Length = 0;
}

/** Copy one alternative into a fresh comparison only for this scan's
 * winning actor, melee ability, native slot, target and history frame.
 * UnitID and TargetID are shared with the strike. A later decision must
 * obtain a fresh native action and recheck legality before any use.
 */
function BindToStrike(APX_LastSoldier Option, int HistoryIndex)
{
    if (Driver == none || Option == none || Selected.AbilityID <= 0 || Option.UnitID != ActorID
        || Option.ShotID != StrikeID || Option.ShotIndex != StrikeIndex || Option.TargetID != StrikeTarget
        || HistoryIndex != Frame || !Driver.IsCurrentAidDecision(Frame))
        return;
    Option.StandingShotID = Selected.AbilityID;
    Option.StandingShotIndex = Selected.Slot;
    Option.StandingHistory = Frame;
    Option.StandingPlannerScore = Selected.PlannerScore;
    Option.StandingKillChance = Selected.KillChance;
}
