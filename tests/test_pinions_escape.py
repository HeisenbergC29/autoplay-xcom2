"""Exercise the shared native-preview decision path for Blazing Pinions."""

from copy import copy
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_detonation_escape as detonation
import test_pinions_observation as pinions
from test_live_unit_stats import UCArray
from test_pending_detonation import Tile, forbidden, ref


class PinionsPreviewTests(unittest.TestCase):
    """Use the production witness methods and explicit native preview tiles."""

    def setUp(self):
        """Two distinct impact elevations have a shared exposed tile in the native result."""
        self.fixture = pinions.PinionsFixture()
        self.api = self.fixture.plan_api()
        self.first, self.second = self.fixture.positions[1:]
        self.shared = Tile(13, 21, 2)
        self.outside = Tile(13, 21, 3)
        self.outlines = {2: [self.first, self.shared], 4: [self.second, self.shared]}

        def preview(_ability, position, tiles):
            """Supply the native surface list and record the precise queried XYZ."""
            tiles.extend(self.outlines[position.Z])

        self.fixture.radius.GetValidTilesForLocation.side_effect = preview

    def capture(self, visible=(21,)):
        """Run the actual planner snapshot over the supplied public roster."""
        return self.api.PreparePlanningEstimate(1, UCArray(ref(oid) for oid in visible))

    def test_overlap_is_not_multiplied_damage_and_height_matches_native_tiles(self):
        """Two observed outlines of one cast increase overlap while damage stays nominal."""
        self.assertTrue(self.capture())
        self.assertEqual((5.5, 2, 1, 1), self.api.ReadPlanningExposure(self.shared))
        self.assertEqual((5.5, 1, 1, 1), self.api.ReadPlanningExposure(self.second))
        self.assertEqual((0, 0, 0, 1), self.api.ReadPlanningExposure(self.outside))
        calls = self.fixture.radius.GetValidTilesForLocation.call_args_list
        self.assertEqual([self.first, self.second], [call.args[1] for call in calls])
        # Executed a second set of tile queries without another native outline request.
        self.api.ReadPlanningExposure(self.shared)
        self.assertEqual(2, self.fixture.radius.GetValidTilesForLocation.call_count)

    def test_radius_metadata_and_partial_public_witnesses_are_conservative(self):
        """A hidden point or rejected native-radius declaration cannot establish clearance."""
        self.fixture.hidden_tiles = [self.second]
        self.assertTrue(self.capture())
        self.assertEqual((5.5, 1, 1, 0), self.api.ReadPlanningExposure(self.shared))
        self.assertEqual((0, 0, 0, 0), self.api.ReadPlanningExposure(self.second))
        fresh = pinions.PinionsFixture()
        fresh.radius.bUseWeaponRadius = True
        api = fresh.plan_api()
        self.assertTrue(api.PreparePlanningEstimate(1, UCArray([ref(21)])))
        self.assertEqual((0.0, 1, 1, 0), api.ReadPlanningExposure(fresh.positions[1]))
        fresh.radius.GetValidTilesForLocation.assert_not_called()

    def test_budget_and_invalid_native_tiles_keep_unknown_coverage(self):
        """One query can cover its center even when the second preview is unavailable."""
        ok, field = self.fixture.read()
        self.assertTrue(ok)
        refresh = self.fixture.helpers["RefreshPlanningField"]
        refresh(1, True, field, [1])
        self.assertEqual(1, self.fixture.radius.GetValidTilesForLocation.call_count)
        self.assertFalse(field.bPlanningComplete)
        self.assertEqual(1, self.fixture.helpers["CountPinionsOutlines"](self.shared, field))
        self.outlines[2] = [self.outside]  # The requested center is absent.
        refresh(1, True, field, [2])
        self.assertFalse(field.bPlanningComplete)
        self.assertEqual(2, self.fixture.helpers["CountPinionsOutlines"](self.shared, field))
        self.assertEqual(0, self.fixture.helpers["CountPinionsOutlines"](self.outside, field))

    def test_prior_public_outline_survives_caster_death_until_native_resolution(self):
        """Skip fresh native queries on a lost source and drain its witnessed result."""
        self.assertTrue(self.capture())
        self.fixture.visible = False
        self.fixture.source.IsAlive = Mock(return_value=False)
        self.fixture.source.FindAbility = forbidden
        self.fixture.stage2.GetSourceWeapon = forbidden
        self.fixture.frame(41)
        self.assertEqual((0, 0, 0, 0), self.api.ReadPlanningExposure(self.shared))
        self.assertTrue(self.capture(()))
        self.assertEqual((5.5, 2, 1, 0), self.api.ReadPlanningExposure(self.shared))
        self.assertEqual(2, self.fixture.radius.GetValidTilesForLocation.call_count)
        self.fixture.frame(42, self.fixture.context(202, self.fixture.positions[1:]))
        self.assertFalse(self.capture(()))
        self.assertEqual((0, 0, 0, 1), self.api.ReadPlanningExposure(self.shared))

    def test_explicit_removal_and_history_replacement_drop_previous_preview(self):
        """An expired or reloaded world cannot lend stale geometry to later moves."""
        self.assertTrue(self.capture())
        self.fixture.visible = False
        for effect in self.fixture.instances.values():
            self.fixture.objects.pop(effect.ObjectID)
        self.fixture.frame(41, NS(RemovedEffects=UCArray(ref(i) for i in self.fixture.instances)))
        self.assertFalse(self.capture(()))
        self.assertEqual((0, 0, 0, 1), self.api.ReadPlanningExposure(self.shared))
        fresh = pinions.PinionsFixture()
        api = fresh.plan_api()
        self.assertTrue(api.PreparePlanningEstimate(1, UCArray([ref(21)])))
        fresh.frame(40)
        self.assertFalse(api.PreparePlanningEstimate(1, UCArray()))
        self.assertEqual((0, 0, 0, 1), api.ReadPlanningExposure(fresh.positions[1]))

    def test_multiple_independent_casts_add_their_nominal_exposure(self):
        """Only a distinct cast, not another point in one cast, adds base damage."""
        self.assertTrue(self.capture())
        first = self.fixture.state.Fields[0]
        second = copy(first)
        second.MarkerID = 1102
        second.SourceID = 22
        self.fixture.state.Fields.AddItem(second)
        self.assertEqual((11.0, 4, 2, 1), self.api.ReadPlanningExposure(self.shared))


class PinionsEscapeDecisionTests(unittest.TestCase):
    """Evaluate the real final decision, native path check and witness together."""

    def setUp(self):
        """Share the Psi Bomb regression harness but expose a Pinions cast instead."""
        self.model = PinionsPreviewTests()
        self.model.setUp()
        self.case = detonation.DetonationDecisionTests()
        self.case.setUp()
        self.case.native.effect.bRemoved = True
        self.case.pinions = self.model.api

    def add_soldier(self, oid, origin, destination, ap=1, hp=8, *steps):
        """Offer a real reachable path with the requested AP, health and intermediate tiles."""
        unit = self.case.soldier(oid, origin, ap=ap, hp=hp, attacks=(0.0, 0.0))
        self.case.route_cache(unit, (destination, 4, *steps))
        return unit

    def test_three_endangered_units_can_leave_with_recording_disabled(self):
        """Rank alternatives across the squad even when no mission recorder is allocated."""
        self.case.controller.MissionRecorder = None
        origins = [self.model.first, self.model.shared, self.model.second]
        ends = [Tile(15,21,2), Tile(15,21,3), Tile(15,21,4)]
        first, fragile, third = [self.add_soldier(i, origin, end, 1, hp)
                                 for i, origin, end, hp in zip(range(1,4), origins, ends, (6,2,9))]
        for unit, end in zip((fragile, first, third), (ends[1], ends[0], ends[2])):
            winner, path, move, planner, *_ = self.case.decision(first, score=25)
            self.assertEqual((unit, end, True, "detonation_escape"), (winner, path[-1], move, planner))
            unit.TileLocation = end
            unit.NumActionPointsForMoving = lambda:0
        self.assertEqual([], self.case.markers)
        self.assertEqual("ordinary", self.case.decision(first, score=25)[3])

    def test_move_into_another_outline_requires_strictly_less_risk(self):
        """Allow a reduction from two outlines to one while reporting the remaining exposure."""
        unit = self.add_soldier(1, self.model.shared, self.model.second)
        winner = self.case.decision(unit, score=2)
        self.assertEqual("detonation_escape", winner[3])
        self.assertEqual(self.model.second, winner[1][-1])
        self.assertIn("estimated_damage=5.5 endpoint_damage=5.5", self.case.markers[-1])
        self.assertIn("pinions_centers_before=2 pinions_centers_end=1", self.case.markers[-1])
        # Walking from one marked tile to a different one of equal risk buys no escape.
        unit.TileLocation = self.model.first
        self.case.route_cache(unit, (self.model.second, 4))
        self.assertEqual("ordinary", self.case.decision(unit, score=2)[3])
        self.assertIn("outcome=no_path", self.case.markers[-1])

    def test_blocked_exit_and_urgent_heal_preserve_legal_winner(self):
        """A separate blocking hazard vetoes the whole route and an urgent order retains priority."""
        fire = Tile(14,21,2)
        self.case.hazards.append(fire)
        unit = self.add_soldier(1, self.model.shared, self.model.outside, 2, 2, fire)
        self.assertEqual("ordinary", self.case.decision(unit, "StandardShot", score=2)[3])
        self.assertIn("outcome=no_path", self.case.markers[-1])
        self.case.hazards.clear()
        self.assertEqual("ordinary", self.case.decision(unit, "MedikitHeal", score=140)[3])
        self.assertIn("adjusted_score=140", self.case.markers[-1])

    def test_urgent_civilian_rescue_remains_the_selected_native_move(self):
        """The existing minimum-survivor rescue can win against a valuable exit."""
        unit = self.add_soldier(1, self.model.shared, self.model.outside, 2, 2)
        rescue = [unit.TileLocation, self.model.second]
        urgent = self.case.decision(unit, score=80, path=rescue, planner="civilian_rescue", civilian_margin=0)
        self.assertEqual((rescue, True, "civilian_rescue"), urgent[1:4])
        self.assertIn("urgent_rescue=True", self.case.markers[-1])

    def test_death_without_resolution_keeps_possible_escape_then_expiry_drops_it(self):
        """Killing the actor gets no cancellation credit if previously witnessed marks remain."""
        unit = self.add_soldier(1, self.model.shared, self.model.outside, 1, 3)
        self.assertEqual("detonation_escape", self.case.decision(unit, "StandardShot", score=35)[3])
        self.model.fixture.visible = False
        self.model.fixture.source.IsAlive = Mock(return_value=False)
        self.model.fixture.frame(41)
        self.case.fixture.visible.clear()
        self.assertEqual("detonation_escape", self.case.decision(unit, score=35)[3])
        self.assertIn("confidence=unknown_coverage", self.case.markers[-1])
        self.model.fixture.frame(42, self.model.fixture.context(202, self.model.fixture.positions[1:]))
        self.assertEqual("ordinary", self.case.decision(unit, score=35)[3])

    def test_escape_endpoint_inside_psi_bomb_is_rejected(self):
        """A lower Pinions exposure cannot override the existing known Psi Bomb endpoint veto."""
        unit = self.add_soldier(1, self.model.shared, self.model.outside)
        self.case.native.effect.bRemoved = False
        self.case.native.offer_preview(self.case.native.center, self.model.outside)
        self.assertEqual("ordinary", self.case.decision(unit, score=2)[3])
        self.assertIn("outcome=no_path", self.case.markers[-1])

    def test_ordinary_move_retains_ap_at_a_safer_endpoint(self):
        """The Pinions footprint also participates in ordinary selection of a verified blue route."""
        finish = Tile(14, 21, 3)
        unit = self.add_soldier(1, self.model.outside, self.model.shared, 2, 8)
        self.case.route_cache(unit, (self.model.shared, 4), (finish, 5, self.model.shared))
        _, ingress = unit.cache.BuildPathToTile(self.model.shared)
        _, crossing = unit.cache.BuildPathToTile(finish)
        self.assertEqual(1, self.case.env["ReadDetonationPathAP"](unit.cache, crossing, 8.0, 2))
        winner = self.case.decision(unit, score=2, proposal=(ingress, 28.0, crossing, 19.0, 0))
        self.assertEqual((unit, crossing, True, "mission"), winner[:4])
        self.assertEqual(2, self.model.fixture.radius.GetValidTilesForLocation.call_count)

    def test_preparation_compares_uncapped_combined_outline_increases(self):
        """A ranking cap cannot turn a worse destination into an equal preparation choice."""
        self.case.native.effect.bRemoved = False
        self.case.native.offer_preview(self.case.native.center, self.model.first, self.model.shared)
        unit = self.add_soldier(1, self.model.outside, self.model.first)
        reference = UCArray([unit.TileLocation, self.model.first])
        proposed = UCArray([unit.TileLocation, self.model.shared])
        self.case.env["CaptureDetonationDecision"](1, 42)
        risk = self.case.env["ReadDetonationMoveIncrease"]
        self.assertAlmostEqual(11.12, risk(unit, reference)[0])
        self.assertAlmostEqual(11.87, risk(unit, proposed)[0])
        score = self.case.env["ScoreDetonationMove"]
        self.assertEqual((40.0, 40.0), (score(unit, reference, 100), score(unit, proposed, 100)))
        self.assertFalse(self.case.allows_preparation(unit, proposed, unit, reference))
        self.assertIn("outcome=preparation_rejected", self.case.markers[-1])
        self.assertTrue(self.case.allows_preparation(unit, reference, unit, proposed))
        self.assertEqual(1, self.case.native.radius.GetValidTilesForLocation.call_count)
        self.assertEqual(2, self.model.fixture.radius.GetValidTilesForLocation.call_count)
