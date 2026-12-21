"""#448. Replay the pre-stop Sweep controller with known two-dimensional cache entries."""
from itertools import permutations, product
from math import hypot, sqrt
import unittest

import test_map_sweep_fallback_v57 as sweep
import test_sweep_progress_v127 as progress
from test_sweep_endpoints_v126 import counts

Tile = sweep.Tile
FORWARD = (1, 2, 3)
BEHIND = range(20001, 20093)  # Keep row coordinates 50 and 51 available for the threshold test.


def grid():
    """Give 95 distinct cells IDs outside the fixture's marker, goals and row coordinates."""
    behind = [(x, y) for x, y in product(range(-9, 1), range(-9, 10))
              if 0 < max(-x, abs(y)) + min(-x, abs(y)) * (sqrt(2) - 1) <= 9]
    behind.sort(key=lambda t: hypot(*t))
    return dict(zip(FORWARD, [(1, 0), (1, -1), (1, 1)])) | dict(zip(BEHIND, behind))


POINTS = grid()


def distance(a, b):
    """Use grid distances for local IDs and the fixture's original scale for the goals."""
    x, y = POINTS.get(a, (a / 100, 0))
    u, v = POINTS.get(b, (b / 100, 0))
    return hypot(x - u, y - v)


def layout(order=FORWARD, gap=True):
    """Place the approaches at odd or even indices of the same distinct cache list."""
    cells = list(BEHIND)
    for index, cell in enumerate(order):
        cells.insert(2 * index + int(gap), cell)
    return cells


class ThirdDiagonalTests(unittest.TestCase):
    """Keep the original controller accounting checks and control only native data."""

    def setUp(self):
        """Start after the usual marker and primary Sweep failures."""
        self.gate = progress.SweepProgressTests()
        self.gate.setUp()
        f = self.f = self.gate.f
        f.mobility = 9
        f.env["TileDistance"] = distance
        f.cost_read.side_effect = lambda t: distance(t, 0)
        f.reachability.side_effect = lambda t: t in POINTS
        f.native_build.side_effect = self.one_step

    @staticmethod
    def one_step(end, path):
        """Supply a direct cache route for a neighboring destination only."""
        if end not in FORWARD:
            return False
        path.extend([Tile(0), end])
        return True

    def insertions(self, initial, gap):
        """Apply the production gap sampler to a controlled, evenly interleaved cache."""
        samples = sweep.UCArray(map(Tile, initial))
        tiles = sweep.UCArray([Tile(0)] * (2 * len(samples) - 1))
        tiles[::2] = samples
        tiles[1:2 * len(gap):2] = map(Tile, gap)
        trace = sweep.short_trace()
        self.f.short_sample(tiles, Tile(0), Tile(1100), Tile(12000), 4.5, samples, trace)
        self.assertEqual(len(initial), len(samples))
        self.assertLessEqual(len(trace.Tiles), len(samples) // 4)
        return trace.Tiles, samples

    def test_quarter_limit_and_protected_slots(self):
        """Keep two full-tile insertions and admit only a fractional third into spare space."""
        self.f.bind_stop_planner()
        for size in range(4, 49):
            with self.subTest(size=size):
                inserted, _ = self.insertions([-100] * size, FORWARD)
                self.assertEqual(list(FORWARD[:size // 4]), inserted)
        self.assertEqual([400, 300], self.insertions([-100] * 12, [200, 400, 300])[0])
        self.assertEqual([400, 300, 2], self.insertions([-100] * 12, [2, 200, 400, 300, 3])[0])
        protected = list(range(101, 110))
        for last in (51, 50, 101):
            with self.subTest(last=last):
                initial = [-100, -200] + protected + [last]
                inserted, cells = self.insertions(initial, FORWARD)
                expected = [1, 2] if last == 51 else [1, 2, 3]
                self.assertEqual(expected, inserted)
                self.assertEqual([1, 2] + protected + [51 if last == 51 else 3], cells)

    def verify_masks(self, cells, neighbors, gap):
        """Try every hazard mask and check the chosen route, work limits and trace together."""
        f = self.f
        moves = 0
        for mask in range(1 << len(neighbors)):
            f.hazard_tiles = {t for i, t in enumerate(neighbors) if mask & (1 << i)}
            safe = set(FORWARD) - f.hazard_tiles
            f.solver.reset_mock()
            f.cache.GetAllPathableTiles.reset_mock()
            f.native_build.reset_mock()
            _, path, _, evidence, chosen, ticket, _ = self.gate.decide(cells)
            f.solver.assert_called_once()
            f.cache.GetAllPathableTiles.assert_called_once()
            row, = self.gate.fields
            self.assertEqual(48, int(row["sweep_local_sampled"]))
            self.assertEqual(len(safe), int(row["sweep_ranked"]))
            self.assertEqual(3 - len(safe), counts(row)["hazard"])
            self.assertEqual(3 if gap else 0, int(row["sweep_short_sampled"]))
            self.assertEqual(int(gap and bool(safe)), int(row["sweep_short_probes"]))
            self.assertEqual(int(bool(safe)), f.native_build.call_count)
            if gap:
                labels = row["sweep_short_ends"].split(",")
                self.assertEqual(3, len(labels))
                self.assertEqual(len(safe), labels.count("ranked"))
                self.assertEqual(3 - len(safe), labels.count("hazard"))
            if not safe:
                self.assertFalse(path)
                continue
            self.assertTrue(chosen and not ticket)
            self.assertEqual(2, len(path))
            self.assertEqual(0, path[0])
            self.assertIn(path[-1], safe)
            if 1 in safe:
                self.assertEqual(1, path[-1])
            self.assertIn("route_source=sweep_stop_step", evidence)
            moves += 1
        return moves

    def test_all_orders_and_hazards(self):
        """All six orders must find the safe exit both inside the sample and between indices."""
        self.gate.bind(turn=7)
        self.assertEqual(95, len(set(POINTS.values())))
        for gap in (False, True):
            total = 0
            for order in permutations(FORWARD):
                with self.subTest(order=order, gap=gap):
                    total += self.verify_masks(layout(order, gap), FORWARD, gap)
            self.assertEqual(42, total)

    def test_eight_neighbors_with_repeated_fill(self):
        """Check all 256 masks with duplicate non-progressing cells between the neighbors."""
        self.gate.bind(turn=7)
        ids = {point: key for key, point in POINTS.items()}
        neighbors = [ids[p] for p in product((-1, 0, 1), repeat=2) if p != (0, 0)]
        cells = [ids[-1, 0]] * 95
        cells[1:16:2] = neighbors
        self.assertEqual(224, self.verify_masks(cells, neighbors, True))

    def test_path_veto_history_and_partner_priority(self):
        """Keep the third option behind ordinary routes and check every intermediate tile."""
        f = self.f
        self.gate.bind()
        partner = f.sweep_partner(100, [-100], start=-300)
        f.hazard_tiles = {1, 2}
        # For a two-actor share use 47 cells so each odd index is again a gap.
        self.assertEqual([-300, -200, -100], self.gate.decide(layout()[:47], [partner])[1])
        self.assertIs(partner.unit, f.stop_selection[0])
        self.assertEqual("held", self.gate.fields[0]["sweep_step"])
        f.native_build.assert_not_called()
        f.native_build.side_effect = f.build_blue
        f.forced_path = [Tile(0), Tile(1), Tile(3)]
        self.assertFalse(self.gate.decide(layout())[1])
        row, = self.gate.fields
        self.assertEqual("hazard,hazard,ranked", row["sweep_short_ends"])
        self.assertEqual(45, counts(row)["progress"])
        self.assertEqual("sweep_local_unsafe_step", row["sweep_short_outcome"])
        f.forced_path = [Tile(0), Tile(3)]
        for enabled in (False, True):
            f.stop_state.bEnabled = enabled
            self.assertFalse(self.gate.decide(layout(), fresh=False)[1])
        f.native_build.assert_called_once()
        self.assertEqual(2, f.cache.GetAllPathableTiles.call_count)
        f.stop_ap = 1
        self.assertFalse(self.gate.decide(layout())[1])
        f.native_build.assert_called_once()
        f.stop_ap = 2
        self.assertEqual([0, 3], self.gate.decide(layout())[1])

    def test_return_memory(self):
        """A third approach back to a recently visited tile must still lose to staying."""
        f = self.f
        f.route_tempo = f.route.tempo_memory(Tile(-1200), Tile(3), unit_id=f.unit.ObjectID)
        self.gate.bind(turn=2)
        f.hazard_tiles = {1, 2}
        self.assertFalse(self.gate.decide(layout())[1])
        self.assertEqual("hazard,hazard,gain", self.gate.fields[0]["sweep_short_ends"])
        f.native_build.assert_not_called()
