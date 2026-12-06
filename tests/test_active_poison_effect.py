"""Exercise the poison reader with controlled native history and effect states."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_live_unit_stats as stats
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CHECKS, function_body


def stock_poison():
    """Produce stock effect declarations with deliberately arbitrary display identities."""
    return NS(Class='X2Effect_PersistentStatChange', EffectName='RenamedStatus',
              DamageTypes=stats.UCArray(['Poison']), ApplyOnTick=stats.UCArray([
                  NS(Class='X2Effect_ApplyWeaponDamage', bIgnoreBaseDamage=True,
                     EffectDamageValue=NS(DamageType='Poison', Damage=1))]),
              EffectTickedFn=Mock(side_effect=AssertionError('tick callback ran')))


class ActivePoisonEffectTests(unittest.TestCase):
    """Confirm membership and authorization through the real public UC reader."""

    def setUp(self):
        """Use shared native history fixtures and adapt the one scalar out parameter."""
        self.fx = stats.LiveUnitStatsTests()
        self.fx.setUp()
        self.uc = self.fx.uc
        self.uc['X2Effect_ApplyWeaponDamage'] = (
            lambda effect: effect if effect and effect.Class == 'X2Effect_ApplyWeaponDamage' else None)
        self.uc['NativeClasses'] = {kind: kind for kind in (
            'X2Effect_PersistentStatChange', 'X2Effect_ApplyWeaponDamage')}
        body = function_body(self.fx.source, 'ReadActivePoisonEffect')
        body = re.sub(r'return (true|false);', r'return (\1, EffectID);', body)
        self.read = compile_fragment('ReadActivePoisonEffect', 'History,HistoryIndex,UnitID,EffectID',
                                     body, self.uc)

    def install(self, oid, template, unit=None):
        """Attach an effect state with reciprocal native target identity."""
        subject = self.fx.own if unit is None else unit
        effect = stats.EffectFixture()
        effect.ObjectID = oid
        effect.ApplyEffectParameters = NS(TargetStateObjectRef=NS(ObjectID=subject.ObjectID))
        effect.GetX2Effect = Mock(return_value=template)
        self.fx.history.objects[oid] = effect
        subject.AffectedByEffects.append(NS(ObjectID=oid))
        return effect

    def inspect(self, oid=11, index=42):
        """Run the public reader with stale output so reset behavior is observable."""
        return self.read(self.fx.history, index, oid, 999)

    def test_tick_child_recognition(self):
        """Use effect types and damage configuration rather than display names."""
        matches = self.uc['HasSupportedPoisonTick']
        effect = stock_poison()
        self.assertTrue(matches(effect))
        self.assertFalse(matches(None))
        effect.ApplyOnTick[0].EffectDamageValue.DamageType = 'Acid'
        self.assertFalse(matches(effect))
        effect.ApplyOnTick[0].EffectDamageValue.DamageType = 'Poison'
        effect.ApplyOnTick[0].bIgnoreBaseDamage = False
        self.assertFalse(matches(effect))
        effect.ApplyOnTick[0].bIgnoreBaseDamage = True
        effect.ApplyOnTick[0].Class = 'DerivedTickDamage'
        self.assertFalse(matches(effect))
        effect.ApplyOnTick[0].Class = 'X2Effect_ApplyWeaponDamage'
        effect.ApplyOnTick.append(effect.ApplyOnTick[0])
        self.assertFalse(matches(effect))
        effect.EffectTickedFn.assert_not_called()

    def test_single_reference_contract(self):
        """Read one reference using the requested history index and target ID."""
        lookup = self.uc['ReadPoisonEffectReference']
        history = self.fx.history
        template = stock_poison()
        effect = self.install(63, template)
        self.assertEqual(63, lookup(history, 42, 11, 63))
        history.GetGameStateForObjectID.assert_called_with(63, 'reference', 42)
        self.assertEqual(-1, lookup(history, 42, 21, 63))
        self.assertEqual(-1, lookup(history, 41, 11, 63))
        self.assertEqual(-1, lookup(history, 42, 11, 0))
        self.assertEqual(-1, lookup(history, 42, 11, 64))
        effect.ObjectID = 64
        self.assertEqual(-1, lookup(history, 42, 11, 63))
        effect.ObjectID = 63
        template.DamageTypes[:] = ['Fire']
        self.assertEqual(0, lookup(history, 42, 11, 63))
        template.DamageTypes[:] = ['Poison'] * 33
        self.assertEqual(-1, lookup(history, 42, 11, 63))

    def test_e2e_effect_starts_and_is_removed(self):
        """Distinguish empty, active and cleansed states through the same unit reader."""
        self.assertEqual((True, 0), self.inspect())
        poison = stock_poison()
        self.install(64, NS(DamageTypes=stats.UCArray(['Fire'])))
        effect = self.install(65, poison)
        self.assertEqual((True, 65), self.inspect())
        self.fx.own.GetMyTemplate.return_value.name = 'RenamedModUnit'
        poison.EffectName = 'UnrelatedName'
        poison.ApplyOnTick[0].EffectDamageValue.Damage = 0
        self.assertEqual((True, 65), self.inspect())

        self.fx.history.index = 43
        effect.bRemoved = True
        effect.GetX2Effect.reset_mock()
        self.assertEqual((True, 0), self.inspect(index=43))
        effect.GetX2Effect.assert_not_called()
        poison.EffectTickedFn.assert_not_called()

    def test_e2e_rejects_duplicate_or_unresolved_evidence(self):
        """A positive match cannot validate a second candidate or unreadable snapshot."""
        self.install(65, stock_poison())
        self.assertEqual((True, 65), self.inspect())
        self.fx.own.AffectedByEffects.append(NS(ObjectID=99))
        self.assertEqual((False, 0), self.inspect())
        self.fx.own.AffectedByEffects.pop()
        self.fx.own.AffectedByEffects.append(NS(ObjectID=65))
        self.assertEqual((False, 0), self.inspect())
        self.fx.own.AffectedByEffects.pop()
        self.install(66, stock_poison())
        self.assertEqual((False, 0), self.inspect())

    def test_e2e_unknown_poison_and_missing_template(self):
        """Unknown poison and missing loaded templates cannot certify absence."""
        poison = stock_poison()
        poison.Class = 'CustomPoison'
        effect = self.install(65, poison)
        self.assertEqual((False, 0), self.inspect())
        effect.GetX2Effect.return_value = None
        self.assertEqual((False, 0), self.inspect())

    def test_e2e_requires_local_live_subject_and_current_history(self):
        """Visibility of an enemy alone cannot authorize an active effect read."""
        enemy_effect = self.install(65, stock_poison(), self.fx.enemy)
        self.assertEqual((False, 0), self.inspect(21))
        enemy_effect.GetX2Effect.assert_not_called()
        self.assertEqual((False, 0), self.inspect(index=41))
        self.fx.own.IsAlive.return_value = False
        self.assertEqual((False, 0), self.inspect())
        self.fx.own.IsAlive.return_value = True
        self.fx.own.AffectedByEffects[:] = [NS(ObjectID=65)] * 129
        self.assertEqual((False, 0), self.inspect())

    def test_e2e_history_changed_after_positive_match(self):
        """Discard an identified effect if the history advances during the read."""
        poison = stock_poison()
        effect = self.install(65, poison)
        next_effect = self.install(66, NS(DamageTypes=stats.UCArray(['Fire'])))

        def advance_history():
            """Imitate an effect lookup that re-enters the game and advances history."""
            self.fx.history.index = 43
            return poison

        effect.GetX2Effect.side_effect = advance_history
        self.assertEqual((False, 0), self.inspect())
        next_effect.GetX2Effect.assert_not_called()


@unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'private SDK required')
class ActivePoisonEffectSDKTests(unittest.TestCase):
    """Check stock declarations and attachment semantics against supplied SDK source."""

    def test_stock_poison_shape_and_link(self):
        """The active parent and damage child are explicitly declared by WOTC."""
        root = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        status = (root / 'X2StatusEffects.uc').read_text(encoding='utf-8-sig', errors='replace')
        poison = function_body(status, 'CreatePoisonedStatusEffect')
        for token in ("new class'X2Effect_PersistentStatChange'", "DamageTypes.AddItem('Poison')",
                      "new class'X2Effect_ApplyWeaponDamage'", "EffectDamageValue.DamageType = 'Poison'",
                      "bIgnoreBaseDamage = true", 'ApplyOnTick.AddItem(DamageEffect)'):
            self.assertIn(token, poison)
        effect = (root / 'XComGameState_Effect.uc').read_text(encoding='utf-8-sig', errors='replace')
        self.assertIn('TargetStateObjectRef', effect)
        self.assertIn("class'X2Effect'.static.GetX2Effect(EffectTemplateRef)",
                      function_body(effect, 'GetX2Effect'))


if __name__ == '__main__':
    unittest.main()
