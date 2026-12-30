"""#655. Verify a missing native object ID, final area loss and repeated radial clues."""
import unittest

import test_mission_evidence_v101 as logs
from test_mission_log import LOG


class EntryEvidenceTests(unittest.TestCase):
    """Use a new ZIP, native clocks and independent damage evidence. No private records required."""

    def test_destroyed_slot_through_zip(self):
        """A missing object target needs the exact slot, actor, strike and one destruction in the frame."""
        rows = [(0, logs.START.replace("v101", "v205")), (1, logs.D1),
                (1, "chosen|kind=action|accepted=True|unit=7|ability=StandardShot|ability_id=23|target=42|target_index=0"),
                (1, "environment_target|history=10|unit=7|ability_id=23|target_index=0|object_id=42|eligible=True"),
                (1, "terrain_event|history=12|source_ref=7|cause_ref=7|target=42|terrain_event=79"),
                (1, "terrain_destroyed|history=12|object_id=42"),
                (1, logs.RESULT.replace("StandardMove", "StandardShot")+"|ability_id=23|hit=eHit_Success"), (1, logs.END)]
        variants = [rows]
        for i, old, new in ((3, "index=0", "index=1"), (3, "eligible=True", "eligible=False"),
                            (4, "cause_ref=7", "cause_ref=9"), (4, "target=42", "target=0"),
                            (5, "12", "13"), (6, "eHit_Success", "eHit_Miss")):
            variants.append(rows[:i] + [(1, rows[i][1].replace(old, new))] + rows[i+1:])
        variants.extend([rows[:5]+[rows[5]]+rows[5:], rows[:5]+[(1, "terrain_gap|history=12")]+rows[5:]])
        _, data = logs.cli(*(logs.render(batch, "set"+str(n)) for n, batch in enumerate(variants)))
        self.assertEqual(len(variants), len(data["sessions"]))
        for session in data["sessions"]:
            with self.subTest(session=session["session"]):
                chosen, = session["decision_evidence"]["decisions"]
                if session["session"] == "set0":
                    self.assertEqual(("matched_result", 42), (chosen["status"], chosen.get("destroyed_object")))
                else:
                    self.assertEqual("accepted_no_result", chosen["status"])
                    self.assertNotIn("destroyed_object", chosen)

    def test_terminal_enemy_with_no_later_snapshot(self):
        """Count a final 3 HP only once. Reject stale, interrupted or contradictory rows."""
        frame = dict(history=12, decision=1)
        actor = dict(frame, ability="ThrowGrenade", source_scope="friendly", ability_id=27, source=4, turn=1)
        before = dict(event="unit", seq=1, scope="visible_enemy", id=77, alive=True, hp=3, template="Enemy")
        impact = dict(frame, event="impact_delta", seq=2, target=77, damage_context="ability", source_ref=4,
                      hp_before=3, hp_after=0, local_owner=False, cosmetic=False, template="Enemy")
        result = dict(actor, event="result", seq=3, target=0)
        death = dict(actor, event="result_target", seq=4, target=77, target_alive_after=False,
                     target_hp_before=3, target_hp_after=0)
        rows = [before, impact, result, death]
        losses = LOG.DAMAGE.terminal_enemy_losses
        self.assertEqual([3], list(losses(rows)))
        self.assertEqual([], list(losses(rows+[dict(before, seq=5, hp=0, alive=False)])))
        for i, change in ((0, dict(hp=2)), (1, dict(source_ref=9)), (1, dict(cosmetic=True)),
                          (1, dict(local_owner=True)), (1, dict(template="Other")),
                          (2, dict(interruption="eInterruptionStatus_Interrupt")), (3, dict(seq=6)),
                          (3, dict(ability_id=19)), (3, dict(target_alive_after=True))):
            with self.subTest(change=change):
                self.assertEqual([], list(losses(rows[:i] + [dict(rows[i], **change)] + rows[i+1:])))

    def test_repeated_radial_trace_is_only_a_hint(self):
        """Two events from one prop can recur. A gap, competing cause or another prop defeats the clue."""
        first = dict(source_ref=71, cause_ref=9, radial=True, terrain_event=1, parent_history=40)
        terrain = {42: [first, dict(first, terrain_event=2)]}
        late = dict(first, terrain_event=3, parent_history=-1)
        destroyed = {41: [71]}
        find = LOG.DAMAGE.repeated_blast
        self.assertEqual(dict(repeated_radial_hint=dict(previous=42, object_id=71, cause=9)),
                         find([late], 83, terrain, set(), destroyed))
        for events, gaps, h in (([late], {70}, 83), ([late], set(), 107),
                                ([late, dict(late, cause_ref=4)], set(), 83),
                                ([late, first], set(), 83), ([dict(late, source_ref=72)], set(), 83)):
            with self.subTest(history=h, gaps=gaps, events=events):
                self.assertEqual({}, find(events, h, terrain, gaps, destroyed))

    def test_delayed_area_result_cannot_claim_a_second_order(self):
        """A matched delayed receipt consumes just its own sequence number."""
        result = dict(event="result", seq=8, history=50, decision=9, source=3, ability_id=44,
                      ability="ThrowGrenade", source_scope="friendly")
        rows = [result, dict(result, seq=9, history=55)]
        other, = LOG.DAMAGE.friendly_origins(rows, receipts_by_seq={8})
        self.assertEqual(55, other["history"])
