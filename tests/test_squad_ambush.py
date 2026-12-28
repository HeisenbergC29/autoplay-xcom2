"""Concealed opening regressions based on the third recorded Gatecrasher.

The actual numeric UC policy helpers run here; native paths, cover/detection
previews, overwatch reactions and activation still require SDK/game validation.
"""
from decision_flow import decision_flow
import os
from pathlib import Path
import unittest

from uc_math import load_uc_function
from test_ui_gating import CHECKS, function_body


ROOT = Path(__file__).resolve().parents[1]
CLASSES = ROOT / 'AutoplayXCom2/Src/AutoplayXCom2/Classes'
SQUAD = CLASSES / 'APX_SquadPlanner.uc'


class AmbushPolicyTests(unittest.TestCase):
    def test_preparation_only_while_concealed_and_before_action_budget(self):
        prepare = load_uc_function(SQUAD, 'CanPrepare')
        self.assertTrue(prepare(True, True, 0, 6))
        self.assertTrue(prepare(True, True, 5, 6))
        self.assertFalse(prepare(True, True, 6, 6))
        self.assertFalse(prepare(False, True, 0, 6))
        self.assertFalse(prepare(True, False, 0, 6))
        self.assertFalse(prepare(True, True, 0, 0))

    def test_report_rear_soldiers_can_move_then_react_but_opener_keeps_last_ap(self):
        stage = load_uc_function(SQUAD, 'CanStageMove')
        self.assertTrue(stage(2, 1, False))
        self.assertFalse(stage(1, 1, False))
        self.assertFalse(stage(2, 2, False))
        self.assertFalse(stage(2, 1, True))

    def test_known_detection_uses_los_radius_and_squared_distance(self):
        detected = load_uc_function(SQUAD, 'DetectedOnTile')
        self.assertTrue(detected(True, 25, 18, 5, False))
        self.assertFalse(detected(True, 36, 18, 5, False))
        self.assertFalse(detected(False, 4, 18, 5, False))
        self.assertTrue(detected(True, 36, 18, 5, True))
        self.assertFalse(detected(True, 400, 18, 5, True))

    def test_preparation_rejects_destructive_path_traversals(self):
        destructive = load_uc_function(SQUAD, 'IsDestructiveTraversal')
        for name in ('eTraversal_BreakWindow', 'eTraversal_KickDoor', 'eTraversal_BreakWall'):
            self.assertTrue(destructive(name))
        for name in ('eTraversal_Normal', 'eTraversal_ClimbLadder', 'eTraversal_Ramp'):
            self.assertFalse(destructive(name))

    def test_native_cache_legality_and_reserved_opener_are_kept(self):
        source = SQUAD.read_text()
        choose = function_body(source, 'ChoosePreparation')
        self.assertIn('Soldier.ObjectID == Opener.ObjectID', choose)
        self.assertIn('Soldier.NumAllReserveActionPoints() > 0', choose)
        overwatch = function_body(source, 'FindOverwatch')
        self.assertIn("Candidate.AvailableCode != 'AA_Success'", overwatch)
        self.assertIn('APCost.GetPointCost(Ability, Soldier)', overwatch)
        path = function_body(source, 'PreparationPathIsSafe')
        self.assertIn('InspectPathRisk(', path)
        self.assertNotIn('foreach VisibleObjects(', path)
        self.assertNotIn('IterateByClassType', path)
        self.assertIn('HasBlockingHazard(', path)
        inspector = function_body((CLASSES / 'APX_ConcealmentPlanner.uc').read_text(),
                                  'PathRisksRevealing')
        self.assertIn('GetAllVisibleObjectsForPlayer(', inspector)
        self.assertIn('GetPathPointsFromPath(', inspector)

    def test_coordinator_runs_before_dispatch_and_never_transfers_to_enemy_ai(self):
        source = (CLASSES / 'APX_Controller.uc').read_text()
        decision = decision_flow(source)
        self.assertLess(decision.index("class'APX_SquadPlanner'.static.ChoosePreparation("),
                        decision.index('MissionRecorder.PrepareChosenAction('))
        self.assertIn('++AmbushPreparationActions;', decision)
        self.assertIn('AmbushPreparationActions = 0;', decision)
        self.assertIn('bArea = false;', decision)
        self.assertNotIn('AutoRunBehaviorTree(', SQUAD.read_text())
        self.assertNotIn('GetAllKnownEnemyStates(', SQUAD.read_text())


@unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'SDK source contracts need APX_SDK_SOURCE_ROOT')
class AmbushSDKContracts(unittest.TestCase):
    def test_native_concealment_cost_and_path_methods_are_present(self):
        sdk = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        unit = (sdk / 'XComGameState_Unit.uc').read_text(encoding='utf-8-sig')
        for method in ('GetConcealmentDetectionDistance', 'UnitBreaksConcealment',
                       'DoesUnitBreaksConcealmentIgnoringDistance', 'IsSquadConcealed',
                       'NumAllReserveActionPoints'):
            self.assertIn(method + '(', unit)
        path = (sdk / 'X2PathSolver.uc').read_text(encoding='utf-8-sig')
        self.assertIn('GetPathPointsFromPath(XComGameState_Unit Unit, const out array<TTile> Path, out array<PathPoint> PathPoints)', path)
        cost = (sdk / 'X2AbilityCost_ActionPoints.uc').read_text(encoding='utf-8-sig')
        self.assertIn('GetPointCost(XComGameState_Ability AbilityState, XComGameState_Unit AbilityOwner)', cost)


if __name__ == '__main__':
    unittest.main()
