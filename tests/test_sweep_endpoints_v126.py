"""#444. Replay real Sweep checks with controlled native tiles, then read the queued marker."""
from types import SimpleNamespace as NS
from unittest.mock import Mock, call
import unittest

import test_contact_choice_v139 as orders
import test_map_sweep_fallback_v57 as sweep
import test_routine_overwatch_evidence as recording
from test_live_unit_stats import UCArray
from test_mission_evidence_v101 import LOG

Tile = sweep.Tile
REASONS = "dup origin progress block reach unknown support separate hazard blast delay cost exposure gain".split()


def counts(fields):
    """Read the fixed list without hiding an omitted or duplicated key."""
    parts = [entry.split(":") for entry in fields["sweep_reject"].split(",")]
    if [key for key, _ in parts] != REASONS:
        raise AssertionError(parts)
    return {key: int(value) for key, value in parts}


class SweepEndpoints(unittest.TestCase):
    """Check first failures and the distinction between ranking and path building."""

    def setUp(self):
        """Use the production endpoint, path and controller bodies from the Sweep fixture."""
        self.f = sweep.MapSweepRecoveryTests()
        self.f.setUp()

    def test_all_first_failures_and_one_admission(self):
        """Later vetoes must never replace a first failure or trigger a repeated native read."""
        f = self.f
        f.bind_stop_planner()
        f.local_tiles = list(map(Tile, [0, 0, 50, 201, 600, 203, 204, 205, 206, 207, 208, 209, 210, 100, 300]))
        f.unknown_tiles.update([600, 203])
        f.unsupported_tiles.update([203, 204])
        f.support[205] = 15
        f.hazard_tiles.update([201, 204, 205, 206])
        bounds = UCArray([Tile(206), Tile(207)])
        delayed = Mock(side_effect=lambda tile: (5, 5, 1, 1) if 207 <= tile <= 208 else (0, 0, 0, 1))
        f.cost_read.side_effect = lambda tile: 6 if tile == 209 else f.cost(tile)
        f.risk.update({209: 5, 210: 4, 100: 2})  # One tile of progress leaves only 0.75 net gain.
        trace = sweep.short_trace()
        candidates = sweep.previous.RouteCandidateArray()
        sampled, reason = f.local_collect(f.unit, f.cache, 5, Tile(1100), Tile(12000), Tile(-1200),
            UCArray([Tile(201)]), bounds, f.enemies, UCArray(), UCArray(), None, 1,
            NS(ReadDelayedRisk=delayed), candidates, 0, "", 48, trace)
        self.assertEqual((15, "sweep_local_candidates_ready"), (sampled, reason))
        fields = LOG.marker_details({"details": trace.EndpointSummary})
        self.assertEqual(dict.fromkeys(REASONS, 1), counts(fields))
        self.assertEqual([300], [c.Destination for c in candidates])
        self.assertEqual("1", fields["sweep_ranked"])
        self.assertNotIn("sweep_short_ends", fields)
        self.assertEqual(sampled, sum(counts(fields).values()) + len(candidates))
        self.assertEqual(list(map(call, f.local_tiles[4:])), f.reachability.call_args_list)
        self.assertEqual(list(map(call, f.local_tiles[10:])), delayed.call_args_list)
        self.assertEqual(list(map(call, f.local_tiles[11:])), f.cost_read.call_args_list)
        self.assertEqual([0, 210, 100, 300], [c.args[1] for c in f.exposure_read.call_args_list])
        f.native_build.assert_not_called()

    def test_two_insertions_only_one_path(self):
        """A blocked short tile and a ranked one share a sample with eight unsupported tiles."""
        f = self.f
        decide, partners, lists = f.cemetery_squad()
        lists[-1][1:3] = [200, 250]
        f.hazard_tiles.add(250)
        plan, path, score, _, selected, second, marker = decide()
        self.assertEqual((True, [-100, 0, 100, 200], 28.25, True, False, partners[-1].marker),
                         (plan, path, score, selected, second, marker))
        self.assertIs(f.stop_selection[0], partners[-1].unit)
        self.assertEqual(5, len(f.stop_markers))
        sampled = probes = 0
        for kind, detail in f.stop_markers:
            self.assertEqual("sweep_stop_alternative", kind)
            fields = LOG.marker_details({"details": detail})
            rejected = counts(fields)
            self.assertEqual(int(fields["sweep_local_sampled"]), sum(rejected.values()) + int(fields["sweep_ranked"]))
            sampled += int(fields["sweep_local_sampled"])
            probes += int(fields["sweep_local_probes"])
            self.assertEqual((48 - sampled, 6 - probes),
                             (int(fields["sweep_samples_left"]), int(fields["sweep_probes_left"])))
        self.assertEqual((48, 1), (sampled, probes))
        self.assertEqual((8, 1), (rejected["support"], rejected["hazard"]))
        self.assertCountEqual(["ranked", "hazard"], fields["sweep_short_ends"].split(","))
        self.assertEqual("verified", fields["sweep_short_outcome"])
        partners[-1].cache.BuildPathToTile.assert_called_once()

    def partner_plan(self, third=-12100, hazard=False, enabled=True, missing=False):
        """Run both primary failures and the controller gate, optionally recording its actual evidence."""
        f = self.f
        f.route.fixture.detectors[3].TileLocation = Tile(third)
        primary = f.failed_primary(False)
        decide = f.bind_stop_decision(primary.primary_reason)
        partner = f.sweep_partner(100, [400])
        if hazard:
            f.hazard_tiles.add(200)
        if missing:
            partner.unit.IsEnemyUnit = lambda enemy: enemy.TileLocation != 12000
        fixture = recording.RecorderBudgetTests()
        fixture.setUp()
        self.logs, state = fixture.install_recorder(100)
        self.emit = state['Emit']
        self.flush = fixture.recorder.FlushRoutineOverwatchMarkers
        f.trace_option.__globals__['MissionRecorder'] = fixture.recorder if enabled else None
        self.emit('start', '|player=1|revision=mission-report-v163')
        self.emit('decision', '|turn=2|history=1560')
        result = decide(f.unit, primary.failed_goal, 1560, 2, True, *primary.remaining, partners=[partner])
        self.assertEqual([-1200, 1100, 1100, 12000], [c.args[2] for c in f.solver.call_args_list])
        self.assertEqual((int(not missing),) * 2, (partner.cache.GetAllPathableTiles.call_count,
                                                partner.cache.BuildPathToTile.call_count))
        self.assertEqual(2, len(self.logs))
        return result

    def send_partner(self, path, goal, fault='', recording=True):
        """Bind the recovered soldier and path to the common order, offer and active-player gates."""
        order = orders.ApproachOrder()
        order.setUp()
        actor = self.f.stop_selection[0]
        order.fx.history.index = self.f.stop_history
        actor.bRemoved = False
        actor.NumActionPoints = lambda *_: 1 if fault == 'last_point' else 2
        actor.GetReference = lambda: NS(ObjectID=actor.ObjectID)
        actor.FindAbility = lambda name: NS(ObjectID=775 if name == 'StandardMove' else 0)
        order.fx.history.objects[actor.ObjectID] = actor
        order.fx.history.objects[775].OwnerStateObject = NS(ObjectID=99) if fault == 'owner' else actor.GetReference()
        order.fx.weapon_caches[actor.ObjectID] = [order.row]
        order.api.GapUnits.clear()
        order.api.GapEnds.clear()
        order.api.Squad.IsLocalSoldier = lambda u, player: u is actor and player == 1 and fault != 'unit'
        if fault == 'player':
            order.rules.GetCachedUnitActionPlayerRef = lambda: NS(ObjectID=2)
        if fault == 'ap':
            order.row.AvailableCode = 'AA_NoActionPoints'
        send = order.move_order(recording=recording, BestUnit=actor, SweepRecoveryUnit=actor,
                                HasSweepMovePoints=self.f.sweep_points)
        if fault == 'history':
            order.fx.history.index += 1
        if fault == 'pause':
            send.__globals__['CurrentFireDecision'].__globals__['WorldInfo'].Pauser = 1
        if fault == 'off':
            order.driver.IsCurrentAidDecision.__globals__['bEnabled'] = False
        send(path, goal)
        if fault:
            order.submit.assert_not_called()
        else:
            order.submit.assert_called_once_with(actor.GetVisualizer(), path)

    def reports(self, text=None):
        """Analyze a deferred marker batch with a separate simulated receipt, if one was supplied."""
        if text is None:
            self.flush()
            text = '\n'.join(self.logs)
        report = LOG.analyze_logs([('Launch.log', text)])
        row, = report['sessions'][0]['decision_evidence']['decisions']
        return row, LOG.human_summary(report)

    def test_partner_preference_and_full_route(self):
        """Changing the preferred goal must neither disqualify the partner nor clear a hazard."""
        for third, query in ((-12300, 'shared_goal'), (-12100, 'shared_other')):
            for hazard in (False, True):
                with self.subTest(third=third, hazard=hazard):
                    self.setUp()
                    plan, path, score, detail, selected, second, goal = self.partner_plan(third, hazard)
                    self.assertEqual(hazard, self.f.no_plan.stop_gate(best=score, have=plan))
                    if hazard:
                        self.assertEqual(([], 2, False), (path, score, selected))
                    else:
                        self.assertEqual(([-100, 0, 100, 200, 300, 400], 33.75, True, False, -1400),
                                         (path, score, selected, second, goal))
                        self.assertEqual(100, self.f.stop_selection[1])
                        self.assertIn('memory_goal_x=-1400', detail)
                        self.assertEqual(self.f.enemies, self.f.exposure_read.call_args.args[2])
                        self.send_partner(path, goal)
                        self.emit('chosen', '|kind=move|unit=100|x=400|y=0|z=0|move_planner=mission'
                                  '|history_before=1560|accepted=True')
                    row, summary = self.reports()
                    owner, partner = row['sweep_partners']
                    self.assertEqual(('failed', 99, [12000, 0, 0]), (owner['query'], owner['unit'], owner['goal']))
                    self.assertEqual((query, 100, owner['goal'], 47, 5),
                                     (partner['query'], partner['unit'], partner['goal'],
                                      partner['samples_left'], partner['probes_left']))
                    self.assertIn('unit=100 query=' + query, summary)
                    if hazard:
                        self.assertEqual('sweep_local_unsafe_step', partner['path_outcome'])
                        self.assertNotIn('destination', partner)
                    else:
                        self.assertTrue(partner['matches_order'])
                        self.assertIn('destination=[400, 0, 0] response=accepted_no_result', summary)

    def test_unavailable_partner_and_dispatch_changes(self):
        """A missing enemy blocks local work. No recording or stale ownership can authorize an order."""
        self.assertFalse(self.partner_plan(missing=True)[1])
        row, _ = self.reports()
        skipped = row['sweep_partners'][1]
        self.assertEqual(('not_checked', 'sweep_local_partner_goal_unconfirmed'),
                         (skipped['query'], skipped['outcome']))
        self.assertNotIn('goal', skipped)
        self.setUp()
        _, path, score, _, _, _, goal = self.partner_plan(enabled=False)
        self.assertEqual((400, 33.75, -1400), (path[-1], score, goal))
        for fault in ('', 'owner', 'unit', 'player', 'ap', 'last_point', 'history', 'pause', 'off'):
            with self.subTest(fault=fault):
                self.send_partner(path, goal, fault, recording=False)
        self.assertNotIn('sweep_partners', self.reports()[0])

    def test_partner_receipt_and_legacy_evidence(self):
        """Controller selection, engine response and later effects must stay distinguishable."""
        self.partner_plan()
        row, summary = self.reports()
        self.assertIsNone(row['sweep_partners'][1]['matches_order'])
        self.assertIn('response=missing', summary)
        refused = '\n'.join(self.logs).replace(' outcome=sweep_local_clear_progress ',
                                               ' outcome=sweep_retry_controller_rejected ')
        blocked = self.reports(refused)[0]['sweep_partners'][1]
        self.assertEqual('sweep_local_clear_progress', blocked['path_outcome'])
        self.assertNotIn('matches_order', blocked)
        self.emit('chosen', '|kind=move|unit=100|x=400|y=0|z=0|move_planner=mission|history_before=1560|accepted=False')
        text = '\n'.join(self.logs)
        self.assertIn('response=rejected', self.reports(text)[1])
        self.assertIn('response=unmatched', self.reports(text.replace('|x=400', '|x=401'))[1])
        for before, after in (('v163', 'v162'), ('unit=100 history=', 'unit=99 history='),
                              ('history_before=1560', 'history_before=1561'), ('history=1560 first', 'history=1559 first'),
                              ('sweep_query=shared_other', 'sweep_query=failed'), ('sweep_end=400,0,0', 'sweep_end=400'),
                              ('sweep_probes_left=5', 'sweep_probes_left=6'), ('sweep_goal_z=0 sweep_end', 'sweep_goal_z=1 sweep_end'),
                              ('sweep_local_probes=1', 'sweep_local_probes=0'), ('sweep_end=', 'unused=')):
            self.assertIn(before, text)
            self.assertNotIn('sweep_partners', self.reports(text.replace(before, after))[0], after)

    def recorded_trial(self, planner, actor, outcome):
        """Round-trip the maximum-width trace through the marker queue and physical log line."""
        f = self.f
        query = planner.DescribeSweepTrial()
        f.trace_option(actor, 2147483647, outcome, query, 48, 6)
        fixture = recording.RecorderBudgetTests()
        fixture.setUp()
        lines, uc = fixture.install_recorder(12)
        uc.update(SessionID="2026-12-31_23-59-59-999_2147483647", Sequence=99484, MaxRecords=100000,
                  Decision=2147483647)
        fixture.recorder.QueueRoutineOverwatchMarker(*f.stop_markers[-1])
        self.assertFalse(lines)
        fixture.recorder.FlushRoutineOverwatchMarkers()
        line, = lines
        wrapped = "[123456.78] AutoplayXCom2: " + line + "\r\n"
        self.assertLess(len(wrapped.encode("ascii")), 1024)
        record = LOG.parse_record(wrapped)
        self.assertEqual(f.stop_markers[-1], (record["kind"], record["details"]))
        return LOG.marker_details(record)

    def test_conservative_width_through_deferred_recorder(self):
        """Overestimate all counter widths simultaneously and preserve the tail after queue/flush."""
        f = self.f
        f.cemetery_squad()
        totals = sweep.endpoint_counts()
        for key in vars(totals):
            if key != "ShortEnds":
                setattr(totals, key, 48)
        f.note_short(totals, False, "delay")
        f.note_short(totals, True, "separate")
        f.note_short(totals, True, "exposure")
        f.note_short(totals, True, "separate")
        suffix = f.describe_ends(totals, 48)
        coord = -2147483648
        goal = NS(X=coord, Y=coord, Z=coord)
        actor = NS(Soldier=NS(ObjectID=2147483647), FailedGoal=goal, FirstReason="sweep_native_path_unavailable")
        reason = "sweep_local_contact_rejected_-1_visible_object_snapshot_truncated"
        planner = f.new_planner()
        planner.SweepSampled, planner.SweepProbed = 48, 6
        planner.Trial.Query = f"sweep_query=shared_other sweep_goal_x={coord} sweep_goal_y={coord} sweep_goal_z={coord}"
        planner.Trial.LocalReason = reason
        trace = planner.Trial.Trace
        trace.Tiles.extend([Tile(100), Tile(200), Tile(101)])
        trace.Probes, trace.Outcome, trace.EndpointSummary, trace.StepOutcome = 3, reason, suffix, "failed"
        fields = self.recorded_trial(planner, actor, reason)
        self.assertEqual("shared_other", fields["sweep_query"])
        self.assertEqual("6", fields["sweep_probes_left"])
        self.assertEqual("failed", fields["sweep_step"])
        self.assertEqual("3", fields["sweep_short_sampled"])
        self.assertEqual("3", fields["sweep_short_probes"])
        self.assertEqual("separate,exposure,separate", fields["sweep_short_ends"])
        self.assertEqual(dict.fromkeys(REASONS, 48), counts(fields))
        # A local success carries coordinates even if the controller later vetoes the order.
        end = f"{coord},{coord},{coord}"
        planner.Trial.Query += " sweep_end=" + end
        planner.Trial.LocalReason = "sweep_local_clear_progress"
        fields = self.recorded_trial(planner, actor, "sweep_retry_controller_rejected")
        self.assertEqual(end, fields["sweep_end"])
        self.assertEqual("6", fields["sweep_probes_left"])
