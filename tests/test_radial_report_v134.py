"""Check possible radial associations separately from confirmed sources and measured HP."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_mission_damage import DAMAGE, LOG, TOOL, analyze, blast, bleedout, damage_of, frame_health, record, result, unit
from test_radial_copies_v134 import BARREL, HIDDEN, VAN, hit_line, trace_of


POSSIBLE = {'event': 301, 'object': 51, 'object_name': 'Van'}


class RadialReportTests(unittest.TestCase):
    """Check the indexed hit, its derived JSON and the matching CLI line."""

    def setUp(self):
        """Use distinct target, event and object IDs and an unattributed source."""
        self.row = LOG.parse_record(hit_line(2, VAN))

    def test_four_kinds_of_evidence_never_resolve_the_loss(self):
        """Even a direct reference belongs only in the possible association."""
        for trace, label in (('event_ref', 'source references the radial event'),
                             ('object_ref', 'source references the object'),
                             ('target_type', 'target and damage type match'),
                             ('same_frame', 'damage type matches in the same frame only')):
            with self.subTest(trace=trace):
                row = dict(self.row, radial_trace=trace)
                if trace.endswith('_ref'):
                    row.update(source_scope='unseen_other', source_evidence='masked')
                hit = DAMAGE.native_loss(row, None)
                self.assertEqual((trace, POSSIBLE), (hit['radial_trace'], hit['possible_environment']))
                self.assertEqual(('no_unit_event', ['no_unit_affecting_blast'], []),
                                 (hit['environment_link'], hit['reasons'], hit['hypotheses']))
                for field in ('environment_event', 'environment_object', 'environment_cause', 'source', 'ability'):
                    self.assertIsNone(hit[field])
                self.assertFalse(set(DAMAGE.ENVIRONMENT_TRIGGER_FIELDS) & hit.keys())
                text = DAMAGE.environment_summary_line(hit)
                self.assertIn('radial evidence=' + label, text)
                self.assertIn('possible object=51 (Van), possible event=301', text)
                self.assertNotIn('initiator=', text)
                self.assertNotIn('action=', text)
                wrong = dict(row, source_evidence='missing' if trace.endswith('_ref') else 'masked')
                self.assertEqual({'radial_trace': 'invalid'}, DAMAGE.radial_evidence(wrong))

    def test_negative_and_unknown_statuses_never_echo_identity(self):
        """Stale identity fields and arbitrary status strings cannot enter the summary."""
        labels = set()
        for trace in ('hidden_object', 'history_gap', 'ambiguous', 'reference_mismatch', 'incomplete',
                      'object_missing', 'conflicting_copies', 'PrivateName', 51, None, []):
            with self.subTest(trace=trace):
                hit = DAMAGE.native_loss(dict(self.row, radial_trace=trace), None)
                expected = trace if isinstance(trace, str) and trace != 'PrivateName' else 'invalid'
                self.assertEqual(expected, hit['radial_trace'])
                self.assertNotIn('possible_environment', hit)
                text = DAMAGE.environment_summary_line(hit)
                for secret in ('PrivateName', '301', '51', 'Van'):
                    self.assertNotIn(secret, text + json.dumps(hit))
                labels.add(text)
        self.assertEqual(8, len(labels))

    def test_identity_requires_exact_complete_consistent_fields(self):
        """Reject contradictory source fields, missing evidence and Python numeric lookalikes."""
        cases = {
            'target': (0, True, 1.0, 51, 301), 'radial_object': (0, -1, True, 51.0, '51', 1, 301),
            'radial_event': (0, -1, False, 301.0, '301', 1, 51),
            'radial_object_name': ('', ' ', 'None', 'Van\nTank', None, 51),
            'source': (1, 0.0, False, '0', None), 'source_scope': ('visible_enemy', 'unseen_other'),
            'source_evidence': ('masked', 'friendly'), 'ability': ('ScythingClaws',), 'direct_result': (True,),
            'environment_event': (301,), 'environment_object': (51,), 'environment_cause': (88,),
            'environment_trigger_ability': ('ScythingClaws',),
        }
        for field, values in cases.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    row = self.row | {field: value}
                    self.assertEqual({'radial_trace': 'invalid'}, DAMAGE.radial_evidence(row))
            if field in self.row:
                row = self.row.copy()
                del row[field]
                self.assertEqual({'radial_trace': 'invalid'}, DAMAGE.radial_evidence(row))
        for override in ({'damage_context': 'ability'}, {'environment_link': 'object_ref'}):
            self.assertEqual({}, DAMAGE.radial_evidence(self.row | override))

    def test_incomplete_frame_cannot_disclose_the_object(self):
        """An otherwise plausible trace must not survive competing results or an adjacent gap."""
        for extra in (record(3, 'damage_history_gap', 'target=1|history=12'),
                      record(3, 'patrol_history_gap', 'first=11|last=11'),
                      blast(3, history=12, slot=1, link='no_unit_event')):
            damage = damage_of(analyze(record(1, 'start', 'history=10'), hit_line(2, VAN), extra))
            first = damage['environmental_damage'][0]
            self.assertEqual('invalid', first['radial_trace'])
            self.assertNotIn('possible_environment', first)
            self.assertIsNone(first['hp_loss'])

    def test_unknown_hp_is_distinct_from_measured_zero(self):
        """A missing endpoint cannot turn into zero even if a shield pair is available."""
        for health, expected in (('', None), ('|health_delta_scope=frame|target_hp_before=3'
                                             '|target_shield_before=1|target_shield_after=0', None),
                                 (frame_health(3, 3), 0)):
            text = hit_line(2, VAN).replace(frame_health(3, 0), health)
            hit, = damage_of(analyze(record(1, 'start', 'history=10'), text))['environmental_damage']
            self.assertEqual(expected, hit['hp_loss'])
            self.assertEqual(expected == 0, 'measured HP loss=0' in DAMAGE.environment_summary_line(hit))
            if expected is None:
                self.assertNotIn('measured HP loss=', DAMAGE.environment_summary_line(hit))

    def test_same_sequence_checks_types_only_for_unflagged_area_damage(self):
        """Keep normal duplicate handling outside the narrow radial evidence path."""
        original = hit_line(2, VAN)
        for field in ('radial_object=51', 'radial_event=301', 'source=0'):
            other = original.replace(field, field + '.0')
            self.assertFalse(DAMAGE.same_radial_trace(LOG.parse_record(original), LOG.parse_record(other)))
            for first, last in ((original, other), (other, original)):
                report = LOG.analyze_logs([('Launch.log', first), ('backup.log', last)])
                self.assertEqual(1, len(report['malformed_records']))
                self.assertFalse(damage_of(report)['environmental_damage'])
            for marker in ('no_unit_event', 'area_damage'):
                self.assertFalse(analyze(original.replace(marker, 'other'),
                                         other.replace(marker, 'other'))['malformed_records'])
        self.assertTrue(DAMAGE.same_radial_trace(self.row, self.row.copy()))


class RadialArchiveTests(unittest.TestCase):
    """Use a real ZIP and subprocess to exercise the CLI, JSON writer and text formatter."""

    def read_archive(self, logs):
        """Run the same CLI on each ordered set of log files, with fresh output paths."""
        with tempfile.TemporaryDirectory() as root:
            archive, output = Path(root) / 'test.zip', Path(root) / 'summary.json'
            with zipfile.ZipFile(archive, 'w') as stream:
                for name, content in logs:
                    stream.writestr(name, content)
            cli = subprocess.run([sys.executable, str(TOOL), str(archive), '--json', str(output)],
                                 capture_output=True, check=True, text=True)
            return json.loads(output.read_text(encoding='utf-8')), cli.stdout

    def test_numeric_type_conflict_in_zip(self):
        """Neither member order may turn a disputed same-sequence ID into a possible object."""
        hit = hit_line(2, VAN)
        logs = [('Logs/Launch.log', record(1, 'start', 'history=10') + '\n' + hit),
                ('Logs/Launch-backup-1.log', hit.replace('radial_object=51', 'radial_object=51.0'))]
        for order in (logs, logs[::-1]):
            report, text = self.read_archive(order)
            self.assertEqual(1, len(report['malformed_records']))
            self.assertFalse(damage_of(report)['environmental_damage'])
            self.assertNotIn('Van', text)

    def run_archive(self, traces, known, reverse, revision):
        """Record a miss, two blasts on distinct units and one later bleedout in duplicate logs."""
        lines = [record(1, 'start', f'history=10|revision=mission-report-v{revision}'),
                 unit(2, 1, 3, 10), unit(3, 2, 2, 10),
                 result(4, 1, 11, (3, 3), ability='ScythingClaws', hit='eHit_Miss', source=88)]
        lines.extend(hit_line(i, trace) for i, trace in enumerate(traces, 5))
        cause = ('|environment_cause_scope=visible_enemy|environment_cause=99' if known
                 else '|environment_cause_scope=unseen_other')
        second = blast(8, history=13, hp=6, health=frame_health(2, 1),
                       extra='|environment_event=310|environment_object=59|environment_object_name=Tank' + cause)
        lines.extend([unit(7, 1, 0, 12), second.replace('target=1|', 'target=2|').replace('13:1', '13:2'),
                      unit(9, 2, 1, 13), bleedout(10, history=14).replace('target=1|', 'target=2|').replace('14:1', '14:2'),
                      unit(11, 2, 0, 14), record(12, 'end', 'outcome=loss|history=14')])
        files = ['Logs/Launch.log', 'Logs/Launch-backup-1.log']
        logs = [(name, '\n'.join(lines)) for name in files]
        report, text = self.read_archive(logs[::-1] if reverse else logs)
        self.assertEqual(len(lines), report['duplicate_records'])
        self.assertFalse(report['malformed_records'])
        session, = report['sessions']
        self.assertEqual((1, {'friendly': 5}), (session['recorded_misses'], session['observed_hp_loss']))
        self.assertEqual(len(lines), len(session['records']))
        for line, raw in zip(lines, session['records']):
            self.assertLessEqual(LOG.parse_record(line).items(), raw.items())
        return damage_of(report), text

    def test_possible_conflicting_and_legacy_evidence(self):
        """Report each real loss once, without attributing the unflagged event to the missed attack."""
        for copies, expected in (((VAN, VAN), 'same_frame'), ((VAN, BARREL), 'conflicting_copies'),
                                 ((HIDDEN, VAN), 'conflicting_copies'), (({}, {}), None)):
            for known in (True, False):
                with self.subTest(copies=copies, known=known):
                    previous = None
                    for reverse in (False, True):
                        traces = copies[::-1] if reverse else copies
                        damage, text = self.run_archive(traces, known, reverse, 134 if expected else 125)
                        if previous is not None:
                            self.assertEqual(previous, damage)
                        previous = damage
                        self.check_damage(damage, text, expected, known)

    def check_damage(self, damage, text, expected, known):
        """Compare public evidence, measurement and unresolved counts in both formats."""
        first, second = damage['environmental_damage']
        death, = damage['bleedout_deaths']
        self.assertFalse(damage['unexplained_hp_drops'] or damage['resolved_target_losses'])
        self.assertEqual([('12:1:0', 6, 3), ('13:2:0', 6, 1)],
                         [(h['damage_key'], h['native_hp_damage'], h['hp_loss']) for h in (first, second)])
        self.assertEqual((2, 14, 1, 0, 1), tuple(death[k] for k in ('unit', 'history', 'hp_before', 'hp_after', 'hp_loss')))
        self.assertEqual((59, 310, 99 if known else None),
                         (second['environment_object'], second['environment_event'], second['environment_cause']))
        self.assertNotIn('possible_environment', second)
        self.assertNotIn('radial_trace', second)
        self.assertEqual(['no_unit_affecting_blast'], first['reasons'])
        for key in ('source', 'ability', 'environment_event', 'environment_object', 'environment_cause'):
            self.assertIsNone(first[key])
        self.assertIn('unidentified environmental source=1', text)
        self.assertEqual(not known, 'unidentified explosion initiator=1' in text)
        a, b = [line for line in text.splitlines() if 'Environmental damage (' in line]
        self.assertIn('measured HP loss=3', a)
        self.assertIn('measured HP loss=1', b)
        self.assertIn('object=59', b)
        self.assertEqual(known, 'initiator=99' in b)
        self.assertNotIn('ScythingClaws', a + b)
        self.assertNotIn('initiator=', a)
        self.assertEqual({'radial_trace': expected} if expected else {}, trace_of(first))
        if expected == 'same_frame':
            self.assertEqual(POSSIBLE, first['possible_environment'])
            self.assertIn('possible object=51 (Van)', a)
        else:
            self.assertNotIn('possible_environment', first)
            self.assertFalse(any(value in a for value in ('Van', 'Barrel', 'possible object=', 'possible event=')))
            self.assertEqual(bool(expected), 'conflicting copies' in a)
            self.assertEqual(bool(expected), 'radial evidence=' in a)
