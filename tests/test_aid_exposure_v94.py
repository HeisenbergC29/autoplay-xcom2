"""#370. Actual installed pull facts, defensive scoring and squad ordering with native doubles."""
import os
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_aid_timing as aid
import test_pull_control_facts as pull
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / "APX_AidExposure.uc").read_text(encoding="utf-8-sig")
FIELDS = ("Paired,GunValue,Lanes,PullOnly,Defense,PullID,BindID,Bonus,LandingGate,Geometry,Positions,"
          "LastSight,LastLanding,MoverID,RejectedIndex,ComparedMovers,bIncomplete,LastImpact,LastApproach,LastFuture,OrdinaryRisk,"
          "RetreatMoverID,RetreatBefore,RetreatAfter,RetreatBindSource,RetreatDetail")


def adapt(name, body):
    """Bridge class references, struct value copies and initialized UC locals."""
    body = body.replace("new class'APX_AidExposure'", "NewView()")
    body = body.replace("new class'APX_BindImpact'", "NewImpact()")
    body = body.replace("new class'APX_PullApproach'", "NewApproach()")
    body = re.sub(r"class'APX_UnitStats'\.const\.(\w+)", r"Facts['\1']", body)
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
    body = re.sub(r"local array<int> (Candidates, IDs, Followups, Status);",
                  "Candidates=UCArray(); IDs=UCArray(); Followups=UCArray(); Status=UCArray();", body)
    body = body.replace("Lane.EnemyID = Enemy.ObjectID;", "Lane=NS(); Lane.EnemyID = Enemy.ObjectID;")
    defaults = {"CollectPulls": "bOther=false;", "Threatens": "Sight=NS(); bPossible=false;",
                "RiskAt": "Total=0; Worst=0;"}
    defaults["CaptureMovement"] = "Known=UCArray();"
    defaults["MovementRisk"] = "Sample=NS(AbilityID=0,FloorValue=0,BindSource=0,PairCost=0);"
    return "global " + FIELDS + ";" + defaults.get(name, "") + body


def bind_view(view):
    """Run every production exposure method on a single short-lived UC object."""
    env = vars(view)
    for name, params in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{", SOURCE, re.S):
        args = ",".join(part.split()[-1] for part in params.split(",") if part.strip())
        if name == "Capture":
            args += "=None"
        fn = compile_fragment(name, args, adapt(name, function_body(SOURCE, name)), env)
        env[name] = FunctionType(fn.__code__, env, argdefs=fn.__defaults__)
    return view


def scan_support(fx, review=None):
    """Run ChooseAction's complete support branch over the native available target indices."""
    code = function_body(aid.COMBAT.read_text(encoding="utf-8-sig"), "ChooseAction")
    start = code.index("class'APX_AidTiming'.static.ReadContacts(")
    end = code.index("else if (IsSupportedRevival", start)
    body = code[start:end].rstrip()[:-1]
    body = re.sub(r"class'(\w+)'\.static\.", r"\1.", body)
    body = body.replace("Index = BestSupportTarget(", "Index, CandidateScore = BestSupportTarget(")
    body = "CandidateScore=0;" + body
    body = ("Score=-10000; TargetIndex=-1; AidContacts=UCArray(); AidReactions=UCArray();"
            "FollowUpAbilityID=0; FollowUpTargetID=0; RetainedAttackValue=0;" + body
            + "return (TargetIndex,Score);")
    env = dict(vars(fx.t), RangedFocusTargetID=0, CivilianMargin=-1, AidReview=review, HunkerRecorder=None, APX_AidTiming=fx.t, History=fx.h, AbilityName="AidProtocol", Ability=fx.aid,
               Candidate=fx.action, UnitState=fx.source, VisibleEnemies=fx.visible, bRoutineReloadPolicy=False,
               ScoreSupport=fx.t.APX_CombatPlanner.ScoreSupport)
    env["BestSupportTarget"] = bind_selection(env)
    return compile_fragment("ScanSupport", "", body, env)()


def bind_selection(env):
    """Expose the real best support slot and score to both support and native cache scans."""
    selection = function_body(aid.COMBAT.read_text(encoding="utf-8-sig"), "BestSupportTarget")
    selection = selection.replace("for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)",
                                  "for Index in range(Candidate.AvailableTargets.Length)")
    return compile_fragment("BestSupportTarget",
        "UnitState,Candidate,AbilityName,AidContacts,AidExposure,BestValue,AidReview=None",
        "BestID=0;" + aid.expose(selection, "BestValue"), env)


class AidExposureTests(unittest.TestCase):
    """A specialist and a second target compete against a renamed installed chain."""

    def setUp(self):
        """Install the real metadata reader plus explicit positions and one visible enemy."""
        self.fx = aid.AidChoice()
        self.fx.setUp()
        self.facts = pull.PullControlFactsTests()
        self.facts.setUp()
        f = self.fx
        self.t = f.t
        f.enemy.ObjectID = 21
        f.enemy.TileLocation = 6
        f.enemy.Abilities = self.facts.fixture.enemy.Abilities
        f.objects[21] = f.enemy
        f.visible[:] = [aid.ref(21)]
        f.exposed.update({0: 25, 1: 2, 10: 25, 11: 2, 20: 25})
        f.sight = {0, 10, 11, 20, 30}
        for target in (f.source, f.mover, f.other):
            target.UnitSize = 1
            target.IsAlien = Mock(return_value=False)
            target.IsRobotic = Mock(return_value=False)
            target.IsInStasis = Mock(return_value=False)
            target.IsImpaired = Mock(return_value=False)
        self.t.XWORLD.GetPositionFromTileCoordinates = lambda t: 96*t
        self.t.APX_AidExposure = self.view()
        self.opener = pull.pull_template("RenamedPull", "RenamedHold")
        self.effect = self.opener.AbilityTargetEffects[0]
        self.effect.bApplyOnMiss = False
        self.effect.ApplyChance = 0
        self.effect.ApplyChanceFn = None
        self.install(101, self.opener, f.aim)
        self.hold = pull.bind_template("RenamedHold")
        self.install(102, self.hold, NS(Class="X2AbilityToHitCalc_DeadEye"))

    def install(self, number, template, aim):
        """Share the same loaded template between the timing and unit statistics fixtures."""
        template.AbilityToHitCalc = aim
        template.bIsPassive = False
        template.Hostility = "offensive"
        self.fx.objects[number] = self.facts.install(number, template)

    def read(self, history, index, observer, enemy, *arrays):
        """Translate native history signatures, keeping identities, facts and epoch intact."""
        self.assertIs(self.fx.h, history)
        self.assertEqual(self.fx.h.GetCurrentHistoryIndex(), index)
        stored = self.facts.fixture.history
        stored.index = index
        return self.facts.uc["ReadUnitPullFacts"](stored, index, observer, enemy, *arrays)

    def clear_geometry(self):
        """Keep older scalar-tile fixtures on an open landing with the original line and range."""
        def line(enemy, soldier, tile, low, high):
            """Supply the scalar fixture's distance and clear sight for legacy Aid-only tests."""
            distance = abs(tile - enemy.TileLocation) * 96
            return "current" if low <= distance <= high and tile in self.fx.sight else "blocked"

        return NS(Open=lambda _:NS(PullLine=line, Landing=lambda *args:
                  "bind_possible" if args[-1] >= 96 else "pull_only"), CanDisplace=lambda _:True)

    def view(self):
        """Construct a separate bounded UC exposure instance for every scan."""
        def fallback():
            """Model absent damage data in legacy fixtures. v149 injects a loaded effect and preview."""
            return NS(Factor=lambda *_:1, Detail="hit_unknown")

        def unavailable():
            """Pre-v150 doubles lack enemy action and path inputs."""
            plan = NS(Evaluate=lambda *_:"not_checked",Detail="source_unknown,0,-1,0,-1,-1,-1")
            plan.Initialize = lambda enemy,geo:setattr(plan,"EnemyID",enemy.ObjectID)
            return plan

        return bind_view(NS(X2Ability_Viper=NS(BindSustainedEffectName="BindSustainedEffect"),
            X2Effect_ViperBindSustained=lambda effect: effect, Approaches=UCArray(),NewApproach=getattr(self,"new_approach",unavailable),
            Paired=None,APX_PairedControl=NS(Capture=lambda *_:None), NewImpact=getattr(self,"new_impact",fallback), Positions=UCArray(), ComparedMovers=UCArray(), RetreatMoverID=0, MoverID=0, int=int,
            APX_PullGeometry=getattr(self, "geometry", None) or self.clear_geometry(), NS=NS, UCArray=UCArray, Lanes=UCArray(), PullOnly=UCArray(), Defense=0,
            PullID=0, BindID=0, Bonus=0, DecisionIndex=0, NewView=self.view, INDEX_NONE=-1, XCOMHISTORY=self.fx.h,
            XWORLD=self.t.XWORLD, XComGameState_Unit=lambda x:x, XComGameState_Ability=lambda x:x,
            APX_AidTiming=self.t, APX_UnitStats=NS(ReadUnitPullFacts=self.read), Facts=self.facts.uc,
            APX_CombatPlanner=self.t.APX_CombatPlanner, APX_MissionPlanner=self.t.APX_MissionPlanner,
            NativeClasses=self.facts.uc["NativeClasses"], VSize=abs, FMax=max, FClamp=lambda x,l,h:max(l,min(x,h)),
            X2AbilityTemplateManager=NS(BoundName="Bind"), X2Ability_CarryUnit=NS(CarryUnitEffectName="CarryUnit"),
            X2Effect_PersistentVoidConduit=NS(EffectName="VoidConduit")))

    def capture(self):
        """Use the production visibility and aim filters before reading installed rows."""
        f = self.fx
        self.t.ReadContacts(f.source, f.visible, self.t.Contacts, self.t.PossibleReactions)
        return self.t.APX_AidExposure.Capture(f.source, f.aid, self.t.Contacts)

    def test_numeric_defense_and_loaded_chain(self):
        """Only a successful on-hit chain gets the higher, capped loss-of-control estimate."""
        f = self.fx
        self.assertEqual(30, self.t.InstalledDefense(f.aid))
        self.assertTrue(self.t.CanCompare(f.source, f.aid))
        self.assertEqual(1, self.t.AimMode(self.opener))
        self.assertEqual(0, self.t.AimMode(self.hold))
        v = self.capture()
        self.assertEqual([21], v.PullOnly)
        self.assertEqual((288, 1152, 101, 102), (v.Lanes[0].Minimum, v.Lanes[0].Maximum,
                                               v.Lanes[0].AbilityID, v.Lanes[0].BindID))
        self.assertAlmostEqual(10.8, v.ControlValue(30, True))
        self.assertAlmostEqual(3.6, v.ControlValue(30, False))
        self.assertEqual(0, v.ControlValue(-1, True))
        self.assertEqual(14.4, v.ControlValue(80, True))
        self.assertAlmostEqual(35, v.RiskAt(f.source, 0, f.visible))
        self.assertEqual((101, 102, 10.8), (v.PullID, v.BindID, v.Bonus))

    def test_native_scan_and_redirect_to_self_in_either_order(self):
        """A threatened caster with a possible escape still competes for the actual cast."""
        f = self.fx
        f.mover.TileLocation = 20
        self.install(103, pull.template("AlternateShot"), f.aim)
        f.action.AvailableTargets.append(NS(PrimaryTarget=aid.ref(11)))
        self.t.RememberMove(f.source, UCArray([0, 1]), 21, "possible")
        for index in (1, 0):
            with self.subTest(index=index):
                selected, score = scan_support(f)
                self.assertEqual(index, selected)
                self.assertAlmostEqual(16 + .4*35 + 10.8, score)
                f.action.AvailableTargets.reverse()
        f.source.ActionPoints.pop()
        moved, actor, index, value, path, _ = f.choose(remember=False, score=30)
        self.assertEqual((False, f.source, 1, []), (moved, actor, index, path))
        self.assertAlmostEqual(40.8, value)
        self.assertEqual("current_pull_exposure", self.t.OtherBasis)
        self.assertIn("other_pull=101 other_bind=102", f.records[-1][1])
        self.assertIn("route_estimate=False", f.records[-1][1])
        self.assertEqual(0, f.source.TileLocation)
        self.assertEqual(["standard"], f.source.ActionPoints)

    def test_equal_benefit_uses_stable_id_and_filters_illegal_targets(self):
        """Raw ties are stable across native index order and a stale target is ignored."""
        f = self.fx
        f.action.AvailableTargets.append(NS(PrimaryTarget=aid.ref(11)))
        f.action.AvailableTargets.append(NS(PrimaryTarget=aid.ref(404)))
        for index in (1, 0):
            self.assertEqual(index, scan_support(f)[0])
            f.action.AvailableTargets[:2] = reversed(f.action.AvailableTargets[:2])
        f.source.IsUnitAffectedByEffectName = lambda name: name == "AidProtocol"
        self.assertEqual(0, scan_support(f)[0])
        f.action.AvailableTargets.clear()
        self.assertEqual(-1, scan_support(f)[0])

    def test_followup_cap_cannot_mask_a_better_defense_target(self):
        """Two support scores above 40 can tie after the common retained attack is added."""
        f = self.fx
        f.aid.GetSourceWeapon = lambda: None
        f.mover.TileLocation = 20
        f.mover.hp = 6
        f.exposed.update({0: 60, 20: 60})
        f.action.AvailableTargets.append(NS(PrimaryTarget=aid.ref(11)))
        self.install(103, pull.template("OtherShot"), f.aim)
        sequence = aid.load_uc_function(CLASSES / "APX_ActionEconomy.uc", "PreparationSequenceScore")
        self.assertEqual(sequence(42, 41), sequence(43.2, 41))
        for index in (1, 0):
            economy = self.t.APX_ActionEconomy
            economy.GetRetainedAttack = lambda *_:(True,77,21,41)
            economy.ScoreWithRetainedAttack = Mock(side_effect=lambda s, a, value, *_: sequence(value, 41))
            winner, score = scan_support(f)
            self.assertEqual((index, 61), (winner, score))
            economy.ScoreWithRetainedAttack.assert_called_once()
            self.assertAlmostEqual(43.2, economy.ScoreWithRetainedAttack.call_args.args[2])
            f.action.AvailableTargets.reverse()
        self.assertEqual((False, f.source, 0), f.choose(f.source, score=61)[:3])
        self.assertEqual("preserve_attack", self.t.Reason)

    def test_route_then_new_scan_uses_only_committed_location(self):
        """A proposed move neither teleports the traveler nor spends the defensive cast."""
        f = self.fx
        f.offer_other()
        self.install(103, pull.template("OtherShot"), f.aim)
        self.assertEqual(0, scan_support(f)[0])
        f.sight.remove(11)
        result = f.choose(score=40.8)
        self.assertEqual((True, f.mover, 0, 26, [10, 30, 11], "route"), result)
        self.assertEqual(10, f.mover.TileLocation)
        self.assertEqual((10.8, 0), (self.t.OriginControl, self.t.EndControl))
        self.assertIn("origin_pull=101 origin_bind=102", f.records[-1][1])
        self.assertIn("future_order=unverified", f.records[-1][1])
        self.assertEqual(0, scan_support(f)[0])
        f.h.add(None)
        f.mover.TileLocation = 11
        self.assertEqual((1, 30), scan_support(f))
        self.assertFalse(f.choose(remember=False)[0])

    def test_visible_reaction_preserves_protection_during_escape(self):
        """A witnessed arm on a separate aimed ability protects the traveler en route."""
        f = self.fx
        f.arm()
        f.h.frames[2].GetContext().InputContext.SourceObject.ObjectID = 21
        self.install(103, pull.template("Reaction"), f.aim)
        self.opener.AbilityToHitCalc = NS(Class="X2AbilityToHitCalc_StandardAim",
            bGuaranteedHit=False, bIndirectFire=False, bMultiTargetOnly=False, bReactionFire=False)
        f.offer_other()
        f.sight.remove(11)
        self.assertEqual((False, f.source, 0), f.choose(score=40.8)[:3])
        self.assertEqual(("observed_arm", "protect_transit"), (self.t.Reaction, self.t.Reason))
        self.assertGreater(self.t.TransitRisk, 0)

    def test_range_and_visibility_per_recipient_without_stale_control(self):
        """Both nominal world-unit bounds are inclusive and LOS is required for the premium."""
        f = self.fx
        v = self.capture()
        for tile, reachable in ((8, False), (9, True), (18, True), (19, False)):
            f.sight.add(tile)
            self.assertEqual(reachable, v.Threatens(f.enemy, f.source, tile))
        f.sight.remove(0)
        self.assertEqual(0, v.RiskAt(f.source, 0, f.visible))
        self.assertEqual((0, 0, 0), (v.Bonus, v.PullID, v.BindID))
        self.assertEqual(0, v.RiskAt(f.other, 20, f.visible))
        self.install(103, pull.template("OrdinaryAttack"), f.aim)
        mixed = self.capture()
        self.assertEqual([], mixed.PullOnly)
        self.assertEqual(35, mixed.RiskAt(f.other, 20, f.visible))
        self.assertEqual(0, mixed.Bonus)
        f.enemy.bRemovedFromPlay = True
        self.assertEqual(0, mixed.RiskAt(f.mover, 10, f.visible))
        self.assertEqual(0, mixed.Bonus)

    def test_renamed_link_missing_or_changed_and_no_double_count(self):
        """Follow actual installed references, never credit two variants as two lost turns."""
        f = self.fx
        self.hold.AbilityTargetEffects[0].m_aStatChanges[0].StatAmount = 1.0
        v = self.capture()
        self.assertTrue(v.Threatens(f.enemy, f.source, 0))
        self.assertEqual((101, 0, 3.6), (v.PullID, v.BindID, v.Bonus))
        self.hold.AbilityTargetEffects[0].m_aStatChanges[0].StatAmount = 0
        self.install(103, pull.pull_template("AnotherPull", "RenamedHold", target=[
            pull.pull_effect(bApplyOnMiss=False, ApplyChanceFn=None, ApplyChance=0), pull.immediate("RenamedHold")]), f.aim)
        v = self.capture()
        self.assertEqual([101, 103], [lane.AbilityID for lane in v.Lanes])
        self.assertTrue(v.Threatens(f.enemy, f.source, 0))
        self.assertEqual((101, 102, 10.8), (v.PullID, v.BindID, v.Bonus))

    def test_mask_and_on_miss_mechanics(self):
        """A protected target type or a miss-independent effect must not earn control credit."""
        f = self.fx
        v = self.capture()
        f.source.IsRobotic.return_value = True
        self.assertFalse(v.AllowsTarget(f.source, v.Lanes[0].TargetMask))
        self.assertTrue(v.AllowsTarget(f.source, 0))
        f.source.IsRobotic.return_value = False
        for effect in ("Bind", "CarryUnit", "VoidConduit"):
            f.source.IsUnitAffectedByEffectName = lambda name: name == effect
            self.assertFalse(v.AllowsTarget(f.source, v.Lanes[0].TargetMask))
        self.assertTrue(v.HitDependentPull(self.opener))
        for field, value in (("bApplyOnMiss", True), ("bApplyOnHit", False),
                             ("ApplyChance", 30), ("ApplyChanceFn", Mock(side_effect=AssertionError))):
            old = getattr(self.effect, field)
            setattr(self.effect, field, value)
            self.assertFalse(v.HitDependentPull(self.opener))
            self.assertIsNone(self.capture())
            setattr(self.effect, field, old)

    def test_defense_bypass_and_incomplete_rows(self):
        """No premium for guaranteed hits, uncertain conditions or unsupported buff durations."""
        f = self.fx
        for field in ("bGuaranteedHit", "bIndirectFire", "bMultiTargetOnly"):
            setattr(f.aim, field, True)
            self.assertIsNone(self.capture())
            self.assertEqual(-1, scan_support(f)[0])
            setattr(f.aim, field, False)
        self.opener.AbilityToHitCalc = NS(Class="X2AbilityToHitCalc_DeadEye")
        self.assertIsNone(self.capture())
        self.opener.AbilityToHitCalc = f.aim
        f.effect.iNumTurns = 2
        self.assertEqual(0, self.t.InstalledDefense(f.aid))
        self.assertIsNone(self.capture())
        f.effect.iNumTurns = 1
        self.opener.AbilityTargetConditions.append(pull.effect("CustomPredicate"))
        self.assertIsNone(self.capture())

    def test_work_bounds_and_ownership(self):
        """Oversized lists, invalid rows, unauthorised subjects and stale references fail closed."""
        f = self.fx
        v = self.view()
        self.assertFalse(v.Supported(-1, UCArray(), UCArray()))
        self.assertFalse(v.Supported(0, UCArray(), UCArray([1]*17)))
        self.assertIsNone(v.Capture(f.source, f.aid, UCArray(f.visible*17)))
        v.Lanes[:] = [NS()] * 32
        self.assertFalse(v.AddEnemy(f.source, f.enemy, 2))
        self.facts.fixture.allowed.clear()
        self.assertIsNone(self.capture())
        f.objects[101].OwnerStateObject.ObjectID = 42
        candidates = UCArray()
        self.assertFalse(v.CollectPulls(f.enemy, candidates))
        self.assertEqual([], candidates)
        f.enemy.Abilities[:] = [aid.ref(101)] * 129
        self.assertFalse(v.CollectPulls(f.enemy, candidates))
        self.assertEqual([], candidates)

    def test_hazard_and_lost_native_target_veto_redirection(self):
        """Do not transfer protection to a now-invalid recipient after comparison."""
        f = self.fx
        f.mover.TileLocation = 20
        f.action.AvailableTargets.append(NS(PrimaryTarget=aid.ref(11)))
        f.allowed.remove(1)
        self.assertEqual((False, f.source, 0), f.choose(remember=False)[:3])
        self.assertEqual("recheck_failed", self.t.Reason)
        f.allowed.add(1)
        f.action.AvailableTargets[1].PrimaryTarget = aid.ref(13)
        f.other.TileLocation = 10
        f.hazard.add(13)
        self.assertEqual((False, f.source, 0), f.choose(remember=False)[:3])
        self.assertEqual("recheck_failed", self.t.Reason)

    def test_base_defense_and_zero_bonus_gremlin(self):
        """Base defense alone changes the ordinal value without predicting an actual hit."""
        self.fx.aid.GetSourceWeapon = lambda: None
        self.assertEqual(20, self.t.InstalledDefense(self.fx.aid))
        v = self.capture()
        self.assertTrue(v.Threatens(self.fx.enemy, self.fx.source, 0))
        self.assertAlmostEqual(7.2, v.Bonus)

    def test_self_cast_only_when_offered_and_still_affordable(self):
        """One point can fund the native cast, never a self move followed by that cast."""
        f = self.fx
        f.mover.TileLocation = 20
        self.assertEqual(-1, scan_support(f)[0])
        f.action.AvailableTargets.append(NS(PrimaryTarget=aid.ref(11)))
        f.source.ActionPoints.pop()
        self.assertEqual(1, scan_support(f)[0])
        f.action.AvailableTargets.reverse()
        self.assertEqual((False, f.source, 0), f.choose(f.source, score=40.8)[:3])
        self.assertEqual("no_move_order", self.t.Reaction)
        self.assertFalse(self.t.bRouteCompared)
        self.assertGreater(self.t.OriginControl, 0)
        f.source.ActionPoints.clear()
        self.assertFalse(self.t.CanCompare(f.source, f.aid))

    def test_no_premium_on_missing_link_or_outside_changed_range(self):
        """Keep displacement alone when the referenced ability is absent, respecting mod distances."""
        f = self.fx
        self.opener.AbilityTargetEffects[1].AbilityName = "NotInstalled"
        self.opener.AbilityTargetConditions[0].WithinRange = 480
        v = self.capture()
        self.assertFalse(v.Threatens(f.enemy, f.source, 0))
        self.assertTrue(v.Threatens(f.enemy, f.mover, 10))
        self.assertEqual((101, 0, 3.6), (v.PullID, v.BindID, v.Bonus))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class AidSDKTests(unittest.TestCase):
    """Check stock contracts without copying private game or SDK source to the repository."""

    @staticmethod
    def read(name):
        """Return a single private SDK class for local contract checks."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        return (root / (name + ".uc")).read_text(encoding="latin1")

    def test_own_defense_and_pull_roll(self):
        """StandardAim uses target defense and Aid Protocol can protect its own source."""
        cast = function_body(self.read("X2Ability_SpecialistAbilitySet"), "AidProtocol")
        self.assertIn("default.SingleTargetWithSelf", cast)
        self.assertIn("ActionPointCost.iNumPoints = 1", cast)
        self.assertIn("ActionPointCost.bConsumeAllPoints = false", cast)
        bonus = function_body(self.read("X2Effect_AidProtocol"), "OnEffectAdded")
        for token in ("eStat_Defense", "default.BASE_DEFENSE", "GremlinTemplate.AidProtocolBonus"):
            self.assertIn(token, bonus)
        self.assertIn("AddModifier(-TargetState.GetCurrentStat(eStat_Defense)",
                      self.read("X2AbilityToHitCalc_StandardAim"))
        opener = function_body(self.read("X2Ability_Viper"), "CreateGetOverHereAbility")
        for token in ("X2AbilityToHitCalc_StandardAim", "X2Effect_GetOverHere", "GET_OVER_HERE_MIN_RANGE",
                      "GET_OVER_HERE_MAX_RANGE", "X2Effect_ImmediateAbilityActivation",
                      "BindAbilityEffect.AbilityName = default.BindAbilityName", "GOHBindActionPoint"):
            self.assertIn(token, opener)

    def test_bind_is_conditional_and_restricts_actions(self):
        """A neighbor landing is conditional and the subsequent roll bypasses defense."""
        landed = function_body(self.read("X2Effect_GetOverHere"), "OnEffectAdded")
        self.assertIn("HasBindableNeighborTile(", landed)
        self.assertIn("!RequireVisibleTile", landed)
        hold = function_body(self.read("X2Ability_Viper"), "CreateBindAbility")
        for token in ("X2AbilityToHitCalc_DeadEye", "GOHBindActionPoint", "X2Effect_ViperBindSustained",
                      "CreateBoundStatusEffect", "default.BIND_RANGE"):
            self.assertIn(token, hold)
        self.assertIn("ImmobilizedValueName", function_body(self.read("X2StatusEffects"), "BoundEffectAdded"))
        template = self.read("X2AbilityTemplate")
        self.assertIn("GetShooterEffectExclusions(", function_body(template, "AddShooterEffectExclusions"))
        self.assertIn("default.BoundName", function_body(template, "GetShooterEffectExclusions"))


@unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT"), "requires private game config")
class AidConfigTests(unittest.TestCase):
    """Match the controlled test defaults to the supplied game baseline only."""

    def test_reference_values_are_configured_not_embedded_in_planner(self):
        """Confirm the units, defense and nominal range used for the integration scenario."""
        root = Path(os.environ["APX_GAME_CONFIG_ROOT"])
        skills = (root / "DefaultGameData_SoldierSkills.ini").read_text(encoding="latin1")
        core = (root / "DefaultGameCore.ini").read_text(encoding="latin1")
        for key, value in (("GET_OVER_HERE_MIN_RANGE", 288), ("GET_OVER_HERE_MAX_RANGE", 1152),
                           ("BIND_RANGE", 96), ("BASE_DEFENSE", 20)):
            self.assertRegex(skills, rf"(?mi)^{key}\s*=\s*{value}\b")
        self.assertRegex(core, r"(?mi)^BOUND_MOBILITY_ADJUST\s*=\s*0\b")
        self.assertNotRegex(SOURCE, r"\b(?:288|1152)\b|'(?:GetOverHere|Bind|Viper)'")
