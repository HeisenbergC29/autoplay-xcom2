/** Decision-local shortlist for escaping one potentially lethal cone.
 * Builds paths for the player's mover only. The caller must pass each path
 * through the complete native, exposure, contact and reply gates.
 */
class APX_ConeEscape extends Object
    dependson(XComWorldData);

var private X2ReachableTilesCache Cache;
var private array<TTile> Tiles;
var private TTile Origin, Source;
var private float Blue;
var private array<TTile> Tried;

/** Keep a fresh, one-AP reachable set for this decision. Never refresh an enemy cache. */
function bool Begin(XComGameState_Unit Soldier, int TargetID, int HistoryIndex, const out array<TTile> First)
{
    local XGUnit PawnUnit;
    local XComGameState_Unit Enemy;
    local float Maximum;

    if (Cache != none || Soldier == none || TargetID <= 0 || `XCOMHISTORY.GetCurrentHistoryIndex() != HistoryIndex)
        return false;
    Enemy = XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID));
    PawnUnit = XGUnit(Soldier.GetVisualizer());
    if (Enemy == none || !Soldier.IsEnemyUnit(Enemy) || PawnUnit == none || PawnUnit.m_kReachableTilesCache == none)
        return false;
    Cache = PawnUnit.m_kReachableTilesCache;
    Cache.UpdateTileCacheIfNeeded();
    Cache.GetCacheOriginAndMaxCost(Origin, Maximum);
    Blue = FMin(Maximum, PawnUnit.GetMobility());
    if (Origin != Soldier.TileLocation || Blue <= 0.0)
        return false;
    Source = Enemy.TileLocation;
    if (First.Length > 1)
        Tried.AddItem(First[First.Length - 1]);
    Cache.GetAllPathableTiles(Tiles, Blue);
    return Tiles.Length > 0;
}

/** Prefer lateral separation from failed endpoints as well as range from the threat.
 * Squared distances are in horizontal tiles. Elevation alone earns no credit.
 */
private function float Rank(TTile Candidate)
{
    local TTile Prior;
    local float Gap, Separation;

    Gap = Square(float(Candidate.X - Source.X)) + Square(float(Candidate.Y - Source.Y));
    if (Gap <= Square(float(Origin.X - Source.X)) + Square(float(Origin.Y - Source.Y)))
        return -1.0;
    Separation = 25.0;
    foreach Tried(Prior)
    {
        if (Candidate == Prior)
            return -1.0;
        Separation = FMin(Separation, Square(float(Candidate.X - Prior.X)) + Square(float(Candidate.Y - Prior.Y)));
    }
    return Sqrt(Gap) + 0.7 * Sqrt(Separation);
}

/** Sample the whole cache at bounded cost and probe exactly one new endpoint.
 * Only an unmodified native path qualifies for subsequent validation.
 */
function bool BuildNext(out array<TTile> Path)
{
    local TTile Best, Candidate;
    local int Index, Stride;
    local float Value, Highest, Cost;

    Path.Length = 0;
    Highest = 0.0;
    Stride = Max(1, (Tiles.Length + 191) / 192);
    for (Index = 0; Index < Tiles.Length; Index += Stride)
    {
        Candidate = Tiles[Index];
        Value = Rank(Candidate);
        if (Value <= Highest)
            continue;
        Cost = Cache.GetPathCostToTile(Candidate);
        if (Cost <= 0.0 || Cost > Blue)
            continue;
        Best = Tiles[Index];
        Highest = Value;
    }
    if (Highest <= 0.0)
        return false;
    Tried.AddItem(Best);
    return Cache.BuildPathToTile(Best, Path) && Path.Length >= 2 && Path.Length <= 32
        && Path[0] == Origin && Path[Path.Length - 1] == Best;
}
