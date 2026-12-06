/** Read one bounded, plain ground route for a known enemy from the current map. */
class APX_FlankRoute extends Object
    dependson(XComWorldData, XGTacticalGameCoreNativeBase);

const MaxPathCost = 32;
const CanEndMoveFlag = 2097152; // XComWorldData.TileDataCanEndMoveOnTile (1 << 21).

/** Reuse the local player's existing knowledge policy for one current foot unit. */
private static function bool AuthorizedFootEnemy(XComGameState_Unit OwnUnit,
    XComGameState_Unit Enemy, int HistoryIndex,
    optional const out array<StateObjectReference> ObservedEnemies)
{
    local X2CharacterTemplate Template;
    local array<StateObjectReference> KnownEnemies;

    if (!class'APX_SquadPlanner'.static.IsLocalSoldier(
            OwnUnit, `TACTICALRULES.GetLocalClientPlayerObjectID())
        || Enemy == none || !OwnUnit.IsEnemyUnit(Enemy) || !Enemy.IsAlive()
        || Enemy.IsIncapacitated() || Enemy.bRemovedFromPlay
        || `XCOMHISTORY.GetGameStateForObjectID(OwnUnit.ObjectID, eReturnType_Reference, HistoryIndex) != OwnUnit
        || `XCOMHISTORY.GetGameStateForObjectID(Enemy.ObjectID, eReturnType_Reference, HistoryIndex) != Enemy)
        return false;
    Template = Enemy.GetMyTemplate();
    if (Template == none || Template.UnitSize != 1
        || !Template.bCanUse_eTraversal_Normal || Template.bCanUse_eTraversal_Flying)
        return false;
    // Reuse a current authoritative list when called from the move observer.
    if (ObservedEnemies.Length > 0)
        return ObservedEnemies.Find('ObjectID', Enemy.ObjectID) != INDEX_NONE;
    class'APX_FullIntel'.static.GetKnownEnemies(OwnUnit, KnownEnemies);
    return KnownEnemies.Find('ObjectID', Enemy.ObjectID) != INDEX_NONE;
}

/** Check a visible or authorized unoccupied floor tile before using its cached edges. */
private static function int ReadTile(XComWorldData World, XComGameState_Unit OwnUnit,
    XComGameState_Unit Enemy, TTile Tile, out TileData Data)
{
    local bool bFlagged, bOccupied;

    if (!class'APX_FullIntel'.static.CanPlanAtTile(OwnUnit, Tile))
        return class'APX_FlankForecast'.const.Unknown;
    bFlagged = World.IsTileBlockedByUnitFlag(Tile, Enemy);
    bOccupied = World.AreOtherUnitsOnTile(Tile, Enemy);
    if (bFlagged || bOccupied)
    {
        // With normal visibility, occupancy alone must not disclose a hidden unit.
        if (bFlagged && bOccupied && class'APX_FullIntel'.default.EnableFullIntel)
            return class'APX_FlankForecast'.const.Blocked;
        return class'APX_FlankForecast'.const.Unknown;
    }
    if (!World.IsFloorTile(Tile) || !World.CanUnitsEnterTile(Tile))
        return class'APX_FlankForecast'.const.Blocked;
    World.GetTileData(Tile, Data);
    if (Data.FloorData.RampDirection != 0 || Data.DynamicWorldFlags != 0
        || World.IsWaterTile(Tile) || World.TileContainsAcid(Tile))
        return class'APX_FlankForecast'.const.Unknown;
    return class'APX_FlankForecast'.const.Supported;
}

/** Return the first cached edge property that precludes a plain movement cost. */
private static function name PlainEdgeRejection(const out PathingTraversalData Edge, bool bFound)
{
    if (bFound)
        return 'step_duplicate_edge';
    if (Edge.AStarG_Modifier != 0.0)
        return 'step_cost_modifier';
    if (Edge.bLargeUnitOnly || Edge.bPhasingUnitOnly)
        return 'step_unit_restriction';
    if (Edge.PathObject != none)
        return 'step_path_object';
    if (Edge.TraversalTypes.Length != 1)
        return 'step_traversal_count';
    if (Edge.TraversalTypes[0] != eTraversal_Normal)
        return 'step_traversal_type';
    return '';
}

/** Read the movement-tile cost of one adjacent plain edge, or report its first rejection. */
private static function float ReadPlainEdge(TTile FromTile, TTile ToTile,
    const out TileData FromData, const out TileData ToData, out name Reason)
{
    local float DeltaX, DeltaY;
    local PathingTraversalData Edge;
    local bool bFound;

    DeltaX = Abs(ToTile.X - FromTile.X);
    DeltaY = Abs(ToTile.Y - FromTile.Y);
    Reason = 'step_grid_geometry';
    if (FromTile.Z != ToTile.Z || DeltaX > 1 || DeltaY > 1 || DeltaX + DeltaY == 0)
        return -1.0;
    Reason = 'step_floor_height';
    if (Abs(FromData.FloorData.FloorLocation.Z - ToData.FloorData.FloorLocation.Z) > 0.01)
        return -1.0;
    Reason = 'step_neighbor_limit';
    if (FromData.FloorData.Neighbors.Length > 32)
        return -1.0;
    bFound = false;
    foreach FromData.FloorData.Neighbors(Edge)
    {
        if (Edge.Tile != ToTile)
            continue;
        Reason = PlainEdgeRejection(Edge, bFound);
        if (Reason != '')
            return -1.0;
        bFound = true;
    }
    if (!bFound)
    {
        Reason = 'step_missing_edge';
        return -1.0;
    }
    if (DeltaX + DeltaY == 2)
        return class'XComWorldData'.const.WORLD_StepSize_2D_Diagonal / class'XComWorldData'.const.WORLD_StepSize;
    return 1.0;
}

/** Check the one native candidate and return the first gate that settles its result. */
private static function int ReadCandidate(XComWorldData World, XComGameState_Unit OwnUnit,
    XComGameState_Unit Enemy, TTile Origin, TTile Destination, out array<TTile> Candidate,
    out float NativeCost, out name Reason)
{
    local array<ETraversalType> Traversals;
    local TileData FromData, ToData, EndData;
    local float EdgeCost, PlainCost;
    local int Index, TileStatus;
    local bool bFoundPath;
    local name EdgeReason;

    Reason = 'tile_unconfirmed';
    TileStatus = ReadTile(World, OwnUnit, Enemy, Destination, EndData);
    if (TileStatus != class'APX_FlankForecast'.const.Supported)
    {
        if (TileStatus == class'APX_FlankForecast'.const.Blocked)
            Reason = 'tile_blocked';
        return TileStatus;
    }
    if ((EndData.StaticFlags & CanEndMoveFlag) == 0)
        return class'APX_FlankForecast'.const.Unknown;
    World.GetTileData(Origin, FromData);
    if (FromData.FloorData.RampDirection != 0 || World.IsWaterTile(Origin))
        return class'APX_FlankForecast'.const.Unknown;
    Traversals.AddItem(eTraversal_Normal);
    NativeCost = -1.0;
    bFoundPath = class'X2PathSolver'.static.BuildNonUnitPath(Origin, Destination, Traversals,
        Candidate, MaxPathCost, NativeCost);
    if (!bFoundPath)
    {
        Reason = 'native_path_missing';
        return class'APX_FlankForecast'.const.Unknown;
    }
    if (Candidate.Length < 2 || Candidate.Length > MaxPathCost + 1
        || Candidate[0] != Origin || Candidate[Candidate.Length - 1] != Destination
        || !(NativeCost > 0.0 && NativeCost <= float(MaxPathCost)))
    {
        Reason = 'native_path_invalid';
        return class'APX_FlankForecast'.const.Unknown;
    }

    PlainCost = 0.0;
    EdgeReason = '';
    for (Index = 1; Index < Candidate.Length; ++Index)
    {
        if (Index == Candidate.Length - 1)
            ToData = EndData;
        else if (ReadTile(World, OwnUnit, Enemy, Candidate[Index], ToData) != class'APX_FlankForecast'.const.Supported)
            return class'APX_FlankForecast'.const.Unknown; // This path alone does not disprove another route.
        EdgeCost = ReadPlainEdge(Candidate[Index - 1], Candidate[Index], FromData, ToData, EdgeReason);
        if (EdgeCost <= 0.0)
        {
            Reason = EdgeReason;
            return class'APX_FlankForecast'.const.Unknown;
        }
        PlainCost += EdgeCost;
        FromData = ToData;
    }
    // Stock pathing compares traversal cost directly to eStat_Mobility.
    // Verify that the non-unit solver's cost uses the same plain-tile scale.
    if (Abs(NativeCost - PlainCost) > 0.001)
    {
        Reason = 'cost_mismatch';
        return class'APX_FlankForecast'.const.Unknown;
    }
    Reason = 'supported';
    return class'APX_FlankForecast'.const.Supported;
}

/** Return the route status and its reason. Path and movement cost require unchanged evidence. */
static function int Read(XComGameState_Unit OwnUnit, XComGameState_Unit Enemy,
    int HistoryIndex, TTile Origin, TTile Destination, out array<TTile> Path, out float PathCost,
    optional const out array<StateObjectReference> ObservedEnemies, optional out name Reason)
{
    local XComGameStateHistory History;
    local XComWorldData World;
    local array<TTile> Candidate;
    local int Rebuilds, Result;
    local float NativeCost;

    Path.Length = 0;
    PathCost = 0.0;
    Reason = 'snapshot_unconfirmed';
    History = `XCOMHISTORY;
    World = `XWORLD;
    if (History == none || World == none || `TACTICALRULES == none
        || HistoryIndex != History.GetCurrentHistoryIndex()
        || !AuthorizedFootEnemy(OwnUnit, Enemy, HistoryIndex, ObservedEnemies))
        return class'APX_FlankForecast'.const.Unknown;
    Reason = 'tile_unconfirmed';
    if (Origin != Enemy.TileLocation || Destination == Origin || Destination.Z != Origin.Z
        || FMax(Abs(Destination.X - Origin.X), Abs(Destination.Y - Origin.Y)) > float(MaxPathCost)
        || !class'APX_FullIntel'.static.CanPlanAtTile(OwnUnit, Origin) || !World.IsFloorTile(Origin))
        return class'APX_FlankForecast'.const.Unknown;
    Rebuilds = World.NumRebuilds;
    NativeCost = 0.0;
    Result = ReadCandidate(World, OwnUnit, Enemy, Origin, Destination, Candidate, NativeCost, Reason);
    if (History != `XCOMHISTORY || HistoryIndex != History.GetCurrentHistoryIndex()
        || World != `XWORLD || World.NumRebuilds != Rebuilds)
    {
        Reason = 'snapshot_unconfirmed';
        return class'APX_FlankForecast'.const.Unknown;
    }
    if (Result == class'APX_FlankForecast'.const.Supported)
    {
        Path = Candidate;
        PathCost = NativeCost;
    }
    return Result;
}
