"""Run v193 contact fields and movement competition with native SDK answers supplied by doubles."""
import re
from types import SimpleNamespace as NS
import unittest

import test_shared_approach as shared
import test_routine_contact_budget_v55 as routes
from test_melee_additional_contact import CONTACT, Tile, UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body


def bind_fields(geometry, rules):
    """Reuse the actual v192 patrol projection and group checks. Adapt UC instance data and native out values."""
    source = CONTACT.read_text()
    state = NS(Fields=UCArray(), Observers=UCArray())
    env = dict(vars(geometry.uc), State=state, TACTICALRULES=rules, eTeam_XCom=1, CT_None=0,
               Min=min, Max=max, CellDefaults=lambda: NS(EntryGroup=0, bForecast=False),
               ObserverDefaults=lambda: NS(Directions=UCArray(), Detection=0))
    properties = "FieldMover FieldWorld FieldHistory FieldFrame FieldRebuilds bFieldIncomplete Observers Fields ForecastRays RoadBand RoadGroup LandingBand LandingGroup"
    for name, args in (
        ("FieldIsCurrent", ""), ("AddFieldObserver", "UnitID"),
        ("BeginFields", "Soldier,KnownUnits,bComplete,HistoryIndex"),
        ("EntryWitness", "Tile"), ("ApproachWitness", "Observer,Goal,Tile"),
        ("ForecastWitness", "Tile"), ("ReadField", "Tile,bLanding"),
        ("RouteBand", "Path"), ("RankField", "Band,Value,Threshold,ChargedStatus"),
        ("DescribeFields", "Path"),
    ):
        body = function_body(source, name)
        for old, new in (
                ("class'APX_FullIntel'.default.", "FullIntel."),
                ("class'XComGameState_Unit'", "'unit'"),
                ("local int Index, Result;", "Result = 0;"),
                ("local int Segment, Result;", "Result = 0; Angle = 0;"),
                ("local int Result, Exposure;", "Result = 0;"),
                ("local ContactObserver Observer;", "Observer = ObserverDefaults();"),
                ("local ContactField Cell;", "Cell = CellDefaults();"),
                ("for (Segment = 1; Segment <= 2; ++Segment)", "for Segment in (1, 2)"),
                ("for (Step = 1; Step < Path.Length - 1; ++Step)", "for Step in range(1, Path.Length - 1)"),
                ("if (!FieldWorld.CanSeeTileToTile(Sample, Tile, Info))",
                 "Visible, Info = FieldWorld.CanSeeTileToTile(Sample, Tile); if (!Visible)")):
            body = body.replace(old, new)
        body = re.sub(r"\b(" + "|".join(properties.split()) + r")\b", r"State.\1", body)
        env[name] = compile_fragment(name, args, body, env)
    return NS(**env)


class FieldCases(unittest.TestCase):
    """Use one unengaged patrol and a second group that already fights the player."""

    def setUp(self):
        """One movable patrol has a recent goal. The soldier is one step from an exposed stop."""
        geometry = self.geometry = shared.SharedApproach()
        geometry.setUp()
        self.s = geometry.s
        self.s.GetTeam = lambda: 1
        self.s.CanTakeCover = lambda: True
        self.s.GetCurrentStat = lambda _: 6
        self.s.GetMaxStat = lambda _: 6
        self.s.GetMyTemplate = lambda: NS(bCanTakeCover=False)
        self.s.NumActionPoints = lambda: 2
        self.start = geometry.start
        self.end = Tile(22, 17, 1)
        self.safe = Tile(21, 16, 1)
        self.fx = geometry.fx
        self.enemy = self.fx.detector
        self.fx.target.GetVisibilityRadius = lambda: 5
        self.enemy.TileLocation = Tile(28, 17, 1)
        self.enemy.GetVisibilityRadius = lambda: 3
        self.enemy.GetCurrentStat = lambda _: 6
        self.fx.groups[41].IsEngaged = lambda: True
        self.fx.groups[42].IsEngaged = lambda: False
        self.fx.groups[42].GetUnitMidpoint = lambda _: (True, self.enemy.TileLocation)
        self.world = geometry.world
        self.world.NumRebuilds = 0
        self.world.GetCoverTypeForTarget = lambda *_: 0
        self.goal(Tile(17, 17, 1))
        self.viewers = {}
        self.reads = []
        self.rules = NS(GetLocalClientPlayerObjectID=lambda: 5, VisibilityMgr=NS(GetAllViewersOfLocation=self.view))
        self.map = bind_fields(geometry, self.rules)
        self.begin()

    def goal(self, tile):
        """Publish an eligible recent destination in actual world units."""
        group = self.fx.groups[42]
        group.TurnCountForLastDestination = 10
        group.CurrentTargetLocation = self.world.GetPositionFromTileCoordinates(tile)

    def view(self, tile, output, kind, frame):
        """A viewer list is distinct from a ray and keyed by the full XYZ tile."""
        self.assertEqual((kind, frame), ("unit", 37))
        self.reads.append(tile)
        output.extend(self.viewers.get(tile, []))

    def observe(self, tile, enemy=25, distance=100, basic=True):
        """Set the stock basic-sight flag independently of straight-line geometry."""
        self.viewers.setdefault(tile, []).append(NS(SourceID=enemy, bVisibleBasic=basic,
                                                     DefaultTargetDist=distance ** 2))

    def begin(self, complete=True):
        """Discard the last mover's history and cached results."""
        self.map.BeginFields(self.s, self.fx.known, complete, 37)

    def route(self, *steps):
        """Evaluate only steps after the occupied start."""
        return self.map.RouteBand(UCArray([self.start, *steps]))

    def test_projected_turn_and_height(self):
        """Only one of two possible stops intersects a sampled patrol direction."""
        self.assertTrue(self.map.FieldIsCurrent())
        self.assertEqual([42], [o.GroupID for o in self.map.State.Observers])
        observer = self.map.State.Observers[0]
        self.assertEqual(1, self.map.ApproachWitness(observer, observer.Directions[0], self.end))
        self.assertEqual(42, self.map.ForecastWitness(self.end))
        self.assertEqual(1, self.route(self.end))
        self.assertEqual(0, self.route(self.safe))
        self.assertEqual(0, self.route(Tile(22, 17, 2)))
        self.goal(Tile(35, 18, 1))
        self.begin()
        self.assertEqual(0, self.route(self.end))

    def test_group_contact_is_not_mutual_sight(self):
        """An engaged group is irrelevant. Basic visibility of a new observer beats forecasts."""
        self.observe(self.end, enemy=10)
        self.observe(self.end, basic=False)
        self.assertEqual(0, self.map.EntryWitness(self.end))
        self.assertEqual(1, self.route(self.end))
        self.observe(self.end)
        self.fx.known.reverse()
        self.begin()
        self.assertEqual(42, self.map.EntryWitness(self.end))
        self.assertEqual(2, self.route(self.end))
        self.fx.groups[42].IsEngaged = lambda: True
        self.begin()
        self.assertEqual(0, self.route(self.end))

    def test_concealed_mover_and_stationary_cover(self):
        """Entering detection ignores cover. A moving observer must flank a hidden stationary unit."""
        self.s.IsConcealed.return_value = True
        self.s.GetConcealmentDetectionDistance.return_value = 192
        self.world.GetCoverTypeForTarget = lambda *_: 1
        self.observe(self.end, distance=193)
        self.begin()
        self.assertEqual(0, self.route(self.end))
        self.world.GetCoverTypeForTarget = lambda *_: 0
        self.begin()
        self.assertEqual(1, self.route(self.end))
        self.observe(self.end, distance=192)
        self.world.GetCoverTypeForTarget = lambda *_: 1
        self.begin()
        self.assertEqual(2, self.route(self.end))
        self.s.UnitBreaksConcealment.return_value = False
        self.begin()
        self.assertEqual(0, self.route(self.end))

    def test_crossing_cache_and_witness(self):
        """Reuse only the current sight read when a crossing becomes a destination."""
        self.assertEqual(0, self.route(self.end, self.safe))
        self.assertEqual(1, self.route(self.end))
        self.assertEqual(1, self.reads.count(self.end))
        self.observe(self.end)
        self.begin()
        self.assertEqual(2, self.route(self.end, self.safe))
        detail = self.map.DescribeFields(UCArray([self.start, self.end, self.safe]))
        self.assertIn("crossing=2 crossing_group=42 landing=0 landing_group=0", detail)
        self.assertIn("tile=21,16,1 band=2", detail)
        self.assertEqual(2, self.reads.count(self.end))

    def test_missing_data_budgets_and_freshness(self):
        """No goal, no frame, missing observer, unsupported footprint or exhaustion cannot certify green."""
        self.fx.groups[42].TurnCountForLastDestination = 0
        self.begin()
        self.assertEqual(-1, self.route(self.end))
        self.assertEqual(0, self.route(Tile(1, 1, 1)))
        self.begin(False)
        self.assertEqual(-1, self.route(self.safe))
        self.goal(Tile(15, 17, 1))
        self.begin()
        self.map.State.ForecastRays = 96
        self.assertEqual(-1, self.route(self.end))
        self.map.AddFieldObserver(777)
        self.assertEqual(-1, self.route(self.safe))
        self.observe(self.start)
        self.assertEqual(-1, self.map.RouteBand(UCArray([self.safe, self.end])))
        self.enemy.UnitSize = 2
        self.begin()
        self.assertEqual(-1, self.route(self.safe))
        self.enemy.UnitSize = 1
        self.begin()
        for i in range(48):
            self.assertEqual(i, self.map.ReadField(Tile(i, 2, 1), False))
        self.assertEqual(-1, self.route(self.safe))
        self.world.NumRebuilds += 1
        self.assertEqual(-1, self.route(Tile(1, 2, 1)))
        self.begin()
        self.fx.index += 1
        self.assertFalse(self.map.FieldIsCurrent())
        self.fx.index -= 1
        self.rules.GetLocalClientPlayerObjectID = lambda: 6
        self.assertEqual(-1, self.route(self.end))

    def test_rank_is_soft_and_never_charges_twice(self):
        """Monotonic ranks preserve the threshold and existing penalties."""
        rank = self.map.RankField
        self.assertEqual([6, 8.8, 10.4, 12], [rank(band, 12, 4, 0) for band in [2, 1, -1, 0]])
        for band in (2, 1, -1, 0):
            self.assertEqual(3, rank(band, 3, 4, 0))
            self.assertEqual(12, rank(band, 12, 4, 1))
        self.assertEqual(12, rank(-1, 12, 4, -1))

    def competition(self, prefix, candidates, **options):
        """Combine actual prefix, local sampling, hazard and controller comparison with the same mover and detectors."""
        selection = routes.RoutineContactBudgetTests()
        selection.setUp()
        selection.fixture.refs = self.fx.known
        selection.assess_with_slot.__globals__.update(XWORLD=self.world, XCOMHISTORY=self.fx.history,
            VSizeSq=lambda vector: vector.norm2(), METERSTOUNITS=lambda meters: 64 * meters)
        chosen = selection.choose_route(self.s, prefix, candidates, [1024, 128, 512], [],
                                        tile_map=self.map, **options)
        found, path, score, routine, ticket = chosen
        if not found:
            return []
        proposal = NS(unit=self.s, found=found, path=path, score=score, routine=routine, ticket=ticket)
        winner, result, _, _ = selection.controller_selection([proposal])
        self.assertIs(winner, self.s)
        return result

    def test_prefix_reconsidered_unless_urgent(self):
        """A patrol approaching the usual prefix creates a choice. Hazard and timer still win."""
        prefix, alternative = [self.start, self.end], [self.start, self.safe]
        self.assertEqual(alternative, self.competition(prefix, [alternative]))
        self.assertEqual(prefix, self.competition(prefix, [alternative], hazards=[self.safe]))
        self.assertEqual(prefix, self.competition(prefix, [alternative], deadline=True))
        self.assertEqual([], self.competition(prefix, [], second=True))

    def test_combat_comparison_before_controller_selection(self):
        """The lower raw score may win before squad selection. The only possible route remains usable."""
        first, next_path = [self.start, self.end], [self.start, self.safe]
        kwargs = dict(gains={self.end: 16, self.safe: 13}, immediate_threats=True, prioritize=False)
        for candidates in ([first, next_path], [next_path, first]):
            self.assertEqual(next_path, self.competition([], candidates, **kwargs))
        self.assertEqual(first, self.competition([], [first], **kwargs))
        self.observe(self.end)
        self.begin()
        self.assertEqual(next_path, self.competition([], [first, next_path], **kwargs))
        self.assertEqual(first, self.competition([], [first, next_path], rejected=[self.safe], **kwargs))

    def test_lost_snapshot_and_out_of_budget(self):
        """Never consume the optional second move on incomplete forecasts."""
        self.begin(False)
        prefix = [self.start, self.end]
        self.assertEqual([], self.competition(prefix, [[self.start, self.safe]], second=True))
        self.assertEqual(prefix, self.competition(prefix, []))
