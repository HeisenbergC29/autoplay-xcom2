"""#366. Compare potential scenery damage with active fuses in one decision."""
import unittest

import test_ready_explosion_melee as native
from test_live_unit_stats import UCArray
from test_ready_explosion_move import new_snapshot


class BlastBoundsTests(unittest.TestCase):
    """Run the production reader against independently placed SDK actors."""

    def test_diagonal_actor_outside_old_sample_is_not_a_ready_fuse(self):
        """One observed actor covers a distant corner without touching the old probes."""
        fixture = native.ReadyExplosionTests()
        fixture.setUp()
        state, _ = fixture.destructible(40, fixture.radial())
        tile = fixture.low
        old_sample = {(tile.X + x, tile.Y + y, tile.Z)
                      for x, y in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))}
        origin = state.TileLocation
        self.assertNotIn((origin.X, origin.Y, origin.Z), old_sample)
        snapshot = new_snapshot()
        snapshot.FutureBounds = UCArray()
        ready = UCArray()
        fixture.uc.ReadDecisionExplosionBounds(fixture.observer, ready, snapshot)
        self.assertEqual([], ready)
        self.assertTrue(fixture.uc.IsInReadyExplosionBounds(tile, snapshot.FutureBounds))
