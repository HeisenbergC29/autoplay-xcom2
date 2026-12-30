/** Read a bounded set of ordinary moves for one known enemy in a single
 * movement decision. These are possible paths, never requests to the AI.
 */
class APX_PullApproach extends Object
    dependson(XComWorldData, XGTacticalGameCoreNativeBase, X2TacticalGameRulesetDataStructures);

/** One unit-specific path with its native cost and standard point cost. */
struct ApproachRoute
{
    var TTile Destination;
    var array<TTile> Tiles;
    var float Cost;
    var int Spent;
};

/** Current cooldowns and conditional point cost for one installed pull. */
struct PullBudget
{
    var int PullID, Required, Personal, Shared, BindWait;
    var name Gate;
};

var private XComGameState_Unit Source;
var private XComGameState_Player ControllerState;
var private XComGameState_Ability Move;
var private APX_PullGeometry Geometry;
var private array<ApproachRoute> Routes;
var private array<PullBudget> Budgets;
var private array<TTile> Tried;
var private name SourceGate, RouteGap, ShooterGate;
var private bool bScanned;
var private int ObservedAP, FreshAP, Reads;
var privatewrite int EnemyID;
var privatewrite string Detail;

/** Match an active installed ability to this source at the committed frame. */
private function XComGameState_Ability Installed(int ID)
{
    local XComGameState_Ability Ability;

    if (ID <= 0 || Source.Abilities.Find('ObjectID', ID) == INDEX_NONE)
        return none;
    Ability = XComGameState_Ability(`XCOMHISTORY.GetGameStateForObjectID(ID));
    if (Ability == none || Ability.ObjectID != ID || Ability.bRemoved
        || Ability.OwnerStateObject.ObjectID != EnemyID || Ability.GetMyTemplate() == none
        || Ability.GetMyTemplateName() != Ability.GetMyTemplate().DataName)
        return none;
    return Ability;
}

/** Require a unique ordinary movement template. Do not select any ability. */
private function XComGameState_Ability ReadMove()
{
    local StateObjectReference Ref;
    local XComGameState_Ability Ability, Found;

    foreach Source.Abilities(Ref)
    {
        Ability = Installed(Ref.ObjectID);
        if (Ability == none || !class'APX_FlankForecast'.static.SupportsPlainMove(Ability.GetMyTemplate())
            || !class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Ability.GetMyTemplate()))
            continue;
        if (Found != none)
            return none;
        Found = Ability;
    }
    return Found;
}

/** Keep today's unspent standard points separate from the hypothetical
 * ordinary allocation after pending stun. Never advance the turn or a timer.
 */
private function name SourceStatus()
{
    local X2CharacterTemplate Template;
    local UnitValue FixedValue;

    Template = Source.GetMyTemplate();
    if (Template == none || Template.UnitSize != 1 || !Template.bCanUse_eTraversal_Normal
        || Template.bCanUse_eTraversal_Flying || !Source.ControllingPlayerIsAI()
        || Source.ControllingPlayer.ObjectID <= 0 || Source.StunnedActionPoints < 0)
        return 'source_unknown';
    ControllerState = XComGameState_Player(`XCOMHISTORY.GetGameStateForObjectID(Source.ControllingPlayer.ObjectID));
    if (ControllerState == none || ControllerState.bRemoved || ControllerState.ObjectID != Source.ControllingPlayer.ObjectID)
        return 'source_unknown';
    FreshAP = class'X2CharacterTemplateManager'.default.StandardActionsPerTurn;
    if (FreshAP <= 0 || FreshAP > 8)
        return 'budget_unknown';
    FreshAP = Max(0, FreshAP - Source.StunnedActionPoints);
    if (FreshAP < 2)
        return 'insufficient_ap';
    if (!Source.IsAbleToAct() || !(Source.GetCurrentStat(eStat_Mobility) > 0.0)
        || (Source.GetUnitValue(class'X2Ability_DefaultAbilitySet'.default.ImmobilizedValueName, FixedValue)
            && FixedValue.fValue != 0.0))
        return 'immobile';
    Move = ReadMove();
    if (Move == none || Move.iCooldown != 0 || ControllerState.GetCooldown(Move.GetMyTemplateName()) != 0)
        return 'move_unknown';
    return 'candidate';
}

/** Initialize once, even when no ordinary action budget is supported. */
function Initialize(XComGameState_Unit Enemy, APX_PullGeometry Snapshot)
{
    Source = Enemy;
    EnemyID = Enemy.ObjectID;
    Geometry = Snapshot;
    ObservedAP = Source.NumActionPoints();
    FreshAP = -1;
    SourceGate = SourceStatus();
    RouteGap = 'none_seen';
}

/**
 * The exact native UnitEffects condition requires every named inclusion
 * and forbids each exclusion. Read the installed names including DLC,
 * without executing a condition or guessing when a status will expire.
 */
private function bool PullEffectsAllow(X2Condition_UnitEffects Effects)
{
    local int Index;
    local name Key;

    if (Effects.RequireEffects.Length > 16 || Effects.ExcludeEffects.Length > 16)
        return false;
    for (Index = 0; Index < Effects.ExcludeEffects.Length; ++Index)
    {
        Key = Effects.ExcludeEffects[Index].EffectName;
        if (Key == '' || Source.IsUnitAffectedByEffectName(Key))
            return false;
    }
    for (Index = 0; Index < Effects.RequireEffects.Length; ++Index)
    {
        Key = Effects.RequireEffects[Index].EffectName;
        if (Key == '' || !Source.IsUnitAffectedByEffectName(Key))
            return false;
    }
    return true;
}

/** Honor the installed shooter's effect exclusions without running condition
 * callbacks or predicting when a current restriction might disappear.
 */
private function bool AllowsShooter(X2AbilityTemplate Template)
{
    local X2Condition Condition;
    local X2Condition_UnitEffects Effects;

    ShooterGate = 'source_condition';
    foreach Template.AbilityShooterConditions(Condition)
    {
        if (Condition == none)
            return false;
        if (Condition.Class == class'X2Condition_UnitProperty'
            || Condition.Class == class'X2Condition_UnblockedNeighborTile')
            continue;
        if (Condition.Class != class'X2Condition_UnitEffects')
            return false;
        Effects = X2Condition_UnitEffects(Condition);
        if (!PullEffectsAllow(Effects))
        {
            ShooterGate = 'source_effect';
            return false;
        }
    }
    return true;
}

/** A cooling follow-up cannot receive the binding premium. An installed
 * pull can still displace. Unknown cooldowns never imply immediate readiness.
 */
private function int BindCooldown(int BindID)
{
    local XComGameState_Ability Ability;
    local int Shared;

    Ability = Installed(BindID);
    if (Ability == none || Ability.iCooldown < 0 || !AllowsShooter(Ability.GetMyTemplate()))
        return -1;
    Shared = ControllerState.GetCooldown(Ability.GetMyTemplateName());
    if (Shared < 0)
        return -1;
    return Max(Ability.iCooldown, Shared);
}

/** Only price a verified ordinary pull cost. The dedicated follow-up point
 * from #522 cannot pay for movement or for the preceding pull.
 */
private function name ReadBudget(int BindID, out PullBudget Row)
{
    local XComGameState_Ability Pull;
    local X2AbilityTemplate Template;
    local int Status;

    Row.Personal = -1;
    Row.Shared = -1;
    Row.BindWait = -1;
    if (SourceGate != 'candidate')
        return SourceGate;
    Pull = Installed(Row.PullID);
    if (Pull == none)
        return 'pull_unknown';
    Template = Pull.GetMyTemplate();
    Row.Personal = Pull.iCooldown;
    Row.Shared = ControllerState.GetCooldown(Template.DataName);
    Row.BindWait = BindCooldown(BindID);
    if (Row.Personal < 0 || Row.Shared < 0 || Template.AbilityCosts.Length != 1
        || !class'APX_EnemyKnowledge'.static.HasPlayerInputTrigger(Template))
        return 'pull_unknown';
    if (Row.Personal > 0 || Row.Shared > 0)
        return 'cooldown';
    if (!AllowsShooter(Template))
        return ShooterGate;
    Status = class'APX_FlankForecast'.static.ReadCost(Template, none, 0, Row.Required);
    if (Status != class'APX_FlankForecast'.const.Supported || Row.Required < 1)
        return 'cost_unknown';
    if (FreshAP <= Row.Required)
        return 'insufficient_ap';
    return 'candidate';
}

/** Cache both usable and rejected declarations, independent of the target. */
private function PullBudget Budget(int PullID, int BindID)
{
    local PullBudget Row;
    local int Index;

    Index = Budgets.Find('PullID', PullID);
    if (Index != INDEX_NONE)
        return Budgets[Index];
    Row.PullID = PullID;
    Row.Gate = ReadBudget(BindID, Row);
    Budgets.AddItem(Row);
    return Row;
}

/** Check the native unit path's actual traversal points. Empty cached
 * neighbor metadata alone never proves that an ordinary move is legal.
 */
private function bool OrdinaryPoints(const out array<TTile> Tiles)
{
    local array<PathPoint> Points;
    local PathPoint Point;

    class'X2PathSolver'.static.GetPathPointsFromPath(Source, Tiles, Points);
    if (Points.Length < 2)
        return false;
    foreach Points(Point)
    {
        if (Point.Phasing || Point.Traversal != eTraversal_Normal)
            return false;
    }
    return true;
}

/** Use the same supported terrain and occupancy checks as the flank reader.
 * Recheck contiguous steps and elevation before accepting a unit path.
 */
private function bool PlainPath(XComGameState_Unit Soldier, const out ApproachRoute Route)
{
    local TTile Previous, Tile;
    local TileData Data;
    local float Height;
    local int Index;

    if (Route.Tiles.Length < 2 || Route.Tiles.Length > 33 || Route.Tiles[0] != Source.TileLocation
        || Route.Tiles[Route.Tiles.Length - 1] != Route.Destination || !(Route.Cost > 0.0 && Route.Cost <= 32.0))
        return false;
    Previous = Source.TileLocation;
    `XWORLD.GetTileData(Previous, Data);
    Height = Data.FloorData.FloorLocation.Z;
    if (Data.FloorData.RampDirection != 0 || `XWORLD.IsWaterTile(Previous))
        return false;
    for (Index = 1; Index < Route.Tiles.Length; ++Index)
    {
        Tile = Route.Tiles[Index];
        if (Tile == Previous || Tile.Z != Previous.Z || Abs(Tile.X - Previous.X) > 1 || Abs(Tile.Y - Previous.Y) > 1
            || `XWORLD.IsTileOutOfRange(Tile)
            || class'APX_FlankRoute'.static.ReadTile(`XWORLD, Soldier, Source, Tile, Data) != class'APX_FlankForecast'.const.Supported
            || Abs(Data.FloorData.FloorLocation.Z - Height) > 0.01)
            return false;
        Previous = Tile;
    }
    return OrdinaryPoints(Route.Tiles);
}

/** Require a landable endpoint, the native path for this unit and an AP
 * price on the real mobility scale. Do not use the depleted current AP cap.
 */
private function name Solve(XComGameState_Unit Soldier, out ApproachRoute Route)
{
    local TileData Data;
    local int Status;

    if (`XWORLD.IsTileOutOfRange(Route.Destination)
        || class'APX_FlankRoute'.static.ReadTile(`XWORLD, Soldier, Source, Route.Destination, Data)
            != class'APX_FlankForecast'.const.Supported
        || (Data.StaticFlags & class'APX_FlankRoute'.const.CanEndMoveFlag) == 0)
        return 'tile_unconfirmed';
    ++Reads;
    if (!class'X2PathSolver'.static.BuildPath(Source, Source.TileLocation, Route.Destination, Route.Tiles, false, Route.Cost))
        return 'path_missing';
    if (!Geometry.Owns(Soldier) || !PlainPath(Soldier, Route))
        return 'path_unconfirmed';
    Status = class'APX_FlankForecast'.static.ReadMovementCost(Source, Move, Route.Cost, FreshAP, Route.Spent);
    if (Status != class'APX_FlankForecast'.const.Supported || Route.Spent < 1)
        return 'move_cost';
    if (Route.Spent >= FreshAP)
        return 'exhausted';
    return 'supported';
}

/** Add a distinct destination to the shared scan, retaining the first
 * unsupported path reason as evidence of incomplete coverage.
 */
private function Probe(XComGameState_Unit Soldier, int X, int Y, int Radius)
{
    local TTile Prior;
    local ApproachRoute Route;
    local name Result;

    if (Reads >= 24 || Radius < 1 || !Geometry.Owns(Soldier))
        return;
    Route.Destination = Source.TileLocation;
    Route.Destination.X += X * Radius;
    Route.Destination.Y += Y * Radius;
    foreach Tried(Prior)
    {
        if (Prior == Route.Destination)
            return;
    }
    Tried.AddItem(Route.Destination);
    Result = Solve(Soldier, Route);
    if (Result == 'supported')
        Routes.AddItem(Route);
    else if (RouteGap == 'none_seen')
        RouteGap = Result;
}

/** Sample nearby, half and full one-action distances in eight directions.
 * At most 24 path queries per enemy per decision, independent of player tiles.
 * Missing directions remain unknown. No forced update of hostile path caches.
 */
private function Scan(XComGameState_Unit Soldier)
{
    local int X, Y, Radius;
    local float Mobility;

    Mobility = FMin(32.0, Source.GetCurrentStat(eStat_Mobility));
    for (X = -1; X <= 1; ++X)
    {
        for (Y = -1; Y <= 1; ++Y)
        {
            if (X == 0 && Y == 0)
                continue;
            if (!Geometry.Owns(Soldier))
                return;
            Radius = int(Mobility);
            if (X != 0 && Y != 0)
                Radius = int(Mobility * 0.70710678);
            Probe(Soldier, X, Y, 1);
            Probe(Soldier, X, Y, int(float(Radius) * 0.5));
            Probe(Soldier, X, Y, Radius);
        }
    }
    // Spend only unused native reads on off-axis approaches. A rejected
    // path is not a wall. Every extra endpoint still goes through Solve.
    if (Reads < 24 && RouteGap == 'path_unconfirmed')
    {
        Radius = int(Mobility * 0.5) + 1;
        Probe(Soldier, -Radius, -1, 1);
        Probe(Soldier, 1, -Radius, 1);
        Probe(Soldier, Radius, 1, 1);
        Probe(Soldier, -1, Radius, 1);
        Probe(Soldier, -Radius, 1, 1);
        Probe(Soldier, -1, -Radius, 1);
        Probe(Soldier, Radius, -1, 1);
        Probe(Soldier, 1, Radius, 1);
    }
    bScanned = true;
}

/** Separate a ready pair of declared abilities from a witnessed path. */
function bool ReadyPair(int PullID, int BindID, float Travel)
{
    local PullBudget Row;
    local float Mobility;

    if (Source == none || PullID <= 0 || BindID <= 0)
        return false;
    Mobility = Source.GetCurrentStat(eStat_Mobility);
    if (!(Mobility > 0.0 && Mobility <= 32.0 && Travel <= Mobility))
        return false;
    Row = Budget(PullID, BindID);
    return Row.Gate == 'candidate' && Row.BindWait == 0;
}

/** A read on the unchanged map cannot validate a path through a newly
 * vacated player's tile. Never walk through the projected target either.
 */
private static function bool Conflicts(const out ApproachRoute Route, TTile Origin, TTile Tile)
{
    local TTile Step;

    foreach Route.Tiles(Step)
    {
        if (Step == Tile || Step == Origin)
            return true;
    }
    return false;
}

/** Record observed and nominal points, both cooldowns, native query count
 * and sampling gaps separately from the supported witness, if any.
 */
private function string Evidence(const out PullBudget Row, name Result, int Best, name Landing)
{
    local string DetailHeader;
    local ApproachRoute Route;

    DetailHeader = Result $ "," $ ObservedAP $ "," $ FreshAP $ "," $ Row.Required $ "," $ Row.Personal
        $ "," $ Row.Shared $ "," $ Row.BindWait;
    if (Row.Gate != 'candidate')
        return DetailHeader;
    DetailHeader = DetailHeader $ "," $ Reads $ "," $ Routes.Length $ "," $ RouteGap;
    if (Best == INDEX_NONE)
        return DetailHeader;
    Route = Routes[Best];
    return DetailHeader $ "," $ Route.Destination.X $ "," $ Route.Destination.Y $ "," $ Route.Destination.Z
        $ "," $ Route.Cost $ "," $ Route.Spent $ "," $ Landing $ "," $ Move.ObjectID
        $ "," $ Source.TileLocation.X $ "," $ Source.TileLocation.Y $ "," $ Source.TileLocation.Z
        $ "," $ Source.GetCurrentStat(eStat_Mobility);
}

/** Only an affordable route with a projected line can supply a landing.
 * A cooling linked ability leaves the displacement component intact.
 */
private function name CheckRoute(const out ApproachRoute Route, const out PullBudget Row,
    XComGameState_Unit Soldier, TTile Tile, float Minimum, float Maximum, int Mode, bool bVisible, float BindRange)
{
    local name Line;

    if (Route.Spent + Row.Required > FreshAP)
        return 'exhausted';
    if (Conflicts(Route, Soldier.TileLocation, Tile))
        return 'path_conflict';
    Line = Geometry.ProjectedLine(Source, Route.Destination, Tile, Minimum, Maximum);
    if (Line != 'projected')
        return Line;
    if (BindRange > 0.0 && Row.BindWait != 0)
        BindRange = 0.0;
    return Geometry.LandingFrom(Source, Route.Destination, Soldier, Tile, Mode, bVisible, BindRange);
}

/** Prefer a possible Bind over displacement alone. Equal alternatives
 * retain the first sampled witness. No sample establishes future AI intent.
 */
function name Evaluate(XComGameState_Unit Soldier, TTile Tile, int PullID, int BindID,
    float Minimum, float Maximum, int Mode, bool bVisible, float BindRange)
{
    local PullBudget Row;
    local ApproachRoute Route;
    local int Index, Best;
    local name Landing, Candidate, Result;

    Row = Budget(PullID, BindID);
    Best = INDEX_NONE;
    Landing = 'not_checked';
    Result = Row.Gate;
    if (Row.Gate == 'candidate')
    {
        if (!bScanned)
            Scan(Soldier);
        Result = 'sample_empty';
        for (Index = 0; Index < Routes.Length; ++Index)
        {
            if (!Geometry.Owns(Soldier))
                return 'stale';
            Route = Routes[Index];
            Candidate = CheckRoute(Route, Row, Soldier, Tile, Minimum, Maximum, Mode, bVisible, BindRange);
            if (Candidate == 'stale')
                return 'stale';
            if (!class'APX_PullGeometry'.static.CanDisplace(Candidate))
            {
                if (Index == 0)
                    Result = Candidate;
                continue;
            }
            if (Best == INDEX_NONE || Candidate == 'bind_possible')
            {
                Best = Index;
                Landing = Candidate;
                Result = 'possible';
            }
            if (Landing == 'bind_possible')
                break;
        }
    }
    Detail = Evidence(Row, Result, Best, Landing);
    return Landing;
}
