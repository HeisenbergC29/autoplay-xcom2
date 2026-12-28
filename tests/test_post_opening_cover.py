"""Exercise the post-opening cover observation using native boundary fixtures."""
from decision_flow import decision_flow
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CONTROLLER, MISSION, PATROL, compile_fragment
from test_ui_gating import CHECKS, function_body


class PostOpeningCoverTests(unittest.TestCase):
    """Run the actual opener, native path and exposure policies together."""

    def setUp(self):
        """Create one visible ranged enemy and one three-tile native blue path."""
        self.source = CHECKS.without_comments(PATROL.read_text(encoding="utf-8-sig"))
        self.start, self.step, self.destination = range(3)
        self.path = UCArray([self.start, self.step, self.destination])
        self.native_path = UCArray(self.path)
        self.cache = NS(UpdateTileCacheIfNeeded=Mock(), GetPathCostToTile=Mock(return_value=4),
                        BuildPathToTile=self.build_path)
        self.visualizer = NS(m_kReachableTilesCache=self.cache, GetMobility=lambda: 8)
        self.soldier = NS(TileLocation=self.start, ObjectID=1, IsAbleToAct=lambda: True,
                          IsConcealed=lambda: False, NumActionPoints=Mock(return_value=1),
                          GetMyTemplate=lambda: NS(UnitSize=1), GetVisualizer=lambda: self.visualizer)
        self.enemy = NS(TileLocation=10, IsMeleeOnly=Mock(return_value=False))
        self.opening_state = NS(HistoryIndex=16, token=object())
        self.opener = NS(AssociatedState=self.opening_state, InterruptionStatus="normal")
        self.battle = NS(ObjectID=23)
        self.history = NS(GetCurrentHistoryIndex=Mock(return_value=18),
                          FindStartStateIndex=lambda: 3,
                          GetGameStateFromHistory=Mock(return_value=self.opening_state),
                          GetGameStateForObjectID=lambda _: self.enemy)
        self.local_soldier = Mock(side_effect=lambda soldier, player: soldier is self.soldier and player == 7)
        self.legal_move = Mock(return_value=True)
        self.safe_route = Mock(return_value=True)
        self.explosive_risk = Mock(return_value=0)
        self.risks = {self.start: 12, self.step: 13, self.destination: 6}
        self.exposure = Mock(side_effect=lambda _, tile, *args: self.risks[tile])

    def build_path(self, destination, path):
        """Supply the exact route reported by the stock pathcache fixture."""
        path.extend(self.native_path)
        return path[-1] == destination

    def opening(self):
        """Load the actual phase, epoch and committed-context guard."""
        return compile_fragment("HasResolvedOpening", "Opener,Battle,PlayerID,Turn,HistoryIndex",
                                function_body(self.source, "HasResolvedOpening"),
                                dict(XCOMHISTORY=self.history, Phase="open", OwnedHistory=self.history,
                                     OwnedBattleID=23, OwnedStartIndex=3, OwnedPlayerID=7,
                                     LastTurn=5, LastHistory=15, eInterruptionStatus_None="normal",
                                     eInterruptionStatus_Resume="resume"))

    def native_path_check(self):
        """Load the real validation for one current native endpoint and path."""
        body = function_body(self.source, "IsNativeShortCoverPath")
        body = body.replace("for (Step = 1; Step < Path.Length; ++Step)",
                            "for Step in range(1, Path.Length)")
        return compile_fragment("IsNativeShortCoverPath", "Soldier,Path", body, dict(XGUnit=lambda x: x))

    def directional_cover(self):
        """Check the same directional cover query against the enemy's live tile."""
        body = function_body(self.source, "GainsDirectionalCover")
        body = body.replace("foreach VisibleEnemies(EnemyRef)", "for EnemyRef in VisibleEnemies")
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        return compile_fragment(
            "GainsDirectionalCover", "Soldier,Destination,VisibleEnemies", body,
            dict(XCOMHISTORY=self.history, XComGameState_Unit=lambda x: x,
                 Mission=NS(AdvanceCoverLevel=lambda _, tile, target: int(tile == self.destination and target == 10))))

    def evaluate(self, los=12, cover=3, history_index=18):
        """Execute all qualification gates and expose the existing counters."""
        source = CHECKS.without_comments(MISSION.read_text(encoding="utf-8-sig"))
        exposure_body = function_body(source, "BlueRouteExposureSafe")
        explosive_body = function_body(source, "BlueRouteExplosiveSafe")
        loop = "for (Index = 1; Index < Path.Length; ++Index)"
        exposure_safe = compile_fragment(
            "BlueRouteExposureSafe", "UnitState,Path,VisibleEnemies,MeleeThreatReaches,ThreatWeights,StartRisk",
            exposure_body.replace(loop, "for Index in range(1, Path.Length)"),
            dict(ExposureRisk=self.exposure, IsRoutineBlueExposureAllowed=lambda at_start, step: step <= at_start + 3))
        explosive_body = explosive_body.replace(loop, "for Index in range(1, Path.Length)")
        explosive_body = explosive_body.replace("return false;", "return (false, RemainingTempoCoverChecks);")
        explosive_body = explosive_body.replace("return true;", "return (true, RemainingTempoCoverChecks);")
        explosive_safe = compile_fragment(
            "BlueRouteExplosiveSafe", "UnitState,Path,VisibleEnemies,RemainingTempoCoverChecks",
            explosive_body, dict(Cover=NS(RiskAtTile=self.explosive_risk)))
        body = function_body(self.source, "QualifiesPostOpeningCoverMove")
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("class'APX_SquadPlanner'.static.", "Squad.")
        body = body.replace("local array<float> MeleeThreatReaches, ThreatWeights;",
                            "local array<float> MeleeThreatReaches; local array<float> ThreatWeights;")
        body = body.replace("return false;", "return (false, RemainingLOS, RemainingCoverChecks);")
        body = body.replace("return Mission.ExposureRisk(", "bQualified = Mission.ExposureRisk(")
        body = body.replace("&& Mission.BlueRouteExplosiveSafe(",
                            "&& CheckExplosivePath(")
        remaining_cover = [cover]

        def check_explosives(soldier, path, enemies, remaining):
            """Adapt the real explosive check's scalar output."""
            safe, remaining_cover[0] = explosive_safe(soldier, path, enemies, remaining)
            return safe

        run = compile_fragment(
            "QualifiesPostOpeningCoverMove",
            "Soldier,Path,PlayerID,HistoryIndex,RemainingLOS,RemainingCoverChecks,RemainingConcealmentChecks",
            body + "return (bQualified, RemainingLOS, ReadRemainingCover());",
            dict(XCOMHISTORY=self.history, XWORLD=object(), TACTICALRULES=object(),
                 IsNativeShortCoverPath=self.native_path_check(), GainsDirectionalCover=self.directional_cover(),
                 Squad=NS(IsLocalSoldier=self.local_soldier, PreparationPathIsSafe=self.safe_route),
                 Mission=NS(HasLegalMove=self.legal_move, ExposureRisk=self.exposure,
                            GetImmediateThreats=lambda _, enemies: enemies.AddItem(NS(ObjectID=2)),
                            GetMeleeThreatReaches=lambda *args: None, GetThreatWeights=lambda *args: None,
                            BlueRouteExposureSafe=exposure_safe),
                 CheckExplosivePath=check_explosives, ReadRemainingCover=lambda: remaining_cover[0]))
        return run(self.soldier, self.path, 7, history_index, los, cover, 4)

    def test_opening_requires_fresh_committed_context_from_matching_turn(self):
        """Reject an interrupt, previous turn, replaced state and missing association."""
        check = self.opening()
        self.assertTrue(check(self.opener, self.battle, 7, 5, 18))
        self.assertFalse(check(self.opener, self.battle, 7, 6, 18))
        self.opener.InterruptionStatus = "interrupt"
        self.assertFalse(check(self.opener, self.battle, 7, 5, 18))
        self.opener.InterruptionStatus = "resume"
        self.assertTrue(check(self.opener, self.battle, 7, 5, 18))
        self.history.GetGameStateFromHistory.return_value = NS(HistoryIndex=16, token=object())
        self.assertFalse(check(self.opener, self.battle, 7, 5, 18))
        self.opener.AssociatedState = None
        self.assertFalse(check(self.opener, self.battle, 7, 5, 18))

    def test_native_path_requires_exact_blue_route(self):
        """A missing step, x2 move cost or distant endpoint fails the native check."""
        check = self.native_path_check()
        self.assertTrue(check(self.soldier, self.path))
        self.cache.GetPathCostToTile.return_value = 9
        self.assertFalse(check(self.soldier, self.path))
        self.cache.GetPathCostToTile.return_value = 4
        self.native_path[1] = 9
        self.assertFalse(check(self.soldier, self.path))
        self.assertFalse(check(self.soldier, UCArray([0, 1, 2, 3, 4, 5])))

    def test_cover_depends_on_actual_ranged_enemy_position(self):
        """The proposed tile can lose directional protection when the enemy moves."""
        check = self.directional_cover()
        foes = UCArray([NS(ObjectID=2)])
        self.assertTrue(check(self.soldier, self.destination, foes))
        self.enemy.TileLocation = 11
        self.assertFalse(check(self.soldier, self.destination, foes))
        self.enemy.TileLocation = 10
        self.enemy.IsMeleeOnly.return_value = True
        self.assertFalse(check(self.soldier, self.destination, foes))

    def test_e2e_qualified_cover_move_consumes_only_bounded_work(self):
        """A live approved blue route improves cover and all path steps pass."""
        self.assertTrue(self.opening()(self.opener, self.battle, 7, 5, 18))
        self.assertEqual((True, 8, 1), self.evaluate())
        self.assertEqual([self.step, self.destination],
                         [entry.args[1] for entry in self.explosive_risk.call_args_list])

    def test_e2e_absent_ap_hazards_budget_or_current_threat_veto(self):
        """An otherwise suitable endpoint cannot bypass the current route gates."""
        for mode in ("ap", "native", "path", "explosive", "exposure", "budget", "enemy_moved", "history"):
            with self.subTest(mode=mode):
                self.setUp()
                los, index = 12, 18
                if mode == "ap":
                    self.soldier.NumActionPoints.return_value = 0
                elif mode == "native":
                    self.legal_move.return_value = False
                elif mode == "path":
                    self.safe_route.return_value = False
                elif mode == "explosive":
                    self.explosive_risk.return_value = 1
                elif mode == "exposure":
                    self.risks[self.step] = 16
                elif mode == "budget":
                    los = 3
                elif mode == "enemy_moved":
                    self.enemy.TileLocation = 11
                else:
                    index = 17
                self.assertFalse(self.evaluate(los=los, history_index=index)[0])

    def test_dispatch_observes_only_after_turn_and_visualization_gate(self):
        """Verify the actual controller reaches the probe and preserves native dispatch."""
        source = CHECKS.without_comments(CONTROLLER.read_text(encoding="utf-8-sig"))
        tick = function_body(source, "Tick")
        make = decision_flow(source)
        self.assertLess(tick.index("VisualizerIdleAndUpToDateWithHistory()"), tick.index("MakeDecision(PC)"))
        self.assertLess(tick.index("UnitActionPlayerIsAI()"), tick.index("MakeDecision(PC)"))
        self.assertLess(make.index("HasResolvedOpening("), make.index("PatrolAmbushPlanner.Refresh("))
        self.assertLess(make.index("QualifiesPostOpeningCoverMove("), make.index("GameStateMoveUnitSingle("))
        self.assertLess(make.index("ChosenMove("), make.index('Marker("patrol_post_opening_cover"'))
        self.assertEqual(1, make.count("QualifiesPostOpeningCoverMove("))


if __name__ == "__main__":
    unittest.main()
