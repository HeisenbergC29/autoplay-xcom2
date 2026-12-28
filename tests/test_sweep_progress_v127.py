"""#446. Exercise the final Sweep decision with controlled cache geometry, never a native dispatch."""
from math import hypot, sqrt
from types import SimpleNamespace as NS
import unittest

import test_map_sweep_fallback_v57 as sweep
from test_sweep_endpoints_v126 import counts, LOG

Tile = sweep.Tile
DIAGONAL = Tile(101)


def distance(a, b):
    """Add (1,1) to the row fixture, where 100 coordinate units are one tile."""
    ax, ay = (1, 1) if a == DIAGONAL else (a / 100, 0)
    bx, by = (1, 1) if b == DIAGONAL else (b / 100, 0)
    return hypot(ax - bx, ay - by)


class SweepProgressTests(unittest.TestCase):
    """Use actual pre-stop controller and planner bodies with explicit game doubles."""

    def setUp(self):
        """Begin after genuine false returns from the fixture's marker and first long query."""
        f = self.f = sweep.MapSweepRecoveryTests()
        f.setUp()
        self.original = f.failed_primary(False)
        f.env["TileDistance"] = distance
        f.cost_read.side_effect = lambda t: distance(t, 0)

    def bind(self, visited=(), turn=2):
        """Bind the final gate once, preserving claims when only the toggle changes."""
        self.run_gate = self.f.bind_stop_decision(self.original.primary_reason, visited, turn)

    def decide(self, tiles, partners=(), fresh=True, **context):
        """Run one complete gate, checking accounting and normal A* ownership."""
        f = self.f
        f.local_tiles = list(map(Tile, tiles))
        if fresh:
            f.stop_history += 1
            f.stop_frame = object()
        f.stop_markers.clear()
        before = f.solver.call_count
        result = self.run_gate(f.unit, self.original.failed_goal, f.stop_history, 2, True,
                               *self.original.remaining, partners=partners, **context)
        self.assertLessEqual(f.solver.call_count - before, 1)
        self.fields = []
        left, probes = 48, 6
        for kind, details in f.stop_markers:
            self.assertEqual("sweep_stop_alternative", kind)
            data = LOG.marker_details({"details": details})
            self.fields.append(data)
            if "sweep_local_sampled" not in data:
                continue
            n = int(data["sweep_local_sampled"])
            if n:
                self.assertEqual(n, sum(counts(data).values()) + int(data["sweep_ranked"]))
                self.assertLessEqual(int(data["sweep_local_probes"]), int(data["sweep_ranked"]))
            left -= n
            probes -= int(data["sweep_local_probes"])
            self.assertEqual((left, probes), (int(data["sweep_samples_left"]), int(data["sweep_probes_left"])))
            self.assertGreaterEqual(min(left, probes), 0)
        self.assertEqual(len(set(d["unit"] for d in self.fields)), len(self.fields))
        return result

    def test_gain_against_staying_and_memory(self):
        """Bound the gain comparison and reject returns even with a small remaining penalty."""
        f = self.f
        f.route_tempo = f.route.tempo_memory(Tile(-1200), Tile(100), unit_id=99)
        self.bind(visited=(Tile(200),))
        self.assertTrue(f.worth_step(1, 1, 1, 4.5, 0, 0, 2.75, 0))
        self.assertTrue(f.worth_step(0.75, 1.5, 4.5, 4.5, 0, 0, 1, 0))
        for index, value in ((0, 0.5), (0, -1), (1, 4.6), (2, 0), (2, 4.6),
                             (5, 0.1), (6, 0.99), (7, 0.1)):
            args = [1, 1, 1, 4.5, 0, 0, 2.75, 0]
            args[index] = value
            self.assertFalse(f.worth_step(*args))
        self.assertFalse(self.decide([100, 200, -100, 0])[1])
        self.assertEqual(1, counts(self.fields[0])["gain"])
        self.assertEqual(1, counts(self.fields[0])["block"])
        f.native_build.assert_not_called()

    def test_straight_and_diagonal_in_sample_and_gap(self):
        """Both examples require the actual one-AP path and leave the second AP uncommitted."""
        f = self.f
        self.bind()
        for end in (Tile(100), DIAGONAL):
            for gap in (False, True):
                with self.subTest(end=end, gap=gap):
                    f.hazard_tiles = {Tile(100)} if end == DIAGONAL else set()
                    f.forced_path = [Tile(0), end]
                    tiles = [Tile(-100)] * 95 if gap else [end]
                    if gap:
                        tiles[1] = end
                    f.cache.GetAllPathableTiles.reset_mock()
                    f.native_build.reset_mock()
                    chosen, path, score, evidence, move, ticket, marker = self.decide(tiles)
                    self.assertEqual((True, [0, end], True, False, -1200), (chosen, path, move, ticket, marker))
                    self.assertAlmostEqual(20 + 3 * (11 - distance(1100, end)) - 0.25 * distance(0, end), score)
                    self.assertIn("route_source=sweep_stop_step", evidence)
                    self.assertEqual("verified", self.fields[0]["sweep_step"])
                    self.assertEqual(str(int(gap)), self.fields[0]["sweep_short_probes"])
                    self.assertEqual("sweep_step_clear", self.fields[0]["outcome"])
                    self.assertFalse(self.decide(tiles, fresh=False)[1])
                    self.assertNotIn("sweep_step", self.fields[0])
                    f.native_build.assert_called_once()
                    f.cache.GetAllPathableTiles.assert_called_once()
        self.assertAlmostEqual(11 - sqrt(101), f.local_progress(11, 120, distance(1100, DIAGONAL), 119))
        self.assertEqual(-1, f.replace_slot(sweep.UCArray(map(Tile, (500, 600, 700, 800))),
                                            Tile(0), Tile(1100), Tile(12000), 4.5, True))

    def test_regular_routes_precede_the_entire_step_pass(self):
        """Never spend an earlier actor's spare path before the last ordinary approach."""
        f = self.f
        self.bind()
        partner = f.sweep_partner(100, [200])
        self.assertEqual([-100, 0, 100, 200], self.decide([100], [partner])[1])
        self.assertIs(partner.unit, f.stop_selection[0])
        f.native_build.assert_not_called()
        self.assertEqual("held", self.fields[0]["sweep_step"])
        self.assertEqual("0", self.fields[0]["sweep_local_probes"])
        partner.cache.BuildPathToTile.side_effect = lambda *_: False
        self.assertEqual([0, 100], self.decide([100], [partner])[1])
        self.assertIs(f.unit, f.stop_selection[0])
        self.assertEqual("verified", self.fields[0]["sweep_step"])
        self.assertEqual("4", self.fields[-1]["sweep_probes_left"])
        self.assertEqual(2, f.cache.GetAllPathableTiles.call_count)
        self.assertEqual(2, partner.cache.GetAllPathableTiles.call_count)
        self.assertEqual([0, 100, 200], self.decide([100, 200])[1])
        self.assertEqual("held", self.fields[0]["sweep_step"])
        self.assertEqual([100, 200], [c.args[0] for c in f.native_build.call_args_list])

    def test_lost_point_before_deferred_step(self):
        """Keep the original held step separate from lost eligibility after a partner's probe."""
        f = self.f
        self.bind()
        f.route.fixture.detectors[3].TileLocation = Tile(-12100)
        partner = f.sweep_partner(100, [200])

        def missing_path(*args):
            """Drop the first soldier's available AP before the second pass."""
            f.stop_ap = 1
            return False

        partner.cache.BuildPathToTile.side_effect = missing_path
        self.assertFalse(self.decide([100], [partner])[1])
        f.native_build.assert_not_called()
        markers = [dict(seq=i, details=d) for i, (_, d) in enumerate(f.stop_markers, 2)]
        owner, other = LOG.EVIDENCE.sweep_partners(markers, f.stop_history, 1, {})
        self.assertEqual(('sweep_step_held', 'sweep_retry_not_qualified'), (owner['path_outcome'], owner['outcome']))
        self.assertEqual(('shared_other', 1), (other['query'], other['probes']))

    def test_spare_probes_and_unchanged_failure(self):
        """Six soldiers, one pool, one extra long query. The last soldier can still win."""
        f = self.f
        self.bind()
        # All five partners prefer a different second goal. They still
        # share the existing six path builds across both passes.
        f.route.fixture.detectors[3].TileLocation = Tile(-12100)
        partners = [f.sweep_partner(i, [0, 10, 20, 30] * 16) for i in range(100, 105)]
        caches = [f.cache] + [p.cache for p in partners]
        for cache in caches[:-1]:
            cache.BuildPathToTile.side_effect = lambda *_: False
        # These cache entries are deliberately dense. Only the last actor has a valid path.
        def last_route(end, path):
            """Only the final cache returns a route between the supplied fixture coordinates."""
            path.extend([Tile(-100), end])
            return True

        partners[-1].cache.BuildPathToTile.side_effect = last_route
        tiles = [100, 110, 120, 130] * 16
        selected = self.decide(tiles, partners)
        self.assertIs(partners[-1].unit, f.stop_selection[0])
        self.assertTrue(selected[1])
        self.assertEqual(6, len(self.fields))
        self.assertEqual(["1"] * 6, [d["sweep_local_probes"] for d in self.fields])
        self.assertEqual(["failed"] + ["shared_other"] * 5, [d["sweep_query"] for d in self.fields])
        self.assertEqual(("0", "0"), (self.fields[-1]["sweep_samples_left"], self.fields[-1]["sweep_probes_left"]))
        for cache in caches:
            cache.GetAllPathableTiles.assert_called_once()
            cache.BuildPathToTile.assert_called_once()
        partners[-1].cache.BuildPathToTile.side_effect = lambda *_: False
        self.assertFalse(self.decide(tiles, partners)[1])
        f.stop_state.bEnabled = False
        self.assertFalse(self.decide(tiles, partners, fresh=False)[1])
        f.stop_state.bEnabled = True
        self.assertFalse(self.decide(tiles, partners, fresh=False)[1])
        for cache in caches:
            self.assertEqual(2, cache.GetAllPathableTiles.call_count)
            self.assertEqual(2, cache.BuildPathToTile.call_count)

    def test_full_path_and_final_claim(self):
        """A low-gain endpoint must pass intermediate risks, AP, native legality and current history."""
        f = self.f
        self.bind()
        middle = Tile(50)
        f.forced_path = [Tile(0), middle, Tile(100)]
        for fault in ("hazard", "delayed", "unknown", "blast", "cover", "exposure", "cost",
                      "concealment", "contact", "build", "ap", "illegal", "off", "history"):
            with self.subTest(fault=fault):
                f.stop_state.bEnabled = f.stop_legal = True
                f.stop_ap = 2
                f.hazard_tiles = {middle} if fault == "hazard" else set()
                f.cover = {middle: 1} if fault == "cover" else {}
                f.ready_bounds = [middle, middle] if fault == "blast" else []
                f.route.fixture.detectors[1].GetVisibilityRadius = lambda: -1 if fault == "contact" else 300
                f.risk = {middle: 1} if fault == "exposure" else {}
                f.cost_read.side_effect = lambda t: 4.6 if t == middle and fault == "cost" else distance(t, 0)
                f.concealment_risk = fault == "concealment"
                f.unit.IsConcealed = lambda: f.concealment_risk
                f.stop_state.DetonationDecisionHistory = f.stop_history + 1
                f.stop_state.DetonationHazards = NS(ReadDelayedRisk=lambda t:
                    (int(fault == "delayed" and t == middle), 0, 0, int(fault != "unknown" or t != middle)))

                def build(end, path):
                    """Trigger live changes after ranking and before the handoff."""
                    if fault == "ap":
                        f.stop_ap = 1
                    if fault == "illegal":
                        f.stop_legal = False
                    if fault == "off":
                        f.stop_state.bEnabled = False
                    if fault == "history":
                        f.stop_frame = object()
                    return fault != "build" and f.build_blue(end, path)

                f.native_build.side_effect = build
                result = self.decide([100])
                self.assertFalse(result[1])
                self.assertTrue(f.no_plan.stop_gate(best=result[2], have=result[0]))
                self.assertEqual("1", self.fields[0]["sweep_local_probes"])
                if fault == "contact":
                    self.assertIn("visibility_radius_unknown", self.fields[0]["outcome"])
                if fault in ("off", "history"):
                    self.assertEqual("sweep_retry_controller_rejected", self.fields[0]["outcome"])
                else:
                    self.assertEqual("failed", self.fields[0]["sweep_step"])
