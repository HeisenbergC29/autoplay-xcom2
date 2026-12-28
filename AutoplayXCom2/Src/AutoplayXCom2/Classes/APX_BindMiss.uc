/** Read the miss-only branch of a legal single-target shot for Bind or a direct forecast.
 * The caller validates the link, ordinary hit effect and native target. No rolls,
 * delegate execution, inventory edits or history mutations belong in this reader.
 */
class APX_BindMiss extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures);

/** The displayed hit chance includes grazes. Require a consistent native miss bucket.
 * StandardAim can subtract more crit than success, so use their cumulative boundary.
 */
static function int MissShare(const out ShotBreakdown Breakdown, int HitChance)
{
    local int Full, Graze, Miss;

    Full = Breakdown.ResultTable[eHit_Success] + Breakdown.ResultTable[eHit_Crit];
    Graze = Breakdown.ResultTable[eHit_Graze];
    Miss = Breakdown.ResultTable[eHit_Miss];
    if (HitChance < 0 || HitChance >= 100 || Breakdown.FinalHitChance != HitChance
        || Breakdown.ResultTable[eHit_Crit] < 0 || Full < 0 || Graze < 0
        || Full + Graze != HitChance || Miss != 100 - HitChance)
        return 0;
    return Miss;
}

/** Find exactly one unconditional upgrade-only damage event on a miss.
 * A matching nonempty damage tag joins the effect to the item data, even on a renamed template.
 */
static function X2Effect_ApplyWeaponDamage MissEffect(X2AbilityTemplate Template)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage Miss;
    local X2AbilityToHitCalc_StandardAim Aim;

    if (Template == none || Template.AbilityTargetEffects.Length > 32
        || (Template.TargetingMethod != none && Template.TargetingMethod.default.ProvidesPath))
        return none;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Aim == none || Aim.bMeleeAttack || Aim.bReactionFire || Aim.bIndirectFire || Aim.bMultiTargetOnly)
        return none;
    Miss = none;
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == none)
            return none;
        if (!Effect.bApplyOnMiss || !Effect.bAppliesDamage)
            continue;
        if (Miss != none || Effect.bApplyOnHit || Effect.Class != class'X2Effect_ApplyWeaponDamage'
            || Effect.ApplyChanceFn != none || Effect.ApplyChance != 0
            || Effect.MinStatContestResult != 0 || Effect.MaxStatContestResult != 0
            || Effect.TargetConditions.Length > 0 || Effect.DamageTypes.Length > 16)
            return none;
        Miss = X2Effect_ApplyWeaponDamage(Effect);
        if (!Miss.bIgnoreBaseDamage || !Miss.bAllowWeaponUpgrade || Miss.DamageTag == ''
            || Miss.bAllowFreeKill || Miss.IsExplosiveDamage()
            || Miss.EffectDamageValue.Damage != 0 || Miss.EffectDamageValue.Spread != 0
            || Miss.EffectDamageValue.Pierce != 0 || Miss.EffectDamageValue.Rupture != 0
            || Miss.EffectDamageValue.PlusOne != 0)
            return none;
    }
    return Miss;
}

/** Ammo and weapon target lists run after the primary effect. An extra
 * miss effect could overwrite LastEffectDamage before submitted listeners run.
 */
static function bool HitOnlyExtras(const out array<X2Effect> Effects)
{
    local X2Effect Effect;

    if (Effects.Length > 32)
        return false;
    foreach Effects(Effect)
    {
        if (Effect == none || Effect.bApplyOnMiss)
            return false;
    }
    return true;
}

/** Resolve the same carried item used by CalculateDamageAmount. SourceAmmo
 * overrides the weapon, so its independent item path cannot inherit the weapon's stock.
 */
static function XComGameState_Item EquippedItem(XComGameStateHistory History,
    XComGameState_Unit Attacker, XComGameState_Ability Ability, X2Effect_ApplyWeaponDamage Miss)
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local X2AmmoTemplate Ammo;
    local WeaponDamageValue Extra;

    if (History == none || Attacker == none || Ability == none || Miss == none
        || Ability.bRemoved || Ability.GetMyTemplate() == none
        || Ability.SourceAmmo.ObjectID != 0 || Ability.SourceWeapon.ObjectID <= 0
        || Ability.OwnerStateObject.ObjectID != Attacker.ObjectID
        || History.GetGameStateForObjectID(Ability.ObjectID) != Ability
        || Attacker.InventoryItems.Find('ObjectID', Ability.SourceWeapon.ObjectID) == INDEX_NONE)
        return none;
    Item = Ability.GetSourceWeapon();
    if (Item == none || Item.bRemoved || Item.ObjectID != Ability.SourceWeapon.ObjectID
        || Item.OwnerStateObject.ObjectID != Attacker.ObjectID || Item.InventorySlot == eInvSlot_Unknown
        || !class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped(Item.InventorySlot)
        || History.GetGameStateForObjectID(Item.ObjectID) != Item)
        return none;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || Weapon.ExtraDamage.Length > 32
        || (Ability.GetMyTemplate().bAllowBonusWeaponEffects && !HitOnlyExtras(Weapon.BonusWeaponEffects)))
        return none;
    if (Ability.GetMyTemplate().bAllowAmmoEffects && Item.HasLoadedAmmo())
    {
        Ammo = X2AmmoTemplate(Item.GetLoadedAmmoTemplate(Ability));
        if (Ammo == none || !HitOnlyExtras(Ammo.TargetEffects))
            return none;
    }
    foreach Weapon.ExtraDamage(Extra)
    {
        if (Extra.Tag == Miss.DamageTag)
            return none;
    }
    return Item;
}

/**
 * These three stock upgrades install a crit modifier already in the native
 * breakdown. Other bonus abilities, including mixed lists, stay unsupported.
 */
private static function bool SightOnly(X2WeaponUpgradeTemplate Upgrade)
{
    if (Upgrade.BonusAbilities.Length == 0)
        return true;
    if (Upgrade.BonusAbilities.Length != 1)
        return false;
    return (Upgrade.DataName == 'CritUpgrade_Bsc' && Upgrade.BonusAbilities[0] == 'LaserSight_Bsc')
        || (Upgrade.DataName == 'CritUpgrade_Adv' && Upgrade.BonusAbilities[0] == 'LaserSight_Adv')
        || (Upgrade.DataName == 'CritUpgrade_Sup' && Upgrade.BonusAbilities[0] == 'LaserSight_Sup');
}

/** Admit a deterministic tagged stock or a harmless companion upgrade.
 * The hit is priced separately, so a second source of damage, free action,
 * execution or bonus ability invalidates this restricted forecast.
 */
private static function bool SimpleUpgrade(X2WeaponUpgradeTemplate Upgrade, name DamageTag)
{
    local WeaponDamageValue Part;

    Part = Upgrade.BonusDamage;
    if (Upgrade.FreeKillFn != none || Upgrade.FreeFireCostFn != none || !SightOnly(Upgrade)
        || Part.Crit != 0 || Part.Spread != 0 || Part.PlusOne != 0 || Part.Rupture != 0
        || Part.Shred != 0 || Part.BonusDamageInfo.Length != 0)
        return false;
    if (Part.Tag == DamageTag)
        return Part.Damage > 0 && Part.Pierce >= 0;
    return Part.Damage == 0 && Part.Pierce == 0;
}

/** Resolve the entire list without populating the live item's template
 * cache. On success a null match means confirmed absence. Do not expose
 * a partial match if a later entry is unresolved or ambiguous. Bind can
 * use minimum damage even when an exact forecast would be unsafe.
 */
private static function bool ResolveInstalled(XComGameState_Item Item, name DamageTag,
    bool bRequireSimple, out X2WeaponUpgradeTemplate Match)
{
    local X2ItemTemplateManager Manager;
    local X2WeaponUpgradeTemplate Upgrade, Candidate;
    local array<name> Names;
    local name UpgradeName;

    Match = none;
    if (Item == none || DamageTag == '')
        return false;
    Names = Item.GetMyWeaponUpgradeTemplateNames();
    if (Names.Length == 0)
        return true;
    if (Names.Length > 32)
        return false;
    Manager = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
    if (Manager == none)
        return false;
    Candidate = none;
    foreach Names(UpgradeName)
    {
        if (UpgradeName == '')
            continue;
        Upgrade = X2WeaponUpgradeTemplate(Manager.FindItemTemplate(UpgradeName));
        if (Upgrade == none || Upgrade.DataName != UpgradeName
            || (bRequireSimple && !SimpleUpgrade(Upgrade, DamageTag)))
            return false;
        if (Upgrade.BonusDamage.Tag != DamageTag)
            continue;
        if (Candidate != none || Upgrade.BonusDamage.Spread < 0
            || Upgrade.BonusDamage.Damage <= Upgrade.BonusDamage.Spread
            || Upgrade.BonusDamage.Pierce < 0 || Upgrade.BonusDamage.Rupture != 0)
            return false;
        Candidate = Upgrade;
    }
    Match = Candidate;
    return true;
}

/** Preserve Bind's conservative minimum-damage lookup. Both absence and
 * uncertainty yield no upgrade and therefore no release credit.
 */
static function X2WeaponUpgradeTemplate InstalledDamage(XComGameState_Item Item, name DamageTag)
{
    local X2WeaponUpgradeTemplate Match;

    if (!ResolveInstalled(Item, DamageTag, false, Match))
        return none;
    return Match;
}

/** Exclude a redirected or resisted event. Never run redirect decisions speculatively. */
static function bool CanAffectSource(XComGameState_Unit Enemy, X2Effect_ApplyWeaponDamage Miss,
    X2WeaponUpgradeTemplate Upgrade)
{
    local name DamageType, Redirector;
    local array<name> Redirectors;

    if (Enemy == none || Miss == none || Upgrade == none)
        return false;
    Redirectors = class'X2AbilityTemplateManager'.default.AffectingEffectRedirectors;
    if (Redirectors.Length > 32)
        return false;
    foreach Redirectors(Redirector)
    {
        if (Enemy.GetUnitAffectedByEffectState(Redirector) != none)
            return false;
    }
    foreach Miss.DamageTypes(DamageType)
    {
        if (Enemy.IsImmuneToDamage(DamageType))
            return false;
    }
    return !Enemy.IsImmuneToDamage(Upgrade.BonusDamage.DamageType);
}

/** Resolve the supplied effect back to the equipped StandardShot weapon.
 * The precise model excludes alternate ammo, additional weapon events
 * and built-in damage on the miss effect, even if a stock is present.
 */
private static function XComGameState_Item StockItem(XComGameStateHistory History, XComGameState_Unit Attacker,
    XComGameState_Ability Ability, X2Effect_ApplyWeaponDamage Miss, optional bool bStationarySniper)
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;

    if (Ability == none || Miss == none || (Ability.GetMyTemplateName() != 'StandardShot'
        && (!bStationarySniper || Ability.GetMyTemplateName() != 'SniperStandardFire'))
        || MissEffect(Ability.GetMyTemplate()) != Miss || Miss.DamageTag != 'Miss'
        || Miss.EffectDamageValue.Crit != 0 || Miss.EffectDamageValue.Shred != 0
        || Miss.EffectDamageValue.BonusDamageInfo.Length != 0)
        return none;
    Item = EquippedItem(History, Attacker, Ability, Miss);
    if (Item == none || Item.HasLoadedAmmo())
        return none;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || Weapon.BonusWeaponEffects.Length != 0 || Weapon.ExtraDamage.Length != 0)
        return none;
    return Item;
}

/** Resolve the weapon and all installed names once per action. A valid
 * item with no matching stock proves a harmless miss. A null item means
 * unavailable evidence. The caller checks frame and immunity per target.
 */
static function XComGameState_Item StockSource(XComGameStateHistory History, XComGameState_Unit Attacker,
    XComGameState_Ability Ability, X2Effect_ApplyWeaponDamage Miss, out X2WeaponUpgradeTemplate Stock,
    optional bool bStationarySniper)
{
    local XComGameState_Item Item;

    Stock = none;
    Item = StockItem(History, Attacker, Ability, Miss, bStationarySniper);
    if (Item == none)
        return none;
    if (!ResolveInstalled(Item, Miss.DamageTag, true, Stock))
        return none;
    return Item;
}

/** Confirm a StandardShot miss against the equipped instance in the same
 * history frame. The caller still verifies ordinary hit, stable effects,
 * target legality and shooter piercing. Read the returned stock's raw
 * Damage and Pierce only on success. A null stock on true means zero,
 * whereas a false return must not be used to price even a harmless miss.
 */
static function bool ReadStock(XComGameState_Unit Attacker, XComGameState_Unit Enemy,
    XComGameState_Ability Ability, X2Effect_ApplyWeaponDamage Miss, out X2WeaponUpgradeTemplate Stock)
{
    local XComGameStateHistory History;
    local XComGameState Frame;
    local X2WeaponUpgradeTemplate Match;
    local int HistoryIndex;

    Stock = none;
    History = `XCOMHISTORY;
    if (History == none || Attacker == none || Enemy == none
        || Attacker.bRemoved || Enemy.bRemoved || Enemy.GetRupturedValue() != 0)
        return false;
    HistoryIndex = History.GetCurrentHistoryIndex();
    if (HistoryIndex < 0)
        return false;
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (Frame == none || History.GetGameStateForObjectID(Attacker.ObjectID) != Attacker
        || History.GetGameStateForObjectID(Enemy.ObjectID) != Enemy)
        return false;
    if (StockSource(History, Attacker, Ability, Miss, Match) == none)
        return false;
    if ((Match != none && !CanAffectSource(Enemy, Miss, Match))
        || History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex
        || History.GetGameStateFromHistory(HistoryIndex) != Frame)
        return false;
    Stock = Match;
    return true;
}

/** Estimate LastEffectDamage for the minimum positive miss roll. The engine
 * caps mitigation before absorbing shields. The one-point floor does not
 * protect any HP damage from a shield. No extra damage from a previous hit.
 */
static function float PostShieldDamage(int Minimum, float Armor, float Pierce, float Shield)
{
    local float Mitigation;

    if (Minimum <= 0 || Armor < 0.0 || Pierce < 0.0 || Shield < 0.0)
        return 0.0;
    Mitigation = FMin(float(Minimum - 1), FMax(0.0, Armor - Pierce));
    return FMax(0.0, float(Minimum) - Shield - Mitigation);
}

/** Return only the miss percentage whose supported damage reaches the active threshold.
 * Armor and piercing are independent of the hit effect. Verify the observation epoch again
 * after reading the item and immunities, before adding any probability to the ranking.
 */
static function int QualifiedShare(XComGameState_Unit Attacker, XComGameState_Unit Enemy,
    XComGameState_Ability Ability, const out ShotBreakdown Breakdown, int HitChance,
    int Threshold, float Armor, float Shield)
{
    local XComGameStateHistory History;
    local XComGameState Frame;
    local X2Effect_ApplyWeaponDamage Miss;
    local XComGameState_Item Item;
    local X2WeaponUpgradeTemplate Upgrade;
    local int Chance, HistoryIndex;
    local float Pierce, Damage;

    Chance = MissShare(Breakdown, HitChance);
    History = `XCOMHISTORY;
    if (Chance <= 0 || History == none || Threshold <= 0 || Attacker == none
        || Enemy == none || Ability == none || Armor < 0.0 || Shield < 0.0)
        return 0;
    HistoryIndex = History.GetCurrentHistoryIndex();
    if (HistoryIndex < 0)
        return 0;
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (Frame == none || History.GetGameStateForObjectID(Attacker.ObjectID) != Attacker
        || History.GetGameStateForObjectID(Enemy.ObjectID) != Enemy)
        return 0;
    Miss = MissEffect(Ability.GetMyTemplate());
    Item = EquippedItem(History, Attacker, Ability, Miss);
    if (Item == none)
        return 0;
    Upgrade = InstalledDamage(Item, Miss.DamageTag);
    if (!CanAffectSource(Enemy, Miss, Upgrade))
        return 0;
    Pierce = float(Upgrade.BonusDamage.Pierce) + float(int(Attacker.GetCurrentStat(eStat_ArmorPiercing)));
    if (Miss.bIgnoreArmor)
        Armor = 0.0;
    if (Miss.bBypassShields)
        Shield = 0.0;
    Damage = PostShieldDamage(Upgrade.BonusDamage.Damage - Upgrade.BonusDamage.Spread, Armor, Pierce, Shield);
    if (Damage < float(Threshold) || History != `XCOMHISTORY
        || History.GetCurrentHistoryIndex() != HistoryIndex || History.GetGameStateFromHistory(HistoryIndex) != Frame)
        return 0;
    return Chance;
}
