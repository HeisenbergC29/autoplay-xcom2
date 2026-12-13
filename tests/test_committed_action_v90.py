"""Regressions for friendly losses committed between the last poll and teardown."""

import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_recorder_native_damage as native
import test_recorder_terminal_limit_v52 as lifecycle
from test_game_scoring import LOG
from test_live_unit_stats import UCArray, translate_body
from test_ui_gating import function_body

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

    def test_duplicates_conflicts_and_invalid_evidence(self):
        """Suppress conflicting IDs and reject inferred deaths, bad identities and invalid HP."""
        loss = dict(event="unit_loss", scope="friendly", id=2, history=11, seq=1,
                    hp_before=1, hp=0, alive_before=True, alive=False, dead=True)
        parse = LOG.DAMAGE.committed_losses
        self.assertEqual({(2, 11): loss}, parse([loss, dict(loss, seq=2)]))
        self.assertEqual({}, parse([loss, dict(loss, hp=1, seq=2)]))
        self.assertEqual({}, parse([loss], {1}))
        for invalid in (dict(id=0), dict(history=-1), dict(scope="visible_enemy"),
                        dict(hp=True), dict(alive=True), dict(alive_before=False), dict(dead=None)):
            self.assertEqual({}, parse([{**loss, **invalid}]))
        uncertain = dict(loss, dead=False)
        samples = list(LOG.DAMAGE.health_samples([uncertain], parse([uncertain])))
        self.assertEqual([(10, 1, True), (11, 0, None)],
                         [(r["history"], r["hp"], r["alive"]) for r in samples])


def squad_unit(identity, hp, dead=False, results=(), owner=7, cosmetic=False):
    """Expose native life flags independently from the HP counter."""
    target = native.unit(identity, owner=owner, hp=hp, results=results)
    target.IsAlive = lambda: not dead
    target.IsDead = lambda: dead
    target.GetTeam = lambda: "XCom"
    target.GetMyTemplate = lambda: NS(bIsCosmetic=cosmetic)
    return target


def award(identity, points=-1000):
    """Supply a committed native score observation independent of a death."""
    return NS(ObjectID=identity, ScoringType="CMPT_DeadSoldier", AddedPoints=points, LadderBonus=0)


def install_observers(uc):
    """Execute the UC methods using only native iteration and delegate API doubles."""
    for name, args, setup in (
        ("NextMissionDelta", "HeadIndex", ""),
        ("ConfirmObservedDelta", "Frame", ""),
        ("ReportDeltaGaps", "First,ScanStart,FirstMissing", ""),
        ("ReconcileMissionDeltas", "Head,bNotification=False", "Published = none; DrainHead = none;"),
        ("IsCommittedMissionFrame", "HistoryState", ""),
        ("RecordCommittedLoss", "BeforeUnit,Target,HistoryIndex", ""),
        ("RecordCommittedLosses", "HistoryState", "Visited = 0; bDrain = false;"),
        ("RecordScoreDeltas", "HistoryState", ""),
        ("NeedsCommittedResults", "HistoryState", "Visited = 0;"),
        ("OnCommittedMissionFrame", "HistoryState", ""),
        ("RegisterScoreObservers", "", ""),
        ("UnregisterScoreObservers", "", ""),
    ):
        body = setup + function_body(lifecycle.SOURCE, name)
        body = body.replace("for (Index = ScanStart; Index <= Head.HistoryIndex && !bLimitReported; ++Index)\n    {",
                            "for Index in range(ScanStart, Head.HistoryIndex + 1) { if (bLimitReported) break;")
        body = body.replace("foreach HistoryState.IterateByClassType(class'XComGameState_ChallengeScore', ScoreState)",
                            "for ScoreState in HistoryState.Scores")
        body = body.replace('HistoryState.HistoryIndex $ ":" $ ScoreState.ObjectID',
                            'Join(HistoryState.HistoryIndex,":",ScoreState.ObjectID)')
        code = (f"def {name}({args}):\n    global LastCommittedObservation, NativeScoreProbe, ConfirmedFrame\n"
                "    global LastObservedMissionHistory, PendingNotificationIndex, ReconciledHistory, EmptyDeltaHead\n"
                + translate_body(native.adapt_uc(body)))
        exec(compile(code, f"APX_MissionRecorder.uc:{name}", "exec"), uc)


class CommittedRecorderTests(unittest.TestCase):
    """Drive the production delegate, existing history drain, Finish and ZIP analyzer together."""

    def setUp(self):
        """Bind the SDK timeline and disable unrelated UI notifications."""
        fixture = native.NativeDamageRecorderTests()
        fixture.setUp()
        self.uc, self.history, self.logs = fixture.uc, fixture.history, fixture.logs
        self.history.put(10, native.NativeContext("other"), (squad_unit(2, 1), squad_unit(3, 4)))
        self.battle = lifecycle.History().battle
        self.history.GetSingleGameStateObjectForClass = Mock(return_value=self.battle)
        self.history.FindStartStateIndex = Mock(return_value=10)
        self.history.RegisterOnNewGameStateDelegate = Mock()
        self.history.UnRegisterOnNewGameStateDelegate = Mock()
        self.uc.update(RecordedBattleID=8, RecordedMissionType="Test", RecordedStartStateIndex=10,
                       RecordedStartFrame=self.history.frames[10], LastObservedMissionHistory=10,
                       ConfirmedFrame=self.history.frames[10],
                       ReconciledHistory=0, EmptyDeltaHead=None,
                       RecordedScoreKeys=UCArray(), LastCommittedObservation=0, eTeam_XCom="XCom",
                       bRecordingEpochInvalid=False, bHasLadderScore=False, NativeScoreProbe=None,
                       XComGameState_BattleData=lambda x: x, XEVENTMGR=None,
                       Observe=lambda phase: self.uc["RecordResults"]())
        install_observers(self.uc)
        self.uc["RegisterScoreObservers"]()
        self.callback = self.history.RegisterOnNewGameStateDelegate.call_args.args[0]
        self.uc["Emit"]("start", "|history=10|mission=Test|revision=mission-report-v90")
        for identity, hp in ((2, 1), (3, 4)):
            self.uc["Emit"]("unit", f"|scope=friendly|id={identity}|hp={hp}|alive=True")

    def commit(self, index, changed=(), scores=(), context=None):
        """Insert one delta, then dispatch the exact frame to the registered observer."""
        self.history.put(index, context or native.NativeContext("other"), changed)
        frame = self.history.frames[index]
        frame.Scores = scores
        self.callback(frame)
        return frame

    def strike(self, index, source, dead=True, scores=()):
        """Resolve an attack with optional independent damage provenance and a 1 HP target."""
        context = native.NativeContext("ability", source=88, primary=2)
        hit = native.hit(context, hp=5, source=source)
        hit.SourceEffect.AbilityInputContext.AbilityTemplateName = context.InputContext.AbilityTemplateName
        self.history.visibility[index] = [88]
        return self.commit(index, [squad_unit(2, 0, dead, [hit])], scores, context)

    def report(self):
        """Pass the actual emitted fields through the command-line ZIP reader."""
        rows = lifecycle.TerminalLifecycleTests.terminal_report_rows(self)
        return run_synthetic_bundle(("commit", rows))["sessions"][0]

    def test_loss_in_winning_player_update_then_normal_poll(self):
        """Preserve two deaths and one proven attack when defeat and the final hit coincide."""
        self.commit(11, [squad_unit(3, 0, True)])
        self.battle.VictoriousPlayer.ObjectID = 9
        frame = self.strike(12, 88, scores=[award(100)])
        self.callback(frame)
        self.uc["Emit"]("unit", "|scope=friendly|id=2|hp=0|alive=False")
        self.uc["Finish"]("tactical_game_ended")
        self.uc["Finish"]("tactical_game_ended")
        self.callback(frame)
        self.history.UnRegisterOnNewGameStateDelegate.assert_called_once_with(self.callback)
        run = self.report()
        self.assertEqual("loss", run["outcome"])
        self.assertEqual({"friendly": 2}, run["observed_deaths"])
        self.assertEqual({"friendly": 5}, run["observed_hp_loss"])
        self.assertEqual([2, 1, 1, 1, 1], [run["events"][kind] for kind in
                         ("unit_loss", "result", "damage_result", "score_delta", "end")])
        damage = run["unattributed_damage"]
        hit, = damage["observed_attack_damage"]
        self.assertEqual((88, 1, 5), (hit["source"], hit["hp_loss"], hit["native_hp_damage"]))
        self.assertEqual([3], [row["unit"] for row in damage["unexplained_hp_drops"]])
        self.assertEqual([], damage["resolved_target_losses"])
        self.assertIsNone(run["attempt_verdict"]["score"])

    def test_missing_source_and_late_score_survive_world_loss(self):
        """A visible actor and a delayed penalty do not identify a missing damage source."""
        self.strike(11, 0)
        frame = self.commit(12, scores=[award(0), award(101), award(101)])
        self.callback(frame)
        self.uc["XCOMHISTORY"] = None
        self.uc["Finish"]("controller_destroyed")
        run = self.report()
        self.assertEqual("unknown", run["outcome"])
        self.assertEqual({"friendly": 1}, run["observed_deaths"])
        self.assertEqual("history_missing", run["recording_context"]["first"])
        self.assertEqual((11, 12), (run["recording_context"]["history"], run["recording_context"]["last_valid"]))
        score = run["game_scoring"]["official"]
        self.assertFalse(score["terminal_snapshot"])
        self.assertEqual([(101, 12)], [(row["score_id"], row["history"]) for row in score["score_events"]])
        damage = run["unattributed_damage"]
        hit, = damage["resolved_target_losses"]
        self.assertIsNone(hit["source"])
        self.assertIn("missing_source", hit["reasons"])
        self.assertEqual([], damage["unexplained_hp_drops"])

    def test_score_revisions_survive_drain_without_inventing_deaths(self):
        """One score object revised twice has two observations and no casualty evidence."""
        self.commit(11, scores=[award(101)])
        self.commit(12, scores=[award(101, -2000)])
        self.uc["RecordResults"]()
        self.uc["Finish"]("controller_destroyed")
        run = self.report()
        self.assertEqual({}, run["observed_deaths"])
        self.assertEqual(2, run["events"]["score_delta"])
        self.assertEqual(["11:101", "12:101"], self.uc["RecordedScoreKeys"])
        self.assertIsNone(run["attempt_verdict"]["score"])

    def test_uncommitted_duplicate_and_pre_recording_frames(self):
        """Reject absent, stale, future and same-index impostor deltas without reading scores."""
        for frame in (None, self.history.frames[10], NS(HistoryIndex=11)):
            self.callback(frame)
        self.history.put(11, native.NativeContext("other"), ())
        self.callback(NS(HistoryIndex=11))
        self.assertEqual(3, len(self.logs))
        self.assertEqual(10, self.uc["HistoryCursor"])
        self.assertEqual(0, self.uc["LastCommittedObservation"])

    def test_matches_recording_frame_never_probes_an_inaccessible_slot(self):
        """A missing reference, sentinel or future index cannot prove continuity."""
        check = self.uc["MatchesRecordingFrame"]
        trusted = self.history.frames[10]
        self.history.transition_reads.clear()
        for index, frame in ((-1, trusted), (11, trusted), (10, None)):
            self.assertFalse(check(index, frame, 10, "confirmed_frame_changed"))
        self.assertEqual([], self.history.transition_reads)
        self.assertFalse(self.uc["bRecordingEpochInvalid"])
        self.assertTrue(check(10, trusted, 10, "confirmed_frame_changed"))
        self.assertEqual([10], self.history.transition_reads)

    def test_stable_recording_head_requires_both_references_and_current_frame(self):
        """Keep the original anchor while each of the three slots is temporarily missing."""
        self.commit(11)
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.commit(12)
        head = self.uc["StableRecordingHead"]
        for index in (10, 11, 12):
            saved = self.history.frames.pop(index)
            self.assertIsNone(head(12))
            self.assertEqual("frame_unavailable", self.uc["CurrentContextIssue"])
            self.history.frames[index] = saved
            self.assertIs(self.history.frames[12], head(12))
            self.assertIs(self.history.frames[11], self.uc["ConfirmedFrame"])
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.assertEqual("", self.uc["CurrentContextIssue"])

    def test_latent_submission_skips_publication_before_first_real_rollback(self):
        """Neither view may replace the first diagnostic or conceal a subsequent real rewind."""
        self.commit(11, scores=[award(100)])
        for building, submitting in ((True, False), (False, True)):
            self.uc["RecordedRules"] = NS(BuildingLatentGameState=building,
                                          IsDoingLatentSubmission=lambda: submitting)
            self.history.transition_reads.clear()
            self.history.current = 10
            self.assertFalse(self.uc["IsRecordingMission"]())
            self.commit(12, [squad_unit(2, 0, True)], [award(101)])
            self.assertEqual([], self.history.transition_reads)
            self.assertEqual(["11:100"], self.uc["RecordedScoreKeys"])
            self.assertFalse(self.uc["bRecordingEpochInvalid"])
        self.uc["RecordedRules"] = None
        self.history.current = 10
        self.uc["Finish"]("controller_destroyed")
        run = self.report()
        context = run["recording_context"]
        self.assertEqual(("latent_update", "history_rewound", "invalid"),
                         (context["first"], context["final"], context["status"]))
        self.assertNotIn("unit_loss", run["events"])

    def test_notification_identity_and_distance_do_not_override_the_trusted_prefix(self):
        """A stale delegate has no authority even if its number happens to match."""
        stale = self.commit(17)
        self.history.put(17, native.NativeContext("other"), ())
        stale.Scores = [award(103)]
        self.callback(stale)
        self.assertEqual([], self.uc["RecordedScoreKeys"])
        self.history.current = 10
        self.history.transition_reads.clear()
        self.callback(stale)
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.assertEqual({10}, set(self.history.transition_reads))
        self.assertEqual(10, self.uc["LastObservedMissionHistory"])
        self.assertIn("notification_receded", self.uc["FirstContextFields"])

    def test_empty_notification_can_lead_the_readable_view(self):
        """Read only the stable prefix until a later main poll confirms the new head."""
        self.commit(11)
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.commit(12)
        self.history.current = 11
        self.history.transition_reads.clear()
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.assertNotIn(12, self.history.transition_reads)
        self.commit(13, scores=[award(102)])
        self.uc["Finish"]("controller_destroyed")
        run = self.report()
        self.assertEqual(["13:102"], list(self.uc["RecordedScoreKeys"]))
        self.assertEqual("recovered", run["recording_context"]["status"])
        self.assertEqual("notification_receded", run["recording_context"]["first"])
        self.assertEqual(13, run["recording_context"]["last_valid"])
        self.assertEqual(12, run["recording_context"]["first_notification"])
        self.assertIn("observed=11, notification=12", LOG.recording_context_line(run["recording_context"]))
        closing = LOG.parse_record(self.logs[-1])
        for bad in (11, 0, True, None, "12"):
            self.assertIsNone(LOG.summarize_recording_context([dict(closing, context_first_notification=bad)]))

    def test_tentative_interrupt_does_not_publish_or_poison_a_reused_index(self):
        """A tentative head can disappear before its numeric slot is used for real."""
        context = native.NativeContext("ability", source=88, primary=2)
        context.InterruptionStatus = "eInterruptionStatus_Interrupt"
        self.commit(11, [squad_unit(2, 0, True)], [award(101)], context)
        self.assertEqual(3, len(self.logs))
        self.assertFalse(self.uc["IsRecordingMission"]())
        self.assertEqual((10, 10), (self.uc["LastObservedMissionHistory"], self.uc["HistoryCursor"]))
        self.history.current = 10
        del self.history.frames[11]
        self.commit(11, scores=[award(102)])
        self.uc["Finish"]("controller_destroyed")
        run = self.report()
        self.assertEqual(["11:102"], list(self.uc["RecordedScoreKeys"]))
        self.assertNotIn("unit_loss", run["events"])
        self.assertEqual("tentative_interrupt", run["recording_context"]["first"])
        self.assertEqual("recovered", run["recording_context"]["status"])

    def test_replaced_confirmed_frame_below_a_newer_head_is_permanent(self):
        """A reused index must not hide a changed trusted prefix under the same battle ID."""
        self.commit(11)
        self.assertTrue(self.uc["IsRecordingMission"]())
        self.history.put(11, native.NativeContext("other"), ())
        self.commit(12, scores=[award(103)])
        self.assertFalse(self.uc["IsRecordingMission"]())
        self.assertEqual([], list(self.uc["RecordedScoreKeys"]))
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual("confirmed_frame_changed", self.report()["recording_context"]["first"])

    def test_rewind_before_cursor_filter_is_permanent(self):
        """Detect a dropped head even if the score-only frame did not move the cursor."""
        self.commit(12, scores=[award(1)])
        self.history.current = 10
        self.callback(self.history.frames[10])
        self.commit(13, [squad_unit(2, 0, True)], [award(2)])
        self.uc["Finish"]("controller_destroyed")
        end = LOG.parse_record(self.logs[-1])
        self.assertEqual(("history_rewound", 12, 10), (end["context_first"],
                         end["context_last_valid"], end["history"]))
        self.assertEqual(["12:1"], self.uc["RecordedScoreKeys"])

    def test_changed_world_and_same_index_reload_are_sealed(self):
        """Reject foreign state before accessing targets or score objects in it."""
        for change in ("history_changed", "start_frame_changed", "battle_id_changed"):
            with self.subTest(change=change):
                self.setUp()
                if change == "history_changed":
                    self.uc["XCOMHISTORY"] = Mock(spec=["GetCurrentHistoryIndex"])
                    self.uc["XCOMHISTORY"].GetCurrentHistoryIndex.return_value = 11
                elif change == "start_frame_changed":
                    self.history.put(10, native.NativeContext("other"), ())
                else:
                    self.battle.ObjectID = 15
                self.commit(11, [squad_unit(2, 0, True)], [award(2)])
                self.uc["Finish"]("controller_destroyed")
                self.assertEqual(4, len(self.logs))
                self.assertEqual(change, self.report()["recording_context"]["first"])
                self.history.UnRegisterOnNewGameStateDelegate.assert_called_once_with(self.callback)

    def test_loss_eligibility_and_early_budget(self):
        """Only local non-cosmetic units with an adjacent living predecessor qualify."""
        record = self.uc["RecordCommittedLoss"]
        victim = squad_unit(2, 0, True)
        for previous in (None, squad_unit(3, 1), squad_unit(2, 0, True), squad_unit(2, 2, owner=8)):
            self.assertFalse(record(previous, victim, 11))
        self.assertFalse(record(squad_unit(2, 1), squad_unit(2, 2), 11))
        self.commit(11, [squad_unit(2, 0, owner=8), squad_unit(3, 0, cosmetic=True)])
        self.assertEqual(3, len(self.logs))
        self.commit(13, [victim])
        self.assertEqual(3, len(self.logs))
        self.commit(14, [squad_unit(5, 1, owner=8)] * 257)
        gaps = [LOG.parse_record(line) for line in self.logs[3:]]
        self.assertEqual([(14, "loss_unit_budget"), (12, "loss_frame_missing")],
                         [(row["history"], row["reason"]) for row in gaps])

    def test_no_death_from_zero_hp_and_no_source_from_ability_alone(self):
        """Neither an unconfirmed death nor an unmatched attack may gain certainty."""
        context = native.NativeContext("ability", source=88, primary=2)
        self.history.visibility[11] = [88]
        self.commit(11, [squad_unit(2, 0)], context=context)
        self.uc["XCOMHISTORY"] = None
        self.uc["Finish"]("controller_destroyed")
        run = self.report()
        self.assertEqual({}, run["observed_deaths"])
        self.assertEqual({}, run["confirmed_target_eliminations"])
        self.assertEqual({"friendly": 1}, run["observed_hp_loss"])
        self.assertNotIn("score_delta", run["events"])
        hit, = run["unattributed_damage"]["resolved_target_losses"]
        self.assertIn("missing_native_damage_source", hit["reasons"])

    def test_cap_while_writing_the_hit_preserves_terminal_boundary(self):
        """Detail loss never consumes a terminal slot or advances a partially read frame."""
        self.uc.update(MaxRecords=100, Sequence=99)
        self.strike(11, 88)
        self.commit(12, scores=[award(15)])
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual(["unit_loss", "limit", "end"],
                         [LOG.parse_record(r)["event"] for r in self.logs[-3:]])
        self.assertEqual(2, LOG.parse_record(self.logs[-1])["history_pending"])
        self.assertEqual([], self.uc["RecordedScoreKeys"])

    def test_incoming_miss_and_prior_shot_cannot_explain_later_casualty(self):
        """Keep the incoming result while leaving a separate HP-only loss unexplained."""
        context = native.NativeContext("ability", source=88, primary=99, extra=[2])
        context.ResultContext.MultiTargetHitResults[0] = "eHit_Miss"
        self.history.visibility[11] = [88]
        self.commit(11, context=context)
        self.assertEqual(11, self.uc["HistoryCursor"])
        self.commit(12, [squad_unit(2, 0, True)])
        self.uc["XCOMHISTORY"] = None
        self.uc["Finish"]("controller_destroyed")
        run = self.report()
        self.assertEqual(1, run["events"]["result_target"])
        drop, = run["unattributed_damage"]["unexplained_hp_drops"]
        self.assertEqual((12, 1), (drop["history"], drop["hp_loss"]))

    def test_winner_delta_drains_outgoing_action_without_reading_final_score(self):
        """Use committed battle evidence for scheduling only. Finish still owns the outcome."""
        self.commit(11, context=native.NativeContext("ability", source=2, primary=88))
        self.assertEqual(10, self.uc["HistoryCursor"])
        self.battle.VictoriousPlayer.ObjectID = 7
        context = native.NativeContext("other")
        context.AssociatedState = NS(GetGameStateForObjectID=lambda key: self.battle if key == 8 else None)
        self.commit(12, context=context)
        self.assertEqual(12, self.uc["HistoryCursor"])
        self.assertEqual("result", LOG.parse_record(self.logs[-1])["event"])
        self.uc["XCOMHISTORY"] = None
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual("unknown", self.report()["outcome"])

    def test_two_native_hits_consume_the_terminal_hp_pair_once(self):
        """Two separate damage amounts neither multiply net HP nor share a guessed source."""
        context = native.NativeContext("other")
        self.commit(11, [squad_unit(2, 0, True, [native.hit(context, 1), native.hit(context, 3)])],
                    context=context)
        self.uc["Finish"]("controller_destroyed")
        run = self.report()
        damage = run["unattributed_damage"]
        self.assertEqual({"friendly": 1}, run["observed_hp_loss"])
        self.assertEqual(2, len(damage["resolved_target_losses"]))
        self.assertEqual([], damage["unexplained_hp_drops"])
        self.assertTrue(all(hit["hp_loss"] is None for hit in damage["resolved_target_losses"]))

    def test_simultaneous_casualties_keep_their_own_previous_frame(self):
        """Neither unit advances the other unit's lower bound past the same-frame hit."""
        context = native.NativeContext("ability", source=88, primary=2, extra=[3])
        self.commit(11, [squad_unit(i, 0, True, [native.hit(context, hp=5, target=i)])
                         for i in (2, 3)], context=context)
        self.uc["XCOMHISTORY"] = None
        self.uc["Finish"]("controller_destroyed")
        rows = lifecycle.TerminalLifecycleTests.terminal_report_rows(self)
        report = run_synthetic_bundle(("pair", rows))
        run = report["sessions"][0]
        self.assertEqual({"friendly": 2}, run["observed_deaths"])
        damage = run["unattributed_damage"]
        self.assertEqual(2, len(damage["resolved_target_losses"]))
        self.assertEqual([], damage["unexplained_hp_drops"])
        self.assertEqual([2, 3], [row["id"] for row in run["committed_unit_losses"]])
        self.assertIn("Observed squad HP loss=5, deaths=2", LOG.human_summary(report))

    def test_visible_inconsistent_hit_remains_unattributed(self):
        """A source in sight with a different ability reference is no direct attack proof."""
        context = native.NativeContext("ability", source=88, primary=2)
        hit = native.hit(context, 1, source=88)
        hit.SourceEffect.AbilityStateObjectRef.ObjectID = 100
        self.history.visibility[11] = [88]
        self.commit(11, [squad_unit(2, 0, True, [hit])], context=context)
        damage = self.report()["unattributed_damage"]
        hit, = damage["resolved_target_losses"]
        self.assertIsNone(hit["source"])
        self.assertIn("unverified_source_evidence", hit["reasons"])


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class CommittedSDKTests(unittest.TestCase):
    """Check the history contract and the ordering of deferred score updates."""

    def test_history_insertion_before_score_submission(self):
        """Verify available delegate APIs and the stock post-commit score path."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        history = (sdk / "XComGameStateHistory.uc").read_text(encoding="cp1252")
        self.assertIn("delegate OnNewGameStateDelegate(XComGameState NewGameState)", history)
        self.assertIn("function RegisterOnNewGameStateDelegate(", history)
        self.assertIn("function UnRegisterOnNewGameStateDelegate(", history)
        rules = (sdk / "X2GameRuleset.uc").read_text(encoding="cp1252")
        submit = function_body(rules, "SubmitGameStateInternal")
        self.assertLess(submit.index("CachedHistory.AddGameStateToHistory(NewGameState)"),
                        submit.index("EventManager.OnGameStateSubmitted(NewGameState)"))
        ladder = (sdk / "XComGameState_LadderProgress.uc").read_text(encoding="cp1252")
        self.assertIn("'KillMail', OnUnitKilled, ELD_OnStateSubmitted", ladder)
        killed = function_body(ladder, "OnUnitKilled")
        self.assertLess(killed.index("CMPT_DeadSoldier"), killed.index("SubmitGameState"))
        self.assertIn("function bool IsDead() const", (sdk / "XComGameState_Unit.uc").read_text(encoding="cp1252"))

    def test_tentative_interrupt_and_async_barriers(self):
        """Check the WOTC ordering that requires two independent recording guards."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        rules = (sdk / "X2GameRuleset.uc").read_text(encoding="cp1252")
        submit = function_body(rules, "SubmitGameStateContext_Internal")
        tentative = submit.index("SubmitGameStateInternal(InterruptedGameState, true")
        self.assertLess(submit.index("eInterruptionStatus_Interrupt"), tentative)
        self.assertLess(tentative, submit.index("ObliterateGameStatesFromHistory(1)"))
        tick = rules[rules.index("event Tick(float DeltaTime)"):]
        self.assertLess(tick.index("! IsDoingLatentSubmission()"), tick.index("EndLatentUpdate()"))
        self.assertLess(tick.index("EndLatentUpdate()"), tick.index("BuildingLatentGameState = false"))
