"""Exercise #416 from the real recorder methods to the APXREC session summary.

The game cache, history and ability objects are doubles. Target signatures,
slot reuse, record emission, caps and replay are production code.
"""
from copy import copy
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_revival_diagnostics_v112 import availability_actor, recorder_entry
from test_revival_target_v113 import stock_offer
from test_single_target_stasis import stock_template


def analyze(lines):
    """Use the ordinary parser, duplicate handling, scoring and summaries."""
    return LOG.analyze_logs([("Launch.log", "\n".join(lines))])


def expected(action):
    """Project the input API into an independent tuple, without using the encoder."""
    return (action.AbilityObjectRef.ObjectID, action.AvailableCode, action.bInputTriggered,
            action.bFreeAim, action.AvailableTargetCurrIndex,
            [(t.PrimaryTarget.ObjectID, [r.ObjectID for r in t.AdditionalTargets])
             for t in action.AvailableTargets])


def actual(row):
    """Decode the recorded target groups for an equality check against native slots."""
    groups = [list(map(int, group.split("+"))) for group in row["target_ids"].split("/")[1:]]
    return (row["ability_id"], row["code"], row["input"], row["freeaim"], row["target_index"],
            [(group[0], group[1:]) for group in groups])


class AvailabilityRecording(unittest.TestCase):
    """Record the same two native actions through a changing session."""

    def setUp(self):
        """Use real logic for the recorder, handler, probes and emitter."""
        self.fx = stock_offer()
        self.actor = self.fx.medic
        self.actions = self.fx.fx.actions
        self.units = UCArray([availability_actor(self.actor.ObjectID)])
        self.cache = NS(ready=True, AvailableActions=self.actions)
        self.lines = []
        self.observe = recorder_entry(self.fx, self.lines, self.cache, self.units)
        self.env = self.observe.__globals__

    def additional(self, ability_id, target=1):
        """Make a second instance of the same offered template and a distinct native slot."""
        item = copy(self.fx.fx.objects[127])
        item.ObjectID = ability_id
        self.fx.fx.objects[ability_id] = item
        return self.fx.make_action(ability_id, target)

    def verify(self, emitted, actor=None, index=0):
        """Compare every native slot with both the stream and final JSON references."""
        actor = actor or self.actor
        start = len(self.lines)
        self.observe(actor, index)
        self.assertEqual(emitted, len(self.lines) - start)
        report = analyze(self.lines)
        self.assertFalse(report["malformed_records"])
        session, = report["sessions"]
        self.assertEqual(0, session["accepted_actions"])
        series = list(LOG.AVAILABILITY.iter_updates(session["records"]))
        update = next(u for u in reversed(series) if u["unit"] == actor.ObjectID)
        self.assertIsNotNone(update["rows"])
        self.assertEqual([expected(action) for action in self.actions], list(map(actual, update["rows"])))
        summary = session["ability_availability"]
        latest = next(u for u in summary["latest"] if u["unit"] == actor.ObjectID)
        self.assertEqual([row["seq"] for row in update["rows"]], latest["row_seqs"])
        return update["rows"]

    def test_round_trip_instance_code_order_removal_empty_reappearance(self):
        """A removal or permutation reuses surviving rows even if all slots move."""
        self.actions.append(self.additional(203))
        rows = self.verify(4)
        self.assertEqual(["overwatch", "RevivalProtocol", "overwatch"], [r["ability"] for r in rows])
        self.verify(0)
        self.actions[2].AvailableCode = "AA_CoolingDown"
        self.verify(2)
        self.actions[2] = self.additional(204)
        self.verify(2)
        self.actions[2] = self.additional(205)
        self.verify(2)
        self.actions.reverse()
        self.verify(1)
        self.actions.pop(0)
        self.verify(1)
        self.actions.clear()
        self.assertEqual((), self.verify(1))
        self.verify(0)
        self.actions.append(self.fx.revival)
        self.verify(2)

    def test_empty_first_scan_and_retarget_with_same_count(self):
        """Compare primary IDs, ordered secondary targets, zero primary and selected index."""
        self.actions.clear()
        self.verify(1)
        self.verify(0)
        self.actions.append(self.fx.revival)
        self.verify(2)
        target = self.fx.revival.AvailableTargets[0]
        target.PrimaryTarget.ObjectID = 405
        self.verify(2)
        target.AdditionalTargets.extend([NS(ObjectID=36), NS(ObjectID=37)])
        self.verify(2)
        target.AdditionalTargets.reverse()
        self.verify(2)
        self.fx.revival.bFreeAim = True
        target.PrimaryTarget.ObjectID = 0
        self.verify(2)
        self.fx.revival.AvailableTargets.extend(self.fx.make_action(126, 28).AvailableTargets)
        self.verify(2)
        self.fx.revival.AvailableTargets.reverse()
        self.verify(2)
        self.fx.revival.AvailableTargetCurrIndex = 1
        self.verify(2)
        self.fx.revival.bInputTriggered = False
        self.verify(2)
        self.fx.ability.CanActivateAbility.assert_not_called()
        self.fx.template.CheckTargetConditions.assert_not_called()

    def test_both_template_diagnostics_survive_reuse_and_change(self):
        """A new mismatch alone updates the offer without probing the target."""
        control = self.fx.fx.objects[127]
        template = stock_template()
        control.GetMyTemplateName = lambda: "Stasis"
        control.GetMyTemplate = lambda: template
        rows = self.verify(3)
        self.assertEqual("recognized", rows[0]["stasis_template_gate"])
        self.assertEqual("recognized", rows[1]["revival_template_gate"])
        self.fx.points.bMoveCost = True
        changed = self.verify(2)
        self.assertEqual(rows[0], changed[0])
        self.assertEqual("Points.bMoveCost", changed[1]["revival_field"])
        template.AbilityTargetConditions.clear()
        rejected = self.verify(2)
        self.assertNotEqual("recognized", rejected[0]["stasis_template_gate"])
        self.assertEqual(changed[1], rejected[1])
        self.fx.removal.DamageTypesRelevant.assert_not_called()

    def test_units_and_sessions_never_borrow_a_baseline(self):
        """Interleave same-template offers and confirm an independent initial list per actor."""
        self.verify(3)
        other = copy(self.actor)
        other.ObjectID = 91
        other.GetReference = lambda: NS(ObjectID=91)
        self.units.append(availability_actor(91))
        self.cache.UnitObjectRef = other.GetReference()
        self.verify(3, other, 1)
        self.actions.reverse()
        self.verify(1, other, 1)
        self.cache.UnitObjectRef = self.actor.GetReference()
        self.verify(1)
        foreign = self.lines[-1].replace("session=revival", "session=other")
        report = analyze(self.lines + [foreign])
        sessions = {s["session"]: s["ability_availability"] for s in report["sessions"]}
        self.assertEqual([1, 91], [u["unit"] for u in sessions["revival"]["latest"]])
        self.assertEqual([], sessions["other"]["latest"])
        self.assertEqual({"missing_base": 1}, sessions["other"]["gaps"])

    def test_bad_cache_does_not_confirm_a_removal(self):
        """The next successful read must be full even if the data did not change."""
        self.verify(3)
        for obj, attr, value, reason in (
                (self.cache, "ready", False, "cache"),
                (self.cache, "LastUpdateHistoryIndex", 41, "cache"),
                (self.cache, "UnitObjectRef", NS(ObjectID=4), "cache"),
                (self.fx.ability, "bRemoved", True, "instance"),
                (self.fx.revival.AbilityObjectRef, "ObjectID", 711, "instance"),
                (self.fx.revival.AbilityObjectRef, "ObjectID", 127, "instance"),
                (self.fx.ability, "GetMyTemplateName", lambda: "A" * 700, "row_limit")):
            with self.subTest(attr=attr, reason=reason), patch.object(obj, attr, value):
                before = len(self.lines)
                self.observe(self.actor, 0)
                self.observe(self.actor, 0)
                self.assertEqual(before+1, len(self.lines))
                self.assertEqual(reason, LOG.parse_record(self.lines[-1])["reason"])
                self.assertEqual([], analyze(self.lines)["sessions"][0]["ability_availability"]["latest"])
            self.verify(3)
            self.assertEqual(0, LOG.parse_record(self.lines[-3])["base"])

    def test_actor_and_epoch_guards(self):
        """Refuse other owners, changed history and an invalidated recording epoch."""
        self.verify(3)
        for key, value in (("OwnerPlayerID", 8), ("bRecordingEpochInvalid", True),
                           ("bLimitReported", True), ("bFinished", True)):
            with patch.dict(self.env, {key: value}):
                self.observe(self.actor, 0)
        self.assertEqual(3, len(self.lines))
        self.env["XCOMHISTORY"] = None
        self.observe(self.actor, 0)
        self.assertEqual("context", LOG.parse_record(self.lines[-1])["reason"])
        self.env["XCOMHISTORY"] = self.fx.fx.history
        self.verify(3)
        with patch.object(self.fx.fx.history, "GetCurrentHistoryIndex", side_effect=[42, 43]):
            self.observe(self.actor, 0)
        self.assertEqual("history_changed", LOG.parse_record(self.lines[-1])["reason"])
        self.verify(3)

    def test_offer_and_reference_bounds(self):
        """Support 128 distinct instances, then report unknown instead of a partial tail."""
        self.actions.extend(self.additional(500+i) for i in range(126))
        self.verify(129)
        self.actions.reverse()
        self.verify(1)
        self.actions.append(self.additional(900))
        self.observe(self.actor, 0)
        self.assertEqual("offer_limit", LOG.parse_record(self.lines[-1])["reason"])
        self.actions[:] = [self.fx.overwatch]
        first = self.fx.overwatch.AvailableTargets[0]
        first.AdditionalTargets.extend(NS(ObjectID=n) for n in range(1, 128))
        self.verify(2)
        first.AdditionalTargets.append(NS(ObjectID=200))
        self.observe(self.actor, 0)
        self.assertEqual("target_refs", LOG.parse_record(self.lines[-1])["reason"])
        first.AdditionalTargets.clear()
        self.verify(2)
        self.fx.overwatch.AvailableTargets[:] = [first] * 129
        self.observe(self.actor, 0)
        self.assertEqual("target_refs", LOG.parse_record(self.lines[-1])["reason"])
        self.assertLess(max(map(len, self.lines)), 900)

    def test_budget_invalidates_the_last_batch_once(self):
        """A long session drops no partial slot list and leaves no usable stale offer."""
        self.env.update(MaxRecords=50000, Sequence=24999)
        self.observe(self.actor, 0)
        self.assertGreater(self.units[0].AbilityBatch,0)
        for _ in range(3):
            self.observe(self.actor, 0)
        self.assertEqual(-1,self.units[0].AbilityBatch)
        rows = [LOG.parse_record(line) for line in self.lines]
        self.assertEqual(["ability_set","ability","ability","ability_gap"],[r["event"] for r in rows])
        self.assertEqual("diagnostic_budget",rows[-1]["reason"])

    def test_cap_mid_update_never_advances_baseline(self):
        """Exercise the real Emit limit in the middle of a changed list."""
        self.verify(3)
        self.env.update(MaxRecords=111, Sequence=98)
        self.actions.clear()
        self.actions.extend([self.additional(401), self.additional(402)])
        self.observe(self.actor, 0)
        self.assertEqual(1, self.units[0].AbilityBatch)
        self.assertTrue(self.env["bLimitReported"])
        self.assertEqual(["ability_set", "ability", "limit"],
                         [LOG.parse_record(line)["event"] for line in self.lines[-3:]])
        report = analyze(self.lines)["sessions"][0]["ability_availability"]
        self.assertEqual([], report["latest"])
        self.assertEqual(1, report["complete_updates"])
        self.assertEqual(1, report["gaps"]["limit"])

    def test_record_savings_and_periodic_resynchronization(self):
        """Count headers and all detail rows for a repeatable comparison with v114."""
        self.actions.extend(self.additional(301+i) for i in range(62))
        self.verify(65)
        for step in range(31):
            self.fx.revival.AvailableCode = "AA_NoTargets" if step % 2 == 0 else "AA_Success"
            self.observe(self.actor, 0)
            if step == 0:
                self.assertEqual(67, len(self.lines))  # v114 emitted 64 + 64.
        self.verify(0)
        self.assertEqual(127, len(self.lines))
        self.fx.revival.AvailableCode = "AA_Success"
        self.verify(65)
        self.assertEqual(192, len(self.lines))  # v114 emitted 33 * 64.
        self.assertEqual(0, LOG.parse_record(self.lines[-65])["base"])
        # Remove one row in the middle. Reuse is unsafe until the next complete checkpoint.
        damaged = self.lines[:66] + self.lines[67:]
        state = analyze(damaged)["sessions"][0]["ability_availability"]
        self.assertEqual(2, state["complete_updates"])
        self.assertEqual(1, len(state["latest"]))
        self.assertIn("missing_base", state["gaps"])



class AvailabilityEvidence(unittest.TestCase):
    """Check damaged, out-of-order and historical APXREC data without a game cache."""

    def header(self, seq, slots="s,x", base=0, history=50):
        """Construct one complete header, including the end-of-line sentinel."""
        return record(seq, "ability_set", f"unit=1|history={history}|base={base}|slots={slots}|sealed=1")

    def detail(self, seq, slot=0, ability=300):
        """Supply the scalar fields of one observed offer."""
        return record(seq, "ability", f"unit=1|batch={seq-slot-1}|slot={slot}|ability_id={ability}"
                      "|code=AA_Success|input=True|freeaim=False|targets=1|target_index=0"
                      "|target_ids=t/2+12|ability=Example|handler=combat|sealed=1")

    def summary(self, *lines):
        """Get the compact summary without altering parsed events."""
        return analyze(lines)["sessions"][0]["ability_availability"]

    def two_actors(self):
        """Use two live IDs that share an initial sequence of digits."""
        return [line.replace("unit=1|", f"unit={unit}|")
                for start, unit in ((1, 634), (3, 63468))
                for line in (self.header(start), self.detail(start + 1, ability=unit + 1))]

    def test_field_boundary_evidence(self):
        """A field after the actor closes its number, even with no value yet."""
        check = LOG.AVAILABILITY.ambiguous_recipient
        self.assertTrue(check(dict(event="ability")))
        self.assertFalse(check(dict(event="ability", decision=0)))
        self.assertFalse(check(dict(event="chosen")))
        for event, field in (("ability_set", "history"), ("ability_gap", "reason")):
            row = dict(event=event, decision=1, unit=634)
            self.assertTrue(check(row))
            row[field] = ""
            self.assertFalse(check(row))

    def test_partial_event_and_partial_actor_are_not_reliable_ids(self):
        """Cut every character after the event starts, even at parseable numeric prefixes."""
        first = self.two_actors()
        for event, fields in (("ability_set", "unit=63468|history=51|base=0|slots=s|sealed=1"),
                              ("ability_gap", "unit=63468|reason=cache")):
            line = record(5, event, fields)
            end_id = line.index("|", line.index("unit="))
            for cut in range(line.index("event=") + len("event="), len(line)):
                with self.subTest(tail=line[:cut].split("event=")[1]):
                    state = self.summary(*first, line[:cut])
                    self.assertEqual(2, state["complete_updates"])
                    self.assertNotIn(63468, [u["unit"] for u in state["latest"]])
                    if cut <= end_id:
                        self.assertEqual([], state["latest"])
                    self.assertTrue(state["gaps"])

    def test_known_actor_and_recovery_after_ambiguous_tail(self):
        """Preserve unrelated actors on a known gap and require fresh baselines after ambiguity."""
        first = self.two_actors()
        gap = record(5, "ability_gap", "unit=63468|reason=cache")
        header = self.header(5, "s").replace("unit=1|", "unit=63468|")
        for line in (gap, gap[:-3], header.removesuffix("|sealed=1")):
            with self.subTest(line=line):
                state = self.summary(*first, line)
                self.assertEqual([634], [u["unit"] for u in state["latest"]])
        state = self.summary(*first, header)
        self.assertEqual([[2], []], [u["row_seqs"] for u in state["latest"]])
        ambiguous = gap.partition("unit=")[0] + "unit=634"
        delta = self.header(6, "s,0", 3).replace("unit=1|", "unit=63468|")
        restored = [line.replace("unit=1|", "unit=63468|")
                    for line in (self.header(7), self.detail(8, ability=912))]
        state = self.summary(*first, ambiguous, delta, *restored)
        self.assertIn("missing_base", state["gaps"])
        self.assertEqual(3, state["complete_updates"])
        self.assertEqual([(63468, [8])], [(u["unit"], u["row_seqs"]) for u in state["latest"]])

    def test_partial_limit_and_context_event_names(self):
        """A torn end of detail recording invalidates the previously confirmed offers."""
        first = self.two_actors()
        for event in ("limit", "recording_context_lost"):
            for cut in range(1, len(event)):
                with self.subTest(event=event, cut=cut):
                    line = record(5, event[:cut]).split("|decision=")[0]
                    self.assertEqual([], self.summary(*first, line)["latest"])

    def test_partial_and_corrupt_rows_cannot_replace_the_list(self):
        """Check structure, assignment, reference validity and missing tail fields."""
        first = [self.header(1), self.detail(2)]
        detail = self.detail(4)
        for replacement in (None, record(4, "chosen", "accepted=False"),
                            detail.removesuffix("|sealed=1"), detail.replace("batch=3", "batch=2"),
                            detail.replace("slot=0", "slot=1"), detail.replace("unit=1", "unit=4"),
                            detail.replace("input=True", "input=1"), detail.replace("targets=1", "targets=2"),
                            detail.replace("t/2+12", "t/2+0"), detail.replace("t/2+12", "t/2+-3"),
                            detail.replace("t/2+12", "t/2" + "+1" * 128),
                            detail.replace("t/2+12", "t/123456789123"),
                            detail.replace("ability_id=300", "ability_id=True")):
            with self.subTest(replacement=replacement):
                lines = first + [self.header(3)]
                if replacement:
                    lines.append(replacement)
                state = self.summary(*lines)
                self.assertEqual(1, state["complete_updates"])
                self.assertEqual([], state["latest"])
                self.assertIn("incomplete_update", state["gaps"])

    def test_invalid_layout_duplicates_and_wrong_base(self):
        """Never reuse an absent row, invalid token or repeated instance."""
        first = [self.header(1), self.detail(2)]
        for header, reason in ((self.header(3, "s,0", 2), "missing_base"),
                               (self.header(3, "s,1", 1), "invalid_slot"),
                               (self.header(3, "s,0", 0), "invalid_slot"),
                               (self.header(3, "s,0,0", 1), "duplicate_instance"),
                               (self.header(3, "s" + ",x" * 129), "invalid_layout"),
                               (self.header(3).removesuffix("|sealed=1"), "invalid_header")):
            with self.subTest(header=header):
                state = self.summary(*first, header)
                self.assertEqual({reason: 1}, state["gaps"])
                self.assertEqual([], state["latest"])
        state = self.summary(self.header(1, "s,x,x"), self.detail(2), self.detail(3, 1))
        self.assertIn("duplicate_instance", state["gaps"])
        self.assertEqual(0, state["complete_updates"])

    def test_gap_conflict_lost_context_and_resync(self):
        """Require a full list after a hole, a conflict, an invalid line or an epoch boundary."""
        first = [self.header(1), self.detail(2)]
        for interrupted, reason in (
                ([self.header(4, "s,0", 1)], "sequence_gap"),
                ([self.header(3, "s,0", 1, 49)], "history_rewound"),
                ([record(3, "recording_context_lost")], "recording_context_lost"),
                ([self.detail(2, ability=305)], "conflict"),
                ([record(3, "ability_set", "unit=1|broke")], "malformed_record"),
                ([record(3, "start"), self.header(4, "s,0", 1)], "missing_base")):
            with self.subTest(reason=reason):
                state = self.summary(*first, *interrupted)
                self.assertIn(reason, state["gaps"])
                self.assertEqual([], state["latest"])
                restored = self.summary(*first, *interrupted, self.header(5), self.detail(6))
                self.assertEqual([6], restored["latest"][0]["row_seqs"])
        self.assertEqual(1, self.summary(*first, *first)["complete_updates"])

    def test_terminal_limit_also_invalidates_without_duplicate_notice(self):
        """A missing limit row cannot leave a confirmed list at a truncated end."""
        first = [self.header(1), self.detail(2)]
        for extra in ([], [record(3, "limit")]):
            state = self.summary(*first, *extra, record(3 + len(extra), "end", "details_truncated=True"))
            self.assertEqual([], state["latest"])
            self.assertEqual({"limit": 1}, state["gaps"])

    def test_old_ability_records_remain_unframed(self):
        """A missing historical instance cannot be inferred from its name or target count."""
        report = analyze([record(1, "start", "revision=mission-report-v114"),
                          record(2, "ability", "unit=1|ability=Example|targets=2|input=True"
                                 "|code=AA_Success|handler=unhandled")])
        self.assertNotIn("ability_availability", report["sessions"][0])
        self.assertEqual({"Example": 1}, report["sessions"][0]["unsupported_abilities"])
        self.assertNotIn("Ability updates", LOG.human_summary(report))
        new = analyze([self.header(1, "s")])
        self.assertIn("Ability updates complete=1", LOG.human_summary(new))
        self.assertEqual([], new["sessions"][0]["ability_availability"]["latest"][0]["row_seqs"])

    @unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires WOTC SDK sources")
    def test_native_cache_identity_and_slot_fields(self):
        """Verify the observed cache references against the installed classes."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        rules = (root / "X2GameRuleset.uc").read_text(encoding="latin-1")
        for field in ("StateObjectReference AbilityObjectRef", "array<AvailableTarget> AvailableTargets",
                      "int AvailableTargetCurrIndex", "StateObjectReference PrimaryTarget",
                      "array<StateObjectReference> AdditionalTargets"):
            self.assertIn(field, rules)
        tactical = (root / "X2TacticalGameRuleset.uc").read_text(encoding="latin-1")
        self.assertIn("OutCacheData.UnitObjectRef = kUnit.GetReference()", tactical)
        self.assertIn("OutCacheData.LastUpdateHistoryIndex = CurrentHistoryIndex", tactical)
