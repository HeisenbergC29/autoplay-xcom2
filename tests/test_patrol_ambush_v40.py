"""#88 bounded pre-contact staging, native opener/OW policy and lifecycle.

Numeric policy tests execute helper bodies from REAL UnrealScript via uc_math.
Source contracts check dispatch wiring. These are not Windows/game tests.
"""
from copy import copy
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from uc_math import load_uc_function
from test_ui_gating import CHECKS, function_body

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "AutoplayXCom2/Src/AutoplayXCom2/Classes"
AMBUSH = SRC / "APX_PatrolAmbushPlanner.uc"
CONTACT = SRC / "APX_ContactEnvelope.uc"
CONTROLLER = SRC / "APX_Controller.uc"
SQUAD = SRC / "APX_SquadPlanner.uc"
INI = ROOT / "AutoplayXCom2/Config/XComAutoplayXCom2.ini"


class PatrolAmbushNumericPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stage = staticmethod(load_uc_function(AMBUSH, "CanStage"))
        cls.defer = staticmethod(load_uc_function(AMBUSH, "CanDeferOpener"))
        cls.rank = staticmethod(load_uc_function(AMBUSH, "VariantPositionScore"))
        cls.wait = staticmethod(load_uc_function(AMBUSH, "CanWaitWindow"))

    def test_precontact_staging_requires_native_move_and_unused_blue_ap(self):
        self.assertTrue(self.stage(True, False, False, True, 2, 0, 3, 0, 2))
        self.assertTrue(self.stage(True, False, False, True, 2, 2, 3, 1, 2))
        native_stage = load_uc_function(SQUAD, "CanStageMove")
        self.assertTrue(native_stage(2, 1, False))
        self.assertFalse(native_stage(2, 2, False))
        self.assertFalse(native_stage(1, 1, False))
        for args in (
            (False, False, False, True, 2, 0, 3, 0, 2),
            (True, True, False, True, 2, 0, 3, 0, 2),
            (True, False, True, True, 2, 0, 3, 0, 2),
            (True, False, False, False, 2, 0, 3, 0, 2),
            (True, False, False, True, 1, 0, 3, 0, 2),
            (True, False, False, True, 2, 3, 3, 0, 2),
            (True, False, False, True, 2, 0, 3, -1, 2),
            (True, False, False, True, 2, 0, 3, 2, 2),
        ):
            with self.subTest(args=args):
                self.assertFalse(self.stage(*args))

    def test_after_actual_setup_or_armed_overwatch_one_wait_window_is_bounded(self):
        # The same native turn clock applies whether the preparation was a
        # blue move or a genuinely submitted affordable overwatch.
        self.assertTrue(self.wait(True, False, True, False, 1, 0, 1, 2))
        self.assertTrue(self.wait(True, False, False, True, 0, 2, 1, 2))
        self.assertTrue(self.wait(True, False, True, False, 1, 0, 0, 2))
        for args in (
            (True, False, True, False, 0, 0, 1, 2),
            (True, False, False, False, 1, 0, 1, 2),
            (True, False, True, False, 1, 0, -1, 2),
            (True, False, False, True, 0, 1, 2, 2),
            (True, True, True, False, 1, 0, 1, 2),
            (False, False, True, False, 1, 0, 1, 2),
        ):
            with self.subTest(args=args):
                self.assertFalse(self.wait(*args))

    def test_competing_lanes_unknown_contact_and_exposure_have_real_ranking(self):
        safe_three = self.rank(6.0, 3, True, 12.0, 0.0, 0, 8.0)
        safe_one = self.rank(6.0, 1, False, 12.0, 0.0, 0, 8.0)
        unknown_three = self.rank(6.0, 3, True, 12.0, 0.0, -1, 8.0)
        exposed_three = self.rank(6.0, 3, True, 12.0, 10.0, 0, 8.0)
        self.assertEqual(safe_three, 84.0)
        self.assertEqual(safe_one, 64.0)
        self.assertEqual(unknown_three, 76.0)
        self.assertEqual(exposed_three, 69.0)
        self.assertGreater(safe_three, unknown_three)
        self.assertGreater(unknown_three, safe_one)
        self.assertLess(self.rank(6, 3, True, 12, 0, 1, 8), -1000)
        self.assertLess(self.rank(0, 3, True, 12, 0, 0, 8), -1000)
        self.assertLess(self.rank(6, 0, True, 12, 0, 0, 8), -1000)

    def test_only_legal_current_opener_with_support_can_delay_direct_shot(self):
        self.assertTrue(self.defer(True, False, False, 250.0, 2, 0, 3, 60.0))
        self.assertTrue(self.defer(True, False, True, 55.0, 2, 1, 3, 60.0))
        for args in (
            (False, False, False, 10.0, 3, 0, 3, 60.0),
            (True, True, False, 10.0, 3, 0, 3, 60.0),
            (True, False, False, 10.0, 1, 0, 3, 60.0),
            (True, False, False, 10.0, 3, 3, 3, 60.0),
            (True, False, True, 61.0, 3, 1, 3, 60.0),
            (True, False, True, 250.0, 3, 1, 3, 60.0),
        ):
            with self.subTest(args=args):
                self.assertFalse(self.defer(*args))

    def test_explosive_scenery_and_uninspected_cover_can_lose_to_safe_lane(self):
        safe_one = self.rank(6, 1, False, 12, 0, 0, 8, 0)
        dangerous_three = self.rank(6, 3, True, 12, 0, 0, 8, 30)
        uninspected_three = self.rank(6, 3, True, 12, 0, 0, 8, 42)
        self.assertGreater(safe_one, dangerous_three)
        self.assertGreater(dangerous_three, uninspected_three)
        self.assertEqual(self.rank(6, 3, True, 12, 0, 0, 8, -10),
                         self.rank(6, 3, True, 12, 0, 0, 8, 0))

    def test_one_extra_lane_beats_cover_and_cover_still_breaks_equal_lanes(self):
        """Only the lane and directional cover differ between these positions."""
        covered = self.rank(6, 1, True, 0, 0, 0, 8)
        self.assertGreater(self.rank(6, 2, False, 0, 0, 0, 8), covered)
        self.assertGreater(covered, self.rank(6, 1, False, 0, 0, 0, 8))


class PatrolApproachSelection(unittest.TestCase):
    """Run the actual approach and lane scan with controlled paths and visibility."""

    def compile_lane_scan(self, source, world):
        """Adapt stock tile value copies and the LOS out parameter to the fixture."""
        body = function_body(source, "CountVariantLanes")
        body = body.replace("local int Index, Lanes;",
                            "Lanes = 0; Visibility = NS(DefaultTargetDist=0);")
        body = body.replace("for (Index = 0; Index < 3; ++Index)", "for Index in range(3)")
        body = body.replace("Variant = Target;", "Variant = copy(Target);")
        body = re.sub(r"return (0|Lanes);", r"return (\1, RemainingLOS);", body)
        return compile_fragment("CountVariantLanes", "Soldier,Position,Target,RemainingLOS", body,
                                dict(XWORLD=world, METERSTOUNITS=lambda x:x,
                                     Square=lambda x:x*x, NS=NS, copy=copy))

    def compile_approach(self, source, env):
        """Adapt the normal entry and its stock out parameters to Python."""
        body = function_body(source, "ChooseApproach")
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("class'APX_SquadPlanner'.static.", "Squad.")
        body = body.replace("for (Index = 0; Index < Sample; ++Index)", "for Index in range(Sample)")
        body = body.replace("/ Max(1, Sample - 1)", "// Max(1, Sample - 1)")
        body = body.replace("local array<TTile> Tiles, CandidatePath;",
                            "local array<TTile> Tiles; local array<TTile> CandidatePath;")
        body = body.replace("local array<float> MeleeThreatReaches, ThreatWeights;",
                            "local array<float> MeleeThreatReaches; local array<float> ThreatWeights;")
        body = body.replace("local AvailableAction OW;",
                            "OW = NS(AbilityObjectRef=NS(ObjectID=1)); OWTargetIndex = 0; OWCost = 1;"
                            "Angle = 0; ContactReason = '';")
        body = body.replace("Lanes = CountVariantLanes(", "Lanes, RemainingLOS = CountVariantLanes(")
        body = body.replace(
            'ContactStatus < 0 ? "setup_variant_unknown" : "setup_current_clear"',
            'SelectReason(ContactStatus < 0, "setup_variant_unknown", "setup_current_clear")')
        body = body.replace('Reason @ "lanes=" $ Lanes @ "directional_cover=" $ string(bCovered)',
                            'Reason + " lanes=" + str(Lanes) + " directional_cover=" + str(bCovered)')
        body = body.replace("return Path.Length > 1;", "return (Path, Score, Reason, RemainingLOS);")
        return compile_fragment(
            "ChooseApproach",
            "Soldier,KnownUnits,KnownInteractives,bSnapshotComplete,SnapshotReason,"
            "RemainingDetectors,RemainingTiles,RemainingLOS,Path,Score,Reason,"
            "RemainingConcealmentChecks,RemainingCoverChecks", body,
            dict(env, SelectReason=lambda condition, left, right: left if condition else right))

    def approach(self, *, exposed_lanes=2, exposed_first=False, exposed_risk=0,
                 exposed_path_safe=True, can_arm=True):
        """Execute the UC entry point against comparable endpoints near one waypoint."""
        start = NS(X=0, Y=0, Z=0)
        waypoint = NS(X=12, Y=0, Z=0)
        covered = NS(X=6, Y=1, Z=0)
        exposed = NS(X=6, Y=-1, Z=0)
        tiles = [exposed, covered] if exposed_first else [covered, exposed]
        exposed_samples = [(12, 0), (14, 0), (12, 2)][:exposed_lanes]

        def see(source, target, info):
            """Set native visibility for the waypoint and both lateral samples."""
            info.DefaultTargetDist = 1
            if source == covered:
                return target == waypoint
            return (target.X, target.Y) in exposed_samples

        world = NS(IsTileOutOfRange=lambda _: False, CanSeeTileToTile=Mock(side_effect=see),
                   GetPositionFromTileCoordinates=lambda tile: tile,
                   GetCoverTypeForTarget=lambda _, tile, angle: int(tile == covered))

        def build(tile, path):
            """Return the native two-tile path for the requested endpoint."""
            path.extend((start, tile))
            return True

        cache = NS(UpdateTileCacheIfNeeded=lambda: None,
                   GetAllPathableTiles=lambda found, _: found.extend(tiles),
                   GetPathCostToTile=lambda _: 4, BuildPathToTile=build)
        visualizer = NS(m_kReachableTilesCache=cache, GetMobility=lambda: 8)
        soldier = NS(TileLocation=start, GetMyTemplate=lambda: NS(UnitSize=1),
                     IsAbleToAct=lambda: True, NumActionPoints=lambda: 2,
                     NumAllReserveActionPoints=lambda: 0, GetVisibilityRadius=lambda: 20,
                     GetVisualizer=lambda: visualizer)
        source = CHECKS.without_comments(AMBUSH.read_text(encoding="utf-8-sig"))
        lane_count = self.compile_lane_scan(source, world)
        mission = NS(
            HasLegalMove=lambda _: True, ActionPointsAfterBlueMove=lambda *_: True,
            CanAttackWithActionPoints=lambda *_: can_arm,
            TileDistance=lambda a, b: abs(a.X - b.X),
            GetImmediateThreats=lambda *_: None, GetVisibleThreats=lambda *_: None,
            GetMeleeThreatReaches=lambda *_: None, GetThreatWeights=lambda *_: None,
            ExposureRisk=lambda _, tile, *args: exposed_risk if tile == exposed else 0,
            SquadPositionScore=lambda *_: 0,
        )
        squad = NS(
            IsLocalSoldier=lambda *_: True, FindOverwatch=lambda *_: True,
            CanStageMove=load_uc_function(SQUAD, "CanStageMove"),
            PreparationRiskAllowed=load_uc_function(SQUAD, "PreparationRiskAllowed"),
            PreparationPathIsSafe=lambda _, path, checks: exposed_path_safe or path[-1] != exposed,
        )

        def assess(_, path, units, interactives, complete, reason, mode, pairs, visited, los, result):
            """Give both paths the same completed contact status and cost."""
            return (0, pairs-1, visited-1, los, "clear")

        run = self.compile_approach(source,
            dict(NS=NS, CT_None=0, XWORLD=world,
                 XCOMHISTORY=NS(GetGameStateForObjectID=lambda _: NS()),
                 XGUnit=lambda x: x, XComGameState_Ability=lambda x: x, Mission=mission, Squad=squad,
                 Cover=NS(InspectRiskAtTile=lambda *_: 0),
                 Contact=NS(AssessRoute=assess, PathStatusPenalty=lambda _: 8),
                 CanStage=load_uc_function(AMBUSH, "CanStage"), CountVariantLanes=lane_count,
                 VariantPositionScore=load_uc_function(AMBUSH, "VariantPositionScore"),
                 Min=min, Max=max, FMax=max, Clamp=lambda val, low, high: min(high, max(low, val)),
                 Phase="approach", OwnedPlayerID=1, EnablePatrolAmbush=True,
                 PreparedMoves=0, MaxSetupActions=3, ConfirmedWaits=0, MaxSetupTurns=2,
                 MaxPatrolDistanceTiles=20, MaxPositionSamples=12, MinimumApproachGainTiles=1,
                 Waypoint=waypoint))
        result = run(soldier, UCArray(), UCArray(), True, "current", 2, 2, 6,
                     UCArray(), 0, "", 8, 8)
        return result, world.CanSeeTileToTile.call_count

    def test_e2e_two_lanes_win_regardless_of_sample_order(self):
        """The normal path selector returns and describes the unobstructed endpoint."""
        for exposed_first in (False, True):
            with self.subTest(exposed_first=exposed_first):
                (path, _, reason, los), reads = self.approach(exposed_first=exposed_first)
                self.assertEqual(-1, path[-1].Y)
                self.assertEqual("setup_current_clear lanes=2 directional_cover=False", reason)
                self.assertEqual((0, 6), (los, reads))

    def test_e2e_equal_lanes_exposure_or_unsafe_path_keep_covered_tile(self):
        """The usual pressure and route gates still dominate the lane bonus."""
        for options in (dict(exposed_lanes=1), dict(exposed_risk=3), dict(exposed_risk=7),
                        dict(exposed_path_safe=False)):
            with self.subTest(options=options):
                (path, _, reason, _), _ = self.approach(exposed_first=True, **options)
                self.assertEqual(1, path[-1].Y)
                self.assertEqual("setup_current_clear lanes=1 directional_cover=True", reason)

    def test_e2e_no_preparation_without_affordable_overwatch_after_move(self):
        """The entry point rejects staging before reading any firing lanes."""
        self.assertEqual((False, 0), self.approach(can_arm=False))


class PatrolAmbushSourceContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ambush = AMBUSH.read_text(encoding="utf-8-sig")
        cls.contact = CONTACT.read_text(encoding="utf-8-sig")
        cls.controller = CONTROLLER.read_text(encoding="utf-8-sig")
        cls.squad = SQUAD.read_text(encoding="utf-8-sig")

    def test_one_validated_shared_snapshot_exposes_current_waypoint(self):
        snapshot = function_body(self.contact, "BuildSnapshot")
        decision = function_body(self.controller, "MakeDecision")
        self.assertIn("PatrolGroup.ObjectID = 0", snapshot)
        self.assertIn("StoredPatrolEvidence(", snapshot)
        self.assertIn("PatrolGroup.ObjectID = Group.ObjectID", snapshot)
        self.assertIn("Group.CurrentTargetLocation", snapshot)
        self.assertIn("BestPatrolDistanceSq", snapshot)
        self.assertIn("PatrolDistanceSq < BestPatrolDistanceSq", snapshot)
        self.assertIn("Group.CurrentTargetLocation - ScoutPosition", snapshot)
        self.assertIn("AmbushPatrolRef, AmbushPatrolWaypoint", decision)
        self.assertIn("bContactSnapshotComplete", decision)
        self.assertIn("PatrolAmbushPlanner.Refresh(", decision)
        self.assertIn("if (!bPatrolRefreshed)", decision)
        self.assertNotIn("ComputeGroupPath(", self.ambush)
        self.assertNotIn("ShouldMoveToIntercept(", self.ambush)

    def test_bounded_setup_epoch_and_no_rearm_on_same_expired_waypoint(self):
        refresh = function_body(self.ambush, "Refresh")
        reset = function_body(self.ambush, "Reset")
        for key in ("OwnedHistory != `XCOMHISTORY", "OwnedStartIndex != StartIndex",
                    "OwnedBattleID != Battle.ObjectID", "OwnedPlayerID !=",
                    "HistoryIndex < LastHistory", "Turn < LastTurn",
                    "CurrentWaypoint != Waypoint", "Turn - StartTurn",
                    "bExpired = true", "setup_wait_limit", "urgent_mission_preempts",
                    "patrol_evidence_unknown"):
            self.assertIn(key, refresh)
        self.assertIn("verified_group_entered_contact", refresh)
        self.assertIn("GetImmediateThreats(", refresh)
        self.assertIn("CurrentEnemies.Length <= 24", refresh)
        self.assertIn("Group.m_arrMembers.Find('ObjectID',", refresh)
        self.assertIn("StartTurn = INDEX_NONE;", reset)
        self.assertIn("OrderedReactions = 0;", reset)
        bounded_wait = function_body(self.ambush, "CanWaitForContact")
        policy = function_body(self.ambush, "CanWaitWindow")
        self.assertIn("CanWaitWindow(", bounded_wait)
        self.assertIn("Phase == 'setup'", bounded_wait)
        self.assertIn("Phase == 'armed'", bounded_wait)
        self.assertIn("PreparedMoves, OrderedReactions", bounded_wait)
        self.assertIn("ConfirmedWaits", bounded_wait)
        self.assertIn("(Moves > 0 || Reactions > 0)", policy)
        self.assertIn("WaitsCompleted >= 0", policy)
        self.assertIn("WaitsCompleted < Clamp(MaxTurns", policy)
        self.assertIn("!bWindowExpired", policy)
        self.assertIn("PatrolAmbushPlanner.Reset();",
                      function_body(self.controller, "StopAutoplay"))
        self.assertIn("bEnabled = false;", function_body(self.controller, "StopAutoplay"))

    def test_variant_corridors_rank_without_certifying_future_clear(self):
        lanes = function_body(self.ambush, "CountVariantLanes")
        approach = function_body(self.ambush, "ChooseApproach")
        for key in ("Index < 3", "Variant.X += 2", "Variant.Y += 2",
                    "CanSeeTileToTile(Position, Variant, Visibility)",
                    "Visibility.DefaultTargetDist <= SightSq",
                    "--RemainingLOS;", "RemainingLOS <= 0"):
            self.assertIn(key, lanes)
        for key in ("m_kReachableTilesCache.GetPathCostToTile",
                    "Cost > Visualizer.GetMobility()", "GetImmediateThreats(",
                    "GetVisibleThreats(", "BuildPathToTile(",
                    "PreparationPathIsSafe(", "AssessRoute(",
                    "ContactStatus == 1", "CountVariantLanes(",
                    "VariantPositionScore(", "RemainingConcealmentChecks",
                    "MaxPositionSamples", "CanStageMove(", "OWCost, false",
                    "ActionPointsAfterBlueMove(", "CanAttackWithActionPoints(",
                    "OverwatchAbility, Soldier, AfterBluePoints",
                    "SquadPositionScore(",
                    "IsSupportedAdvance"):
            # Support is inherited from PreparationPathIsSafe, which is
            # invoked on EVERY tested full path.
            if key == "IsSupportedAdvance":
                self.assertIn(key, function_body(self.squad, "PreparationPathIsSafe"))
            else:
                self.assertIn(key, approach)
        self.assertIn("horizon=variants_unknown", self.controller)
        self.assertNotIn("Rand(", CHECKS.without_comments(self.ambush))
        self.assertNotIn("GetNextDestination(", CHECKS.without_comments(self.ambush))
        self.assertNotIn("SubmitGameState(", CHECKS.without_comments(self.ambush))

    def test_actual_native_shot_before_any_overwatch_support(self):
        support = function_body(self.ambush, "ChooseReactionSupport")
        opener = function_body(self.ambush, "IsActualOpener")
        decision = function_body(self.controller, "MakeDecision")
        for key in ("OpenerTarget >= NativeOpener.AvailableTargets.Length",
                    "Ability.OwnerStateObject.ObjectID != Opener.ObjectID",
                    "eHostility_Offensive", "StandardShot",
                    "m_arrMembers.Find('ObjectID', Enemy.ObjectID)",
                    "IsVisibleHostile(", "CanSeeTileToTile(",
                    "HasReadyOpeningOverwatch(", "FindOverwatch(",
                    "CanDeferOpener(", "MaxReactionSupport",
                    "RemainingLOS <= 0", "--RemainingLOS;"):
            self.assertIn(key, support)
        self.assertIn("Enemy.GetMyTemplate().UnitSize != 1", support)
        self.assertIn("Soldier.GetMyTemplate().UnitSize != 1", support)
        self.assertIn("Soldier.GetMyTemplate().UnitSize != 1",
                      function_body(self.ambush, "ChooseApproach"))
        self.assertIn("Candidate.AvailableCode != 'AA_Success'", opener)
        self.assertIn("PatrolAmbushPlanner.ChooseReactionSupport(", decision)
        self.assertIn("CanUseAction(PatrolSupporter, PatrolReaction", decision)
        self.assertIn("PatrolAmbushPlanner.IsActualOpener(", decision)
        self.assertIn("PatrolAmbushPlanner.NoteSubmitted(", decision)
        self.assertIn("BestUnit.ObjectID == PatrolReactionUnitID", decision)
        self.assertIn("BestAction.AbilityObjectRef.ObjectID == PatrolReactionAbilityID", decision)
        self.assertLess(decision.index("PatrolAmbushPlanner.ChooseReactionSupport("),
                        decision.index("MissionRecorder.PrepareChosenAction("))

    def test_safety_mission_priorities_and_no_new_dispatcher(self):
        decision = function_body(self.controller, "MakeDecision")
        for token in ("HasActiveMissionDeadline()", "HasBleedingSquadmate(",
                      "ShouldEvacuate(", "bPatrolActive && !bCombatThreats",
                      "CanUseMove(UnitState, PatrolApproachPath)",
                      "CanUseAction(PatrolSupporter, PatrolReaction",
                      "if (!bHavePlan)", "StopWithStatus(",
                      "GameStateMoveUnitSingle(", "ActivateAbility_ReturnContext("):
            self.assertIn(token, decision)
        self.assertNotIn("GameStateMoveUnitSingle(", self.ambush)
        self.assertNotIn("ActivateAbility_ReturnContext(", self.ambush)
        self.assertIn("BestScore < 80.0", decision)
        self.assertIn('FocusBattle.MapData.ActiveMission.sType != "SabotageTransmitter"', decision)
        self.assertIn("PatrolApproachScore > BestScore + 6.0", decision)
        self.assertIn("PatrolAmbushPlanner.CanWaitForContact()", decision)
        self.assertIn('MissionRecorder.Marker("patrol_ambush_wait"', decision)
        self.assertIn("RequestEndTurn(PC);", decision)
        self.assertIn("StopWithStatus(\"No constructive action", decision)
        self.assertIn("PatrolScout = UnitState", decision)
        self.assertIn("MaxSetupTurns=3", INI.read_text(encoding="utf-8-sig"))
        self.assertIn("MaxReactionSupport=3", INI.read_text(encoding="utf-8-sig"))
        self.assertIn("mission-report-v124",
                      (SRC / "APX_MissionRecorder.uc").read_text(encoding="utf-8-sig"))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"),
                     "Private WOTC SDK classes not available")
class PatrolAmbushSDKContracts(unittest.TestCase):
    def test_local_roster_uses_public_read_only_bounded_sdk_accessors(self):
        root = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"]))
        native = (root / "XComGame/Classes/XGSquadNativeBase.uc").read_text(encoding="utf-8-sig")
        player = (root / "XComGame/Classes/XGPlayer.uc").read_text(encoding="utf-8-sig")
        self.assertIn("m_kSquad", player)
        self.assertIn("return m_iNumUnits;", function_body(native, "GetNumMembers"))
        self.assertIn("return m_arrUnits[iIndex];", function_body(native, "GetMemberAt"))
        support = function_body(AMBUSH.read_text(encoding="utf-8-sig"), "ChooseReactionSupport")
        self.assertNotIn("IterateByClassType", support)
        self.assertIn("MemberCount > 24", support)
        self.assertIn("Squad.GetMemberAt(MemberIndex)", support)
        self.assertIn("MemberVisualizer.ObjectID", support)

    def test_read_only_native_source_contracts(self):
        root = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"]))
        group = (root / "XComGame/Classes/XComGameState_AIGroup.uc").read_text(encoding="utf-8-sig")
        unit = (root / "XComGame/Classes/XComGameState_Unit.uc").read_text(encoding="utf-8-sig")
        for token in ("CurrentTargetLocation", "TurnCountForLastDestination", "m_arrMembers"):
            self.assertIn(token, group)
        for token in ("GetVisibilityRadius(", "NumAllReserveActionPoints("):
            self.assertIn(token, unit)


if __name__ == "__main__":
    unittest.main()
