"""#412. Follow an offered Revival slot through real planner and recorder fragments.

The portable suite supplies native API doubles. The private test below reads
the WOTC declarations and configuration. Neither executes the Windows game.
"""
from pathlib import Path
import os
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_recorder_terminal_limit_v52 as recorder
import test_revival_diagnostics_v112 as availability
import test_revival_protocol as revival
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

REVIEW = (CLASSES / "APX_TargetAlternative.uc").read_text(encoding="utf-8-sig")
DECISION = function_body((CLASSES / "APX_Controller.uc").read_text(encoding="utf-8-sig"), "MakeDecision")


def actor(unit_id):
    """Start an empty per-actor availability and evaluation cache."""
    return NS(UnitID=unit_id, Abilities="", RevivalChecks=UCArray())


def bind_checks(lines, units):
    """Adapt native initialization, string operators, loops and UC array value copies."""
    join = lambda *items: "".join(map(str, items))
    api = recorder.compile_lifecycle(dict(
        bStarted=True, bFinished=False, bRecordingEpochInvalid=False, bLimitReported=False,
        Sequence=0, MaxRecords=1000, SessionID="revival", Decision=1, Log=lines.append,
        Join=join, Clamp=lambda val, lo, hi: max(lo, min(val, hi)), Safe=str))
    env = dict(api, Units=units, INDEX_NONE=-1, NewActor=actor)
    marker = function_body(recorder.SOURCE, "Marker").replace("local string Clock;", 'Clock = "";')
    marker = re.sub(r"Clock = ([^;]*\$[^;]+);",
                    lambda m: "Clock = " + recorder.uc_concat(m[1]) + ";", marker)
    marker = re.sub(r'Emit\("marker", (.+)\);',
                    lambda m: 'Emit("marker",' + recorder.uc_concat(m[1]) + ');', marker)
    env["Marker"] = compile_fragment("Marker", "Kind,Details", marker, env)
    index = function_body(recorder.SOURCE, "UnitIndex")
    index = index.replace("local RecordedUnit Entry;", "Entry = NewActor(0);")
    env["UnitIndex"] = compile_fragment("UnitIndex", "UnitID", index, env)
    checks = function_body(recorder.SOURCE, "RecordRevivalChecks")
    checks = checks.replace("for (Slot = 0; Slot < Checks.Length && !bLimitReported; ++Slot)",
                            "for Slot in range(Checks.Length)")
    checks = checks.replace('Marker("revival_evaluation", "unit=" $ UnitID @ Checks[Slot]);',
                            'Marker("revival_evaluation", Join("unit=", UnitID, " ", Checks[Slot]));')
    checks = checks.replace(".RevivalChecks = Checks;", ".RevivalChecks = UCArray(Checks);")
    api["RecordRevivalChecks"] = compile_fragment("RecordRevivalChecks", "UnitID,Checks", checks, env)
    return api


def bind_review():
    """Compile the real observation sink with its own separate, initially empty buffer."""
    env = dict(RevivalChecks=UCArray())
    for name, args in (("NoteRevival", "AbilityID,Slot,PatientID,Gate,Value"),
                       ("FlushRevival", "Recorder,UnitID")):
        env[name] = compile_fragment(name, args, function_body(REVIEW, name), env)
    return NS(**env)


def stock_offer():
    """Mirror the SDK single-target declaration, including separate cleanse and immunity lists."""
    fx = revival.RevivalTests()
    fx.setUp()
    fx.ability.GetMyTemplateName = lambda: "RevivalProtocol"
    fx.template.TargetingMethod = NS(Name="X2TargetingMethod_TopDown", default=NS(ProvidesPath=False))
    fx.template.AbilityTargetStyle.bIncludeSelf = True
    fx.template.AbilityTargetConditions = UCArray([NS(Class="X2Condition_RevivalProtocol")])
    fx.points.AllowedTypes = UCArray(["standard", "runandgun", "skirmisherinterrupt"])
    fx.removal.EffectNamesToRemove = UCArray([
        "Disoriented", "Panicked", "Unconscious", "Dazed", "Obsessed", "Berserk", "Shattered"])
    fx.removal.DamageTypesToRemove = UCArray(["Fire", "Poison", "ParthenogenicPoison", "Acid", "Bleeding"])
    return fx


class RevivalTraceTests(unittest.TestCase):
    """Follow availability, candidate selection, controller flush and APXREC parsing."""

    def setUp(self):
        """Use one unmodified cache for the independent availability and decision calls."""
        self.fx = stock_offer()
        self.lines = []
        self.units = UCArray([actor(self.fx.medic.ObjectID)])
        self.api = bind_checks(self.lines, self.units)
        self.review = bind_review()
        cache = NS(ready=True, AvailableActions=self.fx.fx.actions)
        self.observe = availability.recorder_entry(self.fx, self.lines, cache, self.units, self.api["Emit"])
        start = DECISION.rindex("if (TargetReview != none)", 0, DECISION.index("TargetReview.FlushRevival("))
        end = DECISION.index('if (StasisEvidence != ""', start)
        self.flush = compile_fragment("Flush", "UnitState,TargetReview,MissionRecorder",
                                      DECISION[start:end], {})

    def scan(self):
        """Run one medic's normal scan and parse only newly emitted events."""
        self.lines.clear()
        self.observe(self.fx.medic, 0)
        chosen = self.fx.choose(self.review)
        self.flush(self.fx.medic, self.review, NS(**self.api))
        self.assertEqual([], self.review.RevivalChecks)
        rows = [LOG.parse_record(line) for line in self.lines]
        offers = [x for x in rows if x["event"] == "ability" and x["ability"] == "RevivalProtocol"]
        markers = [dict(item.split("=", 1) for item in x["details"].split())
                   for x in rows if x.get("kind") == "revival_evaluation"]
        self.assertFalse(any(x.get("kind") == "stasis_evaluation" for x in rows))
        return chosen, offers, markers

    def test_e2e_native_order_and_per_slot_changes(self):
        """A non-owned first slot stays anonymous, and the second wins at its original index."""
        fx = self.fx
        native = fx.revival.AvailableTargets[0]
        fx.revival.AvailableTargets.insert(0, fx.make_action(126, 10).AvailableTargets[0])
        chosen, offers, markers = self.scan()
        self.assertIs(chosen[1], fx.revival)
        self.assertEqual(1, chosen[2])
        self.assertIs(chosen[1].AvailableTargets[1], native)
        self.assertEqual(("AA_Success", 2, "recognized"),
                         (offers[0]["code"], offers[0]["targets"], offers[0]["revival_template_gate"]))
        self.assertEqual([("0", "0", "invalid_patient"), ("1", "2", "qualified")],
                         [(m["target_index"], m["target"], m["gate"]) for m in markers])
        self.assertEqual(("1", "126"), (markers[1]["unit"], markers[1]["ability_id"]))
        self.assertAlmostEqual(chosen[3], float(markers[1]["score"]))
        self.assertNotIn("score", markers[0])
        self.assertEqual(2, fx.ability.CanActivateAbility.call_count)
        fx.template.CheckTargetConditions.assert_called_once_with(fx.ability, fx.medic, fx.patient)
        fx.removal.DamageTypesRelevant.assert_not_called()
        report = LOG.analyze_logs([("Launch.log", "\n".join(self.lines))])
        self.assertEqual([], report["malformed_records"])
        self.assertEqual(2, sum(r.get("kind") == "revival_evaluation" for r in report["sessions"][0]["records"]))
        self.assertEqual(([], []), self.scan()[1:])
        fx.patient.IsUnconscious.return_value = False
        fx.patient.IsPanicked = Mock(return_value=True)
        fx.patient.IsUnitAffectedByEffectName = Mock(side_effect=lambda state: state == "Panicked")
        chosen, offers, changed = self.scan()
        self.assertIs(chosen[1], fx.overwatch)
        self.assertEqual([], offers)
        self.assertEqual([("1", "2", "not_unconscious")],
                         [(r["target_index"], r["target"], r["gate"]) for r in changed])
        self.assertNotIn("score", changed[0])
        self.assertEqual(([], []), self.scan()[1:])

    def test_e2e_cache_rejection_absence_and_return(self):
        """A failed native offer cannot synthesize a target evaluation or suppress its return."""
        self.assertEqual("qualified", self.scan()[2][0]["gate"])
        self.fx.ability.CanActivateAbility.reset_mock()
        for code in ("AA_CannotAfford_ActionPoints", "AA_CannotAfford_Charges", "AA_NoTargets"):
            self.fx.revival.AvailableCode = code
            chosen, offers, markers = self.scan()
            self.assertIs(chosen[1], self.fx.overwatch)
            self.assertEqual(code, offers[0]["code"])
            self.assertEqual([], markers)
        self.fx.ability.CanActivateAbility.assert_not_called()
        self.fx.revival.AvailableCode = "AA_Success"
        self.assertEqual("qualified", self.scan()[2][0]["gate"])
        self.fx.revival.AvailableTargets.clear()
        chosen, offers, markers = self.scan()
        self.assertIs(chosen[1], self.fx.overwatch)
        self.assertEqual(0, offers[0]["targets"])
        self.assertEqual(("-1", "0", "no_targets"),
                         (markers[0]["target_index"], markers[0]["target"], markers[0]["gate"]))
        self.assertEqual(([], []), self.scan()[1:])

    def test_foreign_owner_and_foreign_callback_stop_before_patient(self):
        """Do not call a delegate, read a rejected patient or grant a named exception."""
        bad = Mock(side_effect=AssertionError("foreign callback executed"))
        with patch.object(self.fx.ability.OwnerStateObject, "ObjectID", 9):
            chosen, offers, checks = self.scan()
            self.assertIs(chosen[1], self.fx.overwatch)
            self.assertEqual(("ability_owner", []), (offers[0]["revival_template_gate"], checks))
        self.units[0].Abilities = ""
        with patch.object(self.fx.removal, "ApplyChanceFn", bad):
            chosen, offers, checks = self.scan()
            self.assertIs(chosen[1], self.fx.overwatch)
            self.assertEqual(("Removal.ApplyChanceFn", []), (offers[0]["revival_field"], checks))
        self.units[0].Abilities = ""
        self.fx.template.AbilityTargetEffects.reverse()
        chosen, offers, checks = self.scan()
        self.assertEqual(("AbilityTargetEffects[0]", []), (offers[0]["revival_field"], checks))
        self.fx.ability.CanActivateAbility.assert_not_called()
        self.fx.template.CheckTargetConditions.assert_not_called()
        bad.assert_not_called()

    def test_live_costs_and_history_rejection(self):
        """A stale cache success does not make a native activation or a changed frame legal."""
        fx = self.fx
        for code, reason in (("AA_CannotAfford_ActionPoints", "insufficient_ap"),
                             ("AA_CannotAfford_Charges", "insufficient_charges"),
                             ("AA_CoolingDown", "activation_rejected")):
            fx.ability.CanActivateAbility.return_value = code
            chosen, _, rows = self.scan()
            self.assertIs(chosen[1], fx.overwatch)
            self.assertEqual((reason, "0"), (rows[0]["gate"], rows[0]["target"]))
        fx.template.CheckTargetConditions.assert_not_called()
        self.assertEqual(3, fx.ability.CanActivateAbility.call_count)
        fx.ability.CanActivateAbility.return_value = "AA_Success"
        fx.template.CheckTargetConditions.return_value = "AA_UnitIsImmune"
        self.assertEqual("target_rejected", self.scan()[2][0]["gate"])

        def advance(*_args):
            """Change the committed history while the native target check runs."""
            fx.fx.index += 1
            return "AA_Success"
        fx.template.CheckTargetConditions.side_effect = advance
        chosen, _, rows = self.scan()
        self.assertIs(chosen[1], fx.overwatch)
        self.assertEqual(("history_changed", "0"), (rows[0]["gate"], rows[0]["target"]))
        fx.fx.history.GetGameStateForObjectID.side_effect = lambda key, *args: (
            None if key == fx.ability.ObjectID and args else fx.fx.objects.get(key))
        self.assertEqual("stale_offer", self.scan()[2][0]["gate"])
        self.assertEqual(5, fx.ability.CanActivateAbility.call_count)

    def test_independent_condition_reasons(self):
        """Stop at the first pre-existing exclusion, without scoring the excluded patient."""
        gate = self.fx.env["RevivalPatientGate"]
        self.assertEqual("", gate(self.fx.patient))
        for method, reason in (("IsAlive", "dead"), ("IsBleedingOut", "bleeding_out"),
                               ("IsBeingCarried", "carried"), ("IsUnconscious", "not_unconscious"),
                               ("IsFrozen", "other_incapacitation"),
                               ("IsUnitAffectedByEffectName", "missing_unconscious_effect")):
            value = method in ("IsBleedingOut", "IsBeingCarried", "IsFrozen")
            with self.subTest(method=method), patch.object(self.fx.patient, method, return_value=value):
                self.assertEqual(reason, gate(self.fx.patient))
        self.assertEqual("", self.fx.env["RevivalActivationGate"]("AA_Success"))

    def test_bound_and_actor_isolation(self):
        """Cap the observer separately, reset on flush and compare only against the same actor."""
        review = self.review
        for i in range(50):
            review.NoteRevival(126, i, 2, "qualified", 55.0)
        self.assertEqual(33, len(review.RevivalChecks))
        self.assertEqual("gate=truncated", review.RevivalChecks[-1])
        review.FlushRevival(None, 1)
        self.assertFalse(review.RevivalChecks)
        for unit in (1, 2, 1):
            review.NoteRevival(126, 0, 2, "qualified", 55.0)
            review.FlushRevival(NS(**self.api), unit)
        self.assertEqual(2, len(self.lines))
        self.assertEqual([1, 2], [u.UnitID for u in self.units])
        old = LOG.parse_record(record(1, "ability", "ability=RevivalProtocol|handler=unhandled"))
        self.assertNotIn("revival_template_gate", old)
        self.assertNotIn("gate", old)


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT") and os.getenv("APX_GAME_CONFIG_ROOT"),
                     "requires private WOTC SDK and installed config")
class InstalledRevivalOffer(unittest.TestCase):
    """Populate a standard offer from local declarations, not from an expected handler label."""

    def setUp(self):
        """Locate the unmodified declarations and base game settings."""
        self.root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        self.cfg = Path(os.environ["APX_GAME_CONFIG_ROOT"])
        self.specialist = self.source("X2Ability_SpecialistAbilitySet")
        self.decl = function_body(self.specialist, "RevivalProtocol")

    def source(self, name):
        """Read a single local SDK class."""
        return (self.root / (name + ".uc")).read_text(encoding="utf-8-sig")

    def settings(self, file, section, key):
        """Read repeated values in the relevant stock section only."""
        ini = (self.cfg / file).read_text(encoding="latin-1")
        block = ini.split("[XComGame." + section + "]", 1)[1].split("\n[", 1)[0]
        return re.findall(r'(?m)^' + re.escape(key) + r'="?(\w+)"?\s*$', block)

    def test_owner_input_target_and_spend(self):
        """Check owner assignment, target style, costs and the distinction between stock and cost."""
        fx = stock_offer()
        init = function_body(self.source("XComGameState_Ability"), "InitAbilityForUnit")
        self.assertIn("OwnerStateObject = OwnerUnit.GetReference()", init)
        self.assertEqual(fx.medic.ObjectID, fx.ability.OwnerStateObject.ObjectID)
        base = self.source("X2Ability")
        for key, default, kind in (
                ("AbilityTargetStyle", "SingleTargetWithSelf", fx.template.AbilityTargetStyle.Class),
                ("AbilityToHitCalc", "DeadEye", fx.template.AbilityToHitCalc.Class),
                ("AbilityTriggers", "PlayerInputTrigger", fx.template.AbilityTriggers[0].Class)):
            self.assertRegex(self.decl, r"Template\." + key + r"(?:\s*=\s*|\.AddItem\()default\." + default + r"\b")
            self.assertIn("Class=" + kind + " Name=Default" + default, base)
        self.assertIn("Charges = new class'X2AbilityCharges';", self.decl)
        self.assertIn("Charges.InitialCharges = default.REVIVAL_PROTOCOL_CHARGES", self.decl)
        stock = self.settings("DefaultGameData_SoldierSkills.ini", "X2Ability_SpecialistAbilitySet",
                              "REVIVAL_PROTOCOL_CHARGES")
        self.assertEqual(["1"], stock)
        fx.points.iNumPoints = int(re.search(r"ActionPointCost.iNumPoints\s*=\s*(\d+)", self.decl)[1])
        fx.charges.NumCharges = int(re.search(r"ChargeCost.NumCharges\s*=\s*(\d+)", self.decl)[1])
        fx.points.AllowedTypes = UCArray(re.findall(r'AllowedTypes\(\d+\)="(\w+)"',
                                                    self.source("X2AbilityCost_ActionPoints")))
        self.assertEqual(["standard", "runandgun", "skirmisherinterrupt"], fx.points.AllowedTypes)
        self.assertEqual((True, 1, 1), fx.env["IsSupportedRevival"](fx.template))
        self.assertIs(fx.choose()[1], fx.revival)
        fx.ability.CanActivateAbility.return_value = "AA_CannotAfford_Charges"
        self.assertIs(fx.choose()[1], fx.overwatch)

    def test_cleanse_list_and_delegate_binding(self):
        """Resolve the actual removal lists while keeping callback identity an explicit double."""
        fx = stock_offer()
        name = "RemoveAdditionalEffectsForRevivalProtocolAndRestorativeMist"
        self.assertEqual([name + "()", "new class'X2Effect_RestoreActionPoints'"],
                         re.findall(r"Template\.AddTargetEffect\((.+)\);", self.decl))
        cleanse = function_body(self.specialist, name)
        self.assertIn("new class'X2Effect_RemoveEffectsByDamageType'", cleanse)
        self.assertIn("RemoveEffects.DamageTypesToRemove.AddItem(HealType)", cleanse)
        self.assertNotIn("RemoveEffects.DamageTypes.AddItem", cleanse)
        removal = self.source("X2Effect_RemoveEffectsByDamageType")
        self.assertRegex(removal, r"(?is)defaultproperties\s*\{\s*ApplyChanceFn\s*=\s*DamageTypesRelevant")
        items = re.findall(r"EffectNamesToRemove.AddItem\(class'(\w+)'.default.(\w+)\)", cleanse)
        fx.removal.EffectNamesToRemove = UCArray(
            re.search(r'(?m)^\s*' + key + r'\s*=\s*"(\w+)"', self.source(cls))[1] for cls, key in items)
        self.assertIn("Unconscious", fx.removal.EffectNamesToRemove)
        self.assertIn("Panicked", fx.removal.EffectNamesToRemove)
        fx.removal.DamageTypesToRemove = UCArray(
            self.settings("DefaultGameCore.ini", "X2Ability_DefaultAbilitySet", "MedikitHealEffectTypes"))
        self.assertIn("Poison", fx.removal.DamageTypesToRemove)
        self.assertEqual([], fx.removal.DamageTypes)
        self.assertIs(fx.removal.ApplyChanceFn, fx.removal.DamageTypesRelevant)
        self.assertEqual((True, 1, 1), fx.env["IsSupportedRevival"](fx.template))
        self.assertIs(fx.choose()[1], fx.revival)
        fx.removal.DamageTypes = UCArray(fx.removal.DamageTypesToRemove)
        self.assertIn("Removal.DamageTypes.Length", fx.env["RevivalTemplateMismatch"](fx.template)[0])
        self.assertIs(fx.choose()[1], fx.overwatch)
        fx.removal.DamageTypesRelevant.assert_not_called()
