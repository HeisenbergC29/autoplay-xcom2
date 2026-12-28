"""#562. Verify direct frame observations independently of inferred causes and net damage."""

import unittest

from test_mission_damage import DAMAGE, LOG, analyze, blast, damage_of, frame_health, native, record, result
from test_mission_evidence_v101 import cli
from test_pinions_resolution import loss


TYPES = '|damage_types=Explosion|damage_types_redacted=False|damage_types_truncated=False'
AWAKE = '|target_alive_after=True|target_incapacitated_after=False|target_bleeding_out_after=False'
START = record(1, 'start', 'history=10|mission=Test|revision=mission-report-v141')


def explosion(seq, health=frame_health(1, 1), history=15):
    """Emit the anonymous blast with unresolved radial evidence and a measured zero by default."""
    return blast(seq, history=history, hp=6, link='no_unit_event', health=health,
                 extra=TYPES + AWAKE + '|radial_trace=ambiguous|source_evidence=missing').replace(
                     'source_scope=unseen_other', 'source_scope=unattributed')


def knockout(seq):
    """Record the successful self-targeted status receipt in its own frame."""
    return result(seq, 1, 18, (1, 1), source=1, ability='KnockoutSelf',
                  extra='|damage_group=18:1|source_scope=friendly|target_scope=friendly|ability_id=47'
                        '|interruption=eInterruptionStatus_None|target_alive_after=True'
                        '|target_incapacitated_after=True|target_bleeding_out_after=False')


class DirectEvidenceTests(unittest.TestCase):
    """Test individual facts and the agreement required across copies of a frame."""

    def test_explicit_type_requires_complete_tokens_and_boolean_flags(self):
        """Other damage types, substrings, malformed lists and partial disclosures are insufficient."""
        row = LOG.parse_record(explosion(2))
        for names in ('Explosion', 'Fire,eXplosion', 'Fire,' * 15 + 'Explosion'):
            self.assertTrue(DAMAGE.explicit_explosion(dict(row, damage_types=names)))
        for names in ('Fire', 'NonFlammableExplosion', 'Explosion,', 'Fire,,Explosion', 'Explosion,?',
                      'Fire,' * 16 + 'Explosion', None, 1):
            self.assertFalse(DAMAGE.explicit_explosion(dict(row, damage_types=names)))
        self.assertFalse(DAMAGE.explicit_explosion(dict(row, damage_context='ability')))
        for flag in ('damage_types_redacted', 'damage_types_truncated'):
            for value in (True, 0, None):
                self.assertFalse(DAMAGE.explicit_explosion(row | {flag: value}))

    def test_context_type_and_status_can_fail_independently(self):
        """A disagreement cannot erase unrelated observations or select the more informative copy."""
        row = LOG.parse_record(explosion(2))
        hit = dict(unit=1, history=15, hp_after=1)
        full = dict(damage_context='area_damage', damage_type='Explosion', incapacitated_after=False)
        self.assertEqual(full, DAMAGE.damage_details([row], hit))
        for key, value, omitted in (('damage_types', 'Fire', 'damage_type'), ('damage_types_redacted', 0, 'damage_type'),
                                    ('target_incapacitated_after', 0, 'incapacitated_after'),
                                    ('target_alive_after', False, 'incapacitated_after')):
            pair = [row, row | {key: value}]
            for copies in (pair, pair[::-1]):
                self.assertEqual({k: v for k, v in full.items() if k != omitted}, DAMAGE.damage_details(copies, hit))
        self.assertFalse(DAMAGE.damage_details([row, dict(row, damage_context='falling')], hit))
        self.assertFalse(DAMAGE.damage_details([row], dict(hit, unit=2)))

    def test_completed_knockout_needs_its_own_health_and_status(self):
        """Availability, provisional results, an incapacitated corpse or an altered HP pair prove no such receipt."""
        row = LOG.parse_record(knockout(2))
        state = DAMAGE.self_knockout(dict(row, interruption='eInterruptionStatus_Resume', ability='KNOCKOUTSELF'))
        self.assertEqual((1, 18, 1, 1, True), tuple(state[k] for k in (
            'unit', 'history', 'hp_before', 'hp_after', 'incapacitated_after')))
        for key, value in (('event', 'ability'), ('event', 'result_target'), ('target', 2), ('source', True),
                           ('source_scope', 'unseen_other'), ('target_scope', 'visible_enemy'), ('damage_group', '17:1'),
                           ('history', 0), ('ability_id', 0), ('ability', 'Other'), ('hit', 'eHit_Miss'),
                           ('interruption', 'eInterruptionStatus_Interrupt'), ('target_alive_after', False),
                           ('target_incapacitated_after', False), ('target_incapacitated_after', 1),
                           ('target_bleeding_out_after', True), ('target_hp_before', 2), ('target_hp_after', None),
                           ('target_shield_before', None), ('target_shield_after', 1)):
            with self.subTest(field=key, value=value):
                self.assertIsNone(DAMAGE.self_knockout(row | {key: value}))

    def test_one_status_receipt_per_undisputed_history(self):
        """Reject contradictory native outcomes and gaps regardless of copy order."""
        row = LOG.parse_record(knockout(2))
        actions = {18: [row, dict(row, seq=3)]}
        summarize = DAMAGE.independent_knockouts
        self.assertEqual([DAMAGE.self_knockout(row) | dict(seq=2)], summarize(actions, set(), {}))
        self.assertFalse(summarize(actions, {(1, 18)}, {}))
        self.assertFalse(summarize(actions, set(), {None: [(17, 17)]}))
        for change in (dict(ability_id=51), dict(target_incapacitated_after=False), dict(target=2, source=2)):
            pair = [row, row | change]
            for copies in (pair, pair[::-1]):
                self.assertFalse(summarize({18: copies}, set(), {}))

    def test_frame_copies_exclude_preexisting_and_disputed_history(self):
        """Only collect requested keys and keep conflicting losses even when emitted after a result."""
        lines = (START, explosion(2, history=10), explosion(3), knockout(4), loss(5, 1, 18, 2, 1),
                 explosion(6, history=21), knockout(7).replace('18', '22'))
        rows = [LOG.parse_record(line) for line in lines]
        copies, actions, occupied = DAMAGE.frame_copies(rows, {'10:1:0', '15:1:0'}, {18, 22}, {22})
        self.assertEqual({'15:1:0': [rows[2]]}, copies)
        self.assertEqual({18: [rows[3]]}, actions)
        self.assertEqual({(1, 18)}, occupied)

    def test_frame_local_gaps_and_rejected_sequences(self):
        """Nearby holes suppress only affected observations. An unrelated sequence gap provides no cause."""
        rows = [LOG.parse_record(line) for line in (START, explosion(3), knockout(4))]
        gap = LOG.parse_record(record(5, 'damage_history_gap', 'history=15|target=1'))
        hit = dict(unit=1, history=15, damage_key='15:1:0', hp_after=1)
        status, = DAMAGE.frame_observations(rows, [hit], set(), [gap], set())
        self.assertEqual(18, status['history'])
        self.assertNotIn('damage_context', hit)
        self.assertFalse(DAMAGE.frame_observations(rows, [hit], set(), [], {18}))
        self.assertEqual('Explosion', hit['damage_type'])
        self.assertNotIn('damage_type', rows[1])


class GasStationReportTests(unittest.TestCase):
    """Check deduplication, net loss and standalone status reporting through public entry points."""

    def test_unknown_health_and_partial_shield_measurement(self):
        """Missing HP stays unknown when a shield pair is present and vice versa."""
        for health, expected in (('', (None, None)), ('|health_delta_scope=frame|target_hp_before=5'
                '|target_hp_after=0', (5, None)), ('|health_delta_scope=frame|target_shield_before=2'
                '|target_shield_after=0', (None, 2))):
            line = explosion(2, health).replace('native_shield_absorbed=0', 'native_shield_absorbed=2')
            hit, = damage_of(analyze(START, line))['environmental_damage']
            self.assertEqual(expected, (hit['hp_loss'], hit['shield_loss']))

    def test_conflicting_backups_and_keyed_copies_never_restore_details(self):
        """Even a surviving third entry must not revive the rejected type or state."""
        for original, field, altered in ((explosion(2), 'redacted=False', 'redacted=0'),
                                         (explosion(2), 'types=Explosion', 'types=Fire'),
                                         (knockout(2), 'incapacitated_after=True', 'incapacitated_after=1'),
                                         (knockout(2), 'incapacitated_after=True', 'incapacitated_after=False')):
            copy = original.replace(field, altered)
            proof = original.replace('seq=2', 'seq=3')
            for first, last in ((original, copy), (copy, original)):
                damage = damage_of(analyze(START, first, last, proof))
                self.assertNotIn('self_knockouts', damage)
                if 'damage_result' in original:
                    hit, = damage['environmental_damage']
                    self.assertNotIn('damage_type', hit)
                    self.assertEqual((6, 0), (hit['native_hp_damage'], hit['hp_loss']))

    def test_similar_keys_and_breaks_do_not_link_sessions(self):
        """Keep same-unit observations in separate sessions, and suppress only the damaged adjacent frame."""
        gap = record(4, 'patrol_history_gap', 'first=17|last=17')
        report = analyze(START, explosion(2), knockout(3), gap,
                         START.replace('s1', 's2'), knockout(2).replace('s1', 's2'))
        first, second = [s['unattributed_damage'] for s in report['sessions']]
        self.assertNotIn('self_knockouts', first)
        self.assertEqual('Explosion', first['environmental_damage'][0]['damage_type'])
        self.assertEqual([], second['environmental_damage'])
        self.assertEqual(18, second['self_knockouts'][0]['history'])

    def test_zip_fall_overkill_zero_and_knockout(self):
        """Exercise the CLI on two copies, including a committed HP loss and a separate status."""
        fall = native(3, history=11, target=2, hp=2, status='', health=frame_health(5, 3),
                      extra='|source_evidence=missing').replace('effect_tick', 'falling').replace(
                          'unseen_other', 'unattributed')
        death = loss(4, 3, 12, 5, 0).replace('alive=True|dead=False', 'alive=False|dead=True')
        fatal = explosion(5, frame_health(5, 0), 12).replace('target_alive_after=True', 'target_alive_after=False')
        fatal = fatal.replace('target=1|', 'target=3|').replace('12:1', '12:3')
        lines = [START, loss(2, 2, 11, 5, 3), fall, death, fatal, explosion(6), knockout(7),
                 record(8, 'end', 'outcome=win|history=18')]
        text, report = cli(*['\n'.join(lines)] * 2)
        damage = damage_of(report)
        self.assertEqual(len(lines), report['duplicate_records'])
        self.assertEqual(7, report['sessions'][0]['observed_hp_loss']['friendly'])
        wound, = damage['resolved_target_losses']
        self.assertEqual(('falling', None, ['missing_source'], 2), (
            wound['damage_context'], wound['source'], wound['reasons'], wound['hp_loss']))
        fatal, zero = damage['environmental_damage']
        self.assertEqual([(6, 5), (6, 0)], [(r['native_hp_damage'], r['hp_loss']) for r in (fatal, zero)])
        self.assertEqual(('ambiguous', None, None, False), (zero['radial_trace'], zero['environment_object'],
                         zero['environment_cause'], zero['incapacitated_after']))
        observed, = damage['self_knockouts']
        self.assertEqual((18, True), (observed['history'], observed['incapacitated_after']))
        self.assertNotIn('damage_key', observed)
        self.assertFalse(damage['unexplained_hp_drops'])
        self.assertEqual(2, text.count('damage type=Explosion'))
        self.assertEqual(1, text.count('context=falling'))
        self.assertIn('HP 1->1, shield 0->0, measured HP loss=0', text)
        self.assertEqual(1, text.count('KnockoutSelf (unit=1, history=18'))
