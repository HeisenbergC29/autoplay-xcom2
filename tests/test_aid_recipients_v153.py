"""#536. Pre-order Aid Protocol evidence through the real support, timing and order gates."""
from copy import deepcopy
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_aid_choice_v140 as orders
import test_aid_exposure_v94 as exposure
import test_aid_timing as aid
import test_pull_bind_v147 as prior
import test_routine_overwatch_evidence as recording
from test_live_unit_stats import UCArray
from test_mission_log import record
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

REVIEW = (CLASSES / 'APX_AidReview.uc').read_text(encoding='utf-8-sig')
CHOOSE = function_body(aid.COMBAT.read_text(encoding='utf-8-sig'), 'ChooseAction')


def observer(case, ability=99):
    """Bind all review methods to one instance, preserving the frame and identity gates."""
    unit = case.f.source
    unit.FindAbility = lambda name: aid.ref(ability if name == 'AidProtocol' else 111)
    view = NS(**vars(case.t))
    env = vars(view)
    env.update(NewReview=lambda: view, Rows=UCArray(), NativeDetail='', WinnerDetail='', ChoiceDetail='')
    attributes = 'Driver,Caster,Frame,PlayerID,AbilityID,Gate,Count,ChosenSlot,NativeDetail,' \
                 'ContactDetail,WinnerDetail,ChoiceDetail,Rows'
    for name, params in re.findall(r'\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{', REVIEW, re.S):
        args = ','.join(part.split()[-1] for part in params.split(',') if part.strip())
        body = function_body(REVIEW, name).replace("new(OwnerDriver) class'APX_AidReview'", 'NewReview()')
        body = body.replace('for (Index = 0; Index < Rows.Length; ++Index)', 'for Index in range(Rows.Length)')
        fn = compile_fragment(name, args, 'global ' + attributes + ';' + body, env)
        env[name] = FunctionType(fn.__code__, env)
    return view.Open(case.t, unit, case.index)


def scan(case, view, competing=None, pair=None):
    """Execute the production cache, input filters, support loop and final local selection."""
    f, t = case.f, case.t
    t.ReadContacts(f.source, f.visible, t.Contacts, t.PossibleReactions)
    head = CHOOSE[CHOOSE.index('Action = EmptyAction;'):CHOOSE.index("if (AbilityName == 'Faceoff')")]
    head = re.sub(r"class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer\(.*?\);",
                  'VisibleEnemies=Visible();', head, flags=re.S)
    branch = CHOOSE[CHOOSE.index('else if (default.SupportAbilities.Find'):CHOOSE.index('else if (IsSupportedRevival')]
    branch = branch.replace('else if (default.SupportAbilities.Find', 'if (SupportAbilities.Find')
    branch = re.sub(r"class'(\w+)'\.static\.", r'\1.', branch)
    branch = branch.replace('Index = BestSupportTarget(', 'Index,CandidateScore = BestSupportTarget(')
    branch = branch.replace('CandidateScore = APX_ActionEconomy.ScoreWithRetainedAttack(',
                            'CandidateScore,FollowUpAbilityID,FollowUpTargetID,RetainedAttackValue = '
                            'APX_ActionEconomy.SequenceWithOutputs(')
    tail = CHOOSE[CHOOSE.index('if (AidReview != none)\n        AidReview.EndScan'):]
    tail = tail.replace('return bFound;', 'return (Action.AbilityObjectRef.ObjectID,TargetIndex,Score);')
    env = dict(vars(t), RangedFocusTargetID=0, CivilianMargin=-1, UnitState=f.source, UnitCache=NS(), Visible=lambda: f.visible, APX_AidTiming=t,
               AidReview=view, HunkerRecorder=None, EmptyAction=orders.offer(0), StandingShots=None, SupportAbilities=UCArray(['AidProtocol']),
               bRoutineReloadPolicy=False, ScoreSupport=t.APX_CombatPlanner.ScoreSupport, PairOpening=pair)
    env['BestSupportTarget'] = exposure.bind_selection(env)
    defaults = ('bFound=false; CandidateScore=0; AidContacts=UCArray(); AidReactions=UCArray();'
                'FollowUpAbilityID=0; FollowUpTargetID=0; RetainedAttackValue=0;')
    if competing:
        env['Other'], env['OtherScore'] = competing
        head = head.replace('foreach UnitCache', 'Action=Other; Score=OtherScore; bFound=true; foreach UnitCache')
    return compile_fragment('ChooseSupport', '', defaults + head + branch + '}' + tail, env)()


def report(markers, receipt='', revision=153, history=2):
    """Deliver optional markers after the order, as in the actual deferred recorder."""
    rows = [record(1, 'start', f'revision=mission-report-v{revision}'),
            record(2, 'decision', f'history={history}|turn=1')]
    if receipt:
        rows.append(record(3, 'chosen', receipt))
    for kind, details in markers:
        rows.append(record(len(rows) + 1, 'marker', f'kind={kind}|details={details}'))
    return prior.AidChainTests.analyze('\n'.join(rows))


class RecipientEvidence(unittest.TestCase):
    """Observe decisions without changing native action order or charging for a second scan."""

    def test_redirect_through_dispatch_and_report(self):
        """One legal cast, a single projected attack and the same result with the observer disabled."""
        for targets in ((11, 12), (12, 11)):
            results = []
            for recording in (False, True):
                case = orders.Encounter(targets=targets)
                case.shot()
                f, t = case.f, case.t
                view = observer(case) if recording else None
                if not recording:
                    t.MissionRecorder = None
                risk = t.APX_MissionPlanner
                risk.ThreatRiskAtTile = Mock(wraps=risk.ThreatRiskAtTile)
                ability, slot, score = scan(case, view)
                self.assertEqual((99, targets.index(12)), (ability, slot))
                if view:
                    view.Queue(t.MissionRecorder)
                t.RememberMove(f.mover, UCArray([10, 30, 11]), 26, 'blue')
                case.before = deepcopy(f.action)
                case.order = t.ApplyAidTiming(t, case.index, f.visible, f.source, case.before, slot, score, UCArray(), '')
                orders.submission(case, review=view)
                case.cast.assert_called_once_with(case.before, targets.index(11), [])
                case.move.assert_not_called()
                results.append((slot, score, case.order[2:4], risk.ThreatRiskAtTile.call_count))
                if not recording:
                    self.assertFalse(f.records)
                    continue
                row, text = report(f.records, 'kind=action|unit=11|ability=AidProtocol|ability_id=99|target=11'
                                   f'|target_index={targets.index(11)}|score={case.order[3]}|accepted=True')
                review = row['aid_review']
                first, = review['offers']
                self.assertEqual((12, 41, 80, 50), tuple(first['winner'][k] for k in
                                                        ('target', 'retained', 'follow', 'follow_target')))
                self.assertEqual(('redirect', 11, 11), (review['timing']['order'], review['timing']['other'],
                                                        review['plan']['target']))
                self.assertIn('target=11 lower_score', text)
                self.assertIn('target=12 selected', text)
                self.assertNotEqual('matched_result', row['status'])
            self.assertEqual(*results)

    def test_move_and_overwatch_do_not_erase_the_offer(self):
        """D42–44 style squad plans preserve an earlier cast, another action or a failed threshold."""
        for risk, plan, score in ((14.0727, 'move', 62), (10.3475, 'move', 38.9265), (5.9999, 'action', 5)):
            case = orders.Encounter()
            f, t, view = case.f, case.t, observer(case)
            f.mover.hp, f.mover.GetMaxStat = 2, lambda _: 5
            f.exposed.update({10: risk / 1.4, 0: 0})
            competitor = (orders.offer(80, 50), 61.82) if score == 62 else (orders.offer(92, 11), 5)
            local, slot, value = scan(case, view, competitor)
            view.Queue(t.MissionRecorder)
            move = plan == 'move'
            unit = 12 if move else 11
            f.records.append(('aid_plan', view.Plan(2, unit, move, False, local, slot, score)))
            receipt = f'kind={plan}|unit={unit}|score={score}|accepted=False'
            if not move:
                receipt += '|ability=Overwatch|ability_id=92|target_index=-1'
            row, text = report(f.records, receipt)
            self.assertEqual('rejected', row['status'])
            review = row['aid_review']
            first, = review['offers']
            self.assertEqual((plan, unit, score), tuple(review['plan'][k] for k in ('kind', 'unit', 'score')))
            self.assertNotIn('timing', review)
            self.assertEqual((local, value), (first['local']['ability_id'], first['local']['score']))
            self.assertEqual({62: 80, 38.9265: 99, 5: 92}[score], local)
            target, caster = first['recipients']
            self.assertEqual('below_threshold', caster['reason'])
            self.assertAlmostEqual({62: 36.02908, 38.9265: 34.539, 5: -10000}[score], target['score'])
            self.assertIn(f"target=12 {target['reason']}", text)

    def test_eligibility_and_real_six_boundary(self):
        """Keep failures in native order without manufacturing HP, bonus or follow-up data."""
        targets = (12, 11, 0, 13, 14, 15, 16, 17)
        case = orders.Encounter(targets=targets)
        f, view = case.f, observer(case)
        f.source.IsUnitAffectedByEffectName = lambda _: True
        f.other.IsAlive = lambda: False
        for uid in range(14, 18):
            f.objects[uid] = aid.soldier(uid, 10)
        f.objects[14].IsIncapacitated = lambda: True
        f.source.IsFriendlyUnit = lambda u: u.ObjectID != 15
        f.objects[16].IsCivilian = lambda: True
        f.objects[17].GetMyTemplate = lambda: NS(bIsCosmetic=True)
        f.mover.hp, f.mover.GetMaxStat = 2, lambda _: 5
        case.t.APX_MissionPlanner.CombinedExposure = lambda *_: 6
        self.assertEqual((99, 0, 32.8), scan(case, view))
        view.Queue(case.t.MissionRecorder)
        self.assertEqual(2, len(f.records))
        row, text = report(f.records[::-1])
        first, = row['aid_review']['offers']
        self.assertEqual(['selected', 'active', 'missing', 'dead', 'incapacitated', 'not_friendly',
                          'civilian', 'cosmetic'], [r['reason'] for r in first['recipients']])
        self.assertIn('slot=1 target=11 active', text)
        self.assertNotIn('hp', first['recipients'][1])
        self.assertEqual('incomplete', report(f.records[:1])[0]['aid_review']['offers'][0]['gate'])
        self.assertNotIn('aid_review', report(f.records + f.records)[0])

    def test_rifle_risk_across_native_slots(self):
        """One exposed ally faces a lethal shot. Preserve both that premium and the caster kit."""
        scene = exposure.AidExposureTests()
        scene.setUp()
        case = orders.Encounter(targets=(11,12), fixture=scene.fx)
        case.f.exposed.update({0:30,10:30})
        case.f.source.last_kit = True
        case.t.APX_MissionPlanner.AidGunValue = lambda u,*_:10 if u.ObjectID == 12 else 0
        view = observer(case)
        scan(case,view)
        view.Queue(case.t.MissionRecorder)
        offer, = report(case.f.records, revision=206)[0]['aid_review']['offers']
        caster, ally = offer['recipients']
        self.assertEqual((4,10), (caster['kit_value'],ally['gun_value']))
        self.assertEqual(0, ally['kit_value'])

    def test_control_floor_and_bypassed_defense(self):
        """Use the installed chain and real RiskAt to distinguish a floor from ordinary exposure."""
        scene = exposure.AidExposureTests()
        scene.setUp()
        case = orders.Encounter(targets=(11,), fixture=scene.fx)
        case.f.exposed[0] = 0
        view = observer(case)
        self.assertEqual(99, scan(case, view)[0])
        view.Queue(case.t.MissionRecorder)
        first = report(case.f.records)[0]['aid_review']['offers'][0]['recipients'][0]
        self.assertEqual((0, 6, 30, 101, 102, 10.8), tuple(first[k] for k in
                                                        ('ordinary', 'risk', 'defense', 'pull', 'bind', 'control')))
        self.assertAlmostEqual(29.2, first['score'])
        case = orders.Encounter()
        case.f.aim.bGuaranteedHit = True
        view = observer(case)
        self.assertEqual(0, scan(case, view)[0])
        view.Queue(case.t.MissionRecorder)
        offer = report(case.f.records)[0]['aid_review']['offers'][0]
        self.assertIsNone(offer['winner'])
        self.assertTrue(all(r['reason'] == 'no_threat' for r in offer['recipients']))

    def test_unavailable_missing_empty_and_limited(self):
        """A missing observation, cache, action, AP, input and empty target list are distinct states."""
        case = orders.Encounter()
        self.assertIsNone(observer(case, 0))
        self.assertNotIn('aid_review', report([])[0])
        for gate in ('cache_missing', 'offer_missing', 'no_ap', 'cooldown', 'no_input', 'free_aim',
                     'no_targets', 'ambiguous', 'limited'):
            case = orders.Encounter(targets=() if gate == 'no_targets' else (11,) * (17 if gate == 'limited' else 1))
            view, action = observer(case), case.f.action
            if gate == 'offer_missing':
                case.rows[11].remove(action)
            if gate == 'ambiguous':
                case.rows[11].append(action)
            if gate in ('no_ap', 'cooldown'):
                action.AvailableCode = 'AA_CannotAfford_ActionPoints' if gate == 'no_ap' else 'AA_Cooldown'
            action.bInputTriggered = gate != 'no_input'
            action.bFreeAim = gate == 'free_aim'
            if gate != 'cache_missing':
                scan(case, view)
            view.Queue(case.t.MissionRecorder)
            row, text = report(case.f.records)
            first, = row['aid_review']['offers']
            expected = 'unavailable' if gate in ('no_ap', 'cooldown', 'no_input', 'free_aim') else gate
            self.assertEqual(expected, first['gate'])
            self.assertIn(expected, text)
            self.assertNotIn('recipients', first)
            if expected == 'unavailable':
                self.assertEqual(action.AvailableCode, first['code'])

    def test_interrupted_frame_and_caster(self):
        """Neither an old cache nor an ownership switch can certify a target or dispatch."""
        for changed in ('cache', 'history', 'owner', 'action_player', 'actor', 'removed', 'partial'):
            case = orders.Encounter()
            f, t, view = case.f, case.t, observer(case)
            scan(case, view)
            if changed == 'cache':
                view.ReadCache(NS(UnitObjectRef=aid.ref(11), LastUpdateHistoryIndex=1))
            elif changed == 'history':
                f.h.add(None)
            elif changed == 'owner':
                f.aid.OwnerStateObject = aid.ref(12)
            elif changed == 'action_player':
                t.TACTICALRULES.GetCachedUnitActionPlayerRef = lambda: aid.ref(2)
            elif changed == 'actor':
                f.objects[11] = aid.soldier(11, 0)
            elif changed == 'removed':
                f.aid.bRemoved = True
            else:
                view.Rows.pop()
            view.Queue(t.MissionRecorder)
            offer, = report(f.records)[0]['aid_review']['offers']
            self.assertEqual('interrupted', offer['gate'])
            self.assertNotIn('winner', offer)
            self.assertNotIn('slot_', f.records[0][1])
            case.cast.assert_not_called()
            case.move.assert_not_called()

    def test_tied_casters_and_uncertain_contacts(self):
        """Resolve equal prices from the real stable ID and never merge two casters' estimates."""
        case = orders.Encounter()
        f, t, view = case.f, case.t, observer(case)
        f.exposed[0] = f.exposed[10]
        self.assertEqual(1, scan(case, view)[1])
        view.Queue(t.MissionRecorder)
        details = f.records[0][1]
        second = details.replace('unit=11', 'unit=13').replace('id=99', 'id=100')
        f.records += [('aid_offer', second), ('aid_plan', view.Plan(2, 12, False, True, 94, 0, 62))]
        row, text = report(f.records)
        offers = row['aid_review']['offers']
        self.assertEqual([11, 13], [o['unit'] for o in offers])
        self.assertTrue(all(o['winner']['target'] == 11 for o in offers))
        self.assertIn('target=12 same_displayed_score', text)
        self.assertEqual('area', row['aid_review']['plan']['kind'])
        self.assertEqual('no_recorded_order', row['status'])
        f.records.clear()
        f.visible[:] = [aid.ref(9999)]
        view = observer(case)
        scan(case, view)
        view.Queue(t.MissionRecorder)
        self.assertTrue(report(f.records)[0]['aid_review']['offers'][0]['uncertain'])

    def test_invalid_or_late_marker_is_never_reused(self):
        """Reject contradictory prices, duplicate fields, stale frames and inconsistent orders."""
        case = orders.Encounter()
        view = observer(case)
        scan(case, view)
        view.Queue(case.t.MissionRecorder)
        kind, detail = case.f.records[0]
        self.assertNotIn('aid_review', report(case.f.records, revision=152)[0])
        self.assertNotIn('aid_review', report(case.f.records, history=3)[0])
        for before, after in (('unit=11', 'unit=11 unit=13'), ('targets=2', 'targets=3'),
                              ('best=0', 'best=1'), ('uncertain=False', 'uncertain=maybe'),
                              ('AA_Success', 'AA_Cooldown'), ('slot_0=', 'slot_2='),
                              ('retained=0', 'retained=NaN'), ('follow=0', 'follow=90'),
                              ('qualified', 'below_threshold'), ('total=', 'total=9'),
                              ('ability_id=99', 'ability_id=99999999999'), ('player=1', 'player=0')):
            with self.subTest(field=before):
                self.assertIn(before, detail)
                self.assertNotIn('aid_review', report([(kind, detail.replace(before, after))])[0])
        plan = ('aid_plan', view.Plan(2, 11, False, False, 99, 0, view.Rows.Length))
        for receipt in ('kind=action|unit=11|target=11', 'kind=move|unit=11', 'kind=action|unit=12',
                        'kind=action|unit=11|history_before=3'):
            self.assertNotIn('aid_review', report(case.f.records + [plan], receipt)[0])
        self.assertNotIn('aid_review', report(case.f.records + [plan, plan])[0])

    def test_recorder_reserves_the_order_and_one_spare_line(self):
        """Four real chunks fit at the upper bound. The shared budget can discard the last two."""
        case = orders.Encounter(targets=(11, 12) * 8)
        view = observer(case)
        scan(case, view)
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        logs, state = budget.install_recorder(4)
        view.Queue(budget.recorder)
        self.assertEqual(['aid_offer'] * 4, state['PendingRoutineKinds'])
        self.assertFalse(logs)
        budget.recorder.ChosenAction(case.f.source, case.f.action, 1, 42, False)
        budget.recorder.FlushRoutineOverwatchMarkers()
        self.assertEqual(3, len(logs))
        self.assertIn('event=chosen', logs[0])
        self.assertIn('offset=0', logs[1])
        self.assertIn('offset=4', logs[2])
        self.assertEqual([], state['PendingRoutineKinds'])
        self.assertFalse(state['bLimitReported'])
