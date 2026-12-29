/** A single decision's wounded actor, native reload and proposed combat move.
 * No pending orders or fabricated available targets survive MakeDecision.
 */
class APX_BindReload extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures,
        XComGameState, X2GameRulesetVisibilityDataStructures);

var int UnitID, ReloadIndex, FocusID, EnemyID, VictimID, CompletedTicks, ShotID, MissShare;
var int ReloadAP, AfterReload, AfterMove, Lane;
var float ReloadScore, MoveScore, TickDamage, VictimHealth, RiskBefore, RiskAfter;
var float ReleaseBonus, RescueValue, CoverValue;
var bool bCanFire, bCanReloadAfterMove, bCanFireAfterMove;
var AvailableAction ReloadAction;
var array<TTile> Path;
var string RouteEvidence, Reason;

/** Capture only an already competing self reload of the actor's empty item. */
static function bool IsCandidate(XComGameState_Unit Soldier, AvailableAction Action)
{
    local XComGameState_Ability Ability;
    local XComGameState_Item Item;

    if (Soldier == none || !Soldier.IsAbleToAct() || Soldier.IsConcealed()
        || Soldier.GetCurrentStat(eStat_HP) <= 0.0
        || Soldier.GetCurrentStat(eStat_HP) >= Soldier.GetMaxStat(eStat_HP)
        || Action.AvailableCode != 'AA_Success' || !Action.bInputTriggered || Action.bFreeAim)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.bRemoved || Ability.GetMyTemplateName() != 'Reload'
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return false;
    Item = Ability.GetSourceWeapon();
    return Item != none && Item.Ammo == 0 && Item.ObjectID == Ability.SourceWeapon.ObjectID
        && `XCOMHISTORY.GetGameStateForObjectID(Item.ObjectID) == Item
        && Soldier.InventoryItems.Find('ObjectID', Item.ObjectID) != INDEX_NONE
        && class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped(Item.InventorySlot);
}

/** The next full tick has counter Completed + 1. Stock damage doubles
 * starting at counter two, before armor. Estimate the two PlusOne branches
 * separately. Negative means unsupported, never a forecast of zero damage.
 */
static function float NextTick(WeaponDamageValue Damage, int Completed, float Armor, float SourcePierce)
{
    local float Scale, Reduction, Extra;

    if (Completed < 0 || Completed > 12 || Damage.Damage <= 0 || Damage.Spread != 0
        || Damage.PlusOne < 0 || Damage.PlusOne > 100 || Armor < 0.0)
        return -1.0;
    Scale = 2.0 ** float(Completed);
    Reduction = 0.0;
    if (Armor > 0.0)
        Reduction = FMax(0.0, Armor - Damage.Pierce - SourcePierce);
    Extra = float(Damage.PlusOne) / 100.0;
    return FMax(1.0, Damage.Damage * Scale - Reduction) * (1.0 - Extra)
        + FMax(1.0, (Damage.Damage + 1) * Scale - Reduction) * Extra;
}

/** Resolve the same installed follow-up as OnEffectTicked. Only the exact
 * SDK BindSustained name receives the Viper damage multiplier. No enemy
 * readiness, cooldown, AP, ammunition or future activation is queried.
 */
function bool ReadSustain(XComGameState_Unit Enemy, XComGameState_Effect Link)
{
    local XComGameState_Unit Victim;
    local XComGameState_Ability Follow;
    local X2AbilityTemplate Template;
    local X2Effect_ApplyWeaponDamage Damage;
    local X2Effect_ViperBindSustained Sustain;

    Sustain = X2Effect_ViperBindSustained(Link.GetX2Effect());
    if (Sustain == none || Sustain.SustainedAbilityName != 'BindSustained')
        return false;
    VictimID = Link.ApplyEffectParameters.TargetStateObjectRef.ObjectID;
    Victim = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(VictimID));
    Follow = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Enemy.FindAbility(Sustain.SustainedAbilityName).ObjectID));
    if (Victim == none || Follow == none || Follow.bRemoved || Follow.OwnerStateObject.ObjectID != Enemy.ObjectID
        || Follow.GetMyTemplateName() != Sustain.SustainedAbilityName)
        return false;
    Template = Follow.GetMyTemplate();
    if (Template == none || Template.AbilityTargetEffects.Length != 1
        || Template.AbilityMultiTargetStyle != none || Template.AbilityMultiTargetEffects.Length != 0)
        return false;
    Damage = X2Effect_ApplyWeaponDamage(Template.AbilityTargetEffects[0]);
    if (Damage == none || Damage.Class != class'X2Effect_ApplyWeaponDamage'
        || !Damage.bAppliesDamage || !Damage.bApplyOnHit || Damage.bIgnoreArmor || Damage.bBypassShields
        || Damage.TargetConditions.Length > 0 || Damage.DamageTypes.Find('ViperCrush') == INDEX_NONE
        || Damage.DamageTag != '' || Damage.ApplyChanceFn != none || Damage.ApplyChance != 0
        || Victim.IsImmuneToDamage('ViperCrush') || Victim.IsImmuneToDamage(Damage.EffectDamageValue.DamageType))
        return false;
    CompletedTicks = Link.FullTurnsTicked;
    VictimHealth = Victim.GetCurrentStat(eStat_HP) + Victim.GetCurrentStat(eStat_ShieldHP);
    TickDamage = NextTick(Damage.EffectDamageValue, CompletedTicks, Victim.GetArmorMitigationForUnitFlag(),
        Enemy.GetCurrentStat(eStat_ArmorPiercing));
    return VictimHealth > 0.0 && TickDamage > 0.0;
}

/** Compare an unconfirmed post-move shot with waiting through a sustain.
 * Do not price it like a guaranteed hit. Route safety is checked separately.
 */
function float LaneValue(float Before, float After, float Cost)
{
    if (TickDamage <= 0.0 || VictimHealth <= 0.0 || After > Before || Cost <= 0.0)
        return -10000.0;
    if (TickDamage >= VictimHealth)
        return 68.0 + FMin(8.0, (Before - After) * 0.2) - FMin(6.0, Cost * 0.25);
    return 32.0 + FMin(8.0, (Before - After) * 0.2) - FMin(6.0, Cost * 0.25);
}

/** Require a unique active two-sided link among the supplied threats. Never
 * promote a full-intel positional contact to a shot target.
 */
function XComGameState_Unit FindSource(XComGameState_Unit Soldier,
    const out array<StateObjectReference> VisibleEnemies)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy, Selected;
    local XComGameState_Effect Link;

    Reason = "no_visible_bind";
    foreach VisibleEnemies(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none || Enemy.GetMyTemplate() == none
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies)
            || class'APX_CombatPlanner'.static.ReadBindReleaseThreshold(Soldier, Enemy, Link) <= 0)
            continue;
        Reason = "ambiguous_bind";
        if (Selected != none)
            return none;
        EnemyID = Enemy.ObjectID;
        Reason = "unsupported_tick";
        if (Link == none || !ReadSustain(Enemy, Link))
            return none;
        Selected = Enemy;
    }
    return Selected;
}

/** Check one exact typed point cost. Reject duplicates that could count
 * the same point twice in CanAttackWithActionPoints.
 */
static function bool ValidCost(X2AbilityCost_ActionPoints Cost, bool bMovement)
{
    local array<name> Seen;
    local name Kind;

    if (Cost == none || Cost.Class != class'X2AbilityCost_ActionPoints' || Cost.bMoveCost != bMovement
        || Cost.iNumPoints < 0 || Cost.AllowedTypes.Length == 0 || Cost.AllowedTypes.Length > 16
        || (bMovement && (Cost.bFreeCost || Cost.bConsumeAllPoints || Cost.bAddWeaponTypicalCost)))
        return false;
    foreach Cost.AllowedTypes(Kind)
    {
        if (Seen.Find(Kind) != INDEX_NONE)
            return false;
        Seen.AddItem(Kind);
    }
    return true;
}

/** Locate the ordinary shot of the item being reloaded. Confirm its actual
 * effects, costs and owner. No ability becomes available through this read.
 */
function XComGameState_Ability ReadShot(XComGameState_Unit Soldier, XComGameState_Item Item)
{
    local XComGameState_Ability Shot;
    local X2AbilityTemplate Template;
    local X2AbilityCost_Ammo Ammo;
    local X2AbilityToHitCalc_StandardAim Aim;
    local X2Effect_ApplyWeaponDamage Hit;

    ShotID = Soldier.FindAbility('StandardShot', Item.GetReference()).ObjectID;
    if (ShotID <= 0)
        ShotID = Soldier.FindAbility('SniperStandardFire', Item.GetReference()).ObjectID;
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ShotID));
    if (Shot == none || Shot.bRemoved || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID
        || (Shot.GetMyTemplateName() != 'StandardShot' && Shot.GetMyTemplateName() != 'SniperStandardFire')
        || Shot.SourceWeapon.ObjectID != Item.ObjectID || Shot.GetSourceWeapon() != Item
        || Shot.SourceAmmo.ObjectID != 0 || class'APX_CombatPlanner'.default.AttackAbilities.Find(
            Shot.GetMyTemplateName()) == INDEX_NONE)
        return none;
    Template = Shot.GetMyTemplate();
    Hit = class'APX_CombatPlanner'.static.BindSingleHitEffect(Template);
    if (Hit == none || Hit.bIgnoreBaseDamage || Hit.DamageTag != '' || Template.Hostility != eHostility_Offensive
        || !Shot.IsAbilityInputTriggered() || Shot.IsAbilityFreeAiming()
        || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath)
        || Template.AbilityCosts.Length != 2
        || !ValidCost(X2AbilityCost_ActionPoints(Template.AbilityCosts[0]), false))
        return none;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    Ammo = X2AbilityCost_Ammo(Template.AbilityCosts[1]);
    if (Aim.bMeleeAttack || Aim.bIndirectFire || Aim.bReactionFire || Aim.bMultiTargetOnly
        || Ammo == none || Ammo.Class != class'X2AbilityCost_Ammo' || Ammo.UseLoadedAmmo
        || Ammo.bFreeCost || Ammo.bConsumeAllAmmo || Ammo.iAmmo <= 0 || Ammo.iAmmo > Item.GetClipSize())
        return none;
    return Shot;
}

/** Check both orders on independent typed copies, including the movement-only
 * point and the weapon's typical action cost. Unknown costs invalidate both.
 */
function bool ProjectOrders(XComGameState_Unit Soldier, XComGameState_Ability Reload,
    XComGameState_Ability Shot)
{
    local XComGameState_Ability Movement;
    local array<name> Points;
    local int Retained, Standard;

    Movement = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
        Soldier.FindAbility('StandardMove').ObjectID));
    if (Movement == none || Movement.bRemoved || Movement.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Movement.GetMyTemplate() == none || Movement.GetMyTemplate().AbilityCosts.Length != 1
        || !ValidCost(X2AbilityCost_ActionPoints(Movement.GetMyTemplate().AbilityCosts[0]), true))
        return false;
    ReloadAP = class'APX_CombatPlanner'.static.ReadReloadPointCost(Soldier, Reload,
        Reload.GetSourceWeapon(), Retained, Standard);
    if (ReloadAP < 0 || !class'APX_ActionEconomy'.static.ProjectAfterAction(Reload, Soldier, Points))
        return false;
    AfterReload = Points.Length;
    bCanFire = class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Shot, Soldier, Points);
    if (!class'APX_MissionPlanner'.static.ActionPointsAfterBlueMove(Soldier, Points))
        return false;
    AfterMove = Points.Length;
    bCanReloadAfterMove = class'APX_ActionEconomy'.static.ProjectAfterAction(Reload, Soldier, Points, true);
    bCanFireAfterMove = bCanReloadAfterMove
        && class'APX_MissionPlanner'.static.CanAttackWithActionPoints(Shot, Soldier, Points);
    return AfterReload == Retained;
}

/** Forecast a single preview only if ammunition alone blocks the stock shot.
 * The local target is used solely for breakdown and damage calculations.
 * Activation still requires a fresh AA_Success and native target next decision.
 */
function bool PreviewRelease(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    XComGameState_Ability Shot)
{
    local GameRulesCache_VisibilityInfo Visibility;
    local AvailableTarget Target;
    local ShotBreakdown Breakdown;
    local WeaponDamageValue Minimum, Maximum;
    local int HitChance, AllowsShield;

    Reason = "shot_conditions";
    if (Shot.CanActivateAbility(Soldier) != 'AA_CannotAfford_AmmoCost'
        || Shot.CanActivateAbility(Soldier, eInterruptionStatus_None, true) != 'AA_Success'
        || !`TACTICALRULES.VisibilityMgr.GetVisibilityInfo(Soldier.ObjectID, Enemy.ObjectID, Visibility)
        || !Visibility.bVisibleGameplay || !Visibility.bClearLOS
        || !X2AbilityTarget_Single(Shot.GetMyTemplate().AbilityTargetStyle).ValidatePrimaryTargetOption(
            Shot, Soldier, Enemy)
        || Shot.GetMyTemplate().CheckTargetConditions(Shot, Soldier, Enemy) != 'AA_Success')
        return false;
    Target.PrimaryTarget = Enemy.GetReference();
    HitChance = Shot.GetShotBreakdown(Target, Breakdown);
    if (HitChance < class'APX_CombatPlanner'.default.MinimumHitChance || HitChance > 100)
        return false;
    Shot.GetDamagePreview(Target.PrimaryTarget, Minimum, Maximum, AllowsShield);
    ReleaseBonus = class'APX_CombatPlanner'.static.ScoreBindReleaseAttack(Soldier, Enemy,
        Shot, Target, Breakdown, HitChance, Minimum, Enemy.GetArmorMitigationForUnitFlag(), MissShare);
    Reason = "release_unproven";
    return ReleaseBonus > 0.0;
}

/** Measure directional risk on the existing path. Refuse an added lane or
 * blocking hazard, with at most 128 tile/contact pairs and no path search.
 */
function bool ReadExposure(XComGameState_Unit Soldier)
{
    local array<StateObjectReference> Known;
    local array<float> Reaches, Weights;
    local XComGameState_Unit Threat;
    local int Index, Step;
    local float StartRisk, Risk;
    local TTile RouteTile;

    RiskBefore = 0.0;
    RiskAfter = 0.0;
    Reason = "route_budget";
    class'APX_MissionPlanner'.static.GetVisibleThreats(Soldier, Known);
    if (Known.Length == 0 || Known.Length > 24 || Known.Length * Path.Length > 128
        || Known.Find('ObjectID', EnemyID) == INDEX_NONE)
        return false;
    Reason = "route_hazard";
    foreach Path(RouteTile)
    {
        if (class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, RouteTile))
            return false;
    }
    class'APX_MissionPlanner'.static.GetMeleeThreatReaches(Soldier, Known, Reaches);
    class'APX_MissionPlanner'.static.GetThreatWeights(Soldier, Known, Weights);
    Reason = "route_exposure";
    if (Known.Length != Reaches.Length || Known.Length != Weights.Length)
        return false;
    for (Index = 0; Index < Known.Length; ++Index)
    {
        Threat = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Known[Index].ObjectID));
        if (Threat == none)
            return false;
        StartRisk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(
            Soldier, Threat, Path[0], Reaches[Index], Weights[Index]);
        RiskBefore += StartRisk;
        for (Step = 1; Step < Path.Length; ++Step)
        {
            Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(
                Soldier, Threat, Path[Step], Reaches[Index], Weights[Index]);
            if (Risk > StartRisk && Risk >= 8.0)
                return false;
        }
        RiskAfter += Risk;
    }
    Reason = "no_relief";
    return RiskBefore > RiskAfter;
}

/** Compare only this pair. Give the threatened ally more weight near lethal
 * damage, the mover more credit for escaping exposure at low health. Retained
 * geometry can preserve part of the rescue opportunity, never a promised hit.
 * Return 0 for no change, 1 for reload, 2 for the vetted move.
 */
function int Rank(float HealthFraction)
{
    local float Relief;

    Relief = RiskBefore - RiskAfter;
    CoverValue = FMin(40.0, Relief) * (2.0 - HealthFraction);
    if (!bCanFire)
    {
        Reason = "no_shot_ap";
        if (Relief >= 8.0)
            return 2;
        return 0;
    }
    RescueValue = ReleaseBonus * (0.5 + 0.75 * FMin(1.0, TickDamage / VictimHealth));
    if (Lane == 1 && bCanFireAfterMove)
        CoverValue += 0.75 * RescueValue;
    if (RescueValue > CoverValue)
    {
        Reason = "release_first";
        return 1;
    }
    Reason = "cover_first";
    return 2;
}

/** Compare one complete proposal on the current frame. The caller filters
 * mission priorities and repeats legality and epoch checks before use.
 */
function int Evaluate(XComGameState_Unit Soldier, const out array<StateObjectReference> VisibleEnemies)
{
    local XComGameState_Unit Enemy;
    local XComGameState_Ability Reload, Shot;
    local float Maximum, Health;

    Lane = -1;
    ReloadAP = -1;
    Reason = "unsupported";
    if (VisibleEnemies.Length == 0 || VisibleEnemies.Length > 8 || `TACTICALRULES == none
        || `TACTICALRULES.VisibilityMgr == none || !IsCandidate(Soldier, ReloadAction)
        || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(Soldier, VisibleEnemies))
        return 0;
    Enemy = FindSource(Soldier, VisibleEnemies);
    if (Enemy == none)
        return 0;
    Reason = "different_focus";
    if (FocusID > 0 && FocusID != EnemyID)
        return 0;
    Reason = "no_blue_route";
    if (Path.Length < 2 || Path.Length > 32 || Path[0] != Soldier.TileLocation
        || Path[0] == Path[Path.Length - 1] || !class'APX_AidTiming'.static.IsBlue(Soldier, Path))
        return 0;
    Reload = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ReloadAction.AbilityObjectRef.ObjectID));
    Reason = "reload_unavailable";
    if (Reload == none || Reload.CanActivateAbility(Soldier) != 'AA_Success')
        return 0;
    Reason = "unsupported_shot";
    Shot = ReadShot(Soldier, Reload.GetSourceWeapon());
    if (Shot == none)
        return 0;
    Reason = "unknown_cost";
    if (!ProjectOrders(Soldier, Reload, Shot))
        return 0;
    if (bCanFire && !PreviewRelease(Soldier, Enemy, Shot))
        return 0;
    Lane = class'APX_RepositionPlanner'.static.PoisonExitShotLane(Soldier, Path[Path.Length - 1], Shot, Enemy);
    Reason = "unknown_lane";
    if (Lane < 0 || !ReadExposure(Soldier))
        return 0;
    Maximum = Soldier.GetMaxStat(eStat_HP);
    Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
    return Rank(FClamp(Health / Maximum, 0.0, 1.0));
}

/** Describe the pair at decision time. Only the normal order record proves execution. */
function string Describe(int Choice)
{
    return "unit=" $ UnitID @ "source=" $ EnemyID @ "victim=" $ VictimID @ "shot=" $ ShotID
        @ "reason=" $ Reason @ "choice=" $ Choice @ "reload_score=" $ ReloadScore @ "move_score=" $ MoveScore
        @ "reload_ap=" $ ReloadAP @ "after_reload=" $ AfterReload @ "fire_ap_ok=" $ string(bCanFire)
        @ "after_move=" $ AfterMove @ "move_reload=" $ string(bCanReloadAfterMove)
        @ "move_reload_fire_ap=" $ string(bCanFireAfterMove) @ "lane=" $ Lane
        @ "ticks=" $ CompletedTicks @ "next_tick=" $ TickDamage @ "victim_hp_shield=" $ VictimHealth
        @ "risk_before=" $ RiskBefore @ "risk_after=" $ RiskAfter @ "miss_share=" $ MissShare
        @ "release_bonus=" $ ReleaseBonus @ "rescue_value=" $ RescueValue @ "cover_value=" $ CoverValue;
}
