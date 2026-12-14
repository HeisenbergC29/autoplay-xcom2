"""Exercise #404 at the search and squad boundaries using controlled map observations."""
from types import SimpleNamespace as NS
import unittest

import test_wounded_contact_search as search
from test_wounded_contact_search import tile


class ContactChoice(unittest.TestCase):
    """Compare two legal prefixes while varying just one observation at a time."""

    def setUp(self):
        """Keep two HP on the first mover, with the same risk samples and AP on both paths."""
        self.s = search.ContactSearchTests()
        self.s.setUp()
        self.s.soldier.GetCurrentStat = lambda _:2
        self.s.fx.weapon().Ammo = 3
        self.s.fx.weapon(2).Ammo = 1

    def winner(self, uid, pressure=False):
        """Require one winning route, independent of which actor was scanned first."""
        for order in ((1, 2), (2, 1)):
            with self.subTest(order=order):
                unit, _, path, _, move, found = self.s.select(order, pressure)
                self.assertTrue(move and found)
                self.assertEqual((uid, self.s.paths[uid]), (unit.ObjectID, path))

    def test_second_group_with_no_stationary_help(self):
        """A last round alone should not send the frail actor through the same new contact."""
        for path in self.s.paths.values():
            self.s.contact.rays[path[1]] = (True, 200**2)
        self.winner(2)

    def test_two_hp_can_still_take_the_better_route(self):
        """A hard-coded health veto would discard the actor who avoids the new group."""
        self.s.contact.rays[self.s.paths[2][1]] = (True, 200**2)
        self.winner(1)
