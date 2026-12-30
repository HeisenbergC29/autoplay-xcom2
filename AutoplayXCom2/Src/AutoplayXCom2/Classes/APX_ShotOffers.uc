/** Read current direct shots for one native action or two soldiers in a
 * separate fire-order scan. Only complete, same-frame
 * scans can establish that a target is missing. Compare hypothetical openings
 * on request, without submitting actions or reserving the second shot.
 */
class APX_ShotOffers extends Object
    dependson(X2GameRuleset, XComGameState_Ability, X2TacticalGameRulesetDataStructures);

/** One native action/target link. Only a priced row carries usable previews.
 * Part includes the shooter's piercing. Armor is the target's remaining armor.
 */
struct DirectShotOffer
{
    var int SoldierID, TargetID, RawChance, Heal;
    var XComGameState_Ability Ability;
    var ShotBreakdown Preview;
    var WeaponDamageValue Part;
    var float Health, Maximum, Shield, Armor;
    var bool bPriced;
};

/** A single opponent can threaten either soldier. The larger exposure
 * determines one penalty for survival, in the same units as FollowUpScore.
 */
struct ReplyRisk
{
    var int TargetID;
    var float AgainstA, AgainstB, Penalty, Weight;
};

/** Projected hit percentages and the other target's conditional mean
 * losses. Absent replies keep zero damage, chance and elimination odds.
 */
struct ReplyInputs
{
    var int Opening, HitSame, MissSame;
    var WeaponDamageValue SamePart;
    var float KillHit, LossHit, KillMiss, LossMiss;
};

/** Kill probabilities follow the caller's X,Y order even when Y opens.
 * Loss is total HP and shield loss net of one tick. Risk and score are points.
 */
struct FireOutcome
{
    var bool bAvailable;
    var float KillX, KillY, Loss, Risk, Score;
};

/** One legal first shot with up to two fixed plans and the best response
 * conditional on the observed opening result. Never queue a second action.
 */
struct FirePlan
{
    var int SoldierID, AbilityID, TargetID;
    var FireOutcome Focus, Split, Flexible;
};

var private XComGameStateHistory History;
var privatewrite XComGameState Frame;
var private int HistoryIndex, PlayerID, SoldierA, SoldierB;
var private int RifleA, RifleB;
var private array<DirectShotOffer> Offers;
var private ReplyRisk RiskX, RiskY;
var private array<FirePlan> Plans;

/** Per-action verification and the latest slot's result. The target
 * recorder copies the fields before advancing to the next slot.
 */
var private XComGameState_Unit StandardShooter;
var private XComGameState_Ability StandardAbility;
var private XComGameState_Player StandardPlayer;
var private X2WeaponTemplate StandardWeapon;
var private X2Effect_ApplyWeaponDamage StandardMiss;
var private X2WeaponUpgradeTemplate StandardStock;
var private int MissDamage, MissPierce;
var private bool bIgnoreMissArmor, bBypassMissShields;
var private string StockName;
var privatewrite int StandardLiving;
var private int StandardStreak, StandardLevel;
var private int StandardAmmoID, StandardAmmoPierce;
var private float StandardGraze, StandardPierce, StandardShield;
var private string StandardGate, EffectFailure;
var private bool bRetreatPreview;
var privatewrite int StandardItemID, StandardHit, StandardRaw, StandardMin, StandardMax;
var privatewrite XComGameState_Item StandardItem;
var privatewrite float StandardKill, StandardLoss, StandardShieldLoss;
var private int StandardShred;
var privatewrite float SurvivingShred;
var privatewrite string StandardFields;
var privatewrite bool bCheckRecovery;
var privatewrite float StandardRecovery;
/** Slot-local sustain and fraction reaching its threshold in one damage event. */
var private XComGameState_Effect StandardBind;
var private XComGameState_Unit PricedTarget;
var private int StandardThreshold;
var private float StandardReached;

// Only scalar evidence survives cleanup of a failed scan. Reset on every ScanActors.
var private string ScanFailure, ComparisonFailure;

/** Keep the earliest rejection, even if later rows fail for other reasons.
 * Zero IDs mean unavailable. Never keep a game object in the diagnostic.
 */
private function bool BlockScan(string Stage, string Reason, int SoldierID, int AbilityID, int ItemID, int TargetID)
{
    local string Detail;

    if (ScanFailure == "")
    {
        Detail = Stage $ "/" $ Reason $ "/" $ Max(0, SoldierID) $ "/" $ Max(0, AbilityID)
            $ "/" $ Max(0, ItemID) $ "/" $ Max(0, TargetID);
        ScanFailure = Detail;
    }
    return false;
}

/** Report the first observed problem for the current attempt only. */
function string FailureDetail()
{
    if (ScanFailure != "")
        return ScanFailure;
    return ComparisonFailure;
}

/** Discard a failed comparison while allowing another query on a valid scan. */
private function ClearComparison()
{
    local ReplyRisk Empty;

    Plans.Length = 0;
    RiskX = Empty;
    RiskY = Empty;
}

/** Discard partial scans and all references from the previous observation. */
private function ClearOffers()
{
    ClearComparison();
    Offers.Length = 0;
    History = none;
    Frame = none;
    HistoryIndex = -1;
    PlayerID = 0;
    SoldierA = 0;
    SoldierB = 0;
}

/** Never reuse a snapshot across a new frame, history replacement or player change. */
private function bool Current()
{
    if (History != none && History == `XCOMHISTORY && Frame != none && HistoryIndex >= 0
        && History.GetCurrentHistoryIndex() == HistoryIndex && Frame.HistoryIndex == HistoryIndex
        && History.GetGameStateFromHistory(HistoryIndex) == Frame && `TACTICALRULES != none
        && PlayerID > 0 && `TACTICALRULES.GetLocalClientPlayerObjectID() == PlayerID
        && `TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID == PlayerID)
        return true;
    ClearOffers();
    return false;
}

/** Check the template and the applied stat change of one live ADVENT
 * shield. Use the original grant only as a consistency bound. Never add
 * it back to the remaining points, including on the caster itself.
 */
private static function bool EnergyShieldMatches(XComGameState_Effect Active, X2Effect_Persistent Effect,
    float Remaining)
{
    local X2Effect_EnergyShield Energy;
    local name Origin;

    Origin = Active.ApplyEffectParameters.EffectRef.SourceTemplateName;
    Energy = X2Effect_EnergyShield(Effect);
    if (Energy == none || Energy.Class != class'X2Effect_EnergyShield' || Energy.EffectName != 'EnergyShieldEffect'
        || (Origin != 'EnergyShield' && Origin != 'EnergyShieldMk3')
        || Active.ApplyEffectParameters.SourceStateObjectRef.ObjectID <= 0
        || Active.iTurnsRemaining <= 0 || Energy.bInfiniteDuration || !Energy.bRemoveWhenSourceDies
        || Energy.WatchRule != eGameRule_PlayerTurnEnd || Energy.EffectAddedFn != none || Energy.EffectRemovedFn != none
        || Energy.m_aStatChanges.Length != 1 || Active.StatChanges.Length != 1)
        return false;
    return Remaining > 0.0 && Remaining <= Active.StatChanges[0].StatAmount
        && Active.StatChanges[0].StatAmount < float(MaxInt)
        && Active.StatChanges[0].StatAmount == float(int(Active.StatChanges[0].StatAmount))
        && Active.StatChanges[0].StatType == eStat_ShieldHP && Active.StatChanges[0].ModOp == MODOP_Addition
        && Energy.m_aStatChanges[0].StatType == eStat_ShieldHP && Energy.m_aStatChanges[0].ModOp == MODOP_Addition
        && Energy.m_aStatChanges[0].StatAmount == Active.StatChanges[0].StatAmount;
}

/**
 * Qualify self-applied effects against the actor's role. The native table
 * already includes aim and crit. A sword bonus is irrelevant only when its
 * declared item differs from the weapon of this verified direct shot.
 */
private function bool ShotPassive(XComGameState_Unit UnitState, XComGameState_Effect Active,
    X2Effect_Persistent Effect, bool bDefending)
{
    if (Active.ApplyEffectParameters.SourceStateObjectRef.ObjectID != UnitState.ObjectID)
        return false;
    if (bDefending)
    {
        // Alert levels already contribute to the current native preview.
        // Tick callbacks and changes on damage still fail StableEffects.
        if ((Effect.Class == class'X2Effect_YellowAlert' || Effect.Class == class'X2Effect_PersistentStatChangeRestoreDefault')
            && Effect.EffectName == 'YellowAlert')
            return true;
        if (Effect.Class == class'X2Effect_RedAlert' || Effect.Class == class'X2Effect_PersistentStatChangeRestoreDefault')
            return Effect.EffectName == 'RedAlert';
        // The stock Muton modifier is restricted to StandardMelee.
        // This reader prices ranged shots only. Never transfer it to melee.
        if (Effect.Class == class'X2Effect_ToHitModifier'
            && Effect.EffectName == class'X2Ability'.default.CounterattackDodgeEffectName)
            return true;
        return (Effect.Class == class'X2Effect_Persistent' && Effect.EffectName == 'CounterattackDescription')
            || (Effect.Class == class'X2Effect_MeleeDamageAdjust' && Effect.EffectName == 'VulnerabilityMelee')
            || (Effect.Class == class'X2Effect_Persistent' && Effect.EffectName == 'Regeneration')
            || (Effect.Class == class'X2Effect_DamageImmunity' && Effect.EffectName == 'ZombieInitialization');
    }
    if (Effect.Class == class'X2Effect_BonusWeaponDamage')
        return StandardShooter == UnitState && StandardItemID > 0
            && Active.ApplyEffectParameters.ItemStateObjectRef.ObjectID > 0
            && Active.ApplyEffectParameters.ItemStateObjectRef.ObjectID != StandardItemID;
    return (Effect.Class == class'X2Effect_DamageImmunity' && Effect.EffectName == 'MedikitBonus')
        || (Effect.Class == class'X2Effect_Unkillable' && Effect.EffectName == 'UnkillableEffect')
        || (Effect.Class == class'X2Effect_Persistent' && Effect.EffectName == 'IntrusionProtocolPassive')
        || (Effect.Class == class'X2Effect_Squadsight' && Effect.EffectName == 'Squadsight')
        || (Effect.Class == class'X2Effect_LaserSight' && Effect.EffectName == 'LaserSight')
        || (Effect.Class == class'X2Effect_ToHitModifier' && Effect.EffectName == 'BlademasterAim');
}

/** A current stationary shot uses live aim. A defense-only GREMLIN
 * and a verified turn-begin poison tick do not modify this shot's damage.
 * Never grant this exception to a target, a future turn or a reaction.
 */
private function bool CurrentShooterModifier(XComGameState_Unit Soldier,
    XComGameState_Effect Active, X2Effect_Persistent Effect)
{
    local int PoisonID, Tick;

    if (Effect.Class != class'X2Effect_AidProtocol'
        && (Effect.Class != class'X2Effect_PersistentStatChange' || Effect.EffectName != 'Poisoned'))
        return false;
    if (Effect.WatchRule != eGameRule_PlayerTurnBegin
        || (Effect.bCanTickEveryAction && (Soldier.GetMyTemplate() == none || Soldier.GetMyTemplate().bCanTickEffectsEveryAction))
        || Effect.TickTriggers.Length != 0 || Effect.bRemoveWhenSourceDamaged
        || Effect.bEffectForcesBleedout || Effect.EffectTickedFn != none)
        return false;
    if (Effect.Class == class'X2Effect_AidProtocol' && Effect.EffectName == 'AidProtocol')
        return Effect.ApplyOnTick.Length == 0 && Active.StatChanges.Length == 1
            && Active.StatChanges[0].StatType == eStat_Defense
            && Active.StatChanges[0].ModOp == MODOP_Addition;
    return Effect.Class == class'X2Effect_PersistentStatChange' && Effect.EffectName == 'Poisoned'
        && !Effect.bRemoveWhenSourceDies
        && class'APX_UnitStats'.static.ReadActivePoisonEffect(History, HistoryIndex, Soldier.ObjectID, PoisonID)
        && PoisonID == Active.ObjectID
        && class'APX_UnitStats'.static.ReadActivePoisonTickDamage(History, HistoryIndex, Soldier.ObjectID, PoisonID, Tick);
}

/** No second damage roll, armor change or rupture, even on a miss. */
private static function bool EmptyPart(const out WeaponDamageValue Part)
{
    return Part.Damage == 0 && Part.Spread == 0 && Part.PlusOne == 0 && Part.Pierce == 0
        && Part.Crit == 0 && Part.Shred == 0 && Part.Rupture == 0;
}

/** Accept a tracer with one unconditional, empty damage modifier.
 * WOTC requires an addressable local for EmptyPart's const out input.
 */
private static function bool IsPlainTracer(X2AmmoTemplate Ammo)
{
    local WeaponDamageValue TracerDamage;

    if (Ammo == none || Ammo.DataName != 'TracerRounds' || Ammo.DamageModifiers.Length != 1
        || Ammo.DamageModifiers[0].TargetCondition != none)
        return false;
    TracerDamage = Ammo.DamageModifiers[0].DamageValue;
    return EmptyPart(TracerDamage);
}

/** Admit only the current weapon's stock AP or zero-damage tracer.
 * Aim already comes from the native table. Do not infer ammunition from
 * a perk alone or admit another item, extra damage, or conditional payloads.
 */
private function bool ReadLoadedRound(XComGameState_Effect Active, X2Effect Effect)
{
    local XComGameState_Item RoundItem;
    local X2AmmoTemplate Ammo;
    local X2Effect_APRounds Piercing;
    local int AmmoID;

    if ((Effect.Class != class'X2Effect_APRounds' && Effect.Class != class'X2Effect_TracerRounds')
        || StandardItem == none || !StandardItem.HasLoadedAmmo() || StandardAmmoID != 0
        || !StandardAbility.GetMyTemplate().bAllowAmmoEffects
        || Active.ApplyEffectParameters.SourceStateObjectRef.ObjectID != StandardShooter.ObjectID)
        return false;
    AmmoID = Active.ApplyEffectParameters.ItemStateObjectRef.ObjectID;
    if (AmmoID <= 0 || StandardItem.LoadedAmmo.ObjectID != AmmoID
        || StandardShooter.InventoryItems.Find('ObjectID', AmmoID) == INDEX_NONE)
        return false;
    RoundItem = XComGameState_Item(History.GetGameStateForObjectID(AmmoID));
    Ammo = X2AmmoTemplate(StandardItem.GetLoadedAmmoTemplate(StandardAbility));
    if (RoundItem == none || RoundItem.bRemoved || RoundItem.ObjectID != AmmoID
        || RoundItem.OwnerStateObject.ObjectID != StandardShooter.ObjectID
        || Ammo == none || RoundItem.GetMyTemplate() != Ammo || Ammo.bBypassShields
        || Ammo.TargetEffects.Length != 0)
        return false;
    if (Effect.Class == class'X2Effect_APRounds')
    {
        Piercing = X2Effect_APRounds(Effect);
        if (Ammo.DataName != 'APRounds' || Ammo.DamageModifiers.Length != 0
            || Piercing.CritDamage != 0 || Piercing.Pierce <= 0 || Piercing.Pierce > 100)
            return false;
        StandardAmmoPierce = Piercing.Pierce;
    }
    else if (!IsPlainTracer(Ammo))
        return false;
    StandardAmmoID = AmmoID;
    return true;
}

/** Only a direct native target can supply a verified source-side Bound.
 * The pair and retreat scans retain their own effect restrictions.
 */
private function bool StableEffects(XComGameState_Unit UnitState, bool bTarget,
    optional float DirectShield, optional bool bDirectTarget)
{
    local StateObjectReference Ref;
    local XComGameState_Effect Active;
    local X2Effect_Persistent Effect;
    local array<int> Seen;
    local bool bPassive;

    EffectFailure = "count";
    if (UnitState.AffectedByEffects.Length > 64)
        return false;
    foreach UnitState.AffectedByEffects(Ref)
    {
        EffectFailure = "reference";
        if (Ref.ObjectID <= 0 || Seen.Find(Ref.ObjectID) != INDEX_NONE)
            return false;
        Seen.AddItem(Ref.ObjectID);
        Active = XComGameState_Effect(History.GetGameStateForObjectID(Ref.ObjectID));
        if (Active == none || Active.bRemoved || Active.ObjectID != Ref.ObjectID
            || Active.ApplyEffectParameters.TargetStateObjectRef.ObjectID != UnitState.ObjectID)
            return false;
        Effect = Active.GetX2Effect();
        if (Effect == none)
            return false;
        EffectFailure = "class";
        // Healing after the enemy turn starts is accounted for by ReadTick.
        if (Effect.Class == class'X2Effect_Regeneration' && (bTarget
            || (bDirectTarget && Active.ApplyEffectParameters.SourceStateObjectRef.ObjectID == UnitState.ObjectID)))
        {
            if (bDirectTarget)
                bCheckRecovery = true;
            continue;
        }
        if (!bTarget && !bDirectTarget && UnitState == StandardShooter && !bRetreatPreview
            && (CurrentShooterModifier(UnitState, Active, Effect) || ReadLoadedRound(Active, Effect)))
            continue;
        bPassive = ShotPassive(UnitState, Active, Effect, bTarget || bDirectTarget);
        if (!bPassive && Effect.Class != class'X2Effect_PersistentStatChange' && Effect.Class != class'X2Effect_Persistent'
            && Effect.Class != class'X2Effect_EnergyShield')
        {
            EffectFailure = "class|shot_blocker=" $ Effect.Class.Name $ "/" $ Effect.EffectName;
            return false;
        }
        EffectFailure = "trigger|shot_blocker=" $ Effect.Class.Name $ "/" $ Effect.EffectName;
        if (Effect.EffectTickedFn != none || Effect.ApplyOnTick.Length != 0 || Effect.TickTriggers.Length != 0
            || Effect.bRemoveWhenSourceDamaged
            || Effect.bEffectForcesBleedout || Effect.EffectName == 'AdventStilettoRoundsEffect')
            return false;
        if (bDirectTarget && Effect.EffectName == class'X2AbilityTemplateManager'.default.BoundName)
        {
            EffectFailure = "bind";
            if (StandardBind != none)
                return false;
            StandardBind = class'APX_CombatPlanner'.static.ReadBindingSource(StandardShooter, UnitState, Active);
            if (StandardBind == none)
                return false;
            StandardThreshold = X2Effect_ViperBindSustained(StandardBind.GetX2Effect()).FragileAmount;
            continue;
        }
        if (Effect.bCanTickEveryAction)
            return false;
        if (Effect.Class == class'X2Effect_EnergyShield')
        {
            EffectFailure = "shield_link";
            if (DirectShield <= 0.0 || !EnergyShieldMatches(Active, Effect, DirectShield))
                return false;
            DirectShield = 0.0;
        }
        else if (Effect.bRemoveWhenSourceDies && !bPassive)
        {
            EffectFailure = "source_death";
            return false;
        }
    }
    return true;
}

/** Read the first reason a shot cannot be modeled as a paid, final action.
 * Native availability checks ammo and charges. Projection spends a private copy.
 */
private static function string FinalShotBlock(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints PointCost;
    local array<name> Points;
    local bool bPaid;

    if (Ability.GetMyTemplate().AbilityCosts.Length > 8 || Soldier.ActionPoints.Length == 0
        || Soldier.ActionPoints.Length > 8)
        return "ap_limit";
    if (Soldier.IsConcealed())
        return "concealed";
    if (Soldier.HasSoldierAbility('DeathFromAbove') || Soldier.HasSoldierAbility('Implacable')
        || Soldier.HasSoldierAbility('Serial') || Soldier.HasSoldierAbility('Quickdraw'))
        return "action_perk";
    bPaid = false;
    foreach Ability.GetMyTemplate().AbilityCosts(Cost)
    {
        if (Cost == none)
            return "cost_missing";
        if (Cost.Class == class'X2AbilityCost_Ammo' || Cost.Class == class'X2AbilityCost_Charges')
            continue;
        PointCost = X2AbilityCost_ActionPoints(Cost);
        if (PointCost == none || bPaid)
            return "cost_shape";
        if (PointCost.bFreeCost)
            return "free_cost";
        if (PointCost.bMoveCost
            || (Cost.Class != class'X2AbilityCost_ActionPoints' && Cost.Class != class'X2AbilityCost_QuickdrawActionPoints')
            || PointCost.AllowedTypes.Length > 16 || PointCost.GetPointCost(Ability, Soldier) <= 0)
            return "cost_shape";
        bPaid = true;
    }
    if (!bPaid)
        return "cost_missing";
    if (!class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, Soldier, Points, false, true))
        return "ap_projection";
    if (Points.Length != 0)
        return "ap_remaining";
    return "";
}

/** Preserve the boolean contract for the final native recheck and cone retreat. */
static function bool EndsAction(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    return FinalShotBlock(Soldier, Ability) == "";
}

/** Inspect installed names, never invoke free fire/kill callbacks. A missing
 * template is not proof of an empty slot. The ordinary preview includes aim.
 */
private static function bool SafeUpgrades(XComGameState_Item Item)
{
    local array<name> Names;
    local name UpgradeName;
    local X2ItemTemplateManager Manager;
    local X2WeaponUpgradeTemplate Upgrade;

    Names = Item.GetMyWeaponUpgradeTemplateNames();
    if (Names.Length == 0)
        return true;
    Manager = class'X2ItemTemplateManager'.static.GetItemTemplateManager();
    if (Manager == none || Names.Length > 32)
        return false;
    foreach Names(UpgradeName)
    {
        if (UpgradeName == '')
            continue;
        Upgrade = X2WeaponUpgradeTemplate(Manager.FindItemTemplate(UpgradeName));
        if (Upgrade == none || Upgrade.DataName != UpgradeName || !EmptyPart(Upgrade.BonusDamage)
            || Upgrade.FreeKillFn != none || Upgrade.FreeFireCostFn != none || Upgrade.BonusAbilities.Length != 0)
            return false;
    }
    return true;
}

/** Holo can change subsequent aim even on a miss. Only a single direct
 * HP forecast can ignore that extra effect. Pair and retreat previews
 * still require the perk to be inactive. Bleeding must remain dormant.
 */
private static function bool InactiveRider(XComGameState_Unit Soldier, X2Effect Effect, optional bool bDirect)
{
    local X2Condition_AbilityProperty Required;
    local X2Condition_UnitEffectsOnSource Source;
    local name Perk;

    if (Effect.Class == class'X2Effect_Knockback')
        return X2Effect_Knockback(Effect).OnlyOnDeath;
    if (Effect.Class == class'X2Effect_HoloTarget' && Effect.TargetConditions.Length == 1)
    {
        Required = X2Condition_AbilityProperty(Effect.TargetConditions[0]);
        if (Required == none || Required.Class != class'X2Condition_AbilityProperty'
            || Required.OwnerHasSoldierAbilities.Length != 1)
            return false;
        Perk = Required.OwnerHasSoldierAbilities[0];
        return (Perk == 'HoloTargeting' || Perk == 'ChosenHoloTargeting') && (bDirect || !Soldier.HasSoldierAbility(Perk));
    }
    if (Effect.Class != class'X2Effect_Persistent' || X2Effect_Persistent(Effect).EffectName != class'X2StatusEffects'.default.BleedingName
        || Effect.TargetConditions.Length != 2)
        return false;
    Source = X2Condition_UnitEffectsOnSource(Effect.TargetConditions[1]);
    return Source != none && Source.Class == class'X2Condition_UnitEffectsOnSource' && Source.RequireEffects.Length == 1
        && Source.RequireEffects[0].EffectName == 'AdventStilettoRoundsEffect'
        && !Soldier.IsUnitAffectedByEffectName('AdventStilettoRoundsEffect');
}

/** Return one plain hit and allow at most the native upgrade-only miss.
 * The pair scan requires that miss to be dormant. StandardLoadout can
 * also prove one deterministic stock for a direct attack.
 */
private static function X2Effect_ApplyWeaponDamage OrdinaryEffects(XComGameState_Unit Soldier, X2AbilityTemplate Template, optional bool bPriceShred)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage Hit, Miss;

    Hit = class'APX_CombatPlanner'.static.BindSingleHitEffect(Template);
    if (Hit == none || Hit.bApplyOnMiss || Hit.bIgnoreBaseDamage || Hit.DamageTag != ''
        || Hit.bIgnoreArmor || Hit.bBypassShields || !EmptyPart(Hit.EffectDamageValue)
        || Hit.TargetConditions.Length != 0 || Hit.DamageTypes.Length != 0
        || Template.AbilityShooterEffects.Length != 0
        || (!bPriceShred && Hit.Class == class'X2Effect_Shredder' && Soldier.HasSoldierAbility('Shredder')))
        return none;
    Miss = class'APX_BindMiss'.static.MissEffect(Template);
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == Hit)
            continue;
        if (Effect == Miss && Miss.DamageTag == 'Miss' && EmptyPart(Miss.EffectDamageValue))
            continue;
        if (!InactiveRider(Soldier, Effect, bPriceShred))
            return none;
    }
    return Hit;
}

/** Both planners require exactly one plain weapon damage component. */
private static function bool SimpleBase(X2WeaponTemplate Weapon)
{
    return Weapon != none && Weapon.BonusWeaponEffects.Length == 0 && Weapon.ExtraDamage.Length == 0
        && Weapon.BaseDamage.Damage > Weapon.BaseDamage.Spread && Weapon.BaseDamage.DamageType != ''
        && Weapon.BaseDamage.Shred == 0 && Weapon.BaseDamage.Rupture == 0
        && class'APX_RegenerationChoice'.static.ValidSpreadShot(Weapon.BaseDamage, 100);
}

/** Check the live weapon binding in native lookup order. A reference is
 * evidence of the claimed source only, even when it names another owner's item.
 */
private function string WeaponBlock(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    XComGameState_Item Item)
{
    if (Ability.SourceAmmo.ObjectID != 0)
        return "ammo";
    if (Item == none || Item.bRemoved || Item.ObjectID <= 0
        || Item.ObjectID != Ability.SourceWeapon.ObjectID || History.GetGameStateForObjectID(Item.ObjectID) != Item
        || Soldier.InventoryItems.Find('ObjectID', Item.ObjectID) == INDEX_NONE)
        return "weapon_link";
    if (Item.OwnerStateObject.ObjectID != Soldier.ObjectID)
        return "weapon_owner";
    if (Item.HasLoadedAmmo() && (Soldier != StandardShooter || Ability != StandardAbility
        || StandardAmmoID <= 0 || Item.LoadedAmmo.ObjectID != StandardAmmoID))
        return "ammo";
    if (!class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped(Item.InventorySlot))
        return "weapon_slot";
    return "";
}

/** Resolve one equipped weapon once. The pair scan also requests the first veto. */
private function X2WeaponTemplate CarriedWeapon(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    optional out string Reason)
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;

    Item = Ability.GetSourceWeapon();
    Reason = WeaponBlock(Soldier, Ability, Item);
    if (Reason != "")
        return none;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    Reason = "weapon_profile";
    if (!SimpleBase(Weapon))
        return none;
    Reason = "upgrade";
    if (!SafeUpgrades(Item))
        return none;
    Reason = "";
    return Weapon;
}

/** Read the equipped stock once, before visiting any targets. Without
 * a miss effect require the original, damage-free upgrade contract.
 */
private function X2WeaponTemplate StandardLoadout()
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;

    StandardStock = none;
    StockName = "-";
    MissDamage = 0;
    MissPierce = 0;
    bIgnoreMissArmor = false;
    bBypassMissShields = false;
    StandardMiss = class'APX_BindMiss'.static.MissEffect(StandardAbility.GetMyTemplate());
    // Loaded rounds use only damage-free upgrades. Stocks, executions
    // and free-fire callbacks remain on the conservative preview path.
    if (StandardMiss == none || StandardAmmoID > 0)
        return CarriedWeapon(StandardShooter, StandardAbility);
    Item = class'APX_BindMiss'.static.StockSource(History, StandardShooter, StandardAbility,
        StandardMiss, StandardStock, true);
    if (Item == none)
        return none;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (!SimpleBase(Weapon))
        return none;
    if (StandardStock != none)
    {
        StockName = string(StandardStock.DataName);
        if (StockName == "-" || InStr(StockName, "|") != INDEX_NONE
            || InStr(StockName, Chr(10)) != INDEX_NONE || InStr(StockName, Chr(13)) != INDEX_NONE)
            return none;
        MissDamage = StandardStock.BonusDamage.Damage;
        MissPierce = StandardStock.BonusDamage.Pierce;
        bIgnoreMissArmor = StandardMiss.bIgnoreArmor;
        bBypassMissShields = StandardMiss.bBypassShields;
    }
    return Weapon;
}

/** Read the installed stock Shredder values for supported weapon technologies. */
private static function int InstalledShred(X2WeaponTemplate Weapon)
{
    if (Weapon.WeaponTech == 'magnetic')
        return class'X2Effect_Shredder'.default.MagneticShred;
    if (Weapon.WeaponTech == 'beam')
        return class'X2Effect_Shredder'.default.BeamShred;
    if (Weapon.WeaponTech == 'conventional')
        return class'X2Effect_Shredder'.default.ConventionalShred;
    return -1;
}

/** Bind only a stock standalone shot. The pair comparison still rejects
 * changes to armor between hypothetical attacks. */
private function string StandardSource()
{
    local X2Effect_ApplyWeaponDamage Hit;

    if (!class'APX_RepositionPlanner'.static.SupportsForecast(StandardAbility, true))
        return "calculator";
    StandardShred = 0;
    Hit = OrdinaryEffects(StandardShooter, StandardAbility.GetMyTemplate(), !bRetreatPreview);
    if (Hit == none)
        return "source_hit_or_rider";
    if (!StableEffects(StandardShooter, false))
        return "source_" $ EffectFailure;
    StandardGraze = Hit.GRAZE_DMG_MULT;
    StandardWeapon = StandardLoadout();
    if (StandardWeapon == none)
        return "weapon_or_upgrade";
    if (Hit.Class == class'X2Effect_Shredder' && StandardShooter.HasSoldierAbility('Shredder'))
    {
        StandardShred = InstalledShred(StandardWeapon);
        if (StandardShred <= 0)
            return "shred_tech";
    }
    StandardPierce = StandardShooter.GetCurrentStat(eStat_ArmorPiercing);
    if (StandardPierce < 0.0)
        return "pierce";
    StandardPierce += float(StandardAmmoPierce);
    if (!(StandardPierce >= 0.0 && StandardPierce < float(MaxInt)) || StandardPierce != float(int(StandardPierce))
        || int(StandardPierce) > MaxInt - Max(StandardWeapon.BaseDamage.Pierce, MissPierce))
        return "pierce";
    return "";
}

/** Bind one current, stationary weapon action to the controller's current frame.
 * A fresh reader is allocated per action, independent of recording. Only
 * this call enumerates living soldiers, never the loop over target slots.
 * The separate retreat preview uses a narrower effect contract.
 * It reads immediate elimination only, never healing or a post-move shot.
 * A sibling slot can reuse the same decision's positive roster count.
 */
function BeginStandard(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    const out GameRulesCache_Unit Cache, int DecisionIndex, int CivilianMargin, optional bool bRetreat,
    optional int KnownLiving)
{
    // Rescue affects action priority independently of the damage model.
    StandardAmmoID = 0;
    StandardAmmoPierce = 0;
    bRetreatPreview = bRetreat;
    StandardGate = "stale";
    StandardItemID = Ability.SourceWeapon.ObjectID;
    StandardItem = none;
    History = `XCOMHISTORY;
    HistoryIndex = DecisionIndex;
    if (History == none || `TACTICALRULES == none || HistoryIndex < 0)
        return;
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (StandardItemID > 0)
        StandardItem = XComGameState_Item(History.GetGameStateForObjectID(StandardItemID));
    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    if (!Current() || Frame.HistoryIndex != HistoryIndex || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID
        || Cache.LastUpdateHistoryIndex != HistoryIndex)
        return;
    StandardPlayer = XComGameState_Player(History.GetGameStateForObjectID(PlayerID));
    if (StandardPlayer == none || StandardPlayer.bRemoved || StandardPlayer.ObjectID != PlayerID
        || StandardPlayer.GetTeam() != eTeam_XCom || StandardPlayer.MissStreak < 0
        || !class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, PlayerID)
        || Soldier.bRemoved || Soldier.IsMindControlled() || Ability.bRemoved
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID
        || (Ability.GetMyTemplateName() != 'StandardShot' && Ability.GetMyTemplateName() != 'SniperStandardFire'
            && Ability.GetMyTemplateName() != 'PistolStandardShot')
        || Soldier.Abilities.Find('ObjectID', Ability.ObjectID) == INDEX_NONE
        || History.GetGameStateForObjectID(Ability.ObjectID) != Ability
        || History.GetGameStateForObjectID(Soldier.ObjectID) != Soldier)
        return;
    StandardShooter = Soldier;
    StandardAbility = Ability;
    StandardStreak = StandardPlayer.MissStreak;
    StandardLevel = `TacticalDifficultySetting;
    StandardGate = StandardSource();
    if (StandardGate == "" && bRetreatPreview && KnownLiving > 0)
        StandardLiving = KnownLiving;
    else if (StandardGate == "")
        StandardLiving = class'APX_RegenerationChoice'.static.CountAimSoldiers(
            History, PlayerID, Soldier.ObjectID, 0, true);
}

/** Verify both ends of a preview read against the same history, shooter,
 * weapon, ability, team, tactical difficulty and unadvanced miss streak.
 */
private function bool StandardCurrent(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    XComGameState_Unit Enemy)
{
    local XComGameState_Item Item;

    if (!Current() || Soldier == none || Ability == none || Enemy == none
        || Soldier != StandardShooter || Ability != StandardAbility)
        return false;
    Item = StandardItem;
    return Item != none && !Item.bRemoved && Item.GetMyTemplate() == StandardWeapon
        && Item.OwnerStateObject.ObjectID == Soldier.ObjectID && Item.ObjectID == StandardItemID
        && History.GetGameStateForObjectID(PlayerID) == StandardPlayer
        && StandardPlayer.MissStreak == StandardStreak && StandardLevel == `TacticalDifficultySetting
        && History.GetGameStateForObjectID(Soldier.ObjectID) == Soldier
        && History.GetGameStateForObjectID(Enemy.ObjectID) == Enemy
        && History.GetGameStateForObjectID(Ability.ObjectID) == Ability
        && Ability.SourceWeapon.ObjectID == StandardItemID
        && History.GetGameStateForObjectID(StandardItemID) == Item;
}

/** Return a reason before estimating a target with special defenses.
 * Regeneration, including an unverified tick, stays on the prior path.
 */
private function string StandardDefense(XComGameState_Unit Enemy, const out AvailableTarget Target, float Armor)
{
    if (Target.PrimaryTarget.ObjectID != Enemy.ObjectID || Target.AdditionalTargets.Length != 0
        || Enemy.bRemoved || Enemy.bRemovedFromPlay || !Enemy.IsAlive() || Enemy.GetTeam() != eTeam_Alien
        || Enemy.IsMindControlled() || Enemy.GetCurrentStat(eStat_HP) > Enemy.GetMaxStat(eStat_HP))
        return "target";
    StandardShield = Enemy.GetCurrentStat(eStat_ShieldHP);
    if (!(StandardShield >= 0.0 && StandardShield < float(MaxInt)) || StandardShield != float(int(StandardShield)))
        return "shield";
    if (Enemy.GetRupturedValue() != 0)
        return "target_rupture";
    if (!StableEffects(Enemy, bRetreatPreview, StandardShield, !bRetreatPreview))
        return "target_" $ EffectFailure;
    if (Enemy.IsImmuneToDamage(StandardWeapon.BaseDamage.DamageType))
        return "target_immunity";
    if (StandardStock != none && !class'APX_BindMiss'.static.CanAffectSource(Enemy, StandardMiss, StandardStock))
        return "miss_effect";
    if (!(Armor >= 0.0 && Armor < float(MaxInt)) || Armor != float(int(Armor)))
        return "armor";
    return "";
}

/** Record only bounded scalar inputs and outputs. No later preview is
 * needed to reconstruct the alternative's prediction. Table order is
 * success, crit, graze, miss and the first entry can be negative.
 */
private function string StandardInputs(const out ShotBreakdown Breakdown, int RawChance,
    float Health, float Armor, const out WeaponDamageValue Part)
{
    return "|shot_gate=priced|shot_raw=" $ RawChance $ "|shot_hit=" $ StandardHit
        $ "|shot_table=" $ Breakdown.ResultTable[eHit_Success] $ "/" $ Breakdown.ResultTable[eHit_Crit]
        $ "/" $ Breakdown.ResultTable[eHit_Graze] $ "/" $ Breakdown.ResultTable[eHit_Miss]
        $ "|shot_hp=" $ Health $ "|shot_armor=" $ Armor $ "|shot_pierce=" $ StandardPierce
        $ "|shot_part=" $ Part.Damage $ "/" $ Part.Spread $ "/" $ Part.PlusOne $ "/" $ Part.Crit $ "/" $ Part.Pierce
        $ "|shot_mult=" $ StandardGraze $ "|shot_kill=" $ StandardKill $ "|shot_loss=" $ StandardLoss
        $ "|shot_shred=" $ StandardShred $ "|shot_surviving_shred=" $ SurvivingShred
        $ "|shot_shield=" $ StandardShield $ "|shot_shield_loss=" $ StandardShieldLoss
        $ "|shot_stock=" $ StockName $ "|shot_miss_damage=" $ MissDamage $ "|shot_miss_pierce=" $ MissPierce
        $ "|shot_miss_ignore_armor=" $ int(bIgnoreMissArmor) $ "|shot_miss_bypass_shields=" $ int(bBypassMissShields);
}

/**
 * A surviving hit can create only as many additional recoverable wounds as
 * remain after healing prior damage. Keep unverified ticks out of the tally.
 */
private function float RecoveryBudget(XComGameState_Unit Enemy, float Health)
{
    local int Heal;
    local string Detail;
    local float Maximum;

    if (!bCheckRecovery)
        return 0.0;
    Maximum = Enemy.GetMaxStat(eStat_HP);
    if (Health > Maximum || class'APX_RegenerationChoice'.static.ReadTick(History, Enemy, Heal, Detail) != "turn_begin")
        return 0.0;
    return FMax(0.0, float(Heal) - (Maximum - Health));
}

/** Consume this slot's existing previews only. On failure expose a reason
 * and keep the original score. Read the output values only on true.
 */
function bool PriceStandard(XComGameState_Unit Soldier, XComGameState_Ability Ability, XComGameState_Unit Enemy,
    const out AvailableTarget Target, const out ShotBreakdown Breakdown, int RawChance,
    const out WeaponDamageValue Low, const out WeaponDamageValue High, int AllowsShield, float Armor)
{
    local float Health;
    local string Gate;

    local WeaponDamageValue ImpactLow, ImpactHigh;

    SurvivingShred = 0.0;
    StandardKill = 0.0;
    bCheckRecovery = false;
    StandardRecovery = 0.0;
    PricedTarget = none;
    StandardBind = none;
    StandardThreshold = 0;
    StandardReached = 0.0;
    StandardLoss = 0.0;
    StandardShieldLoss = 0.0;
    StandardHit = -1;
    StandardRaw = RawChance;
    StandardMin = Low.Damage;
    StandardMax = High.Damage;
    StandardFields = "|shot_gate=" $ StandardGate;
    if (StandardGate != "")
        return false;
    StandardFields = "|shot_gate=stale";
    if (!StandardCurrent(Soldier, Ability, Enemy))
        return false;
    Gate = StandardDefense(Enemy, Target, Armor);
    if (Gate != "")
    {
        StandardFields = "|shot_gate=" $ Gate;
        return false;
    }
    StandardHit = class'APX_RegenerationChoice'.static.StandardChance(Ability,
        StandardLiving, StandardLevel, StandardStreak, RawChance);
    StandardFields = "|shot_gate=aim";
    if (StandardHit < 0)
        return false;
    Health = Enemy.GetCurrentStat(eStat_HP);
    StandardFields = "|shot_gate=preview_or_table";
    if (Low.Shred != StandardShred || High.Shred != StandardShred)
        return false;
    // The impact sees the original armor. Only remove the independently
    // verified shred component from private copies of the native preview.
    ImpactLow = Low;
    ImpactHigh = High;
    // The SDK includes GetExtraArmorPiercing in both endpoints. Move
    // that exact portion into armor mitigation once, preserving the inputs.
    if (ImpactLow.Pierce < StandardAmmoPierce || ImpactHigh.Pierce < StandardAmmoPierce)
        return false;
    ImpactLow.Pierce -= StandardAmmoPierce;
    ImpactHigh.Pierce -= StandardAmmoPierce;
    ImpactLow.Shred = 0;
    ImpactHigh.Shred = 0;
    if (!class'APX_RegenerationChoice'.static.EstimateProtectedShot(Breakdown, RawChance, StandardHit, true,
        StandardWeapon.BaseDamage, ImpactLow, ImpactHigh, AllowsShield, Health, StandardShield,
        FMax(0.0, Armor - StandardPierce), MissDamage, MissPierce, bIgnoreMissArmor, bBypassMissShields,
        StandardGraze, StandardKill, StandardLoss, StandardShieldLoss, StandardThreshold, StandardReached,
        RecoveryBudget(Enemy, Health), StandardRecovery))
        return false;
    StandardFields = "|shot_gate=stale";
    if (!StandardCurrent(Soldier, Ability, Enemy))
        return false;
    // A conservative lower bound when even the stock could kill on a miss.
    SurvivingShred = FMin(Armor, float(StandardShred)) * FMax(0.0, StandardHit * 0.01 - StandardKill);
    StandardFields = StandardInputs(Breakdown, RawChance, Health, Armor, StandardWeapon.BaseDamage);
    PricedTarget = Enemy;
    return true;
}

/** Freeze the just-priced slot for the two possible orders. The next
 * XCOM attack sees a reset streak after a hit, an increment after an
 * eligible miss, or the unchanged streak after a low-chance miss.
 */
function bool ExportConeShot(APX_ConeVolley Volley, const out ShotBreakdown Breakdown)
{
    local string Gate, Detail;
    local int Heal;

    if (Volley == none || !bRetreatPreview || StandardHit < 0 || StandardStreak == MaxInt
        || !StandardCurrent(Volley.Actor, Volley.Ability, Volley.Enemy)
        || Breakdown.FinalHitChance != StandardRaw)
        return false;
    Gate = class'APX_RegenerationChoice'.static.ReadTick(History, Volley.Enemy, Heal, Detail, false, true);
    if (Gate != "" && Gate != "turn_begin" && Gate != "timing_only")
        return false;
    Volley.Heal = Heal;
    Volley.Raw = Min(100, StandardRaw);
    Volley.Chance = StandardHit;
    Volley.AfterHit = class'APX_RegenerationChoice'.static.StandardChance(StandardAbility,
        StandardLiving, StandardLevel, 0, StandardRaw);
    Volley.AfterMiss = class'APX_RegenerationChoice'.static.StandardChance(StandardAbility,
        StandardLiving, StandardLevel, StandardStreak + 1, StandardRaw);
    if (Volley.AfterHit < 0 || Volley.AfterMiss < 0)
        return false;
    Volley.Health = Volley.Enemy.GetCurrentStat(eStat_HP);
    Volley.Maximum = Volley.Enemy.GetMaxStat(eStat_HP);
    Volley.Shield = StandardShield;
    Volley.Armor = FMax(0.0, Volley.Enemy.GetArmorMitigationForUnitFlag() - StandardPierce);
    Volley.HitPierce = StandardWeapon.BaseDamage.Pierce;
    Volley.ItemID = StandardItemID;
    Volley.SourceItem = StandardItem;
    if (!class'APX_RegenerationChoice'.static.ExportConeRolls(Volley, Breakdown, StandardWeapon.BaseDamage, StandardGraze))
        return false;
    Volley.AddMiss(MissDamage, MissPierce, bIgnoreMissArmor, bBypassMissShields);
    return StandardCurrent(Volley.Actor, Volley.Ability, Volley.Enemy);
}

/** Score the current direct slot once. Both death and reaching FragileAmount
 * remove this sustain. The two events are nested damage thresholds, so take
 * their maximum. Return -1 for the prior estimate when evidence is incomplete.
 * Record the separate fractions before the next slot reuses this reader.
 */
function float StandardBindValue(int Threshold, XComGameState_Unit Soldier,
    XComGameState_Ability Ability, XComGameState_Unit Enemy)
{
    local float ReleaseChance;

    if (PricedTarget != Enemy || StandardBind == none || StandardBind.bRemoved
        || Threshold <= 0 || Threshold != StandardThreshold
        || !StandardCurrent(Soldier, Ability, Enemy)
        || StandardBind.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Enemy.ObjectID
        || History.GetGameStateForObjectID(StandardBind.ObjectID) != StandardBind)
    {
        StandardFields = StandardFields $ "|shot_bind_gate=source_unverified";
        return -1.0;
    }
    ReleaseChance = FMax(StandardReached, StandardKill);
    StandardFields = StandardFields $ "|shot_bind_gate=priced|shot_bind_effect=" $ StandardBind.ObjectID
        $ "|shot_bind_victim=" $ StandardBind.ApplyEffectParameters.TargetStateObjectRef.ObjectID
        $ "|shot_bind_threshold=" $ Threshold $ "|shot_bind_reached=" $ StandardReached
        $ "|shot_bind_release=" $ ReleaseChance;
    return 40.0 * ReleaseChance;
}

/** Reuse the just-priced target's stock and immunity proof for a verified
 * Bind threshold. A converted miss is a hit, and shield loss alone cannot
 * break Bind. The result is a percentage, not additional damage points.
 */
function int StandardBindMiss(int Threshold, float Armor)
{
    local float Shield;

    if (Threshold <= 0 || MissDamage <= 0 || StandardHit < 0 || StandardHit >= 100)
        return 0;
    Shield = StandardShield;
    if (bIgnoreMissArmor)
        Armor = 0.0;
    if (bBypassMissShields)
        Shield = 0.0;
    if (class'APX_BindMiss'.static.PostShieldDamage(MissDamage, Armor, StandardPierce + float(MissPierce), Shield)
        < float(Threshold))
        return 0;
    return 100 - StandardHit;
}

/** Resolve one visible target's current defenses and single known heal.
 * Only effects with a supported result and damage contract may reach preview.
 */
private function bool ReadDefense(XComGameState_Unit Enemy, out DirectShotOffer Row)
{
    local string Gate, Detail;

    if (Enemy.GetTeam() != eTeam_Alien || Enemy.GetRupturedValue() != 0 || !StableEffects(Enemy, true))
        return false;
    Gate = class'APX_RegenerationChoice'.static.ReadTick(History, Enemy, Row.Heal, Detail);
    if (Gate != "" && Gate != "turn_begin")
        return false;
    Row.Health = Enemy.GetCurrentStat(eStat_HP);
    Row.Maximum = Enemy.GetMaxStat(eStat_HP);
    Row.Shield = Enemy.GetCurrentStat(eStat_ShieldHP);
    Row.Armor = Enemy.GetArmorMitigationForUnitFlag();
    return Row.Health > 0.0 && Row.Health <= Row.Maximum && Row.Shield >= 0.0
        && Row.Armor >= 0.0 && Row.Armor == float(int(Row.Armor));
}

/** Return an empty reason only for a usable target price. Preserve the
 * original short circuit and at most one hit and damage preview per slot.
 */
private function string ReadPrice(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    X2WeaponTemplate Weapon, AvailableTarget Target, out DirectShotOffer Row)
{
    local WeaponDamageValue Low, High;
    local int AllowsShield;
    local float Pierce;

    if (Weapon == none)
        return "weapon_missing";
    if (!ReadDefense(Enemy, Row))
        return "defense";
    if (Enemy.IsImmuneToDamage(Weapon.BaseDamage.DamageType))
        return "immunity";
    Row.RawChance = Row.Ability.GetShotBreakdown(Target, Row.Preview);
    if (class'APX_RegenerationChoice'.static.OrdinaryHitChance(Row.Preview, Row.RawChance) < 0)
        return "hit_preview";
    Row.Ability.GetDamagePreview(Target.PrimaryTarget, Low, High, AllowsShield);
    Pierce = Soldier.GetCurrentStat(eStat_ArmorPiercing);
    if (!class'APX_RegenerationChoice'.static.MatchesPreview(Weapon.BaseDamage, Low, High, AllowsShield))
        return "damage_preview";
    if (Pierce < 0.0 || Pierce >= float(MaxInt) || Pierce != float(int(Pierce))
        || int(Pierce) > MaxInt - Weapon.BaseDamage.Pierce)
        return "pierce";
    Row.Part = Weapon.BaseDamage;
    Row.Part.Pierce += int(Pierce);
    return "";
}

/** Tie one cache entry to the actual visible hostile. Never turn a broken
 * reference, failed revalidation or a partial target list into a missing shot.
 */
private function bool AddOffer(XComGameState_Unit Soldier, XComGameState_Ability Ability, X2WeaponTemplate Weapon,
    const out AvailableAction Action, int Index, const out array<StateObjectReference> Visible,
    optional string SourceReason)
{
    local DirectShotOffer Row;
    local XComGameState_Unit Enemy;
    local AvailableTarget Target;

    Target = Action.AvailableTargets[Index];
    Row.TargetID = Target.PrimaryTarget.ObjectID;
    if (Row.TargetID <= 0 || Visible.Find('ObjectID', Row.TargetID) == INDEX_NONE)
        return BlockScan("scan", "target", Soldier.ObjectID, Ability.ObjectID, Ability.SourceWeapon.ObjectID, Row.TargetID);
    Enemy = XComGameState_Unit(History.GetGameStateForObjectID(Row.TargetID));
    if (Enemy == none || Enemy.ObjectID != Row.TargetID || Enemy.bRemoved || Enemy.bRemovedFromPlay
        || Enemy.GetMyTemplate() == none || Enemy.IsMindControlled()
        || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Visible)
        || Ability.GetMyTemplate().CheckTargetConditions(Ability, Soldier, Enemy) != 'AA_Success')
        return BlockScan("scan", "target_check", Soldier.ObjectID, Ability.ObjectID, Ability.SourceWeapon.ObjectID, Row.TargetID);
    Row.SoldierID = Soldier.ObjectID;
    Row.Ability = Ability;
    if (SourceReason == "")
    {
        if (Target.AdditionalTargets.Length != 0)
            SourceReason = "multiple";
        else
            SourceReason = ReadPrice(Soldier, Enemy, Weapon, Target, Row);
    }
    Row.bPriced = SourceReason == "";
    if (!Row.bPriced)
        BlockScan("shot", SourceReason, Row.SoldierID, Ability.ObjectID, Ability.SourceWeapon.ObjectID, Row.TargetID);
    Offers.AddItem(Row);
    return true;
}

/** Classify actor, aim, AP and effect gates before looking up the weapon. */
private function string SourceBlock(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    X2AbilityTemplate Template, bool bStable)
{
    local string Reason;

    if (!bStable)
        return "actor_effect";
    if (!class'APX_RepositionPlanner'.static.SupportsForecast(Ability, true)
        || X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc).bHitsAreCrits
        || X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc).bMultiTargetOnly)
        return "aim";
    Reason = FinalShotBlock(Soldier, Ability);
    if (Reason != "")
        return Reason;
    if (OrdinaryEffects(Soldier, Template) == none)
        return "effects";
    return "";
}

/** Price the stationary rifle and pistol families. Preserve other
 * direct attack options as unpriced so they cannot imply exclusive access.
 */
private function bool ReadAction(XComGameState_Unit Soldier, const out AvailableAction Action,
    const out array<StateObjectReference> Visible, bool bStable)
{
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;
    local int Index, TargetID;
    local array<int> SeenTargets;
    local string Reason;

    if (Action.AvailableCode == '' || Action.AvailableCode == 'AA_UnknownError')
        return BlockScan("scan", "availability", Soldier.ObjectID, Action.AbilityObjectRef.ObjectID, 0, 0);
    Ability = XComGameState_Ability(History.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.bRemoved || Ability.ObjectID != Action.AbilityObjectRef.ObjectID)
        return BlockScan("scan", "ability", Soldier.ObjectID, Action.AbilityObjectRef.ObjectID, 0, 0);
    if (Ability.OwnerStateObject.ObjectID != Soldier.ObjectID || Ability.GetMyTemplate() == none)
        return BlockScan("scan", "ability_binding", Soldier.ObjectID, Ability.ObjectID, Ability.SourceWeapon.ObjectID, 0);
    if (Action.AvailableCode != 'AA_Success')
        return true;
    Template = Ability.GetMyTemplate();
    // The WOTC subclass MovingMelee requires a path and is not a direct shot.
    if (!Action.bInputTriggered || Action.bFreeAim || Template.Hostility != eHostility_Offensive
        || Template.AbilityTargetStyle == none || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
    {
        if (Ability.GetMyTemplateName() != 'StandardShot' && Ability.GetMyTemplateName() != 'PistolStandardShot'
            && Ability.GetMyTemplateName() != 'SniperStandardFire')
            return true;
        return BlockScan("scan", "input", Soldier.ObjectID, Ability.ObjectID, Ability.SourceWeapon.ObjectID, 0);
    }
    if (Action.AvailableTargets.Length == 0 || Offers.Length + Action.AvailableTargets.Length > 16)
        return BlockScan("scan", "target_count", Soldier.ObjectID, Ability.ObjectID, Ability.SourceWeapon.ObjectID, 0);
    if (Ability.CanActivateAbility(Soldier) != 'AA_Success')
        return BlockScan("scan", "activation", Soldier.ObjectID, Ability.ObjectID, Ability.SourceWeapon.ObjectID, 0);
    Weapon = none;
    Reason = SourceBlock(Soldier, Ability, Template, bStable);
    if (Reason == "")
        Weapon = CarriedWeapon(Soldier, Ability, Reason);
    for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
    {
        TargetID = Action.AvailableTargets[Index].PrimaryTarget.ObjectID;
        if (SeenTargets.Find(TargetID) != INDEX_NONE)
            return BlockScan("scan", "duplicate_target", Soldier.ObjectID, Ability.ObjectID, Ability.SourceWeapon.ObjectID, TargetID);
        if (!AddOffer(Soldier, Ability, Weapon, Action, Index, Visible, Reason))
            return false;
        SeenTargets.AddItem(TargetID);
    }
    return true;
}

/**
 * Scope this decision's comparison to the weapons that won the ordinary
 * ranking. Each rifle still has to pass every native and projected AP check.
 */
function SelectRifles(int FirstID, int SecondID)
{
    RifleA = FirstID;
    RifleB = SecondID;
}

/**
 * A pistol sharing all its targets with this actor's winning rifle adds no
 * new target to the order comparison. A pistol-only target, area rider or
 * invalid reference keeps the original conservative scan. Never mask other
 * attack families, or infer the rifle will remain legal after moving.
 */
private function bool CoveredPistol(XComGameState_Unit Soldier, const out AvailableAction Action,
    const out GameRulesCache_Unit Cache)
{
    local XComGameState_Ability Pistol, Rifle;
    local AvailableAction Winner;
    local AvailableTarget Target;
    local int ID;

    if ((RifleA <= 0 && RifleB <= 0) || Action.AvailableCode != 'AA_Success'
        || !Action.bInputTriggered || Action.bFreeAim || Action.AvailableTargets.Length == 0
        || Action.AvailableTargets.Length > 2)
        return false;
    Pistol = XComGameState_Ability(History.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Pistol == none || Pistol.bRemoved || Pistol.ObjectID != Action.AbilityObjectRef.ObjectID
        || Pistol.OwnerStateObject.ObjectID != Soldier.ObjectID || Pistol.GetMyTemplate() == none
        || Pistol.GetMyTemplateName() != 'PistolStandardShot')
        return false;
    foreach Cache.AvailableActions(Winner)
    {
        ID = Winner.AbilityObjectRef.ObjectID;
        if (ID <= 0 || (ID != RifleA && ID != RifleB))
            continue;
        Rifle = XComGameState_Ability(History.GetGameStateForObjectID(ID));
        if (Rifle == none || Rifle.OwnerStateObject.ObjectID != Soldier.ObjectID
            || Rifle.GetMyTemplateName() != 'SniperStandardFire' || Winner.AvailableCode != 'AA_Success')
            return false;
        foreach Action.AvailableTargets(Target)
        {
            if (Target.AdditionalTargets.Length != 0 || Target.PrimaryTarget.ObjectID <= 0
                || Winner.AvailableTargets.Find('PrimaryTarget', Target.PrimaryTarget) == INDEX_NONE)
                return false;
        }
        return true;
    }
    return false;
}

/** UpdateAndAddUnitAbilities can append actions from child units. Ignore
 * an extra row only after proving both directions of the subsystem link
 * and confirming that neither the cache nor the ability accepts input.
 */
private function bool PassiveChild(XComGameState_Unit Soldier, const out AvailableAction Action)
{
    local XComGameState_Unit Child;
    local XComGameState_Ability Ability;

    Ability = XComGameState_Ability(History.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.bRemoved || Ability.ObjectID != Action.AbilityObjectRef.ObjectID
        || Action.bInputTriggered || Ability.GetMyTemplate() == none || Ability.IsAbilityInputTriggered()
        || Soldier.ComponentObjectIds.Find(Ability.OwnerStateObject.ObjectID) == INDEX_NONE)
        return false;
    Child = XComGameState_Unit(History.GetGameStateForObjectID(Ability.OwnerStateObject.ObjectID));
    return Child != none && Child.ObjectID == Ability.OwnerStateObject.ObjectID && !Child.bRemoved
        && Child.m_bSubsystem && Child.OwningObjectId == Soldier.ObjectID
        && Child.Abilities.Find('ObjectID', Ability.ObjectID) != INDEX_NONE;
}

/** Require every own ID exactly once before discounting passive children.
 * Never reinterpret a missing, duplicated or unbound row as a lack of targets.
 */
private function bool OnlyPassiveExtras(XComGameState_Unit Soldier, const out GameRulesCache_Unit Cache)
{
    local AvailableAction Action;
    local array<int> Found;
    local int Key, Owned;

    if (Cache.AvailableActions.Length <= Soldier.Abilities.Length || Cache.AvailableActions.Length > 128)
        return false;
    Owned = 0;
    foreach Cache.AvailableActions(Action)
    {
        Key = Action.AbilityObjectRef.ObjectID;
        if (Key <= 0 || Found.Find(Key) != INDEX_NONE)
            return false;
        Found.AddItem(Key);
        if (Soldier.Abilities.Find('ObjectID', Key) != INDEX_NONE)
            Owned += 1;
        else if (!PassiveChild(Soldier, Action))
            return false;
    }
    return Owned == Soldier.Abilities.Length;
}

/** Identify the first difference in each direction without querying an
 * ability or refreshing the cache. An unequal list never proves absence.
 * Larger caches remain blocked with explicit counts and no guessed IDs.
 */
private static function string CacheDifference(XComGameState_Unit Soldier, const out GameRulesCache_Unit Cache)
{
    local StateObjectReference Ref;
    local AvailableAction Action;
    local array<int> Found;
    local int Missing, Extra;
    local string Counts;

    Counts = "cache_lists=" $ Soldier.Abilities.Length $ "/" $ Cache.AvailableActions.Length;
    if (Cache.AvailableActions.Length > 128)
        return Counts $ "/unknown/unknown";
    Missing = 0;
    Extra = 0;
    foreach Cache.AvailableActions(Action)
    {
        Found.AddItem(Action.AbilityObjectRef.ObjectID);
        if (Extra == 0 && Soldier.Abilities.Find('ObjectID', Action.AbilityObjectRef.ObjectID) == INDEX_NONE)
            Extra = Action.AbilityObjectRef.ObjectID;
    }
    foreach Soldier.Abilities(Ref)
    {
        if (Found.Find(Ref.ObjectID) == INDEX_NONE)
        {
            Missing = Ref.ObjectID;
            break;
        }
    }
    return Counts $ "/" $ Missing $ "/" $ Extra;
}

/** Read the unit's own complete native cache once. Missing or duplicate
 * ability references invalidate the scan instead of proving a target absent.
 */
private function bool ReadSoldier(XComGameState_Unit Soldier, const out array<StateObjectReference> Visible)
{
    local GameRulesCache_Unit Cache;
    local AvailableAction Action;
    local array<int> Seen;
    local int AbilityID;
    local bool bStable;

    if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Soldier, PlayerID) || Soldier.bRemoved
        || Soldier.ObjectID <= 0 || !Soldier.IsAbleToAct() || Soldier.IsMindControlled()
        || History.GetGameStateForObjectID(Soldier.ObjectID) != Soldier
        || Soldier.Abilities.Length == 0 || Soldier.Abilities.Length > 128)
        return BlockScan("scan", "actor", Soldier.ObjectID, 0, 0, 0);
    if (!`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID)
        return BlockScan("scan", "cache", Soldier.ObjectID, 0, 0, 0);
    if (Cache.LastUpdateHistoryIndex != HistoryIndex)
        return BlockScan("scan", "cache_history", Soldier.ObjectID, 0, 0, 0);
    if (Cache.AvailableActions.Length != Soldier.Abilities.Length && !OnlyPassiveExtras(Soldier, Cache))
    {
        BlockScan("scan", "cache_count", Soldier.ObjectID, 0, 0, 0);
        ScanFailure = ScanFailure @ CacheDifference(Soldier, Cache);
        return false;
    }
    bStable = StableEffects(Soldier, false);
    foreach Cache.AvailableActions(Action)
    {
        AbilityID = Action.AbilityObjectRef.ObjectID;
        if (Cache.AvailableActions.Length > Soldier.Abilities.Length
            && Soldier.Abilities.Find('ObjectID', AbilityID) == INDEX_NONE)
            continue;
        if (AbilityID <= 0 || Seen.Find(AbilityID) != INDEX_NONE
            || Soldier.Abilities.Find('ObjectID', AbilityID) == INDEX_NONE)
            return BlockScan("scan", "ability_list", Soldier.ObjectID, AbilityID, 0, 0);
        Seen.AddItem(AbilityID);
        if (!CoveredPistol(Soldier, Action, Cache) && !ReadAction(Soldier, Action, Visible, bStable))
            return false;
    }
    return true;
}

/** Require the original active pair or the already spent partner.
 * Do not refresh the cache or forecast a ruler action to diagnose a stop.
 */
private function bool ReadActors(XComGameState_Unit First, XComGameState_Unit Second,
    const out array<StateObjectReference> Visible, bool bSpent)
{
    if (Visible.Length > 128)
        return BlockScan("scan", "visible_limit", 0, 0, 0, 0);
    if (!ReadSoldier(First, Visible))
        return false;
    if (bSpent)
    {
        if (!class'APX_SquadPlanner'.static.IsLocalSoldier(Second, PlayerID)
            || Second.bRemoved || Second.IsMindControlled() || Second.ActionPoints.Length != 0
            || History.GetGameStateForObjectID(Second.ObjectID) != Second)
            return BlockScan("scan", "spent_actor", Second.ObjectID, 0, 0, 0);
    }
    else if (!ReadSoldier(Second, Visible))
        return false;
    if (class'APX_ActionEconomy'.static.HasVisibleRulerReaction(First, Visible))
        return BlockScan("scan", "ruler", 0, 0, 0, 0);
    if (!Current())
        return BlockScan("scan", "frame", 0, 0, 0, 0);
    return true;
}

/** Replace the snapshot for two local actors. After a confirmed opening,
 * the spent actor supplies only a tile for exposure. No attack is inferred.
 */
private function bool ScanActors(XComGameState SourceFrame, XComGameState_Unit First,
    XComGameState_Unit Second, bool bSpent)
{
    local array<StateObjectReference> Visible;
    local XComGameState_Player PlayerState;

    ScanFailure = "";
    ComparisonFailure = "";
    ClearOffers();
    if (SourceFrame == none || `TACTICALRULES == none || First == none || Second == none
        || First.ObjectID == Second.ObjectID)
        return BlockScan("scan", "inputs", 0, 0, 0, 0);
    Frame = SourceFrame;
    History = `XCOMHISTORY;
    HistoryIndex = Frame.HistoryIndex;
    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    if (!Current())
        return BlockScan("scan", "frame", 0, 0, 0, 0);
    PlayerState = XComGameState_Player(History.GetGameStateForObjectID(PlayerID));
    if (PlayerState == none || PlayerState.bRemoved || PlayerState.ObjectID != PlayerID || PlayerState.GetTeam() != eTeam_XCom)
    {
        ClearOffers();
        return BlockScan("scan", "player", 0, 0, 0, 0);
    }
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(PlayerID, Visible);
    if (!ReadActors(First, Second, Visible, bSpent))
    {
        ClearOffers();
        return false;
    }
    SoldierA = First.ObjectID;
    SoldierB = Second.ObjectID;
    return true;
}

/** Read both active actors once. Empty and incomplete remain distinct. */
function bool Scan(XComGameState SourceFrame, XComGameState_Unit First, XComGameState_Unit Second)
{
    return ScanActors(SourceFrame, First, Second, false);
}

/** List distinct direct targets, including unpriced ones. A failed scan
 * clears the caller's array. Cache order conveys no priority.
 */
function bool ListTargets(int SoldierID, out array<int> TargetIDs)
{
    local DirectShotOffer Row;

    TargetIDs.Length = 0;
    if (!Current() || (SoldierID != SoldierA && SoldierID != SoldierB))
        return false;
    foreach Offers(Row)
    {
        if (Row.SoldierID == SoldierID && TargetIDs.Find(Row.TargetID) == INDEX_NONE)
            TargetIDs.AddItem(Row.TargetID);
    }
    return true;
}

/** Return a unique usable index, -1 for no direct shot, or -2 for an
 * existing but ambiguous or unsupported option. Caller checks the snapshot.
 */
private function int FindOffer(int SoldierID, int TargetID)
{
    local int Index, Found;

    Found = -1;
    for (Index = 0; Index < Offers.Length; ++Index)
    {
        if (Offers[Index].SoldierID != SoldierID || Offers[Index].TargetID != TargetID)
            continue;
        if (Found >= 0 || !Offers[Index].bPriced)
            return -2;
        Found = Index;
    }
    return Found;
}

/** Require complete agreement between the combat scan and current ability
 * IDs. Target ordering may change. The caller also checks the total count.
 */
function bool MatchesShot(int Count, int SoldierID, int AbilityID, int TargetID)
{
    local int Index;

    if (!Current() || Count != Offers.Length)
        return false;
    Index = FindOffer(SoldierID, TargetID);
    return Index >= 0 && Offers[Index].Ability.ObjectID == AbilityID;
}

/** Only 'missing' in a complete snapshot proves the lack of a direct shot.
 * 'ready' describes one supported offer, never permission to dispatch it.
 */
function name OfferStatus(int SoldierID, int TargetID)
{
    local int Index;

    if (!Current() || TargetID <= 0 || (SoldierID != SoldierA && SoldierID != SoldierB))
        return 'unknown';
    Index = FindOffer(SoldierID, TargetID);
    if (Index == -1)
        return 'missing';
    if (Index < 0)
        return 'unpriced';
    return 'ready';
}

/** Evaluate Y separately for each projected chance. No target lookup or
 * native preview occurs in this calculation.
 */
private static function bool PriceAlternative(const out DirectShotOffer Row, int Chance, out float Kill, out float Loss)
{
    local WeaponDamageValue Empty;

    return class'APX_RegenerationChoice'.static.EstimateSpreadPair(Row.Health, Row.Maximum, Row.Shield,
        float(Row.Heal), Row.Armor, Row.Part, Chance, Empty, 0, Kill, Loss);
}

/** Read 9F once per opening. If only one reply exists, pass that same
 * real preview in both slots and use only its own output. Inputs must
 * be fresh. Do not use partial values on failure.
 */
private function bool ReadReplies(const out DirectShotOffer B, const out DirectShotOffer X, const out DirectShotOffer Y,
    bool bFocus, bool bSplit, out ReplyInputs Inputs)
{
    local int HitX, HitY, MissX, MissY;

    if ((!bFocus && !bSplit) || X.Ability != Y.Ability)
        return false;
    if (bFocus && (B.TargetID != X.TargetID || B.Health != X.Health || B.Maximum != X.Maximum
        || B.Shield != X.Shield || B.Heal != X.Heal || B.Armor != X.Armor))
        return false;
    if (bSplit && B.TargetID == Y.TargetID)
        return false;
    if (!class'APX_RegenerationChoice'.static.ReadFollowUpChances(Frame, B.Ability, X.Ability, true,
        B.Preview, B.RawChance, X.Preview, X.RawChance, Y.Preview, Y.RawChance, Inputs.Opening, HitX, HitY, MissX, MissY))
        return false;
    if (bFocus)
    {
        Inputs.SamePart = X.Part;
        Inputs.HitSame = HitX;
        Inputs.MissSame = MissX;
    }
    if (!bSplit)
        return true;
    if (!PriceAlternative(Y, HitY, Inputs.KillHit, Inputs.LossHit))
        return false;
    if (HitY == MissY)
    {
        Inputs.KillMiss = Inputs.KillHit;
        Inputs.LossMiss = Inputs.LossHit;
        return true;
    }
    return PriceAlternative(Y, MissY, Inputs.KillMiss, Inputs.LossMiss);
}

/** Reuse the conditional damage model, with the opening target first.
 * The model gives an unavailable reply with zero benefit no advantage.
 */
private static function bool EvaluateReplies(const out DirectShotOffer B, const out ReplyInputs Inputs,
    float ThreatX, float ThreatY, out float KillX, out float KillY, out float Loss)
{
    return class'APX_RegenerationChoice'.static.EstimateConditionalFollowUp(B.Health, B.Maximum, B.Shield,
        float(B.Heal), B.Armor, B.Part, Inputs.Opening, Inputs.SamePart, Inputs.HitSame, Inputs.KillHit,
        Inputs.LossHit, Inputs.MissSame, Inputs.KillMiss, Inputs.LossMiss,
        ThreatX, ThreatY, KillX, KillY, Loss);
}

/** Combine three verified links from the snapshot. Both replies must be
 * from the same ability. Ignore local outputs on failure.
 */
private function bool PriceChoice(const out DirectShotOffer B, const out DirectShotOffer X, const out DirectShotOffer Y,
    float ThreatX, float ThreatY, out float KillX, out float KillY, out float Loss)
{
    local ReplyInputs Inputs;

    if (!ReadReplies(B, X, Y, true, true, Inputs))
        return false;
    return EvaluateReplies(B, Inputs, ThreatX, ThreatY, KillX, KillY, Loss);
}

/** Price B on X, then A on X or Y. Check OfferStatus separately for B on Y.
 * Reject unpriced alternatives, invalid IDs or stale estimates with three zeros.
 */
function bool EstimateChoice(int FirstID, int SecondID, int SharedID, int AlternativeID,
    float ThreatX, float ThreatY, out float KillX, out float KillY, out float Loss)
{
    local int B, X, Y;
    local float LocalX, LocalY, LocalLoss;
    local DirectShotOffer OpeningRow, FocusRow, SplitRow;

    KillX = 0.0;
    KillY = 0.0;
    Loss = 0.0;
    if (!Current() || FirstID == SecondID || SharedID == AlternativeID
        || FindOffer(FirstID, AlternativeID) == -2)
        return false;
    B = FindOffer(FirstID, SharedID);
    X = FindOffer(SecondID, SharedID);
    Y = FindOffer(SecondID, AlternativeID);
    if (B < 0 || X < 0 || Y < 0)
        return false;
    // Copy only validated offers. WOTC cannot bind a dynamic array element to const out.
    OpeningRow = Offers[B];
    FocusRow = Offers[X];
    SplitRow = Offers[Y];
    if (!PriceChoice(OpeningRow, FocusRow, SplitRow, ThreatX, ThreatY, LocalX, LocalY, LocalLoss) || !Current())
        return false;
    KillX = LocalX;
    KillY = LocalY;
    Loss = LocalLoss;
    return true;
}

/** Reject any extra target, duplicate or unpriced alternative, even if a
 * different first shot would still have a numerical estimate. Three distinct
 * links imply one shared target, four imply two, in this two-actor scan.
 */
private function bool ReadyPair(int XID, int YID)
{
    local DirectShotOffer Row;

    if (XID <= 0 || YID <= 0 || XID == YID || Offers.Length < 3 || Offers.Length > 4)
        return false;
    foreach Offers(Row)
    {
        if ((Row.TargetID != XID && Row.TargetID != YID) || FindOffer(Row.SoldierID, Row.TargetID) < 0)
            return false;
    }
    return true;
}

/** One public capability weight and at most one melee reach lookup per
 * enemy. Do not equate missing geometry or unknown melee reach with safety.
 * At 30 exposure points (open, ordinary threat), the kill weight is 1.
 */
private function bool ReadRisk(int TargetID, XComGameState_Unit A, XComGameState_Unit B, out ReplyRisk Risk)
{
    local XComGameState_Unit Enemy;
    local float Weight, Reach;

    Enemy = XComGameState_Unit(History.GetGameStateForObjectID(TargetID));
    if (Enemy == none || Enemy.ObjectID != TargetID || Enemy.bRemoved || Enemy.bRemovedFromPlay
        || Enemy.Abilities.Length > 128 || !Enemy.IsAlive() || Enemy.IsIncapacitated()
        || !A.IsEnemyUnit(Enemy) || !B.IsEnemyUnit(Enemy)
        || `XWORLD.IsTileOutOfRange(Enemy.TileLocation))
        return false;
    Reach = -1.0;
    if (Enemy.IsMeleeOnly())
    {
        Reach = class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy);
        if (Reach < 0.0)
            return false;
    }
    Weight = class'APX_EnemyKnowledge'.static.TargetThreat(Enemy);
    if (Weight <= 0.0)
        return false;
    Risk.TargetID = TargetID;
    Risk.AgainstA = class'APX_MissionPlanner'.static.ThreatRiskAtTile(A, Enemy, A.TileLocation, Reach, Weight);
    Risk.AgainstB = class'APX_MissionPlanner'.static.ThreatRiskAtTile(B, Enemy, B.TileLocation, Reach, Weight);
    if (Risk.AgainstA < 0.0 || Risk.AgainstB < 0.0)
        return false;
    Risk.Weight = FClamp(0.6 + 0.4 * FMax(Risk.AgainstA, Risk.AgainstB) / 30.0, 0.6, 1.5);
    Risk.Penalty = 65.0 * (Risk.Weight - 0.6);
    return true;
}

/** Bind both unit positions once, before considering any opening. */
private function bool CaptureRisks(int XID, int YID)
{
    local XComGameState_Unit A, B;

    A = XComGameState_Unit(History.GetGameStateForObjectID(SoldierA));
    B = XComGameState_Unit(History.GetGameStateForObjectID(SoldierB));
    if (`XWORLD == none || A == none || B == none || A.ObjectID != SoldierA || B.ObjectID != SoldierB
        || `XWORLD.IsTileOutOfRange(A.TileLocation) || `XWORLD.IsTileOutOfRange(B.TileLocation))
        return false;
    return ReadRisk(XID, A, B, RiskX) && ReadRisk(YID, A, B, RiskY);
}

/** Translate the conditional comparison into net points. Subtract the risk
 * of each survivor once. This equals 9E's weighted kill score minus the same
 * two pre-shot penalties for every opening. Never add a second risk bonus.
 */
private function ScoreOutcome(out FireOutcome Result)
{
    Result.Risk = (1.0 - Result.KillX) * RiskX.Penalty + (1.0 - Result.KillY) * RiskY.Penalty;
    Result.Score = 8.0 * Result.Loss + 39.0 * (Result.KillX + Result.KillY) - Result.Risk;
    Result.bAvailable = true;
}

/** Score a single newly offered shot against two surviving opponents.
 * There is no second roll in this comparison.
 */
private function bool PriceReply(const out DirectShotOffer Row, int Chance)
{
    local FirePlan Plan;
    local float Kill;

    if (!PriceAlternative(Row, Chance, Kill, Plan.Flexible.Loss))
        return false;
    Plan.SoldierID = Row.SoldierID;
    Plan.AbilityID = Row.Ability.ObjectID;
    Plan.TargetID = Row.TargetID;
    if (Row.TargetID == RiskX.TargetID)
        Plan.Flexible.KillX = Kill;
    else
        Plan.Flexible.KillY = Kill;
    ScoreOutcome(Plan.Flexible);
    Plans.AddItem(Plan);
    return true;
}

/** Re-read both alternatives for one remaining weapon using the actual
 * shared streak. Never substitute an absent, unpriced or duplicate shot.
 */
private function bool PriceReplies(XComGameState_Ability Spent, int XID, int YID)
{
    local int X, Y, ChanceX, ChanceY;
    local DirectShotOffer RowX, RowY;

    if (Offers.Length != 2 || XID <= 0 || YID <= 0 || XID == YID
        || Spent == none || Spent.OwnerStateObject.ObjectID != SoldierB)
        return false;
    X = FindOffer(SoldierA, XID);
    Y = FindOffer(SoldierA, YID);
    if (X < 0 || Y < 0 || Offers[X].Ability != Offers[Y].Ability || !CaptureRisks(XID, YID))
        return false;
    // Keep each preview and its price on the same local copy, including ShotBreakdown.
    RowX = Offers[X];
    RowY = Offers[Y];
    if (!class'APX_RegenerationChoice'.static.CurrentReplyChances(Frame, RowX.Ability, Spent,
        RowX.Preview, RowX.RawChance, RowY.Preview, RowY.RawChance, ChanceX, ChanceY))
        return false;
    return PriceReply(RowX, ChanceX) && PriceReply(RowY, ChanceY);
}

/** Build a new comparison after resolution, with no inherited offers,
 * probabilities, damage, defenses or projected actions.
 */
function bool CompareReply(XComGameState SourceFrame, XComGameState_Unit Active,
    XComGameState_Unit SpentUnit, XComGameState_Ability Spent, int XID, int YID)
{
    if (!ScanActors(SourceFrame, Active, SpentUnit, true))
        return false;
    if (!PriceReplies(Spent, XID, YID))
        ComparisonFailure = "reply/price/0/0/0/0";
    else if (!Current())
        ComparisonFailure = "reply/frame/0/0/0/0";
    else
        return true;
    ClearComparison();
    return false;
}

/** Disable only the excluded continuation on a private copy. Zero benefit
 * cannot beat a legal shot with positive value. A lethal opener still
 * contributes its full loss when the other soldier cannot shoot.
 */
private function bool PricePolicy(const out DirectShotOffer First, ReplyInputs Inputs,
    bool bFocus, bool bSplit, out FireOutcome Result)
{
    local WeaponDamageValue Empty;
    local bool bKnown;

    if (!bFocus && !bSplit)
        return false;
    if (!bFocus)
    {
        Inputs.SamePart = Empty;
        Inputs.HitSame = 0;
        Inputs.MissSame = 0;
    }
    if (!bSplit)
    {
        Inputs.KillHit = 0.0;
        Inputs.LossHit = 0.0;
        Inputs.KillMiss = 0.0;
        Inputs.LossMiss = 0.0;
    }
    if (First.TargetID == RiskX.TargetID)
        bKnown = EvaluateReplies(First, Inputs, RiskX.Weight, RiskY.Weight, Result.KillX, Result.KillY, Result.Loss);
    else
        bKnown = EvaluateReplies(First, Inputs, RiskY.Weight, RiskX.Weight, Result.KillY, Result.KillX, Result.Loss);
    if (!bKnown)
        return false;
    ScoreOutcome(Result);
    return true;
}

/** Reuse the single possible plan if only one reply is legal. The placeholder
 * index only fills 9F's second preview slot and never grants another shot.
 */
private function bool PriceOpening(const out DirectShotOffer First, int Same, int Other)
{
    local ReplyInputs Inputs;
    local FirePlan Plan;
    local DirectShotOffer FocusRow, SplitRow;
    local bool bFocus, bSplit;

    bFocus = Same >= 0;
    bSplit = Other >= 0;
    if ((!bFocus && !bSplit) || Same < -1 || Other < -1)
        return false;
    if (!bFocus)
        Same = Other;
    if (!bSplit)
        Other = Same;
    // Resolve the missing slot before copying. The flags still control availability.
    FocusRow = Offers[Same];
    SplitRow = Offers[Other];
    if (!ReadReplies(First, FocusRow, SplitRow, bFocus, bSplit, Inputs))
        return false;

    Plan.SoldierID = First.SoldierID;
    Plan.AbilityID = First.Ability.ObjectID;
    Plan.TargetID = First.TargetID;
    if (bFocus && !PricePolicy(First, Inputs, true, false, Plan.Focus))
        return false;
    if (bSplit && !PricePolicy(First, Inputs, false, true, Plan.Split))
        return false;
    if (!bFocus)
        Plan.Flexible = Plan.Split;
    else if (!bSplit)
        Plan.Flexible = Plan.Focus;
    else if (!PricePolicy(First, Inputs, true, true, Plan.Flexible))
        return false;
    Plans.AddItem(Plan);
    return true;
}

/** Compare each opening once, at most four openings and twelve policies.
 * The other soldier is chosen by identity, independent of scan order.
 */
private function bool PriceOpenings()
{
    local DirectShotOffer First;
    local int SecondID, OtherID;

    foreach Offers(First)
    {
        SecondID = SoldierA;
        if (First.SoldierID == SoldierA)
            SecondID = SoldierB;
        OtherID = RiskX.TargetID;
        if (First.TargetID == RiskX.TargetID)
            OtherID = RiskY.TargetID;
        if (!PriceOpening(First, FindOffer(SecondID, First.TargetID), FindOffer(SecondID, OtherID)))
            return false;
    }
    return true;
}

/** Compare exactly the two direct targets of the current Scan. Return true
 * even on a tie. Never publish partial results or refresh native previews.
 */
function bool ComparePair(int XID, int YID)
{
    ClearComparison();
    ComparisonFailure = "";
    if (!Current())
        ComparisonFailure = "pair/frame/0/0/0/0";
    else if (!ReadyPair(XID, YID))
        ComparisonFailure = "pair/links/0/0/0/0";
    else if (!CaptureRisks(XID, YID))
        ComparisonFailure = "pair/risk/0/0/0/0";
    else if (!PriceOpenings())
        ComparisonFailure = "pair/policies/0/0/0/0";
    else if (!Current())
        ComparisonFailure = "pair/frame/0/0/0/0";
    else
        return true;
    ClearComparison();
    return false;
}

/** Get the raw exposure for one soldier from one enemy before either
 * shot. A negative value means no current comparison for these IDs.
 */
function float Exposure(int SoldierID, int TargetID)
{
    if (!Current() || Plans.Length == 0 || (SoldierID != SoldierA && SoldierID != SoldierB))
        return -1.0;
    if (TargetID == RiskX.TargetID)
    {
        if (SoldierID == SoldierA)
            return RiskX.AgainstA;
        return RiskX.AgainstB;
    }
    if (TargetID == RiskY.TargetID)
    {
        if (SoldierID == SoldierA)
            return RiskY.AgainstA;
        return RiskY.AgainstB;
    }
    return -1.0;
}

/** Read 'focus', 'split' or 'flexible' by opening soldier and target.
 * Return X,Y elimination probabilities in ComparePair order, expected
 * loss, residual risk and net score. Missing plans clear all outputs.
 */
function bool ReadPlan(int SoldierID, int TargetID, name Policy, out float KillX, out float KillY,
    out float Loss, out float Risk, out float Score)
{
    local FirePlan Plan;
    local FireOutcome Result;

    KillX = 0.0;
    KillY = 0.0;
    Loss = 0.0;
    Risk = 0.0;
    Score = 0.0;
    if (!Current())
        return false;
    foreach Plans(Plan)
    {
        if (Plan.SoldierID != SoldierID || Plan.TargetID != TargetID)
            continue;
        if (Policy == 'focus')
            Result = Plan.Focus;
        else if (Policy == 'split')
            Result = Plan.Split;
        else if (Policy == 'flexible')
            Result = Plan.Flexible;
        if (!Result.bAvailable)
            return false;
        KillX = Result.KillX;
        KillY = Result.KillY;
        Loss = Result.Loss;
        Risk = Result.Risk;
        Score = Result.Score;
        return true;
    }
    return false;
}

/** Report only a unique best opening and its margin in planner points.
 * Compare the two largest scores before applying the rounding tolerance,
 * so a chain of close scores never depends on iteration order. No dispatch.
 */
function bool Recommend(out int SoldierID, out int AbilityID, out int TargetID, out float Margin)
{
    local int Index, Best, RunnerUp;

    SoldierID = 0;
    AbilityID = 0;
    TargetID = 0;
    Margin = 0.0;
    if (!Current() || Plans.Length < 2)
        return false;
    Best = -1;
    RunnerUp = -1;
    for (Index = 0; Index < Plans.Length; ++Index)
    {
        if (Best < 0 || Plans[Index].Flexible.Score > Plans[Best].Flexible.Score)
        {
            RunnerUp = Best;
            Best = Index;
        }
        else if (RunnerUp < 0 || Plans[Index].Flexible.Score > Plans[RunnerUp].Flexible.Score)
            RunnerUp = Index;
    }
    if (Plans[Best].Flexible.Score - Plans[RunnerUp].Flexible.Score <= 0.001)
        return false;
    SoldierID = Plans[Best].SoldierID;
    AbilityID = Plans[Best].AbilityID;
    TargetID = Plans[Best].TargetID;
    Margin = Plans[Best].Flexible.Score - Plans[RunnerUp].Flexible.Score;
    return true;
}
