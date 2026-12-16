"""#422. Distinguish earlier public tick evidence from attribution at the current hit."""
import json
import unittest

from test_mission_damage import DAMAGE, LOG, damage_of, frame_health, native, record
from test_mission_evidence_v101 import cli


START = record(1, 'start', 'history=10|mission=Test|revision=mission-report-v116')


def tick(seq, history, target=1, effect=71, status='Poisoned', actor=None, ability='PoisonSpit',
         before=5, slot=0, extra=''):
    """Create one public-shaped hit with an optional disclosed enemy and a measured one-HP loss."""
    row = native(seq, history, target, slot, health=frame_health(before, before-1), status=status, extra=extra)
    row = row.replace('tick_effect_id=71', f'tick_effect_id={effect}')
    if actor is None:
        return row + '|source_evidence=masked'
    return (row.replace('source=0|source_scope=unseen_other', f'source={actor}|source_scope=visible_enemy')
            + f'|source_evidence=visible_at_result|ability={ability}')


def periodic(*rows):
    """Exercise the ordinary parser on one in-memory physical file."""
    return damage_of(LOG.analyze_logs([('Launch.log', '\n'.join(rows))]))['periodic_damage']


def no_loss(seq, history, **kwargs):
    """Keep the committed effect result and its identity when immunity prevented all damage."""
    row = tick(seq, history, **kwargs)
    return (row.replace('native_hp_damage=1', 'native_hp_damage=0')
            .replace('target_hp_after=4', 'target_hp_after=5') + '|immune=True')


class OriginProofTests(unittest.TestCase):
    """Test the identity, time and physical-recording checks independently."""

    def test_physical_cursor_requires_a_continuous_recording(self):
        """A missing start, a foreign session, a torn row or a close cannot extend the attempt."""
        advance = LOG.EVIDENCE.continuous_record
        start = LOG.parse_record(START)
        row = LOG.parse_record(tick(2, 11))
        cursor = advance(None, start)
        self.assertEqual(('s1', 1, True), cursor)
        self.assertEqual(('s1', 2, True), advance(cursor, row))
        self.assertIsNone(advance(None, row))
        for bad in (start | {'seq': 2}, row | {'session': 'other'}, row | {'seq': 3},
                    row | {'seq': True}, row | {'v': True}, row | {'decision': True},
                    row | {'event': 'recording_context_lost'}, row | {'event': 'end'},
                    {k: v for k, v in row.items() if k != 'decision'}):
            with self.subTest(bad=bad):
                self.assertIsNone(advance(cursor, bad))
        old = advance(None, {k: v for k, v in start.items() if k != 'decision'})
        self.assertEqual(('s1', 2, False), advance(old, {k: v for k, v in row.items() if k != 'decision'}))

    def test_native_boundaries_exclude_unrelated_log_messages(self):
        """Only native world or attempt changes interrupt the cursor."""
        for message in ('LoadGame: save', 'LoadSaveGame: slot', 'LoadMap: another',
                        'X2TacticalGameRuleset_4 EndTacticalGame: BeginState'):
            self.assertTrue(LOG.EVIDENCE.attempt_boundary(message, LOG.NATIVE_OUTCOME))
        self.assertFalse(LOG.EVIDENCE.attempt_boundary('Kismet: message about LoadGame:', LOG.NATIVE_OUTCOME))

    def test_public_actor_requires_consistent_disclosure(self):
        """Never borrow an actor from masked fields or use metadata about a direct attack."""
        row = LOG.parse_record(tick(2, 11, actor=30))
        self.assertEqual(('visible_enemy', 30, 'poisonspit'), DAMAGE.public_tick_source(row))
        friendly = row | dict(source_scope='friendly', source_evidence='friendly')
        self.assertEqual(('friendly', 30, 'poisonspit'), DAMAGE.public_tick_source(friendly))
        self.assertEqual(DAMAGE.public_tick_source(row),
                         DAMAGE.public_tick_source({k: v for k, v in row.items() if k != 'source_evidence'}))
        for change in (dict(source_evidence='masked'), dict(source_evidence='visible_before'),
                       dict(source_scope='unseen_other'), dict(source=True), dict(source=0),
                       dict(ability=None), dict(ability='unseen_attack'), dict(ability='  ')):
            self.assertIsNone(DAMAGE.public_tick_source(row | change))

    def test_gaps_include_endpoints_overlaps_and_targeted_omissions(self):
        """A late narrow gap must not hide a wider one. A different target remains independent."""
        gaps = DAMAGE.periodic_gaps([
            dict(event='damage_history_gap', target=1, history=10, last=25),
            dict(event='damage_history_gap', target=1, history=11),
            dict(event='patrol_history_gap', first=30, last=32),
            dict(event='damage_history_gap', history=80, reason='damage_record_limit')], {(2, 50)})
        for unit, a, b in ((1, 8, 10), (1, 25, 27), (1, 15, 17), (2, 27, 35), (2, 49, 50),
                           (1, 99, 100), (1, 40, 40), (1, 40, 39)):
            self.assertFalse(DAMAGE.continuous_history(gaps, unit, a, b))
        for unit, a, b in ((2, 9, 20), (1, 26, 29), (1, 49, 50)):
            self.assertTrue(DAMAGE.continuous_history(gaps, unit, a, b))
        malformed = DAMAGE.periodic_gaps([dict(event='patrol_history_gap', first=5)], ())
        self.assertFalse(DAMAGE.continuous_history(malformed, 1, 30, 31))

    def test_periodic_results_require_canonical_valid_ticks_within_one_recording(self):
        """Duplicates, damaged keys and unrelated native results cannot supply extra evidence."""
        lines = [START, no_loss(2, 11, actor=30), no_loss(3, 11, actor=30),
                 tick(4, 12).replace('effect_tick', 'ability'), tick(5, 13, actor=30),
                 tick(6, 13, actor=40), tick(7, 14), tick(8, 15)]
        rows = [LOG.parse_record(line) for line in lines]
        native_frames, conflicts, _ = DAMAGE.native_damage_frames(rows)
        self.assertIn((1, 13), conflicts)
        self.assertEqual([2, 7], [r['seq'] for r in DAMAGE.periodic_results(rows, native_frames, 7)])

    def test_attach_only_from_an_earlier_public_hit_inside_the_proved_prefix(self):
        """An inferred origin is never the evidence used for the next masked entry."""
        rows = [LOG.parse_record(line) for line in (START, tick(2, 11, actor=30), tick(3, 12), tick(4, 13))]
        hits = [DAMAGE.native_loss(row, None) for row in rows[1:]]
        frames, conflicts, _ = DAMAGE.native_damage_frames(rows)
        DAMAGE.attach_periodic_origins(hits, rows, frames, conflicts, 3)
        self.assertNotIn('possible_origin', hits[-1])
        DAMAGE.attach_periodic_origins(hits, rows, frames, conflicts, 4)
        self.assertNotIn('possible_origin', hits[0])
        for hit in hits[1:]:
            self.assertEqual({'basis': 'earlier_public_tick', 'source': 30, 'source_scope': 'visible_enemy',
                              'seq': 2, 'history': 11, 'damage_key': '11:1:0', 'ability': 'PoisonSpit'},
                             hit['possible_origin'])
            self.assertEqual((None, None, ['masked_source']), (hit['source'], hit['ability'], hit['reasons']))

    def test_no_guess_from_other_effect_target_status_or_a_later_observation(self):
        """Name, time and a nearby public actor are not a proof of effect identity."""
        public = tick(2, 15, actor=30)
        for other in (tick(3, 16, effect=72), tick(3, 16, target=2), tick(3, 16, status='Acid'),
                      tick(3, 15, slot=1), tick(3, 13), tick(4, 16)):
            with self.subTest(other=other):
                self.assertNotIn('possible_origin', periodic(START, public, other)[-1])
        self.assertNotIn('possible_origin', periodic(START, tick(2, 16), tick(3, 15, actor=30))[0])
        self.assertNotIn('possible_origin', periodic(START, tick(2, 16), tick(3, 17))[-1])
        self.assertNotIn('possible_origin', periodic(START, tick(2, 10, actor=30), tick(3, 11))[-1])

    def test_reject_ambiguous_prior_sources_and_damaged_keys(self):
        """Disagreement in source, activation or observed order cannot certify an origin."""
        first = tick(2, 12, actor=30)
        for other in (tick(3, 13, actor=40), tick(3, 13, actor=30, ability='Other'),
                      tick(3, 11, actor=30), tick(3, 12, actor=40),
                      tick(3, 13, actor=30).replace('visible_at_result', 'masked')):
            with self.subTest(other=other):
                self.assertNotIn('possible_origin', periodic(START, first, other, tick(4, 14))[-1])

    def test_reuse_public_evidence_after_gap_only_from_a_fresh_tick(self):
        """A later public observation in this attempt can start a new unbroken interval."""
        hits = periodic(START, tick(2, 11, actor=30), record(3, 'damage_history_gap', 'history=12'),
                        tick(4, 13), tick(5, 14, actor=30), tick(6, 15))
        self.assertNotIn('possible_origin', hits[1])
        self.assertEqual(5, hits[-1]['possible_origin']['seq'])

    def test_inference_preserves_shield_and_ignores_an_unrelated_gap(self):
        """A missing frame for another target does not change this target's native shield result."""
        hidden = native(4, history=15, hp=0, shield=2, status='Acid', health=frame_health(4, 4, (2, 0)))
        hits = periodic(START, tick(2, 11, status='Acid', actor=30, ability='AcidEffect'),
                        record(3, 'damage_history_gap', 'history=12|target=2'), hidden)
        self.assertEqual('AcidEffect', hits[-1]['possible_origin']['ability'])
        self.assertEqual((0, 2, 2), tuple(hits[-1][k] for k in ('hp_loss', 'shield_loss', 'native_shield_absorbed')))


class OriginZipTests(unittest.TestCase):
    """Run the actual ZIP loader, CLI and both report formats on synthetic files."""

    def test_public_zero_is_evidence_but_never_an_extra_loss(self):
        """A real public result may prove the origin even if no HP or shield was lost then."""
        first = no_loss(2, 11, actor=30)
        log = '\n'.join([START, first, tick(3, 13)])
        text, report = cli(log, log)
        hit, = damage_of(report)['periodic_damage']
        self.assertEqual((1, 0, None, ['masked_source']),
                         tuple(hit[k] for k in ('hp_loss', 'shield_loss', 'source', 'reasons')))
        self.assertEqual((2, '11:1:0', 30), tuple(hit['possible_origin'][k] for k in ('seq', 'damage_key', 'source')))
        self.assertEqual(1, text.count('Periodic damage ('))
        self.assertEqual(1, text.count('Possible origin for '))
        self.assertFalse(damage_of(report)['resolved_target_losses'])

    def test_conflicting_zero_blocks_link_and_masked_zero_cannot_be_a_source(self):
        """Zero loss does not erase a contradictory identity or turn a hidden tick into proof."""
        before, after = tick(2, 11, actor=30), tick(4, 13, before=4)
        for middle in (no_loss(3, 12, actor=31), no_loss(3, 12, actor=30, ability='Other'),
                       no_loss(3, 12, actor=30, target=2), no_loss(3, 12, actor=30, status='Burning')):
            with self.subTest(middle=middle):
                text, report = cli('\n'.join([START, before, middle, after]))
                self.assertEqual(2, len(damage_of(report)['periodic_damage']))
                self.assertNotIn('Possible origin for ', text)
                self.assertNotIn('possible_origin', damage_of(report)['periodic_damage'][-1])
        self.assertNotIn('possible_origin', periodic(START, no_loss(2, 11), tick(3, 13))[-1])
        for middle in (no_loss(3, 12), no_loss(3, 12, actor=31, effect=73)):
            self.assertEqual(2, periodic(START, before, middle, after)[-1]['possible_origin']['seq'])

    def test_conflicting_late_gap_can_only_withhold_a_link(self):
        """A backup cannot erase a possible earlier gap, nor invalidate unrelated intervals."""
        prefix = '\n'.join([START, tick(2, 11, actor=30), tick(3, 13)]) + '\n'
        other = prefix + record(4, 'phase', 'history=14')
        for notice, allowed in ((record(4, 'damage_history_gap', 'target=1|history=12'), False),
                                (record(4, 'patrol_history_gap', 'first=10|last=11'), False),
                                (record(4, 'damage_history_gap', 'target=2|history=12'), True),
                                (record(4, 'damage_history_gap', 'history=14'), True)):
            for logs in ((other, prefix + notice), (prefix + notice, other)):
                with self.subTest(notice=notice, first=logs[0][-40:]):
                    text, report = cli(*logs)
                    hits = damage_of(report)['periodic_damage']
                    self.assertEqual(2, len(hits))
                    self.assertEqual(allowed, 'possible_origin' in hits[-1])
                    self.assertEqual(allowed, 'Possible origin for ' in text)
                    self.assertIn('invalid_records', damage_of(report)['coverage']['reasons'])

    def test_two_patients_seven_ticks_and_a_masked_source(self):
        """Link three hidden poison ticks to the nearest corresponding public tick without adding HP."""
        rows = [START, tick(2, 11, actor=30), tick(3, 12, 2, 72, actor=30),
                tick(4, 20, actor=30, before=4), tick(5, 21, 2, 72, actor=30, before=4),
                record(6, 'limit', 'max_records=20000|damage_reserve=512'),
                tick(7, 30, before=3), tick(8, 31, 2, 72, before=3), tick(9, 40, before=2),
                record(10, 'end', 'outcome=win|history=40|history_pending=0')]
        log = '\n'.join(rows)
        for logs in ((log, log), (log, '\n'.join(rows[:5])), ('\n'.join(rows[:5]), log)):
            with self.subTest(files=[len(f) for f in logs]):
                text, report = cli(*logs)
                hits = damage_of(report)['periodic_damage']
                self.assertEqual(7, len(hits))
                self.assertEqual(7, sum(row['hp_loss'] for row in hits))
                self.assertEqual(7, len({row['damage_key'] for row in hits}))
                self.assertEqual([4, 5, 4], [h['possible_origin']['seq'] for h in hits[4:]])
                self.assertEqual(3, text.count('Possible origin for '))
                self.assertIn('from earlier public tick (seq=5, key=21:2:0, source=30, ability=PoisonSpit)', text)
                self.assertIn('periodic with unidentified original source=3', text)
                self.assertEqual('partial', damage_of(report)['coverage']['status'])
                self.assertTrue(all(h['source'] is None and h['ability'] is None
                                    and h['reasons'] == ['masked_source'] for h in hits[4:]))

    def test_masked_fire_tick_never_copies_nonpublic_metadata(self):
        """The link is generic and reads no actor or template from the masked event."""
        log = '\n'.join([START, tick(2, 11, status='Burning', actor=50, ability='FireEffect',
                                    extra='|item_id=1234|effect_template=ItemDetails'),
                         tick(3, 12, status='Burning', extra='|ability=HiddenTemplate|item_id=4321')
                         .replace('source=0', 'source=11111')])
        text, report = cli(log)
        second = damage_of(report)['periodic_damage'][-1]
        self.assertEqual('FireEffect', second['possible_origin']['ability'])
        self.assertIsNone(second['source'])
        self.assertIsNone(second['ability'])
        for private in ('ItemDetails', 'HiddenTemplate', '11111', 'item_id', 'effect_template'):
            self.assertNotIn(private, text + json.dumps(second))

    def test_no_crossing_reloads_worlds_recording_end_or_gaps(self):
        """The source and masked tick share IDs on both sides of each broken interval."""
        first = [START, tick(2, 11, actor=30)]
        for marker in ('Log: LoadGame: slot1', 'Log: LoadSaveGame: slot2', 'Log: LoadMap: next',
                       'Log: X2TacticalGameRuleset_3 CreateChallengeGame: BeginState', 'APXREC|v=1|bad',
                       record(3, 'recording_context_lost'), record(3, 'end'),
                       record(3, 'patrol_history_gap', 'first=12|last=13'),
                       record(3, 'damage_history_gap', 'history=12|target=1')):
            with self.subTest(marker=marker):
                seq = 4 if 'seq=3' in marker else 3
                text, report = cli('\n'.join([*first, marker, tick(seq, 14)]))
                self.assertNotIn('possible_origin', damage_of(report)['periodic_damage'][-1])
                self.assertNotIn('Possible origin for ', text)
        late = '\n'.join([*first, tick(3, 14), record(4, 'damage_history_gap', 'history=10|last=12')])
        self.assertNotIn('Possible origin for ', cli(late)[0])

    def test_splits_conflicts_and_session_changes_do_not_join(self):
        """No file concatenation, APX collision or session reuse can create a link."""
        prefix = '\n'.join([START, tick(2, 11, actor=30)])
        tail = tick(3, 13)
        whole = prefix + '\n' + tail
        other = '\n'.join([START, tick(2, 13)]).replace('session=s1', 'session=s2')
        for files in ((prefix, tail), (tail, prefix), (whole, whole.replace('source=30', 'source=40')),
                      (prefix + '\n' + other,), (prefix + '\n' + other + '\n' + tail,)):
            with self.subTest(files=files):
                text, report = cli(*files)
                self.assertNotIn('Possible origin for ', text)
                hits = [h for s in report['sessions'] for h in s['unattributed_damage']['periodic_damage']]
                self.assertGreaterEqual(sum('masked_source' in hit['reasons'] for hit in hits), 1)
                self.assertTrue(all('possible_origin' not in h for h in hits))

    def test_conflicting_middle_rows_cannot_be_silently_removed(self):
        """A shared start and both hits are insufficient when the intervening APX row conflicts."""
        whole = '\n'.join([START, tick(2, 11, actor=30), record(3, 'unit', 'id=7|hp=3'), tick(4, 14)])
        other = whole.replace('id=7|hp=3', 'id=7|hp=4')
        for pair in ((whole, other), (other, whole)):
            text, report = cli(*pair)
            self.assertNotIn('Possible origin for ', text)
            self.assertEqual(2, len(damage_of(report)['periodic_damage']))
            self.assertIn('invalid_records', damage_of(report)['coverage']['reasons'])
