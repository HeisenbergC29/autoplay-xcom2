"""#394. Run the pre-contact comparison, controller and chosen record on a pair-count tie."""
import unittest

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
                self.assertEqual(self.alternate.path, pick[1])
                self.assertNotIn("primary_action_preserved=true", log.lower())
