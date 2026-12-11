"""Verify mission damage evidence using public-shaped synthetic records."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_mission_log import LOG, TOOL, record


DAMAGE = LOG.DAMAGE


def unit(seq, unit_id, hp, history=None, shield=0, poisoned=False, scope='friendly'):
    """Emit a synthetic unit snapshot with an optional explicit native clock."""
    fields = f'id={unit_id}|scope={scope}|hp={hp}|shield={shield}|poisoned={str(poisoned).lower()}'
    if history is not None:
        fields += f'|history={history}'
    return record(seq, 'unit', fields)


def result(seq, unit_id, history, hp, shield=(0, 0), event='result', source=30,
           ability='StandardShot', hit='eHit_Success', extra=''):
    """Emit a resolved-timing candidate using recorder field names."""
    fields = (f'target={unit_id}|source={source}|ability={ability}|hit={hit}|turn=2'
              f'|target_hp_before={hp[0]}|target_hp_after={hp[1]}'
              f'|target_shield_before={shield[0]}|target_shield_after={shield[1]}')
    if history is not None:
        fields += f'|history={history}'
    return record(seq, event, fields + extra)


def analyze(*lines):
    """Run the regular log parser and analysis pipeline with one synthetic session."""
    return LOG.analyze_logs([('Launch.log', '\n'.join(lines))])


def damage_of(report):
    """Extract the damage evidence from the first recorded session."""
    return report['sessions'][0]['unattributed_damage']


def native(seq, history=11, target=1, slot=0, hp=1, shield=0, health='', status='Poisoned', extra=''):
    """Emit one independently keyed friendly native result with a hidden original source."""
    fields = (f'target={target}|target_scope=friendly|history={history}|damage_context=effect_tick'
              f'|damage_group={history}:{target}|damage_key={history}:{target}:{slot}|result_index={slot}'
              f'|native_hp_damage={hp}|native_shield_absorbed={shield}|source=0|source_scope=unseen_other|turn=2')
    if status:
        fields += f'|tick_status={status}|tick_effect_id=71'
    return record(seq, 'damage_result', fields + health + extra)


def frame_health(before, after, shield=(0, 0)):
    """Supply the recorder's independently observed adjacent frame values."""
    return (f'|health_delta_scope=frame|target_hp_before={before}|target_hp_after={after}'
            f'|target_shield_before={shield[0]}|target_shield_after={shield[1]}')


def blast(seq, history=11, slot=0, hp=3, health='', link='object_ref', extra=''):
    """Emit one keyed area-damage hit with independent environmental evidence."""
    line = native(seq, history=history, slot=slot, hp=hp, status='', health=health,
                  extra=f'|environment_link={link}' + extra)
    return line.replace('damage_context=effect_tick', 'damage_context=area_damage')


def bleedout(seq, history=12, effect=73):
    """Emit the stock terminal status evidence with a distinct native frame."""
    return record(seq, 'bleedout_death', f'target=1|target_scope=friendly|history={history}|damage_group={history}:1'
                  f'|bleedout_effect_id={effect}|target_hp_before=1|target_hp_after=0'
                  '|target_alive_after=False|target_bleeding_out_after=False')


class EnvironmentDamageTests(unittest.TestCase):
    """Verify distinct blast, hidden initiator, and terminal bleedout evidence."""

    def test_environment_loss_exposes_the_object_and_hides_an_unseen_initiator(self):
        """An exact, public blast source can coexist with a masked initiator."""
        line = blast(1, extra='|environment_event=31|environment_object=41|environment_object_name=Car'
                             '|environment_cause_scope=unseen_other|environment_cause=99')
        hit = DAMAGE.environmental_loss(LOG.parse_record(line))
        self.assertEqual((31, 41, None, ['masked_environment_initiator']),
                         (hit['environment_event'], hit['environment_object'], hit['environment_cause'], hit['reasons']))
        public = LOG.parse_record(line.replace('environment_cause_scope=unseen_other', 'environment_cause_scope=friendly'))
        self.assertEqual(99, DAMAGE.environmental_loss(public)['environment_cause'])
        bad = public | {'environment_event': 0}
        self.assertIsNone(DAMAGE.environmental_loss(bad)['environment_object'])
        hidden = public | {'environment_link': 'hidden_object'}
        self.assertIsNone(DAMAGE.environmental_loss(hidden)['environment_cause'])

    def test_ambiguous_environment_does_not_inherit_the_object_from_another_hit(self):
        """Competing objects and mutually conflicting key copies remain explicit."""
        report = analyze(record(1, 'start', 'history=10'), unit(2, 1, 6, 10),
                         blast(3, slot=0, hp=1, link='event_ref', extra='|environment_object=41|environment_event=31'),
                         blast(4, slot=1, hp=1, link='ambiguous'),
                         blast(5, slot=2, hp=1, link='event_ref', extra='|environment_object=42|environment_event=32'),
                         blast(6, slot=2, hp=1, link='event_ref', extra='|environment_object=43|environment_event=32'),
                         record(7, 'end', 'outcome=win|history=11'))
        damage = damage_of(report)
        known, ambiguous = damage['environmental_damage']
        self.assertEqual((41, None), (known['environment_object'], ambiguous['environment_object']))
        self.assertEqual(['environment_explosion'], ambiguous['hypotheses'])
        self.assertIn('invalid_native_damage', damage['coverage']['reasons'])
        self.assertIn('unidentified environmental source=1', LOG.human_summary(report))
        self.assertIn('possible explosion of an object', LOG.human_summary(report))

    def test_bleedout_join_requires_terminal_friendly_evidence_and_deduplicates(self):
        """Copies of the same expiry merge, while contradictory evidence cannot certify death."""
        rows = [LOG.parse_record(line) for line in (bleedout(1), bleedout(2),
                bleedout(3, history=13).replace('target_alive_after=False', 'target_alive_after=True'),
                bleedout(4, history=14), bleedout(5, history=14, effect=74))]
        results = {1: []}
        deaths, conflict = DAMAGE.bleedout_deaths(rows, {}, {}, results)
        self.assertTrue(conflict)
        self.assertEqual(['12:1'], [row['damage_group'] for row in deaths])
        self.assertEqual(deaths, results[1])
        self.assertEqual(([], True), DAMAGE.bleedout_deaths(rows[:1], {(1, 12): {}}, {}, {1: []}))
        gap = LOG.parse_record(record(6, 'patrol_history_gap', 'first=11|last=11'))
        self.assertEqual({12}, DAMAGE.history_after_gap([gap]))
        self.assertEqual(([], True), DAMAGE.bleedout_deaths(rows[:1] + [gap], {}, {}, {1: []}))

    def test_report_lists_blast_once_and_does_not_assign_later_death_to_the_car(self):
        """Run the supported CLI with native events, ability evidence and HP snapshots."""
        lines = (record(1, 'start', 'mission=TerrorBar|history=10'), unit(2, 1, 4, 10),
                 blast(3, health=frame_health(4, 1), extra='|environment_object=41|environment_event=31'
                       '|environment_object_name=Car|environment_cause_scope=friendly|environment_cause=7'),
                 result(4, 1, 11, (4, 1), source=0, ability='unseen_attack', extra='|damage_group=11:1'),
                 unit(5, 1, 1, 11), bleedout(6), unit(7, 1, 0, 12),
                 record(8, 'end', 'outcome=win|history=12'))
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / 'Launch.log'
            parsed = Path(temporary) / 'mission.json'
            log.write_text('\n'.join(lines), encoding='utf-8')
            cli = subprocess.run([sys.executable, str(TOOL), str(log), '--json', str(parsed)],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(0, cli.returncode, cli.stderr)
            report = json.loads(parsed.read_text(encoding='utf-8'))
        damage = damage_of(report)
        self.assertFalse(damage['unexplained_hp_drops'])
        self.assertFalse(damage['resolved_target_losses'])
        wound, = damage['environmental_damage']
        death, = damage['bleedout_deaths']
        self.assertEqual(('11:1:0', 3), (wound['damage_key'], wound['hp_loss']))
        self.assertEqual(('12:1', 1), (death['damage_group'], death['hp_loss']))
        text = LOG.human_summary(report)
        self.assertEqual(1, text.count('Environmental damage ('))
        self.assertIn('object=41, object name=Car, initiator=7', text)
        self.assertIn('Bleedout death (unit=1, history=12', text)


class PeriodicDamageTests(unittest.TestCase):
    """Exercise native proof, independent hit keys and older report compatibility."""

    def test_tick_deduplicates_result_and_late_drain_after_unit_snapshot(self):
        """A visible HP change, tick, and legacy result describe one loss after cloud exit."""
        lines = (record(1, 'start', 'history=10'), unit(2, 1, 6, 10, poisoned=True),
                 unit(3, 1, 5, 11, poisoned=True), native(4, health=frame_health(6, 5)),
                 result(5, 1, 11, (6, 5), source=0, ability='unseen_attack', extra='|damage_group=11:1'),
                 record(6, 'end', 'outcome=win|history=11|history_pending=0'))
        report = analyze(*lines)
        damage = damage_of(report)
        hit, = damage['periodic_damage']
        self.assertEqual(('11:1:0', 71, 1, None, ['masked_source']), (
            hit['damage_key'], hit['tick_effect_id'], hit['hp_loss'], hit['source'], hit['reasons']))
        self.assertFalse(damage['unexplained_hp_drops'])
        self.assertFalse(damage['resolved_target_losses'])
        self.assertEqual('recorded_portion', damage['coverage']['status'])
        self.assertIn('periodic with unidentified original source=1', LOG.human_summary(report))
        self.assertIn('status=Poisoned', LOG.human_summary(report))

    def test_valid_native_proof_stays_local_to_one_result_and_target(self):
        """Multiple results in the same frame preserve uncertain causality and native amounts."""
        known = native(3, slot=1, hp=1)
        unresolved = native(4, slot=2, hp=2, shield=1, status='')
        report = analyze(record(1, 'start', 'history=10'), unit(2, 1, 8, 10), known, unresolved,
                         native(5, target=2, status=''),
                         result(6, 1, 11, (8, 5), (1, 0), extra='|damage_group=11:1'),
                         unit(7, 1, 5, 11), record(8, 'end', 'outcome=win|history=11'))
        damage = damage_of(report)
        self.assertEqual(['11:1:1'], [row['damage_key'] for row in damage['periodic_damage']])
        self.assertEqual(['11:1:2', '11:2:0'], [row['damage_key'] for row in damage['resolved_target_losses']])
        self.assertEqual([None, None], [row['hp_loss'] for row in damage['resolved_target_losses']])
        hit = damage['resolved_target_losses'][0]
        self.assertEqual((2, 1, ['masked_source', 'unverified_effect_tick']), (
            hit['native_hp_damage'], hit['native_shield_absorbed'], hit['reasons']))
        self.assertFalse(damage['unexplained_hp_drops'])
        self.assertEqual('native HP damage=2, native shield absorption=1', DAMAGE.native_amounts(hit))

    def test_exact_native_key_dedup_and_conflict_preserve_gaps(self):
        """Copies sharing an index collapse, and contradictory records cannot prove a source."""
        rows = [LOG.parse_record(line) for line in (native(1), native(2), native(3, slot=1),
                native(4, slot=1, hp=2), native(5, slot=2).replace('damage_group=11:1', 'damage_group=11:2'))]
        groups, conflicts, invalid = DAMAGE.native_damage_frames(rows)
        self.assertEqual({'11:1:0': rows[0]}, groups[1, 11])
        self.assertEqual({(1, 11)}, conflicts)
        self.assertEqual(2, invalid)
        analyzed = DAMAGE.summarize_damage(rows, 0, False, ())
        self.assertEqual(['11:1:0'], [row['damage_key'] for row in analyzed['periodic_damage']])
        self.assertIn('invalid_native_damage', analyzed['coverage']['reasons'])

    def test_periodic_proof_requires_positive_id_and_visible_custom_status(self):
        """Reject copied status evidence in other contexts and privacy-incompatible labels."""
        hit = LOG.parse_record(native(1))
        self.assertTrue(DAMAGE.has_periodic_proof(hit))
        for field, value in (('tick_effect_id', 0), ('tick_effect_id', True), ('tick_status', 'Private'),
                             ('damage_context', 'ability'), ('tick_status', None)):
            self.assertFalse(DAMAGE.has_periodic_proof(hit | {field: value}))
        custom = hit | {'source_scope': 'visible_enemy', 'source': 90, 'tick_status': 'Custom'}
        self.assertTrue(DAMAGE.has_periodic_proof(custom))
        self.assertEqual(90, DAMAGE.native_loss(custom, None)['source'])
        self.assertIsNone(DAMAGE.native_loss(hit | {'source': 90, 'ability': 'Private'}, None)['ability'])

    def test_transition_uses_exact_group_and_preserves_native_shield_only_change(self):
        """Measured shield-only delta is paired once and an unrelated legacy row cannot override it."""
        unrelated = LOG.parse_record(result(1, 1, 11, (9, 3), extra='|damage_group=11:2'))
        shield = LOG.parse_record(native(2, hp=0, shield=2, health=frame_health(7, 7, (2, 0))))
        transition, conflicting = DAMAGE.native_frame_transition([unrelated], [shield], 1, 11)
        self.assertEqual((0, 2, False), (transition['hp_loss'], transition['shield_loss'], conflicting))
        exact = unrelated | {'damage_group': '11:1'}
        self.assertEqual((None, True), DAMAGE.native_frame_transition([exact], [shield], 1, 11))

    def test_missing_history_and_limit_keep_unmatched_loss_visible(self):
        """A truncated native group cannot establish the remaining HP loss or a precise net per hit."""
        report = analyze(record(1, 'start', 'history=10'), unit(2, 1, 6, 10),
                         record(3, 'phase', 'history=11|turn=2'),
                         native(4, history=12),
                         result(5, 1, 12, (6, 2), extra='|damage_group=12:1'),
                         record(6, 'damage_history_gap', 'history=12|target=1|reason=entry_budget'),
                         record(7, 'limit'), unit(8, 1, 2, 12),
                         record(9, 'end', 'outcome=win|history=12'))
        damage = damage_of(report)
        self.assertIsNone(damage['periodic_damage'][0]['hp_loss'])
        self.assertFalse(damage['unexplained_hp_drops'])
        coverage = damage['coverage']
        self.assertTrue({'damage_history_gaps', 'record_limit', 'unmatched_frame_loss'}
                        <= set(coverage['reasons']))
        frame, = coverage['unmatched_damage_frames']
        self.assertEqual((4, 1), (frame['frame_hp_loss'], frame['recorded_hp_damage']))
        self.assertIn('Unresolved net frame change', LOG.human_summary(report))

    def test_unreadable_previous_frame_keeps_hp_interval_as_overlapping_evidence(self):
        """The carried legacy health pair is not an adjacent measurement after a history gap."""
        report = analyze(record(1, 'start', 'history=10'), unit(2, 1, 6, 10),
                         record(3, 'patrol_history_gap', 'first=11|last=11'), native(4, history=12),
                         result(5, 1, 12, (6, 5), extra='|damage_group=12:1'),
                         unit(6, 1, 5, 12), record(7, 'end', 'outcome=win|history=12'))
        damage = damage_of(report)
        self.assertIsNone(damage['periodic_damage'][0]['hp_loss'])
        interval, = damage['unexplained_hp_drops']
        self.assertEqual(1, interval['overlapping_native_results'])
        self.assertIn('history_gaps', damage['coverage']['reasons'])
        self.assertIn('interval may include 1 recorded native hit', LOG.human_summary(report))

    def test_hidden_psi_bomb_and_unrelated_poison_keep_distinct_report_entries(self):
        """The real CLI keeps unidentified delayed attacks and recognized status ticks separate."""
        psi = native(5, history=14, status='', health=frame_health(5, 2), hp=3)
        psi = psi.replace('damage_context=effect_tick', 'damage_context=ability')
        lines = (record(1, 'start', 'history=10'), unit(2, 1, 6, 10),
                 native(3, health=frame_health(6, 5)),
                 result(4, 1, 11, (6, 5), source=0, ability='unseen_attack', extra='|damage_group=11:1'),
                 psi, unit(6, 1, 2, 14), record(7, 'end', 'outcome=win|history=14'))
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / 'Launch.log'
            parsed = Path(temporary) / 'mission.json'
            log.write_text('\n'.join(lines), encoding='utf-8')
            cli = subprocess.run([sys.executable, str(TOOL), str(log), '--json', str(parsed)],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(0, cli.returncode, cli.stderr)
            damage = damage_of(json.loads(parsed.read_text(encoding='utf-8')))
        self.assertEqual(['11:1:0'], [row['damage_key'] for row in damage['periodic_damage']])
        self.assertEqual(['14:1:0'], [row['damage_key'] for row in damage['resolved_target_losses']])
        self.assertFalse(damage['unexplained_hp_drops'])


class MissionDamageTests(unittest.TestCase):
    """Exercise the two evidence levels, recorder timing and privacy guarantees."""

    def test_numeric_fields_do_not_treat_missing_values_or_flags_as_health(self):
        """Zero is observed, while booleans, absent values and non-finite floats are unmeasured."""
        self.assertEqual(0, DAMAGE.index(0))
        for value in (True, -1, None, '20', 20.0):
            self.assertIsNone(DAMAGE.index(value))
        self.assertEqual((7.0, 0), DAMAGE.health_pair(7.0, 0))
        for value in (None, '', False, float('inf'), float('nan')):
            self.assertIsNone(DAMAGE.health_pair(value, 0))

    def test_live_clock_separates_native_results_from_snapshot_anchors(self):
        """A historical result never acts as a live-clock ceiling for a previous sample."""
        self.assertEqual(20, DAMAGE.live_history({'event': 'phase', 'history': 20}))
        self.assertIsNone(DAMAGE.live_history({'event': 'result', 'history': 21}))
        self.assertEqual(26, DAMAGE.live_history({'event': 'end', 'history': 22, 'history_pending': 4}))
        self.assertIsNone(DAMAGE.live_history({'event': 'end', 'history': 22}))
        rows = [LOG.parse_record(line) for line in (
            record(1, 'phase', 'history=27|history_drained=12|turn=3'),
            unit(2, 1, 3), result(3, 1, 15, (5, 3)),
            record(4, 'phase', 'history=30|turn=4'),
        )]
        sample = DAMAGE.friendly_snapshots(rows, {1})[1][0]
        self.assertEqual((27, 30, 3), (sample['lower'], sample['upper'], sample['turn']))

    def test_resolved_multitarget_deduplicates_primary_result_and_keeps_each_friendly_target(self):
        """A late primary/secondary pair is one loss per friendly unit, with no redacted guess."""
        report = analyze(
            record(1, 'start', 'history=9'),
            unit(2, 1, 6, 9), unit(3, 2, 5, 9, shield=3),
            unit(4, 30, 8, 9, scope='visible_enemy'),
            record(5, 'phase', 'history=12|history_drained=9|turn=2'),
            unit(6, 1, 4), unit(7, 2, 5, shield=1),
            result(8, 1, 11, (6, 4), source=0, ability='unseen_attack'),
            result(9, 1, 11, (6, 4), event='result_target', source=0, ability='unseen_attack', hit=0),
            result(10, 2, 11, (5, 5), (3, 1), event='result_target', source=0, ability='unseen_attack', hit=0),
            result(11, 30, 11, (8, 4), event='result_target', source=0, ability='unseen_attack', hit=0),
            record(12, 'end', 'outcome=win|history=13|history_pending=0'),
        )
        damage = damage_of(report)
        hits = damage['resolved_target_losses']
        self.assertEqual([(1, 11, 2, 0), (2, 11, 0, 2)],
                         [(h['unit'], h['history'], h['hp_loss'], h['shield_loss']) for h in hits])
        self.assertEqual(['masked_source'], hits[0]['reasons'])
        self.assertFalse(damage['unexplained_hp_drops'])
        text = LOG.human_summary(report)
        self.assertIn('resolved target losses=2, unexplained HP drops=0', text)
        self.assertIn('HP 5->5, shield 3->1', text)
        self.assertNotIn('source=30', text)

    def test_resolution_filters_interrupted_and_unowned_results(self):
        """Only a completed frame with a friendly target can establish the recorded loss."""
        rows = [LOG.parse_record(line) for line in (
            result(1, 1, 12, (6, 4), source=0, ability='unseen_attack',
                   extra='|interruption=eInterruptionStatus_Interrupt'),
            result(2, 2, 12, (6, 4), source=0, ability='unseen_attack'),
            result(3, 1, 13, (6, 4), source=31, ability=''),
            result(4, 1, 14, (4, 2), source=0, ability='PsiBombStage2'),
            result(5, 2, 15, (4, 2), source=0, ability='PsiBombStage2', extra='|target_scope=friendly'),
        )]
        grouped = DAMAGE.resolved_targets(rows, {1})
        self.assertEqual({(1, 13, None), (1, 14, None), (2, 15, None)}, set(grouped))
        self.assertEqual(['missing_activation'], DAMAGE.target_result(grouped[1, 13, None], 1, 13)['reasons'])
        self.assertEqual(['missing_source'], DAMAGE.target_result(grouped[1, 14, None], 1, 14)['reasons'])

    def test_masked_miss_and_removed_shield_do_not_report_damage(self):
        """A masked attack with stable HP and no landed shield hit gives no positive evidence."""
        report = analyze(
            record(1, 'start', 'history=9'), unit(2, 1, 6, 9, shield=2),
            result(3, 1, 11, (6, 6), (2, 0), source=0, ability='unseen_attack', hit='eHit_Miss'),
            unit(4, 1, 6, 12), result(5, 1, 13, (6, 6), source=0, ability='unseen_attack', hit=0),
            record(6, 'end', 'outcome=win|history=15|history_pending=0'),
        )
        damage = damage_of(report)
        self.assertEqual([], damage['resolved_target_losses'])
        self.assertEqual([], damage['unexplained_hp_drops'])
        self.assertIn('No damage with unidentified source was observed in the recorded portion', LOG.human_summary(report))

    def test_poison_drop_is_hypothesis_and_old_or_later_hp_pairs_do_not_explain_it(self):
        """An exact pair alone cannot borrow a result from outside the snapshot history interval."""
        report = analyze(
            record(1, 'start', 'history=8'), unit(2, 1, 5, 10, poisoned=True),
            unit(3, 1, 4, 20, poisoned=False),
            result(4, 1, 10, (5, 4)), result(5, 1, 21, (5, 4)),
            record(6, 'end', 'outcome=win|history=22|history_pending=0'),
        )
        damage = damage_of(report)
        self.assertFalse(damage['resolved_target_losses'])
        [item] = damage['unexplained_hp_drops']
        self.assertEqual((1, 10, 20, 1), (item['unit'], item['history_after'], item['history_through'], item['hp_loss']))
        self.assertEqual(['poison'], item['hypotheses'])
        self.assertIn('possible poisoning', LOG.human_summary(report))

    def test_late_results_explain_single_and_chained_hp_drops_when_clock_supports_them(self):
        """Combined hits match the net sample and even a later decision may drain the exact frame."""
        separate_decision = result(7, 2, 25, (4, 2)).replace('decision=1', 'decision=2')
        report = analyze(
            record(1, 'start', 'history=10'), unit(2, 1, 8, 12), unit(3, 2, 4, 12),
            unit(4, 1, 4, 23),
            result(5, 1, 15, (8, 7)), result(6, 1, 19, (7, 4)),
            separate_decision, unit(8, 2, 2, 25),
            record(9, 'end', 'outcome=win|history=29|history_pending=0'),
        )
        self.assertFalse(damage_of(report)['unexplained_hp_drops'])
        records = [LOG.parse_record(row) for row in (
            record(1, 'start', 'history=5'), unit(2, 2, 4, 16), unit(3, 2, 2, 25),
            separate_decision, record(8, 'end', 'outcome=win|history=27|history_pending=0'),
        )]
        samples = DAMAGE.friendly_snapshots(records, {2})[2]
        transition = DAMAGE.target_result([records[3]], 2, 25)
        used = set()
        self.assertTrue(DAMAGE.explain_hp_change(*samples, [transition], None, used))
        self.assertEqual({7}, used)
        self.assertFalse(DAMAGE.explain_hp_change(*samples, [transition], None, used))

    def test_partially_explained_drop_remains_an_interval_even_with_a_resolved_loss(self):
        """An unmatched portion of net HP loss cannot certify a separate damage event."""
        report = analyze(
            record(1, 'start', 'history=10'), unit(2, 1, 8, 12),
            unit(3, 1, 4, 23), result(4, 1, 19, (7, 4), source=0, ability='unseen_attack'),
        )
        damage = damage_of(report)
        self.assertEqual(3, damage['resolved_target_losses'][0]['hp_loss'])
        self.assertEqual((8, 4), tuple(damage['unexplained_hp_drops'][0][k] for k in ('hp_before', 'hp_after')))
        self.assertIn('missing_end', damage['coverage']['reasons'])

    def test_early_hit_cannot_explain_a_drop_after_recorded_healing(self):
        """All known transitions through the sample count, even when printed after it."""
        for has_second_hit in (False, True):
            with self.subTest(has_second_hit=has_second_hit):
                lines = [record(1, 'start', 'history=10'), unit(2, 1, 8, 12),
                         unit(3, 1, 6, 20), result(4, 1, 15, (8, 6)),
                         result(5, 1, 16, (6, 8), ability='MedikitHeal')]
                if has_second_hit:
                    lines.append(result(6, 1, 18, (8, 6)))
                lines.append(record(len(lines) + 1, 'end', 'outcome=win|history=21|history_pending=0'))
                damage = damage_of(analyze(*lines))
                self.assertEqual([], damage['resolved_target_losses'])
                self.assertEqual([] if has_second_hit else [2],
                                 [drop['hp_loss'] for drop in damage['unexplained_hp_drops']])

    def test_possible_post_snapshot_heal_does_not_invalidate_a_confirmed_match(self):
        """A later possible change cannot replace the last known state at an undated sample."""
        damage = damage_of(analyze(
            record(1, 'start', 'history=10'), unit(2, 1, 8, 12),
            record(3, 'phase', 'history=16'), unit(4, 1, 6),
            result(5, 1, 15, (8, 6)), result(6, 1, 19, (6, 8), ability='MedikitHeal'),
            record(7, 'end', 'outcome=win|history=21|history_pending=0'),
        ))
        self.assertEqual([], damage['unexplained_hp_drops'])

    def test_incomplete_result_keeps_measured_loss_without_guessing_the_frame(self):
        """An undated loss is recorded, but cannot resolve a sample's chronology."""
        damage = damage_of(analyze(
            record(1, 'start', 'history=10'), unit(2, 1, 5, 12),
            result(3, 1, None, (5, 4), source=0, ability='unseen_attack'),
            unit(4, 1, 4, 20), record(5, 'end', 'outcome=win|history=21|history_pending=0'),
        ))
        self.assertIsNone(damage['resolved_target_losses'][0]['history'])
        self.assertEqual(4, damage['unexplained_hp_drops'][0]['hp_after'])
        self.assertEqual(['incomplete_target_results'], damage['coverage']['reasons'])

    def test_conflicting_measurements_or_duplicate_records_cannot_certify_loss(self):
        """Conflicts stay explicit while unrelated, well-formed observations are preserved."""
        report = analyze(
            record(1, 'start', 'history=10'), unit(2, 1, 8, 12),
            result(3, 1, 19, (8, 7), source=0, ability='unseen_attack'),
            result(4, 1, 19, (8, 4), event='result_target', source=0, ability='unseen_attack'),
            result(5, 1, 20, (4, 2), source=0, ability='unseen_attack'),
            result(5, 1, 20, (4, 0), source=0, ability='unseen_attack'),
            unit(6, 1, 4, 23),
            record(7, 'end', 'outcome=win|history=23|history_pending=0'),
        )
        damage = damage_of(report)
        self.assertFalse(damage['resolved_target_losses'])
        self.assertEqual(4, damage['unexplained_hp_drops'][0]['hp_loss'])
        self.assertEqual(['invalid_records', 'conflicting_target_results'], damage['coverage']['reasons'])

    def test_damage_coverage_marks_record_cap_pending_frames_and_both_gaps(self):
        """The limit decision is retained even when the terminal record is written much later."""
        lines = [record(1, 'start', 'history=10'), unit(2, 1, 7, 10),
                 record(5, 'patrol_history_gap', 'first=24|last=27'),
                 record(6, 'limit', 'max_records=100').replace('decision=1', 'decision=140'),
                 record(7, 'end', 'outcome=win|history=31|history_pending=7|details_truncated=true')]
        report = analyze(*lines)
        coverage = damage_of(report)['coverage']
        self.assertEqual(['record_limit', 'pending_history', 'sequence_gaps', 'history_gaps'], coverage['reasons'])
        self.assertEqual((140, 31, 7, 2), tuple(coverage[key] for key in (
            'limit_decision', 'history_drained', 'history_pending', 'missing_sequence_count')))
        self.assertEqual([{'first': 24, 'last': 27}], coverage['history_gaps'])
        summary = LOG.human_summary(report)
        self.assertIn('limit decision=140', summary)
        self.assertIn('Unreadable native history 24..27', summary)

    def test_cli_writes_both_evidence_types_per_mission_with_a_truncated_tail(self):
        """Exercise archive selection, session association, analysis, text and JSON together."""
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / 'missions.zip'
            output = Path(temporary) / 'report.json'
            lines = [record(1, 'start', 'mission=One|history=10'), unit(2, 1, 8, 12),
                     unit(3, 1, 6, 21), result(4, 1, 20, (8, 6), source=0, ability='unseen_attack'),
                     unit(5, 1, 5, 23, poisoned=True), record(6, 'end', 'history=23') + '|cut',
                     record(1, 'start', 'mission=Two|history=10', session='s2'),
                     record(2, 'end', 'outcome=win|history=10|history_pending=0', session='s2')]
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('Logs/Launch.log', '\n'.join(lines))
            completed = subprocess.run([sys.executable, str(TOOL), str(archive), '--launch-only',
                                        '--json', str(output)], check=True, capture_output=True, text=True)
            missions = json.loads(output.read_text(encoding='utf-8'))['sessions']
        first, second = [mission['unattributed_damage'] for mission in missions]
        self.assertEqual((1, 1), (len(first['resolved_target_losses']), len(first['unexplained_hp_drops'])))
        self.assertEqual(['missing_end', 'invalid_records'], first['coverage']['reasons'])
        self.assertEqual(10, first['coverage']['history_drained'])
        self.assertEqual(20, first['coverage']['last_result_history'])
        self.assertEqual('recorded_portion', second['coverage']['status'])
        self.assertIn('resolved target losses=1, unexplained HP drops=1', completed.stdout)
        self.assertIn('No damage with unidentified source was observed in the recorded portion', completed.stdout)
        self.assertEqual('s1', LOG.damaged_record_session(lines[5]))
        self.assertIsNone(LOG.damaged_record_session('Non-APX line'))
