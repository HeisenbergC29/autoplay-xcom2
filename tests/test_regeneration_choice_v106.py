"""#396. Compare legal last-point choices on the same WOTC preview, with and without a heal."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_release_attack as attacks
from test_live_unit_stats import UCArray


class RegenerationTests(unittest.TestCase):
    """Use the production scan and two candidate targets with current active effect references."""

    def setUp(self):
        """One standard point, an 85% shot for three HP and a competing two-HP shot."""
        f = self.f = attacks.BindReleaseTests()
        f.setUp()
        f.enemy.AppliedEffects.clear()
        f.attacker.ActionPoints = UCArray(["standard"])
        f.attacker.NumActionPoints = lambda *args: len(f.attacker.ActionPoints)
        f.attacker.IsConcealed = lambda: False
        f.tpl.Hostility = "offensive"
        f.hit.bIgnoreBaseDamage = False
        f.hit.DamageTag = ""
        f.ability.bRemoved = False
        self.cost = NS(Class="X2AbilityCost_ActionPoints", bFreeCost=False, bMoveCost=False,
                       GetPointCost=lambda *args: 1, AllowedTypes=UCArray(["standard"]))
        f.tpl.AbilityCosts = UCArray([self.cost])
        f.enemy.GetArmorMitigationForUnitFlag.return_value = 0
        f.other.GetArmorMitigationForUnitFlag.return_value = 0
        f.preview.update({10: (3, 3, 0, 85, 0), 11: (2, 2, 0, 85, 0)})
        tick = Mock(side_effect=AssertionError("no effect execution"))
        self.effect = attacks.effect_template("X2Effect_Regeneration", "RenamedHeal", HealAmount=2,
            MaxHealAmount=0, HealthRegeneratedName="", EventToTriggerOnHeal="", EffectTickedFn=tick,
            RegenerationTicked=tick, WatchRule="begin", bInfiniteDuration=True,
            bTickWhenApplied=False, bIgnorePlayerCheckOnTick=False, bCanTickEveryAction=False,
            ApplyOnTick=UCArray(), TickTriggers=UCArray())
        self.state = f.objects[222] = attacks.effect_state(222, self.effect, source=10, target=10)
        self.state.ApplyEffectParameters.PlayerStateObjectRef = attacks.ref(9)
        self.state.iTurnsRemaining = 1

    def test_native_ranking_changes_only_with_the_active_effect(self):
        """Switch targets on a current heal, then restore the original order when the link vanishes."""
        f = self.f
        before = f.choose()
        self.assertEqual(0, before[2])
        f.enemy.AffectedByEffects.append(attacks.ref(222))
        healed = f.choose()
        self.assertEqual(1, healed[2])
        self.assertAlmostEqual(5 + (2*8+4)*0.85, healed[3])
        f.enemy.AffectedByEffects.clear()
        self.assertEqual(before, f.choose())
        self.effect.EffectTickedFn.assert_not_called()
