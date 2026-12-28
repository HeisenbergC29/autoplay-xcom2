/** Native free-aim weapon inputs. Keep the cursor, submitted vector and actual affected tiles distinct. */
class APX_WeaponArea extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XComWorldData, X2GameRulesetVisibilityDataStructures);

/** Match both event triggers and the free reserve cost of the linked single-target shot. */
static function bool Reaction(XComGameState_Ability Follow)
{
    local X2AbilityTemplate Template;
    local X2AbilityTrigger_EventListener Movement, Attack;
    local X2AbilityCost_Ammo Ammo;
    local X2AbilityCost_ReserveActionPoints Reserve;

    if (Follow == none || !class'APX_NativeSkill'.static.DirectWeapon(Follow))
        return false;
    Template = Follow.GetMyTemplate();
    if (Template.AbilityCosts.Length != 2 || Template.AbilityTriggers.Length != 2
        || Template.AbilityTargetStyle == none || Template.AbilityTargetStyle.Class != class'X2AbilityTarget_Single'
        || Template.AbilityMultiTargetStyle != none || class'APX_AidTiming'.static.AimMode(Template) != 2)
        return false;
    Ammo = X2AbilityCost_Ammo(Template.AbilityCosts[0]);
    Reserve = X2AbilityCost_ReserveActionPoints(Template.AbilityCosts[1]);
    Movement = X2AbilityTrigger_EventListener(Template.AbilityTriggers[0]);
    Attack = X2AbilityTrigger_EventListener(Template.AbilityTriggers[1]);
    return Ammo != none && Ammo.iAmmo == 1 && !Ammo.bFreeCost && Reserve != none && Reserve.bFreeCost
        && Reserve.AllowedTypes.Find('KillZone') != INDEX_NONE && Reserve.iNumPoints == 1
        && Movement != none && Movement.ListenerData.EventID == 'ObjectMoved'
        && Attack != none && Attack.ListenerData.EventID == 'AbilityActivated';
}

/** Verify the reserve and tile-marking effects separately from the player's actual ability costs. */
static function bool ZoneInput(XComGameState_Unit Soldier, XComGameState_Ability Ability, int HistoryIndex)
{
    local X2AbilityTemplate Template;
    local X2Effect_ReserveActionPoints Reserve;
    local X2Effect_MarkValidActivationTiles Mark;
    local X2AbilityCost_Ammo Ammo;
    local X2AbilityCost_ActionPoints Cost;

    Template = Ability.GetMyTemplate();
    if (Ability.GetMyTemplateName() != 'KillZone' || Template.Hostility != eHostility_Defensive
        || Template.AbilityCosts.Length != 2 || Template.TargetingMethod != class'X2TargetingMethod_Cone'
        || X2AbilityMultiTarget_Cone(Template.AbilityMultiTargetStyle) == none
        || Template.AbilityShooterEffects.Length < 2 || Template.AbilityMultiTargetEffects.Length > 0
        || Template.AbilityCooldown == none || Template.AbilityCooldown.iNumTurns <= 0
        || !class'APX_NativeSkill'.static.FundedWeapon(Soldier, Ability, 2))
        return false;
    Reserve = X2Effect_ReserveActionPoints(Template.AbilityShooterEffects[0]);
    Mark = X2Effect_MarkValidActivationTiles(Template.AbilityShooterEffects[1]);
    Ammo = X2AbilityCost_Ammo(Template.AbilityCosts[0]);
    Cost = X2AbilityCost_ActionPoints(Template.AbilityCosts[1]);
    return Reserve != none && Reserve.ReserveType == 'KillZone' && Reserve.NumPoints == 1
        && Mark != none && Mark.AbilityToMark == 'KillZoneShot' && !Mark.OnlyUseTargetLocation
        && Ammo != none && Ammo.bFreeCost && Ammo.iAmmo == 1 && Cost != none
        && Cost.bFreeCost && Cost.bConsumeAllPoints && Cost.bAddWeaponTypicalCost
        && Reaction(class'APX_NativeSkill'.static.LinkedShot(Soldier, Ability, 'KillZoneShot', HistoryIndex));
}

/** Match X2TargetingMethod_Cone.Update, including muzzle height and the separate range-limited cursor. */
static function bool ConeLocation(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    vector CursorPoint, out vector Endpoint)
{
    local XGUnit Visualizer;
    local XComWorldData World;
    local X2AbilityMultiTarget_Cone Cone;
    local vector Origin, Direction, ShootAt;
    local float Length, Offset, Range;

    World = `XWORLD;
    Visualizer = XGUnit(Soldier.GetVisualizer());
    Cone = X2AbilityMultiTarget_Cone(Ability.GetMyTemplate().AbilityMultiTargetStyle);
    if (World == none || Visualizer == none || Cone == none
        || World.GetTileCoordinatesFromPosition(CursorPoint) == Soldier.TileLocation)
        return false;
    Length = Cone.GetConeLength(Ability);
    Range = `METERSTOUNITS(Ability.GetAbilityCursorRangeMeters());
    Origin = World.GetPositionFromTileCoordinates(Soldier.TileLocation);
    Origin.Z += class'XComWorldData'.const.WORLD_HalfFloorHeight;
    Direction = CursorPoint - Origin;
    if (Length <= 0.0 || Range <= 0.0 || VSize(Direction) < 1.0 || VSize(Direction) > Range)
        return false;
    ShootAt = Visualizer.GetShootAtLocation(eHit_Success, Visualizer.GetVisualizedStateReference());
    Offset = ShootAt.Z - World.GetFloorZForPosition(Visualizer.Location, true);
    Endpoint = Origin + Normal(Direction) * Length;
    Endpoint.Z = World.GetFloorZForPosition(Endpoint, true) + Offset;
    return class'APX_AreaAttackPlanner'.static.FiniteGeometryCoordinate(Endpoint.Z);
}

/** Reject footprints of protected units anywhere in the native cone, including filtered-out targets. */
static function bool ClearCone(APX_AreaAttackPlanner Guard, XComGameState_Unit Soldier, const out array<TTile> Tiles)
{
    local XComGameState_Unit Other;
    local array<TTile> Body;
    local TTile Tile;

    if (Tiles.Length == 0 || Tiles.Length > 4096)
        return false;
    foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Other)
    {
        if (Other == Soldier || !Guard.IsProtectedUnit(Soldier, Other))
            continue;
        Body.Length = 0;
        X2GameRulesetVisibilityInterface(Other).GetVisibilityLocation(Body);
        if (Body.Length == 0 || Body.Length > 64)
            return false;
        foreach Body(Tile)
        {
            if (class'APX_AreaExit'.static.ContainsTile(Tiles, Tile))
                return false;
        }
    }
    return true;
}

/** Each distinct opponent in the actual marked tiles is at most one potential reaction. */
static function int ZoneTargets(APX_AreaAttackPlanner Guard, XComGameState_Unit Soldier, const out AvailableTarget Target,
    const out array<StateObjectReference> Visible, const out array<TTile> Tiles)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local array<int> Seen;

    foreach Target.AdditionalTargets(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none)
            continue;
        if (Enemy == Soldier || Guard.IsProtectedUnit(Soldier, Enemy) || Enemy.IsMindControlled())
            return 0;
        if (Seen.Find(Enemy.ObjectID) == INDEX_NONE
            && class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Visible)
            && class'APX_AreaExit'.static.ContainsTile(Tiles, Enemy.TileLocation)
            && !Enemy.IsIncapacitated() && !Enemy.IsInStasis() && !Enemy.IsUnitAffectedByEffectName('KillZoneTarget'))
            Seen.AddItem(Enemy.ObjectID);
    }
    return Seen.Length;
}

/** Require two opportunities. Value is discounted because an enemy may never take a triggering action. */
static function float ZoneValue(int Opportunities, int Ammo)
{
    local int Potential;

    Potential = Min(4, Min(Opportunities, Ammo));
    if (Potential < 2)
        return -10000.0;
    return 14.0 * Potential - 6.0;
}

/** Match the installed heavy input, resource, cost and shape. Native affordability still has final say. */
static function bool HeavyInput(XComGameState_Unit Soldier, XComGameState_Ability Ability)
{
    local X2AbilityTemplate Template;
    local X2AbilityCost_Ammo Ammo;
    local X2AbilityCost_HeavyWeaponActionPoints Cost;
    local X2AbilityToHitCalc_StandardAim Calculator;
    local X2Effect_ApplyWeaponDamage Damage;
    local X2AbilityMultiTarget_Radius Shape;

    Template = Ability.GetMyTemplate();
    if (Template.AbilityCosts.Length != 2 || Template.Hostility != eHostility_Offensive
        || !class'APX_NativeSkill'.static.FundedWeapon(Soldier, Ability, 1)
        || Ability.SourceAmmo.ObjectID != 0 || Template.AbilityMultiTargetEffects.Length != 1
        || Template.AbilityTargetEffects.Length != 0)
        return false;
    Ammo = X2AbilityCost_Ammo(Template.AbilityCosts[0]);
    Cost = X2AbilityCost_HeavyWeaponActionPoints(Template.AbilityCosts[1]);
    Calculator = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
    Damage = X2Effect_ApplyWeaponDamage(Template.AbilityMultiTargetEffects[0]);
    Shape = X2AbilityMultiTarget_Radius(Template.AbilityMultiTargetStyle);
    if (Ammo == none || Ammo.iAmmo != 1 || Ammo.bFreeCost || Cost == none || Cost.bFreeCost
        || Cost.GetPointCost(Ability, Soldier) != 1 || Calculator == none || !Calculator.bGuaranteedHit
        || Damage == none || !Damage.bExplosiveDamage || Damage.bIgnoreArmor || Damage.bIgnoreBaseDamage
        || Shape == none || !Shape.bUseWeaponRadius)
        return false;
    if (Ability.GetMyTemplateName() == 'RocketLauncher')
        return Template.TargetingMethod == class'X2TargetingMethod_RocketLauncher'
            && Shape.Class == class'X2AbilityMultiTarget_Radius';
    return Ability.GetMyTemplateName() == 'ShredderGun' && Template.TargetingMethod == class'X2TargetingMethod_Cone'
        && Shape.Class == class'X2AbilityMultiTarget_Cone';
}

/** Only accept the unobstructed native rocket aim. Never approximate a peek or fire at a blocking tile. */
static function bool ClearRocket(APX_AreaAttackPlanner Guard, XComGameState_Unit Soldier,
    XComGameState_Ability Ability, vector Point)
{
    local XGUnit Visualizer;
    local VoxelRaytraceCheckResult Trace;
    local X2AbilityMultiTarget_Radius Radius;

    Visualizer = XGUnit(Soldier.GetVisualizer());
    Radius = X2AbilityMultiTarget_Radius(Ability.GetMyTemplate().AbilityMultiTargetStyle);
    return Visualizer != none && Radius != none && Radius.GetTargetRadius(Ability) > 0.0
        && !`XWORLD.VoxelRaytrace_Locations(Visualizer.Location, Point, Trace)
        && Guard.BlastIsSafe(Soldier, Ability, Radius, Point, none);
}

/** Verify the entire native footprint. A cone must be safe at cursor and recalibrated endpoint alike. */
static function bool HeavyFootprint(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    vector Aim, vector Endpoint, const out array<TTile> Tiles)
{
    local APX_EnvironmentTarget Protection;
    local TTile Tile;
    local array<TTile> CursorTiles;

    if (Tiles.Length == 0 || Tiles.Length > 512)
        return false;
    if (Ability.GetMyTemplateName() == 'RocketLauncher')
    {
        foreach Tiles(Tile)
        {
            if (!class'APX_EnvironmentTarget'.static.HeavyTileSafe(Tile))
                return false;
        }
        return true;
    }
    Protection = new class'APX_EnvironmentTarget';
    Protection.BeginDecision(`XCOMHISTORY.GetCurrentHistoryIndex());
    Ability.GetMyTemplate().AbilityMultiTargetStyle.GetValidTilesForLocation(Ability, Aim, CursorTiles);
    return Protection.ProtectedConeClear(Soldier, Tiles) && Protection.ProtectedConeClear(Soldier, CursorTiles);
}

/** Preview a multi-target hit using its installed component, actual armor, shield and damage immunity. */
static function float HeavyHit(XComGameState_Unit Soldier, XComGameState_Ability Ability, XComGameState_Unit Enemy)
{
    local X2WeaponTemplate Weapon;
    local WeaponDamageValue Low, High;
    local X2Effect Effect;
    local float Health, Pierce;
    local int AllowsShield;

    Weapon = X2WeaponTemplate(Ability.GetSourceWeapon().GetMyTemplate());
    Pierce = Soldier.GetCurrentStat(eStat_ArmorPiercing);
    if (Weapon == none || Weapon.BaseDamage.DamageType == '' || Enemy.IsImmuneToDamage(Weapon.BaseDamage.DamageType)
        || Pierce < 0.0 || Pierce > 100.0 || Pierce != float(int(Pierce)))
        return -10000.0;
    Health = Enemy.GetCurrentStat(eStat_HP) + Enemy.GetCurrentStat(eStat_ShieldHP);
    Effect = Ability.GetMyTemplate().AbilityMultiTargetEffects[0];
    Effect.GetDamagePreview(Enemy.GetReference(), Ability, false, Low, High, AllowsShield);
    return class'APX_RegenerationChoice'.static.HeavyHitValue(Weapon.BaseDamage, Low, High, AllowsShield,
        int(Pierce), Enemy.GetArmorMitigationForUnitFlag(), Health, `SecondWaveEnabled('ExplosiveFalloff'));
}

/** Price each visible enemy once. Do not book a second attack or pre-spend the point retained by Salvo. */
static function float HeavyValue(APX_AreaAttackPlanner Guard, XComGameState_Unit Soldier,
    XComGameState_Ability Ability, const out AvailableTarget Target,
    const out array<StateObjectReference> Visible, const out array<TTile> Tiles)
{
    local XComGameState_Unit Enemy;
    local StateObjectReference Ref;
    local array<int> Seen;
    local float Value, Total;
    local X2AbilityCost_ActionPoints Cost;

    foreach Target.AdditionalTargets(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy == none)
            continue;
        if (Guard.IsProtectedUnit(Soldier, Enemy) || Enemy.IsMindControlled() || Enemy.HasLoot())
            return -10000.0;
        if (Seen.Find(Enemy.ObjectID) != INDEX_NONE || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Visible)
            || !class'APX_AreaExit'.static.ContainsTile(Tiles, Enemy.TileLocation))
            continue;
        Value = HeavyHit(Soldier, Ability, Enemy);
        if (Value <= 0.0)
            continue;
        Seen.AddItem(Enemy.ObjectID);
        Total += Value;
    }
    if (Seen.Length == 0 || (Seen.Length == 1 && Total < 65.0))
        return -10000.0;
    Cost = X2AbilityCost_ActionPoints(Ability.GetMyTemplate().AbilityCosts[1]);
    if (Soldier.NumActionPoints() > 1 && !Cost.ConsumeAllPoints(Ability, Soldier))
        Total += 6.0;
    return Total - 24.0;
}

/** Use cursor-selected actors and the final marked tiles, as the targeting method and effect do separately. */
static function float Evaluate(APX_AreaAttackPlanner Guard, XComGameState_Unit Soldier, XComGameState_Ability Ability,
    vector Aim, const out array<StateObjectReference> Visible, out AvailableTarget Target, out vector Endpoint)
{
    local array<TTile> Tiles;
    local AvailableTarget Empty;
    local X2AbilityMultiTargetStyle Shape;
    local X2AbilityTarget_Cursor Cursor;
    local TTile EndpointTile;

    Target = Empty;
    Shape = Ability.GetMyTemplate().AbilityMultiTargetStyle;
    Cursor = X2AbilityTarget_Cursor(Ability.GetMyTemplate().AbilityTargetStyle);
    if (Cursor == none || !Cursor.bRestrictToWeaponRange || !Guard.IsLegalLocation(Soldier, Ability, Aim))
        return -10000.0;
    if (Ability.GetMyTemplateName() == 'RocketLauncher')
    {
        if (!ClearRocket(Guard, Soldier, Ability, Aim))
            return -10000.0;
        Endpoint = Aim;
    }
    else if (!ConeLocation(Soldier, Ability, Aim, Endpoint))
        return -10000.0;
    if (Cursor.bRestrictToSquadsightRange)
    {
        // The visibility API takes a const out tile. Check the final endpoint, not the cursor.
        EndpointTile = `XWORLD.GetTileCoordinatesFromPosition(Endpoint);
        if (!class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(
            Soldier.ControllingPlayer.ObjectID, EndpointTile))
            return -10000.0;
    }
    Ability.GatherAdditionalAbilityTargetsForLocation(Aim, Target);
    if (Target.PrimaryTarget.ObjectID != 0 || Target.AdditionalTargets.Length > 64
        || Shape.CheckFilteredMultiTargets(Ability, Target) != 'AA_Success')
        return -10000.0;
    Shape.GetValidTilesForLocation(Ability, Endpoint, Tiles);
    if (Ability.GetMyTemplateName() != 'KillZone')
    {
        if (!HeavyFootprint(Soldier, Ability, Aim, Endpoint, Tiles))
            return -10000.0;
        return HeavyValue(Guard, Soldier, Ability, Target, Visible, Tiles);
    }
    if (!ClearCone(Guard, Soldier, Tiles))
        return -10000.0;
    return ZoneValue(ZoneTargets(Guard, Soldier, Target, Visible, Tiles), Ability.GetSourceWeapon().Ammo);
}

/** Require a current, unambiguous player offer with no preassigned target. */
static function bool ReadOffer(XComGameState_Unit Soldier, XComGameState_Ability Ability,
    int HistoryIndex, out AvailableAction Order)
{
    local GameRulesCache_Unit Cache;

    if (!class'APX_RepositionPlanner'.static.MobilityOffer(Soldier, Ability, HistoryIndex, Cache, Order)
        || !Order.bFreeAim || Order.AvailableTargets.Length != 0)
        return false;
    if (Ability.GetMyTemplateName() == 'KillZone')
        return ZoneInput(Soldier, Ability, HistoryIndex);
    return HeavyInput(Soldier, Ability);
}

/** Aim along visible enemy lines. Do not select or execute the triggered reaction. */
static function bool Choose(APX_AreaAttackPlanner Guard, XComGameState_Unit Soldier, int HistoryIndex,
    const out array<StateObjectReference> Visible, out AvailableAction Action, out vector Aim,
    out array<vector> Locations, out float Score, APX_MissionRecorder Recorder, optional name InputName = 'KillZone')
{
    local XComGameState_Ability Ability;
    local XComGameState_Unit Enemy;
    local StateObjectReference Ref;
    local AvailableAction Order;
    local AvailableTarget Target;
    local vector Point, Endpoint;
    local float Value;

    Score = -10000.0;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Soldier.FindAbility(InputName).ObjectID));
    if (Guard == none || `XWORLD == none || Visible.Length == 0 || Visible.Length > 32
        || Ability == none || Ability.GetMyTemplateName() != InputName
        || !ReadOffer(Soldier, Ability, HistoryIndex, Order))
        return false;
    foreach Visible(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Visible)
            || Guard.IsProtectedUnit(Soldier, Enemy) || !`XWORLD.GetFloorPositionForTile(Enemy.TileLocation, Point))
            continue;
        if (InputName != 'RocketLauncher')
            Point.Z += class'XComWorldData'.const.WORLD_HalfFloorHeight;
        Value = Evaluate(Guard, Soldier, Ability, Point, Visible, Target, Endpoint);
        if (Value <= Score)
            continue;
        Score = Value;
        Action = Order;
        Action.AvailableTargets.AddItem(Target);
        Locations.Length = 0;
        Locations.AddItem(Endpoint);
        Aim = Point;
    }
    if (Recorder != none)
    {
        if (InputName == 'KillZone')
            Recorder.RecordCombatCheck(Soldier, Ability, HistoryIndex, INDEX_NONE, "zone_tiles", Score);
        else
            Recorder.RecordCombatCheck(Soldier, Ability, HistoryIndex, INDEX_NONE, "heavy_tiles", Score);
    }
    return Score > 0.0 && class'APX_NativeSkill'.static.CurrentActor(Soldier, Ability, HistoryIndex);
}

/** Rebuild the legal aim and exact target set after recording, immediately before native submission. */
static function bool Refresh(APX_AreaAttackPlanner Guard, XComGameState_Unit Soldier, XComGameState_Ability Ability,
    int HistoryIndex, const out AvailableAction Action, vector Aim, const out array<vector> Locations,
    const out array<StateObjectReference> Visible)
{
    local AvailableAction Fresh;
    local AvailableTarget Target;
    local vector Endpoint;
    local int Index;

    if (Guard == none || Locations.Length != 1 || Action.AvailableTargets.Length != 1
        || Action.AvailableTargets[0].PrimaryTarget.ObjectID != 0 || !ReadOffer(Soldier, Ability, HistoryIndex, Fresh)
        || Fresh.AbilityObjectRef.ObjectID != Action.AbilityObjectRef.ObjectID
        || Evaluate(Guard, Soldier, Ability, Aim, Visible, Target, Endpoint) <= 0.0 || Endpoint != Locations[0]
        || Target.AdditionalTargets.Length != Action.AvailableTargets[0].AdditionalTargets.Length)
        return false;
    for (Index = 0; Index < Target.AdditionalTargets.Length; ++Index)
    {
        if (Target.AdditionalTargets[Index].ObjectID != Action.AvailableTargets[0].AdditionalTargets[Index].ObjectID)
            return false;
    }
    return class'APX_NativeSkill'.static.CurrentActor(Soldier, Ability, HistoryIndex);
}
