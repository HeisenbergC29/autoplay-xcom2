"""#410. Run availability, classification, recording and analysis on native API doubles."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_recorder_terminal_limit_v52 as recorder
import test_revival_protocol as revival
import test_single_target_stasis as stasis
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body


def recorder_entry(fixture, lines, cache, units, emit=None):
    """Adapt native history/cache and syntax only. Run the actual handler and both probes."""
    control = stasis.SingleTargetStasisTests()
    control.setUp()
    combat = dict(fixture.env)
    combat["DescribeStasisAvailability"] = control.env["DescribeStasisAvailability"]
    if emit is None:
        emit = recorder.compile_lifecycle(dict(
            bStarted=True, bFinished=False, bLimitReported=False, Sequence=0, MaxRecords=1000,
            SessionID="revival", Decision=1, Log=lines.append, Join=lambda *xs: "".join(map(str, xs)),
            Clamp=lambda val, lo, hi: max(lo, min(val, hi)), Safe=str))["Emit"]
    env = dict(combat, Units=units, Cache=cache, Emit=emit,
               TACTICALRULES=NS(GetGameRulesCache_Unit=lambda ref, value: value.ready),
               IsObjectiveAbility=lambda name: False)
    for name, args in (("AbilityHandler", "UnitState,AbilityName,Ability"),
                       ("RecordAvailability", "UnitState,Index")):
        body = function_body(recorder.SOURCE, name)
        body = re.sub(r"class'APX_(?:Combat|Mission)Planner'\.static\.", "", body)
        body = body.replace("class'X2TargetingMethod_MimicBeacon'", "'mimic'")
        # A quoted semicolon cannot be split as a statement in the test translator.
        body = body.replace('";"', "Chr(59)")
        body = re.sub(r"Fingerprint \$= (.*?);",
                      lambda m: "Fingerprint = " + recorder.uc_concat("Fingerprint $ " + m[1]) + ";",
                      body, flags=re.S)
        body = body.replace("local string Fingerprint, Fields;", 'Fingerprint = "";')
        body = re.sub(r"\bFields\b", "Detail", body)
        env.update(Join=lambda *xs: "".join(map(str, xs)))
        env[name] = compile_fragment(name, args, body, env)
    return env["RecordAvailability"]


class RevivalDiagnosticTests(unittest.TestCase):
    """Exercise the same ordered gates from ability classification and logging."""

    def setUp(self):
        """Install the stock name on the real recognition fixture."""
        self.fx = revival.RevivalTests()
        self.fx.setUp()
        self.tpl = self.fx.template
        self.ability = self.fx.ability
        self.ability.GetMyTemplateName = lambda: "RevivalProtocol"
        self.env = self.fx.env

    def evidence(self):
        """Round-trip the generated fields through the APXREC parser."""
        detail = self.env["DescribeRevivalAvailability"](self.fx.medic, self.ability)
        return LOG.parse_record(record(1, "ability", "ability=RevivalProtocol" + detail))

    def test_owner_missing_template_and_unrelated_ability(self):
        """An owner mismatch precedes a missing template, and unrelated offers stay silent."""
        observe = self.env["DescribeRevivalAvailability"]
        self.assertEqual("", observe(self.fx.medic, None))
        self.ability.GetMyTemplate = lambda: None
        self.assertEqual("missing_template", self.evidence()["revival_template_gate"])
        self.assertEqual("absent", self.evidence()["revival_observed"])
        self.ability.OwnerStateObject.ObjectID = 42
        self.assertEqual("ability_owner", self.evidence()["revival_template_gate"])
        self.assertEqual(42, self.evidence()["revival_observed"])
        self.assertFalse(self.env["HasCombatOwner"](None, self.ability))
        self.assertFalse(self.env["HasCombatOwner"](self.fx.medic, None))
        self.assertEqual("", observe(self.fx.medic, self.fx.fx.ability))
        self.assertEqual("", observe(self.fx.medic, self.fx.fx.objects[127]))
        self.ability.GetMyTemplateName = lambda: "Other"
        self.assertEqual("", observe(self.fx.medic, self.ability))

    def test_equivalent_renamed_ability_requires_mechanism_and_owner(self):
        """A renamed pair receives diagnostics but the name never grants permission."""
        self.ability.GetMyTemplateName = lambda: "Renamed"
        self.assertEqual("recognized", self.evidence()["revival_template_gate"])
        self.assertNotIn("revival_field", self.evidence())
        self.ability.OwnerStateObject.ObjectID = 2
        self.assertEqual("ability_owner", self.evidence()["revival_template_gate"])
        self.assertEqual("outside_combat_allowlist",
                         self.env["GetActionReason"](self.fx.medic, "Renamed", self.ability))

    def test_input_and_target_checks_follow_first_failure_order(self):
        """Reject malformed arrays safely and attribute only the first failed field."""
        self.tpl.AbilityTargetEffects.clear()
        self.tpl.AbilityTriggers.clear()
        self.tpl.bIsPassive = True
        self.assertEqual("bIsPassive", self.evidence()["revival_field"])
        self.tpl.bIsPassive = False
        self.assertEqual("AbilityTargetEffects.Length", self.evidence()["revival_field"])
        self.tpl.AbilityTargetEffects.extend([None, None])
        self.assertEqual("AbilityTriggers.Length", self.evidence()["revival_field"])
        self.tpl.AbilityTriggers.append(None)
        self.assertEqual("absent", self.evidence()["revival_observed"])
        self.tpl.AbilityTriggers[0] = NS(Class="DifferentTrigger")
        self.assertEqual("DifferentTrigger", self.evidence()["revival_observed"])
        self.tpl.AbilityTriggers[0].Class = "X2AbilityTrigger_PlayerInput"
        self.tpl.AbilityTargetStyle.bAllowInteractiveObjects = True
        self.assertEqual("Target.bAllowInteractiveObjects", self.evidence()["revival_field"])
        self.tpl.AbilityTargetStyle.bAllowInteractiveObjects = False
        self.assertEqual("AbilityTargetEffects[0]", self.evidence()["revival_field"])
        self.assertEqual("absent", self.evidence()["revival_observed"])

    def test_gate_agrees_with_classifier_on_invalid_declarations(self):
        """Use actual input, cleanse, restoration and cost mismatches, including reversed costs."""
        self.tpl.AbilityCosts.reverse()
        for obj, field, value, key, observed in (
                (self.tpl, "Hostility", "offensive", "Hostility", "offensive"),
                (self.tpl, "AbilityMultiTargetStyle", NS(Class="Radius"), "AbilityMultiTargetStyle", "Radius"),
                (self.tpl, "TargetingMethod", NS(default=NS(ProvidesPath=True)), "TargetingMethod.ProvidesPath", 1),
                (self.tpl, "AbilityToHitCalc", None, "AbilityToHitCalc", "absent"),
                (self.tpl, "AbilityTargetStyle", None, "AbilityTargetStyle", "absent"),
                (self.fx.removal, "bCleanse", False, "Removal.bCleanse", 0),
                (self.fx.removal, "ApplyChance", 1, "Removal.ApplyChance", 1),
                (self.fx.removal, "EffectNamesToRemove", UCArray(), "Removal.UnconsciousName", "absent"),
                (self.fx.restore, "bApplyOnMiss", True, "Restore.bApplyOnMiss", 1),
                (self.fx.restore, "TargetConditions", UCArray([1]), "Restore.TargetConditions.Length", 1),
                (self.fx.restore, "DamageTypes", UCArray([1]), "Restore.DamageTypes.Length", 1),
                (self.tpl, "AbilityCosts", UCArray(), "AbilityCosts.Length", 0),
                (self.tpl, "AbilityCosts", UCArray([self.fx.points, self.fx.points]),
                 "AbilityCosts.Charges", "absent"),
                (self.tpl, "AbilityCosts", UCArray([self.fx.charges, self.fx.charges]),
                 "AbilityCosts.ActionPoints", "absent"),
                (self.tpl, "AbilityCosts", UCArray([NS(Class="OtherCost", bFreeCost=False), self.fx.charges]),
                 "AbilityCosts.Class", "OtherCost"),
                (self.fx.charges, "NumCharges", 0, "Charges.NumCharges", 0),
                (self.fx.charges, "SharedAbilityCharges", UCArray([1]), "Charges.SharedAbilityCharges.Length", 1),
                (self.fx.points, "AllowedTypes", UCArray(), "Points.AllowedTypes.Length", 0),
                (self.fx.points, "iNumPoints", -2, "Points.iNumPoints", -2)):
            with self.subTest(field=key), patch.object(obj, field, value):
                row = self.evidence()
                self.assertEqual(("mismatch", key, observed),
                                 (row["revival_template_gate"], row["revival_field"], row["revival_observed"]))
                self.assertFalse(any(k.startswith("stasis_") for k in row))
                self.assertEqual("outside_combat_allowlist",
                                 self.env["GetActionReason"](self.fx.medic, "RevivalProtocol", self.ability))
        self.assertEqual("recognized", self.evidence()["revival_template_gate"])

    def test_callback_identity_without_execution_and_sanitized_value(self):
        """AP restoration precedes delegate identity, which precedes the final cost checks."""
        callback = Mock(side_effect=AssertionError("unexpected invocation"))
        self.fx.removal.ApplyChanceFn = callback
        self.fx.restore.ApplyChanceFn = callback
        self.fx.points.bMoveCost = True
        self.assertEqual("Restore.ApplyChanceFn", self.evidence()["revival_field"])
        self.fx.restore.ApplyChanceFn = None
        self.assertEqual("Removal.ApplyChanceFn", self.evidence()["revival_field"])
        self.fx.removal.ApplyChanceFn = self.fx.removal.DamageTypesRelevant
        self.assertEqual("Points.bMoveCost", self.evidence()["revival_field"])
        callback.assert_not_called()
        self.fx.removal.DamageTypesRelevant.assert_not_called()
        self.tpl.AbilityTriggers[0].Class = "Trigger|extra=1\r\nbad"
        row = self.evidence()
        self.assertEqual("Trigger/extra=1  bad", row["revival_observed"])
        self.assertNotIn("extra", row)

    def test_e2e_cache_to_recorder_to_analyzer(self):
        """Drive normal emission and duplicate suppression with a rejected and a valid offer."""
        lines = []
        cache = NS(ready=False, AvailableActions=UCArray([self.fx.revival, self.fx.overwatch]))
        units = [NS(Abilities="")]
        observe = recorder_entry(self.fx, lines, cache, units)
        observe(self.fx.medic, 0)
        self.assertEqual([], lines)
        cache.ready = True
        self.fx.points.bMoveCost = True
        observe(self.fx.medic, 0)
        observe(self.fx.medic, 0)
        self.assertEqual(2, len(lines))
        self.fx.points.bMoveCost = False
        self.fx.revival.AvailableCode = "AA_NoTargets"
        self.fx.revival.AvailableTargets.clear()
        observe(self.fx.medic, 0)
        self.assertEqual(4, len(lines))
        report = LOG.analyze_logs([("Launch.log", "\n".join(lines))])
        self.assertEqual([], report["malformed_records"])
        rejected, other, recognized, _ = report["sessions"][0]["records"]
        self.assertEqual(("AA_Success", "unhandled", 126, "Points.bMoveCost"),
                         (rejected["code"], rejected["handler"], rejected["revival_ability_id"],
                          rejected["revival_field"]))
        self.assertNotIn("revival_template_gate", other)
        self.assertEqual(("AA_NoTargets", "combat", "recognized"),
                         (recognized["code"], recognized["handler"], recognized["revival_template_gate"]))
        self.fx.template.CheckTargetConditions.assert_not_called()
        self.ability.CanActivateAbility.assert_not_called()
        self.fx.removal.DamageTypesRelevant.assert_not_called()

    def test_legacy_record_remains_unknown(self):
        """Do not fill in a cause on a v111 offer or count a Revival gate as Stasis."""
        old = LOG.parse_record(record(1, "ability", "ability=RevivalProtocol|handler=unhandled"))
        self.assertNotIn("revival_template_gate", old)
        self.assertEqual({}, LOG.summarize_stasis([old, self.evidence()])["template_gates"])


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires installed WOTC SDK source")
class RevivalSDKDefaults(unittest.TestCase):
    """Check stock declarations and defaults separately from the portable doubles."""

    def test_effect_and_cost_defaults(self):
        """Observe the inherited defaults behind the v111 gates without running effects."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        for cls, pattern in (
                ("X2Ability", r"Class=X2AbilityTarget_Single\s+Name=DefaultSingleTargetWithSelf\s+bIncludeSelf=true"),
                ("X2AbilityTemplate", r"TargetingMethod\s*=\s*class'X2TargetingMethod_TopDown'"),
                ("X2AbilityCost_ActionPoints", r'AllowedTypes\(0\)\s*=\s*"standard"'),
                ("X2AbilityCost_Charges", r"NumCharges\s*=\s*1"),
                ("X2Effect", r"bApplyOnHit\s*=\s*true"),
                ("X2Effect_RemoveEffects", r"bCleanse\s*=\s*true"),
                ("X2Effect_RemoveEffectsByDamageType", r"ApplyChanceFn\s*=\s*DamageTypesRelevant")):
            with self.subTest(cls=cls):
                self.assertRegex((root / (cls + ".uc")).read_text(encoding="utf-8-sig"), pattern)
        condition = (root / "X2Condition_RevivalProtocol.uc").read_text(encoding="utf-8-sig")
        for method in ("IsPanicked", "IsUnconscious", "IsDazed", "IsDisoriented"):
            self.assertIn("TargetUnit." + method + "()", condition)
