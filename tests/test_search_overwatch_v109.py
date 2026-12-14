"""#402. Join the actor's completed reaction window to the next contact search."""
from types import SimpleNamespace as NS
import unittest

import test_routine_overwatch_evidence as evidence
import test_wounded_contact_search as search


def prior_window(mode="silent"):
    """Register the accepted command separately from reserve creation and reaction."""
    h = evidence.History()
    h.add(None, {2:evidence.unit()})
    f = evidence.compile_reader(h)
    f["AdvanceWindow"](h, 1, 1)
    f["ExcludeFromStreak"]()
    before = h.GetCurrentHistoryIndex()
    h.add(evidence.ability(2, 221, "Overwatch"), {2:evidence.unit(rifle=int(mode != "unarmed"))})
    if mode != "rejected":
        f["NoteAccepted"](1, 1, 2, 221, "Overwatch", before)
    else:
        f["InvalidateTurn"]()
    h.add(evidence.rule("end"))
    if mode == "fired":
        h.add(evidence.ability(2, 250, "OverwatchShot"), {2:evidence.unit()})
    if mode == "gap":
        h.frames[before+1] = None
    h.add(evidence.rule("begin"), {1:NS(kind="player", PlayerTurnCount=2), 2:evidence.unit()})
    f["AdvanceWindow"](h, 1, 2)
    return h, f


class SearchAfterWatch(unittest.TestCase):
    """Run the actual self-action contest and the controller's contact-search route choice."""

    def setUp(self):
        """A healthy soldier has one AP, one round in a six-round primary and no current target."""
        self.search = search.ContactSearchTests()
        self.search.setUp()
        self.fx = self.search.fx
        self.fx.weapon(2).Ammo = 1
        self.fx.set_points(2, "standard")
        self.s = self.search.partner

    def test_second_stationary_watch_after_silent_first_turn(self):
        """A verified prior reserve with no shot should allow the refill to compete."""
        h, f = prior_window()
        self.assertTrue(f["HadSilentOrder"](1, 2, 2, h.GetCurrentHistoryIndex()))
        self.assertEqual(0, f["Streak"]())
        self.assertEqual(1, self.fx.helpers["SearchReloadValue"](self.s, self.fx.reload(2), self.fx.weapon(2), 1))
        actor, action, path, score, moved, found = self.search.select((2,))
        self.assertTrue(found and not moved)
        self.assertEqual(self.s, actor)
        self.assertEqual(220, action.AbilityObjectRef.ObjectID, (score, moved))
