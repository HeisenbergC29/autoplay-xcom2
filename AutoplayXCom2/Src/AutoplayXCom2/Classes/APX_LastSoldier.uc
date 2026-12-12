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
var string RouteEvidence, Reason;

/** A teammate who has spent all AP is still a combatant. Never infer the
 * roster from the available-action list or count an incapacitated observer.
 */
static function bool IsAlone(XComGameState_Unit Soldier)
{
    local XComGameState_Unit Member;
    local int PlayerID;
    local bool bFound;

    if (Soldier == none || `XCOMHISTORY == none || Soldier.ActionPoints.Length != 1
        || Soldier.NumActionPoints('standard') != 1 || !Soldier.IsAbleToAct() || Soldier.IsConcealed())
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
        || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies)
        || !class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, Soldier, Points) || Points.Length != 0)
        return false;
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

/** Charge more for giving up a conditional kill or a potential refunded
 * action. The capped sum is a preference weight, not a combined probability.
 */
function float ReliefThreshold()
{
    local float BonusWeight;

    BonusWeight = float(FullHit * FreeKill) / 10000.0 + float(FreeFire) / 100.0;
    if (High + CritBonus >= TargetHealth)
        BonusWeight += float(CritChance) / 100.0;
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

/** Do not trade a disappearing reply for a new exposed direction. Check
 * each known contact on the same scale before aggregating risk. Slight
 * distance changes in low-risk directions do not count as a new threat.
 */
function bool HasNewExposure(XComGameState_Unit Soldier, const out array<StateObjectReference> Known,
    const out array<float> Reaches, const out array<float> Weights)
{
    local XComGameState_Unit Enemy;
    local int Index;
    local float Before, After;

    if (Known.Length != Reaches.Length || Known.Length != Weights.Length)
        return true;
    for (Index = 0; Index < Known.Length; ++Index)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Known[Index].ObjectID));
        if (Enemy == none)
            return true;
        Before = class'APX_MissionPlanner'.static.ThreatRiskAtTile(
            Soldier, Enemy, Soldier.TileLocation, Reaches[Index], Weights[Index]);
        After = class'APX_MissionPlanner'.static.ThreatRiskAtTile(
            Soldier, Enemy, Path[Path.Length - 1], Reaches[Index], Weights[Index]);
        if (After >= 8.0 && After > Before)
            return true;
    }
    return false;
}

/** Recheck every tile on the retained path, using the same current set of
 * known threats as ordinary movement. No hidden unit can earn escape credit.
 */
function bool CheckRoute(XComGameState_Unit Soldier)
{
    local array<StateObjectReference> Known;
    local array<float> Reaches, Weights;
    local int Step;
    local float Risk;

    Reason = "unverified_route";
    if (Path.Length < 2 || Path.Length > 32 || Path[0] != Soldier.TileLocation
        || Path[Path.Length - 1] == Path[0] || !class'APX_AidTiming'.static.IsBlue(Soldier, Path))
        return false;
    class'APX_MissionPlanner'.static.GetVisibleThreats(Soldier, Known);
    if (Known.Length == 0 || Known.Length > 24 || Known.Find('ObjectID', TargetID) == INDEX_NONE)
        return false;
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, Known, Reaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, Known, Weights);
    OriginRisk = class'APX_MissionPlanner'.static.ExposureRisk(Soldier, Path[0], Known, Reaches, Weights);
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Path[Step]))
        {
            Reason = "route_hazard";
            return false;
        }
        Risk = class'APX_MissionPlanner'.static.ExposureRisk(Soldier, Path[Step], Known, Reaches, Weights);
        PeakRisk = FMax(PeakRisk, Risk);
        EndRisk = Risk;
    }
    RequiredReduction = ReliefThreshold();
    if (HasNewExposure(Soldier, Known, Reaches, Weights))
    {
        Reason = "new_exposure";
        return false;
    }
    Reason = "insufficient_relief";
    return OriginRisk - EndRisk >= 8.0 && PeakRisk <= OriginRisk
        && EndRisk <= OriginRisk * (1.0 - RequiredReduction);
}

/** Evaluate one final ordinary shot. Preserve urgent orders, any nominal
 * elimination, and uncertain alternatives. The caller rechecks the epoch.
 */
function bool PreferMove(XComGameState_Unit Soldier, AvailableAction Action, int TargetIndex, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, bool bUrgent)
{
    Reason = "priority";
    if (bUrgent || class'APX_MissionPlanner'.static.HasActiveMissionDeadline()
        || class'APX_MissionPlanner'.static.ShouldEvacuate(Soldier)
        || class'APX_MissionPlanner'.static.HasBleedingSquadmate(Soldier))
        return false;
    Reason = "unsupported";
    Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    if (Health <= 0.0 || VisibleEnemies.Length == 0 || VisibleEnemies.Length > 8
        || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Soldier, VisibleEnemies)
        || !ReadShot(Soldier, Action, TargetIndex, VisibleEnemies))
        return false;
    if (FreeFire == 100 || (FullHit == 100 && FreeKill == 100)
        || (CritChance == 100 && Low + CritBonus >= TargetHealth))
    {
        Reason = "preserve_bonus";
        return false;
    }
    if (High >= TargetHealth || MissFloor >= TargetHealth)
    {
        Reason = "possible_finish";
        if (Low >= TargetHealth && FullHit == 100)
            Reason = "nominal_finish";
        return false;
    }
    if (!CheckRoute(Soldier) || !CheckReplies(Soldier, HistoryIndex, VisibleEnemies))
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
        @ "shot_score=" $ ShotScore @ "move_score=" $ MoveScore @ "health=" $ Health
        @ "target_health=" $ TargetHealth @ "hit=" $ HitChance @ "full_hit=" $ FullHit
        @ "nominal_min=" $ Low @ "nominal_max=" $ High @ "miss_floor=" $ MissFloor
        @ "crit_chance=" $ CritChance @ "crit_bonus=" $ CritBonus
        @ "upgrade_kill_pct=" $ FreeKill @ "upgrade_free_pct=" $ FreeFire
        @ "risk_before=" $ OriginRisk @ "risk_peak=" $ PeakRisk @ "risk_after=" $ EndRisk
        @ "required_reduction=" $ RequiredReduction @ "escaped=" $ Escaped @ "enemy_readiness=unknown";
}
