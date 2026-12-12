"""#368. A blocked area can justify reviewing a move, never approving a throw."""
from types import SimpleNamespace as NS
import unittest

import test_flashbang_utility as area
from test_ui_gating import function_body


class AreaExitTests(unittest.TestCase):
    """Use the real collateral checks over controlled native targets and footprints."""

    def setUp(self):
        """Install two visible enemies and one local ally in the proposed area."""
        self.fx = area.FlashbangTests()
        self.fx.setUp()
        self.ally = self.fx.fx.victim
        self.ally.TileLocation = 300
        self.fx.raw.append(self.ally)
        self.review = NS(Mover=self.ally, bSoleConflict=False)
        self.check = self.fx.compile("InspectArea", "UnitState,Ability,Radius,Impact,Review=None",
                                     function_body(self.fx.source, "BlastIsSafe"))

    def inspect(self):
        """Run the same area veto for the current candidate and the optional review."""
        args = (self.fx.fx.attacker, self.fx.ability, self.fx.template.AbilityMultiTargetStyle, 300)
        self.assertFalse(self.check(*args))
        self.assertFalse(self.check(*args, self.review))
        return self.review.bSoleConflict

    def test_repeated_identity_is_one_blocker_and_never_opens_the_area(self):
        """An ally in native targets and the independent footprint counts once."""
        self.assertTrue(self.inspect())
        self.fx.objectives.add(self.fx.fx.other.ObjectID)
        self.assertFalse(self.inspect())
