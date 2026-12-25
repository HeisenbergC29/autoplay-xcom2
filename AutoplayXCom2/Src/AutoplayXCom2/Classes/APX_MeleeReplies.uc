/** Nominal ordinary hits from visible melee attackers. The last-soldier
 * comparison and the independent cone reader share damage and route checks.
 * Never request enemy action availability or predict a roll.
 */
class APX_MeleeReplies extends Object
    dependson(X2GameRuleset, X2TacticalGameRulesetDataStructures, XComWorldData,
        X2GameRulesetVisibilityDataStructures, XGTacticalGameCoreNativeBase);

/** A subtotal from evidenced attacks. Missing counts attackers for which
 * even one relevant alternative could not be resolved. Zero is conclusive
 * only when Missing is zero. One attacker contributes at most one hit.
 */
struct ReplyBand
{
    var int Low, High, Hits, Missing;
};

/** Source and destination-independent terms for one installed attack.
 * Range and Reach are tiles, movement and attack costs are ordinary AP.
 */
struct ReplyOffer
{
    var int Low, High, MoveAP, AttackAP;
    var float RangeTiles, Reach;
    var bool bMoving;
};

struct ReplySource
{
    var XComGameState_Unit Enemy;
    var XComGameState_Ability Walk;
    var X2ReachableTilesCache Cache;
    var array<XComGameState_Ability> Strikes;
    var bool bIncomplete;
};

var private ReplyBand MoveBand, StrikeBand, OtherBand, TargetBand;
var private ReplyBand OriginBand, OriginOthers;
var bool bReadOrigin, bNoRetreat;
var private float EffectiveHealth;
var private int SoldierID, TargetID, Frame;

/** Add one primary or multi-target channel by object identity. A second
 * distinct on-hit damage effect needs its own armor/order model.
 */
private static function bool BindImpact(const out array<X2Effect> Effects,
    out X2Effect_ApplyWeaponDamage Impact)
{
    local X2Effect Effect;
    local X2Effect_ApplyWeaponDamage Hit;

    if (Effects.Length > 16)
        return false;
    foreach Effects(Effect)
    {
        if (Effect == none)
            return false;
        Hit = X2Effect_ApplyWeaponDamage(Effect);
        if (!Effect.bApplyOnHit)
            continue;
        if (Hit == none)
        {
            if (Effect.bAppliesDamage)
                return false;
            continue;
        }
        if (Hit.Class != class'X2Effect_ApplyWeaponDamage' || !Hit.bAppliesDamage
            || Hit.DamageTag != '' || Hit.bBypassShields || Hit.TargetConditions.Length > 0
            || Hit.MinStatContestResult != 0 || Hit.MaxStatContestResult != 0
            || Hit.ApplyChance != 0 || Hit.ApplyChanceFn != none || (Impact != none && Hit != Impact))
            return false;
        Impact = Hit;
    }
    return true;
}

/** Add a stock damage component. Each source rolls PlusOne independently.
 * Reject malformed numbers rather than manufacturing a zero-damage hit.
 */
private static function bool AddComponent(WeaponDamageValue Part, out ReplyOffer Offer)
{
    if (Part.Damage < 0 || Part.Spread < 0 || Part.PlusOne < 0 || Part.PlusOne > 100 || Part.Pierce < 0)
        return false;
    Offer.Low += Part.Damage - Part.Spread;
    Offer.High += Part.Damage + Part.Spread;
    if (Part.PlusOne == 100)
        Offer.Low += 1;
    if (Part.PlusOne > 0)
        Offer.High += 1;
    return true;
}

/** Restrict cone responses to a positive physical hit with fixed protection.
 * An additional modifier, shred or rupture could affect the next attacker.
 * Bounds keep all eight nominal hits within exact integer arithmetic.
 */
private static function bool PlainComponent(WeaponDamageValue Part)
{
    return Part.DamageType == 'Melee' && Part.Damage > Part.Spread && Part.Damage <= 65535
        && Part.Pierce <= 65535 && Part.Tag == '' && Part.Shred == 0 && Part.Rupture == 0
        && Part.BonusDamageInfo.Length == 0;
}

/** Return the unclipped range and component piercing for one cone.
 * Both target lists must reference the very same unconditional impact.
 * The caller resolves the actual item first and checks unit modifiers.
 */
static function bool ConeDamage(X2AbilityTemplate Template, X2WeaponTemplate Weapon,
    out int RawLow, out int RawHigh, out int Pierce)
{
    local X2Effect_ApplyWeaponDamage Impact;
    local ReplyOffer Offer;

    RawLow = 0;
    RawHigh = 0;
    Pierce = 0;
    if (Template == none || Template.AbilityTargetEffects.Length != 1
        || Template.AbilityMultiTargetEffects.Length != 1 || Template.AbilityShooterEffects.Length != 0
        || Template.AbilityTargetEffects[0] != Template.AbilityMultiTargetEffects[0]
        || !BindImpact(Template.AbilityTargetEffects, Impact) || Impact == none
        || Impact.bIgnoreArmor || Impact.bApplyOnMiss || Impact.DamageTypes.Length != 0
        || !PlainComponent(Impact.EffectDamageValue) || !AddComponent(Impact.EffectDamageValue, Offer))
        return false;
    if (Weapon != none && (Weapon.BonusWeaponEffects.Length != 0 || Weapon.ExtraDamage.Length != 0))
        return false;
    if (Weapon != none && !Impact.bIgnoreBaseDamage)
    {
        if (!PlainComponent(Weapon.BaseDamage) || !AddComponent(Weapon.BaseDamage, Offer))
            return false;
        Pierce = Weapon.BaseDamage.Pierce;
    }
    Pierce += Impact.EffectDamageValue.Pierce;
    RawLow = Offer.Low;
    RawHigh = Offer.High;
    return true;
}

/** One normal hit from the effect and its actual bound weapon, with
 * mitigation applied here, before summation across different enemies.
 */
private static function bool ReadDamage(X2AbilityTemplate Template, X2WeaponTemplate Weapon,
    float Armor, int UnitPierce, out ReplyOffer Offer)
{
    local X2Effect_ApplyWeaponDamage Impact;
    local int Pierce;

    Offer.Low = 0;
    Offer.High = 0;
    if (!BindImpact(Template.AbilityTargetEffects, Impact)
        || !BindImpact(Template.AbilityMultiTargetEffects, Impact) || Impact == none
        || !AddComponent(Impact.EffectDamageValue, Offer))
        return false;
    Pierce = Impact.EffectDamageValue.Pierce + UnitPierce;
    if (!Impact.bIgnoreBaseDamage && Weapon != none)
    {
        if (!AddComponent(Weapon.BaseDamage, Offer))
            return false;
        Pierce += Weapon.BaseDamage.Pierce;
    }
    if (Offer.High <= 0 || Offer.Low < 0 || Offer.High < Offer.Low)
        return false;
    if (Impact.bIgnoreArmor)
        Armor = 0.0;
    Offer.Low = int(class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(Offer.Low, Armor, Pierce, 1));
    Offer.High = int(class'APX_CombatPlanner'.static.PreviewDamageAfterArmor(Offer.High, Armor, Pierce, 1));
    return true;
}

/** Return a direct strike distance in tiles and a conservative outer
 * envelope. A cone can reach beyond its axis at a corner. Do not certify
 * an off-axis aim using only that outer radius.
 */
private static function bool ReadGeometry(XComGameState_Ability Ability, int StandardAP, out ReplyOffer Offer)
{
    local X2AbilityTemplate Template;
    local X2AbilityTarget_MovingMelee Moving;
    local X2AbilityTarget_Single SingleTarget;
    local X2AbilityMultiTarget_Cone Cone;
    local X2AbilityTarget_Cursor Cursor;
    local float OuterRange, CursorRange;

    Template = Ability.GetMyTemplate();
    Moving = X2AbilityTarget_MovingMelee(Template.AbilityTargetStyle);
    SingleTarget = X2AbilityTarget_Single(Template.AbilityTargetStyle);
    Cone = X2AbilityMultiTarget_Cone(Template.AbilityMultiTargetStyle);
    Cursor = X2AbilityTarget_Cursor(Template.AbilityTargetStyle);
    Offer.bMoving = Moving != none;
    Offer.MoveAP = Min(StandardAP - 1, StandardAP - Offer.AttackAP);
    if (Moving != none && Moving.Class == class'X2AbilityTarget_MovingMelee'
        && Template.AbilityMultiTargetStyle == none)
    {
        if (Moving.MovementRangeAdjustment < 0)
            return false;
        Offer.MoveAP = class'APX_MissionPlanner'.static.MeleeMovementActions(StandardAP,
            Offer.AttackAP, Moving.MovementRangeAdjustment, true);
        OuterRange = class'XComWorldData'.const.WORLD_Melee_Range_Meters
            * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER;
        Offer.RangeTiles = OuterRange / class'XComWorldData'.const.WORLD_StepSize;
    }
    else if (SingleTarget != none && SingleTarget.Class == class'X2AbilityTarget_Single'
        && SingleTarget.OnlyIncludeTargetsInsideWeaponRange && Template.AbilityMultiTargetStyle == none)
    {
        if (Ability.SourceWeapon.ObjectID <= 0)
            return false;
        OuterRange = SingleTarget.GetHitRange(Ability);
        Offer.RangeTiles = OuterRange / class'XComWorldData'.const.WORLD_StepSize;
    }
    else if (Cursor != none && Cursor.Class == class'X2AbilityTarget_Cursor'
        && !Cursor.bRestrictToWeaponRange && Cursor.FixedAbilityRange > 0
        && Cone != none && Cone.Class == class'X2AbilityMultiTarget_Cone')
    {
        OuterRange = Cone.GetHitRange(Ability);
        CursorRange = Cursor.GetCursorRangeMeters(Ability) * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER;
        Offer.RangeTiles = FMin(OuterRange, FMin(Cone.GetConeLength(Ability), CursorRange))
            / class'XComWorldData'.const.WORLD_StepSize;
    }
    else
        return false;
    Offer.Reach = OuterRange / class'XComWorldData'.const.WORLD_StepSize;
    return Offer.RangeTiles > 0.0;
}

/** Resolve one template without inspecting private AP, ammo or cooldowns.
 * Return -1 for incomplete evidence, 0 for an unaffordable attack, 1 for
 * a supported nominal attack. No position has been approved at this point.
 */
private static function int ReadOffer(XComGameState_Unit Enemy, XComGameState_Ability Ability,
    int HistoryIndex, float Armor, out ReplyOffer Offer)
{
    local X2AbilityTemplate Template;
    local X2WeaponTemplate Weapon;
    local int StandardAP, Status, Points;
    local float Mobility;

    Template = Ability.GetMyTemplate();
    StandardAP = class'X2CharacterTemplateManager'.default.StandardActionsPerTurn;
    if (StandardAP <= 0 || Template.AbilityCosts.Length == 0)
        return -1;
    if (Ability.SourceWeapon.ObjectID > 0)
    {
        Weapon = class'APX_FlankForecast'.static.SourceTemplate(Enemy, Ability, HistoryIndex);
        if (Weapon == none)
            return -1;
    }
    Status = class'APX_FlankForecast'.static.ReadCost(Template, Weapon, 0, Points);
    if (Status != 1)
        return Status;
    if (Points > StandardAP)
        return 0;
    Offer.AttackAP = Points;
    if (!ReadGeometry(Ability, StandardAP, Offer)
        || !ReadDamage(Template, Weapon, Armor, int(Enemy.GetCurrentStat(eStat_ArmorPiercing)), Offer))
        return -1;
    Mobility = Enemy.GetCurrentStat(eStat_Mobility) * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER
        / class'XComWorldData'.const.WORLD_StepSize;
    Offer.Reach = class'APX_MissionPlanner'.static.MeleeReachFromBudget(Mobility, Offer.MoveAP, Offer.Reach);
    return 1;
}

/** Collect player-triggered melee actions, including those on mixed kits.
 * Keep the ordinary movement action separate from integrated melee.
 */
private static function Gather(XComGameState_Unit Enemy, int HistoryIndex, out ReplySource Source)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local X2AbilityToHitCalc_StandardAim Aim;
    local int Points;

    Source.Enemy = Enemy;
    if (Enemy.Abilities.Length > 64 || Enemy.Abilities.Length == 0)
    {
        Source.bIncomplete = true;
        return;
    }
    foreach Enemy.Abilities(Ref)
    {
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Ability == none || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID || Ability.GetMyTemplate() == none)
        {
            Source.bIncomplete = true;
            continue;
        }
        if (Ability.bRemoved)
            continue;
        Template = Ability.GetMyTemplate();
        if (Template.AbilityTriggers.Length > 16)
        {
            Source.bIncomplete = true;
            continue;
        }
        if (!class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template))
            continue;
        if (Source.Walk == none && class'APX_FlankForecast'.static.SupportsPlainMove(Template)
            && class'APX_FlankForecast'.static.ReadCost(Template, none, 1, Points) == 1)
            Source.Walk = Ability;
        if (Template.Hostility != eHostility_Offensive)
            continue;
        Aim = X2AbilityToHitCalc_StandardAim(Template.AbilityToHitCalc);
        if (Aim == none || !Aim.bMeleeAttack || Aim.bReactionFire)
        {
            if (X2AbilityTarget_MovingMelee(Template.AbilityTargetStyle) != none)
                Source.bIncomplete = true;
            continue;
        }
        if (Source.Strikes.Find(Ability) != INDEX_NONE)
            continue;
        if (Source.Strikes.Length >= 8)
        {
            Source.bIncomplete = true;
            continue;
        }
        Source.Strikes.AddItem(Ability);
    }
    if (Source.Strikes.Length == 0 && Enemy.IsMeleeOnly())
        Source.bIncomplete = true;
    if (Source.Strikes.Length > 0)
        Source.Cache = class'APX_MissionPlanner'.static.PoisonApproachCache(Enemy);
}

/** Require a current cached route which avoids the projected victim's tile.
 * Cache size never grants AP. Integrated movement spends its own allowance.
 * A separate walk also needs a declared ordinary move and a remaining action.
 */
private static function bool CanApproach(const out ReplySource Source, const out ReplyOffer Offer,
    TTile FromTile, TTile Destination, out int Checks)
{
    local array<TTile> Path;
    local float Cost;
    local int StandardAP, MovePoints, Step;

    if (Source.Cache == none || Checks <= 0 || !Source.Cache.IsTileReachable(FromTile)
        || `XWORLD.AreOtherUnitsOnTile(FromTile, Source.Enemy)
        || `XWORLD.IsTileBlockedByUnitFlag(FromTile, Source.Enemy))
        return false;
    Cost = Source.Cache.GetPathCostToTile(FromTile);
    if (!(Cost > 0.0 && Cost <= Source.Enemy.GetCurrentStat(eStat_Mobility) * Offer.MoveAP))
        return false;
    if (!Offer.bMoving)
    {
        StandardAP = class'X2CharacterTemplateManager'.default.StandardActionsPerTurn;
        if (Source.Walk == none || class'APX_FlankForecast'.static.ReadMovementCost(
            Source.Enemy, Source.Walk, Cost, StandardAP, MovePoints) != 1
            || MovePoints <= 0 || MovePoints > Offer.MoveAP || MovePoints + Offer.AttackAP > StandardAP)
            return false;
    }
    Checks -= 1;
    if (!Source.Cache.BuildPathToTile(FromTile, Path) || Path.Length < 2 || Path.Length > 64
        || Path[0] != Source.Enemy.TileLocation || Path[Path.Length - 1] != FromTile)
        return false;
    for (Step = 1; Step < Path.Length; ++Step)
    {
        if (Path[Step] == Destination)
            return false;
    }
    return true;
}

/** Test the line from one hypothetical source, never moving a live unit.
 * Restrict cones to a direct aim along their axis. Moving attacks also
 * require the native spatial test for the actual pair of tiles.
 */
private static function bool StrikeFrom(XComGameState_Unit Soldier, const out ReplySource Source,
    const out ReplyOffer Offer, TTile FromTile, TTile Destination, out int Checks)
{
    local GameRulesCache_VisibilityInfo Visibility;

    if (FromTile == Destination || FromTile.Z != Destination.Z
        || class'APX_MissionPlanner'.static.TileDistance(FromTile, Destination) > Offer.RangeTiles
        || !class'APX_FullIntel'.static.CanPlanAtTile(Soldier, FromTile)
        || !`XWORLD.CanSeeTileToTile(FromTile, Destination, Visibility)
        || !Visibility.bVisibleDefaultToDefault)
        return false;
    if (Offer.bMoving && (Source.Cache == none
        || !class'X2AbilityTarget_MovingMelee'.static.IsValidAttackTile(
            Source.Enemy, FromTile, Destination, Source.Cache)))
        return false;
    return FromTile == Source.Enemy.TileLocation
        || CanApproach(Source, Offer, FromTile, Destination, Checks);
}

/** Probe the rounded point along the axis and its eight neighbors.
 * Return 1 for a route plus ray or -1 when samples are inconclusive.
 * The caller checks height, destination and positive distance first.
 */
private static function int SampleApproach(XComGameState_Unit Soldier, const out ReplySource Source,
    const out ReplyOffer Offer, TTile Destination, float Distance, out int Checks)
{
    local TTile Origin, Anchor, Candidate;
    local float Fraction;
    local int Index;

    Origin = Source.Enemy.TileLocation;
    if (Offer.MoveAP <= 0 || Source.Cache == none || Checks <= 0)
        return -1;
    Fraction = FMin(1.0, Offer.RangeTiles / Distance);
    Anchor = Destination;
    Anchor.X += int(float(Origin.X - Destination.X) * Fraction);
    Anchor.Y += int(float(Origin.Y - Destination.Y) * Fraction);
    if (Anchor != Origin && StrikeFrom(Soldier, Source, Offer, Anchor, Destination, Checks))
        return 1;
    for (Index = 0; Index < 9; ++Index)
    {
        Candidate = Anchor;
        Candidate.X += (Index % 3) - 1;
        Candidate.Y += (Index / 3) - 1;
        if (Candidate != Anchor && Candidate != Origin && Checks > 0
            && StrikeFrom(Soldier, Source, Offer, Candidate, Destination, Checks))
            return 1;
    }
    return -1;
}

/** For the last soldier return 1 for either evidenced position, 0 outside
 * the ordinary envelope and -1 for an unresolved approach.
 */
private static function int Approach(XComGameState_Unit Soldier, const out ReplySource Source,
    const out ReplyOffer Offer, TTile Destination, out int Checks)
{
    local TTile Origin;
    local float Distance;

    Origin = Source.Enemy.TileLocation;
    Distance = class'APX_MissionPlanner'.static.TileDistance(Origin, Destination);
    if (Distance <= 0.0 || Origin.Z != Destination.Z
        || !class'APX_FullIntel'.static.CanPlanAtTile(Soldier, Destination))
        return -1;
    if (Distance > Offer.Reach)
        return 0;
    if (StrikeFrom(Soldier, Source, Offer, Origin, Destination, Checks))
        return 1;
    return SampleApproach(Soldier, Source, Offer, Destination, Distance, Checks);
}

/** Check the native cone from the actual source, including collisions.
 * A failed axial aim says nothing about alternative orientations.
 */
private static function bool CoversTile(X2AbilityMultiTarget_Cone Cone,
    XComGameState_Ability Ability, TTile Destination)
{
    local array<TTile> Tiles;
    local array<TTile> Blocked;
    local TTile Cell;

    Cone.GetCollisionValidTilesForLocation(Ability, `XWORLD.GetPositionFromTileCoordinates(Destination), Tiles, Blocked);
    if (Tiles.Length > 256 || Blocked.Length > 256)
        return false;
    foreach Blocked(Cell)
    {
        if (Cell == Destination)
            return false;
    }
    foreach Tiles(Cell)
    {
        if (Cell == Destination)
            return true;
    }
    return false;
}

/** Classify a supported one-point cursor cone for one visible enemy.
 * 1 = in place, 2 = sampled approach, 0 = beyond the outer reach, -1 = unknown.
 * The axis is shorter than the outer radius. Never project the native cone
 * from a fictitious origin or treat a failed path sample as safety.
 */
static function int ConePosition(XComGameState_Unit Soldier, XComGameState_Unit Enemy,
    XComGameState_Ability Ability, int HistoryIndex, TTile Destination, float Reach, float OuterTiles, int MoveAP)
{
    local ReplySource Source;
    local ReplyOffer Offer;
    local X2AbilityMultiTarget_Cone Cone;
    local X2AbilityTarget_Cursor Cursor;
    local float Distance, Diameter;
    local int Checks;

    Distance = class'APX_MissionPlanner'.static.TileDistance(Enemy.TileLocation, Destination);
    Cone = X2AbilityMultiTarget_Cone(Ability.GetMyTemplate().AbilityMultiTargetStyle);
    Cursor = X2AbilityTarget_Cursor(Ability.GetMyTemplate().AbilityTargetStyle);
    if (Cone == none || Cone.Class != class'X2AbilityMultiTarget_Cone'
        || Cursor == none || Cursor.Class != class'X2AbilityTarget_Cursor' || Cursor.bRestrictToWeaponRange
        || Enemy.TileLocation.Z != Destination.Z || !(Distance > 0.0 && Reach >= OuterTiles && OuterTiles > 0.0)
        || !class'APX_FullIntel'.static.CanPlanAtTile(Soldier, Destination))
        return -1;
    // Both fixed cursor and cone factory use world units. The outer
    // radius and AP allowance already came from GetMeleeThreatReach.
    Diameter = Cone.GetConeEndDiameter(Ability) / class'XComWorldData'.const.WORLD_StepSize;
    Offer.RangeTiles = FMin(float(Cursor.FixedAbilityRange), Cone.GetConeLength(Ability))
        / class'XComWorldData'.const.WORLD_StepSize;
    Offer.AttackAP = 1;
    Offer.MoveAP = MoveAP;
    Offer.bMoving = false;
    if (!(Diameter > 0.0 && Diameter <= 16.0 && OuterTiles <= 16.0 && Diameter <= 2.0 * OuterTiles
        && Offer.RangeTiles > 0.0 && Offer.RangeTiles <= OuterTiles)
        || MoveAP != class'X2CharacterTemplateManager'.default.StandardActionsPerTurn - 1)
        return -1;
    if (Distance > Reach)
        return 0;
    Source.Enemy = Enemy;
    Checks = 4;
    if (StrikeFrom(Soldier, Source, Offer, Enemy.TileLocation, Destination, Checks)
        && CoversTile(Cone, Ability, Destination))
        return 1;
    if (MoveAP <= 0)
        return -1;
    Gather(Enemy, HistoryIndex, Source);
    if (Source.bIncomplete || Source.Walk == none || Source.Strikes.Find(Ability) == INDEX_NONE
        || SampleApproach(Soldier, Source, Offer, Destination, Distance, Checks) != 1)
        return -1;
    return 2;
}

/** Read one enemy's alternative hits. The lower and upper ends are the
 * extrema across supported choices, never a sum of mutually exclusive
 * actions. Four cached path builds per enemy and destination at most.
 */
private static function AssessTile(XComGameState_Unit Soldier, const out ReplySource Source,
    int HistoryIndex, TTile Destination, float Armor, out ReplyBand Result)
{
    local XComGameState_Ability Ability;
    local ReplyOffer Offer;
    local int Status, Checks;

    Checks = 4;
    if (Source.bIncomplete)
        Result.Missing = 1;
    foreach Source.Strikes(Ability)
    {
        Status = ReadOffer(Source.Enemy, Ability, HistoryIndex, Armor, Offer);
        if (Status == 1)
            Status = Approach(Soldier, Source, Offer, Destination, Checks);
        if (Status < 0)
            Result.Missing = 1;
        if (Status != 1)
            continue;
        if (Result.Hits == 0 || Offer.Low < Result.Low)
            Result.Low = Offer.Low;
        Result.High = Max(Result.High, Offer.High);
        Result.Hits = 1;
    }
}

/** Merge independently assessed enemies after per-hit armor. Missing
 * evidence survives even when another enemy has a verified approach.
 */
private static function AddBand(out ReplyBand Total, const out ReplyBand Part)
{
    Total.Low += Part.Low;
    Total.High += Part.High;
    Total.Hits += Part.Hits;
    Total.Missing += Part.Missing;
}

/** Keep target and peers separate, so killing the target can remove its
 * uncertainty as well as its damage without discounting any peer.
 */
private function ObserveEnemy(XComGameState_Unit Soldier, XComGameState_Unit Enemy, int EnemyID,
    TTile MoveTile, TTile StrikeTile, float Armor)
{
    local ReplySource Source;
    local ReplyBand AtMove, AtStrike, AtOrigin;

    if (Enemy == none || Enemy.GetMyTemplate() == none || Enemy.UnitSize != 1)
    {
        AtMove.Missing = 1;
        AtStrike.Missing = 1;
        AtOrigin.Missing = 1;
    }
    else
    {
        Gather(Enemy, Frame, Source);
        if (!bNoRetreat)
            AssessTile(Soldier, Source, Frame, MoveTile, Armor, AtMove);
        AssessTile(Soldier, Source, Frame, StrikeTile, Armor, AtStrike);
        if (bReadOrigin)
            AssessTile(Soldier, Source, Frame, Soldier.TileLocation, Armor, AtOrigin);
    }
    if (!bNoRetreat)
        AddBand(MoveBand, AtMove);
    if (bReadOrigin)
    {
        AddBand(OriginBand, AtOrigin);
        if (EnemyID != TargetID)
            AddBand(OriginOthers, AtOrigin);
    }
    AddBand(StrikeBand, AtStrike);
    if (EnemyID == TargetID)
        AddBand(TargetBand, AtStrike);
    else
        AddBand(OtherBand, AtStrike);
}

/** Use only the controller's current visible list. The owner allocates a
 * fresh object for this comparison and discards results on a stale epoch.
 */
function bool Evaluate(XComGameState_Unit Soldier, int HistoryIndex,
    const out array<StateObjectReference> VisibleEnemies, TTile MoveTile, TTile StrikeTile,
    int SelectedTarget, float Health)
{
    local array<int> Seen;
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local float Armor;

    if (Soldier == none || `XCOMHISTORY == none || `XWORLD == none
        || HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex() || Health <= 0.0
        || VisibleEnemies.Length == 0 || VisibleEnemies.Length > 8 || SoldierID > 0)
        return false;
    SoldierID = Soldier.ObjectID;
    Frame = HistoryIndex;
    TargetID = SelectedTarget;
    EffectiveHealth = Health;
    Armor = int(Soldier.GetArmorMitigationForUnitFlag());
    foreach VisibleEnemies(Ref)
    {
        if (Seen.Find(Ref.ObjectID) != INDEX_NONE)
            continue;
        Seen.AddItem(Ref.ObjectID);
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(
            Ref.ObjectID, eReturnType_Reference, HistoryIndex));
        if (Enemy != none && Enemy.GetMyTemplate() != none && (Enemy.bRemovedFromPlay
            || !class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, VisibleEnemies)))
            continue;
        ObserveEnemy(Soldier, Enemy, Ref.ObjectID, MoveTile, StrikeTile, Armor);
    }
    return Frame == `XCOMHISTORY.GetCurrentHistoryIndex();
}

/** -1 incomplete, 0 below HP plus shield, 1 possible lethal total, 2 even
 * the low total reaches the threshold, conditional on all hits landing.
 */
private function int Threat(const out ReplyBand Band)
{
    if (Band.Missing > 0)
        return -1;
    if (Band.High < EffectiveHealth)
        return 0;
    if (Band.Low < EffectiveHealth)
        return 1;
    return 2;
}

/** Return the surviving attackers' threshold status only when retreat
 * strictly improves on every evidenced total and stays below HP plus shield.
 * 1 means only part of the range is lethal, 2 includes its lower bound.
 * Zero withholds the recommendation, including when evidence is incomplete.
 * The owner has already evaluated both tiles for this decision.
 */
function int RetreatAdvantage()
{
    if (bNoRetreat || OtherBand.Hits < 2 || StrikeBand.Missing > 0 || Threat(MoveBand) != 0
        || MoveBand.High >= OtherBand.Low)
        return 0;
    return Max(0, Threat(OtherBand));
}

/** Require separated ranges even against the best case for the strike.
 * A shot below nominal certainty must survive the target's reply too.
 * Incomplete evidence at either attack tile cannot justify a switch.
 */
function bool StandingAdvantage(float Finish)
{
    if (!bReadOrigin || OriginBand.Missing > 0 || StrikeBand.Missing > 0
        || OtherBand.Hits < 2 || Threat(OtherBand) <= 0)
        return false;
    if (Finish < 1.0)
        return Threat(OriginBand) == 0 && OriginBand.High < OtherBand.Low;
    return Threat(OriginOthers) == 0 && OriginOthers.High < OtherBand.Low;
}

/** Low, high, distinct hitters, unresolved attackers and threshold status. */
private function string DescribeBand(const out ReplyBand Band)
{
    return Band.Low $ "," $ Band.High $ "," $ Band.Hits $ "," $ Band.Missing $ "," $ Threat(Band);
}

/** A separate short row in the same deferred decision avoids truncating
 * existing last_soldier fields. The target column is the selected foe alone.
 */
function string Describe()
{
    local string MoveDetail, OriginDetail;

    MoveDetail = "unavailable";
    if (!bNoRetreat)
        MoveDetail = DescribeBand(MoveBand);
    if (bReadOrigin)
        OriginDetail = " origin=" $ DescribeBand(OriginBand) @ "origin_after_kill=" $ DescribeBand(OriginOthers);
    return "unit=" $ SoldierID @ "target=" $ TargetID @ "history=" $ Frame
        @ "health=" $ EffectiveHealth @ "move=" $ MoveDetail
        @ "strike=" $ DescribeBand(StrikeBand) @ "after_kill=" $ DescribeBand(OtherBand)
        @ "target_only=" $ DescribeBand(TargetBand) $ OriginDetail @ "enemy_readiness=unknown";
}
