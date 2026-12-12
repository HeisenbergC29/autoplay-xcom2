"""#374 — the native Bind release score on a qualified damage-on-miss outcome."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_release_attack as attacks
from test_live_unit_stats import UCArray


def damage(amount, tag="Miss"):
    """Build a numeric damage declaration with no extra random component."""
    return NS(Damage=amount, Tag=tag, Spread=0, Pierce=0, Rupture=0, Shred=0,
              PlusOne=0, Crit=0, DamageType="")


class BindMissTests(unittest.TestCase):
    """Use a current ability, equipped item, loaded upgrade and active two-sided link."""

    def setUp(self):
        """Install the stock effect shape under arbitrary fixture template names."""
        f = self.fx = attacks.BindReleaseTests()
        f.setUp()
        f.miss.bApplyOnMiss = True
        f.miss.bIgnoreBaseDamage = f.miss.bAllowWeaponUpgrade = True
        f.miss.bAllowFreeKill = f.miss.bBypassShields = False
        f.miss.DamageTag = "Miss"
        f.miss.TargetConditions, f.miss.DamageTypes = UCArray(), UCArray()
        f.miss.EffectDamageValue = damage(0, "")
        f.hit.bApplyOnMiss = f.hit.bIgnoreBaseDamage = False
        f.hit.DamageTag = ""
        f.tpl.bAllowBonusWeaponEffects = f.tpl.bAllowAmmoEffects = True
        f.tpl.AbilityToHitCalc.bReactionFire = f.tpl.AbilityToHitCalc.bIndirectFire = False
        f.tpl.AbilityToHitCalc.bMultiTargetOnly = False
        f.enemy.IsImmuneToDamage = Mock(return_value=False)
        self.weapon = NS(ExtraDamage=UCArray(), BonusWeaponEffects=UCArray())
        self.upgrade = NS(DataName="RenamedPart", BonusDamage=damage(2),
                          GetBonusAmountFn=Mock(side_effect=AssertionError("upgrade callback")))
        self.names = UCArray([self.upgrade.DataName])
        self.item = NS(ObjectID=301, OwnerStateObject=attacks.ref(1), bRemoved=False,
                       GetMyTemplate=lambda: self.weapon, HasLoadedAmmo=lambda: False,
                       GetMyWeaponUpgradeTemplateNames=lambda: UCArray(self.names))
        f.objects[301] = self.item
        f.attacker.InventoryItems = UCArray([attacks.ref(301)])
        f.ability.SourceWeapon = attacks.ref(301)
        f.ability.GetSourceWeapon = lambda: self.item
        f.ability.bRemoved = False
        self.manager = NS(FindItemTemplate=Mock(side_effect=lambda key:
            self.upgrade if key == "RenamedPart" else None))

    def test_miss_counts_once_without_graze(self):
        """60% full hits plus 30% misses qualify, 10% grazes do not."""
        self.assertAlmostEqual(36, self.fx.bonus())
        self.upgrade.GetBonusAmountFn.assert_not_called()
