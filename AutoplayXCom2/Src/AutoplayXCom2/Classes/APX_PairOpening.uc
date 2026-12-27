/** Compare the first order of two active local soldiers on a single snapshot.
 * This object owns no dispatch or next-turn state. All points below are planner
 * utilities, never probabilities or predicted damage.
 */
class APX_PairOpening extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures);

/** Native alternatives for one actor. Only the local combat winner can be promoted. */
struct ActorOptions
{
    var XComGameState_Unit Soldier;
    var AvailableAction Shot;
    var int ShotSlot, ShotTarget, HunkerID, WinnerID;
    var float ShotScore, HunkerScore, WinnerScore;
    var TTile Destination;
    var string Basis, Coverage;
    var float Now, AfterAP, Geometry, Credit, Relief;
};

var private array<ActorOptions> Actors;
var private APX_Controller Driver;
var private APX_ContactApproach Approach;
var private APX_AidTiming Timing;
var private int Frame, PlayerID, Medic, Partner, PatientSlot, SelfSlot, MoveAP, ShotAP;
var private AvailableAction AidOffer;
var private array<TTile> Route;
var private bool bAmbiguous, bChanged, bMoving, bHasShot, bSelf;
var private float MoveValue, InitialValue, CastCost, SelfValue, StandValue, TransitValue, EndValue;
var private float StandGain, RouteGain, ShotPlan, MovePlan, Margin;
var private string Gate, Initial, Plan;
var privatewrite XComGameState_Unit SelectedUnit;
var privatewrite AvailableAction SelectedAction;
var privatewrite int SelectedSlot;
var privatewrite float SelectedScore;

/** Use the controller's existing history, map and remaining comparison budget. */
function Begin(APX_Controller OwnerDriver, APX_ContactApproach MapView, APX_AidTiming Aid,
    int HistoryIndex, int LocalPlayer)
{
    Driver = OwnerDriver;
    Approach = MapView;
    Timing = Aid;
    Frame = HistoryIndex;
    PlayerID = LocalPlayer;
    Medic = INDEX_NONE;
    SelfSlot = INDEX_NONE;
    PatientSlot = INDEX_NONE;
    MoveAP = INDEX_NONE;
    ShotAP = INDEX_NONE;
    Plan = "keep";
}

/** Count actors before scoring, including a third actor without a usable attack. */
function ObserveActor(XComGameState_Unit Soldier)
{
    local ActorOptions Row;

    if (Actors.Length >= 2 || Actors.Find('Soldier', Soldier) != INDEX_NONE)
    {
        bAmbiguous = true;
        return;
    }
    Row.Soldier = Soldier;
    Row.Basis = "unavailable";
    Row.Coverage = "unavailable";
    Row.Geometry = -1.0;
    Row.Credit = -1.0;
    Actors.AddItem(Row);
}

/** Keep the actual direct shot and native target index, not the AP-only movement estimate. */
function NoteShot(XComGameState_Unit Soldier, const out AvailableAction Action, int Slot, float Value)
{
    local int Index;

    Index = Actors.Find('Soldier', Soldier);
    if (Index == INDEX_NONE || bAmbiguous || Value <= Actors[Index].ShotScore)
        return;
    if (Action.AvailableTargets.Length > 16 || Slot < 0 || Slot >= Action.AvailableTargets.Length)
    {
        bAmbiguous = true;
        return;
    }
    Actors[Index].Shot = Action;
    Actors[Index].ShotSlot = Slot;
    Actors[Index].ShotTarget = Action.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    Actors[Index].ShotScore = Value;
}

/** Preserve the competing self offer without depending on the optional recorder. */
function NoteHunker(XComGameState_Unit Soldier, int AbilityID, float Value)
{
    local int Index;

    Index = Actors.Find('Soldier', Soldier);
    if (Index != INDEX_NONE && Value > Actors[Index].HunkerScore)
    {
        Actors[Index].HunkerID = AbilityID;
        Actors[Index].HunkerScore = Value;
    }
}

/** Copy one native Aid offer plus the installed mechanics already read for it. */
function NoteAid(XComGameState_Unit Soldier, const out AvailableAction Action,
    const out array<StateObjectReference> Contacts, const out array<int> Reactions, APX_AidExposure Exposure)
{
    if (bAmbiguous || Medic != INDEX_NONE || Action.AvailableTargets.Length > 2)
    {
        bAmbiguous = true;
        return;
    }
    Medic = Actors.Find('Soldier', Soldier);
    AidOffer = Action;
    Timing.Contacts = Contacts;
    Timing.PossibleReactions = Reactions;
    Timing.Exposure = Exposure;
}

/** Save the winner after controller adjustments, retaining other local priorities. */
function NoteWinner(XComGameState_Unit Soldier, const out AvailableAction Action, int Slot, float Score)
{
    local int Index;

    Index = Actors.Find('Soldier', Soldier);
    if (Index == INDEX_NONE)
        return;
    Actors[Index].WinnerID = Action.AbilityObjectRef.ObjectID;
    Actors[Index].WinnerScore = Score;
    if (Actors[Index].WinnerID == Actors[Index].Shot.AbilityObjectRef.ObjectID
        && Actors[Index].ShotSlot == Slot)
        Actors[Index].ShotScore = Score;
}

/** Carry the already priced loss and waiver with this exact tile. Never price it twice. */
function NoteLine(XComGameState_Unit Soldier, TTile Tile, float RiskReduction,
    float RetainedAP, APX_WoundedShots Lines)
{
    local int Index;

    Index = Actors.Find('Soldier', Soldier);
    if (Index == INDEX_NONE || Lines == none || Lines.Basis == "" || !Lines.Current(Soldier, Frame))
        return;
    Actors[Index].Destination = Tile;
    Actors[Index].Relief = RiskReduction;
    Actors[Index].Basis = Lines.Basis;
    Actors[Index].Coverage = Lines.Coverage();
    Actors[Index].Now = Lines.CurrentValue;
    Actors[Index].AfterAP = RetainedAP;
    Actors[Index].Geometry = Lines.LineValue;
    Actors[Index].Credit = Lines.PriceCredit;
}

/** Reject mixed frames, changed control, hidden openers and higher-priority rescue or escape needs. */
private function bool Current()
{
    local ActorOptions Row;

    if (Approach == none || !Driver.IsCurrentAidDecision(Frame) || !Approach.CurrentMap() || `TACTICALRULES == none
        || (Timing.Exposure != none && (Timing.Exposure.DecisionIndex != Frame || !Timing.Exposure.CurrentDecision()))
        || PlayerID <= 0 || `TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID != PlayerID
        || `TACTICALRULES.GetLocalClientPlayerObjectID() != PlayerID)
        return false;
    foreach Actors(Row)
    {
        if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Row.Soldier, PlayerID) || !Row.Soldier.IsAbleToAct()
            || Row.Soldier.IsConcealed() || Row.Soldier.bRemoved
            || `XCOMHISTORY.GetGameStateForObjectID(Row.Soldier.ObjectID) != Row.Soldier)
            return false;
    }
    return true;
}

/** Reject non-ordinary movement, deadline, evacuation and blast priorities. */
private function bool Ordinary()
{
    local ActorOptions Row;

    if (class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Actors[Medic].Soldier))
        return false;
    foreach Actors(Row)
    {
        if (Driver.HasAmbushStationaryHazard(Row.Soldier)
            || class'APX_MissionPlanner'.static.ShouldEvacuate(Row.Soldier)
            || class'APX_HazardKnowledge'.static.NeedsPoisonEscape(Row.Soldier))
            return false;
    }
    return true;
}

/** Locate both recipients by identity. No mapping by enumeration position. */
private function bool ReadSlots()
{
    local int Slot, ID;

    for (Slot = 0; Slot < AidOffer.AvailableTargets.Length; ++Slot)
    {
        ID = AidOffer.AvailableTargets[Slot].PrimaryTarget.ObjectID;
        if (AidOffer.AvailableTargets[Slot].AdditionalTargets.Length != 0)
            return false;
        if (ID == Actors[Partner].Soldier.ObjectID && PatientSlot == INDEX_NONE)
            PatientSlot = Slot;
        else if (ID == Actors[Medic].Soldier.ObjectID && SelfSlot == INDEX_NONE)
            SelfSlot = Slot;
        else
            return false;
    }
    return PatientSlot != INDEX_NONE;
}

/** Revalidate a live Aid target and the exact slot, including cooldown and ownership. */
private function bool CanCast(int Slot, XComGameState_Unit Recipient)
{
    return Slot >= 0 && class'APX_CombatPlanner'.static.AidRecipientGate(Timing.Caster, Recipient) == ""
        && Timing.CurrentCast(Approach, PlayerID, Frame, AidOffer, false, Slot)
        && Approach.Ready(Driver, PlayerID, Frame, Timing.Caster, false, Route, AidOffer, Slot);
}

/** Compare only one ordinary blue route, including the native typed point projection. */
private function bool ReadMove(XComGameState_Unit Wounded, const out array<TTile> BestPath)
{
    local array<name> Points;
    local int Index;

    if (!Timing.ReadRetainedMove(Wounded.ObjectID, Route, MoveValue)
        || !class'APX_AidTiming'.static.IsBlue(Wounded, Route)
        || !class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Wounded, Points)
        || Wounded.ActionPoints.Length - Points.Length != 1
        || !Approach.Ready(Driver, PlayerID, Frame, Wounded, true, Route, AidOffer, INDEX_NONE))
        return false;
    MoveAP = Points.Length;
    if (bMoving)
    {
        if (BestPath.Length != Route.Length || InitialValue != MoveValue)
            return false;
        for (Index = 0; Index < Route.Length; ++Index)
        {
            if (BestPath[Index] != Route[Index])
                return false;
        }
    }
    return Actors[Partner].Basis == "unavailable" || Actors[Partner].Destination == Route[Route.Length - 1];
}

/** Recheck the retained native shot and its actual payment. A lost line is a
 * forecast only and can never supply an order or substitute for this check.
 */
private function bool ReadShot()
{
    local XComGameState_Ability WeaponAction;
    local array<name> Points;
    local ActorOptions Row;

    Row = Actors[Partner];
    if (Row.ShotScore <= 0.0 || !Approach.Ready(Driver, PlayerID, Frame, Row.Soldier,
        false, Route, Row.Shot, Row.ShotSlot))
        return false;
    WeaponAction = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Row.Shot.AbilityObjectRef.ObjectID));
    if (WeaponAction == none || !class'APX_ActionEconomy'.static.ProjectAfterAction(
        WeaponAction, Row.Soldier, Points, false, WeaponAction.GetMyTemplateName() == 'PistolStandardShot'))
        return false;
    ShotAP = Points.Length;
    return true;
}

/** Apply the existing one-attack preparation cap only for a verified typed remainder. */
private function float CastValue(float Value)
{
    if (Timing.AfterShot < 0)
        return Value;
    return class'APX_ActionEconomy'.static.PreparationSequenceScore(Value, Timing.AttackValue);
}

/** Price the strongest incompatible use of the specialist. Never add their
 * own shot, escape, protection and Hunker together. An alternative retained
 * shot also sets a floor so it cannot be counted on both actors.
 */
private function float Opportunity()
{
    local ActorOptions Row;
    local array<TTile> Path;
    local float Value, Score;

    Row = Actors[Medic];
    Value = FMax(Row.ShotScore, Row.HunkerScore);
    if (Row.WinnerID != AidOffer.AbilityObjectRef.ObjectID)
        Value = FMax(Value, Row.WinnerScore);
    if (Timing.ReadRetainedMove(Row.Soldier.ObjectID, Path, Score))
        Value = FMax(Value, Score);
    if (Timing.AfterShot >= 0)
        Value = FMax(Value, Timing.AttackValue);
    if (bSelf)
        Value = FMax(Value, CastValue(SelfValue));
    return Value;
}

/** Score defense-sensitive exposure at one position, including at most
 * one confirmed pull premium. Ineligible exposure never receives a cast.
 */
private function float Protection(XComGameState_Unit Soldier, float Risk, float Control)
{
    local float Health;

    Health = Soldier.GetCurrentStat(eStat_HP) / FMax(1.0, Soldier.GetMaxStat(eStat_HP));
    return FMax(0.0, class'APX_CombatPlanner'.static.ScoreAidDefense(Health, Risk, Timing.Contacts.Length) + Control);
}

/** One cast can cover transit and arrival. Credit only the larger benefit.
 * Movement already includes its own loss of fire and position utility.
 */
private function Price(XComGameState_Unit Wounded)
{
    local float Risk, Control;

    Timing.ReadRoute(Wounded, Route, Frame);
    // The aggregate exposure cannot be attributed to one observed shooter.
    if (Timing.ReactionLanes > 1)
        Timing.Reaction = "unknown";
    StandValue = Protection(Wounded, Timing.OriginRisk, Timing.OriginControl);
    EndValue = Protection(Wounded, Timing.EndRisk, Timing.EndControl);
    if (Timing.Reaction == "observed_arm")
        TransitValue = Protection(Wounded, Timing.TransitRisk, 0.0);
    if (bSelf)
    {
        Risk = Timing.RiskAt(Timing.Caster, Timing.Caster.TileLocation);
        if (Timing.Exposure != none)
            Control = Timing.Exposure.Bonus;
        SelfValue = Protection(Timing.Caster, Risk, Control);
    }
    CastCost = Opportunity();
    StandGain = FMax(0.0, CastValue(StandValue) - CastCost);
    RouteGain = FMax(0.0, CastValue(FMax(EndValue, TransitValue)) - CastCost);
    Margin = 2.0 + FMin(4.0, float(Timing.CooldownTurns));
    MovePlan = MoveValue + RouteGain;
    if (bHasShot)
        ShotPlan = Actors[Partner].ShotScore + StandGain;
}

/** Only displace a non-critical move. Fire first when staying is better
 * even after reserving the specialist's alternative. Spending Aid before
 * a shot is unnecessary because its result can remove the threat altogether.
 */
private function string Decide()
{
    local ActorOptions Row;

    Row = Actors[Partner];
    if (!bMoving)
        return "observe_action_first";
    if (Row.Relief >= 8.0 && Row.Credit < 0.0)
        return "critical_retreat";
    if (Timing.Reaction == "unknown")
        return "uncertain_transit";
    if (bHasShot && Row.WinnerID == Row.Shot.AbilityObjectRef.ObjectID
        && (Row.Coverage == "complete" || Row.Basis == "no_current_shot_retained_by_ap")
        && Row.Geometry >= 0.0 && Row.Geometry < Row.Now
        && Row.Credit >= 0.0 && Timing.OriginControl <= Timing.EndControl
        && ShotPlan > MovePlan + Margin)
    {
        SelectedUnit = Row.Soldier;
        SelectedAction = Row.Shot;
        SelectedSlot = Row.ShotSlot;
        SelectedScore = Row.ShotScore;
        Plan = "shot";
        return "protectable_position";
    }
    if (Timing.Reaction == "observed_arm" && TransitValue > 0.0 && RouteGain > Margin)
    {
        SelectedUnit = Timing.Caster;
        SelectedAction = AidOffer;
        SelectedSlot = PatientSlot;
        SelectedScore = CastValue(FMax(TransitValue, EndValue));
        Plan = "aid";
        return "protect_crossing";
    }
    return "keep_move";
}

/** Bind the initial winner to the ordinary proposal, never a similarly
 * named special movement or an unrelated action of either actor.
 */
private function string OpeningKind(XComGameState_Unit BestUnit, const out AvailableAction BestAction,
    int BestSlot, string Planner)
{
    local ActorOptions Row;

    if (BestUnit == Actors[Medic].Soldier && !bMoving)
    {
        Row = Actors[Medic];
        if (Row.WinnerID > 0 && Row.WinnerID == BestAction.AbilityObjectRef.ObjectID
            && Row.WinnerID == Row.Shot.AbilityObjectRef.ObjectID && Row.ShotSlot == BestSlot)
            return "medic_shot";
        return "";
    }
    Row = Actors[Partner];
    if (BestUnit != Row.Soldier)
        return "";
    if (bMoving && Planner == "mission")
        return "move";
    if (bMoving || Row.WinnerID <= 0 || Row.WinnerID != BestAction.AbilityObjectRef.ObjectID)
        return "";
    if (Row.WinnerID == Row.HunkerID)
        return "hunker";
    if (Row.WinnerID == Row.Shot.AbilityObjectRef.ObjectID && Row.ShotSlot == BestSlot)
        return "shot";
    return "";
}

/** Check the typed cost and buff contract before spending any route work.
 * The current player can pay for only one of the two available recipients.
 */
private function bool ReadCast(const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Ability Ability;

    Timing.Driver = Driver;
    Timing.Caster = Actors[Medic].Soldier;
    Timing.CastID = AidOffer.AbilityObjectRef.ObjectID;
    Timing.CastSlot = PatientSlot;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Timing.CastID));
    if (Ability == none || !CanCast(PatientSlot, Actors[Partner].Soldier)
        || !Timing.CanCompare(Timing.Caster, Ability))
        return false;
    bSelf = CanCast(SelfSlot, Timing.Caster);
    if (SelfSlot != INDEX_NONE && !bSelf)
        return false;
    Timing.ReadSequence(Timing.Caster, Ability, VisibleEnemies);
    return true;
}

/** Called after normal Aid timing. A failed gate leaves the existing winner intact. */
function bool Evaluate(bool bPriority, const out array<StateObjectReference> VisibleEnemies,
    XComGameState_Unit BestUnit, const out AvailableAction BestAction, int BestSlot, float BestValue,
    bool bMove, string Planner, const out array<TTile> BestPath)
{
    local XComGameState_Unit Wounded;

    if (bAmbiguous || Actors.Length != 2 || Medic == INDEX_NONE || Timing.CastID > 0 || !Current())
        return false;
    Partner = 1 - Medic;
    Wounded = Actors[Partner].Soldier;
    if (Wounded.GetCurrentStat(eStat_HP) >= 0.5 * Wounded.GetMaxStat(eStat_HP))
        return false;
    bMoving = bMove;
    Initial = OpeningKind(BestUnit, BestAction, BestSlot, Planner);
    InitialValue = BestValue;
    if (Initial == "")
        return false;
    Gate = "priority";
    if (bPriority || !Ordinary() || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Actors[Medic].Soldier, VisibleEnemies))
        return false;
    Gate = "contacts";
    if (Timing.Contacts.Length == 0 || Timing.PossibleReactions.Find(INDEX_NONE) != INDEX_NONE)
        return false;
    Gate = "cast";
    if (!ReadSlots() || !ReadCast(VisibleEnemies))
        return false;
    Gate = "route";
    if (!ReadMove(Wounded, BestPath))
        return false;
    Gate = "shot";
    bHasShot = ReadShot();
    if (!bHasShot && Actors[Partner].ShotScore > 0.0)
        return false;
    Price(Wounded);
    Gate = "stale";
    if (!Current())
        return false;
    Gate = Decide();
    bChanged = Plan != "keep";
    return bChanged;
}

/** Later priority overrides own their own safety checks. */
function bool Matches(XComGameState_Unit Soldier, const out AvailableAction Action, int Slot)
{
    return bChanged && Soldier == SelectedUnit && Slot == SelectedSlot
        && Action.AbilityObjectRef.ObjectID == SelectedAction.AbilityObjectRef.ObjectID;
}

/** Recheck the winning native order even when the comparison kept it.
 * A superseding plan uses the controller's own validation for that plan.
 */
function bool Tracks(XComGameState_Unit Soldier, const out AvailableAction Action, int Slot,
    bool bMove, string Planner)
{
    if (bChanged)
        return !bMove && Matches(Soldier, Action, Slot);
    return Margin > 0.0 && bMove == bMoving && OpeningKind(Soldier, Action, Slot, Planner) == Initial;
}

/** Require the same two legal options at dispatch. The controller checks
 * the actual selected action separately, including its target and owner.
 */
function bool Ready()
{
    if (!bChanged || !Current() || !CanCast(PatientSlot, Actors[Partner].Soldier))
        return false;
    if (Plan == "aid")
        return Approach.Ready(Driver, PlayerID, Frame, Actors[Partner].Soldier, true, Route, AidOffer, INDEX_NONE);
    return true;
}

/** Freeze the decision inputs before dispatch. Gate-only records contain
 * no fabricated numerical estimates when qualification was interrupted.
 */
function string Describe()
{
    local string Detail;
    local ActorOptions Row;

    local TTile Tile;

    if (Gate == "" || Gate == "stale")
        return "";
    Row = Actors[Partner];
    Detail = "frame=" $ Frame @ "owner=" $ PlayerID @ "medic=" $ Actors[Medic].Soldier.ObjectID
        @ "partner=" $ Row.Soldier.ObjectID @ "cast=" $ AidOffer.AbilityObjectRef.ObjectID
        @ "initial=" $ Initial @ "initial_value=" $ InitialValue @ "gate=" $ Gate @ "plan=" $ Plan
        @ "patient_slot=" $ PatientSlot @ "self_slot=" $ SelfSlot
        @ "shot=" $ Row.Shot.AbilityObjectRef.ObjectID @ "shot_value=" $ Row.ShotScore
        @ "shot_target=" $ Row.ShotTarget @ "shot_slot=" $ Row.ShotSlot
        @ "medic_shot=" $ Actors[Medic].Shot.AbilityObjectRef.ObjectID @ "medic_value=" $ Actors[Medic].ShotScore
        @ "medic_target=" $ Actors[Medic].ShotTarget @ "medic_slot=" $ Actors[Medic].ShotSlot
        @ "medic_hunker=" $ Actors[Medic].HunkerScore @ "local_winner=" $ Row.WinnerID
        @ "hunker_id=" $ Row.HunkerID @ "hunker=" $ Row.HunkerScore;
    if (Margin <= 0.0)
        return Detail;
    Tile = Route[Route.Length - 1];
    return Detail @ "move=" $ MoveValue @ "x=" $ Tile.X @ "y=" $ Tile.Y @ "z=" $ Tile.Z
        @ "origin=" $ Timing.OriginRisk @ "transit=" $ Timing.TransitRisk @ "end=" $ Timing.EndRisk
        @ "reaction=" $ Timing.Reaction @ "lanes=" $ Timing.ReactionLanes
        @ "pull_now=" $ Timing.OriginControl @ "pull_end=" $ Timing.EndControl
        @ "self_aid=" $ SelfValue @ "stand_aid=" $ StandValue @ "transit_aid=" $ TransitValue @ "end_aid=" $ EndValue
        @ "opportunity=" $ CastCost @ "stand_gain=" $ StandGain @ "route_gain=" $ RouteGain
        @ "shot_plan=" $ ShotPlan @ "move_plan=" $ MovePlan @ "margin=" $ Margin
        @ "line=" $ Row.Basis @ "coverage=" $ Row.Coverage @ "now=" $ Row.Now
        @ "after_ap=" $ Row.AfterAP @ "geometry=" $ Row.Geometry
        @ "credit=" $ Row.Credit @ "relief=" $ Row.Relief @ "move_ap=" $ MoveAP @ "shot_ap=" $ ShotAP
        @ "defense=" $ Timing.DefenseBonus @ "cooldown=" $ Timing.CooldownTurns
        @ "cast_ap=" $ Timing.AfterCast @ "follow_ap=" $ Timing.AfterShot @ "follow=" $ Timing.AttackValue
        @ "selected=" $ SelectedAction.AbilityObjectRef.ObjectID @ "selected_slot=" $ SelectedSlot;
}
