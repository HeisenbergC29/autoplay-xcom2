/** Compare one already qualified mission route with the last combatant's
 * winning shot. The controller owns this observation for one decision only.
 * No orders, point expenditure or inferred enemy readiness are stored here.
 */
class APX_LastSoldier extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures);

var int UnitID, TargetID, HitChance, FullHit, CritChance, FreeKill, FreeFire, Escaped;
var float MoveScore, Health, TargetHealth, Low, High, CritBonus, MissFloor;
var float OriginRisk, EndRisk, PeakRisk, RequiredReduction;
var array<TTile> Path;
var string RouteEvidence, Reason, RouteStatus, ScanEvidence, Priority;
var int StartingAP, StandardAP, RemainingAP, Lane, FocusID, KnownCount, ShotID, ShotIndex;
var float ShotScoreBefore, FinishChance;
var bool bAffordable, bMoveWon, bRestoreShot;
var array<float> InitialExposure;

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
    local ShotBreakdown Breakdown;
    local WeaponDamageValue Minimum, Maximum;
    local int AllowsShield;
    local float Armor;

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
    HitChance = Ability.GetShotBreakdown(Target, Breakdown);
    if (HitChance <= 0 || HitChance > 100)
        return false;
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
    MissFloor = class'APX_RepositionPlanner'.static.ReadNominalMissDamage(Template, Item, Enemy);
    return Low > 0.0 && High >= Low && TargetHealth > 0.0;
}

/** Estimate nominal elimination with mutually exclusive ordinary and critical
 * hit shares. The declared miss floor and upgrade chances stay separate.
 */
function float EstimateFinish()
{
    local int Critical;

    Critical = Min(CritChance, FullHit);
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
    local float Risk;

    Reason = "unverified_route";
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
    PeakRisk = 0.0;
    OriginRisk = StepExposure(Soldier, 0, Known, Reaches, Weights);
    if (OriginRisk < 0.0)
        return false;
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Path[Step]))
        {
            Reason = "route_hazard";
            return false;
        }
        Risk = StepExposure(Soldier, Step, Known, Reaches, Weights);
        if (Risk < 0.0)
            return false;
        PeakRisk = FMax(PeakRisk, Risk);
        EndRisk = Risk;
    }
    Reason = "unsafe_transit";
    return PeakRisk <= OriginRisk;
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

/** Classify the route and budget independently. A true result recommends
 * movement. A false result leaves the winner unchanged unless bRestoreShot
 * explicitly identifies a proven lost finisher. The caller rechecks the epoch.
 */
function bool PreferMove(XComGameState_Unit Soldier, AvailableAction Action, int TargetIndex, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, bool bUrgent)
{
    local bool bBudget;

    bRestoreShot = false;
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
    if (RouteStatus != "qualified")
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
        || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Soldier, VisibleEnemies)
        || !ReadShot(Soldier, Action, TargetIndex, VisibleEnemies))
        return false;
    FinishChance = EstimateFinish();
    if (StartingAP == 1 && PreserveShot())
        return false;
    if (!CheckRoute(Soldier, Action))
        return false;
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
        @ "restore_shot=" $ string(bRestoreShot) @ "shot_score=" $ ShotScore @ "move_score=" $ MoveScore @ "health=" $ Health
        @ "target_health=" $ TargetHealth @ "hit=" $ HitChance @ "full_hit=" $ FullHit
        @ "nominal_min=" $ Low @ "nominal_max=" $ High @ "miss_floor=" $ MissFloor
        @ "crit_chance=" $ CritChance @ "crit_bonus=" $ CritBonus
        @ "upgrade_kill_pct=" $ FreeKill @ "upgrade_free_pct=" $ FreeFire
        @ "risk_before=" $ OriginRisk @ "risk_peak=" $ PeakRisk @ "risk_after=" $ EndRisk
        @ "required_reduction=" $ RequiredReduction @ "escaped=" $ Escaped @ "enemy_readiness=unknown" @ ScanEvidence;
}
