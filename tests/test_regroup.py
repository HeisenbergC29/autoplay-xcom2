"""Formation scoring and actual local route qualification on split squads."""
import math
import unittest
from types import SimpleNamespace as NS

import test_routine_contact_budget_v55 as routes
from test_live_unit_stats import UCArray
from test_ui_gating import function_body


def formation(units=(), distance=math.dist, spacing=0):
    """Run the shipped helpers with native location and affiliation reads supplied."""
    env = dict(Allies=units, Local=lambda ally, player: ally.player == player and ally.able,
               TileDistance=distance, Max=max, FMin=min, FMax=max,
               SquadPositionScore=lambda *_: spacing, Radius=3,
               NearestSupportDistance=lambda _, point: min(distance(point, a.TileLocation) for a in units))
    for name, args in (("CollectRallyPositions", "Mover, Positions"),
                       ("SquadStretch", "Position, Positions"),
                       ("RallyGain", "Mover, Destination, Positions, InitialStretch, InitialSpacing")):
        body = function_body(routes.MISSION.read_text(), name)
        body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Ally)",
                            "foreach Allies(Ally)").replace("class'APX_SquadPlanner'.static.IsLocalSoldier", "Local")
        body = body.replace("default.SquadAreaRiskRadiusTiles", "Radius")
        env[name] = routes.compile_fragment(name, args, body, env)
    return NS(**env)


class FormationTests(unittest.TestCase):
    """Exercise different geometries and distinguish detours from legal progress."""

    def test_roster_and_split_pairs(self):
        """Keep spent allies, reject the mover, hostiles and inactive units."""
        allies = [NS(ObjectID=i, player=int(i != 4), able=i != 5, TileLocation=(x, 0), AP=0)
                  for i, x in enumerate([0, 7, 24, 31, 5, 6])]
        view = formation(allies)
        mover = NS(ObjectID=0, GetAssociatedPlayerID=lambda: 1, IsFriendlyUnit=lambda _: True)
        positions = UCArray([99])
        view.CollectRallyPositions(mover, positions)
        self.assertEqual(positions, [(7, 0), (24, 0), (31, 0)])
        self.assertAlmostEqual(view.SquadStretch((0, 0), positions), (21 + 35 / 3) / 2)
        self.assertEqual(view.SquadStretch((0, 0), UCArray()), 0)

    def test_two_layouts_spacing_and_height(self):
        """Material contraction can recover a lateral route without clustering."""
        for origin, target, others in [((29,22,1), (22,19,1), [(27,14,1), (27,5,1)]),
                ((10,20,1), (16,13,1), [(29,8,1), (24,10,0), (31,2,1), (16,21,1)])]:
            view = formation([NS(TileLocation=x) for x in others])
            points = UCArray(others)
            stretch = view.SquadStretch(origin, points)
            self.assertGreater(view.RallyGain(None, target, points, stretch, 0), 4)
            for tile, spacing in [(others[0], 0), (origin, 0), (target, 1)]:
                self.assertEqual(view.RallyGain(None, tile, points, stretch, spacing), 0)

    def test_wide_prefix_and_only_exit(self):
        """Prefer a compact step but retain the only usable prefix."""
        suite = routes.RoutineContactBudgetTests()
        for candidates, expected in (([], -300), ([[0,-100]], -100), ([[0,-400]], -300)):
            suite.setUp()
            result = suite.choose_route(suite.fixture.soldier(), [0,-200,-300],
                candidates, [64,128,512], [], spread=lambda tile, _: abs(tile) / 100)
            self.assertTrue(result[0])
            self.assertEqual(result[1][-1], expected)

    def test_rally_through_route_selection(self):
        """A detour cannot spend reserve AP, bypass memory, use a fallback or cross danger."""
        suite = routes.RoutineContactBudgetTests()
        for options in ({}, dict(hazards=[-100]), dict(local_risk=1), dict(cover_risk=1),
                        dict(blue_checks=(lambda *_: False, lambda *_: True)),
                        dict(tempo=NS(PenaltyFor=lambda *_: 3)), dict(rejected=[-200])):
            suite.setUp()
            field = NS(PlanningBand=lambda _: 0, RankField=lambda _, value, *__: value)
            evidence = []
            actor = suite.fixture.soldier()
            actor.GetMyTemplate = lambda: NS(bCanTakeCover=True)
            result = suite.choose_route(actor, [], [[0,-100,-200]],
                [64,128,512], [], local_gain=-9, tile_map=field, evidence=evidence,
                rally=lambda *_: 12, **options)
            self.assertEqual(result[0], not options, options)
            if result[0]:
                self.assertIn("formation=rally", evidence[0])
                self.assertEqual(result[4], 0)
