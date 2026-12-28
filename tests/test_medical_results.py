"""#566. Distinguish measured medical results from status changes, offers and outside events."""

import unittest

from test_mission_damage import DAMAGE, LOG, analyze, damage_of, frame_health, native, record, result
from test_mission_evidence_v101 import cli
from test_pinions_resolution import loss


START = record(1, 'start', 'history=10|mission=Test|revision=mission-report-v125')


def care(seq, history=15, ability='GremlinHeal', hp=(1, 6), down=True, target=1, source=8):
    """Emit a single targeted medical result in the same format as an archived receipt."""
    return result(seq, target, history, hp, source=source, ability=ability,
                  extra=f'|damage_group={history}:{target}|source_scope=friendly|target_scope=friendly|ability_id=61'
                        f'|interruption=eInterruptionStatus_None|target_alive_after=True'
                        f'|target_incapacitated_after={down}|target_bleeding_out_after=False')


class MedicalOutcomeTests(unittest.TestCase):
    """Cover verification of medical actions, copies and rendering of observed state."""

    def test_adjacent_gain_and_status_contracts(self):
        """Separate actual HP from an ability's expected amount and from the target's actions."""
        for ability, pair, down in (('MedikitHeal', (2, 5), False), ('NanoMedikitHeal', (4, 6), False),
                                    ('GremlinHeal', (1, 6), True), ('GremlinStabilize', (1, 1), True),
                                    ('MedikitStabilize', (1, 1), True), ('RevivalProtocol', (6, 6), False)):
            raw = LOG.parse_record(care(2, ability=ability.lower(), hp=pair, down=down))
            state = DAMAGE.medical_result(raw)
            self.assertEqual((ability, pair[1]-pair[0], down, 8, 1), tuple(
                state[k] for k in ('ability', 'hp_gain', 'incapacitated_after', 'source', 'unit')))
            self.assertNotIn('ap', state)

    def test_no_medical_result_from_unverified_or_inconsistent_facts(self):
        """Require complete state, exact role and resolved timing, including strict flag types."""
        row = LOG.parse_record(care(2))
        for key, value in (('hit', 'eHit_Miss'), ('target', 2), ('ability', 'RevivalProtocol'),
                           ('event', 'ability'), ('source', True), ('ability_id', 0), ('ability', 'Unknown'),
                           ('target_scope', 'visible_enemy'), ('source_scope', 'unseen_other'),
                           ('target_alive_after', False), ('target_bleeding_out_after', True),
                           ('target_incapacitated_after', 1), ('target_hp_after', 0), ('target_hp_before', None),
                           ('target_shield_before', None), ('target_shield_after', -1), ('incomplete_targets', True),
                           ('interruption', 'eInterruptionStatus_Interrupt')):
            with self.subTest(field=key):
                self.assertIsNone(DAMAGE.medical_result(row | {key: value}))
        for ability, down in (('GremlinStabilize', False), ('RevivalProtocol', True)):
            self.assertIsNone(DAMAGE.medical_result(LOG.parse_record(care(2, 15, ability, (1, 1), down))))

    def test_primary_receipt_required_even_for_identical_multi_target_copies(self):
        """A secondary observation alone has no authority to name the action."""
        primary = LOG.parse_record(care(3))
        other = dict(primary, event='result_target', seq=2)
        read = DAMAGE.independent_statuses
        self.assertEqual([], read({15: [other]}, set(), {}))
        self.assertEqual([DAMAGE.medical_result(primary) | dict(seq=3)], read({15: [other, primary]}, set(), {}))
        for conflict in (dict(source=9), dict(target=4, damage_group='15:4'), dict(ability_id=10),
                         dict(target_hp_after=4), dict(target_incapacitated_after=False)):
            self.assertFalse(read({15: [primary, other | conflict]}, set(), {}))

    def test_summary_is_scoped_to_observed_actions(self):
        """Show the source, instance and shield separately from the visible gain."""
        line = care(2, ability='MedikitHeal', hp=(2, 5), down=False, source=1)
        medical = damage_of(analyze(START, line))['medical_actions']
        heading, entry = DAMAGE.medical_lines(medical)
        self.assertIn('HP gained=3', heading)
        self.assertIn('source=1, ability ID=61, target=1, HP 2->5, shield 0->0', entry)


class MedicalReportTests(unittest.TestCase):
    """Check independent histories in a complete recording as well as missing or disputed evidence."""

    def test_conflicts_and_missing_adjacent_frames_veto_only_affected_action(self):
        """A broken or disputed result cannot be restored by a surviving third copy."""
        for conflict in (record(3, 'patrol_history_gap', 'first=14|last=14'),
                         record(3, 'damage_history_gap', 'target=1|history=15'),
                         loss(3, 1, 15, 5, 1), care(3, source=9), care(2, source=9),
                         care(2).replace('alive_after=True', 'alive_after=1')):
            report = analyze(START, care(2), conflict, care(4), care(5, 20))
            actions = damage_of(report)['medical_actions']
            self.assertEqual([20], [r['history'] for r in actions['results']])
            self.assertEqual(5, actions['hp_gained'])

    def test_zip_repeat_healing_after_damage_and_separate_revival(self):
        """Two identical increases on either side of a grenade count once each across backups."""
        hit = native(6, history=17, hp=5, status='', health=frame_health(6, 1)).replace('effect_tick', 'ability')
        lines = [START, care(2, 12, 'GremlinStabilize', (1, 1)), care(3),
                 record(4, 'unit', 'scope=friendly|id=1|hp=6|incapacitated=True'),
                 loss(5, 1, 17, 6, 1), hit, care(7, 18, target=2, down=False, hp=(3, 8)),
                 care(8, 19), care(9, 20, 'RevivalProtocol', (6, 6), False),
                 record(10, 'end', 'outcome=win|history=20|history_pending=0')]
        second = '\n'.join([START, care(2, 15, 'MedikitHeal', (2, 5), False, source=1)]).replace('s1', 's2')
        text, report = cli('\n'.join(lines), '\n'.join(lines), second)
        first, other = (s['unattributed_damage'] for s in report['sessions'])
        self.assertEqual(3, other['medical_actions']['hp_gained'])
        self.assertEqual(5, first['resolved_target_losses'][0]['hp_loss'])
        medical = first['medical_actions']
        self.assertEqual((15, 3), (medical['hp_gained'], medical['positive_gains']))
        self.assertEqual([(12, 1, 0, True), (15, 1, 5, True), (18, 2, 5, False),
                          (19, 1, 5, True), (20, 1, 0, False)],
                         [(r['history'], r['unit'], r['hp_gain'], r['incapacitated_after']) for r in medical['results']])
        self.assertEqual(3, text.count('GremlinHeal (history='))
        self.assertIn('RevivalProtocol (history=20', text)
