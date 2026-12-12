"""Exercise the mission recorder's context diagnostics on controlled history changes."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import test_recorder_terminal_limit_v52 as lifecycle
from test_mission_log import LOG
from test_revealed_shooter_tactics_e2e_v45 import run_synthetic_bundle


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

    def start_recording(self):
        """Invoke Start with controlled clock, rule and config APIs and ordinary fixture observation."""
        self.uc.update(bStarted=False, RecordedBattleID=0, RecordedHistory=None, string=str,
                       GetSystemTime=lambda: (2026, 1, 1, 1, 1, 1, 1, 0), TacticalDifficultySetting=2,
                       Defaults=SimpleNamespace(EnableFullIntel=True, SquadAreaRiskRadiusTiles=3,
                                                SquadAreaRiskWeight=2, ConcealmentRiskPenalty=1,
                                                MaxNativeLOSChecksPerInspection=3),
                       RegisterScoreObservers=Mock())
        self.uc["MissionScore"].CurrentTacticalScoreRules = lambda: self.fixture.rules
        self.uc["Start"](7)
        self.uc["RegisterScoreObservers"].assert_called_once()
        self.assertIn("|event=start|", self.fixture.logs[0])

    def test_epoch_reasons_follow_identity_order(self):
        """The start index takes precedence over rewind and battle ID mismatches."""
        compare = self.uc["RecordingEpochMismatch"]
        for args, reason in (((2, 2, 10, 10, 8, 8), ""),
                             ((2, 5, 10, 0, 8, 0), "start_index_changed"),
                             ((2, 2, 10, 0, 8, 0), "history_rewound"),
                             ((2, 2, 10, 15, 0, 0), "recorded_battle_missing"),
                             ((2, 2, 10, 15, 8, 9), "battle_id_changed")):
            self.assertEqual(reason, compare(*args))

    def test_context_issue_first_and_permanent_probes_are_immutable(self):
        """Missing data can precede a permanent veto but never replace one."""
        fields = self.uc["RecordingContextFields"]
        note = self.uc["NoteRecordingIssue"]
        self.assertEqual("", fields())
        note("history_missing", -1, False)
        self.assertFalse(self.uc["bRecordingEpochInvalid"])
        self.assertIn("|context_status=unavailable", fields())
        self.uc.update(LastObservedMissionHistory=30, HistoryCursor=22)
        note("battle_id_changed", 35, True)
        frozen = fields()
        note("history_missing", -1, False)
        self.assertEqual(frozen, fields())
        self.assertIn("|context_first=history_missing|context_first_valid=10|context_first_cursor=10", frozen)
        self.assertIn("|context_final=battle_id_changed|context_last_valid=30|context_observed=35", frozen)
        self.assertTrue(self.uc["bRecordingEpochInvalid"])

    def test_missing_history_is_unavailable_without_dereferencing_it(self):
        """Distinguish a missing live history from a missing stored reference."""
        for key, cause, observed in (("XCOMHISTORY", "history_missing", -1),
                                     ("RecordedHistory", "recorded_history_missing", 19)):
            with self.subTest(key=key):
                self.setUp()
                self.history.index = 19
                self.uc[key] = None
                self.assertFalse(self.uc["HasRecordingHistory"]())
                self.assertFalse(self.uc["IsRecordingMission"](True))
                self.uc["Finish"]("tactical_game_ended")
                row = LOG.parse_record(self.fixture.logs[-1])
                self.assertEqual((cause, "unavailable", observed),
                                 (row["context_first"], row["context_status"], row["context_observed"]))
                self.assertNotIn("history_pending", row)
                self.assertFalse(self.uc["bRecordingEpochInvalid"])

    def test_replacement_during_travel_never_inspects_new_battle(self):
        """Detect replacement even if the arriving map has not supplied battle data yet."""
        replacement = Mock(spec=["GetCurrentHistoryIndex"])
        replacement.GetCurrentHistoryIndex.return_value = 1
        self.uc["XCOMHISTORY"] = replacement
        self.assertFalse(self.uc["IsRecordingMission"]())
        self.uc["XCOMHISTORY"] = self.history
        self.uc["Finish"]("controller_destroyed")
        row = LOG.parse_record(self.fixture.logs[-1])
        self.assertEqual(("history_changed", 1, "invalid"),
                         (row["context_first"], row["context_observed"], row["context_status"]))
        replacement.GetCurrentHistoryIndex.assert_called_once()

    def test_close_lost_recording_is_single_and_does_not_read_another_world(self):
        """A terminal callback after invalidation cannot drain, inspect a score or reopen a session."""
        self.uc["NoteRecordingIssue"]("history_changed", 17, True)
        self.uc["XCOMHISTORY"] = Mock(spec=[])
        self.uc["CloseLostRecording"]()
        self.uc["CloseLostRecording"]()
        self.assertEqual((1, 1), (self.fixture.cleanup, len(self.fixture.logs)))
        self.assertTrue(self.uc["bFinished"])
        self.assertIn("|event=recording_context_lost|", self.fixture.logs[0])
        self.assertNotIn("|outcome=", self.fixture.logs[0])
        self.fixture.read_settlement.assert_not_called()

    def test_identity_change_latches_and_forbids_another_battles_result(self):
        """Try to resume the same observer after replacement, restart, rewind, map and battle changes."""
        for change in ("history_changed", "start_index_changed", "history_rewound",
                       "battle_id_changed", "mission_type_changed"):
            with self.subTest(change=change):
                self.setUp()
                self.start_recording()
                self.history.index = 23
                self.fixture.observe("decision")
                count = len(self.fixture.logs)
                if change == "history_changed":
                    self.uc["XCOMHISTORY"] = lifecycle.History()
                    self.uc["XCOMHISTORY"].index = 23
                elif change == "start_index_changed":
                    self.history.start += 1
                elif change == "history_rewound":
                    self.history.index = 22
                elif change == "battle_id_changed":
                    self.history.battle.ObjectID += 1
                else:
                    self.history.battle.MapData.ActiveMission.sType = "Other"
                self.fixture.observe("decision")
                self.assertEqual(count, len(self.fixture.logs))
                self.uc["XCOMHISTORY"] = self.history
                self.history.index = 44
                self.history.start = 2
                self.history.battle.ObjectID = 8
                self.history.battle.MapData.ActiveMission.sType = "Test"
                self.history.battle.VictoriousPlayer.ObjectID = 7
                self.history.battle.bLocalPlayerWon = True
                self.history.ladder.CumulativeScore += 9000
                self.fixture.observe("decision")
                self.uc["Finish"]("tactical_game_ended")
                self.uc["Finish"]("controller_destroyed")
                self.assertEqual(count + 1, len(self.fixture.logs))
                row = LOG.parse_record(self.fixture.logs[-1])
                self.assertEqual((change, change, "invalid"), (row["context_first"], row["context_final"],
                                                               row["context_status"]))
                self.assertEqual((23, 23), (row["context_last_valid"], row["history"]))
                self.assertNotIn("outcome", row)
                self.assertNotIn("history_pending", row)
                self.fixture.read_settlement.assert_not_called()
                self.assertEqual(1, self.fixture.cleanup)

    def test_start_without_battle_cannot_claim_later_identity(self):
        """A cursor at F8 is not a last verified mission index if the initial battle is missing."""
        battle = self.history.battle
        self.history.battle = None
        self.start_recording()
        self.history.battle = battle
        self.uc["Finish"]("controller_destroyed")
        row = LOG.parse_record(self.fixture.logs[-1])
        self.assertEqual(("battle_data_missing", "recorded_battle_missing", -1, -1),
                         (row["context_first"], row["context_final"],
                          row["context_first_valid"], row["context_last_valid"]))
        self.assertNotIn("outcome", row)

    def test_lost_context_during_finish_never_attaches_previously_read_winner(self):
        """Revalidate identity after a detail callback and before committing the terminal score."""
        self.start_recording()
        self.history.battle.VictoriousPlayer.ObjectID = 7
        self.history.battle.bLocalPlayerWon = True
        self.history.index = 16

        def replace_history(phase):
            """Model a world switch after the initial terminal check."""
            self.assertEqual("finish", phase)
            self.uc["XCOMHISTORY"] = lifecycle.History()

        self.uc["Observe"] = replace_history
        self.uc["Finish"]("tactical_game_ended")
        row = LOG.parse_record(self.fixture.logs[-1])
        self.assertEqual(("recording_context_lost", "history_changed"), (row["event"], row["context_final"]))
        self.assertNotIn("outcome", row)
        self.assertFalse(any("|phase=finish|" in line for line in self.fixture.logs))

    def test_terminal_score_recheck_rejects_a_late_battle_change(self):
        """A last failed identity check in the native score reader also vetoes the end record."""
        self.start_recording()
        self.history.index = 15
        self.history.battle.VictoriousPlayer.ObjectID = 7
        terminal_score = self.uc["RecordTerminalGameScore"]

        def switch_battle(*args):
            """Replace the battle just before the real score reader validates its input."""
            self.history.battle.ObjectID += 1
            return terminal_score(*args)

        self.uc["RecordTerminalGameScore"] = switch_battle
        self.uc["Finish"]("tactical_game_ended")
        row = LOG.parse_record(self.fixture.logs[-1])
        self.assertEqual(("recording_context_lost", "battle_id_changed"), (row["event"], row["context_final"]))
        self.assertNotIn("outcome", row)
        self.assertFalse(any("|phase=finish|" in line for line in self.fixture.logs))

    def finish_case(self, case):
        """Collect one independent trace with a gap, healthy end or exhausted detail budget."""
        self.start_recording()
        self.history.index = 13
        self.fixture.observe("decision")
        self.history.index = 16
        if case == "limit":
            self.fixture.cap()
        elif case != "normal":
            battle = self.history.battle
            self.history.battle = None
            self.fixture.observe("decision")
            self.assertFalse(self.uc["bRecordingEpochInvalid"])
            self.assertEqual(13, self.uc["HistoryCursor"])
            self.history.battle = battle
            if case != "unavailable":
                self.history.index = 20
                self.fixture.observe("decision")
                self.assertEqual(20, self.uc["HistoryCursor"])
        self.history.index = 27
        self.history.battle.VictoriousPlayer.ObjectID = 7
        self.history.battle.bLocalPlayerWon = True
        self.history.ladder.CumulativeScore += 2100
        if case == "replacement":
            self.uc["XCOMHISTORY"] = lifecycle.History()
        if case == "unavailable":
            self.uc["XCOMHISTORY"] = None
        self.uc["Finish"]("tactical_game_ended")
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual(1, self.fixture.cleanup)
        return case, self.fixture.terminal_report_rows()

    def test_e2e_recovery_loss_and_limit_through_zip_analyzer(self):
        """Drive Start, normal probes, terminal score and Finish into the real ZIP-to-JSON CLI."""
        sessions = []
        for case in ("normal", "limit", "recovered", "unavailable", "replacement"):
            self.setUp()
            sessions.append(self.finish_case(case))
        report = run_synthetic_bundle(*sessions)
        self.assertEqual([], report["malformed_records"])
        by_id = {session["session"]: session for session in report["sessions"]}
        for case in ("normal", "limit", "recovered"):
            self.assertEqual("win", by_id[case]["outcome"])
            self.assertEqual(2100, by_id[case]["attempt_verdict"]["score"])
        for case in ("normal", "limit"):
            self.assertNotIn("recording_context", by_id[case])
        self.assertTrue(by_id["limit"]["details_truncated"])
        for case in ("unavailable", "replacement"):
            self.assertEqual("unknown", by_id[case]["outcome"])
            self.assertFalse(by_id[case]["mission_points"]["confirmed"])
            self.assertNotIn("end", by_id[case]["events"])
            self.assertEqual("partial", by_id[case]["unattributed_damage"]["coverage"]["status"])
        for case, status, final, valid, observed in (
                ("recovered", "recovered", "same_mission", 27, 27),
                ("unavailable", "unavailable", "history_missing", 13, None),
                ("replacement", "invalid", "history_changed", 20, 10)):
            context = by_id[case]["recording_context"]
            self.assertEqual(("battle_data_missing", 13, 13, 16),
                             (context["first"], context["first_valid"], context["first_cursor"],
                              context["first_observed"]))
            self.assertEqual((status, final, valid, valid, observed),
                             (context["status"], context["final"], context["last_valid"],
                              context["history"], context["observed"]))
        text = LOG.human_summary(report)
        self.assertIn("Recording context recovered, first=battle_data_missing", text)
        self.assertIn("final=history_missing (last valid=13, cursor=13, observed=unknown)", text)

    def test_analyzer_declines_old_incomplete_or_conflicting_context(self):
        """A legacy reason, boolean index or ambiguous terminal pair cannot prove a detailed cause."""
        self.history.battle = None
        self.uc["Finish"]("controller_destroyed")
        row = LOG.parse_record(self.fixture.logs[-1])
        summarize = LOG.summarize_recording_context
        context = summarize([row])
        self.assertEqual("unavailable", context["status"])
        self.assertIn("first=battle_data_missing", LOG.recording_context_line(context))
        self.assertIsNone(summarize([row], True))
        self.assertIsNone(summarize([row, row]))
        self.assertIsNone(summarize([{"event": row["event"], "reason": row["reason"]}]))
        for changes in (dict(history=True), dict(context_first_cursor=-2), dict(context_observed="missing"),
                        dict(event="end"), dict(context_status="invalid"), dict(context_first="invalid"),
                        dict(context_first="history_rewound")):
            self.assertIsNone(summarize([{**row, **changes}]))
