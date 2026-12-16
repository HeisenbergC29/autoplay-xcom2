"""#420. Compare the squad counter with unit observations through the ZIP CLI and parser."""
import unittest

from test_mission_evidence_v101 import DEATH, END, LOG, TRACE, cli, render
from test_mission_log import record


START = 'start|history=10|mission=ChallengeAbductionTrainyard|revision=mission-report-v111'
LIMIT = 'limit|max_records=20000'
SCORE = 'game_score|phase=finish|source=legacy_runtime|mission_points_known=False'
CLOSE = END.replace('outcome=win', 'outcome=loss').replace('pending=0', 'pending=148') + '|details_truncated=True'


def count(value):
    """Build a native line independently of the APXREC writer."""
    return f'[0034.11] Log: Kismet:  {value} : XCOM squad units killed'


def death(number):
    """Observe one living squad member dying, with an explicit one-HP transition."""
    return (f'unit_loss|scope=friendly|id={100+number}|history={10+number}|hp_before=1|hp=0'
            '|alive_before=True|alive=False|dead=True')


def trainyard(reserve=False):
    """Place the last counter update after the limit, with or without a fourth unit record."""
    rows = [count(0), (0, START.replace('v111', 'v116') if reserve else START)]
    for i in range(1, 4):
        rows.extend([DEATH, count(i), (1, death(i))])
    rows.extend([(1, 'decision|turn=1|history=13'), (1, LIMIT), TRACE, DEATH])
    if reserve:
        rows.append((1, death(4)))
    rows.append(count(4))
    if reserve:
        rows.append((1, 'damage_result|history=14|target=104|target_scope=friendly|native_hp_damage=1'
                        '|source=0|source_scope=unseen_other|damage_key=14:104:0|result_index=0'))
    return render([*rows, (1, SCORE), (1, CLOSE)])


def compare(*logs):
    """Read complete physical logs in order with the production evidence and scoring paths."""
    report = LOG.analyze_logs([(f'{i}.log', text) for i, text in enumerate(logs)])
    session, = report['sessions']
    return session['squad_deaths']


class SquadDeathEvidenceTests(unittest.TestCase):
    """Exercise native validity, loss of observation and backup agreement."""

    def test_observed_health_preserves_scopes_and_deduplicates_poll_after_loss(self):
        """A committed final HP pair and the next dead snapshot describe the same death."""
        rows = [LOG.parse_record(line) for line in render([
            (0, START), (1, death(1)), (1, 'unit|scope=friendly|id=101|hp=0|alive=False'),
            (1, 'unit|scope=visible_enemy|id=7|hp=4|alive=True'),
            (1, 'unit|scope=visible_enemy|id=7|hp=0|alive=False')]).splitlines()]
        losses, deaths = LOG.observed_health(rows, LOG.DAMAGE.committed_losses(rows))
        self.assertEqual({'friendly': 1, 'visible_enemy': 4}, losses)
        self.assertEqual({('friendly', 101), ('visible_enemy', 7)}, deaths)

    def test_comparison_uses_confirmed_range_and_preserves_prior_errors(self):
        """A transition after the anchor is valid only through the reader's last continuous row."""
        rows = [LOG.parse_record(line) for line in render([(0, START), (1, LIMIT), (1, death(1))]).splitlines()]
        sample = dict(value=1, log_file='a.log', log_line=2, after_seq=1)
        deaths = {('friendly', 101)}
        for through, problem, conflicting, expected in ((2, None, False, 'death_scope_mismatch'),
                                                        (3, None, False, 'matched'),
                                                        (2, 'invalid_counter', False, 'invalid_counter'),
                                                        (2, None, True, 'conflicting_records')):
            observation = dict(last=sample, through=through, problem=problem)
            result = LOG.summarize_squad_deaths(rows, deaths, observation, conflicting, set())
            self.assertEqual(expected, result.get('reason', result['status']))

    def test_exact_native_count_and_source(self):
        """Keep the repeated observation's real location and distinguish it from APX sequence."""
        seen = {}
        reader = LOG.EVIDENCE.SquadDeathReader('a.log', LOG.NATIVE_OUTCOME, seen)
        reader.observe_native(count(0), 1)
        reader.observe_record(LOG.parse_record(record(1, 'start')))
        reader.observe_native(count(1), 3)
        reader.observe_native(count(1), 4)
        reader.observe_record(LOG.parse_record(record(2, 'limit')))
        reader.observe_native(count(2), 6)
        reader.observe_record(LOG.parse_record(record(3, 'unit_loss')))
        reader.observe_native(count(2), 8)
        reader.observe_record(LOG.parse_record(record(4, 'end')))
        reader.observe_native(count(9), 10)
        reader.finish()
        result = LOG.EVIDENCE.squad_deaths(1, seen['s1'])
        self.assertEqual({'kind': 'kismet_squad_killed', 'log_file': 'a.log',
                          'log_line': 8, 'after_seq': 3}, result['source'])
        self.assertEqual((1, 2, 1), tuple(result[k] for k in ('identified', 'game_count', 'unidentified')))

    def test_no_counter_and_explicit_zero(self):
        """A pre-session zero, notices, extracted units and score penalties prove no count."""
        other = [DEATH, count(2).replace('killed', 'in play'), count(2).replace('killed', 'extracted'),
                 'Debug: Kismet:  4 : XCOM squad units killed',
                 (1, 'score_delta|scoring_type=CMPT_DeadSoldier|added_points=-1000')]
        log = render([count(0), (0, START), *other, (1, END), count(4)])
        absent = compare(log)
        self.assertEqual('no_counter', absent['reason'])
        self.assertIsNone(absent['game_count'])
        self.assertIsNone(absent['unidentified'])
        self.assertIsNone(absent['source'])
        zero = compare(render([(0, START), count(0), (1, END)]))
        self.assertEqual(('matched', 0, 0), (zero['status'], zero['game_count'], zero['unidentified']))
        self.assertIn('last Kismet count=0, unidentified=0', LOG.EVIDENCE.squad_death_line(zero))

    def test_counter_decrease_or_below_individual_count(self):
        """Keep existing deaths and expose a disagreement instead of reporting negative casualties."""
        rows = [(0, START), (1, death(1)), (1, death(2))]
        below = compare(render([*rows, count(1), (1, END)]))
        self.assertEqual(('conflict', 'below_identified', 2, 1, None),
                         tuple(below[k] for k in ('status', 'reason', 'identified', 'game_count', 'unidentified')))
        for separator in ([], [(1, LIMIT)]):
            decreased = compare(render([*rows, count(4), *separator, count(3), count(5), (1, END)]))
            self.assertEqual(('conflict', 'counter_decreased', 2, None, None),
                             tuple(decreased[k] for k in ('status', 'reason', 'identified', 'game_count', 'unidentified')))

    def test_malformed_counter_is_not_a_measurement(self):
        """Reject negative, fractional, out-of-range and ambiguous values, even after a valid sample."""
        for bad in ('-1', '1.0', '01', '+4', '3 4', 'true', '2147483648', '9' * 5000):
            with self.subTest(value=bad[:12]):
                result = compare(render([(0, START), count(1), count(bad), (1, END)]))
                self.assertEqual('invalid_counter', result['reason'])
                self.assertIsNone(result['game_count'])
                self.assertIsNone(result['unidentified'])

    def test_multiple_readings_in_one_interval(self):
        """Repeated counts are harmless. Unequal intermediate totals are a conflict even if the last agrees."""
        first = render([(0, START), count(1), count(2), count(4), (1, END)])
        repeated = render([(0, START), count(1), count(2), count(2), count(4), (1, END)])
        other = first.replace(count(2), count(3))
        self.assertEqual(4, compare(first, repeated)['unidentified'])
        self.assertEqual('conflicting_copies', compare(first, other)['reason'])
        self.assertEqual('invalid_counter', compare(first.replace('4 : XCOM squad units killed',
                                                                  '4 : XCOM squad units kill'))['reason'])

    def test_damaged_records_and_unconfirmed_intervals(self):
        """A broken interval cannot borrow a closing APX row from another session or physical file."""
        first = record(1, 'start')
        for last, reason in (('', 'unconfirmed_interval'),
                             ('APXREC|v=1|session=s1|seq=2|event=', 'invalid_record'),
                             (record(2, 'recording_context_lost'), 'unconfirmed_interval'),
                             (record(2, 'end').split('|decision=')[0][:-1], 'invalid_record'),
                             (record(2, 'end').replace('decision=1', 'decision=True'), 'invalid_record'),
                             (record(3, 'end'), 'broken_sequence'),
                             (record(2, 'end').replace('seq=2', 'seq=True'), 'conflicting_records'),
                             (record(1, 'end'), 'conflicting_records')):
            with self.subTest(last=last):
                result = compare('\n'.join([first, count(1), last]))
                self.assertEqual(reason, result['reason'])
                self.assertEqual('conflict' if reason == 'conflicting_records' else 'unavailable', result['status'])
                self.assertIsNone(result['game_count'])
                self.assertIsNone(result['unidentified'])
        self.assertIsNone(compare(first + '\n' + count(4), record(2, 'end'))['game_count'])
        self.assertIsNone(compare(first, count(4) + '\n' + record(2, 'end'))['game_count'])

    def test_no_transfer_at_world_or_attempt_boundaries(self):
        """Reject native crossings on either side of the counter, even with a matching later session ID."""
        for boundary in ('LoadMap: next', 'Browse: world', 'XComTacticalGame::StartMatch',
                         'LoadGame: save', 'LoadSaveGame: slot', 'TacticalGRI::InitBattle: later',
                         'Log file open, later', 'Log file closed, now',
                         'X2TacticalGameRuleset_3 CreateChallengeGame: BeginState',
                         'X2TacticalGameRuleset_4 CreateTacticalGame: BeginState',
                         'X2TacticalGameRuleset_3 EndTacticalGame: BeginState'):
            native = 'Log: ' + boundary
            for window in ([native, count(2)], [count(2), native]):
                with self.subTest(window=window):
                    result = compare(render([(0, START), (1, LIMIT), *window, (1, CLOSE)]))
                    self.assertIsNone(result['game_count'])
        for end in ('end', 'recording_context_lost'):
            result = compare(render([(0, START), (1, end), count(1), (1, SCORE)]))
            self.assertIsNone(result['game_count'])

    def test_older_record_layout_and_interleaved_sessions(self):
        """Keep old logs without decision numbers readable and refuse foreign closing anchors."""
        first = record(1, 'start').split('|decision=')[0]
        last = record(2, 'end').split('|decision=')[0]
        self.assertEqual(1, compare('\n'.join([first, count(1), last]))['game_count'])
        lines = [first, count(2), record(1, 'start', session='s2'), count(1),
                 record(2, 'end', session='s2'), last]
        sessions = LOG.analyze_logs([('a.log', '\n'.join(lines))])['sessions']
        self.assertEqual([None, 1], [s['squad_deaths']['game_count'] for s in sessions])

    def test_copies_do_not_sum_and_disagreement_is_symmetric(self):
        """A copied prefix is harmless. Conflicting counters and APX copies invalidate the comparison."""
        prefix = render([(0, START), count(1), (1, LIMIT)])
        whole = render([(0, START), count(1), (1, LIMIT), count(3), (2, CLOSE)])
        for logs in ((prefix, whole), (whole, prefix), (whole, whole)):
            self.assertEqual(3, compare(*logs)['unidentified'])
        for conflict, reason in ((whole.replace(count(3), count(4)), 'conflicting_copies'),
                                 (whole.replace(count(1), count(2)), 'conflicting_copies'),
                                 (whole.replace('outcome=loss', 'outcome=win'), 'conflicting_records')):
            for pair in ((whole, conflict), (conflict, whole)):
                result = compare(*pair)
                self.assertEqual(('conflict', reason, None, None), tuple(result[k] for k in
                                 ('status', 'reason', 'game_count', 'unidentified')))

    def test_snapshot_transition_needs_one_attempt(self):
        """A live sample and a dead sample cannot straddle a reload to corroborate a counter."""
        live = 'unit|scope=friendly|id=7|hp=2|alive=True'
        dead = 'unit|scope=friendly|id=7|hp=0|alive=False'
        rows = [(0, START), count(1), (1, live)]
        for boundary in ('Log: LoadGame: slot', 'Log: Browse: next', (1, 'recording_context_lost'), (1, END)):
            with self.subTest(boundary=boundary):
                result = compare(render([*rows, boundary, (1, dead)]))
                self.assertEqual((1, None, 'death_scope_mismatch'),
                                 (result['identified'], result['unidentified'], result['reason']))
        self.assertEqual('matched', compare(render([*rows, (1, dead), (1, END)]))['status'])

    def test_equal_totals_do_not_prove_the_same_individuals(self):
        """A conflicting later delta can invalidate A while adding B without changing the total."""
        rows = [(0, START), count(1), (1, death(1)), 'Log: LoadMap: next',
                (1, death(1).replace('hp_before=1', 'hp_before=2')), (1, death(2))]
        result = compare(render(rows))
        self.assertEqual((1, 'unavailable', 'death_scope_mismatch'),
                         (result['identified'], result['status'], result['reason']))


class SquadDeathZipTests(unittest.TestCase):
    """Run the actual ZIP input, text rendering and JSON output in a separate process."""

    def test_confirmed_count_cannot_borrow_a_death_from_another_attempt_or_copy(self):
        """Exercise physical boundaries after the counter has already been anchored."""
        whole = render([(0, START.replace('v111', 'v116')), (1, LIMIT), count(2), (1, death(1)),
                        (1, death(2)), (1, SCORE), (1, CLOSE)])
        lines = whole.splitlines()
        prefix, tail = '\n'.join(lines[:4]), '\n'.join(lines[4:])
        without = whole.replace(count(2), '')
        self.assertEqual(1, compare(prefix)['unidentified'])
        for logs in ((prefix, tail), (tail, prefix), (prefix, without), (without, prefix),
                     (prefix + '\nLog: LoadGame: Slot1\n' + tail,),
                     (prefix + '\nLog: LoadMap: another\n' + tail,),
                     (prefix + '\nLog: X2TacticalGameRuleset_4 CreateTacticalGame: BeginState\n' + tail,)):
            with self.subTest(logs=logs):
                text, report = cli(*logs)
                run, = report['sessions']
                self.assertEqual([], report['malformed_records'])
                self.assertEqual({'friendly': 2}, run['observed_deaths'])
                self.assertEqual({'friendly': 2}, run['observed_hp_loss'])
                self.assertEqual(dict(identified=2, game_count=None, unidentified=None, source=None,
                                      status='unavailable', reason='death_scope_mismatch'), run['squad_deaths'])
                self.assertIn('unidentified=unknown (unavailable, death_scope_mismatch)', text)
        for logs in ((whole,), (whole, prefix), (prefix, whole), (whole, whole)):
            with self.subTest(logs=logs):
                text, report = cli(*logs)
                self.assertEqual('matched', report['sessions'][0]['squad_deaths']['status'])
                self.assertIn('identified=2, last Kismet count=2, unidentified=0 (matched)', text)

    def test_late_score_or_surviving_unit_does_not_invalidate_an_observed_death(self):
        """The end of the tactical world can precede the score and final harmless roster polls."""
        log = render([(0, START), count(1), (1, death(1)),
                      'Log: X2TacticalGameRuleset_3 EndTacticalGame: BeginState',
                      (1, 'unit|scope=friendly|id=7|hp=1|alive=True'), (1, SCORE), (1, END)])
        self.assertEqual('matched', compare(log)['status'])

    def test_v111_trainyard_and_v116_reserve(self):
        """Compare three versus four, then four versus four, without reopening decision tracking."""
        for reserve, observed in ((False, 3), (True, 4)):
            log = trainyard(reserve)
            output, report = cli(log, log)
            session, = report['sessions']
            tally = session['squad_deaths']
            self.assertEqual((observed, 4, 4-observed),
                             tuple(tally[k] for k in ('identified', 'game_count', 'unidentified')))
            self.assertIn(f'identified={observed}, last Kismet count=4, unidentified={4-observed}', output)
            self.assertEqual('Logs/Launch.log', tally['source']['log_file'])
            self.assertEqual(count(4), log.splitlines()[tally['source']['log_line']-1])
            self.assertEqual({'friendly': observed}, session['observed_deaths'])
            self.assertEqual({'friendly': observed}, session['observed_hp_loss'])
            self.assertEqual(0, session['decision_evidence']['controller_traces'])
            self.assertEqual(3, len(session['decision_evidence']['death_notices']))
            self.assertTrue(session['details_truncated'])
            self.assertEqual('partial', session['unattributed_damage']['coverage']['status'])
            self.assertEqual('loss', session['outcome'])
            self.assertIsNone(session['mission_points']['value'])
            self.assertEqual([], report['malformed_records'])
            self.assertEqual(report['record_count'], report['duplicate_records'])

    def test_counter_never_creates_a_casualty_or_mission_outcome(self):
        """Removing just the count leaves every existing JSON field unchanged."""
        log = render([(0, START), (1, LIMIT), count(2), (1, SCORE)])
        output, with_count = cli(log)
        _, without = cli(log.replace(count(2), 'Log: unrelated game text'))
        observed, = with_count['sessions']
        self.assertEqual('unknown', observed['outcome'])
        self.assertEqual({}, observed['observed_hp_loss'])
        self.assertEqual({}, observed['observed_deaths'])
        self.assertIn('identified=0, last Kismet count=2, unidentified=2', output)
        self.assertEqual('unidentified', observed.pop('squad_deaths')['status'])
        self.assertEqual('unavailable', without['sessions'][0].pop('squad_deaths')['status'])
        self.assertEqual(without, with_count)

    def test_independent_sessions_and_conflicting_backups(self):
        """A later mission has its own counter, even when its predecessor's copies disagree."""
        first = render([(0, START), (1, LIMIT), count(3), (1, END)], 'a')
        second = render([count(0), (0, START), (1, END)], 'b')
        third = render([(0, START), count(1), (1, death(1)), (1, END)], 'c')
        log = '\n'.join((first, second, third))
        output, report = cli(log, log.replace(count(3), count(4)))
        self.assertEqual(['conflict', 'unavailable', 'matched'],
                         [s['squad_deaths']['status'] for s in report['sessions']])
        self.assertEqual(3, output.count('  Squad deaths   '))
        self.assertIn('unidentified=unknown (conflict, conflicting_copies)', output)
        self.assertIn('last Kismet count=unknown, unidentified=unknown (unavailable, no_counter)', output)
