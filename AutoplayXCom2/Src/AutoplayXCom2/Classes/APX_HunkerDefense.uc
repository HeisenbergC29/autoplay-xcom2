/** One legal self offer. Inspect installed mechanics without simulating an
 * enemy turn. Only confirmed uses of a boosted stat earn exposure credit.
 */
class APX_HunkerDefense extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures);

var private APX_PullGeometry Snapshot;
var private int Frame;
var privatewrite bool bLimited;
var private bool bCapture, bDefense, bDodge, bBypass, bUnknown, bCheckedGraze, bAllowsGraze;
var private float DefenseBonus, DodgeBonus;
var private string Sources;

/** Classify the installed hit calculation, never roll it again. A bypass
 * concerns Defense only. Dodge and conditional hit overrides are separate.
 */
static function string HunkerDefenseRule(X2AbilityTemplate Template, bool bSecondary,
    bool bPrimaryMiss)
{
    local X2AbilityToHitCalc_StandardAim Aim;
    local X2AbilityToHitCalc_StatCheck_UnitVsUnit Contest;

    if (Template == none)
        return "unclassified";
    if (Template.Hostility != eHostility_Offensive)
        return "not_attack";
    if (Template.AbilityToHitCalc == none)
        return "unknown";
    if (Template.AbilityToHitCalc.Class == class'X2AbilityToHitCalc_DeadEye')
        return "bypass";
    Contest = X2AbilityToHitCalc_StatCheck_UnitVsUnit(Template.AbilityToHitCalc);
    if (Contest != none && Contest.Class == class'X2AbilityToHitCalc_StatCheck_UnitVsUnit')
    {
        if (bSecondary)
            return "unknown";
        if (Contest.DefenderStat == eStat_Defense)
            return "possible";
        return "bypass";
    }
    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    if (Aim == none || (Aim.Class != class'X2AbilityToHitCalc_StandardAim'
        && Aim.Class != class'X2AbilityToHitCalc_StandardMelee'))
        return "unknown";
    if ((bSecondary && Aim.bOnlyMultiHitWithSuccess && bPrimaryMiss)
        || (!bSecondary && Aim.bMultiTargetOnly))
        return "no_roll";
    if (Aim.bGuaranteedHit || Aim.bIndirectFire)
        return "bypass";
    return "possible";
}

/** Pin the actor and ability to the submitting local player on both sides
 * of the scan. A rebuild or same-index history replacement voids the offer.
 */
function bool Current(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    return Snapshot != none && Snapshot.Current() && Soldier != none && Ability != none
        && !Soldier.bRemoved && !Soldier.bRemovedFromPlay && Soldier.IsAlive() && Soldier.GetTeam() == eTeam_XCom
        && Soldier.GetAssociatedPlayerID() == `TACTICALRULES.GetLocalClientPlayerObjectID()
        && Soldier.GetAssociatedPlayerID() == `TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID
        && `XCOMHISTORY.GetGameStateForObjectID(Soldier.ObjectID) == Soldier && !Ability.bRemoved
        && Ability.OwnerStateObject.ObjectID == Soldier.ObjectID
        && `XCOMHISTORY.GetGameStateForObjectID(Ability.ObjectID) == Ability;
}

/** Read the actual additive bonuses. A missing, conditional or ambiguous
 * stance never proves that either stat will increase.
 */
private function bool ReadBonuses(X2AbilityTemplate Template)
{
    local X2Effect Effect;
    local X2Effect_PersistentStatChange Stance;
    local int Index;

    if (Template == none || Template.AbilityTargetEffects.Length > 32)
        return false;
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect == none)
            return false;
        if (Effect.Class != class'X2Effect_PersistentStatChange'
            || X2Effect_PersistentStatChange(Effect).EffectName != 'HunkerDown')
            continue;
        if (Stance != none || !Effect.bApplyOnHit || Effect.TargetConditions.Length > 0
            || Effect.ApplyChanceFn != none || Effect.ApplyChance > 0)
            return false;
        Stance = X2Effect_PersistentStatChange(Effect);
    }
    if (Stance == none || Stance.m_aStatChanges.Length > 32)
        return false;
    for (Index = 0; Index < Stance.m_aStatChanges.Length; ++Index)
    {
        if (Stance.m_aStatChanges[Index].ModOp != MODOP_Addition)
            return false;
        if (Stance.m_aStatChanges[Index].StatType == eStat_Defense)
            DefenseBonus += Stance.m_aStatChanges[Index].StatAmount;
        if (Stance.m_aStatChanges[Index].StatType == eStat_Dodge)
            DodgeBonus += Stance.m_aStatChanges[Index].StatAmount;
    }
    return true;
}

/** Start a fresh offer. Above the contact limit do not price a prefix
 * whose membership would depend on the native enumeration order.
 */
function bool Begin(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    int HistoryIndex, int Contacts, bool bRecording)
{
    Frame = HistoryIndex;
    Snapshot = class'APX_PullGeometry'.static.Open(Frame);
    if (!Current(Soldier, Ability))
        return false;
    bCapture = bRecording;
    bLimited = Contacts > 16 || !ReadBonuses(Ability.GetMyTemplate());
    return true;
}

/** StandardAim clears all grazes for a shooter with a vetoing effect.
 * Resolve those effects at most once per source. Missing data cannot
 * prove a Dodge benefit, but does not suppress verified Defense.
 */
private function bool AllowsGraze(XComGameState_Unit Enemy)
{
    local StateObjectReference Ref;
    local XComGameState_Effect Active;
    local X2Effect_Persistent Effect;

    if (Enemy.AffectedByEffects.Length > 128)
    {
        bUnknown = true;
        return false;
    }
    foreach Enemy.AffectedByEffects(Ref)
    {
        Active = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Active == none || Active.bRemoved || Active.GetX2Effect() == none)
        {
            bUnknown = true;
            return false;
        }
        Effect = Active.GetX2Effect();
        if (Effect.ShotsCannotGraze())
            return false;
    }
    return true;
}

/** Mirror the separate visibility and graze gates of direct StandardAim.
 * A custom guarantee delegate could suppress both modifiers. Do not execute it.
 */
private function ReadDirect(XComGameState_Unit Soldier, XComGameState_Unit Enemy, XComGameState_Ability Attack)
{
    local GameRulesCache_VisibilityInfo Sight;
    local XComGameState_Item Weapon;
    local X2SoldierClassTemplate Profession;
    local bool bHasDefense, bCanDodge;

    Profession = Enemy.GetSoldierClassTemplate();
    if (Profession != none && Profession.CheckSpecialGuaranteedHitFn != none)
    {
        bUnknown = true;
        return;
    }
    Weapon = Attack.GetSourceWeapon();
    if ((Weapon == none && Attack.SourceWeapon.ObjectID > 0)
        || (Weapon != none && (Weapon.bRemoved || Weapon.GetMyTemplate() == none)))
    {
        bUnknown = true;
        return;
    }
    bHasDefense = `TACTICALRULES.VisibilityMgr != none
        && `TACTICALRULES.VisibilityMgr.GetVisibilityInfo(Enemy.ObjectID, Soldier.ObjectID, Sight, Frame);
    if (!bCheckedGraze)
    {
        bAllowsGraze = AllowsGraze(Enemy);
        bCheckedGraze = true;
    }
    bCanDodge = bAllowsGraze && !Enemy.IsConcealed() && (Weapon == none || Weapon.CanWeaponBeDodged())
        && Soldier.CanDodge(Enemy, Attack);
    bDefense = bDefense || bHasDefense;
    bDodge = bDodge || bCanDodge;
    if (!bHasDefense)
        bUnknown = true;
}

/** Exact stock fixed percentages, Will checks and attacker-stat rolls
 * do not consume either of the target's stance bonuses.
 */
private static function bool OtherBypass(X2AbilityToHitCalc Roll)
{
    return Roll != none && (Roll.Class == class'X2AbilityToHitCalc_PercentChance'
        || Roll.Class == class'X2AbilityToHitCalc_PercentChancePlusFocus'
        || Roll.Class == class'X2AbilityToHitCalc_PercentChanceWithBuddyZone'
        || Roll.Class == class'X2AbilityToHitCalc_PanicCheck'
        || Roll.Class == class'X2AbilityToHitCalc_RollStat');
}

/** Inspect one installed offensive calculation. A secondary roll may
 * depend on a prior hit. Never guess its outcome or assume a self target
 * can be the soldier. Unit contests read DefenderStat for either role.
 */
private function ReadAttack(XComGameState_Unit Soldier, XComGameState_Unit Enemy, XComGameState_Ability Attack)
{
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StatCheck_UnitVsUnit Contest;
    local string Rule;

    if (Attack != none && !Attack.bRemoved && Attack.OwnerStateObject.ObjectID == Enemy.ObjectID)
        Template = Attack.GetMyTemplate();
    if (Template == none)
    {
        bUnknown = true;
        return;
    }
    if (Template.bIsPassive || Template.Hostility != eHostility_Offensive)
        return;
    Rule = HunkerDefenseRule(Template, Template.AbilityMultiTargetStyle != none, false);
    if (Rule == "no_roll")
    {
        bBypass = true;
        return;
    }
    if (Template.AbilityMultiTargetStyle == none && X2AbilityTarget_Single(Template.AbilityTargetStyle) == none)
    {
        bUnknown = true;
        return;
    }
    Contest = X2AbilityToHitCalc_StatCheck_UnitVsUnit(Template.AbilityToHitCalc);
    if (Contest != none && Contest.Class == class'X2AbilityToHitCalc_StatCheck_UnitVsUnit')
    {
        if (Contest.DefenderStat == eStat_Defense)
            bDefense = true;
        else if (Contest.DefenderStat == eStat_Dodge)
            bDodge = true;
        else
            bBypass = true;
    }
    else if (Rule == "possible")
        ReadDirect(Soldier, Enemy, Attack);
    else if (Rule == "bypass" || OtherBypass(Template.AbilityToHitCalc))
        bBypass = true;
    else
        bUnknown = true;
}

/** Union of the stats a source can face. Unknown and bypass alternatives
 * remain visible even when another roll already establishes a benefit.
 */
private function string Mode()
{
    if (bDefense && bDodge)
        return "both";
    if (bDefense)
        return "defense";
    if (bDodge)
        return "dodge";
    if (bUnknown || !bBypass)
        return "unknown";
    return "bypass";
}

/** Classify one unique ranged source. No readiness, target choice or hit
 * probability is implied. Preserve raw directional risk in the optional log.
 */
function bool Counts(XComGameState_Unit Soldier, XComGameState_Unit Enemy, float Risk)
{
    local StateObjectReference Ref;
    local bool bUsed;
    local string Detail;

    bCheckedGraze = false;
    bDefense = false;
    bDodge = false;
    bBypass = false;
    bUnknown = Enemy.Abilities.Length > 128 || Enemy.bRemoved || Enemy.bRemovedFromPlay;
    if (!bUnknown)
    {
        foreach Enemy.Abilities(Ref)
        {
            ReadAttack(Soldier, Enemy, XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID)));
        }
    }
    bUnknown = bUnknown || (!bDefense && !bDodge && !bBypass);
    bUsed = (bDefense && DefenseBonus > 0.0) || (bDodge && DodgeBonus > 0.0);
    if (bCapture)
    {
        Detail = Sources $ "/" $ Enemy.ObjectID $ "," $ Mode() $ "," $ string(bBypass)
            $ "," $ string(bUnknown) $ "," $ Risk $ "," $ string(bUsed);
        Sources = Detail;
    }
    return bUsed;
}

/** Freeze the pre-order offer, including losing candidates, in one deferred
 * record. No repeated threat calculation or use of the later marker clock.
 */
function string Describe(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    float HealthFraction, float Risk, int Melee, bool bBurning, bool bConcealed, float Score)
{
    return "unit=" $ Soldier.ObjectID @ "ability_id=" $ Ability.ObjectID @ "frame=" $ Frame
        @ "owner=" $ Soldier.GetAssociatedPlayerID() @ "hp_fraction=" $ HealthFraction
        @ "defense=" $ DefenseBonus @ "dodge=" $ DodgeBonus @ "limited=" $ string(bLimited)
        @ "sources=list" $ Sources @ "risk=" $ Risk @ "melee=" $ Melee
        @ "burning=" $ string(bBurning) @ "concealed=" $ string(bConcealed) @ "score=" $ Score;
}
