"""Execute #189's production blast read and ordinary movement selection on SDK doubles."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_map_sweep_fallback_v57 as sweep
import test_ready_explosion_attack_selection as attacks
import test_ready_explosion_melee as native
import test_routine_contact_budget_v55 as routes
from test_live_unit_stats import UCArray
from test_ui_gating import function_body


def new_snapshot():
    """Supply the UE defaults of a new decision-owned knowledge object."""
    return NS(SnapshotHistory=None, SnapshotIndex=0, SnapshotPlayerID=0, SnapshotBounds=UCArray(),
              FutureBounds=UCArray(), FutureIDs=UCArray(), FutureOrigins=UCArray(), FutureDamage=UCArray(),
              CheckedIDs=UCArray(), ThreatenedIDs=UCArray(), UnresolvedIDs=UCArray(),
              Contacts=UCArray(), bContactsRead=False, RemainingAbilities=0, RemainingPaths=0)


class ReadyExplosionMoveTests(unittest.TestCase):
    """Join the bounded reader to native prefix, local endpoint and fallback selection."""

    def setUp(self):
        """Install native path alternatives, fixed visibility and one local soldier."""
        self.reader = native.ReadyExplosionTests()
        self.reader.setUp()
        self.routes = routes.RoutineContactBudgetTests()
        self.routes.setUp()
        self.unit = self.routes.fixture.soldier(20)
        self.unit.bRemoved = self.unit.bRemovedFromPlay = False
        self.unit.GetTeam = lambda: "xcom"
        self.unit.GetAssociatedPlayerID = lambda: 1
        self.reader.history.objects[self.unit.ObjectID] = self.unit
        self.snapshot = new_snapshot()
        self.prefix = list(map(sweep.Tile, (0, -100, -200)))
        self.other = list(map(sweep.Tile, (0, -100, -300)))
        self.unit.TileLocation = self.prefix[0]

    def move(self, *, urgent="", alternatives=None, **inputs):
        """Execute the actual ordinary-read guard and route competition in ChooseMove."""
        source = self.routes.choose
        start = source.index("bCoverUrgent = ")
        urgent_assignment = source[start:source.index(";", start) + 1]
        start = source.index("if (!bCoverUrgent && !class'APX_HazardKnowledge'")
        read = source[start:source.index(";", start) + 1]
        env = dict(ShouldEvacuate=lambda _: urgent == "evac",
                   HasBleedingSquadmate=lambda _: urgent == "rescue",
                   HasActiveMissionDeadline=lambda: urgent == "deadline",
                   Goal=NS(bBerserkerSabotageGoal=urgent == "sabotage"),
                   Hazard=NS(NeedsPoisonEscape=lambda _: urgent == "escape"),
                   Cover=self.reader.uc)
        bounds = UCArray()
        routes.compile_fragment("ReadOrdinaryBounds", "UnitState,ReadyExplosionBounds,ExplosionSnapshot",
                                urgent_assignment + read, env)(self.unit, bounds, self.snapshot)
        return self.routes.choose_route(self.unit, self.prefix,
            [self.other] if alternatives is None else alternatives, [1024, 128, 512], [],
            ready_bounds=bounds, **inputs)

    def mark(self, low, high=None, *, floor=0, ready=True, object_id=40):
        """Attach a positive native damage event with configurable inclusive bounds."""
        event = self.reader.radial(native.Tile(low, 0, floor),
                                   native.Tile(low if high is None else high, 0, floor))
        return self.reader.destructible(object_id, event, ready=ready)

    def test_active_fuse_prevents_prefix_and_alternative_wins(self):
        """A legal prefix wins until its destination acquires a positive active fuse."""
        self.mark(-200, ready=False)
        self.assertEqual(self.prefix, self.move()[1])
        self.reader.history.rows[native.EFFECT_STATE].append(self.reader.fuse(40))
        self.snapshot = new_snapshot()
        self.assertEqual(self.other, self.move()[1])

    def test_local_ranking_uses_actual_landing_and_keeps_fallbacks_clear(self):
        """The cache changes the best sample's destination; the second sample wins."""
        self.mark(-200)
        samples = [list(map(sweep.Tile, (0, -250))), self.other]
        def build(tile, path):
            """Return the native endpoint, including the mismatch for the first request."""
            path[:] = self.prefix if tile == -250 else self.other
            return True
        cache = NS(BuildPathToTile=Mock(side_effect=build))
        selected = self.move(alternatives=samples, gains={-250: 99, -300: 10},
                             visualizer=NS(m_kReachableTilesCache=cache))
        self.assertEqual(self.other, selected[1])
        self.assertEqual([-250, -300], [call.args[0] for call in cache.BuildPathToTile.call_args_list])
        # An ordinary or deferred fallback cannot resurrect the rejected endpoint.
        deferred, preparation = [], []
        found, path, *_ = self.move(alternatives=[samples[0]], deferred=deferred,
                                    budget_candidate=preparation, visualizer=NS(m_kReachableTilesCache=cache))
        self.assertFalse(found)
        self.assertEqual(([], [], []), (path, deferred[0], preparation[0]))

    def test_crossing_floor_and_current_fire_are_independent(self):
        """Crossing a pending extent is legal; an existing blocking step still vetoes."""
        self.mark(-100)
        self.assertEqual(self.prefix, self.move()[1])
        self.reader.history.rows[native.DESTRUCTIBLE_STATE].clear()
        self.mark(-300, -200, floor=1)
        self.snapshot = new_snapshot()
        self.assertEqual(self.prefix, self.move()[1])
        self.mark(-200, object_id=41)
        self.snapshot = new_snapshot()
        self.assertFalse(self.move(hazards=[self.other[1]])[0])

    def test_expiration_missing_evidence_and_cap_do_not_create_a_veto(self):
        """Only observed current damage boxes can exclude a legal destination."""
        _, actor = self.mark(-200, ready=False)
        fuse = self.reader.fuse(40)
        self.reader.history.rows[native.EFFECT_STATE].append(fuse)
        self.assertEqual(self.other, self.move()[1])
        fuse.iTurnsRemaining = 0
        self.snapshot = new_snapshot()
        self.assertEqual(self.prefix, self.move()[1])
        actor.IsReadyToExplode.return_value = True
        self.reader.visibility.CanSquadSeeLocation.return_value = False
        self.snapshot = new_snapshot()
        self.assertEqual(self.prefix, self.move()[1])
        self.reader.visibility.CanSquadSeeLocation.return_value = True
        states = self.reader.history.rows[native.DESTRUCTIBLE_STATE]
        states[:0] = [None] * 256
        self.snapshot = new_snapshot()
        self.assertEqual(self.prefix, self.move()[1])
        self.assertEqual(0, len(self.snapshot.SnapshotBounds))

    def test_urgent_moves_keep_their_endpoint_and_do_not_spend_the_scan(self):
        """Evacuation, rescue, timed objectives, sabotage and poison escape stay available."""
        self.mark(-300, -200)
        for urgent in ("evac", "rescue", "deadline", "sabotage", "escape"):
            with self.subTest(urgent=urgent):
                self.assertEqual(self.prefix, self.move(urgent=urgent)[1])
        self.assertEqual(0, self.reader.history.visits[native.DESTRUCTIBLE_STATE])
        self.assertFalse(self.move()[0])

    def test_sweep_skips_unsafe_landing_and_builds_one_native_route(self):
        """Sweep can pass a ready box and land on its best remaining legal tile."""
        recovery = sweep.MapSweepRecoveryTests()
        recovery.setUp()
        path = UCArray()
        boxes = UCArray(map(sweep.Tile, (100, 200, 500, 500)))
        self.assertTrue(recovery.build(recovery.unit, recovery.visualizer, sweep.Tile(1000),
                                       UCArray(), 4, path, "", "", boxes)[0])
        self.assertEqual([0, 100, 200, 300, 400], path)
        recovery.native_build.assert_called_once()
        recovery.solver.assert_called_once()

    def test_melee_and_next_soldier_share_one_scan_even_for_empty_evidence(self):
        """Two real attack entries and a different soldier's movement share a decision."""
        for ready in (True, False):
            with self.subTest(ready=ready):
                attack = attacks.ReadyExplosionAttackSelectionTests()
                attack.setUp()
                self.reader = attack.native
                self.reader.history.objects[self.unit.ObjectID] = self.unit
                self.snapshot = new_snapshot()
                self.mark(-200, ready=ready)
                attack.combat.env["ExplosionSnapshot"] = self.snapshot
                attack.combat.choose()
                self.assertEqual(self.other if ready else self.prefix, self.move()[1])
                attack.combat.choose()
                self.assertEqual(1, self.reader.history.visits[native.DESTRUCTIBLE_STATE])

    def test_invalid_observer_and_changed_history_cannot_reuse_a_box(self):
        """Invalid state cannot seed a scan or read a preceding unit's stale result."""
        self.mark(-200)
        read = self.reader.uc.ReadDecisionExplosionBounds
        owner = self.reader.uc.ReadyExplosionPlayerID
        history = self.reader.history
        self.assertEqual(1, owner(self.unit, history))
        bounds = UCArray([1])
        read(None, bounds, self.snapshot)
        self.assertEqual(([], None), (bounds, self.snapshot.SnapshotHistory))
        read(self.unit, bounds, self.snapshot)
        self.assertEqual(2, len(bounds))
        self.unit.GetAssociatedPlayerID = lambda: 8
        self.assertEqual(0, owner(self.unit, history))
        read(self.unit, bounds, self.snapshot)
        self.assertEqual([], bounds)
        self.unit.GetAssociatedPlayerID = lambda: 1
        history.index += 1
        read(self.unit, bounds, self.snapshot)
        self.assertEqual([], bounds)
        self.assertEqual(1, history.visits[native.DESTRUCTIBLE_STATE])

    def test_controller_supplies_one_stack_local_snapshot_to_both_consumers(self):
        """The shared instance is allocated before the squad loop and passed to both planners."""
        decision = function_body(routes.CONTROLLER.read_text(encoding="utf-8-sig"), "MakeDecision")
        new = "new(self) class'APX_ExplosiveCoverKnowledge'"
        self.assertEqual(1, decision.count(new))
        self.assertLess(decision.index(new), decision.index("foreach"))
        for call in ("class'APX_CombatPlanner'.static.ChooseAction(",
                     "class'APX_MissionPlanner'.static.ChooseMove("):
            self.assertIn("ExplosionSnapshot", decision.split(call, 1)[1].split(";", 1)[0])


if __name__ == "__main__":
    unittest.main()
