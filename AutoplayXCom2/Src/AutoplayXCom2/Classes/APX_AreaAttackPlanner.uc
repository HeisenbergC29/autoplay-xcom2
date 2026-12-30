/** Plan verified explosive, disorientation and decoy throws using native
 * trajectory previews. This planner never submits an action or rolls RNG. */
class APX_AreaAttackPlanner extends Object config(AutoplayXCom2)
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, WorldInfo);

var config int MinimumTargets;
var config int MaxCandidateCenters;
var config float SafetyBufferTiles;
var private XComPrecomputedPath PreviewPath;

struct GrenadeScanDiagnostics
{
    var int Available;
    var int Supported;
    var int Centers;
    var int EdgeCenters;
    var int PairOffsetCenters;
    var int Evaluated;
    var int Accepted;
    var int RangeRejected;
    var int VisibilityRejected;
    var int VisualizerRejected;
    var int TrajectoryRejected;
    var int BlastRejected;
    var int TargetsRejected;
    var int ScoreRejected;
    var int Unsupported;
    var int SingleOpportunities;
    var int SingleRejected;
};

/** One supported grenade offer. Point ordinals start at one in its own
 * center list. Zero means no example of that outcome was observed.
 */
struct GrenadeOfferEvidence
{
    var int Tested;
    var int Accepted;
    var int BestPoint;
    var float BestScore;
    var int RejectedPoint;
    var string BestGeometry;
    var string Stage;
    var string Reason;
};

/** A visible enemy's direct shot opportunity before the next player turn. */
struct MimicShot
{
    var TTile Origin;
    var float RangeUnits;
    var float MaximumDamage;
    var float ProtectionValue;
};

var private GrenadeScanDiagnostics Scan;
var private bool bCollectDiagnostics;
var private string LastScanReason;
var private string LastBlastReason;
var private string ScanBlastReason;
var private string ScanRangeReason;
var private int DeepestRejection;
var private float ScanMinRange;
var private float ScanMaxRange;
var private float NearestAimDistance;
var private string LastBlastLinks;
var private float LastSingleMin;
var private float LastSingleMax;
var private float LastSingleHealth;
var private float LastOrdinaryScore;
var private array<StateObjectReference> ScanVisibleObjects;
var private string LastFootprintGeometry;
var private string ScanBlastBlockerKind;
var private int ScanBlastBlockerID;
var private string ScanBlastBlockerClass;
var private string ScanBlastBlockerGeometry;
var private bool ScanBlastBlockerRadial;
var private int ScanBlastBlockerChildren;
var private bool ScanBlastBlockerSurrounding;
var private float ScanBlastSafeRadius;
var private float LastBlastSafeRadius;
var private string LastEvaluationStage;
var private string LastEvaluationReason;
var private string PreparationReason;
var private name PreparationAvailableCode;
var private int PreparationUnitID;
var private int PreparationAbilityID;
var private int PreparationExpectedTargets;
var private int PreparationFreshTargets;
var private float PreparationImpactDeltaSquared;
var private float PreparationLocationDeltaSquared;

function string GetPreparationDiagnostic()
{
    // Never expose a newly gathered target's identity/count after a failed
    // visibility or collateral check. Fresh counts are set only after success.
    return "reason=" $ PreparationReason $ " unit=" $ PreparationUnitID
        $ " ability_id=" $ PreparationAbilityID $ " available_code=" $ PreparationAvailableCode
        $ " evaluation_stage=" $ LastEvaluationStage $ " evaluation_reason=" $ LastEvaluationReason
        $ " impact_delta_sq=" $ PreparationImpactDeltaSquared
        $ " location_delta_sq=" $ PreparationLocationDeltaSquared
        $ " expected_targets=" $ PreparationExpectedTargets $ " fresh_targets=" $ PreparationFreshTargets;
}

static function bool LandingMatches(float DistanceSquared)
{
    // Preserve the original one-Unreal-unit positional tolerance. Negative or
    // non-numeric distances must not accidentally approve an unknown landing.
    return DistanceSquared >= 0.0 && DistanceSquared <= 1.0;
}

static function bool TargetCountsMatch(int ExpectedCount, int FreshCount)
{
    return ExpectedCount > 0 && ExpectedCount == FreshCount;
}

function bool RejectPreparation(string Reason)
{
    PreparationReason = Reason;
    return false;
}

// One summary per unit/decision, not one log line per candidate center. The
// controller attaches it to that decision's recorder session.
function string GetDiagnosticSummary()
{
    return "available=" $ Scan.Available $ " supported=" $ Scan.Supported
        $ " centers=" $ Scan.Centers $ " edge_centers=" $ Scan.EdgeCenters
        $ " pair_offset_centers=" $ Scan.PairOffsetCenters $ " evaluated=" $ Scan.Evaluated
        $ " accepted=" $ Scan.Accepted $ " range=" $ Scan.RangeRejected
        $ " visibility=" $ Scan.VisibilityRejected $ " visualizer=" $ Scan.VisualizerRejected
        $ " trajectory=" $ Scan.TrajectoryRejected $ " blast=" $ Scan.BlastRejected
        $ " targets=" $ Scan.TargetsRejected $ " score=" $ Scan.ScoreRejected
        $ " unsupported=" $ Scan.Unsupported $ " last=" $ LastScanReason
        $ " range_reason=" $ ScanRangeReason $ " blast_reason=" $ ScanBlastReason
        $ " blast_blocker_kind=" $ ScanBlastBlockerKind $ " blast_blocker_id=" $ ScanBlastBlockerID
        $ " blast_blocker_class=" $ ScanBlastBlockerClass $ " blast_blocker_geometry=" $ ScanBlastBlockerGeometry
        $ " blast_blocker_radial=" $ ScanBlastBlockerRadial $ " blast_blocker_children=" $ ScanBlastBlockerChildren
        $ " blast_blocker_surrounding=" $ ScanBlastBlockerSurrounding $ " blast_safe_radius_units=" $ ScanBlastSafeRadius
        $ " min_range_units=" $ ScanMinRange $ " max_range_units=" $ ScanMaxRange
        $ " nearest_aim_units=" $ NearestAimDistance
        $ " single_opportunities=" $ Scan.SingleOpportunities $ " single_rejected=" $ Scan.SingleRejected
        $ " last_single_min=" $ LastSingleMin $ " last_single_max=" $ LastSingleMax
        $ " last_single_hp=" $ LastSingleHealth $ " last_ordinary_score=" $ LastOrdinaryScore;
}

static function int RejectionPriority(name Stage)
{
    if (Stage == 'score')
        return 7;
    if (Stage == 'targets')
        return 6;
    if (Stage == 'blast')
        return 5;
    if (Stage == 'trajectory')
        return 4;
    if (Stage == 'visualizer')
        return 3;
    if (Stage == 'visibility')
        return 2;
    if (Stage == 'range')
        return 1;
    return 0;
}

function RejectScan(name Stage, string Reason)
{
    // Keep the latest evaluation failure even outside a scan. Preparation uses
    // these fields instead of the previous unit's frozen scan summary.
    LastEvaluationStage = string(Stage);
    LastEvaluationReason = Reason;
    if (!bCollectDiagnostics)
        return;
    // A later out-of-range center must not hide why a valid trajectory failed
    // the collateral checks. Keep the most informative reached stage as well
    // as separate range/blast reasons.
    if (RejectionPriority(Stage) >= DeepestRejection)
    {
        LastScanReason = Reason;
        DeepestRejection = RejectionPriority(Stage);
    }
    if (Stage == 'range')
        ScanRangeReason = Reason;
    if (Stage == 'blast')
        ScanBlastReason = Reason;
    switch (Stage)
    {
    case 'range': ++Scan.RangeRejected; break;
    case 'visibility': ++Scan.VisibilityRejected; break;
    case 'visualizer': ++Scan.VisualizerRejected; break;
    case 'trajectory': ++Scan.TrajectoryRejected; break;
    case 'blast': ++Scan.BlastRejected; break;
    case 'targets': ++Scan.TargetsRejected; break;
    case 'score': ++Scan.ScoreRejected; break;
    default: ++Scan.Unsupported; break;
    }
}

function bool EndScan(bool bFound)
{
    bCollectDiagnostics = false;
    return bFound;
}

// The controller must call Cleanup when its tactical HUD is removed.
function Cleanup()
{
    if (PreviewPath != none)
    {
        PreviewPath.Destroy();
        PreviewPath = none;
    }
}

function bool EnsurePreviewPath()
{
    local WorldInfo World;
    if (PreviewPath != none && !PreviewPath.bDeleteMe)
        return true;
    World = class'WorldInfo'.static.GetWorldInfo();
    if (World == none)
        return false;
    PreviewPath = World.Spawn(class'XComPrecomputedPath');
    if (PreviewPath == none)
        return false;
    PreviewPath.SetHidden(true);
    PreviewPath.ClearPathGraphics();
    return true;
}

/** Confirm the stock non-mental Disorient damage channel, not an item name. */
private static function bool HasOnlyDisorientType(X2Effect Effect)
{
    return Effect != none && Effect.DamageTypes.Length == 1
        && Effect.DamageTypes[0] == class'X2Item_DefaultDamageTypes'.default.DisorientDamageType;
}

/** Zero damage includes armour effects, not only HP damage. */
private static function bool IsZeroUtilityDamage(WeaponDamageValue Damage)
{
    return Damage.Damage == 0 && Damage.Spread == 0 && Damage.PlusOne == 0
        && Damage.Crit == 0 && Damage.Pierce == 0 && Damage.Shred == 0
        && Damage.Rupture == 0;
}

/** Reject stochastic or conditional-on-miss effect variants. */
private static function bool IsPlainUtilityHit(X2Effect Effect)
{
    return Effect != none && Effect.bApplyOnHit && !Effect.bApplyOnMiss
        && Effect.ApplyChance == 0 && Effect.ApplyChanceFn == none
        && Effect.MinStatContestResult == 0 && Effect.MaxStatContestResult == 0;
}

/** Read the actual grenade effect list for this native delivery mode.
 * Only stock-shaped physical disorientation and its zero-damage visual hit
 * qualify. Compare installed status defaults and the stock gameplay delegate;
 * do not execute the effect, its callback or a state builder.
 */
private static function X2Effect_PersistentStatChange ReadFlashbangEffect(
    X2AbilityTemplate Template, X2GrenadeTemplate Grenade)
{
    local array<X2Effect> Effects;
    local X2Effect_PersistentStatChange Status;
    local X2Effect_ApplyWeaponDamage VisualHit;
    local X2Condition_UnitProperty Condition;
    local delegate<X2Effect_Persistent.EffectAdded> StockAdded;

    if (Template == none || Grenade == none || Grenade.Class != class'X2GrenadeTemplate'
        || Template.bUseThrownGrenadeEffects == Template.bUseLaunchedGrenadeEffects
        || Grenade.iEnvironmentDamage != 0 || !IsZeroUtilityDamage(Grenade.BaseDamage)
        || Grenade.ExtraDamage.Length != 0 || Grenade.BonusWeaponEffects.Length != 0)
        return none;
    if (Template.bUseLaunchedGrenadeEffects)
        Effects = Grenade.LaunchedGrenadeEffects;
    else
        Effects = Grenade.ThrownGrenadeEffects;
    if (Effects.Length != 2)
        return none;
    Status = X2Effect_PersistentStatChange(Effects[0]);
    VisualHit = X2Effect_ApplyWeaponDamage(Effects[1]);
    if (Status == none || Status.Class != class'X2Effect_PersistentStatChange'
        || VisualHit == none || VisualHit.Class != class'X2Effect_ApplyWeaponDamage'
        || !IsPlainUtilityHit(Status) || !IsPlainUtilityHit(VisualHit)
        || !HasOnlyDisorientType(Status) || !HasOnlyDisorientType(VisualHit)
        || Status.bAppliesDamage || !VisualHit.bAppliesDamage || !VisualHit.bExplosiveDamage
        || VisualHit.bAlwaysKillsCivilians || VisualHit.bAllowWeaponUpgrade
        || VisualHit.DamageTag != '' || VisualHit.EnvironmentalDamageAmount != 0
        || VisualHit.TargetConditions.Length != 0
        || !IsZeroUtilityDamage(VisualHit.EffectDamageValue))
        return none;

    StockAdded = class'X2StatusEffects'.static.DisorientedAdded;
    if (Status.EffectName != class'X2AbilityTemplateManager'.default.DisorientedName
        || Status.EffectAddedFn != StockAdded || Status.EffectRemovedFn != none
        || Status.EffectTickedFn != none || Status.EffectAppliedEventName != ''
        || Status.GameStateEffectClass != class'XComGameState_Effect'
        || Status.iNumTurns != class'X2StatusEffects'.default.DISORIENTED_TURNS
        || Status.iNumTurns < 1 || Status.iNumTurns > 4
        || Status.WatchRule != eGameRule_PlayerTurnBegin
        || Status.bUseSourcePlayerState || Status.bIgnorePlayerCheckOnTick
        || Status.bInfiniteDuration || Status.bTickWhenApplied
        || !Status.bCanTickEveryAction || !Status.bConvertTurnsToActions
        || Status.TickTriggers.Length != 0 || Status.ApplyOnTick.Length != 0
        || Status.iInitialShedChance != 0 || Status.iPerTurnShedChance != 0
        || Status.bRemoveWhenSourceDies || !Status.bRemoveWhenTargetDies
        || Status.bRemoveWhenSourceDamaged || Status.bRemoveWhenTargetConcealmentBroken
        || Status.bUniqueTarget || Status.bStackOnRefresh || Status.bDupeForSameSourceOnly
        || Status.bEffectForcesBleedout || Status.DuplicateResponse != eDupe_Refresh
        || Status.bIsImpairing || !Status.bIsImpairingMomentarily
        || Status.TargetConditions.Length != 1 || Status.m_aStatChanges.Length != 2)
        return none;

    Condition = X2Condition_UnitProperty(Status.TargetConditions[0]);
    if (Condition == none || Condition.Class != class'X2Condition_UnitProperty'
        || !Condition.ExcludeRobotic || Condition.ExcludeOrganic)
        return none;
    if (Status.m_aStatChanges[0].StatType != eStat_Mobility
        || Status.m_aStatChanges[0].ModOp != MODOP_Addition
        || Status.m_aStatChanges[0].StatAmount != class'X2StatusEffects'.default.DISORIENTED_MOBILITY_ADJUST
        || Status.m_aStatChanges[0].StatAmount >= 0.0
        || Status.m_aStatChanges[1].StatType != eStat_Offense
        || Status.m_aStatChanges[1].ModOp != MODOP_Addition
        || Status.m_aStatChanges[1].StatAmount != class'X2StatusEffects'.default.DISORIENTED_AIM_ADJUST
        || Status.m_aStatChanges[1].StatAmount >= 0.0)
        return none;
    return Status;
}

/** Only stock-shaped indirect throw/launch with an actual owned grenade,
 * one ammo charge and native one-point/consume-all AP cost. Native cache
 * remains the authority for affordability and Salvo-like AP exceptions.
 * The stock conditional proximity-mine shooter effect must be inactive.
 */
private static function bool IsSupportedFlashbang(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, X2GrenadeTemplate Grenade,
    X2AbilityMultiTarget_Radius Radius, XComGameState_Item SourceWeapon,
    XComGameState_Item Ammo)
{
    local X2AbilityTemplate Template;
    local X2AbilityCost_Ammo AmmoCost;
    local X2AbilityCost_ActionPoints APCost;
    local X2AbilityToHitCalc_StandardAim Aim;
    local X2AbilityTarget_Cursor Cursor;
    local X2Condition_AbilitySourceWeapon GrenadeCondition, MineCondition;
    local X2Effect Mine;
    local XComGameState_Item ActiveGrenade;
    local array<name> UpgradeNames;
    local delegate<X2AbilityTemplate.BuildNewGameStateDelegate> StockBuilder, BaseBuilder;

    // The stock grenade factory binds its inherited static builder. Allow the
    // same function through the declaring class or the stock factory class.
    StockBuilder = class'X2Ability_Grenades'.static.TypicalAbility_BuildGameState;
    BaseBuilder = class'X2Ability'.static.TypicalAbility_BuildGameState;
    Template = Ability.GetMyTemplate();
    if (ReadFlashbangEffect(Template, Grenade) == none || Radius == none
        || !Radius.bUseWeaponRadius || !Radius.bUseWeaponBlockingCoverFlag
        || SourceWeapon == none || SourceWeapon.bRemoved
        // The native world-damage effect also adds the launcher's own damage.
        || SourceWeapon.GetItemEnvironmentDamage() != 0
        || SourceWeapon.OwnerStateObject.ObjectID != UnitState.ObjectID
        || Template.AbilityCosts.Length != 2 || Template.AbilityTargetEffects.Length != 0
        || Template.AbilityMultiTargetEffects.Length != 0 || Template.AbilityShooterEffects.Length != 1
        || Template.AbilityMultiTargetConditions.Length != 2 || Template.AbilityTargetConditions.Length != 0
        || Template.bAllowAmmoEffects || Template.bAllowBonusWeaponEffects
        || Template.AbilityEventListeners.Length != 0 || Template.PostActivationEvents.Length != 0
        || Template.bIsPassive || Template.AbilityTriggers.Length != 1
        || Template.AbilityTriggers[0] == none
        || Template.AbilityTriggers[0].Class != class'X2AbilityTrigger_PlayerInput'
        || (Template.BuildNewGameStateFn != StockBuilder && Template.BuildNewGameStateFn != BaseBuilder))
        return false;
    Cursor = X2AbilityTarget_Cursor(Template.AbilityTargetStyle);
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Cursor == none || Cursor.Class != class'X2AbilityTarget_Cursor'
        || !Cursor.bRestrictToWeaponRange
        || Aim == none || Aim.Class != class'X2AbilityToHitCalc_StandardAim'
        || !Aim.bIndirectFire || Aim.bAllowCrit || Aim.bMeleeAttack)
        return false;
    AmmoCost = X2AbilityCost_Ammo(Template.AbilityCosts[0]);
    APCost = X2AbilityCost_ActionPoints(Template.AbilityCosts[1]);
    if (AmmoCost == none || AmmoCost.Class != class'X2AbilityCost_Ammo'
        || AmmoCost.iAmmo != 1 || AmmoCost.bFreeCost || AmmoCost.bConsumeAllAmmo
        || AmmoCost.UseLoadedAmmo != Template.bUseLaunchedGrenadeEffects
        || APCost == none || APCost.Class != class'X2AbilityCost_ActionPoints'
        || APCost.iNumPoints != 1 || !APCost.bConsumeAllPoints || APCost.bFreeCost
        || APCost.bAddWeaponTypicalCost || APCost.bMoveCost
        || AmmoCost.CanAfford(Ability, UnitState) != 'AA_Success'
        || APCost.CanAfford(Ability, UnitState) != 'AA_Success')
        return false;
    if (Template.bUseLaunchedGrenadeEffects)
    {
        if (Ammo == none)
            return false;
        ActiveGrenade = Ammo;
    }
    else
    {
        if (Ammo != none)
            return false;
        ActiveGrenade = SourceWeapon;
    }
    UpgradeNames = ActiveGrenade.GetMyWeaponUpgradeTemplateNames();
    if (ActiveGrenade.bRemoved || ActiveGrenade.OwnerStateObject.ObjectID != UnitState.ObjectID
        || ActiveGrenade.GetMyTemplate() != Grenade || ActiveGrenade.HasLoadedAmmo()
        || UpgradeNames.Length != 0)
        return false;

    if (Template.AbilityMultiTargetConditions[0] == none
        || Template.AbilityMultiTargetConditions[0].Class != class'X2Condition_UnitProperty')
        return false;
    GrenadeCondition = X2Condition_AbilitySourceWeapon(Template.AbilityMultiTargetConditions[1]);
    if (GrenadeCondition == none || GrenadeCondition.Class != class'X2Condition_AbilitySourceWeapon'
        || !GrenadeCondition.CheckGrenadeFriendlyFire)
        return false;
    Mine = Template.AbilityShooterEffects[0];
    if (Mine == none || Mine.Class != class'X2Effect_ProximityMine'
        || Mine.TargetConditions.Length != 1)
        return false;
    MineCondition = X2Condition_AbilitySourceWeapon(Mine.TargetConditions[0]);
    return MineCondition != none && MineCondition.Class == class'X2Condition_AbilitySourceWeapon'
        && MineCondition.MatchGrenadeType == 'ProximityMine'
        && MineCondition.AbilityMeetsCondition(Ability, UnitState) == 'AA_WeaponIncompatible';
}

/** Bound one target's mitigation utility in the ordinary combat-score units.
 * Current exposure is an estimate, never a promise about enemy next actions.
 */
static function float FlashbangThreatValue(float Risk)
{
    if (!(Risk >= 6.0))
        return 0.0;
    return FMin(28.0, 10.0 + Risk * 0.75);
}

/** Require at least two materially affected threats, conserve one limited
 * grenade and its turn-ending AP, cap the total below a good certain kill.
 */
static function float ScoreFlashbangOutcome(int Count, int RequiredTargets, float Utility)
{
    if (Count < Max(2, RequiredTargets) || !(Utility > 18.0))
        return -10000.0;
    return FMin(55.0, Utility - 18.0);
}

/** Check current native immunity/conditions and skip non-material refreshes.
 * Do not consult enemy AP, cooldowns or private intent.
 */
private static function bool IsFreshDisorientationTarget(XComGameState_Unit SourceUnit,
    XComGameState_Ability Ability, X2Effect_PersistentStatChange Status,
    XComGameState_Unit Enemy)
{
    return Enemy != none && Enemy.IsAlive() && !Enemy.bRemoved && !Enemy.bRemovedFromPlay
        && !Enemy.IsRobotic() && !Enemy.IsDisoriented()
        && !Enemy.IsUnitAffectedByEffectName(Status.EffectName)
        && !Enemy.IsIncapacitated() && !Enemy.IsImpaired() && !Enemy.IsStunned()
        && !Enemy.IsPanicked() && !Enemy.IsInStasis() && !Enemy.IsFrozen()
        && !Enemy.IsDazed() && !Enemy.IsInVoidConduit()
        && Status.TargetIsValidForAbility(Enemy, SourceUnit, Ability);
}

/** Score only fresh susceptible visible threats in the already qualified
 * native target list. No damage or cover-opening credit. A mixed unknown or
 * protected target, duplicate, or any nonzero damage preview vetoes utility.
 */
private function float ScoreFlashbang(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, X2GrenadeTemplate Grenade,
    AvailableTarget Target, const out array<StateObjectReference> VisibleEnemies)
{
    local X2Effect_PersistentStatChange Status;
    local X2Effect VisualHit;
    local XComGameState_BaseObject TargetObject;
    local XComGameState_Unit Enemy;
    local StateObjectReference TargetRef;
    local array<int> Seen;
    local WeaponDamageValue MinDamage, MaxDamage, EmptyDamage;
    local int AllowsShield, Count;
    local float Utility, Value;

    Status = ReadFlashbangEffect(Ability.GetMyTemplate(), Grenade);
    if (Status == none || UnitState.IsConcealed() || `XWORLD == none
        || Target.AdditionalTargets.Length > 64)
        return -10000.0;
    if (Ability.GetMyTemplate().bUseLaunchedGrenadeEffects)
        VisualHit = Grenade.LaunchedGrenadeEffects[1];
    else
        VisualHit = Grenade.ThrownGrenadeEffects[1];
    foreach Target.AdditionalTargets(TargetRef)
    {
        if (TargetRef.ObjectID <= 0 || Seen.Find(TargetRef.ObjectID) != INDEX_NONE)
            return -10000.0;
        Seen.AddItem(TargetRef.ObjectID);
        TargetObject = `XCOMHISTORY.GetGameStateForObjectID(TargetRef.ObjectID);
        if (TargetObject == none || class'Helpers'.static.IsObjectiveTarget(TargetRef.ObjectID))
            return -10000.0;
        Enemy = XComGameState_Unit(TargetObject);
        if (Enemy != none && (IsProtectedUnit(UnitState, Enemy)
            || VisibleEnemies.Find('ObjectID', Enemy.ObjectID) == INDEX_NONE))
            return -10000.0;
        if (Enemy == none && XComGameState_Destructible(TargetObject) == none)
            return -10000.0;
        MinDamage = EmptyDamage;
        MaxDamage = EmptyDamage;
        AllowsShield = 0;
        VisualHit.GetDamagePreview(TargetRef, Ability, false, MinDamage, MaxDamage, AllowsShield);
        if (!IsZeroUtilityDamage(MinDamage) || !IsZeroUtilityDamage(MaxDamage))
            return -10000.0;
        if (Enemy == none
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(UnitState, Enemy, VisibleEnemies)
            || !IsFreshDisorientationTarget(UnitState, Ability, Status, Enemy))
            continue;
        Value = FlashbangThreatValue(class'APX_MissionPlanner'.static.ThreatRiskAtTile(
            UnitState, Enemy, UnitState.TileLocation));
        if (Value <= 0.0)
            continue;
        Utility += Value;
        ++Count;
    }
    return ScoreFlashbangOutcome(Count, MinimumTargets, Utility);
}

function bool GetSupportedGrenade(XComGameState_Unit UnitState,
    AvailableAction Action, out XComGameState_Ability Ability,
    out X2GrenadeTemplate Grenade, out X2AbilityMultiTarget_Radius Radius)
{
    local X2AbilityTemplate Template;
    local XComGameState_Item SourceWeapon, Ammo;
    local name AbilityName;

    Ability = none;
    Grenade = none;
    Radius = none;
    if (!Action.bInputTriggered || Action.AvailableCode != 'AA_Success' || !Action.bFreeAim)
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != UnitState.ObjectID)
        return false;
    AbilityName = Ability.GetMyTemplateName();
    if (AbilityName != 'ThrowGrenade' && AbilityName != 'LaunchGrenade')
        return false;
    if (bCollectDiagnostics)
        ++Scan.Available;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.Hostility != eHostility_Offensive
        || Template.TargetingMethod != class'X2TargetingMethod_Grenade'
        || X2AbilityTarget_Cursor(Template.AbilityTargetStyle) == none)
    {
        RejectScan('unsupported', "targeting_contract");
        return false;
    }
    Radius = X2AbilityMultiTarget_Radius(Template.AbilityMultiTargetStyle);
    // Cone and focus-dependent radius subclasses need their own target solver.
    if (Radius == none || Radius.Class != class'X2AbilityMultiTarget_Radius')
    {
        RejectScan('unsupported', "radius_style");
        return false;
    }
    SourceWeapon = Ability.GetSourceWeapon();
    if (SourceWeapon == none)
    {
        RejectScan('unsupported', "source_weapon");
        return false;
    }
    Ammo = Ability.GetSourceAmmo();
    if (Ammo != none)
        Grenade = X2GrenadeTemplate(Ammo.GetMyTemplate());
    else if (Template.bUseLaunchedGrenadeEffects)
        Grenade = X2GrenadeTemplate(SourceWeapon.GetLoadedAmmoTemplate(Ability));
    else if (Template.bUseThrownGrenadeEffects)
        Grenade = X2GrenadeTemplate(SourceWeapon.GetMyTemplate());
    // Recognize control by mechanism, even if an item was given a legacy
    // damage-template name. The established damage allowlist is unchanged.
    if (Grenade != none && ReadFlashbangEffect(Template, Grenade) != none)
    {
        if (!IsSupportedFlashbang(UnitState, Ability, Grenade, Radius, SourceWeapon, Ammo))
        {
            RejectScan('unsupported', "disorientation_delivery_contract");
            return false;
        }
    }
    else if (Grenade == none || (Grenade.DataName != 'FragGrenade' && Grenade.DataName != 'AlienGrenade'))
    {
        RejectScan('unsupported', "grenade_template");
        return false;
    }
    if (bCollectDiagnostics)
        ++Scan.Supported;
    return true;
}

/** Read the installed decoy's HP and verify one player-turn of susceptibility
 * to ordinary shots from the actual spawn's initialization template. */
private static function float ReadMimicHealth(X2Effect_SpawnMimicBeacon Spawn)
{
    local X2CharacterTemplateManager Characters;
    local X2AbilityTemplateManager Abilities;
    local X2CharacterTemplate Character;
    local X2AbilityTemplate Initialize;
    local X2Effect_MimicBeacon Lifetime;

    Characters = class'X2CharacterTemplateManager'.static.GetCharacterTemplateManager();
    Abilities = class'X2AbilityTemplateManager'.static.GetAbilityTemplateManager();
    if (Characters == none || Abilities == none)
        return 0.0;
    Character = Characters.FindCharacterTemplate(Spawn.UnitToSpawnName);
    if (Character == none || !Character.bNeverSelectable || Character.UnitSize != 1
        || Character.Abilities.Find('MimicBeaconInitialize') == INDEX_NONE
        || Character.Abilities.Find('GuaranteedToHit') == INDEX_NONE
        || Character.CharacterBaseStats[eStat_ArmorMitigation] != 0)
        return 0.0;
    Initialize = Abilities.FindAbilityTemplate('MimicBeaconInitialize');
    if (Initialize == none || Initialize.AbilityShooterEffects.Length != 1)
        return 0.0;
    Lifetime = X2Effect_MimicBeacon(Initialize.AbilityShooterEffects[0]);
    if (Lifetime == none || Lifetime.Class != class'X2Effect_MimicBeacon'
        || Lifetime.iNumTurns != 1 || Lifetime.bInfiniteDuration || Lifetime.bTickWhenApplied
        || Lifetime.bIgnorePlayerCheckOnTick || Lifetime.WatchRule != eGameRule_PlayerTurnBegin
        || !Lifetime.CanAbilityHitUnit('StandardShot'))
        return 0.0;
    return Character.CharacterBaseStats[eStat_HP];
}

/** Match an owned, available stock-shaped decoy throw and its actual costs.
 * The native cache and cost checks establish availability for this soldier. */
private static function bool GetSupportedMimicBeacon(XComGameState_Unit Soldier, AvailableAction Action,
    out XComGameState_Ability Ability, out X2AbilityMultiTarget_Radius Radius,
    out float BeaconHealth, out float ResourceCost)
{
    local X2AbilityTemplate Template;
    local X2AbilityTarget_Cursor Cursor;
    local X2Effect_SpawnMimicBeacon Spawn;
    local X2AbilityCost_Ammo AmmoCost;
    local X2AbilityCost_ActionPoints APCost;
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;

    if (!Action.bInputTriggered || Action.AvailableCode != 'AA_Success' || !Action.bFreeAim
        || Soldier.IsConcealed())
        return false;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return false;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.Hostility != eHostility_Neutral
        || Template.TargetingMethod != class'X2TargetingMethod_MimicBeacon'
        || Template.AbilityToHitCalc == none || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_DeadEye'
        || !Template.bUseThrownGrenadeEffects || Template.bUseLaunchedGrenadeEffects
        || Template.AbilityTargetEffects.Length != 0 || Template.AbilityMultiTargetEffects.Length != 0
        || Template.AbilityShooterEffects.Length != 2 || Template.AbilityCosts.Length != 2
        || Template.AbilityShooterEffects[1] == none
        || Template.AbilityShooterEffects[1].Class != class'X2Effect_BreakUnitConcealment')
        return false;
    Cursor = X2AbilityTarget_Cursor(Template.AbilityTargetStyle);
    Radius = X2AbilityMultiTarget_Radius(Template.AbilityMultiTargetStyle);
    Spawn = X2Effect_SpawnMimicBeacon(Template.AbilityShooterEffects[0]);
    if (Cursor == none || Cursor.Class != class'X2AbilityTarget_Cursor' || !Cursor.bRestrictToWeaponRange
        || Radius == none || Radius.Class != class'X2AbilityMultiTarget_Radius' || !Radius.bUseWeaponRadius
        || Spawn == none || Spawn.Class != class'X2Effect_SpawnMimicBeacon'
        || !Spawn.bApplyOnHit || Spawn.ApplyChance != 0 || Spawn.ApplyChanceFn != none || Spawn.TargetConditions.Length != 0
        || Spawn.UnitToSpawnName != 'MimicBeacon' || Spawn.iNumTurns != 1 || Spawn.bInfiniteDuration
        || Spawn.bTickWhenApplied || Spawn.bIgnorePlayerCheckOnTick || Spawn.WatchRule != eGameRule_PlayerTurnBegin)
        return false;
    AmmoCost = X2AbilityCost_Ammo(Template.AbilityCosts[0]);
    APCost = X2AbilityCost_ActionPoints(Template.AbilityCosts[1]);
    if (AmmoCost == none || AmmoCost.Class != class'X2AbilityCost_Ammo'
        || AmmoCost.iAmmo != 1 || AmmoCost.bFreeCost || AmmoCost.bConsumeAllAmmo || AmmoCost.UseLoadedAmmo
        || APCost == none || APCost.Class != class'X2AbilityCost_ActionPoints'
        || APCost.iNumPoints != 1 || APCost.bFreeCost || APCost.bMoveCost || APCost.bAddWeaponTypicalCost
        || AmmoCost.CanAfford(Ability, Soldier) != 'AA_Success' || APCost.CanAfford(Ability, Soldier) != 'AA_Success')
        return false;
    Item = Ability.GetSourceWeapon();
    if (Item == none || Item.bRemoved || Item.OwnerStateObject.ObjectID != Soldier.ObjectID
        || Item.Ammo < 1 || Ability.GetSourceAmmo() != none)
        return false;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || Weapon.Class != class'X2WeaponTemplate' || Weapon.iRange <= 0
        || Weapon.iEnvironmentDamage != 0 || !IsZeroUtilityDamage(Weapon.BaseDamage)
        || Weapon.ExtraDamage.Length != 0 || Weapon.BonusWeaponEffects.Length != 0)
        return false;
    BeaconHealth = ReadMimicHealth(Spawn);
    ResourceCost = 10.0;
    if (Item.Ammo == AmmoCost.iAmmo)
        ResourceCost += 8.0;
    if (Soldier.NumActionPoints() > 1 && APCost.ConsumeAllPoints(Ability, Soldier))
        ResourceCost += 6.0;
    return BeaconHealth > 0.0;
}

/** A stationary point-to-point opportunity under the known weapon/sight envelope.
 * This geometric probe is shared by the protected soldier and the proposed decoy. */
private static function bool HasMimicShotLine(TTile Origin, TTile Target, float RangeUnits)
{
    local GameRulesCache_VisibilityInfo Visibility;

    return RangeUnits > 0.0 && VSizeSq(`XWORLD.GetPositionFromTileCoordinates(Origin)
        - `XWORLD.GetPositionFromTileCoordinates(Target)) <= Square(RangeUnits)
        && `XWORLD.CanSeeTileToTile(Origin, Target, Visibility);
}

/** Price one potential hit using HP removed and the chance of losing the soldier.
 * Values are in planner score units, with one loss bonus per threatening enemy. */
private static function float MimicProtectionValue(float HitDamage, float Health, float AimPercent)
{
    local float Chance, Value;

    if (HitDamage <= 0.0 || Health <= 0.0 || AimPercent <= 0.0)
        return 0.0;
    Chance = FMin(100.0, AimPercent) * 0.01;
    Value = 13.0 * FMin(HitDamage, Health);
    if (HitDamage >= Health)
        Value += 32.0;
    return Value * Chance;
}

/** Read one ranged enemy's standard shot from public template data. Preserve
 * shots with zero protection value because they can still destroy the beacon. */
private static function bool ReadMimicShot(XComGameState_Unit Enemy,
    const out array<XComGameState_Unit> Soldiers, out MimicShot Shot)
{
    local XComGameState_Ability StandardShot;
    local X2AbilityTemplate Template;
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local XComGameState_Unit Soldier;
    local X2AbilityToHitCalc_StandardAim Aim;
    local ECoverType Cover;
    local vector EnemyPosition, SoldierPosition;
    local float Angle, MinRange, WeaponRange, AimPercent, Health, HitDamage;

    if (Enemy.IsMeleeOnly() || Enemy.IsImpaired() || Enemy.IsPanicked()
        || Enemy.IsStunned() || Enemy.IsInStasis() || Enemy.IsFrozen()
        || Enemy.IsDazed() || Enemy.IsInVoidConduit()
        || Enemy.FindAbility('AlienRulerActionSystem').ObjectID > 0)
        return false;
    StandardShot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Enemy.FindAbility('StandardShot').ObjectID));
    if (StandardShot == none || StandardShot.OwnerStateObject.ObjectID != Enemy.ObjectID)
        return false;
    Template = StandardShot.GetMyTemplate();
    if (Template == none || Template.AbilityMultiTargetStyle != none || Template.AbilityTargetStyle == none
        || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
        return false;
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Aim == none || Aim.Class != class'X2AbilityToHitCalc_StandardAim' || Aim.bMeleeAttack || Aim.bIndirectFire)
        return false;
    Item = StandardShot.GetSourceWeapon();
    if (Item == none || Item.bRemoved || Item.OwnerStateObject.ObjectID != Enemy.ObjectID)
        return false;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none)
        return false;
    StandardShot.GetValidWeaponRange(MinRange, WeaponRange);
    Shot.Origin = Enemy.TileLocation;
    Shot.RangeUnits = Enemy.GetCurrentStat(eStat_SightRadius) * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER;
    if (WeaponRange > 0.0)
        Shot.RangeUnits = FMin(Shot.RangeUnits, WeaponRange);
    Shot.MaximumDamage = class'APX_MissionPlanner'.static.CivilianNominalHit(Weapon.BaseDamage.Damage,
        Weapon.BaseDamage.Spread, Weapon.BaseDamage.PlusOne, Weapon.BaseDamage.Pierce, 0.0);
    if (MinRange > 0.0 || Shot.RangeUnits <= 0.0 || Shot.MaximumDamage <= 0.0)
        return false;
    Shot.MaximumDamage += float(Max(0, Weapon.BaseDamage.Crit));
    Shot.ProtectionValue = 0.0;
    foreach Soldiers(Soldier)
    {
        if (!HasMimicShotLine(Shot.Origin, Soldier.TileLocation, Shot.RangeUnits))
            continue;
        AimPercent = Enemy.GetCurrentStat(eStat_Offense) - Soldier.GetCurrentStat(eStat_Defense);
        if (Soldier.GetMyTemplate().bCanTakeCover && !Aim.bIgnoreCoverBonus)
        {
            EnemyPosition = `XWORLD.GetPositionFromTileCoordinates(Shot.Origin);
            SoldierPosition = `XWORLD.GetPositionFromTileCoordinates(Soldier.TileLocation);
            Cover = `XWORLD.GetCoverTypeForTarget(EnemyPosition, SoldierPosition, Angle);
            if (Cover == CT_Standing)
                AimPercent -= Aim.HIGH_COVER_BONUS;
            else if (Cover == CT_MidLevel)
                AimPercent -= Aim.LOW_COVER_BONUS;
        }
        Health = Soldier.GetCurrentStat(eStat_HP) + Soldier.GetCurrentStat(eStat_ShieldHP);
        HitDamage = FMax(1.0, float(Weapon.BaseDamage.Damage)
            - FMax(0.0, Soldier.GetArmorMitigationForUnitFlag() - float(Weapon.BaseDamage.Pierce)));
        Shot.ProtectionValue = FMax(Shot.ProtectionValue, MimicProtectionValue(HitDamage, Health, AimPercent));
    }
    return true;
}

/** Snapshot at most 8 exposed soldiers and 12 visible enemies. An existing
 * friendly decoy takes precedence. Partial snapshots beyond these caps decline. */
private static function bool CollectMimicShots(XComGameState_Unit SourceUnit,
    const out array<StateObjectReference> VisibleEnemies, out array<MimicShot> Shots)
{
    local XComGameState_Unit Other, Enemy;
    local array<XComGameState_Unit> Soldiers;
    local array<int> Seen;
    local StateObjectReference EnemyRef;
    local MimicShot Shot;
    local int Visited;
    local bool bHasPressure;

    Shots.Length = 0;
    if (VisibleEnemies.Length > 12)
        return false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Other)
    {
        if (++Visited > 128)
            return false;
        if (Other == none || !Other.IsAlive() || Other.bRemoved || Other.bRemovedFromPlay
            || !SourceUnit.IsFriendlyUnit(Other))
            continue;
        if (Other.GetMyTemplateName() == 'MimicBeacon')
            return false;
        if (!Other.IsSoldier() || Other.IsBleedingOut() || Other.IsConcealed() || Other.GetMyTemplate() == none)
            continue;
        Soldiers.AddItem(Other);
        if (Soldiers.Length > 8)
            return false;
    }
    foreach VisibleEnemies(EnemyRef)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (Seen.Find(EnemyRef.ObjectID) != INDEX_NONE
            || Enemy == none || Enemy.bRemoved || Enemy.bRemovedFromPlay || Enemy.GetMyTemplate() == none
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(SourceUnit, Enemy, VisibleEnemies)
            || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(SourceUnit, Enemy)
            || !ReadMimicShot(Enemy, Soldiers, Shot))
            continue;
        Seen.AddItem(EnemyRef.ObjectID);
        Shots.AddItem(Shot);
        if (Shot.ProtectionValue > 0.0)
            bHasPressure = true;
    }
    return bHasPressure;
}

/** Discount one turn of protection by decoy HP and the real resource costs.
 * The capacity fraction is a heuristic for unknown attack order, not a count
 * of guaranteed redirections. Only conservative direct-shot estimates enter. */
private static function float ScoreMimicOutcome(float Utility, float IncomingDamage, float BeaconHealth,
    float ResourceCost)
{
    local float Score;

    if (Utility <= 0.0 || IncomingDamage <= 0.0 || BeaconHealth <= 0.0)
        return -10000.0;
    Score = Utility * FMin(1.0, BeaconHealth / IncomingDamage) - ResourceCost;
    if (Score <= 0.0)
        return -10000.0;
    return FMin(95.0, Score);
}

/** Check the snapped projectile impact and build the native cursor payload.
 * An empty additional-target list is legal for a spawn on empty floor. */
private function bool EvaluateMimicImpact(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    X2AbilityMultiTarget_Radius Radius, vector Impact, const out array<MimicShot> Shots,
    float BeaconHealth, float ResourceCost,
    out AvailableTarget Target, out array<vector> Locations, out float Score)
{
    local AvailableTarget EmptyTarget;
    local TTile Floor;
    local MimicShot Shot;
    local float Utility, Incoming;

    Target = EmptyTarget;
    Locations.Length = 0;
    Score = -10000.0;
    if (!`XWORLD.GetFloorTileForPosition(Impact, Floor) || Floor == Soldier.TileLocation
        || !`XWORLD.CanUnitsEnterTile(Floor) || `XWORLD.AreOtherUnitsOnTile(Floor, Soldier)
        || class'APX_HazardKnowledge'.static.HasBlockingHazard(Soldier, Floor))
    {
        RejectScan('targets', "mimic_landing_blocked");
        return false;
    }
    foreach Shots(Shot)
    {
        if (HasMimicShotLine(Shot.Origin, Floor, Shot.RangeUnits))
        {
            Utility += Shot.ProtectionValue;
            Incoming += Shot.MaximumDamage;
        }
    }
    Score = ScoreMimicOutcome(Utility, Incoming, BeaconHealth, ResourceCost);
    if (Score <= 0.0)
    {
        RejectScan('score', "mimic_no_worthwhile_protection");
        return false;
    }
    Ability.GatherAdditionalAbilityTargetsForLocation(Impact, Target);
    if (Target.PrimaryTarget.ObjectID != 0 || Target.AdditionalTargets.Length > 64
        || Radius.CheckFilteredMultiTargets(Ability, Target) != 'AA_Success')
    {
        RejectScan('targets', "mimic_native_target_filter");
        return false;
    }
    Ability.GatherAbilityTargetLocationsForLocation(Impact, Target, Locations);
    return Locations.Length == 1 && LandingMatches(VSizeSq(Impact - Locations[0]));
}

/** Sample open floor toward observed firing lines and around the thrower.
 * At most 12 sampled aims reach the shared native trajectory preview. */
private function BuildMimicCenters(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    const out array<MimicShot> Shots, out array<vector> Centers)
{
    local vector Origin, Delta;
    local float MinRange, MaxRange, Distance, Step;
    local MimicShot Shot;

    Centers.Length = 0;
    Origin = `XWORLD.GetPositionFromTileCoordinates(Soldier.TileLocation);
    Step = class'XComWorldData'.const.WORLD_StepSize;
    AddCenter(Origin + vect(1,0,0) * (2.0 * Step), Centers);
    AddCenter(Origin - vect(1,0,0) * (2.0 * Step), Centers);
    AddCenter(Origin + vect(0,1,0) * (2.0 * Step), Centers);
    AddCenter(Origin - vect(0,1,0) * (2.0 * Step), Centers);
    Ability.GetValidWeaponRange(MinRange, MaxRange);
    foreach Shots(Shot)
    {
        if (Centers.Length >= 12)
            break;
        Delta = `XWORLD.GetPositionFromTileCoordinates(Shot.Origin) - Origin;
        Distance = VSize(Delta);
        if (Distance >= 3.0 * Step && MaxRange > 0.0)
            AddCenter(Origin + Normal(Delta) * FMin(Distance * 0.5, MaxRange * 0.8), Centers);
    }
}

function bool IsLegalLocation(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, vector Location)
{
    local XGUnit Visualizer;
    local float MinRange, MaxRange, Distance;
    local TTile Tile;

    Visualizer = XGUnit(UnitState.GetVisualizer());
    if (Visualizer == none)
    {
        RejectScan('visualizer', "unit_visualizer");
        return false;
    }
    Ability.GetValidWeaponRange(MinRange, MaxRange);
    Distance = VSize(Location - Visualizer.GetGameStateLocation());
    if (bCollectDiagnostics)
    {
        ScanMinRange = MinRange;
        ScanMaxRange = MaxRange;
        if (NearestAimDistance < 0.0 || Distance < NearestAimDistance)
            NearestAimDistance = Distance;
    }
    if (Distance < MinRange || (MaxRange > 0.0 && Distance >= MaxRange))
    {
        RejectScan('range', "outside_weapon_range");
        return false;
    }
    Tile = `XWORLD.GetTileCoordinatesFromPosition(Location);
    // Never choose blind grenade targets, even when a native cursor permits it.
    if (!class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
        UnitState.ControllingPlayer.ObjectID, Tile))
    {
        RejectScan('visibility', "landing_not_visible");
        return false;
    }
    return true;
}

function bool ComputeImpact(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, vector AimLocation,
    XComPrecomputedPath PathActor, out vector Impact)
{
    local XComGameState_Item SourceWeapon;
    local XGWeapon WeaponVisualizer;
    local XComWeapon WeaponEntity;
    local X2WeaponTemplate WeaponTemplate;
    local XGUnit UnitVisualizer;
    local TTile SnapTile;

    if (PathActor == none)
    {
        RejectScan('trajectory', "preview_path_unavailable");
        return false;
    }
    if (!IsLegalLocation(UnitState, Ability, AimLocation))
        return false;
    SourceWeapon = Ability.GetSourceWeapon();
    if (SourceWeapon == none)
    {
        RejectScan('unsupported', "source_weapon");
        return false;
    }
    WeaponVisualizer = XGWeapon(SourceWeapon.GetVisualizer());
    WeaponTemplate = X2WeaponTemplate(SourceWeapon.GetMyTemplate());
    if (WeaponTemplate == none)
    {
        RejectScan('unsupported', "weapon_template");
        return false;
    }
    // Stock grenade targeting initializes the stowed item's visualizer/entity
    // on demand. The player need not manually open grenade targeting first.
    UnitVisualizer = XGUnit(UnitState.GetVisualizer());
    if (UnitVisualizer == none)
    {
        RejectScan('visualizer', "unit_visualizer");
        return false;
    }
    if (WeaponVisualizer == none)
    {
        class'XGItem'.static.CreateVisualizer(SourceWeapon);
        WeaponVisualizer = XGWeapon(SourceWeapon.GetVisualizer());
    }
    if (WeaponVisualizer == none)
    {
        RejectScan('visualizer', "grenade_visualizer");
        return false;
    }
    WeaponEntity = WeaponVisualizer.GetEntity();
    if (WeaponEntity == none)
        WeaponEntity = XComWeapon(WeaponVisualizer.CreateEntity(SourceWeapon));
    if (WeaponEntity == none)
    {
        RejectScan('visualizer', "grenade_entity");
        return false;
    }
    if (WeaponEntity.m_kPawn == none)
        WeaponEntity.m_kPawn = UnitVisualizer.GetPawn();
    if (WeaponEntity.m_kPawn == none)
    {
        RejectScan('visualizer', "throwing_pawn");
        return false;
    }

    // Same native pipeline as XGAIBehavior.PrecomputeGrenadePath. Use a private
    // hidden actor while evaluating; only PrepareForActivation touches the global
    // path whose projectile events the normal ability context will consume.
    PathActor.bOverrideSourceTargetFromSocketLocation = false;
    PathActor.bUseOverrideSourceLocation = false;
    PathActor.m_bBlasterBomb = false;
    PathActor.iNumKeyframes = 0;
    PathActor.TouchEvents.Length = 0;
    PathActor.ClearOverrideTargetLocation();
    PathActor.SetWeaponAndTargetLocation(WeaponEntity, UnitState.GetTeam(),
        AimLocation, WeaponTemplate.WeaponPrecomputedPathData);
    PathActor.CalculateTrajectoryToTarget(WeaponTemplate.WeaponPrecomputedPathData);
    if (PathActor.iNumKeyframes <= 0)
    {
        RejectScan('trajectory', "no_trajectory");
        return false;
    }
    if (!TrajectoryIsSafe(PathActor))
    {
        RejectScan('trajectory', "unsafe_trajectory");
        return false;
    }
    Impact = PathActor.GetEndPosition();
    // Match stock X2TargetingMethod_Grenade.GetSplashRadiusCenter's tile snap.
    SnapTile = `XWORLD.GetTileCoordinatesFromPosition(Impact);
    while (SnapTile.Z >= 0 && !`XWORLD.GetFloorPositionForTile(SnapTile, Impact))
        --SnapTile.Z;
    if (SnapTile.Z < 0)
    {
        RejectScan('trajectory', "no_landing_floor");
        return false;
    }
    return IsLegalLocation(UnitState, Ability, Impact);
}

function bool IsProtectedUnit(XComGameState_Unit SourceUnit, XComGameState_Unit OtherUnit)
{
    if (OtherUnit == none || OtherUnit.bRemoved || OtherUnit.bRemovedFromPlay)
        return false;
    if (OtherUnit.GetMyTemplate() == none)
        return true;
    // A GREMLIN's cosmetic state has no separate gameplay body. Its real owner
    // is checked independently; a missing cosmetic visibility footprint must
    // not reject every grenade on the map.
    if (OtherUnit.GetMyTemplate().bIsCosmetic)
        return false;
    // Also preserve recoverable friendly bodies, not just living soldiers.
    return !SourceUnit.IsEnemyUnit(OtherUnit) || OtherUnit.IsCivilian()
        || OtherUnit.GetMyTemplateName() == 'HostileVIPCivilian'
        || class'APX_CombatPlanner'.static.IsReclaimableControlledSquadmate(SourceUnit, OtherUnit)
        || class'Helpers'.static.IsObjectiveTarget(OtherUnit.ObjectID);
}

// Bounds are observational, not forced into a refreshed state. Invalid/stale
// geometry remains a blocker; a point plus arbitrary padding cannot enclose a
// large or offset objective prop.
static function bool FiniteGeometryCoordinate(float Value)
{
    // Comparisons also reject NaN/infinity; this bound exceeds tactical worlds.
    return Value >= -100000000.0 && Value <= 100000000.0;
}

static function bool RectangleNearImpact(float ImpactX, float ImpactY,
    float MinX, float MinY, float MaxX, float MaxY, float SafeRadius,
    bool bBoundsKnown)
{
    local float DeltaX, DeltaY;
    if (!bBoundsKnown || MinX > MaxX || MinY > MaxY || SafeRadius < 0.0)
        return true;
    if (!FiniteGeometryCoordinate(ImpactX) || !FiniteGeometryCoordinate(ImpactY))
        return true;
    if (!FiniteGeometryCoordinate(MinX) || !FiniteGeometryCoordinate(MinY))
        return true;
    if (!FiniteGeometryCoordinate(MaxX) || !FiniteGeometryCoordinate(MaxY))
        return true;
    if (!FiniteGeometryCoordinate(SafeRadius))
        return true;
    DeltaX = FMax(0.0, FMax(MinX - ImpactX, ImpactX - MaxX));
    DeltaY = FMax(0.0, FMax(MinY - ImpactY, ImpactY - MaxY));
    // No Z test: also protect units/props in the same vertical column.
    return DeltaX * DeltaX + DeltaY * DeltaY <= SafeRadius * SafeRadius;
}

static function bool UsableGeometryBox(box Bounds)
{
    return Bounds.IsValid != 0
        && FiniteGeometryCoordinate(Bounds.Min.X) && FiniteGeometryCoordinate(Bounds.Min.Y)
        && FiniteGeometryCoordinate(Bounds.Min.Z) && FiniteGeometryCoordinate(Bounds.Max.X)
        && FiniteGeometryCoordinate(Bounds.Max.Y) && FiniteGeometryCoordinate(Bounds.Max.Z)
        && Bounds.Min.X <= Bounds.Max.X && Bounds.Min.Y <= Bounds.Max.Y
        && Bounds.Min.Z <= Bounds.Max.Z && VSizeSq(Bounds.Max - Bounds.Min) > 0.0;
}

function bool TryGetObjectiveGeometry(XComGameState_Destructible KnownState, out box GeometryBounds)
{
    local XComDestructibleActor Visualizer;
    local XComInteractiveLevelActor Interactive;
    local PrimitiveComponent Component;
    local StaticMeshComponent StaticMesh;
    local SkeletalMeshComponent SkeletalMesh;
    local array<PrimitiveComponent> CheckedComponents;
    local box ComponentBounds;
    local int NumComponents;

    GeometryBounds.IsValid = 0;
    if (KnownState == none || KnownState.bRemoved || KnownState.ObjectID <= 0)
        return false;
    Visualizer = XComDestructibleActor(KnownState.GetVisualizer());
    if (Visualizer == none || Visualizer.bDeleteMe || Visualizer.ObjectID != KnownState.ObjectID)
        return false;

    // Stock GetComponentsBoundingBox only includes colliding components. Union
    // all attached gameplay meshes as well, including noncolliding door panels.
    Visualizer.GetComponentsBoundingBox(GeometryBounds);
    if (!UsableGeometryBox(GeometryBounds))
        GeometryBounds.IsValid = 0;
    foreach Visualizer.AllOwnedComponents(class'PrimitiveComponent', Component)
    {
        if (++NumComponents > 64)
            return false;
        StaticMesh = StaticMeshComponent(Component);
        SkeletalMesh = SkeletalMeshComponent(Component);
        if (StaticMesh != none && StaticMesh.StaticMesh == none)
            continue;
        if (SkeletalMesh != none && SkeletalMesh.SkeletalMesh == none)
            continue;
        if (MeshComponent(Component) == none && !Component.CollideActors)
            continue;
        // Unknown mesh types have no verified asset/extent contract here.
        if (MeshComponent(Component) != none && StaticMesh == none && SkeletalMesh == none)
            return false;
        if (Component.Owner != Visualizer || !Component.bAttached
            || Component.bNeedsReattach || Component.bNeedsUpdateTransform)
            return false;
        ComponentBounds.Min = Component.Bounds.Origin - Component.Bounds.BoxExtent;
        ComponentBounds.Max = Component.Bounds.Origin + Component.Bounds.BoxExtent;
        ComponentBounds.IsValid = 1;
        if (!UsableGeometryBox(ComponentBounds))
            return false;
        CheckedComponents.AddItem(Component);
        if (GeometryBounds.IsValid == 0)
            GeometryBounds = ComponentBounds;
        else
        {
            GeometryBounds.Min.X = FMin(GeometryBounds.Min.X, ComponentBounds.Min.X);
            GeometryBounds.Min.Y = FMin(GeometryBounds.Min.Y, ComponentBounds.Min.Y);
            GeometryBounds.Min.Z = FMin(GeometryBounds.Min.Z, ComponentBounds.Min.Z);
            GeometryBounds.Max.X = FMax(GeometryBounds.Max.X, ComponentBounds.Max.X);
            GeometryBounds.Max.Y = FMax(GeometryBounds.Max.Y, ComponentBounds.Max.Y);
            GeometryBounds.Max.Z = FMax(GeometryBounds.Max.Z, ComponentBounds.Max.Z);
        }
    }
    // Explicit references must have been seen by the native recursive iterator;
    // otherwise a missing detached panel would silently shrink the footprint.
    if (Visualizer.StaticMeshComponent != none && Visualizer.StaticMeshComponent.StaticMesh != none
        && CheckedComponents.Find(Visualizer.StaticMeshComponent) == INDEX_NONE)
        return false;
    if (Visualizer.SkeletalMeshComponent != none && Visualizer.SkeletalMeshComponent.SkeletalMesh != none
        && CheckedComponents.Find(Visualizer.SkeletalMeshComponent) == INDEX_NONE)
        return false;
    Interactive = XComInteractiveLevelActor(Visualizer);
    if (Interactive != none)
    {
        if (Interactive.Mesh != none && Interactive.Mesh.StaticMesh != none
            && CheckedComponents.Find(Interactive.Mesh) == INDEX_NONE)
            return false;
        if (Interactive.AttachedMesh1 != none && Interactive.AttachedMesh1.StaticMesh != none
            && CheckedComponents.Find(Interactive.AttachedMesh1) == INDEX_NONE)
            return false;
        if (Interactive.AttachedMesh2 != none && Interactive.AttachedMesh2.StaticMesh != none
            && CheckedComponents.Find(Interactive.AttachedMesh2) == INDEX_NONE)
            return false;
    }
    return CheckedComponents.Length > 0 && UsableGeometryBox(GeometryBounds);
}

function bool FootprintNearImpact(X2GameRulesetVisibilityInterface VisibleObject,
    vector Impact, float SafeRadius, optional XComGameState_BaseObject KnownState)
{
    local array<TTile> Tiles;
    local TTile Tile;
    local vector Delta;
    local XComGameState_Unit UnitState;
    local box GeometryBounds;
    local bool bUnitFallback, bNear;

    LastFootprintGeometry = "no_interface";
    if (`XWORLD == none)
        return true;
    if (VisibleObject != none)
    {
        VisibleObject.GetVisibilityLocation(Tiles);
        LastFootprintGeometry = "empty_footprint";
    }
    if (Tiles.Length == 0)
    {
        if (KnownState == none || KnownState.bRemoved || KnownState.ObjectID <= 0)
            return true;
        UnitState = XComGameState_Unit(KnownState);
        if (UnitState != none)
        {
            if (`XWORLD.IsTileOutOfRange(UnitState.TileLocation))
                return true;
            // Native occupied tiles include large UnitSize; never substitute
            // only the anchor tile of an empty unit footprint.
            UnitState.GetVisibilityForLocation(UnitState.TileLocation, Tiles);
            bUnitFallback = true;
            LastFootprintGeometry = "empty_unit_footprint";
            if (Tiles.Length == 0)
                return true;
        }
        else
        {
            LastFootprintGeometry = "unknown_objective_bounds";
            if (!TryGetObjectiveGeometry(XComGameState_Destructible(KnownState), GeometryBounds))
                return true;
            bNear = RectangleNearImpact(Impact.X, Impact.Y, GeometryBounds.Min.X,
                GeometryBounds.Min.Y, GeometryBounds.Max.X, GeometryBounds.Max.Y,
                SafeRadius, true);
            LastFootprintGeometry = bNear ? "near_objective_bounds" : "clear_objective_bounds";
            return bNear;
        }
    }
    foreach Tiles(Tile)
    {
        if (`XWORLD.IsTileOutOfRange(Tile))
        {
            LastFootprintGeometry = "invalid_footprint_tile";
            return true;
        }
        Delta = `XWORLD.GetPositionFromTileCoordinates(Tile) - Impact;
        Delta.Z = 0.0;
        if (VSizeSq(Delta) <= Square(SafeRadius))
        {
            LastFootprintGeometry = bUnitFallback ? "near_unit_occupied_tiles" : "near_footprint";
            return true;
        }
    }
    LastFootprintGeometry = bUnitFallback ? "clear_unit_occupied_tiles" : "clear_footprint";
    return false;
}

function bool HasDangerousScenery(Actor TargetActor)
{
    local XComDestructibleActor Destructible;
    Destructible = XComDestructibleActor(TargetActor);
    if (Destructible == none)
        return false;
    // Avoid secondary blasts and destruction propagated to unpreviewed child
    // objects. This deliberately rejects some otherwise useful grenade throws.
    return Destructible.HasRadialDamage() || Destructible.bDestroysSurroundingArea
        || Destructible.AffectedChildren.Length > 0;
}

// Diagnostics do not relax protection. Only own or currently player-visible
// blocker identities are disclosed; hidden civilians retain redacted identity.
function bool RejectBlast(string Reason, optional XComGameState_Unit SourceUnit,
    optional XComGameState_BaseObject BlockerObject, optional Actor BlockerActor,
    optional string Kind, optional string Geometry)
{
    local XComGameState_Unit BlockerUnit;
    local XComDestructibleActor Destructible;
    local int BlockerID;
    local bool bKnown;

    LastBlastReason = Reason;
    if (!bCollectDiagnostics)
        return false;
    ScanBlastBlockerKind = Kind;
    ScanBlastBlockerID = 0;
    ScanBlastBlockerClass = "redacted";
    ScanBlastBlockerGeometry = Geometry;
    ScanBlastSafeRadius = LastBlastSafeRadius;
    ScanBlastBlockerRadial = false;
    ScanBlastBlockerChildren = 0;
    ScanBlastBlockerSurrounding = false;
    if (BlockerObject != none)
    {
        BlockerID = BlockerObject.ObjectID;
        BlockerUnit = XComGameState_Unit(BlockerObject);
        if (SourceUnit != none && BlockerUnit != none)
            bKnown = BlockerUnit.GetAssociatedPlayerID() == SourceUnit.GetAssociatedPlayerID();
        if (BlockerActor == none)
            BlockerActor = BlockerObject.GetVisualizer();
    }
    Destructible = XComDestructibleActor(BlockerActor);
    if (Destructible != none)
    {
        if (BlockerID == 0)
            BlockerID = Destructible.ObjectID;
    }
    bKnown = bKnown || (BlockerID > 0 && ScanVisibleObjects.Find('ObjectID', BlockerID) != INDEX_NONE);
    if (bKnown)
    {
        if (Destructible != none)
        {
            // Expose these attributes only for a known blocker, just like its
            // identity. Neither flag is treated as proven extra blast damage.
            ScanBlastBlockerRadial = Destructible.HasRadialDamage();
            ScanBlastBlockerChildren = Destructible.AffectedChildren.Length;
            ScanBlastBlockerSurrounding = Destructible.bDestroysSurroundingArea;
        }
        ScanBlastBlockerID = BlockerID;
        if (BlockerObject != none)
            ScanBlastBlockerClass = string(BlockerObject.Class.Name);
        else if (BlockerActor != none)
            ScanBlastBlockerClass = string(BlockerActor.Class.Name);
    }
    return false;
}

function bool TrajectoryIsSafe(XComPrecomputedPath PathActor)
{
    local int Index;
    local Actor HitActor;
    local XComDestructibleActor Destructible;
    local XComGameState_InteractiveObject Interactive;

    // Projectile entry events can break fragile scenery before the explosion.
    // Check these too; protecting only the blast radius would miss a fuel tank
    // or a marked objective touched while the grenade travels through a window.
    for (Index = 1; Index < PathActor.TouchEvents.Length; ++Index)
    {
        if (!PathActor.TouchEvents[Index].bEntry
            || PathActor.TouchEvents[Index].TraceInfo.HitComponent == none)
            continue;
        HitActor = PathActor.TouchEvents[Index].TraceInfo.HitComponent.Owner;
        if (HasDangerousScenery(HitActor))
            return false;
        Destructible = XComDestructibleActor(HitActor);
        if (Destructible == none)
            continue;
        if (class'Helpers'.static.IsObjectiveTarget(Destructible.ObjectID))
            return false;
        Interactive = XComGameState_InteractiveObject(`XCOMHISTORY.GetGameStateForObjectID(
            Destructible.ObjectID));
        if (Interactive != none && !Interactive.bRemovedFromPlay
            && Interactive.GetRequiresObjectiveGlint())
            return false;
    }
    return true;
}

/** Expose the immediate veto, never an identity or the previous scan summary.
 * A missing match or a truncated review leaves the conflict unresolved.
 */
function string ImpactVeto()
{
    if (LastBlastReason == "none" || LastBlastReason == "")
        return "other_or_unknown_conflict";
    return LastBlastReason;
}

/** Veto unsafe impacts for planning and dispatch. A separate bounded review
 * may continue past one specified ally to find other conflicts. It always
 * returns false, even when the ally is the only blocker.
 */
function bool BlastIsSafe(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, X2AbilityMultiTarget_Radius Radius, vector Impact,
    X2GrenadeTemplate Payload, optional APX_AreaExit Review)
{
    local array<XComGameState_BaseObject> RawTargets;
    local XComGameState_BaseObject TargetObject, ObjectiveOwner;
    local XComGameState_Unit OtherUnit;
    local XComGameState_ObjectiveInfo Objective;
    local XComGameState_InteractiveObject Interactive;
    local array<TTile> BlastTiles;
    local array<Actor> TileActors;
    local TTile Tile;
    local Actor TileActor;
    local float SafeRadius;
    local int Checked;
    local bool bMatched, bProtectLoot;
    local XComGameState_LootDrop Drop;
    local int DropCount;
    local vector Delta;

    if (Review != none)
    {
        Review.bSoleConflict = false;
        Review.BlastTiles.Length = 0;
    }

    // Only the verified non-damaging utility contract can skip loot protection.
    bProtectLoot = Payload == none || ReadFlashbangEffect(Ability.GetMyTemplate(), Payload) == none;
    LastBlastReason = "none";
    SafeRadius = Radius.GetTargetRadius(Ability) + `TILESTOUNITS(FMax(0.0, SafetyBufferTiles));
    LastBlastSafeRadius = SafeRadius;
    Radius.GetTargetedStateObjects(Ability, Impact, RawTargets);
    if (Review != none && RawTargets.Length > 64)
        return false;
    foreach RawTargets(TargetObject)
    {
        if (TargetObject == none)
            return RejectBlast("missing_target_object", UnitState, none, none, "missing_target", "native_targets");
        if (class'Helpers'.static.IsObjectiveTarget(TargetObject.ObjectID))
            return RejectBlast("objective_in_blast", UnitState, TargetObject, none, "objective", "native_targets");
        OtherUnit = XComGameState_Unit(TargetObject);
        if (IsProtectedUnit(UnitState, OtherUnit))
        {
            if (Review == none || OtherUnit != Review.Mover)
                return RejectBlast("protected_unit_in_blast", UnitState, TargetObject, none, "protected_unit", "native_targets");
            bMatched = true;
        }
        Interactive = XComGameState_InteractiveObject(TargetObject);
        if (Interactive != none && Interactive.GetRequiresObjectiveGlint())
            return RejectBlast("interactive_objective_in_blast", UnitState, TargetObject, none, "interactive_objective", "native_targets");
        if (bProtectLoot && ((OtherUnit != none && !OtherUnit.bRemoved && !OtherUnit.bRemovedFromPlay
            && OtherUnit.HasLoot()) || (Interactive != none && !Interactive.bRemoved
            && !Interactive.bRemovedFromPlay && !Interactive.bBroken && Interactive.HasLoot())))
            return RejectBlast("loot_at_risk", UnitState, none, none, "loot", "native_targets");
        if (HasDangerousScenery(TargetObject.GetVisualizer()))
            return RejectBlast("dangerous_scenery_in_blast", UnitState, TargetObject, none, "scenery", "native_targets");
    }

    // Independent protection catches units omitted by filtered damage conditions
    // and protects floors/nearby civilians. Enemy locations are never harvested
    // here for candidate generation or score; only protected objects matter.
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', OtherUnit)
    {
        ++Checked;
        if (Review != none && Checked > 128)
            return false;
        if (IsProtectedUnit(UnitState, OtherUnit)
            && FootprintNearImpact(X2GameRulesetVisibilityInterface(OtherUnit), Impact, SafeRadius, OtherUnit))
        {
            if (Review == none || OtherUnit != Review.Mover
                || (LastFootprintGeometry != "near_footprint" && LastFootprintGeometry != "near_unit_occupied_tiles"))
                return RejectBlast("protected_unit_near_blast", UnitState, OtherUnit, none, "protected_unit", LastFootprintGeometry);
            bMatched = true;
        }
        if (bProtectLoot && !OtherUnit.bRemoved && !OtherUnit.bRemovedFromPlay && OtherUnit.HasLoot()
            && FootprintNearImpact(X2GameRulesetVisibilityInterface(OtherUnit), Impact, SafeRadius, OtherUnit))
            return RejectBlast("loot_at_risk", UnitState, none, none, "loot", "nearby");
    }
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_ObjectiveInfo', Objective)
    {
        ++Checked;
        if (Review != none && Checked > 128)
            return false;
        ObjectiveOwner = `XCOMHISTORY.GetGameStateForObjectID(Objective.OwningObjectId);
        if (ObjectiveOwner == none || ObjectiveOwner.bRemoved)
            continue;
        OtherUnit = XComGameState_Unit(ObjectiveOwner);
        if (OtherUnit != none && !IsProtectedUnit(UnitState, OtherUnit))
            continue;
        Interactive = XComGameState_InteractiveObject(ObjectiveOwner);
        if (Interactive != none && (Interactive.bRemovedFromPlay || Interactive.bBroken))
            continue;
        if (FootprintNearImpact(X2GameRulesetVisibilityInterface(ObjectiveOwner), Impact, SafeRadius, ObjectiveOwner))
            return RejectBlast("objective_near_blast", UnitState, ObjectiveOwner, none, "objective", LastFootprintGeometry);
    }
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_InteractiveObject', Interactive)
    {
        ++Checked;
        if (Review != none && Checked > 128)
            return false;
        if (Interactive.IsEnabled && !Interactive.bRemovedFromPlay && !Interactive.bBroken
            && Interactive.GetRequiresObjectiveGlint()
            && FootprintNearImpact(X2GameRulesetVisibilityInterface(Interactive), Impact, SafeRadius, Interactive))
            return RejectBlast("interactive_objective_near_blast", UnitState, Interactive, none, "interactive_objective", LastFootprintGeometry);
        if (bProtectLoot && !Interactive.bRemoved && !Interactive.bRemovedFromPlay && !Interactive.bBroken
            && Interactive.HasLoot()
            && FootprintNearImpact(X2GameRulesetVisibilityInterface(Interactive), Impact, SafeRadius, Interactive))
            return RejectBlast("loot_at_risk", UnitState, none, none, "loot", "nearby");
    }

    Radius.GetValidTilesForLocation(Ability, Impact, BlastTiles);
    if (BlastTiles.Length == 0)
        return RejectBlast("no_blast_tiles", UnitState, none, none, "unknown", "empty_blast_tiles");
    if (Review != none && BlastTiles.Length > 256)
        return false;
    if (bProtectLoot)
    {
        foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_LootDrop', Drop)
        {
            ++DropCount;
            if (DropCount > 32)
                return RejectBlast("loot_unknown", UnitState, none, none, "loot", "limit");
            if (Drop.bRemoved || !Drop.HasLoot())
                continue;
            if (`XWORLD.IsTileOutOfRange(Drop.TileLocation))
                return RejectBlast("loot_unknown", UnitState, none, none, "loot", "geometry");
            Delta = `XWORLD.GetPositionFromTileCoordinates(Drop.TileLocation) - Impact;
            Delta.Z = 0.0;
            if (VSizeSq(Delta) <= Square(SafeRadius) || class'APX_AreaExit'.static.ContainsTile(BlastTiles, Drop.TileLocation))
                return RejectBlast("loot_at_risk", UnitState, none, none, "loot", "drop");
        }
    }
    foreach BlastTiles(Tile)
    {
        TileActors = `XWORLD.GetActorsOnTile(Tile, true);
        foreach TileActors(TileActor)
        {
            ++Checked;
            if (Review != none && Checked > 512)
                return false;
            if (HasDangerousScenery(TileActor))
                return RejectBlast("dangerous_scenery_on_blast_tile", UnitState, none, TileActor, "scenery", "blast_tile");
        }
    }
    if (Review != none)
    {
        Review.bSoleConflict = bMatched;
        Review.BlastTiles = BlastTiles;
        Review.SafeRadius = SafeRadius;
        return false;
    }
    return true;
}

/** Award the existing release value only to a lethal secondary preview.
 * The safety scan, native target list and armor-adjusted floor precede this call. */
private static function float BlastLinkValue(XComGameState_Unit Soldier, XComGameState_Unit Source,
    const out array<StateObjectReference> DirectTargets, float Minimum, float Health, out string Links)
{
    local int Released, Linked;
    local string Identities;

    if (Health <= 0.0 || Minimum < Health || Source == none || Source.IsInStasis()
        || Source.IsImmuneToDamage('Explosion'))
        return 0.0;
    class'APX_CombatPlanner'.static.GetKnownSourceBenefits(Soldier, Source, Released, Linked,
        Identities, DirectTargets);
    if (Identities != "")
        Links $= Source.ObjectID $ "-" $ Identities $ "/";
    return class'APX_CombatPlanner'.static.ScoreSourceBenefits(1.0, Released, Linked);
}

/** Price each distinct native secondary target once, including effects ended by death. */
function float ScoreBlast(XComGameState_Unit UnitState, XComGameState_Ability Ability,
    X2GrenadeTemplate Grenade, AvailableTarget Target,
    const out array<StateObjectReference> VisibleEnemies)
{
    local array<X2Effect> Effects;
    local StateObjectReference TargetRef;
    local XComGameState_Unit Enemy;
    local X2Effect Effect;
    local WeaponDamageValue MinDamage, MaxDamage, EmptyDamage;
    local int AllowsShield, Count, LethalCount;
    local float MinTotal, MaxTotal, Health, Armor, Result;
    local float SingleMin, SingleMax, SingleHealth, OrdinaryScore;
    local XComGameState_Unit SingleEnemy;
    local bool bSingleFollowup, bSingleOpportunity;

    local array<int> ScoredTargets;

    LastBlastLinks = "";
    // Utility is a separate rank, even if a supported item has a legacy name.
    // Both native entries checked the delivery contract before this evaluation.
    if ((Grenade.DataName != 'FragGrenade' && Grenade.DataName != 'AlienGrenade')
        || ReadFlashbangEffect(Ability.GetMyTemplate(), Grenade) != none)
        return ScoreFlashbang(UnitState, Ability, Grenade, Target, VisibleEnemies);
    if (Ability.GetMyTemplate().bUseLaunchedGrenadeEffects)
        Effects = Grenade.LaunchedGrenadeEffects;
    else
        Effects = Grenade.ThrownGrenadeEffects;
    foreach Target.AdditionalTargets(TargetRef)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetRef.ObjectID));
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(UnitState, Enemy, VisibleEnemies))
            continue;
        if (ScoredTargets.Find(Enemy.ObjectID) != INDEX_NONE)
            continue;
        ScoredTargets.AddItem(Enemy.ObjectID);
        MinTotal = 0.0;
        MaxTotal = 0.0;
        Armor = Enemy.GetArmorMitigationForUnitFlag();
        Health = Enemy.GetCurrentStat(eStat_HP) + Enemy.GetCurrentStat(eStat_ShieldHP);
        foreach Effects(Effect)
        {
            if (Effect == none)
                continue;
            // Native ability preview uses bAsPrimaryTarget=false for grenade
            // effects. Calling Ability.GetDamagePreview(enemy-ref) would instead
            // inspect the empty primary effects and incorrectly report zero.
            MinDamage = EmptyDamage;
            MaxDamage = EmptyDamage;
            AllowsShield = 0;
            Effect.GetDamagePreview(TargetRef, Ability, false, MinDamage, MaxDamage, AllowsShield);
            // The stock preview reports raw damage; armor is applied per hit.
            // Do not subtract Shred before this grenade's own damage lands.
            if (X2Effect_ApplyWeaponDamage(Effect) != none
                && X2Effect_ApplyWeaponDamage(Effect).bIgnoreArmor)
            {
                MinTotal += MinDamage.Damage;
                MaxTotal += MaxDamage.Damage;
            }
            else
            {
                MinTotal += class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
                    MinDamage.Damage, Armor, MinDamage.Pierce, 1);
                MaxTotal += class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
                    MaxDamage.Damage, Armor, MaxDamage.Pierce, 1);
            }
        }
        if (MaxTotal <= 0.0)
            continue;
        // Stock previews omit the advanced explosive falloff adjustment.
        // Without its native result, do not promise a minimum or a sure kill.
        if (`SecondWaveEnabled('ExplosiveFalloff'))
            MinTotal = 0.0;
        ++Count;
        SingleMin = MinTotal;
        SingleMax = MaxTotal;
        SingleHealth = Health;
        SingleEnemy = Enemy;
        if (MinTotal >= Health)
        {
            ++LethalCount;
            Result += BlastLinkValue(UnitState, Enemy, Target.AdditionalTargets, MinTotal, Health, LastBlastLinks);
        }
        Result += class'APX_CombatPlanner'.static.ScoreDamage(MinTotal, MaxTotal,
            Health, 100.0, 1.0, 1.0 - Enemy.GetCurrentStat(eStat_HP)
                / FMax(1.0, Enemy.GetMaxStat(eStat_HP)));
        // Modest setup value only if an ally can actually follow up now.
        // This is a cover-opening opportunity, not a promise that terrain breaks.
        if (MinTotal < Health)
            Result += CoverOpeningValue(UnitState, Enemy);
    }
    if (Count == 1 && LethalCount == 0 && MinimumTargets > 1)
    {
        OrdinaryScore = BestOrdinaryAttackScore(UnitState, VisibleEnemies);
        bSingleFollowup = HasQualifiedFollowup(UnitState, SingleEnemy,
            FMax(0.0, SingleHealth - SingleMin));
        bSingleOpportunity = IsUsefulSingleGrenade(SingleMin, SingleMax, SingleHealth,
            bSingleFollowup, Result - 18.0, OrdinaryScore);
        if (bCollectDiagnostics)
        {
            LastSingleMin = SingleMin;
            LastSingleMax = SingleMax;
            LastSingleHealth = SingleHealth;
            LastOrdinaryScore = OrdinaryScore;
            if (bSingleOpportunity)
                ++Scan.SingleOpportunities;
            else
                ++Scan.SingleRejected;
        }
    }
    // Only restore part of the grenade conservation charge after native
    // targeting and safety, falloff, armor and shield checks for this point.
    if (Count == 1 && LethalCount == 1 && SingleHealth > 0.0 && SingleEnemy != none
        && !SingleEnemy.IsImmuneToDamage('Explosion') && class'APX_LastSoldier'.static.IsAlone(UnitState))
        Result += FinisherCredit(SingleMin, SingleHealth, BestDirectAim(UnitState, SingleEnemy));
    return ScoreGrenadeOutcome(Count, LethalCount, Max(1, MinimumTargets), Result, bSingleOpportunity);
}

// A reliable finisher or a substantial singleton advantage may justify the
// limited grenade. Rifle kills win ties by saving the item.
static function float ScoreGrenadeOutcome(int Count, int LethalCount,
    int RequiredTargets, float DamageValue, optional bool bSingleOpportunity)
{
    if (Count == 0 || (Count < RequiredTargets && LethalCount == 0 && !bSingleOpportunity))
        return -10000.0;
    return DamageValue - 18.0;
}

static function bool IsUsefulSingleGrenade(float MinDamage, float MaxDamage,
    float Health, bool bQualifiedFollowup, float GrenadeScore, float OrdinaryScore)
{
    if (Health <= 0.0 || MinDamage <= 0.0 || GrenadeScore < OrdinaryScore + 12.0)
        return false;
    // The report's safe 3-4 damage frag against 4 HP is much more reliable
    // than a 30% rifle shot. Do not require a guaranteed minimum-damage kill.
    if (MinDamage >= Health * 0.75 && MaxDamage >= Health)
        return true;
    return bQualifiedFollowup;
}

function float BestOrdinaryAttackScore(XComGameState_Unit UnitState,
    const out array<StateObjectReference> VisibleEnemies)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local AvailableTarget Target;
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;
    local name AbilityName;
    local float BestScore;

    BestScore = 0.0;
    if (!`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), Cache))
        return BestScore;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Ability == none)
            continue;
        AbilityName = Ability.GetMyTemplateName();
        if (AbilityName != 'StandardShot' && AbilityName != 'SniperStandardFire' && AbilityName != 'PistolStandardShot')
            continue;
        foreach Candidate.AvailableTargets(Target)
        {
            Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Target.PrimaryTarget.ObjectID));
            if (class'APX_CombatPlanner'.static.IsVisibleHostile(UnitState, Enemy, VisibleEnemies))
                BestScore = FMax(BestScore, class'APX_CombatPlanner'.static.ScoreAttack(Ability, Target, Enemy));
        }
    }
    return BestScore;
}

function bool HasQualifiedFollowup(XComGameState_Unit SourceUnit, XComGameState_Unit Enemy,
    float RemainingHealth)
{
    local XComGameState_Unit Ally;
    local XComGameState_Ability Shot;
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local AvailableTarget Target;
    local ShotBreakdown Breakdown;
    local WeaponDamageValue MinDamage, MaxDamage;
    local int Chance, AllowsShield;
    local float Armor, MinHPDamage;

    if (RemainingHealth <= 0.0)
        return false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Ally)
    {
        if (!FreshHelper(SourceUnit, Ally, Cache))
            continue;
        foreach Cache.AvailableActions(Candidate)
        {
            Shot = FollowupShot(Ally, Candidate);
            if (Shot == none)
                continue;
            foreach Candidate.AvailableTargets(Target)
            {
                if (Target.PrimaryTarget.ObjectID != Enemy.ObjectID)
                    continue;
                Chance = Shot.GetShotBreakdown(Target, Breakdown);
                if (Chance < 50)
                    continue;
                Shot.GetDamagePreview(Target.PrimaryTarget, MinDamage, MaxDamage, AllowsShield);
                Armor = Enemy.GetArmorMitigationForUnitFlag();
                if (class'APX_CombatPlanner'.static.AbilityIgnoresArmor(Shot.GetMyTemplate()))
                    Armor = 0.0;
                MinHPDamage = class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(
                    MinDamage.Damage, Armor, MinDamage.Pierce, 1);
                if (MinHPDamage >= RemainingHealth)
                    return true;
            }
        }
    }
    return false;
}

/** Require an available local shooter and a current cache for this unit. */
private static function bool FreshHelper(XComGameState_Unit SourceUnit, XComGameState_Unit Ally,
    out GameRulesCache_Unit Cache)
{
    return Ally.ObjectID != SourceUnit.ObjectID && !Ally.bRemoved
        && class'APX_SquadPlanner'.static.IsLocalSoldier(Ally, SourceUnit.GetAssociatedPlayerID())
        && !Ally.IsMindControlled() && Ally.IsAbleToAct() && Ally.NumActionPoints() > 0
        && `TACTICALRULES.GetGameRulesCache_Unit(Ally.GetReference(), Cache)
        && Cache.UnitObjectRef.ObjectID == Ally.ObjectID
        && Cache.LastUpdateHistoryIndex == `XCOMHISTORY.GetCurrentHistoryIndex();
}

/** Resolve one direct fire action for both damage and cover comparisons. */
private static function XComGameState_Ability FollowupShot(XComGameState_Unit Ally, const out AvailableAction Candidate)
{
    local XComGameState_Ability Shot;

    if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
        return none;
    Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
    if (Shot == none || Shot.bRemoved || Shot.OwnerStateObject.ObjectID != Ally.ObjectID
        || Shot.GetMyTemplate() == none || (Shot.GetMyTemplateName() != 'StandardShot'
        && Shot.GetMyTemplateName() != 'SniperStandardFire' && Shot.GetMyTemplateName() != 'PistolStandardShot')
        || !class'APX_SquadPlanner'.static.HasAmbushShotAmmo(Ally, Shot)
        || Shot.GetMyTemplate().CanAfford(Shot, Ally) != 'AA_Success')
        return none;
    return Shot;
}

/** A cover change cannot improve an already certain shot. Bound the
 * opportunity by both missing aim and a conventional cover modifier.
 */
static function float CoverAimValue(int Aim, bool bHigh)
{
    local float Limit;

    if (Aim <= 0 || Aim >= 100)
        return 0.0;
    Limit = 20.0;
    if (bHigh)
        Limit = 40.0;
    return 0.2 * FMin(Limit, 100.0 - float(Aim));
}

/** Count each current armed follow-up once. A blast may leave cover intact. */
function float CoverOpeningValue(XComGameState_Unit SourceUnit, XComGameState_Unit Enemy)
{
    local XComGameState_Unit Ally;
    local XComGameState_Ability Shot;
    local GameRulesCache_Unit UnitCache;
    local AvailableAction Candidate;
    local AvailableTarget Target;
    local float Angle, Result, BestAim;
    local vector EnemyLocation, AllyLocation;
    local ECoverType Cover;
    local ShotBreakdown Breakdown;

    EnemyLocation = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Ally)
    {
        if (!FreshHelper(SourceUnit, Ally, UnitCache))
            continue;
        AllyLocation = `XWORLD.GetPositionFromTileCoordinates(Ally.TileLocation);
        Cover = `XWORLD.GetCoverTypeForTarget(AllyLocation, EnemyLocation, Angle);
        if (Cover == CT_None)
            continue;
        BestAim = 0.0;
        foreach UnitCache.AvailableActions(Candidate)
        {
            Shot = FollowupShot(Ally, Candidate);
            if (Shot == none)
                continue;
            foreach Candidate.AvailableTargets(Target)
            {
                if (Target.PrimaryTarget.ObjectID == Enemy.ObjectID)
                    BestAim = FMax(BestAim, CoverAimValue(Shot.GetShotBreakdown(Target, Breakdown), Cover == CT_Standing));
            }
        }
        Result += BestAim;
        if (Result >= 12.0)
            return 12.0;
    }
    return Result;
}

/** Validate one computed landing. Only the planning scan can retain the
 * current safety veto for a move comparison. Fresh preparation never does.
 */
function bool EvaluateImpact(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, X2GrenadeTemplate Grenade,
    X2AbilityMultiTarget_Radius Radius, vector Impact,
    const out array<StateObjectReference> VisibleEnemies,
    out AvailableTarget Target, out array<vector> Locations, out float Score,
    optional APX_AreaExit ExitReview)
{
    local AvailableTarget EmptyTarget;
    Target = EmptyTarget;
    Locations.Length = 0;
    Score = -10000.0;
    if (!BlastIsSafe(UnitState, Ability, Radius, Impact, Grenade))
    {
        RejectScan('blast', LastBlastReason);
        if (ExitReview != none)
            ExitReview.Remember(UnitState, Ability, Impact, ScanBlastBlockerID, LastBlastReason);
        return false;
    }
    Ability.GatherAdditionalAbilityTargetsForLocation(Impact, Target);
    if (Target.PrimaryTarget.ObjectID != 0 || Target.AdditionalTargets.Length == 0
        || Radius.CheckFilteredMultiTargets(Ability, Target) != 'AA_Success')
    {
        RejectScan('targets', "native_target_filter");
        return false;
    }
    Score = ScoreBlast(UnitState, Ability, Grenade, Target, VisibleEnemies);
    if (Score <= -1000.0)
    {
        RejectScan('score', "not_worth_limited_grenade");
        return false;
    }
    Ability.GatherAbilityTargetLocationsForLocation(Impact, Target, Locations);
    if (Locations.Length != 1)
    {
        RejectScan('targets', "target_location_contract");
        return false;
    }
    return true;
}

function AddCenter(vector Center, out array<vector> Centers)
{
    local TTile Tile;
    local vector FloorCenter, Existing;
    if (Centers.Length >= Clamp(MaxCandidateCenters, 1, 64)
        || !`XWORLD.GetFloorTileForPosition(Center, Tile))
        return;
    if (!`XWORLD.GetFloorPositionForTile(Tile, FloorCenter))
        return;
    foreach Centers(Existing)
    {
        if (VSizeSq(Existing - FloorCenter) < 1.0)
            return;
    }
    Centers.AddItem(FloorCenter);
}

// Aim inside the throw range while keeping the visible target inside the
// prospective blast. This only proposes a point: floor snapping, real landing,
// cover blocking and protected-object checks still decide whether it is legal.
static function float EdgeAimDistance(float EnemyDistance, float MaxRange,
    float BlastRadius, float Margin)
{
    local float LegalRange;

    if (MaxRange <= 0.0 || BlastRadius <= 0.0 || EnemyDistance <= 0.0)
        return -1.0;
    LegalRange = FMax(0.0, MaxRange - FMax(0.0, Margin));
    if (EnemyDistance > LegalRange + BlastRadius)
        return -1.0;
    return FMin(LegalRange, FMax(0.0, EnemyDistance - BlastRadius * 0.75));
}

// Interior alternatives to a pair midpoint. A perpendicular offset can keep
// both known enemies in the radius while avoiding a protected midpoint. Leave
// a quarter of the geometric offset as snapping tolerance; native blast queries
// still decide which objects are actually hit after floor/trajectory snapping.
static function float PairAimOffsetSquared(float HorizontalDistance,
    float HeightDifference, float BlastRadius)
{
    local float AvailableSquared;

    if (HorizontalDistance <= 0.0 || BlastRadius <= 0.0)
        return -1.0;
    AvailableSquared = BlastRadius * BlastRadius
        - (HorizontalDistance * HorizontalDistance + HeightDifference * HeightDifference) * 0.25;
    if (AvailableSquared <= 0.0)
        return -1.0;
    return AvailableSquared * 0.5625;
}

function BuildCandidateCenters(XComGameState_Unit UnitState,
    XComGameState_Ability Ability, X2AbilityMultiTarget_Radius Radius,
    const out array<vector> EnemyCenters, out array<vector> Centers)
{
    local array<vector> DirectCenters, EdgeCenters, MidpointCenters, PairOffsetCenters;
    local XGUnit UnitVisualizer;
    local vector SourceLocation, EnemyCenter, Delta, EdgeCenter, Midpoint, PairDelta, Perpendicular;
    local float MinRange, MaxRange, BlastRadius, Distance, AimDistance, PairDistance, OffsetSquared;
    local int First, Second, Index, MarginIndex, Budget;

    Centers.Length = 0;
    UnitVisualizer = XGUnit(UnitState.GetVisualizer());
    if (UnitVisualizer == none)
        return;
    SourceLocation = UnitVisualizer.GetGameStateLocation();
    Ability.GetValidWeaponRange(MinRange, MaxRange);
    BlastRadius = Radius.GetTargetRadius(Ability);
    Budget = Clamp(MaxCandidateCenters, 1, 64);
    foreach EnemyCenters(EnemyCenter)
    {
        AddCenter(EnemyCenter, DirectCenters);
        Delta = EnemyCenter - SourceLocation;
        Distance = VSize(Delta);
        // Two interior margins tolerate different floor-grid snaps near the
        // range boundary. Neither changes the ability's actual maximum range.
        for (MarginIndex = 0; MarginIndex < 2; ++MarginIndex)
        {
            AimDistance = EdgeAimDistance(Distance, MaxRange, BlastRadius,
                `TILESTOUNITS(0.25 + float(MarginIndex) * 0.5));
            if (AimDistance < 0.0)
                continue;
            EdgeCenter = SourceLocation + Normal(Delta) * AimDistance;
            AddCenter(EdgeCenter, EdgeCenters);
        }
    }
    for (First = 0; First < EnemyCenters.Length; ++First)
    {
        for (Second = First + 1; Second < EnemyCenters.Length; ++Second)
        {
            Midpoint = (EnemyCenters[First] + EnemyCenters[Second]) * 0.5;
            AddCenter(Midpoint, MidpointCenters);
            PairDelta = EnemyCenters[Second] - EnemyCenters[First];
            PairDelta.Z = 0.0;
            PairDistance = VSize(PairDelta);
            OffsetSquared = PairAimOffsetSquared(PairDistance,
                EnemyCenters[Second].Z - EnemyCenters[First].Z, BlastRadius);
            if (OffsetSquared <= 0.0)
                continue;
            Perpendicular.X = -PairDelta.Y / PairDistance;
            Perpendicular.Y = PairDelta.X / PairDistance;
            Perpendicular.Z = 0.0;
            Perpendicular *= Sqrt(OffsetSquared);
            AddCenter(Midpoint + Perpendicular, PairOffsetCenters);
            AddCenter(Midpoint - Perpendicular, PairOffsetCenters);
        }
    }
    // Round-robin the pools. Filling the budget with distant enemy
    // centers first would silently exclude every useful range-edge proposal.
    for (Index = 0; Index < Budget && Centers.Length < Budget; ++Index)
    {
        if (Index < DirectCenters.Length)
            AddCenter(DirectCenters[Index], Centers);
        if (Index < EdgeCenters.Length)
        {
            First = Centers.Length;
            AddCenter(EdgeCenters[Index], Centers);
            if (Centers.Length > First)
                ++Scan.EdgeCenters;
        }
        if (Index < MidpointCenters.Length)
            AddCenter(MidpointCenters[Index], Centers);
        if (Index < PairOffsetCenters.Length)
        {
            First = Centers.Length;
            AddCenter(PairOffsetCenters[Index], Centers);
            if (Centers.Length > First)
                ++Scan.PairOffsetCenters;
        }
    }
}

/** Store coordinates and target identities for this point before another query replaces them. */
private function string BlastGeometry(vector Impact, const out AvailableTarget Target)
{
    local StateObjectReference Ref;
    local string IDs;
    local int Count;

    foreach Target.AdditionalTargets(Ref)
    {
        if (Count >= 64)
            break;
        IDs $= Ref.ObjectID $ ",";
        ++Count;
    }
    return "|best_impact=" $ Impact.X $ "," $ Impact.Y $ "," $ Impact.Z
        $ "|best_targets=" $ IDs $ "|best_links=" $ LastBlastLinks;
}

/** Retain the first highest score and the latest rejection independently.
 * Both callers on the failure paths have already reported the reason via
 * RejectScan. No second trajectory, target gathering or damage preview.
 */
private function NoteGrenadePoint(out GrenadeOfferEvidence Evidence, bool bAccepted,
    optional float PointScore, optional string Geometry)
{
    ++Evidence.Tested;
    if (!bAccepted)
    {
        Evidence.RejectedPoint = Evidence.Tested;
        Evidence.Stage = LastEvaluationStage;
        Evidence.Reason = LastEvaluationReason;
        return;
    }
    ++Evidence.Accepted;
    if (Evidence.BestPoint == 0 || PointScore > Evidence.BestScore)
    {
        Evidence.BestScore = PointScore;
        Evidence.BestGeometry = Geometry;
        Evidence.BestPoint = Evidence.Tested;
    }
}

/** Serialize only this offer's point outcomes. A qualified point is not
 * a controller candidate, an order, or a confirmed hit.
 */
private static function string GrenadePointFields(const out GrenadeOfferEvidence Evidence)
{
    local string Fields;

    Fields = "|tested=" $ Evidence.Tested $ "|accepted_points=" $ Evidence.Accepted;
    if (Evidence.BestPoint > 0)
        Fields $= "|best_point=" $ Evidence.BestPoint $ "|best_score=" $ Evidence.BestScore $ Evidence.BestGeometry;
    if (Evidence.RejectedPoint > 0)
        Fields $= "|rejected_point=" $ Evidence.RejectedPoint $ "|stage=" $ Evidence.Stage
            $ "|reason=" $ Evidence.Reason;
    return Fields;
}

/** Rank shared native throw proposals for the controller's ordinary comparison.
 * Report up to 16 supported grenade offers per actor scan, then signal
 * truncation once. The limit never cuts off the search or includes a decoy.
 */
function bool ChooseAction(XComGameState_Unit UnitState,
    out AvailableAction Action, out int TargetIndex, out array<vector> Locations,
    out vector AimLocation, out float Score, optional APX_AreaExit ExitReview,
    optional APX_MissionRecorder Recorder)
{
    local GameRulesCache_Unit UnitCache;
    local AvailableAction Candidate, EmptyAction;
    local AvailableTarget Target;
    local XComGameState_Ability Ability;
    local X2GrenadeTemplate Grenade;
    local X2AbilityMultiTarget_Radius Radius;
    local array<StateObjectReference> VisibleEnemies;
    local array<MimicShot> MimicShots;
    local StateObjectReference EnemyRef;
    local XComGameState_Unit Enemy;
    local array<vector> Centers, EnemyCenters, CandidateLocations;
    local vector Center, Impact, EnemyCenter;
    local float CandidateScore, BeaconHealth, ResourceCost;
    local bool bFound, bMimic, bTriedMimic;
    local GrenadeScanDiagnostics EmptyScan;
    local GrenadeOfferEvidence Offer, EmptyOffer;
    local int OfferCount;
    local bool bTraceOffer;

    bTriedMimic = false;
    Scan = EmptyScan;
    LastScanReason = "none";
    ScanRangeReason = "none";
    ScanBlastReason = "none";
    ScanVisibleObjects.Length = 0;
    LastFootprintGeometry = "none";
    ScanBlastBlockerKind = "none";
    ScanBlastBlockerID = 0;
    ScanBlastBlockerClass = "none";
    ScanBlastBlockerGeometry = "none";
    ScanBlastBlockerRadial = false;
    ScanBlastBlockerChildren = 0;
    ScanBlastBlockerSurrounding = false;
    ScanBlastSafeRadius = -1.0;
    LastBlastSafeRadius = -1.0;
    DeepestRejection = 0;
    ScanMinRange = -1.0;
    ScanMaxRange = -1.0;
    NearestAimDistance = -1.0;
    LastSingleMin = -1.0;
    LastSingleMax = -1.0;
    LastSingleHealth = -1.0;
    LastOrdinaryScore = -1.0;
    bCollectDiagnostics = true;
    Action = EmptyAction;
    TargetIndex = INDEX_NONE;
    Locations.Length = 0;
    Score = -10000.0;
    if (UnitState == none || !UnitState.IsAbleToAct() || `TACTICALRULES == none
        || !`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))
    {
        RejectScan('unsupported', "unit_or_cache_unavailable");
        return EndScan(false);
    }
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
        UnitState.ControllingPlayer.ObjectID, VisibleEnemies);
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleObjectsForPlayer(
        UnitState.ControllingPlayer.ObjectID, ScanVisibleObjects);
    foreach VisibleEnemies(EnemyRef)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(EnemyRef.ObjectID));
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(UnitState, Enemy, VisibleEnemies))
            continue;
        EnemyCenter = `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation);
        EnemyCenters.AddItem(EnemyCenter);
        if (EnemyCenters.Length >= Clamp(MaxCandidateCenters, 1, 64))
            break;
    }
    if (EnemyCenters.Length == 0)
    {
        LastScanReason = "no_visible_centers";
        return EndScan(false);
    }
    if (!EnsurePreviewPath())
    {
        RejectScan('trajectory', "preview_path_unavailable");
        return EndScan(false);
    }
    foreach UnitCache.AvailableActions(Candidate)
    {
        bMimic = !bTriedMimic && GetSupportedMimicBeacon(UnitState, Candidate, Ability, Radius,
            BeaconHealth, ResourceCost);
        if (bMimic)
        {
            bTriedMimic = true;
            ++Scan.Available;
            ++Scan.Supported;
            if (!CollectMimicShots(UnitState, VisibleEnemies, MimicShots))
            {
                RejectScan('score', "mimic_no_observed_pressure");
                continue;
            }
            BuildMimicCenters(UnitState, Ability, MimicShots, Centers);
        }
        else
        {
            if (!GetSupportedGrenade(UnitState, Candidate, Ability, Grenade, Radius))
                continue;
            BuildCandidateCenters(UnitState, Ability, Radius, EnemyCenters, Centers);
        }
        bTraceOffer = !bMimic && Recorder != none && UnitCache.UnitObjectRef.ObjectID == UnitState.ObjectID
            && Candidate.AbilityObjectRef.ObjectID == Ability.ObjectID;
        if (bTraceOffer)
        {
            ++OfferCount;
            if (OfferCount == 17)
                Recorder.RecordGrenadeOffer(UnitState, Ability, UnitCache.LastUpdateHistoryIndex, "");
            bTraceOffer = OfferCount <= 16;
            Offer = EmptyOffer;
        }
        Scan.Centers += Centers.Length;
        foreach Centers(Center)
        {
            ++Scan.Evaluated;
            if (!ComputeImpact(UnitState, Ability, Center, PreviewPath, Impact))
            {
                if (bTraceOffer)
                    NoteGrenadePoint(Offer, false);
                continue;
            }
            if (bMimic)
            {
                if (!EvaluateMimicImpact(UnitState, Ability, Radius, Impact, MimicShots,
                    BeaconHealth, ResourceCost, Target, CandidateLocations, CandidateScore))
                    continue;
            }
            else
            {
                if (!EvaluateImpact(UnitState, Ability, Grenade, Radius, Impact,
                    VisibleEnemies, Target, CandidateLocations, CandidateScore, ExitReview))
                {
                    if (bTraceOffer)
                        NoteGrenadePoint(Offer, false);
                    continue;
                }
                if (bTraceOffer)
                    NoteGrenadePoint(Offer, true, CandidateScore, BlastGeometry(Impact, Target));
            }
            ++Scan.Accepted;
            if (CandidateScore <= Score)
                continue;
            Action = Candidate;
            Action.AvailableTargets.Length = 0;
            Action.AvailableTargets.AddItem(Target);
            TargetIndex = 0;
            Locations = CandidateLocations;
            AimLocation = Center;
            Score = CandidateScore;
            bFound = true;
        }
        if (bTraceOffer)
            Recorder.RecordGrenadeOffer(UnitState, Ability, UnitCache.LastUpdateHistoryIndex,
                GrenadePointFields(Offer));
    }
    return EndScan(bFound);
}

/** Rebuild the chosen throw with the current cache, shared projectile path
 * and fresh payload. Refuse changed locations, targets or lost protection. */
function bool PrepareForActivation(XComGameState_Unit UnitState,
    AvailableAction Action, vector AimLocation, const out array<vector> Locations)
{
    local GameRulesCache_Unit UnitCache;
    local AvailableAction CurrentAction;
    local XComGameState_Ability Ability;
    local X2GrenadeTemplate Grenade;
    local X2AbilityMultiTarget_Radius Radius;
    local array<StateObjectReference> VisibleEnemies;
    local array<MimicShot> MimicShots;
    local AvailableTarget FreshTarget;
    local StateObjectReference TargetRef;
    local array<int> SeenTargetIDs;
    local array<vector> FreshLocations;
    local vector Impact;
    local float Score, BeaconHealth, ResourceCost;
    local bool bAvailable, bFoundAbility, bMimic;

    PreparationReason = "not_validated";
    LastEvaluationStage = "none";
    LastEvaluationReason = "none";
    PreparationAvailableCode = 'none';
    PreparationUnitID = 0;
    PreparationAbilityID = Action.AbilityObjectRef.ObjectID;
    PreparationExpectedTargets = -1;
    PreparationFreshTargets = -1;
    PreparationImpactDeltaSquared = -1.0;
    PreparationLocationDeltaSquared = -1.0;
    if (UnitState == none)
        return RejectPreparation("unit_unavailable");
    PreparationUnitID = UnitState.ObjectID;
    if (Locations.Length != 1 || Action.AvailableTargets.Length != 1)
        return RejectPreparation("invalid_plan_shape");
    PreparationExpectedTargets = Action.AvailableTargets[0].AdditionalTargets.Length;
    if (`XCOMHISTORY == none || `TACTICALRULES == none)
        return RejectPreparation("runtime_unavailable");
    if (`PRECOMPUTEDPATH == none)
        return RejectPreparation("activation_path_unavailable");
    if (!`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))
        return RejectPreparation("unit_cache_unavailable");
    foreach UnitCache.AvailableActions(CurrentAction)
    {
        if (CurrentAction.AbilityObjectRef.ObjectID == Action.AbilityObjectRef.ObjectID)
        {
            bFoundAbility = true;
            PreparationAvailableCode = CurrentAction.AvailableCode;
            bAvailable = GetSupportedGrenade(UnitState, CurrentAction, Ability, Grenade, Radius);
            if (!bAvailable)
            {
                bMimic = GetSupportedMimicBeacon(UnitState, CurrentAction, Ability, Radius,
                    BeaconHealth, ResourceCost);
                bAvailable = bMimic;
            }
            break;
        }
    }
    if (!bFoundAbility)
        return RejectPreparation("ability_not_in_cache");
    if (!bAvailable)
        return RejectPreparation("ability_unavailable_or_unsupported");
    if (!ComputeImpact(UnitState, Ability, AimLocation, `PRECOMPUTEDPATH, Impact))
        return RejectPreparation("impact_rejected");
    PreparationImpactDeltaSquared = VSizeSq(Impact - Locations[0]);
    if (!LandingMatches(PreparationImpactDeltaSquared))
        return RejectPreparation("landing_changed");
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(
        UnitState.ControllingPlayer.ObjectID, VisibleEnemies);
    if (bMimic)
    {
        if (!CollectMimicShots(UnitState, VisibleEnemies, MimicShots))
            return RejectPreparation("fresh_mimic_pressure_rejected");
        if (!EvaluateMimicImpact(UnitState, Ability, Radius, Impact, MimicShots,
            BeaconHealth, ResourceCost, FreshTarget, FreshLocations, Score))
            return RejectPreparation("fresh_mimic_protection_rejected");
    }
    else
    {
        if (!EvaluateImpact(UnitState, Ability, Grenade, Radius, Impact,
            VisibleEnemies, FreshTarget, FreshLocations, Score))
            return RejectPreparation("fresh_impact_rejected");
    }
    PreparationFreshTargets = FreshTarget.AdditionalTargets.Length;
    if (FreshLocations.Length != 1)
        return RejectPreparation("location_count_changed");
    PreparationLocationDeltaSquared = VSizeSq(FreshLocations[0] - Locations[0]);
    if (!LandingMatches(PreparationLocationDeltaSquared))
        return RejectPreparation("target_location_changed");
    if (FreshTarget.PrimaryTarget != Action.AvailableTargets[0].PrimaryTarget)
        return RejectPreparation("primary_target_changed");
    if ((bMimic && PreparationExpectedTargets != PreparationFreshTargets)
        || (!bMimic && !TargetCountsMatch(PreparationExpectedTargets, PreparationFreshTargets)))
        return RejectPreparation("additional_target_count_changed");
    foreach FreshTarget.AdditionalTargets(TargetRef)
    {
        if (SeenTargetIDs.Find(TargetRef.ObjectID) != INDEX_NONE
            || Action.AvailableTargets[0].AdditionalTargets.Find('ObjectID', TargetRef.ObjectID) == INDEX_NONE)
            return RejectPreparation("additional_target_set_changed");
        SeenTargetIDs.AddItem(TargetRef.ObjectID);
    }
    PreparationReason = "ready";
    return true;
}

/** Recover at most the ordinary 18-point inventory cost when a lone
 * soldier has a lethal minimum and a risky direct alternative.
 */
static function float FinisherCredit(float Minimum, float Health, int Aim)
{
    if (Health <= 0.0 || Minimum < Health || Aim < 0 || Aim >= 90)
        return 0.0;
    return FMin(18.0, 0.5 * float(90 - Aim));
}

/** Read native aim for the same unit and victim. An unknown roll or
 * a reliable stock finish prevents the limited-item preference.
 */
private static function int BestDirectAim(XComGameState_Unit Soldier, XComGameState_Unit Victim)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Candidate;
    local AvailableTarget Target;
    local XComGameState_Ability Shot;
    local ShotBreakdown Breakdown;
    local int Best, Aim;

    Best = -1;
    if (`TACTICALRULES == none || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache))
        return -1;
    foreach Cache.AvailableActions(Candidate)
    {
        if (Candidate.AvailableCode != 'AA_Success' || !Candidate.bInputTriggered || Candidate.bFreeAim)
            continue;
        Shot = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Candidate.AbilityObjectRef.ObjectID));
        if (Shot == none || Shot.OwnerStateObject.ObjectID != Soldier.ObjectID
            || (Shot.GetMyTemplateName() != 'StandardShot' && Shot.GetMyTemplateName() != 'PistolStandardShot'
                && Shot.GetMyTemplateName() != 'SniperStandardFire'))
            continue;
        foreach Candidate.AvailableTargets(Target)
        {
            if (Target.PrimaryTarget.ObjectID != Victim.ObjectID)
                continue;
            Aim = Shot.GetShotBreakdown(Target, Breakdown);
            if (Aim < 0 || Shot.GetMyTemplate() == none || Shot.GetSourceWeapon() == none
                || class'APX_RepositionPlanner'.static.ReadNominalMissDamage(Shot.GetMyTemplate(), Shot.GetSourceWeapon(), Victim) >=
                Victim.GetCurrentStat(eStat_HP) + Victim.GetCurrentStat(eStat_ShieldHP))
                return -1;
            Best = Max(Best, Aim);
        }
    }
    return Best;
}
