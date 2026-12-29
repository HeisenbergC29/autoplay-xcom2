"""Exercise installed enemy facts through the ordinary legal action scan.

Actual planner methods run against controlled stock history, inventory, effect
declarations, visibility and previews. Native callbacks and combat stay in WOTC.
"""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_release_attack as bind
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CHECKS, function_body
from uc_math import load_uc_function
from test_mission_log import LOG, record
from test_mission_evidence_v101 import cli


KNOWLEDGE = bind.CLASSES / 'APX_EnemyKnowledge.uc'


def mind_control(turns=1, **overrides):
    """Supply stock-shaped configuration fields, without running effect code."""
    fields = dict(iNumTurns=turns, iNumTurnsForAI=0, bInfiniteDuration=False,
                  bCanTickEveryAction=False, bTickWhenApplied=False,
                  bIgnorePlayerCheckOnTick=False, WatchRule='turn_begin',
                  TickTriggers=UCArray(), ApplyOnTick=UCArray(),
                  EffectAddedFn=None, EffectTickedFn=None)
    return bind.effect_template('X2Effect_MindControl', **(fields | overrides))


class AttackTargetThreatTests(unittest.TestCase):
    """Compare targets with the same previews and different installed facts."""

    def setUp(self):
        """Bind real knowledge readers and the existing legal-action test fixture."""
        self.fx = bind.BindReleaseTests()
        self.fx.setUp()
        self.fx.history.GetGameStateForObjectID.side_effect = (
            lambda oid, *_: self.fx.objects.get(oid))
        self.fx.objects[9] = NS(bRemoved=False, IsAIPlayer=lambda: True)
        self.env = dict(XCOMHISTORY=self.fx.history, eReturnType_Reference='reference',
                        XComGameState_Ability=lambda obj: obj,
                        XComGameState_Player=lambda obj: obj,
                        X2WeaponTemplate=lambda obj: obj, X2Effect_MindControl=lambda obj: obj,
                        X2AbilityTrigger_PlayerInput=lambda obj: obj if obj == 'input' else None,
                        eGameRule_PlayerTurnBegin='turn_begin', eTeam_TheLost='Lost',
                        eStat_Offense='eStat_Offense', eHostility_Offensive='offensive',
                        Capability_Control=1, Capability_Area=2, Capability_Support=4,
                        Max=max, FMax=max, float=float)
        for name in ('MeanWeaponDamage', 'WeaponThreatWeight', 'AttackTargetThreatValue'):
            self.env[name] = load_uc_function(KNOWLEDGE, name)
        for name, params in (
            ('HasPlayerInputTrigger', 'Template'),
            ('EffectCapabilities', 'Effect'),
            ('AreaStyleCapability', 'Style'),
            ('MindControlNominalTurns', 'Effect,bAICaster'),
            ('PrimaryWeaponMeanDamage', 'Enemy,WeaponAim=0'),
            ('TargetEffectCapabilities', 'Effects,bReadDuration,bAICaster,MindControlTurns'),
            ('CapabilityFlags', 'Enemy,bReadDuration=False,MindControlTurns=0'),
            ('AttackTargetThreat', 'Enemy'),
        ):
            self.env[name] = self.compile(name, params)

        self.fx.env['EnemyKnowledge'].AttackTargetThreat = self.env['AttackTargetThreat']
        for enemy in (self.fx.enemy, self.fx.other):
            enemy.Abilities = UCArray()
            enemy.AppliedEffects.clear()
            enemy.stats['eStat_Offense'] = 65
            enemy.stats['eStat_HP'] = 3
            enemy.weapon = NS(BaseDamage=NS(Damage=6, PlusOne=0), Aim=0)
            enemy.GetPrimaryWeapon = lambda unit=enemy: NS(GetMyTemplate=lambda: unit.weapon)
        self.fx.preview = {oid: (4, 4, 0, 75, 0) for oid in (10, 11)}

    def compile(self, name, params):
        """Adapt optional scalar out parameters, stock literals and default locals."""
        body = function_body(KNOWLEDGE.read_text(), name)
        body = body.replace("class'X2Effect_MindControl'", "'X2Effect_MindControl'")
        if name == 'PrimaryWeaponMeanDamage':
            body = re.sub(r'return ([^;]+);', r'return (\1,WeaponAim);', body)
        if name == 'CapabilityFlags':
            body = 'bAICaster = false;' + body
        if name in ('TargetEffectCapabilities', 'CapabilityFlags'):
            body = 'Flags = 0;' + body
            body = re.sub(r'return (Flags|0);', r'return (\1,MindControlTurns);', body)
            body = re.sub(r'Flags = Flags \| (TargetEffectCapabilities\([^;]+\));',
                          r'EffectFlags,MindControlTurns = \1; Flags = Flags | EffectFlags;', body)
        if name == 'AttackTargetThreat':
            body = body.replace('AttackMean = ConeEffectMean(Enemy, ConeDetail);',
                                'AttackMean,ConeDetail = ConeEffectMean(Enemy);')
            body = body.replace('MeanDamage = PrimaryWeaponMeanDamage(Enemy, WeaponAim);',
                                'MeanDamage,WeaponAim = PrimaryWeaponMeanDamage(Enemy);')
            body = body.replace('Flags = CapabilityFlags(Enemy, true, MindControlTurns);',
                                'Flags,MindControlTurns = CapabilityFlags(Enemy, true);')
        return compile_fragment(name, params, body, self.env)

    def install(self, enemy, oid, target=(), multi=(), shooter=(), style=None,
                trigger='input', hostility='offensive'):
        """Install a loaded ability and the native reference on its owner."""
        template = NS(DataName='RenamedAbility', AbilityTriggers=UCArray([trigger]),
                      Hostility=hostility, AbilityTargetEffects=UCArray(target),
                      AbilityMultiTargetEffects=UCArray(multi), AbilityShooterEffects=UCArray(shooter),
                      AbilityMultiTargetStyle=style)
        ability = NS(bRemoved=False, OwnerStateObject=bind.ref(enemy.ObjectID),
                     GetMyTemplate=lambda: template)
        self.fx.objects[oid] = ability
        enemy.Abilities.append(bind.ref(oid))
        return template, ability

    def winner(self):
        """Resolve the selected target from the actual native attack competition."""
        found, action, index, *_ = self.fx.choose()
        self.assertTrue(found)
        return action.AvailableTargets[index].PrimaryTarget.ObjectID

    def test_numeric_budgets_and_threat_affect_only_elimination(self):
        """Base weapon caps leave room for capabilities and a bounded duration."""
        value = self.env['AttackTargetThreatValue']
        self.assertAlmostEqual(1.5, value(10, False, False, False, 8))
        self.assertAlmostEqual(1.65, value(10, True, False, False, 1))
        self.assertAlmostEqual(1.70, value(10, True, False, False, 3))
        self.assertAlmostEqual(1.925, value(10, True, True, True, 999))
        cap = self.fx.env['BoundedKillThreat']
        self.assertEqual(1.5, cap(10, False))
        self.assertEqual(1.925, cap(10, True))
        score = self.fx.env['ScoreDamage']
        self.assertEqual(score(3, 5, 9, 60, 1.5, 0, bDirectTarget=True),
                         score(3, 5, 9, 60, 1.925, 0, bDirectTarget=True))
        self.assertEqual(score(3, 5, 3, 60, 1.5, 0), score(3, 5, 3, 60, 1.925, 0))

    def test_exact_zero_and_exact_fraction_override_the_endpoint_estimate(self):
        """Only verified kill probability multiplies control, even when endpoint damage disagrees."""
        self.install(self.fx.other, 200, [mind_control(3)])
        score = self.fx.env['ScoreAttackWithKill']
        exact = NS(PriceStandard=lambda *_: True, StandardLoss=1, StandardShieldLoss=1,
                   StandardHit=75, StandardKill=0, SurvivingShred=0)
        shots = [(self.fx.ability, self.fx.targets[i], u) for i, u in enumerate((self.fx.enemy, self.fx.other))]
        plain, special = [score(*args, DirectShots=exact) for args in shots]
        self.assertEqual(0, special[1])
        self.assertEqual(plain, special)
        exact.StandardKill = 0.25
        self.fx.preview = {oid: (2, 2, 0, 75, 0) for oid in (10, 11)}
        plain, special = [score(*args, DirectShots=exact) for args in shots]
        self.assertEqual(0.25, special[1])
        self.assertAlmostEqual(65 * 0.25 * 0.20, special[0] - plain[0])

    def test_primary_weapon_and_current_aim(self):
        """An equipped gun, its numeric aim and current offense drive the estimate."""
        estimate = self.env['AttackTargetThreat']
        enemy, other = self.fx.enemy, self.fx.other
        self.assertAlmostEqual(estimate(enemy), estimate(other))
        other.GetMyTemplateName = lambda: 'DifferentUnit'
        self.assertAlmostEqual(estimate(enemy), estimate(other))
        other.weapon.BaseDamage.Damage = 3
        self.assertLess(estimate(other), estimate(enemy))
        base = estimate(other)
        other.weapon.Aim = 12
        self.assertGreater(estimate(other), base)
        other.stats['eStat_Offense'] = 53
        self.assertAlmostEqual(base, estimate(other))
        other.stats['eStat_Offense'] = 0
        self.assertLess(estimate(other), base)
        other.weapon = None
        self.assertEqual((-1, 0), self.env['PrimaryWeaponMeanDamage'](other))
        self.assertEqual(1.0, estimate(other))
        other.GetTeam.return_value = 'Lost'
        self.assertEqual(0.6, estimate(other))

    def test_direct_control_clock_and_conditional_effects(self):
        """Only a supported finite declaration contributes its nominal base duration."""
        turns = self.env['MindControlNominalTurns']
        for ai in (False, True):
            self.assertEqual(3 if ai else 1, turns(mind_control(1, iNumTurnsForAI=3), ai))
            self.assertEqual(2, turns(mind_control(2), ai))
        for fields in (dict(bInfiniteDuration=True), dict(WatchRule='other_phase'),
                       dict(bTickWhenApplied=True), dict(bCanTickEveryAction=True),
                       dict(bIgnorePlayerCheckOnTick=True), dict(bApplyOnHit=False),
                       dict(ApplyOnTick=UCArray([object()])), dict(TickTriggers=UCArray([object()])),
                       dict(EffectAddedFn=object()), dict(EffectTickedFn=object()),
                       dict(Class='CustomMindControl')):
            with self.subTest(fields=fields):
                self.assertEqual(0, turns(mind_control(3, **fields), True))
        self.assertEqual(0, turns(None, True))

    def test_capabilities_take_longest_confirmed_target_declaration(self):
        """One read counts positive target facts and omits unconfirmed sources."""
        enemy = self.fx.enemy
        area = bind.effect_template('X2AbilityMultiTarget_Cone')
        support = bind.effect_template('X2Effect_Marked')
        self.install(enemy, 200, [mind_control(2)], [mind_control(3), support],
                     shooter=[mind_control(15)], style=area)
        self.install(enemy, 201, [mind_control(15)], trigger='event')
        self.install(enemy, 202, [mind_control(15)], hostility='neutral')
        _, foreign = self.install(enemy, 203, [mind_control(15)])
        foreign.OwnerStateObject = bind.ref(11)
        _, removed = self.install(enemy, 204, [mind_control(15)])
        removed.bRemoved = True
        enemy.Abilities.append(bind.ref(200))
        self.assertEqual((7, 3), self.env['CapabilityFlags'](enemy, True))
        self.assertEqual((7, 0), self.env['CapabilityFlags'](enemy))
        self.fx.history.GetGameStateForObjectID.assert_any_call(200, 'reference', 42)
        self.fx.objects.pop(9)
        self.assertEqual((7, 0), self.env['CapabilityFlags'](enemy, True))

    def test_incomplete_duration_lists_and_stale_history(self):
        """Long lists omit duration and a moving history discards mixed evidence."""
        enemy = self.fx.enemy
        self.install(enemy, 200, [mind_control(15)] * 33, [mind_control(2)])
        self.assertEqual((1, 2), self.env['CapabilityFlags'](enemy, True))
        self.fx.history.GetCurrentHistoryIndex = Mock(side_effect=[42, 43])
        self.assertEqual((0, 0), self.env['CapabilityFlags'](enemy, True))
        enemy.Abilities = UCArray([bind.ref(200)] * 129)
        self.assertEqual((0, 0), self.env['CapabilityFlags'](enemy, True))

    def test_native_ranking_prefers_control_and_longer_declared_duration(self):
        """A Gas Station-shaped choice differentiates equal legal kills at the old cap."""
        left, right = self.fx.enemy, self.fx.other
        self.assertEqual(10, self.winner())
        left_template, _ = self.install(left, 200, [mind_control(1)])
        right_template, _ = self.install(right, 201, [mind_control(3)])
        self.assertEqual(11, self.winner())
        self.fx.targets.reverse()
        right_template.DataName = 'UnrelatedModName'
        self.assertEqual(11, self.winner())
        left_template.AbilityTargetEffects[0].iNumTurns = 4
        self.assertEqual(10, self.winner())

    def test_native_ranking_uses_area_and_preserves_legality_and_reliable_kills(self):
        """AoE raises an equal kill's value; poor previews or illegal actions still lose."""
        self.install(self.fx.other, 200, style=bind.effect_template('X2AbilityMultiTarget_Cone'))
        self.assertEqual(11, self.winner())
        self.fx.preview[11] = (4, 4, 0, 20, 0)
        self.assertEqual(10, self.winner())
        self.fx.preview[11] = (2, 2, 0, 100, 0)
        self.assertEqual(10, self.winner())
        self.fx.env['EnemyKnowledge'].AttackTargetThreat = Mock(
            wraps=self.env['AttackTargetThreat'])
        self.assertEqual(10, self.winner())
        self.fx.env['EnemyKnowledge'].AttackTargetThreat.assert_called_once_with(self.fx.enemy)
        self.fx.preview[11] = (4, 4, 0, 75, 0)
        self.fx.visible[:] = [bind.ref(10)]
        self.assertEqual(10, self.winner())
        self.fx.actions[0].AvailableCode = 'AA_CannotAfford_ActionPoints'
        self.assertFalse(self.fx.choose()[0])


class ProfileEvidenceTests(unittest.TestCase):
    """Read visible profile evidence once, preserving the original multipliers."""

    def test_profile_fields_and_zip(self):
        """Reject missing and inconsistent fields without backfilling an older session."""
        start = record(1, 'start', 'mission=Test|history=1|revision=mission-report-v167')
        profile = record(2, 'enemy_knowledge', 'source=visible_template|enemy=9|template=Test|primary_weapon=Gun'
                         '|weapon_mean_damage=4|aim=75|weapon_aim=0|threat_weight=1.5333|target_threat=1.5'
                         '|direct_kill_threat=1.75|capabilities=3|mind_control_nominal_turns=0')
        row = LOG.parse_record(profile)
        for key, bad in (('enemy', 0), ('source', 'unknown'), ('direct_kill_threat', 2),
                         ('weapon_aim', True), ('capabilities', 8), ('aim', None)):
            self.assertIsNone(LOG.EQUIPMENT.enemy_profile(row | {key: bad}))
        self.assertIsNone(LOG.EQUIPMENT.enemy_profile(row | dict(capabilities=2, mind_control_nominal_turns=1)))
        raw = start + '\n' + profile
        text, report = cli(raw, raw)
        result, = report['sessions'][0]['equipment_evidence']['enemy_profiles']
        self.assertEqual((True, True, False), (result['control'], result['area'], result['support']))
        self.assertIn('exposure=1.5 direct kill weight=1.75', text)
        older = LOG.analyze_logs([('Launch.log', raw.replace('v167', 'v166'))])
        self.assertNotIn('enemy_profiles', older['sessions'][0]['equipment_evidence'])


@unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'private SDK required')
class AttackTargetThreatSDKTests(unittest.TestCase):
    """Verify source contracts that the scorer relies on in the stock WOTC SDK."""

    def test_primary_weapon_aim_and_finite_mind_control_fields(self):
        """The flat item bonus and separate AI duration come from stock declarations."""
        root = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        effect = (root / 'X2Effect_MindControl.uc').read_text(encoding='utf-8-sig', errors='replace')
        self.assertIn('WatchRule=eGameRule_PlayerTurnBegin', effect)
        self.assertIn('PlayerState.IsAIPlayer() && (iNumTurnsForAI > 0)', effect)
        self.assertIn('NumTurns = iNumTurnsForAI;', effect)
        self.assertIn('return NumTurns + 1;', effect)
        item = (root / 'XComGameState_Item.uc').read_text(encoding='utf-8-sig', errors='replace')
        self.assertIn('return X2WeaponTemplate(m_ItemTemplate).Aim;', function_body(item, 'GetItemAimModifier'))


if __name__ == '__main__':
    unittest.main()
