"""#372 — verify the binding between target comparisons and the submitted order."""
import unittest

from test_ui_gating import CLASSES, function_body


class RecordingContract(unittest.TestCase):
    """Check that the pre-dispatch record owns the decision-time evidence."""

    def test_comparison_is_frozen_only_in_chosen_action(self):
        """Neither ordinary candidates nor the post-dispatch fallback can recalculate it."""
        source = (CLASSES / "APX_MissionRecorder.uc").read_text(encoding="utf-8-sig")
        prepare = function_body(source, "PrepareChosenAction")
        self.assertIn("PreparedChoiceFields $= TargetFields;", prepare)
        self.assertNotIn("TargetFields", function_body(source, "CandidateAction"))
        self.assertNotIn("TargetFields", function_body(source, "ChosenAction"))
