/** Decision-local evidence for attack and Revival native primary targets.
 * Observe only scores the planner already computed. No preview, path search,
 * action submission or reference to this object survives MakeDecision.
 */
class APX_TargetAlternative extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures);

/** One native slot. Excluded slots carry a reason without a target reference. */
struct AttackSlot
{
    var int AbilityID, Slot, BindMissChance, ShotItem;
    var int RawChance, LowDamage, HighDamage;
    var XComGameState ShotFrame;
    var XComGameState_Item ShotSource;
    var AvailableTarget Target;
    var float Value, Lethal;
    var bool bMoved;
    var string Gate, ShotFields;
};

// Preserve the decision's scope for the recorder's stationary follow-up read.
/** An already scored local winner. Never schedule a second action. */
struct SourceOffer
{
    var XComGameState_Unit Actor;
    var AvailableAction Action;
    var int Slot, SourceID;
    var float Score, Lethal;
};

var private array<SourceOffer> Sources;
var privatewrite XComGameState_Unit FirstActor;
var privatewrite AvailableAction FirstAction;
var privatewrite int FirstSlot;
var privatewrite float FirstScore;

var int ComboFocusID, ComboCivilianMargin;
var private array<AttackSlot> Rows;
var private int SelectedUnit, SelectedAbility, SelectedSlot, SelectedTarget, SelectedCount;
var private float SelectedScore;
var private bool bIncomplete;

// Separate from attack ranking. Cleared after each soldier, even on a failed scan.
var private array<string> RevivalChecks;

/** Keep only scalar evidence of actual planner checks. A single soldier
 * normally has one offer. Bound all variants together to 32 slots plus a
 * truncation notice, without limiting the planner itself.
 */
function NoteRevival(int AbilityID, int Slot, int PatientID, string Gate, float Value,
    optional string RecoveryDetail)
{
    local string Detail;

    if (RevivalChecks.Length >= 32)
    {
        if (RevivalChecks.Length == 32)
            RevivalChecks.AddItem("gate=truncated");
        return;
    }
    Detail = "ability_id=" $ AbilityID @ "target_index=" $ Slot
        @ "target=" $ PatientID @ "gate=" $ Gate;
    if (RecoveryDetail != "")
        Detail = Detail @ RecoveryDetail;
    if (Gate == "qualified")
        Detail = Detail @ "score=" $ Value;
    RevivalChecks.AddItem(Detail);
}

/** End this soldier's scan, including an empty one, before moving to the
 * next actor. No rejected native reference is retained for another decision.
 */
function FlushRevival(APX_MissionRecorder Recorder, int UnitID)
{
    if (Recorder != none)
        Recorder.RecordRevivalChecks(UnitID, RevivalChecks);
    RevivalChecks.Length = 0;
}

/** Keep the first failed gate per slot. Never retain a rejected target's identity. */
function Reject(int AbilityID, int Slot, string Reason)
{
    local AttackSlot Row;

    if (Rows.Length >= 256)
    {
        bIncomplete = true;
        return;
    }
    Row.AbilityID = AbilityID;
    Row.Slot = Slot;
    Row.Gate = Reason;
    Rows.AddItem(Row);
}

/** Copy one qualified native entry after all per-target corrections.
 * Bound storage independently from tactical budgets, never truncate a comparison silently.
 */
function NoteAttackScore(int AbilityID, int Slot, AvailableTarget Target, float Value, bool bMoved, string FailedGate,
    optional int BindMissChance, optional APX_ShotOffers DirectShots, optional float Lethal)
{
    local AttackSlot Row;

    if (Value <= -1000.0)
    {
        Reject(AbilityID, Slot, FailedGate);
        return;
    }
    if (Rows.Length >= 256 || Target.AdditionalTargets.Length > 32)
    {
        bIncomplete = true;
        return;
    }
    Row.AbilityID = AbilityID;
    Row.Slot = Slot;
    Row.Target = Target;
    Row.Value = Value;
    Row.BindMissChance = BindMissChance;
    Row.Lethal = Lethal;
    if (DirectShots != none)
    {
        Row.ShotItem = DirectShots.StandardItemID;
        Row.ShotSource = DirectShots.StandardItem;
        Row.ShotFields = DirectShots.StandardFields;
        Row.ShotFrame = DirectShots.Frame;
        Row.RawChance = DirectShots.StandardRaw;
        Row.LowDamage = DirectShots.StandardMin;
        Row.HighDamage = DirectShots.StandardMax;
    }
    Row.bMoved = bMoved;
    Rows.AddItem(Row);
}

/** First exclusion for a matching ledger slot. Rejected slots do not
 * retain the primary target, so test the veto before inspecting the ID.
 */
private function string DirectBlock(const out AttackSlot Row, int TargetID)
{
    if (Row.Gate != "")
        return "rejected_" $ Row.Gate;
    if (Row.bMoved)
        return "moving";
    if (Row.Value <= 2.0)
        return "low_value";
    if (Row.BindMissChance > 0)
        return "bind";
    if (Row.Target.PrimaryTarget.ObjectID != TargetID)
        return "target";
    if (Row.Target.AdditionalTargets.Length != 0)
        return "multiple";
    return "";
}

/** Read the original stationary score or -1. The optional explanation
 * identifies the first veto without a second scan or a new preview.
 */
function float DirectValue(int AbilityID, int Slot, int TargetID, optional out string Rejection)
{
    local AttackSlot Row;
    local float Value;

    Rejection = "ledger_limit";
    if (bIncomplete)
        return -1.0;
    Rejection = "identity";
    if (AbilityID <= 0 || Slot < 0 || TargetID <= 0)
        return -1.0;
    Value = -1.0;
    Rejection = "no_value";
    foreach Rows(Row)
    {
        if (Row.AbilityID != AbilityID || Row.Slot != Slot)
            continue;
        Rejection = "duplicate";
        if (Value > 0.0)
            return -1.0;
        Rejection = DirectBlock(Row, TargetID);
        if (Rejection != "")
            return -1.0;
        Value = Row.Value;
    }
    return Value;
}

/** Store only single-target local winners with a real source-death ability.
 * Retain the original kill estimate, including any known miss damage.
 */
function RememberSource(XComGameState_Unit Actor, const out AvailableAction Action, int Slot, float Score)
{
    local SourceOffer Offer;
    local AttackSlot Row;
    local XComGameState_Unit Enemy;
    local StateObjectReference TriggerRef;

    if (bIncomplete || Sources.Length >= 8 || Slot < 0 || Slot >= Action.AvailableTargets.Length
        || Score <= 2.0 || Action.AvailableTargets[Slot].AdditionalTargets.Length != 0)
        return;
    Offer.SourceID = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Offer.SourceID));
    if (Enemy == none || !Actor.IsEnemyUnit(Enemy) || !Enemy.IsAlive())
        return;
    TriggerRef = Enemy.FindAbility('KillSiredZombies');
    if (TriggerRef.ObjectID <= 0)
        return;
    foreach Rows(Row)
    {
        if (Row.AbilityID != Action.AbilityObjectRef.ObjectID || Row.Slot != Slot || Row.Gate != ""
            || Row.Target.PrimaryTarget.ObjectID != Offer.SourceID || Row.Lethal <= 0.0 || Row.Lethal > 1.0)
            continue;
        Offer.Actor = Actor;
        Offer.Action = Action;
        Offer.Slot = Slot;
        Offer.Score = Score;
        Offer.Lethal = Row.Lethal;
        Sources.AddItem(Offer);
        return;
    }
}

/** Estimate the option to redirect a left-over shot. On a nonlethal
 * result keep the old fallback at zero extra credit. On a kill count
 * only the best independent target, never the existing linked kill.
 */
private function float RedirectCredit(APX_Controller Driver, XComGameState_Unit Shooter,
    const out SourceOffer Offer, int Victim, const out AvailableAction Shot)
{
    local XComGameState_Unit Enemy;
    local int Allies, Zombies, Index, Other;
    local float Backup;
    local string Links;

    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Offer.SourceID));
    if (Enemy == none || !Enemy.IsAlive())
        return 0.0;
    class'APX_CombatPlanner'.static.GetKnownSourceBenefits(Offer.Actor, Enemy, Allies, Zombies, Links);
    if (Zombies <= 0 || InStr(Links, "z" $ Victim $ ",") == INDEX_NONE)
        return 0.0;
    Backup = 0.0;
    for (Index = 0; Index < Shot.AvailableTargets.Length; ++Index)
    {
        Other = Shot.AvailableTargets[Index].PrimaryTarget.ObjectID;
        if (Other == Offer.SourceID || Other == Victim || InStr(Links, "z" $ Other $ ",") != INDEX_NONE
            || InStr(Links, "a" $ Other $ ",") != INDEX_NONE)
            continue;
        if (Driver.CanUseAction(Shooter, Shot, Index))
            Backup = FMax(Backup, DirectValue(Shot.AbilityObjectRef.ObjectID, Index, Other));
    }
    return Offer.Lethal * FMin(12.0, Backup * 0.2);
}

/** Compare both first orders against the same board. Require independent
 * actors and a currently usable native offer for each. After any outcome
 * the ordinary controller rebuilds all targets from the next committed state.
 */
function bool SourceFirst(APX_Controller Driver, APX_ContactApproach Approach, int OwnerID, int HistoryIndex,
    XComGameState_Unit Shooter, const out AvailableAction Shot, int Slot, float Score)
{
    local SourceOffer Offer;
    local int Victim;
    local float Credit, Best;
    local array<TTile> NoPath;

    FirstActor = none;
    if (Sources.Length == 0 || bIncomplete || Approach == none || Slot < 0 || Slot >= Shot.AvailableTargets.Length
        || Shot.AvailableTargets.Length < 2 || Shot.AvailableTargets.Length > 32)
        return false;
    Victim = Shot.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    if (DirectValue(Shot.AbilityObjectRef.ObjectID, Slot, Victim) <= 2.0
        || !Approach.Ready(Driver, OwnerID, HistoryIndex, Shooter, false, NoPath, Shot, Slot))
        return false;
    Best = Score;
    foreach Sources(Offer)
    {
        if (Offer.Actor == Shooter || Offer.Score + 12.0 <= Best)
            continue;
        Credit = RedirectCredit(Driver, Shooter, Offer, Victim, Shot);
        if (Credit <= 0.0 || Offer.Score + Credit <= Best
            || !Approach.Ready(Driver, OwnerID, HistoryIndex, Offer.Actor, false, NoPath, Offer.Action, Offer.Slot))
            continue;
        Best = Offer.Score + Credit;
        FirstActor = Offer.Actor;
        FirstAction = Offer.Action;
        FirstSlot = Offer.Slot;
        FirstScore = Offer.Score;
    }
    return FirstActor != none;
}

/** Pin the actual combat winner, including a deferred ordinary action.
 * The controller score may already include a squad-level opening penalty.
 */
function BindWinner(XComGameState_Unit Soldier, const out AvailableAction Action, int Slot, float Score)
{
    SelectedAbility = 0;
    if (Soldier == none || Slot < 0 || Slot >= Action.AvailableTargets.Length
        || Rows.Find('AbilityID', Action.AbilityObjectRef.ObjectID) == INDEX_NONE)
        return;
    SelectedAbility = Action.AbilityObjectRef.ObjectID;
    SelectedUnit = Soldier.ObjectID;
    SelectedSlot = Slot;
    SelectedCount = Action.AvailableTargets.Length;
    SelectedTarget = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    SelectedScore = Score;
}

/** Require the same primary and ordered secondary list. Never mix variants of an attack. */
private function bool SameTargets(AvailableTarget Before, AvailableTarget Current)
{
    local int Index;

    if (Before.PrimaryTarget.ObjectID != Current.PrimaryTarget.ObjectID
        || Before.AdditionalTargets.Length != Current.AdditionalTargets.Length)
        return false;
    for (Index = 0; Index < Before.AdditionalTargets.Length; ++Index)
    {
        if (Before.AdditionalTargets[Index].ObjectID != Current.AdditionalTargets[Index].ObjectID)
            return false;
    }
    return true;
}

/** Recheck public target gates before looking up a reportable type.
 * Destructibles have no soldier template. Identify the verified relay separately.
 */
private function string VisibleType(XComGameState_Unit Soldier, AvailableTarget Target,
    const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Unit Enemy;
    local XComGameState_Destructible Objective;
    local int TargetID;

    TargetID = Target.PrimaryTarget.ObjectID;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (Enemy != none)
    {
        if (VisibleEnemies.Find('ObjectID', TargetID) == INDEX_NONE
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies)
            || !class'APX_CombatPlanner'.static.AdditionalTargetsAreSafe(Soldier, Target, VisibleEnemies))
            return "";
        return string(Enemy.GetMyTemplateName());
    }
    Objective = XComGameState_Destructible(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (Objective == none || Objective.bRemoved || Objective.Health <= 0
        || !class'X2TacticalVisibilityHelpers'.static.CanXComSquadSeeTarget(TargetID)
        || !Objective.IsTargetable(Soldier.GetTeam()) || !Soldier.TargetIsEnemy(TargetID))
        return "";
    // Only qualified attack rows reach this method. A scene object has no unit template.
    if (!class'Helpers'.static.IsObjectiveTarget(TargetID))
        return "EnvironmentObject";
    if (class'APX_CombatPlanner'.static.IsTransmitterRelay(Objective))
        return "TransmitterRelay";
    return string(Objective.Class.Name);
}

/** Select the highest eligible different primary, keeping native order on exact ties.
 * No comparison is stronger than its coverage. Reject reordered or partial scans.
 */
private function string CompareSlots(APX_Controller Driver, APX_MissionRecorder Recorder,
    XComGameState_Unit Soldier, const out AvailableAction Action,
    const out array<StateObjectReference> VisibleEnemies)
{
    local AttackSlot Row, Winner, Other;
    local string CurrentType, OtherType, Reason;
    local int Seen;

    Reason = "single_target";
    foreach Rows(Row)
    {
        if (Row.AbilityID != SelectedAbility)
            continue;
        if (Row.Slot != Seen || Seen >= SelectedCount)
            return "|alt_status=unknown|alt_reason=changed_list";
        ++Seen;
        if (Row.Gate != "")
        {
            if (Reason == "single_target")
                Reason = Row.Gate;
            continue;
        }
        if (!SameTargets(Row.Target, Action.AvailableTargets[Row.Slot]))
            return "|alt_status=unknown|alt_reason=changed_list";
        CurrentType = VisibleType(Soldier, Row.Target, VisibleEnemies);
        if (Row.Slot == SelectedSlot)
        {
            if (CurrentType == "")
                return "|alt_status=unknown|alt_reason=winner_unavailable";
            Winner = Row;
            continue;
        }
        if (Row.Target.PrimaryTarget.ObjectID == SelectedTarget)
        {
            if (Reason == "single_target")
                Reason = "same_primary";
            continue;
        }
        if (CurrentType == "")
        {
            Reason = "visibility_or_safety";
            continue;
        }
        if (!Driver.CanUseAction(Soldier, Action, Row.Slot))
        {
            Reason = "submission_gate";
            continue;
        }
        if (OtherType == "" || Row.Value > Other.Value)
        {
            Other = Row;
            OtherType = CurrentType;
        }
    }
    if (Seen != SelectedCount || Winner.AbilityID == 0)
        return "|alt_status=unknown|alt_reason=incomplete_scan";
    if (Winner.ShotFields != "" && (!SameWeapon(Soldier, Winner)
        || (Other.ShotFields != "" && (Winner.ShotItem != Other.ShotItem || Winner.ShotSource != Other.ShotSource
            || Winner.ShotFrame != Other.ShotFrame))))
        return "|alt_status=unknown|alt_reason=changed_weapon";
    return ResultFields(Recorder, Winner, Other, OtherType, Reason);
}

/** Bind the frozen slot to its original equipped weapon and acting soldier.
 * The controller separately verifies the same committed frame on both sides.
 */
private function bool SameWeapon(XComGameState_Unit Soldier, const out AttackSlot Row)
{
    local XComGameState_Ability Ability;
    local XComGameState_Item Item;
    local XComGameStateHistory History;

    History = `XCOMHISTORY;
    if (History == none || Row.ShotFrame == none || Row.ShotFrame.HistoryIndex != History.GetCurrentHistoryIndex()
        || History.GetGameStateFromHistory(Row.ShotFrame.HistoryIndex) != Row.ShotFrame)
        return false;
    Ability = XComGameState_Ability(History.GetGameStateForObjectID(Row.AbilityID));
    if (Ability == none || Ability.bRemoved || (Ability.GetMyTemplateName() != 'StandardShot'
        && Ability.GetMyTemplateName() != 'SniperStandardFire' && Ability.GetMyTemplateName() != 'PistolStandardShot')
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID || Ability.SourceWeapon.ObjectID != Row.ShotItem
        || Row.ShotItem <= 0 || History.GetGameStateForObjectID(Soldier.ObjectID) != Soldier)
        return false;
    Item = Row.ShotSource;
    return Item != none && !Item.bRemoved && Item.ObjectID == Row.ShotItem
        && Item.OwnerStateObject.ObjectID == Soldier.ObjectID && History.GetGameStateForObjectID(Row.ShotItem) == Item;
}

/** Reuse only the three raw preview values printed by the recorder.
 * The scan can contain multiple soldiers. Reject duplicate or stale slots,
 * returning -1 for a native reread or the raw chance and damage bounds.
 */
function int ReadPreview(XComGameState_Unit Soldier, const out AvailableAction Action, int Slot,
    out WeaponDamageValue Low, out WeaponDamageValue High)
{
    local AttackSlot Row, Match;

    if (bIncomplete || Soldier == none || Slot < 0 || Slot >= Action.AvailableTargets.Length)
        return -1;
    foreach Rows(Row)
    {
        if (Row.AbilityID != Action.AbilityObjectRef.ObjectID || Row.Slot != Slot)
            continue;
        if (Match.AbilityID != 0 || Row.ShotFields == "" || Row.Gate != ""
            || !SameTargets(Row.Target, Action.AvailableTargets[Slot]))
            return -1;
        Match = Row;
    }
    if (Match.AbilityID <= 0 || !SameWeapon(Soldier, Match))
        return -1;
    Low.Damage = Match.LowDamage;
    High.Damage = Match.HighDamage;
    return Match.RawChance;
}

/** Report the planner's prediction separately from execution and the final squad score. */
private function string ResultFields(APX_MissionRecorder Recorder, AttackSlot Winner, AttackSlot Other,
    string OtherType, string Reason)
{
    local string Outcome, Kind, BindFields;

    BindFields = "";
    if (Winner.BindMissChance > 0)
        BindFields = "|bind_miss_pct=" $ Winner.BindMissChance;
    if (OtherType != "" && Other.BindMissChance > 0)
        BindFields = BindFields $ "|alt_bind_miss_pct=" $ Other.BindMissChance;
    if (Winner.ShotFields != "")
    {
        BindFields = BindFields $ "|shot_history=" $ `XCOMHISTORY.GetCurrentHistoryIndex()
            $ "|shot_item=" $ Winner.ShotItem $ Winner.ShotFields;
        if (OtherType != "" && Other.ShotFields != "")
            BindFields = BindFields $ Repl(Other.ShotFields, "|shot_", "|alt_shot_");
        else if (OtherType != "")
            BindFields = BindFields $ "|alt_shot_gate=outside_model";
    }

    if (OtherType == "")
        return "|alt_status=none|alt_reason=" $ Reason $ "|target_score=" $ Winner.Value
            $ "|target_requires_move=" $ Winner.bMoved $ BindFields;
    Kind = "unit";
    if (XComGameState_Destructible(`XCOMHISTORY.GetGameStateForObjectID(Other.Target.PrimaryTarget.ObjectID)) != none)
        Kind = "object";
    Outcome = "lower_score";
    if (Other.Value == Winner.Value)
        Outcome = "tie_native_order";
    if (Other.Value > Winner.Value || (Other.Value == Winner.Value && Other.Slot < Winner.Slot))
        return "|alt_status=unknown|alt_reason=winner_changed";
    return "|alt_status=ranked|alt_reason=" $ Outcome $ "|target_score=" $ Winner.Value
        $ "|target_requires_move=" $ Winner.bMoved $ "|alt_target=" $ Other.Target.PrimaryTarget.ObjectID
        $ "|alt_index=" $ Other.Slot $ "|alt_kind=" $ Kind $ "|alt_type=" $ Recorder.Safe(OtherType)
        $ "|alt_score=" $ Other.Value $ "|alt_requires_move=" $ Other.bMoved $ BindFields;
}

/** Match the selected order and committed history on both sides of visible reads.
 * A superseding action gets no evidence from the former winner.
 */
function string Describe(APX_Controller Driver, APX_MissionRecorder Recorder, int HistoryIndex,
    XComGameState_Unit Soldier, const out AvailableAction Action, int Slot, float Score)
{
    local array<StateObjectReference> VisibleEnemies;
    local string Fields;

    if (SelectedAbility <= 0 || Driver == none || Recorder == none || Soldier == none
        || SelectedUnit != Soldier.ObjectID || SelectedAbility != Action.AbilityObjectRef.ObjectID
        || SelectedSlot != Slot || SelectedScore != Score || SelectedCount != Action.AvailableTargets.Length
        || SelectedTarget != Action.AvailableTargets[Slot].PrimaryTarget.ObjectID
        || !Action.bInputTriggered || Action.bFreeAim || Action.AvailableCode != 'AA_Success'
        || !Driver.IsCurrentAidDecision(HistoryIndex) || !Driver.CanUseAction(Soldier, Action, Slot))
        return "";
    if (bIncomplete)
        return "|alt_status=unknown|alt_reason=capture_limit";
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
        Soldier.ControllingPlayer.ObjectID, VisibleEnemies);
    Fields = CompareSlots(Driver, Recorder, Soldier, Action, VisibleEnemies);
    if (!Driver.IsCurrentAidDecision(HistoryIndex))
        return "";
    return Fields;
}
