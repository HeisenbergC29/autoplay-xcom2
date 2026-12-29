"""#568. Exercise native regeneration measurements and source-free enemy observations."""

import unittest
from types import SimpleNamespace as NS

import test_recorder_native_damage as runtime
from test_mission_damage import DAMAGE, LOG, analyze, damage_of, record
from test_mission_evidence_v101 import cli


START = record(1, 'start', 'history=10|mission=Test|revision=mission-report-v165|full_intel_enabled=True')


def enemy(hp, maximum=10, side='alien', shield=0):
    """Supply a changed game state for enemy 81 and the previous revision of the same unit."""
    target = runtime.unit(81, owner=9, hp=hp, shield=shield)
    target.GetMyTemplateName = lambda: "Faceless"
    target.GetMyTemplate = lambda: NS(bIsCosmetic=False)
    target.GetMaxStat = lambda stat: maximum
    target.GetTeam = lambda: side
    target.IsMindControlled = lambda: False
    target.bRemovedFromPlay = False
    return target


def sample(seq, hp):
    """Render a public sample without an exact native frame."""
    return record(seq, 'unit', f'scope=visible_enemy|id=81|template=Faceless|hp={hp}|max_hp=10'
                  '|shield=0|alive=True|removed=False')


class RegenerationTests(unittest.TestCase):
    """Run the recorder's production history reader against the SDK doubles of the native damage suite."""

    def setUp(self):
        """Use a capped heal of one with a nominal heal of two and an expiring effect."""
        self.fixture = runtime.NativeDamageRecorderTests()
        self.fixture.setUp()
        self.uc = self.fixture.uc
        self.before, self.after = enemy(9), enemy(10)
        self.context = runtime.NativeContext('effect_tick')
        self.effect = runtime.tick_fixture(self.context, runtime.hit(self.context, source=81, target=81))
        self.effect.ObjectID = 701
        self.effect.GetX2Effect = lambda: NS(Class='X2Effect_Regeneration', HealAmount=2)
        self.fixture.history.put(10, runtime.NativeContext('other'), [self.before])
        self.fixture.history.put(11, self.context, [self.after])

    def test_adjacent_enemy_health(self):
        """Reject a shield change alone, changed side, changed cap, dead target or previous removal."""
        read = self.uc['EnemyHealthIncreased']
        self.assertTrue(read(self.before, self.after))
        for target in (enemy(9, shield=2), enemy(10, maximum=11), enemy(10, side='lost'), enemy(0)):
            self.assertFalse(read(self.before, target))
        self.assertFalse(read(None, self.after))
        self.before.bRemovedFromPlay = True
        self.assertFalse(read(self.before, self.after))

    def test_effect_identity_history_and_limits(self):
        """Fail closed without a matching effect, history or permission to expose enemy data."""
        read = self.uc['RecordEnemyRegeneration']
        for obj, key, change in ((self.context, 'InterruptionStatus', 'eInterruptionStatus_Interrupt'),
                                 (self.effect, 'ObjectID', 99),
                                 (self.effect.ApplyEffectParameters.TargetStateObjectRef, 'ObjectID', 9),
                                 (self.effect.ApplyEffectParameters.SourceStateObjectRef, 'ObjectID', 0),
                                 (self.effect, 'GetX2Effect', lambda: NS(Class='Other', HealAmount=2)),
                                 (self.effect, 'GetX2Effect', lambda: NS(Class='X2Effect_Regeneration', HealAmount=0))):
            original = getattr(obj, key)
            setattr(obj, key, change)
            read(self.before, self.after, self.context, 11)
            setattr(obj, key, original)
        read(self.before, self.after, self.context, 12)
        for key in ('bLimitReported', 'bTerminalScoreWritten', 'EnableFullIntel'):
            self.uc[key] = not self.uc[key]
            read(self.before, self.after, self.context, 11)
            self.uc[key] = not self.uc[key]
        self.assertFalse(self.fixture.logs)
        self.assertFalse(self.uc['bDamageLimitReached'])

    def test_verified_tick_and_copy_conflict(self):
        """Check field validation and reject all inconsistent copies of one native tick."""
        row, = self.fixture.drain()
        proof = DAMAGE.regeneration_tick(row)
        self.assertEqual((11, 81, 81, 701, 2, 1), tuple(proof[k] for k in (
            'history', 'unit', 'source', 'tick_effect_id', 'nominal_hp', 'net_gain')))
        for key, bad in (('source', 0), ('tick_effect_id', True), ('nominal_hp', 0), ('tick_class', 'Other'),
                         ('target_alive_after', False), ('target_shield_after', None), ('target_hp_before', 6)):
            self.assertIsNone(DAMAGE.regeneration_tick(row | {key: bad}))
        start = LOG.parse_record(START)
        self.assertFalse(list(DAMAGE.regeneration_ticks([row, dict(row, source=2)], start)))
        self.assertFalse(list(DAMAGE.regeneration_ticks([row], dict(start, full_intel_enabled=False))))
        self.assertFalse(list(DAMAGE.regeneration_ticks([row], dict(start, revision='mission-report-v164'))))
        self.assertEqual(1, len(list(DAMAGE.regeneration_ticks([row, dict(row, seq=7)], start))))

    def test_native_tick_through_zip_with_overlapping_interval(self):
        """Read a real emitted tick twice without counting it as a new gain or an attack."""
        self.uc['Emit']('start', '|history=10|mission=Test|revision=mission-report-v165|full_intel_enabled=True')
        self.uc['Emit']('unit', sample(2, 9).split('decision=1')[1])
        self.fixture.drain()
        self.fixture.drain()
        self.uc['Emit']('unit', sample(4, 10).split('decision=1')[1])
        raw = '\n'.join(self.fixture.logs)
        text, report = cli(raw, raw)
        damage = damage_of(report)
        tick, = damage['enemy_regeneration_ticks']
        interval, = damage['enemy_hp_increases']
        self.assertEqual((1, 1), (tick['net_gain'], interval['net_gain']))
        self.assertNotIn('source', interval)
        self.assertFalse(damage['resolved_target_losses'])
        self.assertEqual(1, text.count('Enemy regeneration tick ('))
        self.assertEqual(0, text.count('Enemy HP increase between samples ('))
        self.assertEqual(tick['seq'], interval['matched_tick_seq'])
        self.assertEqual(interval['final_seq'], tick['sample_seq'])
        self.assertEqual(1, damage['measured_regeneration_hp'])
        self.assertFalse(self.fixture.history.visibility_reads)


class EnemyIntervalTests(unittest.TestCase):
    """Intervals can establish only a net change for the same living enemy."""

    def test_intervals_require_comparable_visibility_samples(self):
        """Neither the species nor the size of the increase proves its source."""
        before, after = [LOG.parse_record(sample(q, hp)) for q, hp in ((2, 2), (4, 4))]
        self.assertEqual(before, DAMAGE.enemy_sample(before))
        for field, value in (('alive', False), ('removed', True), ('template', 'Other'), ('scope', 'friendly'),
                             ('hp', 1), ('max_hp', 11), ('id', 82), ('mind_controlled', True), ('shield', None)):
            self.assertFalse(list(DAMAGE.enemy_increases([before, after | {field: value}])))
        self.assertFalse(list(DAMAGE.enemy_increases([before, dict(before, scope='friendly'), after])))
        only, = DAMAGE.enemy_increases([before, after])
        self.assertEqual((2, 4, 2), (only['earlier_seq'], only['final_seq'], only['net_gain']))

    def test_physical_prefix_and_disputed_backups(self):
        """Do not assemble split logs, or reach across holes, conflicts, and mission boundaries."""
        lines = [START, sample(2, 7), sample(3, 9)]
        for report in (analyze(*lines, sample(2, 8)), analyze(START, lines[1], sample(4, 9)),
                       analyze(START, lines[1], record(3, 'damage_history_gap', 'history=15'), sample(4, 9)),
                       LOG.analyze_logs([('a.log', '\n'.join(lines[:2])), ('b.log', lines[2])])):
            self.assertNotIn('enemy_hp_increases', damage_of(report))
        rows = [LOG.parse_record(line) for line in lines]
        summary = {}
        DAMAGE.attach_enemy_health(rows, summary, 2)
        self.assertEqual({}, summary)
        DAMAGE.attach_enemy_health(rows, summary, 3)
        self.assertIn('source unknown', next(DAMAGE.enemy_health_lines(summary)))
