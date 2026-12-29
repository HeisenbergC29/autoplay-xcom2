"""#386. Check decision, native history and health evidence in actual CLI output."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_mission_log import LOG, TOOL
from test_revealed_shooter_tactics_e2e_v45 import encode_session


START = 'start|mission=Test|history=10|revision=mission-report-v101'
D1 = 'decision|turn=1|history=10'
D2 = 'decision|turn=1|history=14'
MOVE = 'chosen|kind=move|unit=7|accepted=True|x=4|y=5|z=0|turn=1|history_before=10'
RESULT = 'result|source_scope=friendly|source=7|ability=StandardMove|target=0|turn=1|history=12'
TRACE = '[0045.12] AutoplayXCom2: Move unit 7 tiles 2 to 4 5 0 score 62.0000 AP before 2'
DEATH = '[0053.44] Log: Kismet: << Handling death of an XCOM controlled unit >>'
UNIT = 'unit|id=7|hp=7|max_hp=7|scope=friendly|alive=True|history=10'
SAMPLE = 'marker|kind=contact_search_candidate|details=unit=7 search_steps=2 hp=5.0000 ammo=1'
END = 'end|history=30|history_pending=0|outcome=win|reason=tactical_game_ended'


def render(rows, session='sample'):
    """Interleave real console formats with an independently numbered APXREC sequence."""
    encoded = iter(encode_session(session, [r for r in rows if isinstance(r, tuple)]).splitlines())
    return '\n'.join(next(encoded) if isinstance(r, tuple) else r for r in rows)


def cli(*logs):
    """Run the public ZIP path and return both output formats."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'logs.zip'
        output = Path(directory) / 'result.json'
        with zipfile.ZipFile(path, 'w') as archive:
            for n, log in enumerate(logs):
                archive.writestr('Logs/Launch' + (f'-backup-{n}' if n else '') + '.log', log)
        run = subprocess.run([sys.executable, str(TOOL), str(path), '--json', str(output)],
                             cwd=directory, text=True, capture_output=True, check=True)
        return run.stdout, json.loads(output.read_text(encoding='utf-8'))


class DecisionEvidenceTests(unittest.TestCase):
    """Compare explicit submissions with independent execution evidence."""

    def test_synchronous_stop_closes_only_open_intervals(self):
        """A terminal stop preserves a completed result. Manual or undated gaps still veto matching."""
        pause = 'marker|kind=autoplay_stop'
        manual = 'phase|phase=manual|history=9|turn=1'
        cases = ((MOVE, RESULT, pause), (MOVE, pause, RESULT), (RESULT, pause, MOVE),
                 (manual, MOVE, RESULT), (MOVE, RESULT, RESULT.replace('12', '13'), pause))
        logs = [render([(0, START.replace('101', '202')), (1, D1)] +
                       [(1, row) for row in events], session=f'pause{i}') for i, events in enumerate(cases)]
        _, report = cli(*logs)
        views = {s['session']: s['decision_evidence']['decisions'][0] for s in report['sessions']}
        self.assertEqual('matched_result', views['pause0']['status'])
        self.assertEqual(['undated_pause', 'undated_pause', 'manual_control', 'undated_pause'],
                         [views[f'pause{i}']['reason'] for i in range(1, 5)])

    def test_zip_delayed_receipt_and_distinct_gaps(self):
        """Receipt D1 follows D2. The result has D2's emission context but D1's native time."""
        log = render([(0, START), (1, D1), TRACE, (2, D2), (2, RESULT),
                      (1, MOVE+'|response_deferred=True|move_response=native_return'),
                      (3, 'decision|turn=1|history=16'), (3, 'chosen|kind=action|unit=8|ability=Reload|accepted=False'),
                      (4, 'decision|turn=1|history=17'), (4, 'chosen|kind=action|unit=8|ability=Reload|accepted=True'),
                      (5, 'decision|turn=1|history=21'), TRACE,
                      (5, 'recording_context_lost|unverified_move_decision=5|history=20')])
        text, report = cli(log, log)
        run, = report['sessions']
        self.assertEqual((2, 1, 1), (run['accepted_actions'], run['rejected_actions'], run['moves']))
        audit = run['decision_evidence']
        self.assertEqual(['matched_result', 'no_recorded_order', 'rejected', 'accepted_no_result',
                          'response_unverified'], [r['status'] for r in audit['decisions']])
        self.assertEqual(12, audit['decisions'][0]['result_history'])
        self.assertEqual(2, audit['controller_traces'])
        self.assertIn('D5 response_unverified', text)

    def test_older_zip_includes_only_additional_net_hp_and_anonymous_notices(self):
        """The explicit controller line, direct HP measurement and death text have different scopes."""
        log = render([(0, START.replace('v101', 'v98')), (0, UNIT), (1, 'decision'),
                      (1, 'marker|kind=patrol_ambush_state|details=group=0 turn=4 history=18'),
                      (1, SAMPLE), TRACE, (1, SAMPLE), DEATH,
                      (1, 'recording_context_lost|history=10')])
        text, report = cli(log, log)
        run, = report['sessions']
        row, = run['decision_evidence']['decisions']
        self.assertEqual((4, 'response_unverified', 7), (row['turn'], row['status'], row['unit']))
        self.assertEqual(0, run['accepted_actions'])
        self.assertEqual(0, run['observed_hp_loss'].get('friendly', 0))
        self.assertEqual({}, run['observed_deaths'])
        drop, = run['decision_evidence']['unexplained_net_hp']
        self.assertEqual((7, 7, 5, 2), tuple(drop[k] for k in ('unit', 'hp_before', 'hp_after', 'net_loss')))
        notice, = run['decision_evidence']['death_notices']
        self.assertNotIn('unit', notice)
        self.assertIn('net HP loss=2', text)
        self.assertIn('death notices=1', text)

    def analyze(self, *rows):
        """Read one synthetic file without renumbering native decision IDs."""
        run, = LOG.analyze_logs([('Launch.log', render([(0, START), *rows]))])['sessions']
        return run

    def test_no_result_inferred_from_candidates_or_nearby_actions(self):
        """The observed frame must agree on source, action, original turn and native time."""
        for bad in (RESULT.replace('friendly', 'visible_enemy'), RESULT.replace('source=7', 'source=8'),
                    RESULT.replace('Move', 'Shot'), RESULT.replace('turn=1', 'turn=2'),
                    RESULT.replace('history=12', 'history=10'), RESULT.replace('history=12', 'history=15'),
                    RESULT+'|interruption=eInterruptionStatus_Interrupt', RESULT+'|x=9'):
            with self.subTest(bad=bad):
                run = self.analyze((1, D1), (1, MOVE), (1, bad), (2, D2),
                                   (2, 'candidate|kind=move|unit=7'), (2, END))
                self.assertEqual({'accepted_no_result': 1, 'no_recorded_order': 1},
                                 run['decision_evidence']['counts'])

    def test_ability_matches_target_identity_and_unique_frame(self):
        """An exact miss is a result. A different target or action instance cannot fill a gap."""
        action = 'chosen|kind=action|unit=7|ability=Shot|target=42|ability_id=56|accepted=True'
        hit = RESULT.replace('StandardMove', 'shot').replace('target=0', 'target=42')+'|ability_id=56|hit=eHit_Miss'
        for frames, expected in (([hit], 'matched_result'), ([hit.replace('target=42', 'target=43')], 'accepted_no_result'),
                                 ([hit.replace('id=56', 'id=59')], 'accepted_no_result'),
                                 ([hit, hit.replace('history=12', 'history=13')], 'accepted_no_result')):
            run = self.analyze((1, D1), (1, action), (2, D2), *((2, r) for r in frames), (2, END))
            self.assertEqual(expected, run['decision_evidence']['decisions'][0]['status'])

    def test_overwatch_requires_a_drained_unbroken_window(self):
        """The old phase can be several turns out of date by the time an order is emitted."""
        order = 'chosen|kind=action|accepted=True|unit=7|ability=OverWatch|target=7'
        arm = 'result|source=7|source_scope=friendly|ability=overwatch|turn=4|history=21|hit=eHit_Success|target=7'
        drain = 'phase|phase=autoplay|turn=5|history=30|history_drained=30'
        base = [(0, START), (0, 'phase|phase=autoplay|turn=1|history=10|history_drained=10'),
                (1, 'decision|turn=4|history=20'), (1, order), (1, arm)]
        for ending, status in (([drain], 'no_reaction'), ([], 'unconfirmed'),
                               (['patrol_history_gap|first=24|last=25', drain], 'unconfirmed'),
                               (['marker|kind=autoplay_stop|turn=4|history=25', drain], 'unconfirmed'),
                               (['end|history=26|history_pending=1|reason=tactical_game_ended'], 'unconfirmed')):
            with self.subTest(ending=ending):
                output, report = cli(render(base + [(1, r) for r in ending]))
                run, = report['sessions']
                row, = run['overwatch_orders']['orders']
                self.assertEqual((4, 20, status), (row['turn'], row['history'], row['status']))
                self.assertEqual(int(status == 'no_reaction'), run['overwatch_orders']['review_no_reaction'])
                self.assertEqual('matched_result', run['decision_evidence']['decisions'][0]['status'])
                self.assertIn(f'overwatch {status}', output)

    def test_controller_evidence_is_scoped_to_a_single_unbroken_attempt(self):
        """Travel, a broken record and a fresh session cut the physical log association."""
        for boundary in ('Log: LoadMap: Another', '[134.10] Log: X2TacticalGameRuleset_7 CreateChallengeGame: BeginState',
                         'AutoplayXCom2: APXREC|broken'):
            run = self.analyze((1, D1), TRACE, DEATH, boundary, (1, END))
            audit = run['decision_evidence']
            self.assertEqual((0, [], {'no_recorded_order': 1}),
                             (audit['controller_traces'], audit['death_notices'], audit['counts']))
        log = render([(0, START), (1, D1), TRACE, DEATH]) + '\n' + render([(0, START), (1, D1), (1, END)], 'second')
        _, report = cli(log)
        self.assertEqual(2, len(report['sessions']))
        for session in report['sessions']:
            self.assertEqual([], session['decision_evidence']['death_notices'])
            self.assertEqual(0, session['decision_evidence']['controller_traces'])

    def test_pre_dispatch_failures_and_lost_answers_stay_distinct(self):
        """Without a trusted return, neither AP expenditure nor an alternative establishes acceptance."""
        call = '[0123.99] AutoplayXCom2: Ability Reload unit 8 target 8 target index 0 score 35.0000 AP before 2'
        run = self.analyze((1, D1), call, (2, D2), (2, 'marker|kind=end_turn_requested'),
                           (3, 'decision'), (3, 'recording_context_lost|unverified_move_decision=3'))
        rows = run['decision_evidence']['decisions']
        self.assertEqual(['response_unverified', 'end_turn_requested', 'response_unverified'],
                         [r['status'] for r in rows])
        self.assertEqual('Reload', rows[0]['trace']['ability'])
        self.assertEqual(0, run['rejected_actions'] + run['accepted_actions'])

    def test_conflicts_cannot_verify_execution_or_multiply_receipts(self):
        """Disagreeing console actors, duplicate decisions and record conflicts stay visible."""
        for extra in ([TRACE.replace('unit 7', 'unit 9')], [(1, D1)], [(1, MOVE)], [TRACE, TRACE]):
            run = self.analyze((1, D1), *extra, (1, MOVE), (1, RESULT))
            self.assertEqual({'ambiguous': 1}, run['decision_evidence']['counts'])
        log = render([(0, START), (1, D1), (1, MOVE), (1, RESULT)])
        _, report = cli(log, log.replace('accepted=True', 'accepted=False'))
        self.assertEqual({'ambiguous': 1}, report['sessions'][0]['decision_evidence']['counts'])

    def test_clocks_and_notices_across_supported_revisions_and_repeated_logs(self):
        """Only legacy clocks from the same decision may replace an absent field."""
        logs = []
        for revision in range(98, 102):
            decision = D1 if revision == 101 else 'decision'
            logs.append(render([(0, START.replace('101', str(revision))), (1, decision),
                                (1, 'marker|kind=patrol_ambush_state|details=turn=1 history=10'),
                                TRACE, (1, 'chosen|kind=move|unit=7|accepted=True'), (1, RESULT),
                                DEATH, DEATH, (1, END)], f'rev{revision}'))
        text, report = cli(*logs, *logs)
        self.assertEqual(4, len(report['sessions']))
        self.assertEqual(4, text.count('matched_result=1'))
        self.assertEqual(4, text.count('death notices=2'))
        for run in report['sessions']:
            self.assertEqual(1, run['decision_evidence']['controller_traces'])
            self.assertEqual(2, len(run['decision_evidence']['death_notices']))
            self.assertEqual({}, run['observed_deaths'])

    def test_net_drop_is_not_counted_twice_with_late_damage_or_unit_loss(self):
        """Keep measured change separate even when observations are published out of order."""
        loss = ('unit_loss|scope=friendly|id=7|history=13|hp_before=7|hp=5|alive_before=True'
                '|alive=True|dead=False')
        hit = 'result_target|target=7|target_hp_before=7|target_hp_after=5|history=13|source=60'
        native = 'damage_result|target=7|history=13|native_hp_damage=2|target_scope=friendly'
        for after in (UNIT.replace('hp=7', 'hp=5').replace('history=10', 'history=14'), loss, hit, native):
            with self.subTest(after=after):
                run = self.analyze((0, UNIT), (2, D2), (2, SAMPLE), (2, after), (2, END))
                self.assertEqual([], run['decision_evidence']['unexplained_net_hp'])

    def test_direct_hp_only_and_healing_resets_the_baseline(self):
        """A search score, rejected marker format or enemy HP is not a friendly health sample."""
        for sample in (SAMPLE.replace('hp=', 'risk_peak='), SAMPLE+' hp=2', SAMPLE.replace('unit=7', 'unit=9'),
                       SAMPLE.replace('hp=5.0000', 'hp=-1'), SAMPLE.replace('candidate', 'proposal')):
            run = self.analyze((0, UNIT), (0, 'unit|scope=visible_enemy|id=9|hp=8'), (1, D1), (1, sample))
            self.assertEqual([], run['decision_evidence']['unexplained_net_hp'])
        run = self.analyze((0, UNIT), (2, D2), (2, SAMPLE), (2, SAMPLE),
                           (3, 'decision|turn=2|history=18'), (3, SAMPLE.replace('5.0000', '6.0000')),
                           (4, 'decision|turn=2|history=21'), (4, SAMPLE.replace('5.0000', '4.0000')))
        self.assertEqual([(2, 2), (4, 2)], [(d['decision'], d['net_loss'])
                                           for d in run['decision_evidence']['unexplained_net_hp']])

    def test_interrupted_history_or_manual_control_does_not_assign_a_later_result(self):
        """A compatible action after unobserved frames might belong to another actor's input."""
        for pause in ('patrol_history_gap|first=11|last=11', 'phase|phase=manual|history=11|turn=1',
                      'marker|kind=autoplay_stop|turn=1|history=11'):
            run = self.analyze((1, D1), (1, MOVE), (1, pause), (1, RESULT))
            audit = run['decision_evidence']
            self.assertEqual({'accepted_no_result': 1}, audit['counts'])
            self.assertEqual([5], audit['unpaired_friendly_result_seqs'])
        run = self.analyze((0, 'phase|turn=1|history=10|phase=manual'), (1, D1), (1, MOVE), (1, RESULT))
        self.assertEqual('manual_control', run['decision_evidence']['decisions'][0]['reason'])

    def test_sequence_gap_cuts_association_and_new_decision_restarts_trace_collection(self):
        """Discard the orphan trace. The following clearly delimited call still belongs to D2."""
        log = render([(0, START), (1, D1), (1, MOVE), TRACE, (1, RESULT), (2, D2), TRACE, (2, END)])
        for old in (6, 5, 4):
            log = log.replace(f'|seq={old}|', f'|seq={old+1}|')
        _, report = cli(log)
        audit = report['sessions'][0]['decision_evidence']
        self.assertEqual(1, audit['controller_traces'])
        first, second = audit['decisions']
        self.assertEqual(('accepted_no_result', 'sequence_gap'), (first['status'], first['reason']))
        self.assertEqual('response_unverified', second['status'])

    def test_explicit_unknown_clock_and_unrelated_reactions_stay_unknown(self):
        """Never borrow a later clock or use a squad-level shot as an individual response."""
        partial = 'decision|turn=-1|history=-1'
        old = 'marker|kind=patrol_ambush_state|details=turn=1 history=10'
        shot = RESULT.replace('StandardMove', 'OverwatchShot').replace('source=7', 'source=8')+'|ow_reserve=spent'
        run = self.analyze((1, partial), (1, old), (1, MOVE.split('|turn=')[0]), (1, RESULT), (1, shot), (1, END))
        audit = run['decision_evidence']
        self.assertEqual('missing_order_context', audit['decisions'][0]['reason'])
        self.assertEqual([5, 6], audit['unpaired_friendly_result_seqs'])
        self.assertEqual(0, run['overwatch_orders']['fired'])

    def test_unknown_death_signal_does_not_increase_an_identified_death_or_hp_total(self):
        """A physical death message may already be represented by the lethal transition."""
        loss = ('unit_loss|scope=friendly|id=7|history=13|hp_before=7|hp=0|alive_before=True'
                '|alive=False|dead=True')
        run = self.analyze((0, UNIT), (1, D1), DEATH, (1, loss), (1, END))
        self.assertEqual(({'friendly': 1}, {'friendly': 7}), (run['observed_deaths'], run['observed_hp_loss']))
        self.assertEqual(1, len(run['decision_evidence']['death_notices']))
        self.assertEqual([], run['decision_evidence']['unexplained_net_hp'])

    def test_truncated_file_keeps_only_the_actual_last_call(self):
        """A last line proves the call, never its response. A backup may continue the interval."""
        log = render([(0, START), (1, D1), TRACE])
        _, report = cli(log)
        self.assertEqual({'response_unverified': 1}, report['sessions'][0]['decision_evidence']['counts'])
        _, report = cli(log, render([(0, START), (1, D1), TRACE, (1, MOVE), (1, RESULT)]))
        audit = report['sessions'][0]['decision_evidence']
        self.assertEqual((1, {'matched_result': 1}), (audit['controller_traces'], audit['counts']))
