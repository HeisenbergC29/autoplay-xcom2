/** One decision view of aimed displacement for visible Aid contacts or known movement threats.
 * Use declarations, geometry and conditional hit previews. No ability activation,
 * hidden orders or temporary edits to game history are needed.
 */
class APX_AidExposure extends Object
    dependson(X2GameRuleset);

/** One installed aimed pull. Distances use SDK world units. BindID is nonzero
 * only for an installed, same-target follow-up with sustained control.
 */
struct PullLane
{
    var int EnemyID, AbilityID, FollowupID, BindID, TargetMask;
    var name ChainGate;
    var float Minimum, Maximum, BindRange;
    var int ShooterMode, BindMask;
    var bool bVisibleEffect;
};

var private array<PullLane> Lanes;
var private array<int> PullOnly;
var privatewrite int Defense;
var privatewrite int DecisionIndex;
var int PullID, BindID;
var float Bonus, GunValue;
// Last Aid risk before applying the verified control minimum. Copied per recipient.
var privatewrite float OrdinaryRisk;
var name LandingGate;
var private APX_PullGeometry Geometry;
var private APX_BindImpact Impact;
var private APX_PairedControl Paired;
var private array<APX_PullApproach> Approaches;
var private string LastImpact, LastApproach;

/** Store only the strongest lane per position. Keep the unadjusted risk for review. */
struct PullPosition
{
    var TTile Tile;
    var int EnemyID, AbilityID, LinkID;
    var name SightGate, Landing, ChainGate, FutureLanding;
    // A witnessed Bind can be weaker than a different uncertain control floor.
    var int BindSource;
    var float FloorValue, Ordinary, PairCost;
    var string ImpactDetail, ApproachDetail;
};

var private array<PullPosition> Positions;
var private name LastSight, LastLanding, LastFuture;
var private bool bIncomplete;
var private int MoverID, RejectedIndex;
var array<int> ComparedMovers;

// Valid only after PriceRetreat succeeds in this decision.
var privatewrite int RetreatMoverID, RetreatBindSource;
var privatewrite float RetreatBefore, RetreatAfter;
var privatewrite string RetreatDetail;

/** Detect exact primary effects for which a miss prevents displacement.
 * Ignore custom chance functions instead of executing them in the planner.
 */
static function bool HitDependentPull(X2AbilityTemplate Template)
{
    local X2Effect Effect;

    if (Template.AbilityTargetEffects.Length > 32)
        return false;
    foreach Template.AbilityTargetEffects(Effect)
    {
        if (Effect != none && Effect.Class == class'X2Effect_GetOverHere')
            return Effect.bApplyOnHit && !Effect.bApplyOnMiss && Effect.ApplyChanceFn == none
                && (Effect.ApplyChance == 0 || Effect.ApplyChance == 100);
    }
    return false;
}

/** Collect primary aimed pull IDs before running the detailed reader. If an
 * ordinary aimed attack or unclassified roll coexists, keep its baseline
 * exposure even when this particular pull is out of range.
 */
static function bool CollectPulls(XComGameState_Unit Enemy, out array<int> Candidates)
{
    local StateObjectReference Ref;
    local XComGameState_Ability Ability;
    local X2AbilityTemplate Template;
    local int Mode;
    local bool bOther;

    Candidates.Length = 0;
    if (Enemy.Abilities.Length > 128)
        return false;
    foreach Enemy.Abilities(Ref)
    {
        Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Ability == none || Ability.bRemoved || Ability.OwnerStateObject.ObjectID != Enemy.ObjectID)
        {
            bOther = true;
            continue;
        }
        Template = Ability.GetMyTemplate();
        Mode = class'APX_AidTiming'.static.AimMode(Template);
        if (Mode == 0)
            continue;
        if (Mode == 1 && HitDependentPull(Template))
            Candidates.AddItem(Ref.ObjectID);
        else
            bOther = true;
    }
    return !bOther && Candidates.Length > 0;
}

/** Require a verified on-hit single target with loaded range bounds.
 * Unknown weapon gates and unmodeled target predicates receive no bonus.
 */
static function bool Supported(int Start, const out array<float> Values, const out array<int> Status)
{
    if (Start < 0 || Start + class'APX_UnitStats'.const.PullFactCount > Status.Length
        || Values.Length != Status.Length)
        return false;
    return Status[Start + class'APX_UnitStats'.const.PullEffect] == 1
        && Status[Start + class'APX_UnitStats'.const.PullOnHit] == 1
        && Values[Start + class'APX_UnitStats'.const.PullOnHit] == 1.0
        && Status[Start + class'APX_UnitStats'.const.PullSingleTarget] == 1
        && Status[Start + class'APX_UnitStats'.const.PullWeaponRangeGate] == 1
        && Values[Start + class'APX_UnitStats'.const.PullWeaponRangeGate] == 0.0
        && Status[Start + class'APX_UnitStats'.const.PullTargetUnmodeled] == 1
        && Values[Start + class'APX_UnitStats'.const.PullTargetUnmodeled] == 0.0
        && Status[Start + class'APX_UnitStats'.const.PullTargetFlags] == 1
        && Status[Start + class'APX_UnitStats'.const.PullMinRange] == 1
        && Status[Start + class'APX_UnitStats'.const.PullMaxRange] == 1
        && Values[Start + class'APX_UnitStats'.const.PullMaxRange] > 0.0;
}

/** Reject ambiguous visibility declarations. The shooter predicate and the
 * fallback flag on the displacement effect are independent SDK checks.
 */
private static function int NeighborMode(int Start, const out array<float> Values, const out array<int> Status)
{
    if (Status[Start + class'APX_UnitStats'.const.PullVisibilityFlags] != 1
        || Values[Start + class'APX_UnitStats'.const.PullVisibilityFlags] != class'APX_UnitStats'.const.PullVisibilityGameplay
        || Status[Start + class'APX_UnitStats'.const.PullVisibleLanding] != 1)
        return -1;
    if (Status[Start + class'APX_UnitStats'.const.PullNeighbor] == 2)
        return 0;
    if (Status[Start + class'APX_UnitStats'.const.PullNeighbor] != 1
        || Status[Start + class'APX_UnitStats'.const.PullNeighborVisible] != 1)
        return -1;
    return 1 + int(Values[Start + class'APX_UnitStats'.const.PullNeighborVisible]);
}

/** A control declaration does not prove its range. Support the stock visibility
 * and cover predicates only. Distances are loaded from the follow-up itself.
 */
private static function float FollowupRange(int Start, const out array<float> Values, const out array<int> Status)
{
    local int Expected;

    Expected = class'APX_UnitStats'.const.PullVisibilityGameplay
        | class'APX_UnitStats'.const.PullVisibilityCannotPeek | class'APX_UnitStats'.const.PullVisibilityNoHighCover;
    if (Start < 0 || Start + class'APX_UnitStats'.const.PullFactCount > Status.Length
        || Status[Start + class'APX_UnitStats'.const.PullWeaponRangeGate] != 1
        || Values[Start + class'APX_UnitStats'.const.PullWeaponRangeGate] != 0.0
        || Status[Start + class'APX_UnitStats'.const.PullVisibilityFlags] != 1
        || Values[Start + class'APX_UnitStats'.const.PullVisibilityFlags] != Expected
        || Status[Start + class'APX_UnitStats'.const.PullTargetUnmodeled] != 1
        || Values[Start + class'APX_UnitStats'.const.PullTargetUnmodeled] != 0.0
        || Status[Start + class'APX_UnitStats'.const.PullTargetFlags] != 1
        || Status[Start + class'APX_UnitStats'.const.PullMinRange] != 2
        || Status[Start + class'APX_UnitStats'.const.PullMaxRange] != 1
        || Values[Start + class'APX_UnitStats'.const.PullMaxRange] <= 0.0)
        return -1.0;
    return Values[Start + class'APX_UnitStats'.const.PullMaxRange];
}

/** Resolve installed chains once per source, never once per tile.
 * Incomplete facts preserve ordinary risk. Overflow cancels special scoring.
 */
function bool AddEnemy(XComGameState_Unit Observer, XComGameState_Unit Enemy, int HistoryIndex)
{
    local array<int> Candidates, IDs, Followups, Status;
    local array<name> Names;
    local array<name> ChainGates;
    local array<float> Values;
    local int ID, Row, Start, Before, Linked;
    local bool bOnly;
    local PullLane Lane;

    bOnly = CollectPulls(Enemy, Candidates);
    if (Candidates.Length == 0)
        return true;
    if (!class'APX_UnitStats'.static.ReadUnitPullFacts(`XCOMHISTORY, HistoryIndex,
        Observer.ObjectID, Enemy.ObjectID, IDs, Names, Followups, Values, Status, ChainGates)
        || IDs.Length != Followups.Length || IDs.Length != ChainGates.Length
        || Values.Length != IDs.Length * class'APX_UnitStats'.const.PullFactCount)
        return true;
    Before = Lanes.Length;
    foreach Candidates(ID)
    {
        Row = IDs.Find(ID);
        Start = Row * class'APX_UnitStats'.const.PullFactCount;
        if (!Supported(Start, Values, Status))
            continue;
        if (Lanes.Length >= 32)
            return false;
        Lane.EnemyID = Enemy.ObjectID;
        Lane.AbilityID = ID;
        Lane.Minimum = Values[Start + class'APX_UnitStats'.const.PullMinRange];
        Lane.Maximum = Values[Start + class'APX_UnitStats'.const.PullMaxRange];
        Lane.TargetMask = int(Values[Start + class'APX_UnitStats'.const.PullTargetFlags]);
        Lane.ChainGate = ChainGates[Row];
        Lane.FollowupID = Followups[Row];
        Lane.ShooterMode = NeighborMode(Start, Values, Status);
        Lane.bVisibleEffect = Values[Start + class'APX_UnitStats'.const.PullVisibleLanding] > 0.0;
        Lane.BindID = 0;
        Lane.BindRange = 0.0;
        Lane.BindMask = 0;
        if (Lane.ChainGate == 'declared' && Lane.FollowupID > 0
            && Status[Start + class'APX_UnitStats'.const.PullChainedControl] == 1)
        {
            Lane.BindID = Lane.FollowupID;
            Linked = IDs.Find(Lane.BindID) * class'APX_UnitStats'.const.PullFactCount;
            Lane.BindRange = FollowupRange(Linked, Values, Status);
            if (Lane.BindRange > 0.0)
                Lane.BindMask = int(Values[Linked + class'APX_UnitStats'.const.PullTargetFlags]);
        }
        Lanes.AddItem(Lane);
    }
    if (bOnly && Lanes.Length - Before == Candidates.Length)
        PullOnly.AddItem(Enemy.ObjectID);
    return true;
}

/** Capture the supported subset of already visible contacts for one cast.
 * Missing, stale or oversized evidence falls back to ordinary Aid scoring.
 */
static function APX_AidExposure Capture(XComGameState_Unit Observer, XComGameState_Ability Ability,
    const out array<StateObjectReference> Contacts, optional APX_AidExposure SharedPulls)
{
    local APX_AidExposure View;
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local int HistoryIndex, BonusPoints;

    if (Observer == none || Ability == none || `XCOMHISTORY == none || `XWORLD == none
        || Contacts.Length == 0 || Contacts.Length > 16 || Observer.HasSoldierAbility('ThreatAssessment'))
        return none;
    BonusPoints = class'APX_AidTiming'.static.InstalledDefense(Ability);
    if (BonusPoints <= 0)
        return none;
    HistoryIndex = `XCOMHISTORY.GetCurrentHistoryIndex();
    View = new class'APX_AidExposure';
    if (SharedPulls != none)
    {
        if (SharedPulls.DecisionIndex != HistoryIndex || !SharedPulls.Geometry.Owns(Observer))
            return none;
        View.Defense = BonusPoints;
        View.DecisionIndex = HistoryIndex;
        View.Geometry = SharedPulls.Geometry;
        View.Lanes = SharedPulls.Lanes;
        View.PullOnly = SharedPulls.PullOnly;
        foreach Contacts(Ref)
        {
            if (View.Lanes.Find('EnemyID', Ref.ObjectID) != INDEX_NONE)
                return View;
        }
        return none;
    }
    View.Geometry = class'APX_PullGeometry'.static.Open(HistoryIndex);
    if (View.Geometry == none)
        return none;
    View.Defense = BonusPoints;
    View.DecisionIndex = HistoryIndex;
    foreach Contacts(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (class'APX_CombatPlanner'.static.IsVisibleHostile(Observer, Enemy, Contacts)
            && !Enemy.bRemovedFromPlay && !View.AddEnemy(Observer, Enemy, HistoryIndex))
            return none;
    }
    if (View.Lanes.Length == 0 || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return none;
    return View;
}

/** Match a frozen risk sample to its original source. Leave a missing
 * lane unpriced. A resolved follow-up can still fail the control checks.
 */
function string DescribePull(string Prefix, int AbilityID, name Landing)
{
    local int Index;

    if (AbilityID <= 0)
        return "";
    Index = Lanes.Find('AbilityID', AbilityID);
    if (Index == INDEX_NONE)
        return "";
    return Prefix $ "_enemy=" $ Lanes[Index].EnemyID @ Prefix $ "_link=" $ Lanes[Index].FollowupID
        @ Prefix $ "_chain=" $ Lanes[Index].ChainGate
        @ Prefix $ "_landing=" $ Landing;
}

/** Check the target exclusions declared by this specific displacement.
 * The caller already restricts evaluation to eligible friendly soldiers.
 */
static function bool AllowsTarget(XComGameState_Unit Soldier, int Mask)
{
    return !(((Mask & class'APX_UnitStats'.const.PullTargetRobotic) != 0 && Soldier.IsRobotic())
        || ((Mask & class'APX_UnitStats'.const.PullTargetAlien) != 0 && Soldier.IsAlien())
        || ((Mask & class'APX_UnitStats'.const.PullTargetLarge) != 0 && Soldier.UnitSize > 1)
        || ((Mask & class'APX_UnitStats'.const.PullTargetImpaired) != 0 && Soldier.IsImpaired())
        || ((Mask & class'APX_UnitStats'.const.PullTargetStasis) != 0 && Soldier.IsInStasis())
        || ((Mask & class'APX_UnitStats'.const.PullTargetBound) != 0
            && Soldier.IsUnitAffectedByEffectName(class'X2AbilityTemplateManager'.default.BoundName))
        || ((Mask & class'APX_UnitStats'.const.PullTargetCarry) != 0
            && Soldier.IsUnitAffectedByEffectName(class'X2Ability_CarryUnit'.default.CarryUnitEffectName))
        || ((Mask & class'APX_UnitStats'.const.PullTargetVoidConduit) != 0
            && Soldier.IsUnitAffectedByEffectName(class'X2Effect_PersistentVoidConduit'.default.EffectName)));
}

/** Share the displacement and conditional control weights across both rankings. */
private static function float Consequence(bool bChained)
{
    if (bChained)
        return 36.0;
    return 12.0;
}

/** Scale opportunity cost by the installed defense increment, capped at 40.
 * These are ranking weights for displacement and possible loss of actions,
 * not a prediction of the hit roll, native AP loss or mission points.
 */
static function float ControlValue(int DefensePoints, bool bChained)
{
    return Consequence(bChained) * FClamp(float(DefensePoints), 0.0, 40.0) / 100.0;
}

/** Price only a supported lane. For movement, retain the ordinary 35 percent
 * uncertainty weight behind a broken line. Aid needs a positive line now.
 */
private function float Measure(const out PullLane Lane, XComGameState_Unit Enemy,
    XComGameState_Unit Soldier, TTile Tile, bool bMovement)
{
    local float Range, Weight;

    LastLanding = 'not_checked';
    LastSight = 'excluded';
    if (!AllowsTarget(Soldier, Lane.TargetMask))
        return 0.0;
    LastSight = Geometry.PullLine(Enemy, Soldier, Tile, Lane.Minimum, Lane.Maximum);
    Weight = 1.0;
    if (LastSight != 'current' && LastSight != 'projected')
    {
        if (!bMovement || (LastSight != 'not_visible' && LastSight != 'blocked'
            && LastSight != 'beyond_sight' && LastSight != 'sight_unknown'))
            return 0.0;
        Weight = 0.35;
    }
    Range = Lane.BindRange;
    if (Range > 0.0 && !AllowsTarget(Soldier, Lane.BindMask))
        Range = 0.0;
    LastLanding = Geometry.Landing(Enemy, Soldier, Tile, Lane.ShooterMode, Lane.bVisibleEffect, Range);
    if (!class'APX_PullGeometry'.static.CanDisplace(LastLanding))
        return 0.0;
    return Consequence(LastLanding == 'bind_possible') * Weight;
}

/** Keep the strongest verified consequence, even for multiple loaded variants. */
function bool Threatens(XComGameState_Unit Enemy, XComGameState_Unit Soldier, TTile Tile)
{
    local PullLane Lane;
    local float Value;
    local bool bPossible;

    bIncomplete = false;
    foreach Lanes(Lane)
    {
        if (Lane.EnemyID != Enemy.ObjectID)
            continue;
        if (Measure(Lane, Enemy, Soldier, Tile, false) <= 0.0)
        {
            // Unknown inputs cannot justify erasing ordinary defensive risk.
            bIncomplete = bIncomplete || LastSight == 'sight_unknown' || LastSight == 'stale'
                || LastLanding == 'condition_unknown' || LastLanding == 'floor_unknown'
                || LastLanding == 'vacancy_unknown' || LastLanding == 'occupancy_unknown'
                || LastLanding == 'stale';
            continue;
        }
        bPossible = true;
        Value = ControlValue(Defense, LastLanding == 'bind_possible');
        if (Value > Bonus || (Value == Bonus && Lane.AbilityID < PullID))
        {
            Bonus = Value;
            PullID = Lane.AbilityID;
            LandingGate = LastLanding;
            BindID = 0;
            if (LastLanding == 'bind_possible')
                BindID = Lane.BindID;
        }
    }
    return bPossible;
}

/** Return ordinary exposure plus separate evidence for the last tile. The
 * control premium is added after the health and directional risk caps.
 */
function float RiskAt(XComGameState_Unit Soldier, TTile Tile, const out array<StateObjectReference> Contacts)
{
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;
    local float Total, Worst, Risk;

    Bonus = 0.0;
    GunValue = 0.0;
    LandingGate = '';
    PullID = 0;
    BindID = 0;
    foreach Contacts(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (!class'APX_CombatPlanner'.static.IsVisibleHostile(Soldier, Enemy, Contacts)
            || Enemy.bRemovedFromPlay || SustainingCrush(Soldier, Enemy)
            || (!Threatens(Enemy, Soldier, Tile) && !bIncomplete && PullOnly.Find(Ref.ObjectID) != INDEX_NONE))
            continue;
        Risk = class'APX_MissionPlanner'.static.ThreatRiskAtTile(Soldier, Enemy, Tile);
        if (Risk >= 6.0)
            GunValue = FMax(GunValue, class'APX_MissionPlanner'.static.AidGunValue(Soldier, Enemy, Tile, Defense));
        Total += Risk;
        Worst = FMax(Worst, Risk);
    }
    Risk = class'APX_MissionPlanner'.static.CombinedExposure(Total, Worst, 1.0);
    OrdinaryRisk = Risk;
    if (Bonus > 0.0)
        return FMax(6.0, Risk);
    return Risk;
}

/** Resolve known enemies once per squad decision, even outside squad sight
 * in full-intel mode. Only the Aid view is restricted to visible contacts.
 */
static function APX_AidExposure CaptureMovement(XComGameState_Unit Observer, int HistoryIndex)
{
    local APX_AidExposure View;
    local array<StateObjectReference> Known;
    local StateObjectReference Ref;
    local XComGameState_Unit Enemy;

    View = new class'APX_AidExposure';
    View.Geometry = class'APX_PullGeometry'.static.Open(HistoryIndex);
    if (View.Geometry == none || !View.Geometry.Owns(Observer))
        return none;
    View.DecisionIndex = HistoryIndex;
    class'APX_MissionPlanner'.static.GetVisibleThreats(Observer, Known);
    foreach Known(Ref)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));
        if (Enemy != none && Observer.IsEnemyUnit(Enemy) && !View.AddEnemy(Observer, Enemy, HistoryIndex))
            return none;
    }
    if (View.Lanes.Length == 0 || !View.Geometry.Current())
        return none;
    View.Impact = new class'APX_BindImpact';
    View.Paired = class'APX_PairedControl'.static.Capture(Observer, Known);
    return View;
}

/** Start a fresh per-mover set of positions. Keep the shared source neighborhoods. */
function bool BeginMovement(XComGameState_Unit Soldier, bool bRank)
{
    local XComGameState_Unit Partner, Enemy;
    local PullLane Lane;

    Positions.Length = 0;
    MoverID = 0;
    RejectedIndex = INDEX_NONE;
    if (!Geometry.Owns(Soldier))
        return false;
    MoverID = Soldier.ObjectID;
    if (Paired != none)
    {
        Partner = Paired.Begin(Soldier);
        if (Partner != none)
        {
            foreach Lanes(Lane)
            {
                Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Lane.EnemyID));
                if (Enemy != none && Measure(Lane, Enemy, Partner, Partner.TileLocation, false) > 0.0
                    && LastLanding == 'bind_possible')
                    Paired.RememberBind(Lane.EnemyID);
            }
        }
    }
    if (bRank && ComparedMovers.Find(MoverID) == INDEX_NONE)
        ComparedMovers.AddItem(MoverID);
    return true;
}

/** Reject results from a different map, history object, turn owner or frame. */
function bool CurrentDecision()
{
    return Geometry != none && Geometry.Current();
}

/** All movers share the same bounded path scan for a known source. */
private function APX_PullApproach PlansFor(XComGameState_Unit Enemy)
{
    local APX_PullApproach Plans;

    foreach Approaches(Plans)
    {
        if (Plans.EnemyID == Enemy.ObjectID)
            return Plans;
    }
    Plans = new class'APX_PullApproach';
    Plans.Initialize(Enemy, Geometry);
    Approaches.AddItem(Plans);
    return Plans;
}

/** A clear present binding lane dominates every possible move. Otherwise
 * value the best witnessed post-move line at 60% of a clear current line.
 * The two alternatives never stack. A shared Bind gets one impact estimate.
 */
private function float MovementValue(const out PullLane Lane, XComGameState_Unit Enemy,
    XComGameState_Unit Soldier, TTile Tile)
{
    local APX_PullApproach Plans;
    local float Direct, Future, Range, Factor;
    local name Landing;

    LastImpact = "not_applicable";
    LastApproach = "not_checked";
    LastFuture = 'not_checked';
    Direct = Measure(Lane, Enemy, Soldier, Tile, true);
    if (LastSight == 'excluded' || LastSight == 'stale' || LastLanding == 'stale' || !Geometry.Owns(Soldier))
        return Direct;
    Future = 0.0;
    Landing = 'not_checked';
    if (LastLanding != 'bind_possible' || (LastSight != 'current' && LastSight != 'projected'))
    {
        Plans = PlansFor(Enemy);
        Range = Lane.BindRange;
        if (Range > 0.0 && !AllowsTarget(Soldier, Lane.BindMask))
            Range = 0.0;
        Landing = Plans.Evaluate(Soldier, Tile, Lane.AbilityID, Lane.BindID, Lane.Minimum, Lane.Maximum,
            Lane.ShooterMode, Lane.bVisibleEffect, Range);
        LastApproach = Plans.Detail;
        LastFuture = Landing;
        if (Landing == 'not_checked')
            LastFuture = 'unconfirmed';
        if (Landing == 'stale' || !Geometry.Owns(Soldier))
        {
            LastSight = 'stale';
            return 0.0;
        }
        if (class'APX_PullGeometry'.static.CanDisplace(Landing))
            Future = 0.60 * Consequence(Landing == 'bind_possible');
    }
    if (Lane.BindID > 0 && (LastLanding == 'bind_possible' || Landing == 'bind_possible'))
    {
        Factor = Impact.Factor(Soldier, Enemy, Lane.BindID);
        LastImpact = Impact.Detail;
        if (LastLanding == 'bind_possible')
            Direct *= Factor;
        if (Landing == 'bind_possible')
            Future *= Factor;
    }
    return FMax(Direct, Future);
}

/** The movement model applies one lower bound to the existing exposure.
 * No summation across variants, enemies, or an already higher ordinary risk.
 * Repeated sampled destinations use the stored row for this mover.
 */
function float MovementRisk(XComGameState_Unit Soldier, TTile Tile, float Ordinary)
{
    local PullLane Lane;
    local PullPosition Sample;
    local XComGameState_Unit Enemy;
    local int Index;
    local float Value;

    if (!Geometry.Owns(Soldier) || MoverID != Soldier.ObjectID)
        return Ordinary;
    Index = Positions.Find('Tile', Tile);
    if (Index != INDEX_NONE)
        return FMax(Ordinary, Positions[Index].FloorValue) + Positions[Index].PairCost;
    Sample.Tile = Tile;
    Sample.Ordinary = Ordinary;
    foreach Lanes(Lane)
    {
        Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(Lane.EnemyID));
        Value = MovementValue(Lane, Enemy, Soldier, Tile);
        if (LastSight == 'stale' || LastLanding == 'stale' || !Geometry.Owns(Soldier))
            return Ordinary;
        if ((LastFuture == 'bind_possible' || (LastLanding == 'bind_possible'
            && (LastSight == 'current' || LastSight == 'projected')))
            && (Sample.BindSource == 0 || Lane.EnemyID < Sample.BindSource))
            Sample.BindSource = Lane.EnemyID;
        if (Sample.AbilityID <= 0 || Value > Sample.FloorValue
            || (Value == Sample.FloorValue && Lane.AbilityID < Sample.AbilityID))
        {
            Sample.EnemyID = Lane.EnemyID;
            Sample.AbilityID = Lane.AbilityID;
            Sample.LinkID = Lane.FollowupID;
            Sample.ChainGate = Lane.ChainGate;
            Sample.SightGate = LastSight;
            Sample.Landing = LastLanding;
            Sample.FutureLanding = LastFuture;
            Sample.FloorValue = Value;
            Sample.ImpactDetail = LastImpact;
            Sample.ApproachDetail = LastApproach;
        }
    }
    if (Paired != none)
        Sample.PairCost = Paired.Cost(Soldier, Tile, Sample.BindSource);
    Positions.AddItem(Sample);
    return FMax(Ordinary, Sample.FloorValue) + Sample.PairCost;
}

/** Keep the last soldier's own ordinary risk separate from any cached
 * mission score. The scan budget and path witness stay in pull_geometry.
 */
private static function string RetreatPosition(float Ordinary, PullPosition Sample)
{
    return Ordinary $ "," $ Sample.FloorValue $ "," $ Sample.EnemyID $ "," $ Sample.AbilityID
        $ "," $ Sample.SightGate $ "," $ Sample.Landing $ "," $ Sample.FutureLanding $ "," $ Sample.ImpactDetail;
}

/** Reuse both endpoints in the current mover's cache or sample missing
 * positions against the same source scans. Publish only a complete pair.
 * The conditional Bind witness spans all lanes, independent of the maximum.
 */
function bool PriceRetreat(XComGameState_Unit Soldier, int HistoryIndex, TTile Destination,
    float Before, float After)
{
    local int StartIndex, EndIndex;
    local float StartRisk, FinalRisk;

    RetreatMoverID = 0;
    if (HistoryIndex != DecisionIndex || !CurrentDecision() || !Geometry.Owns(Soldier)
        || Soldier.TileLocation == Destination || Before < 0.0 || After < 0.0
        || (MoverID != Soldier.ObjectID && !BeginMovement(Soldier, false)))
        return false;
    StartRisk = MovementRisk(Soldier, Soldier.TileLocation, Before);
    StartIndex = Positions.Find('Tile', Soldier.TileLocation);
    if (StartIndex == INDEX_NONE || !Geometry.Owns(Soldier))
        return false;
    FinalRisk = MovementRisk(Soldier, Destination, After);
    EndIndex = Positions.Find('Tile', Destination);
    if (EndIndex == INDEX_NONE || !Geometry.Owns(Soldier))
        return false;
    RetreatBefore = StartRisk;
    RetreatAfter = FinalRisk;
    RetreatBindSource = Positions[EndIndex].BindSource;
    RetreatDetail = "price_before=" $ RetreatPosition(Before, Positions[StartIndex])
        @ "price_after=" $ RetreatPosition(After, Positions[EndIndex]) @ "bind_reply=" $ RetreatBindSource;
    RetreatMoverID = Soldier.ObjectID;
    return true;
}

/** A ready pull plus Bind can reach farther than a stationary shot.
 * Price extra distance only inside the loose one-move envelope, with a
 * verified target profile. No path or future line of sight is assumed.
 */
private function float SeparationValue(XComGameState_Unit Soldier, int SurvivorID,
    PullPosition Start, PullPosition Finish)
{
    local PullLane Lane;
    local XComGameState_Unit Enemy;
    local APX_PullApproach Plans;
    local float Distance, ExtraTravel;

    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(SurvivorID));
    if (Enemy == none || !Soldier.IsEnemyUnit(Enemy) || !Enemy.IsAlive() || Enemy.IsIncapacitated()
        || Enemy.bRemoved || Enemy.bRemovedFromPlay || Enemy.ObjectID != SurvivorID)
        return 0.0;
    Distance = class'APX_MissionPlanner'.static.TileDistance(Start.Tile, Enemy.TileLocation);
    if (class'APX_MissionPlanner'.static.TileDistance(Finish.Tile, Enemy.TileLocation) < Distance + 2.0)
        return 0.0;
    foreach Lanes(Lane)
    {
        if (Lane.EnemyID != SurvivorID || Lane.BindID <= 0 || Lane.BindRange <= 0.0
            || !AllowsTarget(Soldier, Lane.TargetMask) || !AllowsTarget(Soldier, Lane.BindMask)
            || Lane.Maximum <= 0.0)
            continue;
        ExtraTravel = Distance - Lane.Maximum / class'XComWorldData'.const.WORLD_StepSize;
        Plans = PlansFor(Enemy);
        if (!Plans.ReadyPair(Lane.AbilityID, Lane.BindID, ExtraTravel) || !Geometry.Owns(Soldier))
            continue;
        if (Start.BindSource == SurvivorID)
            return 14.0;
        return 9.0;
    }
    return 0.0;
}

/** Compare a paid, nonlethal detonation to a blue retreat for the last
 * responder. Reuse paired observations and keep all urgency and AP gates.
 */
function float IsolationRelief(XComGameState_Unit Soldier, const out array<TTile> Path, int SurvivorID)
{
    local int OriginIndex, EndIndex;

    if (SurvivorID <= 0 || Soldier == none || Path.Length < 2 || bIncomplete
        || !CurrentDecision() || !Geometry.Owns(Soldier) || MoverID != Soldier.ObjectID
        || Path[0] != Soldier.TileLocation)
        return 0.0;
    OriginIndex = Positions.Find('Tile', Soldier.TileLocation);
    EndIndex = Positions.Find('Tile', Path[Path.Length - 1]);
    if (OriginIndex == INDEX_NONE || EndIndex == INDEX_NONE || Positions[EndIndex].BindSource > 0
        || Positions[EndIndex].FloorValue > Positions[OriginIndex].FloorValue
        || Positions[OriginIndex].Ordinary <= 0.0 || Positions[EndIndex].Ordinary < 0.0
        || Positions[EndIndex].Ordinary > 0.75 * Positions[OriginIndex].Ordinary)
        return 0.0;
    return SeparationValue(Soldier, SurvivorID, Positions[OriginIndex], Positions[EndIndex]);
}

/** Serialize a frozen strongest source. The two positions can have different enemies. */
private static function string DescribePosition(string Prefix, PullPosition Sample)
{
    return Prefix $ "_x=" $ Sample.Tile.X @ Prefix $ "_y=" $ Sample.Tile.Y @ Prefix $ "_z=" $ Sample.Tile.Z
        @ Prefix $ "_enemy=" $ Sample.EnemyID @ Prefix $ "_pull=" $ Sample.AbilityID
        @ Prefix $ "_link=" $ Sample.LinkID @ Prefix $ "_chain=" $ Sample.ChainGate
        @ Prefix $ "_sight=" $ Sample.SightGate @ Prefix $ "_landing=" $ Sample.Landing
        @ Prefix $ "_floor=" $ Sample.FloorValue @ Prefix $ "_base=" $ Sample.Ordinary
        @ Prefix $ "_impact=" $ Sample.ImpactDetail
        @ Prefix $ "_approach=" $ Sample.ApproachDetail @ Prefix $ "_pair_cost=" $ Sample.PairCost;
}

/** Remember the first sample disqualified by the control adjustment alone.
 * This is a sampled endpoint, not proof of a path or of an issued order.
 */
function NoteRejected(TTile Tile)
{
    if (RejectedIndex == INDEX_NONE)
        RejectedIndex = Positions.Find('Tile', Tile);
}

/** Match a native proposal to both scored positions. Outside combat scoring
 * record observations only, with -1 for no generic risk input. A rejected
 * sample is explicitly separated from the native proposal.
 */
function string MovementEvidence(XComGameState_Unit Soldier, const out array<TTile> Path, bool bProposed)
{
    local int Index;
    local string Scope;

    if (!Geometry.Owns(Soldier))
        return "";
    if (!bProposed)
    {
        if (MoverID != Soldier.ObjectID || RejectedIndex <= 0)
            return "";
        Index = RejectedIndex;
        Scope = "risk_veto";
    }
    else
    {
        if (Path.Length < 2 || Path[0] != Soldier.TileLocation || Path[0] == Path[Path.Length - 1])
            return "";
        Scope = "priced";
        if (MoverID != Soldier.ObjectID)
        {
            if (!BeginMovement(Soldier, false))
                return "";
            Scope = "observation";
            MovementRisk(Soldier, Path[0], -1.0);
            MovementRisk(Soldier, Path[Path.Length - 1], -1.0);
        }
        Index = Positions.Find('Tile', Path[Path.Length - 1]);
    }
    if (Index <= 0 || Index >= Positions.Length || Positions[0].Tile != Soldier.TileLocation || !Geometry.Current())
        return "";
    return "unit=" $ MoverID @ "history=" $ DecisionIndex @ "ready=unverified scope=" $ Scope
        @ DescribePosition("origin", Positions[0]) @ DescribePosition("end", Positions[Index]);
}

/** DeadEye ignores the target's Defense. Exclude only the linked attacker
 * from Aid's ranged exposure. Other contacts still contribute in full.
 */
private static function bool SustainingCrush(XComGameState_Unit Soldier, XComGameState_Unit Enemy)
{
    local XComGameState_Effect Link;
    local X2Effect_ViperBindSustained Sustain;

    Link = Soldier.GetUnitAffectedByEffectState(class'X2Ability_Viper'.default.BindSustainedEffectName);
    if (Link == none || Link.bRemoved || Link.ApplyEffectParameters.TargetStateObjectRef.ObjectID != Soldier.ObjectID
        || Link.ApplyEffectParameters.SourceStateObjectRef.ObjectID != Enemy.ObjectID)
        return false;
    Sustain = X2Effect_ViperBindSustained(Link.GetX2Effect());
    return Sustain != none && Sustain.SustainedAbilityName == 'BindSustained';
}
