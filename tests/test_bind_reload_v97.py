"""#376 — compare a wounded actor's two sequences, then rescan native targets."""
import unittest

from test_ui_gating import CLASSES, function_body


CONTROLLER = (CLASSES / "APX_Controller.uc").read_text()
DECISION = function_body(CONTROLLER, "MakeDecision")


class BindReloadIntegration(unittest.TestCase):
    """Keep the pairwise comparison downstream of the ordinary squad scan."""

    def test_decision_compares_before_final_safety_checks(self):
        """Use a transient alternative for the winner, ahead of the final safety gates."""
        self.assertLess(DECISION.index("if (bMissionMoveAccepted)"), DECISION.index("CompareBindReload("))
        self.assertLess(DECISION.index("CompareBindReload("), DECISION.index("ChooseLastSoldierMove("))
