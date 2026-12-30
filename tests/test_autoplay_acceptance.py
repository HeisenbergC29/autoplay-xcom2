"""#666. Apply the stop rule to one recording without changing the engine result."""
from pathlib import Path
import re
import unittest

from test_attempt_acceptance import assess, native_attempt
from test_game_scoring import LOG, SCORING, events
from test_mission_log import record

NO_PLAN = 'No constructive action or understood mission goal'


class AutoplayAcceptanceTests(unittest.TestCase):
    """Cover native stop reasons, manual evidence, restart and adjacent sessions."""

    def test_controller_reasons_and_earliest_interruption(self):
        """Keep all automatic controller failures covered even after a new stop is added."""
        src = Path(__file__).resolve().parents[1] / 'AutoplayXCom2/Src/AutoplayXCom2/Classes'
        controller = (src / 'APX_Controller.uc').read_text(encoding='utf-8-sig')
        reasons = set(re.findall(r'StopWithStatus\(\s*"([^"]+)"', controller))
        self.assertIn(NO_PLAN, reasons)
        self.assertEqual(reasons, SCORING.AUTOMATIC_STOPS)
        for reason in reasons:
            rows = events({'event': 'phase', 'phase': 'manual'},
                          {'event': 'marker', 'kind': 'autoplay_stop', 'details': reason, 'decision': 68},
                          {'event': 'marker', 'kind': 'autoplay_stop', 'details': NO_PLAN, 'decision': 69})
            self.assertEqual(SCORING.control_interruption(rows), rows[1])

    def test_manual_control_and_uncertain_evidence_require_review(self):
        """A phase, Escape or an unknown marker cannot diagnose a loop or a controller refusal."""
        for marker in ([{'event': 'phase', 'phase': 'manual'}] +
                       [{'event': 'marker', 'kind': 'autoplay_stop', 'details': reason}
                        for reason in ('User toggle', 'Escape', '', None, 'future reason')]):
            with self.subTest(marker=marker):
                verdict = assess(events({'event': 'start'}, marker, *native_attempt(700)[1:]))
                self.assertEqual((verdict['status'], verdict['reason']), ('unknown', 'control_review'))
                self.assertEqual(verdict['score_verdict']['status'], 'pass')
                self.assertEqual(assess(events({'event': 'start'}, marker, *native_attempt(-1)[1:]))['status'], 'fail')

    def test_control_rule_preserves_objective_failure_and_score(self):
        """Keep the original reason available when a mandatory objective and the controller both fail."""
        rows = events({'event': 'marker', 'kind': 'autoplay_stop', 'details': NO_PLAN, 'seq': 2})
        original = dict(criterion=SCORING.SCORE_CRITERION, status='fail',
                        reason='critical_objective_failed', score=800, critical_objective_failed=True)
        result = SCORING.apply_control_rule(rows, original.copy())
        self.assertEqual(result['reason'], 'autoplay_stopped')
        self.assertTrue(result['critical_objective_failed'])
        self.assertEqual(result['score'], 800)
        self.assertEqual(result['score_verdict']['reason'], original['reason'])

    def test_teardown_and_missing_end_are_not_evidence_of_failure(self):
        """Neither routine teardown, missing data nor a post-end marker establishes a stop."""
        for detail in ('Mission ended or world changed', 'HUD removed'):
            marker = {'event': 'marker', 'kind': 'autoplay_stop', 'details': detail}
            self.assertEqual(assess(events({'event': 'start'}, marker, *native_attempt(700)[1:]))['status'], 'pass')
            self.assertEqual(assess(events(marker), 'unknown')['status'], 'unknown')
        late = {'event': 'marker', 'kind': 'autoplay_stop', 'details': NO_PLAN}
        self.assertIsNone(SCORING.control_interruption(events(*native_attempt(700), late)))

    def test_restarted_win_incomplete_stop_and_clean_session(self):
        """Join parser, scoring, point confirmation, per-session decision evidence and text output."""
        stop = 'kind=autoplay_stop|details=' + NO_PLAN
        final = ('source=challenge_runtime|phase=finish|mission_points_known=true'
                 '|mission_final=true|mission_points=4900|history=2641')
        end = 'outcome=win|history=2641|history_pending=0'
        lines = [record(1, 'start'), record(2, 'marker', stop + '|turn=14|history=1809'),
                 record(3, 'phase', 'phase=autoplay'), record(4, 'marker', stop),
                 record(5, 'marker', 'kind=autoplay_stop|details=Mission ended or world changed'),
                 record(6, 'game_score', final), record(7, 'end', end),
                 record(1, 'start', session='s2'),
                 record(2, 'game_score', final.replace('4900', '4800').replace('final=true', 'final=false'), 's2'),
                 record(3, 'marker', stop + '|turn=8|history=1016', 's2'),
                 record(4, 'phase', 'phase=manual', 's2'),
                 record(1, 'start', session='s3'), record(2, 'game_score', final, 's3'), record(3, 'end', end, 's3')]
        report = LOG.analyze_logs([('Launch.log', '\n'.join(lines))])
        first, second, clean = report['sessions']
        for session, value, confirmed, outcome, history in (
                (first, 4900, True, 'win', 1809), (second, 4800, False, 'unknown', 1016)):
            self.assertEqual(session['outcome'], outcome)
            self.assertEqual(session['mission_points']['value'], value)
            self.assertIs(session['mission_points']['confirmed'], confirmed)
            verdict = session['attempt_verdict']
            self.assertEqual((verdict['status'], verdict['reason']), ('fail', 'autoplay_stopped'))
            self.assertEqual(verdict['interruption']['history'], history)
        self.assertEqual(clean['attempt_verdict']['status'], 'pass')
        text = LOG.human_summary(report)
        self.assertIn('turn=14, decision=1, history=1809', text)
        self.assertIn('turn=8, decision=1, history=1016', text)
        self.assertEqual(text.count('Attempt assessment (autoplay, victory and mission score > 0): FAIL'), 2)
        conflict = LOG.analyze_logs([('Launch.log', '\n'.join(lines + [record(2, 'phase', 'phase=manual')]))])
        self.assertEqual(conflict['sessions'][0]['attempt_verdict']['reason'], 'conflicting_records')
