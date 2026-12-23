"""#366. Compare potential scenery damage with active fuses in one decision."""
import math
import os
from pathlib import Path
import re
import unittest
from itertools import product
from types import SimpleNamespace as NS
from unittest.mock import Mock

import test_flank_forecast as flank
import test_ready_explosion_move as movement
import test_ready_explosion_melee as native
from test_live_unit_stats import UCArray
from test_ready_explosion_move import new_snapshot
from test_map_sweep_fallback_v57 import Tile
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CHECKS, function_body
from uc_math import load_uc_function


def bind_risks(fixture, enemy, route):
    """Run UC from native observation through the position cost, adapting struct copies and out slots."""
    source = CHECKS.without_comments(fixture.source)
    env = dict(enemy.env, **vars(fixture.uc))
    fixture.history.objects.update(enemy.objects)
    fixture.history.index = enemy.history_index
    env.update(XCOMHISTORY=fixture.history, XWORLD=NS(CanSeeTileToTile=enemy.sight),
               XComGameState_Unit=lambda unit:unit, EnemyKnowledge=env["Knowledge"],
               FullIntel=env["Intel"], Full=NS(EnableFullIntel=True), Route=route,
               Forecast=NS(**enemy.env), FMin=min, FMax=max, Abs=abs, Square=lambda n:n*n,
               CopyTile=lambda t:NS(X=t.X, Y=t.Y, Z=t.Z), Sqrt=math.sqrt,
               NewSnapshot=new_snapshot, NewIssue=NS, NewRoute=NS, eStat_HP="hp",
               ExplosiveCoverPenalty=load_uc_function(native.COVER, "ExplosiveCoverPenalty"),
               RemainingInspectionBudget=load_uc_function(native.COVER, "RemainingInspectionBudget"),
               BlastExtentsContain=load_uc_function(native.COVER, "BlastExtentsContain"))
    for kind in ("X2AbilityMultiTarget_Cone", "X2AbilityTarget_Cursor", "X2AbilityTarget_Single",
                 "X2Effect_ApplyDirectionalWorldDamage"):
        env[kind] = lambda obj, kind=kind: obj if getattr(obj, "Class", "") == kind else None

    for name in ("DamagesScenery", "SceneryReach", "InSceneryReach", "ApproachTile",
                 "ApproachMovePoints", "ReadApproachFrom", "ApproachOpportunity",
                 "EnemyOpportunity", "ObjectOpportunity", "FutureRisk",
                 "RiskAtTile", "StandingRisk", "InspectRiskAtTile"):
        signature = re.search(r"function \w+ " + name + r"\(([^)]*)\)", source)[1]
        args = ",".join(part.split()[-1] for part in signature.split(","))
        args = args.replace(",bStanding", ",bStanding=False")
        body = function_body(source, name)
        if "CoverIssue" in args:
            # Share a caller-owned output across InspectRiskAtTile, RiskAtTile and FutureRisk.
            args = args.replace(",CoverIssue", ",CoverIssue=None")
            body = "if (CoverIssue == none) CoverIssue = NewIssue();" + body.replace(
                "CoverIssue =", "CoverIssue.value =")
        body = body.replace("class'APX_FlankRoute'.static.", "Route.")
        body = body.replace("class'APX_FlankForecast'.static.", "Forecast.")
        body = body.replace("class'APX_FlankForecast'.const.Supported", "Supported")
        body = body.replace("class'APX_FullIntel'.default.", "Full.")
        body = body.replace("class'X2CharacterTemplateManager'.default.", "Character.")
        body = body.replace("new class'APX_ExplosiveCoverKnowledge'", "NewSnapshot()")
        for const, value in (("WORLD_StepSizeSquared", 9216), ("WORLD_StepSize", 96),
                             ("WORLD_FloorHeight", 64), ("WORLD_METERS_TO_UNITS_MULTIPLIER", 64)):
            body = body.replace("class'XComWorldData'.const." + const, str(value))
        body = body.replace("Destination = Origin;", "Destination = CopyTile(Origin);")
        body = body.replace("Candidate = Anchor;", "Candidate = CopyTile(Anchor);")
        body = body.replace("local ApproachRoute Previous, Sample;", "Sample = NewRoute();")
        body = body.replace("Previous.Destination == Destination",
                            "CopyTile(Previous.Destination) == CopyTile(Destination)")
        body = body.replace("(Index / 3)", "int(Index / 3)")
        # Compare stock tile values across the 1D, 3D and mutable struct fixtures.
        for tile in ("Origin", "Enemy.TileLocation"):
            body = body.replace(f"Destination == {tile}", f"CopyTile(Destination) == CopyTile({tile})")
        body = re.sub(r"local (?:int|float) ([^;]+);",
                      lambda m:"".join(f"{key.strip()} = 0;" for key in m[1].split(",")), body)
        body = body.replace("local XComGameState_Ability Ability, Move;", "Move = none;")
        body = body.replace("local GameRulesCache_VisibilityInfo Visibility;", "Visibility = none;")
        body = re.sub(r"--Snapshot\.(\w+);", r"Snapshot.\1 -= 1;", body)
        body = re.sub(r"for \(Index = 0; Index < ([\w.]+); \+\+Index\)", r"for Index in range(\1)", body)
        body = body.replace("Status = Route.Read(", "Status, PathCost = Route.Read(")
        body = body.replace("Status = Forecast.ReadMovementCost(", "Status, MovePoints = Forecast.ReadMovementCost(")
        body = body.replace("Status = Forecast.ReadCost(", "Status, Required = Forecast.ReadCost(")
        env[name] = compile_fragment(name, args, body, env)
    return NS(**env)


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
        ready = UCArray()
        fixture.uc.ReadDecisionExplosionBounds(fixture.observer, ready, snapshot)
        self.assertEqual([], ready)
        self.assertTrue(fixture.uc.IsInReadyExplosionBounds(tile, snapshot.FutureBounds))


class BlastChoiceTests(unittest.TestCase):
    """Exercise installed costs and movement decisions without simulating future hits."""

    def setUp(self):
        """Install a player, a known contact with an area action, and a bounded route reader."""
        self.fx = movement.ReadyExplosionMoveTests()
        self.fx.setUp()
        self.actor = self.fx.reader
        self.unit = self.fx.unit
        self.unit.ObjectID = self.actor.observer.ObjectID
        self.actor.history.objects[self.unit.ObjectID] = self.unit
        self.unit.GetMyTemplate = lambda:NS(bCanTakeCover=True)
        self.enemy = flank.FlankForecastTests()
        self.enemy.setUp()
        self.enemy.enemy.bRemoved = False
        self.enemy.enemy.TileLocation = native.Tile(0, 0, 0)
        self.enemy.enemy.GetVisibilityRadius = lambda:15.0
        self.enemy.ranged_damage.EnvironmentalDamageAmount = 8
        self.enemy.ranged_damage.bApplyToWorldOnHit = True
        self.enemy.ranged_damage.bApplyToWorldOnMiss = True
        self.directional = NS(Class="X2Effect_ApplyDirectionalWorldDamage", EnvironmentalDamageAmount=3,
                              bApplyToWorldOnHit=True, bApplyToWorldOnMiss=True, bHitSourceTile=False,
                              bHitTargetTile=True, bUseWeaponEnvironmentalDamage=False)
        self.enemy.weapon.iEnvironmentDamage = 0
        self.enemy.weapon.iRange = -1
        self.route = NS(Read=Mock(return_value=(1, 6.0)))
        self.enemy.env["Intel"].CanPlanAtTile = lambda *_:True
        self.uc = bind_risks(self.actor, self.enemy, self.route)
        self.template = self.enemy.action_template
        self.template.AbilityTargetStyle = NS(Class="X2AbilityTarget_Cursor",
            bRestrictToWeaponRange=False, FixedAbilityRange=288)
        self.template.AbilityMultiTargetStyle = NS(Class="X2AbilityMultiTarget_Cone",
            bUseWeaponRangeForLength=False, ConeLength=288)
        self.template.AbilityMultiTargetEffects = self.template.AbilityTargetEffects
        self.enemy.action_cost.bConsumeAllPoints = True
        self.snapshot = self.fx.snapshot
        self.origin = native.Tile(7, 0, 0)

    def install(self, low, high, *, object_id=40, ready=False, extra=()):
        """Place one visible prop with a separately controlled native box and source."""
        event = self.actor.radial(low, high)
        state, actor = self.actor.destructible(object_id, event, *extra, ready=ready)
        state.TileLocation = self.origin
        return state, actor

    def risk(self, tile, standing=False, budget=6):
        """Read a real production position cost using the unit's current snapshot."""
        if standing:
            self.unit.TileLocation = tile
            return self.uc.StandingRisk(self.unit, self.enemy.known, self.snapshot)
        return self.uc.InspectRiskAtTile(self.unit, tile, self.enemy.known, budget, self.snapshot)

    def test_exit_bounds_require_a_current_snapshot_and_include_active_fuses(self):
        """A missing or stale snapshot cannot certify a last exit even with empty bounds."""
        body = function_body(CHECKS.without_comments(self.actor.source), "ReadExitBounds")
        read = compile_fragment("exit_bounds", "Observer,Snapshot,Bounds", body, dict(vars(self.uc)))
        self.install(Tile(5), Tile(9), ready=True)
        bounds = UCArray()
        self.assertTrue(read(self.unit, self.snapshot, bounds))
        self.assertTrue(self.uc.IsInReadyExplosionBounds(Tile(5), bounds))
        self.actor.history.index += 1
        self.assertFalse(read(self.unit, self.snapshot, bounds))
        self.assertEqual([], bounds)
        self.assertFalse(read(self.unit, None, bounds))

    def test_world_damage_requires_effect_metadata_and_owned_equipment(self):
        """Base damage alone cannot turn a passive effect into environmental damage."""
        read = self.uc.DamagesScenery
        effects = self.template.AbilityMultiTargetEffects
        self.assertTrue(read(effects, None))
        self.enemy.ranged_damage.EnvironmentalDamageAmount = 0
        self.assertFalse(read(effects, self.enemy.weapon))
        self.enemy.weapon.iEnvironmentDamage = 5
        self.assertTrue(read(effects, self.enemy.weapon))
        self.enemy.ranged_damage.bIgnoreBaseDamage = True
        self.assertFalse(read(effects, self.enemy.weapon))
        direction = self.directional
        direction.bHitSourceTile = True
        self.assertFalse(read(UCArray([direction]), None))
        direction.bHitSourceTile = False
        self.assertTrue(read(UCArray([direction]), None))
        self.assertFalse(read(UCArray([direction]*17), None))

    def test_world_flags_and_damage_must_belong_to_the_same_effect(self):
        """A missing entry or disabled weapon effect must not mask or enable a neighbour."""
        read = self.uc.DamagesScenery
        disabled = self.enemy.ranged_damage
        disabled.bApplyToWorldOnHit = disabled.bApplyToWorldOnMiss = False
        other = self.directional
        other.EnvironmentalDamageAmount = 0
        other.bApplyToWorldOnHit = False
        weapon = self.enemy.weapon
        weapon.iEnvironmentDamage = 5
        self.assertFalse(read(UCArray([None]), weapon))
        for entries in ([None, disabled, other], [other, disabled, None]):
            with self.subTest(disabled_first=entries[0] is None):
                effects = UCArray(entries)
                other.bUseWeaponEnvironmentalDamage = False
                self.assertFalse(read(effects, weapon))
                other.bUseWeaponEnvironmentalDamage = True
                self.assertTrue(read(effects, weapon))
                self.assertFalse(read(effects, None))

    def test_range_uses_declared_cone_length_and_direct_sight(self):
        """Check template shape, player input and world distance including height."""
        reach = lambda:self.uc.SceneryReach(self.enemy.enemy, self.template, self.enemy.weapon)
        self.assertEqual(288, reach())
        self.template.AbilityMultiTargetStyle.ConeLength = 192
        self.assertEqual(192, reach())
        self.template.AbilityMultiTargetStyle = None
        self.template.AbilityTargetStyle = NS(Class="X2AbilityTarget_Single")
        self.assertEqual(960, reach())
        self.enemy.weapon.iRange = 4
        self.assertEqual(384, reach())
        self.enemy.ranged_damage.bApplyToWorldOnHit = False
        self.enemy.ranged_damage.bApplyToWorldOnMiss = False
        self.assertEqual(0, reach())
        self.enemy.ranged_damage.bApplyToWorldOnMiss = True
        self.assertEqual(384, reach())
        self.template.AbilityToHitCalc.bReactionFire = True
        self.assertEqual(0, reach())
        self.assertTrue(self.uc.InSceneryReach(Tile(0), Tile(3), 288))
        self.assertFalse(self.uc.InSceneryReach(Tile(0), native.Tile(3, 0, 1), 288))
        self.enemy.sight.return_value = False
        self.assertFalse(self.uc.InSceneryReach(Tile(0), Tile(2), 288))

    def test_approach_requires_a_reachable_tile_and_post_move_action(self):
        """Use actual movement and action cost readers across the blue/dash boundary."""
        dest = self.uc.ApproachTile(Tile(0), self.origin, 288)
        self.assertEqual((4, 0, 0), (dest.X, dest.Y, dest.Z))
        self.install(Tile(5), Tile(9))
        # Only the anchor and three neighbors are within 288 world units of the prop.
        probes = [(4, 0), (5, -1), (5, 0), (5, 1)]
        for status, cost, required, expected, tiles in (
                (1,6,1,22,probes[:1]), (1,6.01,1,0,probes), (1,6,2,0,[]),
                (0,5,1,0,probes), (-1,5,1,0,probes)):
            with self.subTest(cost=cost, status=status, ap=required):
                self.snapshot = new_snapshot()
                self.route.Read.reset_mock()
                self.route.Read.return_value = status, cost
                self.enemy.action_cost.iNumPoints = required
                self.assertEqual(expected, self.risk(Tile(5)))
                self.assertEqual(tiles, [(call.args[4].X, call.args[4].Y)
                                         for call in self.route.Read.call_args_list])
                self.assertEqual(12 - len(tiles), self.snapshot.RemainingPaths)
        self.enemy.enemy.Abilities.reverse()
        self.snapshot = new_snapshot()
        self.route.Read.return_value = 1, 6
        self.assertEqual(22, self.risk(Tile(5)))
        self.enemy.action_cost.AllowedTypes = UCArray(["special"])
        self.snapshot = new_snapshot()
        self.assertEqual(0, self.risk(Tile(5)))

    def test_standing_attack_needs_no_move_and_inactive_contact_is_ignored(self):
        """A stationary two-point ability remains plausible without movement metadata."""
        self.enemy.enemy.TileLocation = Tile(5)
        self.enemy.enemy.Abilities = UCArray([native.ref(21)])
        self.enemy.action_cost.iNumPoints = 2
        self.install(Tile(5), Tile(9))
        self.assertEqual(22, self.risk(Tile(5), True))
        self.route.Read.assert_not_called()
        self.enemy.enemy.IsIncapacitated = lambda:True
        self.snapshot = new_snapshot()
        self.assertEqual(0, self.risk(Tile(5), True))

    def test_xyz_duplicates_visibility_and_cache(self):
        """Check inclusive XYZ extrema, event overlap and one forecast per object."""
        low, high = native.Tile(5, -2, 0), native.Tile(8, 1, 2)
        state, actor = self.install(low, high, extra=(self.actor.radial(low, low, 2),))
        self.actor.history.rows[native.DESTRUCTIBLE_STATE].append(state)
        self.install(low, high, object_id=41)
        self.assertEqual(26, self.risk(low))
        self.assertEqual(22, self.risk(high, True))
        self.assertEqual(0, self.risk(native.Tile(8, 1, 3)))
        self.assertEqual(0, self.risk(native.Tile(9, 1, 2)))
        self.assertEqual([40, 40, 41], self.snapshot.FutureIDs)
        self.assertEqual(2, self.route.Read.call_count)
        self.assertEqual(3, self.actor.history.visits[native.DESTRUCTIBLE_STATE])
        self.actor.visibility.CanSquadSeeLocation.return_value = False
        self.snapshot = new_snapshot()
        self.assertEqual(0, self.risk(low))
        self.actor.visibility.CanSquadSeeLocation.return_value = True
        actor.destroyed_states.add("_Destroyed")
        self.actor.history.objects[41].Health = 0
        self.snapshot = new_snapshot()
        self.assertEqual(0, self.risk(low))

    def test_exhaustion_never_manufactures_a_trigger_or_departure_bonus(self):
        """Conservative unknown endpoints cannot create a reason to abandon the origin."""
        self.install(Tile(5), Tile(9))
        self.assertEqual(42, self.risk(Tile(5), budget=0))
        self.assertIsNone(self.snapshot.SnapshotHistory)
        for key in ("RemainingAbilities", "RemainingPaths"):
            self.snapshot = new_snapshot()
            self.uc.ReadDecisionExplosionBounds(self.unit, UCArray(), self.snapshot)
            setattr(self.snapshot, key, 0)
            self.assertEqual(42, self.risk(Tile(5)))
            self.assertEqual(0, self.risk(Tile(5), True))
            self.assertEqual([40], self.snapshot.UnresolvedIDs)
            self.assertEqual([], self.snapshot.ThreatenedIDs)
        self.route.Read.assert_not_called()
        self.actor.history.index += 1
        self.assertEqual(0, self.risk(Tile(5), True))
        self.assertEqual(42, self.risk(Tile(5)))

    def test_cover_output_tracks_fallback_source_and_resets_on_reuse(self):
        """One output distinguishes work limits, stale snapshots and supported opportunities."""
        self.install(Tile(5), Tile(9))
        issue = NS(value="old")

        def inspect(budget=6):
            """Query the same real endpoint reader for each controlled snapshot."""
            cost = self.uc.InspectRiskAtTile(self.unit, Tile(5), self.enemy.known, budget, self.snapshot, issue)
            return cost, issue.value

        self.assertEqual((42, "cover_budget"), inspect(0))
        for key in ("RemainingAbilities", "RemainingPaths"):
            self.snapshot = new_snapshot()
            self.uc.ReadDecisionExplosionBounds(self.unit, UCArray(), self.snapshot)
            setattr(self.snapshot, key, 0)
            self.assertEqual((42, "explosive_cover_limit"), inspect())
            self.assertEqual([40], self.snapshot.UnresolvedIDs)
            setattr(self.snapshot, key, 4)
            self.assertEqual((42, "explosive_cover_limit"), inspect())
        self.route.Read.assert_not_called()
        self.actor.history.index += 1
        self.assertEqual((42, "explosive_cover_unavailable"), inspect())
        self.actor.history.index -= 1
        self.snapshot = new_snapshot()
        self.assertEqual((22, ""), inspect())
        self.route.Read.assert_called_once()

    def test_fuse_survives_exhausted_dormant_events_without_any_contact(self):
        """An active box never needs a future action or the future event budget."""
        self.install(Tile(5), Tile(9), extra=(None,)*63)
        self.install(Tile(0), Tile(3), object_id=41)
        self.actor.history.rows[native.EFFECT_STATE].append(self.actor.fuse(41))
        self.enemy.known.clear()
        self.assertEqual(42, self.risk(Tile(0), True))
        self.assertEqual(0, self.risk(Tile(0)))  # intermediate step, landing checked separately
        self.assertEqual([40], self.snapshot.FutureIDs)
        self.assertEqual(0, self.risk(Tile(5)))
        self.route.Read.assert_not_called()

    def choose(self, gains, prefix=()):
        """Drive actual prefix, local ranking and fallback with the production risk API."""
        self.unit.TileLocation = Tile(0)
        bounds = UCArray()
        self.uc.ReadDecisionExplosionBounds(self.unit, bounds, self.snapshot)
        candidates = [[Tile(0), Tile(x)] for x in gains]
        self.diagnostic = []
        return self.fx.routes.choose_route(self.unit, list(map(Tile, prefix)), candidates,
            [1024, 128, 512], [], gains=gains, ready_bounds=bounds, single=False,
            explosion=self.uc, snapshot=self.snapshot, diagnostic=self.diagnostic)[:2]

    def test_e2e_world_flags_control_cone_risk_independently_of_unit_flags(self):
        """#466. Compare the same two routes under all 32 effect/flag combinations."""
        self.origin = Tile(4)
        self.enemy.enemy.TileLocation = Tile(11)
        self.template.DataName = "RenamedAreaAction"
        self.template.AbilityToHitCalc.bMeleeAttack = True
        self.template.AbilityMultiTargetStyle.ConeEndDiameter = 480
        self.template.AbilityTargetEffects = UCArray()
        self.install(Tile(2), Tile(6))
        self.route.Read.return_value = (1, 4.0)
        self.enemy.ranged_damage.EnvironmentalDamageAmount = 0
        self.assertEqual((True, [0, 5]), self.choose({5:18, -4:9}))
        self.assertEqual(0, self.risk(Tile(5)))
        self.route.Read.assert_not_called()
        for effect in (self.enemy.ranged_damage, self.directional):
            effect.EnvironmentalDamageAmount = 15
            self.template.AbilityMultiTargetEffects = UCArray([effect])
            for hit, miss, unit_hit, unit_miss in product((False, True), repeat=4):
                with self.subTest(effect=effect.Class, world=(hit, miss), unit=(unit_hit, unit_miss)):
                    effect.bApplyToWorldOnHit, effect.bApplyToWorldOnMiss = hit, miss
                    effect.bApplyOnHit, effect.bApplyOnMiss = unit_hit, unit_miss
                    self.snapshot = new_snapshot()
                    self.route.Read.reset_mock()
                    possible = hit or miss
                    self.assertEqual((True, [0, -4 if possible else 5]), self.choose({5:18, -4:9}))
                    self.assertEqual(22 if possible else 0, self.risk(Tile(5)))
                    self.assertEqual(0, self.risk(Tile(-4)))
                    self.assertEqual(int(possible), self.route.Read.call_count)
                    self.assertEqual(12 - int(possible), self.snapshot.RemainingPaths)

    def test_e2e_miss_only_needs_sight_and_an_affordable_follow_up(self):
        """Two eligible effects still cost once and disabling them cannot cancel a fuse."""
        effects = (self.enemy.ranged_damage, self.directional)
        self.template.AbilityMultiTargetEffects = UCArray(effects)
        for effect in effects:
            effect.bApplyToWorldOnHit = effect.bApplyOnMiss = False
            effect.bApplyToWorldOnMiss = True
        _, actor = self.install(Tile(5), Tile(9))
        for sight, travel, expected in ((True, 6, 22), (False, 6, 0), (True, 6.01, 0)):
            with self.subTest(sight=sight, travel=travel):
                self.snapshot = new_snapshot()
                self.enemy.sight.return_value = sight
                self.route.Read.return_value = (1, travel)
                self.assertEqual((True, [0, -4 if expected else 5]), self.choose({5:18, -4:9}))
                self.assertEqual(expected, self.risk(Tile(5)))
        for effect in effects:
            effect.bApplyToWorldOnMiss = False
        self.snapshot = new_snapshot()
        self.route.Read.return_value = (1, 6)
        self.route.Read.reset_mock()
        actor.IsReadyToExplode.return_value = True
        self.assertFalse(self.choose({5:18})[0])
        self.route.Read.assert_not_called()

    def test_e2e_safe_alternative_wins_and_only_progress_remains_available(self):
        """A forecast demotes the endpoint while an active fuse excludes it entirely."""
        _, actor = self.install(Tile(5), Tile(9))
        self.assertEqual((True, [0, -4]), self.choose({5:18, -4:9}))
        self.assertEqual((True, [0, -4]), self.choose({-4:9}, prefix=(0, 5)))
        self.assertEqual((True, [0, 5]), self.choose({5:18}))
        self.snapshot = new_snapshot()
        actor.IsReadyToExplode.return_value = True
        self.assertFalse(self.choose({5:18})[0])

    def test_e2e_side_step_only_for_actual_improvement(self):
        """An exit with zero base gain beats staying, an equally exposed step does not."""
        self.origin = native.Tile(2, 1, 0)
        self.install(Tile(0), native.Tile(3, 1, 0))
        self.assertEqual((True, [0, -1]), self.choose({1:0, -1:0}))
        self.assertIn("blast_origin_risk=22", self.diagnostic[0])
        self.assertIn("blast_origin_ready=False", self.diagnostic[0])
        self.assertFalse(self.choose({1:0})[0])
        self.enemy.sight.return_value = False
        self.snapshot = new_snapshot()
        self.assertFalse(self.choose({-1:0})[0])
        self.assertNotIn("blast_origin_risk=", self.diagnostic[0])

    def test_ready_origin_can_be_left_without_an_enemy(self):
        """A ready fuse contributes to the baseline even in normal fog with no enemy."""
        self.install(Tile(0), Tile(2), ready=True)
        self.enemy.known.clear()
        self.uc.Full.EnableFullIntel = False
        self.assertEqual((True, [0, -1]), self.choose({1:0, -1:0}))
        self.assertIn("blast_origin_ready=True", self.diagnostic[0])
        self.route.Read.assert_not_called()

    def test_bounded_scan_does_not_spend_path_budget_on_remote_actors(self):
        """Insufficient travel under the ordinary AP budget needs no native path."""
        self.origin = Tile(30)
        self.install(Tile(28), Tile(32))
        self.assertEqual(0, self.risk(Tile(28)))
        self.assertEqual(12, self.snapshot.RemainingPaths)
        self.route.Read.assert_not_called()


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class BlastSDKTests(unittest.TestCase):
    """Check stock shape and units behind the synthetic scenario."""

    def test_world_effect_gates_and_defaults(self):
        """Check the separate stock world dispatch and default miss behaviour."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame/Classes"
        effect = (sdk / "X2Effect.uc").read_text(encoding="utf-8-sig")
        defaults = CHECKS.without_comments(effect).split("defaultproperties")[-1]
        for field, value in (("bApplyToWorldOnHit", "true"), ("bApplyToWorldOnMiss", "true"),
                             ("bApplyOnHit", "true"), ("bApplyOnMiss", "false")):
            self.assertRegex(defaults, rf"\b{field}\s*=\s*{value}\b")
        ability = (sdk / "X2Ability.uc").read_text(encoding="utf-8-sig")
        dispatch = function_body(CHECKS.without_comments(ability), "ApplyEffectsToWorld")
        self.assertRegex(dispatch, r"bApplyToWorldOnHit\s*&&\s*bHit\s*\)\s*\|\|\s*"
                         r"\(\s*Effects\[EffectIndex\]\.bApplyToWorldOnMiss\s*&&\s*bMiss")
        self.assertIn("Effects[EffectIndex].ApplyEffectToWorld(", dispatch)

    def test_actor_and_action_source_contract(self):
        """Validate native XYZ loops, deployed action cost and effect metadata."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame/Classes"
        reader = function_body((sdk / "XComDestructibleActor.uc").read_text(encoding="utf-8-sig"),
                               "GetRadialDamageTiles")
        self.assertIn("GetBlastExtents", reader)
        for axis in "XYZ":
            self.assertRegex(reader, rf"{axis}\s*<=\s*Max\.{axis}")
        action = function_body((sdk / "X2Ability_Faceless.uc").read_text(encoding="utf-8-sig"),
                               "CreateScythingClawsAbility")
        for field in ("ConeMultiTarget.ConeLength", "CursorTarget.FixedAbilityRange",
                      "PhysicalDamageEffect.EnvironmentalDamageAmount",
                      "Template.AddMultiTargetEffect(PhysicalDamageEffect)", "ActionPointCost.iNumPoints = 1",
                      "ActionPointCost.bConsumeAllPoints = true"):
            self.assertIn(field, action)
