"""#594. Conditional control tiers and installed Schism without any roll or triggered order."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from native_skill_fixture import SkillFixture, UCArray, ref
from test_mission_evidence_v101 import cli
from test_ui_gating import CHECKS, function_body


class InsanityTests(unittest.TestCase):
    """A current psi operative with two visible enemies and one optional passive."""

    def setUp(self):
        """Supply the SDK tier intervals, point cost and actual target-specific will values."""
        a = self.a = SkillFixture(178)
        self.api = a.skill
        self.attack = 60
        self.defense = {10:60,11:100}
        a.first.GetMyTemplateName = lambda:'Insanity'
        a.unit.FindAbility = lambda _:ref(0)
        a.link.GetMyTemplateName = lambda:'Schism'
        a.second.bIsPassive = True
        t = a.f.tpl
        t.AbilityCosts = UCArray([NS(bFreeCost=False, GetPointCost=lambda *_:1, ConsumeAllPoints=lambda *_:True)])
        t.AbilityCooldown = NS(iNumTurns=4)
        t.AbilityToHitCalc = NS(Class='X2AbilityToHitCalc_StatCheck_UnitVsUnit', BaseValue=50,
            AttackerStat='psi',DefenderStat='will',GetAttackValue=lambda *_:self.attack,
            GetDefendValue=lambda _,target:self.defense[target.ObjectID])
        self.fx = t.AbilityTargetEffects = UCArray(
            NS(Class=kind,bApplyOnHit=True,MinStatContestResult=lo,MaxStatContestResult=hi,
               iNumTurns=duration,EffectName='Disoriented',bInfiniteDuration=False)
            for kind,lo,hi,duration in [('short',1,1,2),('long',2,2,3),('panic',3,4,0),
                                       ('control',5,0,1),('clear',5,0,0),('X2Effect_ApplyWeaponDamage',1,0,0)])
        self.damage = self.fx[5]
        self.damage.bIgnoreArmor = True
        self.damage.EffectDamageValue = NS(Damage=3,Spread=1,PlusOne=0,DamageType='Psi',Rupture=2)
        self.damage.TargetConditions = UCArray([NS(OwnerHasSoldierAbilities=UCArray(['Schism']))])
        for enemy in (a.f.enemy,a.f.other):
            for name in ('IsCivilian','IsRobotic','IsDisoriented','IsIncapacitated','IsPanicked','IsInStasis','IsImmuneToDamage'):
                setattr(enemy,name,lambda *_:False)
        a.case.gear.fx.observe(a.unit,0)

    def score(self):
        """Read a new estimate for the first enemy, independent of the cached selection."""
        return self.api.ScoreInsanity(self.a.unit,self.a.first,self.a.f.enemy,42)

    def test_tiers(self):
        """Check exact relative weights and the separate success probability at equal stats."""
        self.assertAlmostEqual(28.2,self.api.InsanityTierValue(60,60))
        self.assertAlmostEqual((29*0.5+32+80*2)/6,self.api.InsanityTierValue(120,60))
        self.assertAlmostEqual(10.1,self.score())
        self.attack = 0
        self.assertLess(self.score(),-1000)
        self.attack = 10
        self.assertLess(self.score(),-1000)
        self.defense[10] = 0
        self.assertLess(self.score(),-1000)

    def test_installed_shape(self):
        """Reject an altered partition, cost, duration, calculator or weapon source."""
        a = self.a
        self.assertTrue(self.api.InsanityEffects(self.fx))
        for obj,key,value in ((self.fx[3],'iNumTurns',2),(self.fx[1],'MinStatContestResult',1),
                              (self.fx[2],'MaxStatContestResult',3),(self.fx[4],'Class','unrelated'),
                              (a.f.tpl.AbilityCosts[0],'bFreeCost',True),(a.f.tpl.AbilityToHitCalc,'BaseValue',75),
                              (a.gun,'bMergedOut',True)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(self.api.InsanityInput(a.unit,a.first))
                self.assertIsNone(a.dispatch(0))

    def test_schism(self):
        """No passive, confirmed passive, partial kill, shield and pre-existing rupture differ."""
        a = self.a
        self.assertAlmostEqual(10.1,self.score())
        a.unit.FindAbility = lambda _:ref(121)
        self.assertAlmostEqual((28.2+21+4)*0.5-4,self.score())
        a.f.enemy.GetRupturedValue = lambda:2
        a.f.enemy.stats['eStat_HP'] = 3
        self.assertAlmostEqual((7*8/3 + 28.2/3 + 32*2/3)*0.5-4,self.score())
        a.f.enemy.stats['eStat_ShieldHP'] = 2
        self.assertAlmostEqual((28.2+21)*0.5-4,self.score())
        self.damage.TargetConditions[0].OwnerHasSoldierAbilities[0] = 'Other'
        self.assertLess(self.score(),-1000)
        a.link.bRemoved = True
        self.assertAlmostEqual(10.1,self.score())

    def test_revalidate(self):
        """The target can become protected or immune after planning, and the caster can change sides."""
        a = self.a
        self.assertEqual(120,a.dispatch(0))
        for name in ('IsRobotic','IsCivilian','IsPanicked','IsDisoriented','IsInStasis','IsMindControlled'):
            with self.subTest(name=name),patch.object(a.f.enemy,name,lambda:True):
                self.assertIsNone(a.dispatch(0))
        for kind in ('Psi','Mental'):
            a.f.enemy.IsImmuneToDamage = lambda test:test == kind
            self.assertIsNone(a.dispatch(0))
        a.f.enemy.IsImmuneToDamage = lambda _:False
        a.unit.ControllingPlayer = ref(3)
        self.assertIsNone(a.dispatch(0))

    def test_choice_to_zip(self):
        """Prefer the lower will, then update the chosen slot without issuing any follow-up order."""
        a = self.a
        self.assertEqual(0,a.choose()[2])
        self.defense[11] = 30
        found,_,slot,value = a.choose()
        self.assertTrue(found)
        self.assertEqual(1,slot)
        self.assertEqual(120,a.dispatch(slot))
        a.receipt(slot,value,'eHit_Success')
        text, output = cli('\n'.join(a.case.lines))
        report = output['sessions'][0]['equipment_evidence']
        self.assertEqual(1,report['counts']['resolved'])
        self.assertEqual(1,report['counts']['orders'])
        self.assertEqual('insanity_value',report['offers'][-1]['checks'][0]['stage'])
        self.assertIn('ability=Insanity',text)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'Requires WOTC declarations')
    def test_tier_sdk(self):
        """Confirm the separate roll, relative weights, maximum interval and the Schism condition."""
        folder = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT']))/'XComGame/Classes'
        psi = (folder/'X2Ability_PsiOperativeAbilitySet.uc').read_text(encoding='utf-8-sig')
        stock = function_body(psi,'Insanity')
        for clause in ('StatCheck.BaseValue = 50','MindControlEffect.MinStatContestResult = 5',
                       "OwnerHasSoldierAbilities.AddItem('Schism')",'PanicEffect.MaxStatContestResult = 4'):
            self.assertIn(clause,stock)
        calc = (folder/'X2AbilityToHitCalc_StatCheck.uc').read_text(encoding='utf-8-sig')
        for clause in ('float(DefendVal) / float(AttackVal)','float(AttackVal) / float(DefendVal)'):
            self.assertIn(clause,function_body(calc,'RollForEffectTier'))
