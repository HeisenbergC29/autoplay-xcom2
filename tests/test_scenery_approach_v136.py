"""#468. Run the approach, AP, blast and XCOM route readers on controlled geometry."""
import unittest

import test_blast_bounds_v92 as blast
import test_flank_route as ground
from test_flank_route import Tile
from test_live_unit_stats import UCArray
from test_ready_explosion_move import new_snapshot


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

    def probes(self):
        """Return the destination of every actual path query in order."""
        return [Tile(dest.X, dest.Y, dest.Z) for call in self.fx.route.Read.call_args_list
                for dest in [call.args[4]]]

    def test_e2e_mirrored_detour_preserves_one_ap_for_the_cone(self):
        """Run the production ground reader with supplied ordinary edges and solver cost."""
        reader = ground.FlankRouteTests()
        reader.setUp()
        reader.origin = reader.enemy.TileLocation = self.foe.enemy.TileLocation
        reader.history_index = self.foe.history_index
        diagonal = 135.7645 / 96
        anchor = Tile(7)
        for side in (-1, 1):
            alternate = Tile(6, side)
            for failure in ("blocked", "blind", "dash"):
                with self.subTest(side=side, failure=failure):
                    self.fx.snapshot = new_snapshot()
                    self.fx.route.Read.reset_mock()

                    def can_see(src, target, info):
                        """Only the original approach loses sight in the blind case."""
                        return failure != "blind" or Tile(src.X, src.Y, src.Z) != anchor

                    def route(observer, enemy, index, start, dest, path, cost, contacts):
                        """Expose one supported detour and optionally a longer way to the anchor."""
                        reader.destination = tile = Tile(dest.X, dest.Y, dest.Z)
                        reader.impassable.clear()
                        if tile == alternate:
                            reader.set_route([start] + [Tile(x, side) for x in range(10, 5, -1)],
                                             4 + diagonal)
                        elif tile == anchor and failure == "dash":
                            reader.set_route([start, Tile(11, -1), Tile(10, -2), Tile(9, -2),
                                              Tile(8, -2), Tile(7, -1), anchor], 4 + 2 * diagonal)
                        else:
                            reader.impassable.add(tile)
                        status, _, travel, reason = reader.read(history=index)
                        self.assertEqual("tile_blocked" if reader.impassable else "supported", reason)
                        return status, travel

                    self.foe.sight.side_effect = can_see
                    self.fx.route.Read.side_effect = route
                    self.assertEqual((True, [0, -4]), self.fx.choose({5:18, -4:9}))
                    calls = self.probes()
                    self.assertEqual(0 if failure == "blind" else 1, calls.count(anchor))
                    self.assertEqual(alternate, calls[-1])
                    self.assertEqual(len(set(calls)), len(calls))
                    self.assertEqual(22, self.fx.risk(Tile(5)))
                    self.assertEqual(0, self.fx.risk(Tile(-4)))
                    self.assertEqual([40], self.fx.snapshot.ThreatenedIDs)
                    self.assertEqual(calls, self.probes())
                    self.assertEqual(12 - len(calls), self.fx.snapshot.RemainingPaths)
