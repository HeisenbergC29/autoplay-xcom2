"""#418. Exercise the recorder's shared limit, callback, poll, close and CLI reader."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_availability_updates_v115 as offers
import test_committed_action_v90 as observer
import test_mission_reconciliation_v100 as reconciliation
import test_recorder_native_damage as native
from test_mission_log import LOG


class DamageReserveTests(unittest.TestCase):
    """Use production UC fragments with history doubles and the real report reader."""

    def setUp(self):
        """Start at a stable frame with two living squad members, 1 and 4 HP."""
        self.fixture = reconciliation.ReconciliationTests()
        self.fixture.setUp()
        self.fixture.rules.BuildingLatentGameState = False
        self.fx = self.fixture.fixture
        self.events = self.fixture.events
        self.uc = self.fx.uc
        self.uc.update(MaxRecords=100, ReadRoster=Mock())
        self.fx.logs[0] = self.fx.logs[0].replace("mission-report-v100", "mission-report-v116")

    def fill(self, remaining=0):
        """Spend real detail slots without injecting a sequence number or a truncation flag."""
        for _ in range(self.uc["DetailLimit"]() - self.uc["Sequence"] - remaining):
            self.uc["Emit"]("candidate", "|kind=move|score=3")

    def truncate(self):
        """Cross the ordinary boundary with a marker and try to reopen it through both emitters."""
        self.fill()
        self.uc["Emit"]("marker", "|kind=manual")
        self.uc["Emit"]("candidate", "|score=1")
        self.uc["EmitDamage"]("marker", 10, "|kind=manual")
        self.uc["ReportDetailLimit"]()
        self.assertEqual(91, len(self.fx.logs))
        notice, = self.events("limit")
        self.assertEqual((91, 90, 10), (notice["seq"], notice["detail_limit"], notice["damage_reserve"]))
        self.assertFalse(self.events("damage_history_gap"))

    def change(self, index, hp, shield=0):
        """Commit a masked source with one fresh result in a distinct native context."""
        context = native.NativeContext("other")
        injury = native.hit(context, hp=0 if shield else 1, shield=shield, source=90, target=3)
        return self.fx.commit(index, [observer.squad_unit(3, hp, results=[injury])], context=context)

    def test_limit_rounding_clamps_and_default_size(self):
        """Check integral rounding on small settings and the constant maximum reserve."""
        for cap, boundary in ((1, 90), (100, 90), (109, 99), (111, 100), (5119, 4608),
                              (5120, 4608), (20000, 19488), (150000, 99488)):
            self.uc["MaxRecords"] = cap
            self.assertEqual(boundary, self.uc["DetailLimit"]())

    def test_cut_offer_then_callback_and_zip(self):
        """Interrupt the real v115 list and continue in the same recorder with a fatal hit."""
        self.fill(2)
        offer = offers.AvailabilityRecording()
        offer.setUp()
        # Swap the native cache double for the duration of the availability call only.
        original = self.uc.copy()
        observe = offers.recorder_entry(offer.fx, self.fx.logs, offer.cache, offer.units, self.uc["Emit"])
        observe(offer.actor, 0)
        self.uc.update({k: v for k, v in original.items() if k not in ("Sequence", "bLimitReported")})
        self.assertEqual(["ability_set", "ability", "limit"],
                         [LOG.parse_record(line)["event"] for line in self.fx.logs[-3:]])
        self.fx.callback(self.fx.strike(11, 88, scores=[observer.award(71)]))
        self.uc["Observe"]("manual")
        self.uc["Finish"]("controller_destroyed")
        self.uc["Finish"]("controller_destroyed")
        self.uc["ReadRoster"].assert_not_called()
        self.assertEqual(94, len(self.fx.logs))
        self.assertEqual(["11:2:0"], [row["damage_key"] for row in self.events("damage_result")])
        self.assertEqual([(2, 11, True)], [(r["id"], r["history"], r["dead"]) for r in self.events("unit_loss")])
        self.assertFalse(self.events("score_delta") + self.events("result") + self.events("damage_history_gap"))
        end, = self.events("end")
        self.assertEqual((10, 1, True, False), tuple(end[key] for key in
                         ("history", "history_pending", "details_truncated", "damage_reserve_exhausted")))
        report = self.fx.report()
        self.assertEqual({"friendly": 1}, report["observed_deaths"])
        self.assertEqual(1, report["ability_availability"]["gaps"]["limit"])
        self.assertEqual([], report["ability_availability"]["latest"])
        coverage = report["unattributed_damage"]["coverage"]
        self.assertEqual(("partial", 91, 0, []), tuple(coverage[key] for key in
                         ("status", "limit_seq", "missing_sequence_count", "damage_history_gaps")))

    def test_poll_recovers_two_losses_and_shield_only_once(self):
        """Catch delayed hits, including shield absorption without a fabricated HP transition."""
        self.truncate()
        self.fixture.rules.BuildingLatentGameState = True
        self.change(11, 3)
        self.change(12, 2)
        self.fixture.rules.BuildingLatentGameState = False
        self.uc["Observe"]("manual")
        shield = self.change(13, 2, shield=2)
        self.fx.callback(shield)
        self.uc["Observe"]("manual")
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual([(11, 4, 3), (12, 3, 2)],
                         [(r["history"], r["hp_before"], r["hp"]) for r in self.events("unit_loss")])
        rows = self.events("damage_result")
        self.assertEqual([("11:3:0", 1, 0), ("12:3:0", 1, 0), ("13:3:0", 0, 2)],
                         [(r["damage_key"], r["native_hp_damage"], r["native_shield_absorbed"]) for r in rows])
        self.assertTrue(all(r["source"] == 0 for r in rows))
        self.assertNotIn("Private", "".join(self.fx.logs))
        self.assertEqual({"friendly": 2}, self.fx.report()["observed_hp_loss"])
        self.assertEqual(3, self.events("end")[0]["history_pending"])
        self.uc["ReadRoster"].assert_not_called()

    def test_finish_alone_recovers_a_native_bleedout(self):
        """Use an expired native effect and adjacent life flags without an invented attack."""
        self.truncate()
        self.fixture.rules.BuildingLatentGameState = True
        bleeding = observer.squad_unit(2, 1)
        bleeding.IsBleedingOut = lambda: True
        self.fx.commit(11, [bleeding])
        tick = native.NativeContext("effect_tick")
        native.tick_fixture(tick, native.hit(tick), status_name="BleedingOut")
        frame = self.fx.commit(12, [observer.squad_unit(2, 0, True)], context=tick)
        self.fixture.rules.BuildingLatentGameState = False
        self.uc["Finish"]("controller_destroyed")
        self.fx.callback(frame)
        self.assertEqual([12], [r["history"] for r in self.events("unit_loss")])
        row, = self.events("bleedout_death")
        self.assertEqual((12, 2, 701), (row["history"], row["target"], row["bleedout_effect_id"]))
        self.assertFalse(self.events("damage_result"))
        self.assertEqual(1, len(self.fx.report()["unattributed_damage"]["bleedout_deaths"]))

    def test_hard_cap_marks_first_omission_and_preserves_score_and_end(self):
        """Nine protected observations plus one gap use the ten remaining slots exactly."""
        self.truncate()
        for index in range(11, 20):
            self.change(index, 4, shield=1)
        self.assertEqual(100, len(self.fx.logs))
        self.assertFalse(self.events("damage_history_gap"))
        self.fx.callback(self.fx.strike(20, 88))
        self.change(21, 3)
        self.uc["Observe"]("manual")
        self.uc.update(bHasLadderScore=True, RecordedLadderIndex=1, RecordedLadderRung=1)
        self.uc["Finish"]("controller_destroyed")
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual(list(range(1, 104)), [LOG.parse_record(line)["seq"] for line in self.fx.logs])
        gap, = self.events("damage_history_gap")
        self.assertEqual((101, 20, "damage_record_limit", "unit_loss"),
                         tuple(gap[key] for key in ("seq", "history", "reason", "omitted")))
        self.assertEqual(9, len(self.events("damage_result")))
        self.assertFalse(self.events("unit_loss"))
        self.assertEqual([102], [row["seq"] for row in self.events("game_score")])
        end, = self.events("end")
        self.assertEqual((103, 11, True), (end["seq"], end["history_pending"], end["damage_reserve_exhausted"]))
        report = self.fx.report()
        self.assertEqual({}, report["observed_deaths"])
        coverage = report["unattributed_damage"]["coverage"]
        self.assertEqual(["damage_record_limit"], [g["reason"] for g in coverage["damage_history_gaps"]])
        self.assertEqual("partial", coverage["status"])

    def test_bounded_tail_and_missing_frame_are_explicit(self):
        """Budget and missing-frame gaps remain visible for both loss and native result scans."""
        self.truncate()
        self.uc["MaxHistoryFramesPerObserve"] = 16
        self.fixture.rules.BuildingLatentGameState = True
        for index in range(11, 31):
            if index != 19:
                self.fx.commit(index)
        self.fx.strike(31, 88)
        self.fixture.rules.BuildingLatentGameState = False
        self.uc["Observe"]("manual")
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual([(11, 15, "loss_frame_budget"), (19, None, "loss_frame_missing"),
                          (11, 15, "native_frame_budget"), (19, None, "native_frame_missing")],
                         [(r["history"], r.get("last"), r["reason"]) for r in self.events("damage_history_gap")])
        self.assertEqual([31], [r["history"] for r in self.events("damage_result")])
        self.assertEqual(21, self.events("end")[0]["history_pending"])

    def test_replaced_history_seals_the_reserve(self):
        """Never borrow a replacement battle's hit, even on a late delegate or repeated close."""
        self.truncate()
        self.uc["XCOMHISTORY"] = NS(GetCurrentHistoryIndex=lambda: 11)
        self.fx.callback(self.fx.strike(11, 88))
        self.uc["Observe"]("manual")
        self.uc["Finish"]("controller_destroyed")
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual(92, len(self.fx.logs))
        self.assertEqual(["history_changed"], [r["context_final"] for r in self.events("recording_context_lost")])
        self.assertFalse(self.events("unit_loss") + self.events("damage_result") + self.events("end"))

    def test_cross_boundary_between_loss_and_native_hit(self):
        """The native hit consumes the first protected slot and cannot be replayed by Finish."""
        self.fill(1)
        self.fx.callback(self.fx.strike(11, 88))
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual(["unit_loss", "limit", "damage_result", "end"],
                         [LOG.parse_record(line)["event"] for line in self.fx.logs[-4:]])
        self.assertEqual(10, self.uc["HistoryCursor"])
        self.assertEqual(11, self.uc["LastNativeDamageHistory"])
        self.assertEqual(1, len(self.events("damage_result")))

    def test_spare_budget_uses_full_details(self):
        """A short run still records the original incoming action and advances the detail cursor."""
        self.fx.callback(self.fx.strike(11, 88))
        self.uc["Observe"]("manual")
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual(1, len(self.events("result")))
        self.assertEqual(1, len(self.events("damage_result")))
        self.assertFalse(self.events("limit") + self.events("damage_history_gap"))
        self.assertEqual(0, self.events("end")[0]["history_pending"])
        self.assertFalse(self.events("end")[0]["details_truncated"])
        self.assertFalse(self.events("end")[0]["damage_reserve_exhausted"])
        self.uc["ReadRoster"].assert_called()

    def test_partial_frame_spends_the_same_native_scan_budget(self):
        """One frame before the switch plus the newest fifteen must not trigger a seventeenth read."""
        self.fill(1)
        self.uc.update(MaxHistoryFramesPerObserve=16,
                       RecordNativeDamageFrame=Mock(wraps=self.uc["RecordNativeDamageFrame"]))
        self.fixture.rules.BuildingLatentGameState = True
        self.change(11, 4, shield=1)
        for index in range(12, 27):
            self.fx.commit(index)
        self.change(27, 4, shield=1)
        self.fixture.rules.BuildingLatentGameState = False
        # Reporting the loss window consumes the last ordinary slot before the first hit.
        self.uc["Observe"]("manual")
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual([11, *range(13, 28)], [call.args[0].HistoryIndex for call in
                                              self.uc["RecordNativeDamageFrame"].call_args_list])
        self.assertEqual([11, 27], [r["history"] for r in self.events("damage_result")])
        loss_gap, gap = self.events("damage_history_gap")
        self.assertEqual((11, 11, "loss_frame_budget"),
                         (loss_gap["history"], loss_gap["last"], loss_gap["reason"]))
        self.assertEqual((12, 12, "native_frame_budget"), (gap["history"], gap["last"], gap["reason"]))

    def test_teardown_during_unsafe_score_wait_reads_only_reserved_damage(self):
        """A blocked score getter must never reopen roster sampling or erase a delayed hit."""
        self.truncate()
        self.fixture.rules.BuildingLatentGameState = True
        self.fx.strike(11, 88)
        self.fixture.rules.BuildingLatentGameState = False
        self.uc.update(bWaitingForTerminalScore=True, bHasLadderScore=True,
                       RecordedLadderIndex=1, RecordedLadderRung=1,
                       MissionScore=NS(CommittedLegacyEndIndex=lambda *args: -1, CanReadScoreNow=lambda: False))
        self.uc["Finish"]("controller_destroyed")
        self.assertEqual([11], [r["history"] for r in self.events("damage_result")])
        self.assertEqual([11], [r["history"] for r in self.events("unit_loss")])
        self.assertFalse(self.events("game_score")[0]["mission_points_known"])
        self.assertEqual(1, len(self.events("end")))
        self.uc["ReadRoster"].assert_not_called()
