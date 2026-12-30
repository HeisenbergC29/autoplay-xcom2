/** One rescue decision, from first contact through zero margin. Compare nominal danger at real civilian tiles
 * with the player's current offers. Never plan a hostile order or queue a
 * second action. All fields die with the controller's current decision.
 */
class APX_CivilianDelay extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, X2GameRulesetVisibilityDataStructures);

/** Primary weapon in this frame, including stationary strike reach in tiles. */
struct KnownWeapon
{
    var XComGameState_Unit Enemy;
    var X2WeaponTemplate Template;
    var float Strike;
};

/** Each source can contribute at most one nominal lethal hit per civilian. */
struct Exposure
{
    var int CivilianID;
    var array<int> Sources;
    var int Missing;
};

/** Highest ranked ordinary delay for one actor, from the native action scan. */
struct DelayOffer
{
    var XComGameState_Unit Soldier;
    var XComGameState_Ability Ability;
    var AvailableAction Offer;
    var int Slot;
    var float Value;
    var string Kind;
    var bool bUnknownCost;
};

/** One comparison, in planner points. AP is -1 unknown, 0 lost, 1 retained. */
struct Intervention
{
    var int ActorID, CivilianID, SourceID, Count, AbilityID, AP, WaitID, Missing;
    var float Chance, Credit, Value;
    var string Kind;
};

var private APX_Controller Driver;
var private int Frame, PlayerID, FinalID;
var private array<KnownWeapon> Weapons;
var private bool bReaction;
var private array<Exposure> Risks;
var private array<DelayOffer> Delays;
var private string Gate;
var private Intervention Shot, BestShot, BestRoute;
var private int BestWait, WaitActor;
var private float WaitValue;
var private string WaitKind;
var privatewrite AvailableAction Retained;
var privatewrite int RetainedSlot;
var privatewrite float RetainedValue;
var private int WindowMargin, LossRate, UnknownSources, UnknownMarkers, UnknownPairs;

/** Record observed civilian slack and last turn's loss rate for this frame. */
function SetWindow(int Margin, int Losses)
{
    WindowMargin = Max(0, Margin);
    LossRate = Max(0, Losses);
}

/** Estimate exposed turns at six tiles per turn from the origin. A slower
 * endpoint must never earn urgency by inflating its own travel time.
 * An actual ring gets a separate bonus on top of its existing base score.
 * Remaining AP improves the base score but never guarantees a second move.
 */
private function float ApproachCredit(float Before, float After, bool bRing)
{
    local float Turns, Shortfall;

    if (Before <= After || After < 0.0 || LossRate <= 0)
        return 0.0;
    if (bRing)
        return FMin(15.0, 3.0 + 4.0 * float(LossRate));
    Turns = FMin(4.0, FMax(1.0, Before / 6.0));
    Shortfall = FMax(0.0, (Turns + 1.0) * float(LossRate) - float(WindowMargin));
    return FMin(36.0, 8.0 + FMin(12.0, Before - After) + 6.0 * Shortfall);
}

/** Capture one weapon per actor. Melee uses only the actual strike
 * component of the reach estimate. A future path cannot establish a hit.
 */
private function bool ReadSource(XComGameState_Unit Enemy)
{
    local XComGameState_Item Weapon;
    local XComGameState_Ability StrikeAbility;
    local KnownWeapon Profile;
    local float Radius;

    if (Enemy == none || Enemy.bRemoved || Enemy.bRemovedFromPlay || !Enemy.IsAlive()
        || Enemy.IsIncapacitated() || `XWORLD.IsTileOutOfRange(Enemy.TileLocation))
        return false;
    if (Weapons.Find('Enemy', Enemy) != INDEX_NONE)
        return true;
    Weapon = Enemy.GetPrimaryWeapon();
    if (Weapon == none || Weapon.bRemoved || Weapon.OwnerStateObject.ObjectID != Enemy.ObjectID)
        return false;
    Profile.Enemy = Enemy;
    Profile.Template = X2WeaponTemplate(Weapon.GetMyTemplate());
    if (Profile.Template == none)
        return false;
    if (Enemy.IsMeleeOnly())
    {
        if (class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy, StrikeAbility, Radius) < 0.0
            || StrikeAbility == none || StrikeAbility.SourceWeapon.ObjectID != Weapon.ObjectID || Radius <= 0.0
            || StrikeAbility.GetMyTemplate() == none || StrikeAbility.GetMyTemplate().AbilityMultiTargetStyle != none)
            return false;
        Profile.Strike = Radius;
    }
    else if (Weapon.GetClipSize() > 0 && Weapon.Ammo <= 0)
        return true;
    Weapons.AddItem(Profile);
    return true;
}

/** Negative means missing data. Zero excludes only the measured direct
 * hit. Do not count melee through a wall, after moving or via a cone.
 */
private static function float DirectHit(KnownWeapon Profile, XComGameState_Unit Civilian)
{
    local GameRulesCache_VisibilityInfo Sight;

    if (Profile.Strike > 0.0 && !`XWORLD.CanSeeTileToTile(Profile.Enemy.TileLocation, Civilian.TileLocation, Sight))
        return 0.0;
    return class'APX_MissionPlanner'.static.CivilianThreatHit(Profile.Enemy,
        Profile.Template, Civilian, Civilian.TileLocation, Profile.Strike);
}

/** Keep unresolved weapon lanes local to this civilian. */
private function bool ObserveMarker(XComGameState_Unit Civilian)
{
    local Exposure Row;
    local KnownWeapon Profile;
    local float Health, Damage;

    if (!class'APX_CivilianRescueKnowledge'.static.IsVisibleRescueCivilian(Civilian)
        || `XWORLD.IsTileOutOfRange(Civilian.TileLocation))
        return false;
    Health = Civilian.GetCurrentStat(eStat_HP) + Civilian.GetCurrentStat(eStat_ShieldHP);
    if (Health <= 0.0)
        return false;
    Row.CivilianID = Civilian.ObjectID;
    foreach Weapons(Profile)
    {
        Damage = DirectHit(Profile, Civilian);
        if (Damage < 0.0)
        {
            ++Row.Missing;
            ++UnknownPairs;
            continue;
        }
        if (Damage >= Health)
            Row.Sources.AddItem(Profile.Enemy.ObjectID);
    }
    if (Row.Sources.Length > 0)
        Risks.AddItem(Row);
    return true;
}

/** Read the configured intel once. Never expose a hidden enemy to target
 * selection. At most 24 markers and 16 known weapons, no new path queries.
 */
function Begin(APX_Controller Owner, int HistoryIndex, int LocalID, XComGameState_Unit Soldier,
    const out array<StateObjectReference> Civilians, bool bPriority, int LastEnemyID)
{
    local array<StateObjectReference> Enemies;
    local StateObjectReference Ref;

    Driver = Owner;
    Frame = HistoryIndex;
    FinalID = LastEnemyID;
    PlayerID = LocalID;
    WaitKind = "none";
    BestRoute.Kind = "none";
    Gate = "priority";
    if (bPriority)
        return;
    Gate = "no_markers";
    if (Civilians.Length == 0)
        return;
    Gate = "unknown";
    if (!Current(Soldier))
        return;
    class'APX_MissionPlanner'.static.GetVisibleThreats(Soldier, Enemies);
    if (Enemies.Length == 0)
    {
        Gate = "no_sources";
        return;
    }
    if (Enemies.Length > 16 || Civilians.Length > 24)
    {
        Gate = "budget";
        return;
    }
    foreach Enemies(Ref)
    {
        if (!ReadSource(XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID))))
            ++UnknownSources;
    }
    bReaction = class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Soldier, Enemies);
    foreach Civilians(Ref)
    {
        if (!ObserveMarker(XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID))))
            ++UnknownMarkers;
    }
    if (!Current(Soldier))
    {
        Risks.Length = 0;
        return;
    }
    if (Risks.Length == 0 && UnknownSources + UnknownMarkers + UnknownPairs > 0)
        return;
    Gate = "no_direct";
    if (Risks.Length > 0)
        Gate = "direct";
}

/** Bind all opportunities to this active local actor and committed frame. */
private function bool Current(XComGameState_Unit Soldier)
{
    return Driver != none && Driver.CurrentFireDecision(Frame, PlayerID) && `XWORLD != none
        && class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, PlayerID)
        && Soldier.IsAbleToAct() && `XCOMHISTORY.GetGameStateForObjectID(Soldier.ObjectID) == Soldier;
}

/** Retain one actual delay per soldier, including a pistol reserve. Never
 * inherit a conditional reload premium or revive a vetoed self action.
 */
function NoteWait(XComGameState_Unit Soldier, XComGameState_Ability Ability, AvailableAction Action,
    int Slot, float Value, bool bReload)
{
    local int Index;
    local DelayOffer Row;
    local int Total, Standard;

    if (Value <= 0.0 || Ability == none || Ability.bRemoved || !Current(Soldier)
        || !Driver.CanUseAction(Soldier, Action, Slot))
        return;
    Index = Delays.Find('Soldier', Soldier);
    if (Index != INDEX_NONE && Delays[Index].Value >= Value)
        return;
    Row.Soldier = Soldier;
    Row.Ability = Ability;
    Row.Offer = Action;
    Row.Slot = Slot;
    Row.Value = Value;
    Row.Kind = "overwatch";
    if (bReload)
    {
        Row.Kind = "reload";
        // Never invoke a weapon's free reload callback to predict AP.
        Row.bUnknownCost = class'APX_CombatPlanner'.static.ReadReloadPointCost(
            Soldier, Ability, Ability.GetSourceWeapon(), Total, Standard) < 0;
    }
    if (Index == INDEX_NONE)
        Delays.AddItem(Row);
    else
        Delays[Index] = Row;
    if (Value > WaitValue)
    {
        WaitValue = Value;
        BestWait = Ability.ObjectID;
        WaitActor = Soldier.ObjectID;
        WaitKind = Row.Kind;
    }
}

/** Only an existing action with one supported AP cost can be retained.
 * A reserve may consume ammo and end the turn. Never project a shot
 * behind a reserve, a ruler reaction or a custom cost.
 */
private function int AfterWait(DelayOffer Waiting, XComGameState_Ability Follow, bool bMove)
{
    local array<name> Points;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints AP;
    local int Count;

    if (Waiting.bUnknownCost || bReaction || Follow == none || Follow.bRemoved || Follow.GetMyTemplate() == none
        || Follow.OwnerStateObject.ObjectID != Waiting.Soldier.ObjectID
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Waiting.Ability, Waiting.Soldier, Points))
        return -1;
    foreach Follow.GetMyTemplate().AbilityCosts(Cost)
    {
        AP = X2AbilityCost_ActionPoints(Cost);
        if (AP == none)
            continue;
        // Quickdraw changes spending after the pistol shot, not affordability.
        if (!class'APX_BindReload'.static.ValidCost(AP, bMove)
            && (bMove || AP.Class != class'X2AbilityCost_QuickdrawActionPoints'
                || Follow.GetMyTemplateName() != 'PistolStandardShot' || AP.bMoveCost
                || AP.iNumPoints != 1 || AP.bAddWeaponTypicalCost || AP.AllowedTypes.Length == 0))
            return -1;
        ++Count;
    }
    if (Count != 1)
        return -1;
    if (Points.Length == 0 || !class'APX_MissionPlanner'.static.CanAttackWithActionPoints(
        Follow, Waiting.Soldier, Points))
        return 0;
    if (Waiting.Kind != "reload")
        return -1;
    return 1;
}

/** Replace the old proximity premium, never add both. One source covering
 * several markers earns at most one share, for the least-contested marker.
 * The caller already checked the target, safety, and full-hit preview.
 */
function float PriceAttack(XComGameState_Unit Soldier, XComGameState_Ability Ability, int EnemyID,
    float Base, float Kill, bool bNear)
{
    local Exposure Row;
    local Intervention Candidate;

    if (Gate == "priority")
        return class'APX_CivilianRescueKnowledge'.static.CivilianAttackScore(Base, WindowMargin, Kill, bNear, false);
    if (Gate != "direct" || Base <= 0.0 || Kill <= 0.0 || Kill > 1.0 || Ability.bRemoved || !Current(Soldier))
        return Base;
    foreach Risks(Row)
    {
        if (Row.Sources.Find(EnemyID) != INDEX_NONE && (Candidate.Count == 0
            || Row.Sources.Length + Row.Missing < Candidate.Count + Candidate.Missing
            || (Row.Sources.Length + Row.Missing == Candidate.Count + Candidate.Missing
                && Row.CivilianID < Candidate.CivilianID)))
        {
            Candidate.CivilianID = Row.CivilianID;
            Candidate.Count = Row.Sources.Length;
            Candidate.Missing = Row.Missing;
        }
    }
    if (Candidate.Count == 0)
        return Base;
    Candidate.Chance = Kill;
    Candidate.SourceID = EnemyID;
    Candidate.AbilityID = Ability.ObjectID;
    Candidate.ActorID = Soldier.ObjectID;
    Candidate.Credit = 30.0 * Kill / float(Candidate.Count);
    if (UnknownSources + Candidate.Missing > 0)
        Candidate.Credit *= 0.5;
    Candidate.Value = WithCredit(Base, Candidate.Credit);
    Candidate.Credit = Candidate.Value - Base;
    Candidate.AP = -1;
    if (Shot.ActorID != Soldier.ObjectID || Candidate.Value > Shot.Value)
        Shot = Candidate;
    if (Candidate.Value > BestShot.Value)
        BestShot = Candidate;
    return Candidate.Value;
}

/** A better reload may retain the same legal stationary shot. Carry over
 * its one risk credit only when comparing that exact winning offer. Never
 * assume a new target after reloading or a successful future shot.
 */
function bool PreferReload(XComGameState_Unit Soldier, AvailableAction Winner, int Slot, float Value)
{
    local int Index;
    local XComGameState_Ability Attack;

    if (Shot.ActorID != Soldier.ObjectID || Shot.AbilityID != Winner.AbilityObjectRef.ObjectID
        || Slot < 0 || Slot >= Winner.AvailableTargets.Length
        || Shot.SourceID != Winner.AvailableTargets[Slot].PrimaryTarget.ObjectID
        || !Current(Soldier) || !Driver.CanUseAction(Soldier, Winner, Slot))
        return false;
    Index = Delays.Find('Soldier', Soldier);
    if (Index == INDEX_NONE)
        return false;
    Attack = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Shot.AbilityID));
    if (Attack == none || (Attack.GetMyTemplateName() != 'StandardShot'
        && Attack.GetMyTemplateName() != 'PistolStandardShot'))
        return false;
    Shot.AP = AfterWait(Delays[Index], Attack, false);
    Shot.WaitID = Delays[Index].Ability.ObjectID;
    if (BestShot.AbilityID == Shot.AbilityID && BestShot.SourceID == Shot.SourceID)
        BestShot = Shot;
    if (Shot.AP != 1 || Delays[Index].Value <= Value - Shot.Credit
        || Driver.HasAmbushStationaryHazard(Soldier))
        return false;
    Retained = Delays[Index].Offer;
    RetainedSlot = Delays[Index].Slot;
    RetainedValue = Delays[Index].Value + Shot.Credit;
    return true;
}

/** Price only a checked blue endpoint. Entering the ring addresses all
 * nominal sources. Progress is worth only the closed distance fraction,
 * and only if a competing delay consumes this soldier's blue move.
 * Keep the existing 107-point higher-priority boundary open.
 */
function float PriceRoute(XComGameState_Unit Soldier, XComGameState_Unit Civilian, bool bRing,
    float Before, float After, float Value, const out array<TTile> Path)
{
    local int Index;
    local Intervention Candidate;
    local XComGameState_Ability Move;

    if (Gate != "priority" && Current(Soldier) && Driver.CanUseMove(Soldier, Path))
        Value = WithCredit(Value, ApproachCredit(Before, After, bRing));
    Index = Risks.Find('CivilianID', Civilian.ObjectID);
    if (Index == INDEX_NONE || Value <= 0.0 || Before <= After || After < 0.0
        || !Current(Soldier) || !Driver.CanUseMove(Soldier, Path))
        return Value;
    Candidate.CivilianID = Civilian.ObjectID;
    Candidate.SourceID = Risks[Index].Sources[0];
    Candidate.Count = Risks[Index].Sources.Length;
    Candidate.ActorID = Soldier.ObjectID;
    Candidate.AP = -1;
    Index = Delays.Find('Soldier', Soldier);
    if (Index != INDEX_NONE)
    {
        Move = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('StandardMove').ObjectID));
        Candidate.AP = AfterWait(Delays[Index], Move, true);
        Candidate.WaitID = Delays[Index].Ability.ObjectID;
    }
    Candidate.Kind = "progress";
    if (bRing)
    {
        Candidate.Kind = "ring";
        Candidate.Credit = 30.0;
    }
    else if (Candidate.AP == 0)
        Candidate.Credit = 30.0 * (Before - After) / Before;
    Candidate.Value = WithCredit(Value, Candidate.Credit);
    Candidate.Credit = Candidate.Value - Value;
    if (Candidate.Value > BestRoute.Value)
        BestRoute = Candidate;
    return Candidate.Value;
}

/** Name the choice before dispatch. Actual submission and response use
 * their own records. A failed search is not proof of impossibility.
 */
private function string Plan(bool bHavePlan, bool bArea, bool bMove, string Planner,
    AvailableAction Action, int Slot, bool bPriority)
{
    local DelayOffer Row;

    if (!bHavePlan)
        return "no_order";
    if (bPriority)
        return "priority";
    if (bArea)
        return "other";
    if (bMove)
    {
        if (Planner == "civilian_rescue" || Planner == "civilian_progress")
            return Planner;
        return "other";
    }
    if (FinalID > 0 && Slot >= 0 && Slot < Action.AvailableTargets.Length
        && Action.AvailableTargets[Slot].PrimaryTarget.ObjectID == FinalID)
        return "last_hostile";
    foreach Delays(Row)
    {
        if (Row.Ability.ObjectID == Action.AbilityObjectRef.ObjectID)
            return Row.Kind;
    }
    if (Slot >= 0 && Slot < Action.AvailableTargets.Length
        && Risks.Length > 0 && Action.AbilityObjectRef.ObjectID == BestShot.AbilityID
        && Action.AvailableTargets[Slot].PrimaryTarget.ObjectID == BestShot.SourceID)
        return "counter";
    return "other";
}

/** Compact comparison attached to the existing deferred marker only. */
function string Describe(bool bHavePlan, bool bArea, bool bMove, string Planner, AvailableAction Action,
    int Slot, bool bPriority)
{
    local int CivilianID, SourceID, Count;
    local string Choice, Reason;

    Choice = Plan(bHavePlan, bArea, bMove, Planner, Action, Slot, bPriority);
    Reason = Gate;
    if (Risks.Length > 0)
    {
        CivilianID = Risks[0].CivilianID;
        SourceID = Risks[0].Sources[0];
        Count = Risks[0].Sources.Length;
        if (Choice == "last_hostile")
            Reason = "final_target";
        else if (BestShot.ActorID == 0 && BestRoute.ActorID == 0)
            Reason = "no_intervention";
        else
            Reason = "compared";
    }
    return "delay_gate=" $ Reason @ "delay_plan=" $ Choice @ "at_risk=" $ CivilianID
        @ "risk_source=" $ SourceID @ "risk_count=" $ Count @ "wait_kind=" $ WaitKind
        @ "wait_actor=" $ WaitActor @ "wait_ability=" $ BestWait @ "wait_value=" $ WaitValue
        @ "counter_actor=" $ BestShot.ActorID @ "counter_ability=" $ BestShot.AbilityID
        @ "counter_civ=" $ BestShot.CivilianID @ "counter_source=" $ BestShot.SourceID
        @ "counter_count=" $ BestShot.Count @ "counter_kill=" $ BestShot.Chance
        @ "counter_credit=" $ BestShot.Credit @ "counter_value=" $ BestShot.Value
        @ "counter_wait=" $ BestShot.WaitID @ "counter_ap=" $ BestShot.AP
        @ "route_actor=" $ BestRoute.ActorID @ "route_civ=" $ BestRoute.CivilianID
        @ "route_source=" $ BestRoute.SourceID @ "route_count=" $ BestRoute.Count
        @ "route_credit=" $ BestRoute.Credit @ "route_value=" $ BestRoute.Value
        @ "route_wait=" $ BestRoute.WaitID @ "route_ap=" $ BestRoute.AP
        @ "route_kind=" $ BestRoute.Kind @ "pace=" $ LossRate
        @ "unknown_sources=" $ UnknownSources @ "unknown_markers=" $ UnknownMarkers
        @ "unknown_pairs=" $ UnknownPairs @ "counter_unknown=" $ BestShot.Missing;
}

/** Preserve ordering among expensive routes instead of tying every ring
 * at a flat cap. Use at most half the gap to the existing priority gate.
 */
private static function float WithCredit(float Base, float Credit)
{
    return Base + FMin(Credit, FMax(0.0, 0.5 * (107.0 - Base)));
}
