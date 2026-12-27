"""#540. Follow a legal native self offer through ranking and deferred evidence with stock API doubles."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

import hunker_fixture as native
import test_regeneration_choice_v106 as regen
import test_routine_overwatch_evidence as recording
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record

ref = native.ref


def analyze(lines):
    """Run the public session and text analysis on actual recorder output."""
    data = LOG.analyze_logs([('Launch.log', '\n'.join(lines))])
    session, = data['sessions']
    decision, = session['decision_evidence']['decisions']
    return decision, LOG.human_summary(data), session['hunker_down']


def replay(*details, revision=155, player=1, history=42, choice=''):
    """Feed missing or conflicting rows to the same decision parser, including a later marker clock."""
    rows = [record(1, 'start', f'player={player}|revision=mission-report-v{revision}'),
            record(2, 'decision', f'turn=4|history={history}')]
    if choice:
        rows.append(record(3, 'chosen', choice))
    for detail in details:
        rows.append(record(len(rows) + 1, 'marker', 'kind=hunker_offer|history=43|details=' + detail))
    return analyze(rows)[0].get('hunker_offers', [])


class HunkerChoiceTests(unittest.TestCase):
    """Exercise the real self branch, including its competition with a current attack."""

    def setUp(self):
        """Keep 2/5 HP, tile, action point, direct alternative and raw risk fixed."""
        self.case = regen.RegenerationTests()
        self.case.setUp()
        f = self.f = self.case.f
        f.targets.pop()
        regen.install_defense(f, 'HunkerDown', 30)
        f.attacker.stats['eStat_HP'] = 2
        f.attacker.GetMaxStat.return_value = 5
        self.roll = f.incoming.AbilityToHitCalc
        self.action = f.actions[-1]
        self.hunker = f.objects[130]
        self.recorder = Mock()

    def choose(self, recorder=None):
        """Inspect the actual candidate, slot and score before controller submission."""
        return self.f.choose(include_defense=True, ContactHistoryIndex=self.f.index, HunkerRecorder=recorder)

    def offer(self):
        """Require one marker for one scoring pass, regardless of which action won."""
        self.recorder.reset_mock()
        self.choose(self.recorder)
        self.recorder.QueueRoutineOverwatchMarker.assert_called_once()
        kind, detail = self.recorder.QueueRoutineOverwatchMarker.call_args.args
        self.assertEqual('hunker_offer', kind)
        row, = replay(detail)
        return row

    def test_choice_to_deferred_report(self):
        """Use actual queue, chosen and flush code. Supply the identity fields and native acceptance."""
        f = self.f
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        f.index = budget.h.GetCurrentHistoryIndex()
        for guaranteed, expected, score in ((False, 130, 44.2), (True, 120, 1)):
            self.roll.bGuaranteedHit = guaranteed
            logs, state = budget.install_recorder(100)
            state['Emit']('start', '|player=1|revision=mission-report-v155')
            state['Emit']('decision', f'|turn=1|history={f.index}')
            f.rules.VisibilityMgr.GetVisibilityInfo.reset_mock()
            found, action, slot, value = self.choose(budget.recorder)
            self.assertTrue(found)
            self.assertEqual(expected, action.AbilityObjectRef.ObjectID)
            target = action.AvailableTargets[slot].PrimaryTarget.ObjectID
            self.assertEqual(1 if expected == 130 else 10, target)
            name = f.objects[expected].GetMyTemplateName()
            state['PreparedChoiceFields'] = (f'|kind=action|unit=1|target={target}|ability={name}'
                                             f'|ability_id={expected}|history_before={f.index}|score={value}')
            budget.recorder.ChosenAction(f.attacker, action, slot, value, True)
            budget.recorder.FlushRoutineOverwatchMarkers()
            self.assertEqual(int(not guaranteed), f.rules.VisibilityMgr.GetVisibilityInfo.call_count)
            self.assertIn('event=chosen', logs[-2])
            self.assertIn('kind=hunker_offer', logs[-1])
            row, text, outcomes = analyze(logs)
            offer, = row['hunker_offers']
            self.assertEqual((score, expected == 130), (offer['score'], offer['matches_choice']))
            self.assertEqual(int(expected == 130), len(outcomes['orders']))
            self.assertIn('HunkerDown offer unit=1', text)
            self.assertIn('11:bypass' if guaranteed else '11:both', text)
            self.assertEqual((found, action, slot, value), self.choose())
            f.actions.reverse()
        self.assertEqual(['standard'], f.attacker.ActionPoints)

    def test_only_confirmed_sources_count_once_in_either_order(self):
        """A bypass or unknown roll cannot buy protection or erase a different direct threat."""
        f = self.f
        f.enemy.IsMeleeOnly = lambda: False
        native.attack(f, f.enemy, 231, 'DeadEye')
        native.attack(f, f.other, 232, bIndirectFire=True)
        native.attack(f, f.other, 233, 'Custom')
        f.visible.extend([ref(10), ref(11)])
        for _ in range(2):
            row = self.offer()
            self.assertEqual((42, 44.2, 2), (row['risk'], row['score'], len(row['sources'])))
            sources = {s['enemy']: s for s in row['sources']}
            self.assertEqual(('bypass', False), (sources[10]['mode'], sources[10]['used']))
            self.assertTrue(all(sources[11][k] for k in ('uncertain', 'has_bypass', 'used')))
            f.visible.reverse()
            f.other.Abilities.reverse()
        f.visible[:] = [ref(10), ref(11)]
        native.attack(f, f.enemy, 234)
        self.assertAlmostEqual(61.5, self.offer()['risk'])
        self.assertEqual((61.5, 2, 0), f.env['DefensiveRisk'](f.attacker, f.visible, 0, 0))

    def test_direct_roll_gates_are_independent(self):
        """The shooter, source weapon and live effects gate Dodge separately from Defense."""
        f = self.f
        shot = f.objects[230]
        weapon = NS(bRemoved=False, GetMyTemplate=lambda: object(), CanWeaponBeDodged=Mock(return_value=False))
        shot.GetSourceWeapon.return_value = weapon
        self.assertEqual('defense', self.offer()['sources'][0]['mode'])
        weapon.CanWeaponBeDodged.return_value = True
        f.other.IsConcealed.return_value = True
        self.assertEqual('defense', self.offer()['sources'][0]['mode'])
        f.other.IsConcealed.return_value = False
        veto = Mock(return_value=True)
        f.objects[260] = NS(bRemoved=False, GetX2Effect=lambda: NS(ShotsCannotGraze=veto))
        f.other.AffectedByEffects.append(ref(260))
        native.attack(f, f.other, 261)
        self.assertEqual('defense', self.offer()['sources'][0]['mode'])
        veto.assert_called_once()
        f.other.Abilities.pop()
        f.other.AffectedByEffects.pop()
        f.attacker.CanDodge.return_value = False
        self.assertEqual('defense', self.offer()['sources'][0]['mode'])
        f.attacker.CanDodge.return_value = True
        f.rules.VisibilityMgr.GetVisibilityInfo.return_value = False
        source, = self.offer()['sources']
        self.assertEqual(('dodge', True, True), (source['mode'], source['uncertain'], source['used']))
        f.stance.m_aStatChanges[1].StatAmount = 0
        self.assertEqual(1, self.offer()['score'])
        f.rules.VisibilityMgr.GetVisibilityInfo.return_value = True
        self.assertEqual(44.2, self.offer()['score'])
        callback = Mock(side_effect=AssertionError('no external guarantee callbacks'))
        f.other.GetSoldierClassTemplate.return_value = NS(CheckSpecialGuaranteedHitFn=callback)
        self.assertEqual('unknown', self.offer()['sources'][0]['mode'])
        callback.assert_not_called()

    def test_installed_roll_and_target_role(self):
        """Exercise both unit contest stats and the additional-target exception to no primary roll."""
        f = self.f
        for kind, stat, expected in [('StandardMelee', 'will', 'both'), ('DeadEye', 'will', 'bypass'),
                                     ('StatCheck_UnitVsUnit', 'defense', 'defense'),
                                     ('StatCheck_UnitVsUnit', 'dodge', 'dodge'),
                                     ('StatCheck_UnitVsUnit', 'will', 'bypass'), ('PercentChance', 'will', 'bypass'),
                                     ('PanicCheck', 'will', 'bypass'), ('RollStat', 'defense', 'bypass'),
                                     ('Custom', 'will', 'unknown')]:
            self.roll.Class = 'X2AbilityToHitCalc_' + kind
            self.roll.DefenderStat = stat
            source, = self.offer()['sources']
            self.assertEqual(expected, source['mode'])
        self.roll.Class = 'X2AbilityToHitCalc_StandardAim'
        self.roll.bMultiTargetOnly = self.roll.bOnlyMultiHitWithSuccess = True
        self.assertEqual(1, self.offer()['score'])
        f.incoming.AbilityTargetStyle = 'self'
        f.incoming.AbilityMultiTargetStyle = object()
        self.assertEqual(44.2, self.offer()['score'])
        self.roll.bIndirectFire = True
        self.assertEqual(1, self.offer()['score'])
        self.assertEqual((42, 1, 0), f.env['DefensiveRisk'](f.attacker, f.visible, 0, 0))

    def test_incomplete_or_excess_inputs(self):
        """Never convert incomplete or oversized evidence into an all-bypass classification."""
        f = self.f
        for refs in ([], [ref(999)], [ref(230)] * 129):
            f.other.Abilities[:] = refs
            self.assertEqual('unknown', self.offer()['sources'][0]['mode'])
        f.other.Abilities[:] = [ref(230)]
        for change in (dict(OwnerStateObject=ref(10)), dict(bRemoved=True), dict(GetMyTemplate=lambda: None),
                       dict(SourceWeapon=ref(999))):
            original = f.objects[230]
            f.objects[230] = NS(**(vars(original) | change))
            self.assertEqual('unknown', self.offer()['sources'][0]['mode'])
            f.objects[230] = original
        f.incoming.bIsPassive = True
        self.assertEqual('unknown', self.offer()['sources'][0]['mode'])
        f.incoming.bIsPassive = False
        f.visible[:] = [ref(11)] * 17
        row = self.offer()
        self.assertEqual(('limited', [], 1), (row['basis'], row['sources'], row['score']))
        self.assertIsNone(row['melee'])
        f.visible[:] = [ref(11)]
        f.stance.ApplyChance = 50
        self.assertEqual('limited', self.offer()['basis'])

    def test_melee_burning_and_concealment(self):
        """Keep the original close-melee penalty and extinguishing priority even without contact."""
        f = self.f
        f.env['Mission'].TileDistance = lambda *_: 8
        f.visible.append(ref(10))
        row = self.offer()
        self.assertEqual((1, 32.2), (row['melee'], row['score']))
        f.attacker.IsConcealed = lambda: True
        self.assertEqual(1, self.offer()['score'])
        f.visible.clear()
        f.attacker.IsConcealed = lambda: False
        self.assertEqual(1, self.offer()['score'])
        f.attacker.IsBurning = lambda: True
        row = self.offer()
        self.assertEqual(('burning', 130), (row['basis'], row['score']))

    def test_unavailable_or_stale_never_becomes_an_offer(self):
        """Change only the native entry or the owner/frame while reading a contact."""
        f = self.f
        for key, invalid in [('AvailableCode', 'AA_Unavailable'), ('bFreeAim', True), ('bInputTriggered', False),
                             ('AvailableTargets', UCArray([NS(PrimaryTarget=ref(10))]))]:
            old = getattr(self.action, key)
            setattr(self.action, key, invalid)
            self.assertEqual(120, self.choose(self.recorder)[1].AbilityObjectRef.ObjectID)
            setattr(self.action, key, old)
        self.hunker.bRemoved = True
        self.assertEqual(120, self.choose(self.recorder)[1].AbilityObjectRef.ObjectID)
        self.hunker.bRemoved = False
        cache = f.env['ReadCache']
        f.env['ReadCache'] = lambda _: NS(AvailableActions=f.actions, UnitObjectRef=ref(1), LastUpdateHistoryIndex=41)
        self.assertEqual(120, self.choose(self.recorder)[1].AbilityObjectRef.ObjectID)
        f.env['ReadCache'] = cache
        f.rules.GetCachedUnitActionPlayerRef = lambda: ref(9)
        self.assertEqual(120, self.choose(self.recorder)[1].AbilityObjectRef.ObjectID)
        f.rules.GetCachedUnitActionPlayerRef = lambda: ref(1)
        for obj, key, replacement in ((f, 'frame', object()), (f, 'index', 43),
                                      (self.hunker, 'OwnerStateObject', ref(9)), (f.world, 'NumRebuilds', 1)):
            old = getattr(obj, key)
            f.attacker.CanDodge.side_effect = lambda *_: setattr(obj, key, replacement) is None
            self.assertEqual(120, self.choose(self.recorder)[1].AbilityObjectRef.ObjectID)
            setattr(obj, key, old)
        self.recorder.QueueRoutineOverwatchMarker.assert_not_called()

    def test_old_conflicting_and_missing_evidence(self):
        """Require a single valid offer for this owner and pre-order frame, even without a receipt."""
        self.offer()
        detail = self.recorder.QueueRoutineOverwatchMarker.call_args.args[1]
        self.assertFalse(replay(detail)[0]['matches_choice'])
        self.assertFalse(replay(detail, detail))
        for args in (dict(history=43), dict(player=9), dict(revision=154), dict(choice='history_before=41')):
            self.assertFalse(replay(detail, **args))
        for key, change in [('unit=1', 'unit=1 unit=2'), ('score=44.2', 'score=NaN'), ('/11,', '/1,'),
                            ('both', 'invalid'), ('limited=False', 'limited=True'), (',30,True', ',30,False'),
                            ('risk=42', 'risk=-42'), ('owner=1', 'owner=0'), ('sources=list', 'sources=list/0')]:
            self.assertIn(key, detail)
            self.assertFalse(replay(detail.replace(key, change)))

    def test_budget_prefers_the_order(self):
        """Dropping the optional record never consumes the reserved final slot or changes the winner."""
        budget = recording.RecorderBudgetTests()
        budget.setUp()
        lines, state = budget.install_recorder(2)
        found, action, index, value = self.choose(budget.recorder)
        self.assertTrue(found)
        self.assertEqual(130, action.AbilityObjectRef.ObjectID)
        self.assertEqual(['hunker_offer'], state['PendingRoutineKinds'])
        budget.recorder.ChosenAction(self.f.attacker, action, index, value, True)
        budget.recorder.FlushRoutineOverwatchMarkers()
        self.assertEqual(1, len(lines))
        self.assertIn('event=chosen', lines[0])
        self.assertFalse(state['bLimitReported'])
        self.assertFalse(state['PendingRoutineKinds'])
