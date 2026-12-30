/** Conditional ordinary hits on one local soldier at one tile. Use a fresh
 * object for each decision and destination. This reader neither changes
 * action order nor assumes that enemies will take their nominal turns.
 */
class APX_ConeReplies extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XComWorldData);

/** One hostile's single supported cone, before armor and shield.
 * Position is -1 unknown, 0 outside, 1 stationary or 2 after approach.
 */
struct ConeHit
{
    var int SourceID, Position, Low, High, Pierce, Crit;
    var XComGameState_Unit Enemy;
    var XComGameState_Ability Ability;
    var X2WeaponTemplate Weapon;
};

var private XComGameStateHistory History;
var private XComGameState Frame;
var private XComGameState_Unit Victim;
var private TTile AssessedTile;
var private APX_ConeReplies OriginScan;
var private int HistoryIndex, PlayerID, Health, Shield, Armor;
var private array<ConeHit> Contacts;
var private array<ConeHit> Hits;
var private bool bReady;
var private string FirstGate;
var private int RejectedUnit, RejectedObject;
var privatewrite int Missing, Outside, Standing, Approaching;
var privatewrite int OrdinaryHigh, CriticalLow;
var privatewrite int RawLow, RawHigh, LossLow, LossHigh, ShieldLow, ShieldHigh;

/** Keep the earliest refusal, even if a later enemy also fails validation. */
private function bool Decline(string Gate, int UnitID, int ObjectRef)
{
    if (FirstGate == "")
    {
        FirstGate = Gate;
        RejectedUnit = UnitID;
        RejectedObject = ObjectRef;
    }
    return false;
}

/** Report the attempted tile, failed reference and known partial attacks separately. */
function string DescribeRefusal()
{
    return "gate=" $ FirstGate @ "actor=" $ RejectedUnit @ "object=" $ RejectedObject
        @ "tile=" $ AssessedTile.X $ "/" $ AssessedTile.Y $ "/" $ AssessedTile.Z
        @ "known_hits=" $ Hits.Length @ "unknown_hits=" $ Missing
        @ "armor=" $ Armor @ "shield=" $ Shield;
}

/** Test the observation epoch, including replacement at the same index.
 * A failed or expired scan cannot authorize a comparison.
 */
private function bool SameFrame()
{
    return History != none && History == `XCOMHISTORY && Frame != none && HistoryIndex >= 0
        && Frame.HistoryIndex == HistoryIndex && History.GetCurrentHistoryIndex() == HistoryIndex
        && History.GetGameStateFromHistory(HistoryIndex) == Frame && `TACTICALRULES != none
        && PlayerID > 0 && `TACTICALRULES.GetLocalClientPlayerObjectID() == PlayerID
        && `TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID == PlayerID
        && History.GetGameStateForObjectID(Victim.ObjectID) == Victim;
}

/** All numerical inputs are whole points. Reject missing or nonfinite
 * protection and bound additions before any conversion to an integer.
 */
private static function bool PointsKnown(float Amount)
{
    return Amount >= 0.0 && Amount <= 65535.0 && Amount == float(int(Amount));
}

/** Read the current defense once. The result is a nominal attack against
 * these stats, without projecting later healing or loss of control.
 */
private function bool ReadDefense()
{
    local float HP, Protection, Mitigation;

    HP = Victim.GetCurrentStat(eStat_HP);
    Protection = Victim.GetCurrentStat(eStat_ShieldHP);
    Mitigation = Victim.GetArmorMitigationForUnitFlag();
    if (!PointsKnown(HP) || HP <= 0.0 || HP > Victim.GetMaxStat(eStat_HP)
        || !PointsKnown(Protection) || !PointsKnown(Mitigation)
        || Victim.GetRupturedValue() != 0 || Victim.IsImmuneToDamage('Melee'))
        return false;
    Health = int(HP);
    Shield = int(Protection);
    Armor = int(Mitigation);
    return true;
}

/** Bound a possible critical using only the two components already
 * accepted by ConeDamage. The hit table is not rolled during planning.
 * Return -1 for a malformed component, zero if criticals are disabled.
 */
private function int CriticalBonus(X2AbilityTemplate Template, X2WeaponTemplate Weapon)
{
    local X2AbilityToHitCalc_StandardAim Aim;
    local X2Effect_ApplyWeaponDamage Impact;
    local int Bonus;

    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    Impact = X2Effect_ApplyWeaponDamage(Template.AbilityTargetEffects[0]);
    if (Aim == none || Impact == none)
        return -1;
    if (!Aim.bAllowCrit && !Aim.bHitsAreCrits)
        return 0;
    Bonus = Impact.EffectDamageValue.Crit;
    if (Bonus < 0 || Bonus > 65535)
        return -1;
    if (Weapon != none && !Impact.bIgnoreBaseDamage)
    {
        if (Weapon.BaseDamage.Crit < 0 || Weapon.BaseDamage.Crit > 65535)
            return -1;
        Bonus += Weapon.BaseDamage.Crit;
    }
    return Bonus;
}

/** Account for landed damage only. These classes affect observation,
 * attack accuracy or the defender's outgoing damage. Narrative protection
 * still costs a combatant at the nominal incapacitation threshold.
 */
private function bool NeutralForImpact(X2Effect_Persistent Effect, bool bDefending)
{
    if (Effect.Class == class'X2Effect_RedAlert'
        || Effect.Class == class'X2Effect_PersistentStatChangeRestoreDefault')
        return Effect.EffectName == 'RedAlert';
    if (!bDefending)
        return false;
    // DamageImmunity is queried for the actual Melee component in ReadDefense.
    // Aid changes hit probability, never the HP of an already landed hit.
    return Effect.Class == class'X2Effect_DamageImmunity'
        || (Effect.Class == class'X2Effect_AidProtocol' && Effect.EffectName == 'AidProtocol')
        || Effect.Class == class'X2Effect_Squadsight' || Effect.Class == class'X2Effect_LaserSight'
        || Effect.Class == class'X2Effect_ToHitModifier' || Effect.Class == class'X2Effect_BonusWeaponDamage'
        || (Effect.Class == class'X2Effect_Unkillable' && Effect.EffectName == 'UnkillableEffect');
}

/** Decline unmodelled damage modifiers. A caster regeneration tick does
 * not contribute damage to its own hit. Do not execute effect delegates.
 */
private function bool PlainEffects(XComGameState_Unit UnitState)
{
    local StateObjectReference Ref;
    local XComGameState_Effect Active;
    local X2Effect_Persistent Effect;

    if (UnitState.AffectedByEffects.Length > 64)
        return Decline("effect_budget", UnitState.ObjectID, 0);
    foreach UnitState.AffectedByEffects(Ref)
    {
        if (Ref.ObjectID <= 0)
            return Decline("effect_reference", UnitState.ObjectID, Ref.ObjectID);
        Active = XComGameState_Effect(History.GetGameStateForObjectID(Ref.ObjectID));
        if (Active == none || Active.bRemoved || Active.ObjectID != Ref.ObjectID
            || Active.ApplyEffectParameters.TargetStateObjectRef.ObjectID != UnitState.ObjectID)
            return Decline("effect_owner", UnitState.ObjectID, Ref.ObjectID);
        Effect = Active.GetX2Effect();
        if (Effect == none)
            return Decline("effect_template", UnitState.ObjectID, Ref.ObjectID);
        if (UnitState != Victim && Effect.Class == class'X2Effect_Regeneration')
            continue;
        if ((Effect.Class != class'X2Effect_PersistentStatChange' && Effect.Class != class'X2Effect_Persistent'
            && Effect.Class != class'X2Effect_EnergyShield' && !NeutralForImpact(Effect, UnitState == Victim))
            || Effect.EffectTickedFn != none
            || Effect.TickTriggers.Length != 0 || Effect.ApplyOnTick.Length != 0 || Effect.bCanTickEveryAction
            || Effect.bEffectForcesBleedout || Effect.bRemoveWhenSourceDamaged)
            return Decline("effect_modifier", UnitState.ObjectID, Ref.ObjectID);
    }
    return true;
}

/** Require a current, installed player-triggered melee cone with one
 * standard point cost. A separate ammo source changes the damage lookup.
 */
static function bool InstalledStrike(XComGameStateHistory WorldHistory,
    XComGameState_Unit Enemy, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2AbilityCost_ActionPoints Cost;

    if (WorldHistory == none || Enemy == none || Ability == none || Ability.bRemoved || Ability.ObjectID <= 0
        || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID || Ability.SourceAmmo.ObjectID != 0
        || Ability.SourceWeapon.ObjectID < 0 || Enemy.Abilities.Find('ObjectID', Ability.ObjectID) == INDEX_NONE
        || WorldHistory.GetGameStateForObjectID(Ability.ObjectID) != Ability)
        return false;
    Template = Ability.GetMyTemplate();
    if (Template == none || Template.AbilityCosts.Length != 1 || Template.AbilityTriggers.Length != 1
        || !class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template)
        || Template.Hostility != eHostility_Offensive || Template.AbilityToHitCalc == none
        || Template.AbilityToHitCalc.Class != class'X2AbilityToHitCalc_StandardMelee'
        || Template.AbilityTargetStyle == none || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Cursor'
        || Template.AbilityMultiTargetStyle == none
        || Template.AbilityMultiTargetStyle.Class != class'X2AbilityMultiTarget_Cone')
        return false;
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[0]);
    return Cost != none && Cost.Class == class'X2AbilityCost_ActionPoints' && Cost.iNumPoints == 1
        && !Cost.bAddWeaponTypicalCost && !Cost.bMoveCost && !Cost.bFreeCost && Cost.bConsumeAllPoints;
}

/** Bind the shared strike check to the current reply snapshot. */
private function bool SupportedStrike(XComGameState_Unit Enemy, XComGameState_Ability Ability)
{
    return InstalledStrike(History, Enemy, Ability);
}

/** Resolve only the declared source. A character ability without a bound
 * item does not inherit damage from a similarly named weapon definition.
 */
private function bool ReadHit(XComGameState_Unit Enemy, XComGameState_Ability Ability, out ConeHit Hit)
{
    local XComGameState_Item Item;
    local X2WeaponTemplate Weapon;
    local float UnitPierce;

    UnitPierce = Enemy.GetCurrentStat(eStat_ArmorPiercing);
    if (!PointsKnown(UnitPierce) || !PlainEffects(Enemy))
        return false;
    Item = Ability.GetSourceWeapon();
    if (Ability.SourceWeapon.ObjectID > 0)
    {
        if (Item == none || Item.ObjectID != Ability.SourceWeapon.ObjectID
            || History.GetGameStateForObjectID(Item.ObjectID) != Item)
            return false;
        Weapon = class'APX_FlankForecast'.static.SourceTemplate(Enemy, Ability, HistoryIndex);
        if (Weapon == none)
            return false;
    }
    else if (Item != none)
        return false;
    if (!class'APX_MeleeReplies'.static.ConeDamage(Ability.GetMyTemplate(), Weapon,
        Hit.Low, Hit.High, Hit.Pierce))
        return false;
    Hit.Crit = CriticalBonus(Ability.GetMyTemplate(), Weapon);
    if (Hit.Crit < 0)
        return false;
    Hit.High += Hit.Crit;
    Hit.Pierce += int(UnitPierce);
    Hit.Enemy = Enemy;
    Hit.Ability = Ability;
    Hit.Weapon = Weapon;
    return true;
}

/** Resolve the same installed action that provides the ordinary reach.
 * Keep a failed geometry or damage lookup as an explicit unknown.
 */
private function int Probe(XComGameState_Unit Enemy, TTile Destination, out ConeHit Hit)
{
    local XComGameState_Ability Ability;
    local float Reach, OuterTiles;
    local int MoveAP;

    if (Enemy.UnitSize != 1 || !PointsKnown(Enemy.GetCurrentStat(eStat_Mobility)))
        return -1;
    Reach = class'APX_MissionPlanner'.static.GetMeleeThreatReach(Enemy, Ability, OuterTiles, MoveAP);
    if (Reach < 0.0 || Ability == none)
    {
        Decline("reach", Enemy.ObjectID, 0);
        return -1;
    }
    if (!SupportedStrike(Enemy, Ability))
    {
        Decline("strike_family", Enemy.ObjectID, Ability.ObjectID);
        return -1;
    }
    if (!ReadHit(Enemy, Ability, Hit))
    {
        Decline("impact", Enemy.ObjectID, Ability.ObjectID);
        return -1;
    }
    // A height change alone gives no escape credit. For a strike already
    // validated on the origin floor, XY alone may exceed its entire reach.
    if (OriginScan != none && Enemy.TileLocation.Z != Destination.Z
        && OriginScan.PositionFor(Enemy.ObjectID) > 0 && Reach >= OuterTiles && OuterTiles > 0.0
        && Square(float(Destination.X - Enemy.TileLocation.X))
            + Square(float(Destination.Y - Enemy.TileLocation.Y)) > Square(Reach))
        return 0;
    return class'APX_MeleeReplies'.static.ConePosition(Victim, Enemy, Ability, HistoryIndex,
        Destination, Reach, OuterTiles, MoveAP);
}

/** Record one distinct visible melee-only source. Other weapon families
 * remain outside this reader. A broken reference never establishes safety.
 */
private function Observe(int SourceID, const out array<StateObjectReference> VisibleEnemies, TTile Destination)
{
    local XComGameState_Unit Enemy;
    local ConeHit Hit;

    if (Contacts.Find('SourceID', SourceID) != INDEX_NONE)
        return;
    Hit.SourceID = SourceID;
    Hit.Position = -1;
    if (SourceID > 0)
        Enemy = XComGameState_Unit(History.GetGameStateForObjectID(SourceID, eReturnType_Reference, HistoryIndex));
    if (Enemy != none && Enemy.ObjectID == SourceID && !Enemy.bRemoved && Enemy.GetMyTemplate() != none)
    {
        if (Enemy.bRemovedFromPlay || !Enemy.IsMeleeOnly()
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(Victim, Enemy, VisibleEnemies))
            return;
        Hit.Position = Probe(Enemy, Destination, Hit);
    }
    Contacts.AddItem(Hit);
    if (Hit.Position < 0)
    {
        Decline("geometry_or_actor", SourceID, 0);
        ++Missing;
    }
    else if (Hit.Position == 0)
        ++Outside;
    else
    {
        if (Hit.Position == 1)
            ++Standing;
        else
            ++Approaching;
        Hits.AddItem(Hit);
        RawLow += Hit.Low;
        RawHigh += Hit.High;
        OrdinaryHigh += Hit.High - Hit.Crit;
        CriticalLow += Hit.Low + Hit.Crit;
    }
}

/** Fixed damage endpoints leave the same shield after any permutation
 * of a subset. Try each last attacker to bound HP loss without assuming
 * enemy order. At most 256 subsets and 1024 transitions per endpoint.
 */
private function int OrderedLoss(bool bUpper, optional int ExcludeID)
{
    local array<int> Loss;
    local array<int> Spent;
    local int Mask, Index, Bit, Previous, Damage, Candidate, Best;

    Loss.Length = 1 << Hits.Length;
    Spent.Length = Loss.Length;
    for (Mask = 1; Mask < Loss.Length; ++Mask)
    {
        Best = -1;
        for (Index = 0; Index < Hits.Length; ++Index)
        {
            Bit = 1 << Index;
            if ((Mask & Bit) == 0)
                continue;
            Previous = Mask - Bit;
            Damage = Hits[Index].Low;
            if (bUpper)
                Damage = Hits[Index].High;
            Spent[Mask] = Min(Shield, Spent[Previous] + Damage);
            Candidate = Loss[Previous] + int(class'APX_BindMiss'.static.PostShieldDamage(
                Damage, Armor, Hits[Index].Pierce, Shield - Spent[Previous]));
            if (Best < 0 || (bUpper && Candidate > Best) || (!bUpper && Candidate < Best))
                Best = Candidate;
        }
        Loss[Mask] = Min(Health, Best);
    }
    Mask = Loss.Length - 1;
    if (ExcludeID > 0)
    {
        Index = Hits.Find('SourceID', ExcludeID);
        if (Index != INDEX_NONE)
            Mask -= 1 << Index;
    }
    return Loss[Mask];
}

/** No ordering search is needed when shield or armor is absent. Armor
 * applies per impact and the remaining HP limit applies to the whole sum.
 */
private function int EndpointLoss(bool bUpper, int Raw, optional int ExcludeID)
{
    local ConeHit Hit;
    local int Damage, Total;

    if (Armor == 0 || Shield >= Raw)
        return Min(Health, Max(0, Raw - Shield));
    if (Shield > 0)
        return OrderedLoss(bUpper, ExcludeID);
    Total = 0;
    foreach Hits(Hit)
    {
        if (Hit.SourceID == ExcludeID)
            continue;
        Damage = Hit.Low;
        if (bUpper)
            Damage = Hit.High;
        Total += int(class'APX_BindMiss'.static.PostShieldDamage(Damage, Armor, Hit.Pierce, 0.0));
    }
    return Min(Health, Total);
}

/** Reprice the surviving subset at one endpoint. Removing one source may
 * leave more shield for the others. Never subtract damage from clipped HP.
 */
function int LossWithout(int SourceID, bool bUpper)
{
    local int Index;

    if (!bReady || !SameFrame() || Missing > 0 || SourceID <= 0)
        return -1;
    Index = Hits.Find('SourceID', SourceID);
    if (Index == INDEX_NONE)
    {
        if (bUpper)
            return LossHigh;
        return LossLow;
    }
    if (bUpper)
        return EndpointLoss(true, RawHigh - Hits[Index].High, SourceID);
    return EndpointLoss(false, RawLow - Hits[Index].Low, SourceID);
}

/** Read one visible list, independent of squad size. False invalidates
 * the object. On success totals are the supported subtotal, never a
 * prediction of enemy action, aim, collateral damage or falling.
 */
function bool Evaluate(XComGameState_Unit Soldier, int DecisionIndex,
    const out array<StateObjectReference> VisibleEnemies, TTile Destination, optional APX_ConeReplies Origin)
{
    local StateObjectReference Ref;

    bReady = false;
    AssessedTile = Destination;
    if (History != none || Soldier == none || Soldier.bRemoved || Soldier.ObjectID <= 0 || DecisionIndex < 0
        || `XCOMHISTORY == none || `TACTICALRULES == none || `XWORLD == none
        || `XCOMHISTORY.GetCurrentHistoryIndex() != DecisionIndex
        || VisibleEnemies.Length == 0 || VisibleEnemies.Length > 8)
        return Decline("stale_or_budget", 0, 0);
    History = `XCOMHISTORY;
    HistoryIndex = DecisionIndex;
    Victim = Soldier;
    if (Origin != none && !Origin.Matches(Soldier, Soldier.TileLocation))
        return Decline("stale_origin", Soldier.ObjectID, 0);
    OriginScan = Origin;
    PlayerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    Frame = History.GetGameStateFromHistory(HistoryIndex);
    if (!SameFrame() || !class'APX_SquadPlanner'.static.IsLocalSoldier(Victim, PlayerID)
        || Victim.IsMindControlled() || Victim.IsConcealed()
        || !class'APX_FullIntel'.static.CanPlanAtTile(Victim, Destination))
        return Decline("frame_or_actor", Victim.ObjectID, 0);
    if (!PlainEffects(Victim) || !ReadDefense())
        return Decline("defense", Victim.ObjectID, 0);
    foreach VisibleEnemies(Ref)
    {
        Observe(Ref.ObjectID, VisibleEnemies, Destination);
    }
    ShieldLow = Min(Shield, RawLow);
    ShieldHigh = Min(Shield, RawHigh);
    LossLow = EndpointLoss(false, RawLow);
    LossHigh = EndpointLoss(true, RawHigh);
    bReady = SameFrame();
    return bReady;
}

/** Only combine observations of the same soldier and exact XYZ in one decision. */
function bool Matches(XComGameState_Unit Soldier, TTile Destination)
{
    return bReady && Soldier == Victim && Destination == AssessedTile && SameFrame();
}

/** Reuse the validated binding for one distinct reachable contact. A missing
 * weapon is legitimate for an unbound character ability. No second route query.
 */
function XComGameState_Ability StrikeAt(int Index, out XComGameState_Unit Enemy,
    out X2WeaponTemplate Weapon, out int Position)
{
    Enemy = none;
    Weapon = none;
    Position = -1;
    if (!bReady || Index < 0 || Index >= Hits.Length || !SameFrame())
        return none;
    Enemy = Hits[Index].Enemy;
    Weapon = Hits[Index].Weapon;
    Position = Hits[Index].Position;
    return Hits[Index].Ability;
}

/** Return a source's geometry result or -1 without a current observation. */
function int PositionFor(int SourceID)
{
    local int Index;

    if (!bReady || !SameFrame())
        return -1;
    Index = Contacts.Find('SourceID', SourceID);
    if (Index == INDEX_NONE)
        return -1;
    return Contacts[Index].Position;
}

/** Conditional threshold for this family alone. -1 unknown, 0 below HP,
 * 1 possibly lethal, 2 lethal at either endpoint if all strikes land.
 */
function int Threat()
{
    if (!bReady || !SameFrame() || Missing > 0 || Contacts.Length == 0)
        return -1;
    if (LossHigh < Health)
        return 0;
    if (LossLow < Health)
        return 1;
    return 2;
}
