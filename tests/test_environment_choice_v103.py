"""#390. Compare the original four native slots with three confirmed nearby hostiles."""
from unittest.mock import Mock
import unittest

import test_environment_target_v102 as forecast
from test_live_unit_stats import UCArray


class ChoiceTests(unittest.TestCase):
    """Use the real single-target attack loop with a synthetic WOTC radial query."""

    def setUp(self):
        """Keep the original slot, identity, score and ordinary alternatives from #388."""
        self.c = forecast.EnvironmentalTargetTests()
        self.c.setUp()
        self.f = self.c.f
        self.units = UCArray(self.f.objects[i] for i in (10, 11, 12))
        self.c.radial.GetUnitsInBlastRadius = Mock(return_value=self.units)

    def test_three_hostiles_on_native_list(self):
        """The profitable object in slot zero must beat the direct shot in slot one."""
        ok, action, index, value = self.f.choose()
        self.assertTrue(ok)
        self.assertEqual([90, 11, 10, 12], [slot.PrimaryTarget.ObjectID for slot in action.AvailableTargets])
        self.assertEqual((0, 90), (index, action.AvailableTargets[index].PrimaryTarget.ObjectID))
        self.assertGreater(value, 65)
        self.c.radial.GetUnitsInBlastRadius.assert_called_once()
