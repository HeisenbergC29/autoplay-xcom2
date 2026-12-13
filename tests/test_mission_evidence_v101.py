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
