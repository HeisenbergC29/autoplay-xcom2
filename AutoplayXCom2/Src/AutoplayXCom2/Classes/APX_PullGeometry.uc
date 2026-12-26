/** Read-only displacement geometry for one history frame. Scans the eight
 * possible neighbors once per source. Never asks the game to select a tile.
 */
class APX_PullGeometry extends Object
    dependson(X2GameRuleset);

/** Keep the closest distance in each native preference tier, in world units.
 * A diagonal matters only when no cardinal survived the visibility filter.
 */
struct LandingSet
{
    var int SourceID;
    var TTile Origin;
    var float Cardinal, Diagonal;
    var bool bShooterSpace, bEffectSpace, bMissingFloor, bOccupied, bOtherLevel;
    var name Obstacle;
};

var private XComWorldData World;
var private XComGameStateHistory History;
var private XComGameState Frame;
var private int FrameIndex, OwnerID, Rebuilds;
var private array<LandingSet> Neighborhoods;

/** Pin the world, local owner and exact frame, including same-index reloads. */
static function APX_PullGeometry Open(int HistoryIndex)
{
    local APX_PullGeometry View;

    if (`XWORLD == none || `XCOMHISTORY == none || `TACTICALRULES == none
        || HistoryIndex < 0 || HistoryIndex != `XCOMHISTORY.GetCurrentHistoryIndex())
        return none;
    View = new class'APX_PullGeometry';
    View.World = `XWORLD;
    View.Rebuilds = View.World.NumRebuilds;
    View.History = `XCOMHISTORY;
    View.FrameIndex = HistoryIndex;
    View.Frame = View.History.GetGameStateFromHistory(HistoryIndex);
    View.OwnerID = `TACTICALRULES.GetLocalClientPlayerObjectID();
    if (!View.Current())
        return none;
    return View;
}

/** Never combine observations from different tactical decisions. */
function bool Current()
{
    return World != none && World == `XWORLD && World.NumRebuilds == Rebuilds
        && History != none && History == `XCOMHISTORY
        && Frame != none && FrameIndex == History.GetCurrentHistoryIndex()
        && Frame == History.GetGameStateFromHistory(FrameIndex) && OwnerID > 0
        && `TACTICALRULES != none && OwnerID == `TACTICALRULES.GetLocalClientPlayerObjectID();
}

/** Require a live local actor. A threat observation gives no one control of a hostile. */
function bool Owns(XComGameState_Unit Soldier)
{
    return Current() && Soldier != none && Soldier.GetTeam() == eTeam_XCom
        && Soldier.GetAssociatedPlayerID() == OwnerID && !Soldier.bRemoved && !Soldier.bRemovedFromPlay
        && History.GetGameStateForObjectID(Soldier.ObjectID) == Soldier && Soldier.IsAlive();
}

/** Test geometry of the aimed pull. The committed relationship is directional.
 * At a projected endpoint tile LOS and sight radius are estimates only.
 */
function name PullLine(XComGameState_Unit Enemy, XComGameState_Unit Soldier, TTile Tile,
    float Minimum, float Maximum)
{
    local GameRulesCache_VisibilityInfo Sight;
    local float Distance, Radius;

    if (!Owns(Soldier) || Enemy == none || !Soldier.IsEnemyUnit(Enemy)
        || Enemy.bRemoved || Enemy.bRemovedFromPlay || !Enemy.IsAlive() || Enemy.IsIncapacitated()
        || History.GetGameStateForObjectID(Enemy.ObjectID) != Enemy
        || World.IsTileOutOfRange(Tile) || World.IsTileOutOfRange(Enemy.TileLocation))
        return 'stale';
    Distance = VSize(World.GetPositionFromTileCoordinates(Enemy.TileLocation)
        - World.GetPositionFromTileCoordinates(Tile));
    if (Distance < Minimum)
        return 'too_close';
    if (Distance > Maximum)
        return 'too_far';
    if (Tile == Soldier.TileLocation)
    {
        if (`TACTICALRULES.VisibilityMgr == none
            || !`TACTICALRULES.VisibilityMgr.GetVisibilityInfo(Enemy.ObjectID, Soldier.ObjectID, Sight, FrameIndex))
            return 'sight_unknown';
        if (!Sight.bVisibleGameplay)
            return 'not_visible';
        return 'current';
    }
    if (!World.CanSeeTileToTile(Enemy.TileLocation, Tile, Sight))
        return 'blocked';
    if (!Sight.bVisibleFromDefault && !Enemy.CanTakeCover())
        return 'blocked';
    Radius = `METERSTOUNITS(Enemy.GetVisibilityRadius());
    if (Radius <= 0.0)
        return 'sight_unknown';
    if (Distance > Radius)
        return 'beyond_sight';
    return 'projected';
}

/** The SDK checks target cover separately. Tile LOS alone permits peeking. */
private function name Obstruction(TTile SourceTile, TTile Neighbor)
{
    local GameRulesCache_VisibilityInfo Sight;
    local float Angle;
    local vector SourceLocation, LandingLocation;

    if (!World.CanSeeTileToTile(SourceTile, Neighbor, Sight))
        return 'wall';
    if (!Sight.bVisibleFromDefault)
        return 'peek';
    SourceLocation = World.GetPositionFromTileCoordinates(SourceTile);
    LandingLocation = World.GetPositionFromTileCoordinates(Neighbor);
    if (World.GetCoverTypeForTarget(SourceLocation, LandingLocation, Angle) == CT_Standing)
        return 'high_cover';
    return 'clear';
}

/** Check the shooter's ordinary floor condition separately from the effect's
 * same-Z requirement. A failed floor search may return the input Z.
 */
private function InspectNeighbor(out LandingSet Sites, TTile Neighbor, int HomeFloor)
{
    local array<Actor> Occupants;
    local int FloorHeight;
    local name Reason;
    local float Distance;

    if (World.IsTileOutOfRange(Neighbor))
        return;
    Occupants = World.GetActorsOnTile(Neighbor);
    if (Occupants.Length > 0)
    {
        Sites.bOccupied = true;
        return;
    }
    FloorHeight = World.GetFloorTileZ(Neighbor, false);
    if (FloorHeight == HomeFloor)
        Sites.bShooterSpace = true;
    if (FloorHeight != Sites.Origin.Z)
    {
        Sites.bOtherLevel = true;
        return;
    }
    if (!World.IsFloorTile(Neighbor))
    {
        Sites.bMissingFloor = true;
        return;
    }
    Sites.bEffectSpace = true;
    Reason = Obstruction(Sites.Origin, Neighbor);
    if (Reason != 'clear')
    {
        if (Sites.Obstacle == '')
            Sites.Obstacle = Reason;
        else if (Sites.Obstacle != Reason)
            Sites.Obstacle = 'mixed';
        return;
    }
    Distance = VSize(World.GetPositionFromTileCoordinates(Neighbor)
        - World.GetPositionFromTileCoordinates(Sites.Origin));
    if (Neighbor.X == Sites.Origin.X || Neighbor.Y == Sites.Origin.Y)
    {
        if (Sites.Cardinal <= 0.0 || Distance < Sites.Cardinal)
            Sites.Cardinal = Distance;
    }
    else if (Sites.Diagonal <= 0.0 || Distance < Sites.Diagonal)
        Sites.Diagonal = Distance;
}

/** Cache the neighborhood independently of the direction of a hypothetical pull. */
private function int ReadSites(XComGameState_Unit Enemy)
{
    local LandingSet Sites;
    local int Index, HomeFloor;
    local TTile Neighbor;

    Index = Neighborhoods.Find('SourceID', Enemy.ObjectID);
    if (Index != INDEX_NONE)
        return Index;
    Sites.SourceID = Enemy.ObjectID;
    Sites.Origin = Enemy.TileLocation;
    HomeFloor = World.GetFloorTileZ(Sites.Origin, false);
    Neighbor.Z = Sites.Origin.Z;
    for (Neighbor.X = Sites.Origin.X - 1; Neighbor.X <= Sites.Origin.X + 1; ++Neighbor.X)
    {
        for (Neighbor.Y = Sites.Origin.Y - 1; Neighbor.Y <= Sites.Origin.Y + 1; ++Neighbor.Y)
        {
            if (Neighbor != Sites.Origin)
                InspectNeighbor(Sites, Neighbor, HomeFloor);
        }
    }
    return Neighborhoods.AddItem(Sites);
}

/** Explain the absence of preferred space without treating an unknown floor as free. */
private static function name NoPreferred(const out LandingSet Sites, bool bRequireVisible)
{
    if (Sites.bMissingFloor)
        return 'floor_unknown';
    if (!Sites.bEffectSpace)
    {
        if (Sites.bOtherLevel)
            return 'wrong_floor';
        if (Sites.bOccupied)
            return 'occupied';
        return 'no_neighbor';
    }
    if (bRequireVisible)
        return 'visible_required';
    return Sites.Obstacle;
}

/** Resolve possible landing geometry only. ShooterMode is 0 for no neighbor
 * predicate, 1 for any free neighbor, 2 for a filtered one. A negative mode
 * means unknown. BindRange is 0 for no chain and negative for incomplete facts.
 */
function name Landing(XComGameState_Unit Enemy, XComGameState_Unit Soldier, TTile Tile,
    int ShooterMode, bool bVisibleEffect, float BindRange)
{
    local LandingSet Sites;
    local int Index;
    local float Distance;

    if (ShooterMode < 0)
        return 'condition_unknown';
    if (Tile != Soldier.TileLocation && Soldier.TileLocation.Z == Enemy.TileLocation.Z
        && Abs(Soldier.TileLocation.X - Enemy.TileLocation.X) <= 1
        && Abs(Soldier.TileLocation.Y - Enemy.TileLocation.Y) <= 1)
        return 'vacancy_unknown';
    if (Tile.Z == Enemy.TileLocation.Z && Abs(Tile.X - Enemy.TileLocation.X) <= 1
        && Abs(Tile.Y - Enemy.TileLocation.Y) <= 1)
        return 'occupancy_unknown';
    Index = ReadSites(Enemy);
    Sites = Neighborhoods[Index];
    if (Sites.Origin != Enemy.TileLocation || !Current())
        return 'stale';
    if (ShooterMode == 1 && !Sites.bShooterSpace && Sites.bEffectSpace)
        return 'no_space';
    Distance = Sites.Cardinal;
    if (Distance <= 0.0)
        Distance = Sites.Diagonal;
    if (Distance <= 0.0)
        return NoPreferred(Sites, ShooterMode == 2 || bVisibleEffect);
    if (BindRange < 0.0)
        return 'bind_unknown';
    if (BindRange == 0.0)
        return 'pull_only';
    if (Distance > BindRange)
        return 'outside_bind';
    return 'bind_possible';
}

/** A blocked default line still permits displacement when fallback is enabled. */
static function bool CanDisplace(name Result)
{
    return Result == 'bind_possible' || Result == 'outside_bind' || Result == 'pull_only'
        || Result == 'bind_unknown' || Result == 'wall' || Result == 'peek'
        || Result == 'high_cover' || Result == 'mixed';
}
