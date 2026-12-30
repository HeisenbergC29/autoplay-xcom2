"""#28 native-legal heal/detox approach, no invented future AA target.

The numerical scorer and status policy execute directly from UnrealScript.
All source contracts are read-only; no Windows/game run is claimed.
"""
from decision_flow import decision_flow
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_active_poison_effect as poison
import test_bind_release_attack as combat
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from uc_math import load_uc_function
from test_ui_gating import CHECKS, function_body

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "AutoplayXCom2/Src/AutoplayXCom2/Classes"
MED = SRC / "APX_MedicalApproach.uc"
COMBAT = SRC / "APX_CombatPlanner.uc"
MISSION = SRC / "APX_MissionPlanner.uc"
CONTROLLER = SRC / "APX_Controller.uc"


class MedicalPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.heal = staticmethod(load_uc_function(MED, "ScoreUsefulHealing"))
        cls.move = staticmethod(load_uc_function(MED, "ScoreMedicalApproach"))

    def test_native_heal_cures_actual_removable_status_at_full_hp(self):
        self.assertEqual(self.heal(-10000, True, True, False), 170)
        self.assertEqual(self.heal(-10000, True, False, False), 105)
        self.assertLess(self.heal(-10000, False, True, False), -1000)
        self.assertLess(self.heal(-10000, True, True, True), -1000)
        self.assertEqual(self.heal(140, True, True, False), 195)
        self.assertEqual(self.heal(100, True, False, False), 125)
        self.assertEqual(self.heal(100, False, True, False), 100)

    def test_urgent_native_approach_beats_wandering_but_danger_defers(self):
        good = self.move(True, False, 0.2, True, 4, 10, 10, 1, 5, 0)
        ordinary = self.move(True, False, 0.8, False, 4, 10, 10, 1, 5, 0)
        risky = self.move(True, False, 0.2, True, 4, 10, 45, 0.4, 5, 5)
        self.assertGreater(good, 240)
        self.assertGreater(good, ordinary)
        self.assertLess(risky, good - 100)
        self.assertLess(self.move(False, False, 0.2, True, 4, 10, 10, 1, 5, 0), -1000)
        self.assertLess(self.move(True, True, 0.2, True, 4, 10, 10, 1, 5, 0), -1000)
        self.assertLess(self.move(True, False, 0.2, True, 0, 10, 10, 1, 5, 0), -1000)
        self.assertLess(self.move(True, False, 1.0, False, 4, 10, 10, 1, 5, 0), -1000)
        self.assertGreater(self.move(True, False, 1.0, True, 4, 10, 10, 1, 5, 0), 50)


class DirectDetoxTests(unittest.TestCase):
    """Run the actual poison readers and the direct medical branch with native test doubles."""

    def setUp(self):
        """Join the existing combat scan to a current local patient and an active poison state."""
        self.poison = poison.ActivePoisonEffectTests()
        self.poison.setUp()
        self.combat = combat.BindReleaseTests()
        self.combat.setUp()
        self.history = self.poison.fx.history
        self.patient = self.poison.fx.own
        self.patient.IsBleedingOut = lambda: False
        self.patient.IsPoisoned = Mock(side_effect=AssertionError("poison name check was called"))
        self.active_types = {"Poison", "Acid"}
        self.patient.IsUnitAffectedByDamageType = Mock(side_effect=self.active_types.__contains__)
        self.effect = self.poison.install(65, poison.stock_poison())
        self.poison.install(66, NS(DamageTypes=UCArray(["Acid"])))
        self.history.GetGameStateForObjectID.side_effect = self.lookup
        self.history.objects[1] = self.combat.attacker
        self.combat.actions.clear()

        source = MED.read_text(encoding="utf-8-sig")
        classes = {name: name for name in ("X2AbilityToHitCalc_DeadEye", "X2Effect_RemoveEffectsByDamageType")}
        env = dict(NativeClasses=classes, eReturnType_Reference="reference", INDEX_NONE=-1,
                   X2Effect_RemoveEffectsByDamageType=lambda effect: effect if hasattr(effect, "DamageTypesToRemove") else None)
        body = function_body(source, "DeclaresPoisonRemoval")
        for name in classes:
            body = body.replace(f"class'{name}'", f"NativeClasses['{name}']")
        self.declares = compile_fragment("DeclaresPoisonRemoval", "Template", body, env)
        self.general = compile_fragment("HasRemovableEffect", "Ability,Patient,ExcludedType=''",
                                        function_body(source, "HasRemovableEffect"), env)
        self.read_active = Mock(side_effect=self.poison.read)
        self.read_clock = Mock(side_effect=self.poison.read_clock)
        body = function_body(source, "HasConfirmedPoisonRemoval").replace("class'APX_UnitStats'.static.", "UnitStats.")
        active_call = "UnitStats.ReadActivePoisonEffect(History, HistoryIndex, Patient.ObjectID, PoisonID)"
        body = body.replace(f"if (!{active_call}", f"bFound, PoisonID = {active_call}; if (!bFound")
        self.confirm = compile_fragment("HasConfirmedPoisonRemoval", "History,Ability,Patient", body,
            dict(env, DeclaresPoisonRemoval=self.declares,
                 UnitStats=NS(ReadActivePoisonEffect=self.read_active,
                              ReadActivePoisonClock=lambda *args:self.read_clock(*args)[0])))
        self.combat.env.update(XCOMHISTORY=self.history, Medical=NS(
            HasRemovableEffect=self.general, HasConfirmedPoisonRemoval=self.confirm,
            PreserveLastTreatment=compile_fragment("PreserveLastTreatment", "Heal,Patient,Value,Threats",
                function_body(source, "PreserveLastTreatment").replace("class'APX_MissionPlanner'.static.", ""),
                dict(eStat_HP="eStat_HP", HasCombatThreats=lambda unit:getattr(unit,"engaged",True),
                     HasRemovableEffect=lambda heal,unit:getattr(unit,"removable",False))),
            ScoreUsefulHealing=load_uc_function(MED, "ScoreUsefulHealing")))

    def test_last_charge_and_last_item(self):
        """Use ability charges for remote heals and actual item ammo for a hand kit."""
        value = self.combat.env["Medical"].PreserveLastTreatment
        kit = NS(Ammo=1, ObjectID=88, bRemoved=False)
        patient = NS(GetCurrentStat=lambda _:5, GetMaxStat=lambda _:7, IsBleedingOut=lambda:False)
        for name in ("GremlinHeal", "MedikitHeal", "NanoMedikitHeal", "Repair"):
            ability = NS(GetMyTemplateName=lambda:name, GetSourceWeapon=lambda:kit,
                         SourceWeapon=NS(ObjectID=88), GetCharges=lambda:kit.Ammo)
            for kit.Ammo in (1, 2):
                self.assertEqual(value(ability,patient,28,0), 1 if kit.Ammo == 1 and name != "Repair" else 28)
                for score, threats in ((28,1), (148,0), (170,0), (-10000,0)):
                    self.assertEqual(value(ability,patient,score,threats), score)

    def lookup(self, object_id, *reference):
        """Use shared history for the native cache scan and verify indexed evidence reads."""
        if reference:
            return self.history.lookup(object_id, *reference)
        return self.history.objects.get(object_id)

    def install_heal(self, ability_id, name, types, **overrides):
        """Install the same ordinary heal with an independently configured removal effect."""
        relevance = Mock(side_effect=AssertionError("removal callback was called"))
        fields = dict(Class="X2Effect_RemoveEffectsByDamageType", bCheckSource=False,
                      bCleanse=True, bApplyOnHit=True, TargetConditions=UCArray(), DamageTypes=UCArray(),
                      ApplyChance=0, MinStatContestResult=0, MaxStatContestResult=0,
                      DamageTypesToRemove=UCArray(types), ApplyChanceFn=relevance, DamageTypesRelevant=relevance)
        removal = NS(**(fields | overrides))
        template = NS(AbilityMultiTargetStyle=None, AbilityTargetEffects=UCArray([removal]),
                      AbilityToHitCalc=NS(Class="X2AbilityToHitCalc_DeadEye"))
        ability = NS(ObjectID=ability_id, OwnerStateObject=combat.ref(1), GetMyTemplate=lambda:template,
                     GetMyTemplateName=lambda:name)
        self.history.objects[ability_id] = ability
        self.combat.defaults.HealAbilities.append(name)
        entry = NS(AbilityObjectRef=combat.ref(ability_id), bInputTriggered=True, bFreeAim=False,
                   AvailableCode="AA_Success",
                   AvailableTargets=UCArray([NS(PrimaryTarget=combat.ref(self.patient.ObjectID))]))
        self.combat.actions.append(entry)
        return ability, template, removal, entry

    def test_declaration_rejects_conditional_or_custom_removal(self):
        """Recognize the stock declaration or no callback, never execute a relevance check."""
        _, template, removal, _ = self.install_heal(400, "RenamedHeal", ["Poison"])
        self.assertTrue(self.declares(template))
        callback = Mock(side_effect=AssertionError("custom callback was called"))
        for field, value in (("Class", "DerivedRemoval"), ("bCheckSource", True), ("bCleanse", False),
                             ("bApplyOnHit", False), ("TargetConditions", UCArray([NS()])),
                             ("DamageTypes", UCArray(["Acid"])), ("ApplyChance", 50),
                             ("MinStatContestResult", 1), ("MaxStatContestResult", 20),
                             ("ApplyChanceFn", callback), ("DamageTypesToRemove", UCArray(["Acid"]))):
            with self.subTest(field=field):
                original = getattr(removal, field)
                setattr(removal, field, value)
                self.assertFalse(self.declares(template))
                setattr(removal, field, original)
        template.AbilityToHitCalc.Class = "DerivedDeadEye"
        self.assertFalse(self.declares(template))
        template.AbilityToHitCalc = None
        self.assertFalse(self.declares(template))
        template.AbilityToHitCalc = NS(Class="X2AbilityToHitCalc_DeadEye")
        removal.ApplyChanceFn = None
        self.assertTrue(self.declares(template))
        removal.DamageTypesRelevant.assert_not_called()
        callback.assert_not_called()

    def test_active_match_rejects_expired_stale_or_replaced_state(self):
        """Match one living effect in one frame, with the original patient and ability references."""
        ability, _, _, _ = self.install_heal(400, "RenamedHeal", ["Poison"])
        self.assertTrue(self.confirm(self.history, ability, self.patient))
        self.read_active.assert_called_once_with(self.history, 42, self.patient.ObjectID, 0)
        self.read_clock.assert_called_once_with(self.history, 42, self.patient.ObjectID, 65, 0, "unknown")
        self.effect.iTurnsRemaining = 0
        self.assertFalse(self.confirm(self.history, ability, self.patient))
        self.effect.iTurnsRemaining = 3
        self.history.objects[400] = NS()
        self.assertFalse(self.confirm(self.history, ability, self.patient))
        self.history.objects[400] = ability
        template = self.effect.GetX2Effect.return_value

        def advance_frame():
            """Invalidate the membership read before either score can consume its result."""
            self.history.index = 43
            return template

        self.effect.GetX2Effect.side_effect = advance_frame
        self.assertFalse(self.confirm(self.history, ability, self.patient))
        self.effect.GetX2Effect.side_effect = None
        self.effect.bRemoved = True
        self.assertFalse(self.confirm(self.history, ability, self.patient))

    def test_general_removal_still_accepts_other_active_damage_types(self):
        """Direct healing can skip poison without changing the existing general query."""
        ability, _, removal, _ = self.install_heal(400, "RenamedHeal", ["Poison"])
        self.assertTrue(self.general(ability, self.patient))
        self.assertFalse(self.general(ability, self.patient, "Poison"))
        removal.DamageTypesToRemove.append("Acid")
        self.assertTrue(self.general(ability, self.patient, "Poison"))
        self.assertFalse(self.general(None, self.patient))

    def test_e2e_native_heal_competition_prefers_only_matching_cure(self):
        """An equally useful poison cure outranks the registered, legal acid-only heal."""
        acid, _, _, _ = self.install_heal(400, "RenamedA", ["Acid"])
        cure, _, removal, _ = self.install_heal(401, "RenamedB", ["Poison"])
        self.patient.stats["eStat_HP"] = 6.0
        for order in (False, True):
            with self.subTest(reversed=order):
                if order:
                    self.combat.actions.reverse()
                found, action, idx, score = self.combat.choose()
                self.assertTrue(found)
                self.assertEqual((cure.ObjectID, 0, 91.0), (action.AbilityObjectRef.ObjectID, idx, score))
        # Change only the declarations under the same registered names.
        acid.GetMyTemplate().AbilityTargetEffects[0].DamageTypesToRemove[:] = ["Poison"]
        removal.DamageTypesToRemove[:] = ["Acid"]
        _, action, _, score = self.combat.choose()
        self.assertEqual((acid.ObjectID, 91.0), (action.AbilityObjectRef.ObjectID, score))
        self.patient.IsPoisoned.assert_not_called()

    def test_e2e_unknown_poison_and_illegal_target_keep_only_justified_bonuses(self):
        """Preserve healing and an independently supported removal when detox is unconfirmed."""
        ability, _, removal, entry = self.install_heal(400, "RenamedHeal", ["Poison"])
        self.patient.stats["eStat_HP"] = 6.0
        removal.TargetConditions.append(NS())
        self.assertEqual(36.0, self.combat.choose()[3])
        removal.DamageTypesToRemove.append("Acid")
        self.assertEqual(61.0, self.combat.choose()[3])
        removal.TargetConditions.clear()
        self.effect.GetX2Effect.return_value = None
        self.assertEqual(61.0, self.combat.choose()[3])
        self.patient.stats["eStat_HP"] = 10.0
        self.assertEqual(105.0, self.combat.choose()[3])
        removal.DamageTypesToRemove[:] = ["Poison"]
        self.assertFalse(self.combat.choose()[0])
        self.effect.GetX2Effect.return_value = poison.stock_poison()
        self.assertEqual(170.0, self.combat.choose()[3])
        self.read_active.reset_mock()
        entry.AvailableCode = "AA_NoTargets"
        self.assertFalse(self.combat.choose()[0])
        entry.AvailableCode = "AA_Success"
        entry.AvailableTargets.clear()
        self.assertFalse(self.combat.choose()[0])
        self.read_active.assert_not_called()
        self.patient.IsPoisoned.assert_not_called()


class MedicalSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.med = MED.read_text(encoding="utf-8-sig")
        cls.combat = COMBAT.read_text(encoding="utf-8-sig")
        cls.mission = MISSION.read_text(encoding="utf-8-sig")
        cls.controller = CONTROLLER.read_text(encoding="utf-8-sig")

    def test_live_patient_is_not_bleeding_dead_or_controlled_enemy(self):
        patient = function_body(self.med, "IsLiveSquadPatient")
        for key in ("Medic.GetTeam() == eTeam_XCom", "Patient.GetTeam() == eTeam_XCom",
                    "Medic.GetAssociatedPlayerID() == Patient.GetAssociatedPlayerID()",
                    "Medic.IsFriendlyUnit(Patient)", "Patient.IsAlive()",
                    "!Patient.IsIncapacitated()", "!Patient.IsBleedingOut()",
                    "!Patient.IsBeingCarried()",
                    "Patient.GetCurrentStat(eStat_HP) > 0.0"):
            self.assertIn(key, patient)

    def test_effect_removal_checks_installed_effect_types_not_poison_label(self):
        status = function_body(self.med, "HasRemovableEffect")
        for key in ("Template.AbilityTargetEffects(Effect)",
                    "X2Effect_RemoveEffectsByDamageType(Effect)",
                    "Removal.DamageTypesToRemove(DamageType)",
                    "Patient.IsUnitAffectedByDamageType(DamageType)"):
            self.assertIn(key, status)
        self.assertNotIn("IsPoisoned()", status)
        scorer = function_body(self.combat, "ChooseAction")
        self.assertIn("ScoreMedical(UnitState, TargetUnit,", scorer)
        self.assertIn("class'APX_MedicalApproach'.static.ScoreUsefulHealing(", scorer)
        self.assertIn("class'APX_MedicalApproach'.static.HasRemovableEffect(", scorer)
        self.assertIn("class'APX_MedicalApproach'.static.HasConfirmedPoisonRemoval(", scorer)
        self.assertNotIn("TargetUnit.IsPoisoned()", scorer)
        self.assertIn("Candidate.AvailableCode != 'AA_Success'", scorer)

    def test_medikit_gremlin_resources_patient_conditions_and_remote_geometry(self):
        ready = function_body(self.med, "IsReadyForApproach")
        for key in ("'MedikitHeal'", "'NanoMedikitHeal'", "'GremlinHeal'",
                    "Ability.CanActivateAbility(Medic) == 'AA_Success'",
                    "Template.CheckTargetConditions(Ability, Medic, Patient) == 'AA_Success'",
                    "Template.AbilityMultiTargetStyle != none",
                    "Single.Class != class'X2AbilityTarget_Single'",
                    "HasUsefulNeed(Ability, Patient)"):
            self.assertIn(key, ready)
        current = function_body(self.med, "HasNativeTargetNow")
        self.assertIn("Action.AvailableCode != 'AA_Success'", current)
        self.assertIn("Action.AbilityObjectRef.ObjectID != Ability.ObjectID", current)
        self.assertIn("Target.PrimaryTarget.ObjectID == Patient.ObjectID", current)
        any_legal = function_body(self.med, "HasUrgentNativeHealNow")
        self.assertIn("Action.AvailableCode != 'AA_Success'", any_legal)
        self.assertIn("HasUsefulNeed(Ability, Patient)", any_legal)
        self.assertIn("Patient.GetCurrentStat(eStat_HP)", any_legal)
        self.assertIn("Patient.GetMaxStat(eStat_HP) * 0.45", any_legal)
        self.assertIn("HasRemovableEffect(Ability, Patient)", any_legal)
        self.assertIn("Patient.IsPoisoned()", any_legal)
        self.assertIn("if (++Scanned > 80)", any_legal)
        self.assertIn("return true;", any_legal)
        position = function_body(self.med, "CanTreatFromTile")
        self.assertIn("Single.GetHitRange(Ability)", position)
        self.assertIn("HitRange < 0.0", position)
        self.assertIn("ValidatePrimaryTargetOptionFromRemoteLocation(", position)
        self.assertIn("VSizeSq(Proposed - PatientLocation) <= Square(HitRange)", position)
        self.assertNotIn("MEDIKIT_RANGE", position)

    def test_medical_navigation_full_blue_path_risk_spacing_and_budget(self):
        move = function_body(self.mission, "ChooseMedicalMove")
        for key in ("!HasLegalMove(UnitState)", "ActionPointsAfterBlueMove(",
                    "CanAttackWithActionPoints(Heal, UnitState, AfterBluePoints)",
                    "HasActiveMissionDeadline()", "HasBleedingSquadmate(UnitState)",
                    "ShouldEvacuate(UnitState)", "NeedsPoisonEscape(UnitState)",
                    "NeedsPoisonEscape(Patient)", "HasUrgentNativeHealNow(UnitState)",
                    'ActiveMission.sType == "SabotageTransmitter"',
                    "GetAllPathableTiles(", "IsTileReachable(Tile)",
                    "GetPathCostToTile(Tile)", "Cost > Visualizer.GetMobility()",
                    "BuildPathToTile(Tile, CandidatePath)",
                    "CandidatePath[0] != UnitState.TileLocation",
                    "CandidatePath.Length > 48",
                    "HasBlockingHazard(", "IsKnownCombatTile(",
                    "CanSquadSeeLocation(", "IsSupportedCombatDestination(",
                    "IsSupportedAdvanceStep(",
                    "IsSupportedAdvanceDestination(", "ExposureRisk(",
                    "SquadPositionScore(", "InspectPathRisk(",
                    "InspectRiskAtTile(", "RemainingCoverChecks",
                    "RemainingConcealmentChecks", "Patient.IsPoisoned()",
                    "HasNativeTargetNow(", "CanTreatFromTile("):
            self.assertIn(key, move)
        self.assertIn("if (++Scanned > 128)", move)
        self.assertIn("if (++Ready > 64)", move)
        self.assertIn("Heal.GetMyTemplateName() != 'MedikitHeal'", move)
        self.assertIn("Heal.GetMyTemplateName() != 'NanoMedikitHeal'", move)
        self.assertIn("Heal.GetMyTemplateName() != 'GremlinHeal'", move)
        self.assertIn("if (++Patients > 16)", move)
        self.assertIn("RemainingMedicalSamples <= 0", move)
        self.assertIn("RemainingApproachSamples(", move)
        self.assertNotIn("local int EvaluatedCandidates", move)
        self.assertIn("return Path.Length > 1;", move)
        self.assertIn("Count = Min(Tiles.Length + 9, 64)", move)
        for key in ("SubmitGameState(", "ModifyStateObject(", "ApplyCost(",
                    "ActivateAbility_ReturnContext("):
            self.assertNotIn(key, move)

    def test_controller_ranks_medical_move_then_real_ability_next_decision(self):
        decision = decision_flow(self.controller)
        self.assertIn("class'APX_MissionPlanner'.static.ChooseMedicalMove(", decision)
        self.assertIn("CanUseMove(UnitState, CandidatePath, MedicalPatientID > 0)", decision)
        self.assertIn('MissionRecorder.Marker("medical_approach_candidate"', decision)
        self.assertIn("activation=next_decision_native_cache_required", decision)
        self.assertIn("bSelectedRoute = false;", decision)
        self.assertLess(decision.index("ChooseRescueMove("),
                        decision.index("ChooseMedicalMove("))
        self.assertLess(decision.index("ChooseMedicalMove("),
                        decision.index("ActivateAbility_ReturnContext("))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"),
                     "Private full WOTC SDK not installed in public CI")
class NativeMedicalSDK(unittest.TestCase):
    def test_stock_ammo_charges_effects_and_native_remote_contract(self):
        root = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"]))
        folder = root / "XComGame/Classes"
        read = lambda f: (folder / f).read_text(encoding="utf-8-sig")
        medikit = function_body(read("X2Ability_DefaultAbilitySet.uc"),
                                "AddMedikitHeal")
        specialist = function_body(read("X2Ability_SpecialistAbilitySet.uc"),
                                   "GremlinHeal")
        for key in ("AmmoCost.iAmmo = 1", "ActionPointCost.iNumPoints = 1",
                    "OnlyIncludeTargetsInsideWeaponRange = true",
                    "Template.AddTargetEffect(RemoveEffects)",
                    "default.MedikitHealEffectTypes(HealType)"):
            self.assertIn(key, medikit)
        for key in ("ChargeCost.NumCharges = 1", "ActionPointCost.iNumPoints = 1",
                    "Template.AbilityTargetStyle = default.SingleTargetWithSelf",
                    "Template.AddTargetEffect(RemoveAllEffectsByDamageType())"):
            self.assertIn(key, specialist)
        unit = read("XComGameState_Unit.uc")
        self.assertIn("native function bool IsUnitAffectedByDamageType(", unit)
        single = read("X2AbilityTarget_Single.uc")
        self.assertIn("ValidatePrimaryTargetOptionFromRemoteLocation(", single)

    def test_stock_poison_removal_uses_deterministic_hit_and_target_relevance(self):
        """Pin the stock delegate and the hit/target assumptions of the removal reader."""
        root = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"])) / "XComGame/Classes"
        def read(name):
            """Read the installed source without changing native templates."""
            return (root / f"{name}.uc").read_text(encoding="utf-8-sig")

        medikit = function_body(read("X2Ability_DefaultAbilitySet"), "AddMedikitHeal")
        gremlin = function_body(read("X2Ability_SpecialistAbilitySet"), "GremlinHeal")
        for heal in (medikit, gremlin):
            self.assertIn("Template.AbilityToHitCalc = default.DeadEye", heal)
        dead_eye = function_body(read("X2AbilityToHitCalc_DeadEye"), "RollForAbilityHit")
        self.assertIn("ResultContext.HitResult = eHit_Success", dead_eye)
        removal = read("X2Effect_RemoveEffectsByDamageType")
        self.assertIn("ApplyChanceFn=DamageTypesRelevant", removal)
        self.assertIn("UnitState.IsUnitAffectedByDamageType(TypeToRemove)",
                      function_body(removal, "DamageTypesRelevant"))
        self.assertIn("DamageTypesToRemove.Find(DamageType)", function_body(removal, "ShouldRemoveEffect"))
        remove = function_body(read("X2Effect_RemoveEffects"), "OnEffectAdded")
        self.assertIn("!bCheckSource && (EffectState.ApplyEffectParameters.TargetStateObjectRef.ObjectID", remove)


if __name__ == "__main__":
    unittest.main()
