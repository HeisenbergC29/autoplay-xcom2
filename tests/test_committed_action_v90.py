"""Regressions for friendly losses committed between the last poll and teardown."""

import unittest

from test_revealed_shooter_tactics_e2e_v45 import run_synthetic_bundle


class LossReportTests(unittest.TestCase):
    """Run the public ZIP analyzer on sparse post-submit observations."""

    def test_second_death_before_context_loss(self):
        """A last HP transition proves neither an attacker nor a losing mission."""
        rows = [
            (0, "start|mission=Test|revision=mission-report-v90|history=10"),
            (0, "unit|scope=friendly|id=3|hp=4|alive=True"),
            (0, "unit|scope=friendly|id=2|hp=1|alive=True"),
            (1, "unit|scope=friendly|id=3|hp=0|alive=False"),
            (2, "unit_loss|scope=friendly|id=2|history=12|hp_before=1|hp=0"
                "|alive_before=True|alive=False|dead=True"),
            (2, "recording_context_lost|history=12|reason=history_or_mission_changed"),
        ]
        run = run_synthetic_bundle(("last", rows))["sessions"][0]
        self.assertEqual({"friendly": 2}, run["observed_deaths"])
        self.assertEqual({"friendly": 5}, run["observed_hp_loss"])
        self.assertEqual("unknown", run["outcome"])
        drops = run["unattributed_damage"]["unexplained_hp_drops"]
        self.assertEqual([(3, 4), (2, 1)], [(d["unit"], d["hp_loss"]) for d in drops])
