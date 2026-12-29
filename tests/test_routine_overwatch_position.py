"""#265 exercises the ordinary Overwatch decision with controlled native geometry.

The fixture runs the production comparison, route capture and final selection
blocks. SDK doubles own legality, visibility, cover and range observations.
"""
from decision_flow import decision_flow
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray, UnitFixture
from test_melee_additional_contact import CONTACT, ContactFixture, Tile, ref
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_routine_overwatch_evidence import adapt_markers
from test_ui_gating import function_body
from uc_math import load_uc_function


CONTROLLER = CLASSES / "APX_Controller.uc"
MISSION = CLASSES / "APX_MissionPlanner.uc"


class RoutineOverwatchPositionTests(unittest.TestCase):
    """Keep visibility, cost and tactical choices independently configurable."""

    def setUp(self):
        """Create one clear short route and two distinct authorized hostile groups."""
        self.start, self.end = Tile(1, 2, 0), Tile(2, 2, 0)
        soldier = UnitFixture(1, "Shooter")
        soldier.GetVisibilityRadius = lambda: 10
        soldier.CanTakeCover = lambda: True
        self.path_cost = Mock(return_value=4.0)
        soldier.GetVisualizer = lambda: NS(m_kReachableTilesCache=NS(GetPathCostToTile=self.path_cost),
                                           GetMobility=lambda: 12.0)
        target = UnitFixture(10, "OtherPatrol", 9, "Alien")
        self.contacts = ContactFixture(soldier, target, [self.start, self.end])
        target.TileLocation = Tile(6, 3, 0)
        target.UnitSize = 1
        self.contacts.configure_member(target)
        self.soldier = soldier
        self.lanes = {(tile, unit): "clear" for tile in (self.start, self.end) for unit in (10, 25)}
        self.lanes[self.end, 25] = "occluded"
        self.uncovered = set()
        self.out_of_range = set()
        self.use_move = Mock(return_value=True)
        self.use_action = Mock(return_value=True)
        self.priority = Mock(return_value=False)
        self.native_hazard = Mock(return_value=False)
        self.moves = Mock()
        self.arms = Mock()
        self.recorder = NS(QueueRoutineOverwatchMarker=Mock())
        self.template = NS(AbilityTargetStyle=NS(Class="single"))
        self.shot = NS(GetMyTemplate=lambda: self.template, GetValidWeaponRange=self.weapon_range)
        self.cost = NS(AllowedTypes=UCArray(["standard"]), GetPointCost=Mock(return_value=1))
        arm_template = NS(AbilityCosts=UCArray([self.cost]))
        self.contacts.objects[120] = NS(GetMyTemplate=lambda: arm_template)
        self.arm = NS(AbilityObjectRef=ref(120), AvailableCode="AA_Success")
        self.contact_api = self.bind_geometry()
        self.evaluate = self.bind_controller()

    def weapon_range(self, _min_range, _max_range):
        """Supply the SDK's distance values for the actual reaction template."""
        return 0.0, 1000.0

    def in_range(self, _soldier, enemy, tile, _target_tile, _min_range, _max_range):
        """Keep native range independent from whether a building blocks the shot."""
        return (tile, enemy.ObjectID) not in self.out_of_range

    def visibility(self, shooter_id, tile, enemy_id, result, epoch):
        """Return a known occlusion separately from failed and peek-only previews."""
        if (shooter_id, epoch) != (self.soldier.ObjectID, self.contacts.index):
            raise AssertionError("Visibility reused beyond the owned current state")
        state = self.lanes[tile, enemy_id]
        result.bClearLOS = state in ("clear", "peek")
        result.bVisibleDefaultToDefault = state == "clear"
        result.bBeyondSightRadius = state == "truncated"
        result.DefaultTargetDist = 300 ** 2
        return state != "missing"

    def cover(self, enemy_tile, own_tile, _angle):
        """Read directional protection independently of obstruction."""
        return "none" if (own_tile, enemy_tile) in self.uncovered else "half"

    def bind_geometry(self):
        """Bind the actual read-only UnrealScript methods and their scalar outputs."""
        source = CONTACT.read_text(encoding="utf-8-sig")
        self.trace = Mock(side_effect=self.visibility)
        rules = NS(VisibilityMgr=NS(GetVisibilityInfoFromRemoteLocation=self.trace))
        world = NS(IsTileOutOfRange=lambda _: False, GetPositionFromTileCoordinates=lambda tile: tile,
                   GetCoverTypeForTarget=self.cover)
        env = dict(XWORLD=world, TACTICALRULES=rules, XCOMHISTORY=self.contacts.history,
                   Helpers=NS(IsUnitInRangeFromLocations=self.in_range), INDEX_NONE=-1,
                   METERSTOUNITS=lambda meters: meters * 100, FMin=min, CT_None="none", NS=NS,
                   XComGameState_Unit=lambda obj: obj if isinstance(obj, UnitFixture) else None,
                   eReturnType_Reference="reference",
                   Combat=NS(IsReclaimableControlledSquadmate=lambda *_: False),
                   FullIntel=self.contacts.full_intel,
                   SupportsAnchorVisibility=self.contacts.uc.SupportsAnchorVisibility,
                   HasRoutinePairBudget=self.contacts.uc.HasRoutinePairBudget,
                   CompareSharedApproach=lambda *_: 0,  # no second local actor in this fixture
                   VerifiedMeleeContactGroup=self.contacts.uc.VerifiedMeleeContactGroup,
                   WasMeleeGroupApproaching=self.contacts.uc.WasMeleeGroupApproaching)
        signatures = (
            ("ReadRoutineReactionLane", "Soldier,Enemy,Position,HistoryIndex,MinRange,MaxRange,RemainingLOS"),
            ("ReadRoutineReactionGroups", "Soldier,Position,KnownUnits,HistoryIndex,MinRange,MaxRange,"
                                           "RemainingDetectors,RemainingLOS,Groups,UncoveredLanes=0"),
            ("IsNarrowerRoutineReaction", "Better,Other,BetterUncovered,OtherUncovered,ApproachingGroupID"),
            ("CompareRoutineReactionPositions", "Soldier,ReactionShot,Destination,HistoryIndex,"
                                                "VerifiedPatrolGroupID,KnownUnits,RemainingDetectors,RemainingLOS"),
        )
        for name, args in signatures:
            body = function_body(source, name)
            for class_name, adapter in (("Helpers", "Helpers"), ("APX_CombatPlanner", "Combat")):
                body = body.replace(f"class'{class_name}'.static.", adapter + ".")
            body = body.replace("class'APX_FullIntel'.default.", "FullIntel.")
            if name == "ReadRoutineReactionLane":
                body = "Visibility = NS();" + body
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS);", body)
            if name == "ReadRoutineReactionGroups":
                body = "CoverAngle = 0.0;" + body
                body = body.replace("Lane = ReadRoutineReactionLane", "Lane, RemainingLOS = ReadRoutineReactionLane")
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingDetectors, RemainingLOS, UncoveredLanes);", body)
            if name == "CompareRoutineReactionPositions":
                body = "ApproachingGroupID = 0; MinRange = 0; MaxRange = 0;" + body
                body = body.replace("ReactionShot.GetValidWeaponRange(", "MinRange, MaxRange = ReactionShot.GetValidWeaponRange(")
                body = re.sub(r"if \(!ReadRoutineReactionGroups\((.*?)\)\)",
                              r"Complete, RemainingDetectors, RemainingLOS, GroupsUncovered = ReadRoutineReactionGroups(\1); "
                              r"if (!Complete)", body, flags=re.S)
                for position in ("Now", "Move"):
                    body = body.replace(f"{position}Groups, {position}Uncovered);",
                                        f"{position}Groups); {position}Uncovered = GroupsUncovered;")
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingDetectors, RemainingLOS, Evidence);", body)
                body = body.replace("Evidence = \"groups_now=", "Detail = \"groups_now=", 1)
                body = body.replace('@ "prior_approach_group=" $ ApproachingGroupID;',
                                    '@ "prior_approach_group=" $ ApproachingGroupID; Evidence = Detail;')
            env[name] = compile_fragment(name, args, body, env)
        return NS(**env)

    def project_ap(self, _soldier, points):
        """Model a confirmed blue move leaving one standard point."""
        points.AddItem("standard")
        return True

    def bind_hazard(self):
        """Run the existing hazard predicate with independent native tile hazards."""
        source = (CLASSES / "APX_HazardKnowledge.uc").read_text(encoding="utf-8-sig")
        body = function_body(source, "HasBlockingHazard").replace("class'XComPath'.static.", "Path.")
        return compile_fragment("HasBlockingHazard", "UnitState,Tile", body,
            dict(Path=NS(TileContainsHazard=self.native_hazard), IsHarmfulPoisonCloudAtTile=lambda *_: False))

    def bind_controller(self):
        """Run production AP affordability, hazard qualification and the comparison entry."""
        self.controller = CONTROLLER.read_text(encoding="utf-8-sig")
        mission = MISSION.read_text(encoding="utf-8-sig")
        body = function_body(mission, "ReadDetonationPathAP")
        path_ap = compile_fragment("ReadDetonationPathAP", "Cache,Path,Mobility,MaxAP,CacheLimit=0", body, {})
        body = function_body(mission, "CanAttackWithActionPoints")
        body = body.replace("foreach Ability.GetMyTemplate().AbilityCosts(Cost)",
                            "for Cost in Ability.GetMyTemplate().AbilityCosts")
        body = body.replace("for (TypeIndex = 0; TypeIndex < APCost.AllowedTypes.Length; ++TypeIndex)",
                            "for TypeIndex in range(APCost.AllowedTypes.Length)")
        body = body.replace("for (PointIndex = 0; PointIndex < Points.Length; ++PointIndex)",
                            "for PointIndex in range(Points.Length)")
        can_afford = compile_fragment("CanAttackWithActionPoints", "Ability,UnitState,Points",
                                      body, dict(X2AbilityCost_ActionPoints=lambda cost: cost))
        body = function_body(self.controller, "EvaluateRoutineOverwatchPosition")
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("class'APX_CombatPlanner'.static.", "Combat.")
        body = body.replace("class'X2AbilityTarget_Single'", '"single"')
        body = body.replace("return 0;", "return (0, RemainingDetectors, RemainingLOS, Evidence);")
        body = body.replace("ContactUnits, RemainingDetectors, RemainingLOS, Evidence);",
                            "ContactUnits, RemainingDetectors, RemainingLOS);")
        return compile_fragment("EvaluateRoutineOverwatchPosition",
            "Soldier,Candidate,HistoryIndex,VerifiedPatrolGroupID,ContactUnits,RemainingDetectors,RemainingLOS",
            "StartRisk = 0; EndRisk = 0;" + body,
            dict(XCOMHISTORY=self.contacts.history, XComGameState_Ability=lambda obj: obj, XGUnit=lambda obj: obj,
                 Mission=NS(HasActiveMissionDeadline=self.priority, HasBleedingSquadmate=lambda _: False,
                            ShouldEvacuate=lambda _: False, ActionPointsAfterBlueMove=self.project_ap,
                            CanAttackWithActionPoints=can_afford, ReadDetonationPathAP=path_ap),
                 Combat=NS(ResolveStockReactionShot=lambda *_: self.shot), Contact=self.contact_api,
                 Hazard=NS(HasBlockingHazard=self.bind_hazard()),
                 ReadDetonationMoveIncrease=lambda *_: -1, CanUseMove=self.use_move, CanUseAction=self.use_action))

    def position(self):
        """Represent one saved already-eligible route for the native arming action."""
        return NS(UnitID=self.soldier.ObjectID, ArmAction=self.arm, TargetIndex=0,
                  Path=UCArray([self.start, self.end]), RouteGoal=self.end, MoveScore=24.0,
                  RouteEvidence="status=0 reason=clear_current_snapshot_only route_source=local")

    def compare(self, pairs=12, los=12, patrol=0):
        """Read both endpoints through the bounded production entry."""
        return self.evaluate(self.soldier, self.position(), self.contacts.index, patrol,
                             self.contacts.known, pairs, los)

    def capture(self, decision, proposed, starts_move, first_blue):
        """Run the actual capture of the one same-soldier route after regular scoring."""
        start = decision.index("if (UnitOverwatchPosition.UnitID > 0 && bCandidateMove")
        end = decision.index("bCompareTimedObjective =", start)
        return compile_fragment("CaptureRoutinePosition", "OverwatchPosition", decision[start:end] +
            "return OverwatchPosition;", dict(
                UnitOverwatchPosition=NS(UnitID=self.soldier.ObjectID, ArmAction=self.arm, TargetIndex=0),
                bCandidateMove=True, MissionMovePlanner="mission", iCandidateRoutine=1,
                bPenalizedMissionMove=False, iCandidateFirstBlue=first_blue, iCandidateEmergencyRoute=0,
                CandidateContactEvidence=proposed.RouteEvidence, bMissionMoveAccepted=starts_move,
                BestUnit=self.soldier, UnitState=self.soldier, bMove=False, bArea=False, BestAction=self.arm,
                CandidatePath=proposed.Path, CandidateRouteGoal=proposed.RouteGoal, Score=proposed.MoveScore,
                InStr=lambda haystack, needle: haystack.find(needle)))(NS(UnitID=0))

    def choose(self, starts_move=True, civilian_margin=-1, phase="none", last_hold_turn=0, first_blue=1):
        """Exercise the production final winner and the boundary of its two native submissions."""
        main = function_body(self.controller, "MakeDecision")
        start = main.index("if (bContactSnapshotComplete && PatrolAmbushPlanner.CurrentPhase()")
        end = main.index('if (MissionRecorder != none && BudgetPreparationObservation != "")', start)
        body = adapt_markers(main[start:end]).replace("'none'", "InactivePhase").replace(
            "RoutinePositionChoice = EvaluateRoutineOverwatchPosition(",
            "RoutinePositionChoice, RemainingRoutineContactChecks, RemainingContactLOS, RoutinePositionEvidence "
            "= EvaluateRoutineOverwatchPosition(").replace("RemainingContactLOS, RoutinePositionEvidence);",
                                                           "RemainingContactLOS);")
        # A native action driver receives exactly the move or action selected by the real block.
        body += ("if (bMove) { SubmitMove(BestUnit, BestPath); }"
                 "else { SubmitArm(BestUnit, BestAction, BestTargetIndex); }"
                 "return (bMove, BestScore, bSelectedFirstBlue, bRoutineOverwatchHold);")
        candidate = self.position()
        captured = self.capture(main, candidate, starts_move, first_blue=first_blue)
        routine = load_uc_function(CONTROLLER, "IsRoutineOverwatchContext")
        parameters = ("bMove,CivilianMargin,RoutinePositionHoldTurn,BestAction,BestTargetIndex,"
                      "BestMovePlanner,BestPath,BestMissionContactEvidence,BestScore,bSelectedFirstBlue,bSelectedRoute")
        prefix = "bRoutineOverwatchHold = false; RemainingRoutineContactChecks = 12; RemainingContactLOS = 12;"
        return compile_fragment("RoutinePositionDecision", parameters, prefix + body, dict(
                IsRoutineOverwatchContext=routine, bContactSnapshotComplete=True, InactivePhase="none",
                PatrolAmbushPlanner=NS(HasActiveStaging=lambda: False, CurrentPhase=lambda: phase),
                AmbushPreparationActions=0, bSquadOverwatchSafe=True, bCombatThreats=False, bPatrolActive=False,
                bAnyReadyObjective=False, bSquadUrgentHealAvailable=False, bHavePlan=True, bArea=False,
                BestUnit=self.soldier, OverwatchPosition=captured, bPreContactChoice=False,
                FocusHistoryIndex=self.contacts.index, AmbushPatrolRef=ref(0), ContactSnapshotUnits=self.contacts.known,
                MeaningfulActionsThisTurn=0 if starts_move else 1,
                RoutinePositionHoldPlayerID=1, PlayerRef=ref(1), PlayerState=NS(PlayerTurnCount=7),
                EvaluateRoutineOverwatchPosition=self.evaluate, MissionRecorder=self.recorder,
                SubmitMove=self.moves, SubmitArm=self.arms, FMax=max))(
            starts_move, civilian_margin, last_hold_turn, self.arm, 0, "mission",
            UCArray(candidate.Path), candidate.RouteEvidence, 24.0 if starts_move else 2.0,
            starts_move and first_blue > 0, starts_move)

    def test_move_retains_one_of_two_groups_and_one_ap_for_native_arm(self):
        """The normal comparison picks the blue reposition and leaves the next AP for Overwatch."""
        self.assertEqual((True, 24.0, False, False), self.choose(starts_move=False))
        self.moves.assert_called_once_with(self.soldier, [self.start, self.end])
        self.arms.assert_not_called()
        self.assertIn("groups_now=2 groups_after=1", self.recorder.QueueRoutineOverwatchMarker.call_args.args[1])
        self.assertEqual((True, 24.0, False, False), self.choose())

    def test_clear_ordinary_winner_needs_no_second_blue_ticket(self):
        """A clear movement winner can compete without promoting an outscored uncertain route."""
        decision = function_body(self.controller, "MakeDecision")
        position = self.position()
        self.assertEqual(0, self.capture(decision, position, starts_move=False, first_blue=0).UnitID)
        self.assertEqual(self.soldier.ObjectID, self.capture(decision, position, starts_move=True, first_blue=0).UnitID)
        self.assertEqual((True, 24.0, False, False), self.choose(first_blue=0))
        position.RouteEvidence = "status=-1 reason=decision_budget"
        self.assertEqual(0, self.capture(decision, position, starts_move=True, first_blue=1).UnitID)

    def test_native_dash_or_unmeasured_path_never_earns_reaction_credit(self):
        """Use the verified one-AP cost on all steps of the existing path."""
        for cost in (0.0, 12.1):
            with self.subTest(cost=cost):
                self.path_cost.return_value = cost
                self.assertEqual((0, 12, 12, "native_blue_cost_unavailable"), self.compare())
        self.trace.assert_not_called()

    def test_range_and_native_occlusion_are_distinct_from_unknown_geometry(self):
        """A verified blocked lane differs from a missing result and costs one sample."""
        enemy = self.contacts.detector
        read = self.contact_api.ReadRoutineReactionLane
        args = (self.soldier, enemy, self.end, self.contacts.index, 0, 1000, 4)
        self.out_of_range.add((self.end, enemy.ObjectID))
        self.assertEqual((0, 4), read(*args))
        self.trace.assert_not_called()
        self.out_of_range.clear()
        self.assertEqual((0, 3), read(*args))
        for state in ("missing", "peek", "truncated"):
            with self.subTest(state=state):
                self.lanes[self.end, enemy.ObjectID] = state
                self.assertEqual((-1, 3), read(*args))

    def test_narrower_position_must_preserve_a_group_and_protection(self):
        """A lower count alone is insufficient if a different group replaces a kept lane."""
        prefer = self.contact_api.IsNarrowerRoutineReaction
        other = UCArray([41, 42])
        self.assertTrue(prefer(UCArray([41]), other, 0, 0, 0))
        self.assertFalse(prefer(UCArray([43]), other, 0, 0, 0))
        self.assertFalse(prefer(UCArray([41]), other, 1, 0, 0))
        self.assertFalse(prefer(UCArray([41]), other, 0, 0, 42))

    def test_new_unknown_ray_or_lost_ap_keeps_the_ordinary_order(self):
        """An unsupported reaction never makes an otherwise losing move win."""
        self.lanes[self.end, 25] = "peek"
        self.assertEqual((False, 2.0, False, False), self.choose(starts_move=False))
        self.assertEqual(4, self.trace.call_count)
        self.trace.reset_mock()
        self.lanes[self.end, 25] = "occluded"
        self.cost.GetPointCost.return_value = 2
        self.assertEqual((False, 2.0, False, False), self.choose(starts_move=False))
        self.trace.assert_not_called()
        self.moves.assert_not_called()
        self.assertIn("reaction_ap_after_move_unavailable", self.recorder.QueueRoutineOverwatchMarker.call_args.args[1])

    def test_cover_that_blocks_all_lanes_keeps_the_current_overwatch_position(self):
        """A usable current lane may win once, while a recent voluntary hold restores routine travel."""
        self.lanes[self.end, 10] = "occluded"
        self.assertEqual((False, 3.0, False, True), self.choose())
        self.arms.assert_called_once_with(self.soldier, self.arm, 0)
        self.native_hazard.assert_called_once_with(self.soldier, self.start)
        self.assertEqual((True, 24.0, True, False), self.choose(last_hold_turn=6))

    def test_acid_at_origin_keeps_the_selected_safe_exit(self):
        """A usable reaction lane never substitutes for the chosen escape from acid."""
        self.lanes[self.end, 10] = "occluded"
        self.native_hazard.side_effect = lambda soldier, tile: soldier == self.soldier and tile == self.start
        self.assertEqual((True, 24.0, True, False), self.choose())
        self.moves.assert_called_once_with(self.soldier, [self.start, self.end])
        self.arms.assert_not_called()
        self.native_hazard.assert_called_once_with(self.soldier, self.start)
        self.trace.assert_not_called()
        self.assertIn("origin_hazard", self.recorder.QueueRoutineOverwatchMarker.call_args.args[1])

    def test_only_accepted_hold_spends_the_consecutive_turn_allowance(self):
        """A native rejection does not consume the optional hold."""
        decision = decision_flow(self.controller)
        start = decision.index("if (bSuccess && bRoutineOverwatchHold)")
        end = decision.index("`log(\"Ability\"", start)
        after = compile_fragment("RecordPositionHold", "bSuccess,bRoutineOverwatchHold",
            "RoutinePositionHoldPlayerID = RoutinePositionHoldTurn = 0;" + decision[start:end]
            + "return (RoutinePositionHoldPlayerID, RoutinePositionHoldTurn);",
            dict(PlayerRef=ref(1), PlayerState=NS(PlayerTurnCount=7)))
        self.assertEqual((1, 7), after(True, True))
        self.assertEqual((0, 0), after(False, True))
        self.assertEqual((0, 0), after(True, False))

    def test_pressure_and_active_patrol_keep_the_original_native_order(self):
        """Phase-none comparison yields when the squad has an urgent decision."""
        self.assertEqual((True, 24.0, True, False), self.choose(civilian_margin=2))
        self.assertEqual((True, 24.0, True, False), self.choose(phase="setup"))
        self.priority.return_value = True
        self.assertEqual((True, 24.0, True, False), self.choose())
        self.trace.assert_not_called()

    def test_geometry_budget_protection_and_actual_patrol_motion(self):
        """Only fully sampled narrower lanes earn preference, with protection and prior approach retained."""
        self.assertEqual((0, 3, 12, "geometry_unconfirmed"), self.compare(pairs=3))
        self.trace.assert_not_called()
        self.assertEqual(0, self.compare(los=3)[0])
        self.uncovered.add((self.end, self.contacts.target.TileLocation))
        self.assertEqual(0, self.compare()[0])
        self.uncovered.clear()
        self.assertEqual(1, self.compare()[0])
        choice, _, _, evidence = self.compare(patrol=42)
        self.assertEqual(0, choice)
        self.assertIn("prior_approach_group=42", evidence)


if __name__ == "__main__":
    unittest.main()
