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

/** Primary-target pull and declared control chain, independent of poison rows.
 * Status: 0 unknown, 1 observed/known, 2 absent supported declaration.
 * Numeric ranges are native world units, NOT tiles or effective targeting.
 */
const PullEffect = 0;
const PullVisibleLanding = 1;
const PullImmediate = 2;
const PullInstalledFollowup = 3;
const PullChainedControl = 4;
const PullDirectBind = 5;
const PullMinRange = 6;
const PullMaxRange = 7;
const PullTargetFlags = 8;
const PullVisibilityFlags = 9;
const PullNeighbor = 10;
const PullNeighborVisible = 11;
const PullSingleTarget = 12;
const PullWeaponRangeGate = 13;
const PullTargetUnmodeled = 14;
const PullOnHit = 15;
const PullImmediateOnHit = 16;
const PullFactCount = 17;

/** Selected native declarations; masks contain observed positive restrictions. */
const PullTargetDead = 1;
const PullTargetRobotic = 2;
const PullTargetAlien = 4;
const PullTargetFriendly = 8;
const PullTargetLarge = 16;
const PullTargetCivilian = 32;
const PullTargetImpaired = 64;
const PullTargetBound = 128;
const PullTargetCarry = 256;
const PullTargetVoidConduit = 512;
const PullTargetCosmetic = 1024;
const PullTargetStasis = 2048;
const PullVisibilityGameplay = 1;
const PullVisibilityLOS = 2;
const PullVisibilityBasic = 4;
const PullVisibilityCannotPeek = 8;
const PullVisibilityNoHighCover = 16;
const PullVisibilitySquadsight = 32;
const PullVisibilityOther = 64;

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

/** Identify the stock-shaped damage child of a poison-tagged persistent effect.
 * Read the declared type and shape without invoking callbacks or using names.
 */
private static function bool HasSupportedPoisonTick(X2Effect_Persistent Effect)
{
    local X2Effect_ApplyWeaponDamage TickDamage;

    if (Effect == none || Effect.Class != class'X2Effect_PersistentStatChange'
        || Effect.ApplyOnTick.Length != 1)
        return false;
    TickDamage = X2Effect_ApplyWeaponDamage(Effect.ApplyOnTick[0]);
    return TickDamage != none && TickDamage.Class == class'X2Effect_ApplyWeaponDamage'
        && TickDamage.bIgnoreBaseDamage && TickDamage.EffectDamageValue.DamageType == 'Poison';
}

/** Resolve a current effect reference and verify its reciprocal unit identity. */
private static function XComGameState_Effect ResolveUnitEffectReference(XComGameStateHistory History, int HistoryIndex,
    int UnitID, int RefID)
{
    local XComGameState_Effect EffectState;

    if (RefID <= 0 || !IsCurrentSnapshot(History, HistoryIndex))
        return none;
    EffectState = XComGameState_Effect(History.GetGameStateForObjectID(
        RefID, eReturnType_Reference, HistoryIndex));
    if (EffectState == none || EffectState.ObjectID != RefID
        || EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID != UnitID)
        return none;
    return EffectState;
}

/** Return FactKnown for the supported poison shape, zero for unrelated, INDEX_NONE for unresolved. */
private static function int ClassifyPoisonTemplate(X2Effect_Persistent Effect)
{
    if (Effect == none || Effect.DamageTypes.Length > 32)
        return INDEX_NONE;
    if (Effect.DamageTypes.Find('Poison') == INDEX_NONE)
        return 0;
    if (!HasSupportedPoisonTick(Effect))
        return INDEX_NONE;
    return FactKnown;
}

/** Read one current reference. A positive return is the matching effect ID.
 * Zero means unrelated or removed. INDEX_NONE means the evidence is incomplete.
 */
private static function int ReadPoisonEffectReference(XComGameStateHistory History, int HistoryIndex,
    int UnitID, int RefID)
{
    local XComGameState_Effect EffectState;
    local int Status;

    EffectState = ResolveUnitEffectReference(History, HistoryIndex, UnitID, RefID);
    if (EffectState == none)
        return INDEX_NONE;
    if (EffectState.bRemoved)
        return 0;
    Status = ClassifyPoisonTemplate(EffectState.GetX2Effect());
    if (Status != FactKnown)
        return Status;
    return RefID;
}

/** Resolve a unique active poison effect on a current local XCOM unit.
 * True with zero ID means complete absence; false always clears the output.
 * This reads active membership only. Tick damage, clock and uptime are separate.
 */
static function bool ReadActivePoisonEffect(XComGameStateHistory History, int HistoryIndex,
    int UnitID, out int EffectID)
{
    local XComGameState_Unit Subject;
    local StateObjectReference EffectRef;
    local int FoundID, CandidateID;

    EffectID = 0;
    FoundID = 0;
    Subject = ResolveAuthorizedSubject(History, HistoryIndex, UnitID, UnitID);
    if (Subject == none || !Subject.IsAlive() || Subject.AffectedByEffects.Length > 128)
        return false;
    foreach Subject.AffectedByEffects(EffectRef)
    {
        CandidateID = ReadPoisonEffectReference(History, HistoryIndex, UnitID, EffectRef.ObjectID);
        if (CandidateID == INDEX_NONE)
            return false;
        if (CandidateID > 0)
        {
            if (FoundID > 0)
                return false;
            FoundID = CandidateID;
        }
    }
    if (!IsCurrentSnapshot(History, HistoryIndex))
        return false;
    EffectID = FoundID;
    return true;
}

/** Mirror the stock listener selection using the persistent and character templates.
 * 'turns' counts watched player-turn events. 'actions' counts qualifying activations.
 * A group or unrecognized watch rule supplies no player-turn unit.
 */
private static function name PoisonClockUnit(X2Effect_Persistent Effect, X2CharacterTemplate TargetTemplate)
{
    if (Effect == none || TargetTemplate == none)
        return 'unknown';
    if (Effect.bInfiniteDuration)
        return 'infinite';
    if (Effect.bCanTickEveryAction && TargetTemplate.bCanTickEffectsEveryAction)
        return 'actions';
    if (Effect.WatchRule == eGameRule_PlayerTurnBegin || Effect.WatchRule == eGameRule_PlayerTurnEnd)
        return 'turns';
    return 'unknown';
}

/** Revalidate the current subject's reference to a confirmed, standard effect state. */
private static function XComGameState_Effect ResolveOwnEffectState(XComGameStateHistory History, int HistoryIndex,
    XComGameState_Unit Subject, int EffectID)
{
    local XComGameState_Effect EffectState;

    if (Subject == none || !Subject.IsAlive() || EffectID <= 0 || Subject.AffectedByEffects.Length > 128
        || Subject.AffectedByEffects.Find('ObjectID', EffectID) == INDEX_NONE)
        return none;
    EffectState = ResolveUnitEffectReference(History, HistoryIndex, Subject.ObjectID, EffectID);
    if (EffectState == none || EffectState.Class != class'XComGameState_Effect' || EffectState.bRemoved)
        return none;
    return EffectState;
}

/** Resolve the supported poison template for a confirmed state that has not expired. */
private static function X2Effect_Persistent CurrentPoisonTemplate(XComGameState_Effect EffectState)
{
    local X2Effect_Persistent Effect;

    if (EffectState == none)
        return none;
    Effect = EffectState.GetX2Effect();
    if (ClassifyPoisonTemplate(Effect) != FactKnown)
        return none;
    if (!Effect.bInfiniteDuration && EffectState.iTurnsRemaining <= 0)
        return none;
    return Effect;
}

/** Read the stored clock for an effect ID confirmed by ReadActivePoisonEffect in this snapshot.
 * A positive finite counter is returned verbatim even if its unit is unknown.
 * Infinite effects return zero with 'infinite'. A failed read returns zero with 'unknown'.
 * The counter describes the current state; cleansing, shedding and refresh can change it.
 */
static function bool ReadActivePoisonClock(XComGameStateHistory History, int HistoryIndex,
    int UnitID, int EffectID, out int Remaining, out name ClockUnit)
{
    local XComGameState_Unit Subject;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent Effect;
    local name ObservedClock;
    local int ObservedRemaining;

    Remaining = 0;
    ClockUnit = 'unknown';
    Subject = ResolveAuthorizedSubject(History, HistoryIndex, UnitID, UnitID);
    EffectState = ResolveOwnEffectState(History, HistoryIndex, Subject, EffectID);
    Effect = CurrentPoisonTemplate(EffectState);
    if (Effect == none)
        return false;
    ObservedClock = PoisonClockUnit(Effect, Subject.GetMyTemplate());
    ObservedRemaining = 0;
    if (ObservedClock != 'infinite')
    {
        ObservedRemaining = EffectState.iTurnsRemaining;
        if (ObservedRemaining <= 0)
            return false;
    }
    if (!IsCurrentSnapshot(History, HistoryIndex))
        return false;
    Remaining = ObservedRemaining;
    ClockUnit = ObservedClock;
    return true;
}

/** Read the declared damage of a confirmed poison child. INDEX_NONE means it is not fixed.
 * The parent was classified by CurrentPoisonTemplate, which verifies the single damage child.
 */
private static function int NominalPoisonTickDamage(X2Effect_Persistent Effect)
{
    local X2Effect_ApplyWeaponDamage TickDamage;
    local WeaponDamageValue DamageValue;

    TickDamage = X2Effect_ApplyWeaponDamage(Effect.ApplyOnTick[0]);
    if (TickDamage.TargetConditions.Length != 0 || TickDamage.ApplyChanceFn != none || TickDamage.ApplyChance != 0
        || TickDamage.MinStatContestResult != 0 || TickDamage.MaxStatContestResult != 0)
        return INDEX_NONE;
    if (TickDamage.DamageTag != '' || TickDamage.bAllowWeaponUpgrade || TickDamage.bAllowFreeKill
        || TickDamage.bExplosiveDamage || TickDamage.bAlwaysKillsCivilians)
        return INDEX_NONE;
    DamageValue = TickDamage.EffectDamageValue;
    if (DamageValue.Damage < 0 || DamageValue.Spread != 0 || DamageValue.PlusOne != 0 || DamageValue.Crit != 0)
        return INDEX_NONE;
    return DamageValue.Damage;
}

/** Read one nominal tick from an effect ID confirmed by ReadActivePoisonEffect in this snapshot.
 * True with zero is a declared zero; false clears the output and signals an unknown value.
 * Native resistance, applied damage modifiers and the future lifetime are separate facts.
 */
static function bool ReadActivePoisonTickDamage(XComGameStateHistory History, int HistoryIndex,
    int UnitID, int EffectID, out int Damage)
{
    local XComGameState_Unit Subject;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent Effect;
    local int ObservedDamage;

    Damage = 0;
    Subject = ResolveAuthorizedSubject(History, HistoryIndex, UnitID, UnitID);
    EffectState = ResolveOwnEffectState(History, HistoryIndex, Subject, EffectID);
    Effect = CurrentPoisonTemplate(EffectState);
    if (Effect == none)
        return false;
    ObservedDamage = NominalPoisonTickDamage(Effect);
    if (ObservedDamage == INDEX_NONE || !IsCurrentSnapshot(History, HistoryIndex))
        return false;
    Damage = ObservedDamage;
    return true;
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
private static function X2WeaponTemplate InstalledSourceWeapon(XComGameStateHistory History,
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
private static function float NominalCursorThrow(X2AbilityTarget_Cursor Cursor,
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

/** Recognize an immediate stock-shaped weapon damage effect on a thrown item. */
private static function bool HasDirectThrownDamage(X2GrenadeTemplate Grenade)
{
    local X2Effect Effect;

    if (Grenade.ThrownGrenadeEffects.Length > 32)
        return false;
    foreach Grenade.ThrownGrenadeEffects(Effect)
    {
        if (Effect != none && Effect.Class == class'X2Effect_ApplyWeaponDamage'
            && !X2Effect_ApplyWeaponDamage(Effect).bIgnoreBaseDamage)
            return true;
    }
    return false;
}

/** Read the declared radius/throw in meters and base damage points for a
 * supported thrown grenade. Bounds and ownership are verified by the caller.
 * No effective range or live ability readiness query is made.
 */
private static function bool ReadDeclaredGrenade(X2AbilityTemplate Template,
    X2GrenadeTemplate Grenade, out float Throw, out float Radius, out float Damage)
{
    local X2AbilityMultiTarget_Radius Shape;

    Throw = 0.0;
    Radius = 0.0;
    Damage = 0.0;
    if (Template == none || Grenade == none || !Template.bUseThrownGrenadeEffects
        || Template.TargetingMethod != class'X2TargetingMethod_Grenade'
        || Template.Hostility != eHostility_Offensive
        || ReadAbilityInputStatus(Template) != EquipmentPresent
        || Grenade.BaseDamage.Damage <= 0 || !HasDirectThrownDamage(Grenade))
        return false;
    Shape = X2AbilityMultiTarget_Radius(Template.AbilityMultiTargetStyle);
    if (Shape == none || Shape.Class != class'X2AbilityMultiTarget_Radius'
        || Shape.AbilityBonusRadii.Length > 0)
        return false;
    Throw = NominalCursorThrow(X2AbilityTarget_Cursor(Template.AbilityTargetStyle), Grenade);
    Radius = Shape.fTargetRadius;
    if (Shape.bUseWeaponRadius)
        Radius += float(Grenade.iRadius);
    Damage = float(Grenade.BaseDamage.Damage);
    return Throw > 0.0 && Radius > 0.0;
}

/** Read at most eight installed damaging throw abilities from an authorized
 * current unit. The arrays share one row per confirmed ability and item.
 * Empty/unsupported equipment gives no rows. The caller must discard rows
 * on false (stale snapshot or overflow). Never inspect remaining charges.
 */
static function bool ReadKnownThrownGrenades(XComGameStateHistory History, int HistoryIndex,
    int ObserverID, int SubjectID, out array<float> Throws, out array<float> Radii, out array<float> Damages)
{
    local XComGameState_Unit Subject;
    local XComGameState_Ability Ability;
    local X2GrenadeTemplate Grenade;
    local StateObjectReference Ref;
    local int SourceID;
    local float Throw, Radius, Damage;

    Throws.Length = 0;
    Radii.Length = 0;
    Damages.Length = 0;
    Subject = ResolveAuthorizedSubject(History, HistoryIndex, ObserverID, SubjectID);
    if (Subject == none || Subject.Abilities.Length > 128 || Subject.InventoryItems.Length > 64)
        return false;
    foreach Subject.Abilities(Ref)
    {
        if (!IsCurrentSnapshot(History, HistoryIndex))
            return false;
        Ability = XComGameState_Ability(History.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != SubjectID)
            continue;
        SourceID = Ability.SourceWeapon.ObjectID;
        if (SourceID <= 0 || Subject.InventoryItems.Find('ObjectID', SourceID) == INDEX_NONE)
            continue;
        Grenade = X2GrenadeTemplate(InstalledSourceWeapon(History, HistoryIndex, Ability, SourceID));
        if (!ReadDeclaredGrenade(Ability.GetMyTemplate(), Grenade, Throw, Radius, Damage))
            continue;
        if (Throws.Length >= 8)
            return false;
        Throws.AddItem(Throw);
        Radii.AddItem(Radius);
        Damages.AddItem(Damage);
    }
    return IsCurrentSnapshot(History, HistoryIndex);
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
        NominalCursorThrow(X2AbilityTarget_Cursor(Template.AbilityTargetStyle), Weapon), true, false);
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
    Weapon = InstalledSourceWeapon(History, HistoryIndex, Ability, SourceID);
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


/** Exact, understood non-pull/non-activation classes. An arbitrary effect
 * (including a derived implementation) is not evidence that pull is absent.
 */
private static function bool KnownOtherPullEffect(X2Effect Effect)
{
    return Effect != none
        && (Effect.Class == class'X2Effect_ApplyWeaponDamage'
            || Effect.Class == class'X2Effect_ApplyDirectionalWorldDamage'
            || Effect.Class == class'X2Effect_GrantActionPoints'
            || Effect.Class == class'X2Effect_PersistentStatChange'
            || Effect.Class == class'X2Effect_ViperBindSustained'
            || Effect.Class == class'X2Effect_Knockback'
            || Effect.Class == class'X2Effect_ApplyPoisonToWorld');
}

/** One supported exact effect index, -2 absent, -1 unresolved/ambiguous.
 * Positive exact evidence survives unrelated unknown effects. Multiple
 * matching effects or a derived matching implementation are ambiguous.
 */
private static function int FindPullDeclaration(const out array<X2Effect> Effects,
    bool bImmediate)
{
    local X2Effect Effect;
    local int Index, Found;
    local bool bIncomplete;

    if (Effects.Length > 32)
        return -1;
    Found = -2;
    Index = -1;
    bIncomplete = false;
    foreach Effects(Effect)
    {
        ++Index;
        if (Effect == none)
        {
            bIncomplete = true;
            continue;
        }
        if ((!bImmediate && Effect.Class == class'X2Effect_GetOverHere')
            || (bImmediate && Effect.Class == class'X2Effect_ImmediateAbilityActivation'))
        {
            if (Found >= 0)
                return -1;
            Found = Index;
            continue;
        }
        if ((!bImmediate && Effect.IsA('X2Effect_GetOverHere'))
            || (bImmediate && Effect.IsA('X2Effect_ImmediateAbilityActivation')))
            return -1;
        if (Effect.Class != class'X2Effect_GetOverHere'
            && Effect.Class != class'X2Effect_ImmediateAbilityActivation'
            && !KnownOtherPullEffect(Effect))
            bIncomplete = true;
    }
    if (Found < 0 && bIncomplete)
        return -1;
    return Found;
}

/** Only deterministic on-hit declarations can support an aimed control
 * premium. Never invoke a chance delegate or condition to resolve a doubt.
 */
static function bool OnHitOnly(X2Effect Effect)
{
    return Effect != none && Effect.bApplyOnHit && !Effect.bApplyOnMiss
        && Effect.ApplyChanceFn == none && (Effect.ApplyChance == 0 || Effect.ApplyChance == 100)
        && Effect.TargetConditions.Length == 0;
}

/** Identify the precise rejected property of the installed target status.
 * The callback must be installed. No declaration executes it here.
 */
private static function name BoundStatusGate(X2Effect Effect)
{
    local X2Effect_PersistentStatChange BoundStatus;
    local int Index;

    if (Effect == none || Effect.Class != class'X2Effect_PersistentStatChange')
        return 'bound_class';
    BoundStatus = X2Effect_PersistentStatChange(Effect);
    if (BoundStatus.EffectName != class'X2AbilityTemplateManager'.default.BoundName)
        return 'bound_name';
    if (!OnHitOnly(Effect))
        return 'bound_hit';
    if (BoundStatus.EffectAddedFn == none)
        return 'bound_callback';
    if (BoundStatus.m_aStatChanges.Length > 32)
        return 'bound_limit';
    for (Index = 0; Index < BoundStatus.m_aStatChanges.Length; ++Index)
    {
        if (BoundStatus.m_aStatChanges[Index].StatType == eStat_Mobility
            && BoundStatus.m_aStatChanges[Index].ModOp == MODOP_PostMultiplication
            && BoundStatus.m_aStatChanges[Index].StatAmount >= 0.0
            && BoundStatus.m_aStatChanges[Index].StatAmount < 1.0)
            return 'declared';
    }
    return 'bound_mobility';
}

/** Require target cleanup and a named continuation on the exact sustained
 * effect. This says nothing about a later tick, its damage or its availability.
 */
private static function name SustainedGate(X2Effect Effect)
{
    local X2Effect_ViperBindSustained Sustain;

    if (Effect == none || Effect.Class != class'X2Effect_ViperBindSustained')
        return 'sustain_class';
    Sustain = X2Effect_ViperBindSustained(Effect);
    if (!OnHitOnly(Sustain))
        return 'sustain_hit';
    if (Sustain.SustainedAbilityName == '')
        return 'sustain_name';
    if (Sustain.EffectsToRemoveFromTarget.Length > 32
        || Sustain.EffectsToRemoveFromTarget.Find(class'X2AbilityTemplateManager'.default.BoundName) == INDEX_NONE)
        return 'sustain_cleanup';
    return 'declared';
}

/** A unique target status and its unique sustained mechanism must agree.
 * Opaque unrelated effects cannot hide a valid pair or certify absence.
 */
private static function name DeclaredBindControl(X2AbilityTemplate Template)
{
    local X2Effect Effect;
    local X2Effect_Persistent Persistent;
    local name Bound, Sustained;
    local bool bIncomplete;

    if (Template == none || Template.AbilityTargetEffects.Length > 32)
        return 'control_unreadable';
    Bound = '';
    Sustained = '';
    bIncomplete = false;
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == none)
        {
            bIncomplete = true;
            continue;
        }
        Persistent = X2Effect_Persistent(Effect);
        if (Persistent != none && Persistent.EffectName == class'X2AbilityTemplateManager'.default.BoundName)
        {
            if (Bound != '')
                return 'bound_duplicate';
            Bound = BoundStatusGate(Effect);
        }
        if (Effect.IsA('X2Effect_ViperBindSustained'))
        {
            if (Sustained != '')
                return 'sustain_duplicate';
            Sustained = SustainedGate(Effect);
        }
        if (!KnownOtherPullEffect(Effect) && Effect.Class != class'X2Effect_GetOverHere'
            && Effect.Class != class'X2Effect_ImmediateAbilityActivation')
            bIncomplete = true;
    }
    return ControlPairGate(Template, Bound, Sustained, bIncomplete);
}

/** Classify partial pairs without turning an unknown property into a
 * negative claim. A supported pair applies to one primary target.
 */
private static function name ControlPairGate(X2AbilityTemplate Template, name Bound, name Sustained, bool bIncomplete)
{
    if (Bound == '' && Sustained == '')
    {
        if (bIncomplete || Template.AbilityMultiTargetEffects.Length > 0)
            return 'control_unknown';
        return 'control_absent';
    }
    if (Bound == '')
        return 'bound_missing';
    if (Bound != 'declared')
        return Bound;
    if (Sustained == '')
        return 'sustain_missing';
    if (Sustained != 'declared')
        return Sustained;
    if (Template.AbilityTargetStyle == none || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
        return 'control_target';
    return 'declared';
}

/** Preserve the public fact states independently of the diagnostic name. */
private static function int ControlStatus(name Gate)
{
    if (Gate == 'declared')
        return EquipmentPresent;
    if (Gate == 'control_absent')
        return EquipmentAbsent;
    return EquipmentUnknown;
}

/** Native lookup uses the stored name. An unrelated unmaterialized
 * template with a verified different name cannot shadow this link.
 * Reject missing identities (-1), absent names (-2) and duplicates (-3).
 */
private static function int FindInstalledPullFollowup(const out array<name> VerifiedNames, name FollowupName)
{
    local name Installed;
    local int Index, Found;
    local bool bIncomplete;

    if (FollowupName == '' || VerifiedNames.Length > 128)
        return -1;
    Found = -2;
    Index = -1;
    bIncomplete = false;
    foreach VerifiedNames(Installed)
    {
        ++Index;
        if (Installed == '')
            bIncomplete = true;
        if (Installed == FollowupName)
        {
            if (Found >= 0)
                return -3;
            Found = Index;
        }
    }
    if (bIncomplete)
        return -1;
    return Found;
}

/** Nominal min/max from exact UnitProperty declarations, in world units.
 * Intersect multiple explicit constraints. -2 means no supported declaration,
 * -1 malformed/unknown. Other native/custom conditions may further restrict
 * range; this is never an effective attack distance.
 */
private static function float DeclaredPullRange(
    const out array<X2Condition> Conditions, bool bMinimum)
{
    local X2Condition Condition;
    local X2Condition_UnitProperty PropertyCondition;
    local float DeclaredDistance, Value;

    if (Conditions.Length > 32)
        return -1.0;
    DeclaredDistance = -2.0;
    foreach Conditions(Condition)
    {
        if (Condition == none)
            return -1.0;
        if (Condition.Class != class'X2Condition_UnitProperty')
        {
            if (Condition.IsA('X2Condition_UnitProperty'))
                return -1.0;
            continue;
        }
        PropertyCondition = X2Condition_UnitProperty(Condition);
        if (bMinimum && PropertyCondition.RequireWithinMinRange)
            Value = PropertyCondition.WithinMinRange;
        else if (!bMinimum && PropertyCondition.RequireWithinRange)
            Value = PropertyCondition.WithinRange;
        else
            continue;
        if (Value != Value || Value < 0.0 || Value > 10000000.0)
            return -1.0;
        if (DeclaredDistance < 0.0)
            DeclaredDistance = Value;
        else if (bMinimum)
            DeclaredDistance = FMax(DeclaredDistance, Value);
        else
            DeclaredDistance = FMin(DeclaredDistance, Value);
    }
    return DeclaredDistance;
}

/** Selected positive target-property declarations, not an executable predicate. */
private static function int PullPropertyMask(X2Condition_UnitProperty PropertyCondition)
{
    local int Mask;

    Mask = 0;
    if (PropertyCondition.ExcludeDead)
        Mask = Mask | PullTargetDead;
    if (PropertyCondition.ExcludeRobotic)
        Mask = Mask | PullTargetRobotic;
    if (PropertyCondition.ExcludeAlien)
        Mask = Mask | PullTargetAlien;
    if (PropertyCondition.ExcludeFriendlyToSource)
        Mask = Mask | PullTargetFriendly;
    if (PropertyCondition.ExcludeLargeUnits)
        Mask = Mask | PullTargetLarge;
    if (PropertyCondition.ExcludeCivilian)
        Mask = Mask | PullTargetCivilian;
    if (PropertyCondition.ExcludeImpaired)
        Mask = Mask | PullTargetImpaired;
    if (PropertyCondition.ExcludeCosmetic)
        Mask = Mask | PullTargetCosmetic;
    if (PropertyCondition.ExcludeInStasis)
        Mask = Mask | PullTargetStasis;
    return Mask;
}

/** Selected visibility metadata, including Squadsight modes that may expand
 * target availability. No native LOS or target check is invoked.
 */
private static function int PullVisibilityMask(X2Condition_Visibility VisibilityCondition)
{
    local int Mask;

    Mask = 0;
    if (VisibilityCondition.bRequireGameplayVisible)
        Mask = Mask | PullVisibilityGameplay;
    if (VisibilityCondition.bRequireLOS)
        Mask = Mask | PullVisibilityLOS;
    if (VisibilityCondition.bRequireBasicVisibility)
        Mask = Mask | PullVisibilityBasic;
    if (VisibilityCondition.bCannotPeek)
        Mask = Mask | PullVisibilityCannotPeek;
    if (VisibilityCondition.bRequireNotMatchCoverType && VisibilityCondition.TargetCover == CT_Standing)
        Mask = Mask | PullVisibilityNoHighCover;
    if (VisibilityCondition.bAllowSquadsight || VisibilityCondition.bActAsSquadsight)
        Mask = Mask | PullVisibilitySquadsight;
    // These rules cannot be inferred from a tile ray and gameplay sight alone.
    if (VisibilityCondition.bVisibleToAnyAlly || VisibilityCondition.bExcludeGameplayVisible
        || VisibilityCondition.bDisablePeeksOnMovement || VisibilityCondition.bNoEnemyViewers
        || VisibilityCondition.RequireGameplayVisibleTags.Length > 0 || VisibilityCondition.bRequireMatchCoverType
        || (VisibilityCondition.bRequireNotMatchCoverType && VisibilityCondition.TargetCover != CT_Standing))
        Mask = Mask | PullVisibilityOther;
    return Mask;
}

/** Explicit effect exclusions only; PullTargetCarry refers to the carrier's
 * CarryUnitEffectName, not BeingCarriedEffectName on the carried unit.
 * Arbitrary effect predicates remain unmodeled.
 */
private static function int PullEffectExclusionMask(X2Condition_UnitEffects EffectsCondition)
{
    local int Mask;

    Mask = 0;
    if (EffectsCondition.ExcludeEffects.Length > 32)
        return -1;
    if (EffectsCondition.ExcludeEffects.Find('EffectName',
        class'X2AbilityTemplateManager'.default.BoundName) != INDEX_NONE)
        Mask = Mask | PullTargetBound;
    if (EffectsCondition.ExcludeEffects.Find('EffectName',
        class'X2Ability_CarryUnit'.default.CarryUnitEffectName) != INDEX_NONE)
        Mask = Mask | PullTargetCarry;
    if (EffectsCondition.ExcludeEffects.Find('EffectName',
        class'X2Effect_PersistentVoidConduit'.default.EffectName) != INDEX_NONE)
        Mask = Mask | PullTargetVoidConduit;
    return Mask;
}

/** Preserve known independent range and positive restrictions even if another
 * condition is opaque. Unmodeled counts unsupported/null/oversized condition
 * entries in a fully visited bounded list, not every unsupported property
 * inside a recognized class. An oversized entire list leaves all these
 * facts Unknown (including the count), rather than a partial or zero count.
 */
private static function ReadPullTargetConditions(X2AbilityTemplate Template, int Start,
    out array<float> Values, out array<int> Status)
{
    local X2Condition Condition;
    local int TargetMask, VisibilityMask, UnknownCount, Exclusions;
    local float Minimum, Maximum;

    if (Template.AbilityTargetConditions.Length > 32)
        return;
    Minimum = DeclaredPullRange(Template.AbilityTargetConditions, true);
    Maximum = DeclaredPullRange(Template.AbilityTargetConditions, false);
    if (Minimum >= 0.0 && Maximum >= 0.0 && Minimum > Maximum)
    {
        Minimum = -1.0;
        Maximum = -1.0;
    }
    StoreFact(Values, Status, Start + PullMinRange, Minimum, true, false);
    StoreFact(Values, Status, Start + PullMaxRange, Maximum, true, false);
    if (Minimum == -2.0)
        Status[Start + PullMinRange] = EquipmentAbsent;
    if (Maximum == -2.0)
        Status[Start + PullMaxRange] = EquipmentAbsent;
    TargetMask = 0;
    VisibilityMask = 0;
    UnknownCount = 0;
    foreach Template.AbilityTargetConditions(Condition)
    {
        if (Condition == none)
        {
            ++UnknownCount;
            continue;
        }
        if (Condition.Class == class'X2Condition_UnitProperty')
            TargetMask = TargetMask | PullPropertyMask(X2Condition_UnitProperty(Condition));
        else if (Condition.Class == class'X2Condition_Visibility')
            VisibilityMask = VisibilityMask | PullVisibilityMask(X2Condition_Visibility(Condition));
        else if (Condition.Class == class'X2Condition_UnitEffects')
        {
            Exclusions = PullEffectExclusionMask(X2Condition_UnitEffects(Condition));
            if (Exclusions < 0)
                ++UnknownCount;
            else
                TargetMask = TargetMask | Exclusions;
        }
        else
            ++UnknownCount;
    }
    StoreFact(Values, Status, Start + PullTargetFlags, float(TargetMask), true, false);
    StoreFact(Values, Status, Start + PullVisibilityFlags, float(VisibilityMask), true, false);
    StoreFact(Values, Status, Start + PullTargetUnmodeled, float(UnknownCount), true, false);
}

/** Read the explicit shooter-side neighbor condition. Unknown subclasses
 * cannot certify absence or visibility requirements; no tile is searched.
 */
private static function ReadPullNeighbor(X2AbilityTemplate Template, int Start,
    out array<float> Values, out array<int> Status)
{
    local X2Condition Condition;
    local X2Condition_UnblockedNeighborTile Neighbor;
    local bool bFound, bVisible, bIncomplete;

    if (Template.AbilityShooterConditions.Length > 32)
        return;
    bFound = false;
    bVisible = false;
    bIncomplete = false;
    foreach Template.AbilityShooterConditions(Condition)
    {
        if (Condition == none)
        {
            bIncomplete = true;
            continue;
        }
        if (Condition.Class == class'X2Condition_UnblockedNeighborTile')
        {
            Neighbor = X2Condition_UnblockedNeighborTile(Condition);
            bFound = true;
            bVisible = bVisible || Neighbor.RequireVisible;
        }
        else if (Condition.IsA('X2Condition_UnblockedNeighborTile'))
            bIncomplete = true;
    }
    if (bFound)
    {
        StoreFact(Values, Status, Start + PullNeighbor, 1.0, true, false);
        if (!bIncomplete || bVisible)
        {
            StoreFact(Values, Status, Start + PullNeighborVisible, 0.0, true, false);
            if (bVisible)
                Values[Start + PullNeighborVisible] = 1.0;
        }
    }
    else if (!bIncomplete)
        Status[Start + PullNeighbor] = EquipmentAbsent;
}

/** One row of declared target mechanics. A single-target weapon range gate
 * is just a flag; no native hit-range or readiness query is performed.
 */
private static function ReadPullTemplateConditions(X2AbilityTemplate Template, int Start,
    out array<float> Values, out array<int> Status)
{
    local X2AbilityTarget_Single SingleTarget;

    ReadPullTargetConditions(Template, Start, Values, Status);
    ReadPullNeighbor(Template, Start, Values, Status);
    SingleTarget = X2AbilityTarget_Single(Template.AbilityTargetStyle);
    if (SingleTarget == none)
        Status[Start + PullSingleTarget] = EquipmentAbsent;
    else if (SingleTarget.Class == class'X2AbilityTarget_Single')
    {
        StoreFact(Values, Status, Start + PullSingleTarget, 1.0, true, false);
        StoreFact(Values, Status, Start + PullWeaponRangeGate, 0.0, true, false);
        if (SingleTarget.OnlyIncludeTargetsInsideWeaponRange)
            Values[Start + PullWeaponRangeGate] = 1.0;
    }
}

/** Check the source's declared extra point, without inspecting its live
 * resources. A conditional grant cannot stand in for the stock point.
 */
private static function name PullPointGate(X2AbilityTemplate Template)
{
    local X2Effect Effect;
    local X2Effect_GrantActionPoints Grant;
    local name Point;

    Point = class'X2CharacterTemplateManager'.default.GOHBindActionPoint;
    if (Point == '' || Template.AbilityShooterEffects.Length > 32)
        return 'grant_unknown';
    Grant = none;
    foreach Template.AbilityShooterEffects(Effect)
    {
        if (Effect == none)
            return 'grant_unknown';
        if (!Effect.IsA('X2Effect_GrantActionPoints'))
            continue;
        if (Effect.Class != class'X2Effect_GrantActionPoints' || Grant != none)
            return 'grant_ambiguous';
        Grant = X2Effect_GrantActionPoints(Effect);
    }
    if (Grant == none)
        return 'grant_missing';
    if (Grant.PointType != Point || Grant.NumActionPoints != 1)
        return 'grant_point';
    if (!OnHitOnly(Grant) || Grant.bApplyOnlyWhenOut || Grant.SkipWithEffect.Length > 0)
        return 'grant_conditional';
    return 'declared';
}

/** The immediate ability must accept the point granted to the source.
 * Its native availability and post-pull target list remain unobserved.
 */
private static function name BindCostGate(X2AbilityTemplate Template)
{
    local X2AbilityCost_ActionPoints Cost;

    if (Template.AbilityCosts.Length != 1 || Template.AbilityCosts[0] == none
        || Template.AbilityCosts[0].Class != class'X2AbilityCost_ActionPoints')
        return 'cost_shape';
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
    if (Cost.iNumPoints != 1 || Cost.bMoveCost || Cost.bFreeCost || Cost.bAddWeaponTypicalCost
        || !Cost.bConsumeAllPoints)
        return 'cost_amount';
    if (Cost.AllowedTypes.Length > 32
        || Cost.AllowedTypes.Find(class'X2CharacterTemplateManager'.default.GOHBindActionPoint) == INDEX_NONE)
        return 'cost_point';
    if (Template.AbilityToHitCalc == none || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye')
        return 'control_aim';
    return 'declared';
}

/** Mirror the source and target selectors used by OnFireImmediateAbility.
 * Never call its event or treat the later sustained tick as the opener.
 */
private static function name ImmediateGate(X2Effect_ImmediateAbilityActivation Immediate)
{
    if (Immediate.AbilityName == '')
        return 'immediate_name';
    if (Immediate.EffectAddedFn == none)
        return 'immediate_callback';
    if (Immediate.ActivateAbilityOnTarget)
        return 'immediate_source';
    if (!Immediate.EffectTargetOnly)
        return 'immediate_target';
    return 'declared';
}

/** Retain a unique installed ID separately from its control and cost
 * checks. An unrelated uncertain identity still vetoes resolution.
 */
private static function name ReadPullLink(int Row, int Followup, X2Effect_GetOverHere Pull,
    X2Effect_ImmediateAbilityActivation Immediate, const out array<X2AbilityTemplate> Templates,
    const out array<int> AbilityIDs, const out array<name> ControlGates,
    out array<int> FollowupIDs, out array<float> Values, out array<int> Status)
{
    local int Start;
    local name Gate;

    Start = Row * PullFactCount;
    if (Followup == -2)
    {
        Status[Start + PullInstalledFollowup] = EquipmentAbsent;
        Status[Start + PullChainedControl] = EquipmentAbsent;
        return 'link_absent';
    }
    if (Followup == -3)
        return 'link_duplicate';
    if (Followup < 0)
        return 'link_unverified';
    if (Followup == Row)
        return 'link_self';
    if (Templates[Followup] == none)
        return 'link_unloaded';
    FollowupIDs[Row] = AbilityIDs[Followup];
    StoreFact(Values, Status, Start + PullInstalledFollowup, 1.0, true, false);
    if (!OnHitOnly(Pull) || Status[Start + PullSingleTarget] != FactKnown)
        return 'pull_target';
    if (!OnHitOnly(Immediate))
        return 'immediate_hit';
    Gate = ControlGates[Followup];
    if (Gate == 'declared')
        Gate = PullPointGate(Templates[Row]);
    if (Gate == 'declared')
        Gate = BindCostGate(Templates[Followup]);
    Status[Start + PullChainedControl] = ControlStatus(Gate);
    if (Gate == 'declared')
        Values[Start + PullChainedControl] = 1.0;
    return Gate;
}

/**
 * When an unrelated row is incomplete, require the engine's read-only
 * lookup to identify the very same current owned slot. Never repair a
 * missing, duplicate, stale, unloaded or conflicting follow-up by name.
 */
private static function int ConfirmPullSlot(XComGameState_Unit Subject, name Required,
    const out array<int> AbilityIDs, const out array<name> VerifiedNames)
{
    local StateObjectReference Resolved;
    local int Index;

    if (Subject == none || Required == '' || Subject.bRemoved || AbilityIDs.Length != VerifiedNames.Length)
        return -1;
    Index = VerifiedNames.Find(Required);
    if (Index == INDEX_NONE || AbilityIDs[Index] <= 0)
        return -1;
    Resolved = Subject.FindAbility(Required);
    if (Resolved.ObjectID != AbilityIDs[Index] || Subject.Abilities.Find('ObjectID', Resolved.ObjectID) == INDEX_NONE)
        return -1;
    return Index;
}

/** Record the immediate declaration even when the recipient or link
 * cannot be confirmed. Missing and ambiguous declarations stay distinct.
 */
private static function name ReadImmediate(XComGameState_Unit Subject, int Row, X2Effect_GetOverHere Pull,
    const out array<X2AbilityTemplate> Templates, const out array<int> AbilityIDs,
    const out array<name> VerifiedNames, const out array<name> ControlGates,
    out array<name> FollowupNames, out array<int> FollowupIDs,
    out array<float> Values, out array<int> Status)
{
    local X2AbilityTemplate Template;
    local X2Effect_ImmediateAbilityActivation Immediate;
    local name Gate;
    local int Start, Index, Followup;

    Start = Row * PullFactCount;
    Template = Templates[Row];
    Index = FindPullDeclaration(Template.AbilityTargetEffects, true);
    if (Index < 0)
    {
        if (Index != -2 || Template.AbilityMultiTargetEffects.Length > 0)
            return 'immediate_unknown';
        Status[Start + PullImmediate] = EquipmentAbsent;
        Status[Start + PullInstalledFollowup] = EquipmentAbsent;
        Status[Start + PullChainedControl] = EquipmentAbsent;
        return 'immediate_absent';
    }
    Immediate = X2Effect_ImmediateAbilityActivation(Template.AbilityTargetEffects[Index]);
    FollowupNames[Row] = Immediate.AbilityName;
    StoreFact(Values, Status, Start + PullImmediateOnHit, 0.0, true, false);
    if (Immediate.bApplyOnHit)
        Values[Start + PullImmediateOnHit] = 1.0;
    Gate = ImmediateGate(Immediate);
    if (Gate != 'declared')
        return Gate;
    StoreFact(Values, Status, Start + PullImmediate, 1.0, true, false);
    Followup = FindInstalledPullFollowup(VerifiedNames, Immediate.AbilityName);
    if (Followup == -1)
        Followup = ConfirmPullSlot(Subject, Immediate.AbilityName, AbilityIDs, VerifiedNames);
    return ReadPullLink(Row, Followup, Pull, Immediate, Templates, AbilityIDs, ControlGates,
        FollowupIDs, Values, Status);
}

/** Price no action here. Record independent primary pull facts and one
 * diagnostic per ability, reusing the direct control check for all links.
 */
private static function name ReadPullMechanism(XComGameState_Unit Subject, int Row,
    const out array<X2AbilityTemplate> Templates, const out array<int> AbilityIDs,
    const out array<name> VerifiedNames, const out array<name> ControlGates,
    out array<name> FollowupNames, out array<int> FollowupIDs,
    out array<float> Values, out array<int> Status)
{
    local X2AbilityTemplate Template;
    local X2Effect_GetOverHere Pull;
    local int Start, Index;

    Start = Row * PullFactCount;
    Template = Templates[Row];
    if (Template == none)
        return 'identity_unknown';
    Status[Start + PullDirectBind] = ControlStatus(ControlGates[Row]);
    if (Status[Start + PullDirectBind] == EquipmentPresent)
        Values[Start + PullDirectBind] = 1.0;
    ReadPullTemplateConditions(Template, Start, Values, Status);
    Index = FindPullDeclaration(Template.AbilityTargetEffects, false);
    if (Index < 0)
    {
        if (Index == -2 && Template.AbilityMultiTargetEffects.Length == 0)
        {
            Status[Start + PullEffect] = EquipmentAbsent;
            Status[Start + PullChainedControl] = EquipmentAbsent;
        }
        return 'no_pull';
    }
    Pull = X2Effect_GetOverHere(Template.AbilityTargetEffects[Index]);
    StoreFact(Values, Status, Start + PullEffect, 1.0, true, false);
    StoreFact(Values, Status, Start + PullVisibleLanding, 0.0, true, false);
    if (Pull.RequireVisibleTile)
        Values[Start + PullVisibleLanding] = 1.0;
    StoreFact(Values, Status, Start + PullOnHit, 0.0, true, false);
    if (Pull.bApplyOnHit)
        Values[Start + PullOnHit] = 1.0;
    return ReadImmediate(Subject, Row, Pull, Templates, AbilityIDs, VerifiedNames, ControlGates,
        FollowupNames, FollowupIDs, Values, Status);
}

/** FindAbility matches the stored name, which survives a missing template.
 * Such a row can rule out a competing identity, never provide the control.
 * Ignore changed names, stale entries and other owners entirely.
 */
private static function X2AbilityTemplate CurrentPullTemplate(XComGameStateHistory History,
    int HistoryIndex, int SubjectID, int AbilityID, name ExpectedName, int Row, out array<name> VerifiedNames)
{
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local name StoredName;

    if (AbilityID <= 0 || !IsCurrentSnapshot(History, HistoryIndex))
        return none;
    Ability = XComGameState_Ability(History.GetGameStateForObjectID(
        AbilityID, eReturnType_Reference, HistoryIndex));
    if (Ability == none || Ability.ObjectID != AbilityID || Ability.bRemoved
        || Ability.OwnerStateObject.ObjectID != SubjectID)
        return none;
    StoredName = Ability.GetMyTemplateName();
    Template = Ability.GetMyTemplate();
    if (!IsCurrentSnapshot(History, HistoryIndex) || StoredName == '')
        return none;
    if (Template == none && ExpectedName == '')
        VerifiedNames[Row] = StoredName;
    if (Template == none || Template.DataName != ExpectedName || StoredName != ExpectedName)
        return none;
    VerifiedNames[Row] = StoredName;
    return Template;
}

/** Resolve the authorized roster once. Cache each direct control declaration
 * for both its own row and every pull that references it.
 */
private static function bool CapturePullTemplates(XComGameStateHistory History, int HistoryIndex, int SubjectID,
    const out array<int> AbilityIDs, const out array<name> TemplateNames, const out array<int> Facts,
    out array<X2AbilityTemplate> Templates, out array<name> VerifiedNames, out array<name> ControlGates)
{
    local int Index;

    Templates.Length = AbilityIDs.Length;
    VerifiedNames.Length = AbilityIDs.Length;
    ControlGates.Length = AbilityIDs.Length;
    for (Index = 0; Index < AbilityIDs.Length; ++Index)
    {
        if (!IsCurrentSnapshot(History, HistoryIndex))
            return false;
        VerifiedNames[Index] = '';
        Templates[Index] = none;
        if (Facts[Index * AbilityFactCount + AbilityPresence] == EquipmentPresent)
            Templates[Index] = CurrentPullTemplate(History, HistoryIndex, SubjectID,
                AbilityIDs[Index], TemplateNames[Index], Index, VerifiedNames);
        ControlGates[Index] = DeclaredBindControl(Templates[Index]);
    }
    return IsCurrentSnapshot(History, HistoryIndex);
}

/** Clear all six parallel outputs together on entry and after a stale read. */
private static function ClearPullFacts(out array<int> AbilityIDs, out array<name> FollowupNames,
    out array<int> FollowupIDs, out array<float> Values, out array<int> Status, out array<name> ChainGates)
{
    AbilityIDs.Length = 0;
    FollowupNames.Length = 0;
    FollowupIDs.Length = 0;
    Values.Length = 0;
    Status.Length = 0;
    ChainGates.Length = 0;
}

/** Current authorized installed primary-target pull facts. The identity,
 * follow-up and gate arrays have one entry per ability, Values/Status PullFactCount per
 * row. A resolved follow-up ID is not a forecast of activation. False clears
 * every output. Existing 128-row cap, bounded 32-item scans; no enemy AP,
 * readiness, target delegates, action cache, state mutation or scoring.
 */
static function bool ReadUnitPullFacts(XComGameStateHistory History, int HistoryIndex,
    int ObserverID, int SubjectID, out array<int> AbilityIDs,
    out array<name> FollowupNames, out array<int> FollowupIDs,
    out array<float> Values, out array<int> Status, out array<name> ChainGates)
{
    local XComGameState_Unit Subject;
    local array<name> VerifiedNames;
    local array<name> ControlGates;
    local array<name> TemplateNames;
    local array<int> SourceItemIDs;
    local array<name> AreaStyles;
    local array<int> Facts;
    local array<int> UnknownAbilityIDs;
    local array<name> UnknownScopes;
    local array<name> UnknownClasses;
    local array<X2AbilityTemplate> Templates;
    local int Index;

    ClearPullFacts(AbilityIDs, FollowupNames, FollowupIDs, Values, Status, ChainGates);
    if (!ReadUnitAbilities(History, HistoryIndex, ObserverID, SubjectID, AbilityIDs,
        TemplateNames, SourceItemIDs, AreaStyles, Facts, UnknownAbilityIDs,
        UnknownScopes, UnknownClasses))
        return false;
    if (!CapturePullTemplates(History, HistoryIndex, SubjectID, AbilityIDs, TemplateNames,
        Facts, Templates, VerifiedNames, ControlGates))
    {
        ClearPullFacts(AbilityIDs, FollowupNames, FollowupIDs, Values, Status, ChainGates);
        return false;
    }
    Subject = XComGameState_Unit(History.GetGameStateForObjectID(SubjectID, eReturnType_Reference, HistoryIndex));
    if (Subject == none || Subject.ObjectID != SubjectID || !IsCurrentSnapshot(History, HistoryIndex))
    {
        ClearPullFacts(AbilityIDs, FollowupNames, FollowupIDs, Values, Status, ChainGates);
        return false;
    }
    ChainGates.Length = AbilityIDs.Length;
    FollowupNames.Length = AbilityIDs.Length;
    FollowupIDs.Length = AbilityIDs.Length;
    Values.Length = AbilityIDs.Length * PullFactCount;
    Status.Length = Values.Length;
    for (Index = 0; Index < AbilityIDs.Length; ++Index)
    {
        if (!IsCurrentSnapshot(History, HistoryIndex))
            break;
        FollowupNames[Index] = '';
        ChainGates[Index] = ReadPullMechanism(Subject, Index, Templates, AbilityIDs, VerifiedNames, ControlGates,
            FollowupNames, FollowupIDs, Values, Status);
    }
    if (!IsCurrentSnapshot(History, HistoryIndex))
    {
        ClearPullFacts(AbilityIDs, FollowupNames, FollowupIDs, Values, Status, ChainGates);
        return false;
    }
    return true;
}
