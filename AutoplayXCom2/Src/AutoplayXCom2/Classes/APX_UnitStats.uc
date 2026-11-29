/**
 * Read current, authorized tactical unit facts for program #120.
 * No weighting, ability readiness, targeting, game-state mutation or caching.
 * All outputs are stock scalar arrays; no cross-class custom struct dependency.
 */
class APX_UnitStats extends Object
    dependson(X2TacticalGameRulesetDataStructures);

/** Stable positions in both output arrays. Keep in order for future consumers. */
const FactHP = 0;
const FactMaxHP = 1;
const FactShieldHP = 2;
const FactArmor = 3;
const FactOffense = 4;
const FactDefense = 5;
const FactMobility = 6;
const FactCount = 7;

const FactUnknown = 0;
const FactKnown = 1;

/** Row status distinguishes unresolved, loaded, and verified empty slots. */
const EquipmentUnknown = 0;
const EquipmentPresent = 1;
const EquipmentAbsent = 2;

/** Stable per-row numeric fields; nominal template values, not effective unit stats. */
const EquipmentDamage = 0;
const EquipmentSpread = 1;
const EquipmentPlusOne = 2;
const EquipmentCritDamage = 3;
const EquipmentPierce = 4;
const EquipmentShred = 5;
const EquipmentRupture = 6;
const EquipmentAim = 7;
const EquipmentCritChance = 8;
const EquipmentRange = 9;
const EquipmentRadius = 10;
const EquipmentUpgradeCount = 11;
const EquipmentUpgradeAim = 12;
const EquipmentUpgradeCrit = 13;
const EquipmentUpgradeDamage = 14;
const EquipmentArmorHP = 15;
const EquipmentArmorMitigation = 16;
const EquipmentArmorDefense = 17;
const EquipmentArmorMobility = 18;
const EquipmentFactCount = 19;

/** Ability row facts; statuses use unknown=0, present/known=1, absent=2. */
const AbilityPresence = 0;
const AbilitySourceStatus = 1;
const AbilityTargetFlags = 2;
const AbilityShooterFlags = 3;
const AbilityEffectScanStatus = 4;
const AbilityAreaStatus = 5;
const AbilityInputStatus = 6;
const AbilityUnknownEffectCount = 7;
const AbilityTemplateStatus = 8;
const AbilityFactCount = 9;

/** Independent nominal field metadata; status 0 unknown, 1 known, 2 absent. */
const PoisonWorldEffect = 0;
const PoisonCylinder = 1;
const PoisonThrowMeters = 2;
const PoisonRadiusMeters = 3;
const PoisonHeightMeters = 4;
const PoisonFieldTurns = 5;
const PoisonStatusTurns = 6;
const PoisonGroundOnly = 7;
const PoisonDeclaredRadiusMeters = 8;
const PoisonUsesWeaponRadius = 9;
const PoisonWeaponRangeTiles = 10;
const PoisonWeaponRadiusMeters = 11;
const PoisonSource = 12;
const PoisonFactCount = 13;

/**
 * Classify a scalar independently of the unit's name or ID. Zero is known.
 * Negative offense/defense modifiers are legitimate; negative HP/shield/
 * armor/mobility are not usable. Unavailable or NaN values are unknown.
 */
private static function int FactStatus(float Value, bool bAvailable, bool bSigned)
{
    if (!bAvailable || Value != Value)
        return 0;
    if (!bSigned && Value < 0.0)
        return 0;
    return 1;
}

/** Clear both arrays on entry and on a rejected or superseded snapshot. */
private static function ResetFacts(out array<float> Values, out array<int> Status)
{
    local int Index;

    Values.Length = FactCount;
    Status.Length = FactCount;
    for (Index = 0; Index < FactCount; ++Index)
    {
        Values[Index] = 0.0;
        Status[Index] = FactUnknown;
    }
}

/** Record a known scalar or an explicit unknown; do not use zero as a sentinel. */
private static function StoreFact(out array<float> Values, out array<int> Status,
    int Index, float Value, bool bAvailable, bool bSigned)
{
    Status[Index] = FactStatus(Value, bAvailable, bSigned);
    Values[Index] = 0.0;
    if (Status[Index] == FactKnown)
        Values[Index] = Value;
}

/** Reject an old index, another history instance, or missing tactical services. */
private static function bool IsCurrentSnapshot(XComGameStateHistory History, int HistoryIndex)
{
    return History != none && History == `XCOMHISTORY && HistoryIndex >= 0
        && History.GetCurrentHistoryIndex() == HistoryIndex
        && `TACTICALRULES != none && `XWORLD != none;
}

/**
 * The observer must be controlled by the local XCOM player. Own units need
 * the same controller; hostile units must pass the existing full-intel or
 * normal player-visibility policy. Never authorize a unit by its template name.
 */
private static function bool IsAuthorizedSubject(XComGameState_Unit Observer,
    XComGameState_Unit Subject)
{
    local array<StateObjectReference> KnownEnemies;
    local int LocalPlayerID;

    if (`TACTICALRULES == none || Observer == none || Subject == none
        || Observer.GetMyTemplate() == none || Subject.GetMyTemplate() == none
        || Observer.GetMyTemplate().bIsCosmetic || Subject.GetMyTemplate().bIsCosmetic
        || Observer.bRemoved || Observer.bRemovedFromPlay
        || Subject.bRemoved || Subject.bRemovedFromPlay
        || Observer.IsCivilian() || Subject.IsCivilian()
        || Observer.GetTeam() != eTeam_XCom)
        return false;
    LocalPlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    if (LocalPlayerID <= 0 || Observer.GetAssociatedPlayerID() != LocalPlayerID)
        return false;
    if (Subject.GetAssociatedPlayerID() == LocalPlayerID
        && Subject.GetTeam() == eTeam_XCom)
        return true;
    if (!Observer.IsEnemyUnit(Subject) || !Subject.IsAlive()
        || Subject.IsIncapacitated())
        return false;

    // Reuse the existing policy rather than creating another visibility bypass.
    class'APX_FullIntel'.static.GetKnownEnemies(Observer, KnownEnemies);
    return KnownEnemies.Find('ObjectID', Subject.ObjectID) != INDEX_NONE;
}

/**
 * Read the native UI/UnitFlag armor total in damage points. Stock WOTC
 * adds installed bonus-armor effects to current ArmorMitigation and subtracts
 * Shredded. Preflight every effect reference because the stock getter assumes
 * it can resolve them. Incomplete evidence leaves armor unknown, not zero.
 * No damage roll or hypothetical target is needed.
 */
private static function float ReadArmor(XComGameStateHistory History, int HistoryIndex,
    XComGameState_Unit Subject)
{
    local StateObjectReference EffectRef;
    local XComGameState_Effect EffectState;
    local float Armor;
    if (!IsCurrentSnapshot(History, HistoryIndex) || Subject == none
        || Subject.AffectedByEffects.Length > 128)
        return -1.0;
    foreach Subject.AffectedByEffects(EffectRef)
    {
        if (EffectRef.ObjectID <= 0)
            return -1.0;
        EffectState = XComGameState_Effect(History.GetGameStateForObjectID(
            EffectRef.ObjectID, eReturnType_Reference, HistoryIndex));
        if (EffectState == none || EffectState.bRemoved || EffectState.GetX2Effect() == none)
            return -1.0;
    }
    Armor = Subject.GetArmorMitigationForUnitFlag();
    if (FactStatus(Armor, IsCurrentSnapshot(History, HistoryIndex), false) != FactKnown)
        return -1.0;
    return Armor;
}

/**
 * Populate one already authorized snapshot. Use native current values (not
 * template base stats); MaxHP uses the native calculated maximum. Offense
 * and defense are stat points, not a complete shot probability. Mobility is
 * the native movement stat, not a count of remaining AP or reachable tiles.
 */
private static function PopulateFacts(XComGameStateHistory History, int HistoryIndex,
    XComGameState_Unit Subject, out array<float> Values, out array<int> Status)
{
    local float Armor;
    // Negative is an internal armor-only failure sentinel; public output
    // always uses an independent status, including a real known zero.
    Armor = ReadArmor(History, HistoryIndex, Subject);
    if (!IsCurrentSnapshot(History, HistoryIndex))
        return;
    StoreFact(Values, Status, FactHP, Subject.GetCurrentStat(eStat_HP), true, false);
    StoreFact(Values, Status, FactMaxHP, Subject.GetMaxStat(eStat_HP), true, false);
    StoreFact(Values, Status, FactShieldHP, Subject.GetCurrentStat(eStat_ShieldHP), true, false);
    StoreFact(Values, Status, FactArmor, Armor, Armor >= 0.0, false);
    StoreFact(Values, Status, FactOffense, Subject.GetCurrentStat(eStat_Offense), true, true);
    StoreFact(Values, Status, FactDefense, Subject.GetCurrentStat(eStat_Defense), true, true);
    StoreFact(Values, Status, FactMobility, Subject.GetCurrentStat(eStat_Mobility), true, false);
}

/**
 * Public entry: resolve observer/subject IDs as references at one CURRENT
 * history index, authorize before reading stats and verify the same snapshot
 * afterwards. A true return means the snapshot was authorized/current; each
 * slot may still be unknown. False always returns seven unknown slots.
 * IDs only locate objects; no values are keyed by identity or template.
 * Call once per subject per decision; do not reuse across a history change.
 */
static function bool ReadUnitStats(XComGameStateHistory History, int HistoryIndex,
    int ObserverID, int SubjectID, out array<float> Values, out array<int> Status)
{
    local XComGameState_Unit Subject;

    ResetFacts(Values, Status);
    Subject = ResolveAuthorizedSubject(History, HistoryIndex, ObserverID, SubjectID);
    if (Subject == none)
        return false;

    PopulateFacts(History, HistoryIndex, Subject, Values, Status);
    if (!IsCurrentSnapshot(History, HistoryIndex))
    {
        ResetFacts(Values, Status);
        return false;
    }
    return true;
}


/** Resolve and authorize both readers using the same current reference snapshot. */
private static function XComGameState_Unit ResolveAuthorizedSubject(
    XComGameStateHistory History, int HistoryIndex, int ObserverID, int SubjectID)
{
    local XComGameState_Unit Observer, Subject;

    if (!IsCurrentSnapshot(History, HistoryIndex) || ObserverID <= 0 || SubjectID <= 0)
        return none;
    Observer = XComGameState_Unit(History.GetGameStateForObjectID(
        ObserverID, eReturnType_Reference, HistoryIndex));
    Subject = XComGameState_Unit(History.GetGameStateForObjectID(
        SubjectID, eReturnType_Reference, HistoryIndex));
    if (!IsAuthorizedSubject(Observer, Subject) || !IsCurrentSnapshot(History, HistoryIndex))
        return none;
    return Subject;
}

/** Clear all parallel row arrays and flattened numeric arrays. */
private static function ResetEquipment(out array<int> ItemIDs, out array<EInventorySlot> Slots,
    out array<int> Presence, out array<name> Categories,
    out array<float> Values, out array<int> Status)
{
    ItemIDs.Length = 0;
    Slots.Length = 0;
    Presence.Length = 0;
    Categories.Length = 0;
    Values.Length = 0;
    Status.Length = 0;
}

/** Append one row with unknown numeric fields; return its flattened start index. */
private static function int AppendEquipmentRow(int ItemID, EInventorySlot Slot, int RowStatus,
    name Category, out array<int> ItemIDs, out array<EInventorySlot> Slots,
    out array<int> Presence, out array<name> Categories,
    out array<float> Values, out array<int> Status)
{
    local int Start;

    Start = Values.Length;
    ItemIDs.AddItem(ItemID);
    Slots.AddItem(Slot);
    Presence.AddItem(RowStatus);
    Categories.AddItem(Category);
    Values.Length = Start + EquipmentFactCount;
    Status.Length = Start + EquipmentFactCount;
    return Start;
}

/** Classify actual inventory slots: 0 unknown, 1 equipped, 2 excluded cargo. */
private static function int EquipmentSlotKind(EInventorySlot Slot)
{
    if (Slot == eInvSlot_Unknown)
        return 0;
    if (Slot == eInvSlot_Mission || Slot == eInvSlot_Backpack || Slot == eInvSlot_Loot)
        return 2;
    if (Slot == eInvSlot_Armor || Slot == eInvSlot_PrimaryWeapon
        || Slot == eInvSlot_SecondaryWeapon || Slot == eInvSlot_HeavyWeapon
        || Slot == eInvSlot_Utility || Slot == eInvSlot_GrenadePocket
        || Slot == eInvSlot_CombatSim || Slot == eInvSlot_AmmoPocket
        || Slot == eInvSlot_TertiaryWeapon || Slot == eInvSlot_QuaternaryWeapon
        || Slot == eInvSlot_QuinaryWeapon || Slot == eInvSlot_SenaryWeapon
        || Slot == eInvSlot_SeptenaryWeapon)
        return 1;
    return 0;
}

/**
 * Read names of installed upgrades, without the native item cache-populating
 * GetMyWeaponUpgradeTemplates or upgrade callbacks. Raw sums are nominal
 * metadata (BonusDamage can be miss damage), never effective shot damage.
 * An unresolved installed name leaves the entire aggregate unknown.
 */
private static function ReadUpgradeFacts(XComGameState_Item Item, int Start,
    out array<float> Values, out array<int> Status)
{
    local array<name> UpgradeNames;
    local name UpgradeName;
    local X2ItemTemplateManager Manager;
    local X2WeaponUpgradeTemplate Upgrade;
    local int Count, Aim, Crit, Damage;

    UpgradeNames = Item.GetMyWeaponUpgradeTemplateNames();
    if (UpgradeNames.Length > 32)
        return;
    Manager = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
    Count = 0;
    Aim = 0;
    Crit = 0;
    Damage = 0;
    foreach UpgradeNames(UpgradeName)
    {
        if (UpgradeName == '')
            continue;
        if (Manager == none)
            return;
        Upgrade = X2WeaponUpgradeTemplate(Manager.FindItemTemplate(UpgradeName));
        if (Upgrade == none)
            return;
        Count += 1;
        Aim += Upgrade.AimBonus;
        Crit += Upgrade.CritBonus;
        Damage += Upgrade.BonusDamage.Damage;
    }
    StoreFact(Values, Status, Start + EquipmentUpgradeCount, float(Count), true, false);
    StoreFact(Values, Status, Start + EquipmentUpgradeAim, float(Aim), true, true);
    StoreFact(Values, Status, Start + EquipmentUpgradeCrit, float(Crit), true, true);
    StoreFact(Values, Status, Start + EquipmentUpgradeDamage, float(Damage), true, true);
}

/** Loaded base weapon metadata, including grenade templates; no target or roll. */
private static function ReadWeaponFacts(XComGameState_Item Item, X2WeaponTemplate Weapon,
    int Start, out array<float> Values, out array<int> Status)
{
    StoreFact(Values, Status, Start + EquipmentDamage, float(Weapon.BaseDamage.Damage), true, false);
    StoreFact(Values, Status, Start + EquipmentSpread, float(Weapon.BaseDamage.Spread), true, false);
    StoreFact(Values, Status, Start + EquipmentPlusOne, float(Weapon.BaseDamage.PlusOne),
        Weapon.BaseDamage.PlusOne >= 0 && Weapon.BaseDamage.PlusOne <= 100, false);
    StoreFact(Values, Status, Start + EquipmentCritDamage, float(Weapon.BaseDamage.Crit), true, false);
    StoreFact(Values, Status, Start + EquipmentPierce, float(Weapon.BaseDamage.Pierce), true, false);
    StoreFact(Values, Status, Start + EquipmentShred, float(Weapon.BaseDamage.Shred), true, false);
    StoreFact(Values, Status, Start + EquipmentRupture, float(Weapon.BaseDamage.Rupture), true, false);
    StoreFact(Values, Status, Start + EquipmentAim, float(Weapon.Aim), true, true);
    StoreFact(Values, Status, Start + EquipmentCritChance, float(Weapon.CritChance), true, true);
    StoreFact(Values, Status, Start + EquipmentRange, float(Weapon.iRange), Weapon.iRange >= -1, true);
    StoreFact(Values, Status, Start + EquipmentRadius, float(Weapon.iRadius), true, false);
    ReadUpgradeFacts(Item, Start, Values, Status);
}

/**
 * Sum only unconditional declared armor UI markups for one stat. Do not
 * execute display delegates or infer a missing declaration as zero.
 * These are item metadata, NOT additional effective armor or HP.
 */
private static function ReadDeclaredArmorMarkup(X2ArmorTemplate Armor, ECharStatType Stat,
    int Index, out array<float> Values, out array<int> Status)
{
    local int MarkupIndex;
    local float Total;
    local bool bFound;
    local delegate<X2StrategyGameRulesetDataStructures.SpecialRequirementsDelegate> DisplayFn;

    if (Armor.UIStatMarkups.Length > 64)
        return;
    Total = 0.0;
    bFound = false;
    for (MarkupIndex = 0; MarkupIndex < Armor.UIStatMarkups.Length; ++MarkupIndex)
    {
        if (Armor.UIStatMarkups[MarkupIndex].StatType != Stat)
            continue;
        DisplayFn = Armor.UIStatMarkups[MarkupIndex].ShouldStatDisplayFn;
        if (DisplayFn != none)
            return;
        Total += float(Armor.UIStatMarkups[MarkupIndex].StatModifier);
        bFound = true;
    }
    StoreFact(Values, Status, Index, Total, bFound, true);
}

/** Read one actual inventory reference. False means slot completeness is unknown. */
private static function bool ReadEquipmentItem(XComGameStateHistory History, int HistoryIndex,
    int SubjectID, int ItemID, out array<int> ItemIDs, out array<EInventorySlot> Slots,
    out array<int> Presence, out array<name> Categories,
    out array<float> Values, out array<int> Status)
{
    local XComGameState_Item Item;
    local X2ItemTemplate Template;
    local X2WeaponTemplate Weapon;
    local X2ArmorTemplate Armor;
    local int Kind, Start;

    Item = none;
    if (ItemID > 0)
        Item = XComGameState_Item(History.GetGameStateForObjectID(
            ItemID, eReturnType_Reference, HistoryIndex));
    if (Item == none || Item.bRemoved || Item.OwnerStateObject.ObjectID != SubjectID)
    {
        AppendEquipmentRow(ItemID, eInvSlot_Unknown, EquipmentUnknown, '',
            ItemIDs, Slots, Presence, Categories, Values, Status);
        return false;
    }
    Kind = EquipmentSlotKind(Item.InventorySlot);
    if (Kind == 2)
        return true;
    if (Kind == 0)
    {
        AppendEquipmentRow(ItemID, eInvSlot_Unknown, EquipmentUnknown, '',
            ItemIDs, Slots, Presence, Categories, Values, Status);
        return false;
    }
    Template = Item.GetMyTemplate();
    if (!IsCurrentSnapshot(History, HistoryIndex))
        return false;
    if (Template == none)
    {
        AppendEquipmentRow(ItemID, Item.InventorySlot, EquipmentUnknown, '',
            ItemIDs, Slots, Presence, Categories, Values, Status);
        return true;
    }
    Start = AppendEquipmentRow(ItemID, Item.InventorySlot, EquipmentPresent, Template.ItemCat,
        ItemIDs, Slots, Presence, Categories, Values, Status);
    Weapon = X2WeaponTemplate(Template);
    if (Weapon != none)
        ReadWeaponFacts(Item, Weapon, Start, Values, Status);
    Armor = X2ArmorTemplate(Template);
    if (Armor != none)
    {
        ReadDeclaredArmorMarkup(Armor, eStat_HP, Start + EquipmentArmorHP, Values, Status);
        ReadDeclaredArmorMarkup(Armor, eStat_ArmorMitigation, Start + EquipmentArmorMitigation, Values, Status);
        ReadDeclaredArmorMarkup(Armor, eStat_Defense, Start + EquipmentArmorDefense, Values, Status);
        ReadDeclaredArmorMarkup(Armor, eStat_Mobility, Start + EquipmentArmorMobility, Values, Status);
    }
    return true;
}

/** Emit an explicit empty core slot only after every inventory slot was resolved. */
private static function EnsureEquipmentSlot(EInventorySlot Slot, bool bComplete,
    out array<int> ItemIDs, out array<EInventorySlot> Slots, out array<int> Presence,
    out array<name> Categories, out array<float> Values, out array<int> Status)
{
    local int RowStatus;

    if (Slots.Find(Slot) != INDEX_NONE)
        return;
    RowStatus = EquipmentUnknown;
    if (bComplete)
        RowStatus = EquipmentAbsent;
    AppendEquipmentRow(0, Slot, RowStatus, '', ItemIDs, Slots, Presence, Categories, Values, Status);
}

/**
 * Read equipped item facts for the same authorized snapshot as ReadUnitStats.
 * Slots carries the native EInventorySlot enum, not cast integers.
 * Four row arrays share an index; Values/Status contain EquipmentFactCount
 * scalars per row. Unknown=0, present=1, absent=2 for Presence; numeric
 * Status retains FactKnown/FactUnknown. Identity is solely for locating items.
 * No capacity/remaining ammo, charges, readiness or ranking is read.
 * Bounds: at most 64 inventory refs plus four explicit core-slot placeholders.
 * False clears every output; true may contain unknown rows or numeric fields.
 */
static function bool ReadUnitEquipment(XComGameStateHistory History, int HistoryIndex,
    int ObserverID, int SubjectID, out array<int> ItemIDs, out array<EInventorySlot> Slots,
    out array<int> Presence, out array<name> Categories,
    out array<float> Values, out array<int> Status)
{
    local XComGameState_Unit Subject;
    local StateObjectReference ItemRef;
    local array<int> Seen;
    local bool bComplete;

    ResetEquipment(ItemIDs, Slots, Presence, Categories, Values, Status);
    Subject = ResolveAuthorizedSubject(History, HistoryIndex, ObserverID, SubjectID);
    if (Subject == none || Subject.InventoryItems.Length > 64)
        return false;
    bComplete = true;
    foreach Subject.InventoryItems(ItemRef)
    {
        if (!IsCurrentSnapshot(History, HistoryIndex))
        {
            ResetEquipment(ItemIDs, Slots, Presence, Categories, Values, Status);
            return false;
        }
        if (Seen.Find(ItemRef.ObjectID) != INDEX_NONE)
        {
            bComplete = false;
            continue;
        }
        Seen.AddItem(ItemRef.ObjectID);
        if (!ReadEquipmentItem(History, HistoryIndex, SubjectID, ItemRef.ObjectID,
            ItemIDs, Slots, Presence, Categories, Values, Status))
            bComplete = false;
    }
    if (!IsCurrentSnapshot(History, HistoryIndex))
    {
        ResetEquipment(ItemIDs, Slots, Presence, Categories, Values, Status);
        return false;
    }
    EnsureEquipmentSlot(eInvSlot_PrimaryWeapon, bComplete, ItemIDs, Slots, Presence, Categories, Values, Status);
    EnsureEquipmentSlot(eInvSlot_SecondaryWeapon, bComplete, ItemIDs, Slots, Presence, Categories, Values, Status);
    EnsureEquipmentSlot(eInvSlot_Armor, bComplete, ItemIDs, Slots, Presence, Categories, Values, Status);
    EnsureEquipmentSlot(eInvSlot_Utility, bComplete, ItemIDs, Slots, Presence, Categories, Values, Status);
    return true;
}


/** Clear the entire ability snapshot, including the separate unsupported-effect ledger. */
private static function ResetAbilityFacts(out array<int> AbilityIDs,
    out array<name> TemplateNames, out array<int> SourceItemIDs,
    out array<name> AreaStyles, out array<int> Facts,
    out array<int> UnknownAbilityIDs, out array<name> UnknownScopes,
    out array<name> UnknownClasses)
{
    AbilityIDs.Length = 0;
    TemplateNames.Length = 0;
    SourceItemIDs.Length = 0;
    AreaStyles.Length = 0;
    Facts.Length = 0;
    UnknownAbilityIDs.Length = 0;
    UnknownScopes.Length = 0;
    UnknownClasses.Length = 0;
}

/** Add a row with zero/unknown placeholders; return its fact offset. */
private static function int AppendAbilityRow(int AbilityID,
    out array<int> AbilityIDs, out array<name> TemplateNames,
    out array<int> SourceItemIDs, out array<name> AreaStyles, out array<int> Facts)
{
    local int Start;

    Start = Facts.Length;
    AbilityIDs.AddItem(AbilityID);
    TemplateNames.AddItem('');
    SourceItemIDs.AddItem(0);
    AreaStyles.AddItem('');
    Facts.Length = Start + AbilityFactCount;
    return Start;
}

/**
 * Verify the native installed SourceWeapon reference against current equipment.
 * SourceWeapon can be a utility item; do not infer a source from a template name
 * or read SourceAmmo, current ammunition, charges or availability.
 * An explicit equipped source remains known even without a loaded template.
 * Zero without a loaded template or with a declared default slot is unresolved.
 */
private static function ReadAbilitySource(XComGameStateHistory History, int HistoryIndex,
    XComGameState_Unit Subject, XComGameState_Ability Ability, X2AbilityTemplate Template,
    int Row, int Start, out array<int> SourceItemIDs, out array<int> Facts)
{
    local int ItemID;
    local XComGameState_Item Item;

    ItemID = Ability.SourceWeapon.ObjectID;
    if (ItemID == 0)
    {
        if (Template != none && Template.DefaultSourceItemSlot == eInvSlot_Unknown)
            Facts[Start + AbilitySourceStatus] = EquipmentAbsent;
        return;
    }
    if (ItemID < 0 || Subject.InventoryItems.Length > 64
        || Subject.InventoryItems.Find('ObjectID', ItemID) == INDEX_NONE)
        return;
    Item = XComGameState_Item(History.GetGameStateForObjectID(
        ItemID, eReturnType_Reference, HistoryIndex));
    if (Item == none || Item.bRemoved || Item.OwnerStateObject.ObjectID != Subject.ObjectID
        || EquipmentSlotKind(Item.InventorySlot) != 1)
        return;
    SourceItemIDs[Row] = ItemID;
    Facts[Start + AbilitySourceStatus] = EquipmentPresent;
}

/**
 * Inspect a bounded list of loaded effect objects. Existing class-based
 * capability bits describe supported mechanisms, not activation or targets.
 * Unsupported effects are recorded separately by class and application scope.
 * Missing entries, excessive list size or ledger truncation mark the scan
 * incomplete. The unknown count counts visited unsupported/null entries.
 */
private static function int ScanAbilityEffects(array<X2Effect> Effects, int AbilityID,
    name Scope, int Start, out array<int> Facts, out array<int> UnknownAbilityIDs,
    out array<name> UnknownScopes, out array<name> UnknownClasses)
{
    local X2Effect Effect;
    local int Flags, EffectFlags;
    local name EffectClass;

    Flags = 0;
    if (Effects.Length > 32)
    {
        Facts[Start + AbilityEffectScanStatus] = FactUnknown;
        return Flags;
    }
    foreach Effects(Effect)
    {
        EffectFlags = class'APX_EnemyKnowledge'.static.EffectCapabilities(Effect);
        Flags = Flags | EffectFlags;
        if (EffectFlags != 0)
            continue;
        Facts[Start + AbilityUnknownEffectCount] += 1;
        EffectClass = '';
        if (Effect == none)
            Facts[Start + AbilityEffectScanStatus] = FactUnknown;
        if (Effect != none)
            EffectClass = Effect.Class.Name;
        if (UnknownAbilityIDs.Length >= 256)
        {
            Facts[Start + AbilityEffectScanStatus] = FactUnknown;
            continue;
        }
        UnknownAbilityIDs.AddItem(AbilityID);
        UnknownScopes.AddItem(Scope);
        UnknownClasses.AddItem(EffectClass);
    }
    return Flags;
}

/**
 * Classify input metadata without treating missing trigger entries as absence.
 * Keep the existing 16-entry scan budget. A positive proof within a bounded
 * list wins over a null entry, irrespective of entry order.
 */
private static function int ReadAbilityInputStatus(X2AbilityTemplate Template)
{
    local X2AbilityTrigger Trigger;
    local bool bIncomplete;

    if (Template == none || Template.AbilityTriggers.Length > 16)
        return EquipmentUnknown;
    bIncomplete = false;
    foreach Template.AbilityTriggers(Trigger)
    {
        if (Trigger == none)
            bIncomplete = true;
        if (X2AbilityTrigger_PlayerInput(Trigger) != none)
            return EquipmentPresent;
    }
    if (bIncomplete)
        return EquipmentUnknown;
    return EquipmentAbsent;
}

/** Read the actual loaded template; keep shooter effects distinct from target effects. */
private static function PopulateAbilityFacts(X2AbilityTemplate Template, int AbilityID,
    int Row, int Start, out array<name> TemplateNames, out array<name> AreaStyles,
    out array<int> Facts, out array<int> UnknownAbilityIDs,
    out array<name> UnknownScopes, out array<name> UnknownClasses)
{
    local int AreaFlags, TargetFlags, MultiFlags;

    TemplateNames[Row] = Template.DataName;
    Facts[Start + AbilityTemplateStatus] = FactKnown;
    Facts[Start + AbilityEffectScanStatus] = FactKnown;
    AreaFlags = class'APX_EnemyKnowledge'.static.AreaStyleCapability(Template.AbilityMultiTargetStyle);
    if (Template.AbilityMultiTargetStyle == none)
        Facts[Start + AbilityAreaStatus] = EquipmentAbsent;
    if (Template.AbilityMultiTargetStyle != none)
    {
        AreaStyles[Row] = Template.AbilityMultiTargetStyle.Class.Name;
        if (AreaFlags != 0)
            Facts[Start + AbilityAreaStatus] = EquipmentPresent;
    }
    Facts[Start + AbilityInputStatus] = ReadAbilityInputStatus(Template);
    TargetFlags = ScanAbilityEffects(Template.AbilityTargetEffects, AbilityID, 'target',
        Start, Facts, UnknownAbilityIDs, UnknownScopes, UnknownClasses);
    MultiFlags = ScanAbilityEffects(Template.AbilityMultiTargetEffects, AbilityID, 'multi',
        Start, Facts, UnknownAbilityIDs, UnknownScopes, UnknownClasses);
    Facts[Start + AbilityTargetFlags] = TargetFlags | MultiFlags | AreaFlags;
    Facts[Start + AbilityShooterFlags] = ScanAbilityEffects(Template.AbilityShooterEffects,
        AbilityID, 'shooter', Start, Facts, UnknownAbilityIDs, UnknownScopes, UnknownClasses);
}

/** Resolve one installed ability by current reference and owner, never by its name. */
private static function ReadInstalledAbility(XComGameStateHistory History, int HistoryIndex,
    XComGameState_Unit Subject, int AbilityID, out array<int> AbilityIDs,
    out array<name> TemplateNames, out array<int> SourceItemIDs,
    out array<name> AreaStyles, out array<int> Facts, out array<int> UnknownAbilityIDs,
    out array<name> UnknownScopes, out array<name> UnknownClasses)
{
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local int Start, Row;

    Row = AbilityIDs.Length;
    Start = AppendAbilityRow(AbilityID, AbilityIDs, TemplateNames, SourceItemIDs, AreaStyles, Facts);
    if (AbilityID <= 0)
        return;
    Ability = XComGameState_Ability(History.GetGameStateForObjectID(
        AbilityID, eReturnType_Reference, HistoryIndex));
    if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Subject.ObjectID)
        return;
    if (!IsCurrentSnapshot(History, HistoryIndex))
        return;
    Facts[Start + AbilityPresence] = EquipmentPresent;
    Template = Ability.GetMyTemplate();
    if (!IsCurrentSnapshot(History, HistoryIndex))
        return;
    ReadAbilitySource(History, HistoryIndex, Subject, Ability, Template, Row, Start, SourceItemIDs, Facts);
    if (Template == none || !IsCurrentSnapshot(History, HistoryIndex))
        return;
    PopulateAbilityFacts(Template, AbilityID, Row, Start, TemplateNames, AreaStyles, Facts,
        UnknownAbilityIDs, UnknownScopes, UnknownClasses);
}

/**
 * Current authorized installed abilities, including passive/triggered ones.
 * Four parallel identity/name arrays and AbilityFactCount integers per row.
 * Unknown effects use a separate parallel ledger (ability ID, scope, class).
 * True means authorized/current, not complete understanding or readiness.
 * False clears every output; duplicates or >128 references reject the snapshot.
 * No inferred AdditionalAbilities, action cache, target checks, AP or RNG.
 */
static function bool ReadUnitAbilities(XComGameStateHistory History, int HistoryIndex,
    int ObserverID, int SubjectID, out array<int> AbilityIDs,
    out array<name> TemplateNames, out array<int> SourceItemIDs,
    out array<name> AreaStyles, out array<int> Facts, out array<int> UnknownAbilityIDs,
    out array<name> UnknownScopes, out array<name> UnknownClasses)
{
    local XComGameState_Unit Subject;
    local StateObjectReference AbilityRef;

    ResetAbilityFacts(AbilityIDs, TemplateNames, SourceItemIDs, AreaStyles, Facts,
        UnknownAbilityIDs, UnknownScopes, UnknownClasses);
    Subject = ResolveAuthorizedSubject(History, HistoryIndex, ObserverID, SubjectID);
    if (Subject == none || Subject.Abilities.Length > 128)
        return false;
    foreach Subject.Abilities(AbilityRef)
    {
        if (!IsCurrentSnapshot(History, HistoryIndex)
            || AbilityIDs.Find(AbilityRef.ObjectID) != INDEX_NONE)
        {
            ResetAbilityFacts(AbilityIDs, TemplateNames, SourceItemIDs, AreaStyles, Facts,
                UnknownAbilityIDs, UnknownScopes, UnknownClasses);
            return false;
        }
        ReadInstalledAbility(History, HistoryIndex, Subject, AbilityRef.ObjectID,
            AbilityIDs, TemplateNames, SourceItemIDs, AreaStyles, Facts,
            UnknownAbilityIDs, UnknownScopes, UnknownClasses);
    }
    if (!IsCurrentSnapshot(History, HistoryIndex))
    {
        ResetAbilityFacts(AbilityIDs, TemplateNames, SourceItemIDs, AreaStyles, Facts,
            UnknownAbilityIDs, UnknownScopes, UnknownClasses);
        return false;
    }
    return true;
}

/**
 * Recognize the supported stock poison-world mechanism in one bounded list.
 * A positive exact-type observation survives missing entries. A derived
 * implementation may override world fill/duration, so it remains unknown.
 * Absent means no supported mechanism in this list, not no harmful effects.
 */
private static function int PoisonWorldEffectStatus(array<X2Effect> Effects)
{
    local X2Effect Effect;
    local bool bIncomplete;

    if (Effects.Length > 32)
        return EquipmentUnknown;
    bIncomplete = false;
    foreach Effects(Effect)
    {
        if (Effect == none)
        {
            bIncomplete = true;
            continue;
        }
        if (Effect.Class == class'X2Effect_ApplyPoisonToWorld')
            return EquipmentPresent;
        if (Effect.IsA('X2Effect_ApplyPoisonToWorld'))
            bIncomplete = true;
    }
    if (bIncomplete)
        return EquipmentUnknown;
    return EquipmentAbsent;
}

/** Merge independent target and multi-target evidence, without inspecting shooter effects. */
private static function int CombinePoisonEvidence(int TargetStatus, int MultiStatus)
{
    if (TargetStatus == EquipmentPresent || MultiStatus == EquipmentPresent)
        return EquipmentPresent;
    if (TargetStatus == EquipmentAbsent && MultiStatus == EquipmentAbsent)
        return EquipmentAbsent;
    return EquipmentUnknown;
}

/**
 * Nominal duration of the directly installed stock poison status (turns).
 * -2 means no matching effect, -1 means incomplete/ambiguous. Do not call
 * CreatePoisonedStatusEffect or assume the duration of a world entrant.
 * Multiple matching durations must agree; arbitrary subclasses are unknown.
 * iNumTurns is nominal before target/SITREP/ability expiry and action conversion.
 */
private static function int DirectPoisonDuration(array<X2Effect> Effects)
{
    local X2Effect Effect;
    local X2Effect_Persistent Persistent;
    local int Duration;

    if (Effects.Length > 32)
        return -1;
    Duration = -2;
    foreach Effects(Effect)
    {
        if (Effect == none)
            return -1;
        Persistent = X2Effect_Persistent(Effect);
        if (Persistent == none)
            continue;
        if (Persistent.EffectName != class'X2StatusEffects'.default.PoisonedName)
            continue;
        if (Persistent.Class != class'X2Effect_PersistentStatChange'
            || Persistent.DamageTypes.Length > 32
            || Persistent.DamageTypes.Find('Poison') == INDEX_NONE
            || Persistent.bInfiniteDuration
            || Persistent.iNumTurns < 0)
            return -1;
        if (Duration >= 0 && Duration != Persistent.iNumTurns)
            return -1;
        Duration = Persistent.iNumTurns;
    }
    return Duration;
}

/** Combine duration evidence; no value is inferred when a list is incomplete or conflicting. */
private static function int CombinePoisonDuration(int TargetTurns, int MultiTurns)
{
    if (TargetTurns == -1 || MultiTurns == -1)
        return -1;
    if (TargetTurns == -2)
        return MultiTurns;
    if (MultiTurns == -2 || TargetTurns == MultiTurns)
        return TargetTurns;
    return -1;
}

/**
 * Resolve only the source item already confirmed by ReadUnitAbilities.
 * Recheck the installed ability's explicit reference and current snapshot;
 * never guess a weapon slot or call a native effective-range calculation.
 */
private static function X2WeaponTemplate PoisonSourceWeapon(XComGameStateHistory History,
    int HistoryIndex, XComGameState_Ability Ability, int SourceID)
{
    local XComGameState_Item Item;

    if (SourceID <= 0 || Ability.SourceWeapon.ObjectID != SourceID
        || !IsCurrentSnapshot(History, HistoryIndex))
        return none;
    Item = XComGameState_Item(History.GetGameStateForObjectID(
        SourceID, eReturnType_Reference, HistoryIndex));
    if (Item == none || Item.bRemoved
        || Item.OwnerStateObject.ObjectID != Ability.OwnerStateObject.ObjectID
        || EquipmentSlotKind(Item.InventorySlot) != 1
        || !IsCurrentSnapshot(History, HistoryIndex))
        return none;
    return X2WeaponTemplate(Item.GetMyTemplate());
}

/**
 * Return nominal cursor range in meters, or -1 when unsupported/unknown.
 * Stock cursor converts weapon tile range to units then meters; 0 is melee,
 * -1 is sight-dependent. Use loaded template values, not GetItemRange or
 * an effective range calculation. A fixed cursor range is independent of
 * IncreaseWeaponRange; only the weapon-dependent branch rejects that modifier.
 * Other cursor restrictions (including squadsight) remain unsupported.
 */
private static function float NominalPoisonThrow(X2AbilityTarget_Cursor Cursor,
    X2WeaponTemplate Weapon)
{
    if (Cursor == none || Cursor.Class != class'X2AbilityTarget_Cursor'
        || Cursor.bRestrictToSquadsightRange)
        return -1.0;
    if (!Cursor.bRestrictToWeaponRange)
        return float(Cursor.FixedAbilityRange);
    if (Cursor.IncreaseWeaponRange != 0 || Weapon == none || Weapon.iRange < 0)
        return -1.0;
    if (Weapon.iRange == 0)
        return class'XComWorldData'.const.WORLD_Melee_Range_Meters;
    return float(Weapon.iRange) * class'XComWorldData'.const.WORLD_StepSize
        * class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER;
}

/**
 * Base cylinder radius in meters. fTargetRadius is additive when weapon
 * radius is enabled. No effective scalar, bonus-ability or coverage forecast.
 * A missing source only invalidates a weapon-dependent radius.
 */
private static function float NominalPoisonRadius(X2AbilityMultiTarget_Cylinder CylinderStyle,
    X2WeaponTemplate Weapon)
{
    if (CylinderStyle == none || CylinderStyle.Class != class'X2AbilityMultiTarget_Cylinder')
        return -1.0;
    if (!CylinderStyle.bUseWeaponRadius)
        return CylinderStyle.fTargetRadius;
    if (Weapon == none || Weapon.iRadius < 0)
        return -1.0;
    return float(Weapon.iRadius) + CylinderStyle.fTargetRadius;
}

/**
 * Populate one loaded ability row. Each field has its own known/unknown
 * status; a poison mechanism does not certify target geometry or range.
 * Geometry is declared base metadata even for an unrelated cylinder.
 */
private static function PopulatePoisonField(X2AbilityTemplate Template, X2WeaponTemplate Weapon,
    int Start, out array<float> Values, out array<int> Status)
{
    local X2AbilityMultiTarget_Cylinder CylinderStyle;
    local int WorldStatus, Turns;

    // Independent source template fields survive an unavailable ability template.
    if (Weapon != none)
    {
        StoreFact(Values, Status, Start + PoisonWeaponRangeTiles,
            float(Weapon.iRange), Weapon.iRange >= -1, true);
        StoreFact(Values, Status, Start + PoisonWeaponRadiusMeters,
            float(Weapon.iRadius), true, false);
    }
    if (Template == none)
        return;
    WorldStatus = CombinePoisonEvidence(PoisonWorldEffectStatus(Template.AbilityTargetEffects),
        PoisonWorldEffectStatus(Template.AbilityMultiTargetEffects));
    Status[Start + PoisonWorldEffect] = WorldStatus;
    if (WorldStatus == EquipmentPresent)
    {
        Values[Start + PoisonWorldEffect] = 1.0;
        // The stock static GetTileDataNumTurns returns the loaded class default,
        // not an instance duration or the direct status effect's iNumTurns.
        StoreFact(Values, Status, Start + PoisonFieldTurns,
            float(class'X2Effect_ApplyPoisonToWorld'.default.Duration), true, false);
    }
    Turns = CombinePoisonDuration(DirectPoisonDuration(Template.AbilityTargetEffects),
        DirectPoisonDuration(Template.AbilityMultiTargetEffects));
    StoreFact(Values, Status, Start + PoisonStatusTurns, float(Turns), true, false);
    if (Turns == -2)
        Status[Start + PoisonStatusTurns] = EquipmentAbsent;

    StoreFact(Values, Status, Start + PoisonThrowMeters,
        NominalPoisonThrow(X2AbilityTarget_Cursor(Template.AbilityTargetStyle), Weapon), true, false);
    CylinderStyle = X2AbilityMultiTarget_Cylinder(Template.AbilityMultiTargetStyle);
    if (CylinderStyle == none)
    {
        Status[Start + PoisonCylinder] = EquipmentAbsent;
        return;
    }
    if (CylinderStyle.Class != class'X2AbilityMultiTarget_Cylinder')
        return;
    Status[Start + PoisonCylinder] = EquipmentPresent;
    Values[Start + PoisonCylinder] = 1.0;
    StoreFact(Values, Status, Start + PoisonRadiusMeters,
        NominalPoisonRadius(CylinderStyle, Weapon), true, false);
    StoreFact(Values, Status, Start + PoisonHeightMeters, CylinderStyle.fTargetHeight, true, false);
    Status[Start + PoisonGroundOnly] = FactKnown;
    if (CylinderStyle.bUseOnlyGroundTiles)
        Values[Start + PoisonGroundOnly] = 1.0;
    // Keep the declared offset even when the weapon-dependent sum is unknown.
    StoreFact(Values, Status, Start + PoisonDeclaredRadiusMeters,
        CylinderStyle.fTargetRadius, true, CylinderStyle.bUseWeaponRadius);
    Status[Start + PoisonUsesWeaponRadius] = FactKnown;
    if (CylinderStyle.bUseWeaponRadius)
        Values[Start + PoisonUsesWeaponRadius] = 1.0;
}

/**
 * Read one indexed installed ability again at the same authorized epoch.
 * The existing ability index has already checked owner, installation and
 * source inventory. A missing template leaves just this row unknown.
 */
private static function ReadPoisonFieldRow(XComGameStateHistory History, int HistoryIndex,
    int SubjectID, int AbilityID, int SourceID, int Start,
    out array<float> Values, out array<int> Status)
{
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;

    if (AbilityID <= 0 || !IsCurrentSnapshot(History, HistoryIndex))
        return;
    Ability = XComGameState_Ability(History.GetGameStateForObjectID(
        AbilityID, eReturnType_Reference, HistoryIndex));
    if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != SubjectID)
        return;
    Template = Ability.GetMyTemplate();
    if (!IsCurrentSnapshot(History, HistoryIndex))
        return;
    Weapon = PoisonSourceWeapon(History, HistoryIndex, Ability, SourceID);
    if (!IsCurrentSnapshot(History, HistoryIndex))
        return;
    PopulatePoisonField(Template, Weapon, Start, Values, Status);
}

/**
 * Read nominal poison-world and cylinder facts for each current installed
 * ability. AbilityIDs and SourceItemIDs align with the existing #122 index;
 * the source status is independently preserved in PoisonSource. Values and
 * Status contain PoisonFactCount entries per ID. True means authorized/current,
 * not readiness, complete facts or actual affected tiles. False clears all
 * outputs. Work is bounded by the existing 128 abilities and 32/list caps.
 * No caching, target delegates, action cache, enemy readiness or mutation.
 */
static function bool ReadUnitPoisonFields(XComGameStateHistory History, int HistoryIndex,
    int ObserverID, int SubjectID, out array<int> AbilityIDs,
    out array<int> SourceItemIDs, out array<float> Values, out array<int> Status)
{
    local array<name> TemplateNames;
    local array<name> AreaStyles;
    local array<int> Facts;
    local array<int> UnknownAbilityIDs;
    local array<name> UnknownScopes;
    local array<name> UnknownClasses;
    local int Index, Start;

    AbilityIDs.Length = 0;
    SourceItemIDs.Length = 0;
    Values.Length = 0;
    Status.Length = 0;
    if (!ReadUnitAbilities(History, HistoryIndex, ObserverID, SubjectID, AbilityIDs,
        TemplateNames, SourceItemIDs, AreaStyles, Facts, UnknownAbilityIDs,
        UnknownScopes, UnknownClasses))
        return false;
    Values.Length = AbilityIDs.Length * PoisonFactCount;
    Status.Length = Values.Length;
    for (Index = 0; Index < AbilityIDs.Length; ++Index)
    {
        if (!IsCurrentSnapshot(History, HistoryIndex))
            break;
        Start = Index * PoisonFactCount;
        Status[Start + PoisonSource] = Facts[Index * AbilityFactCount + AbilitySourceStatus];
        if (Status[Start + PoisonSource] == EquipmentPresent)
            Values[Start + PoisonSource] = 1.0;
        if (Facts[Index * AbilityFactCount + AbilityPresence] != EquipmentPresent)
            continue;
        ReadPoisonFieldRow(History, HistoryIndex, SubjectID, AbilityIDs[Index],
            SourceItemIDs[Index], Start, Values, Status);
    }
    if (!IsCurrentSnapshot(History, HistoryIndex))
    {
        AbilityIDs.Length = 0;
        SourceItemIDs.Length = 0;
        Values.Length = 0;
        Status.Length = 0;
        return false;
    }
    return true;
}
