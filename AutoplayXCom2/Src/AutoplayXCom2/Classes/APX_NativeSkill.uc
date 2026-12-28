/** Validate and rank native player-input abilities with a single hostile target.
 * Automated follow-ups are never passed to the activation API.
 */
class APX_NativeSkill extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures);

/** Independent single-round estimate in HP after mitigation. */
struct RoundEstimate
{
    var int Low, High, FullHit;
    var bool bShield;
};

/** Require current local control of the actor, its ability and any referenced equipment. */
static function bool CurrentActor(XComGameState_Unit Soldier, XComGameState_Ability Ability, int HistoryIndex)
{
    local int PlayerID;

    if (`XCOMHISTORY == none || `TACTICALRULES == none || HistoryIndex < 0
        || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex || Soldier == none || Ability == none)
        return false;
    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    return PlayerID > 0 && `TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID == PlayerID
        && Soldier.GetAssociatedPlayerID() == PlayerID && Soldier.ControllingPlayer.ObjectID == PlayerID
        && Soldier.GetTeam() == eTeam_XCom && !Soldier.bRemoved && !Soldier.bRemovedFromPlay
        && Soldier.IsAbleToAct() && `XCOMHISTORY.GetGameStateForObjectID(Soldier.ObjectID) == Soldier
        && !Ability.bRemoved && Ability.OwnerStateObject.ObjectID == Soldier.ObjectID
        && Soldier.Abilities.Find('ObjectID', Ability.ObjectID) != INDEX_NONE
        && `XCOMHISTORY.GetGameStateForObjectID(Ability.ObjectID) == Ability;
}

/** Require a live equipped weapon with the actual ammunition minimum. */
static function bool FundedWeapon(XComGameState_Unit Soldier, XComGameState_Ability Ability, int Minimum)
{
    local XComGameState_Item Item;

    Item = Ability.GetSourceWeapon();
    return Item != none && !Item.bRemoved && !Item.bMergedOut && Item.Ammo >= Minimum
        && Item.OwnerStateObject.ObjectID == Soldier.ObjectID && Item.ObjectID == Ability.SourceWeapon.ObjectID
        && `XCOMHISTORY.GetGameStateForObjectID(Item.ObjectID) == Item
        && Soldier.InventoryItems.Find('ObjectID', Item.ObjectID) != INDEX_NONE
        && class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped(Item.InventorySlot);
}

/** Restrict the input surface to direct, single-unit offers from the live cache. */
static function bool DirectInput(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    const out AvailableAction Order)
{
    local X2AbilityTemplate Template;

    Template = Ability.GetMyTemplate();
    return Order.bInputTriggered && !Order.bFreeAim && Order.AvailableCode == 'AA_Success'
        && Order.AbilityObjectRef.ObjectID == Ability.ObjectID && Template != none && !Template.bIsPassive
        && Template.Hostility == eHostility_Offensive && Template.AbilityTargetStyle != none
        && Template.AbilityTargetStyle.Class == class'X2AbilityTarget_Single'
        && Template.AbilityMultiTargetStyle == none && Template.AbilityMultiTargetEffects.Length == 0
        && class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template)
        && Ability.CanActivateAbility(Soldier) == 'AA_Success';
}

/** Check the primary independently from general intelligence and the visibility of other units. */
static function bool SafeTarget(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    XComGameState_Unit Enemy, const out AvailableTarget Target, const out array<StateObjectReference> Visible)
{
    return Enemy != none && !Enemy.bRemoved && !Enemy.bRemovedFromPlay && !Enemy.IsMindControlled()
        && Target.AdditionalTargets.Length == 0 && Target.PrimaryTarget.ObjectID == Enemy.ObjectID
        && `XCOMHISTORY.GetGameStateForObjectID(Enemy.ObjectID) == Enemy
        && class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Visible)
        && Ability.GetMyTemplate().CheckTargetConditions(Ability, Soldier, Enemy) == 'AA_Success';
}

/** Match a linked non-input instance to the same actor and weapon used by the engine. */
static function XComGameState_Ability LinkedShot(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    name LinkedName, int HistoryIndex)
{
    local StateObjectReference Link;
    local XComGameState_Ability Follow;

    Link = Soldier.FindAbility(LinkedName);
    if (Link.ObjectID <= 0 || Link.ObjectID == Ability.ObjectID)
        return none;
    Follow = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Link.ObjectID));
    if (!CurrentActor(Soldier, Follow, HistoryIndex) || Follow.GetMyTemplateName() != LinkedName
        || Follow.SourceWeapon.ObjectID != Ability.SourceWeapon.ObjectID || Follow.GetMyTemplate() == none
        || class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Follow.GetMyTemplate()))
        return none;
    return Follow;
}

/** Reject an area damage channel in the target effects, ammunition or equipped weapon. */
private static function bool DirectEffects(const out array<X2Effect> Effects)
{
    local X2Effect Effect;

    foreach Effects(Effect)
    {
        if (Effect == none || Effect.IsExplosiveDamage())
            return false;
    }
    return true;
}

/** Verify ordinary weapon and ammo riders before treating a shot as single-target. */
static function bool DirectWeapon(XComGameState_Ability Ability)
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local X2AmmoTemplate Ammo;

    Item = Ability.GetSourceWeapon();
    if (Item == none)
        return false;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || !DirectEffects(Weapon.BonusWeaponEffects))
        return false;
    Ammo = X2AmmoTemplate(Item.GetLoadedAmmoTemplate(Ability));
    return (Ammo == none || DirectEffects(Ammo.TargetEffects))
        && DirectEffects(Ability.GetMyTemplate().AbilityTargetEffects);
}

/** Validate the stock conditional pair. The event, not the player, owns the follow-up. */
static function bool ChainPair(XComGameState_Unit Soldier, XComGameState_Ability Ability, int HistoryIndex)
{
    local XComGameState_Ability Follow;
    local X2AbilityTemplate FirstTemplate, SecondTemplate;
    local X2AbilityTrigger_EventListener Listener;

    FirstTemplate = Ability.GetMyTemplate();
    if (Ability.GetMyTemplateName() != 'ChainShot' || !FundedWeapon(Soldier, Ability, 2) || !DirectWeapon(Ability)
        || FirstTemplate.AbilityToHitCalc == none
        || FirstTemplate.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StandardAim'
        || FirstTemplate.PostActivationEvents.Find('ChainShot2') == INDEX_NONE)
        return false;
    Follow = LinkedShot(Soldier, Ability, 'ChainShot2', HistoryIndex);
    if (Follow == none || !DirectWeapon(Follow))
        return false;
    SecondTemplate = Follow.GetMyTemplate();
    if (SecondTemplate.AbilityTriggers.Length != 1 || SecondTemplate.AbilityTargetStyle == none
        || SecondTemplate.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || SecondTemplate.AbilityToHitCalc == none
        || SecondTemplate.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StandardAim'
        || SecondTemplate.AbilityMultiTargetStyle != none || SecondTemplate.AbilityMultiTargetEffects.Length != 0)
        return false;
    Listener = X2AbilityTrigger_EventListener(SecondTemplate.AbilityTriggers[0]);
    return Listener != none && Listener.ListenerData.EventID == 'ChainShot2';
}

/** Read one preview into new locals. GetDamagePreview on the first instance would add both rounds.
 * Limit the projection to ordinary and critical hit mass, without awarding any bonus critical damage.
 */
private static function bool ReadRound(XComGameState_Ability Ability, const out AvailableTarget Target,
    float Armor, out RoundEstimate Sample)
{
    local ShotBreakdown Breakdown;
    local WeaponDamageValue Low, High;
    local int AllowsShield, Raw;

    Raw = Ability.GetShotBreakdown(Target, Breakdown);
    Sample.FullHit = Min(Clamp(Raw, 0, 100),
        Clamp(Breakdown.ResultTable[eHit_Success] + Breakdown.ResultTable[eHit_Crit], 0, 100));
    if (Sample.FullHit < class'APX_CombatPlanner'.default.MinimumHitChance || Sample.FullHit <= 0)
        return false;
    Ability.NormalDamagePreview(Target.PrimaryTarget, Low, High, AllowsShield);
    Sample.bShield = AllowsShield > 0;
    Sample.Low = int(class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(Low.Damage, Armor, Low.Pierce, 1));
    Sample.High = int(class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(High.Damage, Armor, High.Pierce, 1));
    return Sample.Low > 0 && Sample.High >= Sample.Low && Sample.High - Sample.Low <= 128;
}

/** Mean capped loss under a uniform integer preview. Avoid a nested scan of the second round. */
static function float CappedMean(int Low, int High, int Health)
{
    local int Count, Below;

    if (Health <= 0 || Low <= 0 || High < Low)
        return 0.0;
    Count = High - Low + 1;
    Below = Clamp(Health - Low, 0, Count);
    return (0.5 * float(Below) * (2.0 * Low + Below - 1.0) + float(Count - Below) * Health) / Count;
}

/** Sum disjoint cases for first-round kills and surviving targets.
 * The second shot has value only on the latter branch, at its own hit chance.
 */
static function float ChainValue(const out RoundEstimate First, const out RoundEstimate Second, int Health,
    float Threat, float WoundFraction)
{
    local int Damage, Remaining;
    local float Probability, Loss, Kill, ExtraAmmo;

    if (Health <= 0 || First.Low <= 0 || First.High < First.Low || First.High - First.Low > 128
        || Second.Low <= 0 || Second.High < Second.Low || First.bShield != Second.bShield)
        return -10000.0;
    Probability = FClamp(float(First.FullHit) / 100.0, 0.0, 1.0) / (First.High - First.Low + 1);
    for (Damage = First.Low; Damage <= First.High; ++Damage)
    {
        Loss += Probability * Min(Damage, Health);
        Remaining = Health - Damage;
        if (Remaining <= 0)
            Kill += Probability;
        else
        {
            ExtraAmmo += Probability;
            Loss += Probability * CappedMean(Second.Low, Second.High, Remaining)
                * FClamp(float(Second.FullHit) / 100.0, 0.0, 1.0);
            Kill += Probability * class'APX_CombatPlanner'.static.EstimatedKillChance(
                Second.Low, Second.High, Remaining, Second.FullHit);
        }
    }
    // Preserve a routine shot on ties. Charge a cooldown and only the conditional extra round.
    return class'APX_CombatPlanner'.static.ScoreDamage(First.Low, First.High, Health, First.FullHit,
        Threat, WoundFraction, true, Loss, FClamp(Kill, 0.0, 1.0), true) - 4.0 - 3.0 * ExtraAmmo;
}

/** Price only the original legal target. Both previews refer to the current frame before the order. */
private static function float ScoreChain(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    XComGameState_Unit Enemy, const out AvailableTarget Target, int HistoryIndex)
{
    local XComGameState_Ability Follow;
    local RoundEstimate First, Second;
    local float Armor, Life, Wounds;
    local int Health;

    Follow = LinkedShot(Soldier, Ability, 'ChainShot2', HistoryIndex);
    if (Follow == none)
        return -10000.0;
    Armor = Enemy.GetArmorMitigationForUnitFlag();
    if (!ReadRound(Ability, Target, Armor, First) || !ReadRound(Follow, Target, Armor, Second))
        return -10000.0;
    Life = Enemy.GetCurrentStat(eStat_HP);
    Health = int(Life);
    if (First.bShield)
        Health += int(Enemy.GetCurrentStat(eStat_ShieldHP));
    Wounds = 1.0 - Life / FMax(1.0, Enemy.GetMaxStat(eStat_HP));
    return ChainValue(First, Second, Health, class'APX_EnemyKnowledge'.static.AttackTargetThreat(Enemy), Wounds);
}

/** Validate the stock reserve cost and its exclusive, interruptible penalty. */
static function bool SuppressionEffects(X2AbilityTemplate Template)
{
    local X2Effect_ReserveActionPoints Reserve;
    local X2Effect_Suppression Penalty;

    if (!Template.bIsASuppressionEffect || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye'
        || Template.AbilityShooterEffects.Length != 1 || Template.AbilityTargetEffects.Length == 0)
        return false;
    Reserve = X2Effect_ReserveActionPoints(Template.AbilityShooterEffects[0]);
    Penalty = X2Effect_Suppression(Template.AbilityTargetEffects[0]);
    return Reserve != none && Reserve.ReserveType == 'Suppression' && Reserve.NumPoints == 1
        && Penalty != none && Penalty.EffectName == class'X2Effect_Suppression'.default.EffectName
        && Penalty.bRemoveWhenSourceDamaged && Penalty.bRemoveWhenTargetDies && Penalty.iNumTurns == 1;
}

/** Require a linked, engine-activated movement reaction on this weapon.
 * Do not call CanActivateAbility for a future reserve shot.
 */
static function bool SuppressionPair(XComGameState_Unit Soldier, XComGameState_Ability Ability, int HistoryIndex)
{
    local XComGameState_Ability Follow;
    local X2AbilityTemplate Template;
    local X2AbilityTrigger_EventListener Listener;

    if (Soldier.ActionPoints.Length == 0 || !FundedWeapon(Soldier, Ability, 2)
        || !SuppressionEffects(Ability.GetMyTemplate()))
        return false;
    Follow = LinkedShot(Soldier, Ability, 'SuppressionShot', HistoryIndex);
    if (Follow == none || !DirectWeapon(Follow))
        return false;
    Template = Follow.GetMyTemplate();
    if (Template.AbilityTriggers.Length != 1 || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityMultiTargetStyle != none || Template.AbilityMultiTargetEffects.Length != 0
        || class'APX_AidTiming'.static.AimMode(Template) != 2)
        return false;
    Listener = X2AbilityTrigger_EventListener(Template.AbilityTriggers[0]);
    return Listener != none && Listener.ListenerData.EventID == 'ObjectMoved';
}

/** Inspect installed direct attack modes. This neither queries nor activates hostile orders. */
static function bool AffectedAim(XComGameState_Unit Enemy)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Attack;

    foreach Enemy.Abilities(Ref)
    {
        Attack = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Attack != none && !Attack.bRemoved && Attack.OwnerStateObject.ObjectID == Enemy.ObjectID
            && class'APX_AidTiming'.static.AimMode(Attack.GetMyTemplate()) == 1)
            return true;
    }
    return false;
}

/** Discount a possible aimed attack for early loss of suppression. A reserve is cleared
 * immediately and counted once. No direct damage, immobilization or later shot is promised.
 */
static function float SuppressionValue(int Penalty, float MeanDamage, bool bHasReserve, bool bAimed)
{
    local float Protection;

    Protection = 0.0;

    if (bAimed && Penalty < 0 && MeanDamage > 0.0)
        Protection = 0.75 * 8.0 * FMin(8.0, MeanDamage) * FClamp(-float(Penalty) / 100.0, 0.0, 1.0);
    if (bHasReserve)
        Protection += 18.0;
    if (Protection <= 4.0)
        return -10000.0;
    return Protection - 4.0;
}

/** Stock SoldierTargetAimPenalty applies to a hostile attacker outside team XCOM. */
static function float ScoreSuppression(XComGameState_Unit Enemy)
{
    if (Enemy.GetTeam() == eTeam_XCom
        || Enemy.IsUnitAffectedByEffectName(class'X2Effect_Suppression'.default.EffectName))
        return -10000.0;
    return SuppressionValue(class'X2Effect_Suppression'.default.SoldierTargetAimPenalty,
        class'APX_EnemyKnowledge'.static.PrimaryWeaponMeanDamage(Enemy),
        Enemy.ReserveActionPoints.Length > 0, AffectedAim(Enemy));
}

/** Admit only the directional cover effect, with the two-round native cost checked separately. */
static function bool DemolitionInput(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2Effect_ApplyDirectionalWorldDamage WorldEffect;

    Template = Ability.GetMyTemplate();
    if (!FundedWeapon(Soldier, Ability, 2) || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_RollStat'
        || Template.AbilityTargetEffects.Length != 1)
        return false;
    WorldEffect = X2Effect_ApplyDirectionalWorldDamage(Template.AbilityTargetEffects[0]);
    return WorldEffect != none && WorldEffect.bHitTargetTile && !WorldEffect.bHitSourceTile
        && WorldEffect.bHitAdjacentDestructibles && WorldEffect.PlusNumZTiles == 1
        && WorldEffect.bApplyToWorldOnHit && !WorldEffect.bApplyToWorldOnMiss
        && !WorldEffect.bUseWeaponEnvironmentalDamage && WorldEffect.EnvironmentalDamageAmount == 30;
}

/** Credit a chance at improving covered shots, never target HP or guaranteed cover removal. */
static function float OpeningValue(int Allies, int Chance)
{
    if (Allies <= 0 || Chance <= 0)
        return -10000.0;
    return 12.0 * Clamp(Allies, 0, 3) * Clamp(Chance, 0, 100) / 100.0 - 4.0;
}

/** Rebuild the protected area and allied opportunities at both proposal and dispatch. */
static function float ScoreDemolition(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    XComGameState_Unit Enemy, const out AvailableTarget Target, int HistoryIndex)
{
    local APX_EnvironmentTarget Guard;
    local ShotBreakdown Breakdown;
    local int Allies, Chance;
    local float Value;

    Guard = new class'APX_EnvironmentTarget';
    Guard.BeginDecision(HistoryIndex);
    Allies = Guard.DemolitionWindow(Soldier, Enemy);
    if (Allies <= 0)
        return -10000.0;
    Chance = Ability.GetShotBreakdown(Target, Breakdown);
    Value = OpeningValue(Allies, Chance);
    if (Value <= 0.0)
        return -10000.0;
    return Value;
}

/** Match one stock tier interval. A zero upper bound means no maximum. */
static function bool TierMatches(X2Effect Effect, int Lowest, int Highest)
{
    return Effect != none && Effect.bApplyOnHit && Effect.MinStatContestResult == Lowest
        && Effect.MaxStatContestResult == Highest;
}

/** Match the installed five-tier partition before using the stock conditional weights. */
static function bool InsanityEffects(const out array<X2Effect> Effects)
{
    local X2Effect_Persistent ShortEffect, LongEffect;
    local X2Effect_MindControl Control;

    if (Effects.Length != 6 || !TierMatches(Effects[0], 1, 1) || !TierMatches(Effects[1], 2, 2)
        || !TierMatches(Effects[2], 3, 4) || !TierMatches(Effects[3], 5, 0)
        || !TierMatches(Effects[4], 5, 0) || !TierMatches(Effects[5], 1, 0))
        return false;
    ShortEffect = X2Effect_Persistent(Effects[0]);
    LongEffect = X2Effect_Persistent(Effects[1]);
    Control = X2Effect_MindControl(Effects[3]);
    return ShortEffect != none && LongEffect != none && ShortEffect.iNumTurns == 2 && LongEffect.iNumTurns == 3
        && ShortEffect.EffectName == class'X2AbilityTemplateManager'.default.DisorientedName
        && LongEffect.EffectName == ShortEffect.EffectName && X2Effect_Panicked(Effects[2]) != none
        && Control != none && !Control.bInfiniteDuration && Control.iNumTurns == 1
        && X2Effect_RemoveEffects(Effects[4]) != none && X2Effect_ApplyWeaponDamage(Effects[5]) != none;
}

/** The player orders only Insanity, never VoidRiftInsanity or an effect callback. */
static function bool InsanityInput(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2AbilityCost_ActionPoints Cost;
    local X2AbilityToHitCalc_StatCheck_UnitVsUnit Contest;

    Template = Ability.GetMyTemplate();
    if (!FundedWeapon(Soldier, Ability, 0) || Template.AbilityCosts.Length != 1
        || Template.AbilityCooldown == none || Template.AbilityCooldown.iNumTurns <= 0
        || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StatCheck_UnitVsUnit')
        return false;
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
    Contest = X2AbilityToHitCalc_StatCheck_UnitVsUnit(Template.AbilityToHitCalc);
    return Cost != none && !Cost.bFreeCost && Cost.GetPointCost(Ability, Soldier) == 1
        && Cost.ConsumeAllPoints(Ability, Soldier) && Contest.BaseValue == 50
        && Contest.AttackerStat == eStat_PsiOffense && Contest.DefenderStat == eStat_Will
        && InsanityEffects(Template.AbilityTargetEffects);
}

/** SDK relative weights for the five tiers after a successful contest, without rolling any RNG.
 * Heuristics in tactical points distinguish two disorientation lengths, panic and one-turn control.
 */
static function float InsanityTierValue(int Attack, int Defense)
{
    local float Low, High;

    if (Attack <= 0 || Defense <= 0)
        return -10000.0;
    Low = float(Defense) / Attack;
    High = float(Attack) / Defense;
    return (Low * (12.0 + 17.0) + 32.0 + High * (32.0 + 48.0)) / (2.0 * Low + 1.0 + 2.0 * High);
}

/** Include Schism only when the linked passive and damage declaration are both current.
 * Pay for control and rupture only on surviving branches. Damage credit is capped at observed HP.
 */
static function float WithSchism(XComGameState_Unit Soldier, XComGameState_Unit Enemy, X2Effect Effect,
    int HistoryIndex, float ControlValue)
{
    local XComGameState_Ability Passive;
    local X2Effect_ApplyWeaponDamage Damage;
    local X2Condition_AbilityProperty Requirement;
    local WeaponDamageValue Amount;
    local int Health, Low, High;
    local float Survival, RuptureCredit;

    Passive = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility('Schism').ObjectID));
    if (!CurrentActor(Soldier, Passive, HistoryIndex) || Passive.GetMyTemplateName() != 'Schism'
        || Passive.GetMyTemplate() == none || !Passive.GetMyTemplate().bIsPassive)
        return ControlValue;
    Damage = X2Effect_ApplyWeaponDamage(Effect);
    if (Damage == none || !Damage.bIgnoreArmor || Damage.TargetConditions.Length != 1)
        return -10000.0;
    Requirement = X2Condition_AbilityProperty(Damage.TargetConditions[0]);
    Amount = Damage.EffectDamageValue;
    if (Requirement == none || Requirement.OwnerHasSoldierAbilities.Length != 1
        || Requirement.OwnerHasSoldierAbilities[0] != 'Schism' || Amount.DamageType != 'Psi'
        || Amount.PlusOne != 0 || Amount.Spread < 0 || Amount.Spread >= Amount.Damage)
        return -10000.0;
    Low = Amount.Damage - Amount.Spread;
    High = Amount.Damage + Amount.Spread;
    Health = int(Enemy.GetCurrentStat(eStat_HP) + Enemy.GetCurrentStat(eStat_ShieldHP));
    Survival = FClamp(float(Health - Low) / (High - Low + 1), 0.0, 1.0);
    RuptureCredit = 2.0 * Clamp(Amount.Rupture - Enemy.GetRupturedValue(), 0, 2);
    return 7.0 * CappedMean(Low, High, Health) + Survival * (ControlValue + RuptureCredit)
        + (1.0 - Survival) * 32.0;
}

/** Read both current stats from the installed calculator. A hit does not imply mind control. */
static function float ScoreInsanity(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    XComGameState_Unit Enemy, int HistoryIndex)
{
    local X2AbilityToHitCalc_StatCheck_UnitVsUnit Contest;
    local int Attack, Defense, Chance;
    local float Value;

    if (Enemy.IsCivilian() || Enemy.IsRobotic() || Enemy.IsImmuneToDamage('Mental') || Enemy.IsImmuneToDamage('Psi')
        || Enemy.IsDisoriented() || Enemy.IsPanicked() || Enemy.IsIncapacitated() || Enemy.IsInStasis()
        || Enemy.IsMindControlled() || Enemy.GetCurrentStat(eStat_HP) <= 0.0)
        return -10000.0;
    Contest = X2AbilityToHitCalc_StatCheck_UnitVsUnit(Ability.GetMyTemplate().AbilityToHitCalc);
    Attack = Contest.GetAttackValue(Ability, Enemy.GetReference());
    Defense = Contest.GetDefendValue(Ability, Enemy.GetReference());
    Chance = Clamp(Contest.BaseValue + Attack - Defense, 0, 100);
    Value = InsanityTierValue(Attack, Defense);
    if (Chance == 0 || Value <= 0.0)
        return -10000.0;
    Value = WithSchism(Soldier, Enemy, Ability.GetMyTemplate().AbilityTargetEffects[5], HistoryIndex, Value);
    Value = Value * Chance / 100.0 - 4.0;
    if (Value <= 0.0)
        return -10000.0;
    return Value;
}

/** Validate declared costs and event sources for the selected family after native affordability. */
static function bool SupportedInput(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    const out AvailableAction Order, int HistoryIndex)
{
    if (!CurrentActor(Soldier, Ability, HistoryIndex) || !DirectInput(Soldier, Ability, Order))
        return false;
    if (Ability.GetMyTemplateName() == 'Suppression')
        return SuppressionPair(Soldier, Ability, HistoryIndex);
    if (Ability.GetMyTemplateName() == 'Demolition')
        return DemolitionInput(Soldier, Ability);
    if (Ability.GetMyTemplateName() == 'Insanity')
        return InsanityInput(Soldier, Ability);
    return ChainPair(Soldier, Ability, HistoryIndex);
}

/** Preserve native target order and return the best score without submitting any action. */
static function int BestSlot(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    const out AvailableAction Order, const out array<StateObjectReference> Visible,
    int HistoryIndex, APX_MissionRecorder Recorder, out float BestScore)
{
    local XComGameState_Unit Enemy;
    local AvailableTarget CandidateTarget;
    local int Slot, Best;
    local float Value;
    local string Stage;

    Best = INDEX_NONE;
    BestScore = -10000.0;
    if (!SupportedInput(Soldier, Ability, Order, HistoryIndex) || Order.AvailableTargets.Length == 0)
    {
        if (Recorder != none)
            Recorder.RecordCombatCheck(Soldier, Ability, HistoryIndex, INDEX_NONE, "skill_input");
        return INDEX_NONE;
    }
    for (Slot = 0; Slot < Order.AvailableTargets.Length; ++Slot)
    {
        // Bind const out inputs to the same local target throughout this iteration.
        CandidateTarget = Order.AvailableTargets[Slot];
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(CandidateTarget.PrimaryTarget.ObjectID));
        Value = -10000.0;
        Stage = "skill_target";
        if (SafeTarget(Soldier, Ability, Enemy, CandidateTarget, Visible))
        {
            if (Ability.GetMyTemplateName() == 'Suppression')
            {
                Stage = "suppression_value";
                Value = ScoreSuppression(Enemy);
            }
            else if (Ability.GetMyTemplateName() == 'Demolition')
            {
                Stage = "demolition_value";
                Value = ScoreDemolition(Soldier, Ability, Enemy, CandidateTarget, HistoryIndex);
            }
            else if (Ability.GetMyTemplateName() == 'Insanity')
            {
                Stage = "insanity_value";
                Value = ScoreInsanity(Soldier, Ability, Enemy, HistoryIndex);
            }
            else
            {
                Stage = "chain_value";
                Value = ScoreChain(Soldier, Ability, Enemy, CandidateTarget, HistoryIndex);
            }
        }
        if (!CurrentActor(Soldier, Ability, HistoryIndex))
            return INDEX_NONE;
        if (Recorder != none)
            Recorder.RecordCombatCheck(Soldier, Ability, HistoryIndex, Slot, Stage, Value);
        if (Value > -1000.0 && Value > BestScore)
        {
            Best = Slot;
            BestScore = Value;
        }
    }
    return Best;
}

/** Refresh a unique matching action and exact target slot. Do not repair a changed or ambiguous list. */
static function bool RefreshOrder(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    out AvailableAction Order, int Slot, int HistoryIndex)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate, Fresh;
    local AvailableTarget FreshTarget;
    local XComGameState_Unit Enemy;
    local array<StateObjectReference> Visible;
    local int Count, TargetID;

    if (!CurrentActor(Soldier, Ability, HistoryIndex) || Slot < 0 || Slot >= Order.AvailableTargets.Length
        || Order.AbilityObjectRef.ObjectID != Ability.ObjectID || Order.AvailableTargets[Slot].AdditionalTargets.Length != 0
        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex)
        return false;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AbilityObjectRef.ObjectID != Ability.ObjectID)
            continue;
        Fresh = Candidate;
        ++Count;
    }
    TargetID = Order.AvailableTargets[Slot].PrimaryTarget.ObjectID;
    if (Count != 1 || Slot >= Fresh.AvailableTargets.Length || Fresh.AvailableTargets[Slot].PrimaryTarget.ObjectID != TargetID
        || !SupportedInput(Soldier, Ability, Fresh, HistoryIndex))
        return false;
    // Reload from the verified cache slot even when the target ID did not change.
    FreshTarget = Fresh.AvailableTargets[Slot];
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(Soldier.ControllingPlayer.ObjectID, Visible);
    if (!SafeTarget(Soldier, Ability, Enemy, FreshTarget, Visible)
        || (Ability.GetMyTemplateName() == 'Suppression' && ScoreSuppression(Enemy) <= -1000.0)
        || (Ability.GetMyTemplateName() == 'Insanity' && ScoreInsanity(Soldier, Ability, Enemy, HistoryIndex) <= -1000.0)
        || (Ability.GetMyTemplateName() == 'Demolition'
            && ScoreDemolition(Soldier, Ability, Enemy, FreshTarget, HistoryIndex) <= -1000.0)
        || !CurrentActor(Soldier, Ability, HistoryIndex))
        return false;
    Order = Fresh;
    return true;
}
