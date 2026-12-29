"""Verify the revival mechanism and normal ranking with native SDK test doubles."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_release_attack as bind
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_single_target_stasis import bind_plain_stasis_effects, stock_effect
from test_ui_gating import function_body
from uc_math import load_uc_function


def empty_recovery():
    """Initialize a fresh UC-local observation for each patient."""
    return NS(bUnconscious=False, bPanicked=False, bDazed=False, bDisoriented=False,
              BeforeAP=0, UnlockedAP=0, DazeAP=0, RefillAP=0, UsableAP=0, StatRelief=0.0)


def active_status(objects, unit, key, kind="X2Effect_Persistent", changes=(), types=(), impairing=False):
    """Attach an effect state to this owned target and the same history frame."""
    oid = max(objects) + 1
    classes = {kind}
    if kind in ("X2Effect_Berserk", "X2Effect_Obsessed", "X2Effect_Shattered"):
        classes.add("X2Effect_Panicked")
    if "X2Effect_Panicked" in classes or kind == "X2Effect_Blind":
        classes.add("X2Effect_PersistentStatChange")
    if kind == "X2Effect_Dazed":
        classes.add("X2Effect_Stunned")
    effect = NS(EffectName=key, Class=kind, IsA=classes.__contains__, bIsImpairing=impairing,
                DamageTypes=UCArray(types), ApplyOnTick=UCArray(), EffectAddedFn=None,
                EffectRemovedFn=None, EffectTickedFn=None)
    instance = NS(ObjectID=oid, GetX2Effect=lambda: effect, bRemoved=False,
                  ApplyEffectParameters=NS(TargetStateObjectRef=bind.ref(unit.ObjectID)),
                  StatChanges=UCArray(NS(StatType=k, StatAmount=v, ModOp="add") for k, v in changes))
    objects[oid] = instance
    unit.AffectedByEffects.append(bind.ref(oid))
    unit.AffectedByEffectNames.append(key)
    return instance


def prepare_patient(objects, unit, points=(), unconscious=True):
    """Reset the bind fixture to the owned patient's actual active effects and AP."""
    unit.GetMyTemplate().bCanBeRevived = True
    unit.AffectedByEffects = UCArray()
    unit.AffectedByEffectNames = UCArray()
    unit.ActionPoints = UCArray(points)
    unit.ReserveActionPoints = UCArray(["overwatch"])
    unit.NumActionPoints = Mock(side_effect=unit.ActionPoints.count)
    unit.StunnedThisTurn = 0
    unit.IsUnconscious = Mock(return_value=unconscious)
    for condition in ("IsBeingCarried", "IsInStasis", "IsFrozen", "IsStunned", "IsInVoidConduit",
                      "IsPanicked", "IsDazed", "IsDisoriented"):
        setattr(unit, condition, Mock(return_value=False))
    unit.IsUnitAffectedByEffectName = Mock(side_effect=unit.AffectedByEffectNames.__contains__)
    if unconscious:
        active_status(objects, unit, "Unconscious", impairing=True)



class RevivalTests(unittest.TestCase):
    """Run the actual decision and recognition code against current native records."""

    def setUp(self):
        """Create a stabilized, unconscious ally and how the SDK declares revival."""
        self.fx = bind.BindReleaseTests()
        self.fx.setUp()
        self.fx.history.GetGameStateForObjectID.side_effect = lambda object_id, *_: self.fx.objects.get(object_id)
        self.source = self.fx.source
        self.medic = self.fx.attacker
        self.patient = self.fx.victim
        self.patient.stats["eStat_HP"] = 6.0
        prepare_patient(self.fx.objects, self.patient)
        self.removal = stock_effect("X2Effect_RemoveEffectsByDamageType",
                                    bCheckSource=False, bCleanse=True, DamageTypesToRemove=UCArray(),
                                    EffectNamesToRemove=UCArray(["Unconscious", "Panicked"]))
        self.removal.DamageTypesRelevant = Mock(side_effect=AssertionError("effect evaluation during planning"))
        self.removal.ApplyChanceFn = self.removal.DamageTypesRelevant
        self.restore = stock_effect("X2Effect_RestoreActionPoints")
        self.points = NS(Class="X2AbilityCost_ActionPoints", iNumPoints=1, bFreeCost=False,
                         bMoveCost=False, bConsumeAllPoints=False, bAddWeaponTypicalCost=False,
                         AllowedTypes=UCArray(["standard"]))
        self.charges = NS(Class="X2AbilityCost_Charges", NumCharges=1, bFreeCost=False,
                          SharedAbilityCharges=UCArray(), bAlsoExpendChargesOnSharedBondmateAbility=False)
        self.template = NS(AbilityTargetStyle=NS(Class="X2AbilityTarget_Single",
                                bAllowInteractiveObjects=False, bAllowDestructibleObjects=False),
                           AbilityTriggers=UCArray([NS(Class="X2AbilityTrigger_PlayerInput")]),
                           AbilityToHitCalc=NS(Class="X2AbilityToHitCalc_DeadEye"),
                           AbilityCosts=UCArray([self.points, self.charges]),
                           AbilityTargetEffects=UCArray([self.removal, self.restore]),
                           AbilityShooterEffects=UCArray(), AbilityMultiTargetEffects=UCArray(),
                           AbilityMultiTargetStyle=None, TargetingMethod=None, SecondaryTargetingMethod=None,
                           Hostility="defensive", bIsPassive=False, bAllowAmmoEffects=False,
                           bAllowBonusWeaponEffects=False, bUseThrownGrenadeEffects=False,
                           bUseLaunchedGrenadeEffects=False, CheckTargetConditions=Mock(return_value="AA_Success"))
        self.ability = NS(ObjectID=126, OwnerStateObject=bind.ref(1), bRemoved=False,
                          GetMyTemplate=lambda: self.template, GetMyTemplateName=lambda: "RenamedRevival",
                          CanActivateAbility=Mock(return_value="AA_Success"))
        self.fx.objects[126] = self.ability
        self.medic.FindAbility = Mock(return_value=bind.ref(126))
        self.revival = self.make_action(126, 2)
        self.overwatch = self.make_action(127, 1)
        self.fx.objects[127] = NS(ObjectID=127, bRemoved=False, OwnerStateObject=bind.ref(1), GetMyTemplateName=lambda: "overwatch",
                                  GetMyTemplate=lambda: self.fx.tpl)
        self.fx.actions[:] = [self.overwatch, self.revival]
        self.fx.visible.clear()
        self.fx.tpl.bIsPassive = False
        self.fx.tpl.Hostility = "offensive"
        self.fx.defaults.HunkerAbilities = UCArray()
        self.fx.defaults.ReloadAbilities = UCArray()
        self.fx.defaults.SupportAbilities = UCArray()
        self.fx.defaults.OverwatchAbilities = UCArray(["overwatch"])
        self.env = dict(self.fx.env, eHostility_Defensive="defensive", UnconsciousName="Unconscious",
                        eReturnType_Reference="reference", NewRecovery=empty_recovery,
                        GetClassDefaultObject=Mock(return_value=None), CleanseBinding=NS(DeclaredCheck=None),
                        StandardActionPoint="standard", MODOP_Addition="add", eStat_Offense="eStat_Offense",
                        eStat_SightRadius="eStat_SightRadius",
                        DazedName="Dazed", DisorientedName="Disoriented", BoundName="Bound", StunnedName="Stunned",
                        StandardActionsPerTurn=2, float=float, IsSupportedStasis=lambda _: False,
                        ScoreSelfAction=lambda unit, ability, name, *_: (2.0 if name == "overwatch" else -10000.0, 0))
        for cls in ("X2AbilityCost_ActionPoints", "X2AbilityCost_Charges", "X2AbilityTarget_Single",
                    "X2Effect_RemoveEffects", "X2Effect_RemoveEffectsByDamageType", "X2Effect_RestoreActionPoints"):
            self.env[cls] = lambda obj, kind=cls: self.native_cast(obj, kind)
        self.env["ScoreRevivalUtility"] = load_uc_function(bind.COMBAT, "ScoreRevivalUtility")
        bind_plain_stasis_effects(self.source, self.env)
        for name, args in (
                ("HasCombatOwner", "UnitState,Ability"),
                ("RevivalMismatch", "FieldName,Observed"),
                ("RevivalClassName", "Instance"),
                ("RevivalInputMismatch", "Template"),
                ("RevivalCleanseMismatch", "Template"),
                ("DeclaredCleanse", "Removal"),
                ("RevivalRestoreMismatch", "Template"),
                ("ReadRevivalCosts", "Template,PointCost=0,ChargeCost=0"),
                ("RevivalTemplateMismatch", "Template,PointCost=0,ChargeCost=0"),
                ("IsRevivalObservation", "Ability,Template"),
                ("BindingComparison", "bHasReference,bSameBinding"),
                ("RevivalDefaultEvidence", "Removal"),
                ("RevivalBindingEvidence", "Template"),
                ("DescribeRevivalAvailability", "UnitState,Ability"),
                ("IsSupportedRevival", "Template,PointCost=0,ChargeCost=0"),
                ("RevivalPatientGate", "Patient"),
                ("RevivalRemovesEffect", "Removal,Status"),
                ("RevivalStatRelief", "EffectState"),
                ("IsRevivalSightPenalty", "Status,EffectState"),
                ("ReadRevivalEffects", "History,HistoryIndex,Patient,Removal,Recovery"),
                ("EstimateRevivalPoints", "Patient,TurnPoints,Recovery"),
                ("DescribeRevivalRecovery", "Recovery,HealthFraction,PointCost,ChargeCost"),
                ("RevivalActivationGate", "ResultCode"),
                ("ScoreRevivalTarget", "History,SourceUnit,Ability,Target,PointCost,ChargeCost"),
                ("FindSelfTarget", "Action,UnitID"),
                ("GetActionReason", "UnitState,AbilityName,CachedAbility=None")):
            self.env[name] = self.compile(name, args, function_body(self.source, name))
        self.env["KeepOrdinaryAction"] = self.compile("KeepOrdinaryAction",
            "Candidate,CandidateTarget,CandidateScore,OrdinaryAction,OrdinaryTarget,OrdinaryScore",
            function_body(self.source, "KeepOrdinaryAction") +
            "return (OrdinaryAction,OrdinaryTarget,OrdinaryScore);")

    @staticmethod
    def native_cast(obj, kind):
        """Represent exact stock types and the one relevant inheritance link."""
        classes = getattr(obj, "Class", None)
        if classes == kind or (kind == "X2Effect_RemoveEffects" and classes == "X2Effect_RemoveEffectsByDamageType"):
            return obj
        return None

    @staticmethod
    def make_action(ability, target):
        """Create one player-input record with the engine's original target index."""
        return NS(AbilityObjectRef=bind.ref(ability), AvailableTargetCurrIndex=0,
                  bInputTriggered=True, bFreeAim=False,
                  AvailableCode="AA_Success", AvailableTargets=UCArray([
                      NS(PrimaryTarget=bind.ref(target), AdditionalTargets=UCArray())]))

    def compile(self, name, args, body):
        """Adapt native syntax and scalar out parameters while running source control flow."""
        body = body.replace("class'XComEngine'.static.", "")
        body = body.replace("class'APX_CleanseBinding'.default.", "CleanseBinding.")
        body = body.replace("class'X2StatusEffects'.default.UnconsciousName", "UnconsciousName")
        body = body.replace("class'X2CharacterTemplateManager'.default.StandardActionsPerTurn",
                            "StandardActionsPerTurn")
        body = body.replace("class'X2AbilityTemplateManager'.default.", "")
        body = body.replace("class'X2CharacterTemplateManager'.default.StandardActionPoint", "StandardActionPoint")
        body = body.replace("for (Index = 0; Index < EffectState.StatChanges.Length; ++Index)",
                            "for Index in range(EffectState.StatChanges.Length)")
        body = re.sub(r"class'(X2\w+)'", r"'\1'", body)
        # Class names are already scalar in these fixtures. Carry UC out
        # parameters through nested calls without reproducing any predicates.
        body = body.replace("Instance.Class.Name", "Instance.Class")
        if name == "ScoreRevivalTarget":
            body = body.replace("local RevivalRecovery Recovery;", "Recovery = NewRecovery();")
            body = re.sub(r"return ([^;]+);", r"return (\1, Gate, PatientID, Evidence);", body)
        if name == "RevivalRestoreMismatch":
            body = "StandardRelevance = none;" + body
        if name == "ReadRevivalCosts":
            body = "UnknownCost = none; Points = none; Charges = none;" + body
            body = re.sub(r"return ([^;]+);", r"return (\1, PointCost, ChargeCost);", body)
        if name == "RevivalTemplateMismatch":
            body = body.replace("return Detail;", "return (Detail, PointCost, ChargeCost);")
        if name == "IsSupportedRevival":
            body = body.replace("return RevivalTemplateMismatch(Template, PointCost, ChargeCost)",
                                "Detail, PointCost, ChargeCost = RevivalTemplateMismatch(Template, PointCost, ChargeCost); return (Detail")
            body = body.replace('== "";', '== "", PointCost, ChargeCost);')
        if name == "DescribeRevivalAvailability":
            body = body.replace("RevivalTemplateMismatch(Template, PointCost, ChargeCost)",
                                "RevivalTemplateMismatch(Template)[0]")
        body = body.replace("IsSupportedRevival(Ability.GetMyTemplate())", "IsSupportedRevival(Ability.GetMyTemplate())[0]")
        for array, limit in (("Candidate.AvailableTargets", " && Index < 32"), ("Action.AvailableTargets", "")):
            end = f"min({array}.Length, 32)" if limit else f"{array}.Length"
            body = body.replace(f"for (Index = 0; Index < {array}.Length{limit}; ++Index)",
                                f"for Index in range({end})")
            body = body.replace(f"for (Index = 0; Index < {array}.Length; ++Index)",
                                f"for Index in range({array}.Length)")
        body = body.replace("class'APX_MedicalApproach'.static.", "Medical.")
        return compile_fragment(name, args, body, self.env)

    def choose(self, review=None):
        """Execute ChooseAction through its native cache, medical, revival and fallback branches."""
        body = function_body(self.source, "ChooseAction")
        prefix = body[:body.index("if (AbilityName == 'Faceoff')")]
        prefix = prefix.replace("Action = EmptyAction;",
                                "EmptyAction = MakeAction(); bFound = false; iConditionalCandidate = 0; Action = EmptyAction;", 1)
        prefix = prefix.replace("if (!`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))",
                                "UnitCache = ReadCache(UnitState); if (UnitCache == none)")
        prefix = re.sub(r"class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer\(.*?\);",
                        "VisibleEnemies = ReadVisible();", prefix, flags=re.S)
        medical = body[body.index("else if (default.HealAbilities.Find"):body.index("else if (default.SupportAbilities.Find")]
        medical = medical.replace("else if (", "if (", 1)
        medical = medical.replace("CandidateScore = class'APX_ActionEconomy'.static.ScoreWithRetainedAttack(",
                                  "CandidateScore, FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue = Economy.ScoreWithRetainedAttack(")
        revival = body[body.index("else if (IsSupportedRevival"):body.index("else if (IsSupportedStasis")]
        revival = revival.replace("else if (IsSupportedRevival(AbilityTemplate, RevivalPoints, RevivalCharges))",
                                  "else if (HasRevival) ")
        revival = revival.replace("CandidateScore = ScoreRevivalTarget(",
                                  "CandidateScore, RevivalGate, RevivalPatientID, RevivalDetail = ScoreRevivalTarget(")
        revival = re.sub(r"RevivalCharges,\s*RevivalGate, RevivalPatientID, RevivalDetail\);",
                         "RevivalCharges);", revival)
        prefix += ("HasRevival, RevivalPoints, RevivalCharges = IsSupportedRevival(AbilityTemplate);")
        fallback = body[body.index("else\n        {\n            SelfIndex = FindSelfTarget"):]
        fallback = fallback.replace("CandidateScore = ScoreSelfAction(",
                                    "CandidateScore, iConditionalCandidate = ScoreSelfAction(")
        body = "FollowUpAbilityID = 0; FollowUpTargetID = 0; RetainedAttackValue = 0;" + prefix + medical + revival + fallback
        body = re.sub(r"KeepOrdinaryAction\((.*?)\);",
                      r"OrdinaryAction, OrdinaryTarget, OrdinaryScore = KeepOrdinaryAction(\1);", body, flags=re.S)
        body = body.replace("return bFound;",
                            "return (bFound, Action, TargetIndex, Score, OrdinaryAction, OrdinaryTarget, OrdinaryScore);")
        return self.compile("Choose", "UnitState,bRoutineReloadPolicy=True,bRecentContact=False,bSquadOverwatchSafe=True,"
                            "TargetReview=None,StandingShots=None,AidReview=None,ContactHistoryIndex=0,HunkerRecorder=None,RangedFocusTargetID=0,CivilianMargin=-1",
                            body)(self.medic, TargetReview=review)

    def score(self):
        """Evaluate the current offered target with the usual one AP and one charge."""
        return self.env["ScoreRevivalTarget"](self.fx.history, self.medic, self.ability,
                                               self.revival.AvailableTargets[0], 1, 1)[0]

    def test_costs_from_installed_template(self):
        """Charge and AP counting accepts either declaration order and rejects extra deductions."""
        self.assertEqual(("", 1, 1), self.env["ReadRevivalCosts"](self.template))
        self.template.AbilityCosts.reverse()
        self.points.iNumPoints = 2
        self.charges.NumCharges = 3
        self.assertEqual(("", 2, 3), self.env["ReadRevivalCosts"](self.template))
        self.charges.SharedAbilityCharges.append("Shared")
        self.assertIn("Charges.SharedAbilityCharges.Length", self.env["ReadRevivalCosts"](self.template)[0])
        self.charges.SharedAbilityCharges.clear()
        self.points.bConsumeAllPoints = True
        self.assertIn("Points.bConsumeAllPoints", self.env["ReadRevivalCosts"](self.template)[0])

    def test_cleansing_before_restoring_and_diagnostics(self):
        """An equivalent renamed ability is recognized by the declared effects and owner."""
        self.assertEqual((True, 1, 1), self.env["IsSupportedRevival"](self.template))
        reason = self.env["GetActionReason"]
        self.assertEqual("restore_impaired_ally", reason(self.medic, "RenamedRevival"))
        self.template.AbilityTargetEffects.reverse()
        self.assertEqual("outside_combat_allowlist", reason(self.medic, "RevivalProtocol"))
        self.template.AbilityTargetEffects.reverse()
        self.removal.EffectNamesToRemove.remove("Unconscious")
        self.assertFalse(self.env["IsSupportedRevival"](self.template)[0])
        self.removal.EffectNamesToRemove.append("Unconscious")
        self.removal.ApplyChanceFn = Mock()
        self.assertFalse(self.env["IsSupportedRevival"](self.template)[0])
        self.removal.DamageTypesRelevant.assert_not_called()

    def test_restore_plain_effect_shared_gate_preserved(self):
        """The refactored Stasis predicate still rejects nonplain Revival AP restoration."""
        self.assertEqual((True, 1, 1), self.env["IsSupportedRevival"](self.template))
        callback = Mock(side_effect=AssertionError("restoration callback executed"))
        for field, value in (("ApplyChance", 80), ("ApplyChanceFn", callback), ("bApplyOnMiss", True)):
            with self.subTest(field=field):
                old = getattr(self.restore, field)
                setattr(self.restore, field, value)
                self.assertFalse(self.env["IsSupportedRevival"](self.template)[0])
                self.assertIs(self.choose()[1], self.overwatch)
                setattr(self.restore, field, old)
        callback.assert_not_called()
        self.assertIs(self.choose()[1], self.revival)

    def test_usable_points_health_and_spend(self):
        """Value recovery and AP in the ordinary score with separately priced costs."""
        score = self.env["ScoreRevivalUtility"]
        self.assertAlmostEqual(67.6, score(0.6, 2, 1, 1))
        self.assertGreater(score(0.9, 2, 1, 1), score(0.6, 2, 1, 1))
        self.assertGreater(score(0.6, 2, 1, 1), score(0.6, 1, 1, 1))
        self.assertGreater(score(0.6, 2, 1, 1), score(0.6, 2, 2, 1))
        self.assertGreater(score(0.6, 2, 1, 1), score(0.6, 2, 1, 2))
        self.assertLess(score(0.6, 0, 1, 1), 0)

    def test_reject_unsafe_or_unrelated_targets(self):
        """Reject healthy, foreign or unstable patients even on a cached successful offer."""
        self.assertGreater(self.score(), 2.0)
        for name, value in (("IsUnconscious", False), ("IsBleedingOut", True), ("IsBeingCarried", True),
                            ("IsInStasis", True), ("IsAlive", False), ("IsMindControlled", True)):
            with self.subTest(condition=name):
                current = getattr(self.patient, name)
                setattr(self.patient, name, Mock(return_value=value))
                self.assertEqual(-10000.0, self.score())
                setattr(self.patient, name, current)
        self.patient.ControllingPlayer = bind.ref(9)
        self.assertEqual(-10000.0, self.score())
        self.patient.ControllingPlayer = bind.ref(1)
        self.template.CheckTargetConditions.return_value = "AA_UnitIsImmune"
        self.assertEqual(-10000.0, self.score())
        self.template.CheckTargetConditions.return_value = "AA_Success"
        self.revival.AvailableTargets[0].PrimaryTarget = bind.ref(10)
        self.assertEqual(-10000.0, self.score())

    def test_history_advances_during_native_legality_check(self):
        """Discard the offered target when the observed history changes mid-decision."""
        def advance(*_args):
            """Model one new committed frame while native conditions are checked."""
            self.fx.index += 1
            return "AA_Success"
        self.template.CheckTargetConditions.side_effect = advance
        self.assertEqual(-10000.0, self.score())

    def test_e2e_ranking_and_next_snapshot(self):
        """Revive before a score-2 watch, preserve the native action/index, then rescan."""
        result = self.choose()
        self.assertTrue(result[0])
        self.assertIs(result[1], self.revival)
        self.assertEqual(0, result[2])
        self.assertGreater(result[3], 2.0)
        self.assertIs(result[4], self.revival)
        controller = bind.CONTROLLER.read_text(encoding="utf-8-sig")
        gate = function_body(controller, "CanUseAction")
        gate = gate.replace("class'APX_CombatPlanner'.default.", "CombatDefaults.")
        gate = gate.replace("class'APX_MissionPlanner'.static.", "Mission.")
        gate = gate.replace("for (Index = 0; Index < ActionUses.Length; ++Index)",
                            "for Index in range(ActionUses.Length)")
        authorize = compile_fragment("CanUseAction", "UnitState,Action,TargetIndex", "TargetID = 0;" + gate,
                                     dict(self.env, CombatDefaults=self.fx.defaults, ActionUses=UCArray(),
                                          bSquadOverwatchSafe=True, MaxSameActionPerTurn=1))
        self.assertTrue(authorize(self.medic, result[1], result[2]))
        decision = function_body(controller, "MakeDecision")
        start = decision.index("if ((!bHavePlan || (BestScore <= 2.0")
        end = decision.index("{", start)
        stop = compile_fragment("WouldEnterNoPlan", "bHavePlan,BestScore,bCombatThreats=False,MeaningfulActionsThisTurn=0,bSweepReserve=False",
                                decision[start:end] + "{return true;} return false;", self.env)
        self.assertFalse(stop(result[0], result[3]))
        self.assertTrue(self.patient.IsUnconscious())
        self.patient.IsUnconscious.return_value = False
        self.fx.index += 1
        next_result = self.choose()
        self.assertEqual((self.overwatch, 0, 2.0), next_result[1:4])
        self.assertTrue(stop(next_result[0], next_result[3]))

    def test_e2e_rejections_and_stabilization(self):
        """Unavailable costs and invalid native actions lose, stabilization outranks revival."""
        for code in ("AA_CannotAfford_ActionPoints", "AA_CannotAfford_Charges"):
            self.revival.AvailableCode = code
            self.assertIs(self.choose()[1], self.overwatch)
        self.revival.AvailableCode = "AA_Success"
        self.ability.CanActivateAbility.return_value = "AA_CannotAfford_Charges"
        self.assertIs(self.choose()[1], self.overwatch)
        self.ability.CanActivateAbility.return_value = "AA_Success"
        casualty = self.fx.objects[11]
        casualty.GetTeam.return_value = "XCom"
        casualty.IsBleedingOut = lambda: True
        stabilize = self.make_action(128, 11)
        self.fx.objects[128] = NS(OwnerStateObject=bind.ref(1), GetMyTemplateName=lambda: "Stabilize",
                                  GetMyTemplate=lambda: self.fx.tpl)
        self.fx.actions.append(stabilize)
        self.assertEqual((stabilize, 0, 400.0), self.choose()[1:4])

    def test_controller_stop_and_native_submission_order(self):
        """Confirm the normal rank reaches the controller before its no-plan check."""
        controller = bind.COMBAT.with_name("APX_Controller.uc").read_text(encoding="utf-8-sig")
        choose_at = controller.index(".static.ChooseAction(UnitState")
        stop_at = controller.index('StopWithStatus("No constructive action', choose_at)
        self.assertIn("Score > BestScore && CanUseAction(UnitState, Candidate, TargetIndex)",
                      controller[choose_at:stop_at])
        self.assertIn("BestScore <= 2.0 && MeaningfulActionsThisTurn == 0", controller[choose_at:stop_at])
        self.assertIn("ActivateAbility_ReturnContext(", controller[stop_at:])


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires installed WOTC SDK source")
class RevivalInstalledSDKTests(unittest.TestCase):
    """Compare the fixtures with installed stock declarations without executing the SDK."""

    def test_installed_shape(self):
        """Verify cleanse order, standard AP, native target gating and ordinary costs."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        specialist = (root / "X2Ability_SpecialistAbilitySet.uc").read_text(encoding="utf-8-sig")
        revival = function_body(specialist, "RevivalProtocol")
        cleanse = "Template.AddTargetEffect(RemoveAdditionalEffectsForRevivalProtocolAndRestorativeMist())"
        restore = "Template.AddTargetEffect(new class'X2Effect_RestoreActionPoints')"
        self.assertLess(revival.index(cleanse), revival.index(restore))
        for line in ("ActionPointCost.iNumPoints = 1", "ChargeCost.NumCharges = 1", "default.SingleTargetWithSelf",
                     "new class'X2Condition_RevivalProtocol'", "default.DeadEye", "default.PlayerInputTrigger"):
            self.assertIn(line, revival)
        self.assertIn("default.UnconsciousName", function_body(specialist,
                      "RemoveAdditionalEffectsForRevivalProtocolAndRestorativeMist"))
        restore_code = (root / "X2Effect_RestoreActionPoints.uc").read_text(encoding="utf-8-sig")
        self.assertIn("default.StandardActionsPerTurn", restore_code)
