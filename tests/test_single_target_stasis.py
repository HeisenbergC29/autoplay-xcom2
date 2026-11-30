"""#172: execute real Stasis recognition, target qualification and action ranking.

Stock native cache, effect immunity, current exposure and shot previews are
explicit doubles. This is not a WOTC build or effect execution.
"""
import re
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

import test_bind_release_attack as bind
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function


def stock_effect(cls, **fields):
    """Provide explicit stock-shaped effect facts, never effect execution."""
    return bind.effect_template(cls, bApplyOnMiss=False, TargetConditions=UCArray(),
                                DamageTypes=UCArray(), **fields)


def stock_template():
    """Construct the supported SDK declaration, independent of ability identity."""
    removal = stock_effect("X2Effect_RemoveEffects", bCheckSource=False, bCleanse=True,
                           EffectNamesToRemove=UCArray(["BindSustained"]))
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
                  bAddWeaponTypicalCost=False, AllowedTypes=UCArray(["standard"]))]),
              AbilityTargetConditions=UCArray([NS(Class="X2Condition_StasisTarget"),
                  NS(Class="X2Condition_Visibility", bRequireGameplayVisible=True,
                     bRequireBasicVisibility=True)]),
              AbilityTriggers=UCArray([NS(Class="X2AbilityTrigger_PlayerInput")]),
              AbilityToHitCalc=NS(Class="X2AbilityToHitCalc_DeadEye"),
              AbilityTargetStyle=NS(Class="X2AbilityTarget_Single",
                  bAllowInteractiveObjects=False, bAllowDestructibleObjects=False),
              TargetingMethod=None)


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
                        BindSustainedName="BindSustained", StasisName="Stasis",
                        SupportAbilities=UCArray(), float=float)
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
        for name, args in (("IsPlainStasisEffect","Effect"),
                           ("IsSupportedStasis","Template"),
                           ("ScoreStasisTarget","SourceUnit,Ability,Target,TargetUnit,VisibleEnemies")):
            self.env[name] = self.compile(name,args,function_body(self.source,name))
        self.env["KeepOrdinaryAction"] = self.compile("KeepOrdinaryAction",
            "Candidate,CandidateTarget,CandidateScore,OrdinaryAction,OrdinaryTarget,OrdinaryScore",
            function_body(self.source,"KeepOrdinaryAction")+
            "return (OrdinaryAction,OrdinaryTarget,OrdinaryScore);")
        self.env["GetActionReason"] = self.compile("GetActionReason", "UnitState,AbilityName",
            function_body(self.source,"GetActionReason"))

    def compile(self, name, args, body):
        """Translate native constants/casts and known loop/out boundaries only."""
        body = body.replace("class'X2Ability_Viper'.default.BindSustainedEffectName","BindSustainedName")
        body = body.replace("class'X2Effect_Stasis'.default.EffectName","StasisName")
        for cls in ("APX_MissionPlanner","APX_ActionEconomy","APX_RevealedFocus",
                    "APX_BerserkerFocus","APX_MedicalApproach"):
            alias = {"APX_MissionPlanner":"Mission","APX_ActionEconomy":"Economy",
                     "APX_RevealedFocus":"Focus","APX_BerserkerFocus":"Focus",
                     "APX_MedicalApproach":"Medical"}[cls]
            body = body.replace("class'"+cls+"'.static.",alias+".")
        body = re.sub(r"class'(X2\w+|XComGameState_Effect)'",r"'\1'",body)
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
        scan = scan.replace("if (!HasRequiredMeleePath(UnitState, TargetUnit, AbilityTemplate,\n                        VisibleEnemies, MeleePenalty, AttackTile))",
                            "bPath,MeleePenalty,AttackTile = HasRequiredMeleePath(UnitState,TargetUnit,AbilityTemplate,VisibleEnemies); if (!bPath)")
        scan = scan.replace("CandidateScore = class'APX_ActionEconomy'.static.ScoreWithRetainedAttack(",
                            "CandidateScore, FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue = Economy.ScoreWithRetainedAttack(")
        scan = re.sub(r"KeepOrdinaryAction\((.*?)\);",
                      r"OrdinaryAction, OrdinaryTarget, OrdinaryScore = KeepOrdinaryAction(\1);",
                      scan, flags=re.S)
        run = self.compile("ChooseStasisFixture",
            "UnitState,bRoutineReloadPolicy=False,bSquadOverwatchSafe=True,bRecentContact=False,"
            "BerserkerFocusTargetID=0,bBerserkerOpeningContact=False,RangedFocusTargetID=0,"
            "bNativeBerserkerStrikeOnly=False",
            ("FollowUpAbilityID = 0; FollowUpTargetID = 0; RetainedAttackValue = 0;"+prefix+scan+
             "} return (bFound,Action,TargetIndex,Score,OrdinaryAction,OrdinaryTarget,OrdinaryScore);").replace(
                "return false;","return (false,Action,TargetIndex,Score,OrdinaryAction,OrdinaryTarget,OrdinaryScore);"))
        return run(self.fx.attacker,routine)

    def score(self):
        """Call actual target scorer for the currently supplied legal native target."""
        return self.env["ScoreStasisTarget"](self.fx.attacker,self.ability,self.target,
                                            self.fx.objects[self.target.PrimaryTarget.ObjectID],self.fx.visible)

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
