"""#578. Price the installed cone effect without inventing a primary weapon."""

from copy import copy
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_attack_target_threat as attacks
import test_cone_replies as cones
from test_mission_evidence_v101 import cli
from test_mission_log import LOG, record
from test_recorder_terminal_limit_v52 import uc_concat
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body


def connect(ranking, reader):
    """Connect production cone and ranking methods, adapting just strings and out arguments."""
    env = ranking.env
    env.update(Cone=reader, Melee=reader.APX_MeleeReplies, X2Effect_ApplyWeaponDamage=lambda hit: hit,
               Join=lambda *args: ''.join(map(str, args)))
    source = attacks.KNOWLEDGE.read_text()
    select = function_body(source, 'UnarmedCone').replace("class'APX_ConeReplies'.static.", 'Cone.')
    select = re.sub(r'return ([^;]+);', r'return (\1,Detail);', select)
    env['UnarmedCone'] = compile_fragment('UnarmedCone', 'WorldHistory,Enemy,Detail', 'Selected=none;' + select, env)
    body = function_body(source, 'ConeEffectMean').replace('Ability = UnarmedCone(', 'Ability,Detail = UnarmedCone(')
    body = re.sub(r"if \(!class'APX_MeleeReplies'.static.ConeDamage\(Template, none, Low, High, Pierce\)",
                  'ok,Low,High,Pierce = Melee.ConeDamage(Template,none,0,0,0); if (!ok', body)
    body = re.sub(r'Detail = ([^;]*\$[^;]*);', lambda m: 'Detail = ' + uc_concat(m[1]) + ';', body)
    body = re.sub(r'return ([^;]+);', r'return (\1,Detail);', body)
    env['ConeEffectMean'] = compile_fragment('ConeEffectMean', 'Enemy', body, env)
    env['AttackTargetThreat'] = ranking.compile('AttackTargetThreat', 'Enemy')
    ranking.fx.env['EnemyKnowledge'].AttackTargetThreat = env['AttackTargetThreat']


class ConeSourceTests(unittest.TestCase):
    """Use a full legal two-target competition with the cone extracted by the #514 checks."""

    @classmethod
    def setUpClass(cls):
        """Share the existing reply method adapter, without inheriting its test suite."""
        cones.ConeTests.setUpClass()

    def setUp(self):
        """Transfer one installed cone-shaped declaration to a renamed enemy with no bound item."""
        self.rank = attacks.AttackTargetThreatTests()
        self.rank.setUp()
        fixture = cones.ConeTests()
        fixture.setUp()
        self.reader = fixture.reader()
        self.shot = fixture.a.strike
        self.template = self.shot.GetMyTemplate()
        self.template.AbilityTriggers[:] = ['input']
        self.template.AbilityMultiTargetStyle.IsA = lambda kind: kind == 'X2AbilityMultiTarget_Cone'
        self.shot.hit.IsA = lambda kind: kind == self.shot.hit.Class
        self.shot.hit.EnvironmentalDamageAmount = 15
        self.enemy = self.rank.fx.other
        self.enemy.GetPrimaryWeapon = lambda: None
        self.enemy.IsMeleeOnly = lambda: True
        self.enemy.Abilities.append(cones.ref(self.shot.ObjectID))
        self.shot.OwnerStateObject = cones.ref(self.enemy.ObjectID)
        self.rank.fx.objects[self.shot.ObjectID] = self.shot
        self.left = self.rank.fx.enemy
        self.left.weapon.BaseDamage.Damage = 3
        self.left.weapon.BaseDamage.PlusOne = 90
        connect(self.rank, self.reader)
        self.read = self.rank.env['ConeEffectMean']

    def test_controlled_facts_and_legal_ranking(self):
        """At 65 offense, the mean and area premium can reverse a tie under a changed declaration."""
        mean, detail = self.read(self.enemy)
        self.assertEqual(3.5, mean)
        self.assertIn('|cone_low=3|cone_high=4', detail)
        self.assertEqual(10, self.rank.winner())
        self.shot.hit.EffectDamageValue.PlusOne = 75
        self.assertEqual(11, self.rank.winner())
        self.template.DataName = 'Unrelated'
        self.enemy.GetMyTemplateName = lambda: 'Other'
        self.shot.hit.EffectDamageValue.Crit = 100
        self.shot.hit.EnvironmentalDamageAmount = 900
        self.assertAlmostEqual(1.35, self.rank.env['AttackTargetThreat'](self.enemy))
        self.rank.fx.visible[:] = [cones.ref(10)]
        self.assertEqual(10, self.rank.winner())

    def test_unequal_effect_or_source(self):
        """Reject conflicting sources, inaccessible history, removed objects and a different secondary effect."""
        other = copy(self.shot)
        other.ObjectID += 100
        self.rank.fx.objects[other.ObjectID] = other
        ref = cones.ref(self.shot.ObjectID)
        self.enemy.Abilities.append(ref)
        self.assertEqual(3.5, self.read(self.enemy)[0])
        self.enemy.Abilities.append(cones.ref(other.ObjectID))
        self.assertEqual(-1, self.read(self.enemy)[0])
        self.enemy.Abilities.pop()
        for obj, key, value in ((self.shot, 'bRemoved', True), (self.shot, 'SourceWeapon', cones.ref(71)),
                                (self.shot, 'GetSourceWeapon', lambda: NS()), (self.shot, 'SourceAmmo', cones.ref(72)),
                                (self.enemy, 'GetPrimaryWeapon', lambda: NS()), (self.enemy, 'IsMeleeOnly', lambda: False),
                                (self.shot, 'OwnerStateObject', cones.ref(10)), (self.shot.hit, 'bApplyOnMiss', True),
                                (self.shot.hit.EffectDamageValue, 'PlusOne', 101)):
            with self.subTest(field=key), patch.object(obj, key, value):
                self.assertEqual(-1, self.read(self.enemy)[0])
        self.rank.fx.history.GetCurrentHistoryIndex = Mock(side_effect=[42, 43])
        self.assertEqual(-1, self.read(self.enemy)[0])
        self.rank.fx.history.GetCurrentHistoryIndex = lambda: 42
        self.template.AbilityMultiTargetEffects[0] = copy(self.shot.hit)
        self.assertEqual(-1, self.read(self.enemy)[0])

    def test_stale_neighbor_does_not_hide_installed_attack(self):
        """A missing entry on either side cannot supply or suppress the live physical effect."""
        for index in (0, len(self.enemy.Abilities)):
            with self.subTest(index=index):
                self.enemy.Abilities.insert(index, cones.ref(999999))
                self.assertEqual(3.5, self.read(self.enemy)[0])
                self.enemy.Abilities.pop(index)

    def test_refusal_provenance(self):
        """Keep the first failed binding separate from an invalid physical impact."""
        for obj, attr, value, reason in (
                (self.enemy, 'IsMeleeOnly', lambda:False, 'roster'),
                (self.shot, 'bRemoved', True, 'identity'),
                (self.shot, 'SourceAmmo', cones.ref(72), 'installed_strike'),
                (self.shot, 'SourceWeapon', cones.ref(71), 'source'),
                (self.shot.hit, 'bApplyOnMiss', True, 'impact')):
            with self.subTest(reason=reason), patch.object(obj, attr, value):
                mean, log = self.read(self.enemy)
                self.assertEqual(-1, mean)
                self.assertTrue(log.startswith('|cone_gate=' + reason), log)

    def test_positive_primary_stays_separate(self):
        """A usable gun keeps its own damage weight and does not receive a second ordinary damage source."""
        self.enemy.GetPrimaryWeapon = lambda: NS(GetMyTemplate=lambda: self.enemy.weapon)
        self.enemy.weapon.BaseDamage.Damage = 3
        self.assertAlmostEqual(1.10, self.rank.env['AttackTargetThreat'](self.enemy))

    def test_effect_only_profile_through_zip(self):
        """Verify extremes, malformed evidence and a single observation in a copied log."""
        for chance in (0, 1, 50, 99, 100):
            self.shot.hit.EffectDamageValue.PlusOne = chance
            mean, detail = self.read(self.enemy)
            line = record(2, 'enemy_knowledge', 'source=visible_template|enemy=11|primary_weapon=unknown'
                          '|template=Renamed|weapon_mean_damage=-1|aim=75|weapon_aim=0|threat_weight=1'
                          '|target_threat=1.1|direct_kill_threat=1.44167|capabilities=2|mind_control_nominal_turns=0' + detail)
            row = LOG.parse_record(line)
            self.assertEqual(mean, LOG.EQUIPMENT.cone_source(row)['mean'])
            for key, invalid in [('cone_plus_one', 101), ('weapon_mean_damage', 3), ('cone_low', 9),
                                 ('cone_source', 'weapon'), ('cone_ability', 0), ('cone_environment', True)]:
                self.assertIsNone(LOG.EQUIPMENT.cone_source(row | {key: invalid}))
            if chance == 50:
                raw = record(1, 'start', 'mission=Test|history=1|revision=mission-report-v170') + '\n' + line
                text, report = cli(raw, raw)
                profile, = report['sessions'][0]['equipment_evidence']['enemy_profiles']
                self.assertEqual(-1, profile['weapon_mean_damage'])
                self.assertEqual(3.5, profile['cone_effect']['mean'])
                self.assertEqual(dict(source='ability_effect', low=3, high=4, mean=3.5,
                                      ability_id=profile['cone_effect']['ability'], critical_bonus=2,
                                      pierce=profile['cone_effect']['pierce']), profile['natural_attack'])
                self.assertIn('source=effect ordinary=3..4 mean=3.5 crit bonus=2 environment=15', text)
