// Source-backed estimates for player-visible hostiles and own public statuses.
// These weights are planner heuristics, not native hit probabilities. Never
// inspect an enemy's current AP, ammo, cooldowns, charges or private AI intent.
class APX_EnemyKnowledge extends Object
    dependson(X2TacticalGameRulesetDataStructures);

const Capability_Control=1;
const Capability_Area=2;
const Capability_Support=4;

// Spread is symmetric around Damage. PlusOne is a percentage chance to add
// one damage, rather than another flat damage term. Crit is deliberately absent.
static function float MeanWeaponDamage(float Damage, int PlusOne)
{
    if (Damage <= 0.0)
        return -1.0;
    return Damage + float(Clamp(PlusOne, 0, 100)) / 100.0;
}

static function float WeaponThreatWeight(float MeanDamage, float Offense)
{
    local float DamageWeight, AimWeight;

    // Missing configuration must preserve the existing geometric risk.
    if (MeanDamage <= 0.0)
        return 1.0;
    DamageWeight = FClamp(MeanDamage / 3.0, 0.75, 1.5);
    AimWeight = 1.0;
    if (Offense > 0.0)
        AimWeight = FClamp(Offense / 65.0, 0.85, 1.15);
    return FClamp(DamageWeight * AimWeight, 0.75, 1.6);
}

// Marked is a displayed penalty on our own unit. Read its installed GameCore
// bonus rather than guessing from the enemy's intent or remaining abilities.
static function int KnownMarkedAimBonus(XComGameState_Unit UnitState)
{
    if (UnitState == none
        || !UnitState.IsUnitAffectedByEffectName(class'X2StatusEffects'.default.MarkedName))
        return 0;
    return class'X2Effect_Marked'.default.ACCURACY_CHANCE_BONUS;
}

static function float MarkedRiskScale(float Bonus)
{
    // A bounded planning weight, not native hit chance or expected damage.
    // Negative or missing bonuses must preserve the unmarked estimate.
    return 1.0 + FClamp(Bonus, 0.0, 50.0) / 100.0;
}

static function float TargetStatusWeight(XComGameState_Unit UnitState)
{
    return MarkedRiskScale(float(KnownMarkedAimBonus(UnitState)));
}

/** Value one confirmed mechanism per category, regardless of template names or duplicates. */
private static function float CapabilityThreatBonus(bool bControl, bool bArea, bool bSupport)
{
    local float Value;

    Value = 0.0;
    if (bControl)
        Value += 0.15;
    if (bArea)
        Value += 0.10;
    if (bSupport)
        Value += 0.10;
    return Value;
}

/** Existing threat scale for exposure, telemetry and multi-target attacks. */
static function float TargetThreatValue(float WeaponWeight, bool bControl,
    bool bArea, bool bSupport, bool bLost)
{
    if (bLost)
        return 0.6;
    return FClamp(WeaponWeight + CapabilityThreatBonus(bControl, bArea, bSupport), 0.75, 1.5);
}

/** Bound gun pressure separately so a strong gun cannot hide a special capability.
 * One turn already earns the ordinary control bonus. Three additional declared
 * turns can add at most 0.075, since actual success and uptime are unknown.
 */
static function float AttackTargetThreatValue(float WeaponWeight, bool bControl,
    bool bArea, bool bSupport, int MindControlTurns)
{
    local float DurationBonus;

    DurationBonus = 0.0;
    if (bControl)
        DurationBonus = 0.025 * float(Max(0, Clamp(MindControlTurns, 0, 4) - 1));
    return FClamp(WeaponWeight, 0.75, 1.5)
        + CapabilityThreatBonus(bControl, bArea, bSupport) + DurationBonus;
}

/** Read loaded primary damage and its flat aim modifier. The negative damage
 * sentinel distinguishes missing/unsupported damage from the aim field.
 */
static function float PrimaryWeaponMeanDamage(XComGameState_Unit Enemy, optional out int WeaponAim)
{
    local XComGameState_Item Weapon;
    local X2WeaponTemplate WeaponTemplate;
    local WeaponDamageValue Damage;

    WeaponAim = 0;
    if (Enemy == none)
        return -1.0;
    Weapon = Enemy.GetPrimaryWeapon();
    if (Weapon == none)
        return -1.0;
    WeaponTemplate = X2WeaponTemplate(Weapon.GetMyTemplate());
    if (WeaponTemplate == none)
        return -1.0;
    // Read the installed template, including its loaded game configuration.
    // This does not roll damage or inspect current ammunition/upgrades.
    Damage = WeaponTemplate.BaseDamage;
    WeaponAim = WeaponTemplate.Aim;
    return MeanWeaponDamage(Damage.Damage, Damage.PlusOne);
}

// Cheap per-contact scalar. Movement searches cache this beside their visible
// enemy list; it intentionally does not scan abilities for every candidate tile.
static function float ThreatWeight(XComGameState_Unit Enemy)
{
    if (Enemy == none)
        return 1.0;
    return WeaponThreatWeight(PrimaryWeaponMeanDamage(Enemy), Enemy.GetCurrentStat(eStat_Offense));
}

static function bool HasPlayerInputTrigger(X2AbilityTemplate Template)
{
    local X2AbilityTrigger Trigger;

    if (Template == none || Template.AbilityTriggers.Length > 16)
        return false;
    foreach Template.AbilityTriggers(Trigger)
    {
        if (X2AbilityTrigger_PlayerInput(Trigger) != none)
            return true;
    }
    return false;
}

static function int EffectCapabilities(X2Effect Effect)
{
    if (Effect == none)
        return 0;
    // Mindspin, panic/stun and sustained hostile binds can remove an action or
    // a squad member. This classifies the effect, not the enemy's species.
    if (Effect.IsA('X2Effect_MindControl') || Effect.IsA('X2Effect_Panicked')
        || Effect.IsA('X2Effect_Stunned') || Effect.IsA('X2Effect_Sustained'))
        return Capability_Control;
    // MarkTarget helps other shooters; PsiReanimation creates another actor.
    // Actual active-link release bonuses remain CombatPlanner's separate work.
    if (Effect.IsA('X2Effect_Marked') || Effect.IsA('X2Effect_SpawnPsiZombie'))
        return Capability_Support;
    return 0;
}

/** Classify only the currently supported multi-target shapes; zero is unrecognized. */
static function int AreaStyleCapability(X2AbilityMultiTargetStyle Style)
{
    if (Style != none
        && (Style.IsA('X2AbilityMultiTarget_Radius')
            || Style.IsA('X2AbilityMultiTarget_Cylinder')
            || Style.IsA('X2AbilityMultiTarget_Cone')
            || Style.IsA('X2AbilityMultiTarget_Line')))
        return Capability_Area;
    return 0;
}

/** Return the declared finite duration of stock mind control in turn ticks.
 * A declaration can select a separate AI base. Target-state extensions and
 * early removal require an actual application, so neither is projected here.
 * Unsupported tick clocks, child effects and custom callbacks earn no duration.
 */
private static function int MindControlNominalTurns(X2Effect Effect, bool bAICaster)
{
    local X2Effect_MindControl Control;

    if (Effect == none || Effect.Class != class'X2Effect_MindControl')
        return 0;
    Control = X2Effect_MindControl(Effect);
    if (!Control.bApplyOnHit || Control.bInfiniteDuration || Control.bCanTickEveryAction
        || Control.bTickWhenApplied || Control.bIgnorePlayerCheckOnTick
        || Control.WatchRule != eGameRule_PlayerTurnBegin
        || Control.TickTriggers.Length != 0 || Control.ApplyOnTick.Length != 0
        || Control.EffectAddedFn != none || Control.EffectTickedFn != none)
        return 0;
    if (bAICaster && Control.iNumTurnsForAI > 0)
        return Control.iNumTurnsForAI;
    return Max(0, Control.iNumTurns);
}

/** Collect known target effects and, on request, the longest supported control
 * declaration. Alternative abilities and duplicate effects are never summed.
 */
private static function int TargetEffectCapabilities(const out array<X2Effect> Effects,
    bool bReadDuration, bool bAICaster, out int MindControlTurns)
{
    local X2Effect Effect;
    local int Flags;

    bReadDuration = bReadDuration && Effects.Length <= 32;
    foreach Effects(Effect)
    {
        Flags = Flags | EffectCapabilities(Effect);
        if (bReadDuration)
            MindControlTurns = Max(MindControlTurns, MindControlNominalTurns(Effect, bAICaster));
    }
    return Flags;
}

/** Potential capabilities from current installed offensive input templates.
 * Duration is optional, uses public controller type and reads no readiness.
 */
static function int CapabilityFlags(XComGameState_Unit Enemy, optional bool bReadDuration,
    optional out int MindControlTurns)
{
    local XComGameStateHistory History;
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local XComGameState_Player Caster;
    local int Flags, HistoryIndex;
    local bool bAICaster;

    MindControlTurns = 0;
    History = `XCOMHISTORY;
    if (History == none || Enemy == none || Enemy.Abilities.Length > 128)
        return 0;
    HistoryIndex = History.GetCurrentHistoryIndex();
    if (bReadDuration)
    {
        Caster = XComGameState_Player(History.GetGameStateForObjectID(
            Enemy.ControllingPlayer.ObjectID, eReturnType_Reference, HistoryIndex));
        bReadDuration = Caster != none && !Caster.bRemoved;
        if (bReadDuration)
            bAICaster = Caster.IsAIPlayer();
    }
    foreach Enemy.Abilities(AbilityRef)
    {
        Ability = XComGameState_Ability(History.GetGameStateForObjectID(
            AbilityRef.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID)
            continue;
        Template = Ability.GetMyTemplate();
        if (Template == none || Template.Hostility != eHostility_Offensive
            || !HasPlayerInputTrigger(Template))
            continue;
        Flags = Flags | AreaStyleCapability(Template.AbilityMultiTargetStyle);
        Flags = Flags | TargetEffectCapabilities(Template.AbilityTargetEffects,
            bReadDuration, bAICaster, MindControlTurns);
        Flags = Flags | TargetEffectCapabilities(Template.AbilityMultiTargetEffects,
            bReadDuration, bAICaster, MindControlTurns);
    }
    if (History != `XCOMHISTORY || History.GetCurrentHistoryIndex() != HistoryIndex)
    {
        MindControlTurns = 0;
        return 0;
    }
    return Flags;
}

/** Select a unique owned, installed melee cone. Multiple references to
 * the same action never create another damage source. */
private static function XComGameState_Ability UnarmedCone(XComGameStateHistory WorldHistory,
    XComGameState_Unit Enemy, out string Detail)
{
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability, Selected;

    Detail = "|cone_gate=roster";
    if (WorldHistory == none || Enemy == none || Enemy.Abilities.Length == 0 || Enemy.Abilities.Length > 64
        || Enemy.bRemoved || Enemy.bRemovedFromPlay || !Enemy.IsAlive() || !Enemy.IsMeleeOnly()
        || WorldHistory.GetGameStateForObjectID(Enemy.ObjectID) != Enemy || Enemy.GetPrimaryWeapon() != none)
        return none;
    foreach Enemy.Abilities(AbilityRef)
    {
        Detail = "|cone_gate=identity|cone_ref=" $ AbilityRef.ObjectID;
        // A tombstone is not an installed attack. Keep checking the
        // live entries, including the conflict check for a second strike.
        if (AbilityRef.ObjectID <= 0)
            continue;
        Ability = XComGameState_Ability(WorldHistory.GetGameStateForObjectID(AbilityRef.ObjectID));
        if (Ability == none || Ability.ObjectID != AbilityRef.ObjectID || Ability.bRemoved
            || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID)
            continue;
        Detail = "|cone_gate=installed_strike";
        if (!class'APX_ConeReplies'.static.InstalledStrike(WorldHistory, Enemy, Ability))
            continue;
        Detail = "|cone_gate=source|cone_ref=" $ Ability.ObjectID;
        if (Ability.SourceWeapon.ObjectID != 0 || Ability.GetSourceWeapon() != none
            || (Selected != none && Selected != Ability))
            return none;
        Selected = Ability;
    }
    if (Selected != none)
        Detail = "|cone_gate=installed_strike";
    return Selected;
}

/** Substitute only a known effect mean for an absent gun. The physical
 * damage, critical increment and terrain strength are different quantities.
 */
private static function float ConeEffectMean(XComGameState_Unit Enemy, out string Detail)
{
    local XComGameStateHistory WorldHistory;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2Effect_ApplyWeaponDamage Impact;
    local WeaponDamageValue Part;
    local int Frame, Low, High, Pierce;

    Detail = "";
    WorldHistory = `XCOMHISTORY;
    if (WorldHistory == none)
        return -1.0;
    Frame = WorldHistory.GetCurrentHistoryIndex();
    Ability = UnarmedCone(WorldHistory, Enemy, Detail);
    if (Ability == none)
        return -1.0;
    Template = Ability.GetMyTemplate();
    Detail = "|cone_gate=impact|cone_ref=" $ Ability.ObjectID;
    if (!class'APX_MeleeReplies'.static.ConeDamage(Template, none, Low, High, Pierce)
        || WorldHistory != `XCOMHISTORY || Frame < 0 || WorldHistory.GetCurrentHistoryIndex() != Frame)
        return -1.0;
    Impact = X2Effect_ApplyWeaponDamage(Template.AbilityTargetEffects[0]);
    Part = Impact.EffectDamageValue;
    Detail = "|cone_source=effect|cone_ability=" $ Ability.ObjectID $ "|cone_base=" $ Part.Damage
        $ "|cone_spread=" $ Part.Spread $ "|cone_plus_one=" $ Part.PlusOne
        $ "|cone_low=" $ Low $ "|cone_high=" $ High $ "|cone_pierce=" $ Pierce
        $ "|cone_crit=" $ Part.Crit $ "|cone_environment=" $ Impact.EnvironmentalDamageAmount;
    return MeanWeaponDamage(Part.Damage, Part.PlusOne);
}

/** Loss of control also removes actions while allies can respond. Mindspin
 * contests current Psi Offense against Will. A visible cone is already
 * weighted by its damage and reach. Neither capability predicts intent.
 */
static function float SoloPressure(XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local bool bMind, bClaws;
    local float Margin;

    if (Soldier == none || Enemy == none || !Soldier.IsEnemyUnit(Enemy)
        || !Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.bRemovedFromPlay)
        return 0.0;
    bMind = Enemy.FindAbility('Mindspin').ObjectID > 0 && !Soldier.IsRobotic()
        && !Soldier.IsImmuneToDamage('Mental');
    bClaws = Enemy.FindAbility('ScythingClaws').ObjectID > 0 && !Soldier.IsImmuneToDamage('Melee');
    if (bMind)
    {
        Margin = Enemy.GetCurrentStat(eStat_PsiOffense) - Soldier.GetCurrentStat(eStat_Will);
        if (!class'APX_LastSoldier'.static.IsAlone(Soldier))
            return FClamp(0.06 + Margin * 0.001, 0.02, 0.10);
        return FClamp(0.12 + Margin * 0.002, 0.04, 0.20);
    }
    if (bClaws && class'APX_LastSoldier'.static.IsAlone(Soldier))
        return 0.06;
    return 0.0;
}

/** Evaluate an already qualified single target from loaded declarations.
 * Current offense is combined with the equipped primary weapon's flat aim.
 * Ability potential only changes the value of an estimated elimination.
 */
static function float AttackTargetThreat(XComGameState_Unit Enemy,
    optional out int WeaponAim, optional out int MindControlTurns, optional out int Flags,
    optional out float MeanDamage, optional out string ConeDetail)
{
    local float Aim, AttackMean;

    ConeDetail = "";

    if (Enemy == none)
        return 1.0;
    MeanDamage = PrimaryWeaponMeanDamage(Enemy, WeaponAim);
    Aim = FMax(1.0, Enemy.GetCurrentStat(eStat_Offense) + float(WeaponAim));
    Flags = CapabilityFlags(Enemy, true, MindControlTurns);
    if (Enemy.GetTeam() == eTeam_TheLost)
        return 0.6;
    AttackMean = MeanDamage;
    if (AttackMean < 0.0 && (Flags & Capability_Area) != 0)
        AttackMean = ConeEffectMean(Enemy, ConeDetail);
    return AttackTargetThreatValue(WeaponThreatWeight(AttackMean, Aim),
        (Flags & Capability_Control) != 0, (Flags & Capability_Area) != 0,
        (Flags & Capability_Support) != 0, MindControlTurns);
}

/** Use installed weapon and effect capabilities. An unseen contact can use
 * its base aim without borrowing a live modifier or a combat-readiness read.
 */
static function float TargetThreat(XComGameState_Unit Enemy, optional bool bBaseAim)
{
    local int Flags;
    local float WeaponWeight;

    if (Enemy == none)
        return 1.0;
    if (bBaseAim)
        WeaponWeight = WeaponThreatWeight(PrimaryWeaponMeanDamage(Enemy), Enemy.GetBaseStat(eStat_Offense));
    else
        WeaponWeight = ThreatWeight(Enemy);
    Flags = CapabilityFlags(Enemy);
    return TargetThreatValue(WeaponWeight, (Flags & Capability_Control) != 0,
        (Flags & Capability_Area) != 0, (Flags & Capability_Support) != 0,
        Enemy.GetTeam() == eTeam_TheLost);
}

// CounterattackPreparation installs Counterattack and a once-per-turn private
// value. Knowing the capability is safe; reading whether it was spent is not.
// SDK counterattack resolution explicitly excludes publicly impaired targets.
static function bool HasMeleeCounter(XComGameState_Unit Enemy)
{
    local StateObjectReference AbilityRef;

    if (Enemy == none || !Enemy.IsAlive() || Enemy.IsImpaired())
        return false;
    AbilityRef = Enemy.FindAbility('CounterattackPreparation');
    if (AbilityRef.ObjectID != 0)
        return true;
    AbilityRef = Enemy.FindAbility('Counterattack');
    return AbilityRef.ObjectID != 0;
}
