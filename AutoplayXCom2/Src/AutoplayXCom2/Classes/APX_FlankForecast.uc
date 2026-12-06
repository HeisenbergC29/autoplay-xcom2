/** Estimate one known enemy move followed by one declared action in a fresh turn. */
class APX_FlankForecast extends Object
    dependson(X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase);

const Unknown = -1;
const Blocked = 0;
const Supported = 1;
const Damage = 8; // Other action flags use APX_EnemyKnowledge values.

/** Resolve the declared equip source without using loaded ammunition or item charges. */
private static function X2WeaponTemplate SourceTemplate(XComGameState_Unit Enemy,
    XComGameState_Ability Ability, int HistoryIndex)
{
    local XComGameState_Item Item;
    local int SourceID;

    SourceID = Ability.SourceWeapon.ObjectID;
    if (SourceID <= 0 || Enemy.InventoryItems.Length > 64
        || Enemy.InventoryItems.Find('ObjectID', SourceID) == INDEX_NONE)
        return none;
    Item = XComGameState_Item(`XCOMHISTORY.GetGameStateForObjectID(
        SourceID, eReturnType_Reference, HistoryIndex));
    if (Item == none || Item.bRemoved || Item.OwnerStateObject.ObjectID != Enemy.ObjectID)
        return none;
    return X2WeaponTemplate(Item.GetMyTemplate());
}

/**
 * Read the minimum number of standard points required by a known cost shape.
 * A cost requiring only special points cannot use this fresh ordinary budget.
 * Ammo and charge costs describe separate readiness conditions, which this
 * nominal test does not observe.
 */
private static function int ReadCost(X2AbilityTemplate Template, X2WeaponTemplate Weapon,
    int MovePoints, out int Points)
{
    local X2AbilityCost Cost;
    local X2AbilityCost_ActionPoints APCost;
    local bool bHasAPCost;

    Points = 0;
    bHasAPCost = false;
    if (Template == none || Template.AbilityCosts.Length > 8)
        return Unknown;
    foreach Template.AbilityCosts(Cost)
    {
        if (Cost == none)
            return Unknown;
        if (MovePoints == 0
            && (Cost.Class == class'X2AbilityCost_Ammo' || Cost.Class == class'X2AbilityCost_Charges'))
            continue;
        if (Cost.Class != class'X2AbilityCost_ActionPoints' || bHasAPCost)
            return Unknown;
        APCost = X2AbilityCost_ActionPoints(Cost);
        bHasAPCost = true;
        if (MovePoints > 0)
        {
            if (!APCost.bMoveCost || APCost.bConsumeAllPoints || APCost.bFreeCost)
                return Unknown;
            Points = MovePoints;
        }
        else
        {
            if (APCost.bMoveCost || APCost.iNumPoints < 0)
                return Unknown;
            Points = APCost.iNumPoints;
            if (APCost.bAddWeaponTypicalCost)
            {
                if (Weapon == none || Weapon.iTypicalActionCost < 0)
                    return Unknown;
                Points += Weapon.iTypicalActionCost;
            }
            if (APCost.bConsumeAllPoints)
                Points = Max(1, Points);
        }
        // Even a free cost can require points to pass native CanAfford.
        if (Points > 0
            && APCost.AllowedTypes.Find(class'X2CharacterTemplateManager'.default.StandardActionPoint) == INDEX_NONE)
            return Blocked;
    }
    if (MovePoints > 0 && !bHasAPCost)
        return Unknown;
    return Supported;
}

/** Classify declared damage, control and support by effect metadata. */
private static function int ReadEffectFlags(const out array<X2Effect> Effects, X2WeaponTemplate Weapon)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage WeaponDamage;
    local int Flags;

    if (Effects.Length > 16)
        return 0;
    Flags = 0;
    foreach Effects(Effect)
    {
        Flags = Flags | class'APX_EnemyKnowledge'.static.EffectCapabilities(Effect);
        WeaponDamage = X2Effect_ApplyWeaponDamage(Effect);
        if (WeaponDamage != none && WeaponDamage.Class == class'X2Effect_ApplyWeaponDamage'
            && (WeaponDamage.EffectDamageValue.Damage > 0
                || (!WeaponDamage.bIgnoreBaseDamage && Weapon != none && Weapon.BaseDamage.Damage > 0)))
            Flags = Flags | Damage;
    }
    return Flags;
}

/** Verify an ability is currently installed on this enemy, independent of its name. */
private static function bool IsInstalled(XComGameState_Unit Enemy, XComGameState_Ability Ability, int HistoryIndex)
{
    return Ability != none && !Ability.bRemoved && Ability.OwnerStateObject.ObjectID == Enemy.ObjectID
        && Enemy.Abilities.Length <= 64 && Enemy.Abilities.Find('ObjectID', Ability.ObjectID) != INDEX_NONE
        && `XCOMHISTORY.GetGameStateForObjectID(Ability.ObjectID, eReturnType_Reference, HistoryIndex) == Ability;
}

/** Check the known enemy and both selected installed actions against the snapshot. */
private static function bool AuthorizedCandidate(XComGameState_Unit OwnUnit,
    XComGameState_Unit Enemy, XComGameState_Ability Move, XComGameState_Ability Action, int HistoryIndex)
{
    local array<StateObjectReference> KnownEnemies;

    if (!class'APX_SquadPlanner'.static.IsLocalSoldier(
            OwnUnit, `TACTICALRULES.GetLocalClientPlayerObjectID())
        || Enemy == none || Enemy.GetMyTemplate() == none || Enemy.GetMyTemplate().UnitSize != 1
        || !Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.bRemovedFromPlay
        || Enemy.IsMeleeOnly() || !OwnUnit.IsEnemyUnit(Enemy)
        || !IsInstalled(Enemy, Move, HistoryIndex) || !IsInstalled(Enemy, Action, HistoryIndex)
        || `XCOMHISTORY.GetGameStateForObjectID(OwnUnit.ObjectID, eReturnType_Reference, HistoryIndex) != OwnUnit
        || `XCOMHISTORY.GetGameStateForObjectID(Enemy.ObjectID, eReturnType_Reference, HistoryIndex) != Enemy)
        return false;
    class'APX_FullIntel'.static.GetKnownEnemies(OwnUnit, KnownEnemies);
    return KnownEnemies.Find('ObjectID', Enemy.ObjectID) != INDEX_NONE;
}

/** Calculate the nominal blue/dash price in the same units as native path cost. */
private static function int ReadMovementCost(XComGameState_Unit Enemy, XComGameState_Ability Move,
    float PathCost, int StandardPoints, out int Points)
{
    local X2AbilityTemplate Template;
    local float Mobility;

    Points = 0;
    Mobility = Enemy.GetCurrentStat(eStat_Mobility);
    if (!(Mobility > 0.0 && PathCost > 0.0))
        return Unknown;
    Template = Move.GetMyTemplate();
    if (Template == none || Template.Hostility != eHostility_Movement
        || Template.AbilityTargetStyle == none || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Path'
        || Template.AbilityShooterEffects.Length != 0 || Template.AbilityTargetEffects.Length != 0
        || Template.AbilityMultiTargetEffects.Length != 0 || Template.AbilityMultiTargetStyle != none)
        return Unknown;
    if (PathCost > Mobility * StandardPoints)
        return Blocked;
    return ReadCost(Template, none, FCeil(PathCost / Mobility), Points);
}

/** A direct weapon shot needs a sampled line from the proposed tile. */
private static function bool IsDirectShot(X2AbilityTemplate Template, int EffectFlags)
{
    local X2AbilityToHitCalc_StandardAim Aim;

    Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    return (EffectFlags & Damage) != 0 && Aim != none
        && Aim.Class == class'X2AbilityToHitCalc_StandardAim'
        && !Aim.bMeleeAttack && !Aim.bIndirectFire && !Aim.bReactionFire
        && Template.AbilityTargetStyle != none && Template.AbilityTargetStyle.Class == class'X2AbilityTarget_Single'
        && Template.AbilityMultiTargetStyle == none;
}

/**
 * Assess one supplied path and one installed follow-up in the same snapshot.
 * Path evidence covers traversal, occupancy and native path cost for the two
 * endpoints. Follow-up evidence covers the projected target conditions, range
 * and any required LOS or trajectory for this specific action. Both use the
 * Supported/Blocked/Unknown contract. The reader does not search for a path,
 * invoke native availability on a hostile, or infer readiness from a template.
 * Supported describes a nominal opportunity. ShotCoverLevel records directional
 * cover for direct shots and stays Unknown when the action has no shot angle.
 */
static function int Assess(XComGameState_Unit OwnUnit, XComGameState_Unit Enemy,
    XComGameState_Ability Move, XComGameState_Ability Action,
    int HistoryIndex, TTile FiringTile, TTile TargetTile,
    const out array<TTile> Path, float PathCost, int PathEvidence, int FollowUpEvidence,
    out int EffectFlags, out int ShotCoverLevel)
{
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;
    local GameRulesCache_VisibilityInfo Visibility;
    local int StandardPoints, MovePoints, ActionPointsNeeded, CostStatus, Flags;
    local bool bDirectShot;

    EffectFlags = 0;
    ShotCoverLevel = Unknown;
    MovePoints = 0;
    ActionPointsNeeded = 0;
    if (`XCOMHISTORY == none || `TACTICALRULES == none || `XWORLD == none
        || HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || !AuthorizedCandidate(OwnUnit, Enemy, Move, Action, HistoryIndex)
        || FiringTile == Enemy.TileLocation || FiringTile == TargetTile
        || !class'APX_FullIntel'.static.CanPlanAtTile(OwnUnit, FiringTile)
        || !class'APX_FullIntel'.static.CanPlanAtTile(OwnUnit, TargetTile))
        return Unknown;
    if (PathEvidence == Blocked || FollowUpEvidence == Blocked)
        return Blocked;
    if (PathEvidence != Supported || Path.Length < 2 || Path.Length > 64
        || Path[0] != Enemy.TileLocation || Path[Path.Length - 1] != FiringTile)
        return Unknown;

    StandardPoints = class'X2CharacterTemplateManager'.default.StandardActionsPerTurn;
    if (StandardPoints <= 0 || StandardPoints > 8)
        return Unknown;
    CostStatus = ReadMovementCost(Enemy, Move, PathCost, StandardPoints, MovePoints);
    if (CostStatus != Supported)
        return CostStatus;
    // A unit needs a turn with some AP left to initiate an independent follow-up.
    if (MovePoints >= StandardPoints)
        return Blocked;
    if (FollowUpEvidence != Supported)
        return Unknown;

    Template = Action.GetMyTemplate();
    if (Template == none || !class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template)
        || (Template.Hostility != eHostility_Offensive && Template.Hostility != eHostility_Defensive))
        return Unknown;
    Weapon = SourceTemplate(Enemy, Action, HistoryIndex);
    CostStatus = ReadCost(Template, Weapon, 0, ActionPointsNeeded);
    if (CostStatus != Supported)
        return CostStatus;
    if (ActionPointsNeeded > StandardPoints - MovePoints)
        return Blocked;

    Flags = ReadEffectFlags(Template.AbilityTargetEffects, Weapon)
        | ReadEffectFlags(Template.AbilityMultiTargetEffects, Weapon);
    if (Flags == 0)
        return Unknown;
    bDirectShot = IsDirectShot(Template, Flags);
    if (bDirectShot && !`XWORLD.CanSeeTileToTile(FiringTile, TargetTile, Visibility))
        return Blocked;
    if (bDirectShot && OwnUnit.GetMyTemplate().bCanTakeCover)
        ShotCoverLevel = class'APX_MissionPlanner'.static.AdvanceCoverLevel(
            OwnUnit, TargetTile, FiringTile);
    if (`XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
    {
        ShotCoverLevel = Unknown;
        return Unknown;
    }
    EffectFlags = Flags | class'APX_EnemyKnowledge'.static.AreaStyleCapability(Template.AbilityMultiTargetStyle);
    return Supported;
}
