"""#584. Exercise a single player action with a conditional engine-owned follow-up."""
from copy import copy
from itertools import product
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from native_skill_fixture import SkillFixture, UCArray, ref
from test_mission_evidence_v101 import cli
from test_ui_gating import CHECKS, function_body


def fixed(damage, hit=100, shield=True):
    """Supply one certain size for a successful, armor-adjusted hit."""
    return NS(Low=damage, High=damage, FullHit=hit, bShield=shield)


class ChainTests(unittest.TestCase):
    """Check current ownership, legality, quantitative valuation and actual reporting."""

    def setUp(self):
        """Use two visible enemies, current equipment and a native cache with input enabled."""
        self.a = a = SkillFixture()
        self.s = a.skill
        self.f = a.f

    def test_conditional_pair(self):
        """A possible second kill needs two hits. First-shot kills never receive extra credit."""
        a, b = fixed(3, 80), fixed(4, 50)
        self.assertAlmostEqual(5 + 8*(0.8*3+0.4*4) + 65*0.4 + 0.8*4 - 4 - 3*0.8,
                               self.s.ChainValue(a, b, 7, 1, 0))
        self.assertAlmostEqual(5 + 8*2*0.8 + 65*0.8 + 0.8*4 - 4, self.s.ChainValue(a, b, 2, 1, 0))
        self.assertLess(self.s.ChainValue(a, b, 2, 1, 0), self.f.env['ScoreDamage'](3, 3, 2, 80, 1, 0))
        b.bShield = False
        self.assertLess(self.s.ChainValue(a, b, 7, 1, 0), -1000)
        for low, width, hp in product(range(1, 5), range(6), range(12)):
            rolls = range(low, low+width+1)
            self.assertAlmostEqual(sum(min(hp, roll) for roll in rolls)/len(rolls),
                                   self.s.CappedMean(low, low+width, hp))

    def test_round_armor_shield_and_hit(self):
        """Separate native previews use their own armor and aim, without aggregate damage."""
        a, f = self.a, self.f
        f.preview[10] = (5, 6, 0, 60, 10)
        value = NS()
        self.assertTrue(self.s.ReadRound(a.first, f.targets[0], 2, value))
        self.assertEqual((3,4,50,True), (value.Low,value.High,value.FullHit,value.bShield))
        f.enemy.stats['eStat_HP'] = 7
        first = self.s.ScoreChain(a.unit, a.first, f.enemy, f.targets[0], 42)
        f.enemy.stats['eStat_ShieldHP'] = 5
        self.assertGreater(first, self.s.ScoreChain(a.unit, a.first, f.enemy, f.targets[0], 42))
        f.preview[10] = (5, 6, 0, 20, 20)
        self.assertFalse(self.s.ReadRound(a.first, f.targets[0], 2, value))

    def test_sources_and_native_costs(self):
        """Disallow stale actor, borrowed weapon, wrong trigger and short ammo before the order."""
        a = self.a
        self.assertTrue(a.refresh())
        for obj, key, change in (
                (a.weapon, 'BonusWeaponEffects', [NS(IsExplosiveDamage=lambda:True)]),
                (a.gun, 'GetLoadedAmmoTemplate', lambda *_: NS(TargetEffects=[None])),
                (a.gun, 'Ammo', 1), (a.gun, 'OwnerStateObject', ref(9)), (a.link, 'SourceWeapon', ref(42)),
                (a.first, 'bRemoved', True), (a.unit, 'Abilities', UCArray([ref(120)])),
                (a.unit, 'GetAssociatedPlayerID', lambda:9), (a.unit, 'ControllingPlayer', ref(9)),
                (a.f.rules, 'GetCachedUnitActionPlayerRef', lambda:ref(9)),
                (a.listener.ListenerData, 'EventID', 'unrelated'), (a.second, 'AbilityTriggers', UCArray(['player'])),
                (a.first, 'CanActivateAbility', lambda *_:'AA_CoolingDown'),
                (a.order, 'bInputTriggered', False), (a.order, 'bFreeAim', True),
                (a.order, 'AvailableCode', 'AA_CannotAfford_ActionPoints')):
            with self.subTest(key=key), patch.object(obj, key, change):
                self.assertFalse(a.refresh())
                self.assertFalse(a.choose()[0])

    def test_safety_and_refresh(self):
        """Revalidate the selected native slot, target safety, budget and player after choosing."""
        a, f = self.a, self.f
        found, _, slot, _ = a.choose()
        self.assertTrue(found)
        self.assertEqual(1, slot)
        self.assertEqual(120, a.dispatch(slot))
        for obj, key, change in (
                (f.other,'IsCivilian',lambda:True), (f.other,'IsMindControlled',lambda:True),
                (f.other,'GetTeam',lambda:'XCom'), (f.tpl,'CheckTargetConditions',lambda *_:'AA_NoTargets'),
                (a.cache,'LastUpdateHistoryIndex',41), (a.cache,'AvailableActions',UCArray([a.order,a.order])),
                (f.targets[slot],'AdditionalTargets',UCArray([ref(2)])), (a.current,'return_value',False),
                (a.budget,'return_value',False), (a.unit,'ControllingPlayer',ref(9))):
            with self.subTest(key=key), patch.object(obj,key,change):
                self.assertIsNone(a.dispatch(slot))
        changed = copy(a.order)
        changed.AvailableTargets = UCArray(reversed(f.targets))
        with patch.object(a.cache, 'AvailableActions', [changed]):
            self.assertIsNone(a.dispatch(slot))
        f.visible.pop()
        self.assertIsNone(a.dispatch(slot))
        self.assertEqual(0, a.choose()[2])

    def test_bounded_rejection(self):
        """A paused decision consumes no retry. A second failure in the same live frame stops."""
        a = self.a
        a.budget.return_value = False
        a.current.return_value = False
        self.assertIsNone(a.dispatch(0))
        self.assertIsNone(a.rejected)
        a.current.return_value = True
        self.assertIsNone(a.dispatch(0))
        a.stop.assert_not_called()
        a.f.frame = object()
        self.assertIsNone(a.dispatch(0))
        a.stop.assert_not_called()
        self.assertIsNone(a.dispatch(0))
        a.stop.assert_called_once_with('Ability still unavailable after replanning', 'no_plan')

    def test_e2e_a_miss_is_one_order(self):
        """Preserve native input, evaluation, dispatch and a miss without inventing ChainShot2."""
        a = self.a
        found, action, slot, score = a.choose()
        self.assertTrue(found)
        self.assertEqual((120,120), (action.AbilityObjectRef.ObjectID,a.dispatch(slot)))
        a.receipt(slot, score, 'eHit_Miss')
        text, output = cli('\n'.join(a.case.lines))
        report = output['sessions'][0]['equipment_evidence']
        offer = report['offers'][-1]
        self.assertEqual(('ChainShot','combat','scored'), (offer['ability'],offer['handler'],offer['evaluation']))
        self.assertEqual([0,1], [c['target_index'] for c in offer['checks']])
        self.assertEqual((1,1,1), tuple(report['counts'][k] for k in ('orders','accepted','resolved')))
        self.assertIn('Combat check unit=1 ability=ChainShot', text)
        self.assertNotIn('ChainShot2', text)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'Requires private WOTC declarations')
    def test_linked_shot_sdk(self):
        """Verify the installed follow-up contract and the cumulative preview that must be split."""
        folder = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        abilities = (folder/'X2Ability_GrenadierAbilitySet.uc').read_text(encoding='utf-8-sig')
        first = function_body(abilities, 'ChainShot')
        second = function_body(abilities, 'ChainShot2')
        self.assertIn('AmmoCost.iAmmo = 2', first)
        self.assertIn('AmmoCost.bFreeCost = true', first)
        self.assertIn('AmmoCost.iAmmo = 1', second)
        self.assertIn('ChainShotListener', second)
        self.assertNotIn('PlayerInputTrigger', second)
        self.assertEqual(2, function_body(abilities, 'ChainShotDamagePreview').count('.NormalDamagePreview('))
        state = (folder/'XComGameState_Ability.uc').read_text(encoding='utf-8-sig')
        self.assertIn('IsResultContextHit()', function_body(state, 'ChainShotListener'))
