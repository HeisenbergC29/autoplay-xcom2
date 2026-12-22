"""Reconcile optional blast traces without weakening native damage or changing raw evidence."""

from itertools import permutations
from pathlib import Path
import tempfile
import unittest
import zipfile

from test_mission_damage import DAMAGE, LOG, blast, frame_health, record, unit


VAN = dict(radial_trace='same_frame', radial_event=301, radial_object=51, radial_object_name='Van')
BARREL = dict(radial_trace='same_frame', radial_event=302, radial_object=52, radial_object_name='Barrel')
HIDDEN = dict(radial_trace='hidden_object')
CONFLICT = dict(radial_trace='conflicting_copies')


def hit_line(seq, trace):
    """Emit the same three-HP loss at different sequence numbers, with optional v134 fields."""
    extra = '|source_evidence=missing|damage_types=Explosion' + ''.join(f'|{k}={v}' for k, v in trace.items())
    line = blast(seq, history=12, hp=6, health=frame_health(3, 0), link='no_unit_event', extra=extra)
    return line.replace('source_scope=unseen_other', 'source_scope=unattributed')


def trace_of(row):
    """Include every radial field so any residual identity fails the comparison."""
    return {k: v for k, v in row.items() if k.startswith('radial_')}


class RadialCopyTests(unittest.TestCase):
    """Exercise exact native keys independently of session sequence deduplication."""

    def setUp(self):
        """Use a parsed legacy hit as the common part of each synthetic copy."""
        self.hit = LOG.parse_record(hit_line(3, {}))

    def check_copies(self, traces, expected):
        """Only optional evidence may be suppressed, regardless of order or later repetitions."""
        for order in permutations(traces):
            with self.subTest(order=order):
                rows = [dict(self.hit, seq=i, **trace) for i, trace in enumerate(order, 3)]
                original = [row.copy() for row in rows]
                frames, conflicts, invalid = DAMAGE.native_damage_frames(rows)
                self.assertEqual((set(), 0), (conflicts, invalid))
                self.assertEqual({(1, 12): {'12:1:0': self.hit | expected}}, frames)
                self.assertEqual(original, rows)

    def test_reconciliation_keeps_first_hit_metadata_and_protects_raw_input(self):
        """Conflicting copies change only the trace of the indexed hit."""
        first = self.hit | VAN
        later = dict(self.hit, **BARREL, seq=4)
        merged = DAMAGE.reconcile_radial_trace(first, later)
        self.assertEqual(self.hit | CONFLICT, merged)
        self.assertEqual(merged, DAMAGE.reconcile_radial_trace(merged, first))
        self.assertEqual(VAN, trace_of(first))
        self.assertEqual(BARREL, trace_of(later))

    def test_equal_or_legacy_traces_survive(self):
        """Identical copies retain the original trace, including an absent one in older logs."""
        for trace in (VAN, HIDDEN, {}):
            self.check_copies((trace, trace), trace)

    def test_disagreement_is_sticky(self):
        """The third copy cannot vote to restore identity, even after a masked or absent copy."""
        for other in (BARREL, HIDDEN, {}):
            self.check_copies((VAN, other), CONFLICT)
            self.check_copies((VAN, other, VAN), CONFLICT)
        self.check_copies((VAN, HIDDEN, BARREL), CONFLICT)

    def test_each_field_is_required_to_agree(self):
        """One changed or missing component must suppress the entire optional identity."""
        for key, value in (BARREL | {'radial_trace': 'target_type'}).items():
            self.check_copies((VAN, VAN | {key: value}), CONFLICT)
            self.check_copies((VAN, {k: v for k, v in VAN.items() if k != key}), CONFLICT)

    def test_presence_and_scalar_types_are_distinct(self):
        """Python equality alone conflates true, one and a floating-point one."""
        for left, right in ((True, 1), (1.0, 1), (False, 0)):
            self.check_copies((VAN | {'radial_event': left}, VAN | {'radial_event': right}), CONFLICT)
        self.check_copies((HIDDEN, HIDDEN | {'radial_object': None}), CONFLICT)

    def test_native_conflict_still_invalidates_hit(self):
        """An amount or measured HP disagreement overrides any optional trace conflict."""
        for field in ('native_hp_damage', 'target_hp_after', 'native_shield_absorbed'):
            rows = [self.hit | VAN, dict(self.hit, **BARREL, seq=4),
                    dict(self.hit, **VAN, seq=5, **{field: 2})]
            for order in permutations(rows):
                frames, conflicts, invalid = DAMAGE.native_damage_frames(order)
                self.assertEqual(({}, {(1, 12)}, 1), (frames[1, 12], conflicts, invalid))

    def test_target_slot_and_confirmed_blast_are_independent(self):
        """Suppress only one key without borrowing a nearby event, target or #364 proof."""
        second = dict(self.hit, **BARREL, seq=4, result_index=1, damage_key='12:1:1')
        other = dict(self.hit, **VAN, seq=5, target=2, damage_group='12:2', damage_key='12:2:0')
        proven = LOG.parse_record(blast(6, history=13, extra='|environment_event=310|environment_object=59'))
        rows = [self.hit | VAN, second, other, proven, dict(self.hit, **HIDDEN, seq=7)]
        frames, conflicts, invalid = DAMAGE.native_damage_frames(rows)
        self.assertEqual((set(), 0), (conflicts, invalid))
        self.assertEqual(CONFLICT, trace_of(frames[1, 12]['12:1:0']))
        self.assertEqual(second, frames[1, 12]['12:1:1'])
        self.assertEqual(other, frames[2, 12]['12:2:0'])
        self.assertEqual(proven, frames[1, 13]['13:1:0'])

    def test_unrelated_contexts_keep_existing_deduplication(self):
        """An optional trace is relevant only to an unflagged area event."""
        for overrides in (dict(damage_context='ability'), dict(environment_link='object_ref',
                           environment_event=310, environment_object=59)):
            first = self.hit | overrides
            frames, conflicts, invalid = DAMAGE.native_damage_frames([first, dict(first, **VAN, seq=4)])
            self.assertEqual(({(1, 12): {'12:1:0': first}}, set(), 0), (frames, conflicts, invalid))

    def test_repeated_zip_log_preserves_raw_copies_and_one_net_loss(self):
        """Exercise the normal ZIP reader, session grouping and damage summary with a backup."""
        for traces in ((VAN, VAN), (VAN, BARREL), (BARREL, VAN), (VAN, BARREL, VAN),
                       (VAN, HIDDEN), (HIDDEN, VAN), (VAN, {}), ({}, VAN)):
            with self.subTest(traces=traces), tempfile.TemporaryDirectory() as directory:
                lines = [record(1, 'start', 'history=10|revision=mission-report-v134'), unit(2, 1, 3, 10)]
                lines.extend(hit_line(i, trace) for i, trace in enumerate(traces, 3))
                lines.append(unit(len(lines) + 1, 1, 0, 12))
                lines.append(record(len(lines) + 1, 'end', 'history=12|outcome=loss'))
                path = Path(directory) / 'report.zip'
                with zipfile.ZipFile(path, 'w') as archive:
                    for filename in ('Logs/Launch.log', 'Logs/Launch-backup-1.log'):
                        archive.writestr(filename, '\n'.join(lines))
                report = LOG.analyze_logs(LOG.read_logs(path))
                self.assertFalse(report['malformed_records'])
                self.assertEqual(len(lines), report['duplicate_records'])
                session, = report['sessions']
                records = session['records']
                self.assertEqual(list(traces), [trace_of(r) for r in records if r['event'] == 'damage_result'])
                indexed = DAMAGE.native_damage_frames(records)[0][1, 12]['12:1:0']
                self.assertEqual(VAN if traces == (VAN, VAN) else CONFLICT, trace_of(indexed))
                damage = session['unattributed_damage']
                loss, = damage['environmental_damage']
                self.assertEqual(('12:1:0', 6, 3), (loss['damage_key'], loss['native_hp_damage'], loss['hp_loss']))
                self.assertEqual({'friendly': 3}, session['observed_hp_loss'])
                self.assertFalse(damage['unexplained_hp_drops'] or damage['resolved_target_losses'])
                for field in ('environment_object', 'environment_event', 'environment_cause', 'source', 'ability'):
                    self.assertIsNone(loss[field])

    def test_conflicting_same_sequence_is_rejected_before_indexing(self):
        """The log reader still rejects conflicting copies of the same session and sequence."""
        start = record(1, 'start', 'history=10|revision=mission-report-v134')
        end = record(3, 'end', 'history=12|outcome=loss')
        report = LOG.analyze_logs([('Launch.log', '\n'.join((start, hit_line(2, VAN), end))),
                                   ('Launch-backup-1.log', hit_line(2, BARREL))])
        malformed, = report['malformed_records']
        self.assertEqual('conflicting record with same session and sequence', malformed['reason'])
        self.assertFalse(report['sessions'][0]['unattributed_damage']['environmental_damage'])
