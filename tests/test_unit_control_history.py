"""#570. Distinguish an owner exchange from observation scope and attack evidence."""

import unittest

import test_recorder_native_damage as runtime
from test_mission_damage import DAMAGE, LOG, analyze, damage_of, record, result
from test_mission_evidence_v101 import cli
from test_terminal_max_hp import attack


START = record(1, 'start', 'player=7|history=10|mission=Test|revision=mission-report-v166|full_intel_enabled=True')


def sample(seq, scope):
    """Provide one living soldier at the given observation scope without an owner field."""
    return record(seq, 'unit', f'id=77|scope={scope}|template=Soldier|removed=False|alive=True')


class ControlHistoryTests(unittest.TestCase):
    """Read adjacent states using the recorder harness without executing game effects."""

    def setUp(self):
        """Exchange unit 77 between players 7 and 9 in a non-damage context."""
        self.fixture = runtime.NativeDamageRecorderTests()
        self.fixture.setUp()
        self.uc = self.fixture.uc
        self.local = runtime.unit(77)
        self.enemy = runtime.unit(77, owner=9)
        self.enemy.IsMindControlled = lambda: True
        self.context = runtime.NativeContext('other')
        self.fixture.history.put(10, runtime.NativeContext('other'), [self.local])
        self.fixture.history.put(11, self.context, [self.enemy])

    def test_owner_identity_and_budget(self):
        """Reject missing, unrelated or dead actors, and respect disclosure and detail limits."""
        read = self.uc['RecordOwnershipChange']
        for before in (None, runtime.unit(78), runtime.unit(77, owner=0), runtime.unit(77, owner=8),
                       runtime.unit(77, hp=0), self.enemy):
            read(before, self.enemy, 11)
        self.local.bRemovedFromPlay = True
        read(self.local, self.enemy, 11)
        self.local.bRemovedFromPlay = False
        for key in ('bLimitReported', 'bTerminalScoreWritten', 'EnableFullIntel'):
            self.uc[key] = not self.uc[key]
            read(self.local, self.enemy, 11)
            self.uc[key] = not self.uc[key]
        self.context.InterruptionStatus = 'eInterruptionStatus_Interrupt'
        self.assertFalse(self.fixture.drain())
        self.assertFalse(self.uc['bDamageLimitReached'])

    def test_owner_copy_and_clock(self):
        """Require complete typed fields, single meaning, adjacent frames and explicit recorder support."""
        row, = self.fixture.drain()
        proof = DAMAGE.ownership_change(row, 7)
        self.assertEqual((77, 11, 7, 9), tuple(proof[k] for k in ('unit', 'history', 'owner_before', 'owner_after')))
        for key, bad in (('unit', True), ('owner_before', 0), ('owner_after', 7),
                         ('mind_controlled_before', 1), ('mind_controlled_after', None)):
            self.assertIsNone(DAMAGE.ownership_change(row | {key: bad}, 7))
        start = LOG.parse_record(START)
        for key, bad in (('player', 8), ('revision', 'mission-report-v165'),
                         ('full_intel_enabled', False), ('history', 11)):
            self.assertFalse(list(DAMAGE.ownership_changes([row], start | {key: bad})))
        for late in (dict(row, owner_after=12), dict(event='damage_history_gap', history=10),
                     dict(event='patrol_history_gap', first=11, last=12)):
            self.assertFalse(list(DAMAGE.ownership_changes([row, late], start)))
        self.assertEqual(1, len(list(DAMAGE.ownership_changes([row, dict(row, seq=7)], start))))

    def test_native_exchange_through_zip(self):
        """Read both directions once from emitted text even when the log is copied and history redrained."""
        self.fixture.history.put(12, runtime.NativeContext('other'), [self.local])
        self.uc['Emit']('start', START.split('decision=1')[1])
        self.fixture.drain()
        self.fixture.drain()
        raw = '\n'.join(self.fixture.logs)
        text, report = cli(raw, raw)
        damage = damage_of(report)
        first, second = damage['ownership_changes']
        self.assertEqual([(11, False, False, True), (12, True, True, False)], [
            (r['history'], r['local_after'], r['mind_controlled_before'], r['mind_controlled_after'])
            for r in (first, second)])
        self.assertNotIn('observed_side_changes', damage)
        self.assertEqual(2, text.count('Owner change (unit=77'))
        self.assertIn('owner 9->7, local after=True', text)

    def test_observation_boundaries(self):
        """Reset a pair across death, removal, identity change or a recorded gap."""
        left = LOG.parse_record(sample(2, 'friendly'))
        right = LOG.parse_record(sample(4, 'visible_enemy'))
        for event in ('patrol_history_gap', 'damage_history_gap', 'limit'):
            self.assertFalse(list(DAMAGE.side_changes([left, dict(event=event), right])))
        for field, value in (('scope', 'unknown'), ('alive', False), ('removed', True),
                             ('template', 'Other'), ('template', None)):
            self.assertFalse(list(DAMAGE.side_changes([left, left | {field: value}, right])))
        data = {}
        DAMAGE.attach_control([], data)
        self.assertFalse(data)

    def test_visible_source_only(self):
        """Never identify an unseen actor by proximity to Mindspin, or a previous visibility check."""
        spin = result(3, 77, 13, (5, 5), ability='Mindspin')
        friendly, enemy = sample(2, 'friendly'), sample(4, 'visible_enemy')
        self.assertNotIn('observed_side_changes', damage_of(analyze(START, friendly, spin)))
        hit = attack(5, 17, 1, 5, 1)
        for basis in ('visible_before', 'masked'):
            data = damage_of(analyze(START, friendly, spin, enemy, hit.replace('visible_at_result', basis)))
            self.assertNotIn('enemy_also_seen_friendly', str(data))
        text = '\n'.join([START, friendly, spin, enemy, hit, sample(6, 'friendly')])
        report, data = cli(text, text)
        damage = damage_of(data)
        self.assertEqual(2, len(damage['observed_side_changes']))
        self.assertNotIn('ownership_changes', damage)
        observed, = damage['observed_attack_damage']
        self.assertTrue(observed['enemy_also_seen_friendly'])
        self.assertIn('exact history and cause unknown', report)
        self.assertIn('Enemy attack at resolution (17:1:0)', report)
