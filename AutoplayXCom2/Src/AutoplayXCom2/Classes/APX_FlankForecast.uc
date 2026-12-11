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

/** Classify declared damage, control and support by effect metadata for a weapon ability. */
static function int ReadEffectFlags(const out array<X2Effect> Effects, X2WeaponTemplate Weapon)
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
        // The stock standard shot applies its base damage through Shredder,
        // whether or not its owner has the bonus armor-shredding perk.
        if (WeaponDamage != none && (WeaponDamage.Class == class'X2Effect_ApplyWeaponDamage'
                || WeaponDamage.Class == class'X2Effect_Shredder')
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

/** Check the own unit and known enemy against the current snapshot. */
private static function bool AuthorizedPair(XComGameState_Unit OwnUnit,
    XComGameState_Unit Enemy, int HistoryIndex,
    optional const out array<StateObjectReference> ObservedEnemies)
{
    local array<StateObjectReference> KnownEnemies;

    if (OwnUnit == none || OwnUnit.GetMyTemplate() == none
        || !class'APX_SquadPlanner'.static.IsLocalSoldier(
            OwnUnit, `TACTICALRULES.GetLocalClientPlayerObjectID())
        || Enemy == none || Enemy.GetMyTemplate() == none || Enemy.GetMyTemplate().UnitSize != 1
        || !Enemy.IsAlive() || Enemy.IsIncapacitated() || Enemy.bRemovedFromPlay
        || Enemy.IsMeleeOnly() || !OwnUnit.IsEnemyUnit(Enemy)
        || `XCOMHISTORY.GetGameStateForObjectID(OwnUnit.ObjectID, eReturnType_Reference, HistoryIndex) != OwnUnit
        || `XCOMHISTORY.GetGameStateForObjectID(Enemy.ObjectID, eReturnType_Reference, HistoryIndex) != Enemy)
        return false;
    // An in-decision caller may reuse the observer's current threat snapshot.
    if (ObservedEnemies.Length > 0)
        return ObservedEnemies.Find('ObjectID', Enemy.ObjectID) != INDEX_NONE;
    class'APX_FullIntel'.static.GetKnownEnemies(OwnUnit, KnownEnemies);
    return KnownEnemies.Find('ObjectID', Enemy.ObjectID) != INDEX_NONE;
}

/** Require both actions to remain installed on the authorized attacker. */
private static function bool AuthorizedCandidate(XComGameState_Unit OwnUnit,
    XComGameState_Unit Enemy, XComGameState_Ability Move, XComGameState_Ability Action, int HistoryIndex,
    optional const out array<StateObjectReference> ObservedEnemies)
{
    return AuthorizedPair(OwnUnit, Enemy, HistoryIndex, ObservedEnemies)
        && IsInstalled(Enemy, Move, HistoryIndex) && IsInstalled(Enemy, Action, HistoryIndex);
}

/** Match the ordinary path template by its declared movement and target shape. */
private static function bool SupportsPlainMove(X2AbilityTemplate Template)
{
    return Template != none && Template.Hostility == eHostility_Movement
        && Template.AbilityTargetStyle != none && Template.AbilityTargetStyle.Class == class'X2AbilityTarget_Path'
        && Template.AbilityShooterEffects.Length == 0 && Template.AbilityTargetEffects.Length == 0
        && Template.AbilityMultiTargetEffects.Length == 0 && Template.AbilityMultiTargetStyle == none;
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
    if (!SupportsPlainMove(Template))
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
        && !Aim.bMeleeAttack && !Aim.bIndirectFire && !Aim.bReactionFire && !Aim.bMultiTargetOnly
        && Template.AbilityTargetStyle != none && Template.AbilityTargetStyle.Class == class'X2AbilityTarget_Single'
        && Template.AbilityMultiTargetStyle == none;
}

/** Find one installed ordinary move and damage shot, without querying availability. */
static function bool FindProbeActions(XComGameState_Unit OwnUnit, XComGameState_Unit Enemy,
    int HistoryIndex, const out array<StateObjectReference> ObservedEnemies,
    out XComGameState_Ability Move, out XComGameState_Ability Shot)
{
    local StateObjectReference AbilityRef;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;
    local int Points, CostStatus;

    Move = none;
    Shot = none;
    Points = 0;
    if (`XCOMHISTORY == none || `TACTICALRULES == none || ObservedEnemies.Length == 0
        || HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || !AuthorizedPair(OwnUnit, Enemy, HistoryIndex, ObservedEnemies) || Enemy.Abilities.Length > 64)
        return false;
    foreach Enemy.Abilities(AbilityRef)
    {
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
            AbilityRef.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID)
            continue;
        Template = Ability.GetMyTemplate();
        if (Template == none || !class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template))
            continue;
        if (Move == none && SupportsPlainMove(Template))
        {
            CostStatus = ReadCost(Template, none, 1, Points);
            if (CostStatus == Supported)
                Move = Ability;
        }
        if (Shot == none && Template.Hostility == eHostility_Offensive && IsDirectShot(Template, Damage))
        {
            Weapon = SourceTemplate(Enemy, Ability, HistoryIndex);
            if (Weapon != none && (ReadEffectFlags(Template.AbilityTargetEffects, Weapon) & Damage) != 0)
                Shot = Ability;
        }
        if (Move != none && Shot != none && HistoryIndex == `XCOMHISTORY.GetCurrentHistoryIndex())
            return true;
    }
    Move = none;
    Shot = none;
    return false;
}

/** Evaluate only public stock exclusions without calling the condition's callbacks. */
private static function int ReadShotEffectCondition(X2Condition_UnitEffects Condition,
    XComGameState_Unit Subject)
{
    local name EffectName;
    local int Index;

    if (Condition.RequireEffects.Length != 0 || Condition.ExcludeEffects.Length > 16)
        return Unknown;
    for (Index = 0; Index < Condition.ExcludeEffects.Length; ++Index)
    {
        EffectName = Condition.ExcludeEffects[Index].EffectName;
        if (EffectName != class'X2AbilityTemplateManager'.default.DisorientedName
            && EffectName != class'X2StatusEffects'.default.BurningName
            && EffectName != class'X2Ability_CarryUnit'.default.CarryUnitEffectName
            && EffectName != class'X2AbilityTemplateManager'.default.BoundName
            && EffectName != class'X2AbilityTemplateManager'.default.ConfusedName
            && EffectName != class'X2Effect_PersistentVoidConduit'.default.EffectName
            && EffectName != class'X2AbilityTemplateManager'.default.StunnedName
            && EffectName != class'X2AbilityTemplateManager'.default.DazedName
            && EffectName != 'Freeze')
            return Unknown;
        if (Subject.IsUnitAffectedByEffectName(EffectName))
            return Blocked;
    }
    return Supported;
}

/** Read ordinary unit properties and explicit range bounds without current-position callbacks. */
private static function int ReadShotUnitProperty(X2Condition_UnitProperty Condition,
    XComGameState_Unit Subject, XComGameState_Unit Enemy, float DistanceSq, bool bShooter)
{
    local bool bHostile;

    if (Condition.ExcludeOrganic || Condition.ExcludePsionic || Condition.ExcludeNonPsionic || Condition.IsAdvent
        || Condition.ExcludeAdvent || Condition.ExcludeNoCover || Condition.ExcludeNoCoverToSource
        || Condition.ExcludeFullHealth || Condition.IsBleedingOut || Condition.IsUnspotted
        || Condition.CanBeCarried || Condition.IsOutdoors || Condition.IsConcealed
        || Condition.ExcludeConcealed || Condition.IsSuperConcealed || Condition.IsImpaired
        || Condition.HasClearanceToMaxZ || Condition.ExcludeAlien || Condition.ExcludeNonHumanoidAliens
        || Condition.ExcludeUnableToAct || Condition.IsPlayerControlled || Condition.ExcludeUnrevealedAI
        || Condition.IncludeWeakAgainstTechLikeRobot || Condition.ImpairedIgnoresStuns
        || Condition.IsScampering || Condition.ExcludeDeadFromSpecialDeath
        || Condition.ImpairedIgnoresImpairingMomentarily || Condition.ExcludeTurret
        || Condition.MinRank != 0 || Condition.MaxRank != 100000
        || Condition.ExcludeSoldierClasses.Length != 0 || Condition.RequireSoldierClasses.Length != 0
        || Condition.BeingCarriedBySource || Condition.RequireUnitSelectedFromHQ)
        return Unknown;
    if (Condition.TreatMindControlledSquadmateAsHostile
        && (Subject.IsMindControlled() || Enemy.IsMindControlled()))
        return Unknown;
    bHostile = !bShooter && Enemy.IsEnemyUnit(Subject);
    if ((Condition.ExcludeAlive && Subject.IsAlive()) || (Condition.ExcludeDead && !Subject.IsAlive())
        || (Condition.ExcludeRobotic && Subject.IsRobotic())
        || (Condition.ExcludeCivilian && Subject.IsCivilian()) || (Condition.ExcludeNonCivilian && !Subject.IsCivilian())
        || (Condition.ExcludeCosmetic && Subject.GetMyTemplate().bIsCosmetic)
        || (Condition.ExcludeImpaired && Subject.IsImpaired()) || (Condition.ExcludePanicked && Subject.IsPanicked())
        || (Condition.ExcludeInStasis && Subject.IsInStasis()) || (Condition.ExcludeStunned && Subject.IsStunned())
        || (Condition.ExcludeDazed && Subject.IsDazed())
        || (Condition.ExcludeLargeUnits && Subject.GetMyTemplate().UnitSize > 1)
        || (Condition.ExcludeHostileToSource && bHostile) || (Condition.ExcludeFriendlyToSource && !bHostile)
        || (Condition.ExcludeSquadmates && Subject.GetTeam() == Enemy.GetTeam())
        || (Condition.RequireSquadmates && Subject.GetTeam() != Enemy.GetTeam()))
        return Blocked;
    if (Condition.RequireWithinRange || Condition.RequireWithinMinRange)
    {
        if (bShooter || !(DistanceSq >= 0.0 && DistanceSq < 1000000000.0)
            || (Condition.RequireWithinRange && !(Condition.WithinRange > 0.0))
            || (Condition.RequireWithinMinRange && !(Condition.WithinMinRange >= 0.0)))
            return Unknown;
        if ((Condition.RequireWithinRange && DistanceSq > Square(Condition.WithinRange))
            || (Condition.RequireWithinMinRange && DistanceSq < Square(Condition.WithinMinRange)))
            return Blocked;
    }
    return Supported;
}

/** A revealed target with only supported stock effect types has no unknown visibility hook. */
private static function bool HasPlainGameplayTarget(XComGameState_Unit Target, int HistoryIndex)
{
    local StateObjectReference EffectRef;
    local XComGameState_Effect EffectState;
    local X2Effect_Persistent Effect;

    if (Target.IsConcealed() || Target.AffectedByEffects.Length > 32)
        return false;
    foreach Target.AffectedByEffects(EffectRef)
    {
        EffectState = XComGameState_Effect(`XCOMHISTORY.GetGameStateForObjectID(
            EffectRef.ObjectID, eReturnType_Reference, HistoryIndex));
        if (EffectState == none)
            return false;
        Effect = EffectState.GetX2Effect();
        if (Effect == none || (Effect.Class != class'X2Effect_Persistent'
            && Effect.Class != class'X2Effect_PersistentStatChange'))
            return false;
    }
    return true;
}

/** Prove ordinary personal sight and leave unsupported peeks and squad sight unresolved. */
private static function int ReadShotVisibility(X2Condition_Visibility Condition,
    XComGameState_Unit Enemy, XComGameState_Unit Target, int HistoryIndex,
    bool bHasLOS, const out GameRulesCache_VisibilityInfo Visibility)
{
    local float Sight;

    if (Condition.bNoEnemyViewers || Condition.bRequireMatchCoverType || Condition.bRequireNotMatchCoverType
        || Condition.bActAsSquadsight || Condition.bVisibleToAnyAlly || Condition.bExcludeGameplayVisible
        || Condition.RequireGameplayVisibleTags.Length != 0
        || (!Condition.bRequireBasicVisibility && !Condition.bRequireGameplayVisible))
        return Unknown;
    if (!bHasLOS || (Condition.bCannotPeek && !Visibility.bVisibleFromDefault))
        return Blocked;
    if (!Visibility.bVisibleDefaultToDefault
        || !(Visibility.DefaultTargetDist >= 0.0 && Visibility.DefaultTargetDist < 1000000000.0))
        return Unknown;
    Sight = `METERSTOUNITS(Enemy.GetVisibilityRadius());
    if (!(Sight > 0.0))
        return Unknown;
    if (Visibility.DefaultTargetDist > Square(Sight))
    {
        if (Condition.bAllowSquadsight && Enemy.HasSquadsight())
            return Unknown;
        return Blocked;
    }
    if (Condition.bRequireGameplayVisible && (Visibility.bConcealedTrace
        || !HasPlainGameplayTarget(Target, HistoryIndex)))
        return Unknown;
    return Supported;
}

/** Check exactly the supported condition classes on either side of one direct shot. */
private static function int ReadShotConditions(const out array<X2Condition> Conditions,
    XComGameState_Unit Subject, XComGameState_Unit Enemy, bool bShooter, int HistoryIndex,
    bool bHasLOS, const out GameRulesCache_VisibilityInfo Visibility)
{
    local X2Condition Condition;
    local int Result;
    local bool bReadVisibility;

    if (Conditions.Length > 16)
        return Unknown;
    bReadVisibility = false;
    foreach Conditions(Condition)
    {
        if (Condition == none)
            return Unknown;
        if (Condition.Class == class'X2Condition_UnitProperty')
            Result = ReadShotUnitProperty(X2Condition_UnitProperty(Condition),
                Subject, Enemy, Visibility.DefaultTargetDist, bShooter);
        else if (Condition.Class == class'X2Condition_UnitEffects')
            Result = ReadShotEffectCondition(X2Condition_UnitEffects(Condition), Subject);
        else if (!bShooter && Condition.Class == class'X2Condition_Visibility')
        {
            Result = ReadShotVisibility(X2Condition_Visibility(Condition), Enemy, Subject,
                HistoryIndex, bHasLOS, Visibility);
            bReadVisibility = true;
        }
        else
            return Unknown;
        if (Result != Supported)
            return Result;
    }
    if (!bShooter && !bReadVisibility)
        return Unknown;
    return Supported;
}

/** Sample one pair of tiles and check the equipped weapon's explicit range gate, if present. */
private static function int ReadDirectGeometry(XComWorldData World,
    XComGameState_Unit OwnUnit, XComGameState_Unit Enemy, XComGameState_Ability Action,
    int HistoryIndex, TTile FiringTile, TTile TargetTile)
{
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;
    local X2AbilityTarget_Single SingleTarget;
    local GameRulesCache_VisibilityInfo Visibility;
    local float WeaponRange;
    local int Result;
    local bool bHasLOS;

    Template = Action.GetMyTemplate();
    Weapon = SourceTemplate(Enemy, Action, HistoryIndex);
    if (Template == none || Weapon == none || Weapon.iRange < -1 || Weapon.iRange == 0
        || Template.Hostility != eHostility_Offensive
        || !class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template)
        || !IsDirectShot(Template, ReadEffectFlags(Template.AbilityTargetEffects, Weapon)))
        return Unknown;
    SingleTarget = X2AbilityTarget_Single(Template.AbilityTargetStyle);
    if (Weapon.iRange > 0 && !SingleTarget.OnlyIncludeTargetsInsideWeaponRange)
        return Unknown;
    Visibility.DefaultTargetDist = -1.0;
    bHasLOS = World.CanSeeTileToTile(FiringTile, TargetTile, Visibility);
    Result = ReadShotConditions(Template.AbilityShooterConditions, Enemy, Enemy, true, HistoryIndex, bHasLOS, Visibility);
    if (Result != Supported)
        return Result;
    Result = ReadShotConditions(Template.AbilityTargetConditions, OwnUnit, Enemy, false, HistoryIndex, bHasLOS, Visibility);
    if (Result != Supported)
        return Result;
    if (SingleTarget.OnlyIncludeTargetsInsideWeaponRange && Weapon.iRange > 0)
    {
        // Stock GetValidWeaponRange uses the target style's hit range in world units.
        WeaponRange = SingleTarget.GetHitRange(Action);
        if (!(WeaponRange > 0.0 && WeaponRange < 100000.0))
            return Unknown;
        if (Visibility.DefaultTargetDist > Square(WeaponRange))
            return Blocked;
    }
    return Supported;
}

/** Produce FollowUpEvidence for one ordinary direct shot without activating the ability. */
static function int ReadDirectShot(XComGameState_Unit OwnUnit, XComGameState_Unit Enemy,
    XComGameState_Ability Action, int HistoryIndex, TTile FiringTile, TTile TargetTile,
    optional const out array<StateObjectReference> ObservedEnemies)
{
    local XComGameStateHistory History;
    local XComWorldData World;
    local int Rebuilds, Result;

    History = `XCOMHISTORY;
    World = `XWORLD;
    if (History == none || World == none || `TACTICALRULES == none
        || HistoryIndex != History.GetCurrentHistoryIndex()
        || !AuthorizedPair(OwnUnit, Enemy, HistoryIndex, ObservedEnemies)
        || !IsInstalled(Enemy, Action, HistoryIndex)
        || OwnUnit.GetMyTemplate().UnitSize != 1 || FiringTile == TargetTile
        || !class'APX_FullIntel'.static.CanPlanAtTile(OwnUnit, FiringTile)
        || !class'APX_FullIntel'.static.CanPlanAtTile(OwnUnit, TargetTile))
        return Unknown;
    Rebuilds = World.NumRebuilds;
    Result = ReadDirectGeometry(World, OwnUnit, Enemy, Action, HistoryIndex, FiringTile, TargetTile);
    if (History != `XCOMHISTORY || HistoryIndex != History.GetCurrentHistoryIndex()
        || World != `XWORLD || World.NumRebuilds != Rebuilds)
        return Unknown;
    return Result;
}

/** Estimate one known direct weapon hit from the enemy's current position.
 * Zero means no line in the sampled geometry; -1 means incomplete evidence.
 * A positive value is a nominal high damage roll after known armor, including
 * a possible peek. Exposure is the directional risk for that same shot.
 * Neither output estimates readiness or the next enemy action.
 */
static function float EstimateStandingShotDamage(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    TTile Destination, int HistoryIndex, const out array<StateObjectReference> ObservedEnemies,
    optional out float Exposure)
{
    local XComGameState_Ability Move, Shot;
    local X2WeaponTemplate Weapon;
    local GameRulesCache_VisibilityInfo Visibility;
    local float Distance, NominalDamage;

    Exposure = 0.0;
    if (`XCOMHISTORY == none || `XWORLD == none || `TACTICALRULES == none
        || HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || !AuthorizedPair(Soldier, Enemy, HistoryIndex, ObservedEnemies)
        || !class'APX_FullIntel'.static.CanPlanAtTile(Soldier, Destination))
        return -1.0;
    if (!`XWORLD.CanSeeTileToTile(Enemy.TileLocation, Destination, Visibility))
        return 0.0;
    if (!FindProbeActions(Soldier, Enemy, HistoryIndex, ObservedEnemies, Move, Shot))
        return -1.0;
    Weapon = SourceTemplate(Enemy, Shot, HistoryIndex);
    if (Weapon == none || Weapon.BaseDamage.Damage <= 0 || Weapon.iRange < -1 || Weapon.iRange == 0)
        return -1.0;
    Distance = VSize(`XWORLD.GetPositionFromTileCoordinates(Destination)
        - `XWORLD.GetPositionFromTileCoordinates(Enemy.TileLocation));
    if (Weapon.iRange > 0)
    {
        if (!X2AbilityTarget_Single(Shot.GetMyTemplate().AbilityTargetStyle).OnlyIncludeTargetsInsideWeaponRange)
            return -1.0;
        if (Distance > float(Weapon.iRange) * class'XComWorldData'.const.WORLD_StepSize)
            return 0.0;
    }
    if (Distance > `METERSTOUNITS(Enemy.GetVisibilityRadius()))
        return -1.0;
    Exposure = StandingShotExposure(Soldier, Shot, Enemy.TileLocation, Destination, Distance);
    NominalDamage = float(Weapon.BaseDamage.Damage + Max(0, Weapon.BaseDamage.Spread));
    if (Weapon.BaseDamage.PlusOne > 0)
        NominalDamage += 1.0;
    return class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(NominalDamage,
        Soldier.GetArmorMitigationForUnitFlag(), float(Max(0, Weapon.BaseDamage.Pierce)), 1);
}

/** Use the existing cover and distance scale for the sampled weapon direction.
 * Distance is in world units. The resulting weight is a heuristic, not aim.
 */
private static function float StandingShotExposure(XComGameState_Unit Soldier,
    XComGameState_Ability Shot, TTile Origin, TTile Destination, float Distance)
{
    local X2AbilityToHitCalc_StandardAim Aim;
    local int CoverLevel;
    local bool bUsesCover;

    Aim = X2AbilityToHitCalc_StandardAim(Shot.GetMyTemplate().AbilityToHitCalc);
    bUsesCover = Soldier.GetMyTemplate().bCanTakeCover && Aim != none && !Aim.bIgnoreCoverBonus;
    if (bUsesCover)
        CoverLevel = class'APX_MissionPlanner'.static.AdvanceCoverLevel(Soldier, Destination, Origin);
    return class'APX_MissionPlanner'.static.DirectionalRisk(CoverLevel,
        Distance / class'XComWorldData'.const.WORLD_StepSize, bUsesCover, false);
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
    out int EffectFlags, out int ShotCoverLevel,
    optional const out array<StateObjectReference> ObservedEnemies,
    optional out int PostMoveAP)
{
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;
    local GameRulesCache_VisibilityInfo Visibility;
    local int StandardPoints, MovePoints, ActionPointsNeeded, CostStatus, Flags;
    local bool bDirectShot;

    EffectFlags = 0;
    ShotCoverLevel = Unknown;
    PostMoveAP = Unknown;
    MovePoints = 0;
    ActionPointsNeeded = 0;
    if (`XCOMHISTORY == none || `TACTICALRULES == none || `XWORLD == none
        || HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex()
        || !AuthorizedCandidate(OwnUnit, Enemy, Move, Action, HistoryIndex, ObservedEnemies)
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
    PostMoveAP = StandardPoints - MovePoints;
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
        PostMoveAP = Unknown;
        return Unknown;
    }
    EffectFlags = Flags | class'APX_EnemyKnowledge'.static.AreaStyleCapability(Template.AbilityMultiTargetStyle);
    return Supported;
}
