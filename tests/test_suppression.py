"""#586. Trace the legal input, immediate protection and a separate native reaction."""
from copy import copy
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from native_skill_fixture import SkillFixture, UCArray, ref
from test_mission_evidence_v101 import cli
from test_ui_gating import CHECKS, function_body


class SuppressionTests(unittest.TestCase):
    """Emulate the movement listener and leave all enemy abilities passive."""

    def setUp(self):
        """Install the stock penalty, reserve and a visible attacker with a read-only template."""
        self.a = a = SkillFixture(174)
        f = self.f = a.f
        self.s = a.skill
        a.first.GetMyTemplateName = lambda: 'Suppression'
        a.link.GetMyTemplateName = lambda: 'SuppressionShot'
        a.listener.ListenerData.EventID = 'ObjectMoved'
        a.second.AbilityToHitCalc = copy(f.tpl.AbilityToHitCalc)
        a.second.AbilityToHitCalc.bReactionFire = True
        a.second.AbilityToHitCalc.bGuaranteedHit = False
        f.tpl.bIsASuppressionEffect = True
        f.tpl.AbilityToHitCalc = NS(Class='X2AbilityToHitCalc_DeadEye')
        a.unit.ActionPoints = UCArray(['standard'])
        self.reserve = NS(ReserveType='Suppression', NumPoints=1)
        self.effect = NS(EffectName='Suppression', bRemoveWhenSourceDamaged=True,
                         bRemoveWhenTargetDies=True, iNumTurns=1)
        f.tpl.AbilityShooterEffects = UCArray([self.reserve])
        f.tpl.AbilityTargetEffects = UCArray([self.effect])
        self.aim = copy(a.second.AbilityToHitCalc)
        self.aim.bReactionFire = False
        self.probe = Mock(side_effect=AssertionError('enemy activation or readiness check'))
        for unit in (f.enemy,f.other):
            unit.IsUnitAffectedByEffectName = Mock(return_value=False)
            unit.ReserveActionPoints = UCArray()
            unit.Abilities = UCArray([ref(unit.ObjectID+300)])
            tpl = NS(AbilityToHitCalc=self.aim, Hostility='offensive', bIsPassive=False)
            f.objects[unit.ObjectID+300] = NS(OwnerStateObject=ref(unit.ObjectID), bRemoved=False,
                GetMyTemplate=lambda t=tpl:t, CanActivateAbility=self.probe)
        f.env['EnemyKnowledge'].PrimaryWeaponMeanDamage = lambda _:6
        a.case.gear.fx.observe(a.unit, 0)

    def test_weight_and_modes(self):
        """A possible direct attack and existing reserves contribute separately and only once."""
        f, s = self.f, self.s
        self.assertEqual(14, s.ScoreSuppression(f.enemy))
        self.assertEqual(14, s.SuppressionValue(-50, 0, True, False))
        self.assertLess(s.SuppressionValue(0, 6, False, True), -1000)
        self.assertLess(s.SuppressionValue(-50, -1, False, True), -1000)
        for key in ('bGuaranteedHit','bIndirectFire','bMultiTargetOnly','bReactionFire'):
            with self.subTest(key=key), patch.object(self.aim,key,True):
                self.assertFalse(s.AffectedAim(f.enemy))
                self.assertFalse(self.a.choose()[0])
        f.other.ReserveActionPoints.extend(['Overwatch','Overwatch'])
        self.assertEqual(32, s.ScoreSuppression(f.other))
        self.assertEqual(1, self.a.choose()[2])
        self.probe.assert_not_called()

    def test_live_contract(self):
        """Require the proper source, listener, consumable reserve and a current affordable action."""
        a = self.a
        self.assertTrue(a.refresh())
        for obj, key, change in (
                (a.gun,'Ammo',1), (a.unit,'ActionPoints',UCArray()), (a.link,'SourceWeapon',ref(90)),
                (a.listener.ListenerData,'EventID','wrong'), (self.reserve,'ReserveType','Overwatch'),
                (self.effect,'bRemoveWhenSourceDamaged',False), (self.effect,'iNumTurns',2),
                (a.first,'CanActivateAbility',lambda *_:'AA_CannotAfford_ActionPoints'),
                (a.order,'bInputTriggered',False), (a.unit,'ControllingPlayer',ref(9)),
                (a.second.AbilityToHitCalc,'bReactionFire',False)):
            with self.subTest(key=key), patch.object(obj,key,change):
                self.assertFalse(a.refresh())
                self.assertFalse(a.choose()[0])

    def test_freshness_and_protected_targets(self):
        """Do not stack the penalty or fire when the winning soldier or target changes side."""
        a, f = self.a, self.f
        self.assertEqual(0, a.choose()[2])
        for obj, key, change in ((f.enemy,'IsUnitAffectedByEffectName',lambda _:True),
                                 (f.enemy,'IsCivilian',lambda:True), (f.enemy,'IsMindControlled',lambda:True),
                                 (a.unit,'GetTeam',lambda:'Alien'), (f.enemy,'GetTeam',lambda:'XCom')):
            with self.subTest(key=key), patch.object(obj,key,change):
                self.assertIsNone(a.dispatch(0))
        f.enemy.IsUnitAffectedByEffectName.return_value = True
        self.assertEqual(1, a.choose()[2])
        self.assertEqual(120, a.dispatch(1))
        self.probe.assert_not_called()

    def test_input_to_zip(self):
        """Resolve the first effect once without creating a move, damage or reaction order."""
        a = self.a
        self.f.other.ReserveActionPoints.append('Overwatch')
        found, _, slot, value = a.choose()
        self.assertTrue(found)
        self.assertEqual((1,32,120), (slot,value,a.dispatch(slot)))
        a.receipt(slot, value, 'eHit_Success')
        text, output = cli('\n'.join(a.case.lines))
        report = output['sessions'][0]['equipment_evidence']
        offer = report['offers'][-1]
        self.assertEqual(('Suppression','combat','scored'), (offer['ability'],offer['handler'],offer['evaluation']))
        self.assertEqual([14,32], [r['score'] for r in offer['checks']])
        self.assertEqual((1,1), (report['counts']['orders'],report['counts']['resolved']))
        self.assertIn('ability=Suppression ', text)
        self.assertNotIn('SuppressionShot', text)
        self.assertEqual(['Overwatch'], self.f.other.ReserveActionPoints)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'Requires WOTC declarations')
    def test_stock_sdk(self):
        """Confirm the native cost, team selection, interruption and activation boundary."""
        folder = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        abilities = (folder/'X2Ability_GrenadierAbilitySet.uc').read_text(encoding='utf-8-sig')
        effect = (folder/'X2Effect_Suppression.uc').read_text(encoding='utf-8-sig')
        self.assertIn('AmmoCost.iAmmo = 2', function_body(abilities, 'Suppression'))
        self.assertIn('bRemoveWhenSourceDamaged = true', function_body(abilities, 'Suppression'))
        self.assertIn("EventID = 'ObjectMoved'", function_body(abilities, 'SuppressionShot'))
        self.assertIn('ReserveActionPoints.Length = 0', function_body(effect, 'OnEffectAdded'))
        mods = function_body(effect, 'GetToHitModifiers')
        self.assertIn('!bIndirectFire', mods)
        self.assertLess(mods.index('Attacker.GetTeam() != eTeam_XCom'), mods.index('SoldierTargetAimPenalty'))
