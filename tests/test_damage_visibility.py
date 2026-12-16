"""Exercise adjacent visibility through the actual recorder, native joins and CLI."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

import test_recorder_native_damage as native
from test_mission_log import LOG, TOOL


DAMAGE = LOG.DAMAGE


def direct_hit(context, target=2, source=80, hp=3):
    """Provide one native hit with the same action identity and a private damage type."""
    damage = native.hit(context, hp=hp, source=source, target=target, types=('PrivateType',))
    damage.SourceEffect.AbilityInputContext.AbilityTemplateName = context.InputContext.AbilityTemplateName
    return damage


class DamageVisibilityTests(unittest.TestCase):
    """Drive the production UnrealScript methods through the recorder history adapter."""

    def setUp(self):
        """Begin a session with one local observer and a separate action context."""
        self.fx = native.NativeDamageRecorderTests()
        self.fx.setUp()
        self.api, self.history = self.fx.uc, self.fx.history
        self.ctx = native.NativeContext('ability', 80, 2)
        self.history.put(10, native.NativeContext('other'), (native.unit(2, hp=1),))
        self.api['Emit']('start', '|history=10|mission=test|revision=mission-report-v116')

    def commit(self, history=11, damage=None):
        """Commit a lethal action and expose its independent damage and result records."""
        self.history.put(history, self.ctx, (native.unit(2, hp=0, results=[damage or direct_hit(self.ctx)]),))
        rows = self.fx.drain()
        return [row for row in rows if row['event'] in ('damage_result', 'result')]

    def test_only_adjacent_local_history_can_witness_actor(self):
        """Disallow sentinel reads, recording boundaries, stale frames and foreign timelines."""
        actor = self.api['PreviousVisibleActor']
        empty = native.UCArray()
        self.history.visibility[10] = (80,)
        for current, previous in ((11, -1), (12, 10), (10, 9), (11, 11)):
            self.assertEqual(0, actor(self.ctx, current, previous, empty))
        self.assertEqual(0, actor(self.ctx, 11, 10, native.UCArray([native.ref(80)])))
        self.api['RecordedHistory'] = native.History()
        self.assertEqual(0, actor(self.ctx, 11, 10, empty))
        self.api['RecordedHistory'] = self.history
        self.assertEqual([], self.history.visibility_reads)
        self.assertEqual(80, actor(self.ctx, 11, 10, empty))
        self.assertEqual([(7, 10)], self.history.visibility_reads)

    def test_native_action_requires_every_identity(self):
        """Reject conflicting sources, targets, instances, templates and non-ability frames."""
        matches = self.api['MatchesDamageAction']
        self.assertTrue(matches(direct_hit(self.ctx), 2))
        self.assertFalse(matches(direct_hit(self.ctx, source=81), 2))
        self.assertFalse(matches(direct_hit(self.ctx, target=3), 2))
        self.assertFalse(matches(direct_hit(self.ctx, target=3), 3))
        self.assertFalse(matches(direct_hit(native.NativeContext('effect_tick')), 2))
        self.assertFalse(matches(native.hit(self.ctx, source=80), 2))
        for identity in (0, 41):
            self.ctx.InputContext.AbilityRef = native.ref(identity)
            self.assertFalse(matches(direct_hit(self.ctx), 2))

    def test_hidden_source_keeps_all_identifiers_masked(self):
        """Visibility of a different enemy cannot unmask an actor or a custom type."""
        self.history.visibility[10] = (81,)
        damage, result = self.commit()
        self.assertEqual(('masked', 0, 0), (damage['source_evidence'], damage['source'], result['source']))
        self.assertTrue(damage['damage_types_redacted'])
        self.assertFalse({'ability', 'item_id', 'effect_template', 'direct_result'} & damage.keys())
        summary = DAMAGE.summarize_damage([damage, result], [], False, set())
        unknown, = summary['resolved_target_losses']
        self.assertEqual((None, 'masked', 1), (unknown['source'], unknown['source_evidence'], unknown['hp_loss']))

    def test_gap_cannot_reuse_an_old_sighting(self):
        """Even a visibility cache entry for a missing frame is insufficient."""
        self.history.visibility.update({10: (80,), 11: (80,)})
        damage, result = self.commit(history=12)
        self.assertNotIn((7, 11), self.history.visibility_reads)
        self.assertEqual((0, 'unseen_attack'), (damage['source'], result['ability']))
        unknown, = DAMAGE.summarize_damage(self.fx.drain(), [], False, set())['resolved_target_losses']
        self.assertIsNone(unknown['hp_loss'])

    def test_post_result_visibility_wins(self):
        """Current direct evidence takes precedence without a second historical scan."""
        self.history.visibility.update({10: (80,), 11: (80,)})
        damage, result = self.commit()
        self.assertNotIn((7, 10), self.history.visibility_reads)
        observed, = DAMAGE.summarize_damage([result, damage], [], False, set())['observed_attack_damage']
        self.assertEqual(('visible_at_result', 11, 80, result['seq']),
                         (observed['source_evidence'], observed['source_history'], observed['source'], observed['result_seq']))

    def test_visible_action_cannot_name_an_unrelated_effect(self):
        """An original effect from another actor cannot inherit even a current sighting."""
        self.history.visibility.update({10: (80, 81), 11: (80,)})
        damage, result = self.commit(damage=direct_hit(self.ctx, source=81))
        self.assertEqual((0, 80), (damage['source'], result['source']))
        unknown, = DAMAGE.summarize_damage([damage, result], [], False, set())['resolved_target_losses']
        self.assertEqual((None, None), (unknown['source'], unknown['ability']))

    def test_zero_damage_cannot_recover_source(self):
        """A zero-amount entry does not justify revealing a previously seen actor."""
        self.history.visibility[10] = (80,)
        self.history.put(11, self.ctx, (native.unit(2, hp=1, results=[direct_hit(self.ctx, hp=0)]),))
        entry, = [r for r in self.fx.drain() if r['event'] == 'damage_result']
        self.assertEqual((0, 'masked'), (entry['source'], entry['source_evidence']))

    def test_interruption_cannot_recover_source(self):
        """An interrupt is not a resolved action even with an otherwise matching hit."""
        self.ctx.InterruptionStatus = self.api['eInterruptionStatus_Interrupt']
        self.history.visibility[10] = (80,)
        damage, = self.commit()
        self.assertEqual('masked', damage['source_evidence'])
        self.assertFalse(self.api['MatchesDamageAction'](direct_hit(self.ctx), 2))
        self.assertNotIn((7, 10), self.history.visibility_reads)

    def test_multitarget_does_not_expose_other_targets(self):
        """Only native affected friendly targets can join and share the prior lookup."""
        ctx = native.NativeContext('ability', 80, 90, (2, 3, 91))
        self.history.visibility[10] = (80, 90, 91)
        self.history.put(10, native.NativeContext('other'), (native.unit(2, hp=1), native.unit(3, hp=3)))
        self.history.put(11, ctx, tuple(native.unit(i, hp=0, results=[direct_hit(ctx, i)]) for i in (2, 3)))
        rows = self.fx.drain()
        self.assertEqual(1, self.history.visibility_reads.count((7, 10)))
        self.assertEqual([0, 2, 3], [r['target'] for r in rows if r['event'].startswith('result')])
        observed = DAMAGE.summarize_damage(rows, [], False, set())['observed_attack_damage']
        self.assertEqual([(2, 1, None), (3, 3, None)], [(h['unit'], h['hp_loss'], h['chance']) for h in observed])

    def test_multiple_hits_never_repeat_frame_loss(self):
        """Several native slots can share an action without claiming the same net change."""
        self.history.visibility[10] = (80,)
        self.history.put(11, self.ctx, (native.unit(2, hp=0, results=[direct_hit(self.ctx), direct_hit(self.ctx)]),))
        summary = DAMAGE.summarize_damage(self.fx.drain(), [], False, set())
        observed = summary['observed_attack_damage']
        self.assertEqual(['11:2:0', '11:2:1'], [row['damage_key'] for row in observed])
        self.assertEqual([None, None], [row['hp_loss'] for row in observed])
        self.assertIn('HP loss=?', DAMAGE.attack_summary_line(observed[0]))

    def test_last_observer_to_archive_and_cli(self):
        """Count a three-point hit on one remaining HP once across both records and snapshots."""
        self.history.visibility[10] = (80,)
        self.api['Emit']('unit', '|scope=friendly|id=2|history=10|hp=1')
        damage, result = self.commit()
        self.assertEqual(('visible_before', 80, 'FrameAttack'), (damage['source_evidence'], damage['source'], damage['ability']))
        self.assertEqual((0, 'unseen_attack'), (result['source'], result['ability']))
        self.assertTrue(damage['damage_types_redacted'])
        self.assertFalse({'item_id', 'ability_id', 'effect_template'} & damage.keys())
        self.api['Emit']('unit', '|scope=friendly|id=2|history=11|hp=0')
        self.api['Emit']('end', '|history=11|outcome=loss|history_pending=0')
        with tempfile.TemporaryDirectory() as folder:
            bundle, output = Path(folder, 'case.zip'), Path(folder, 'report.json')
            with zipfile.ZipFile(bundle, 'w') as archive:
                archive.writestr('Logs/Launch.log', '\n'.join(self.fx.logs))
            cli = subprocess.run([sys.executable, str(TOOL), str(bundle), '--json', str(output)],
                                 check=True, text=True, capture_output=True)
            data = json.loads(output.read_text())['sessions'][0]['unattributed_damage']
        observed, = data['observed_attack_damage']
        self.assertEqual((80, 10, 3, 1, 80), tuple(observed[k] for k in (
            'source', 'source_history', 'native_hp_damage', 'hp_loss', 'chance')))
        self.assertEqual(([], []), (data['resolved_target_losses'], data['unexplained_hp_drops']))
        for part in ('evidence=visible_before@10', 'native HP damage=3', 'HP 1->0, HP loss=1'):
            self.assertIn(part, cli.stdout)


class AttackEvidenceTests(unittest.TestCase):
    """Test reconciliation separately from history visibility and raw row formatting."""

    def setUp(self):
        """Create a matched before-only observation and its separately masked result."""
        self.row = dict(seq=1, event='damage_result', history=11, target=2, target_scope='friendly',
                        damage_context='ability', damage_key='11:2:0', damage_group='11:2', result_index=0,
                        source_scope='visible_enemy', source=80, ability='Action', direct_result=True,
                        source_evidence='visible_before', native_hp_damage=3, native_shield_absorbed=0,
                        health_delta_scope='frame', target_hp_before=1, target_hp_after=0)
        self.result = dict(seq=2, event='result', history=11, target=2, target_scope='friendly',
                           damage_group='11:2', source_scope='unseen_other', source=0, ability='unseen_attack',
                           hit='eHit_Crit', chance=15, target_hp_before=1, target_hp_after=0)

    def test_exact_group_and_duplicate_results(self):
        """Discard unrelated records and do not invent a unique hit chance for conflicting rolls."""
        rows = [self.result, self.result | dict(seq=4), self.result | dict(seq=5, damage_group='11:3')]
        self.assertEqual([self.result], DAMAGE.attack_result_evidence(rows, '11:2'))
        rows.append(self.result | dict(seq=6, chance=17))
        hit = DAMAGE.native_loss(self.row, None)
        self.assertTrue(DAMAGE.attach_attack_evidence(hit, self.row, DAMAGE.attack_result_evidence(rows, '11:2'), False))
        self.assertNotIn('result_seq', hit)
        self.assertNotIn('chance', hit)

    def test_contradictory_evidence_cannot_certify_source(self):
        """Downgrade inconsistent clocks, action identities and missing native proof."""
        for overrides, gap, result in (
                ({}, True, self.result), ({'direct_result': False}, False, self.result),
                ({'source_scope': 'friendly'}, False, self.result),
                ({}, False, self.result | dict(source=99, source_scope='visible_enemy', ability='Other')),
                ({'source_evidence': 'visible_at_result'}, False, self.result)):
            row = self.row | overrides
            hit = DAMAGE.native_loss(row, None)
            self.assertFalse(DAMAGE.attach_attack_evidence(hit, row, [result], gap))
            self.assertEqual((None, None, 'unverified'), (hit['source'], hit['ability'], hit['source_evidence']))
            self.assertTrue(hit['reasons'])

    def test_disagreeing_copies_cannot_restore_an_actor(self):
        """A duplicated key with incompatible proofs is excluded independently of order."""
        other = self.row | dict(seq=3, source_evidence='visible_at_result')
        for rows in ([self.row, other, self.result], [other, self.result, self.row]):
            report = DAMAGE.summarize_damage(rows, [], False, set())
            self.assertNotIn('observed_attack_damage', report)
            self.assertIn('invalid_native_damage', report['coverage']['reasons'])

    def test_old_hidden_row_is_not_filled_by_a_visible_result(self):
        """Pre-v85 traces have no verified direct link, even when their clocks agree."""
        old = self.row | dict(source=0, source_scope='unseen_other')
        for key in ('ability', 'source_evidence', 'direct_result'):
            old.pop(key)
        result = self.result | dict(source=80, source_scope='visible_enemy', ability='Action')
        report = DAMAGE.summarize_damage([old, result], [], False, set())
        unknown, = report['resolved_target_losses']
        self.assertEqual((None, ['masked_source'], 1), (unknown['source'], unknown['reasons'], unknown['hp_loss']))
        self.assertNotIn('source_evidence', unknown)
        self.assertNotIn('observed_attack_damage', report)

    def test_friendly_hit_does_not_depend_on_enemy_sight(self):
        """An observed friendly action is distinct from either enemy visibility clock."""
        row = self.row | dict(source_evidence='friendly', source_scope='friendly', source=2)
        result = self.result | dict(source=2, source_scope='friendly', ability='Action')
        report = DAMAGE.summarize_damage([row, result, row | dict(seq=3)], [], False, set())
        observed, = report['observed_attack_damage']
        self.assertEqual(('friendly', 11, 1), (observed['source_evidence'], observed['source_history'], observed['hp_loss']))

    def test_native_proof_without_result_does_not_invent_a_roll(self):
        """A recording limit can keep a native hit but omit its result and hit chance."""
        observed, = DAMAGE.summarize_damage([self.row], [], True, set())['observed_attack_damage']
        self.assertNotIn('chance', observed)
        summary = DAMAGE.attack_summary_line(observed)
        self.assertNotIn('result seq', summary)
        self.assertIn('evidence=visible_before@10', summary)
