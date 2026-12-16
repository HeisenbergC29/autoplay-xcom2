"""#172: execute real Stasis recognition, target qualification and action ranking.

Stock native cache, effect immunity, current exposure and shot previews are
explicit doubles. This is not a WOTC build or effect execution.
"""
import itertools
import os
from pathlib import Path
import re
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

import test_bind_release_attack as bind
import test_mission_log as mission_log
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function


def bind_plain_stasis_effects(source, env):
    """Bind the actual shared application predicate and record formatter for Stasis/Revival."""
    env.update(Repl=lambda value, old, new: value.replace(old, new), Chr=chr)
    for name, args in (("FormatStasisCleanupMismatch", "FieldName,Expected,Observed"),
                       ("StasisApplicationMismatch", "Effect"),
                       ("IsPlainStasisEffect", "Effect")):
        env[name] = compile_fragment(name, args, function_body(source, name), env)


def stock_effect(cls, **fields):
    """Provide explicit stock-shaped effect facts, never effect execution."""
    return bind.effect_template(cls, bApplyOnMiss=False, TargetConditions=UCArray(),
                                DamageTypes=UCArray(), **fields)


def stock_template(alien_hunters=False):
    """Construct the base or installed DLC Stasis declaration, independent of ability identity."""
    removal = stock_effect("X2Effect_RemoveEffects", bCheckSource=False, bCleanse=True,
                           EffectNamesToRemove=UCArray(["BindSustainedEffect"]))
    if alien_hunters:
        removal.EffectNamesToRemove.extend(["IcarusDropGrabbeeEffect_Sustained", "KingBindSustainedEffect"])
    stasis = stock_effect("X2Effect_Stasis", iNumTurns=1, bInfiniteDuration=False,
                          WatchRule="PlayerTurnBegin", bUseSourcePlayerState=True,
                          bIgnorePlayerCheckOnTick=False, bTickWhenApplied=False,
                          bCanTickEveryAction=False, TickTriggers=UCArray(),
                          ApplyOnTick=UCArray(), iInitialShedChance=0,
                          iPerTurnShedChance=0, bUniqueTarget=False,
                          bRemoveWhenSourceDies=False, bRemoveWhenTargetDies=True,
                          bRemoveWhenSourceDamaged=False, bRemoveWhenTargetConcealmentBroken=False,
                          EffectAddedFn=None, EffectRemovedFn=None, EffectTickedFn=None,
                          EffectAppliedEventName="", GameStateEffectClass="XComGameState_Effect",
                          DuplicateResponse="refresh", bStackOnRefresh=False,
                          TargetIsValidForAbility=Mock(return_value=True))
    stasis.EffectName = "Stasis"
    return NS(AbilityTargetEffects=UCArray([removal, stasis]),
              AbilityMultiTargetStyle=None, AbilityMultiTargetEffects=UCArray(),
              AbilityShooterEffects=UCArray(), AbilityMultiTargetConditions=UCArray(),
              AbilityEventListeners=UCArray(), PostActivationEvents=UCArray(),
              bIsPassive=False, SecondaryTargetingMethod=None,
              bAllowAmmoEffects=False, bAllowBonusWeaponEffects=False,
              bUseThrownGrenadeEffects=False, bUseLaunchedGrenadeEffects=False,
              Hostility="offensive", BuildNewGameStateFn=Mock(side_effect=AssertionError("native builder")),
              AbilityCosts=UCArray([NS(Class="X2AbilityCost_ActionPoints", iNumPoints=1,
                  bFreeCost=False, bConsumeAllPoints=False, bMoveCost=False,
                  bAddWeaponTypicalCost=False, AllowedTypes=UCArray(["standard", "runandgun", "skirmisherinterrupt"]))]),
              AbilityTargetConditions=UCArray([NS(Class="X2Condition_StasisTarget"),
                  NS(Class="X2Condition_Visibility", bRequireGameplayVisible=True,
                     bRequireBasicVisibility=True)]),
              AbilityTriggers=UCArray([NS(Class="X2AbilityTrigger_PlayerInput")]),
              AbilityToHitCalc=NS(Class="X2AbilityToHitCalc_DeadEye"),
              AbilityTargetStyle=NS(Class="X2AbilityTarget_Single",
                  bAllowInteractiveObjects=False, bAllowDestructibleObjects=False),
              TargetingMethod=NS(default=NS(ProvidesPath=False)))


class SingleTargetStasisTests(unittest.TestCase):
    """The actual qualification and normal native action scan share the same helpers."""

    def setUp(self):
        """Reuse the actual #169 attack/medical scorer; supply only native Stasis facts."""
        self.fx = bind.BindReleaseTests()
        self.fx.setUp()
        self.source = self.fx.source
        self.template = stock_template()
        self.env = dict(self.fx.env)
        self.risk = Mock(return_value=15.0)
        self.env.update(XWORLD=object(), Mission=NS(ThreatRiskAtTile=self.risk),
                        eHostility_Offensive="offensive", eGameRule_PlayerTurnBegin="PlayerTurnBegin",
                        eDupe_Refresh="refresh",
                        BindSustainedName="BindSustainedEffect", StasisName="Stasis",
                        SupportAbilities=UCArray(), float=float, IsSupportedRevival=lambda _: False)
        self.fx.defaults.SupportAbilities = UCArray()
        self.fx.defaults.HunkerAbilities = UCArray()
        self.fx.defaults.ReloadAbilities = UCArray()
        for cls in ("X2AbilityTarget_Single", "X2AbilityCost_ActionPoints",
                    "X2Effect_RemoveEffects", "X2Effect_Stasis", "X2Condition_Visibility"):
            self.env[cls] = lambda obj, c=cls: obj if obj is not None and getattr(obj,"Class",None)==c else None
        for unit in self.fx.objects.values():
            if isinstance(unit, bind.UnitFixture):
                unit.TileLocation = 0
                for name in ("IsChosen", "IsInStasis", "IsImpaired", "IsStunned",
                             "IsPanicked", "IsUnconscious", "IsDazed", "IsConcealed",
                             "IsFrozen", "IsInVoidConduit"):
                    setattr(unit, name, Mock(return_value=False))
                unit.IsUnitAffectedByEffectName=Mock(return_value=False)
                unit.FindAbility=Mock(return_value=bind.ref(0))
        self.fx.enemy.AppliedEffects.clear()
        self.fx.victim.AffectedByEffects.clear()
        self.fx.preview = {10:(2,2,0,50,0), 11:(2,2,0,50,0)}
        self.ability = NS(ObjectID=126, OwnerStateObject=bind.ref(1),
                          GetMyTemplate=lambda:self.template, GetMyTemplateName=lambda:"RenamedControl")
        self.target = NS(PrimaryTarget=bind.ref(10), AdditionalTargets=UCArray())
        self.action = NS(AbilityObjectRef=bind.ref(126), AvailableTargets=UCArray([self.target]),
                         AvailableCode="AA_Success", bInputTriggered=True, bFreeAim=False)
        self.fx.objects[126] = self.ability
        self.fx.actions.append(self.action)
        self.env["ScoreStasisUtility"] = load_uc_function(bind.COMBAT,"ScoreStasisUtility")
        # A cast to the base class succeeds for a derived removal effect, but
        # the production exact-class guard must still reject it.
        self.env["X2Effect_RemoveEffects"] = lambda obj: obj if getattr(obj, "Class", None) in (
            "X2Effect_RemoveEffects", "X2Effect_RemoveEffectsByDamageType") else None
        bind_plain_stasis_effects(self.source, self.env)
        for name, args in (("HasCombatOwner", "UnitState,Ability"),
                           ("StasisCleanupNamesMismatch", "Names"),
                           ("StasisBindCleanupMismatch", "Cleanup"),
                           ("StasisEffectGate", "Cleanup,Control"),
                           ("StasisTemplateGate", "Template"),
                           ("IsSupportedStasis", "Template"),
                           ("DescribeStasisAvailability", "UnitState,Ability"),
                           ("ScoreStasisTarget", "SourceUnit,Ability,Target,TargetUnit,VisibleEnemies")):
            body = function_body(self.source, name)
            if name == "ScoreStasisTarget":
                body = re.sub(r"return (-10000.0|Utility);", r"return (\1, Gate);", body)
            self.env[name] = self.compile(name, args, body)
        self.env["KeepOrdinaryAction"] = self.compile("KeepOrdinaryAction",
            "Candidate,CandidateTarget,CandidateScore,OrdinaryAction,OrdinaryTarget,OrdinaryScore",
            function_body(self.source,"KeepOrdinaryAction")+
            "return (OrdinaryAction,OrdinaryTarget,OrdinaryScore);")
        self.env["GetActionReason"] = self.compile("GetActionReason", "UnitState,AbilityName,CachedAbility=None",
            function_body(self.source,"GetActionReason"))

    def compile(self, name, args, body):
        """Translate native constants/casts and known loop/out boundaries only."""
        body = body.replace("class'X2Ability_Viper'.default.BindSustainedEffectName","BindSustainedName")
        body = body.replace("class'X2Effect_Stasis'.default.EffectName","StasisName")
        body = body.replace("class'APX_CivilianRescueKnowledge'.static.", "Civilian.")
        for cls in ("APX_MissionPlanner","APX_ActionEconomy","APX_RevealedFocus",
                    "APX_BerserkerFocus","APX_MedicalApproach"):
            alias = {"APX_MissionPlanner":"Mission","APX_ActionEconomy":"Economy",
                     "APX_RevealedFocus":"Focus","APX_BerserkerFocus":"Focus",
                     "APX_MedicalApproach":"Medical"}[cls]
            body = body.replace("class'"+cls+"'.static.",alias+".")
        body = re.sub(r"class'(X2\w+|XComGameState_Effect)'",r"'\1'",body)
        # The common diagnostic adapter handles the actual $ assignments
        # named MoveDiagnostic and Detail; preserve the new allowed-name value.
        body = re.sub(r"\bAllowedNames\b", "MoveDiagnostic", body)
        body = body.replace("for (Index = 0; Index < Names.Length; ++Index)",
                            "for Index in range(Names.Length)")
        body = body.replace("StasisEvidence = ", "Detail = ")
        body = re.sub(r"\bStasisEvidence\b", "Detail", body)
        body = body.replace("for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)",
                            "for Index in range(Candidate.AvailableTargets.Length)")
        body = body.replace("for (Index = 0; Index < Candidate.AvailableTargets.Length && Index < 32; ++Index)",
                            "for Index in range(min(Candidate.AvailableTargets.Length,32))")
        return compile_fragment(name,args,body,self.env)

    def choose(self, routine=False):
        """Run actual ChooseAction cache scan, attack/medical and Stasis branches."""
        body = function_body(self.source,"ChooseAction")
        prefix = body[:body.index("if (AbilityName == 'Faceoff')")]
        prefix = prefix.replace("Action = EmptyAction;","EmptyAction = MakeAction(); bFound = false; Action = EmptyAction;",1)
        prefix = prefix.replace("if (!\x60TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))",
                                "UnitCache = ReadCache(UnitState); if (UnitCache == none)")
        prefix = prefix.replace("class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(\n        UnitState.ControllingPlayer.ObjectID, VisibleEnemies);","VisibleEnemies = ReadVisible();")
        start = body.index("if (AbilityTemplate.AbilityMultiTargetStyle != none")
        medical_end = body.index("else if (default.SupportAbilities.Find",start)
        control_start = body.index("else if (IsSupportedStasis(AbilityTemplate))",medical_end)
        control_end = body.index("else\n        {\n            SelfIndex = FindSelfTarget",control_start)
        scan = body[start:medical_end] + body[control_start:control_end]
        scan = bind.adapt_attack_contact_outputs(scan)
        scan = scan.replace("CandidateScore = ScoreStasisTarget(",
                            "CandidateScore, StasisTargetGate = ScoreStasisTarget(")
        scan = scan.replace("TargetUnit, VisibleEnemies, StasisTargetGate);", "TargetUnit, VisibleEnemies);")
        scan = scan.replace("CandidateScore = class'APX_ActionEconomy'.static.ScoreWithRetainedAttack(",
                            "CandidateScore, FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue = Economy.ScoreWithRetainedAttack(")
        scan = re.sub(r"KeepOrdinaryAction\((.*?)\);",
                      r"OrdinaryAction, OrdinaryTarget, OrdinaryScore = KeepOrdinaryAction(\1);",
                      scan, flags=re.S)
        run = self.compile("ChooseStasisFixture",
            "UnitState,bRoutineReloadPolicy=False,bSquadOverwatchSafe=True,bRecentContact=False,"
            "BerserkerFocusTargetID=0,bBerserkerOpeningContact=False,RangedFocusTargetID=0,"
            "bNativeBerserkerStrikeOnly=False,CivilianMargin=-1,FinalCivilianThreatID=0,RescueCivilianTiles=(),TargetReview=None,RegenReview=None",
            ("FollowUpAbilityID = 0; FollowUpTargetID = 0; RetainedAttackValue = 0;"+prefix+scan+
             "} return (bFound,Action,TargetIndex,Score,OrdinaryAction,OrdinaryTarget,OrdinaryScore,StasisEvidence);").replace(
                "return false;","return (false,Action,TargetIndex,Score,OrdinaryAction,OrdinaryTarget,OrdinaryScore,StasisEvidence);"))
        return run(self.fx.attacker,routine)

    def target_evaluation(self):
        """Return the real score and diagnostic for the supplied native target."""
        return self.env["ScoreStasisTarget"](
            self.fx.attacker, self.ability, self.target,
            self.fx.objects[self.target.PrimaryTarget.ObjectID], self.fx.visible)

    def score(self):
        """Return the real action-ranking score for the supplied native target."""
        return self.target_evaluation()[0]

    def winner(self):
        """Return native identity, actual target and score from the normal rank."""
        found, action, index, score = self.choose()[:4]
        self.assertTrue(found)
        return action.AbilityObjectRef.ObjectID, action.AvailableTargets[index].PrimaryTarget.ObjectID, score

    def test_plain_effect(self):
        """Reject unknown chance, damage, miss, effect conditions and stat contest."""
        plain=self.env["IsPlainStasisEffect"]
        self.assertTrue(plain(self.template.AbilityTargetEffects[1]))
        self.assertFalse(plain(None))
        for field,value in (("ApplyChance",80),("ApplyChanceFn",Mock()),
                            ("bApplyOnMiss",True),("bAppliesDamage",True),
                            ("MinStatContestResult",1),("TargetConditions",UCArray([object()]))):
            effect=stock_template().AbilityTargetEffects[1]
            setattr(effect,field,value)
            self.assertFalse(plain(effect),field)

    def test_template_structure(self):
        """Stock plus renamed template pass; altered effects, conditions, AP or AoE fail."""
        supported=self.env["IsSupportedStasis"]
        self.assertTrue(supported(self.template))
        self.assertFalse(supported(None))
        for field,value in (("AbilityMultiTargetStyle",object()),
                            ("AbilityShooterEffects",UCArray([object()])),
                            ("AbilityTargetConditions",UCArray()),
                            ("AbilityCosts",UCArray()),
                            ("AbilityToHitCalc",NS(Class="Unknown"))):
            template=stock_template()
            setattr(template,field,value)
            self.assertFalse(supported(template),field)
        for field,value in (("Class","Unknown"),("iNumTurns",2),("bInfiniteDuration",True),
                            ("WatchRule","EnemyTurn"),("bUseSourcePlayerState",False),
                            ("EffectAddedFn",Mock()),("EffectRemovedFn",Mock()),
                            ("EffectTickedFn",Mock()),("EffectAppliedEventName","Extra"),
                            ("GameStateEffectClass","CustomEffect"),("DuplicateResponse","allow"),
                            ("bStackOnRefresh",True)):
            template=stock_template()
            setattr(template.AbilityTargetEffects[1],field,value)
            self.assertFalse(supported(template),field)
        template=stock_template()
        template.AbilityTargetEffects[0].EffectNamesToRemove.append("Unknown")
        self.assertFalse(supported(template))
        template=stock_template()
        template.AbilityCosts[0].iNumPoints=2
        self.assertFalse(supported(template))

    def test_first_template_gate_is_reported_in_order(self):
        """The first failing prerequisite wins, even with multiple incompatible fields."""
        gate = self.env["StasisTemplateGate"]
        self.assertEqual("template_missing", gate(None))
        self.assertEqual("recognized", gate(self.template))
        self.template.AbilityShooterEffects.append(object())
        self.template.AbilityCosts[0].iNumPoints = 2
        self.assertEqual("activation_shape", gate(self.template))
        self.template.AbilityShooterEffects.clear()
        self.assertEqual("action_point_cost", gate(self.template))
        self.template.AbilityCosts[0].iNumPoints = 1
        self.template.AbilityTargetConditions[1].bRequireGameplayVisible = False
        self.assertEqual("visibility_condition", gate(self.template))
        self.template.AbilityTargetEffects.clear()
        self.assertEqual("target_effect_count", gate(self.template))

    def test_effect_gate_checks_cleanup_application_clock_and_lifecycle(self):
        """Exact gameplay properties are tested independently of the template name."""
        gate = self.env["StasisEffectGate"]
        for index, field, value, reason in (
                (0, "bCleanse", False, "bind_cleanup"),
                (1, "ApplyChance", 50, "stasis_effect_application"),
                (1, "bUseSourcePlayerState", False, "stasis_effect_clock"),
                (1, "bRemoveWhenTargetDies", False, "stasis_effect_lifecycle")):
            with self.subTest(field=field):
                effects = stock_template().AbilityTargetEffects
                self.assertEqual("recognized", gate(*effects))
                setattr(effects[index], field, value)
                self.assertEqual(reason, gate(*effects))

    def test_availability_uses_the_native_instance_and_labels_rejected_templates(self):
        """A renamed match and the observed stock name both get a diagnostic for their actual ability."""
        describe = self.env["DescribeStasisAvailability"]
        self.assertEqual("", describe(self.fx.attacker, None))
        self.fx.attacker.FindAbility.return_value = bind.ref(0)
        self.assertEqual("|stasis_ability_id=126|stasis_template_gate=recognized",
                         describe(self.fx.attacker, self.ability))
        reason = self.env["GetActionReason"]
        self.assertEqual("temporary_single_target_control",
                         reason(self.fx.attacker, "RenamedControl", self.ability))
        self.fx.attacker.FindAbility.assert_not_called()
        self.assertIn("stasis_template_gate=ability_owner", describe(self.fx.victim, self.ability))
        self.template.AbilityTargetEffects[1].Class = "UnknownControl"
        self.assertEqual("", describe(self.fx.attacker, self.ability))
        self.ability.GetMyTemplateName = lambda: "Stasis"
        self.assertIn("stasis_template_gate=stasis_effect_application", describe(self.fx.attacker, self.ability))
        self.assertEqual("outside_combat_allowlist", reason(self.fx.attacker, "Stasis", self.ability))

    def test_cleanup_first_mismatch_fields(self):
        """All previous rejection conditions identify the actual first field and both values."""
        mismatch = self.env["StasisBindCleanupMismatch"]
        describe = self.env["DescribeStasisAvailability"]
        delegate = Mock(side_effect=AssertionError("effect callback executed"))
        self.assertEqual("", mismatch(self.template.AbilityTargetEffects[0]))
        cases = (
            (None, None, "Class", "X2Effect_RemoveEffects", "absent"),
            ("Class", "UnknownRemoval", "Class", "X2Effect_RemoveEffects", "UnknownRemoval"),
            ("Class", "X2Effect_RemoveEffectsByDamageType", "Class", "X2Effect_RemoveEffects", "X2Effect_RemoveEffectsByDamageType"),
            ("bApplyOnHit", False, "bApplyOnHit", "1", "0"),
            ("bApplyOnMiss", True, "bApplyOnMiss", "0", "1"),
            ("bAppliesDamage", True, "bAppliesDamage", "0", "1"),
            ("ApplyChance", 80, "ApplyChance", "0", "80"),
            ("ApplyChanceFn", delegate, "ApplyChanceFn", "absent", "present"),
            ("MinStatContestResult", 2, "MinStatContestResult", "0", "2"),
            ("MaxStatContestResult", 3, "MaxStatContestResult", "0", "3"),
            ("TargetConditions", UCArray([object()]), "TargetConditions.Length", "0", "1"),
            ("bCheckSource", True, "bCheckSource", "0", "1"),
            ("bCleanse", False, "bCleanse", "1", "0"),
            ("DamageTypes", UCArray(["Poison"]), "DamageTypes.Length", "0", "1"),
            ("EffectNamesToRemove", UCArray(), "EffectNamesToRemove.Length", "1_or_3", "0"),
            ("EffectNamesToRemove", UCArray(["BindSustainedEffect", "Other"]), "EffectNamesToRemove.Length", "1_or_3", "2"),
            ("EffectNamesToRemove", UCArray(["Unconscious"]), "EffectNamesToRemove[0]", "BindSustainedEffect", "Unconscious"),
        )
        for attr, value, field, expected, observed in cases:
            with self.subTest(field=field, observed=observed):
                self.template = stock_template()
                if attr is None:
                    self.template.AbilityTargetEffects[0] = None
                else:
                    setattr(self.template.AbilityTargetEffects[0], attr, value)
                detail = (f"|stasis_cleanup_field={field}|stasis_cleanup_expected={expected}"
                          f"|stasis_cleanup_observed={observed}")
                self.assertEqual(detail, mismatch(self.template.AbilityTargetEffects[0]))
                self.assertFalse(self.env["IsSupportedStasis"](self.template))
                self.assertEqual("|stasis_ability_id=126|stasis_template_gate=bind_cleanup" + detail,
                                 describe(self.fx.attacker, self.ability))
        delegate.assert_not_called()

    def test_cleanup_names_match_only_verified_native_sets(self):
        """Actual base and all six DLC orderings pass; extras, missing or duplicate links fail."""
        mismatch = self.env["StasisCleanupNamesMismatch"]
        names = stock_template(alien_hunters=True).AbilityTargetEffects[0].EffectNamesToRemove
        allowed = ",".join(names)
        self.assertEqual("", mismatch(UCArray([names[0]])))
        for order in itertools.permutations(names):
            self.assertEqual("", mismatch(UCArray(order)))
            self.template = stock_template(alien_hunters=True)
            self.template.AbilityTargetEffects[0].EffectNamesToRemove = UCArray(order)
            self.assertTrue(self.env["IsSupportedStasis"](self.template))
        for missing in range(3):
            subset = UCArray(name for i, name in enumerate(names) if i != missing)
            self.assertEqual("|stasis_cleanup_field=EffectNamesToRemove.Length"
                             "|stasis_cleanup_expected=1_or_3|stasis_cleanup_observed=2", mismatch(subset))
        self.assertIn("|stasis_cleanup_observed=4", mismatch(UCArray([*names, "Unconscious"])))
        for slot in range(3):
            wrong = UCArray(names)
            wrong[slot] = "Unconscious"
            self.assertEqual(f"|stasis_cleanup_field=EffectNamesToRemove[{slot}]"
                             f"|stasis_cleanup_expected={allowed}|stasis_cleanup_observed=Unconscious", mismatch(wrong))
        duplicate = UCArray([names[1], names[0], names[1]])
        self.assertEqual("|stasis_cleanup_field=EffectNamesToRemove[2]"
                         "|stasis_cleanup_expected=unique_name|stasis_cleanup_observed=" + names[1], mismatch(duplicate))
        for name in names[1:]:
            self.assertEqual("|stasis_cleanup_field=EffectNamesToRemove[0]"
                             "|stasis_cleanup_expected=BindSustainedEffect|stasis_cleanup_observed=" + name,
                             mismatch(UCArray([name])))

    def test_cleanup_diagnostic_preserves_precedence_and_ownership(self):
        """Multiple failures report one field only; earlier gates and foreign owners win."""
        removal = self.template.AbilityTargetEffects[0]
        removal.bApplyOnHit = False
        removal.bCheckSource = True
        removal.bCleanse = False
        removal.EffectNamesToRemove.clear()
        describe = self.env["DescribeStasisAvailability"]
        for attr, restored, first in (("bApplyOnHit", True, "bApplyOnHit"),
                                      ("bCheckSource", False, "bCheckSource"),
                                      ("bCleanse", True, "bCleanse"),
                                      ("EffectNamesToRemove", UCArray(["BindSustainedEffect"]), "EffectNamesToRemove.Length")):
            detail = describe(self.fx.attacker, self.ability)
            self.assertIn("|stasis_cleanup_field=" + first + "|", detail)
            self.assertEqual(1, detail.count("|stasis_cleanup_field="))
            setattr(removal, attr, restored)
        self.assertEqual("|stasis_ability_id=126|stasis_template_gate=recognized",
                         describe(self.fx.attacker, self.ability))
        removal.bCleanse = False
        self.template.AbilityCosts[0].iNumPoints = 2
        self.assertEqual("|stasis_ability_id=126|stasis_template_gate=action_point_cost",
                         describe(self.fx.attacker, self.ability))
        self.assertEqual("|stasis_ability_id=126|stasis_template_gate=ability_owner",
                         describe(self.fx.victim, self.ability))
        self.template.AbilityTargetEffects.clear()
        self.ability.GetMyTemplateName = lambda: "Stasis"
        self.assertEqual("|stasis_ability_id=126|stasis_template_gate=target_effect_count",
                         describe(self.fx.attacker, self.ability))

    def test_cleanup_format_and_record_parser(self):
        """Actual formatter escapes delimiters and line breaks without changing schema-1 parsing."""
        detail = self.env["FormatStasisCleanupMismatch"]("EffectNamesToRemove[0]",
            "Bind|Expected\r\n", "Other|event=chosen\r\nNext")
        self.assertEqual("|stasis_cleanup_field=EffectNamesToRemove[0]"
                         "|stasis_cleanup_expected=Bind/Expected  "
                         "|stasis_cleanup_observed=Other/event=chosen  Next", detail)
        raw = mission_log.record(2, "ability", "ability=Stasis|stasis_template_gate=bind_cleanup" + detail)
        parsed = mission_log.LOG.parse_record(raw)
        self.assertEqual("ability", parsed["event"])
        self.assertEqual("EffectNamesToRemove[0]", parsed["stasis_cleanup_field"])
        self.assertEqual("Bind/Expected  ", parsed["stasis_cleanup_expected"])
        self.assertEqual("Other/event=chosen  Next", parsed["stasis_cleanup_observed"])
        self.assertEqual({"template_gates": {"bind_cleanup": 1}, "target_gates": {}, "orders": {}},
                         mission_log.LOG.summarize_stasis([parsed]))

    def test_e2e_cleanup_rejection_vs_native_target_ranking(self):
        """Two native targets reach ranking for the installed DLC mechanism; bad cleanup/AP/clock do not."""
        self.action.AvailableTargets.append(NS(PrimaryTarget=bind.ref(11), AdditionalTargets=UCArray()))
        describe = self.env["DescribeStasisAvailability"]
        for field, gate in (("cleanup", "bind_cleanup"), ("cost", "action_point_cost"),
                            ("clock", "stasis_effect_clock")):
            with self.subTest(field=field):
                self.template = stock_template(alien_hunters=True)
                if field == "cleanup":
                    self.template.AbilityTargetEffects[0].EffectNamesToRemove[0] = "Unconscious"
                elif field == "cost":
                    self.template.AbilityCosts[0].iNumPoints = 2
                else:
                    self.template.AbilityTargetEffects[1].iNumTurns = 2
                detail = describe(self.fx.attacker, self.ability)
                self.assertIn("|stasis_template_gate=" + gate, detail)
                self.assertEqual(field == "cleanup", "|stasis_cleanup_field=" in detail)
                result = self.choose()
                self.assertEqual(120, result[1].AbilityObjectRef.ObjectID)
                self.assertEqual("", result[7])
                self.template.AbilityTargetEffects[1].TargetIsValidForAbility.assert_not_called()
        self.template = stock_template(alien_hunters=True)
        self.assertEqual("|stasis_ability_id=126|stasis_template_gate=recognized",
                         describe(self.fx.attacker, self.ability))
        result = self.choose()
        self.assertEqual((126, 0, 30), (result[1].AbilityObjectRef.ObjectID, result[2], result[3]))
        self.assertIn("gate=qualified", result[7])
        effect = self.template.AbilityTargetEffects[1]
        self.assertEqual(2, effect.TargetIsValidForAbility.call_count)
        self.fx.preview[10] = (12, 12, 0, 100, 0)
        result = self.choose()
        self.assertEqual(120, result[1].AbilityObjectRef.ObjectID)
        self.assertIn("gate=qualified", result[7])
        self.action.AvailableCode = "AA_CannotAfford_ActionPoints"
        effect.TargetIsValidForAbility.reset_mock()
        self.assertEqual("", self.choose()[7])
        effect.TargetIsValidForAbility.assert_not_called()
        self.template.BuildNewGameStateFn.assert_not_called()

    def test_bounded_utility(self):
        """Known one AP and one turn only; immunity opportunity cost penalizes wounded targets."""
        score=self.env["ScoreStasisUtility"]
        self.assertEqual(30,score(20,1,1))
        self.assertEqual(16,score(10,1,1))
        self.assertEqual(12,score(10,.5,1))
        self.assertEqual(-10000,score(5,1,1))
        self.assertEqual(-10000,score(20,1,2))
        self.assertEqual(-10000,score(20,0,1))
        self.assertEqual(-10000,score(6,.25,1))

    def test_target_qualification(self):
        """No stale, impaired, concealed, friendly, additional or immune target."""
        self.assertEqual(30,self.score())
        for field in ("IsChosen","IsInStasis","IsImpaired","IsStunned","IsPanicked",
                      "IsUnconscious","IsDazed","IsFrozen","IsInVoidConduit"):
            method=getattr(self.fx.enemy,field)
            method.return_value=True
            self.assertEqual(-10000,self.score(),field)
            method.return_value=False
        self.fx.enemy.IsUnitAffectedByEffectName.return_value=True
        self.assertEqual(-10000,self.score())
        self.fx.enemy.IsUnitAffectedByEffectName.return_value=False
        self.template.AbilityTargetEffects[1].TargetIsValidForAbility.return_value=False
        self.assertEqual(-10000,self.score())
        self.template.AbilityTargetEffects[1].TargetIsValidForAbility.return_value=True
        self.target.AdditionalTargets.append(bind.ref(11))
        self.assertEqual(-10000,self.score())
        self.target.AdditionalTargets.clear()
        self.fx.attacker.IsConcealed.return_value=True
        self.assertEqual(-10000,self.score())
        self.fx.attacker.IsConcealed.return_value=False
        self.fx.visible.remove(self.fx.visible[0])
        self.assertEqual(-10000,self.score())
        self.target.PrimaryTarget=bind.ref(2)
        self.assertEqual(-10000,self.score())

    def test_e2e_native_competition_and_rename(self):
        """Real normal scan selects control over weak shot, but retains good elimination."""
        for reverse in (False,True):
            if reverse:
                self.fx.actions.reverse()
            self.assertEqual((126,10,30),self.winner())
        self.ability.GetMyTemplateName=lambda:"Stasis"
        self.assertEqual((126,10,30),self.winner())
        self.template.AbilityTargetEffects[1].Class="Unknown"
        self.assertEqual(120,self.winner()[0])
        self.template=stock_template()
        self.fx.preview[10]=(12,12,0,100,0)
        self.assertEqual((120,10),self.winner()[:2])
        self.template.BuildNewGameStateFn.assert_not_called()

    def test_diagnostics_and_both_rankings(self):
        """Use owned native template for the reason; both ordinary and premium ranks retain control."""
        self.fx.attacker.FindAbility.return_value=bind.ref(126)
        reason=self.env["GetActionReason"]
        self.assertEqual("temporary_single_target_control",reason(self.fx.attacker,"RenamedControl"))
        self.ability.OwnerStateObject=bind.ref(2)
        self.assertEqual("outside_combat_allowlist",reason(self.fx.attacker,"RenamedControl"))
        self.ability.OwnerStateObject=bind.ref(1)
        result=self.choose(routine=True)
        self.assertEqual((126,0,30),(result[1].AbilityObjectRef.ObjectID,result[2],result[3]))
        self.assertEqual((126,0,30),(result[4].AbilityObjectRef.ObjectID,result[5],result[6]))
        self.template.AbilityTargetEffects[1].Class="Unknown"
        self.assertEqual("outside_combat_allowlist",reason(self.fx.attacker,"Stasis"))

    def test_e2e_stasis_gate_target_rejection_and_final_choice(self):
        """Trace templates and native target decisions separately from the action that wins."""
        result = self.choose()
        self.assertEqual(126, result[1].AbilityObjectRef.ObjectID)
        self.assertIn("ability_id=126 target=10 gate=qualified score=30", result[7])

        self.fx.preview[10] = (12, 12, 0, 100, 0)
        result = self.choose()
        self.assertEqual(120, result[1].AbilityObjectRef.ObjectID)
        self.assertIn("gate=qualified", result[7])

        self.template.AbilityTargetEffects[1].TargetIsValidForAbility.return_value = False
        result = self.choose()
        self.assertEqual(120, result[1].AbilityObjectRef.ObjectID)
        self.assertIn("gate=effect_target_rejected", result[7])

        self.template.AbilityTargetEffects[1].TargetIsValidForAbility.return_value = True
        self.risk.return_value = 5.0
        self.assertIn("gate=utility_rejected", self.choose()[7])
        self.template.AbilityTargetEffects[1].EffectTickedFn = Mock()
        self.assertEqual("", self.choose()[7])

    def test_e2e_native_rejections_and_urgent_medical(self):
        """Native AA, friendly shield targets, existing impairment and rescue still win correctly."""
        self.action.AvailableCode="AA_CannotAfford_ActionPoints"
        self.assertEqual(120,self.winner()[0])
        self.action.AvailableCode="AA_Success"
        self.target.PrimaryTarget=bind.ref(2)
        self.assertEqual(120,self.winner()[0])
        self.target.PrimaryTarget=bind.ref(10)
        self.fx.enemy.IsInStasis.return_value=True
        self.assertEqual(120,self.winner()[0])
        self.fx.enemy.IsInStasis.return_value=False
        self.fx.enemy.IsChosen.return_value=True
        self.assertEqual(120,self.winner()[0])
        self.fx.enemy.IsChosen.return_value=False
        self.fx.victim.IsBleedingOut=lambda:True
        self.fx.objects[125]=NS(ObjectID=125,OwnerStateObject=bind.ref(1),
            GetMyTemplateName=lambda:"Stabilize",GetMyTemplate=lambda:self.fx.tpl)
        self.fx.actions.append(NS(AbilityObjectRef=bind.ref(125),bInputTriggered=True,bFreeAim=False,
            AvailableCode="AA_Success",AvailableTargets=UCArray([NS(PrimaryTarget=bind.ref(2),
            AdditionalTargets=UCArray())])))
        self.assertEqual((125,2,400),self.winner())


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT") and os.getenv("APX_GAME_DLC_ROOT"),
                     "requires WOTC SDK and installed TLE configuration")
class InstalledStasisTests(unittest.TestCase):
    """Check that TLE grants the ability declared by the SDK-backed fixture."""

    def test_tle_grants_the_stock_one_ap_stasis(self):
        """Verify the granted template and the native clock, cleanup and payment declarations."""
        classes = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        tle = Path(os.environ["APX_GAME_DLC_ROOT"]) / "TLE" / "Config" / "XComTQL.ini"
        self.assertRegex(tle.read_text(encoding="utf-8-sig"), r'EarnedClassAbilities\[\d+\]="Stasis"')
        factory = (classes / "X2Ability_PsiOperativeAbilitySet.uc").read_text(encoding="utf-8-sig")
        self.assertIn("Templates.AddItem(Stasis());", factory)
        body = function_body(factory, "Stasis")
        for declaration in (
                "ActionPointCost.iNumPoints = 1;", "Template.AbilityToHitCalc = default.DeadEye;",
                "AbilityTargetConditions.AddItem(new class'X2Condition_StasisTarget');",
                "AbilityTargetConditions.AddItem(default.GameplayVisibilityCondition);",
                "RemoveEffects.EffectNamesToRemove.AddItem(class'X2Ability_Viper'.default.BindSustainedEffectName);",
                "StasisEffect.BuildPersistentEffect(1, false, false, false, eGameRule_PlayerTurnBegin);",
                "StasisEffect.bUseSourcePlayerState = true;", "StasisEffect.bRemoveWhenTargetDies = true;",
                "Template.AbilityTargetStyle = default.SingleTargetWithSelf;"):
            self.assertIn(declaration, body)
        self.assertLess(body.index("AddTargetEffect(RemoveEffects)"), body.index("AddTargetEffect(StasisEffect)"))

        effect = (classes / "X2Effect_Stasis.uc").read_text(encoding="utf-8-sig")
        self.assertRegex(effect, r'(?i)DuplicateResponse\s*=\s*eDupe_Refresh')
        self.assertRegex(effect, r'(?i)EffectName\s*=\s*"Stasis"')
        fixture = stock_template()
        cost = (classes / "X2AbilityCost_ActionPoints.uc").read_text(encoding="utf-8-sig")
        self.assertEqual(list(fixture.AbilityCosts[0].AllowedTypes),
                         re.findall(r'AllowedTypes\(\d+\)\s*=\s*"(\w+)"', cost))

    def test_stock_cleanup_inherited_defaults(self):
        """Ground the accepted cleanup fields in the factory, inherited defaults and native name."""
        classes = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        effect = (classes / "X2Effect.uc").read_text(encoding="utf-8-sig")
        removal = (classes / "X2Effect_RemoveEffects.uc").read_text(encoding="utf-8-sig")
        viper = (classes / "X2Ability_Viper.uc").read_text(encoding="utf-8-sig")
        factory = (classes / "X2Ability_PsiOperativeAbilitySet.uc").read_text(encoding="utf-8-sig")
        template = (classes / "X2AbilityTemplate.uc").read_text(encoding="utf-8-sig")
        self.assertRegex(effect, r'(?i)class\s+X2Effect\s+extends\s+Object\b')
        self.assertRegex(removal, r'(?i)class\s+X2Effect_RemoveEffects\s+extends\s+X2Effect\b')
        base_defaults = re.split(r'(?i)\bdefaultproperties\s*\{', effect)[-1]
        removal_defaults = re.split(r'(?i)\bdefaultproperties\s*\{', removal)[-1]
        self.assertRegex(base_defaults, r'(?i)\bbApplyOnHit\s*=\s*true')
        for field in ("bApplyOnMiss", "bAppliesDamage"):
            self.assertRegex(base_defaults, rf'(?i)\b{field}\s*=\s*false')
        self.assertRegex(removal_defaults, r'(?i)\bbCleanse\s*=\s*true')
        for field in ("ApplyChance", "ApplyChanceFn", "MinStatContestResult", "MaxStatContestResult",
                      "TargetConditions", "DamageTypes", "bCheckSource", "EffectNamesToRemove"):
            self.assertNotRegex(base_defaults + removal_defaults, rf'(?im)^\s*{field}\s*(?:[=(])')
        for field in ("bApplyOnHit", "bApplyOnMiss", "bAppliesDamage"):
            self.assertNotRegex(removal_defaults, rf'(?im)^\s*{field}\s*=')
        name = re.search(r'(?i)\bBindSustainedEffectName\s*=\s*"([^"]+)"', viper)[1]
        self.assertEqual([name], stock_template().AbilityTargetEffects[0].EffectNamesToRemove)
        body = function_body(factory, "Stasis")
        self.assertEqual(["RemoveEffects = new class'X2Effect_RemoveEffects';",
                          "RemoveEffects.EffectNamesToRemove.AddItem(class'X2Ability_Viper'.default.BindSustainedEffectName);"],
                         re.findall(r'(?m)^\s*(RemoveEffects(?:\.|\s*=)[^;]+;)', body))
        self.assertIn("SetEffectName(Effect);", function_body(template, "AddTargetEffect"))
        self.assertIn("AbilityTargetEffects.AddItem(Effect);", function_body(template, "AddTargetEffect"))
        self.assertIn("Effect.IsA('X2Effect_Persistent')", function_body(template, "SetEffectName"))

    def test_alien_hunters_hook_appends_both_verified_cleanup_names(self):
        """Run the actual DLC post-template Stasis case and feed its result through the real planner."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"])
        dlc = root / "DLC_2" / "Classes"
        info = (dlc / "X2DownloadableContentInfo_DLC_Day60.uc").read_text(encoding="utf-8-sig")
        helper = (dlc / "X2Helpers_DLC_Day60.uc").read_text(encoding="utf-8-sig")
        archon = (dlc / "X2Ability_DLC_60ArchonKing.uc").read_text(encoding="utf-8-sig")
        king = (dlc / "X2Ability_DLC_Day60ViperKing.uc").read_text(encoding="utf-8-sig")
        self.assertIn("class'X2Helpers_DLC_Day60'.static.OnPostAbilityTemplatesCreated();",
                      function_body(info, "OnPostTemplatesCreated"))
        archon_name = re.search(r'(?i)\bIcarusDropGrabbeeEffect_SustainedName\s*=\s*"([^"]+)"', archon)[1]
        king_name = re.search(r'(?i)\bKingBindSustainedEffectName\s*=\s*"([^"]+)"', king)[1]
        body = function_body(helper, "OnPostAbilityTemplatesCreated")
        self.assertIn("FindAbilityTemplateAllDifficulties(AbilityTemplateName, AbilityTemplates);", body)
        case = body.split("case 'Stasis':", 1)[1].split("case 'Justice':", 1)[0].strip()
        self.assertTrue(case.endswith("break;"))
        case = case[:-len("break;")]
        case = case.replace("class'X2Ability_DLC_60ArchonKing'.default.IcarusDropGrabbeeEffect_SustainedName", "ArchonName")
        case = case.replace("class'X2Ability_DLC_Day60ViperKing'.default.KingBindSustainedEffectName", "KingName")
        run = compile_fragment("patch_native_stasis", "AbilityTemplate", case,
                               dict(ArchonName=archon_name, KingName=king_name,
                                    X2Effect_RemoveEffects=lambda effect: effect if effect.Class == "X2Effect_RemoveEffects" else None))
        fixture = SingleTargetStasisTests()
        fixture.setUp()
        run(fixture.template)
        names = fixture.template.AbilityTargetEffects[0].EffectNamesToRemove
        self.assertEqual(stock_template(alien_hunters=True).AbilityTargetEffects[0].EffectNamesToRemove, names)
        self.assertTrue(fixture.env["IsSupportedStasis"](fixture.template))
        self.assertEqual((126, 10, 30), fixture.winner())
        removal = (root / "XComGame" / "Classes" / "X2Effect_RemoveEffects.uc").read_text(encoding="utf-8-sig")
        self.assertEqual("return EffectNamesToRemove.Find(PersistentEffect.EffectName) != INDEX_NONE;",
                         function_body(removal, "ShouldRemoveEffect").strip())
