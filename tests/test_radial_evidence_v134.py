"""Exercise unflagged radial evidence through the recorder and the existing log reader."""

import os
from pathlib import Path
import unittest

import test_recorder_native_damage as native
from test_ui_gating import function_body


def radial(event_id=301, object_id=51, target=0):
    """Provide an unflagged radial event with a distinct, undisclosed initiator."""
    return native.explosion(event_id, object_id, target=target, cause=90, damages_units=False)


class RadialTraceTests(unittest.TestCase):
    """Keep the original damage result and expose only a unique, observable trace."""

    def setUp(self):
        """Start the production observer with a known friendly target and viewer."""
        self.fx = native.NativeDamageRecorderTests()
        self.fx.setUp()
        self.history = self.fx.history
        self.history.put(10, native.NativeContext("other"),
                         (native.unit(2, hp=3), native.unit(7), native.unit(90, owner=8)))
        self.fx.uc["Emit"]("start", "|history=10|revision=mission-report-v134")

    def record(self, events, source=0, *, visible=(51,), objects=None, types=("Explosion",),
               target=2, gap=False, after=2, multiple=False):
        """Append a fresh frame, drain twice and return only the new parsed results."""
        index = self.history.current + (2 if gap else 1)
        context = native.NativeContext("area_damage")
        hits = [native.hit(context, 6, source=source, types=types, target=target)]
        if multiple:
            hits.append(native.hit(context, 1, types=types))
        if objects is None:
            objects = [native.destructible(51, "Car"), native.destructible(52, "Barrel")]
        self.history.put(index, context, [native.unit(2, hp=after, results=hits, bleeding=bool(after))],
                         events=events, objects=objects)
        for obj in visible:
            self.history.object_viewers[obj, index] = [7]
        start = len(self.fx.logs)
        rows = self.fx.drain()
        self.assertEqual(rows, self.fx.drain())
        results = [r for r in rows[start:] if r["event"] == "damage_result"]
        self.assertEqual([f"{index}:2:{i}" for i in range(len(hits))], [r["damage_key"] for r in results])
        return results if multiple else results[0]

    def check_trace(self, row, trace, identity=None):
        """A new trace cannot decide the cause, disclose a hidden source or create a second result."""
        self.assertEqual(("no_unit_event", trace, 0), (row["environment_link"], row["radial_trace"], row["source"]))
        self.assertEqual(["environment_link"], [k for k in row if k.startswith("environment_")])
        self.assertFalse({"ability", "ability_id", "item_id", "effect_template"} & row.keys())
        self.assertNotIn(90, row.values())
        details = {k: v for k, v in row.items() if k.startswith("radial_") and k != "radial_trace"}
        if identity:
            event, obj, name = identity
            self.assertEqual(dict(radial_event=event, radial_object=obj, radial_object_name=name), details)
        else:
            self.assertFalse(details)
            self.assertFalse({301, 302, 51, 52, "Car", "Barrel"} & set(row.values()))

    def test_four_distinct_traces_retain_source_masking(self):
        """Distinguish both direct references, an exact typed recipient and a shared frame."""
        for source, target, trace in ((0, 0, "same_frame"), (0, 2, "target_type"),
                                      (301, 0, "event_ref"), (51, 0, "object_ref")):
            with self.subTest(source=source, target=target):
                row = self.record([radial(target=target)], source)
                self.check_trace(row, trace, (301, 51, "Car"))
                self.assertEqual("unseen_other" if source else "unattributed", row["source_scope"])
        self.assertEqual([(51, i) for i in range(11, 15)], self.history.object_visibility_reads)

    def check_loss(self, before, after):
        """Pass a single six-point result through the existing analyzer with a duplicate log."""
        self.history.frames[10].ChangedUnits[0] = native.unit(2, hp=before)
        row = self.record([radial()], after=after)
        self.check_trace(row, "same_frame", (301, 51, "Car"))
        self.assertEqual((before, after, 6), (row["target_hp_before"], row["target_hp_after"],
                                             row["native_hp_damage"]))
        self.fx.uc["Emit"]("end", "|history=11|outcome=loss")
        text = "\n".join(self.fx.logs)
        session, = native.LOG.analyze_logs([("Launch.log", text), ("Launch-backup-1.log", text)])["sessions"]
        loss, = session["unattributed_damage"]["environmental_damage"]
        self.assertEqual(("11:2:0", before - after), (loss["damage_key"], loss["hp_loss"]))
        self.assertEqual("no_unit_event", loss["environment_link"])
        self.assertEqual(["no_unit_affecting_blast"], loss["reasons"])
        for field in ("environment_event", "environment_object", "environment_cause", "ability", "source"):
            self.assertIsNone(loss[field])

    def test_lethal_loss_is_counted_once(self):
        """Keep the observed three HP lost in a fatal six-point result."""
        self.check_loss(3, 0)

    def test_bleeding_loss_is_counted_once(self):
        """Keep the observed one HP lost when the target is bleeding out."""
        self.check_loss(2, 1)

    def test_no_first_event_or_first_visible_tiebreak(self):
        """Reverse the input, including a hidden rival, and keep only a unique explicit reference."""
        for events in ([radial(), radial(302, 52)], [radial(302, 52), radial()]):
            self.check_trace(self.record(events), "ambiguous")
            self.check_trace(self.record(events, 301), "event_ref", (301, 51, "Car"))
            self.check_trace(self.record(events, 52), "hidden_object")
            self.check_trace(self.record(events, 52, visible=(51, 52)), "object_ref", (302, 52, "Barrel"))
        self.check_trace(self.record([radial(), radial(302)], 51), "ambiguous")

    def test_conflicts_and_incomplete_records_never_disclose_ids(self):
        """Reject damage to the prop, cause-only references, unknown types and missing objects."""
        for event, source, types, trace in (
                (radial(target=51), 0, ["Explosion"], "reference_mismatch"),
                (radial(target=51), 301, ["Explosion"], "reference_mismatch"),
                (radial(target=2), 90, ["Explosion"], "reference_mismatch"),
                (radial(), 88, ["Explosion"], "reference_mismatch"),
                (radial(), 51, ["Fire"], "reference_mismatch"),
                (radial(), 0, [], "incomplete"),
                (radial(0), 0, ["Explosion"], "incomplete"),
                (radial(301, 0), 301, ["Explosion"], "incomplete"),
                (radial(301, 55), 301, ["Explosion"], "object_missing"),
                (radial(301, 7), 301, ["Explosion"], "object_missing")):
            with self.subTest(event=event.ObjectID, source=source, trace=trace):
                self.check_trace(self.record([event], source, types=types), trace)
        self.check_trace(self.record([radial()], objects=[native.destructible(51, "")]), "object_missing")
        self.assertFalse(self.history.object_visibility_reads)

    def test_adjacent_gameplay_visibility_and_history_gap(self):
        """Accept only a friendly viewer within the two valid frames, even for an exact match."""
        self.history.frames[10].OtherObjects = [native.destructible(51, "Car")]
        self.history.object_viewers[51, 10] = [7]
        self.history.object_viewers[51, 11] = [90]
        self.check_trace(self.record([radial()], 301, visible=()), "event_ref", (301, 51, "Car"))
        self.check_trace(self.record([radial()], 51, visible=()), "hidden_object")
        self.assertEqual([(51, 11), (51, 10), (51, 12), (51, 11)], self.history.object_visibility_reads)
        self.history.object_visibility_reads.clear()
        row = self.record([radial()], 301, gap=True)
        self.check_trace(row, "history_gap")
        self.assertNotIn("target_hp_before", row)
        self.assertFalse(self.history.object_visibility_reads)

    def test_previous_frame_and_soldier_must_be_verified(self):
        """An index mismatch or a missing prior soldier prevents publication even for a visible prop."""
        self.history.frames[10].HistoryIndex = 9
        self.check_trace(self.record([radial()], 51), "history_gap")
        self.history.frames[10].ChangedUnits = [native.unit(7)]
        self.history.frames[11].ChangedUnits = []
        self.check_trace(self.record([radial()], 301), "history_gap")
        self.assertFalse(self.history.object_visibility_reads)

    def test_mismatched_target_and_multiple_results(self):
        """Do not resolve an inconsistent result or repeat the frame HP delta for sibling hits."""
        row = self.record([radial()], 301, target=7)
        self.assertEqual("reference_mismatch", row["environment_link"])
        self.assertNotIn("radial_trace", row)
        for row in self.record([radial(target=2)], 301, multiple=True):
            self.check_trace(row, "ambiguous")
            self.assertNotIn("target_hp_before", row)
        self.assertFalse(self.history.object_visibility_reads)

    def test_budget_counts_nonradial_entries_before_disclosure(self):
        """A 65th entry anywhere must discard even a direct reference at position one."""
        others = [native.explosion(400 + i, 52, radial=False) for i in range(64)]
        self.check_trace(self.record(others[:63] + [radial()], 301), "event_ref", (301, 51, "Car"))
        self.history.object_visibility_reads.clear()
        for events in ([radial()] + others, others + [radial()]):
            row = self.record(events, 301)
            self.assertEqual("entry_budget", row["environment_link"])
            self.assertFalse([k for k in row if k.startswith("radial_")])
        self.assertFalse(self.history.object_visibility_reads)

    def test_flagged_path_keeps_precedence_in_both_orders(self):
        """Leave the established #364 match and masked initiator independent of this trace."""
        flagged = native.explosion(302, 52, target=2, cause=90)
        for events in ([radial(), flagged], [flagged, radial()]):
            row = self.record(events, 302, visible=(51, 52))
            self.assertEqual(("event_ref", 302, 52, "unseen_other"), tuple(row[k] for k in (
                "environment_link", "environment_event", "environment_object", "environment_cause_scope")))
            self.assertNotIn("environment_cause", row)
            self.assertFalse([k for k in row if k.startswith("radial_")])
        self.assertEqual([(52, 11), (52, 12)], self.history.object_visibility_reads)


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class RadialSDKTests(unittest.TestCase):
    """Check stock result provenance independently of native flag population."""

    def test_effect_context_and_visualization_have_separate_roles(self):
        """The unit stores effect data and context while visualization picks its own first source."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        damage = function_body((sdk / "XComGameState_Unit.uc").read_text(encoding="cp1252"), "TakeDamage")
        for value in ("DmgResult.SourceEffect = EffectData", "DmgResult.Context = NewGameState.GetContext",
                      "DmgResult.DamageTypes = DamageTypes"):
            self.assertLess(damage.index(value), damage.index("DamageResults.AddItem"))
        events = (sdk / "XComGameState_EnvironmentDamage.uc").read_text(encoding="cp1252")
        for field in ("DamageTarget", "DamageSource", "DamageCause"):
            self.assertIn("StateObjectReference " + field, events)
        for field in ("bRadialDamage", "bDamagesUnits"):
            self.assertIn("bool " + field, events)
        area = (sdk / "XComGameStateContext_AreaDamage.uc").read_text(encoding="cp1252")
        self.assertIn("FirstDamageSource = DamageEventStateObject.DamageSource.ObjectID",
                      function_body(area, "ContextBuildVisualization"))
        radial_action = (sdk / "XComDestructibleActor_Action_RadialDamage.uc").read_text(encoding="cp1252")
        self.assertIn("native function NativePreActivateResponse()", radial_action)
