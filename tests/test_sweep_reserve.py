"""#558. Join real Sweep trials to the low-score exception, submission and report."""
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import re
import unittest

import test_contact_choice_v139 as orders
import test_map_sweep_fallback_v57 as sweep
import test_precontact_poison as preparation
import test_routine_overwatch_evidence as recording
from test_live_unit_stats import UCArray
from test_mission_evidence_v101 import LOG
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function

CONTROL, MAIN, Tile = orders.CONTROL, orders.MAIN, sweep.Tile


def source(name):
    """Load one shipped class, preserving the method boundaries."""
    return (CLASSES / ('APX_' + name + '.uc')).read_text(encoding='utf-8-sig')


def compile_method(text, name, args, env):
    """Expose native classes to the existing UC interpreter without changing gates."""
    body = function_body(text, name).replace("'none'", "'idle'")
    for cls in ('MissionPlanner', 'SquadPlanner', 'CombatPlanner', 'LastSoldier'):
        body = body.replace("class'APX_" + cls + "'.static.", cls + ".")
    body = body.replace("class'APX_CombatPlanner'.default.", "CombatPlanner.")
    body = body.replace("foreach Shot.GetMyTemplate().AbilityCosts(Cost)", "for Cost in Shot.GetMyTemplate().AbilityCosts")
    return compile_fragment(name, args, body, env)


def allowance(board, squad):
    """Bind the production methods to one controller-owned instance."""
    text = source('SweepReserve')
    state = NS(Board=None, StartFrame=None, BattleID=0, Used=UCArray(), MoveFrame=None)
    fields = 'Board StartFrame BattleID LastFrame MoveFrame OwnerID CoverTurn LastIndex MoverID MoveIndex'
    fields += ' WindowKey RecentKey OlderKey Used Destination bProgress bRewound ObservedTurn ObservedIndex LastGate'
    env = dict(State=state, string=str, XCOMHISTORY=board, Squad=squad, XComGameState_Unit=lambda u: u, INDEX_NONE=-1)
    for name, args in re.findall(r'function (?:(?:bool|string|XComGameState) )?(\w+)\(([^)]*)\)', text):
        params = ','.join(arg.split()[-1] for arg in args.split(',') if arg)
        body = function_body(text, name).replace("class'APX_SquadPlanner'.static.", "Squad.")
        body = re.sub(r"\bKey\b", "Detail", body)
        body = body.replace("foreach Board.IterateByClassType(class'XComGameState_Unit', UnitState)",
                            "for UnitState in Board.Roster")
        body = re.sub(r'\b(' + '|'.join(fields.split()) + r')\b', r'State.\1', body)
        env[name] = compile_fragment(name, params, body, env)
        setattr(state, name, env[name])
    return state


class WindowTests(unittest.TestCase):
    """The allowance follows committed progress across decisions, including manual OFF."""

    def setUp(self):
        """Begin a single mission and spend the first soldier's attempt."""
        self.frames = {i: object() for i in range(9, 15)}
        self.actor = NS(ObjectID=99, TileLocation=0, bRemoved=False)
        self.index = 10
        self.board = NS(FindStartStateIndex=lambda: 0, GetStartState=lambda: None, GetCurrentHistoryIndex=lambda: self.index,
                        GetGameStateFromHistory=lambda i: self.start if i == 0 else self.frames.get(i), GetGameStateForObjectID=lambda _: self.actor)
        self.start, self.battle = object(), NS(ObjectID=7)
        self.window = allowance(self.board, NS(IsLocalSoldier=lambda u, pid: u is self.actor and pid == 1))
        self.assertTrue(self.check(10, 4))
        self.window.Spend(4, 99, 10)

    def check(self, index, turn, unit=99, player=1):
        """Advance the observed frame, then read the same native turn as the action gate."""
        self.index = index
        self.window.Observe(self.board, self.battle, player, turn)
        return self.window.Available(player, turn, unit, index, self.battle)

    def test_start_is_below_current_frame(self):
        """Both v207 stalls have a tactical start below the active history cursor."""
        for index, turn, unit in [(1809, 14, 63468), (1016, 8, 63436)]:
            self.frames[index] = object()
            self.start = object()
            self.assertTrue(self.check(index, turn, unit))
            self.assertIs(self.window.StartFrame, self.start)
            self.assertIsNone(self.board.GetStartState())
            self.assertEqual('unused', self.window.LastGate)

    def test_missing_anchor_cannot_select_latest_or_restart(self):
        """Do not read -1, a future frame or a missing anchor as a fresh allowance."""
        read = self.board.GetGameStateFromHistory
        for start in [-1, 100, 8]:
            self.board.FindStartStateIndex = lambda: start
            self.board.GetGameStateFromHistory = Mock(side_effect=read)
            self.assertFalse(self.check(11, 4, 100))
            if start != 8:
                self.board.GetGameStateFromHistory.assert_not_called()
        self.assertIsNone(self.window.MissionStart(None))
        self.assertIsNone(self.window.MissionStart(object()))
        self.board.FindStartStateIndex = lambda: 0
        self.assertFalse(self.check(11, 4, 99))

    def test_multiple_actors_and_turns(self):
        """No second actor on the old frame, payment twice or renewal on a fresh turn."""
        self.assertFalse(self.check(10, 4, 100))
        self.assertFalse(self.check(11, 4))
        self.assertFalse(self.check(11, 4, 100, 2))
        self.assertTrue(self.check(11, 4, 100))
        self.window.Spend(4, 100, 11)
        self.assertFalse(self.check(12, 4, 100))
        self.assertFalse(self.check(13, 5, 101))
        self.assertFalse(self.check(14, 6))
        self.assertFalse(self.check(12, 4, 101))

    def test_rewind_and_mission(self):
        """A replaced frame or rewind cannot recover attempts. A new tactical start can."""
        self.frames[10] = object()
        self.assertFalse(self.check(11, 4, 100))
        self.assertFalse(self.check(9, 3))
        self.assertFalse(self.check(12, 4, 100))
        self.start = object()
        self.assertTrue(self.check(12, 1))

    def test_only_confirmed_movement(self):
        """An accepted move must reach the requested tile on the original timeline."""
        note = self.window.NoteMove
        self.assertFalse(self.check(11, 5))
        note(1, 99, 11, self.frames[11], UCArray([0, 400]))
        self.assertFalse(self.check(12, 5))
        self.actor.TileLocation = 400
        self.assertFalse(self.check(13, 5))
        for player, frame, path in ((2, self.frames[13], [0, 400]), (1, object(), [0, 400]),
                                    (1, self.frames[13], [400, 400])):
            note(player, 99, 13, frame, UCArray(path))
            self.assertIsNone(self.window.MoveFrame)
        note(1, 99, 13, self.frames[13], UCArray([0, 400]))
        self.assertFalse(self.check(13, 5))
        self.assertTrue(self.check(14, 5))
        self.window.Spend(5, 99, 14)
        self.assertFalse(self.check(14, 5))


class ReserveTests(unittest.TestCase):
    """Use one real planner result and one current, weapon-linked reaction per decision."""

    def setUp(self):
        """Bind actual controller checks with controlled native cache, terrain, and ammo."""
        self.f = f = sweep.MapSweepRecoveryTests()
        f.setUp()
        self.primary = f.failed_primary(False)
        self.run_stop = f.bind_stop_decision(self.primary.primary_reason)
        f.local_tiles = [Tile(400)]
        f.hazard_tiles.add(200)
        f.state.ObjectID = 5
        self.fx = fx = preparation.PreContactPoisonTests()
        fx.setUp()
        self.ammo = NS(Class='X2AbilityCost_Ammo', CanAfford=Mock(return_value='AA_Success'))
        self.equip(f.unit, 'Overwatch', 1)
        self.rules = NS(GetGameRulesCache_Unit=fx.read_weapon_cache, GetLocalClientPlayerObjectID=lambda: 1,
                        GetCachedUnitActionPlayerRef=lambda: NS(ObjectID=1))
        self.board = h = fx.history
        h.index = f.stop_history
        h.GetCurrentHistoryIndex = lambda: h.index
        h.GetStartState = Mock(return_value=None)
        h.FindStartStateIndex = lambda: 0
        self.frames = {0: object(), f.stop_history: f.stop_frame}
        h.GetGameStateFromHistory = self.frames.get
        self.combat = NS(OverwatchAbilities=UCArray(['Overwatch', 'PistolOverwatch', 'LongWatch']),
                         ResolveStockReactionShot=lambda u, a: self.reaction)
        self.squad = NS(IsLocalSoldier=lambda u, p: u is self.unit and p == 1)
        self.window = allowance(h, self.squad)
        self.window.Observe(h, f.state, 1, 2)
        self.terrain = NS(IsKnownCombatTile=lambda _: True, HasActiveMissionDeadline=lambda: False,
                          HasBleedingSquadmate=lambda _: False, ShouldEvacuate=lambda _: False,
                          HasSweepMovePoints=f.sweep_points, HasSolePendingSweep=f.qualify)
        self.hazard = NS(HasBlockingHazard=lambda _, tile: tile in f.hazard_tiles)
        self.blast = NS(ReadExitBounds=lambda *_: True, IsInReadyExplosionBounds=lambda *_: False)
        self.delayed = NS(ReadDelayedRisk=lambda _: (0, 0, 0, 1))
        self.patrol = NS(CurrentPhase=lambda: 'idle', CanWaitForContact=lambda: False, HasActiveStaging=lambda: False)
        self.env = env = dict(XCOMHISTORY=h, TACTICALRULES=self.rules, WorldInfo=NS(Pauser=None),
            MissionPlanner=self.terrain, SquadPlanner=self.squad, CombatPlanner=self.combat,
            LastSoldier=NS(IsAlone=lambda soldier: False),
            Hazard=self.hazard, Cover=self.blast, DetonationHazards=self.delayed, PatrolAmbushPlanner=self.patrol,
            bSquadOverwatchSafe=True, ActionUses=UCArray(), Max=max, MaxSameActionPerTurn=1, INDEX_NONE=-1,
            SweepClaimCurrent=f.claim_current, SweepReserve=self.window, XComGameState_Ability=lambda v: v,
            X2WeaponTemplate=lambda v: v, X2AbilityCost_Ammo=fx.class_cast('X2AbilityCost_Ammo'))
        self.bind_order(env)
        self.bind_origin(env)
        self.reason = compile_method(CONTROL, 'SweepReserveReason',
            'Soldier,Order,Slot,PlayerID,Turn,HistoryIndex,Battle,Snapshot,RiskActors', env)
        self.score = load_uc_function(CLASSES/'APX_CombatPlanner.uc', 'ScoreOverwatchDefense')(
            False, False, 1, 0, 0, False)
        self.assertEqual(2, self.score)

    def equip(self, unit, arm, cost):
        """Install the actual candidate, reaction costs and native self slot on one soldier."""
        self.unit = unit
        unit.bRemoved = False
        unit.NumReserveActionPoints = lambda _: 0
        self.weapon, self.arm, self.shot, self.action = self.fx.install_primary(unit, cost, reaction=True)
        self.action.GetMyTemplateName = lambda: arm
        self.action.GetSourceWeapon = lambda: unit.GetItemInSlot('primary')
        self.arm.CanAfford = Mock(return_value='AA_Success')
        self.reaction = self.fx.history.objects[unit.Abilities[0].ObjectID]
        self.reaction.GetSourceWeapon = self.action.GetSourceWeapon
        self.reaction.GetMyTemplateName = lambda: arm + 'Shot'
        self.shot.AbilityCosts.append(self.ammo)
        self.fx.history.objects[unit.ObjectID] = unit
        self.row = self.fx.weapon_caches[unit.ObjectID][0]
        self.row.AvailableTargets = UCArray([NS(PrimaryTarget=unit.GetReference(), AdditionalTargets=UCArray())])

    def bind_order(self, env):
        """Run stock cost, reserve and trigger inspection plus ownership and player checks."""
        self.squad.HasAmbushShotAmmo = compile_method(source('SquadPlanner'), 'HasAmbushShotAmmo',
                                                      'Soldier,Shot,bRequireStockPair=False', env)
        self.funded = compile_method(source('PreContactPoison'), 'HasFundedSweepArm', 'Soldier,Order,Slot',
                                     dict(env, **self.fx.helpers))
        env['Poison'] = NS(HasFundedSweepArm=self.funded)
        env['CanUseAction'] = sweep.compile_actual(CONTROL, 'CanUseAction', 'UnitState,Action,TargetIndex', env,
            (("class'APX_MissionPlanner'.static.", 'MissionPlanner.'),
             ("class'APX_CombatPlanner'.default.", 'CombatPlanner.'),
             ('for (Index = 0; Index < ActionUses.Length; ++Index)', 'for Index in range(ActionUses.Length)')))
        env['IsCurrentAidDecision'] = compile_method(CONTROL, 'IsCurrentAidDecision', 'HistoryIndex',
            dict(env, bEnabled=True, DetonationCaptureHistory=self.board, DetonationCaptureFrame=self.f.stop_frame))
        env['CurrentFireDecision'] = compile_method(CONTROL, 'CurrentFireDecision', 'HistoryIndex,PlayerID', env)

    def bind_origin(self, env):
        """Adapt native delayed-risk outputs and the local bounds array."""
        env['SafeSweepOrigin'] = sweep.compile_actual(CONTROL, 'SafeSweepOrigin', 'Soldier,Snapshot', env,
            (("class'APX_MissionPlanner'.static.", 'MissionPlanner.'),
             ('local array<TTile> Bounds;', 'Bounds = UCArray();'),
             ('Risk = DetonationHazards.ReadDelayedRisk(Soldier.TileLocation, Damage, Centers, Coverage);',
              'Risk, Damage, Centers, Coverage = DetonationHazards.ReadDelayedRisk(Soldier.TileLocation);')))

    def plan(self, **options):
        """Execute the actual pre-stop trial and retain its per-soldier typed result."""
        return self.run_stop(self.unit, self.primary.failed_goal, 1560, self.score, True,
                             *self.primary.remaining, **options)

    def gate(self):
        """Read one advisory reason from the current proposal."""
        return self.reason(self.unit, self.row, 0, 1, 2, 1560, self.f.state, object(), self.f.risk_actors)

    def test_self_order_and_reaction(self):
        """The reaction needs its own ammo, exact item, point and movement listener."""
        self.assertTrue(self.funded(self.unit, self.row, 0))
        self.assertFalse(self.funded(self.unit, self.row, -1))
        for obj, key, wrong in (
            (self.row, 'bInputTriggered', False), (self.row, 'AvailableCode', 'AA_NoTargets'),
            (self.row.AvailableTargets[0].PrimaryTarget, 'ObjectID', 100),
            (self.row.AvailableTargets[0], 'AdditionalTargets', UCArray([self.unit.GetReference()])),
            (self.action.OwnerStateObject, 'ObjectID', 100), (self.action.GetSourceWeapon(), 'bRemoved', True),
            (self.arm, 'CanAfford', lambda *_: 'AA_NoActionPoints'), (self.unit, 'NumReserveActionPoints', lambda _: 1),
            (self.weapon, 'OverwatchActionPoint', 'other'), (self.combat, 'ResolveStockReactionShot', lambda *_: None),
            (self.shot, 'AbilityCosts', UCArray(self.shot.AbilityCosts[:1])),
            (self.reaction.SourceWeapon, 'ObjectID', 77), (self.ammo, 'CanAfford', lambda *_: 'AA_NoAmmo'),
            (self.shot.AbilityTriggers[0].ListenerData, 'EventID', 'other')):
            with self.subTest(key=key), patch.object(obj, key, wrong):
                self.assertFalse(self.funded(self.unit, self.row, 0))

    def test_aborted_staging_when_alone(self):
        """An inactive ambush may release a single funded wait only when the mission permits it."""
        self.plan()
        self.patrol.CurrentPhase = lambda: 'abort'
        self.patrol.HasActiveStaging = lambda: False
        self.assertEqual('priority', self.gate())
        self.env['LastSoldier'].IsAlone = lambda soldier: True
        self.assertEqual('unsafe_route', self.gate())
        self.terrain.HasActiveMissionDeadline = lambda: True
        self.assertEqual('priority', self.gate())

    def test_origin_priorities(self):
        """Missing hazard coverage, time pressure or actor drift must preserve the stop."""
        self.plan()
        self.assertEqual('unsafe_route', self.gate())
        for obj, key, reply, expected in (
            (self.terrain, 'IsKnownCombatTile', False, 'unsafe_origin'),
            (self.hazard, 'HasBlockingHazard', True, 'unsafe_origin'),
            (self.blast, 'ReadExitBounds', False, 'unsafe_origin'),
            (self.blast, 'IsInReadyExplosionBounds', True, 'unsafe_origin'),
            (self.delayed, 'ReadDelayedRisk', (0, 0, 0, 0), 'unsafe_origin'),
            (self.delayed, 'ReadDelayedRisk', (1, 1, 1, 1), 'unsafe_origin'),
            (self.terrain, 'HasActiveMissionDeadline', True, 'priority'),
            (self.terrain, 'ShouldEvacuate', True, 'priority'),
            (self.terrain, 'HasBleedingSquadmate', True, 'priority'),
            (self.patrol, 'CurrentPhase', 'approach', 'priority'),
            (self.patrol, 'CanWaitForContact', True, 'priority'),
            (self.rules, 'GetLocalClientPlayerObjectID', 2, 'changed'),
            (self.squad, 'IsLocalSoldier', False, 'changed'),
            (self.unit, 'NumActionPoints', 1, 'changed'), (self.ammo, 'CanAfford', 'AA_NoAmmo', 'unfunded')):
            with self.subTest(key=key), patch.object(obj, key, Mock(return_value=reply)):
                self.assertEqual(expected, self.gate())
        self.f.state.bMissionAborted = True
        self.assertEqual('priority', self.gate())


    def decision(self, recorder=None, **changes):
        """Pass the selected offer through MakeDecision's context and exact no-plan condition."""
        start = MAIN.index('bRoutineOverwatchContext = IsRoutineOverwatchContext(')
        end = MAIN.index('if (!bRoutineOverwatchContext)', start)
        scope = compile_method(CONTROL, 'IsRoutineOverwatchContext', 'bCombat,bPatrol,bStaging,Preparations,bSafe', {})
        env = dict(self.env, SweepOptions=UCArray([NS(MarkerGoal=Tile(1), FailedGoal=Tile(2))]), ContactSnapshotUnits=UCArray(), SweepRiskActors=self.f.risk_actors,
            bCombatThreats=False, bPatrolActive=False, AmbushPreparationActions=0, bHavePlan=True,
            BestUnit=self.unit, BestScore=self.score, BestAction=deepcopy(self.row), BestTargetIndex=0, bMove=False,
            bArea=False, BestLocations=UCArray(), BestPath=UCArray(), PlayerRef=NS(ObjectID=1),
            PlayerState=NS(PlayerTurnCount=2), FocusHistoryIndex=1560, FocusBattle=self.f.state,
            bAnyReadyObjective=False, bSquadUrgentHealAvailable=False, CivilianMargin=-1,
            bSelectedPatrolReaction=False, bCoordinateOpening=False, bContactSnapshotComplete=True,
            MeaningfulActionsThisTurn=0, MissionRecorder=recorder, SweepReserveReason=self.reason,
            ExplosionSnapshot=object(), IsRoutineOverwatchContext=scope)
        self.window.Board.Roster = []
        env.update(changes)
        body = 'bSweepReserve=false;' + recording.adapt_markers(MAIN[start:end]) + 'return bSweepReserve;'
        env['bSweepReserve'] = compile_fragment('SelectReserve', '', body, env)()
        return env

    def dispatch(self, env, accepted=True):
        """Execute current cache, final frame, actual submission, receipt and action counts."""
        driver = NS(CanUseAction=env['CanUseAction'], IsCurrentAidDecision=env['IsCurrentAidDecision'])
        approach = orders.comparison(NS(NumRebuilds=0), XCOMHISTORY=self.board, TACTICALRULES=self.rules,
                                     Squad=self.squad)
        gate = MAIN.index('if (bCheckApproach && (!Approach.CurrentMap()', MAIN.index('bSuccess = PC.GameStateMoveUnitSingle'))
        start = MAIN.index('bCaptureRoutineArm = !bArea')
        end = MAIN.index('RecordAction(BestUnit, BestAction, BestTargetIndex);', start)
        body = orders.validation() + MAIN[gate:MAIN.index('if (FireOrder != none', gate)] + MAIN[start:end]
        body = body.replace("class'APX_CombatPlanner'.default.", "CombatPlanner.")
        body = body.replace("class'XComGameStateContext_Ability'.static.", "Native.")
        body += MAIN[MAIN.index('if (MissionRecorder != none)', end):MAIN.index('if (!bMove && !bArea && FireOrder', end)]
        body += MAIN[MAIN.index('++ActionsThisTurn;', end):]
        body = 'ActionsThisTurn=0; MeaningfulActionsThisTurn=0; RejectedContactFrame=none;' + body
        body += 'return (ActionsThisTurn, MeaningfulActionsThisTurn);'
        self.native = Mock()
        self.native.ActivateAbility_ReturnContext.return_value = object() if accepted else None
        self.stop = Mock()
        env.update(self=driver, PullView=None, Approach=approach, bRoutineOverwatchContext=True,
                   Ability=self.action, OwnedSourceID=self.unit.ObjectID, OwnedAbilityID=self.action.ObjectID,
                   DetonationCaptureFrame=self.f.stop_frame, FMax=max, DecisionInterval=0.1, Native=self.native,
                   StopWithStatus=self.stop, StatusRejected='rejected', RoutineOverwatch=Mock())
        return compile_fragment('SweepSubmit', '', body, env)()

    def report(self, text):
        """Run the actual JSON and human report consumers on a flushed recorder sequence."""
        report = LOG.analyze_logs([('Launch.log', text)])
        row, = report['sessions'][0]['decision_evidence']['decisions']
        return row, LOG.human_summary(report)

    def test_decision_and_receipt(self):
        """Compare real recorded native success, refusal, recording disabled and same-frame resume."""
        for enabled, accepted in ((True, True), (True, False), (False, True)):
            with self.subTest(enabled=enabled, accepted=accepted):
                if not enabled or not accepted:
                    self.setUp()
                fixture = recording.RecorderBudgetTests()
                fixture.setUp()
                logs, state = fixture.install_recorder(100)
                recorder = fixture.recorder if enabled else None
                self.f.trace_option.__globals__['MissionRecorder'] = recorder
                state['Emit']('start', '|player=1|revision=mission-report-v164')
                state['Emit']('decision', '|turn=2|history=1560')
                state['PreparedChoiceFields'] = ('|kind=action|unit=99|score=2|target=99|ability=Overwatch'
                                                 '|ability_id=9911|history_before=1560|turn=2')
                self.assertEqual((True, [], 2), self.plan()[:3])
                env = self.decision(recorder)
                self.assertFalse(self.f.no_plan.stop_gate(reserve=env['bSweepReserve']))
                counts = self.dispatch(env, accepted)
                self.native.ActivateAbility_ReturnContext.assert_called_once_with(self.row, 0, [])
                self.assertEqual((1, 0) if accepted else None, counts)
                self.assertEqual(int(not accepted), self.stop.call_count)
                self.assertEqual([99], self.window.Used)
                self.assertEqual('limit', self.gate())
                fixture.recorder.FlushRoutineOverwatchMarkers()
                if enabled:
                    text = '\n'.join(logs)
                    row, summary = self.report(text)
                    self.assertTrue(row['sweep_reserve']['matches_order'])
                    self.assertIn('gate=unsafe_route response=' + ('accepted_no_result' if accepted else 'rejected'), summary)
                    self.check_logs(text)
                else:
                    self.assertEqual(2, len(logs))
                self.f.stop_state.bEnabled = False
                self.f.stop_state.bEnabled = True
                before = self.f.solver.call_count
                self.plan()
                self.assertEqual(before, self.f.solver.call_count)
                self.assertFalse(self.decision()['bSweepReserve'])

    def check_logs(self, text):
        """Never join an old, ambiguous or later manual response by proximity."""
        for old, new in (('v164', 'v163'), ('owner=1', 'owner=2'), ('turn=2 history=', 'turn=3 history='),
                         ('arm=9911', 'arm=9911 arm=9911'), ('history=1560 unit=', 'history=1559 unit=')):
            self.assertNotIn('sweep_reserve', self.report(text.replace(old, new))[0], old)
        self.assertIn('response=unmatched', self.report(text.replace('target=99', 'target=100'))[1])
        self.assertIn('response=missing', self.report('\n'.join(line for line in text.splitlines()
                                                               if '|event=chosen|' not in line))[1])
        limited = self.report(text.replace('gate=unsafe_route', 'gate=limit'))[0]['sweep_reserve']
        self.assertNotIn('matches_order', limited)
        detail = text.replace('gate=unsafe_route', 'gate=limit limit_reason=spent_actor')
        item, summary = self.report(detail)
        self.assertEqual('spent_actor', item['sweep_reserve']['limit_reason'])
        self.assertIn('limit_reason=spent_actor', summary)

    def test_precedence_and_stale_dispatch(self):
        """Urgency, contact, setup and final live cache drift veto the exception without spending it."""
        self.plan()
        env = self.decision()
        self.assertTrue(env['bSweepReserve'])
        for key in ('bCombatThreats', 'bPatrolActive', 'bAnyReadyObjective', 'bSquadUrgentHealAvailable',
                    'bSelectedPatrolReaction', 'bCoordinateOpening', 'bContactSnapshotComplete',
                    'bSquadOverwatchSafe', 'bMove', 'bArea', 'bHavePlan'):
            with self.subTest(key=key):
                self.assertFalse(self.decision(**{key: not env[key]})['bSweepReserve'])
        for key, value in (('BestScore', 3), ('MeaningfulActionsThisTurn', 1),
                           ('AmbushPreparationActions', 1), ('CivilianMargin', 0)):
            self.assertFalse(self.decision(**{key: value})['bSweepReserve'])
        for obj, key, value in ((self.row, 'AvailableCode', 'AA_NoActionPoints'), (self.board, 'index', 1561),
                                (self.rules, 'GetCachedUnitActionPlayerRef', lambda: NS(ObjectID=2)),
                                (self.env['WorldInfo'], 'Pauser', 1),
                                (self.hazard, 'HasBlockingHazard', lambda *_: True)):
            with self.subTest(key=key), patch.object(obj, key, value):
                self.dispatch(env)
                self.native.ActivateAbility_ReturnContext.assert_not_called()
        self.assertEqual([], self.window.Used)


    def test_second_actor_requires_new_trial_then_stops(self):
        """Two separate decisions share a controller allowance, never a queue of existing offers."""
        first = self.f.sweep_partner(100, [300])
        self.plan(partners=[first])
        self.assertEqual([99, 100], list(self.f.risk_actors))
        self.assertEqual((1, 0), self.dispatch(self.decision()))
        self.assertFalse(self.decision()['bSweepReserve'])
        f = self.f
        self.equip(first.unit, 'LongWatch', 2)
        f.local_tiles = []
        self.new_decision(first, 1561, 2)
        self.assertEqual([100], list(f.risk_actors))
        self.assertEqual('unproven_route', self.reason(f.unit, self.row, 0, 1, 2, 1561, f.state, object(), f.risk_actors))
        env = self.decision(FocusHistoryIndex=1561)
        self.assertTrue(env['bSweepReserve'])
        self.assertEqual((1, 0), self.dispatch(env))
        self.assertEqual([99, 100], self.window.Used)
        self.new_decision(first, 1562, 3)
        env = self.decision(FocusHistoryIndex=1562, PlayerState=NS(PlayerTurnCount=3))
        self.assertTrue(f.no_plan.stop_gate(reserve=env['bSweepReserve']))
        self.assertEqual('limit', self.reason(self.unit, self.row, 0, 1, 3, 1562, f.state, object(), f.risk_actors))


    def new_decision(self, partner, index, turn):
        """Keep older frames readable while rerunning the whole pre-stop probe on a new one."""
        f = self.f
        f.stop_history = self.board.index = index
        self.frames[index] = f.stop_frame = object()
        self.env['IsCurrentAidDecision'].__globals__['DetonationCaptureFrame'] = f.stop_frame
        self.window.Observe(self.board, f.state, 1, turn)
        self.run_stop(f.unit, self.primary.failed_goal, index, self.score, True, *self.primary.remaining, partners=[partner])
