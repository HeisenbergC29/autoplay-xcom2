"""#186: run the ordinary attack scan through the native path and hazard adapters.

Native cache, reachability, actor state, visibility and shot previews are fixed
test inputs. The actual planner methods decide which native action wins.
"""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

import test_bind_release_attack as bind
import test_ready_explosion_melee as explosion
from test_live_unit_stats import UCArray
from test_ui_gating import function_body


class ReadyExplosionAttackSelectionTests(unittest.TestCase):
    """A sword landing competes with a legal ranged shot in normal ChooseAction."""

    def setUp(self):
        """Install one legal shot and a stronger moving attack with two targets."""
        self.combat = bind.BindReleaseTests()
        self.combat.setUp()
        self.native = explosion.ReadyExplosionTests()
        self.native.setUp()
        self.source = self.combat.attacker
        self.source.GetTeam.return_value = self.native.observer.GetTeam()
        self.native.history.objects[self.source.ObjectID] = self.source
        self.origin = explosion.Tile(1, 2, 0)
        self.landing = explosion.Tile(5, 2, 0)
        self.second_landing = explosion.Tile(6, 2, 0)
        self.source.TileLocation = self.origin
        self.destinations = {10: self.landing, 11: self.second_landing}
        self.path = UCArray([self.origin, explosion.Tile(3, 2, 0)])
        self.cache = NS(UpdateTileCacheIfNeeded=Mock(), BuildPathToTile=Mock(
            side_effect=lambda tile: (True, UCArray([*self.path, tile]))))
        self.source.GetVisualizer = lambda: NS(m_kReachableTilesCache=self.cache)
        self.native_select = Mock(side_effect=lambda target: (
            True, UCArray([self.destinations[target.ObjectID]])))

        self.combat.enemy.AppliedEffects.clear()
        self.combat.enemy.TileLocation = explosion.Tile(5, 3, 0)
        self.combat.other.TileLocation = explosion.Tile(6, 3, 0)
        self.combat.actions[0].AvailableTargets = UCArray([self.combat.targets[0]])
        self.combat.preview[10] = (2, 2, 0, 60, 0)
        self.combat.defaults.AttackAbilities.AddItem("SwordSlice")
        self.sword = NS(
            AbilityObjectRef=bind.ref(121), AvailableTargets=UCArray([self.combat.targets[0]]),
            AvailableCode="AA_Success", bInputTriggered=True, bFreeAim=False)
        self.combat.actions.append(self.sword)
        sword_template = bind.ability_template([self.combat.hit])
        sword_template.AbilityTargetStyle = bind.effect_template("X2AbilityTarget_MovingMelee")
        sword_template.TargetingMethod = NS(default=NS(ProvidesPath=True))
        sword_template.AbilityToHitCalc.bMeleeAttack = True
        self.combat.objects[121] = NS(
            ObjectID=121, OwnerStateObject=bind.ref(1), GetMyTemplate=lambda: sword_template,
            GetMyTemplateName=lambda: "SwordSlice",
            GetShotBreakdown=lambda _: (100, NS(ResultTable={"success": 100, "crit": 0})),
            GetDamagePreview=lambda _: (NS(Damage=12, Pierce=0), NS(Damage=12, Pierce=0), 1))
        self.read_explosions = Mock(side_effect=self.native.uc.CollectReadyExplosionBounds)
        self.combat.env.update(
            XGUnit=lambda actor: actor, SelectMeleeTile=self.native_select,
            Mission=NS(ShouldEvacuate=lambda _: False, NearestSupportDistance=lambda *_: 1.0,
                       IsKnownCombatTile=lambda _: True, IsSupportedCombatDestination=lambda *_: True,
                       IsSupportedAdvanceDestination=lambda *_: True,
                       IsSupportedAdvanceStep=lambda *_: True, ExposureRisk=lambda *_: 0.0),
            Hazard=NS(HasBlockingHazard=lambda *_: False),
            Visibility=NS(CanSquadSeeLocation=lambda *_: True),
            Cover=NS(CollectReadyExplosionBounds=self.read_explosions,
                     IsInReadyExplosionBounds=self.native.uc.IsInReadyExplosionBounds))
        self.bind_native_melee_path()

    def bind_native_melee_path(self):
        """Adapt native out parameters while executing the full melee path validation."""
        body = function_body(self.combat.source, "HasRequiredMeleePath")
        body = body.replace(
            "if (!class'X2AbilityTarget_MovingMelee'.static.SelectAttackTile(\n"
            "        SourceUnit, TargetState, AbilityTemplate, Destinations) || Destinations.Length == 0)",
            "bTile, Destinations = SelectMeleeTile(TargetState); if (!bTile || Destinations.Length == 0)")
        body = body.replace(
            "if (!UnitVisualizer.m_kReachableTilesCache.BuildPathToTile(Destinations[0], Path)\n"
            "        || Path.Length < 2)",
            "bPath, Path = UnitVisualizer.m_kReachableTilesCache.BuildPathToTile(Destinations[0]); "
            "if (!bPath || Path.Length < 2)")
        body = body.replace("for (Index = 1; Index < Path.Length; ++Index)",
                            "for Index in range(1, Path.Length)")
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.", "Visibility.")
        body = body.replace("return false;", "return (false, RiskPenalty, 0, ValidatedMeleePath);")
        body = body.replace("return true;", "return (true, RiskPenalty, AttackTile, ValidatedMeleePath);")
        body = "ValidatedMeleePath = UCArray();" + body
        self.combat.bind("HasRequiredMeleePath", "SourceUnit,TargetState,AbilityTemplate,VisibleEnemies", body)

    def winner(self):
        """Return the ability ID and target ID selected from the native cache."""
        found, action, target_index, _ = self.combat.choose()
        self.assertTrue(found)
        return action.AbilityObjectRef.ObjectID, action.AvailableTargets[target_index].PrimaryTarget.ObjectID

    def test_active_fuse_rejects_only_the_native_landing(self):
        """A landing in the blast loses to the shot, while safe melee still ranks."""
        self.assertEqual((121, 10), self.winner())
        self.native.destructible(40, self.native.radial(self.landing, self.landing))
        self.native.history.rows[explosion.EFFECT_STATE].append(self.native.fuse(40))
        self.assertNotEqual(self.landing, self.combat.enemy.TileLocation)
        self.assertEqual((120, 10), self.winner())
        self.sword.AvailableTargets.AddItem(self.combat.targets[1])
        self.read_explosions.reset_mock()
        self.assertEqual((121, 11), self.winner())
        self.read_explosions.assert_called_once()

    def test_early_collateral_readiness_blocks_and_clearance_reopens_melee(self):
        """Native readiness without a fuse blocks only until current evidence clears."""
        _, actor = self.native.destructible(
            40, self.native.radial(self.landing, self.landing), ready=True)
        self.assertEqual((120, 10), self.winner())
        actor.IsReadyToExplode.return_value = False
        self.assertEqual((121, 10), self.winner())

    def test_same_xy_different_floor_and_crossing_keep_melee_available(self):
        """Only the final tile is tested against observed ready blast geometry."""
        above = explosion.Tile(self.landing.X, self.landing.Y, 1)
        crossing = self.path[1]
        self.native.destructible(40, self.native.radial(above, above),
                                 self.native.radial(crossing, crossing), ready=True)
        self.assertEqual((121, 10), self.winner())

    def test_stationary_melee_keeps_its_rank_without_a_world_scan(self):
        """A native same-tile strike retains existing stationary action handling."""
        self.destinations[10] = self.origin
        self.native.destructible(40, self.native.radial(self.origin, self.origin), ready=True)
        self.assertEqual((121, 10), self.winner())
        self.read_explosions.assert_not_called()
        self.cache.BuildPathToTile.assert_not_called()


if __name__ == "__main__":
    unittest.main()
