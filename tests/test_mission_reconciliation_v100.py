"""#382. Run the UC history observer, bounded drain, Finish and real ZIP analyzer on controlled deltas."""
from types import SimpleNamespace as NS
import unittest

import test_committed_action_v90 as observer
from test_game_scoring import LOG
from test_live_unit_stats import translate_body
from test_ui_gating import function_body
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
        self.fixture.logs[0] = self.fixture.logs[0].replace("mission-report-v90", "mission-report-v100")
        self.install_observe()

    def install_observe(self):
        """Keep the real UC gates, score call and drain around a controlled live roster sample."""
        body = function_body(observer.lifecycle.SOURCE, "Observe")
        start = body.index("if (bDamageLimitReached || !IsRecordingMission(true))")
        roster = body.index("PlayerState = XComGameState_Player", start)
        drain = body.rindex("RecordResults();", roster)
        stop = body.index("RecordPinionsObservation(", drain)
        segment = body[start:roster] + "ReadRoster();" + body[drain:stop]
        self.uc["ReadRoster"] = lambda: None
        self.uc["XComGameState_LadderProgress"] = lambda _: None
        code = "def Observe(Phase):\n" + translate_body(segment)
        exec(compile(code, "APX_MissionRecorder.uc:Observe", "exec"), self.uc)

    def events(self, kind):
        """Collect actual APX records of one kind in emission order, before analyzer deduplication."""
        return [LOG.parse_record(line) for line in self.fixture.logs if f"|event={kind}|" in line]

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

    def test_next_delta_requires_the_same_empty_frame_in_the_readable_prefix(self):
        """The cache can skip an unchanged empty prefix only after confirming its exact reference."""
        self.rules.BuildingLatentGameState = False
        frame = self.fixture.commit(11)
        next_delta = self.uc["NextMissionDelta"]
        self.assertIs(frame, self.uc["EmptyDeltaHead"])
        self.assertEqual(12, next_delta(11))
        self.assertIsNone(self.uc["EmptyDeltaHead"])
        self.uc["EmptyDeltaHead"] = frame
        self.history.transition_reads.clear()
        self.assertEqual(11, next_delta(10))
        self.assertEqual([], self.history.transition_reads)
        self.uc["EmptyDeltaHead"] = frame
        self.history.put(11, NativeContext("other"), ())
        self.assertEqual(11, next_delta(11))

    def test_poll_publishes_pairs_before_roster_and_keeps_distinct_revisions(self):
        """A current HP snapshot taken first would count the old HP delta twice."""
        self.fixture.commit(11, [observer.squad_unit(3, 3)], [observer.award(71, -250)])
        self.fixture.commit(12, scores=[observer.award(71, -500)])
        self.uc["ReadRoster"] = lambda: self.uc["Emit"]("unit", "|scope=friendly|id=3|hp=3|alive=True")
        self.uc["Observe"]("autoplay")
        self.assertEqual(3, len(self.fixture.logs))
        self.rules.BuildingLatentGameState = False
        self.uc["Observe"]("autoplay")
        self.uc["Observe"]("manual")
        self.uc["Finish"]("controller_destroyed")
        self.assertLess(self.events("unit_loss")[0]["seq"], self.events("unit")[2]["seq"])
        self.assertEqual([(11, -250), (12, -500)],
                         [(r["history"], r["added_points"]) for r in self.events("score_delta")])
        run = self.fixture.report()
        self.assertEqual({"friendly": 1}, run["observed_hp_loss"])
        self.assertEqual(2, len(run["game_scoring"]["official"]["score_events"]))
        self.assertIsNone(run["attempt_verdict"]["score"])

    def test_reconcile_only_charges_publications_against_the_stable_boundary(self):
        """No notification may permanently consume an unpublished slot or publish twice."""
        read = self.uc["ReconcileMissionDeltas"]
        self.assertFalse(read(None))
        self.assertFalse(read(self.history.frames[10]))
        self.rules.BuildingLatentGameState = False
        self.fixture.commit(11)
        self.assertEqual(0, self.uc["ReconciledHistory"])
        frame = self.fixture.commit(11, [observer.squad_unit(2, 0, True)], [observer.award(75)])
        self.assertEqual(11, self.uc["ReconciledHistory"])
        self.assertFalse(read(frame))
        self.assertEqual(1, len(self.events("unit_loss")))
        self.assertEqual(1, len(self.events("score_delta")))

    def test_unpublished_death_replaced_before_recovery_never_counts(self):
        """A removed latent delta cannot reserve an award or a death against the new frame."""
        removed = self.fixture.commit(11, [observer.squad_unit(2, 0, True)], [observer.award(42, -1000)])
        self.rules.BuildingLatentGameState = False
        self.fixture.commit(11, [observer.squad_unit(3, 3)], [observer.award(42, -250)])
        self.fixture.callback(removed)
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual([3], [r["id"] for r in self.events("unit_loss")])
        self.assertEqual([-250], [r["added_points"] for r in self.events("score_delta")])
        self.assertEqual({}, self.fixture.report()["observed_deaths"])

    def test_replacement_world_during_latent_gap_seals_the_old_session(self):
        """A new map cannot supply a missing score, an HP pair or a winner."""
        self.fixture.commit(11, [observer.squad_unit(2, 0, True)], [observer.award(100)])
        self.uc["XCOMHISTORY"] = NS(GetCurrentHistoryIndex=lambda: 11)
        self.rules.BuildingLatentGameState = False
        self.uc["Finish"]("controller_destroyed")
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual([], self.events("unit_loss") + self.events("score_delta") + self.events("end"))
        self.assertEqual(["history_changed"], [r["context_final"] for r in self.events("recording_context_lost")])
        self.assertEqual("unknown", self.fixture.report()["outcome"])

    def test_tail_budget_protects_the_last_loss_without_claiming_full_coverage(self):
        """The summary window may outrun the detail cursor and must declare its omitted prefix."""
        self.uc["MaxHistoryFramesPerObserve"] = 16
        self.fixture.commit(11, scores=[observer.award(72, -250)])
        for index in range(12, 31):
            self.fixture.commit(index)
        self.fixture.commit(31, [observer.squad_unit(2, 0, True)], [observer.award(73)])
        self.rules.BuildingLatentGameState = False
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual([31], [r["history"] for r in self.events("unit_loss")])
        self.assertEqual([11, 31], sorted(r["history"] for r in self.events("score_delta")))
        self.assertEqual([(11, 15, "loss_frame_budget")], [(r["history"], r["last"], r["reason"])
                                                        for r in self.events("damage_history_gap")])
        self.assertEqual(5, self.events("end")[0]["history_pending"])
        report = self.fixture.report()
        self.assertEqual("partial", report["unattributed_damage"]["coverage"]["status"])
        self.assertEqual({"friendly": 1}, report["observed_deaths"])

    def test_gap_cannot_create_a_pair_from_nonadjacent_hp_measurements(self):
        """A missing predecessor does not certify damage even if an award is present."""
        self.fixture.commit(12, [observer.squad_unit(2, 0, True)], [observer.award(73)])
        self.rules.BuildingLatentGameState = False
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual([], self.events("unit_loss"))
        self.assertEqual([11], [r["history"] for r in self.events("damage_history_gap")])
        self.assertEqual(1, len(self.events("score_delta")))
        self.assertEqual({}, self.fixture.report()["observed_deaths"])

    def test_limit_within_recovered_frame_preserves_pending_history_and_close(self):
        """A refused score does not consume an award key or erase the reserved end record."""
        self.uc.update(Sequence=98, MaxRecords=100)
        self.fixture.commit(11, [observer.squad_unit(2, 0, True)], [observer.award(74)])
        self.rules.BuildingLatentGameState = False
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual(["limit", "unit_loss", "end"],
                         [LOG.parse_record(line)["event"] for line in self.fixture.logs[-3:]])
        self.assertEqual([], self.uc["RecordedScoreKeys"])
        self.assertEqual(1, self.events("end")[0]["history_pending"])
        self.assertTrue(self.events("end")[0]["details_truncated"])

    def test_detail_drain_never_consumes_the_next_unvalidated_slot(self):
        """A newly visible index above the approved head waits for its own validation."""
        self.fixture.commit(11)
        self.rules.BuildingLatentGameState = False
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.history.put(12, NativeContext("other"), ())
        self.history.frames[12].Scores = [observer.award(75)]
        self.uc["RecordResults"]()
        self.assertEqual(11, self.uc["HistoryCursor"])
        self.assertEqual([], self.events("score_delta"))
        self.uc["Observe"]("manual")
        self.assertEqual([12], [r["history"] for r in self.events("score_delta")])

    def test_empty_notification_cannot_upgrade_itself_by_recovering_earlier_evidence(self):
        """Keep the original rollback boundary when only the preceding frame supplied evidence."""
        for score_only in (True, False):
            with self.subTest(score_only=score_only):
                self.setUp()
                self.fixture.commit(11, [] if score_only else [observer.squad_unit(3, 3)],
                                    [observer.award(53, -250)] if score_only else [])
                self.rules.BuildingLatentGameState = False
                self.fixture.commit(12)
                self.assertEqual(11, self.uc["LastObservedMissionHistory"])
                self.assertEqual(10 if score_only else 11, self.uc["HistoryCursor"])
                self.history.current = 11
                del self.history.frames[12]
                self.assertTrue(self.uc["IsRecordingMission"]())
                self.fixture.commit(12, [observer.squad_unit(2, 0, True)], [observer.award(54)])
                self.uc["Finish"]("controller_destroyed")
                self.assertEqual(1 if score_only else 2, len(self.events("unit_loss")))
                self.assertEqual(2 if score_only else 1, len(self.events("score_delta")))
                self.assertEqual("recovered", self.fixture.report()["recording_context"]["status"])

    def test_confirm_observed_delta_leaves_newer_poll_and_pending_notice_intact(self):
        """Recovering an old pair cannot rewind a trusted poll or certify a later notification."""
        earlier = self.fixture.commit(11)
        newer = self.fixture.commit(12)
        self.rules.BuildingLatentGameState = False
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.uc["PendingNotificationIndex"] = 13
        confirm = self.uc["ConfirmObservedDelta"]
        confirm(earlier)
        self.assertIs(newer, self.uc["ConfirmedFrame"])
        self.assertEqual((11, 12, 13), (self.uc["LastCommittedObservation"], self.uc["LastObservedMissionHistory"],
                                        self.uc["PendingNotificationIndex"]))
        latest = self.fixture.commit(13)
        confirm(latest)
        self.assertIs(latest, self.uc["ConfirmedFrame"])
        self.assertEqual(-1, self.uc["PendingNotificationIndex"])

    def test_gap_report_only_labels_unexamined_or_missing_accepted_history(self):
        """A missing future slot is not evidence against the current prefix."""
        self.uc["ReconciledHistory"] = 15
        gaps = self.uc["ReportDeltaGaps"]
        gaps(11, 11, -1)
        gaps(11, 11, 16)
        self.assertFalse(self.events("damage_history_gap"))
        gaps(11, 14, 14)
        self.assertEqual([(11, 13, "loss_frame_budget"), (14, None, "loss_frame_missing")],
                         [(r["history"], r.get("last"), r["reason"]) for r in self.events("damage_history_gap")])

    def test_empty_callbacks_do_not_repeat_a_growing_history_walk(self):
        """Even before a poll the adapter should inspect each adjacent loss delta only once."""
        seen = []
        scan = self.uc["RecordCommittedLosses"]

        def observe_delta(frame):
            """Count only the production loss scanner calls, retaining all original behavior."""
            seen.append(frame.HistoryIndex)
            return scan(frame)

        self.uc["RecordCommittedLosses"] = observe_delta
        self.rules.BuildingLatentGameState = False
        for index in range(11, 101):
            self.fixture.commit(index)
        self.uc["Observe"]("manual")
        self.assertEqual(list(range(11, 101)), seen)
        self.assertEqual(100, self.uc["ReconciledHistory"])
        self.assertEqual([], self.events("damage_history_gap"))
