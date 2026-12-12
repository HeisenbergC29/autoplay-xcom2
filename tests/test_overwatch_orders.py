"""Per-order Overwatch evidence from synthetic native frames through the public CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_mission_log import LOG, TOOL
from test_revealed_shooter_tactics_e2e_v45 import encode_session

OW, PATROL = LOG.ORDERS, LOG.PATROL
PHASE = 'phase|phase=decision|turn=1|history=10|history_drained=10'
ORDER = 'chosen|kind=action|accepted=True|unit=7|ability=OverWatch'
ARM = 'result|source=7|source_scope=friendly|ability=overwatch|turn=1|history=11|hit=eHit_Success'
SHOT = ('result|source=7|source_scope=friendly|ability=OverwatchShot|turn=1|history=19'
        '|ow_reserve=spent|hit=eHit_Miss|chance=65|target=42')
DRAIN = 'phase|phase=autoplay|turn=2|history=22|history_drained=22'
WAIT = 'marker|kind=patrol_ambush_wait_confirmed|details=group=22 completed=1 turn=1 evidence=next_local_turn'
WINDOW = 'patrol_window|group=22|history=15|turn=1|kind=wait|complete=True|armed=7,9'
STOP = 'marker|kind=autoplay_stop|history=14|turn=1'
MANUAL = 'phase|phase=manual|history=14|turn=1'
END = 'end|history=27|history_pending=0|reason=tactical_game_ended|outcome=win'


def records(*events):
    """Apply the real parser and give delayed observations distinct decision numbers."""
    return [LOG.parse_record(line) for line in encode_session('fixture', enumerate(events, 1)).splitlines()]


def report(*events):
    """Run the public session summary, including its recording-integrity guards."""
    return LOG.summarize_session('fixture', records('start', *events))['overwatch_orders']


def waits_for_turn(turn, number):
    """Move a complete patrol waiting record and reserve to another player turn."""
    pair = [WAIT.replace('completed=1', f'completed={number}'), WINDOW]
    return [entry.replace('turn=1', f'turn={turn}') for entry in pair]


class OverwatchOrderTests(unittest.TestCase):
    """Validate all matching helpers and the evidence required for negative claims."""

    def test_orders_freeze_ap_and_ignore_rejected_actions(self):
        """Neither an enemy snapshot nor a later decision may change the pre-order AP."""
        rows = records(PHASE, 'unit|scope=friendly|id=7|ap=2', 'unit|scope=visible_enemy|id=7|ap=0',
                       ORDER.replace('True', 'False'), ORDER, 'unit|scope=friendly|id=7|ap=0', ARM,
                       DRAIN, ORDER, ORDER+'|ap_before=1')
        orders = OW.read_orders(rows, PATROL)
        self.assertEqual([2, None, 1], [o['ap_before'] for o in orders])
        self.assertEqual([True, None, False], [o['full_ap'] for o in orders])
        self.assertEqual((5, 1, 7, 10), (orders[0]['decision'], orders[0]['turn'], orders[0]['unit'], orders[0]['history']))

    def test_old_ap_does_not_survive_another_order_or_manual_control(self):
        """Explicit before-action AP is usable, a stale unit snapshot is not."""
        ap = 'unit|scope=friendly|id=7|ap=2'
        move = 'chosen|accepted=True|kind=move|unit=7'
        for events in ((move,), (MANUAL, PHASE), (STOP, PHASE)):
            order, = OW.read_orders(records(PHASE, ap, *events, ORDER), PATROL)
            self.assertIsNone(order['full_ap'])
        order, = OW.read_orders(records(PHASE, ap, ORDER+'|ap_before=True'), PATROL)
        self.assertIsNone(order['ap_before'])

    def test_index_partitions_interrupts_scope_and_turn(self):
        """Deferred frames are sorted by history with strict start and inclusive cutoff."""
        rows = records(SHOT, ARM, SHOT.replace('friendly', 'visible_enemy'),
                       SHOT+'|interruption=eInterruptionStatus_Interrupt',
                       SHOT.replace('source=7', 'source=0'), ARM.replace('turn=1', 'turn=-1'))
        frames, ambiguous, friendly = OW.index_frames(rows, PATROL)
        self.assertEqual({(1, -1), (-1, 7)}, ambiguous)
        self.assertEqual(4, len(friendly))
        self.assertEqual([11, 19], [frame[0] for frame in frames[1, 7]])
        self.assertEqual([19], [h for h, _, _ in OW.order_frames(frames[1, 7], 11, 19)])
        self.assertEqual([], OW.order_frames(frames[1, 7], 19, None))

    def test_arm_and_reserve_require_the_correct_family(self):
        """A different weapon, a Return Fire payment or a provisional roll cannot earn a shot."""
        order = ORDER.replace('OverWatch', 'PistolOverwatch')
        arm = ARM.replace('overwatch', 'PistolOverwatch')
        shot = SHOT.replace('OverwatchShot', 'PistolOverwatchShot')
        for other in (SHOT, shot.replace('spent', 'other'), shot.replace('PistolOverwatchShot', 'PistolReturnFire'),
                      shot+'|interruption=eInterruptionStatus_Interrupt'):
            result = report(PHASE, order, arm, other, DRAIN)
            self.assertEqual((0, 1), (result['fired'], result['no_reaction']))
        result = report(PHASE, order, arm, shot.replace('spent', 'unknown'), DRAIN)
        self.assertEqual('unknown_reserve', result['orders'][0]['reason'])
        result = report(PHASE, order, arm, shot+'|interruption=eInterruptionStatus_Resume', DRAIN)
        self.assertEqual((1, 1), (result['fired'], result['misses']))
        self.assertEqual(1, report(PHASE, ORDER.replace('OverWatch', 'LongWatch'),
                                  ARM.replace('overwatch', 'longwatch'), SHOT, DRAIN)['fired'])

    def test_delayed_shot_and_arm_are_paired_by_native_history(self):
        """The native sequence overrides emission order, including a later turn's phase."""
        rows = records(PHASE, ORDER, DRAIN, SHOT, ARM)
        order, = OW.read_orders(rows, PATROL)
        frames, ambiguous, _ = OW.index_frames(rows, PATROL)
        arm, shots, reason = OW.reconcile(order, None, frames[1, 7], PATROL.collect_evidence(rows),
                                           ambiguous, PATROL, None)
        self.assertIsNone(reason)
        self.assertEqual(11, arm['history'])
        self.assertEqual((19, 65, True), (shots[0]['history'], shots[0]['chance'], shots[0]['miss']))
        self.assertEqual(1, report(PHASE, ORDER, ARM, SHOT)['fired'])

    def test_missing_arm_and_unknown_payment_stay_unconfirmed(self):
        """A successful submission alone does not demonstrate a completed reservation."""
        for events, reason in (
            ((), 'arm_unconfirmed'), ((SHOT,), 'shot_before_arm'),
            ((ARM.replace('eHit_Success', 'eHit_Miss'),), 'ambiguous_arm'),
            ((ARM, ARM.replace('history=11', 'history=17'), SHOT), 'rearmed'),
            ((ARM, SHOT.replace('spent', 'unknown')), 'unknown_reserve'),
            ((ARM, SHOT.replace('turn=1', 'turn=-1')), 'ambiguous_result_context'),
            ((ARM, SHOT.replace('friendly', 'unknown')), 'ambiguous_result_context')):
            with self.subTest(reason=reason):
                result = report(PHASE, ORDER, *events, DRAIN)
                self.assertEqual((0, 0, 1), (result['no_reaction'], result['fired'], result['unconfirmed']))
                self.assertEqual(reason, result['orders'][0]['reason'])

    def test_only_a_drained_turn_proves_absence(self):
        """A timer, team change, pending frames or recorder limit are not a completed interval."""
        for ending in ([], [DRAIN.replace('history_drained=22', 'history_drained=14')],
                       [END.replace('pending=0', 'pending=1')], ['limit', END], ['recording_context_lost', END],
                       [PHASE.replace('decision', 'autoplay')+'|active_team=eTeam_Alien']):
            with self.subTest(ending=ending):
                result = report(PHASE, ORDER, ARM, *ending)
                self.assertEqual('turn_not_drained', result['orders'][0]['reason'])
        for ending in ([DRAIN], [DRAIN, 'limit', END], [END], ['patrol_drain|turn=2|history=22']):
            self.assertEqual(1, report(PHASE, ORDER, ARM, *ending)['no_reaction'])

    def test_gap_in_the_order_interval_cannot_invent_either_outcome(self):
        """Gaps cut later evidence but preserve positive shots resolved before the gap."""
        gap = 'patrol_history_gap|first=15|last=18'
        self.assertEqual('missing_history', report(PHASE, ORDER, ARM, gap, SHOT, DRAIN)['orders'][0]['reason'])
        self.assertEqual(1, report(PHASE, ORDER, ARM, SHOT, 'patrol_history_gap|first=20|last=21', DRAIN)['fired'])
        self.assertEqual(1, report(PHASE, ORDER, ARM, 'patrol_history_gap|first=4|last=10', DRAIN)['no_reaction'])
        self.assertEqual(1, report(PHASE, ORDER, ARM, 'patrol_history_gap|first=22|last=23', DRAIN)['no_reaction'])

    def test_invalid_gap_cannot_be_treated_as_complete_history(self):
        """A missing or reversed interval has no safe bounds for a claim of absence."""
        for gap in ('first=14', 'last=15', 'first=17|last=13', 'first=True|last=1'):
            with self.subTest(gap=gap):
                result = report(PHASE, ORDER, ARM, 'patrol_history_gap|' + gap, DRAIN)
                self.assertEqual('invalid_history_gap', result['orders'][0]['reason'])
                self.assertEqual(0, result['no_reaction'])

    def test_same_actor_off_manual_rearm_then_second_order(self):
        """No shot during manual control belongs to either autoplay order, even after delayed emission."""
        manual_arm = ARM.replace('history=11', 'history=15')
        second = PHASE.replace('history=10', 'history=16')
        new_arm = ARM.replace('history=11', 'history=17')
        manual_shot = SHOT.replace('history=19', 'history=16')
        result = report(PHASE, ORDER, ARM, STOP, MANUAL, second, ORDER, new_arm, DRAIN, SHOT, manual_arm, manual_shot)
        old, new = result['orders']
        self.assertEqual('autoplay_stopped', old['reason'])
        self.assertEqual(17, new['arm_history'])
        self.assertEqual([19], [s['history'] for s in new['shots']])
        self.assertEqual('manual', result['unmatched']['arms'][0]['observed_phase'])
        self.assertEqual([16], [s['history'] for s in result['unmatched']['shots']])

    def test_invalid_or_overlapping_orders_never_reuse_frames(self):
        """Without a unique native interval the analyzer must not pick a convenient order."""
        for rows in ((PHASE, ORDER, ORDER, ARM, SHOT, DRAIN), (ORDER, ARM, DRAIN), (PHASE, MANUAL, ORDER, ARM, DRAIN)):
            result = report(*rows)
            self.assertEqual(result['accepted'], result['unconfirmed'])
            self.assertEqual(1, len(result['unmatched']['arms']))
        self.assertEqual('undated_pause', report(PHASE, ORDER, ARM, 'marker|kind=autoplay_stop', DRAIN)['orders'][0]['reason'])

    def test_confirmed_ambush_requires_a_matching_window_and_reserve(self):
        """The active patrol marker alone or another actor's reserve grants no wait exemption."""
        for events in ((WAIT,), (WINDOW,), (WAIT, WINDOW.replace('7,9', '9')),
                       (WAIT, WINDOW.replace('True', 'False')), (WAIT, WINDOW.replace('wait', 'open')),
                       (WAIT, WINDOW.replace('history=15', 'history=40')),
                       (WAIT, WINDOW.replace('history=15', 'history=10')), (WAIT, WINDOW, WINDOW)):
            with self.subTest(events=events):
                result = report(PHASE, ORDER+'|ap_before=2', ARM, *events, DRAIN)
                self.assertEqual((1, 1, 0), (result['review_no_reaction'], result['review_full_ap'],
                                          result['no_reaction_ambush']))
        result = report(PHASE, ORDER+'|ap_before=2', ARM, DRAIN, WAIT, WINDOW)
        self.assertEqual((1, 0, 1), (result['no_reaction'], result['review_full_ap'], result['no_reaction_ambush']))
        result = report(PHASE, ORDER, ARM, WAIT, WINDOW.replace('history=15', 'history=40'), END)
        self.assertEqual(1, result['review_no_reaction'])

    def test_fourth_wait_is_not_exempt_even_with_a_capped_counter(self):
        """Count each squad turn once for the same patrol, not once per member."""
        events = [entry for t in range(1, 5) for entry in waits_for_turn(t, min(t, 3))]
        rows = records(*events)
        waits = OW.confirmed_waits(rows, PATROL, PATROL.collect_evidence(rows))
        self.assertEqual({(t, actor) for t in (1, 2, 3) for actor in (7, 9)}, set(waits))
        rows = records(*waits_for_turn(3, 3), *waits_for_turn(4, 3))
        late = OW.confirmed_waits(rows, PATROL, PATROL.collect_evidence(rows))
        self.assertNotIn((4, 7), late)
        rows = records(*waits_for_turn(1, 4))
        self.assertEqual({}, OW.confirmed_waits(rows, PATROL, PATROL.collect_evidence(rows)))

    def test_summary_splits_multiple_shots_from_number_of_orders(self):
        """A miss and graze by one actor still consume just one order in the denominator."""
        result = report(PHASE, ORDER, ARM, SHOT, SHOT.replace('19', '20').replace('Miss', 'Graze'), DRAIN)
        self.assertEqual((1, 1, 1), (result['accepted'], result['fired'], result['misses']))
        self.assertEqual(2, len(result['orders'][0]['shots']))
        self.assertIn('eHit_Miss, eHit_Graze', '\n'.join(OW.summary_lines(result)))
        self.assertEqual([], OW.summary_lines(report(PHASE, DRAIN)))

    def test_wait_after_a_shot_and_missing_ap_do_not_grant_exceptions(self):
        """A consumed reserve is no longer waiting, and a missing AP value stays unknown."""
        wait = dict(group=22, number=1, history=15)
        spent = dict(full_ap=True)
        unused = dict(full_ap=None)
        arm = dict(seq=1, history=11)
        OW.annotate_order(spent, arm, [dict(history=14, miss=True)], None, wait)
        OW.annotate_order(unused, arm, [], None, None)
        self.assertIsNone(spent['ambush_wait'])
        counts = OW.order_counts([spent, unused])
        self.assertEqual(1, counts['review_no_reaction'])
        self.assertEqual(0, counts['review_full_ap'])
        self.assertEqual(1, counts['misses'])

    def test_unmatched_arm_shot_and_later_turn_are_not_charged(self):
        """Keep orphan activations visible while separating actors and player turns."""
        result = report(PHASE, ORDER, ARM, ARM.replace('source=7', 'source=9'),
                        SHOT.replace('source=7', 'source=9'), DRAIN, SHOT.replace('turn=1', 'turn=2'))
        self.assertEqual((1, 0, 1), (result['accepted'], result['fired'], result['no_reaction']))
        self.assertEqual(1, len(result['unmatched']['arms']))
        self.assertEqual(2, len(result['unmatched']['shots']))


class OrderReportsEndToEnd(unittest.TestCase):
    """Run the shipped ZIP reader, duplicate handling, text report and JSON writer."""

    def test_two_actors_deferred_miss_and_reserve_without_an_order(self):
        """One late shot cannot clear a different actor's full-AP order in the same turn."""
        events = [(0, 'start'), (1, PHASE), (1, 'unit|scope=friendly|id=7|ap=1'),
                  (1, 'unit|scope=friendly|id=9|ap=2'), (1, ORDER), (2, ORDER.replace('unit=7', 'unit=9')),
                  (2, ARM.replace('source=7', 'source=9').replace('history=11', 'history=12')),
                  (3, DRAIN), (3, SHOT), (3, ARM), (4, ARM.replace('source=7', 'source=6').replace('history=11', 'history=13'))]
        log = encode_session('first', events)
        partial = encode_session('second', [(0, 'start'), (1, PHASE), (1, ORDER), (1, ARM)])
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)/'report.zip'
            output = Path(tmp)/'result.json'
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('Logs/Launch.log', log.encode('utf-16'))
                bundle.writestr('Logs/Launch-backup.log', log+'\n'+partial)
            process = subprocess.run([sys.executable, str(TOOL), str(archive), '--json', str(output)],
                                     cwd=tmp, check=True, capture_output=True, text=True)
            data = json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(len(events), data['duplicate_records'])
        one, two = data['sessions']
        self.assertEqual(3, one['overwatch_observations']['observed_friendly_arm_results'])
        summary = one['overwatch_orders']
        self.assertEqual([7, 9], [s['unit'] for s in summary['by_unit']])
        self.assertEqual([0, 1], [s['review_full_ap'] for s in summary['by_unit']])
        self.assertEqual([1, 0], [s['fired'] for s in summary['by_unit']])
        self.assertEqual(6, summary['unmatched']['arms'][0]['source'])
        self.assertEqual(1, two['overwatch_orders']['unconfirmed'])
        self.assertIn('D1 turn=1 unit=7 AP=1 overwatch fired eHit_Miss', process.stdout)
        self.assertIn('D2 turn=1 unit=9 AP=2 overwatch no_reaction', process.stdout)
        self.assertIn('unconfirmed turn_not_drained', process.stdout)

    def test_broken_record_streams_cannot_prove_no_reaction(self):
        """Parser conflicts and missing sequences keep the denominator but cannot prove a negative."""
        good = encode_session('example', enumerate(('start', PHASE, ORDER, ARM, DRAIN)))
        for broken, reason in (
            (good.replace('seq=5', 'seq=8'), 'sequence_gaps'),
            (good+'\n'+good.replace('history=11', 'history=12'), 'conflicting_records'),
            (good+'\n'+good.splitlines()[-1]+'|incomplete\n'+good.splitlines()[-1].replace(
                'seq=5', 'seq=6').replace('event=phase', 'event=limit'), 'malformed_record'),
            (good+'\n'+good.splitlines()[-1]+'|incomplete', 'malformed_record')):
            with self.subTest(reason=reason):
                mission = LOG.analyze_logs([('Launch.log', broken)])['sessions'][0]
                result = mission['overwatch_orders']
                self.assertEqual((1, 1, 0), (result['accepted'], result['unconfirmed'], result['review_no_reaction']))
                self.assertEqual(reason, result['orders'][0]['reason'])

    def test_four_turns_for_a_single_patrol(self):
        """Even when every counter is capped at three the fourth turn is reviewable."""
        events = []
        for turn in range(1, 5):
            offset = 30*turn
            events.extend([f'phase|turn={turn}|phase=decision|history={offset}|history_drained={offset}',
                           ORDER+'|ap_before=2',
                           ARM.replace('turn=1', f'turn={turn}').replace('history=11', f'history={offset+1}'),
                           WAIT.replace('turn=1', f'turn={turn}').replace('completed=1', f'completed={min(turn, 3)}'),
                           WINDOW.replace('turn=1', f'turn={turn}').replace('history=15', f'history={offset+3}')])
        result = report(*events, 'patrol_drain|turn=5|history=150')
        self.assertEqual((4, 3, 1), (result['no_reaction'], result['no_reaction_ambush'], result['review_full_ap']))
        self.assertIsNone(result['orders'][-1]['ambush_wait'])
        self.assertIn('patrol=22 wait=3/3', '\n'.join(OW.summary_lines(result)))
