"""#394. Run the pre-contact comparison, controller and chosen record on a pair-count tie."""
from itertools import permutations
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import test_precontact_poison as base
from test_live_unit_stats import UCArray, UnitFixture


class TripleTests(unittest.TestCase):
    """Use one installed cylinder and two qualified routes with equal pair reductions."""

    def setUp(self):
        """Four soldiers start at 0, 4.5, 7.5 and 13.5 meters on a line, with a 4 m radius."""
        self.c = base.PreContactPoisonTests()
        self.c.setUp()
        self.opening, self.ordinary, self.alternate = self.c.weapon_preparation_proposals()
        self.fixed = UnitFixture(14, "Fourth")
        self.c.prepare_unit(self.fixed)
        self.fixed.TileLocation = base.Tile(288)
        self.c.roster.append(self.fixed)
        self.c.history.objects[14] = self.fixed
        for candidate, start, end in ((self.opening, 0, 96), (self.ordinary, 864, 1056),
                                      (self.alternate, 480, 576)):
            candidate.unit.TileLocation = base.Tile(start)
            candidate.path = UCArray([base.Tile(start), base.Tile(end)])
        self.c.install_primary(self.ordinary.unit, 2, reaction=True)
        self.c.install_primary(self.alternate.unit, 1)
        self.c.blocked_weapon_positions.add(self.ordinary.unit.TileLocation)

    def choose(self, reverse=False, **kwargs):
        """Run the same proposal retention, dispatch description and recorder as the controller tests."""
        moves = [self.ordinary, self.alternate]
        remaining = kwargs.setdefault("budget_remaining", [1024, 128, 64, 64])
        pick, _ = self.c.controller([self.opening] + (moves[::-1] if reverse else moves), **kwargs)
        logs = self.c.chosen_record(pick, remaining)
        self.assertEqual(1, len(logs))
        return pick, logs[0]

    def test_equal_pair_counts_do_not_hide_a_three_unit_field_without_support(self):
        """Moving 12 leaves a triple, moving 13 leaves three links in a chain with no triple."""
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                pick, log = self.choose(reverse)
                self.assertIn("pairs_current=4 pairs_opening=4 pairs_prepared=3", log)
                self.assertEqual(13, pick[0].ObjectID)
                self.assertEqual((self.alternate.path, 45, True), (pick[1], pick[2], pick[5]))
                self.assertIn("field_first_unit=12 field_alternate_unit=13", log)
                self.assertIn("field_peak_first=3 field_peak_alternate=2 field_choice=alternate", log)
                self.assertNotIn("primary_action_preserved=true", log.lower())
        self.c.weapon_sight.assert_not_called()

    def test_controller_distinguishes_two_triangles_with_three_pairs_each(self):
        """One triangle fits a single disk, the other only has pairwise intersections."""
        locations = {0: (0, 0), 96: (1.5, 0), 288: (7.5, 0), 480: (3.75, 5),
                     576: (3.75, -6.5), 864: (3.75, 12), 1056: (3.75, 15)}
        self.c.world.GetPositionFromTileCoordinates = lambda tile: base.Vector(
            *locations.get(tile, (float(tile)/64, 0))) * 64
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                pick, log = self.choose(reverse)
                self.assertEqual(13, pick[0].ObjectID)
                self.assertIn("pairs_current=4 pairs_opening=4 pairs_prepared=3", log)
                self.assertIn("field_peak_first=3 field_peak_alternate=2 field_choice=alternate", log)

    def test_tied_ordinary_scores_and_exhausted_los(self):
        """Both candidate orders break a score tie without spending any path or LOS budget."""
        self.alternate.score = self.ordinary.score
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                budget = [1024, 128, 0, 64]
                pick, log = self.choose(reverse, budget_remaining=budget)
                self.assertEqual(13, pick[0].ObjectID)
                self.assertIn("field_choice=" + ("first" if reverse else "alternate"), log)
                self.assertEqual([1024, 128, 0, 64], budget)
        self.c.weapon_sight.assert_not_called()

    def test_prefer_lower_peak_over_a_stationary_option(self):
        """Do not switch back to the triple for an otherwise valuable stationary action."""
        self.alternate.score = 36
        self.c.install_primary(self.alternate.unit, 2, reaction=True)
        self.c.install_primary(self.ordinary.unit, 1)
        self.c.blocked_weapon_positions.clear()
        pick, log = self.choose()
        self.assertEqual(13, pick[0].ObjectID)
        self.assertIn("field_peak_first=2 field_peak_alternate=3 field_choice=first", log)
        self.assertNotIn("primary_action_preserved", log)
        self.c.weapon_sight.assert_not_called()

    def test_equal_peaks_keep_the_stationary_reaction_check(self):
        """For equal protection preserve the stationary option only with a verified line."""
        self.alternate.path[-1] = base.Tile(192)
        for blocked in (True, False):
            if not blocked:
                self.c.blocked_weapon_positions.clear()
            for reverse in (False, True):
                with self.subTest(blocked=blocked, reverse=reverse):
                    pick, log = self.choose(reverse)
                    self.assertIn("field_peak_first=3 field_peak_alternate=3 field_choice=equal", log)
                    self.assertEqual(12 if blocked else 13, pick[0].ObjectID)
                    self.assertEqual(not blocked, "primary_action_preserved=true" in log.lower())
                    self.assertIn("lost_lane_unconfirmed" if blocked else "/m13.retained", log)

    def test_alternate_must_remain_qualified(self):
        """Endpoint, cost, route evidence and competition gates still precede the tiebreak."""
        unit = self.alternate.unit
        for field, value in (("evidence", "status=-1 reason=decision_budget"), ("score", 28),
                             ("path", UCArray([unit.TileLocation, base.Tile(1536)]))):
            with self.subTest(field=field), patch.object(self.alternate, field, value):
                pick, log = self.choose()
                self.assertEqual(12, pick[0].ObjectID)
                self.assertNotIn("field_choice=", log)
        with patch.object(unit, "NumActionPoints", lambda *args: 1):
            self.assertEqual(12, self.choose()[0][0].ObjectID)
        visited = [(13, self.alternate.path[-1]), (12, self.ordinary.path[-1])]
        for kwargs in (dict(visited=visited), dict(already=True), dict(ready=True),
                       dict(patrol=True), dict(threats=True), {}):
            with self.subTest(gate=kwargs):
                self.c.urgent = not kwargs
                pick, log = self.choose(**kwargs)
                self.assertEqual(11, pick[0].ObjectID)
                self.assertNotIn("field_choice=", log)

    def test_incomplete_caster_cannot_authorize_an_alternate(self):
        """A missing source next to a known one leaves the ordinary pair comparison intact."""
        self.c.blocked_weapon_positions.clear()
        for size in (1, 129):
            with self.subTest(missing_or_oversized=size):
                self.c.reader.other.Abilities = UCArray([NS(ObjectID=8765)] * size)
                pick, log = self.choose()
                self.assertEqual(12, pick[0].ObjectID)
                self.assertIn("field_choice=unknown_sources", log)
                self.assertNotIn("field_peak_", log)
        self.c.weapon_sight.assert_not_called()

    def test_same_index_replacement_during_comparison(self):
        """A different frame at the same history index invalidates the chosen preparation."""
        history = self.c.history
        history.GetGameStateFromHistory.side_effect = [object(), object()]
        pick, log = self.choose(run_rejected=False)
        self.assertEqual(11, pick[0].ObjectID)
        self.assertFalse(pick[5])
        self.assertIn("history_changed", log)

    @staticmethod
    def envelope(center=(0, 0, 0), radius=4.0, reach=18.0):
        """Build a single measured effect in meters."""
        return NS(CasterMeters=base.Vector(*center), RadiusMeters=radius, ThrowMeters=reach)

    def peak(self, coordinates, sources=None, levels=None):
        """Read the actual peak from controlled tile-to-meter positions in two or three dimensions."""
        positions = UCArray(NS(UnitID=i+1, Tile=NS(X=i, Z=levels[i] if levels else 0))
                            for i in range(len(coordinates)))
        envelopes = UCArray([self.envelope()] if sources is None else sources)
        with patch.object(self.c.world, "GetPositionFromTileCoordinates",
                          lambda tile: base.Vector(*coordinates[tile.X])*64):
            return self.c.helpers["PeakPoisonExposure"](positions, envelopes, 1, positions[0].Tile)

    def test_three_lenses_can_intersect_in_pairs_only(self):
        """All sides fit a diameter, yet the acute triangle's circumradius exceeds 4 m."""
        points = [(0, 0), (7.5, 0), (3.75, 6.5)]
        pair = self.c.helpers["CanSharePoisonFieldGeometry"]
        for a, b, third in permutations(points):
            self.assertTrue(pair(base.Vector(*a), base.Vector(*b), base.Vector(0), True, 4, 18))
            self.assertEqual(2, self.peak([a, b, third]))
        self.assertEqual(3, self.peak([(0, 0), (7.5, 0), (3.75, 5)]))

    def test_one_caster_and_one_level_must_cover_the_whole_group(self):
        """Three casters, each limited to a different edge, cannot combine their centers."""
        points = [(0, 0), (6, 0), (3, 5)]
        casters = [self.envelope(center, reach=0.25) for center in ((3, 0), (1.5, 2.5), (4.5, 2.5))]
        for order in permutations(casters):
            self.assertEqual(2, self.peak(points, order))
        self.assertEqual(3, self.peak(points, casters + [self.envelope()]))
        self.assertEqual(2, self.peak(points, levels=[0, 0, 1]))
        self.assertEqual(2, self.peak([(0, 0), (6, 0), (3, 5, 1)]))
        self.assertEqual(0, self.peak(points, [self.envelope((3, 2, 5), reach=4)]))

    def test_exact_tangency_projection_and_more_than_three(self):
        """Cover coincident footprints, a single active constraint, and a four-person tangent."""
        points = [(-4, 0), (4, 0), (0, 1), (0, 1)]
        self.assertEqual(4, self.peak(points, [self.envelope((0, -3, 4), reach=5)]))
        self.assertEqual(3, self.peak(points, [self.envelope((0, -3, 4), reach=4.9)]))
        self.assertEqual(3, self.peak([(1, 0), (2, 0), (3, 0)], [self.envelope((7, 0), reach=2)]))
        self.assertEqual(3, self.peak([(1, 1)] * 3))

    def test_no_inflation_of_roundoff_band_and_independent_retry(self):
        """A near miss is unknown, while a second witness strictly inside may certify the count."""
        points = UCArray([NS(Level=0, Meters=base.Vector(0))]*3)
        best = NS(Confirmed=0, Possible=0)
        center = base.Vector(4.0002)
        probe = self.c.helpers["MeasurePoisonCenter"]
        self.assertTrue(probe(center, points[0], points, self.envelope(), best))
        self.assertEqual((0, 3), (best.Confirmed, best.Possible))
        self.c.helpers["ProbePoisonCenter"](center, base.Vector(0), points[0], points, self.envelope(), best)
        self.assertEqual((3, 3), (best.Confirmed, best.Possible))
        self.assertEqual(-1, self.peak([(1, 0), (2, 0), (3, 0)], [self.envelope((7, 0), reach=1.9998)]))

    def test_budget_and_invalid_inputs_do_not_return_a_partial_peak(self):
        """Check the exact envelope budget and prevent duplicate or absent movers inflating the result."""
        points = [(0, 0)] * 8
        self.assertEqual(8, self.peak(points, [self.envelope()] * 8))
        self.assertEqual(-1, self.peak(points, [self.envelope()] * 9))
        self.assertEqual(-1, self.peak(points, [self.envelope(), self.envelope(radius=0)]))
        self.assertEqual(-1, self.peak(points, []))
        read = self.c.helpers["PeakPoisonExposure"]
        positions = UCArray(NS(UnitID=i, Tile=base.Tile(i)) for i in (1, 2, 2))
        source = UCArray([self.envelope()])
        for mover in (1, 3):
            self.assertEqual(-1, read(positions, source, mover, base.Tile(0)))
        self.assertEqual([1, 2, 2], [p.UnitID for p in positions])
        self.assertEqual([1, 2, 2], [p.Tile for p in positions])

    def test_peak_preflight_reports_limits_without_touching_los(self):
        """Over-budget geometry and absent movers cannot produce a ranking or spend visibility probes."""
        compare = self.c.helpers["PreferAlternatePreparation"]
        for n, reason in ((9, "center_limit"), (1, "unknown_geometry")):
            positions = UCArray(NS(UnitID=i+1, Tile=base.Tile(i)) for i in range(8))
            pick, left, log = compare(positions, UCArray([self.envelope()]*n), 3, 0,
                                      self.ordinary.unit, self.ordinary.path[-1],
                                      self.alternate.unit, self.alternate.path[-1], self.c.refs, 7, "")
            self.assertFalse(pick)
            self.assertEqual(7, left)
            self.assertIn("field_choice=" + reason, log)
            self.assertNotIn("field_peak_", log)
        self.c.weapon_sight.assert_not_called()
