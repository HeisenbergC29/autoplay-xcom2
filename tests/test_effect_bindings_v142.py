"""#504. Run translated WOTC planner and recorder paths through the public ZIP analyzer.

Native APIs and delegate identities are doubles. No callback execution is permitted.
"""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_regeneration_choice_v106 as regen
import test_revival_target_v113 as revival
from test_live_unit_stats import UCArray
from test_mission_evidence_v101 import cli
from test_recording_revision import REVISION
from test_ui_gating import function_body


def forbidden_callback():
    """Represent one opaque delegate identity and fail on any attempt to run it."""
    return Mock(side_effect=AssertionError("effect execution during observation"))


def begin_decision(api):
    """Write the same revision and decision header through the real recorder for each scenario."""
    api["Emit"]("start", "|revision=" + REVISION + "|history=40|mission=Test")
    api["Emit"]("decision", "|turn=4|history=42")


def default_cases():
    """Supply independent method and property identities for both stock effect types."""
    live, other = forbidden_callback(), forbidden_callback()
    for method, field, expected in (
            (live, live, ("match", "match")),
            (live, other, ("match", "mismatch")),
            (other, live, ("mismatch", "match")),
            (other, other, ("mismatch", "mismatch")),
            (live, None, ("match", "missing")),
            (None, live, ("missing", "match"))):
        yield live, NS(DamageTypesRelevant=method, ApplyChanceFn=field,
                       RegenerationTicked=method, EffectTickedFn=field, is_regen=True), expected
    yield live, None, ("unknown", "unknown")


class EffectBindingTests(unittest.TestCase):
    """Distinguish observations from permission to offer, select or apply an effect."""

    def test_redeclared_default(self):
        """Independent declarations must match each function, while a CDO-bound receiver fails."""
        fx = revival.stock_offer()
        tick = regen.RegenerationTests()
        tick.setUp()
        live, other = forbidden_callback(), forbidden_callback()
        cdo = NS(Class=tick.effect.Class, is_regen=True, RegenerationTicked=other, EffectTickedFn=live)
        tick.reader.GetClassDefaultObject.return_value = cdo
        tick.effect.EffectTickedFn = live
        tick.reader.RegenBinding.DeclaredTick = live
        self.assertTrue(tick.reader.DeclaredRegenTick(tick.effect))
        self.assertEqual("turn_begin",tick.reader.TickGate(tick.f.enemy,tick.state,tick.effect,"",False)[0])
        with patch.object(cdo, "RegenerationTicked", live):
            self.assertFalse(tick.reader.DeclaredRegenTick(tick.effect))
        with patch.object(tick.effect, "EventToTriggerOnHeal", "Unknown"):
            self.assertEqual("custom_tick",tick.reader.TickGate(tick.f.enemy,tick.state,tick.effect,"",False)[0])
        cdo = NS(Class=fx.removal.Class, DamageTypesRelevant=other, ApplyChanceFn=live)
        fx.env["GetClassDefaultObject"].return_value = cdo
        fx.removal.ApplyChanceFn = live
        fx.env["CleanseBinding"].DeclaredCheck = live
        self.assertTrue(fx.env["DeclaredCleanse"](fx.removal))
        self.assertIs(fx.choose()[1], fx.revival)
        with patch.object(cdo, "DamageTypesRelevant", live):
            self.assertIs(fx.choose()[1], fx.overwatch)
        fx.revival.AvailableTargets.clear()
        self.assertIs(fx.choose()[1], fx.overwatch)
        live.assert_not_called()
        other.assert_not_called()

    def test_comparison_and_independent_class_references(self):
        """One matrix exercises the scalar helper, both typed readers and failed CDO lookups."""
        fx = revival.stock_offer()
        tick = regen.RegenerationTests()
        tick.setUp()
        compare = fx.env["BindingComparison"]
        self.assertEqual(["missing", "missing", "mismatch", "match"],
                         [compare(p, eq) for p in (False, True) for eq in (False, True)])
        for live, reference, expected in default_cases():
            for effect, lookup, field, describe, prefix in (
                    (fx.removal, fx.env["GetClassDefaultObject"], "ApplyChanceFn",
                     fx.env["RevivalDefaultEvidence"], "revival"),
                    (tick.effect, tick.reader.GetClassDefaultObject, "EffectTickedFn",
                     tick.reader.TickDefaultEvidence, "tick")):
                with self.subTest(path=prefix, expected=expected):
                    setattr(effect, field, live)
                    if reference is not None:
                        reference.Class = effect.Class
                    lookup.reset_mock()
                    lookup.return_value = reference
                    evidence = describe(effect).strip("|").replace("|", " ")
                    self.assertEqual(f"{prefix}_cdo={expected[0]} {prefix}_default={expected[1]}", evidence)
                    lookup.assert_called_once_with(effect.Class)
                    live.assert_not_called()

    def test_owned_instance_absent_method_and_wrong_class(self):
        """A missing live field differs from unavailable stock reference or unsupported input."""
        fx = revival.stock_offer()
        read = fx.env["RevivalBindingEvidence"]
        self.assertEqual("|revival_fn=match", read(fx.template))
        with patch.object(fx.removal, "ApplyChanceFn", None):
            self.assertEqual("|revival_fn=missing", read(fx.template))
            self.assertTrue(fx.env["IsSupportedRevival"](fx.template)[0])
        with patch.object(fx.removal, "DamageTypesRelevant", None):
            self.assertEqual("|revival_fn=unknown", read(fx.template))
        with patch.object(fx.removal, "Class", "ChangedCleanse"):
            self.assertEqual("|revival_fn=unknown", read(fx.template))
        with patch.object(fx.template, "AbilityTargetEffects", UCArray()):
            self.assertEqual("|revival_fn=unknown", read(fx.template))
        fx.env["GetClassDefaultObject"].assert_not_called()

    def test_revival_offer_to_zip_without_reclassifying_or_repeating(self):
        """Trace a v125-like legal target, changed default, no target and restored instance."""
        run = revival.RevivalTraceTests()
        run.setUp()
        fx = run.fx
        lookup = fx.env["GetClassDefaultObject"]
        live = forbidden_callback()
        fx.removal.ApplyChanceFn = live
        reference = NS(Class=fx.removal.Class, DamageTypesRelevant=live, ApplyChanceFn=live)
        lookup.return_value = reference
        baseline = fx.choose()
        self.assertIs(fx.overwatch, baseline[1])
        lookup.assert_not_called()
        begin_decision(run.api)
        lines = list(run.lines)
        for default in ("match", "mismatch"):
            if default == "mismatch":
                reference.ApplyChanceFn = forbidden_callback()
            chosen, offers, checks = run.scan()
            self.assertEqual(baseline, chosen)
            self.assertEqual([], checks)
            offer, = offers
            self.assertEqual(("AA_Success", 1, "unhandled", "Removal.ApplyChanceFn", "unexpected"),
                             tuple(offer[k] for k in ("code", "targets", "handler",
                                                      "revival_field", "revival_observed")))
            lines.extend(run.lines)
            self.assertEqual(([], []), run.scan()[1:])
            self.assertFalse(run.lines)
        fx.revival.AvailableTargets.clear()
        chosen, offers, checks = run.scan()
        self.assertIs(fx.overwatch, chosen[1])
        self.assertEqual((0, []), (offers[0]["targets"], checks))
        lines.extend(run.lines)
        fx.removal.ApplyChanceFn = fx.removal.DamageTypesRelevant
        fx.revival.AvailableTargets.append(fx.make_action(126, 2).AvailableTargets[0])
        chosen, offers, checks = run.scan()
        self.assertIs(fx.revival, chosen[1])
        self.assertEqual("qualified", checks[0]["gate"])
        self.assertNotIn("revival_cdo", offers[0])
        lines.extend(run.lines)
        session = self.read_session(lines)
        offers = session["equipment_evidence"]["offers"]
        self.assertEqual([("mismatch", "match", "match", 1), ("mismatch", "match", "mismatch", 1),
                          ("mismatch", "match", "mismatch", 0), ("match", None, None, 1)],
                         [(o["revival_fn"], o.get("revival_cdo"), o.get("revival_default"), o["targets"])
                          for o in offers if o["ability"] == "RevivalProtocol"])
        self.assertFalse(any("revival_fn" in o for o in offers if o["ability"] == "overwatch"))
        live.assert_not_called()
        reference.ApplyChanceFn.assert_not_called()

    def read_session(self, lines):
        """Analyze a single emitted timeline through the ZIP CLI and reject malformed rows."""
        _, report = cli("\n".join(lines))
        self.assertEqual([], report["malformed_records"])
        session, = report["sessions"]
        return session

    def test_tick_choice_to_zip_and_replaced_history(self):
        """Record one mismatch with 2 HP and no extra actions, never adjust or reuse its score."""
        tick = regen.RegenerationTests()
        tick.setUp()
        f = tick.f
        f.targets.pop()
        regen.install_defense(f, "AidProtocol")
        f.enemy.AffectedByEffects.append(regen.attacks.ref(222))
        live = forbidden_callback()
        tick.effect.EffectTickedFn = live
        lookup = tick.reader.GetClassDefaultObject
        lookup.return_value = NS(Class=tick.effect.Class, is_regen=True,
                                 EffectTickedFn=live, RegenerationTicked=live)
        _, action, index, score = f.choose(include_defense=True)
        lookup.assert_not_called()
        choice, marker = regen.decide(f, tick.review)
        self.assertEqual((action.AbilityObjectRef.ObjectID, False, score), choice)
        marker.assert_called_once()
        lookup.assert_called_once_with(tick.effect.Class)
        lines = []
        api = revival.bind_checks(lines, UCArray())
        begin_decision(api)
        api["Marker"](*marker.call_args.args)
        session = self.read_session(lines)
        row, = [r for r in session["records"] if r.get("kind") == "regeneration_choice"]
        values = dict(token.split("=") for token in row["details"].split())
        self.assertEqual(("custom_tick", "mismatch", "match", "match", "2", "shot"),
                         tuple(values[k] for k in ("gate", "tick_fn", "tick_cdo",
                                                  "tick_default", "tick_heal", "selected")))
        self.assertEqual(values["base"], values["adjusted"])
        self.assertNotIn("expected_recovered_hp", values)
        f.history.GetGameStateFromHistory.return_value = object()
        self.assertEqual("", tick.review.Describe(f.index, f.attacker, action, index, False, False, score))
        with patch.object(tick.effect, "RegenerationTicked", None):
            gate, heal, detail = tick.reader.ReadTick(f.history, f.enemy, 0, "old", True)
            self.assertEqual(("custom_tick", 0), (gate, heal))
            self.assertIn("tick_fn=unknown", detail)
            self.assertNotIn("tick_cdo", detail)
        live.assert_not_called()

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "Private stock WOTC SDK required")
    def test_sdk_class_reader_and_declared_bindings(self):
        """Verify the typed references against declarations, without claiming native equality."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        engine = (root / "XComEngine.uc").read_text(encoding="utf-8-sig")
        self.assertRegex(engine, r"native\s+static\s+function\s+Object\s+GetClassDefaultObject\(class\s+\w+\)")
        for kind, field, method in (("RemoveEffectsByDamageType", "ApplyChanceFn", "DamageTypesRelevant"),
                                    ("Regeneration", "EffectTickedFn", "RegenerationTicked")):
            source = (root / f"X2Effect_{kind}.uc").read_text(encoding="utf-8-sig")
            self.assertTrue(function_body(source, method))
            self.assertIn(field + "=" + method, source.split("defaultproperties")[-1])
