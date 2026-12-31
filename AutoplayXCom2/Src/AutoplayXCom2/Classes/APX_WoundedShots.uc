/** Compare a wounded shooter's current AP-qualified offers with the existing
 * remote forecasts for one destination. This object cannot submit a shot.
 */
class APX_WoundedShots extends Object
    dependson(X2GameRuleset);

/** One native offer from the AP scan. Slot indexes its own ability's targets. */
struct ShotPair
{
    var XComGameState_Ability Ability;
    var XComGameState_Item Weapon;
    var XComGameState_Unit Target;
    var int Slot;
    var AvailableTarget NativeTarget;
    var float APValue;
    var bool bRead;
};

var private APX_PullGeometry Snapshot;
var private XComGameState_Unit Shooter;
var private array<ShotPair> Pairs;
var private int HistoryIndex, Selected, Blocked, Filtered, Invalid, Projected;
var private bool bStale, bPartial, bLimited;
// Final inputs to the already priced route. An empty basis means no completed comparison.
// Only the highest current single-target rifle offer lost to a second move.
var XComGameState_Unit LostTarget;
var string Basis;
var float CurrentValue, LineValue, PriceCredit;

/** Pin the exact decision frame and map before reading AP-qualified pairs. */
function Begin(XComGameState_Unit Soldier, const out GameRulesCache_Unit Cache)
{
    Shooter = Soldier;
    Selected = INDEX_NONE;
    HistoryIndex = Cache.LastUpdateHistoryIndex;
    Snapshot = class'APX_PullGeometry'.static.Open(HistoryIndex);
    CheckCache(Cache);
}

/** Require both existing cache reads to refer to the current local shooter. */
function CheckCache(const out GameRulesCache_Unit Cache)
{
    if (Cache.UnitObjectRef.ObjectID != Shooter.ObjectID || Cache.LastUpdateHistoryIndex != HistoryIndex)
        bStale = true;
    if (Cache.AvailableActions.Length > 64)
        bLimited = true;
}

/** Never combine observations across a reload, player switch or map rebuild. */
function bool Current(XComGameState_Unit Soldier, int FrameIndex)
{
    return !bStale && FrameIndex == HistoryIndex && Soldier == Shooter
        && Snapshot != none && Snapshot.Owns(Soldier)
        && `TACTICALRULES.GetCachedUnitActionPlayerRef().ObjectID == Soldier.GetAssociatedPlayerID();
}

/** Retain only the positive options that contributed to the AP comparison.
 * An omitted pair can never count as a confirmed loss of a firing line.
 */
function Note(XComGameState_Ability Ability, XComGameState_Unit Target, int Slot,
    float Value, const out AvailableAction Candidate)
{
    local ShotPair Pair;

    if (Candidate.AvailableTargets.Length > 8 || Pairs.Length >= 16)
        bLimited = true;
    if (Pairs.Length >= 16 || bStale)
        return;
    Pair.Ability = Ability;
    Pair.Target = Target;
    Pair.Weapon = Ability.GetSourceWeapon();
    Pair.Slot = Slot;
    Pair.APValue = Value;
    Pair.NativeTarget = Candidate.AvailableTargets[Slot];
    if (Ability.bRemoved || Ability.ObjectID != Candidate.AbilityObjectRef.ObjectID
        || Target.ObjectID != Candidate.AvailableTargets[Slot].PrimaryTarget.ObjectID
        || Pair.Weapon == none || Pair.Weapon.ObjectID <= 0
        || Pair.Weapon.OwnerStateObject.ObjectID != Shooter.ObjectID)
    {
        bPartial = true;
        return;
    }
    Pairs.AddItem(Pair);
}

/** Match a forecast to one unconsumed offer from the same cache, including
 * its installed weapon instance. Never associate by score or target alone.
 */
function int Match(XComGameState_Ability Ability, XComGameState_Item Weapon,
    XComGameState_Unit Target, int Slot)
{
    local int Index;

    for (Index = 0; Index < Pairs.Length; ++Index)
    {
        if (!Pairs[Index].bRead && Pairs[Index].Ability == Ability && Pairs[Index].Weapon == Weapon
            && Pairs[Index].Target == Target && Pairs[Index].Slot == Slot)
        {
            Pairs[Index].bRead = true;
            return Index;
        }
    }
    bPartial = true;
    return INDEX_NONE;
}

/** An unresolved ability, weapon or target cannot prove an absent shot. */
function MarkPartial()
{
    bPartial = true;
}

/** The bounded forecast collector stops here, even if the cache has more rows. */
function MarkLimit()
{
    bLimited = true;
}

/** Record one remote observation. A missing relationship leaves a gap. */
function Observe(int Index, string Gate, bool bBest)
{
    if (Gate == "blocked")
        ++Blocked;
    else if (Gate == "filtered")
        ++Filtered;
    else if (Gate == "invalid_target")
        ++Invalid;
    else if (Gate == "projected")
    {
        ++Projected;
        if (bBest)
            Selected = Index;
    }
    else
        bPartial = true;
}

/** A zero is justified only by a complete set of negative observations. */
function string Coverage()
{
    if (bLimited)
        return "limited";
    if (bPartial || Pairs.Length != Blocked + Filtered + Invalid + Projected)
        return "partial";
    if (Pairs.Length == 0)
        return "empty";
    return "complete";
}

/** Disambiguate zero versus the existing negative unknown sentinel. */
function bool AllExcluded()
{
    return Coverage() == "complete" && Projected == 0;
}

/** Report the same endpoint, frame, pair and AP value that were compared. */
function string Describe(TTile Destination, float Credit)
{
    local string Detail;
    local ShotPair Pair;

    Detail = "shot_history=" $ HistoryIndex @ "shot_x=" $ Destination.X @ "shot_y=" $ Destination.Y
        @ "shot_z=" $ Destination.Z @ "shot_coverage=" $ Coverage() @ "shot_pairs=" $ Pairs.Length
        @ "shot_blocked=" $ Blocked @ "shot_filtered=" $ Filtered @ "shot_invalid=" $ Invalid
        @ "shot_projected=" $ Projected @ "shot_credit=" $ Credit;
    if (Selected == INDEX_NONE)
        return Detail;
    Pair = Pairs[Selected];
    return Detail @ "paired_ability=" $ Pair.Ability.ObjectID @ "paired_weapon=" $ Pair.Weapon.ObjectID
        @ "paired_target=" $ Pair.Target.ObjectID @ "paired_slot=" $ Pair.Slot @ "paired_ap=" $ Pair.APValue;
}

/** Compare the best affordable shot with supported destination lanes. An unknown
 * lane can still be worth its current price. Never assume a future attack.
 */
static function float SupportLoss(float AfterAP, float Possible, float Relief, bool bStockControl)
{
    local float Lost;

    Lost = FMax(0.0, AfterAP - FMax(0.0, Possible));
    if (Lost <= 0.0)
        return 0.0;
    // Keep an escape competitive even when a current shot is expensive.
    if (bStockControl && Possible <= 0.0)
        Lost += 4.0;
    return FMin(Lost, 16.0 + FMax(0.0, 8.0 - Relief * 0.1));
}

/** Read the same weapon and visible target as the AP scan. For an ordinary
 * rifle without Squadsight, check native sight distance in world units too.
 * Remote LOS alone does not grant a target to the player.
 */
private function int RemoteLane(ShotPair Pair, TTile Destination)
{
    local float Radius;
    local vector Delta;

    if (Pair.Ability.GetSourceWeapon() != Pair.Weapon || Pair.Ability.bRemoved
        || Pair.Target.bRemoved || !Pair.Target.IsAlive() || `XWORLD == none
        || `XCOMHISTORY.GetGameStateForObjectID(Pair.Target.ObjectID) != Pair.Target)
        return -1;
    if (Pair.Ability.GetMyTemplateName() == 'StandardShot'
        && Shooter.FindAbility('Squadsight').ObjectID <= 0
        && class'APX_RepositionPlanner'.static.SupportsForecast(Pair.Ability))
    {
        Radius = Shooter.GetCurrentStat(eStat_SightRadius)
            * class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER;
        Delta = `XWORLD.GetPositionFromTileCoordinates(Destination)
            - `XWORLD.GetPositionFromTileCoordinates(Pair.Target.TileLocation);
        if (Radius > 0.0 && VSize(Delta) > Radius + class'XComWorldData'.const.WORLD_StepSize)
            return 0;
    }
    return class'APX_RepositionPlanner'.static.PoisonExitShotLane(Shooter, Destination, Pair.Ability, Pair.Target);
}

/** Price at most sixteen actual slots once, after the full path passed the
 * movement gates. Missing evidence preserves the AP estimate. Costs and the
 * small escape preference affect ranking only, never order eligibility.
 */
function float PriceSupport(XComGameState_Unit Soldier, TTile Destination, float BaseScore,
    float AfterAP, float BeforeRisk, float AfterRisk, out string Detail)
{
    local ShotPair Pair;
    local int Lane, Excluded, Unknown;
    local bool bControl;
    local float Possible, Loss, Escape;

    Detail = "";
    if (bPartial || bLimited || Pairs.Length == 0 || !Current(Soldier, HistoryIndex))
        return BaseScore;
    foreach Pairs(Pair)
    {
        Lane = RemoteLane(Pair, Destination);
        if (Lane != 0)
        {
            Possible = FMax(Possible, Pair.APValue);
            if (Lane < 0)
                ++Unknown;
        }
        else
        {
            ++Excluded;
            if (Pair.Target.FindAbility(class'X2Ability_Viper'.default.BindAbilityName).ObjectID > 0
                && class'APX_RepositionPlanner'.static.ReadNominalMissDamage(
                    Pair.Ability.GetMyTemplate(), Pair.Weapon, Pair.Target) >= 1.0)
                bControl = true;
        }
    }
    Loss = SupportLoss(AfterAP, Possible, BeforeRisk - AfterRisk, bControl);
    if (Pairs.Length == 1 && BeforeRisk - AfterRisk > 40.0)
        Escape = class'APX_LastSoldier'.static.BindEscapeValue(Soldier, Pairs[0].Ability,
            Pairs[0].Target, Pairs[0].NativeTarget, Destination, BeforeRisk, AfterRisk);
    if (!Current(Soldier, HistoryIndex))
        return BaseScore;
    // A turn-ending pistol that cannot kill the binder is a poor reason
    // to stay within reach. Other targets or spare AP disable this relief.
    if (Escape > 0.0)
        Loss = FMin(Loss, Escape * 0.5);
    Detail = "support_line=" $ Soldier.ObjectID @ "history=" $ HistoryIndex
        @ "slots=" $ Pairs.Length @ "excluded=" $ Excluded @ "unknown=" $ Unknown
        @ "after_ap=" $ AfterAP @ "possible=" $ Possible @ "loss=" $ Loss
        @ "stock_control=" $ bControl @ "bind_escape=" $ Escape
        @ "dest=" $ Destination.X $ "," $ Destination.Y $ "," $ Destination.Z;
    return class'APX_MissionPlanner'.static.ApplyConstructiveSoftPenalty(BaseScore, Loss) + Escape;
}
