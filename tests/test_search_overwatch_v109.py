"""#402. Join the actor's completed reaction window to the next contact search."""
from decision_flow import decision_flow
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_ui_gating import CHECKS, function_body
from test_routine_contact_budget_v55 import compile_fragment
import test_repeat_overwatch as repeat

import test_routine_overwatch_evidence as evidence
import test_wounded_contact_search as search


def prior_window(mode="silent"):
    """Register the accepted command separately from reserve creation and reaction."""
    h = evidence.History()
    h.add(None, {2:evidence.unit()})
    f = evidence.compile_reader(h)
    f["AdvanceWindow"](h, 1, 1)
    f["ExcludeFromStreak"]()
    before = h.GetCurrentHistoryIndex()
    h.add(evidence.ability(2, 221, "Overwatch"), {2:evidence.unit(rifle=int(mode != "unarmed"))})
    if mode != "rejected":
        f["NoteAccepted"](1, 1, 2, 221, "Overwatch", before)
    else:
        f["InvalidateTurn"]()
    h.add(evidence.rule("end"))
    if mode == "fired":
        h.add(evidence.ability(2, 250, "OverwatchShot"), {2:evidence.unit()})
    if mode == "gap":
        h.frames[before+1] = None
    h.add(evidence.rule("begin"), {1:NS(kind="player", PlayerTurnCount=2), 2:evidence.unit()})
    f["AdvanceWindow"](h, 1, 2)
    return h, f


class SearchAfterWatch(unittest.TestCase):
    """Run the actual self-action contest and the controller's contact-search route choice."""

    def setUp(self):
        """A healthy soldier has one AP, one round in a six-round primary and no current target."""
        self.search = search.ContactSearchTests()
        self.search.setUp()
        self.fx = self.search.fx
        self.fx.weapon(2).Ammo = 1
        self.fx.set_points(2, "standard")
        self.s = self.search.partner

        self.s.IsConcealed = lambda:False
        self.world = NS(NumRebuilds=1)
        self.live = True
        self.hazard = False
        self.contact = False
        self.risk = 0.0
        self.lane = 0
        self.probe = Mock(side_effect=lambda *_:self.lane)
        self.records = []
        self.moves = Mock()
        self.actions = Mock()
        for candidate in self.fx.caches[2]:
            candidate.AvailableTargets[0].AdditionalTargets = UCArray()

    def bind(self, h, f):
        """Use actual native-cache filters and cost projection. Bridge only value and out parameters."""
        self.fx.rules.GetGameRulesCache_Unit = self.cache
        shot = NS(SourceWeapon=self.fx.objects[221].SourceWeapon,
                  GetMyTemplate=lambda:NS(AbilityTargetStyle=NS(Class="single")))
        combat = NS(FindSelfTarget=self.fx.helpers["FindSelfTarget"],
                    ReadReloadPointCost=self.fx.helpers["ReadReloadPointCost"],
                    ScorePartialReload=self.fx.env["ScorePartialReload"],
                    ResolveStockReactionShot=lambda *_:shot)
        mission = NS(FilterLiveThreats=lambda *_:None, ExposureRisk=lambda *_:self.risk,
                     HasCombatThreats=lambda _:self.contact, HasActiveMissionDeadline=lambda:self.fx.context.deadline,
                     HasBleedingSquadmate=lambda _:self.fx.context.bleeding, ShouldEvacuate=lambda _:self.fx.context.evac)
        env = dict(self.fx.env, Combat=combat, Mission=mission, Contact=NS(RepeatLaneGroup=self.probe),
                   NS=NS, RoutineOverwatch=NS(**f), CanUseAction=self.fx.helpers["CanUseAction"],
                   HasAmbushStationaryHazard=lambda _:self.hazard, DetonationDecisionHistory=-1,
                   IsCurrentAidDecision=lambda index:self.live and h.GetCurrentHistoryIndex()==index,
                   XWORLD=self.world)
        for name, args in (
            ("ReadSearchOffers", "Soldier,Weapon,Review,Arm"),
            ("SearchRefillValue", "Ammo,Capacity,Cost,StandardLeft,Lane,Exposure,bMoving"),
            ("ReadSearchPosition", "Soldier,Arm,HistoryIndex,Contacts,RemainingPairs,RemainingLOS,Review"),
            ("CompareSearchRefill", "Soldier,Winner,bMoving,WinningScore,Turn,HistoryIndex,Contacts,RemainingPairs,RemainingLOS,Review"),
            ("DescribeSearchRefill", "Soldier,Turn,bMoving,WinningScore,Review")):
            body = function_body(self.fx.controller, name)
            for cls, obj in (("APX_MissionPlanner","Mission"),("APX_CombatPlanner","Combat"),
                             ("APX_RoutineOverwatchEvidence","RoutineOverwatch")):
                body = body.replace("class'"+cls+"'.static.",obj+".")
            body = body.replace("class'APX_CombatPlanner'.default.", "CombatDefaults.")
            body = body.replace("class'X2AbilityTarget_Single'", '"single"')
            if name == "ReadSearchOffers":
                body = "Cache=NS(); Refill=none; Remaining=-1;" + body
                body = body.replace("Arm = Ability;", "Arm.__dict__.update(vars(Ability));")
                body = body.replace("if (Arm == none ||", "if (!vars(Arm) ||")
                body = body.replace("Review.Cost = Combat.ReadReloadPointCost(",
                                    "Review.Cost,Remaining,Review.StandardLeft = Combat.ReadReloadPointCost(")
            if name == "ReadSearchPosition":
                body = body.replace("Enemies = Contacts;", "Enemies = UCArray(Contacts);")
            if name == "CompareSearchRefill":
                body = "Arm=NS();" + body
            env[name] = compile_fragment(name, args, body, env)
        return env

    def cache(self, ref, out):
        """Provide the current owner's cache only."""
        out.AvailableActions = self.fx.caches[ref.ObjectID]
        return ref.ObjectID == 2

    def select(self, mode="silent", prior=None, **changes):
        """Execute real self, route and final controller fragments with one submission double."""
        h, f = prior if prior is not None else prior_window(mode)
        self.before = self.search.select((2,))
        actor, action, path, score, moved, found = self.before
        env = self.bind(h, f)
        self.value = env["SearchRefillValue"]
        self.records.clear()
        self.actions.reset_mock()
        self.moves.reset_mock()
        env.update(bHavePlan=found, bContactSearch=True, bArea=False, bContactSnapshotComplete=True,
                   bSquadOverwatchSafe=True, bAnyReadyObjective=False, bSquadUrgentHealAvailable=False,
                   CivilianMargin=-1, bSearchPressure=False, bPatrolActive=False, bRoutineOverwatchHold=False,
                   bSelectedPatrolReaction=False, AmbushPreparationActions=0, PlayerState=NS(PlayerTurnCount=2),
                   PatrolAmbushPlanner=NS(HasActiveStaging=lambda:False, CanWaitForContact=lambda:False),
                   FocusHistoryIndex=h.GetCurrentHistoryIndex(), ContactSnapshotUnits=UCArray([NS(ObjectID=10)]),
                   RemainingRoutineContactChecks=64, RemainingContactLOS=128, BestLocations=UCArray(),
                   MissionRecorder=NS(QueueRoutineOverwatchMarker=lambda k,v:self.records.append((k,v))),
                   SendAction=self.actions, SendMove=self.moves, SearchReview=NS())
        env.update(changes)
        make = function_body(self.fx.controller, "MakeDecision")
        start = make.index("if (bContactSearch && bHavePlan && !bArea && BestUnit != none && RoutineOverwatch != none")
        end = make.index("if (bHavePlan && !bMove && !bArea && BestUnit != none && BestScore <= 5.0", start)
        body = make[start:end] + """
        if (bMove) { SendMove(BestUnit,BestPath); }
        else { SendAction(BestUnit,BestAction,BestTargetIndex); }
        return (BestAction.AbilityObjectRef.ObjectID,BestScore,bMove,BestPath);
        """
        run = compile_fragment("CompareAfterSearch",
            "BestUnit,BestAction,BestTargetIndex,BestScore,bMove,BestMovePlanner,BestPath",body,env)
        result = run(actor, action, 0, score, moved, "contact_search" if moved else "", UCArray(path))
        self.assertEqual(int(result is not None), self.actions.call_count+self.moves.call_count)
        return result

    def reason(self, value):
        """Inspect the emitted decision marker independently of command selection."""
        (key, detail), = self.records
        self.assertEqual("search_overwatch", key)
        self.assertIn("reason=" + value, detail)
        return detail

    def test_second_stationary_watch_after_silent_first_turn(self):
        """A verified prior reserve with no shot should allow the refill to compete."""
        h, f = prior_window()
        self.assertTrue(f["HadSilentOrder"](1, 2, 2, h.GetCurrentHistoryIndex()))
        self.assertEqual(0, f["Streak"]())
        self.assertEqual(1, self.fx.helpers["SearchReloadValue"](self.s, self.fx.reload(2), self.fx.weapon(2), 1))
        self.assertEqual((220, 8, False, []), self.select(prior=(h,f)))
        self.assertEqual((221, 5), (self.before[1].AbilityObjectRef.ObjectID, self.before[3]))
        detail = self.reason("paid_refill")
        for token in ("prior=1", "arm=221", "ammo=1 clip=6", "cost=1 standard_left=0", "lane=0"):
            self.assertIn(token, detail)
        self.assertEqual(1, self.fx.weapon(2).Ammo)
        self.assertEqual(["standard"], self.s.ActionPoints)
        self.assertEqual(0, self.actions.call_args.args[2])

    def test_missing_arm_gap_shot_or_rejection(self):
        """Acceptance alone does not establish a silent turn."""
        for mode in ("unarmed", "gap", "rejected", "fired"):
            with self.subTest(mode=mode):
                h, f = prior_window(mode)
                self.assertEqual(221, self.select(prior=(h,f))[0])
                status = f["PriorArmResult"](1,2,2,h.GetCurrentHistoryIndex())
                if mode == "rejected":
                    # No accepted command exists to explain in a later comparison.
                    self.assertEqual(-2, status)
                    self.assertEqual(0, f["PriorArmID"](2))
                    self.assertEqual([], self.records)
                else:
                    self.assertEqual(2 if mode == "fired" else -1, status)
                    self.reason("previous_reaction" if mode == "fired" else "prior_unconfirmed")
        self.probe.assert_not_called()

    def test_one_window_per_turn_and_invalidation(self):
        """Replans in a turn add no waits. A changed history or new turn drops the old evidence."""
        h, f = prior_window()
        index = h.GetCurrentHistoryIndex()
        self.assertFalse(f["AdvanceWindow"](h,1,2))
        self.assertEqual(1, f["PriorArmResult"](1,2,2,index))
        self.assertEqual(-2, f["PriorArmResult"](1,2,11,index))
        h.frames[index] = NS(GetContext=lambda:None)
        self.assertEqual(-1, f["PriorArmResult"](1,2,2,index))
        self.assertFalse(f["HadSilentOrder"](1,2,2,index))
        h, f = prior_window()
        f["NoteAccepted"](1,2,2,221,"Overwatch",h.GetCurrentHistoryIndex())
        self.assertEqual(-1, f["PriorArmResult"](1,2,2,h.GetCurrentHistoryIndex()))
        h, f = prior_window()
        h.add(evidence.rule("end"))
        h.add(evidence.rule("begin"), {1:NS(kind="player",PlayerTurnCount=3)})
        f["AdvanceWindow"](h,1,3)
        self.assertEqual(-2, f["PriorArmResult"](1,3,2,h.GetCurrentHistoryIndex()))
        self.assertEqual(0, f["PriorArmID"](2))

    def test_paid_does_not_replace_safe_progress_and_free_retains_points(self):
        """A real winning blue keeps its score. A cost-free refill can go first with AP intact."""
        self.fx.set_points(2, "standard", "standard")
        paid = self.select()
        self.assertTrue(paid[2])
        self.assertEqual(self.search.paths[2], paid[3])
        self.reason("search_progress")
        self.fx.reload(2).GetMyTemplate().AbilityCosts[:] = [self.fx.cost(free=True)]
        self.assertEqual((220, 21, False, []), self.select())
        self.assertIn("cost=0 standard_left=2", self.reason("free_refill"))
        self.assertEqual(["standard","standard"], self.s.ActionPoints)
        self.fx.weapon(2).Ammo = 6
        self.assertTrue(self.select()[2])

    def test_covered_lane_missing_information_and_exposure(self):
        """A clear covered line and an unknown sample both preserve the order for different reasons."""
        for lane, reason in ((41, "covered_lane"), (-1, "unknown_lane")):
            self.lane = lane
            self.assertEqual(221, self.select()[0])
            self.reason(reason)
        self.lane = 0
        self.risk = 25
        self.assertEqual(221, self.select()[0])
        self.assertIn("refill=5", self.reason("incumbent"))
        self.risk = 0
        self.assertEqual(221, self.select(RemainingContactLOS=0)[0])
        self.reason("unknown_lane")
        self.assertEqual(220, self.select()[0])

    def test_real_geometry_without_target_creation(self):
        """Bridge the existing native LOS fixture to the same decision for every lane state."""
        geo = repeat.RepeatDecision()
        geo.setUp()

        def sample(*_):
            """Read the real group/coverage estimator with native geometry doubled."""
            return geo.contact.RepeatLaneGroup(geo.s, geo.fx.shot, geo.start, geo.c.index,
                                               geo.c.known, 128, 120)[0]

        self.probe.side_effect = sample
        for state, expected, reason in (("occluded",220,"paid_refill"), ("clear",221,"covered_lane"),
                                        ("peek",221,"unknown_lane"), ("missing",221,"unknown_lane")):
            with self.subTest(state=state):
                geo.fx.lanes[geo.start,10] = state
                self.assertEqual(expected, self.select()[0])
                self.reason(reason)

    def test_no_new_order_from_unavailable_or_mismatched_refill(self):
        """Cover source, target, cost, cache bounds and ordinary action gating."""
        for kind in ("missing", "foreign", "other_target", "extra", "one_round", "unknown", "weapon", "duplicate"):
            with self.subTest(kind=kind):
                self.setUp()
                candidate = self.fx.caches[2][0]
                if kind == "missing":
                    candidate.AvailableCode = "AA_CannotAfford_ActionPoints"
                if kind == "foreign":
                    self.fx.reload(2).OwnerStateObject.ObjectID = 1
                if kind == "other_target":
                    candidate.AvailableTargets[0].PrimaryTarget.ObjectID = 1
                if kind == "extra":
                    candidate.AvailableTargets[0].AdditionalTargets.append(NS(ObjectID=25))
                if kind == "one_round":
                    self.fx.weapon(2).clip = 1
                if kind == "unknown":
                    self.fx.weapon(2).upgrade_names[:] = ["Loader"]
                if kind == "weapon":
                    self.fx.reload(2).SourceWeapon.ObjectID = 110
                if kind == "duplicate":
                    self.fx.caches[2].append(candidate)
                self.assertEqual(221, self.select()[0])
                self.reason(dict(one_round="not_last_round", unknown="unknown_cost",
                                 duplicate="ambiguous_reload").get(kind, "missing_pair"))

    def test_pressure_real_patrol_and_urgent_guards(self):
        """A verified staging wait or higher-priority decision cannot be changed here."""
        patrol = evidence.CLASSES.joinpath("APX_PatrolAmbushPlanner.uc").read_text()
        wait = compile_fragment("CanWaitWindow","bEnabled,bWindowExpired,bStaged,bArmed,Moves,Reactions,WaitsCompleted,MaxTurns",
                                function_body(patrol, "CanWaitWindow"),dict(Clamp=lambda n,a,b:min(b,max(a,n))))
        for turn in range(4):
            planner=NS(HasActiveStaging=lambda:False,CanWaitForContact=lambda:wait(True,False,True,True,1,1,turn,7))
            self.assertEqual(221 if turn<3 else 220, self.select(PatrolAmbushPlanner=planner)[0])
        for flags in (dict(bContactSearch=False),dict(bContactSnapshotComplete=False),dict(bPatrolActive=True),
                      dict(bAnyReadyObjective=True),dict(bSquadUrgentHealAvailable=True),dict(bSearchPressure=True),
                      dict(AmbushPreparationActions=1),dict(CivilianMargin=2)):
            self.assertEqual(221, self.select(**flags)[0])
            self.assertFalse(self.records)
        for flag in ("hazard","contact"):
            setattr(self, flag, True)
            self.assertEqual(221, self.select()[0])
            self.reason("priority_or_contact")
            setattr(self, flag, False)

    def test_invalidate_before_submission(self):
        """A rebuild or replaced frame during the probe vetoes both selections."""
        for change in ("frame", "world"):
            with self.subTest(change=change):
                self.setUp()

                def invalidate(*_):
                    """Invalidate just one of the two current-state guards."""
                    if change == "frame":
                        self.live=False
                    else:
                        self.world.NumRebuilds += 1
                    return 0

                self.probe.side_effect = invalidate
                self.assertIsNone(self.select())
                self.assertFalse(self.records)

    def test_capacity_cost_and_response_value(self):
        """Exercise exact thresholds of the translated scorer without requesting any order."""
        self.select()
        price = self.value
        self.assertEqual(4, price(1,2,1,0,0,0,False))
        self.assertEqual(8, price(1,6,1,0,0,0,False))
        self.assertEqual(10, price(1,6,1,1,0,0,False))
        self.assertEqual(21, price(1,6,0,1,-1,-1,True))
        for args in ((1,1,1,0,0,0,False),(1,6,2,0,0,0,False),(1,6,1,1,0,0,True),
                     (1,6,1,0,-1,0,False),(1,6,1,1,0,-1,False),(1,6,0,0,0,0,False)):
            self.assertEqual(-1, price(*args))

class SearchContracts(unittest.TestCase):
    """Check stock compiler restrictions and optional private SDK declarations."""

    def test_controller_and_reader_source(self):
        """Apply the public portion of the SDK reference audit to both changed implementations."""
        for name in ("APX_Controller.uc", "APX_RoutineOverwatchEvidence.uc"):
            source = (evidence.CLASSES / name).read_text(encoding="utf-8-sig")
            for check in (CHECKS.escaped_macro_prefixes, CHECKS.forbidden_out_booleans,
                          CHECKS.forbidden_bare_stop_calls, CHECKS.invalid_cover_query_arguments,
                          CHECKS.multiline_empty_log_conditions):
                self.assertEqual([], check(source), (name, check.__name__))
        decision = decision_flow(repeat.CONTROLLER)
        review = decision.index("bPreferRefill = CompareSearchRefill(")
        self.assertLess(decision.index("bCandidateMove = ChooseContactSearchMove("), review)
        self.assertLess(review, decision.index("CompareDetonationExits(", review))
        self.assertLess(review, decision.index("ActivateAbility_ReturnContext(", review))
        self.assertEqual(1, decision.count("ActivateAbility_ReturnContext("))

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
    def test_native_availability_and_ap_spend(self):
        """Verify the two different boundaries for availability and actual AP consumption."""
        root = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"])) / "XComGame" / "Classes"
        ability = (root / "XComGameState_Ability.uc").read_text(encoding="latin-1")
        update = function_body(ability, "UpdateAbilityAvailability")
        self.assertLess(update.index("CanActivateAbility("), update.index("GatherAbilityTargets("))
        points = (root / "X2AbilityCost_ActionPoints.uc").read_text(encoding="latin-1")
        self.assertIn("kUnit.NumActionPoints(AllowedTypes[i])", function_body(points,"CanAfford"))
        self.assertIn("if (bFreeCost", function_body(points,"ApplyCost"))
        unit = (root / "XComGameState_Unit.uc").read_text(encoding="latin-1")
        self.assertIn("NumReserveActionPoints(", unit)
