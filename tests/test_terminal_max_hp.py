"""#564. Verify closing health evidence independently of action damage and mission totals."""

import unittest

from test_mission_damage import DAMAGE, LOG, analyze, damage_of, frame_health, native, record, result, unit
from test_mission_evidence_v101 import cli
from test_pinions_resolution import loss


CREATE = 'Log: X2TacticalGameRuleset_4 CreateChallengeGame: BeginState'
CLOSE = 'Log: X2TacticalGameRuleset_4 EndTacticalGame: BeginState'


def sample(seq, target, hp, maximum):
    """Emit the recorder's living, friendly sample without an individual history."""
    return unit(seq, target, hp) + (f'|max_hp={maximum}|template=Soldier|alive=True'
                                    '|removed=False|mind_controlled=False')


def attack(seq, history, target, before, after):
    """Supply a direct native hit with a measured HP pair, independent of maximum changes."""
    return native(seq, history, target, hp=before-after, status='', health=frame_health(before, after),
                  extra='|source_evidence=visible_at_result|ability=MicroMissiles|direct_result=True').replace(
                      'effect_tick', 'ability').replace('source=0|source_scope=unseen_other',
                                                       'source=77|source_scope=visible_enemy')


def scenario():
    """Model a hit and recovery before two simultaneous losses, one below the new maximum."""
    return [record(1, 'start', 'history=10|mission=Test|revision=mission-report-v125'),
            loss(2, 1, 12, 14, 11), attack(3, 12, 1, 14, 11),
            result(4, 1, 14, (11, 14), ability='GremlinHeal', extra='|target_scope=friendly|damage_group=14:1'),
            sample(5, 1, 14, 14), sample(6, 2, 13, 13), record(7, 'phase', 'phase=decision|history=16'),
            loss(8, 1, 20, 14, 8), loss(9, 2, 20, 13, 9),
            record(10, 'phase', 'phase=finish|history=20|history_drained=20'),
            sample(11, 2, 9, 9), sample(12, 1, 8, 10),
            record(13, 'end', 'outcome=loss|reason=tactical_game_ended|history=20|history_pending=0'
                   '|details_truncated=False|damage_reserve_exhausted=False')]


class TerminalHealthTests(unittest.TestCase):
    """Check each observation boundary, individual comparison and subtotal."""

    def test_finish_can_include_an_unassigned_gain_and_off_map_loss(self):
        """Only a physically continuous same-ruleset ZIP can extend observations into cleanup."""
        lines = [CREATE, scenario()[0], record(2, 'phase', 'history=14|phase=autoplay'), sample(3, 1, 1, 8),
                 CLOSE, record(4, 'impact_delta', 'history=20|target=8|hp_before=10|hp_after=7|x=-1|y=-1|z=-1'),
                 record(5, 'phase', 'phase=finish|history=20|history_drained=20'), sample(6, 1, 2, 8),
                 record(7, 'end', 'outcome=loss|reason=tactical_game_ended|history=20|history_pending=0'
                        '|details_truncated=False|damage_reserve_exhausted=False')]
        for ruleset in ('4', '5'):
            _, report = cli('\n'.join(lines).replace('4 EndTacticalGame', ruleset+' EndTacticalGame'))
            damage = report['sessions'][0]['unattributed_damage']
            if ruleset == '5':
                self.assertFalse(damage.get('unmatched_friendly_gains') or damage.get('impact_links'))
                continue
            gain, = damage['unmatched_friendly_gains']
            self.assertEqual((1, 'finish', None), (gain['net_gain'], gain['phase'], gain['source']))
            hit, = damage['impact_links']
            self.assertTrue(hit['finish_frame'] and hit['off_map'])
            treatment = dict(unit=1, history=19, hp_before=1, hp_after=2)
            self.assertFalse(list(DAMAGE.friendly_increases(report['sessions'][0]['records'], [treatment])))

    def setUp(self):
        """Use real scalar parsing and the same two units in every variation."""
        self.rows = [LOG.parse_record(line) for line in scenario()]
        self.finish = self.rows[9]
        self.drop = dict(unit=1, seq_before=8, seq=8, history=20, history_after=19, history_through=20,
                         hp_before=14, hp_after=8, hp_loss=6)
        self.samples = (self.rows[4], self.rows[7], self.rows[11])

    def test_only_the_same_ruleset_can_close_a_continuous_prefix(self):
        """Recognize the native closing state without carrying evidence across loads."""
        cursor = ('s1', 12, True)
        ruleset, prior = LOG.terminal_boundary(CREATE[5:], None, cursor)
        self.assertIsNone(prior)
        self.assertEqual((None, cursor), LOG.terminal_boundary(CLOSE[5:], ruleset, cursor))
        for message in ('LoadMap: another', CLOSE[5:].replace('_4', '_7')):
            self.assertEqual((None, None), LOG.terminal_boundary(message, ruleset, cursor))
        end = self.rows[-1]
        self.assertTrue(LOG.closes_recording(cursor, end))
        for change in (dict(session='s2'), dict(seq=12), dict(decision=False), dict(event='unit')):
            self.assertFalse(LOG.closes_recording(cursor, end | change))

    def test_one_drained_tactical_end(self):
        """Reject conflicting flags, rewinds, missing clocks and a different mission."""
        self.assertEqual(self.finish, DAMAGE.terminal_finish(self.rows, None))
        for i, change in ((-1, dict(outcome='unknown')), (-1, dict(reason='restart')), (-1, dict(history_pending=False)),
                          (-1, dict(damage_reserve_exhausted=True)), (-1, dict(context_status='invalid')),
                          (9, dict(history_drained=19)), (9, dict(phase='autoplay')), (6, dict(history=9)),
                          (6, dict(phase='finish', history=20, history_drained=20)), (3, dict(history=21))):
            rows = self.rows.copy()
            rows[i] = rows[i] | change
            with self.subTest(change=change):
                self.assertIsNone(DAMAGE.terminal_finish(rows, None))

    def test_index_keeps_separate_units_and_requires_a_fresh_sample(self):
        """A previous loss before a new full-health reading is allowed, an intervening loss is not."""
        read = DAMAGE.terminal_samples
        self.assertEqual(self.samples, read(self.rows, self.finish, {1, 2})[1])
        for conflict in (self.rows[7], self.rows[1], self.rows[11], self.rows[4] | dict(scope='visible_enemy'),
                         self.rows[2] | dict(history=20), self.rows[4] | dict(mind_controlled=True)):
            rows = self.rows[:6] + [conflict] + self.rows[6:]
            self.assertEqual({2}, set(read(rows, self.finish, {1, 2})))

    def test_only_full_prior_health_and_consistent_endpoints(self):
        """A missing maximum, different template or stale health pair cannot explain the final deficit."""
        self.assertEqual(dict(loss_seq=8, earlier_seq=5, final_seq=12, earlier_max_hp=14, final_max_hp=10,
                              max_hp_drop=4, final_deficit=2), DAMAGE.terminal_comparison(self.drop, *self.samples))
        for i, change in ((0, dict(max_hp=15)), (0, dict(hp=12)), (1, dict(dead=True)), (1, dict(hp=9)),
                          (2, dict(max_hp=None)), (2, dict(max_hp=7)), (2, dict(max_hp=14)),
                          (2, dict(removed=True)), (2, dict(template='Other')), (2, dict(alive=1))):
            rows = list(self.samples)
            rows[i] = rows[i] | change
            self.assertIsNone(DAMAGE.terminal_comparison(self.drop, *rows))

    def test_subtotal_has_a_denominator_and_no_invented_attack_measurement(self):
        """An unknown attack pair cannot be presented as a measured zero."""
        row = self.drop | dict(terminal_comparison=DAMAGE.terminal_comparison(self.drop, *self.samples))
        totals = DAMAGE.terminal_totals([row], 2, self.finish, self.rows[-1],
                                        [dict(hp_loss=0, hp_before=None, hp_after=None)])
        self.assertIsNone(totals['observed_attack_hp_loss'])
        self.assertIn('Compared 1/2', DAMAGE.terminal_summary_line(totals))

    def test_attachment_requires_coverage_and_never_relies_on_the_total(self):
        """Leave partial evidence untouched, even with coherent unit samples."""
        damage = dict(coverage=dict(status='partial'), unexplained_hp_drops=[self.drop])
        summary = dict(unattributed_damage=damage)
        DAMAGE.attach_terminal_health(self.rows, summary)
        self.assertNotIn('terminal_comparison', self.drop)
        damage['coverage']['status'] = 'recorded_portion'
        DAMAGE.attach_terminal_health(self.rows, summary)
        self.assertEqual(6, damage['terminal_health']['hp_drop'])


class TerminalReportTests(unittest.TestCase):
    """Exercise physical recording boundaries and exact totals in the normal report."""

    def test_zip_closing_state_duplicate_and_separate_attack(self):
        """An intact backup suffices, even when the first copy is only a prefix."""
        rows = scenario()
        complete = '\n'.join([CREATE, *rows[:7], CLOSE, *rows[7:]])
        text, report = cli('\n'.join(rows[:7]), complete, complete)
        damage = damage_of(report)
        self.assertEqual(13, report['sessions'][0]['observed_hp_loss']['friendly'])
        self.assertEqual(dict(history=20, finish_seq=10, end_seq=13, outcome='loss', compared_units=2,
                              recorded_loss_units=2, hp_drop=10, max_hp_drop=8, final_deficit=2,
                              below_maximum=1, observed_attack_hp_loss=3), damage['terminal_health'])
        self.assertEqual([2, 0], [r['terminal_comparison']['final_deficit'] for r in damage['unexplained_hp_drops']])
        self.assertEqual(2, text.count('Terminal comparison ('))
        self.assertEqual(1, text.count('Compared 2/2'))
        self.assertIn('Separate HP loss from observed attacks=3', text)

    def test_never_splice_fragments_or_continue_across_resets(self):
        """A sorted union of records from different files or attempts does not establish a finish."""
        rows = scenario()
        for middle in ('Log: LoadGame: later', CLOSE.replace('_4', '_5'), CLOSE+'\n'+CLOSE,
                       CLOSE+'\nLog: LoadMap: Next', 'APXREC|v=1|broken'):
            self.assertNotIn('terminal_health', damage_of(analyze(CREATE, *rows[:7], middle, *rows[7:])))
        for tail in ('\n'.join(rows[7:]), '\n'.join(rows[7:]).replace('session=s1', 'session=s2')):
            report = LOG.analyze_logs([('a.log', '\n'.join(rows[:7])), ('b.log', tail)])
            self.assertTrue(all('terminal_health' not in s['unattributed_damage'] for s in report['sessions']))

    def test_conflicts_gaps_and_truncation_withhold_comparison(self):
        """Copies cannot supply contradictory data, even when Python equates 1 and True."""
        rows = scenario()
        for altered in (rows[:-1], rows[:6] + rows[7:], rows + [rows[4].replace('alive=True', 'alive=1')],
                        rows + [rows[11].replace('max_hp=10', 'max_hp=11')],
                        rows[:-1] + [rows[-1].replace('truncated=False', 'truncated=True')],
                        rows[:6] + [record(7, 'patrol_history_gap', 'first=15|last=16')] + rows[7:]):
            self.assertNotIn('terminal_health', damage_of(analyze(*altered)))

    def test_partial_comparison_for_missing_maximum_or_real_final_hit(self):
        """A real closing hit remains a hit. It cannot inherit a different unit's maximum comparison."""
        for n, line in ((6, attack(7, 20, 1, 14, 8)), (11, sample(12, 1, 8, 10).replace('|max_hp=10', ''))):
            rows = scenario()
            rows[n] = line
            damage = damage_of(analyze(*rows))
            total = damage['terminal_health']
            self.assertEqual((1, 2, 4), (total['compared_units'], total['recorded_loss_units'], total['hp_drop']))
            self.assertEqual([2], [r['unit'] for r in damage['unexplained_hp_drops'] if 'terminal_comparison' in r])
            if n == 6:
                self.assertEqual(9, total['observed_attack_hp_loss'])
