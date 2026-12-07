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

/** Return the first unsupported edge property. Measurement may skip only the modifier veto.
 * The SDK non-unit solver returns tiles and cost. It exposes no selected edge
 * traversal and documents no interpretation of empty or composite cached lists.
 */
private static function name PlainEdgeRejection(const out PathingTraversalData Edge, bool bFound,
    bool bMeasureModifiers)
{
    if (bFound)
        return 'step_duplicate_edge';
    if (!bMeasureModifiers && Edge.AStarG_Modifier != 0.0)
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

/** Read the base tile cost and cached modifier, or report the first edge rejection.
 * On a traversal veto, return the rejected edge's exact list length. A value
 * of -1 means the edge was not rejected by either traversal check.
 */
private static function float ReadPlainEdge(TTile FromTile, TTile ToTile,
    const out TileData FromData, const out TileData ToData, out name Reason,
    bool bMeasureModifiers, out float Modifier, out int RejectedTraversalCount)
{
    local float DeltaX, DeltaY, EdgeModifier;
    local PathingTraversalData Edge;
    local bool bFound;

    DeltaX = Abs(ToTile.X - FromTile.X);
    DeltaY = Abs(ToTile.Y - FromTile.Y);
    Modifier = 0.0;
    RejectedTraversalCount = -1;
    EdgeModifier = 0.0;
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
        Reason = PlainEdgeRejection(Edge, bFound, bMeasureModifiers);
        if (Reason != '')
        {
            if (Reason == 'step_traversal_count' || Reason == 'step_traversal_type')
                RejectedTraversalCount = Edge.TraversalTypes.Length;
            return -1.0;
        }
        bFound = true;
        EdgeModifier = Edge.AStarG_Modifier;
    }
    if (!bFound)
    {
        Reason = 'step_missing_edge';
        return -1.0;
    }
    Modifier = EdgeModifier;
    if (DeltaX + DeltaY == 2)
        return class'XComWorldData'.const.WORLD_StepSize_2D_Diagonal / class'XComWorldData'.const.WORLD_StepSize;
    return 1.0;
}

/** Read one solver path. Keep the modifier rejection as the route reason and
 * return the measurement outcome separately. A failed measurement leaves both sums unset.
 * A traversal veto in either pass retains the count from the edge that stopped it.
 */
private static function int ReadCandidate(XComWorldData World, XComGameState_Unit OwnUnit,
    XComGameState_Unit Enemy, TTile Origin, TTile Destination, out array<TTile> Candidate,
    out float NativeCost, out name Reason, out float MeasuredPlainCost, out float MeasuredModifierSum,
    out name MeasurementReason, out int RejectedTraversalCount)
{
    local array<ETraversalType> Traversals;
    local TileData FromData, ToData, EndData;
    local float EdgeCost, PlainCost, EdgeModifier, ModifierSum;
    local int Index, TileStatus;
    local bool bFoundPath, bMeasureModifiers;
    local name EdgeReason;

    Reason = 'tile_unconfirmed';
    MeasuredPlainCost = 0.0;
    MeasuredModifierSum = 0.0;
    MeasurementReason = '';
    RejectedTraversalCount = -1;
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
    ModifierSum = 0.0;
    EdgeModifier = 0.0;
    bMeasureModifiers = false;
    EdgeReason = '';
    for (Index = 1; Index < Candidate.Length; ++Index)
    {
        if (Index == Candidate.Length - 1)
            ToData = EndData;
        else
        {
            TileStatus = ReadTile(World, OwnUnit, Enemy, Candidate[Index], ToData);
            if (TileStatus != class'APX_FlankForecast'.const.Supported)
            {
                if (bMeasureModifiers)
                {
                    MeasurementReason = 'tile_unconfirmed';
                    if (TileStatus == class'APX_FlankForecast'.const.Blocked)
                        MeasurementReason = 'tile_blocked';
                }
                return class'APX_FlankForecast'.const.Unknown; // Another route may still exist.
            }
        }
        EdgeCost = ReadPlainEdge(Candidate[Index - 1], Candidate[Index], FromData, ToData,
            EdgeReason, bMeasureModifiers, EdgeModifier, RejectedTraversalCount);
        if (EdgeCost <= 0.0 && !bMeasureModifiers)
        {
            Reason = EdgeReason;
            if (Reason != 'step_cost_modifier')
                return class'APX_FlankForecast'.const.Unknown;
            // Reuse the cached tiles at this step, then finish the same solver path.
            bMeasureModifiers = true;
            EdgeCost = ReadPlainEdge(Candidate[Index - 1], Candidate[Index], FromData, ToData,
                EdgeReason, true, EdgeModifier, RejectedTraversalCount);
        }
        if (EdgeCost <= 0.0)
        {
            MeasurementReason = EdgeReason;
            return class'APX_FlankForecast'.const.Unknown;
        }
        PlainCost += EdgeCost;
        ModifierSum += EdgeModifier;
        FromData = ToData;
    }
    if (bMeasureModifiers)
    {
        // A NaN or an overflowed sum cannot support a numeric comparison.
        if (ModifierSum - ModifierSum == 0.0)
        {
            MeasuredPlainCost = PlainCost;
            MeasuredModifierSum = ModifierSum;
            MeasurementReason = 'complete';
        }
        else
            MeasurementReason = 'modifier_sum_nonfinite';
        return class'APX_FlankForecast'.const.Unknown;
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

/** Return route status and reason. Only supported routes supply a movement cost.
 * The diagnostic solver cost is positive only after a stable modifier rejection.
 * The diagnostic reason reports a complete measurement or the first rejected tile,
 * edge or sum. A positive diagnostic plain cost means both sums cover the full candidate.
 * The diagnostic traversal count is -1 without a stable traversal veto. Zero means
 * the rejected edge had an empty list.
 */
static function int Read(XComGameState_Unit OwnUnit, XComGameState_Unit Enemy,
    int HistoryIndex, TTile Origin, TTile Destination, out array<TTile> Path, out float PathCost,
    optional const out array<StateObjectReference> ObservedEnemies, optional out name Reason,
    optional out float DiagnosticSolverCost, optional out float DiagnosticPlainCost,
    optional out float DiagnosticModifierSum, optional out name DiagnosticMeasurementReason,
    optional out int DiagnosticRejectedTraversalCount)
{
    local XComGameStateHistory History;
    local XComWorldData World;
    local array<TTile> Candidate;
    local int Rebuilds, Result, RejectedTraversalCount;
    local float NativeCost, MeasuredPlainCost, MeasuredModifierSum;
    local name MeasurementReason;

    Path.Length = 0;
    PathCost = 0.0;
    DiagnosticSolverCost = 0.0;
    DiagnosticPlainCost = 0.0;
    DiagnosticModifierSum = 0.0;
    DiagnosticMeasurementReason = '';
    DiagnosticRejectedTraversalCount = -1;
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
    MeasuredPlainCost = 0.0;
    MeasuredModifierSum = 0.0;
    MeasurementReason = '';
    Result = ReadCandidate(World, OwnUnit, Enemy, Origin, Destination, Candidate, NativeCost, Reason,
        MeasuredPlainCost, MeasuredModifierSum, MeasurementReason, RejectedTraversalCount);
    if (History != `XCOMHISTORY || HistoryIndex != History.GetCurrentHistoryIndex()
        || World != `XWORLD || World.NumRebuilds != Rebuilds)
    {
        Reason = 'snapshot_unconfirmed';
        return class'APX_FlankForecast'.const.Unknown;
    }
    DiagnosticRejectedTraversalCount = RejectedTraversalCount;
    if (Result == class'APX_FlankForecast'.const.Supported)
    {
        Path = Candidate;
        PathCost = NativeCost;
    }
    if (Reason == 'step_cost_modifier')
    {
        DiagnosticSolverCost = NativeCost;
        DiagnosticPlainCost = MeasuredPlainCost;
        DiagnosticModifierSum = MeasuredModifierSum;
        DiagnosticMeasurementReason = MeasurementReason;
    }
    return Result;
}
