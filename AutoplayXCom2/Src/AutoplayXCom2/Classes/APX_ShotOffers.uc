/** Read two soldiers' current direct shots once. Only complete, same-frame
 * scans can establish that a target is missing. Never select or submit an action.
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

var private XComGameStateHistory History;
var private XComGameState Frame;
var private int HistoryIndex, PlayerID, SoldierA, SoldierB;
var private array<DirectShotOffer> Offers;

/** Discard partial scans and all references from the previous observation. */
private function ClearOffers()
{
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

/** Accept only known inert stock effects and the target's separately verified
 * regeneration. Unknown subclasses can change the result, damage or action budget.
 */
private function bool StableEffects(XComGameState_Unit UnitState, bool bTarget)
{
    local StateObjectReference Ref;
    local XComGameState_Effect Active;
    local X2Effect_Persistent Effect;
    local array<int> Seen;

    if (UnitState.AffectedByEffects.Length > 64)
        return false;
    foreach UnitState.AffectedByEffects(Ref)
    {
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
        if (bTarget && Effect.Class == class'X2Effect_Regeneration')
            continue;
        if ((Effect.Class != class'X2Effect_PersistentStatChange' && Effect.Class != class'X2Effect_Persistent')
            || Effect.EffectTickedFn != none || Effect.ApplyOnTick.Length != 0 || Effect.TickTriggers.Length != 0
            || Effect.bCanTickEveryAction || Effect.bRemoveWhenSourceDamaged || Effect.bRemoveWhenSourceDies
            || Effect.bEffectForcesBleedout || Effect.EffectName == 'AdventStilettoRoundsEffect')
            return false;
    }
    return true;
}

/** Confirm one paid, stationary attack with no remaining points. Native
 * availability checks ammo and charges. ProjectAfterAction spends a private copy.
 */
private static function bool EndsAction(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints PointCost;
    local array<name> Points;
    local bool bPaid;

    if (Ability.GetMyTemplate().AbilityCosts.Length > 8 || Soldier.ActionPoints.Length == 0
        || Soldier.ActionPoints.Length > 8 || Soldier.IsConcealed()
        || Soldier.HasSoldierAbility('DeathFromAbove') || Soldier.HasSoldierAbility('Implacable')
        || Soldier.HasSoldierAbility('Serial') || Soldier.HasSoldierAbility('Quickdraw'))
        return false;
    bPaid = false;
    foreach Ability.GetMyTemplate().AbilityCosts(Cost)
    {
        if (Cost == none)
            return false;
        if (Cost.Class == class'X2AbilityCost_Ammo' || Cost.Class == class'X2AbilityCost_Charges')
            continue;
        PointCost = X2AbilityCost_ActionPoints(Cost);
        if (PointCost == none || bPaid || PointCost.bFreeCost || PointCost.bMoveCost
            || (Cost.Class != class'X2AbilityCost_ActionPoints' && Cost.Class != class'X2AbilityCost_QuickdrawActionPoints')
            || PointCost.AllowedTypes.Length > 16 || PointCost.GetPointCost(Ability, Soldier) <= 0)
            return false;
        bPaid = true;
    }
    return bPaid && class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, Soldier, Points, false, true)
        && Points.Length == 0;
}

/** No second damage roll, armor change or rupture, even on a miss. */
private static function bool EmptyPart(const out WeaponDamageValue Part)
{
    return Part.Damage == 0 && Part.Spread == 0 && Part.PlusOne == 0 && Part.Pierce == 0
        && Part.Crit == 0 && Part.Shred == 0 && Part.Rupture == 0;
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

/** The two stock Holo effects also apply on misses. Admit them only when
 * the declared source prerequisite is absent. The stock bleeding effect
 * likewise requires an active Stiletto effect on the shooter.
 */
private static function bool InactiveRider(XComGameState_Unit Soldier, X2Effect Effect)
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
        return (Perk == 'HoloTargeting' || Perk == 'ChosenHoloTargeting') && !Soldier.HasSoldierAbility(Perk);
    }
    if (Effect.Class != class'X2Effect_Persistent' || X2Effect_Persistent(Effect).EffectName != class'X2StatusEffects'.default.BleedingName
        || Effect.TargetConditions.Length != 2)
        return false;
    Source = X2Condition_UnitEffectsOnSource(Effect.TargetConditions[1]);
    return Source != none && Source.Class == class'X2Condition_UnitEffectsOnSource' && Source.RequireEffects.Length == 1
        && Source.RequireEffects[0].EffectName == 'AdventStilettoRoundsEffect'
        && !Soldier.IsUnitAffectedByEffectName('AdventStilettoRoundsEffect');
}

/** Require one exact stock hit and at most the dormant stock upgrade miss
 * effect. CarriedWeapon separately excludes actual bonus and tagged damage.
 */
private static function bool OrdinaryEffects(XComGameState_Unit Soldier, X2AbilityTemplate Template)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage Hit, Miss;

    Hit = class'APX_CombatPlanner'.static.BindSingleHitEffect(Template);
    if (Hit == none || Hit.bApplyOnMiss || Hit.bIgnoreBaseDamage || Hit.DamageTag != ''
        || Hit.bIgnoreArmor || Hit.bBypassShields || !EmptyPart(Hit.EffectDamageValue)
        || Hit.TargetConditions.Length != 0 || Hit.DamageTypes.Length != 0
        || Template.AbilityShooterEffects.Length != 0
        || (Hit.Class == class'X2Effect_Shredder' && Soldier.HasSoldierAbility('Shredder')))
        return false;
    Miss = class'APX_BindMiss'.static.MissEffect(Template);
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == Hit)
            continue;
        if (Effect == Miss && Miss.DamageTag == 'Miss' && EmptyPart(Miss.EffectDamageValue))
            continue;
        if (!InactiveRider(Soldier, Effect))
            return false;
    }
    return true;
}

/** Resolve one equipped weapon without alternative ammo, extra damage
 * sources, bonus effects, or a modifier that can change the next attack.
 */
private function X2WeaponTemplate CarriedWeapon(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;

    Item = Ability.GetSourceWeapon();
    if (Ability.SourceAmmo.ObjectID != 0 || Item == none || Item.bRemoved || Item.ObjectID <= 0
        || Item.ObjectID != Ability.SourceWeapon.ObjectID || History.GetGameStateForObjectID(Item.ObjectID) != Item
        || Soldier.InventoryItems.Find('ObjectID', Item.ObjectID) == INDEX_NONE
        || Item.OwnerStateObject.ObjectID != Soldier.ObjectID || Item.HasLoadedAmmo()
        || !class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped(Item.InventorySlot))
        return none;
    Weapon = X2WeaponTemplate(Item.GetMyTemplate());
    if (Weapon == none || Weapon.BonusWeaponEffects.Length != 0 || Weapon.ExtraDamage.Length != 0
        || Weapon.BaseDamage.Damage <= Weapon.BaseDamage.Spread
        || Weapon.BaseDamage.DamageType == '' || Weapon.BaseDamage.Shred != 0 || Weapon.BaseDamage.Rupture != 0
        || !class'APX_RegenerationChoice'.static.ValidSpreadShot(Weapon.BaseDamage, 100) || !SafeUpgrades(Item))
        return none;
    return Weapon;
}

/** Verify raw endpoints before adding the shooter's armor piercing. The
 * shield allowance is a damage amount, not a boolean or post-armor bound.
 */
private static function bool MatchesPreview(const out WeaponDamageValue Part,
    const out WeaponDamageValue Low, const out WeaponDamageValue High, int AllowsShield)
{
    local int Upper;

    Upper = Part.Damage + Part.Spread;
    if (Part.PlusOne > 0)
        ++Upper;
    return Low.Damage == Part.Damage - Part.Spread && High.Damage == Upper && AllowsShield == Upper
        && Low.Pierce == Part.Pierce && High.Pierce == Part.Pierce && Low.Shred == 0 && High.Shred == 0
        && Low.BonusDamageInfo.Length == 0 && High.BonusDamageInfo.Length == 0;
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

/** Read one matching target's native previews at most once. Failed rows
 * still identify a real alternative but cannot supply numbers to a plan.
 */
private function bool ReadPrice(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    X2WeaponTemplate Weapon, AvailableTarget Target, out DirectShotOffer Row)
{
    local WeaponDamageValue Low, High;
    local int AllowsShield;
    local float Pierce;

    if (Weapon == none || !ReadDefense(Enemy, Row) || Enemy.IsImmuneToDamage(Weapon.BaseDamage.DamageType))
        return false;
    Row.RawChance = Row.Ability.GetShotBreakdown(Target, Row.Preview);
    if (class'APX_RegenerationChoice'.static.OrdinaryHitChance(Row.Preview, Row.RawChance) < 0)
        return false;
    Row.Ability.GetDamagePreview(Target.PrimaryTarget, Low, High, AllowsShield);
    Pierce = Soldier.GetCurrentStat(eStat_ArmorPiercing);
    if (!MatchesPreview(Weapon.BaseDamage, Low, High, AllowsShield) || Pierce < 0.0
        || Pierce >= float(MaxInt) || Pierce != float(int(Pierce)) || int(Pierce) > MaxInt - Weapon.BaseDamage.Pierce)
        return false;
    Row.Part = Weapon.BaseDamage;
    Row.Part.Pierce += int(Pierce);
    return true;
}

/** Tie one cache entry to the actual visible hostile. Never turn a broken
 * reference, failed revalidation or a partial target list into a missing shot.
 */
private function bool AddOffer(XComGameState_Unit Soldier, XComGameState_Ability Ability, X2WeaponTemplate Weapon,
    const out AvailableAction Action, int Index, const out array<StateObjectReference> Visible)
{
    local DirectShotOffer Row;
    local XComGameState_Unit Enemy;
    local AvailableTarget Target;

    Target = Action.AvailableTargets[Index];
    Row.TargetID = Target.PrimaryTarget.ObjectID;
    if (Row.TargetID <= 0 || Visible.Find('ObjectID', Row.TargetID) == INDEX_NONE)
        return false;
    Enemy = XComGameState_Unit(History.GetGameStateForObjectID(Row.TargetID));
    if (Enemy == none || Enemy.ObjectID != Row.TargetID || Enemy.bRemoved || Enemy.bRemovedFromPlay
        || Enemy.GetMyTemplate() == none || Enemy.IsMindControlled()
        || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Visible)
        || Ability.GetMyTemplate().CheckTargetConditions(Ability, Soldier, Enemy) != 'AA_Success')
        return false;
    Row.SoldierID = Soldier.ObjectID;
    Row.Ability = Ability;
    Row.bPriced = Target.AdditionalTargets.Length == 0 && ReadPrice(Soldier, Enemy, Weapon, Target, Row);
    Offers.AddItem(Row);
    return true;
}

/** Only StandardShot and PistolStandardShot can be priced. Preserve other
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

    if (Action.AvailableCode == '' || Action.AvailableCode == 'AA_UnknownError')
        return false;
    Ability = XComGameState_Ability(History.GetGameStateForObjectID(Action.AbilityObjectRef.ObjectID));
    if (Ability == none || Ability.bRemoved || Ability.ObjectID != Action.AbilityObjectRef.ObjectID
        || Ability.OwnerStateObject.ObjectID != Soldier.ObjectID || Ability.GetMyTemplate() == none)
        return false;
    if (Action.AvailableCode != 'AA_Success')
        return true;
    Template = Ability.GetMyTemplate();
    // The WOTC subclass MovingMelee requires a path and is not a direct shot.
    if (!Action.bInputTriggered || Action.bFreeAim || Template.Hostility != eHostility_Offensive
        || Template.AbilityTargetStyle == none || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single')
        return Ability.GetMyTemplateName() != 'StandardShot' && Ability.GetMyTemplateName() != 'PistolStandardShot';
    if (Action.AvailableTargets.Length == 0 || Offers.Length + Action.AvailableTargets.Length > 16
        || Ability.CanActivateAbility(Soldier) != 'AA_Success')
        return false;
    Weapon = none;
    if (bStable && class'APX_RepositionPlanner'.static.SupportsForecast(Ability)
        && !X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc).bHitsAreCrits
        && !X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc).bMultiTargetOnly
        && EndsAction(Soldier, Ability) && OrdinaryEffects(Soldier, Template))
        Weapon = CarriedWeapon(Soldier, Ability);
    for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)
    {
        TargetID = Action.AvailableTargets[Index].PrimaryTarget.ObjectID;
        if (SeenTargets.Find(TargetID) != INDEX_NONE || !AddOffer(Soldier, Ability, Weapon, Action, Index, Visible))
            return false;
        SeenTargets.AddItem(TargetID);
    }
    return true;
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
        || Soldier.Abilities.Length == 0 || Soldier.Abilities.Length > 128
        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)
        || Cache.UnitObjectRef.ObjectID != Soldier.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex
        || Cache.AvailableActions.Length != Soldier.Abilities.Length)
        return false;
    bStable = StableEffects(Soldier, false);
    foreach Cache.AvailableActions(Action)
    {
        AbilityID = Action.AbilityObjectRef.ObjectID;
        if (AbilityID <= 0 || Seen.Find(AbilityID) != INDEX_NONE
            || Soldier.Abilities.Find('ObjectID', AbilityID) == INDEX_NONE)
            return false;
        Seen.AddItem(AbilityID);
        if (!ReadAction(Soldier, Action, Visible, bStable))
            return false;
    }
    return true;
}

/** Replace the snapshot for exactly two distinct local actors. A successful
 * empty scan differs from an incomplete one. No full-intel targets are added.
 */
function bool Scan(XComGameState SourceFrame, XComGameState_Unit First, XComGameState_Unit Second)
{
    local array<StateObjectReference> Visible;
    local XComGameState_Player PlayerState;

    ClearOffers();
    if (SourceFrame == none || `TACTICALRULES == none || First == none || Second == none
        || First.ObjectID == Second.ObjectID)
        return false;
    Frame = SourceFrame;
    History = `XCOMHISTORY;
    HistoryIndex = Frame.HistoryIndex;
    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    if (!Current())
        return false;
    PlayerState = XComGameState_Player(History.GetGameStateForObjectID(PlayerID));
    if (PlayerState == none || PlayerState.bRemoved || PlayerState.ObjectID != PlayerID || PlayerState.GetTeam() != eTeam_XCom)
    {
        ClearOffers();
        return false;
    }
    class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(PlayerID, Visible);
    if (Visible.Length > 128 || !ReadSoldier(First, Visible) || !ReadSoldier(Second, Visible)
        || class'APX_ActionEconomy'.static.HasVisibleRulerReaction(First, Visible) || !Current())
    {
        ClearOffers();
        return false;
    }
    SoldierA = First.ObjectID;
    SoldierB = Second.ObjectID;
    return true;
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

/** Combine three verified links from the snapshot with the 9F probabilities.
 * Both replies must be from the same ability. Ignore local outputs on failure.
 */
private function bool PriceChoice(const out DirectShotOffer B, const out DirectShotOffer X, const out DirectShotOffer Y,
    float ThreatX, float ThreatY, out float KillX, out float KillY, out float Loss)
{
    local int Opening, HitX, HitY, MissX, MissY;
    local float KillHit, LossHit, KillMiss, LossMiss;

    if (X.Ability != Y.Ability || B.Health != X.Health || B.Maximum != X.Maximum
        || B.Shield != X.Shield || B.Heal != X.Heal || B.Armor != X.Armor)
        return false;
    if (!class'APX_RegenerationChoice'.static.ReadFollowUpChances(Frame, B.Ability, X.Ability, true,
        B.Preview, B.RawChance, X.Preview, X.RawChance, Y.Preview, Y.RawChance, Opening, HitX, HitY, MissX, MissY))
        return false;
    if (!PriceAlternative(Y, HitY, KillHit, LossHit))
        return false;
    if (HitY == MissY)
    {
        KillMiss = KillHit;
        LossMiss = LossHit;
    }
    else if (!PriceAlternative(Y, MissY, KillMiss, LossMiss))
        return false;
    return class'APX_RegenerationChoice'.static.EstimateConditionalFollowUp(B.Health, B.Maximum, B.Shield,
        float(B.Heal), B.Armor, B.Part, Opening, X.Part, HitX, KillHit, LossHit, MissX, KillMiss, LossMiss,
        ThreatX, ThreatY, KillX, KillY, Loss);
}

/** Price B on X, then A on X or Y. Check OfferStatus separately for B on Y.
 * Reject unpriced alternatives, invalid IDs or stale estimates with three zeros.
 */
function bool EstimateChoice(int FirstID, int SecondID, int SharedID, int AlternativeID,
    float ThreatX, float ThreatY, out float KillX, out float KillY, out float Loss)
{
    local int B, X, Y;
    local float LocalX, LocalY, LocalLoss;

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
    if (!PriceChoice(Offers[B], Offers[X], Offers[Y], ThreatX, ThreatY, LocalX, LocalY, LocalLoss) || !Current())
        return false;
    KillX = LocalX;
    KillY = LocalY;
    Loss = LocalLoss;
    return true;
}
