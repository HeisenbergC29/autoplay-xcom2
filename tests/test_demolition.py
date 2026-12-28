"""#588. Price and revalidate directional world damage using the real environmental guard."""
from copy import copy
import math
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_environment_choice_v103 as terrain
from native_skill_fixture import SkillFixture, UCArray, ref
from test_live_unit_stats import translate_body
from test_mission_evidence_v101 import cli
from test_ui_gating import CHECKS, function_body

tile = terrain.forecast.tile


def install(case):
    """Reuse the actual risk, protected footprint and scenery methods with native vector boundaries."""
    env = case.c.env
    env.update(copy=copy, CT_None='none', Dot=lambda a,b:a.X*b.X+a.Y*b.Y,
               Normal=lambda v:v*(1/max(0.001, math.sqrt(v.norm2()))),
               Destructibles=lambda:NS(DestructibleActors=UCArray()))
    source = terrain.forecast.SOURCE.read_text(encoding='utf-8-sig')
    for name,args in [('SafeProp','Prop'),('BreakableCover','Soldier,Enemy,Direction'),
                      ('HasCoverShot','Ally,Enemy,Direction,TargetPoint'),
                      ('CoverAllies','Soldier,Enemy,Direction,TargetPoint'),
                      ('DemolitionWindow','Soldier,Enemy')]:
        body = function_body(source, name)
        body = body.replace('local int Total;', 'Total=0;')
        body = body.replace('local DestructibleTileData Data;', 'Data=Destructibles(); bBreakable=false;')
        body = body.replace('local EnvironmentForecast Info;', 'Info=NS(Prop=none);')
        body = body.replace('local GameRulesCache_Unit Cache;', 'Cache=NewCache(); Angle=0;')
        body = body.replace('local float Angle;', 'Angle=0;')
        body = body.replace('Soldier.GetKeystoneVisibilityLocation(SourceTile);','SourceTile=Soldier.TileLocation;')
        body = body.replace('Enemy.GetKeystoneVisibilityLocation(Info.Origin);','Info.Origin=Enemy.TileLocation;')
        body = body.replace(' = Info.Origin;', ' = copy(Info.Origin);')
        body = body.replace('for (Index = 0; Index < Data.DestructibleActors.Length; ++Index)',
                            'for Index in range(Data.DestructibleActors.Length)')
        body = body.replace('(Normal(Offset) dot Direction)', 'Dot(Normal(Offset),Direction)')
        body = re.sub(r"foreach DecisionHistory.IterateByClassType\(class'XComGameState_Unit', Ally\)",
                      'foreach Collections.Unit(Ally)', body)
        exec(compile(f'def {name}({args}):\n' + translate_body(body),name,'exec'),env)
        setattr(case.api,name,env[name])


class DemolitionTests(unittest.TestCase):
    """Keep attack selection and a second soldier's real protected cover query in one scenario."""

    def setUp(self):
        """One covered enemy, one legal shot from the same side and one non-explosive prop."""
        a = self.a = SkillFixture(175)
        self.s = a.skill
        a.first.GetMyTemplateName = lambda:'Demolition'
        a.f.tpl.AbilityToHitCalc = NS(Class='X2AbilityToHitCalc_RollStat')
        self.effect = NS(bHitTargetTile=True, bHitSourceTile=False, bHitAdjacentDestructibles=True,
                         PlusNumZTiles=1, bApplyToWorldOnHit=True, bApplyToWorldOnMiss=False,
                         bUseWeaponEnvironmentalDamage=False, EnvironmentalDamageAmount=30)
        a.f.tpl.AbilityTargetEffects = UCArray([self.effect])
        a.f.targets.pop()
        a.case.gear.fx.observe(a.unit,0)
        t = self.t = terrain.ChoiceTests()
        t.setUp()
        install(t)
        self.world = w = t.c.env['XWORLD']
        self.prop = p = t.c.prop
        p.bDestroysSurroundingArea = False
        p.HasRadialDamage = lambda:False
        p.DestroyedEvents.clear()
        w.NumRebuilds = 0
        w.GetAdjacentDestructibles = self.adjacent
        w.GetCoverTypeForTarget = Mock(return_value='high')
        self.ally = t.f.attacker
        self.ally.ObjectID = 2
        t.c.cache.UnitObjectRef = ref(2)
        t.f.ability.OwnerStateObject = ref(2)
        t.f.ability.GetMyTemplateName = lambda:'StandardShot'
        t.f.ability.CanActivateAbility = Mock(return_value='AA_Success')
        t.f.tpl.CheckTargetConditions = Mock(return_value='AA_Success')
        self.ally.TileLocation = tile(13,5,1)
        a.unit.TileLocation = tile(15,5,1)
        a.f.enemy.TileLocation = tile(4,5,1)
        a.guard = t.api

    def adjacent(self, enemy, data, direction, source):
        """Verify the actual SDK direction from target to shooter and supply the affected actors."""
        self.assertEqual((self.a.f.enemy,self.a.unit),(enemy,source))
        self.assertAlmostEqual(1.0,direction.X)
        data.DestructibleActors.append(self.prop)
        return True

    def window(self):
        """Read the current protected demolition opportunity without any simulated damage."""
        return self.a.guard.DemolitionWindow(self.a.unit,self.a.f.enemy)

    def test_native_ally_and_value(self):
        """A current covered allied attack is necessary. A flanking or stale offer gives no credit."""
        a = self.a
        self.assertTrue(self.s.DemolitionInput(a.unit,a.first))
        self.assertEqual(1,self.window())
        self.assertAlmostEqual(5.6,self.s.OpeningValue(1,80))
        self.assertEqual(32,self.s.OpeningValue(8,110))
        self.assertLess(self.s.OpeningValue(0,100),-1000)
        self.ally.TileLocation = tile(4,17,1)
        self.assertEqual(0,self.window())
        self.ally.TileLocation = tile(13,5,1)
        self.t.c.cache.LastUpdateHistoryIndex = 41
        self.assertEqual(0,self.window())

    def test_obstructions(self):
        """Reject unknown cover, a secondary event, a civilian, nearby loot or objective geometry."""
        self.assertEqual(1,self.window())
        for obj,key,value in ((self.prop,'HasRadialDamage',lambda:True), (self.prop,'Toughness',None),
                              (self.prop.Toughness,'bInvincible',True), (self.prop,'AffectedChildren',UCArray([1])),
                              (self.world,'GetCoverTypeForTarget',lambda *_:'none'),
                              (self.t.units[0],'IsCivilian',lambda:True),
                              (self.t.units[0],'HasLoot',lambda:True)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertEqual(0,self.window())
        self.t.collections.ObjectiveInfo.append(NS(bRemoved=False,OwningObjectId=10))
        self.assertEqual(0,self.window())

    def test_refresh(self):
        """Protection, actual costs and control must still hold immediately before dispatch."""
        a = self.a
        self.assertEqual(120,a.dispatch(0))
        for obj,key,value in ((a.gun,'Ammo',1), (a.unit,'ControllingPlayer',ref(9)),
                              (self.effect,'bHitSourceTile',True), (self.effect,'PlusNumZTiles',2),
                              (self.prop,'bDestroysSurroundingArea',True), (self.ally,'IsAbleToAct',lambda:False),
                              (self.t.f.ability,'CanActivateAbility',lambda *_:'AA_CannotAfford_ActionPoints')):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertIsNone(a.dispatch(0))
                self.assertFalse(a.choose()[0])

    def test_offer_to_zip(self):
        """Record one skill outcome without any order for the projected follow-up."""
        a = self.a
        found, _, slot, value = a.choose()
        self.assertTrue(found)
        self.assertAlmostEqual(5.6,value)
        self.assertEqual(120,a.dispatch(slot))
        a.receipt(slot,value,'eHit_Success')
        text, output = cli('\n'.join(a.case.lines))
        report = output['sessions'][0]['equipment_evidence']
        self.assertEqual(1,report['counts']['resolved'])
        self.assertEqual(1,report['counts']['orders'])
        self.assertEqual('demolition_value',report['offers'][-1]['checks'][0]['stage'])
        self.assertIn('ability=Demolition', text)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'Requires WOTC declarations')
    def test_world_effect_sdk(self):
        """Check the directional world damage contract and the misleading visual override."""
        folder = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        abilities = (folder/'X2Ability_GrenadierAbilitySet.uc').read_text(encoding='utf-8-sig')
        body = function_body(abilities, 'Demolition')
        for clause in ('AmmoCost.iAmmo = 2','EnvironmentalDamageAmount = 30','PlusNumZTiles = 1',
                       'OverrideVisualResult = eHit_Miss', 'bHitAdjacentDestructibles = true'):
            self.assertIn(clause,body)
        effect = (folder/'X2Effect_ApplyDirectionalWorldDamage.uc').read_text(encoding='utf-8-sig')
        self.assertIn('SourceLocation - TargetLocation', function_body(effect, 'ApplyDirectionalDamageToTarget'))
