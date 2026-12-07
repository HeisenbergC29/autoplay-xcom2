"""Verify one current terrain route and its nominal movement cost."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_flank_forecast as forecast
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import CHECKS, function_body


SOURCE = CLASSES / "APX_FlankRoute.uc"
CAN_END_MOVE = 1 << 21


@dataclass(frozen=True)
class Tile:
    """Stock grid coordinates for the bounded path fixture."""

    X: int
    Y: int = 0
    Z: int = 0


def build_reader(name, args, source, env):
    """Translate the source's native structs and scalar out parameters."""
    body = function_body(source, name)
    for uc, fixture in (
        ("APX_SquadPlanner", "Squad"), ("APX_FullIntel", "Intel"),
        ("X2PathSolver", "PathSolver"),
    ):
        body = body.replace(f"class'{uc}'.static.", f"{fixture}.")
    for constant in ("Supported", "Blocked", "Unknown"):
        body = body.replace(f"class'APX_FlankForecast'.const.{constant}", constant)
    body = body.replace("class'APX_FullIntel'.default.EnableFullIntel", "Intel.FullIntel")
    body = body.replace("class'XComWorldData'.const.WORLD_StepSize", "WorldStepSize")
    body = body.replace("for (Index = 1; Index < Candidate.Length; ++Index)",
                        "for Index in range(1, Candidate.Length)")
    if name == "ReadTile":
        body = body.replace("World.GetTileData(Tile, Data);", "Data = World.GetTileData(Tile, Data);")
        body = re.sub(r"return (Supported|Blocked|Unknown);", r"return (\1, Data);", body)
    if name == "ReadPlainEdge":
        body = re.sub(r"return ([^;]+);", r"return (\1, Reason, Modifier, RejectedTraversalCount);", body)
    if name == "ReadCandidate":
        body = "EndData = None; FromData = None; ToData = None;" + body
        body = body.replace("TileStatus = ReadTile(World, OwnUnit, Enemy, Destination, EndData);",
                            "TileStatus, EndData = ReadTile(World, OwnUnit, Enemy, Destination, EndData);")
        body = body.replace("TileStatus = ReadTile(World, OwnUnit, Enemy, Candidate[Index], ToData);",
                            "TileStatus, ToData = ReadTile(World, OwnUnit, Enemy, Candidate[Index], ToData);")
        body = body.replace("World.GetTileData(Origin, FromData);", "FromData = World.GetTileData(Origin, FromData);")
        body = body.replace("bFoundPath = PathSolver.BuildNonUnitPath(",
                            "bFoundPath, NativeCost = PathSolver.BuildNonUnitPath(")
        body = body.replace("EdgeCost = ReadPlainEdge(",
                            "EdgeCost, EdgeReason, EdgeModifier, RejectedTraversalCount = ReadPlainEdge(")
        body = re.sub(r"return (Supported|Blocked|Unknown|TileStatus);",
                      r"return (\1, NativeCost, Reason, MeasuredPlainCost, MeasuredModifierSum, MeasurementReason, RejectedTraversalCount);",
                      body)
    if name == "Read":
        body = "RejectedTraversalCount = 0;" + body
        body = body.replace("Result = ReadCandidate(",
                            "Result, NativeCost, Reason, MeasuredPlainCost, MeasuredModifierSum, "
                            "MeasurementReason, RejectedTraversalCount = ReadCandidate(")
        body = body.replace("Path = Candidate;", "Path = UCArray(Candidate);")
        body = re.sub(r"return (Unknown|Result);",
                      r"return (\1, tuple(Path), PathCost, Reason, DiagnosticSolverCost, "
                      r"DiagnosticPlainCost, DiagnosticModifierSum, DiagnosticMeasurementReason, DiagnosticRejectedTraversalCount);", body)
    return compile_fragment(name, args, body, env)


class FlankRouteTests(unittest.TestCase):
    """Drive the same route reader and cost gate on controlled native snapshots."""

    def setUp(self):
        """Create a fixed map, an authorized unit and a native cost double."""
        self.source = CHECKS.without_comments(SOURCE.read_text(encoding="utf-8-sig"))
        self.origin, self.midpoint, self.destination = Tile(0), Tile(1), Tile(2)
        self.known_units = [NS(ObjectID=2)]
        self.history_index = 8
        self.own = NS(ObjectID=1, IsEnemyUnit=lambda other: other is self.enemy)
        self.enemy_template = NS(UnitSize=1, bCanUse_eTraversal_Normal=True,
                                 bCanUse_eTraversal_Flying=False)
        self.enemy = NS(ObjectID=2, TileLocation=self.origin, GetMyTemplate=lambda: self.enemy_template,
                        IsAlive=lambda: True, IsIncapacitated=lambda: False, bRemovedFromPlay=False)
        self.objects = {1: self.own, 2: self.enemy}
        self.blocked_flag = set()
        self.occupied = set()
        self.impassable = set()
        self.unseen = set()
        self.geometry = {}
        self.set_route([self.origin, self.midpoint, self.destination], cost=2.0)
        self.solver = Mock(side_effect=self.build_path)
        self.history = NS(GetCurrentHistoryIndex=lambda: self.history_index,
                          GetGameStateForObjectID=lambda key, *args: self.objects.get(key))
        self.world = NS(NumRebuilds=4, IsFloorTile=lambda _: True, IsWaterTile=lambda _: False,
                        IsTileBlockedByUnitFlag=lambda tile, _: tile in self.blocked_flag,
                        AreOtherUnitsOnTile=lambda tile, _: tile in self.occupied,
                        CanUnitsEnterTile=lambda tile: tile not in self.impassable,
                        GetTileData=lambda tile, _: self.geometry[tile], TileContainsAcid=lambda _: False)
        self.intel = NS(FullIntel=True, GetKnownEnemies=lambda _, out: out.extend(self.known_units),
                        CanPlanAtTile=lambda _, tile: tile not in self.unseen)
        self.env = self.readers()

    def set_route(self, tiles, cost):
        """Populate the cached ordinary edges of a single native path."""
        self.tiles = tiles
        self.native_cost = cost
        self.geometry = {
            tile: NS(StaticFlags=CAN_END_MOVE,
                     FloorData=NS(FloorLocation=NS(Z=tile.Z * 64.0), RampDirection=0,
                                 Neighbors=UCArray()), DynamicWorldFlags=0)
            for tile in tiles
        }
        for before, after in zip(tiles, tiles[1:]):
            self.geometry[before].FloorData.Neighbors.AddItem(
                NS(Tile=after, AStarG_Modifier=0.0, bLargeUnitOnly=False,
                   bPhasingUnitOnly=False, PathObject=None, TraversalTypes=UCArray(["normal"])))

    def build_path(self, start, destination, traversals, path, max_cost, previous_cost):
        """Supply geometry and cost only for the expected single native query."""
        self.assertEqual((self.origin, self.destination), (start, destination))
        self.assertEqual(["normal"], traversals)
        self.assertEqual(32, max_cost)
        path.extend(self.tiles)
        return True, self.native_cost

    def readers(self):
        """Compile every reader method with explicit world and history boundaries."""
        names = {
            "AuthorizedFootEnemy": "OwnUnit,Enemy,HistoryIndex,ObservedEnemies=UCArray()",
            "ReadTile": "World,OwnUnit,Enemy,Tile,Data",
            "PlainEdgeRejection": "Edge,bFound,bMeasureModifiers=False",
            "ReadPlainEdge": "FromTile,ToTile,FromData,ToData,Reason=None,bMeasureModifiers=False,Modifier=0,"
                             "RejectedTraversalCount=99",
            "ReadCandidate": "World,OwnUnit,Enemy,Origin,Destination,Candidate,NativeCost,Reason=None,"
                             "MeasuredPlainCost=0,MeasuredModifierSum=0,MeasurementReason=None,RejectedTraversalCount=99",
            "Read": "OwnUnit,Enemy,HistoryIndex,Origin,Destination,Path,PathCost,ObservedEnemies=UCArray(),"
                    "Reason=None,DiagnosticSolverCost=0,DiagnosticPlainCost=0,DiagnosticModifierSum=0,"
                    "DiagnosticMeasurementReason=None,DiagnosticRejectedTraversalCount=99",
        }
        env = dict(Supported=1, Blocked=0, Unknown=-1, MaxPathCost=32, CanEndMoveFlag=CAN_END_MOVE,
                   XCOMHISTORY=self.history, XWORLD=self.world, TACTICALRULES=NS(GetLocalClientPlayerObjectID=lambda:77),
                   Intel=self.intel, Squad=NS(IsLocalSoldier=lambda actor, owner: actor is self.own and owner == 77),
                   eReturnType_Reference="reference", eTraversal_Normal="normal", INDEX_NONE=-1,
                   FMax=max, Abs=abs, WorldStepSize=96.0, WorldStepSize_2D_Diagonal=135.7645,
                   PathSolver=NS(BuildNonUnitPath=self.solver))
        for name, args in names.items():
            env[name] = build_reader(name, args, self.source, env)
        return env

    def read(self, origin=None, history=8, diagnostics=False):
        """Call the route entry with prefilled outputs to catch leaked evidence."""
        result = self.env["Read"](self.own, self.enemy, history, origin or self.origin,
                                  self.destination, UCArray([Tile(-1)]), 99.0,
                                  UCArray(), None, 99.0, 98.0, 97.0, "stale_measurement", 99)
        return result if diagnostics else result[:4]

    def test_authorizes_current_known_ground_unit(self):
        """A missing contact, flight or replaced reference cannot be inspected."""
        check = self.env["AuthorizedFootEnemy"]
        self.assertTrue(check(self.own, self.enemy, 8))
        self.enemy_template.bCanUse_eTraversal_Flying = True
        self.assertFalse(check(self.own, self.enemy, 8))
        self.enemy_template.bCanUse_eTraversal_Flying = False
        self.known_units.clear()
        self.assertFalse(check(self.own, self.enemy, 8))
        self.known_units.append(NS(ObjectID=2))
        self.objects[2] = NS()
        self.assertFalse(check(self.own, self.enemy, 8))

    def test_tile_distinguishes_confirmed_occupied_and_uncertain(self):
        """An occupancy mismatch or ambiguous foe under fog stays Unknown."""
        read_tile = self.env["ReadTile"]
        args = (self.world, self.own, self.enemy, self.destination, None)
        self.assertEqual(1, read_tile(*args)[0])
        self.blocked_flag.add(self.destination)
        self.assertEqual(-1, read_tile(*args)[0])
        self.occupied.add(self.destination)
        self.assertEqual(0, read_tile(*args)[0])
        self.intel.FullIntel = False
        self.assertEqual(-1, read_tile(*args)[0])

    def test_cached_edge_reports_the_first_unsupported_property(self):
        """Distinguish a duplicate from each material restriction in the cached edge."""
        classify = self.env["PlainEdgeRejection"]
        edge = self.geometry[self.origin].FloorData.Neighbors[0]
        cases = (
            ({}, False, ""),
            ({"AStarG_Modifier": 0.1}, True, "step_duplicate_edge"),
            ({"AStarG_Modifier": 0.1}, False, "step_cost_modifier"),
            ({"bLargeUnitOnly": True}, False, "step_unit_restriction"),
            ({"bPhasingUnitOnly": True}, False, "step_unit_restriction"),
            ({"PathObject": NS()}, False, "step_path_object"),
            ({"TraversalTypes": UCArray()}, False, "step_traversal_count"),
            ({"TraversalTypes": UCArray(["normal", "climb"])}, False, "step_traversal_count"),
            ({"TraversalTypes": UCArray(["climb"])}, False, "step_traversal_type"),
        )
        for changes, found, reason in cases:
            with self.subTest(changes=changes, found=found):
                self.assertEqual(reason, classify(NS(**(vars(edge) | changes)), found))

    def test_plain_edge_checks_geometry_and_neighbor_bounds(self):
        """Report a grid mismatch, unequal floor height or unusable cached neighborhood."""
        read_edge = self.env["ReadPlainEdge"]
        start, end = self.geometry[self.origin], self.geometry[self.midpoint]
        self.assertEqual((1.0, "", 0.0, -1), read_edge(self.origin, self.midpoint, start, end))
        for other in (Tile(1, Z=1), self.origin, Tile(2)):
            with self.subTest(other=other):
                self.assertEqual((-1.0, "step_grid_geometry", 0.0, -1), read_edge(self.origin, other, start, end))
        end.FloorData.FloorLocation.Z += 1.0
        self.assertEqual((-1.0, "step_floor_height", 0.0, -1), read_edge(self.origin, self.midpoint, start, end))
        end.FloorData.FloorLocation.Z -= 1.0
        edge = start.FloorData.Neighbors[0]
        for count, reason in ((33, "step_neighbor_limit"), (2, "step_duplicate_edge"), (0, "step_missing_edge")):
            with self.subTest(count=count):
                start.FloorData.Neighbors = UCArray([edge]*count)
                self.assertEqual((-1.0, reason, 0.0, -1), read_edge(self.origin, self.midpoint, start, end))

    def test_measurement_skips_only_modifier_rejection(self):
        """A modifier has a signed value only on an otherwise ordinary edge."""
        read_edge = self.env["ReadPlainEdge"]
        start, end = self.geometry[self.origin], self.geometry[self.midpoint]
        edge = start.FloorData.Neighbors[0]
        edge.AStarG_Modifier = -0.5
        args = (self.origin, self.midpoint, start, end)
        self.assertEqual((-1.0, "step_cost_modifier", 0.0, -1), read_edge(*args))
        self.assertEqual((1.0, "", -0.5, -1), read_edge(*args, None, True))
        edge.PathObject = NS()
        self.assertEqual((-1.0, "step_cost_modifier", 0.0, -1), read_edge(*args))
        self.assertEqual((-1.0, "step_path_object", 0.0, -1), read_edge(*args, None, True))

    def test_candidate_checks_native_cost_against_confirmed_edges(self):
        """The native path cannot claim a different movement scale."""
        read_candidate = self.env["ReadCandidate"]
        args = (self.world, self.own, self.enemy, self.origin, self.destination, UCArray(), 0.0)
        self.assertEqual((1, 2.0, "supported", 0.0, 0.0, "", -1), read_candidate(*args))
        self.native_cost = 3.0
        self.assertEqual((-1, 3.0, "cost_mismatch", 0.0, 0.0, "", -1),
                         read_candidate(*args[:-2], UCArray(), 0.0))

    def test_candidate_reports_invalid_native_path_and_edge_cost_modifier(self):
        """Different failures in a successful native query produce distinct reasons."""
        self.native_cost = 0.0
        self.assertEqual((-1, (), 0.0, "native_path_invalid"), self.read())
        self.native_cost = 2.0
        self.geometry[self.origin].FloorData.Neighbors[0].AStarG_Modifier = 0.1
        self.assertEqual((-1, (), 0.0, "step_cost_modifier"), self.read())
        self.assertEqual(2, self.solver.call_count)

    def test_e2e_first_failed_edge_wins_and_successful_edge_cannot_hide_unconfirmed_tile(self):
        """Keep the cost unpublished and preserve the original tile gate after a good edge."""
        self.destination = Tile(3)
        second = Tile(2)
        self.set_route([self.origin, self.midpoint, second, self.destination], cost=3.0)
        start = self.geometry[self.origin]
        edge = start.FloorData.Neighbors[0]
        self.geometry[self.midpoint].FloorData.Neighbors[0].TraversalTypes = UCArray(["climb"])
        start.FloorData.Neighbors.Length = 0
        self.assertEqual((-1, (), 0.0, "step_missing_edge"), self.read())
        start.FloorData.Neighbors.AddItem(edge)
        self.assertEqual((-1, (), 0.0, "step_traversal_type"), self.read())
        self.unseen.add(second)
        self.assertEqual((-1, (), 0.0, "tile_unconfirmed"), self.read())
        self.assertEqual(3, self.solver.call_count)

    def test_e2e_modifier_cost_measurement_preserves_uncertain_route(self):
        """Read the plain prefix and signed modifier using the single candidate search."""
        self.geometry[self.midpoint].FloorData.Neighbors[0].AStarG_Modifier = 0.5
        for solver_cost in (2.5, 2.0):
            with self.subTest(solver_cost=solver_cost):
                self.solver.reset_mock()
                self.native_cost = solver_cost
                self.assertEqual((-1, (), 0.0, "step_cost_modifier", solver_cost, 2.0, 0.5, "complete", -1),
                                 self.read(diagnostics=True))
                self.solver.assert_called_once()

    def test_e2e_first_traversal_rejection_count_survives_either_pass(self):
        """Report the exact count on the rejecting edge, even if later edges differ."""
        first = self.geometry[self.origin].FloorData.Neighbors[0]
        later = self.geometry[self.midpoint].FloorData.Neighbors[0]
        later.TraversalTypes = UCArray(["normal", "climb", "drop"])
        for modifier, outcome in ((0.0, "step_traversal_count"), (0.5, "step_cost_modifier")):
            with self.subTest(modifier=modifier):
                first.AStarG_Modifier = modifier
                first.TraversalTypes = UCArray()
                initial = self.read(diagnostics=True)
                self.assertEqual((-1, (), 0.0, outcome), initial[:4])
                self.assertEqual(0, initial[-1])
                first.TraversalTypes = UCArray(["normal"])
                subsequent = self.read(diagnostics=True)
                self.assertEqual((-1, (), 0.0, outcome), subsequent[:4])
                self.assertEqual(3, subsequent[-1])
        self.assertEqual(4, self.solver.call_count)
        first.TraversalTypes = UCArray()
        for invalidate in (self.rebuild, self.advance_history):
            with self.subTest(invalidate=invalidate):
                self.history_index = 8
                self.solver.side_effect = invalidate
                self.assertEqual((-1, (), 0.0, "snapshot_unconfirmed", 0.0, 0.0, 0.0, "", -1),
                                 self.read(diagnostics=True))

    def test_e2e_modifier_measurement_discards_both_sums_after_another_rejection(self):
        """Keep the original reason, and withhold the sums on unsupported geometry or tiles."""
        self.destination = Tile(3)
        second = Tile(2)
        self.set_route([self.origin, self.midpoint, second, self.destination], cost=3.5)
        first = self.geometry[self.origin].FloorData.Neighbors[0]
        later = self.geometry[self.midpoint].FloorData.Neighbors[0]
        first.AStarG_Modifier = 0.5
        expected = (-1, (), 0.0, "step_cost_modifier", 3.5, 0.0, 0.0)
        later.TraversalTypes = UCArray(["climb"])
        self.assertEqual((*expected, "step_traversal_type", 1), self.read(diagnostics=True))
        later.TraversalTypes = UCArray(["normal"])
        self.unseen.add(second)
        self.assertEqual((*expected, "tile_unconfirmed", -1), self.read(diagnostics=True))
        self.unseen.clear()
        self.impassable.add(second)
        self.assertEqual((*expected, "tile_blocked", -1), self.read(diagnostics=True))
        self.impassable.clear()
        first.AStarG_Modifier = 0.0
        later.AStarG_Modifier = 0.5
        first.PathObject = NS()
        self.assertEqual((-1, (), 0.0, "step_path_object", 0.0, 0.0, 0.0, "", -1),
                         self.read(diagnostics=True))
        self.assertEqual(4, self.solver.call_count)

    def test_e2e_modifier_sum_zero_is_distinct_from_unknown_or_stale(self):
        """Canceled modifiers are known zero; nonfinite or stale evidence is withheld."""
        first = self.geometry[self.origin].FloorData.Neighbors[0]
        first.AStarG_Modifier = 0.5
        self.geometry[self.midpoint].FloorData.Neighbors[0].AStarG_Modifier = -0.5
        self.assertEqual((-1, (), 0.0, "step_cost_modifier", 2.0, 2.0, 0.0, "complete", -1),
                         self.read(diagnostics=True))
        first.AStarG_Modifier = float("inf")
        self.assertEqual((-1, (), 0.0, "step_cost_modifier", 2.0, 0.0, 0.0, "modifier_sum_nonfinite", -1),
                         self.read(diagnostics=True))
        first.AStarG_Modifier = 0.5
        self.solver.side_effect = self.rebuild
        self.assertEqual((-1, (), 0.0, "snapshot_unconfirmed", 0.0, 0.0, 0.0, "", -1),
                         self.read(diagnostics=True))

    def test_e2e_different_paths_to_same_tile_change_nominal_ap(self):
        """A direct path fits at the AP boundary and a detour can require a dash."""
        first = self.read()
        self.assertEqual((1, tuple(self.tiles), 2.0, "supported"), first)
        self.set_route([self.origin, Tile(0, 1), Tile(1, 1), Tile(2, 1), self.destination], cost=4.0)
        second = self.read()
        self.assertEqual((1, tuple(self.tiles), 4.0, "supported"), second)
        self.assertEqual(2, self.solver.call_count)
        fixture = forecast.FlankForecastTests()
        fixture.setUp()
        fixture.enemy.GetCurrentStat.return_value = 2.0
        read_cost = fixture.env["ReadMovementCost"]
        self.assertEqual((1, 1), read_cost(fixture.enemy, fixture.movement, first[2], 2, 0))
        self.assertEqual((1, 2), read_cost(fixture.enemy, fixture.movement, second[2], 2, 0))

    def test_e2e_ordinary_diagonal_uses_native_cost(self):
        """A flat diagonal is supported when the exact graph edge and cost agree."""
        self.destination = Tile(1, 1)
        self.set_route([self.origin, self.destination], cost=135.7645 / 96.0)
        self.assertEqual((1, tuple(self.tiles), self.native_cost, "supported"), self.read())

    def test_e2e_blocked_tile_differs_from_search_limit_and_path_blocker(self):
        """Only terminal physical evidence proves this endpoint is blocked."""
        self.impassable.add(self.destination)
        self.assertEqual((0, (), 0.0, "tile_blocked"), self.read())
        self.solver.assert_not_called()
        self.impassable.clear()
        self.solver.side_effect = lambda *args: (False, -1.0)
        self.assertEqual((-1, (), 0.0, "native_path_missing"), self.read())
        self.solver.side_effect = self.build_path
        self.impassable.add(self.midpoint)
        self.assertEqual((-1, (), 0.0, "tile_unconfirmed"), self.read())

    def test_e2e_unconfirmed_tile_does_not_disclose_occupancy(self):
        """Under fog, the recorded reason is the same for occupancy and unconfirmed terrain."""
        self.intel.FullIntel = False
        self.unseen.add(self.destination)
        expected = (-1, (), 0.0, "tile_unconfirmed")
        self.assertEqual(expected, self.read())
        self.unseen.clear()
        self.blocked_flag.add(self.destination)
        self.occupied.add(self.destination)
        self.assertEqual(expected, self.read())
        self.solver.assert_not_called()

    def test_e2e_transit_floor_does_not_confirm_a_landing(self):
        """Only the endpoint needs the native permission to end a move there."""
        self.geometry[self.midpoint].StaticFlags = 0
        self.assertEqual((1, tuple(self.tiles), 2.0, "supported"), self.read())
        self.geometry[self.destination].StaticFlags = 0
        self.assertEqual((-1, (), 0.0, "tile_unconfirmed"), self.read())
        self.assertEqual(1, self.solver.call_count)

    def test_e2e_unknown_tile_path_or_snapshot_never_leaks_cost(self):
        """Unseen tiles and epoch changes invalidate the whole result."""
        self.unseen.add(self.midpoint)
        self.assertEqual((-1, (), 0.0, "tile_unconfirmed"), self.read())
        self.unseen.clear()
        self.assertEqual((-1, (), 0.0, "tile_unconfirmed"), self.read(origin=Tile(-1)))
        self.assertEqual((-1, (), 0.0, "snapshot_unconfirmed"), self.read(history=7))
        self.solver.side_effect = self.rebuild
        self.assertEqual((-1, (), 0.0, "snapshot_unconfirmed"), self.read())
        self.solver.side_effect = self.advance_history
        self.assertEqual((-1, (), 0.0, "snapshot_unconfirmed"), self.read())

    def rebuild(self, *args):
        """Change only the terrain generation while the path is being read."""
        self.world.NumRebuilds += 1
        return self.build_path(*args)

    def advance_history(self, *args):
        """Invalidate the current frame while the native candidate is in flight."""
        self.history_index += 1
        return self.build_path(*args)


class FlankCostSDKContracts(unittest.TestCase):
    """Check that the stock source still exposes the reader's cost anchors."""

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "Private SDK sources unavailable")
    def test_native_mobility_and_non_unit_path_contract(self):
        """The HUD compares stock path cost to mobility, and the solver has no unit input."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        pawn = (root / "XComPathingPawn.uc").read_text(encoding="utf-8-sig")
        solver = (root / "X2PathSolver.uc").read_text(encoding="utf-8-sig")
        ai = (root / "X2AIBTDefaultActions.uc").read_text(encoding="utf-8-sig")
        world = (root / "XComWorldData.uc").read_text(encoding="utf-8-sig")
        self.assertIn("GetPathCostToTile(PathEnd) > ActiveUnitState.GetCurrentStat(eStat_Mobility)", pawn)
        self.assertIn("GetCurrentStat(eStat_Mobility) * World.World_StepSize", ai)
        self.assertRegex(world, r"TileDataCanEndMoveOnTile\s*=\s*1 << 21")
        declaration = solver.split("native static function bool BuildNonUnitPath(", 1)[1].split(";", 1)[0]
        self.assertIn("optional int MaxCost", declaration)
        self.assertIn("out float PathCost", declaration)
        self.assertNotIn("XComGameState_Unit", declaration)

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "Private SDK sources unavailable")
    def test_cached_traversal_list_and_native_path_outputs(self):
        """Anchor the edge list and verify the solver reports no selected traversal."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        core = (root / "XGTacticalGameCoreNativeBase.uc").read_text(encoding="utf-8-sig")
        solver = (root / "X2PathSolver.uc").read_text(encoding="utf-8-sig")
        edge = core.split("struct native PathingTraversalData", 1)[1].split("struct native FloorTileData", 1)[0]
        self.assertRegex(edge, r"var init array<ETraversalType>\s+TraversalTypes;")
        declaration = solver.split("native static function bool BuildNonUnitPath", 1)[1].split(";", 1)[0]
        self.assertEqual(["AllowedTraversalTypes", "Path", "PathCost"],
                         re.findall(r"\bout (?:array<\w+>|float)\s+(\w+)", declaration))
        self.assertIn("const out array<ETraversalType> AllowedTraversalTypes", declaration)


if __name__ == "__main__":
    unittest.main()
