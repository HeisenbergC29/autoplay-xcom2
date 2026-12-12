"""Test loss recovery against sanitized Legacy log sequences and the real CLI."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_mission_log import LOG, TOOL, record

LOG_NAME = 'Logs/Launch.log'
MISSION = 'ChallengeAbductionGasStation'
BEGIN = '[0045.21] Log: X2TacticalGameRuleset_0 CreateChallengeGame: BeginState'
END = '[0716.29] Log: X2TacticalGameRuleset_0 EndTacticalGame: BeginState'
FAILED = '[0720.07] Log: Failed; returning to Entry'
NEW_MAP = '[0720.11] Log: LoadMap: Plot_TWN_Abduction_GasStationDiner?game=XComGame.XComTacticalGame'
OBJECTIVE = 'source=mission_ui_event|objective_id=ChallengeAbductionGasStation:0:0:0'
CONTEXT = 'reason=history_or_mission_changed'
LEGACY_START = ('source=legacy_runtime|phase=start|ladder_index=1|ladder_rung=1'
                '|mission_points_known=True|mission_points=0|cumulative_score=0')
PARTIAL = ('source=legacy_runtime|phase=observe|ladder_index=1|ladder_rung=1'
           '|mission_points_known=True|mission_points=-6700|cumulative_score=-6700')


def lost_context(session='first', objective=OBJECTIVE, reason=CONTEXT, start_score=LEGACY_START):
    """Model the observed pair of failure and context-loss records in one attempt."""
    return [
        BEGIN,
        record(1, 'start', f'mission={MISSION}', session=session),
        record(2, 'game_score', start_score, session=session),
        record(3, 'game_score', PARTIAL, session=session),
        record(4, 'objective_failed', objective, session=session),
        record(5, 'recording_context_lost', reason, session=session),
    ]


def analyze(*lines):
    """Read a single file through the normal analyzer entry point."""
    return LOG.analyze_logs([(LOG_NAME, '\n'.join(lines))])['sessions']


class LegacyNativeOutcomeTests(unittest.TestCase):
    """Verify that only a linked native end can certify a Legacy defeat."""

    def test_loss_provenance_keeps_score_partial_and_damage_coverage_open(self):
        """Return the raw log line pair without synthesizing APXREC records."""
        session, = analyze(*lost_context(), END, FAILED)
        self.assertEqual('loss', session['outcome'])
        self.assertEqual({'source': 'native_legacy_log', 'log_file': LOG_NAME,
                          'ruleset_start_line': 1, 'start_line': 2, 'objective_failed_line': 5,
                          'context_lost_line': 6, 'tactical_end_line': 7, 'failure_line': 8},
                         session['outcome_evidence'])
        self.assertNotIn('end', session['events'])
        self.assertEqual('partial', session['unattributed_damage']['coverage']['status'])
        self.assertEqual({'value': -6700, 'confirmed': False, 'source': 'native_mission_points',
                          'status': 'partial_native_observation'}, session['mission_points'])
        verdict = session['attempt_verdict']
        self.assertEqual(('fail', 'mission_lost', None), (verdict['status'], verdict['reason'], verdict['score']))

    def test_explicit_context_change_vetoes_a_later_loss_on_the_same_ruleset(self):
        """An engine state name alone cannot overcome a confirmed break in session identity."""
        for status, cause, expected in (('invalid', 'history_changed', 'unknown'),
                                        ('invalid', 'history_rewound', 'unknown'),
                                        ('unavailable', 'battle_data_missing', 'loss')):
            with self.subTest(cause=cause):
                details = (CONTEXT + f'|context_status={status}|context_first={cause}|context_final={cause}'
                           '|context_first_valid=14|context_first_cursor=12|context_first_observed=10'
                           '|context_last_valid=14|history=12|context_observed=10')
                session, = analyze(*lost_context(reason=details), END, FAILED)
                self.assertEqual(expected, session['outcome'])
                self.assertEqual(expected == 'loss', 'outcome_evidence' in session)
                self.assertEqual(cause, session['recording_context']['first'])
                self.assertFalse(session['mission_points']['confirmed'])

    def test_incomplete_or_unrelated_native_entries_cannot_prove_defeat(self):
        """Require complete same-ruleset evidence in the terminal window."""
        for suffix in ([], [END], [FAILED], [END, FAILED[:-3]], [FAILED, END],
                       [END.replace('Ruleset_0', 'Ruleset_1'), FAILED],
                       [END, NEW_MAP, FAILED], [NEW_MAP, END, FAILED],
                       [BEGIN, END, FAILED], [END, '[0720.00] Log: XComTacticalGame::StartMatch', FAILED],
                       [record(1, 'start', f'mission={MISSION}', session='retry'), END, FAILED],
                       [END, 'APXREC|v=1|session=broken|event=start', FAILED],
                       [END, *(['[0718.20] Log: waiting'] * 256), FAILED]):
            with self.subTest(suffix=suffix[-3:]):
                first = analyze(*lost_context(), *suffix)[0]
                self.assertEqual('unknown', first['outcome'])
                self.assertNotIn('outcome_evidence', first)

    def test_incomplete_attempt_identity_cannot_borrow_the_native_end(self):
        """Reject a missing start, unrelated objective, missing Legacy phase or sequence gap."""
        candidates = [
            lost_context()[1:],
            [*lost_context()[:4], NEW_MAP, *lost_context()[4:]],
            lost_context(objective=OBJECTIVE.replace('GasStation', 'Cemetery')),
            lost_context(objective=OBJECTIVE.replace('mission_ui_event', 'comparison')),
            lost_context(reason='reason=explicit_stop'),
            lost_context(start_score=LEGACY_START.replace('phase=start', 'phase=observe')),
            [*lost_context()[:-1], record(6, 'recording_context_lost', CONTEXT, session='first')],
        ]
        for rows in candidates:
            with self.subTest(rows=rows):
                session, = analyze(*rows, END, FAILED)
                self.assertEqual('unknown', session['outcome'])
                self.assertNotIn('outcome_evidence', session)

    def test_new_attempt_without_recording_cannot_lend_its_failure(self):
        """Native reload boundaries invalidate the old link even without a new APXREC start."""
        new_ruleset = [BEGIN.replace('Ruleset_0', 'Ruleset_1'), END.replace('Ruleset_0', 'Ruleset_1'), FAILED]
        session, = analyze(*lost_context(), NEW_MAP, *new_ruleset)
        self.assertEqual('unknown', session['outcome'])
        self.assertNotIn('outcome_evidence', session)

    def test_native_markers_do_not_cross_files_and_duplicate_prefix_keeps_local_proof(self):
        """Deduplicate overlapping APXREC records while deriving evidence inside one file."""
        prefix = '\n'.join(lost_context())
        first = LOG.analyze_logs([('Logs/Launch-backup.log', prefix), (LOG_NAME, '\n'.join((END, FAILED)))])
        self.assertEqual('unknown', first['sessions'][0]['outcome'])
        second = LOG.analyze_logs([('Logs/Launch-backup.log', prefix),
                                   (LOG_NAME, '\n'.join((prefix, END, FAILED)))])
        self.assertEqual(5, second['duplicate_records'])
        self.assertEqual(LOG_NAME, second['sessions'][0]['outcome_evidence']['log_file'])

    def test_explicit_recorder_end_beats_secondary_inference(self):
        """Keep the original recorder outcome when another copy contains an end record."""
        prefix = '\n'.join(lost_context())
        report = LOG.analyze_logs([
            (LOG_NAME, '\n'.join((prefix, END, FAILED))),
            ('Logs/Launch-backup.log', '\n'.join((prefix, record(6, 'end', 'outcome=win', session='first')))),
        ])
        session, = report['sessions']
        self.assertEqual('win', session['outcome'])
        self.assertNotIn('outcome_evidence', session)

    def test_cli_zip_keeps_the_retry_on_same_map_separate(self):
        """Read a collection ZIP, recover only the first loss and preserve the retry's victory."""
        retry = [
            NEW_MAP,
            BEGIN.replace('Ruleset_0', 'Ruleset_1'),
            record(1, 'start', f'mission={MISSION}', session='retry'),
            record(2, 'game_score', LEGACY_START, session='retry'),
            record(3, 'game_score', ('source=legacy_runtime|phase=finish|ladder_index=1|ladder_rung=1'
                                    '|mission_final=True|mission_points_known=True|mission_points=4900|history=21'),
                   session='retry'),
            record(4, 'end', 'outcome=win|history=21|history_pending=0', session='retry'),
        ]
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / 'report.zip'
            output = Path(temporary) / 'summary.json'
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr(LOG_NAME, '\n'.join([*lost_context(), END, FAILED, *retry]))
            result = subprocess.run([sys.executable, str(TOOL), str(archive), '--json', str(output)],
                                    capture_output=True, text=True, timeout=60, check=True)
            first, retry_summary = json.loads(output.read_text())['sessions']
        self.assertIn(f'Native Legacy defeat evidence: {LOG_NAME}', result.stdout)
        self.assertEqual(('first', 'loss', None),
                         (first['session'], first['outcome'], first['attempt_verdict']['score']))
        self.assertEqual(('retry', 'win', 4900),
                         (retry_summary['session'], retry_summary['outcome'], retry_summary['attempt_verdict']['score']))
        self.assertNotIn('outcome_evidence', retry_summary)
