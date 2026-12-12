"""Exercise the mission recorder's context diagnostics on controlled history changes."""

import unittest

import test_recorder_terminal_limit_v52 as lifecycle
from test_mission_log import LOG


class RecordingContextTests(unittest.TestCase):
    """Run recorder methods from production source with explicit history and score doubles."""

    def setUp(self):
        """Keep all terminal behavior and the cursor from the existing lifecycle fixture."""
        self.fixture = lifecycle.TerminalLifecycleTests()
        self.fixture.setUp()
        self.uc = self.fixture.uc
        self.history = self.fixture.history

    def test_first_rewind_survives_later_teardown_after_detail_limit(self):
        """A reduced live index is evidence of rewind even when the detail cursor lags."""
        self.fixture.cap()
        self.history.index = 32
        self.assertFalse(self.uc["IsRecordingMission"]())
        self.history.index = 31
        self.assertFalse(self.uc["IsRecordingMission"]())
        self.uc["XCOMHISTORY"] = None
        self.uc["Finish"]("controller_destroyed")
        self.uc["Finish"]("controller_destroyed")
        record = LOG.parse_record(self.fixture.logs[-1])
        self.assertEqual("recording_context_lost", record["event"])
        self.assertEqual("history_or_mission_changed", record["reason"])
        self.assertTrue(record["details_truncated"])
        self.assertEqual("history_rewound", record["context_first"])
        self.assertEqual("invalid", record["context_status"])
        self.assertEqual((32, 10, 31), (record["context_first_valid"], record["context_first_cursor"],
                                        record["context_first_observed"]))
        self.assertEqual((32, 10, 31), (record["context_last_valid"], record["history"],
                                        record["context_observed"]))
        self.assertEqual(1, self.fixture.cleanup)
        self.assertEqual(102, len(self.fixture.logs))
        self.assertNotIn("outcome", record)
