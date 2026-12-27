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
    var float APValue;
    var bool bRead;
};

var private APX_PullGeometry Snapshot;
var private XComGameState_Unit Shooter;
var private array<ShotPair> Pairs;
var private int HistoryIndex, Selected, Blocked, Filtered, Invalid, Projected;
var private bool bStale, bPartial, bLimited;
// Final inputs to the already priced route. An empty basis means no completed comparison.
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
