/** Keep the most recent shared direct throw for the following friendly turn.
 * Read only committed history. The recorder need not exist or be enabled.
 * No action, candidate route or forecast survives a change of decision.
 */
class APX_RepeatGrenadeRisk extends Object
    dependson(X2TacticalGameRulesetDataStructures, XComGameState);

var private XComGameStateHistory ObservedHistory;
var private XComWorldData ObservedWorld;
var private XComGameState LastFrame;
var private int StartIndex, BattleID, PlayerID, LastTurn;
var private array<int> Victims;
var private int ImpactIndex;
var private APX_ControlledGrenadeThreat Forecast;
var APX_HazardKnowledge Delayed;

/** Return the item responsible for a new direct thrown effect, never a tick,
 * a carried entry or an unrelated hit in the same frame. Inspect at most
 * eight suffix entries. The caller needs positive evidence for each target.
 */
private static function int DirectItem(XComGameState_Unit Target, XComGameStateContext_Ability Context)
{
    local int Index;
    local DamageResult Hit;

    for (Index = Target.DamageResults.Length - 1; Index >= Max(0, Target.DamageResults.Length - 8); --Index)
    {
        Hit = Target.DamageResults[Index];
        if (Hit.Context != Context)
            break;
        if ((Hit.DamageAmount > 0 || Hit.ShieldHP > 0) && !Hit.bImmuneToAllDamage
            && Hit.SourceEffect.EffectRef.LookupType == TELT_ThrownGrenadeEffects
            && Hit.SourceEffect.EffectRef.ApplyOnTickIndex == INDEX_NONE
            && Hit.SourceEffect.ItemStateObjectRef.ObjectID > 0
            && class'APX_MissionRecorder'.static.MatchesDamageAction(Hit, Target.ObjectID))
            return Hit.SourceEffect.ItemStateObjectRef.ObjectID;
    }
    return 0;
}

/** One delta, one action context, one item and distinct friendly victims.
 * A third-party action is eligible only if its source was visible at impact.
 * Ignore partial or oversized groups rather than joining separate frames.
 */
private function bool ReadImpact(XComGameState Delta)
{
    local XComGameStateContext_Ability Context;
    local XComGameState_Unit Target;
    local XComGameState_Player PriorPlayer;
    local array<StateObjectReference> Visible;
    local array<int> Group;
    local int Visited, ItemID, FoundItem;

    Context = XComGameStateContext_Ability(Delta.GetContext());
    if (Context == none || Context.AssociatedState != Delta || Context.InputContext.MultiTargets.Length == 0
        || Context.InputContext.MultiTargets.Length > 64 || Context.InterruptionStatus == eInterruptionStatus_Interrupt)
        return false;
    foreach Delta.IterateByClassType(class'XComGameState_Unit', Target)
    {
        if (++Visited > 64)
            return false;
        if (Target.GetAssociatedPlayerID() != PlayerID || Target.GetTeam() != eTeam_XCom
            || Target.IsCivilian() || Group.Find(Target.ObjectID) != INDEX_NONE)
            continue;
        FoundItem = DirectItem(Target, Context);
        if (FoundItem == 0)
            continue;
        if ((ItemID != 0 && ItemID != FoundItem) || Group.Length >= 12)
            return false;
        ItemID = FoundItem;
        Group.AddItem(Target.ObjectID);
    }
    if (Group.Length < 2)
        return false;
    PriorPlayer = XComGameState_Player(ObservedHistory.GetGameStateForObjectID(
        PlayerID, eReturnType_Reference, Delta.HistoryIndex));
    if (PriorPlayer == none || PriorPlayer.PlayerTurnCount != LastTurn)
        return false;
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(PlayerID, Visible, Delta.HistoryIndex);
    if (Visible.Find('ObjectID', Context.InputContext.SourceObject.ObjectID) == INDEX_NONE)
        return false;
    Victims = Group;
    ImpactIndex = Delta.HistoryIndex;
    return true;
}

/** Examine only the gap after the last own decision, once at a turn change.
 * Stop on missing history and cap the backward walk at 160 committed frames.
 */
private function ReadLastThrow(int CurrentIndex)
{
    local int Index, First;
    local XComGameState Delta;

    First = Max(LastFrame.HistoryIndex + 1, CurrentIndex - 159);
    for (Index = CurrentIndex; Index >= First; --Index)
    {
        Delta = ObservedHistory.GetGameStateFromHistory(Index);
        if (Delta == none || Delta.HistoryIndex != Index || ReadImpact(Delta))
            return;
    }
}

/** Advance one decision. On first activation, rewind or discontinuity set
 * a fresh baseline without replaying hits that preceded it. OFF drops this
 * entire object. A hit can influence only the immediately following turn.
 */
function Refresh(int OwnerID, int CurrentTurn, int CurrentIndex, int CurrentStart, int CurrentBattle)
{
    local XComGameState CurrentFrame;
    local bool bContinuous;

    Forecast = none;
    Delayed = none;
    if (`XCOMHISTORY != none && `XWORLD != none && CurrentIndex >= 0 && CurrentStart >= 0
        && CurrentBattle > 0 && OwnerID > 0 && `XCOMHISTORY.GetCurrentHistoryIndex() == CurrentIndex)
        CurrentFrame = `XCOMHISTORY.GetGameStateFromHistory(CurrentIndex);
    bContinuous = CurrentFrame != none && LastFrame != none && ObservedHistory == `XCOMHISTORY
        && ObservedWorld == `XWORLD && StartIndex == CurrentStart && BattleID == CurrentBattle
        && PlayerID == OwnerID && LastFrame.HistoryIndex <= CurrentIndex
        && ObservedHistory.GetGameStateFromHistory(LastFrame.HistoryIndex) == LastFrame;
    if (!bContinuous || CurrentTurn != LastTurn)
    {
        Victims.Length = 0;
        ImpactIndex = INDEX_NONE;
        if (bContinuous && CurrentTurn == LastTurn + 1)
            ReadLastThrow(CurrentIndex);
    }
    ObservedHistory = `XCOMHISTORY;
    ObservedWorld = `XWORLD;
    StartIndex = CurrentStart;
    BattleID = CurrentBattle;
    PlayerID = OwnerID;
    LastTurn = CurrentTurn;
    LastFrame = CurrentFrame;
}

/** Require the same world and exact committed frame even at a reused index. */
function bool IsCurrent()
{
    return LastFrame != none && ObservedHistory != none && ObservedHistory == `XCOMHISTORY
        && ObservedWorld != none && ObservedWorld == `XWORLD
        && ObservedHistory.GetCurrentHistoryIndex() == LastFrame.HistoryIndex
        && ObservedHistory.GetGameStateFromHistory(LastFrame.HistoryIndex) == LastFrame;
}

/** Called once per decision using the squad's actual visibility list.
 * Snapshot ordinary visible enemies separately from controlled squadmates.
 * An installed item implies a possibility only, including for the first caster.
 */
function Prepare(XComGameState_Unit Observer, const out array<StateObjectReference> Visible,
    APX_HazardKnowledge Hazards)
{
    Forecast = none;
    Delayed = none;
    if (Victims.Length < 2 || Hazards == none || !IsCurrent() || Observer == none
        || Observer.GetAssociatedPlayerID() != PlayerID || Visible.Length == 0 || Visible.Length > 16)
        return;
    Forecast = new(self) class'APX_ControlledGrenadeThreat';
    if (!Forecast.Capture(Observer, LastFrame.HistoryIndex, Visible, true) || !IsCurrent())
        Forecast = none;
    else
        Delayed = Hazards;
}

/** Compare a witnessed pair at the origin with ANY possible partner at
 * the destination. Use the strongest nominal shared hit, not a sum over
 * alternative casters. No premium for simply transferring the risk.
 */
function bool ReadExposure(XComGameState_Unit Soldier, TTile Destination,
    out float Before, out float After, out int Impact)
{
    if (Forecast == none || Soldier == none || Victims.Find(Soldier.ObjectID) == INDEX_NONE || !IsCurrent())
        return false;
    Before = Forecast.SharedDamage(Soldier.ObjectID, Soldier.TileLocation, Victims, true);
    After = Forecast.SharedDamage(Soldier.ObjectID, Destination, Victims, false);
    Impact = ImpactIndex;
    return Before >= 0.0 && After >= 0.0 && IsCurrent();
}
