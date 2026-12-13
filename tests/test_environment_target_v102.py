"""#388. Test environmental target discovery on an unchanged native action list."""
from copy import deepcopy
from unittest.mock import Mock
import unittest

import test_target_alternative_v95 as alt
from test_live_unit_stats import CLASSES
from test_ui_gating import function_body

SOURCE = CLASSES / "APX_EnvironmentTarget.uc"


def object_list():
    """One visible object in slot zero and three hostiles. Change only the objective predicate."""
    case = alt.TargetEvidence()
    case.setUp()
    case.install_objective()
    f = case.fx
    f.env["ScoreObjectiveAttack"].__globals__["IsTransmitterRelay"] = lambda _: False
    f.objects[90].Health = 1
    f.objects[90].GetVisualizer = Mock()
    for identity in (10, 12):
        slot = deepcopy(f.targets[1])
        slot.PrimaryTarget.ObjectID = identity
        f.targets.append(slot)
        if identity == 12:
            f.objects[12] = deepcopy(f.enemy)
            f.objects[12].ObjectID = 12
            f.visible.append(alt.attacks.ref(12))
        f.preview[identity] = (1, 1, 0, 50, 0)
    return case


class ExistingGateTests(unittest.TestCase):
    """Keep the original objective path and winner stable in this diagnostic change."""

    def test_native_list_does_not_imply_objective_eligibility(self):
        """A non-objective is rejected even when the game presents it in slot zero."""
        f = object_list().fx
        for objective in (False, True):
            with self.subTest(objective=objective):
                f.env["Helpers"].IsObjectiveTarget = Mock(return_value=objective)
                score, _ = f.env["ScoreObjectiveAttack"](f.attacker, f.ability, f.targets[0],
                                                         f.visible, f.attacker.TileLocation)
                ok, action, index, _ = f.choose()
                self.assertTrue(ok)
                self.assertEqual([90, 11, 10, 12], [t.PrimaryTarget.ObjectID for t in action.AvailableTargets])
                self.assertEqual(193 if objective else -10000, score)
                self.assertEqual(90 if objective else 11, action.AvailableTargets[index].PrimaryTarget.ObjectID)
                f.objects[90].GetVisualizer.assert_not_called()

    def test_observer_runs_before_combat_selection(self):
        """The observer must see even native offers discarded by objective scoring."""
        make = function_body(alt.CONTROLLER, "MakeDecision")
        probe = "MissionRecorder.ObserveEnvironmentTargets(UnitState, FocusHistoryIndex);"
        self.assertEqual(1, make.count(probe))
        self.assertLess(make.index(probe), make.index("class'APX_CombatPlanner'.static.ChooseAction("))
        self.assertTrue(SOURCE.is_file())
