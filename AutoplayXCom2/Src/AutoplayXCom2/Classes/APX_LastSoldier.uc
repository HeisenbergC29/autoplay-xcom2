/** Compare the last combatant's leading attack with a qualified route
 * or a same-target shot. The controller owns this for one decision only.
 * No orders, point expenditure or inferred enemy readiness are stored here.
 */
class APX_LastSoldier extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures);

var int UnitID, TargetID, HitChance, FullHit, CritChance, FreeKill, FreeFire, Escaped;
var float MoveScore, Health, TargetHealth, Low, High, CritBonus, MissFloor;
// Unfloored endpoints for the two attacks in a moving melee comparison.
var float RollMin, RollMax, ReductionAtMin, ReductionAtMax;
var float OriginRisk, EndRisk, PeakRisk, RequiredReduction;
var array<TTile> Path;
var string RouteEvidence, Reason, RouteStatus, ScanEvidence, Priority;
var int StartingAP, StandardAP, RemainingAP, Lane, FocusID, KnownCount, ShotID, ShotIndex;
var float ShotScoreBefore, FinishChance;
var bool bAffordable, bMoveWon, bRestoreShot;
var float AddedExposure;
var array<float> InitialExposure;

// Decision-local geometry for the ranged comparison. A negative step means
// no ordinary path tile stopped the check. Source zero means unavailable.
var APX_AidExposure ExposureView;
var int StopStep, StopSource, RouteHistory, BindReply;
var string PullGate, PullDetail;

// Per-decision evidence for moving melee. Never retain a follow-up order.
var APX_ExplosiveCoverKnowledge ExplosionSnapshot;
var APX_MeleeReplies ReplyForecast;
var array<TTile> StrikePath;
var TTile StrikeTile;
var AvailableAction ReloadAction;
var int ReloadIndex, ReloadAP, RawAim, ReleasedAllies, LinkedEnemies, MoveReplies;
var float StrikeReplies, StrikePeak, StrikeRisk, ExpectedRisk;
var string RefillReason;
var bool bMelee, bMoveThenReload, bReloadThenMove, bReloadFirst, bStaleMelee;

// Optional shot on UnitID's same TargetID. Zero ability ID means absent.
// The planner score precedes the controller's opening penalty.
var int StandingShotID, StandingShotIndex, StandingHistory, StandingRawAim;
var float StandingPlannerScore, StandingKillChance;
var AvailableAction StandingAction;
var float StandingScore, StandingFinish;
var bool bStandingOffer, bCompareStanding, bStandingChosen, bNoRetreat;
// Set only on the separate preview created for a shot competing with a strike.
var bool bStandingPreview;

/** A teammate who has spent all AP is still a combatant. Never infer the
 * roster from the available-action list or count an incapacitated observer.
 */
static function bool IsAlone(XComGameState_Unit Soldier)
{
    local XComGameState_Unit Member;
    local int PlayerID;
    local bool bFound;

    if (Soldier == none || `XCOMHISTORY == none || !Soldier.IsAbleToAct() || Soldier.IsConcealed())
        return false;
    PlayerID = Soldier.GetAssociatedPlayerID();
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)
    {
        if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Member, PlayerID))
            continue;
        if (Member != Soldier)
            return false;
        bFound = true;
    }
    return bFound;
}

/** Capture a roster decision only for a native visible single target.
 * Budget and route rejection are reported later, including a missing path.
 */
static function bool IsShotCandidate(XComGameState_Unit Soldier, AvailableAction Action,
    int TargetIndex, const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Ability Ability;

    if (Soldier == none || `XCOMHISTORY == none || Action.AvailableCode != 'AA_Success'
        || !Action.bInputTriggered || Action.bFreeAim || TargetIndex < 0
        || TargetIndex >= Action.AvailableTargets.Length || Action.AvailableTargets[TargetIndex].AdditionalTargets.Length != 0
        || VisibleEnemies.Find('ObjectID', Action.AvailableTargets[TargetIndex].PrimaryTarget.ObjectID) == INDEX_NONE)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    return Ability != none && !Ability.bRemoved && Ability.OwnerStateObject.ObjectID == Soldier.ObjectID
        && Ability.GetMyTemplate() != none && Ability.GetMyTemplate().Hostility == eHostility_Offensive;
}

/** Separate a failed mission scan from an ineligible or rejected proposal.
 * Preserve the bounded native route counters without a second path query.
 */
function string ClassifyRoute(bool bProposed, bool bOrdinary, string Diagnostic)
{
    local int Rejection;

    if (!bProposed)
    {
        Rejection = InStr(Diagnostic, "reason=no_qualified_route");
        if (Rejection != INDEX_NONE)
        {
            // The rejection counters follow the reason, after optional planner evidence.
            ScanEvidence = Repl(Mid(Diagnostic, Rejection, 507), "reason=", "scan_reason=");
            return "planner_rejected";
        }
        ScanEvidence = Left(Repl(Diagnostic, "reason=", "scan_reason="), 512);
        return "no_candidate";
    }
    if (!bOrdinary)
        return "ineligible_route";
    return "proposed";
}

/** One or two points, at least one standard. Native typed costs determine
 * whether a special second point is useful for the move or the same shot.
 */
function bool SupportedBudget(XComGameState_Unit Soldier)
{
    StartingAP = Soldier.ActionPoints.Length;
    StandardAP = Soldier.NumActionPoints('standard');
    return StartingAP >= 1 && StartingAP <= 2 && StandardAP > 0 && StandardAP <= StartingAP;
}

/** Read equipped template percentages without running upgrade callbacks.
 * The declared value is conditional, before campaign bonuses and immunity.
 * A custom secondary effect or unresolved upgrade keeps the original shot.
 */
function bool ReadBonuses(XComGameState_Item Item, XComGameState_Ability Ability, X2Effect_ApplyWeaponDamage Hit)
{
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;
    local X2ItemTemplateManager Manager;
    local X2WeaponUpgradeTemplate Upgrade;
    local X2AmmoTemplate Ammo;
    local array<name> Names;
    local name UpgradeName;

    Template = Ability.GetMyTemplate();
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || (Template.bAllowBonusWeaponEffects && Weapon.BonusWeaponEffects.Length > 0))
        return false;
    if (Item.HasLoadedAmmo() && !Hit.bIgnoreBaseDamage)
    {
        Ammo = X2AmmoTemplate(Item.GetLoadedAmmoTemplate(Ability));
        if (Ammo == none || Ammo.DamageModifiers.Length > 0
            || (Template.bAllowAmmoEffects && Ammo.TargetEffects.Length > 0))
            return false;
    }
    CritBonus = float(Max(0, Weapon.BaseDamage.Crit + Hit.EffectDamageValue.Crit));
    Names = Item.GetMyWeaponUpgradeTemplateNames();
    Manager = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
    if (Names.Length > 32 || (Names.Length > 0 && Manager == none))
        return false;
    foreach Names(UpgradeName)
    {
        if (UpgradeName == '')
            continue;
        Upgrade = X2WeaponUpgradeTemplate(Manager.FindItemTemplate(UpgradeName));
        if (Upgrade == none)
            return false;
        if (Hit.bAllowFreeKill && Upgrade.FreeKillFn != none)
        {
            if (Upgrade.FreeKillChance <= 0 || FreeKill > 0)
                return false;
            FreeKill = Clamp(Upgrade.FreeKillChance, 0, 100);
        }
        if (Template.bAllowFreeFireWeaponUpgrade && Upgrade.FreeFireCostFn != none)
        {
            if (Upgrade.FreeFireChance <= 0 || FreeFire > 0)
                return false;
            FreeFire = Clamp(Upgrade.FreeFireChance, 0, 100);
        }
        if (Hit.bAllowWeaponUpgrade && Upgrade.BonusDamage.Tag == Hit.DamageTag)
            CritBonus += float(Max(0, Upgrade.BonusDamage.Crit));
    }
    return true;
}

/** Read a single native target preview. Exclude custom rolls, extra targets,
 * free actions and unsupported effects before comparing against lost AP.
 */
function bool ReadShot(XComGameState_Unit Soldier, AvailableAction Action, int TargetIndex,
    const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;
    local XComGameState_Item Item;
    local X2Effect_ApplyWeaponDamage Hit;
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StandardAim Aim;
    local array<name> Points;
    local AvailableTarget Target;

    if (Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered || Action.bFreeAim
        || TargetIndex < 0 || TargetIndex >= Action.AvailableTargets.Length)
        return false;
    Target = Action.AvailableTargets[TargetIndex];
    TargetID = Target.PrimaryTarget.ObjectID;
    if (Target.AdditionalTargets.Length != 0 || TargetID <= 0
        || VisibleEnemies.Find('ObjectID', TargetID) == INDEX_NONE)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Enemy == none || Enemy.GetMyTemplate() == none || Enemy.bRemovedFromPlay
        || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies))
        return false;
    Reason = "unknown_cost";
    if (!SupportedCosts(Soldier, Ability))
        return false;
    Reason = "unsupported";
    if (!class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, Soldier, Points))
        return false;
    if (Points.Length != 0)
    {
        Reason = "shot_keeps_ap";
        return false;
    }
    Template = Ability.GetMyTemplate();
    Hit = class'APX_CombatPlanner'.static.BindSingleHitEffect(Template);
    if (Hit == none || Hit.bIgnoreBaseDamage || Hit.DamageTag != '' || Template.Hostility != eHostility_Offensive
        || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath))
        return false;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    Item = Ability.GetSourceWeapon();
    if (Aim == none || Aim.bMeleeAttack || Aim.bReactionFire || Aim.bIndirectFire || Aim.bMultiTargetOnly
        || Item == none || Item.OwnerStateObject.ObjectID != Soldier.ObjectID || !ReadBonuses(Item, Ability, Hit))
        return false;
    return ReadImpact(Ability, Target, Enemy, Hit, false);
}

/** WOTC returns raw aim before capping the result table. Both attacks in
 * the melee comparison use the disjoint success and crit entries without
 * grazes. Preserve the existing cutoff for an ordinary shot versus a move.
 */
function bool ReadImpact(XComGameState_Ability Ability, AvailableTarget Target,
    XComGameState_Unit Enemy, X2Effect_ApplyWeaponDamage Hit, bool bMovingAttack)
{
    local ShotBreakdown Breakdown;
    local WeaponDamageValue Minimum, Maximum;
    local int AllowsShield;
    local float Armor;

    RawAim = Ability.GetShotBreakdown(Target, Breakdown);
    if (RawAim <= 0 || (RawAim > 100 && !bMovingAttack && !bStandingPreview))
        return false;
    HitChance = Min(100, RawAim);
    CritChance = Clamp(Breakdown.ResultTable[eHit_Crit], 0, HitChance);
    FullHit = Clamp(Breakdown.ResultTable[eHit_Success] + CritChance, 0, HitChance);
    Ability.GetDamagePreview(Target.PrimaryTarget, Minimum, Maximum, AllowsShield);
    Armor = Enemy.GetArmorMitigationForUnitFlag();
    if (Hit.bIgnoreArmor)
        Armor = 0.0;
    TargetHealth = Enemy.GetCurrentStat(eStat_HP);
    if (AllowsShield > 0)
        TargetHealth += Enemy.GetCurrentStat(eStat_ShieldHP);
    Low = class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(Minimum.Damage, Armor, Minimum.Pierce, 1);
    High = class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(Maximum.Damage, Armor, Maximum.Pierce, 1);
    if (bMovingAttack || bStandingPreview)
    {
        RollMin = Minimum.Damage;
        RollMax = Maximum.Damage;
        ReductionAtMin = FMax(0.0, Armor - Minimum.Pierce);
        ReductionAtMax = FMax(0.0, Armor - Maximum.Pierce);
    }
    if (!bMovingAttack)
        MissFloor = class'APX_RepositionPlanner'.static.ReadNominalMissDamage(
            Ability.GetMyTemplate(), Ability.GetSourceWeapon(), Enemy);
    return Low > 0.0 && High >= Low && TargetHealth > 0.0;
}

/** Estimate nominal elimination with disjoint ordinary and critical shares.
 * WOTC adds the critical bonus before armor caps mitigation at damage minus
 * one. Above 1 HP the floor cannot kill, so keep low rolls distinct even
 * when several would deal one damage. At 1 HP any supported full hit kills.
 * Ordinary shot versus movement retains its existing preview.
 */
function float EstimateFinish()
{
    local int Critical;

    Critical = Min(CritChance, FullHit);
    if (bMelee || bStandingPreview)
    {
        if (TargetHealth <= 1.0)
            return float(FullHit) / 100.0;
        return FClamp(class'APX_CombatPlanner'.static.EstimatedKillChance(
            RollMin - ReductionAtMin, RollMax - ReductionAtMax, TargetHealth, float(FullHit - Critical))
            + class'APX_CombatPlanner'.static.EstimatedKillChance(
                RollMin + CritBonus - ReductionAtMin, RollMax + CritBonus - ReductionAtMax,
                TargetHealth, float(Critical)), 0.0, 1.0);
    }
    return class'APX_CombatPlanner'.static.EstimatedKillChance(Low, High, TargetHealth, float(FullHit - Critical))
        + class'APX_CombatPlanner'.static.EstimatedKillChance(
            Low + CritBonus, High + CritBonus, TargetHealth, float(Critical));
}

/** Validate the installed movement and shot point rules before projecting.
 * Extra resources already passed native legality at the origin. Do not
 * assume a custom movement or nonstandard AP cost survives the step.
 * Free costs must still pass affordability. ReadShot rejects retained AP.
 */
static function bool SupportedCosts(XComGameState_Unit Soldier, XComGameState_Ability Shot)
{
    local XComGameState_Ability Movement;
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints PointCost;
    local int Count;

    Movement = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Soldier.FindAbility('StandardMove').ObjectID));
    if (Movement == none || Movement.bRemoved || Movement.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Movement.GetMyTemplate() == none || Movement.GetMyTemplate().AbilityCosts.Length != 1
        || !class'APX_BindReload'.static.ValidCost(
            X2AbilityCost_ActionPoints(Movement.GetMyTemplate().AbilityCosts[0]), true)
        || Shot == none || Shot.GetMyTemplate() == none || Shot.GetMyTemplate().AbilityCosts.Length > 8)
        return false;
    foreach Shot.GetMyTemplate().AbilityCosts(Cost)
    {
        if (Cost == none)
            return false;
        PointCost = X2AbilityCost_ActionPoints(Cost);
        if (PointCost == none)
        {
            if (Cost.Class != class'X2AbilityCost_Ammo')
                return false;
            continue;
        }
        if (!class'APX_BindReload'.static.ValidCost(PointCost, false))
            return false;
        ++Count;
    }
    return Count == 1;
}

/** After establishing a blue path, check its typed remainder and the same
 * actor/target geometry. Only a fresh native scan may authorize a later shot.
 */
function bool ProjectFollowUp(XComGameState_Unit Soldier, AvailableAction Action)
{
    local XComGameState_Ability Shot;
    local XComGameState_Unit Enemy;
    local array<name> Points;

    if (StartingAP == 1)
    {
        RemainingAP = 0;
        return true;
    }
    Reason = "unknown_cost";
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (Enemy == none || Shot == none
        || !class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, Points)
        || Points.Length != StartingAP - 1)
        return false;
    RemainingAP = Points.Length;
    bAffordable = class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Shot, Soldier, Points);
    if (!bAffordable)
        return true;
    Reason = "unknown_lane";
    Lane = class'APX_RepositionPlanner'.static.PoisonExitShotLane(Soldier, Path[Path.Length - 1], Shot, Enemy);
    return Lane >= 0;
}

/** Charge more for giving up a conditional kill or a potential refunded
 * action. The capped sum is a preference weight, not a combined probability.
 */
function float ReliefThreshold()
{
    local float BonusWeight;

    BonusWeight = float(FullHit * FreeKill) / 10000.0 + float(FreeFire) / 100.0;
    if (High + CritBonus >= TargetHealth)
        BonusWeight += float(CritChance) / 100.0;
    if (StartingAP == 2)
    {
        // A projected opportunity still has uncertain accuracy. Give up
        // less safety for it than for a shot known to be lost after moving.
        if (bAffordable && Lane == 1)
            return 0.35 + 0.40 * FClamp(BonusWeight + FinishChance, 0.0, 1.0);
        BonusWeight += FinishChance;
    }
    return 0.50 + 0.40 * FClamp(BonusWeight, 0.0, 1.0);
}

/** Test the sampled adjacent firing position with the ordinary flank rules.
 * Count a follow-up only with a path, line and sufficient nominal AP. An
 * inconclusive probe cannot establish that the new position avoids a reply.
 */
static function int AdjacentReply(XComGameState_Unit Soldier, XComGameState_Unit Enemy, TTile Destination,
    int HistoryIndex, const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Ability Move, Shot;
    local TTile FiringTile;
    local array<TTile> Approach;
    local float Cost;
    local int Geometry, Route, Flags, CoverLevel;

    if (!class'APX_MissionRecorder'.static.NominateFlankProbeTile(Enemy.TileLocation, Destination, FiringTile)
        || !class'APX_FlankForecast'.static.FindProbeActions(
            Soldier, Enemy, HistoryIndex, VisibleEnemies, Move, Shot))
        return -1;
    Geometry = class'APX_FlankForecast'.static.ReadDirectShot(
        Soldier, Enemy, Shot, HistoryIndex, FiringTile, Destination, VisibleEnemies);
    if (Geometry != 1)
        return Geometry;
    Route = class'APX_FlankRoute'.static.Read(Soldier, Enemy, HistoryIndex, Enemy.TileLocation,
        FiringTile, Approach, Cost, VisibleEnemies);
    return class'APX_FlankForecast'.static.Assess(Soldier, Enemy, Move, Shot, HistoryIndex,
        FiringTile, Destination, Approach, Cost, Route, Geometry, Flags, CoverLevel, VisibleEnemies);
}

/** Return 1 when leaving an observed lethal envelope, 0 when neutral,
 * -1 for missing evidence and -2 for a remaining or new lethal response.
 * Movement plus melee uses the same nominal action budget as combat movement.
 */
function int ReplyChange(XComGameState_Unit Soldier, XComGameState_Unit Enemy, TTile Destination,
    int HistoryIndex, const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Ability Strike;
    local float Before, After, Reach, Power;
    local int Reply;

    if (Enemy.IsMeleeOnly())
    {
        Reach = class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy, Strike);
        if (Reach < 0.0)
            return -1;
        Before = class'APX_MissionPlanner'.static.TileDistance(Soldier.TileLocation, Enemy.TileLocation);
        After = class'APX_MissionPlanner'.static.TileDistance(Destination, Enemy.TileLocation);
        if (Before > Reach && After > Reach)
            return 0;
        Power = class'APX_MissionPlanner'.static.PoisonMeleeHit(Strike, Soldier.GetArmorMitigationForUnitFlag());
        if (Power < 0.0)
            return -1;
        if (Power < Health)
            return 0;
        if (After <= Reach)
            return -2;
        return 1;
    }
    Before = class'APX_FlankForecast'.static.EstimateStandingShotDamage(
        Soldier, Enemy, Soldier.TileLocation, HistoryIndex, VisibleEnemies);
    After = class'APX_FlankForecast'.static.EstimateStandingShotDamage(
        Soldier, Enemy, Destination, HistoryIndex, VisibleEnemies);
    if (Before < 0.0 || After < 0.0)
        return -1;
    if (After >= Health)
        return -2;
    if (Before < Health)
        return 0;
    Reply = AdjacentReply(Soldier, Enemy, Destination, HistoryIndex, VisibleEnemies);
    if (Reply < 0)
        return -1;
    if (Reply > 0)
        return -2;
    return 1;
}

/** Require a concrete improvement against at least one visible opponent.
 * Keep teammates' previous observations of reaction fire distinct from
 * a claim about a hostile unit's current resources.
 */
function bool CheckReplies(XComGameState_Unit Soldier, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local array<int> Ranged;
    local int Change;

    Reason = "unknown_reply";
    foreach VisibleEnemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.GetMyTemplate() == none)
            return false;
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies)
            || Enemy.bRemovedFromPlay)
            continue;
        if (!Enemy.IsMeleeOnly())
            Ranged.AddItem(Ref.ObjectID);
        Change = ReplyChange(Soldier, Enemy, Path[Path.Length - 1], HistoryIndex, VisibleEnemies);
        if (Change < 0)
        {
            if (Change == -2)
                Reason = "reply_remains";
            return false;
        }
        Escaped += Change;
    }
    if (Escaped == 0)
    {
        Reason = "no_lethal_reply_removed";
        return false;
    }
    if (Ranged.Length > 0 && class'APX_AidTiming'.static.SawArm(Soldier.GetAssociatedPlayerID(), HistoryIndex, Ranged))
    {
        Reason = "observed_reaction";
        return false;
    }
    if (BindReply > 0)
    {
        Reason = "bind_remains";
        return false;
    }
    return true;
}

/** Sample each source once per path tile. Preserve the mission risk scale
 * and reject a new exposed direction even on an intermediate step. Negative
 * indicates incomplete evidence or a veto, never an especially safe tile.
 */
function float StepExposure(XComGameState_Unit Soldier, int Step,
    const out array<StateObjectReference> Known, const out array<float> Reaches, const out array<float> Weights)
{
    local XComGameState_Unit Enemy;
    local int Index;
    local float Risk, Total, Worst;

    if (Known.Length != Reaches.Length || Known.Length != Weights.Length
        || (Step > 0 && InitialExposure.Length != Known.Length))
        return -1.0;
    for (Index = 0; Index < Known.Length; ++Index)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Known[Index].ObjectID));
        if (Enemy == none)
            return -1.0;
        Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(
            Soldier, Enemy, Path[Step], Reaches[Index], Weights[Index]);
        if (Step == 0)
            InitialExposure.AddItem(Risk);
        else if (Risk >= 8.0 && Risk > InitialExposure[Index])
        {
            Reason = "new_exposure";
            AddedExposure = Risk - InitialExposure[Index];
            StopSource = Enemy.ObjectID;
            return -1.0;
        }
        Total += Risk;
        Worst = FMax(Worst, Risk);
    }
    return class'APX_MissionPlanner'.static.CombinedExposure(
        Total, Worst, Soldier.GetCurrentStat(eStat_HP) / FMax(1.0, Soldier.GetMaxStat(eStat_HP)));
}

/** Recheck every tile on the retained path, using the same current set of
 * known threats as ordinary movement. No hidden unit can earn escape credit.
 */
function bool CheckRoute(XComGameState_Unit Soldier, AvailableAction Action)
{
    local array<StateObjectReference> Known;
    local array<float> Reaches, Weights;
    local int Step;
    local float Risk, Highest;

    Reason = "unverified_route";
    StopStep = INDEX_NONE;
    StopSource = 0;
    OriginRisk = -1.0;
    PeakRisk = -1.0;
    EndRisk = -1.0;
    if (Path.Length < 2 || Path.Length > 32 || Path[0] != Soldier.TileLocation
        || Path[Path.Length - 1] == Path[0] || !class'APX_AidTiming'.static.IsBlue(Soldier, Path))
        return false;
    if (!ProjectFollowUp(Soldier, Action))
        return false;
    Reason = "unverified_route";
    class'APX_MissionPlanner'.static.GetVisibleThreats(Soldier, Known);
    KnownCount = Known.Length;
    if (Known.Length == 0 || Known.Length > 24 || Known.Find('ObjectID', TargetID) == INDEX_NONE)
        return false;
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, Known, Reaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, Known, Weights);
    InitialExposure.Length = 0;
    StopStep = 0;
    OriginRisk = StepExposure(Soldier, 0, Known, Reaches, Weights);
    if (OriginRisk < 0.0)
        return false;
    Highest = 0.0;
    for (Step = 1; Step < Path.Length; ++Step)
    {
        StopStep = Step;
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Path[Step]))
        {
            Reason = "route_hazard";
            return false;
        }
        Risk = StepExposure(Soldier, Step, Known, Reaches, Weights);
        if (Risk < 0.0)
            return false;
        Highest = FMax(Highest, Risk);
    }
    StopStep = INDEX_NONE;
    PeakRisk = Highest;
    EndRisk = Risk;
    Reason = "unsafe_transit";
    return PeakRisk <= OriginRisk;
}

/** Apply conditional control only after every ordinary transit veto passes.
 * Keep the original reply test mandatory even if no sampled Bind was found.
 */
function bool PriceRoute(XComGameState_Unit Soldier, AvailableAction Action, int HistoryIndex)
{
    RouteHistory = HistoryIndex;
    PullGate = "route";
    BindReply = 0;
    PullDetail = "";
    if (!CheckRoute(Soldier, Action))
        return false;
    PullGate = "unavailable";
    if (ExposureView == none)
        return true;
    if (!ExposureView.PriceRetreat(Soldier, HistoryIndex, Path[Path.Length - 1], OriginRisk, EndRisk))
    {
        PullGate = "incomplete";
        Reason = "unverified_pull";
        return false;
    }
    PullGate = "priced";
    OriginRisk = ExposureView.RetreatBefore;
    EndRisk = ExposureView.RetreatAfter;
    BindReply = ExposureView.RetreatBindSource;
    PullDetail = ExposureView.RetreatDetail;
    return true;
}

/** Separate an unfinished route from an actual zero. Only the ranged
 * comparison that reached route verification can produce these fields.
 */
function string DescribeRetreat()
{
    if (PullGate == "" || bMelee)
        return "";
    return "route_history=" $ RouteHistory @ "pull_gate=" $ PullGate
        @ "stop_step=" $ StopStep @ "stop_source=" $ StopSource @ PullDetail;
}

/** Apply the relative benefit only when promoting a move. A smaller
 * improvement cannot prevent evaluation of a shot lost by an earlier move.
 */
function bool HasRelief()
{
    Reason = "insufficient_relief";
    RequiredReduction = ReliefThreshold();
    return OriginRisk - EndRisk >= 8.0 && EndRisk <= OriginRisk * (1.0 - RequiredReduction);
}

/** Identify the priority separately from route evidence so a rescue can
 * coincide with a missing candidate without losing either explanation.
 */
static function string PriorityReason(XComGameState_Unit Soldier, bool bUrgent)
{
    if (bUrgent)
        return "controller";
    if (class'APX_MissionPlanner'.static.HasActiveMissionDeadline())
        return "deadline";
    if (class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier))
        return "evacuation";
    if (class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier))
        return "bleeding";
    return "clear";
}

/** Compare the current shot's value with the verified relief. With two
 * AP a low-probability maximum roll is not an automatic veto. Restore a
 * displaced shot only for a nominally certain finish against the sole known
 * enemy when the move loses that shot. Uncertain evidence keeps the winner.
 */
function bool PreserveShot()
{
    if (FreeFire == 100 || (FullHit == 100 && FreeKill == 100)
        || (CritChance == 100 && Low + CritBonus >= TargetHealth))
    {
        Reason = "preserve_bonus";
        return true;
    }
    if (Low >= TargetHealth && FullHit == 100)
    {
        Reason = "nominal_finish";
        bRestoreShot = bMoveWon && StartingAP == 2 && KnownCount == 1 && (!bAffordable || Lane == 0);
        return true;
    }
    if (MissFloor >= TargetHealth || (StartingAP == 1 && High >= TargetHealth)
        || (StartingAP == 2 && FinishChance >= 0.50))
    {
        Reason = "possible_finish";
        return true;
    }
    return false;
}

/** Identify the installed movement-targeting family before the ranged-only
 * reader. A neighboring target can use this family with a zero-step path.
 */
static function bool IsMovingMeleeAction(AvailableAction Action)
{
    local XComGameState_Ability Ability;

    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    return Ability != none && Ability.GetMyTemplate() != none && Ability.GetMyTemplate().AbilityTargetStyle != none
        && Ability.GetMyTemplate().AbilityTargetStyle.Class == class'X2AbilityTarget_MovingMelee';
}

/** Recheck the exact attack slot. Use the same cache for a unique standing
 * shot and at most one successful self reload of the empty primary.
 */
function bool ReadMeleeOffers(XComGameState_Unit Soldier, int HistoryIndex)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local XComGameState_Ability Ability;
    local XComGameState_Item Primary;
    local int Found, Refills;
    local int ShotOffers;

    ShotOffers = 0;
    bStandingOffer = false;
    ReloadIndex = INDEX_NONE;
    ReloadAP = -1;
    RefillReason = "no_offer";
    if (`TACTICALRULES == none || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != UnitID || Cache.LastUpdateHistoryIndex != HistoryIndex
        || Cache.AvailableActions.Length > 128 || ShotIndex < 0)
        return false;
    Primary = Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon);
    foreach Cache.AvailableActions(Candidate)
    {
        // A duplicated ability is ambiguous even if one row is disabled.
        if (StandingShotID > 0 && Candidate.AbilityObjectRef.ObjectID == StandingShotID)
        {
            ++ShotOffers;
            StandingAction = Candidate;
        }
        if (!Candidate.bInputTriggered || Candidate.bFreeAim || Candidate.AvailableCode != 'AA_Success')
            continue;
        if (Candidate.AbilityObjectRef.ObjectID == ShotID)
        {
            if (ShotIndex >= Candidate.AvailableTargets.Length
                || Candidate.AvailableTargets[ShotIndex].PrimaryTarget.ObjectID != TargetID
                || Candidate.AvailableTargets[ShotIndex].AdditionalTargets.Length != 0)
                return false;
            ++Found;
            continue;
        }
        if (Primary == none || Primary.bRemoved || Primary.Ammo != 0 || Primary.GetClipSize() <= 0
            || Primary.OwnerStateObject.ObjectID != UnitID || Candidate.AvailableTargets.Length > 1)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.GetMyTemplate() == none
            || Ability.OwnerStateObject.ObjectID != UnitID || Ability.GetMyTemplateName() != 'Reload'
            || class'APX_CombatPlanner'.default.ReloadAbilities.Find(Ability.GetMyTemplateName()) == INDEX_NONE
            || Ability.GetSourceWeapon() != Primary || Ability.GetMyTemplate().AbilityMultiTargetStyle != none)
            continue;
        if (Candidate.AvailableTargets.Length == 1
            && (Candidate.AvailableTargets[0].PrimaryTarget.ObjectID != UnitID
                || Candidate.AvailableTargets[0].AdditionalTargets.Length != 0))
            continue;
        ++Refills;
        ReloadAction = Candidate;
        ReloadIndex = class'APX_CombatPlanner'.static.FindSelfTarget(Candidate, UnitID);
    }
    if (Refills == 1)
        RefillReason = "available";
    else if (Refills > 1)
        RefillReason = "ambiguous";
    bStandingOffer = ShotOffers == 1 && StandingShotID != ShotID && StandingHistory == HistoryIndex
        && StandingShotIndex >= 0 && StandingShotIndex < StandingAction.AvailableTargets.Length
        && StandingAction.AvailableTargets[StandingShotIndex].PrimaryTarget.ObjectID == TargetID;
    return Found == 1;
}

/** Reuse the terminal AP projection and ordinary damage preview on a
 * separate object. Only the exact stock ammo cost may check affordability.
 * The scan's planner score already includes all pre-controller adjustments.
 */
function bool ReadStandingShot(XComGameState_Unit Soldier, const out array<StateObjectReference> VisibleEnemies)
{
    local APX_LastSoldier Preview;
    local XComGameState_Ability Shot;
    local XComGameState_Item Item;
    local X2AbilityCost Cost;

    if (!bStandingOffer || bMoveWon || StrikePath.Length < 2 || StrikeTile == Soldier.TileLocation
        || VisibleEnemies.Length < 3 || ReleasedAllies > 0 || LinkedEnemies > 0)
        return false;
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(StandingShotID));
    if (Shot == none || Shot.ObjectID != StandingShotID || Shot.bRemoved || Shot.OwnerStateObject.ObjectID != UnitID
        || Shot.GetMyTemplate() == none || Shot.SourceWeapon.ObjectID <= 0)
        return false;
    Item = Shot.GetSourceWeapon();
    if (Item == none || Item.bRemoved || Item.ObjectID != Shot.SourceWeapon.ObjectID)
        return false;
    Preview = new(self) class'APX_LastSoldier';
    Preview.bStandingPreview = true;
    if (!Preview.ReadShot(Soldier, StandingAction, StandingShotIndex, VisibleEnemies) || Preview.TargetID != TargetID)
        return false;
    foreach Shot.GetMyTemplate().AbilityCosts(Cost)
    {
        if (X2AbilityCost_Ammo(Cost) != none && Cost.CanAfford(Shot, Soldier) != 'AA_Success')
            return false;
    }
    StandingRawAim = Preview.RawAim;
    StandingFinish = FClamp(Preview.EstimateFinish(), 0.0, 1.0);
    if (StandingFinish < 0.5 || StandingFinish < FinishChance)
        return false;
    StandingScore = class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(StandingPlannerScore,
        class'APX_SquadPlanner'.static.UnsupportedOpeningPenaltyForAction(Soldier, StandingAction, StandingShotIndex));
    return StandingScore > 2.0 && Abs(ShotScoreBefore - StandingScore) <= 12.0;
}

/** Project both orders on separate copies. The route has already passed
 * IsBlue and SupportedCosts checked its single, typed movement cost.
 * Unknown reload overrides must not be queried for a free-action roll.
 */
function bool ReadMeleeOrders(XComGameState_Unit Soldier)
{
    local XComGameState_Ability Refill, Movement;
    local array<name> AfterBlue, AfterRefill;
    local int Retained, Standard;

    if (!class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, AfterBlue)
        || AfterBlue.Length != StartingAP - 1)
        return false;
    RemainingAP = AfterBlue.Length;
    if (RefillReason != "available")
        return true;
    RefillReason = "unverified_cost";
    Refill = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ReloadAction.AbilityObjectRef.ObjectID));
    Movement = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('StandardMove').ObjectID));
    if (Refill == none || Movement == none)
        return true;
    ReloadAP = class'APX_CombatPlanner'.static.ReadReloadPointCost(Soldier, Refill,
        Soldier.GetItemInSlot(eInvSlot_PrimaryWeapon), Retained, Standard);
    if (ReloadAP < 0 || !class'APX_ActionEconomy'.static.ProjectAfterAction(Refill, Soldier, AfterRefill)
        || AfterRefill.Length != Retained || Retained != StartingAP - ReloadAP)
        return true;
    bReloadThenMove = class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Movement, Soldier, AfterRefill);
    bMoveThenReload = RemainingAP > 0
        && class'APX_ActionEconomy'.static.ProjectAfterAction(Refill, Soldier, AfterBlue, true);
    RefillReason = "projected";
    return true;
}

/** Read the stock single-impact moving melee shape and typed AP cost.
 * Measure only the primary hit. Do not promise status procs or future AP.
 */
function bool ReadMeleeAttack(XComGameState_Unit Soldier, AvailableAction Action,
    XComGameState_Unit Enemy, const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2Effect_ApplyWeaponDamage Hit;
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local array<name> Points;
    local float AlreadyPriced;

    Reason = "melee_shape";
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ShotID));
    if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != UnitID
        || Enemy == none || Enemy.bRemoved || Enemy.bRemovedFromPlay || Enemy.GetMyTemplate() == none
        || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies)
        || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(Soldier, Enemy))
        return false;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StandardMelee'
        || Template.TargetingMethod == none || !Template.TargetingMethod.default.ProvidesPath
        || Template.AbilityMultiTargetStyle != none || Template.AbilityTargetEffects.Length != 1
        || Template.AbilityMultiTargetEffects.Length != 0 || Template.DamagePreviewFn != none)
        return false;
    Hit = X2Effect_ApplyWeaponDamage(Template.AbilityTargetEffects[0]);
    Item = Ability.GetSourceWeapon();
    if (Hit == none || Hit.Class != class'X2Effect_ApplyWeaponDamage' || Hit.bIgnoreBaseDamage
        || !Hit.bAppliesDamage || !Hit.bApplyOnHit || Hit.DamageTag != '' || Hit.IsExplosiveDamage()
        || Hit.ApplyChanceFn != none || Hit.ApplyChance != 0 || Hit.MinStatContestResult != 0
        || Hit.MaxStatContestResult != 0 || Item == none || Item.bRemoved || Item.OwnerStateObject.ObjectID != UnitID
        || Item.ObjectID != Ability.SourceWeapon.ObjectID)
        return false;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none)
        return false;
    Reason = "melee_cost";
    if (!SupportedCosts(Soldier, Ability)
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, Soldier, Points) || Points.Length != 0)
        return false;
    Reason = "melee_preview";
    CritBonus = float(Max(0, Weapon.BaseDamage.Crit + Hit.EffectDamageValue.Crit));
    if (!ReadImpact(Ability, Action.AvailableTargets[ShotIndex], Enemy, Hit, true))
        return false;
    FinishChance = EstimateFinish();
    class'APX_CombatPlanner'.static.GetKnownSourceBenefits(Soldier, Enemy, ReleasedAllies, LinkedEnemies);
    Reason = "melee_path";
    if (!class'APX_CombatPlanner'.static.HasRequiredMeleePath(Soldier, Enemy, Template, VisibleEnemies,
        AlreadyPriced, StrikeTile, StrikePath))
        return false;
    if (StrikePath.Length == 0)
        return StrikeTile == Soldier.TileLocation;
    return StrikePath.Length >= 2 && StrikePath.Length <= 32 && StrikePath[0] == Soldier.TileLocation
        && StrikePath[StrikePath.Length - 1] == StrikeTile;
}

/** Maximum exposure over the entire supplied path. A stationary attack
 * has no transit steps. The caller checks both landing tiles separately.
 */
static function float RoutePeak(XComGameState_Unit Soldier, const out array<TTile> Tiles,
    const out array<StateObjectReference> Known, const out array<float> Reaches, const out array<float> Weights)
{
    local int Step;
    local float Peak;

    Peak = 0.0;
    for (Step = 1; Step < Tiles.Length; ++Step)
    {
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Tiles[Step]))
            return -1.0;
        Peak = FMax(Peak, class'APX_MissionPlanner'.static.ExposureRisk(Soldier, Tiles[Step], Known, Reaches, Weights));
    }
    return Peak;
}

/** Use the same contacts on both routes. Weight only the target's removal
 * at the landing by the estimated finish chance. Keep all other enemies
 * in that estimate even if a linked effect could end. No repeated score cost.
 */
function bool ReadMeleeRoutes(XComGameState_Unit Soldier)
{
    local array<StateObjectReference> Known, Others;
    local array<float> Reaches, Weights;
    local array<TTile> Ready;
    local StateObjectReference Ref;
    local TTile Destination;
    local float WithoutTarget;

    if (!bNoRetreat)
    {
        Reason = "retreat_unverified";
        if (Path.Length < 2 || Path.Length > 32 || Path[0] != Soldier.TileLocation
            || !class'APX_AidTiming'.static.IsBlue(Soldier, Path) || !ReadMeleeOrders(Soldier))
            return false;
        Destination = Path[Path.Length - 1];
    }
    class'APX_ExplosiveCoverKnowledge'.static.ReadDecisionExplosionBounds(Soldier, Ready, ExplosionSnapshot);
    if (bCompareStanding && (class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Soldier.TileLocation, Ready)
        || class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Soldier.TileLocation)))
        bCompareStanding = false;
    Reason = "pending_blast";
    if (class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(StrikeTile, Ready)
        || (!bNoRetreat && class'APX_ExplosiveCoverKnowledge'.static.IsInReadyExplosionBounds(Destination, Ready)))
        return false;
    Reason = "contacts_unverified";
    class'APX_MissionPlanner'.static.GetVisibleThreats(Soldier, Known);
    KnownCount = Known.Length;
    if (Known.Length == 0 || Known.Length > 24 || Known.Find('ObjectID', TargetID) == INDEX_NONE)
        return false;
    foreach Known(Ref)
    {
        if (Ref.ObjectID != TargetID)
            Others.AddItem(Ref);
    }
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, Known, Reaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, Known, Weights);
    OriginRisk = class'APX_MissionPlanner'.static.ExposureRisk(Soldier, Soldier.TileLocation, Known, Reaches, Weights);
    PeakRisk = -1.0;
    EndRisk = -1.0;
    if (!bNoRetreat)
    {
        PeakRisk = RoutePeak(Soldier, Path, Known, Reaches, Weights);
        EndRisk = class'APX_MissionPlanner'.static.ExposureRisk(Soldier, Destination, Known, Reaches, Weights);
    }
    StrikePeak = RoutePeak(Soldier, StrikePath, Known, Reaches, Weights);
    Reason = "route_hazard";
    if ((!bNoRetreat && PeakRisk < 0.0) || StrikePeak < 0.0)
        return false;
    StrikeRisk = class'APX_MissionPlanner'.static.ExposureRisk(Soldier, StrikeTile, Known, Reaches, Weights);
    WithoutTarget = class'APX_MissionPlanner'.static.ExposureRisk(Soldier, StrikeTile, Others);
    ExpectedRisk = StrikeRisk + FinishChance * (WithoutTarget - StrikeRisk);
    if (OriginRisk < 0.0 || StrikeRisk < 0.0 || WithoutTarget < 0.0 || OriginRisk > ExpectedRisk)
        bCompareStanding = false;
    return true;
}

/** Compare current lethal reply envelopes, including all visible peers.
 * A remaining target is counted separately because only its own reply
 * can be discounted on a successful elimination. Unknown keeps the winner.
 */
function bool ReadMeleeReplies(XComGameState_Unit Soldier, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local array<int> Ranged;
    local int AtMove, AtStrike, AtMoveCount;
    local float AtStrikeCount;
    local TTile MoveTile;

    AtMoveCount = 0;
    AtStrikeCount = 0.0;
    Reason = "unknown_reply";
    // No retreat means no destination query, movement credit or route ranking.
    if (!bNoRetreat)
        MoveTile = Path[Path.Length - 1];
    ReplyForecast = new(self) class'APX_MeleeReplies';
    ReplyForecast.bReadOrigin = bCompareStanding;
    ReplyForecast.bNoRetreat = bNoRetreat;
    if (!ReplyForecast.Evaluate(Soldier, HistoryIndex, VisibleEnemies, MoveTile,
        StrikeTile, TargetID, Health))
        ReplyForecast = none;
    foreach VisibleEnemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.GetMyTemplate() == none)
            return false;
        if (Enemy.bRemovedFromPlay || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies))
            continue;
        if (!Enemy.IsMeleeOnly())
        {
            // The melee subtotal cannot certify safety against a mixed kit.
            bCompareStanding = false;
            Ranged.AddItem(Ref.ObjectID);
        }
        AtMove = 0;
        if (!bNoRetreat)
            AtMove = ReplyChange(Soldier, Enemy, MoveTile, HistoryIndex, VisibleEnemies);
        AtStrike = ReplyChange(Soldier, Enemy, StrikeTile, HistoryIndex, VisibleEnemies);
        if (AtMove == -1 || AtStrike == -1)
            return false;
        if (AtMove == 1)
            ++Escaped;
        if (AtMove == -2)
            ++AtMoveCount;
        if (AtStrike == -2)
        {
            if (Ref.ObjectID == TargetID)
                AtStrikeCount += 1.0 - FinishChance;
            else
                AtStrikeCount += 1.0;
        }
    }
    if (!bNoRetreat)
        MoveReplies = AtMoveCount;
    StrikeReplies = AtStrikeCount;
    Reason = "observed_reaction";
    return Ranged.Length == 0 || !class'APX_AidTiming'.static.SawArm(Soldier.GetAssociatedPlayerID(), HistoryIndex, Ranged);
}

/** Compare the original scores and both verified routes. An escape from
 * several surviving attackers can justify a move even with a loaded weapon.
 * Preserve existing single-reply choices and return only the first order.
 */
function bool RankMelee()
{
    local bool bControl, bSaferRoute, bIndividualEscape;
    local int GroupRisk;

    bControl = FinishChance >= 0.5 && (ReleasedAllies > 0 || LinkedEnemies > 0);
    bSaferRoute = MoveReplies == 0 && PeakRisk <= OriginRisk
        && EndRisk + 8.0 <= OriginRisk && EndRisk < ExpectedRisk;
    Reason = "keep_ranking";
    if (bMoveWon && MoveReplies > 0 && FinishChance >= 0.5
        && StrikePeak <= FMax(OriginRisk, PeakRisk) && ExpectedRisk <= EndRisk
        && (StrikeReplies < float(MoveReplies) || (bControl && StrikeReplies <= float(MoveReplies)))
        && MoveScore - ShotScoreBefore <= 12.0 * FinishChance)
    {
        Reason = "remove_reply";
        if (bControl)
            Reason = "remove_controller";
        bRestoreShot = true;
        return false;
    }
    if (!bSaferRoute || bControl || (!bMoveWon && ShotScoreBefore - MoveScore > 12.0))
        return false;

    bIndividualEscape = Escaped > 0 && StrikeReplies > 0.0
        && (bMoveWon || (FinishChance < 0.5 && (bMoveThenReload || bReloadThenMove)));
    if (bIndividualEscape)
    {
        Reason = "escape_before_reload";
        if (!bMoveThenReload && !bReloadThenMove)
            Reason = "escape_only";
    }
    else
    {
        // A successful finisher removes only its own contribution.
        if (bMoveWon || ReplyForecast == none)
            return false;
        GroupRisk = ReplyForecast.RetreatAdvantage();
        if (GroupRisk <= 0)
            return false;
        Reason = "escape_melee_sum";
        if (GroupRisk == 1)
            Reason = "escape_melee_risk";
    }

    bReloadFirst = bReloadThenMove && (!bMoveThenReload || ReloadAP == 0);
    if (bReloadFirst && bIndividualEscape)
        Reason = "reload_before_escape";
    return !bReloadFirst;
}

/** Compare the retained melee, its optional shot and its own ordinary blue.
 * Every outcome returns at most one recommendation for the controller.
 */
function bool CompareMelee(XComGameState_Unit Soldier, AvailableAction Action, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Unit Enemy;

    ReplyForecast = none;
    bMelee = true;
    MoveReplies = -1;
    StrikeReplies = -1.0;
    StrikePeak = -1.0;
    StrikeRisk = -1.0;
    ExpectedRisk = -1.0;
    ReloadAP = -1;
    RefillReason = "not_checked";
    Reason = "preserve_focus";
    if (FocusID > 0 && FocusID != TargetID)
        return false;
    Reason = "stale_offer";
    if (!ReadMeleeOffers(Soldier, HistoryIndex))
        return false;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    if (!ReadMeleeAttack(Soldier, Action, Enemy, VisibleEnemies))
        return false;
    bCompareStanding = ReadStandingShot(Soldier, VisibleEnemies);
    Reason = RouteStatus;
    if ((bNoRetreat && !bCompareStanding) || !ReadMeleeRoutes(Soldier)
        || !ReadMeleeReplies(Soldier, HistoryIndex, VisibleEnemies))
        return false;
    Reason = RouteStatus;
    if (!bNoRetreat && RankMelee())
        return true;
    if (bCompareStanding && !bReloadFirst && !bRestoreShot && ReplyForecast != none
        && ReplyForecast.StandingAdvantage(StandingFinish))
    {
        bStandingChosen = true;
        Reason = "safer_standing_finish";
    }
    return false;
}

/** Extra evidence for the moving-melee branch of the last_soldier marker. */
function string DescribeMelee()
{
    local string StandingDetail;

    if (!bMelee)
        return "";
    if (StandingShotID > 0 && !bStaleMelee)
        StandingDetail = " standing_ability=" $ StandingShotID @ "standing_index=" $ StandingShotIndex
            @ "standing_history=" $ StandingHistory @ "standing_score_before_opening=" $ StandingPlannerScore
            @ "standing_kill_estimate=" $ StandingKillChance @ "standing_finish=" $ StandingFinish
            @ "standing_score=" $ StandingScore @ "standing_chosen=" $ string(bStandingChosen)
            @ "standing_raw_aim=" $ StandingRawAim;
    return "attack_kind=melee" @ "raw_aim=" $ RawAim @ "strike_tiles=" $ StrikePath.Length
        @ "strike_peak=" $ StrikePeak @ "strike_end=" $ StrikeRisk @ "strike_expected=" $ ExpectedRisk
        @ "move_replies=" $ MoveReplies @ "strike_replies_estimate=" $ StrikeReplies
        @ "released_if_kill=" $ ReleasedAllies @ "linked_if_kill=" $ LinkedEnemies
        @ "refill=" $ RefillReason @ "reload_ap=" $ ReloadAP @ "move_then_reload=" $ string(bMoveThenReload)
        @ "reload_then_move=" $ string(bReloadThenMove) @ "reload_first=" $ string(bReloadFirst) $ StandingDetail;
}


/** Classify the route and budget independently. A true result recommends
 * movement. Other changes require an explicit action flag. The caller
 * rechecks the selected order and epoch.
 */
function bool PreferMove(XComGameState_Unit Soldier, AvailableAction Action, int TargetIndex, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, bool bUrgent)
{
    local bool bBudget;

    bRestoreShot = false;
    bStandingChosen = false;
    StandingRawAim = -1;
    StandingFinish = -1.0;
    RemainingAP = -1;
    Lane = -1;
    FinishChance = -1.0;
    bBudget = SupportedBudget(Soldier);
    Priority = PriorityReason(Soldier, bUrgent);
    if (!bBudget)
    {
        Reason = "ap_gate";
        return false;
    }
    bNoRetreat = (RouteStatus == "no_candidate" || RouteStatus == "planner_rejected")
        && !bMoveWon && StandingShotID > 0 && IsMovingMeleeAction(Action);
    if (RouteStatus != "qualified" && !bNoRetreat)
    {
        Reason = RouteStatus;
        return false;
    }
    Reason = "priority";
    if (Priority != "clear")
        return false;
    Reason = "unsupported";
    Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    if (Health <= 0.0 || VisibleEnemies.Length == 0 || VisibleEnemies.Length > 8
        || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Soldier, VisibleEnemies))
        return false;
    if (IsMovingMeleeAction(Action))
        return CompareMelee(Soldier, Action, HistoryIndex, VisibleEnemies);
    if (!ReadShot(Soldier, Action, TargetIndex, VisibleEnemies))
        return false;
    FinishChance = EstimateFinish();
    if (StartingAP == 1 && PreserveShot())
        return false;
    if (!PriceRoute(Soldier, Action, HistoryIndex))
    {
        // A new firing lane can invalidate the general planner's narrow win.
        // Never reinterpret a missing forecast as a positive threat.
        bRestoreShot = bMoveWon && Reason == "new_exposure" && StopSource > 0
            && AddedExposure > 0.0 && ShotScoreBefore + FMin(18.0, AddedExposure) >= MoveScore;
        return false;
    }
    if (FocusID > 0 && (TargetID != FocusID || !bAffordable || Lane != 1))
    {
        Reason = "preserve_focus";
        return false;
    }
    if ((StartingAP == 2 && PreserveShot()) || !HasRelief()
        || !CheckReplies(Soldier, HistoryIndex, VisibleEnemies))
        return false;
    Reason = "escape_lethal_reply";
    return true;
}

/** Report both original scores, conditional bonuses and the selected comparison.
 * Only the subsequent chosen record establishes that an order was submitted.
 */
function string Describe(float ShotScore, bool bPreferMove)
{
    return "unit=" $ UnitID @ "target=" $ TargetID @ "reason=" $ Reason @ "prefer_move=" $ string(bPreferMove)
        @ "route_status=" $ RouteStatus @ "priority=" $ Priority @ "start_ap=" $ StartingAP
        @ "standard_ap=" $ StandardAP @ "after_move_ap=" $ RemainingAP @ "shot_ap_ok=" $ string(bAffordable)
        @ "lane=" $ Lane @ "finish_estimate=" $ FinishChance @ "move_won=" $ string(bMoveWon)
        @ "added_exposure=" $ AddedExposure
        @ "restore_shot=" $ string(bRestoreShot) @ "shot_score=" $ ShotScore @ "move_score=" $ MoveScore @ "health=" $ Health
        @ "target_health=" $ TargetHealth @ "hit=" $ HitChance @ "full_hit=" $ FullHit
        @ "nominal_min=" $ Low @ "nominal_max=" $ High @ "miss_floor=" $ MissFloor
        @ "crit_chance=" $ CritChance @ "crit_bonus=" $ CritBonus
        @ "upgrade_kill_pct=" $ FreeKill @ "upgrade_free_pct=" $ FreeFire
        @ "risk_before=" $ OriginRisk @ "risk_peak=" $ PeakRisk @ "risk_after=" $ EndRisk
        @ "required_reduction=" $ RequiredReduction @ "escaped=" $ Escaped @ "enemy_readiness=unknown"
        @ DescribeRetreat() @ DescribeMelee() @ ScanEvidence;
}

/** A confirmed nonlethal pistol shot that spends the turn beside a potential
 * binder may lose a near tie to a much less exposed blue move. No readiness
 * or guaranteed safety is inferred from the enemy's installed ability.
 */
static function float BindEscapePremium(float HealthLeft, float MaxImpact, float BeforeRisk,
    float AfterRisk, float RangeUnits, float StartUnits, float FinishUnits)
{
    if (HealthLeft <= MaxImpact || MaxImpact <= 0.0 || RangeUnits <= 0.0
        || StartUnits > RangeUnits || FinishUnits <= RangeUnits || AfterRisk < 0.0
        || AfterRisk * 2.0 >= BeforeRisk)
        return 0.0;
    return FClamp((BeforeRisk - AfterRisk - 40.0) * 0.1, 0.0, 8.0);
}

/** Query stock pistol costs on a private AP copy and include critical
 * upgrades, shield, armor and miss damage in the upper bound. Only the
 * ordinary, unmodified Bind range is used. Always replan after moving.
 */
static function float BindEscapeValue(XComGameState_Unit Soldier, XComGameState_Ability Shot,
    XComGameState_Unit Enemy, AvailableTarget Target, TTile Destination,
    float BeforeRisk, float AfterRisk)
{
    local APX_LastSoldier Preview;
    local X2Effect_ApplyWeaponDamage Hit;
    local XComGameState_Item Item;
    local array<name> Points;
    local vector Center;
    local float StartUnits, FinishUnits;

    if (Shot == none || Shot.GetMyTemplateName() != 'PistolStandardShot' || Shot.bRemoved
        || Soldier == none || Soldier.IsRobotic() || Soldier.IsAlien() || Soldier.IsIncapacitated()
        || Enemy == none || !Enemy.IsAlive() || Target.PrimaryTarget.ObjectID != Enemy.ObjectID
        || Target.AdditionalTargets.Length != 0
        || Enemy.FindAbility(class'X2Ability_Viper'.default.BindAbilityName).ObjectID <= 0
        || `XWORLD == none || !class'APX_RepositionPlanner'.static.SupportsForecast(Shot)
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Shot, Soldier, Points, false, true)
        || Points.Length != 0 || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier)
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier))
        return 0.0;
    Item = Shot.GetSourceWeapon();
    Hit = class'APX_CombatPlanner'.static.BindSingleHitEffect(Shot.GetMyTemplate());
    if (Item == none || Item.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Hit == none || Hit.bIgnoreBaseDamage || Hit.DamageTag != '')
        return 0.0;
    Preview = new class'APX_LastSoldier';
    Preview.bStandingPreview = true;
    if (!Preview.ReadBonuses(Item, Shot, Hit) || Preview.FreeKill > 0 || Preview.FreeFire > 0
        || !Preview.ReadImpact(Shot, Target, Enemy, Hit, false))
        return 0.0;
    Center = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
    StartUnits = VSize(`XWORLD.GetPositionFromTileCoordinates(Soldier.TileLocation) - Center);
    FinishUnits = VSize(`XWORLD.GetPositionFromTileCoordinates(Destination) - Center);
    return BindEscapePremium(Preview.TargetHealth, FMax(Preview.High + Preview.CritBonus, Preview.MissFloor),
        BeforeRisk, AfterRisk, class'X2Ability_Viper'.default.BIND_RANGE, StartUnits, FinishUnits);
}
