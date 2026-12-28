/** Predict the first physical hit conditional on a completed control chain.
 * One object belongs to a movement view. No enemy action or hit roll is run.
 */
class APX_BindImpact extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures, X2Condition);

/** Keep the two preview endpoints before mitigation. Chance and Zero are
 * percentages. Blocked is a lower bound among currently successful inputs.
 */
struct BindSample
{
    var int SoldierID, EnemyID, LinkID;
    var int Health, Shield, Armor, Pierce;
    var int Low, High, Chance, Zero;
    var int Inputs, Blocked, Last, Support;
    var name Gate;
};

var private array<BindSample> Samples;
var privatewrite string Detail;

/** Accept a single, unconditional DeadEye component from the verified pair.
 * Directional world damage is not part of the soldier's physical hit.
 */
private static function X2Effect_ApplyWeaponDamage PhysicalHit(X2AbilityTemplate Template)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage Hit;

    if (Template == none || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye')
        return none;
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == none)
            return none;
        if (Effect.Class == class'X2Effect_PersistentStatChange'
            || Effect.Class == class'X2Effect_ViperBindSustained'
            || Effect.Class == class'X2Effect_ApplyDirectionalWorldDamage')
            continue;
        if (Hit != none || Effect.Class != class'X2Effect_ApplyWeaponDamage'
            || !class'APX_UnitStats'.static.OnHitOnly(Effect)
            || Effect.MinStatContestResult != 0 || Effect.MaxStatContestResult != 0)
            return none;
        Hit = X2Effect_ApplyWeaponDamage(Effect);
    }
    return Hit;
}

/** Limit the distribution to a positive base and a single optional +1.
 * Reject extra rolls or damage types instead of assigning them equal odds.
 */
private static function bool SupportsHit(X2Effect_ApplyWeaponDamage Hit)
{
    local WeaponDamageValue Part;

    if (Hit == none || Hit.DamageTag != '' || Hit.bExplosiveDamage
        || Hit.DamageTypes.Length != 1 || Hit.DamageTypes[0] != 'ViperCrush')
        return false;
    Part = Hit.EffectDamageValue;
    return Part.DamageType == 'Melee' && Part.Damage > 0 && Part.Damage <= 10000
        && Part.Spread == 0 && Part.PlusOne >= 0 && Part.PlusOne <= 100
        && Part.Rupture == 0 && Part.Shred == 0;
}

/** Check active modifier identities before the native preview visits them.
 * Exclude damage replacements and survival hooks outside its contract.
 */
private static function bool CanPreview(XComGameState_Unit UnitState)
{
    local StateObjectReference Ref;
    local XComGameState_Effect Active;
    local X2Effect_Persistent Effect;
    local array<int> Seen;

    foreach UnitState.AffectedByEffects(Ref)
    {
        if (Ref.ObjectID <= 0 || Seen.Find(Ref.ObjectID) != INDEX_NONE)
            return false;
        Seen.AddItem(Ref.ObjectID);
        Active = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Active == none || Active.bRemoved || Active.ObjectID != Ref.ObjectID
            || Active.ApplyEffectParameters.TargetStateObjectRef.ObjectID != UnitState.ObjectID)
            return false;
        Effect = Active.GetX2Effect();
        if (Effect == none || Effect.IsA('X2Effect_LethalWeaponDamage')
            || Effect.IsA('X2Effect_Sustain') || Effect.IsA('X2Effect_Unkillable'))
            return false;
    }
    return true;
}

/** Refuse fractional or out-of-domain stats before integer conversions. */
private static function bool ValidStat(float Value)
{
    return Value >= 0.0 && Value <= 10000.0 && Value == float(int(Value));
}

/** Read the current defense after shred. Store only applicable protection.
 * Rupture adds damage outside this SDK preview and cannot be inferred here.
 */
private static function bool ReadDefense(XComGameState_Unit Soldier, X2Effect_ApplyWeaponDamage Hit,
    out BindSample Row)
{
    local float Health, Shield, Armor;

    Health = Soldier.GetCurrentStat(eStat_HP);
    Shield = Soldier.GetCurrentStat(eStat_ShieldHP);
    Armor = Soldier.GetArmorMitigationForUnitFlag();
    if (!ValidStat(Health) || Health <= 0.0 || !ValidStat(Shield) || !ValidStat(Armor)
        || Soldier.GetRupturedValue() != 0)
        return false;
    Row.Health = int(Health);
    if (!Hit.bBypassShields)
        Row.Shield = int(Shield);
    if (!Hit.bIgnoreArmor)
        Row.Armor = int(Armor);
    return true;
}

/** Negative piercing increases positive mitigation only. Pass equivalent
 * nonnegative inputs to the same minimum-one and shield calculation as shots.
 */
private static function int HealthDamage(int Amount, const out BindSample Row)
{
    local int Protection;

    Protection = 0;
    if (Row.Armor > 0)
        Protection = Max(0, Row.Armor - Row.Pierce);
    return int(class'APX_BindMiss'.static.PostShieldDamage(Amount, float(Protection), 0.0, float(Row.Shield)));
}

/** A zero-HP roll is conditional on Bind. No death or subsequent tick is inferred. */
private static function int ZeroChance(const out BindSample Row)
{
    if (HealthDamage(Row.Low, Row) >= Row.Health)
        return 100;
    if (HealthDamage(Row.High, Row) >= Row.Health)
        return Row.Chance;
    return 0;
}

/** Trace a changed endpoint to the actual damage modifier list. A preview
 * that silently substitutes a different base cannot supply probabilities.
 */
private static function bool MatchesBase(const out WeaponDamageValue Endpoint, int Amount)
{
    local DamageModifierInfo Modifier;

    foreach Endpoint.BonusDamageInfo(Modifier)
    {
        if (Modifier.bIsRupture || Modifier.Value < -10000 || Modifier.Value > 10000)
            return false;
        Amount += Modifier.Value;
    }
    return Endpoint.Damage == Amount;
}

/** Accept both native endpoints, including modifiers, only when the preview
 * preserves the declared two-point distribution and agrees on protection.
 */
private static function bool ReadPreview(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    XComGameState_Ability Ability, X2Effect_ApplyWeaponDamage Hit, out BindSample Row)
{
    local WeaponDamageValue Low, High;
    local int AllowsShield, Width;
    local float Bonus;

    Hit.GetDamagePreview(Soldier.GetReference(), Ability, true, Low, High, AllowsShield);
    Bonus = Enemy.GetCurrentStat(eStat_ArmorPiercing);
    Row.Chance = Hit.EffectDamageValue.PlusOne;
    Width = 0;
    if (Row.Chance > 0)
        Width = 1;
    if (!ValidStat(Bonus) || Low.Damage <= 0 || High.Damage > 10000 || High.Damage != Low.Damage + Width
        || !MatchesBase(Low, Hit.EffectDamageValue.Damage)
        || !MatchesBase(High, Hit.EffectDamageValue.Damage + Width)
        || Low.Pierce < -10000 || Low.Pierce > 10000 || Low.Pierce != High.Pierce
        || Low.Shred != 0 || High.Shred != 0 || Low.Rupture != 0 || High.Rupture != 0
        || (Hit.bBypassShields && AllowsShield != 0) || (!Hit.bBypassShields && AllowsShield != High.Damage))
        return false;
    Row.Low = Low.Damage;
    Row.High = High.Damage;
    Row.Pierce = Low.Pierce + int(Bonus);
    Row.Zero = ZeroChance(Row);
    return true;
}

/** Return 1 for an explicit Bound exclusion or a requirement to be mobile,
 * 0 for no such evidence and -1 for an incomplete condition list.
 */
private static function int InputGate(X2AbilityTemplate Template)
{
    local X2Condition Condition;
    local X2Condition_UnitEffects Effects;
    local X2Condition_UnitValue Values;
    local int Index;

    foreach Template.AbilityShooterConditions(Condition)
    {
        if (Condition == none)
            return -1;
        if (Condition.Class == class'X2Condition_UnitEffects')
        {
            Effects = X2Condition_UnitEffects(Condition);
            if (Effects.ExcludeEffects.Find('EffectName', class'X2AbilityTemplateManager'.default.BoundName) != INDEX_NONE)
                return 1;
        }
        if (Condition.Class == class'X2Condition_UnitValue')
        {
            Values = X2Condition_UnitValue(Condition);
            Index = Values.m_aCheckValues.Find('UnitValue', class'X2Ability_DefaultAbilitySet'.default.ImmobilizedValueName);
            if (Index != INDEX_NONE && Values.m_aCheckValues[Index].ConfigValue.CheckType == eCheck_Exact
                && Values.m_aCheckValues[Index].ConfigValue.Value == 0)
                return 1;
        }
    }
    return 0;
}

/** Count native player input offers now, before any hypothetical status.
 * The remainder after explicit exclusions has unknown future availability.
 */
private static function bool ReadInputs(XComGameState_Unit Soldier, out BindSample Row)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local XComGameState_Ability Ability;
    local array<int> Seen;
    local int ID, Gate;

    if (`TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID != Soldier.GetAssociatedPlayerID()
        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID
        || Cache.LastUpdateHistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || Cache.AvailableActions.Length != Soldier.Abilities.Length || Soldier.Abilities.Length == 0)
        return false;
    foreach Cache.AvailableActions(Action)
    {
        ID = Action.AbilityObjectRef.ObjectID;
        if (ID <= 0 || Seen.Find(ID) != INDEX_NONE || Soldier.Abilities.Find('ObjectID', ID) == INDEX_NONE)
            return false;
        Seen.AddItem(ID);
        if (!Action.bInputTriggered || Action.AvailableCode != 'AA_Success')
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ID));
        if (Ability == none || Ability.bRemoved || Ability.ObjectID != ID
            || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID || Ability.GetMyTemplate() == none)
            return false;
        Gate = InputGate(Ability.GetMyTemplate());
        if (Gate < 0)
            return false;
        Row.Inputs += 1;
        Row.Blocked += Gate;
    }
    return true;
}

/** Use the native ability to act, independent of remaining points. A
 * mobility restriction alone cannot prove that a teammate is incapacitated.
 */
private static function int LastAble(XComGameState_Unit Soldier)
{
    local XComGameState_Unit Member;

    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)
    {
        if (Member != Soldier && !Member.bRemoved
            && class'APX_SquadPlanner'.static.IsLocalSoldier(Member, Soldier.GetAssociatedPlayerID())
            && Member.IsAbleToAct())
            return 0;
    }
    return 1;
}

/**
 * Check only an actual current player offer against the current puller.
 * Report 1 for a matching basic shot, -1 for no such offer and 0 for
 * incomplete knowledge. Neither a next-turn AP grant nor a hit is assumed.
 */
private static function int RescueShot(XComGameState_Unit Member, int EnemyID)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local AvailableTarget Target;
    local XComGameState_Ability Ability;
    local name Kind;

    if (Member.Abilities.Length == 0 || Member.Abilities.Length > 128)
        return 0;
    if (Member.NumActionPoints() <= 0)
        return -1;
    if (!`TACTICALRULES.GetGameRulesCache_Unit(Member.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Member.ObjectID
        || Cache.LastUpdateHistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || Cache.AvailableActions.Length != Member.Abilities.Length)
        return 0;
    foreach Cache.AvailableActions(Action)
    {
        if (!Action.bInputTriggered || Action.AvailableCode != 'AA_Success')
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Member.ObjectID
            || Ability.ObjectID != Action.AbilityObjectRef.ObjectID
            || Member.Abilities.Find('ObjectID', Ability.ObjectID) == INDEX_NONE)
            return 0;
        Kind = Ability.GetMyTemplateName();
        if (Kind != 'StandardShot' && Kind != 'SniperStandardFire' && Kind != 'PistolStandardShot')
            continue;
        foreach Action.AvailableTargets(Target)
        {
            if (Target.PrimaryTarget.ObjectID == EnemyID && Target.AdditionalTargets.Length == 0)
                return 1;
        }
    }
    return -1;
}

/** Missing cache evidence cannot establish the absence of a rescue option. */
private static function int RescueStatus(XComGameState_Unit Soldier, int EnemyID)
{
    local XComGameState_Unit Member;
    local int Found, CheckShot;

    Found = -1;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Member)
    {
        if (Member == Soldier || Member.bRemoved
            || !class'APX_SquadPlanner'.static.IsLocalSoldier(Member, Soldier.GetAssociatedPlayerID())
            || !Member.IsAbleToAct())
            continue;
        CheckShot = RescueShot(Member, EnemyID);
        if (CheckShot > 0)
            return 1;
        if (CheckShot == 0)
            Found = 0;
    }
    return Found;
}

/** Resolve one owned link. Never preview an ammo, weapon or sustain attack.
 * Immunity blocks the physical effect independently of the mobility status.
 */
private static function name Inspect(XComGameState_Unit Soldier, XComGameState_Unit Enemy, out BindSample Row)
{
    local XComGameState_Ability Ability;
    local X2Effect_ApplyWeaponDamage Hit;

    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Row.LinkID));
    if (Ability == none || Ability.bRemoved || Ability.ObjectID != Row.LinkID
        || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID || Ability.GetMyTemplate() == none
        || Ability.GetMyTemplateName() != Ability.GetMyTemplate().DataName
        || Ability.SourceAmmo.ObjectID != 0 || Ability.SourceWeapon.ObjectID != 0)
        return 'source_unknown';
    Hit = PhysicalHit(Ability.GetMyTemplate());
    if (!SupportsHit(Hit))
        return 'hit_unknown';
    if (!CanPreview(Soldier) || !CanPreview(Enemy) || !ReadDefense(Soldier, Hit, Row))
        return 'defense_unknown';
    if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, Soldier.GetAssociatedPlayerID())
        || !Soldier.IsAbleToAct() || !ReadInputs(Soldier, Row))
        return 'actions_unknown';
    Row.Last = LastAble(Soldier);
    if (Row.Last == 0)
        Row.Support = RescueStatus(Soldier, Enemy.ObjectID);
    if (Soldier.IsImmuneToDamage(Hit.DamageTypes[0]) || Soldier.IsImmuneToDamage(Hit.EffectDamageValue.DamageType))
        return 'immune';
    if (!ReadPreview(Soldier, Enemy, Ability, Hit, Row))
        return 'preview_unknown';
    return 'preview';
}

/** Store partial reads as reasons only. The report can independently
 * reconstruct conditional damage and verify the adjusted geometric floor.
 */
private static function string Describe(const out BindSample Row)
{
    local string Suffix;

    if (Row.Gate != 'preview' && Row.Gate != 'immune')
        return string(Row.Gate);
    Suffix = "";
    if (Row.Support != 0)
        Suffix = "," $ Row.Support;
    return Row.Gate $ "," $ Row.Health $ "," $ Row.Shield $ "," $ Row.Armor $ "," $ Row.Pierce
        $ "," $ Row.Low $ "," $ Row.High $ "," $ Row.Chance $ "," $ Row.Zero
        $ "," $ Row.Last $ "," $ Row.Inputs $ "," $ Row.Blocked $ Suffix;
}

/** Scale the existing bound floor once. Survival while isolated receives
 * half the additional weight of immediate HP exhaustion. Never predict AI.
 */
private function float Multiplier(const out BindSample Row)
{
    local float Exhaustion;

    Detail = Describe(Row);
    if (Row.Gate != 'preview' && Row.Gate != 'immune')
        return 1.0;
    Exhaustion = float(Row.Zero) / 100.0;
    // A missing shot right now is weaker evidence than actual isolation.
    if (Row.Last == 0 && Row.Support < 0)
        return 1.0 + Exhaustion + 0.125 * (1.0 - Exhaustion);
    return 1.0 + Exhaustion + 0.5 * float(Row.Last) * (1.0 - Exhaustion);
}

/** Called only within the owning movement snapshot, after verified geometry.
 * Share even unavailable results between positions for the same actor and link.
 */
function float Factor(XComGameState_Unit Soldier, XComGameState_Unit Enemy, int LinkID)
{
    local BindSample Row, Saved;

    foreach Samples(Saved)
    {
        if (Saved.SoldierID == Soldier.ObjectID && Saved.EnemyID == Enemy.ObjectID && Saved.LinkID == LinkID)
            return Multiplier(Saved);
    }
    Row.SoldierID = Soldier.ObjectID;
    Row.EnemyID = Enemy.ObjectID;
    Row.LinkID = LinkID;
    Row.Gate = Inspect(Soldier, Enemy, Row);
    Samples.AddItem(Row);
    return Multiplier(Row);
}
