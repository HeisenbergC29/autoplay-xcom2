"""Regression tests for the actual v182 controller split, before any fragment expansion."""
from itertools import product
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, call

from decision_flow import decision_flow, dispatch_path, dispatch_stage
from test_live_unit_stats import UCArray, translate_body
from test_ui_gating import CLASSES, CHECKS, function_body

SOURCE = (CLASSES / 'APX_Controller.uc').read_text(encoding='utf-8-sig')
SCAN = function_body(SOURCE, 'MakeDecision')
COORDINATOR = function_body(SOURCE, 'DispatchDecision')
STAGES = re.findall(r'\b(\w+)\((?:PC, )?Plan\)', COORDINATOR)


def compile_method(name, params, env, code=None):
    """Adapt UC syntax and logging, retaining Plan as one mutable object across the calls."""
    body = function_body(SOURCE, name) if code is None else code
    body = re.sub(r"`log\(.*?\);", "Log();", body, flags=re.S)
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
    body = body.replace("new(self) class'APX_OrderGuard'", "NewGuard()")
    body = body.replace("new(self) class'APX_ConeRetreat'", "NewReview()")
    body = body.replace('Plan.bRangedFocusGoal ? Plan.RangedTargetID : 0',
                        'Plan.RangedTargetID if Plan.bRangedFocusGoal else 0')
    body = body.replace('local string TargetFields;', 'TargetFields = "";')
    body = body.replace('local MeleeFocusResult Result;', 'Result = NS();')
    body = re.sub(r'\(FocusPlantPhase == 1 \? "sweep".*?"objective"\)\)',
                  '("sweep" if FocusPlantPhase == 1 else ("contact" if bOpeningContact else "objective"))',
                  body, flags=re.S)
    body = body.replace('return bRangedFocusGoal;', 'return bRangedFocusGoal, RangedTargetID;')
    body = body.replace(' @ ', ' + ').replace(' $ ', ' + ')
    # Persistent fields must still be shared between the real, separate procedures.
    globals_ = ('OwnedAbilityID,OwnedSourceID,OwnedActionContext,ActionsThisTurn,MeaningfulActionsThisTurn,'
                'NativeOpeningStrikesThisTurn,BerserkerFocusGroupID,RangedFocusGroupID,'
                'bPreContactPoisonPrepared,bRevealedContactPrepared,RejectedContactFrame,RejectedSkillFrame')
    globals_ += ''.join(',' + family + 'Focus' + field for family in ('Berserker', 'Ranged')
                        for field in ('StartIndex', 'LastHistory', 'History', 'BattleID', 'PlayerID'))
    body = 'global ' + globals_ + ';' + body
    exec(compile(f'def {name}({params}):\n' + translate_body(body), name, 'exec'), env)
    return env[name]


def fresh_plan():
    """Initialize the controller's actual dispatch schema with neutral UC field values."""
    declaration = SOURCE.split('struct DecisionDispatch', 1)[1].split('};', 1)[0]
    values = {}
    for kind, field in re.findall(r'var ([\w<>]+) (\w+);', declaration):
        values[field] = UCArray() if kind.startswith('array<') else {
            'int': 0, 'bool': False, 'float': 0., 'string': ''}.get(kind)
    return NS(**values)


class DecisionDispatchTests(unittest.TestCase):
    """Exercise stage boundaries independently from the older inlined fragment fixtures."""

    def test_function_size_regression(self):
        """Keep the scan below the v141 source size. This proxy cannot certify bytecode size."""
        # Same count on 641ca5f is 16138, on the failed 3fbe908 it is 19759.
        for name in ['MakeDecision', 'DispatchDecision', 'ResolveMeleeFocus', 'ResolveRangedFocus', *STAGES]:
            with self.subTest(method=name):
                body = function_body(SOURCE, name)
                self.assertLess(len(re.findall(r'\w+|[^\s\w]', body)), 16138)

    def test_transfer(self):
        """Check each typed assignment and execute the handoff with distinguishable values."""
        schema = fresh_plan()
        self.assertIn('local DecisionDispatch Plan;', SCAN)
        self.assertNotRegex(CHECKS.without_comments(SOURCE), r'\bvar\s+(?:private\s+)?DecisionDispatch\b')
        body = SCAN[SCAN.index('Plan.BestUnit ='):]
        names = re.findall(r'Plan\.(\w+)\s*=', body)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(set(vars(schema)) - set(names), {
            'ChosenTargetID','ScreenTargetID','bOpeningDoor','ConeReview','DispatchedContactEvidence','OrderGuard','PatrolOrderHistory',
            'SubmittedContext','bCheckApproach','bGrappling','bLeftWhileConcealed','bPairedFire',
            'bPatrolArm','bPatrolOpener','bPreparingRun','bSuccess'})
        env = {name: object() for name in names}
        env['DispatchDecision'] = Mock()
        pc = object()
        compile_method('Transfer', 'PC,Plan', env, body)(pc, schema)
        env['DispatchDecision'].assert_called_once_with(pc, schema)
        for key in names:
            self.assertIs(getattr(schema, key), env[key], key)
        self.assertIsNone(fresh_plan().BestUnit)

    def test_gate_order_and_replacement(self):
        """Reject at every guard and re-evaluate the branch after a move becomes a preparation."""
        common = ['RefineSelectedShot','ReviewLinkedOrder','ReviewSelectedRetreat','ValidateSelectedApproach',
                  'PrepareSelectedRoute','CaptureOrderPreview']
        for moving, replace in [(True,False), (True,True), (False,False)]:
            route = ['SubmitSelectedMove'] if moving and not replace else [
                'RefreshSelectedArea','RefreshSelectedAbility','SubmitSelectedAbility']
            path = common + route + ['RecordSubmittedOrder']
            for failure in [None, common[0], *common[2:4], *route]:
                plan = NS(bMove=moving)
                pc = object()
                calls = []
                def stage(name, *args):
                    """Emulate just the boundary, detecting copies or a leaked controller."""
                    self.assertIs(args[-1], plan)
                    if name.startswith('Submit'):
                        self.assertIs(args[0], pc)
                    calls.append(name)
                    if name == 'PrepareSelectedRoute' and replace:
                        plan.bMove = False
                    return name != failure
                env = {name: (lambda *args, key=name: stage(key,*args)) for name in STAGES}
                compile_method('DispatchDecision', 'PC,Plan', env)(pc, plan)
                self.assertEqual(path if failure is None else path[:path.index(failure)+1], calls)

    def test_focus_epoch(self):
        """Both focus readers forget group IDs on a rewind and clear obsolete attack readiness."""
        history = object()
        env = dict(NS=NS,XCOMHISTORY=history,BerserkerFocusHistory=history,RangedFocusHistory=history,
                   BerserkerFocusStartIndex=1,RangedFocusStartIndex=1,BerserkerFocusPlayerID=3,
                   RangedFocusPlayerID=3,BerserkerFocusLastHistory=9,RangedFocusLastHistory=9,
                   BerserkerFocusGroupID=8,RangedFocusGroupID=7,NativeOpeningStrikesThisTurn=1,
                   VisitedPositions=UCArray([1]),bPreContactPoisonPrepared=True,bRevealedContactPrepared=True)
        args = 'PlayerRef,PlayerState,FocusBattle,FocusStartIndex,FocusHistoryIndex'
        melee = compile_method('ResolveMeleeFocus', args, env)
        ranged = compile_method('ResolveRangedFocus', args.replace('PlayerState,','')+',RangedTargetID', env)
        player = NS(ObjectID=3)
        result = melee(player, NS(), None, 1, 4)
        self.assertEqual((0,0,False,False,False), (result.FocusTargetID,result.NativeStrikeAttackerID,
                         result.bFocusedGoal,result.bOpeningContact,result.bNativeStrikeOnly))
        self.assertEqual((False,0), ranged(player, None, 1, 4, 33))
        for key in ('BerserkerFocusGroupID','RangedFocusGroupID','NativeOpeningStrikesThisTurn',
                    'bPreContactPoisonPrepared','bRevealedContactPrepared','VisitedPositions'):
            self.assertFalse(env[key], key)

    def test_fragment_reader(self):
        """The old fixtures must follow actual calls and stop on missing or malformed stages."""
        self.assertEqual(11, len(set(STAGES)))
        self.assertIn('return;', dispatch_stage(SOURCE, 'RefreshSelectedAbility', True))
        self.assertIn('if (bMove)', dispatch_path(SOURCE))
        self.assertNotIn('Plan.', dispatch_path(SOURCE))
        self.assertEqual(1, decision_flow(SOURCE).count('PC.GameStateMoveUnitSingle('))
        with self.assertRaises(AssertionError):
            dispatch_stage(SOURCE, 'PrepareSelectedRoute', True)
        with self.assertRaises(AssertionError):
            decision_flow(SOURCE.replace('DispatchDecision(PC, Plan);', ''))

    def test_native_dispatch_and_receipt(self):
        """Run each real stage on the same plan and distinguish refusal before and after submission."""
        for kind, allowed, accepted in product(('move','direct','area'), (False,True), (False,True)):
            if not allowed and accepted:
                continue
            with self.subTest(kind=kind, allowed=allowed, accepted=accepted):
                self.check_dispatch(kind, allowed, accepted)

    def check_dispatch(self, kind, allowed, accepted):
        """Bind engine boundaries and verify one preview, at most one call and one matched outcome."""
        plan = fresh_plan()
        plan.bMove, plan.bArea = kind == 'move', kind == 'area'
        plan.PlayerRef = NS(ObjectID=1)
        plan.FocusHistoryIndex = 42
        plan.BestMovePlanner = 'contact_search'
        plan.BestUnit = NS(ObjectID=4,TileLocation=3,IsConcealed=lambda:True,NumActionPoints=lambda:2,
                           GetVisualizer=lambda:11)
        plan.BestAction = NS(AbilityObjectRef=NS(ObjectID=71),
                             AvailableTargets=UCArray([NS(PrimaryTarget=NS(ObjectID=8))]))
        plan.BestPath = UCArray([3,5])
        plan.BestScore = 43
        plan.BestMissionContactEvidence = 'current'
        plan.Approach = NS(HasGap=lambda:False, TargetsBind=lambda *_:False, CurrentMap=lambda:True)
        ability = NS(bRemoved=False,GetMyTemplateName=lambda:'KillZone' if plan.bArea else 'StandardShot')
        pc = NS(m_kPathingPawn=Mock(), GameStateMoveUnitSingle=Mock(return_value=accepted))
        guard, recorder = Mock(), Mock()
        native = Mock(return_value=object() if accepted else None)
        env = dict(UCArray=UCArray,bEnabled=True,RepeatRisk=None,self=object(),INDEX_NONE=-1,DetonationCaptureFrame=object(),
                   XCOMHISTORY=NS(GetGameStateForObjectID=lambda _:ability),XComGameState_Ability=lambda x:x,
                   XGUnit=lambda x:x, Log=Mock(), NewGuard=lambda:guard, MissionRecorder=recorder,
                   bSquadOverwatchSafe=True, CurrentFireDecision=lambda *_:True, AreaPlanner=Mock(),
                   APX_WeaponArea=NS(Refresh=Mock(return_value=True)),CanUseAction=lambda *_:True,
                   PermitSubmission=Mock(return_value=allowed), XComGameStateContext_Ability=NS(ActivateAbility_ReturnContext=native),
                   APX_CombatPlanner=NS(OverwatchAbilities=UCArray()), StopWithStatus=Mock(),StatusRejected=9,
                   RecordMove=Mock(),RecordAction=Mock(),SweepReserve=None,ActionsThisTurn=0,MeaningfulActionsThisTurn=0)
        for stage in STAGES:
            compile_method(stage, 'PC,Plan' if stage.startswith('Submit') else 'Plan', env)
        compile_method('DispatchDecision', 'PC,Plan', env)(pc,plan)
        guard.Capture.assert_called_once_with(plan.BestUnit,plan.bMove,plan.BestAction)
        self.assertIs(guard, env['PermitSubmission'].call_args.args[1])
        self.assertEqual(int(plan.bArea),env['APX_WeaponArea'].Refresh.call_count)
        self.assertEqual(int(plan.bMove and allowed), pc.GameStateMoveUnitSingle.call_count)
        self.assertEqual(pc.GameStateMoveUnitSingle.call_count,pc.m_kPathingPawn.ClearAllWaypoints.call_count)
        self.assertEqual(int(not plan.bMove and allowed),native.call_count)
        self.assertEqual(int(allowed and not accepted),env['StopWithStatus'].call_count)
        self.assertEqual((int(accepted),int(accepted)), (env['ActionsThisTurn'],env['MeaningfulActionsThisTurn']))
        receipts = [row for row in recorder.method_calls if row[0] in ('ChosenMove','ChosenAction')]
        self.assertEqual(int(allowed),len(receipts))
        if allowed and plan.bMove:
            pc.GameStateMoveUnitSingle.assert_called_once_with(11,plan.BestPath)
            self.assertEqual(call.ChosenMove(plan.BestUnit,plan.BestPath,43,accepted,'contact_search','current'),receipts[0])
        if allowed and not plan.bMove:
            native.assert_called_once_with(plan.BestAction,0,plan.BestLocations)
            self.assertEqual(call.ChosenAction(plan.BestUnit,plan.BestAction,0,43,accepted),receipts[0])
