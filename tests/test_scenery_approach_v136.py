"""#468. Run the approach, AP, blast and XCOM route readers on controlled geometry."""
from types import SimpleNamespace as NS
import unittest

import test_blast_bounds_v92 as blast
import test_flank_route as ground
from test_flank_route import Tile
from test_live_unit_stats import UCArray
from test_ready_explosion_move import new_snapshot


def point(tile):
    """Use the ground reader's immutable coordinates for any test tile."""
    return Tile(tile.X, tile.Y, tile.Z)


class SceneryApproachTests(unittest.TestCase):
    """Keep the contact, prop, two landing choices and ordinary AP budget fixed."""

    def setUp(self):
        """Only the multi-target world effect on a miss can threaten this prop."""
        self.fx = blast.BlastChoiceTests()
        self.fx.setUp()
        self.foe = self.fx.enemy
        self.foe.enemy.TileLocation = Tile(11)
        self.fx.origin = Tile(4)
        self.fx.template.AbilityToHitCalc.bMeleeAttack = True
        self.fx.template.AbilityMultiTargetStyle.ConeEndDiameter = 480
        self.fx.template.AbilityTargetEffects = UCArray()
        effect = self.foe.ranged_damage
        effect.EnvironmentalDamageAmount = 15
        effect.bApplyToWorldOnHit = effect.bApplyOnMiss = False
        effect.bApplyToWorldOnMiss = True
        self.fx.install(Tile(2), Tile(6))
        self.anchor = Tile(7)

    def probes(self):
        """Return the destination of every actual path query in order."""
        return [point(call.args[4]) for call in self.fx.route.Read.call_args_list]

    def prepare(self):
        """Start a decision with fresh blast bounds and the production budgets."""
        self.fx.route.Read.reset_mock()
        self.fx.snapshot = new_snapshot()
        self.fx.uc.ReadDecisionExplosionBounds(self.fx.unit, UCArray(), self.fx.snapshot)

    def ground_route(self, observer, enemy, index, start, dest, path, cost, contacts):
        """Expose one supported detour and optionally a longer way to the anchor."""
        reader = self.reader
        reader.destination = tile = point(dest)
        reader.impassable.clear()
        diagonal = 135.7645 / 96
        if tile == self.alternate:
            reader.set_route([start] + [Tile(x, tile.Y) for x in range(10, 5, -1)], 4 + diagonal)
        elif tile == self.anchor and self.failure == "dash":
            reader.set_route([start, Tile(11, -1), Tile(10, -2), Tile(9, -2),
                              Tile(8, -2), Tile(7, -1), self.anchor], 4 + 2 * diagonal)
        else:
            reader.impassable.add(tile)
        status, _, travel, reason = reader.read(history=index)
        self.assertEqual("tile_blocked" if reader.impassable else "supported", reason)
        return status, travel

    def test_e2e_mirrored_detour_preserves_one_ap_for_the_cone(self):
        """Run the production ground reader with supplied ordinary edges and solver cost."""
        self.reader = ground.FlankRouteTests()
        self.reader.setUp()
        self.reader.origin = self.reader.enemy.TileLocation = self.foe.enemy.TileLocation
        self.reader.history_index = self.foe.history_index
        self.fx.route.Read.side_effect = self.ground_route
        self.foe.sight.side_effect = lambda src, *_: self.failure != "blind" or point(src) != self.anchor
        for side in (-1, 1):
            self.alternate = Tile(6, side)
            for failure in ("blocked", "blind", "dash"):
                with self.subTest(side=side, failure=failure):
                    self.failure = failure
                    self.prepare()
                    self.assertEqual((True, [0, -4]), self.fx.choose({5:18, -4:9}))
                    calls = self.probes()
                    self.assertEqual(0 if failure == "blind" else 1, calls.count(self.anchor))
                    self.assertEqual(self.alternate, calls[-1])
                    self.assertEqual(len(set(calls)), len(calls))
                    self.assertEqual(22, self.fx.risk(Tile(5)))
                    self.assertEqual(0, self.fx.risk(Tile(-4)))
                    self.assertEqual([40], self.fx.snapshot.ThreatenedIDs)
                    self.assertEqual(calls, self.probes())
                    self.assertEqual(12 - len(calls), self.fx.snapshot.RemainingPaths)

    def test_single_sample_filters_before_spending_the_last_path(self):
        """Never query the prop, current position, hidden or unreachable tiles."""
        self.prepare()
        self.fx.snapshot.RemainingPaths = 1
        self.fx.uc.FullIntel.CanPlanAtTile = lambda _, dest: point(dest) != Tile(6, -1)
        self.foe.sight.side_effect = lambda src, *_: point(src) != Tile(6, 0)
        self.fx.route.Read.return_value = (1, 5.42)

        def sample(dest):
            """Read a single candidate for the one-point cone."""
            return self.fx.uc.ReadApproachFrom(self.fx.unit, self.foe.enemy, self.foe.movement,
                                               self.fx.origin, dest, 288, 6, 2, 1, self.fx.snapshot)

        for tile in (self.fx.origin, self.foe.enemy.TileLocation, Tile(3), Tile(7, 1), Tile(6, -1), Tile(6)):
            self.assertEqual(0, sample(tile))
        self.fx.route.Read.assert_not_called()
        self.assertEqual(1, sample(Tile(6, 1)))
        self.assertEqual(0, self.fx.snapshot.RemainingPaths)
        self.assertEqual(0, sample(Tile(6, -1)))
        self.assertEqual(-1, sample(self.anchor))
        self.assertEqual([Tile(6, 1)], self.probes())

    def test_nearby_enemy_and_prop_do_not_become_approach_tiles(self):
        """A blocked standing line leaves only the distinct neighbors on this floor."""
        self.fx.route.Read.return_value = (0, 0)
        for start in (Tile(5), Tile(6)):
            with self.subTest(start=start):
                self.foe.enemy.TileLocation = start
                self.foe.sight.side_effect = lambda src, *_: point(src) != start
                self.prepare()
                self.assertEqual(0, self.fx.uc.EnemyOpportunity(
                    self.fx.unit, self.foe.enemy, self.fx.origin, self.fx.snapshot))
                center = start.X - 1
                expected = {Tile(x, y) for x in range(center - 1, center + 2) for y in (-1, 0, 1)}
                expected -= {start, self.fx.origin}
                self.assertEqual(expected, set(self.probes()))
                self.assertEqual(len(expected), len(self.probes()))
                self.assertEqual(12 - len(expected), self.fx.snapshot.RemainingPaths)

    def test_no_follow_up_does_not_demote_the_better_route(self):
        """No permitted action, sight, AP or evidence means no forecast from this enemy."""
        for case in ("disabled", "blind", "two_ap", "unknown", "blocked", "dash"):
            with self.subTest(case=case):
                self.prepare()
                self.foe.ranged_damage.bApplyToWorldOnMiss = case != "disabled"
                self.foe.sight.return_value = case != "blind"
                self.foe.action_cost.iNumPoints = 2 if case == "two_ap" else 1
                self.fx.route.Read.return_value = {"unknown": (-1, 1), "blocked": (0, 1),
                                                   "dash": (1, 6.01)}.get(case, (1, 4))
                self.assertEqual((True, [0, 5]), self.fx.choose({5:18, -4:9}))
                self.assertEqual(0, self.fx.risk(Tile(5)))
                self.assertEqual([40], self.fx.snapshot.CheckedIDs)
                expected = [] if case in ("disabled", "blind", "two_ap") else [
                    self.anchor, Tile(6, -1), Tile(6), Tile(6, 1)]
                self.assertEqual(expected, self.probes())

    def test_shared_budget_distinguishes_last_success_from_unresolved(self):
        """Four props share 12 path reads. Cache uncertain risk separately from a hit."""
        for key in (41, 42, 43):
            self.fx.install(Tile(2), Tile(6), object_id=key)
        self.prepare()
        self.fx.route.Read.side_effect = [(0, 0)] * 11 + [(1, 5.42)]
        issue = NS(value="")
        cost = self.fx.uc.InspectRiskAtTile(self.fx.unit, Tile(5), self.foe.known, 6,
                                            self.fx.snapshot, issue)
        self.assertEqual((42, "explosive_cover_limit"), (cost, issue.value))
        self.assertEqual([40, 41], self.fx.snapshot.CheckedIDs)
        self.assertEqual([42], self.fx.snapshot.ThreatenedIDs)
        self.assertEqual([43], self.fx.snapshot.UnresolvedIDs)
        self.assertEqual(0, self.fx.snapshot.RemainingPaths)
        self.assertEqual(22, self.fx.risk(Tile(5), standing=True))
        self.assertEqual(42, self.fx.risk(Tile(6)))
        self.assertEqual(12, len(self.probes()))

    def test_changed_history_interrupts_neighbor_search(self):
        """A native path callback invalidating the frame cannot authorize another probe."""
        def invalidate(*args):
            """Advance the observed frame while reading the first candidate."""
            self.fx.actor.history.index += 1
            return 0, 0

        self.prepare()
        self.fx.route.Read.side_effect = invalidate
        issue = NS(value="")
        cost = self.fx.uc.InspectRiskAtTile(self.fx.unit, Tile(5), self.foe.known, 6,
                                            self.fx.snapshot, issue)
        self.assertEqual((42, "explosive_cover_unavailable"), (cost, issue.value))
        self.assertEqual([self.anchor], self.probes())
        self.assertEqual([], self.fx.snapshot.ThreatenedIDs)
        self.assertEqual(0, self.fx.risk(Tile(5), standing=True))
