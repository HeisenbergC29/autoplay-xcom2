"""#444. Replay real Sweep checks with controlled native tiles, then read the queued marker."""
from types import SimpleNamespace as NS
from unittest.mock import Mock, call
import unittest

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
        planner.Trial.Query = f"sweep_query=shared_goal sweep_goal_x={coord} sweep_goal_y={coord} sweep_goal_z={coord}"
        planner.Trial.LocalReason = reason
        trace = planner.Trial.Trace
        trace.Tiles.extend([Tile(100), Tile(200), Tile(101)])
        trace.Probes, trace.Outcome, trace.EndpointSummary, trace.StepOutcome = 3, reason, suffix, "failed"
        query = planner.DescribeSweepTrial()
        f.trace_option(actor, 2147483647, reason, query, 48, 6)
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
        fields = LOG.marker_details(record)
        self.assertEqual("6", fields["sweep_probes_left"])
        self.assertEqual("failed", fields["sweep_step"])
        self.assertEqual("3", fields["sweep_short_sampled"])
        self.assertEqual("3", fields["sweep_short_probes"])
        self.assertEqual("separate,exposure,separate", fields["sweep_short_ends"])
        self.assertEqual(dict.fromkeys(REASONS, 48), counts(fields))
