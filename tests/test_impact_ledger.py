"""Committed terrain, hostile HP, movement ownership and evidence reconciliation."""
from types import SimpleNamespace as NS
import unittest

import test_recorder_native_damage as native
from test_mission_damage import DAMAGE, LOG, record
from test_mission_evidence_v101 import cli
from test_regeneration_history import enemy, sample


def bind_frames(fixture):
    """Extend the normal damage harness with production methods and native delta iterators."""
    from test_move_receipt_v101 import route_tiles
    fixture.uc["RouteTiles"] = route_tiles()
    fixture.uc["ItemHistory"] = {}
    for name, args, setup in (("CosmeticOwnerAt", "CosmeticID,HistoryIndex", "LinkedID=0; Visited=0;"),
                              ("MoveContextRoute", "Context,ActorID", ""),
                              ("RecordTerrainFrame", "Frame", "Visited=0;"),
                              ("RecordImpactDelta", "BeforeUnit,Target,FrameContext,HistoryIndex,ContextKind,LastResult",
                               "SourceRef=0; FreshCount=0;")):
        body = native.function_body(native.recorder.SOURCE, name)
        body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Item', Item, "
                            "eReturnType_Reference, false, HistoryIndex)", "for Item in ItemHistory[HistoryIndex]")
        body = body.replace("for (Index = 0; Index < Context.InputContext.MovementPaths.Length; ++Index)",
                            "for Index in range(Context.InputContext.MovementPaths.Length)")
        body = body.replace("foreach Frame.IterateByClassType(class'XComGameState_EnvironmentDamage', Subject)",
                            "for Subject in Frame.EnvironmentEvents").replace(
            "foreach Frame.IterateByClassType(class'XComGameState_Destructible', Piece)", "for Piece in Frame.OtherObjects")
        body = body.replace("if (++Visited > 64 || bLimitReported)", "Visited += 1; if (Visited > 64 || bLimitReported)")
        code = f"def {name}({args}):\n" + native.translate_body(native.adapt_uc(setup + body))
        exec(compile(code, name, "exec"), fixture.uc)


class ImpactLedger(unittest.TestCase):
    """Run through the recorder, APXREC parser and analyzer with independently committed states."""

    def setUp(self):
        """Begin a real recorder session with the additional full-intel observers enabled."""
        self.fx = native.NativeDamageRecorderTests()
        self.fx.setUp()
        bind_frames(self.fx)
        self.fx.uc['Emit']('start', '|history=10|mission=Test|revision=mission-report-v191|full_intel_enabled=True')
        self.tile = NS(X=3, Y=7, Z=1)

    def test_owner_and_settlement(self):
        """Check exact item ownership, ambiguous links and a non-healing off-map gain through APXREC."""
        context = native.NativeContext('other')
        context.Class = NS(Name="XComGameStateContext_ChangeContainer")
        item = NS(CosmeticUnitRef=native.ref(81), OwnerStateObject=native.ref(32))
        self.fx.uc['ItemHistory'][10] = [item]
        before, after = enemy(1), enemy(0)
        after.GetMyTemplate = lambda: NS(bIsCosmetic=True)
        before.TileLocation = after.TileLocation = self.tile
        emit = self.fx.uc['RecordImpactDelta']
        emit(before, after, context, 11, 'other', -1)
        self.fx.uc['ItemHistory'][10].append(item)
        self.assertEqual(0, self.fx.uc['CosmeticOwnerAt'](81, 10))
        after = enemy(2)
        after.TileLocation = NS(X=-1, Y=-1, Z=-1)
        emit(before, after, context, 12, 'other', -1)
        rows = [LOG.parse_record(line) for line in self.fx.logs]
        rows.append(dict(event='phase', history=12, phase='finish'))
        cosmetic, end = DAMAGE.terrain_links(rows)
        self.assertEqual((32, 'cosmetic_removal'), (cosmetic['owner'], cosmetic['accounting']))
        self.assertEqual((2, True), (end['expected_hp'], end['matches_settlement']))
        self.assertNotIn('accounting', list(DAMAGE.terrain_links(rows[:-1]))[-1])
        self.assertIsNone(DAMAGE.settlement_health(dict(lowest_hp=2, highest_hp=0, base_hp=7, entry_missing_hp=0)))

    def test_reaction_origin(self):
        """Two arms by the same actor have distinct receipts. Panic needs the very same frame."""
        def result(history, name):
            """Model one committed local result."""
            return dict(event='result', source_scope='friendly', decision=history//10,
                        history=history, source=8, ability_id=3, ability=name)
        rows = [dict(event='chosen', decision=1, unit=8, kind='action', accepted=True, ability_id=3,
                     ability='overwatch'), result(10, 'overwatch'), result(11, 'OverwatchShot'),
                result(20, 'overwatch'), result(21, 'OverwatchShot'), result(22, 'HunkerDown'),
                dict(event='effect_observation', effect_name='Panicked', history=22, unit=8)]
        self.assertEqual(['reaction_after_accepted_arm', 'no_matching_order', 'reaction_after_unmatched_arm',
                          'panic_observed'], [r['origin'] for r in DAMAGE.friendly_origins(rows)])

    def test_exact_ref_and_conflicting_terrain(self):
        """An enemy can lose six HP in the same frame without inheriting a nearby actor."""
        context = native.NativeContext('area_damage')
        before, after = enemy(10), enemy(4)
        after.TileLocation = before.TileLocation = self.tile
        after.DamageResults.append(native.hit(context, 6, source=72, target=81))
        event = native.explosion(92, 72, target=81, cause=45)
        event.HitLocationTile = self.tile
        self.fx.history.put(10, native.NativeContext('other'), [before])
        self.fx.history.put(11, context, [after], [event])
        rows = self.fx.drain()
        link, = DAMAGE.terrain_links(rows)
        self.assertEqual((6, 92, 45), (link['hp_loss'], link['event_id'], link['cause_ref']))
        extra = next(row for row in rows if row['event'] == 'terrain_event')
        for change in (dict(extra, terrain_event=93), dict(extra, event='terrain_gap')):
            conflict, = DAMAGE.terrain_links(rows + [change])
            self.assertIsNone(conflict['cause_ref'])
        raw = '\n'.join(self.fx.logs)
        text, report = cli(raw, raw)
        self.assertEqual(1, text.count('Impact (history=11'))
        self.assertIn('cause ref=45', text)
        self.assertFalse(report['sessions'][0]['unattributed_damage']['resolved_target_losses'])

    def test_positive_frame_keeps_identity_without_inventing_treatment(self):
        """The runtime retains a positive frame, template and cleanup state even without a hit."""
        before, after = enemy(1), enemy(2)
        after.TileLocation = before.TileLocation = self.tile
        after.bRemovedFromPlay = True
        self.fx.uc['RecordImpactDelta'](before, after, native.NativeContext('cleanup'), 31, 'other', -1)
        link, = DAMAGE.terrain_links([LOG.parse_record(line) for line in self.fx.logs])
        self.assertEqual(('Faceless', 'cleanup', True, 0, 1, None), (link['template'], link['context_class'],
                         link['removed'], link['hp_loss'], link['hp_gain'], link['source_ref']))

    def test_changed_hp_chain_rejects_conflicts_and_old_history(self):
        """Resolve a capped heal followed by a hit, even when the frame details arrive in reverse order."""
        rows = [LOG.parse_record(sample(i, hp)) for i, hp in ((2, 9), (4, 5))]
        stats = dict(event='unit_stats', unit=81, history=14, decision=rows[0]['decision'], seq=3)
        rows.insert(1, stats)
        rows.append(dict(stats, seq=5, history=32))
        event = dict(event='impact_delta', history=26, seq=6, target=81, local_owner=False,
                     hp_before=10, hp_after=5, decision=stats['decision'])
        rows += [event, dict(event, seq=7, event='result', target_hp_before=10, target_hp_after=5),
                 dict(event, seq=8, event='enemy_regeneration', history=18)]
        ticks = [dict(seq=8, hp_before=9, hp_after=10)]
        cycles, states, events = DAMAGE.hp_transitions(rows, ticks)
        self.assertEqual({2: 14, 4: 32}, DAMAGE.sample_histories(rows))
        interval, = DAMAGE.enemy_increases(rows, decreases=True)
        self.assertEqual([18, 26], DAMAGE.reconciled_hp(interval, events[cycles[4], 81], states))
        self.assertFalse(list(DAMAGE.unmatched_enemy_drops(rows, ticks)))
        for variant in (rows + [dict(event, seq=9, hp_after=3)], rows[:-1],
                        rows[:-1] + [dict(rows[-1], history=12)], rows[:-1] + [dict(rows[-1], history=27)]):
            drop, = DAMAGE.unmatched_enemy_drops(variant, ticks)
            self.assertEqual(4, drop['net_loss'])

    def test_fall_and_unassigned_explosion(self):
        """A parent destruction is a candidate. Six nominal points at 1 HP can produce zero loss."""
        fall = native.NativeContext('falling')
        fall.FallingUnit, fall.StartLocation = native.ref(81), NS(X=3, Y=7, Z=5)
        self.fx.history.put(11, fall, [])
        frame = self.fx.history.frames[11]
        frame.ParentGameState = NS(HistoryIndex=10)
        self.fx.uc['EnvironmentParent'] = lambda current: current.ParentGameState
        self.fx.uc['RecordTerrainFrame'](frame)
        before, after = enemy(5), enemy(3)
        before.TileLocation, after.TileLocation = fall.StartLocation, self.tile
        self.fx.uc['RecordImpactDelta'](before, after, fall, 11, 'falling', -1)
        rows = [LOG.parse_record(line) for line in self.fx.logs]
        rows.append(dict(event='terrain_destroyed', history=10, object_id=47))
        link, = DAMAGE.terrain_links(rows)
        self.assertEqual((2, 10, [47], None), (link['hp_loss'], link['fall_parent'],
                         link['destroyed_candidates'], link['cause_ref']))
        blast = native.NativeContext('area_damage')
        target = enemy(1)
        target.TileLocation = self.tile
        target.DamageResults.extend([native.hit(blast, 6, source=72), native.hit(blast, 0, source=73)])
        self.fx.uc['RecordImpactDelta'](target, target, blast, 12, 'area_damage', 1)
        zero, = DAMAGE.terrain_links([LOG.parse_record(self.fx.logs[-1])])
        self.assertEqual((0, None), (zero['hp_loss'], zero['source_ref']))

    def test_extra_move_bound_to_history_and_source(self):
        """Pair only the first matching accepted actor. Preserve a second mover without attributing an order."""
        move = native.NativeContext("ability", 63525)
        move.InputContext.AbilityTemplateName = "StandardMove"
        tiles = native.UCArray([NS(X=1,Y=2,Z=3), NS(X=3,Y=2,Z=1)])
        move.InputContext.MovementPaths = native.UCArray([
            NS(MovingUnitRef=native.ref(55), MovementTiles=native.UCArray()),
            NS(MovingUnitRef=native.ref(63525), MovementTiles=tiles)])
        read = self.fx.uc["MoveContextRoute"]
        self.assertEqual(read(move,63525), "p/1,2,3/3,2,1")
        self.assertEqual(read(move,33), "missing")
        self.assertEqual(self.fx.uc["RouteTiles"](native.UCArray(tiles * 25)), "over_limit")
        move.InputContext.MovementPaths.append(move.InputContext.MovementPaths[-1])
        self.assertEqual(read(move,63525), "ambiguous")
        move.InputContext.MovementPaths.pop()
        actor = native.unit(63525)
        actor.TileLocation = self.tile
        actor.GetMyTemplate = lambda: NS(bIsCosmetic=True)
        actor.GetMyTemplateName = lambda: "Fixture"
        self.fx.history.put(11, move, [actor])
        self.fx.uc["RecordTerrainFrame"](self.fx.history.frames[11])
        self.assertEqual("move_actor", LOG.parse_record(self.fx.logs[-1])['event'])
        rows = [LOG.parse_record(line) for line in self.fx.logs]
        result = dict(event='result', source_scope='friendly', decision=1, ability='StandardMove',
                      history=11, source=63525, ability_id=42)
        rows.extend([dict(event='chosen', decision=1, unit=73, kind='move', accepted=True, history_before=9),
                     dict(result, source=73, history=10), result, result])
        rows.append(dict(event='effect_observation', decision=1, unit=63525, effect_name='Panicked'))
        unmatched, = DAMAGE.unmatched_moves(rows)
        self.assertTrue(unmatched['panic_observed'])
        self.assertEqual((11, 63525, True), (unmatched['history'], unmatched['unit'], unmatched['cosmetic']))

    def test_matching_gain_is_unique_and_drop_stays_separate(self):
        """Check late drainage, ambiguous cycles, shield mismatches and result coverage."""
        rows = [LOG.parse_record(sample(i, hp)) for i, hp in ((2, 10), (3, 4), (4, 6))]
        drop, = DAMAGE.unmatched_enemy_drops(rows)
        self.assertEqual(6, drop['net_loss'])
        result = LOG.parse_record(record(5, 'result', 'target=81|history=20|target_hp_before=10|target_hp_after=4'))
        self.assertFalse(list(DAMAGE.unmatched_enemy_drops(rows + [result])))
        tick = dict(unit=81, hp_before=4, hp_after=6, shield_before=0, shield_after=0, max_hp=10, seq=5)
        for group in ([tick, dict(tick)], [dict(tick, shield_after=1)], [tick]):
            intervals = list(DAMAGE.enemy_increases(rows))
            DAMAGE.connect_regeneration(rows + [result], intervals, group)
            self.assertEqual(group == [tick], intervals[0].get('matched_tick_seq') == 5)
