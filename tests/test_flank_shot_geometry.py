"""Verify one projected direct shot against the stock geometric contracts."""
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_flank_forecast as forecast
from test_live_unit_stats import UCArray
from test_ui_gating import function_body


def build_reader(name, args, source, env):
    """Translate native constants, casts and visibility fields for the fixture."""
    for uc, fixture in (
        ("X2AbilityTemplateManager", "AbilityDefaults"), ("X2StatusEffects", "StatusDefaults"),
        ("X2Ability_CarryUnit", "CarryDefaults"), ("X2Effect_PersistentVoidConduit", "ConduitDefaults"),
    ):
        source = source.replace(f"class'{uc}'.default.", f"{fixture}.")
    source = source.replace("for (Index = 0; Index < Condition.ExcludeEffects.Length; ++Index)",
                            "for Index in range(Condition.ExcludeEffects.Length)")
    if name == "ReadDirectGeometry":
        source = source.replace("Visibility.DefaultTargetDist = -1.0;",
                                "Visibility = MakeVisibility(DefaultTargetDist=-1.0);",
                                1)
    return forecast.compile_reader(source, name, args, env)


class FlankShotGeometryTests(unittest.TestCase):
    """Apply the real shot reader to controlled geometry and stock-shaped conditions."""

    def setUp(self):
        """Create a known enemy, a revealed soldier, a stock-shaped shot and three fields."""
        self.fixture = forecast.FlankForecastTests()
        self.fixture.setUp()
        self.own = self.fixture.own
        self.enemy = self.fixture.enemy
        self.action = self.fixture.action
        self.template = self.fixture.action_template
        self.weapon = self.fixture.weapon
        self.enemy.IsEnemyUnit = lambda actor: actor is self.own
        self.enemy.SightRadius = 3.0
        self.enemy.GetVisibilityRadius = lambda: self.enemy.SightRadius
        self.enemy.Squadsight = False
        self.enemy.HasSquadsight = lambda: self.enemy.Squadsight
        self.own.GetMyTemplate = lambda: NS(bCanTakeCover=True, UnitSize=1, bIsCosmetic=False)
        self.enemy.GetMyTemplate = lambda: NS(UnitSize=1, bIsCosmetic=False)
        for unit in (self.own, self.enemy):
            self.stock_status(unit)

        self.weapon.iRange = -1
        self.template.AbilityTargetStyle.OnlyIncludeTargetsInsideWeaponRange = False
        self.template.AbilityTargetStyle.GetHitRange = Mock(return_value=192.0)
        self.fixture.ranged_damage.Class = "X2Effect_Shredder"
        self.visibility = self.visibility_condition()
        self.property = self.property_condition(ExcludeFriendlyToSource=True,
                                                 TreatMindControlledSquadmateAsHostile=True)
        self.effect_condition = NS(Class="X2Condition_UnitEffects", RequireEffects=UCArray(),
                                   ExcludeEffects=UCArray([NS(EffectName="Bound")]))
        self.template.AbilityTargetConditions = UCArray([self.visibility, self.property])
        self.template.AbilityShooterConditions = UCArray(
            [self.effect_condition, self.property_condition(ExcludeHostileToSource=True)])
        self.occluded = set()
        self.peek_only = False
        self.world = self.fixture.env["XWORLD"]
        self.world.NumRebuilds = 12
        self.fixture.sight.side_effect = self.sight
        self.env = self.readers()

    def stock_status(self, unit):
        """Populate visible status methods without providing private combat resources."""
        unit.IsAlive = lambda: True
        unit.IsRobotic = lambda: False
        unit.IsCivilian = lambda: False
        unit.GetTeam = lambda: 1 if unit is self.own else 2
        unit.IsImpaired = lambda: False
        unit.IsPanicked = lambda: False
        unit.IsInStasis = lambda: False
        unit.IsStunned = lambda: False
        unit.IsDazed = lambda: False
        unit.IsMindControlled = lambda: False
        unit.IsConcealed = lambda: False
        unit.AffectedByEffects = UCArray()
        unit.IsUnitAffectedByEffectName = Mock(return_value=False)

    def visibility_condition(self):
        """Use the ordinary target-visibility flags from the stock shot profile."""
        return NS(Class="X2Condition_Visibility", bNoEnemyViewers=False,
                  bRequireMatchCoverType=False, bRequireNotMatchCoverType=False,
                  bActAsSquadsight=False, bVisibleToAnyAlly=False, bExcludeGameplayVisible=False,
                  RequireGameplayVisibleTags=UCArray(), bRequireBasicVisibility=False,
                  bRequireGameplayVisible=True, bCannotPeek=False, bAllowSquadsight=True)

    def property_condition(self, **changes):
        """Use the fixture's stock unit flags, with only explicit tests altering them."""
        body = function_body(self.fixture.source, "ReadShotUnitProperty")
        flags = {name: False for name in re.findall(r"Condition\.(\w+)", body)}
        flags.update(Class="X2Condition_UnitProperty", MinRank=0, MaxRank=100000,
                     ExcludeSoldierClasses=UCArray(), RequireSoldierClasses=UCArray(),
                     WithinRange=0.0, WithinMinRange=0.0)
        return NS(**(flags | changes))

    def sight(self, source, target, info):
        """Mimic the stock squared distance and default-tile LOS results."""
        info.DefaultTargetDist = ((target - source) * 96.0) ** 2 if source not in self.occluded else -1.0
        info.bVisibleDefaultToDefault = not self.peek_only
        info.bVisibleFromDefault = not self.peek_only
        info.bConcealedTrace = False
        return source not in self.occluded

    def visibility_info(self, source, target):
        """Return the native geometry record for a one-condition test."""
        info = NS()
        self.sight(source, target, info)
        return info

    def readers(self):
        """Compile every reader method with explicit stock geometry and condition boundaries."""
        names = {
            "ReadShotEffectCondition": "Condition,Subject",
            "ReadShotUnitProperty": "Condition,Subject,Enemy,DistanceSq,bShooter",
            "HasPlainGameplayTarget": "Target,HistoryIndex",
            "ReadShotVisibility": "Condition,Enemy,Target,HistoryIndex,bHasLOS,Visibility",
            "ReadShotConditions": "Conditions,Subject,Enemy,bShooter,HistoryIndex,bHasLOS,Visibility",
            "ReadDirectGeometry": "World,OwnUnit,Enemy,Action,HistoryIndex,FiringTile,TargetTile",
            "ReadDirectShot": "OwnUnit,Enemy,Action,HistoryIndex,FiringTile,TargetTile,ObservedEnemies=UCArray()",
        }
        env = dict(self.fixture.env, METERSTOUNITS=lambda x:x*64.0, Square=lambda x:x*x,
                   AbilityDefaults=NS(DisorientedName="Disoriented", BoundName="Bound", ConfusedName="Confused",
                                      StunnedName="Stunned", DazedName="Dazed"),
                   StatusDefaults=NS(BurningName="Burning"), CarryDefaults=NS(CarryUnitEffectName="Carrying"),
                   ConduitDefaults=NS(EffectName="VoidConduit"),
                   XComGameState_Effect=lambda effect:effect,
                   X2Condition_UnitEffects=lambda condition:condition, X2Condition_UnitProperty=lambda condition:condition,
                   X2Condition_Visibility=lambda condition:condition,
                   X2AbilityTarget_Single=lambda style:style)
        for name, args in names.items():
            env[name] = build_reader(name, args, self.fixture.source, env)
        return env

    def read(self, source=3, target=5, history=7):
        """Read a single shot from two supplied fields without moving either unit."""
        return self.env["ReadDirectShot"](self.own, self.enemy, self.action, history, source, target)

    def test_public_effect_exclusions_block_only_known_visible_statuses(self):
        """Support known stock exclusions and decline unknown effect conditions."""
        read = self.env["ReadShotEffectCondition"]
        self.assertEqual(1, read(self.effect_condition, self.enemy))
        self.enemy.IsUnitAffectedByEffectName.return_value = True
        self.assertEqual(0, read(self.effect_condition, self.enemy))
        self.effect_condition.ExcludeEffects[0].EffectName = "CustomReadiness"
        self.enemy.IsUnitAffectedByEffectName.reset_mock()
        self.assertEqual(-1, read(self.effect_condition, self.enemy))
        self.enemy.IsUnitAffectedByEffectName.assert_not_called()

    def test_unit_property_uses_projected_range_and_checks_both_bounds(self):
        """An explicitly declared target range uses squared distance, inclusive at each edge."""
        read = self.env["ReadShotUnitProperty"]
        self.property.RequireWithinRange = True
        self.property.WithinRange = 20.0
        self.property.RequireWithinMinRange = True
        self.property.WithinMinRange = 10.0
        for distance, result in ((-1, -1), (99, 0), (100, 1), (400, 1), (401, 0)):
            self.assertEqual(result, read(self.property, self.own, self.enemy, distance, False))
        self.property.ExcludeNoCoverToSource = True
        self.assertEqual(-1, read(self.property, self.own, self.enemy, 100, False))

    def test_gameplay_visibility_requires_known_target_status(self):
        """Concealment or an unrecognized visibility hook preserves uncertainty."""
        known_target = self.env["HasPlainGameplayTarget"]
        self.assertTrue(known_target(self.own, 7))
        self.own.IsConcealed = lambda: True
        self.assertFalse(known_target(self.own, 7))
        self.own.IsConcealed = lambda: False
        self.own.AffectedByEffects.AddItem(NS(ObjectID=39))
        self.fixture.objects[39] = NS(GetX2Effect=lambda:NS(Class="X2Effect_Vanish"))
        self.assertFalse(known_target(self.own, 7))
        self.fixture.objects[39] = NS(GetX2Effect=lambda:NS(Class="X2Effect_Persistent"))
        self.assertTrue(known_target(self.own, 7))

    def test_sight_distinguishes_known_obstruction_and_unknown_squadsight(self):
        """Outside personal sight, a possible allied viewer stays unproven."""
        read = self.env["ReadShotVisibility"]
        within = self.visibility_info(3, 5)
        outside = self.visibility_info(2, 5)
        self.assertEqual(1, read(self.visibility, self.enemy, self.own, 7, True, within))
        self.assertEqual(0, read(self.visibility, self.enemy, self.own, 7, False, within))
        self.assertEqual(0, read(self.visibility, self.enemy, self.own, 7, True, outside))
        self.enemy.Squadsight = True
        self.assertEqual(-1, read(self.visibility, self.enemy, self.own, 7, True, outside))

    def test_condition_scan_does_not_infer_missing_target_visibility(self):
        """An expected condition and an explicit stock property can be evaluated."""
        read = self.env["ReadShotConditions"]
        info = self.visibility_info(3, 5)
        self.assertEqual(1, read(self.template.AbilityTargetConditions, self.own, self.enemy, False, 7, True, info))
        self.assertEqual(-1, read(UCArray([self.property]), self.own, self.enemy, False, 7, True, info))
        self.assertEqual(-1, read(UCArray([NS(Class="X2Condition_Custom")]), self.own, self.enemy, False, 7, True, info))

    def test_direct_geometry_confirms_weapon_gate_at_the_edge(self):
        """Use the native unit scale for an explicit weapon range."""
        read = self.env["ReadDirectGeometry"]
        self.weapon.iRange = 2
        self.template.AbilityTargetStyle.OnlyIncludeTargetsInsideWeaponRange = True
        self.assertEqual(1, read(self.world, self.own, self.enemy, self.action, 7, 3, 5))
        self.template.AbilityTargetStyle.GetHitRange.assert_called_once_with(self.action)
        self.template.AbilityTargetStyle.GetHitRange.return_value = 191.0
        self.assertEqual(0, read(self.world, self.own, self.enemy, self.action, 7, 3, 5))
        self.template.AbilityTargetStyle.OnlyIncludeTargetsInsideWeaponRange = False
        self.assertEqual(-1, read(self.world, self.own, self.enemy, self.action, 7, 3, 5))

    def test_e2e_stock_shape_and_renamed_shot_use_the_projected_tile(self):
        """The direct shot can lose LOS or range on another firing tile."""
        self.template.DataName = "StandardShot"
        self.assertEqual(1, self.read())
        self.template.DataName = "SameGeometryDifferentName"
        self.assertEqual(1, self.read())
        self.assertEqual(0, self.read(source=2))
        self.occluded.add(3)
        self.assertEqual(0, self.read())
        self.assertEqual((3, 5), self.fixture.sight.call_args.args[:2])

    def test_e2e_peeks_unsupported_conditions_and_stale_geometry_stay_unknown(self):
        """Geometry with new terrain or incomplete evidence cannot confirm a shot."""
        self.peek_only = True
        self.assertEqual(-1, self.read())
        self.peek_only = False
        self.visibility.bVisibleToAnyAlly = True
        self.assertEqual(-1, self.read())
        self.visibility.bVisibleToAnyAlly = False
        self.assertEqual(-1, self.read(history=6))
        self.fixture.sight.side_effect = self.rebuild
        self.assertEqual(-1, self.read())

    def rebuild(self, *args):
        """Change terrain during the single geometry sample."""
        self.world.NumRebuilds += 1
        return self.sight(*args)

    def test_e2e_stock_damage_and_geometry_reach_forecast(self):
        """A certified stock shot still supplies direct damage to the AP reader."""
        self.enemy.SightRadius = 9.0
        evidence = self.read(source=self.fixture.firing, target=self.fixture.target)
        self.assertEqual(1, evidence)
        self.assertEqual((1, 8, 0), self.fixture.assess(action_evidence=evidence))


class StockShotSDKContracts(unittest.TestCase):
    """Pin the relevant stock shot, status and distance declarations."""

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "Private SDK sources unavailable")
    def test_stock_shot_uses_shredder_and_personal_sight(self):
        """Check SDK provenance for accepted stock shapes and world-unit range."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        weapon_common = (root / "X2Ability_WeaponCommon.uc").read_text(encoding="utf-8-sig")
        grenadier = (root / "X2Ability_GrenadierAbilitySet.uc").read_text(encoding="utf-8-sig")
        shredder = (root / "X2Effect_Shredder.uc").read_text(encoding="utf-8-sig")
        vis = (root / "X2TacticalVisibilityHelpers.uc").read_text(encoding="utf-8-sig")
        shot = function_body(weapon_common, "Add_StandardShot")
        self.assertIn("ShredderDamageEffect()", shot)
        self.assertIn("bAllowSquadsight = true", shot)
        self.assertIn("class'X2Effect_Shredder'", function_body(grenadier, "ShredderDamageEffect"))
        self.assertIn("bIgnoreBaseDamage=false", shredder)
        self.assertIn("SightRadiusUnitsSq >= OutVisInfo.DefaultTargetDist", vis)


if __name__ == "__main__":
    unittest.main()
