"""#490, #548 and #550. Exercise actual UC qualification, comparison and controller fragments.
Native caches, committed results, action submission and mission priorities are doubles.
"""
from decision_flow import decision_flow
from types import FunctionType, SimpleNamespace as NS
import re
import unittest
from unittest.mock import Mock, patch

import test_shot_offers as shots
import test_routine_overwatch_evidence as recording
from test_mission_log import LOG
import test_target_alternative_v95 as evidence
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / "APX_FireOrder.uc").read_text()
CONTROLLER = evidence.CONTROLLER
MAIN = decision_flow(CONTROLLER)


def section(first, after):
    """Select one production fragment using its surrounding call or branch."""
    start = MAIN.index(first)
    return MAIN[start:MAIN.index(after, start)]


def method(obj, name, args, body, fields=""):
    """Bind all translated methods of one UC object to the same mutable fields."""
    env = vars(obj)
    prefix = "global " + fields + ";" if fields else ""
    fn = compile_fragment(name, args, prefix + body, env)
    env[name] = FunctionType(fn.__code__, env)


def adapt_order(name, body):
    """Supply zeroed locals and map scalar out arguments to tuples, preserving branches."""
    body = body.replace("local QualifiedShot Row;", "Row=New();")
    body = body.replace("local GameRulesCache_Unit Cache;", "Cache=New();")
    body = body.replace("new(self) class'APX_ShotOffers'", "NewOffers()")
    body = re.sub(r"class'(\w+)'\.static\.", r"\1.", body)
    body = re.sub(r"for \(Index = 0; Index < ([\w.]+).Length; \+\+Index\)", r"for Index in range(\1.Length)", body)
    body = body.replace("APX_CombatPlanner.GetKnownSourceBenefits(First, Enemy, Released, Linked);",
                        "Released,Linked=APX_CombatPlanner.GetKnownSourceBenefits(First,Enemy,0,0);")
    if name == "Qualify":
        body = body.replace("Row.Value = Review.DirectValue", "Row.Value,LinkBlock = Review.DirectValue")
    if name in ("ReadNetScore", "Outcome"):
        body = "KillX=0; KillY=0; Loss=0; Risk=0; Score=0;" + body
        body = re.sub(r"(?:if \(!|return )Offers.ReadPlan\((.*?)\)(?:\)|;)",
                      r"ok,KillX,KillY,Loss,Risk,Score=Offers.ReadPlan(\1);" +
                      ("if (!ok)" if name == "Outcome" else "return (ok,Score);"), body, flags=re.S)
    if name == "SelectRow":
        body = body.replace("if (!Offers.Recommend(SoldierID, AbilityID, TargetID, Lead))",
                            "ok,SoldierID,AbilityID,TargetID,Lead=Offers.Recommend(0,0,0,Lead); if (!ok)")
        body = body.replace("if (ProposedRow < 0 || !ReadNetScore(ProposedRow, ProposedScore) || !ReadNetScore(BaseRow, BaseScore))",
                            "ok,ProposedScore=ReadNetScore(ProposedRow,0); known,BaseScore=ReadNetScore(BaseRow,0);"
                            "if (ProposedRow < 0 || !ok || !known)")
    return body


def new_order(case):
    """Compile the real order class with the 9G/H suite's installed shot readers."""
    obj = NS(UCArray=UCArray, New=NS, Abs=abs, NewOffers=lambda: case.offers, string=str,
             Left=lambda value, length: value[:length], FirstOffer="", SecondOffer="", LinkBlock="",
             EntryReason="", TargetCount=0, bVerifiedReply=False,
             XCOMHISTORY=case.world.history, TACTICALRULES=case.world.rules,
             XComGameState_Ability=lambda value: value, XComGameState_Unit=lambda value: value,
             APX_ShotOffers=case.offers, APX_CombatPlanner=case.combat, APX_MissionPlanner=case.mission,
             eInterruptionStatus_None=0, eInterruptionStatus_Resume=2, First=None, Second=None,
             Previous=None, PartnerID=0, BeforeIndex=0, ActorCount=0, Winners=0, XID=0, YID=0, Rows=UCArray(),
             bIncomplete=False, bCompared=False, FirstRifle=0, SecondRifle=0, Lead=0, Gain=0, Gate="", ChosenUnit=None)
    fields = ",".join(re.findall(r"\b\w+\b", ",".join(re.findall(
        r"^var (?:private )?[\w<>]+ ([^;]+);", SOURCE, re.M))))
    for name, args in re.findall(r"\bfunction\s+(?:\w+ )?(\w+)\(([^)]*)\)\s*\{", SOURCE):
        params = ",".join(arg.split()[-1] for arg in args.split(",") if arg)
        method(obj, name, params, adapt_order(name, function_body(SOURCE, name)), fields)
    return obj


def controller(case):
    """Bind real controller gates and the selection through the native submission boundary."""
    d = NS(XCOMHISTORY=case.world.history, TACTICALRULES=case.world.rules, INDEX_NONE=-1,
           bEnabled=True, WorldInfo=NS(Pauser=None), DetonationCaptureHistory=case.world.history,
           FireContext=None, RejectedFireFrame=None, OwnedActionContext=None, NewOrder=lambda: new_order(case),
           HasAmbushStationaryHazard=Mock(return_value=False), bSquadOverwatchSafe=True, ActionUses=UCArray(),
           Max=max, MaxSameActionPerTurn=1, XComGameState_Ability=lambda value: value, FMax=max, DecisionInterval=.1,
           PlayerRef=shots.ref(9), bMove=False, bArea=False, bAnyReadyObjective=False, bSquadUrgentHealAvailable=False,
           CivilianMargin=-1, bPatrolActive=False, PatrolAmbushPlanner=NS(HasActiveStaging=lambda: False),
           bFocusedGoal=False, bNativeStrikeOnly=False, DetonationDecisionHistory=-1, bRangedFocusGoal=False,
           RangedTargetID=0, BestLocations=UCArray(), StopWithStatus=Mock(), StatusRejected=7,
           Submit=Mock(side_effect=case.accept), MissionRecorder=Mock())
    d.self = d
    for name, params in (("CanUseAction", "UnitState,Action,TargetIndex"), ("IsCurrentAidDecision", "HistoryIndex"),
                         ("CurrentFireDecision", "HistoryIndex,PlayerID"), ("BeginFireOrder", "bVisible,Count"),
                         ("RememberOpening", "Order,Submitted,SelectedID,HistoryIndex")):
        body = function_body(CONTROLLER, name)
        body = body.replace("new(self) class'APX_FireOrder'", "NewOrder()").replace("local APX_FireOrder Order;", "Order=none;")
        body = body.replace("for (Index = 0; Index < ActionUses.Length; ++Index)", "for Index in range(ActionUses.Length)")
        body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
        method(d, name, params, body, "FireContext,FirePartner,FireHistory")
    count = section("if (FireOrder != none)\n            FireOrder.CountActor", "UnitOverwatchPosition.UnitID")
    capture = section("if (FireOrder != none)\n                FireOrder.Capture", "Ability = XComGameState_Ability")
    method(d, "Scan", "UnitState,Candidate,TargetIndex", count + capture)
    decide = section("if (FireOrder != none && !bMove && !bArea)", "if (!bMove)")
    decide = decide.replace("(bRangedFocusGoal ? RangedTargetID : 0)", "(0,RangedTargetID)[bRangedFocusGoal]")
    guard = section("if (FireOrder != none && !bArea", "OwnedAbilityID = BestAction.")
    send = section("SubmittedContext = class'XComGameStateContext_Ability'", "if (bCaptureRoutineArm)")
    send = send.replace("class'XComGameStateContext_Ability'.static.ActivateAbility_ReturnContext", "Submit")
    result = section('if (!bSuccess)\n    {\n        StopWithStatus("Engine rejected', "if (bMove || bContactReactionSelected)")
    method(d, "Decide", "BestUnit,BestAction,BestTargetIndex,BestScore",
           "bGrappling=false;bPreparingRun=false;" + decide + guard + send + result +
           "return (BestUnit.ObjectID,BestAction.AbilityObjectRef.ObjectID,"
           "BestAction.AvailableTargets[BestTargetIndex].PrimaryTarget.ObjectID,BestTargetIndex,BestScore);",
           "OwnedActionContext,RejectedFireFrame")
    return d


class FireOrderTests(unittest.TestCase):
    """One local two-rifle scene per test. Do not rediscover inherited matrix tests."""

    @classmethod
    def setUpClass(cls):
        """Install the actual 9B–H readers once for the module."""
        shots.ShotOffersTests.setUpClass()
        cls.fx = shots.attacks.BindReleaseTests()
        cls.fx.setUp()

    def setUp(self):
        """Create fresh world observations and controlled priority signals."""
        self.o = o = shots.ShotOffersTests()
        self.addCleanup(o.doCleanups)
        o.setUp()
        self.s = o.s
        self.combat = NS(ReadBindReleaseThreshold=Mock(return_value=0), GetKnownSourceBenefits=Mock(return_value=(0, 0)))
        self.mission = NS(ShouldEvacuate=Mock(return_value=False), HasActiveMissionDeadline=Mock(return_value=False),
                          HasBleedingSquadmate=Mock(return_value=False))
        self.offers, self.world = o.offers, o.world
        o.cover.update({(12, 1): 2, (12, 2): 2, (11, 2): 1})
        self.d = controller(self)

    def accept(self, action, slot, locations):
        """Return a native context only. A later test step commits the result."""
        self.assertEqual([], locations)
        self.assertIn(slot, range(len(action.AvailableTargets)))
        ability = self.s.objects[action.AbilityObjectRef.ObjectID]
        return NS(AssociatedState=None, InterruptionStatus=0,
                  InputContext=NS(AbilityRef=action.AbilityObjectRef, SourceObject=ability.OwnerStateObject))

    def action(self, owner):
        """Read the current cache for one local actor."""
        return self.s.caches[owner].AvailableActions[0]

    def begin_scan(self):
        """Start the actual controller comparison, before any actor offers are known."""
        d = self.d
        d.FocusHistoryIndex = self.s.frame.HistoryIndex
        d.DetonationCaptureFrame = self.s.frame
        d.DelayedThreatEnemies = UCArray(self.o.visible)
        d.FireOrder = d.BeginFireOrder(True, len(self.o.visible))
        d.TargetReview = evidence.bind_review(self.fx, NS())
        return d.FireOrder

    def prepare(self, values=(70, 90, 80)):
        """Feed the real attack ledger and the per-soldier controller calls in order."""
        self.begin_scan()
        d = self.d
        for unit in (self.o.a, self.o.b):
            if not unit.ActionPoints:
                if d.FireOrder:
                    d.FireOrder.CountActor(unit)
                continue
            action = self.action(unit.ObjectID)
            scores = []
            for slot, link in enumerate(action.AvailableTargets):
                value = values[2 if unit == self.o.b else link.PrimaryTarget.ObjectID - 21]
                d.TargetReview.NoteAttackScore(action.AbilityObjectRef.ObjectID, slot, link, value, False, "attack_gate")
                scores.append(value)
            if scores:
                d.Scan(unit, action, scores.index(max(scores)))
        return d.FireOrder

    def advance(self, health, shield=0, misses=0):
        """Commit B's actual result in frame 8, followed by a fresh native cache in 9."""
        receipt = self.d.FireContext
        self.assertIsNotNone(receipt)
        result = receipt.AssociatedState = Mock(HistoryIndex=8)
        result.GetContext.return_value = receipt
        self.s.frame = Mock(HistoryIndex=9)
        for history in (self.s.history, self.world.history):
            history.GetCurrentHistoryIndex = lambda: 9
            history.GetGameStateFromHistory = {8: result, 9: self.s.frame}.get
        self.s.player.MissStreak = misses
        self.o.b.ActionPoints.clear()
        self.o.x.stats.update(eStat_HP=health, eStat_ShieldHP=shield)
        self.s.caches[1].LastUpdateHistoryIndex = 9

    def open(self):
        """Check the changed opening and its unmodified single-shot score."""
        self.prepare()
        self.assertEqual((2, 12, 21, 0, 80), self.d.Decide(self.o.a, self.action(1), 1, 90))
        self.assertEqual(1, self.d.Submit.call_count)
        self.assertIs(self.d.FireContext, self.d.OwnedActionContext)

    def test_rifle_order_with_pistol(self):
        """D15 shape. Reserve the rifle with two targets and dispatch the constrained partner first."""
        rifle = self.s.first
        rifle.GetMyTemplateName = lambda:"SniperStandardFire"
        cost = rifle.GetMyTemplate().AbilityCosts[0]
        cost.GetPointCost = lambda *_:2
        cost.bAddWeaponTypicalCost = True
        pistol = NS(ObjectID=93, OwnerStateObject=shots.ref(1), bRemoved=False,
                    GetMyTemplateName=lambda:"PistolStandardShot", GetMyTemplate=lambda:NS())
        self.s.objects[93] = pistol
        self.o.a.Abilities.append(shots.ref(93))
        action = NS(AbilityObjectRef=shots.ref(93),bFreeAim=False,bInputTriggered=True,AvailableCode="AA_Success",
                    AvailableTargets=UCArray(self.action(1).AvailableTargets[::-1]))
        cache = self.s.caches[1]
        cache.AvailableActions.append(action)
        self.open()
        self.assertTrue(self.d.FireOrder.bCompared)
        self.assertTrue(self.offers.CoveredPistol(self.o.a,action,cache))
        action.AvailableTargets[0] = NS(PrimaryTarget=shots.ref(777),AdditionalTargets=UCArray())
        self.assertFalse(self.offers.CoveredPistol(self.o.a,action,cache))
        self.o.a.ActionPoints.pop()
        self.assertEqual("ap_projection",self.offers.FinalShotBlock(self.o.a,rifle))

    def test_controller_to_native_order(self):
        """Choose B first for the exclusive Y and price each native link once."""
        self.open()
        order = self.d.FireOrder
        self.assertAlmostEqual(3.7555, order.Gain)
        self.assertEqual((2, 1), (self.s.first.GetDamagePreview.call_count, self.s.second.GetDamagePreview.call_count))
        self.assertEqual(3, self.world.rules.GetGameRulesCache_Unit.call_count)
        self.assertEqual(1, order.PartnerFor(2))
        self.assertEqual(0, order.PartnerFor(1))
        self.assertEqual(-1, order.FindRow(1, 12, 21))
        self.assertEqual(2, self.d.TargetReview.SelectedUnit)
        marker, detail = self.d.MissionRecorder.QueueRoutineOverwatchMarker.call_args.args
        self.assertEqual("fire_order", marker)
        for field in ("source=opening", "base=1", "proposal=2", "gate=change", "shot=2/12/21/80",
                      "focus=", "split=", "flexible=", "gain=", "lead="):
            self.assertIn(field, detail)
        self.assertEqual(3, detail.count("shot="))
        row = self.decode(detail)
        self.assertEqual(('complete', 2, 3), (row['entry'], row['winners'], len(row['shots'])))
        self.assertEqual([22, 21], [offer['target'] for offer in row['offers']])

    def regeneration_case(self, health, want, shield=0):
        """Use the 9H inputs and choose again with no saved second shot or potential damage."""
        _, tick = self.o.install_regeneration(9)
        self.o.cover.clear()
        self.s.first.tables[21] = self.s.second.tables[21] = shots.regen.shot_table(100)
        self.s.first.tables[22] = shots.regen.shot_table(40)
        self.open()
        self.assertAlmostEqual(1.2, self.d.FireOrder.Lead)
        self.advance(health, shield)
        order = self.prepare((90, 70, 80))
        self.assertIsNone(self.d.FireContext)
        choice = self.d.Decide(self.o.a, self.action(1), 0, 90)
        self.assertEqual((1, 11, want, want-21), choice[:4])
        self.assertEqual(2, self.d.Submit.call_count)
        self.assertEqual(2, len(self.world.store.Offers))
        self.assertEqual(shield, self.world.store.Offers[0].Shield)
        self.assertEqual(0, order.PartnerFor(1))
        detail = self.d.MissionRecorder.QueueRoutineOverwatchMarker.call_args.args[1]
        self.assertIn("source=fresh_reply after=7", detail)
        row = self.decode(detail, 9)
        self.assertEqual((7, 1, 2), (row['after'], row['actors'], row['qualified']))
        self.assertFalse(self.o.plan(1, 21, "focus")[0])
        tick.assert_not_called()

    def test_three_damage(self):
        """At six HP after three damage A switches to Y despite the prior X baseline."""
        self.regeneration_case(6, 22)

    def test_four_damage(self):
        """At five HP after four damage A can finish X and retains X."""
        self.regeneration_case(5, 21)

    def test_changed_shield(self):
        """A real shield point blocks the five-damage kill and changes A's response."""
        self.regeneration_case(5, 22, shield=1)

    def test_actual_miss(self):
        """Use the actual shared miss counter and new preview for the remaining soldier."""
        self.open()
        self.advance(3, misses=1)
        self.s.first.tables[21] = shots.regen.shot_table(75)
        order = self.prepare()
        result = self.d.Decide(self.o.a, self.action(1), 1, 90)
        self.assertEqual((1, 11, 21), result[:3])
        self.assertAlmostEqual(.9, self.o.plan(1, 21)[1])
        self.assertAlmostEqual(.95, self.o.plan(1, 22)[2])
        self.assertEqual("change", order.Gate)
        self.assertEqual(1, self.s.player.MissStreak)
        self.assertEqual(1, self.s.second.GetDamagePreview.call_count)

    def test_kill_and_one_survivor(self):
        """B kills X. Only A's real Y slot remains for the next ordinary decision."""
        self.open()
        self.advance(0)
        self.o.visible.pop(0)
        self.action(1).AvailableTargets.pop(0)
        self.assertIsNone(self.prepare())
        self.assertIsNone(self.d.FireContext)
        self.assertEqual((1, 11, 22, 0, 90), self.d.Decide(self.o.a, self.action(1), 0, 90))
        self.assertEqual(2, self.d.Submit.call_count)

    def test_kill_leaves_constrained_actor_without_a_shot(self):
        """An ordinary focus priority keeps A on X. B cannot inherit a shot on Y."""
        self.d.bRangedFocusGoal, self.d.RangedTargetID = True, 21
        self.o.cover.clear()
        order = self.prepare((95, 90, 80))
        self.assertEqual((1, 11, 21), self.d.Decide(self.o.a, self.action(1), 0, 95)[:3])
        self.assertEqual("focus_priority", order.Gate)
        self.assertEqual(2, self.d.FirePartner)
        self.o.visible.pop(0)
        self.o.a.ActionPoints.clear()
        self.action(2).AvailableTargets.clear()
        self.assertIsNone(self.prepare())
        self.assertIsNone(self.d.FireContext)
        self.assertEqual(1, self.d.Submit.call_count)

    def test_ledger(self):
        """An exact score is required. Reject duplicates, movement, unknown and unsafe targets."""
        order = self.prepare()
        review = self.d.TargetReview
        read = review.DirectValue
        self.assertEqual(90, read(11, 1, 22))
        for args in ((0, 1, 22), (11, -1, 22), (11, 0, 22), (12, 1, 22)):
            self.assertLess(read(*args), 0)
        for key, value, why in (("bMoved", True, "moving"), ("Gate", "blast_zone", "rejected_blast_zone"),
                                ("Value", 2, "low_value"), ("BindMissChance", 30, "bind")):
            with patch.object(review.Rows[1], key, value):
                self.assertEqual((-1, why), read(11, 1, 22, ""))
        self.assertEqual((-1, "identity"), read(11, 1, 0, ""))
        self.assertEqual((-1, "target"), read(11, 1, 21, ""))
        self.assertEqual((-1, "no_value"), read(11, 2, 22, ""))
        with patch.object(review.Rows[1].Target, "AdditionalTargets", UCArray([shots.ref(25)])):
            self.assertEqual((-1, "multiple"), read(11, 1, 22, ""))
        review.bIncomplete = True
        self.assertEqual((-1, "ledger_limit"), read(11, 1, 22, ""))
        review.bIncomplete = False
        review.Rows.append(review.Rows[1])
        self.assertEqual((-1, "duplicate"), read(11, 1, 22, ""))
        self.assertFalse(order.Qualify(self.d, review, self.o.a, self.action(1), 0, self.s.first))
        self.assertEqual("duplicate", order.LinkBlock)
        self.assertEqual(-1, order.Baseline(self.o.a, self.action(1), 1, 91))

    def test_real_choose_action_ledger(self):
        """Use the existing combat fixture to carry actual ChooseAction scores into DirectValue."""
        fx = shots.attacks.BindReleaseTests()
        fx.setUp()
        fx.enemy.AppliedEffects.clear()
        review = evidence.bind_review(fx, NS(CanXComSquadSeeTarget=lambda *_: True))
        ok, action, slot, score = fx.choose(TargetReview=review)
        self.assertTrue(ok)
        self.assertEqual(score, review.DirectValue(action.AbilityObjectRef.ObjectID, slot,
                                                  action.AvailableTargets[slot].PrimaryTarget.ObjectID))

    def test_priorities_and_third_actor(self):
        """Mission, environment, aid, linked victims and active Bind each retain the single winner."""
        d = self.d
        for key, value in (("bAnyReadyObjective", True), ("bSquadUrgentHealAvailable", True), ("CivilianMargin", 0),
                           ("bPatrolActive", True), ("bNativeStrikeOnly", True), ("DetonationDecisionHistory", 7)):
            with self.subTest(key=key), patch.object(d, key, value):
                order = self.prepare()
                self.assertEqual((1, 11, 22, 1, 90), d.Decide(self.o.a, self.action(1), 1, 90))
                self.assertEqual("priority", order.Gate)
        for fn, value in ((self.mission.ShouldEvacuate, True), (self.mission.HasActiveMissionDeadline, True),
                          (self.mission.HasBleedingSquadmate, True), (self.combat.ReadBindReleaseThreshold, 3),
                          (self.combat.GetKnownSourceBenefits, (1, 0)), (self.combat.GetKnownSourceBenefits, (0, 1)),
                          (d.HasAmbushStationaryHazard, True)):
            with self.subTest(priority=value):
                original, fn.return_value = fn.return_value, value
                order = self.prepare()
                self.assertEqual(22, d.Decide(self.o.a, self.action(1), 1, 90)[2])
                fn.return_value = original
                self.assertEqual("priority", order.Gate)
        order = self.prepare()
        order.CountActor(NS(ActionPoints=UCArray(["standard"])))
        self.assertEqual(22, d.Decide(self.o.a, self.action(1), 1, 90)[2])
        self.assertEqual("scope", order.Gate)
        row = self.decode(order.Describe(7, 9))
        self.assertEqual(("actors", 3, []), (row['entry'], row['actors'], row['offers']))
        self.world.rules.GetGameRulesCache_Unit.assert_not_called()

    def test_repeat_and_unpriced_offer(self):
        """The target-specific repeat budget and unknown native alternatives both veto a switch."""
        self.d.ActionUses.append(NS(UnitID=1, AbilityID=11, TargetID=21, Count=1))
        order = self.prepare()
        self.assertTrue(order.bIncomplete)
        self.assertEqual(22, self.d.Decide(self.o.a, self.action(1), 1, 90)[2])
        row = self.decode(order.Describe(7, 9))
        self.assertEqual(["repeat", "skipped"], [o["reason"] for o in row["offers"]])
        self.assertEqual((0, 21), (row["offers"][0]["slot"], row["offers"][0]["target"]))
        self.d.ActionUses.clear()
        self.s.first.GetDamagePreview.return_value = shots.bounds(3, 6)
        order = self.prepare()
        self.assertEqual(22, self.d.Decide(self.o.a, self.action(1), 1, 90)[2])
        self.assertEqual("unpriced", order.Gate)
        self.assertIsNone(self.d.FireContext)

    def test_unique_shooter_keeps_choice_on_small_positive_gain(self):
        """Only a measured advantage on the same enemy can relax the one-point margin."""
        order = self.prepare((90, 70, 80))
        self.d.Decide(self.o.a, self.action(1), 0, 90)
        plans = self.world.store.Plans
        for plan in plans:
            plan.Flexible.Score = 20
        plans[2].Flexible.Score += 0.25
        self.assertEqual(order.SelectRow(0), 2)
        self.assertTrue(order.PreservesSecondTarget())
        plans[2].Flexible.Score = 20.05
        self.assertEqual(order.SelectRow(0), order.BaseRow)
        order.BaseRow = 1
        self.assertFalse(order.PreservesSecondTarget())

    def test_small_gain_and_tie(self):
        """Keep B against a 0.2225 advantage. The two separate tolerances have different roles."""
        self.o.cover.clear()
        order = self.prepare((70, 90, 92))
        self.assertEqual(2, self.d.Decide(self.o.b, self.action(2), 0, 92)[0])
        self.assertAlmostEqual(.2225, order.Gain)
        self.assertEqual("small_gain", order.Gate)
        plans = self.world.store.Plans
        for plan in plans:
            plan.Flexible.Score = 20
        self.assertEqual(order.BaseRow, order.SelectRow(0))
        self.assertEqual("tie", order.Gate)
        plans[1].Flexible.Score += 1
        self.assertEqual(1, order.SelectRow(0))

    def test_permutation_and_cost(self):
        """Rebind A→Y by ID even if the native target order changes before final resolution."""
        self.o.cover.clear()
        order = self.prepare((95, 90, 80))
        native = self.action(1)
        self.s.caches[1].AvailableActions[0] = NS(**vars(native))
        current = self.action(1)
        current.AvailableTargets = UCArray(reversed(native.AvailableTargets))
        self.assertEqual((1, 11, 22, 0, 90), self.d.Decide(self.o.a, native, 0, 95))
        self.assertIs(current, self.d.Submit.call_args.args[0])
        row = order.Rows[1]
        self.assertEqual(0, order.CurrentSlot(current, row))
        self.o.a.ActionPoints.clear()
        self.assertFalse(order.Resolve(self.d, 7, row))
        current.AvailableTargets[1] = current.AvailableTargets[0]
        self.assertEqual(-1, order.CurrentSlot(current, row))

    def test_drift_replans_once(self):
        """Losing a target between scan and resolution never submits an outdated slot."""
        order = self.prepare()
        def cache(owner, out):
            """Remove B's slot only from the last cache read."""
            if self.world.rules.GetGameRulesCache_Unit.call_count == 3:
                self.action(2).AvailableTargets.clear()
            return self.o.cache(owner, out)

        self.world.rules.GetGameRulesCache_Unit.side_effect = cache
        self.assertIsNone(self.d.Decide(self.o.a, self.action(1), 1, 90))
        self.assertTrue(order.NeedsRetry())
        self.assertIsNone(self.d.BeginFireOrder(True, 2))
        self.d.Submit.assert_not_called()
        self.d.StopWithStatus.assert_not_called()

    def test_epoch_and_pause(self):
        """OFF, pause, a player change or history replacement abort before submitting anything."""
        d = self.d
        for obj, key, value in ((d, "bEnabled", False), (d.WorldInfo, "Pauser", object()),
                                (self.world.rules, "GetCachedUnitActionPlayerRef", lambda: shots.ref(8)),
                                (self.world.history, "GetGameStateFromHistory", lambda _: object())):
            with patch.object(obj, key, value):
                self.prepare()
                self.assertIsNone(d.Decide(self.o.a, self.action(1), 1, 90))
        self.prepare()
        self.s.second.GetDamagePreview.side_effect = self.replace_frame
        self.assertIsNone(d.Decide(self.o.a, self.action(1), 1, 90))
        d.Submit.assert_not_called()
        d.StopWithStatus.assert_not_called()

    def replace_frame(self, target):
        """Rewind to a different object at the very same history index during the preview."""
        self.s.frame = Mock(HistoryIndex=7)
        return shots.bounds()

    def test_refused_submission(self):
        """Only actual engine rejection signals a failed dispatch and never establishes a receipt."""
        self.d.Submit.side_effect = None
        self.d.Submit.return_value = None
        self.prepare()
        self.assertIsNone(self.d.Decide(self.o.a, self.action(1), 1, 90))
        self.d.Submit.assert_called_once()
        self.d.StopWithStatus.assert_called_once_with("Engine rejected planned action", 7)
        self.assertIsNone(self.d.FireContext)

    def test_without_recorder(self):
        """Disabling evidence must not disable shot qualification or change the order."""
        self.d.MissionRecorder = None
        self.open()
        self.advance(3)
        self.prepare()
        self.assertEqual(21, self.d.Decide(self.o.a, self.action(1), 1, 90)[2])
        self.assertIn("if (MissionRecorder != none || FireOrder != none || bVisibleThreats)", MAIN)
        self.assertLess(MAIN.index("FireOrder.Evaluate"), MAIN.index("RegenReview.Describe"))
        self.assertEqual(1, MAIN.count(".ActivateAbility_ReturnContext("))
        self.assertIn("FireContext = none;", function_body(CONTROLLER, "StopAutoplay"))

    def test_receipt_requires_commit_and_exact_actor(self):
        """Reject foreign or interrupted results and any reply priced against the opening frame."""
        self.open()
        self.advance(3)
        order = self.prepare()
        order.Offers = self.offers
        order.XID, order.YID = 21, 22
        receipt = order.Previous
        for obj, field, value in ((receipt, "InterruptionStatus", 1), (order, "PartnerID", 2),
                                  (order, "BeforeIndex", 8), (receipt, "AssociatedState", Mock(HistoryIndex=8))):
            with patch.object(obj, field, value):
                self.assertFalse(order.AfterOpening(self.s.frame))
        self.assertTrue(order.AfterOpening(self.s.frame))
        self.assertFalse(self.offers.MatchesShot(3, 1, 11, 21))
        self.assertFalse(self.offers.MatchesShot(2, 1, 12, 21))
        self.assertTrue(self.offers.MatchesShot(2, 1, 11, 21))
        self.o.b.ActionPoints.append("standard")
        self.assertFalse(order.AfterOpening(self.s.frame))
        self.assertEqual([], self.world.store.Plans)

    def test_invalid_fresh_aim(self):
        """Unknown rolls or a stale player streak cannot leave a partial one-shot plan."""
        chance = self.o.reader.CurrentReplyChances
        scene = self.s
        args = scene.frame, scene.first, scene.second, scene.first.tables[21], 80, scene.first.tables[22]
        self.assertEqual((True, 80, 85), chance(*args, 85, 0, 0))
        self.assertEqual((False, 0, 0), chance(*args, 99, 1, 2))
        scene.player.MissStreak = -1
        self.assertEqual((False, 0, 0), chance(*args, 85, 1, 2))

    def test_one_remaining_offer(self):
        """A lost line of sight leaves one normal choice even with two visible enemies."""
        self.open()
        self.advance(3)
        self.action(1).AvailableTargets.pop()
        order = self.prepare()
        self.assertEqual((1, 11, 21, 0, 70), self.d.Decide(self.o.a, self.action(1), 0, 70))
        self.assertEqual("incomplete", order.Gate)
        row = self.decode(order.Describe(9, 9), 9)
        self.assertEqual(("rows", "reply_pending"), (row['entry'], row['source']))
        self.assertEqual(2, self.d.Submit.call_count)
        self.assertIsNone(self.d.FireContext)

    def test_missing_result_and_no_plan(self):
        """An unchanged history waits. With no legal action, use the normal end-turn decision."""
        self.open()
        d = self.d
        wait = section("if (FireContext != none && FireContext == OwnedActionContext && FocusHistoryIndex",
                       "CaptureDetonationDecision(")
        method(d, "WaitForResult", "", wait + "return true;")
        self.assertIsNone(d.WaitForResult())
        self.advance(0)
        self.o.visible.pop(0)
        self.action(1).AvailableTargets.clear()
        self.assertIsNone(self.prepare())
        self.assertTrue(d.WaitForResult())
        d.RequestEndTurn = Mock()
        d.PC = object()
        end = MAIN.rindex("if (!bHavePlan)", 0, MAIN.index("if (FireOrder != none && !bMove && !bArea)"))
        body = MAIN[end:MAIN.index("if (FireOrder != none", end)]
        method(d, "NoPlan", "bHavePlan,AutoEndTurn", body.replace("Turn complete;", r"Turn complete\x3b"))
        d.NoPlan(False, True)
        d.RequestEndTurn.assert_called_once_with(d.PC)
        d.Submit.assert_called_once()

    def test_regeneration_marker_tracks_actual_winner(self):
        """The old observer still identifies the real winner and its single-action score."""
        self.open()
        reader = self.o.reader
        review = NS(ObservedHistory=None, ObservedFrame=None, Rows=UCArray())
        order = self.d.FireOrder
        with patch.dict(reader.Remember.__globals__, Capture=review, INDEX_NONE=-1), \
                patch.dict(reader.Describe.__globals__, Capture=review, INDEX_NONE=-1, XCOMHISTORY=self.world.history):
            reader.Remember(self.world.history, self.s.frame, 2, 12, 21, "turn_begin", "", 2, 1, 88, 80)
            detail = reader.Describe(7, order.ChosenUnit, order.ChosenAction, order.ChosenSlot,
                                     False, False, order.ChosenValue)
        self.assertIn("selected=shot winner_ability=12 winner_target=21", detail)
        self.assertIn("winner_score=80", detail)

    def test_incomplete_reply_is_discarded(self):
        """A failed second valuation clears the first and cannot issue a recommendation."""
        self.open()
        self.advance(3)
        order = self.prepare()
        def partial(row, chance):
            """Let the first candidate populate the real list before the second fails."""
            return not self.world.store.Plans and self.offers.PriceReply(row, chance)

        with patch.dict(self.offers.PriceReplies.__globals__, PriceReply=partial):
            self.assertEqual(22, self.d.Decide(self.o.a, self.action(1), 1, 90)[2])
        self.assertEqual("unpriced", order.Gate)
        row = self.decode(order.Describe(9, 9), 9)
        self.assertEqual(('fresh_reply', 'reply', 'price'),
                         (row['source'], row['price_stop']['stage'], row['price_stop']['reason']))
        self.assertEqual([], self.world.store.Plans)
        self.assertFalse(self.o.recommend()[0])

    @staticmethod
    def decode(detail, history=7):
        """Read the actual marker in the one-player, one-frame analyzer boundary."""
        return LOG.EVIDENCE.fire_order([dict(seq=3, details=detail)], history, 2, 9, with_price=True)

    def test_scope_and_missing_actor(self):
        """An actor with no local winner is different from a missing prior receipt."""
        order = self.begin_scan()
        self.assertEqual("frame", order.ScopeBlock(None))
        self.assertEqual("targets", order.ScopeBlock(self.s.frame))
        order.TargetCount = 2
        self.assertEqual("actors", order.ScopeBlock(self.s.frame))
        order.CountActor(self.o.a)
        self.assertEqual("no_receipt", order.ScopeBlock(self.s.frame))
        action = self.action(2)
        self.d.TargetReview.NoteAttackScore(12, 0, action.AvailableTargets[0], 80, False, "")
        self.d.Scan(self.o.b, action, 0)
        self.assertEqual((2, 12, 21, 0, 80), self.d.Decide(self.o.b, action, 0, 80))
        row = self.decode(order.Describe(7, 9))
        self.assertEqual(("winner", 1), (row['entry'], row['qualified']))
        self.assertEqual(["no_offer", "qualified"], [o['reason'] for o in row['offers']])

    def test_missing_baseline(self):
        """A changed team score cannot stand in for the recorded single-shot score."""
        order = self.prepare()
        self.assertEqual((1, 11, 22, 1, 91), self.d.Decide(self.o.a, self.action(1), 1, 91))
        self.assertEqual("baseline", self.decode(order.Describe(7, 9))['entry'])
        self.s.first.GetDamagePreview.assert_not_called()

    def test_offer_boundary(self):
        """Keep budget, index, input and unavailable metadata failures distinct."""
        order = self.begin_scan()
        action, ability, review = self.action(1), self.s.first, self.d.TargetReview
        self.assertEqual("no_ledger", order.OfferBlock(None, ability, action, 0))
        self.assertEqual("no_ability", order.OfferBlock(review, None, action, 0))
        for slot in (-1, 2):
            self.assertEqual("slot", order.OfferBlock(review, ability, action, slot))
        for key, value, expected in (("bFreeAim", True, "input"), ("bInputTriggered", False, "input"),
                                     ("AvailableTargets", UCArray([0] * 3), "limit")):
            with patch.object(action, key, value):
                self.assertEqual(expected, order.OfferBlock(review, ability, action, 0))
        action.AvailableCode = "AA_CannotAfford_Ammo"
        review.NoteAttackScore(11, 0, action.AvailableTargets[0], 70, False, "")
        self.assertFalse(order.Qualify(self.d, review, self.o.a, action, 0, ability))
        self.assertEqual("unavailable", order.LinkBlock)

    def test_partial_ledger(self):
        """Retain the first approved link if a later target is too weak or missing."""
        for expected in ('low_value', 'no_value', 'rejected_visibility_or_safety'):
            order = self.begin_scan()
            action = self.action(1)
            self.d.TargetReview.NoteAttackScore(11, 0, action.AvailableTargets[0], 80, False, "")
            if expected.startswith('rejected_'):
                self.d.TargetReview.Reject(11, 1, "visibility_or_safety")
            if expected == 'low_value':
                self.d.TargetReview.NoteAttackScore(11, 1, action.AvailableTargets[1], 2, False, "")
            self.d.Scan(self.o.a, action, 0)
            self.d.Scan(self.o.b, self.action(2), 0)
            self.d.Decide(self.o.a, action, 0, 80)
            row = self.decode(order.Describe(7, 9))
            self.assertEqual((1, 0, 21), (row['qualified'], row['winners'], row['shots'][0]['target']))
            first, second = row['offers']
            self.assertEqual((expected, 1, 22, 'skipped'),
                             (first['reason'], first['slot'], first['target'], second['reason']))

    def gas_station(self, families, enabled=True):
        """Drive two local winners through Capture, Decide, deferred recording and the public analyzer.

        Supply the action families, native targets, scores and game acceptance as doubles.
        Keep the real order selection, repeat checks, marker queue and receipt reconciliation.
        """
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        logs, state = budget.install_recorder(100)
        self.d.MissionRecorder = budget.recorder if enabled else None
        state['Emit']('start', '|player=9|revision=mission-report-v159')
        state['Emit']('decision', '|turn=2|history=7')
        order = self.begin_scan()
        for i, unit in enumerate((self.o.a, self.o.b)):
            family = families[i]
            ability = self.s.objects[11+i]
            ability.GetMyTemplateName = lambda name=family: name
            target = 21+i if family in ('StandardShot', 'SniperStandardFire') else unit.ObjectID
            action = self.action(unit.ObjectID)
            action.AvailableTargets = UCArray([NS(PrimaryTarget=shots.ref(target), AdditionalTargets=UCArray())])
            value = dict(StandardShot=(33.08, 105.109)[i], SniperStandardFire=45.84, Reload=35, Overwatch=5)[family]
            if target >= 21:
                self.d.TargetReview.NoteAttackScore(11+i, 0, action.AvailableTargets[0], value, False, "")
            self.d.Scan(unit, action, 0)
        submitted = self.d.Submit.call_count
        choice = self.d.Decide(self.o.b, self.action(2), 0, value)
        self.assertEqual((2, 12, target, 0, value), choice)
        self.assertEqual(submitted + 1, self.d.Submit.call_count)
        self.assertFalse(order.bCompared)
        self.assertEqual(2, len(logs))
        state['Emit']('chosen', f'|kind=action|unit=2|target={target}|ability={families[1]}|ability_id=12'
                      '|accepted=True|turn=2|history_before=7')
        budget.recorder.FlushRoutineOverwatchMarkers()
        self.assertEqual(4 if enabled else 3, len(logs))
        self.s.first.GetDamagePreview.assert_not_called()
        self.s.second.GetDamagePreview.assert_not_called()
        self.world.rules.GetGameRulesCache_Unit.assert_not_called()
        return choice, '\n'.join(logs)

    @staticmethod
    def report(text):
        """Read both user-facing representations of one controlled decision."""
        report = LOG.analyze_logs([('Launch.log', text)])
        row, = report['sessions'][0]['decision_evidence']['decisions']
        return row, LOG.human_summary(report)

    def test_gas_station_deferred_evidence(self):
        """D15, D20 and D22 have different omissions despite the same incomplete gate."""
        for families, reasons, count in (
                (('StandardShot', 'SniperStandardFire'), ('qualified', 'qualified'), 2),
                (('Overwatch', 'Reload'), ('unsupported_family', 'unsupported_family'), 0),
                (('Reload', 'StandardShot'), ('unsupported_family', 'skipped'), 0)):
            with self.subTest(families=families):
                choice, text = self.gas_station(families)
                row, human = self.report(text)
                order = row['fire_order']
                self.assertEqual(('rows' if count == 2 else 'interrupted', 'incomplete', count),
                                 (order['entry'], order['gate'], order['qualified']))
                self.assertEqual(families, tuple(o['family'] for o in order['offers']))
                self.assertEqual(reasons, tuple(o['reason'] for o in order['offers']))
                self.assertIn(f"2/12/{families[1]} slot=0 target={choice[2]} reason={reasons[1]}", human)
                self.assertNotIn('result_seq', row)
                other, quiet = self.gas_station(families, False)
                self.assertEqual(choice, other)
                self.assertNotIn('fire_order', self.report(quiet)[0])

    def test_invalid_or_archived_fire_marker(self):
        """Omit stale, ambiguous, malformed and pre-v159 evidence without losing the choice."""
        _, text = self.gas_station(('Reload', 'StandardShot'))
        for before, after in (('v159', 'v158'), ('details=history=7', 'details=history=6'),
                              ('owner=9', 'owner=8'), ('owner=9', 'owner=9 owner=9'),
                              ('qualified=0', 'qualified=1'), ('winners=0', 'winners=1'),
                              ('/skipped', '/qualified'), ('/skipped', '/bogus'),
                              ('second=2/', 'second=1/'), ('history_before=7', 'history_before=8')):
            self.assertIn(before, text)
            row, _ = self.report(text.replace(before, after))
            self.assertNotIn('fire_order', row, after)
        detail = text.split('details=')[-1]
        marker = dict(seq=3, details=detail)
        for markers in ([marker, marker], [dict(marker, seq=2)]):
            self.assertIsNone(LOG.EVIDENCE.fire_order(markers, 7, 2, 9))
        for suffix in (' ' * 4097, ' shot=bad', ' shot=1/11/21/5' * 5):
            self.assertIsNone(self.decode(detail + suffix))

    def price_attempt(self, enabled):
        """Pass one complete pair through the real forecast, submission boundary and deferred queue.

        As in the controller tests, the engine and its acceptance are doubles. Emit the
        selected action independently so a rejected forecast cannot stand in for its result.
        """
        recorder = recording.RecorderBudgetTests()
        recorder.setUp()
        logs, state = recorder.install_recorder(100)
        self.d.MissionRecorder = recorder.recorder if enabled else None
        state['Emit']('start', '|player=9|revision=mission-report-v160')
        state['Emit']('decision', '|turn=2|history=7')
        calls = (self.d.Submit, self.world.rules.GetGameRulesCache_Unit,
                 self.s.first.GetDamagePreview, self.s.second.GetDamagePreview,
                 self.s.first.GetShotBreakdown, self.s.second.GetShotBreakdown,
                 self.s.first.CanActivateAbility, self.s.second.CanActivateAbility)
        for fn in calls:
            fn.reset_mock()
        order = self.prepare()
        choice = self.d.Decide(self.o.a, self.action(1), 1, 90)
        self.assertEqual((1, 11, 22, 1, 90), choice)
        self.assertEqual(('complete', 'unpriced', 3), (order.EntryReason, order.Gate, len(order.Rows)))
        self.assertEqual(1, self.d.Submit.call_count)
        self.assertIsNone(self.d.FireContext)
        self.assertEqual(2, len(logs))
        state['Emit']('chosen', '|kind=action|unit=1|target=22|ability=StandardShot|ability_id=11'
                      '|accepted=True|turn=2|history_before=7')
        recorder.recorder.FlushRoutineOverwatchMarkers()
        self.assertEqual(4 if enabled else 3, len(logs))
        return '\n'.join(logs), tuple(fn.call_count for fn in calls)

    def test_missing_ability_evidence(self):
        """Read a rejected real comparison through deferred recording and both report formats."""
        self.o.a.Abilities.append(shots.ref(90))
        text, _ = self.price_attempt(True)
        row, human = self.report(text)
        diff = row['fire_order']['cache_lists']
        self.assertEqual(dict(owned=2, cached=1, missing=90, extra=0), diff)
        self.assertIn('first_missing=90', human)
        self.assertIsNone(LOG.EVIDENCE.cache_difference('2/2/0/0'))
        self.assertIsNone(LOG.EVIDENCE.cache_difference('2/1/unknown/0'))

    def test_ten_unpriced_inputs(self):
        """Distinguish all #550 inputs without a second preview, cache read or order."""
        ability, actor = self.s.first, self.o.a
        cost = ability.GetMyTemplate().AbilityCosts[0]
        item = ability.GetSourceWeapon()
        cases = (
            (ability, 'GetDamagePreview', Mock(return_value=shots.bounds(3, 6)), 'damage_preview', (2, 1)),
            (cost, 'bFreeCost', True, 'free_cost', (0, 1)),
            (cost, 'GetPointCost', lambda *_: 3, 'ap_projection', (0, 1)),
            (actor, 'HasSoldierAbility', {'Shredder'}.__contains__, 'effects', (0, 1)),
            (actor, 'HasSoldierAbility', {'DeathFromAbove'}.__contains__, 'action_perk', (0, 1)),
            (item, 'InventorySlot', 'backpack', 'weapon_slot', (0, 1)),
            (item, 'OwnerStateObject', shots.ref(2), 'weapon_owner', (0, 1)),
            (self.o.x, 'IsImmuneToDamage', lambda *_: True, 'immunity', (1, 0)),
            (ability.tables[21], 'FinalHitChance', 150, 'hit_preview', (1, 1)),
            (self.s.caches[1], 'LastUpdateHistoryIndex', 6, 'cache_history', (0, 0)),
        )
        for obj, key, value, reason, previews in cases:
            with self.subTest(reason=reason), patch.object(obj, key, value):
                text, counts = self.price_attempt(True)
                quiet, other = self.price_attempt(False)
                self.assertEqual(counts, other)
                self.assertEqual(previews, counts[2:4])
                stale = reason == 'cache_history'
                self.assertEqual(1 if stale else 2, counts[1])
                self.assertEqual(0 if stale else 3, len(self.world.store.Offers))
                row, human = self.report(text)
                order = row['fire_order']
                stage = 'scan' if stale else 'shot'
                ids = (0, 0, 0) if stale else (11, 31, 21)
                self.assertEqual(dict(stage=stage, reason=reason, unit=1,
                                      ability_id=ids[0], weapon_id=ids[1], target=ids[2]), order['price_stop'])
                self.assertIn(f'price_stop={stage}/{reason} unit=1', human)
                self.assertNotIn('result_seq', row)
                self.assertNotIn('fire_order', self.report(quiet)[0])

    def test_reply_context_before_new_price(self):
        """A missing committed result must not inherit a failure from the opening forecast."""
        self.open()
        self.advance(3)
        order = self.prepare()
        order.Previous.InterruptionStatus = 1
        self.assertEqual(22, self.d.Decide(self.o.a, self.action(1), 1, 90)[2])
        row = self.decode(order.Describe(9, 9), 9)
        self.assertEqual(('reply_pending', 'context'), (row['source'], row['price_stop']['reason']))
        self.assertEqual(2, self.d.Submit.call_count)
        self.assertEqual(3, self.world.rules.GetGameRulesCache_Unit.call_count)

    def test_row_mismatch_is_not_a_bad_price(self):
        """An unmatched original action cannot be silently replaced by the rescan."""
        order = self.prepare()
        order.Rows[0].AbilityID = 77
        self.assertEqual(22, self.d.Decide(self.o.a, self.action(1), 1, 90)[2])
        row = self.decode(order.Describe(7, 9))
        self.assertEqual(dict(stage='match', reason='row', unit=1, ability_id=77, weapon_id=31, target=21),
                         row['price_stop'])
        self.assertFalse(order.bCompared)
        self.assertIsNone(self.d.FireContext)

    def test_pair_risk_and_price_validation(self):
        """Invalid or older price fields cannot reinterpret a confirmed action or earlier gate."""
        with patch.object(self.world.mission.ThreatRiskAtTile, 'side_effect', lambda *_: -1):
            text, _ = self.price_attempt(True)
        row, _ = self.report(text)
        price = 'pair/risk/0/0/0/0'
        self.assertIn('price_stop=' + price, text)
        self.assertEqual('risk', row['fire_order']['price_stop']['reason'])
        invalid = ('pair/risk/1/11/31/21', 'pair/unknown/0/0/0/0', 'reply/context/0/0/0/0',
                   'match/row/1/99/31/21', 'shot/immunity/3/11/31/21', 'scan/cache_history/1/11/31/21',
                   'shot/immunity/1/11/31/-1', 'shot/aim/1/11', 'x'*113)
        for changed in [text.replace('v160', 'v159'), *(text.replace(price, token) for token in invalid)]:
            other, human = self.report(changed)
            self.assertEqual('unpriced', other['fire_order']['gate'])
            self.assertEqual(row['status'], other['status'])
            self.assertNotIn('price_stop', other['fire_order'])
            self.assertNotIn('price_stop=', human)
        self.assertIsNone(LOG.EVIDENCE.fire_price_stop(price, dict(gate='priority')))
