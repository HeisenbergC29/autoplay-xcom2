"""One real two-actor decision, with only native map, cost and order boundaries doubled."""
from copy import deepcopy
import re
from types import FunctionType, SimpleNamespace as NS
import unittest

import test_aid_choice_v140 as orders
import test_aid_recipients_v153 as recipients
import test_aid_timing as aid
import test_reload_reserve_v58 as reload
import test_routine_overwatch_evidence as recording
import test_wounded_lines_v154 as lines154
from test_hunker_choice_v155 import analyze
from test_mission_log import record
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment, RouteCandidateArray
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / "APX_PairOpening.uc").read_text()
MAIN = aid.DECISION


def empty_row():
    """Initialize the native defaults of one ActorOptions value."""
    return NS(Shot=orders.offer(0), ShotSlot=0, ShotTarget=0, ShotScore=0, HunkerID=0, HunkerScore=0,
              WinnerID=0, WinnerScore=0, Now=0, AfterAP=0, Relief=0)


def pair_for(case):
    """Translate class fields, UC loops, scalar outputs and the fixture's one-dimensional map."""
    t = case.t
    _, movement = reload.bind_movement_points(dict(vars(t), MakePoints=RouteCandidateArray))

    def move_cost(unit, points):
        """Forward the real projection without modifying the soldier's current pool."""
        paid, remaining = movement(unit, points)
        points[:] = remaining
        return paid

    planner = t.APX_MissionPlanner
    planner.ActionPointsAfterBlueMove = move_cost
    planner.HasActiveMissionDeadline = lambda: False
    planner.ShouldEvacuate = planner.HasBleedingSquadmate = lambda _: False
    state = NS(**vars(t))
    env = vars(state)
    fields = []
    for kind, names in re.findall(r'^var (?:private|privatewrite) (\S+) ([^;]+);', SOURCE, re.M):
        for name in names.split(', '):
            fields.append(name)
            env[name] = UCArray() if kind.startswith('array') else '' if kind == 'string' else 0
    env.update(APX_AidTiming=t, APX_SquadPlanner=case.map.Squad, SelectedAction=orders.offer(0),
               APX_HazardKnowledge=NS(NeedsPoisonEscape=lambda _: False), EmptyRow=empty_row)
    defaults = dict(ObserveActor='Row=EmptyRow();', Price='Control=0;', Opportunity='Score=0;')
    for name, params in re.findall(r'\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{', SOURCE, re.S):
        args = ','.join(v.split()[-1] for v in params.split(',') if v.strip())
        body = re.sub(r"class'(\w+)'\.static\.", r'\1.', function_body(SOURCE, name))
        body = re.sub(r'for \((\w+) = 0; \1 < ([\w.]+); \+\+\1\)', r'for \1 in range(\2)', body)
        body = re.sub(r'if \((!?)Timing.ReadRetainedMove\(([^,]+), (\w+), (\w+)\)',
                      r'ok,\3,\4=Timing.ReadRetainedMove(\2,\3,\4); if (\1ok', body)
        if name == 'Describe':
            body = body.replace('Tile.X', 'Tile').replace('Tile.Y', '0').replace('Tile.Z', '0')
        fn = compile_fragment(name, args, 'global '+','.join(fields)+';'+defaults.get(name, '')+body, env)
        env[name] = FunctionType(fn.__code__, env)
    state.Begin(t, case.map, t, case.index, 1)
    return state


def encounter(armed=False, reverse=False, recording=True, shot=62, medic=41, move=64,
              geometry=0, relief=4, credit=0, points=('standard', 'standard')):
    """Use the ordinary Aid scan, an owned firearm and the v154 line result for the retained path."""
    case = orders.Encounter(points, targets=(11,12) if reverse else (12,11))
    f, t = case.f, case.t
    f.mover.hp = 2
    f.sight = {30}
    if armed:
        f.arm()
    if not recording:
        t.MissionRecorder = None
    case.index = f.h.GetCurrentHistoryIndex()
    p = t.PairOpening = pair_for(case)
    case.path = UCArray([10,30,11])
    case.move_value = move
    case.gun = case.shot(81, shot)
    case.rows[12].append(case.rows[11].pop())
    f.objects[81].OwnerStateObject = aid.ref(12)
    case.rifle = case.shot(80, medic)
    for soldier in ((f.mover, f.source) if reverse else (f.source, f.mover)):
        p.ObserveActor(soldier)
        if soldier is f.source:
            p.NoteShot(soldier, case.rifle, 0, medic)
            result, slot, score = recipients.scan(case, None, (case.rifle, medic), pair=p)
            p.NoteWinner(soldier, case.rifle if result == 80 else f.action, slot, score)
        else:
            p.NoteShot(soldier, case.gun, 0, shot)
            p.NoteHunker(soldier, 130, 39)
            p.NoteWinner(soldier, case.gun, 0, shot)
            if shot:
                lines = NS(Current=lambda u,i: u is soldier and i == case.index,
                           Basis='excluded' if geometry == 0 else 'unknown' if geometry < 0 else 'nominal_geometry',
                           LineValue=geometry, PriceCredit=credit, CurrentValue=48, Coverage=lambda:'complete')
                p.NoteLine(soldier, 11, relief, 45, lines)
            else:
                case.rows[12].pop()
                p.NoteWinner(soldier, orders.offer(130), 0, 39)
            t.RememberMove(soldier, case.path, move, 'blue')
    return case


def compare(case, initial='move', **flags):
    """Run the actual replacement and recorder block between global ranking and dispatch."""
    f, t = case.f, case.t
    start = MAIN.index('if (PairOpening != none && bHavePlan')
    body = MAIN[start:MAIN.index('if (AidTiming != none && !IsCurrentAidDecision', start)]
    params = 'BestUnit,BestAction,BestTargetIndex,BestScore,bMove,BestMovePlanner,BestPath,BestMissionContactEvidence'
    body += 'return (bMove,BestUnit,BestTargetIndex,BestScore,BestPath,BestMissionContactEvidence,BestAction);'
    env = dict(vars(t), bHavePlan=True, bArea=False, bAnyReadyObjective=False, bSquadUrgentHealAvailable=False,
               CivilianMargin=-1, bPatrolActive=False, PatrolAmbushPlanner=NS(HasActiveStaging=lambda:False),
               bFocusedGoal=False, bNativeStrikeOnly=False, bSelectedRoute=False, DetonationDecisionHistory=-1,
               BindChoice=0, DelayedThreatEnemies=f.visible, TargetReview=None, BestLocations=UCArray())
    env.update(flags)
    mover = initial == 'move'
    actor = f.source if initial == 'medic_shot' else f.mover
    action = {'move':orders.offer(0), 'shot':case.gun, 'medic_shot':case.rifle, 'hunker':orders.offer(130)}[initial]
    row = t.PairOpening.Actors[t.PairOpening.Actors.Find('Soldier', actor)]
    value = case.move_value if mover else row.WinnerScore
    result = compile_fragment('ChoosePair', params, body, env)(
        actor, deepcopy(action), 0, value, mover, 'mission' if mover else '', UCArray(case.path) if mover else UCArray(), '')
    case.order, case.before = result[:-1], result[-1]
    return t.PairOpening


class OpeningTests(unittest.TestCase):
    """Compare two first orders without committing either actor's second action."""

    def test_crossing(self):
        """The observed middle tile alone changes a move into one protective order on the traveler."""
        for armed in (False, True):
            for reverse in (False, True):
                for record_on in (False, True):
                    with self.subTest(armed=armed, reverse=reverse, recording=record_on):
                        case = encounter(armed, reverse, record_on, geometry=48, credit=48)
                        pair = compare(case)
                        self.assertEqual('protect_crossing' if armed else 'keep_move', pair.Gate)
                        self.assertEqual((1, 0, 1, 0), (pair.MoveAP, pair.ShotAP, case.t.AfterCast, case.t.AfterShot))
                        self.assertEqual((42, 4.2), (case.t.OriginRisk, case.t.EndRisk))
                        self.assertAlmostEqual(55.72, pair.CastCost)
                        self.assertAlmostEqual(5.28 if armed else 0, pair.RouteGain)
                        self.assertEqual(int(record_on), len(case.f.records))
                        orders.submission(case)
                        if armed:
                            case.cast.assert_called_once_with(case.before, int(reverse), [])
                            self.assertEqual(12, case.before.AvailableTargets[case.order[2]].PrimaryTarget.ObjectID)
                            case.move.assert_not_called()
                        else:
                            case.move.assert_called_once()
                            case.cast.assert_not_called()
                        self.assertEqual((2,2), (len(case.f.mover.ActionPoints), len(case.f.source.ActionPoints)))

    def test_actual_line_reader(self):
        """Feed two real LOS forecasts through ChooseMove without a second visibility pass."""
        for remaining, expected in ((False,'excluded'), (True,'nominal_geometry')):
            route = lines154.Route()
            view = lines154.new_lines(route)
            pair = pair_for(orders.Encounter())
            pair.Frame = 10
            pair.ObserveActor(route.unit)
            if remaining:
                route.gates[22] = 'open'
            rank = route.fx.bind_route_score(options=route.options, create=lambda:view, pair=pair)
            rank(route.unit, route.path, route.fx.refs, 17, 13)
            row, = pair.Actors
            self.assertEqual((expected, 'complete', 4, 45.82), (row.Basis, row.Coverage, row.Relief, row.AfterAP))
            self.assertAlmostEqual(5 + (24 - 5) * 34 / 48 if remaining else 0, row.Geometry)
            self.assertEqual(row.Geometry, row.Credit)
            self.assertEqual(2, sum(c.args[0] == 11 for c in
                                   route.fx.visibility.GetVisibilityInfoFromRemoteLocation.call_args_list))

    def test_order_and_new_frame(self):
        """A narrow lead changes only on confirmed loss, then the new history gets a fresh ranking."""
        case = encounter(shot=63)
        pair = compare(case)
        self.assertEqual(('protectable_position', 'shot'), (pair.Gate, pair.Plan))
        self.assertAlmostEqual(68.28, pair.ShotPlan)
        self.assertTrue(pair.Matches(case.f.mover, case.gun, 0))
        self.assertFalse(pair.Matches(case.f.source, case.gun, 0))
        orders.submission(case)
        case.cast.assert_called_once_with(case.gun, 0, [])
        case.move.assert_not_called()
        case.f.h.add(None)
        self.assertFalse(pair.Ready())
        later = encounter(armed=True, shot=63)
        self.assertGreater(later.index, case.index)
        self.assertEqual('aid', compare(later).Plan)
        later.cast.assert_not_called()
        later.move.assert_not_called()

    def test_incomplete_or_retained_fire_and_critical_retreat(self):
        """Do not charge twice for a forecast or override the existing safe-withdrawal waiver."""
        for geometry, coverage, relief, credit, gate in (
                (48, 'complete', 4, 48, 'keep_move'), (-1, 'partial', 4, 29.25, 'keep_move'),
                (15, 'partial', 4, 15, 'keep_move'), (0, 'complete', 110, -1, 'critical_retreat')):
            case = encounter(shot=63, geometry=geometry, relief=relief, credit=credit, armed=relief > 8)
            case.t.PairOpening.Actors[1].Coverage = coverage
            pair = compare(case)
            self.assertEqual((gate, 'keep'), (pair.Gate, pair.Plan))
            self.assertEqual(64 + pair.RouteGain, pair.MovePlan)
            self.assertEqual(63 + pair.StandGain, pair.ShotPlan)

    def test_no_targets_on_last_point(self):
        """A D43-like last AP with Hunker available supplies no shot or future attack value."""
        case = encounter(shot=0)
        case.f.mover.ActionPoints.pop()
        case.f.mover.ap = 1
        pair = compare(case)
        row = replay(pair.Describe())['pair_opening']
        self.assertEqual((0, -1, 0, 39, 'unavailable'), (row['move_ap'], row['shot_ap'], row['shot_plan'],
                                                        row['hunker'], row['line']))
        self.assertEqual('keep_move', row['gate'])

    def test_self_defense_and_actions_first(self):
        """Preserve each ready shooter and never combine Hunker with an attack or cast."""
        for initial in ('shot','medic_shot','hunker'):
            case = encounter(shot=71, medic=80 if initial == 'medic_shot' else 41, points=('standard',))
            if initial == 'hunker':
                pair = case.t.PairOpening
                pair.NoteHunker(case.f.mover, 130, 77)
                pair.NoteWinner(case.f.mover, orders.offer(130), 0, 77)
            pair = compare(case, initial)
            self.assertEqual((initial, 'observe_action_first', 'keep'), (pair.Initial, pair.Gate, pair.Plan))
            self.assertEqual(71 + pair.StandGain, pair.ShotPlan)
            self.assertEqual(-1, case.t.AfterShot)
            self.assertEqual(0, case.t.AfterCast)
        case = encounter(shot=63)
        case.t.PairOpening.NoteWinner(case.f.mover, orders.offer(130), 0, 63.5)
        self.assertEqual('keep_move', compare(case).Gate)

    def test_specialist_alternatives_and_pull(self):
        """A stronger competing use or greater pull exposure prevents staying for a marginal shot."""
        for source in ('move', 'hunker', 'pull'):
            case = encounter(shot=63)
            if source == 'move':
                case.t.RememberMove(case.f.source, UCArray([0,1]), 62, 'alternate')
            elif source == 'hunker':
                case.t.PairOpening.NoteHunker(case.f.source, 131, 62)
            else:
                view = NS(GunValue=0, DecisionIndex=case.index, CurrentDecision=lambda:True, PullID=72, BindID=73, LandingGate='bind_possible')

                def risk(soldier, tile, contacts):
                    """Supply a real control premium only at the unprotected origin."""
                    view.Bonus = 8 if tile == 10 else 0
                    return case.f.exposed[tile]
                view.RiskAt = risk
                case.t.Exposure = view
            pair = compare(case)
            self.assertEqual('keep_move', pair.Gate)
            if source == 'pull':
                self.assertEqual((8, 0, 54), (case.t.OriginControl, case.t.EndControl, pair.StandValue))
            else:
                self.assertEqual((62, 0), (pair.CastCost, pair.StandGain))

    def test_priority_and_typed_costs(self):
        """No qualified promotion from a wrong AP type, unseen arm, bypass or exceptional turn."""
        for reason, expected in (('objective','priority'), ('ruler','priority'), ('deadline','priority'),
                                 ('caster','cast'), ('move','route'), ('shot','shot'), ('lane','uncertain_transit'),
                                 ('contact','contacts'), ('path','route'), ('cooldown','cast')):
            with self.subTest(reason=reason):
                case = encounter(armed=True, points=('move',) if reason == 'caster' else ('standard','standard'))
                f = case.f
                if reason == 'ruler':
                    f.ruler = True
                elif reason == 'deadline':
                    case.t.APX_MissionPlanner.HasActiveMissionDeadline = lambda:True
                elif reason in ('move', 'shot'):
                    f.mover.ActionPoints[:] = ['reserve'] if reason == 'move' else ['move']
                elif reason == 'lane':
                    f.before.clear()
                elif reason == 'contact':
                    case.t.PossibleReactions.append(-1)
                elif reason == 'path':
                    case.path = UCArray([10,31,11])
                elif reason == 'cooldown':
                    f.aid.IsCoolingDown = lambda:True
                pair = compare(case, bAnyReadyObjective=reason == 'objective')
                self.assertEqual((expected, 'keep'), (pair.Gate, pair.Plan))
                self.assertTrue(case.order[0])
                self.assertFalse(pair.Ready())

    def test_one_arm_is_not_all_lanes(self):
        """One observed Overwatch cannot authorize credit for a second unconfirmed shooter."""
        case = encounter(armed=True)
        case.f.objects[60] = NS(ObjectID=60, TileLocation=60)
        case.t.PossibleReactions.append(60)
        pair = compare(case)
        self.assertEqual((2, 'uncertain_transit', 0), (case.t.ReactionLanes, pair.Gate, pair.TransitValue))
        self.assertEqual('keep', pair.Plan)

    def test_vanishing_offer_or_control(self):
        """Intervene between ranking and native submission, including the selected slot and route."""
        for reason in ('offer','actor','player','frame','route','target','map','off','ammo'):
            case = encounter(armed=reason not in ('target','ammo'), shot=63)
            pair = compare(case)
            self.assertNotEqual('keep', pair.Plan)
            if reason == 'offer':
                case.rows[11].remove(case.f.action)
            elif reason == 'actor':
                case.f.mover.GetAssociatedPlayerID = lambda:2
            elif reason == 'player':
                case.current_player = 2
            elif reason == 'frame':
                case.f.h.add(None)
            elif reason == 'route':
                case.f.route_ok = False
            elif reason == 'target':
                case.rows[12][-1] = orders.offer(81,51)
            elif reason == 'map':
                case.t.XWORLD.NumRebuilds += 1
            elif reason == 'off':
                case.t.bEnabled = False
            elif reason == 'ammo':
                case.rows[12][-1].AvailableCode = 'AA_NoAmmo'
            orders.submission(case)
            self.assertEqual((0,0), (case.cast.call_count, case.move.call_count), reason)

    def test_retained_order_still_needs_its_native_offer(self):
        """A retained winner cannot survive loss of its own offer, regardless of optional support."""
        for moving in (False, True):
            case = encounter(shot=62 if moving else 71)
            pair = compare(case, 'move' if moving else 'shot')
            self.assertEqual('keep', pair.Plan)
            self.assertFalse(pair.Tracks(case.f.source, case.rifle, 0, False, ''))
            case.rows[12][0 if moving else 1].AvailableCode = 'AA_Unavailable'
            orders.submission(case)
            case.move.assert_not_called()
            case.cast.assert_not_called()

    def test_ambiguous_or_unrelated(self):
        """Skip a third actor, duplicate cast, excess targets, unrelated winner or healthy partner."""
        for reason in ('third', 'duplicate', 'excess', 'unrelated', 'healthy', 'other_frame'):
            case = encounter(armed=True)
            pair, f = case.t.PairOpening, case.f
            if reason == 'third':
                pair.ObserveActor(f.other)
            elif reason == 'duplicate':
                pair.NoteAid(f.source, f.action, [], [], None)
            elif reason == 'excess':
                pair.NoteShot(f.mover, orders.offer(82,*range(17)), 1, 82)
            elif reason == 'healthy':
                f.mover.hp = 4
            elif reason == 'other_frame':
                f.h.add(None)
            else:
                pair.NoteWinner(f.mover, orders.offer(101), 0, 72)
            compare(case, 'shot' if reason == 'unrelated' else 'move')
            self.assertEqual('', pair.Describe(), reason)


def replay(*details, receipt='', revision=156, player=1, history=2):
    """Feed a chosen order and zero or more delayed observations to the public log analyzer."""
    rows = [record(1, 'start', f'player={player}|revision=mission-report-v{revision}'),
            record(2, 'decision', f'turn=1|history={history}')]
    if receipt:
        rows.append(record(3, 'chosen', receipt))
    for detail in details:
        rows.append(record(len(rows)+1, 'marker', 'kind=pair_opening|details=' + detail))
    return analyze(rows)[0]


class PairEvidenceTests(unittest.TestCase):
    """The decision marker describes an offer independently of the game's response."""

    def test_real_recorder_and_refusal(self):
        """Freeze before dispatch, flush after the receipt, then recover the comparison in JSON and text."""
        case = encounter(armed=True, reverse=True)
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        logs, state = budget.install_recorder(100)
        state['Emit']('start', '|player=1|revision=mission-report-v156')
        state['Emit']('decision', f'|turn=1|history={case.index}')
        case.t.MissionRecorder = budget.recorder
        pair = compare(case)
        self.assertEqual(2, len(logs))
        case.cast.return_value = None
        orders.submission(case)
        case.cast.assert_called_once_with(case.before, 1, [])
        state['PreparedChoiceFields'] = ('|kind=action|unit=11|target=12|ability=AidProtocol|ability_id=99'
                                         f'|target_index=1|history_before={case.index}|score={case.order[3]}')
        budget.recorder.ChosenAction(case.f.source, case.before, 1, case.order[3], False)
        case.t.TransitRisk = 0
        budget.recorder.FlushRoutineOverwatchMarkers()
        self.assertIn('event=chosen', logs[-2])
        self.assertIn('kind=pair_opening', logs[-1])
        decision, summary, _ = analyze(logs)
        row = decision['pair_opening']
        self.assertEqual(('rejected', True, 1, 0, 30.8), (decision['status'], row['matches_choice'],
                         row['patient_slot'], row['self_slot'], row['transit']))
        self.assertAlmostEqual(pair.MovePlan, row['move_plan'])
        self.assertIn('gate=protect_crossing', summary)
        self.assertIn('response=rejected', summary)

    def test_receipt_identity(self):
        """A missing response, another slot or a later controller override never proves execution."""
        detail = compare(encounter(shot=63)).Describe()
        order = 'kind=action|unit=12|ability=StandardShot|ability_id=81|target=50|target_index=0|accepted=True'
        self.assertTrue(replay(detail, receipt=order)['pair_opening']['matches_choice'])
        for changed in ('', order.replace('unit=12','unit=11'), order.replace('target=50','target=51'),
                        order.replace('index=0','index=1'), order.replace('StandardShot','Reload')):
            self.assertFalse(replay(detail, receipt=changed)['pair_opening']['matches_choice'])
        detail = compare(encounter()).Describe()
        move = 'kind=move|move_planner=mission|unit=12|x=11|y=0|z=0|accepted=False'
        self.assertTrue(replay(detail, receipt=move)['pair_opening']['matches_choice'])
        self.assertFalse(replay(detail, receipt=move.replace('y=0','y=1'))['pair_opening']['matches_choice'])

    def test_incomplete_or_corrupt_record(self):
        """Keep a genuine early gate without invented scores and reject conflicting identities or values."""
        blocked = compare(encounter(), bPatrolActive=True).Describe()
        row = replay(blocked)['pair_opening']
        self.assertEqual('priority', row['gate'])
        self.assertNotIn('move_plan', row)
        detail = compare(encounter(shot=63)).Describe()
        for change in (dict(revision=155), dict(history=3), dict(player=2), dict(receipt='history_before=3')):
            self.assertNotIn('pair_opening', replay(detail, **change))
        self.assertNotIn('pair_opening', replay(detail, detail))
        for bad in (detail+' frame=2', detail.replace('plan=shot','plan=aid'),
                    detail.replace('shot_value=63','shot_value=NaN'), detail.split(' margin=')[0],
                    detail.replace('selected=81','selected=82'), detail.replace('self_slot=1','self_slot=0')):
            self.assertNotIn('pair_opening', replay(bad))
