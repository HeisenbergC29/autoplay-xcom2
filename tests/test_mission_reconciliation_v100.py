"""#382. Run the UC history observer, bounded drain, Finish and real ZIP analyzer on controlled deltas."""
from types import SimpleNamespace as NS
import unittest

import test_committed_action_v90 as observer
from test_game_scoring import LOG
from test_recorder_native_damage import NativeContext, hit, tick_fixture


class ReconciliationTests(unittest.TestCase):
    """Distinguish a delayed callback from the same data read by polling or finalization."""

    def setUp(self):
        """Install the actual recorder methods and controllable rules from the observer fixture."""
        self.fixture = observer.CommittedRecorderTests()
        self.fixture.setUp()
        self.uc, self.history = self.fixture.uc, self.fixture.history
        self.rules = NS(BuildingLatentGameState=True, IsDoingLatentSubmission=lambda: False)
        self.uc["RecordedRules"] = self.rules

    def test_finish_recovers_two_missed_deaths_and_one_independent_score(self):
        """Two people in the last action have distinct losses even with no later regular poll."""
        self.fixture.commit(11, [observer.squad_unit(i, 0, True) for i in (2, 3)])
        self.fixture.commit(12, scores=[observer.award(71), observer.award(71)])
        self.assertEqual(3, len(self.fixture.logs))
        self.rules.BuildingLatentGameState = False
        self.fixture.battle.VictoriousPlayer.ObjectID = 9
        self.uc["Finish"]("tactical_game_ended")
        self.uc["Finish"]("controller_destroyed")
        report = self.fixture.report()
        self.assertEqual(1, report["events"]["score_delta"])
        self.assertEqual(1, report["events"]["end"])
        self.assertEqual(2, report["events"].get("unit_loss", 0))
        self.assertEqual({"friendly": 2}, report["observed_deaths"])
        self.assertEqual({"friendly": 5}, report["observed_hp_loss"])
        self.assertEqual([2, 3], [r["unit"] for r in report["unattributed_damage"]["unexplained_hp_drops"]])
        self.assertIsNone(report["attempt_verdict"]["score"])

    def test_poll_before_late_callback_recovers_a_single_tick(self):
        """A delayed poison tick and its score survive two drains and a late duplicate notification."""
        context = NativeContext("effect_tick")
        injury = hit(context, 1, source=90, types=["Poison"], target=3)
        tick_fixture(context, injury)
        self.fixture.commit(11, [observer.squad_unit(3, 3, results=[injury])], context=context)
        score = self.fixture.commit(12, scores=[observer.award(72, -250)])
        self.rules.BuildingLatentGameState = False
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.uc["RecordResults"]()
        self.fixture.callback(score)
        self.uc["RecordResults"]()
        self.uc["Finish"]("controller_destroyed")
        report = self.fixture.report()
        self.assertEqual(["12:72"], list(self.uc["RecordedScoreKeys"]))
        self.assertEqual(1, report["events"]["damage_result"])
        self.assertEqual(1, report["events"].get("unit_loss", 0))
        self.assertEqual({"friendly": 1}, report["observed_hp_loss"])
        damage = report["unattributed_damage"]
        self.assertEqual([], damage["unexplained_hp_drops"])
        tick, = damage["periodic_damage"]
        self.assertEqual(("11:3:0", "Poisoned", None), (tick["damage_key"], tick["tick_status"], tick["source"]))

    def test_unblocked_observer_must_not_publish_newer_loss_first(self):
        """A newer loss cannot hide an older one or count the preceding HP drop twice."""
        self.fixture.commit(11, [observer.squad_unit(3, 3)])
        self.rules.BuildingLatentGameState = False
        frame = self.fixture.commit(12, [observer.squad_unit(3, 2)])
        self.fixture.callback(frame)
        self.uc["Emit"]("unit", "|scope=friendly|id=3|hp=2|alive=True")
        self.uc["Finish"]("controller_destroyed")
        rows = [LOG.parse_record(line) for line in self.fixture.logs]
        self.assertEqual([(11, 4, 3), (12, 3, 2)],
                         [(r["history"], r["hp_before"], r["hp"]) for r in rows if r["event"] == "unit_loss"])
        report = self.fixture.report()
        self.assertEqual({"friendly": 2}, report["observed_hp_loss"])
        self.assertNotIn("score_delta", report["events"])
