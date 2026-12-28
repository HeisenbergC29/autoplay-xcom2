"""#560. Verify delayed field evidence independently from loss accounting and actor identity."""
import json
import unittest

from test_mission_damage import DAMAGE, LOG, damage_of, frame_health, native, record
from test_mission_evidence_v101 import cli


def field(seq, phase, history):
    """Emit the same two centers through visibility changes and delayed emission."""
    return record(seq, 'pinions_field', f'history={history}|phase={phase}|mechanism=blazing_pinions_world_fx'
                  f'|source=89|source_visible={phase == "pending"}|cast_history=12'
                  f'|result_history={20 if phase == "resolved" else 0}|declared_centers=2|observed_centers=2'
                  '|center_slots=1,2|center_tiles=1,2,0;4,5,0|center_world_xyz=-15.0000,7,0;25,-7.5000,0'
                  '|center_visible=True,True')


def loss(seq, target, history, before, after):
    """Keep the committed health sample separate from its native damage entry."""
    return record(seq, 'unit_loss', f'scope=friendly|id={target}|history={history}|hp_before={before}|hp={after}'
                  '|turn=2|shield_before=0|shield=0|alive_before=True|alive=True|dead=False')


def hit(seq, target, before, after):
    """Reuse the keyed damage fixture with the recorder's masked ability context."""
    return native(seq, history=20, target=target, hp=before-after, status='', health=frame_health(before, after),
                  extra='|source_evidence=masked|damage_types_redacted=True').replace('effect_tick', 'ability')


def scenario():
    """Model the observed delay, two distinct targets and a separate subsequent melee hit."""
    return [
        record(1, 'start', 'history=10|mission=Test|revision=mission-report-v125'),
        record(2, 'result', 'history=12|turn=1|source=89|source_scope=visible_enemy|target=0'
               '|ability=BlazingPinionsStage1|hit=eHit_Success|interruption=eInterruptionStatus_None'),
        field(3, 'pending', 13), field(4, 'unknown', 19),
        loss(5, 1, 20, 14, 10), loss(6, 2, 20, 10, 4), hit(7, 1, 14, 10), hit(8, 2, 10, 4),
        record(9, 'result', 'history=20|turn=2|source=0|source_scope=unseen_other|target=0|ability=unseen_attack'
               '|hit=eHit_Success|interruption=eInterruptionStatus_None|incomplete_targets=True'),
        field(10, 'resolved', 25),
        loss(11, 1, 30, 10, 2),
        native(12, history=30, target=1, slot=1, hp=8, status='', health=frame_health(10, 2),
               extra='|source_evidence=visible_at_result|ability=StandardMelee|direct_result=True')
        .replace('effect_tick', 'ability').replace('source=0|source_scope=unseen_other', 'source=77|source_scope=visible_enemy'),
        record(13, 'result', 'history=30|turn=2|source=77|source_scope=visible_enemy|target=1|ability=StandardMelee'
               '|damage_group=30:1|hit=eHit_Success|interruption=eInterruptionStatus_None'),
    ]


def linked(*files):
    """Return only annotated keys across all sessions through the normal analyzer entry point."""
    report = LOG.analyze_logs([(f'file-{i}.log', '\n'.join(rows)) for i, rows in enumerate(files)])
    return [hit['damage_key'] for session in report['sessions']
            for hit in session['unattributed_damage']['resolved_target_losses'] if 'pinions_resolution' in hit]


class FieldEvidenceTests(unittest.TestCase):
    """Test each clock, slot, field and hit check using the same recording."""

    def setUp(self):
        """Keep the parser's actual types, including single-valued booleans and integers."""
        self.rows = [LOG.parse_record(line) for line in scenario()]
        self.fields = [r for r in self.rows if r['event'] == 'pinions_field']
        self.proof = DAMAGE.pinions_timeline(self.fields, 10, 10)

    def test_exact_centers_by_slot(self):
        """Do not match by count, proximity, visibility or list order."""
        row = self.fields[0]
        expected = DAMAGE.pinions_centers(row)
        self.assertEqual({'1', '2'}, set(expected))
        self.assertEqual(expected, DAMAGE.pinions_centers(row | dict(center_slots='2,1', center_tiles='4,5,0;1,2,0',
            center_world_xyz='25,-7.5000,0;-15.0000,7,0', center_visible='False,True')))
        one = row | dict(declared_centers=1, observed_centers=1, center_slots=1, center_tiles='1,2,3',
                         center_world_xyz='0,1.3,-1', center_visible=True)
        self.assertEqual({'1': ('1,2,3', '0,1.3,-1')}, DAMAGE.pinions_centers(one))
        for key, bad in (('declared_centers', True), ('declared_centers', 9), ('observed_centers', 1),
                         ('center_slots', '1,1'), ('center_tiles', '1,2,3'), ('center_tiles', '1,2,3;4,5,?'),
                         ('center_world_xyz', '1,2,3;4,nan,6'), ('center_visible', 'true,1'),
                         ('source_visible', 1), ('mechanism', 'other')):
            with self.subTest(key=key):
                self.assertIsNone(DAMAGE.pinions_centers(row | {key: bad}))

    def test_separate_native_and_emission_clocks(self):
        """Momentary loss of sight may bridge the same field, expiry and rewinds may not."""
        read = DAMAGE.pinions_timeline
        first, middle, last = self.fields
        self.assertEqual(dict(cast_history=12, result_history=20, reported_history=25,
                              pending_seq=3, field_seq=10), self.proof)
        self.assertEqual(self.proof, read([first, last], 10, 10))
        for start, through in ((12, 10), (None, 10), (10, 9)):
            self.assertIsNone(read(self.fields, start, through))
        for change in (dict(phase='expired'), dict(phase='resolved'), dict(source=90), dict(cast_history=11),
                       dict(history=11), dict(history=21), dict(history=True), dict(result_history=20),
                       dict(center_tiles='1,2,0;4,4,0'), dict(center_world_xyz='1,2,3;4,5,6')):
            with self.subTest(change=change):
                self.assertIsNone(read([first, middle | change, last], 10, 10))
        for rows in ([first], [middle, last], [first, middle], [first, last | dict(result_history=26)]):
            self.assertIsNone(read(rows, 10, 10))

    def test_exact_first_stage_and_masked_result(self):
        """Neither interrupted result nor an unrelated successful ability can prove the link."""
        cast, result = self.rows[1], self.rows[8]
        check = DAMAGE.pinions_actions
        self.assertTrue(check(cast, result, self.fields[0], self.proof))
        for change in (dict(source=88), dict(ability='Other'), dict(source_scope='unseen_other'),
                       dict(interruption='eInterruptionStatus_Interrupt'), dict(seq=4)):
            self.assertFalse(check(cast | change, result, self.fields[0], self.proof))
        for change in (dict(source=False), dict(source=1), dict(ability='Other'), dict(target=1),
                       dict(hit='eHit_Miss'), dict(turn=0), dict(seq=11),
                       dict(interruption='eInterruptionStatus_Interrupt')):
            self.assertFalse(check(cast, result | change, self.fields[0], self.proof))

    def test_claim_conflicts_and_epoch(self):
        """A second claim or action invalidates the association even with the correct amounts."""
        read = DAMAGE.pinions_resolutions
        self.assertEqual({20: self.proof | dict(cast_seq=2, result_seq=9, result_turn=2)}, read(self.rows, 10))
        for copy in (self.rows[1], self.rows[8], self.fields[-1], self.fields[-1] | dict(cast_history=15)):
            self.assertEqual({}, read(self.rows + [copy | dict(seq=14)], 14))
        self.rows[3] = LOG.parse_record(record(4, 'pinions_field', 'phase=unknown|reason=epoch'))
        self.assertEqual({}, read(self.rows, 10))

    def test_conflicting_target_or_interruption(self):
        """The recorder can emit a distinct interruption or per-target results in one native frame."""
        proof = {20: dict(result_turn=2, result_seq=9, field_seq=12)}
        row = dict(event='result_target', history=20, target=1, seq=10, source=0, turn=2,
                   source_scope='unseen_other', ability='unseen_attack', hit=0)
        check = DAMAGE.pinions_target_conflicts
        self.assertEqual(set(), check([row], proof))
        for change in (dict(source=12), dict(turn=1), dict(hit='eHit_Miss'), dict(seq=13), dict(ability='Other')):
            self.assertEqual({(1, 20)}, check([row | change, row | dict(target=2)], proof))
        duplicate = record(14, 'interrupted', 'history=20|source=0|ability=unseen_attack')
        self.assertEqual([], linked(scenario() + [duplicate]))
        self.assertEqual(['20:2:0'], linked(scenario() + [record(14, 'result_target', 'history=20|target=1|source=12')]))

    def test_matches_only_corroborated_loss(self):
        """Require one verified frame delta, keeping shields separate and leaving raw data intact."""
        raw = self.rows[6]
        frames, conflicts, _ = DAMAGE.native_damage_frames(self.rows)
        losses = DAMAGE.committed_losses(self.rows)
        transition, _ = DAMAGE.native_frame_transition([], [raw], 1, 20, losses[1, 20])
        observed = DAMAGE.native_loss(raw, transition)
        self.proof = DAMAGE.pinions_resolutions(self.rows, 10)[20]
        matches = DAMAGE.matches_pinions_loss
        self.assertTrue(matches(observed, raw, losses[1, 20], self.proof))
        for change in (dict(ability='Private'), dict(source=89), dict(source_evidence='missing'),
                       dict(damage_context='area_damage'), dict(target_shield_before=1), dict(target_hp_before=10)):
            self.assertFalse(matches(observed, raw | change, losses[1, 20], self.proof))
        self.assertFalse(matches(observed, raw, None, self.proof))
        original = json.dumps(self.rows)
        DAMAGE.attach_pinions_resolutions([observed], self.rows, frames, losses, conflicts, 10)
        self.assertEqual(20, observed['pinions_resolution']['result_history'])
        self.assertEqual(original, json.dumps(self.rows))


class PinionsReportTests(unittest.TestCase):
    """Exercise complete ZIPs, partial physical copies and target-specific uncertainty."""

    def test_zip_keeps_two_masked_losses_and_separate_melee(self):
        """Read a duplicate ZIP backup through the CLI and check JSON, text and total damage."""
        content = '\n'.join(scenario())
        text, report = cli(content, content)
        damage = damage_of(report)
        hits = damage['resolved_target_losses']
        self.assertEqual([(1, 4, 0), (2, 6, 0)], [(r['unit'], r['hp_loss'], r['shield_loss']) for r in hits])
        self.assertEqual([], damage['unexplained_hp_drops'])
        for row in hits:
            self.assertEqual((None, None, ['masked_source']), (row['source'], row['ability'], row['reasons']))
            self.assertEqual(dict(cast_history=12, result_history=20, reported_history=25,
                                  pending_seq=3, field_seq=10, cast_seq=2, result_seq=9, result_turn=2), row['pinions_resolution'])
            self.assertIn('Blazing Pinions resolved in the same frame as ' + row['damage_key'], text)
        self.assertEqual(2, text.count('Damage source masked, individual impact center unknown.'))
        self.assertNotIn('source=89', text)
        melee, = damage['observed_attack_damage']
        self.assertEqual((30, 'StandardMelee', 77, 8), (melee['history'], melee['ability'], melee['source'], melee['hp_loss']))
        self.assertNotIn('pinions_resolution', melee)

    def test_no_cross_file_or_session_inference(self):
        """An intact backup suffices, matching fragments, conflicting copies and foreign casts do not."""
        rows = scenario()
        self.assertEqual(['20:1:0', '20:2:0'], linked(rows[:5], rows))
        self.assertEqual([], linked(rows[:5], rows[5:]))
        self.assertEqual([], linked(rows[:3] + rows[4:]))
        self.assertEqual([], linked(rows[:5] + ['[0001.00] Log: LoadMap: another'] + rows[5:]))
        self.assertEqual([], linked(rows[:9] + [rows[9].replace('session=s1', 'session=s2')]))
        for fragment in ('source=89', 'source_visible=False', 'cast_history=12'):
            damaged = rows[9].replace(fragment, fragment.split('=')[0] + '=0')
            self.assertEqual([], linked(rows, [damaged]))
            self.assertEqual([], linked([damaged], rows))
        self.assertEqual([], linked(rows + [record(14, 'patrol_history_gap', 'first=13|last=18')]))

    def test_each_target_needs_its_own_confirmation(self):
        """Reject an unsupported hit on one unit without losing its partner's independently measured loss."""
        rows = scenario()
        for seq, replacement in ((5, record(5, 'marker')), (7, record(7, 'marker')),
                                 (7, rows[6].replace('native_hp_damage=4', 'native_hp_damage=5')),
                                 (7, rows[6].replace('20:1:0', '20:1:2')),
                                 (5, rows[4].replace('hp_before=14', 'hp_before=15')),
                                 (5, rows[4].replace('turn=2', 'turn=1')),
                                 (7, rows[6].replace('turn=2', 'turn=3')),
                                 (7, rows[6].replace('damage_context=ability', 'damage_context=area_damage'))):
            with self.subTest(seq=seq, row=replacement):
                self.assertEqual(['20:2:0'], linked(rows[:seq-1] + [replacement] + rows[seq:]))
        self.assertEqual(['20:2:0'], linked(rows + [record(14, 'damage_history_gap', 'target=1|history=20')]))
        self.assertEqual([], linked(rows[:4] + [record(i, 'marker') for i in range(5, 9)] + rows[8:]))
