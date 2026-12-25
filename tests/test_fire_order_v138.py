"""#490. Exercise actual UC qualification, comparison and controller fragments.
Native caches, committed results, action submission and mission priorities are doubles.
"""
from types import FunctionType, SimpleNamespace as NS
import re
import unittest
from unittest.mock import Mock, patch

import test_shot_offers as shots
import test_target_alternative_v95 as evidence
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / "APX_FireOrder.uc").read_text()
CONTROLLER = evidence.CONTROLLER
MAIN = function_body(CONTROLLER, "MakeDecision")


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
    obj = NS(UCArray=UCArray, New=NS, Abs=abs, NewOffers=lambda: case.offers,
             XCOMHISTORY=case.world.history, TACTICALRULES=case.world.rules,
             XComGameState_Ability=lambda value: value, XComGameState_Unit=lambda value: value,
             APX_ShotOffers=case.offers, APX_CombatPlanner=case.combat, APX_MissionPlanner=case.mission,
             eInterruptionStatus_None=0, eInterruptionStatus_Resume=2, First=None, Second=None,
             Previous=None, PartnerID=0, BeforeIndex=0, ActorCount=0, Winners=0, XID=0, YID=0, Rows=UCArray(),
             bIncomplete=False, bCompared=False, Lead=0, Gain=0, Gate="", ChosenUnit=None)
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
    result = section('if (!bSuccess)\n    {\n        StopWithStatus("Engine rejected', "if (bContactReactionSelected")
    method(d, "Decide", "BestUnit,BestAction,BestTargetIndex,BestScore", decide + guard + send + result +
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

    def prepare(self, values=(70, 90, 80)):
        """Feed the real attack ledger and the per-soldier controller calls in order."""
        d = self.d
        d.FocusHistoryIndex = self.s.frame.HistoryIndex
        d.DetonationCaptureFrame = self.s.frame
        d.DelayedThreatEnemies = UCArray(self.o.visible)
        d.FireOrder = d.BeginFireOrder(True, len(self.o.visible))
        d.TargetReview = evidence.bind_review(self.fx, NS())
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
        self.assertIn("source=fresh_reply after=7", self.d.MissionRecorder.QueueRoutineOverwatchMarker.call_args.args[1])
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
        for key, value in (("bMoved", True), ("Gate", "unsafe"), ("Value", 2), ("BindMissChance", 30)):
            with patch.object(review.Rows[1], key, value):
                self.assertLess(read(11, 1, 22), 0)
        review.bIncomplete = True
        self.assertLess(read(11, 1, 22), 0)
        review.bIncomplete = False
        review.Rows.append(review.Rows[1])
        self.assertLess(read(11, 1, 22), 0)
        self.assertFalse(order.Qualify(self.d, review, self.o.a, self.action(1), 0))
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
        self.world.rules.GetGameRulesCache_Unit.assert_not_called()

    def test_repeat_and_unpriced_offer(self):
        """The target-specific repeat budget and unknown native alternatives both veto a switch."""
        self.d.ActionUses.append(NS(UnitID=1, AbilityID=11, TargetID=21, Count=1))
        order = self.prepare()
        self.assertTrue(order.bIncomplete)
        self.assertEqual(22, self.d.Decide(self.o.a, self.action(1), 1, 90)[2])
        self.d.ActionUses.clear()
        self.s.first.GetDamagePreview.return_value = shots.bounds(3, 6)
        order = self.prepare()
        self.assertEqual(22, self.d.Decide(self.o.a, self.action(1), 1, 90)[2])
        self.assertEqual("unpriced", order.Gate)
        self.assertIsNone(self.d.FireContext)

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
        self.assertIn("if (MissionRecorder != none || FireOrder != none)", MAIN)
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
        self.assertEqual([], self.world.store.Plans)
        self.assertFalse(self.o.recommend()[0])
