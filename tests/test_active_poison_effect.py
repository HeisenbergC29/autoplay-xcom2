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
                     TargetConditions=stats.UCArray(), ApplyChanceFn=None, ApplyChance=0,
                     MinStatContestResult=0, MaxStatContestResult=0, DamageTag='',
                     bAllowWeaponUpgrade=False, bAllowFreeKill=False, bExplosiveDamage=False,
                     bAlwaysKillsCivilians=False, bIgnoreArmor=True,
                     EffectDamageValue=NS(DamageType='Poison', Damage=1, Spread=0, PlusOne=0, Crit=0))]),
              WatchRule='turn_begin', bInfiniteDuration=False, bCanTickEveryAction=True,
              bConvertTurnsToActions=True, iNumTurns=9,
              IsTickEveryAction=Mock(side_effect=AssertionError('clock callback ran')),
              EffectTickedFn=Mock(side_effect=AssertionError('tick callback ran')))


class ActivePoisonEffectTests(unittest.TestCase):
    """Confirm membership and authorization through the real public UC reader."""

    def setUp(self):
        """Use shared native history fixtures and expose each reader's scalar outputs."""
        self.fx = stats.LiveUnitStatsTests()
        self.fx.setUp()
        self.uc = self.fx.uc
        self.uc['X2Effect_ApplyWeaponDamage'] = (
            lambda effect: effect if effect and effect.Class == 'X2Effect_ApplyWeaponDamage' else None)
        self.uc['NativeClasses'] = {kind: kind for kind in (
            'X2Effect_PersistentStatChange', 'X2Effect_ApplyWeaponDamage', 'XComGameState_Effect')}
        self.uc.update(eGameRule_PlayerTurnBegin='turn_begin', eGameRule_PlayerTurnEnd='turn_end')
        self.fx.own.GetMyTemplate.return_value.bCanTickEffectsEveryAction = False
        body = function_body(self.fx.source, 'ReadActivePoisonEffect')
        body = re.sub(r'return (true|false);', r'return (\1, EffectID);', body)
        self.read = compile_fragment('ReadActivePoisonEffect', 'History,HistoryIndex,UnitID,EffectID',
                                     body, self.uc)
        body = function_body(self.fx.source, 'ReadActivePoisonClock')
        body = re.sub(r'return (true|false);', r'return (\1, Remaining, ClockUnit);', body)
        self.read_clock = compile_fragment('ReadActivePoisonClock',
            'History,HistoryIndex,UnitID,EffectID,Remaining,ClockUnit', body, self.uc)
        body = function_body(self.fx.source, 'ReadActivePoisonTickDamage')
        body = re.sub(r'return (true|false);', r'return (\1, Damage);', body)
        self.read_damage = compile_fragment('ReadActivePoisonTickDamage',
            'History,HistoryIndex,UnitID,EffectID,Damage', body, self.uc)

    def install(self, oid, template, unit=None):
        """Attach an effect state with reciprocal native target identity."""
        subject = self.fx.own if unit is None else unit
        effect = stats.EffectFixture()
        effect.ObjectID = oid
        effect.Class = 'XComGameState_Effect'
        effect.iTurnsRemaining = 3
        effect.ApplyEffectParameters = NS(TargetStateObjectRef=NS(ObjectID=subject.ObjectID))
        effect.GetX2Effect = Mock(return_value=template)
        self.fx.history.objects[oid] = effect
        subject.AffectedByEffects.append(NS(ObjectID=oid))
        return effect

    def inspect(self, oid=11, index=42):
        """Run the public reader with stale output so reset behavior is observable."""
        return self.read(self.fx.history, index, oid, 999)

    def clock(self, effect=65, oid=11, index=42):
        """Run the timer reader with stale outputs to verify its reset contract."""
        return self.read_clock(self.fx.history, index, oid, effect, 999, 'actions')

    def damage(self, effect=65, oid=11, index=42):
        """Run the tick reader with a stale amount to verify its reset contract."""
        return self.read_damage(self.fx.history, index, oid, effect, 999)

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

    def test_effect_reference_and_template_classification(self):
        """Reuse a single reference-only lookup and preserve unknown vs unrelated identity."""
        template = stock_poison()
        effect = self.install(65, template)
        resolve = self.uc['ResolveUnitEffectReference']
        self.assertIs(effect, resolve(self.fx.history, 42, 11, 65))
        self.assertIsNone(resolve(self.fx.history, 42, 21, 65))
        self.assertIsNone(resolve(self.fx.history, 41, 11, 65))
        classify = self.uc['ClassifyPoisonTemplate']
        self.assertEqual(1, classify(template))
        self.assertEqual(-1, classify(None))
        template.DamageTypes[:] = ['Fire']
        self.assertEqual(0, classify(template))

    def test_clock_unit_matches_both_action_flags_and_supported_turn_rules(self):
        """A per-action template needs an opted-in target; group ticks remain unknown."""
        poison = stock_poison()
        target = self.fx.own.GetMyTemplate.return_value
        unit = self.uc['PoisonClockUnit']
        for rule, effect_flag, target_flag, expected in (
                ('turn_begin', True, False, 'turns'), ('turn_end', False, True, 'turns'),
                ('turn_begin', True, True, 'actions'), ('group', True, True, 'actions'),
                ('group', False, True, 'unknown'), ('custom', True, False, 'unknown')):
            with self.subTest(rule=rule, effect_flag=effect_flag, target_flag=target_flag):
                poison.WatchRule = rule
                poison.bCanTickEveryAction = effect_flag
                target.bCanTickEffectsEveryAction = target_flag
                self.assertEqual(expected, unit(poison, target))
        self.assertEqual('unknown', unit(poison, None))
        poison.bInfiniteDuration = True
        self.assertEqual('infinite', unit(poison, target))

    def test_e2e_clock_reads_same_effect_on_turn_and_action_targets(self):
        """The active reader supplies one ID, and the clock keeps the stored remaining counter."""
        poison = stock_poison()
        effect = self.install(65, poison)
        other = stats.UnitFixture(12, 'RenamedActionTarget')
        other.GetMyTemplate.return_value.bCanTickEffectsEveryAction = True
        self.fx.history.objects[12] = other
        action_effect = self.install(66, poison, other)
        effect.iTurnsRemaining = 2
        action_effect.iTurnsRemaining = 5
        self.assertEqual((True, 65), self.inspect())
        self.assertEqual((True, 66), self.inspect(oid=12))
        self.assertEqual((True, 2, 'turns'), self.clock(effect=65))
        self.assertEqual((True, 5, 'actions'), self.clock(effect=66, oid=12))
        poison.bConvertTurnsToActions = False
        self.assertEqual((True, 5, 'actions'), self.clock(effect=66, oid=12))
        poison.IsTickEveryAction.assert_not_called()
        poison.EffectTickedFn.assert_not_called()

    def test_e2e_clock_distinguishes_infinite_unknown_and_expired(self):
        """A stock infinite sentinel is not a one-tick duration; finite zero has expired."""
        poison = stock_poison()
        effect = self.install(65, poison)
        poison.WatchRule = 'group'
        effect.iTurnsRemaining = 1
        self.assertEqual((True, 1, 'unknown'), self.clock())
        poison.bInfiniteDuration = True
        self.assertEqual((True, 0, 'infinite'), self.clock())
        poison.bInfiniteDuration = False
        for raw in (0, -1):
            effect.iTurnsRemaining = raw
            self.assertEqual((False, 0, 'unknown'), self.clock())

    def test_e2e_clock_requires_current_owned_membership_and_stock_state(self):
        """Early removal, unlisted IDs, state overrides and enemies do not supply a clock."""
        poison = stock_poison()
        effect = self.install(65, poison)
        effect.Class = 'CustomEffectState'
        self.assertEqual((False, 0, 'unknown'), self.clock())
        effect.Class = 'XComGameState_Effect'
        effect.bRemoved = True
        self.fx.history.index = 43
        self.assertEqual((False, 0, 'unknown'), self.clock(index=43))
        effect.bRemoved = False
        self.fx.own.AffectedByEffects.clear()
        self.fx.history.GetGameStateForObjectID.reset_mock()
        self.assertEqual((False, 0, 'unknown'), self.clock(index=43))
        self.assertNotIn((65, 'reference', 43), [call.args for call in self.fx.history.GetGameStateForObjectID.call_args_list])
        enemy = self.install(66, poison, self.fx.enemy)
        self.assertEqual((False, 0, 'unknown'), self.clock(effect=66, oid=21, index=43))
        enemy.GetX2Effect.assert_not_called()

    def test_e2e_clock_invalidates_snapshot_during_read(self):
        """A resolved template cannot publish its value after the history advances."""
        poison = stock_poison()
        effect = self.install(65, poison)
        self.assertEqual((False, 0, 'unknown'), self.clock(index=41))
        self.assertEqual((True, 65), self.inspect())

        def advance_history():
            """Imitate a native state change while resolving the active template."""
            self.fx.history.index = 43
            return poison

        effect.GetX2Effect.side_effect = advance_history
        self.assertEqual((False, 0, 'unknown'), self.clock())
        effect.GetX2Effect.side_effect = None
        effect.iTurnsRemaining = 2
        self.assertEqual((True, 2, 'turns'), self.clock(index=43))

    def test_resolve_own_effect_state_rechecks_membership_and_target(self):
        """A current reciprocal reference is required even if a state exists at that ID."""
        state = self.install(65, stock_poison())
        resolve = self.uc['ResolveOwnEffectState']
        self.assertIs(state, resolve(self.fx.history, 42, self.fx.own, 65))
        self.assertIsNone(resolve(self.fx.history, 41, self.fx.own, 65))
        self.assertIsNone(resolve(self.fx.history, 42, self.fx.enemy, 65))
        state.ApplyEffectParameters.TargetStateObjectRef.ObjectID = 21
        self.assertIsNone(resolve(self.fx.history, 42, self.fx.own, 65))
        state.GetX2Effect.assert_not_called()

    def test_current_poison_template_validates_shape_and_lifetime(self):
        """Expired finite states yield no template; a live infinite state needs no counter."""
        poison = stock_poison()
        state = self.install(65, poison)
        template = self.uc['CurrentPoisonTemplate']
        self.assertIsNone(template(None))
        self.assertIs(poison, template(state))
        state.iTurnsRemaining = 0
        self.assertIsNone(template(state))
        poison.bInfiniteDuration = True
        self.assertIs(poison, template(state))
        poison.ApplyOnTick.clear()
        self.assertIsNone(template(state))

    def test_nominal_damage_rejects_conditional_or_variable_tick(self):
        """Each nonstandard damage parameter is unknown without invoking native callbacks."""
        read = self.uc['NominalPoisonTickDamage']
        poison = stock_poison()
        child = poison.ApplyOnTick[0]
        self.assertEqual(1, read(poison))
        callback = Mock(side_effect=AssertionError('chance callback ran'))
        for field, value in (
                ('TargetConditions', stats.UCArray([NS()])), ('ApplyChanceFn', callback),
                ('ApplyChance', 25), ('MinStatContestResult', 1), ('MaxStatContestResult', 2),
                ('DamageTag', 'Extra'), ('bAllowWeaponUpgrade', True), ('bAllowFreeKill', True),
                ('bExplosiveDamage', True), ('bAlwaysKillsCivilians', True)):
            with self.subTest(field=field):
                original = getattr(child, field)
                setattr(child, field, value)
                self.assertEqual(-1, read(poison))
                setattr(child, field, original)
        for field, value in (('Damage', -1), ('Spread', 2), ('Spread', -1), ('PlusOne', 50), ('Crit', 1)):
            with self.subTest(field=field, value=value):
                raw = child.EffectDamageValue
                original = getattr(raw, field)
                setattr(raw, field, value)
                self.assertEqual(-1, read(poison))
                setattr(raw, field, original)
        callback.assert_not_called()

    def test_e2e_tick_damage_reads_changed_amount_and_known_zero(self):
        """A confirmed ID yields the current declared number, independent of status names."""
        poison = stock_poison()
        state = self.install(65, poison)
        known, effect_id = self.inspect()
        self.assertTrue(known)
        self.assertEqual((True, 1), self.damage(effect=effect_id))
        child = poison.ApplyOnTick[0]
        child.EffectDamageValue.Damage = 4
        child.bIgnoreArmor = False
        self.assertEqual((True, 4), self.damage(effect=effect_id))
        child.EffectDamageValue.Damage = 0
        self.assertEqual((True, 0), self.damage(effect=effect_id))
        child.ApplyChance = 30
        self.assertEqual((True, effect_id), self.inspect())
        self.assertEqual((False, 0), self.damage(effect=effect_id))
        state.GetX2Effect.assert_called()
        poison.EffectTickedFn.assert_not_called()

    def test_e2e_tick_damage_rejects_replaced_children_and_inactive_states(self):
        """An earlier positive ID cannot supply damage after its template or state changes."""
        poison = stock_poison()
        state = self.install(65, poison)
        self.assertEqual((True, 65), self.inspect())
        child = poison.ApplyOnTick[0]
        child.Class = 'CustomTickDamage'
        self.assertEqual((False, 0), self.damage())
        child.Class = 'X2Effect_ApplyWeaponDamage'
        poison.ApplyOnTick.clear()
        self.assertEqual((False, 0), self.damage())
        poison.ApplyOnTick.extend((child, child))
        self.assertEqual((False, 0), self.damage())
        poison.ApplyOnTick.pop()
        state.iTurnsRemaining = 0
        self.assertEqual((False, 0), self.damage())
        poison.bInfiniteDuration = True
        self.assertEqual((True, 1), self.damage())
        state.bRemoved = True
        self.assertEqual((False, 0), self.damage())

    def test_e2e_tick_damage_uses_current_owned_history(self):
        """Stale and unauthorized reads clear the result, including a mid-read frame change."""
        poison = stock_poison()
        state = self.install(65, poison)
        enemy = self.install(66, poison, self.fx.enemy)
        self.assertEqual((False, 0), self.damage(effect=66, oid=21))
        enemy.GetX2Effect.assert_not_called()
        self.assertEqual((False, 0), self.damage(index=41))
        state.GetX2Effect.assert_not_called()
        self.assertEqual((True, 65), self.inspect())

        def advance_history():
            """Keep the original template visible while invalidating the requested frame."""
            self.fx.history.index = 43
            return poison

        state.GetX2Effect.side_effect = advance_history
        self.assertEqual((False, 0), self.damage())
        state.GetX2Effect.side_effect = None
        self.assertEqual((True, 65), self.inspect(index=43))
        self.assertEqual((True, 1), self.damage(index=43))
        self.assertIn((65, 'reference', 43),
                      [call.args for call in self.fx.history.GetGameStateForObjectID.call_args_list])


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

    def test_stock_clock_uses_target_capability_before_turn_watch_rule(self):
        """Pin native registration, conversion and decrement to their distinct contracts."""
        root = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        persistent = (root / 'X2Effect_Persistent.uc').read_text(encoding='utf-8-sig', errors='replace')
        state = (root / 'XComGameState_Effect.uc').read_text(encoding='utf-8-sig', errors='replace')
        status = (root / 'X2StatusEffects.uc').read_text(encoding='utf-8-sig', errors='replace')
        poison = function_body(status, 'CreatePoisonedStatusEffect')
        self.assertIn('eGameRule_PlayerTurnBegin', poison)
        self.assertIn('bCanTickEveryAction = true', poison)
        self.assertIn('bCanTickEveryAction && TargetUnitState.GetMyTemplate().bCanTickEffectsEveryAction',
                      function_body(persistent, 'IsTickEveryAction'))
        self.assertIn('PostCreateInit( ApplyEffectParameters, WatchRule, NewGameState )', persistent)
        registration = function_body(state, 'PostCreateInit')
        self.assertLess(registration.index('IsTickEveryAction(TargetUnitState)'),
                        registration.index('WatchRule == eGameRule_PlayerTurnBegin'))
        self.assertIn("'AbilityActivated', OnAbilityActivated", registration)
        self.assertIn('bTickPerActionEffects', function_body(state, 'OnAbilityActivated'))
        self.assertIn('bConvertTurnsToActions && IsTickEveryAction(TargetState)',
                      function_body(persistent, 'GetStartingNumTurns'))
        self.assertIn('kNewEffectState.iTurnsRemaining -= 1', function_body(persistent, 'OnEffectTicked'))

    def test_stock_tick_reads_declared_damage_before_rolls_and_modifiers(self):
        """Check the WOTC config assignment and its path into native damage calculation."""
        root = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        status = (root / 'X2StatusEffects.uc').read_text(encoding='utf-8-sig', errors='replace')
        weapon_damage = (root / 'X2Effect_ApplyWeaponDamage.uc').read_text(encoding='utf-8-sig', errors='replace')
        poison = function_body(status, 'CreatePoisonedStatusEffect')
        self.assertIn('DamageEffect.EffectDamageValue.Damage = default.POISONED_DAMAGE', poison)
        self.assertIn('DamageEffect.bAllowFreeKill = false', poison)
        self.assertIn('return EffectDamageValue;', function_body(weapon_damage, 'GetBonusEffectDamageValue'))
        calculation = function_body(weapon_damage, 'CalculateDamageAmount')
        self.assertIn('BonusEffectDamageValue = GetBonusEffectDamageValue(', calculation)
        self.assertIn('WeaponDamage = BaseDamageValue.Damage + ExtraDamageValue.Damage + BonusEffectDamageValue.Damage',
                      calculation)
        self.assertIn('BonusEffectDamageValue.Spread', calculation)
        self.assertIn('PlusOneDamage(BonusEffectDamageValue.PlusOne)', calculation)


if __name__ == '__main__':
    unittest.main()
