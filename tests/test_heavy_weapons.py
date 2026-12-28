"""#598. Exercise the two heavy inputs against separate native shapes and damage rolls."""
from copy import copy
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_kill_zone as zone
import test_regeneration_choice_v106 as regen
from native_skill_fixture import CLASSES, UCArray, compile_fragment, ref
from test_mission_evidence_v101 import cli
from test_ui_gating import function_body


def terrain(world):
    """Compile the real footprint and prop checks with a supplied map and protected-unit query."""
    source = (CLASSES/'APX_EnvironmentTarget.uc').read_text(encoding='utf-8-sig')
    guard = NS(BeginDecision=Mock(), reason=Mock(return_value=''))
    env = dict(XWORLD=world, IsCurrent=lambda:True, XComDestructibleActor=lambda x:x,
               SafeProp=lambda x:x.safe, ProtectedReason=guard.reason, NS=NS, Max=max, Min=min, copy=copy)
    for name,args in (('HeavyTileSafe','Tile'),('ProtectedConeClear','Soldier,Tiles')):
        body = function_body(source,name).replace('local EnvironmentForecast Info;', 'Info=NS();')
        for side in ('MinTile','MaxTile'):
            body = body.replace('Info.'+side+' = Tiles[0];', 'Info.'+side+' = copy(Tiles[0]);')
        env[name] = compile_fragment(name,args,body,env)
        setattr(guard,name,env[name])
    return guard


class HeavyTests(unittest.TestCase):
    """Retain stock ammo and ownership validation, controller ranking and equipment history."""

    def setUp(self):
        """Install the rocket and one clean line of sight to two armored units."""
        z = self.z = zone.ZoneTests()
        z.setUp()
        a = self.a = z.a
        self.name = 'RocketLauncher'
        a.unit.FindAbility = lambda name:ref(120 if name == self.name else 0)
        a.first.GetMyTemplateName = lambda:self.name
        a.unit.NumActionPoints = lambda:2
        a.unit.UnitSize = 1
        a.unit.stats['pierce'] = 0
        self.t = t = z.m.template
        t.Hostility = 'offensive'
        t.TargetingMethod = 'X2TargetingMethod_RocketLauncher'
        self.cost = NS(bFreeCost=False,GetPointCost=lambda *_:1,ConsumeAllPoints=lambda *_:True)
        t.AbilityCosts = UCArray([NS(bFreeCost=False,iAmmo=1), self.cost])
        t.AbilityToHitCalc = NS(bGuaranteedHit=True)
        self.damage = NS(Class='X2Effect_ApplyWeaponDamage', bExplosiveDamage=True,bIgnoreArmor=False,
                         bIgnoreBaseDamage=False,GetDamagePreview=self.preview)
        t.AbilityMultiTargetEffects = UCArray([self.damage])
        t.AbilityTargetEffects = UCArray()
        z.shape.Class = 'X2AbilityMultiTarget_Radius'
        z.shape.GetTargetRadius = lambda _:4
        z.shape.bUseWeaponRadius = True
        z.shape.GetValidTilesForLocation = self.tiles
        z.guard.BlastIsSafe = Mock(return_value=True)
        z.world.VoxelRaytrace_Locations = Mock(return_value=False)
        z.world.GetActorsOnTile = Mock(return_value=UCArray())
        z.world.IsTileOutOfRange = lambda _:False
        self.protection = terrain(z.world)
        for u in (a.f.enemy,a.f.other):
            u.HasLoot = lambda:False
            u.GetArmorMitigationForUnitFlag = lambda:2
            u.IsImmuneToDamage = lambda _:False
            u.stats.update(eStat_HP=8,eStat_ShieldHP=1)
        a.weapon.BaseDamage = NS(Damage=5,Spread=1,PlusOne=20,Pierce=0,Shred=2,DamageType='Explosion')
        _,self.reader = regen.install_reader(a.f)
        z.m.env.update(EnvironmentTarget=self.protection,NewProtection=lambda:self.protection,
                       RegenerationChoice=self.reader,eStat_ArmorPiercing='pierce',SecondWaveEnabled=lambda _:False)
        for cast in ('X2AbilityMultiTarget_Radius','X2AbilityCost_HeavyWeaponActionPoints',
                     'X2AbilityToHitCalc_StandardAim','X2WeaponTemplate'):
            z.m.env[cast] = lambda x:x
        z.api = zone.bind(z.m.env)
        a.case.gear.fx.observe(a.unit,0)

    def shredder(self):
        """Switch the live weapon, targeting shape and history to the cone configuration."""
        self.name = 'ShredderGun'
        self.t.TargetingMethod = 'X2TargetingMethod_Cone'
        self.z.shape.Class = 'X2AbilityMultiTarget_Cone'
        self.a.weapon.BaseDamage = NS(Damage=7,Spread=1,PlusOne=58,Pierce=1,Shred=2,DamageType='Projectile_Conventional')
        self.a.case.gear.fx.observe(self.a.unit,0)

    def preview(self,target,ability,primary):
        """Supply the multi-target preview before mitigation and before this weapon shreds."""
        self.assertFalse(primary)
        self.assertIs(ability,self.a.first)
        part = self.a.weapon.BaseDamage
        low = NS(Damage=part.Damage-part.Spread,BonusDamageInfo=UCArray(),Pierce=part.Pierce,Shred=part.Shred)
        high = copy(low)
        high.Damage = part.Damage+part.Spread+int(part.PlusOne>0)
        return low,high,high.Damage

    def tiles(self,ability,location,tiles):
        """Distinguish the cone cursor from its endpoint while retaining the two enemy tiles."""
        if self.name == 'RocketLauncher':
            self.assertEqual(0,location.Z)
        tiles.extend(self.z.tiles)

    def test_cost_and_source(self):
        """Reject wrong cost, secondary ammo, foreign weapon, non-guaranteed hit or wrong shape."""
        z,a = self.z,self.a
        for obj,key,value in ((a.first,'SourceAmmo',ref(61)),(a.gun,'OwnerStateObject',ref(2)),
                              (self.cost,'GetPointCost',lambda *_:2),(self.t.AbilityToHitCalc,'bGuaranteedHit',False),
                              (z.shape,'Class','X2AbilityMultiTarget_Cone'),(a.gun,'Ammo',0)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(z.api.HeavyInput(a.unit,a.first))
        self.assertFalse(z.rank(0,explosives=False)[0])
        self.assertFalse(z.rank(999)[0])
        self.assertTrue(z.rank(0,safe=False)[0])

    def test_preview_and_mitigation(self):
        """Check effective health, immunity, survival-only shred and reduced credit with falloff."""
        a = self.a
        hit = self.z.api.HeavyHit
        self.assertAlmostEqual(8*3.2+4,hit(a.unit,a.first,a.f.enemy))
        a.f.enemy.stats['eStat_HP'] = 4
        self.assertAlmostEqual(8*3.2+65/15+4*14/15,hit(a.unit,a.first,a.f.enemy))
        part = a.weapon.BaseDamage
        lo,hi,shield = self.preview(None,a.first,False)
        self.assertAlmostEqual(4*3.2,self.reader.HeavyHitValue(part,lo,hi,shield,0,2,5,True))
        self.assertLess(self.reader.HeavyHitValue(part,lo,hi,0,0,2,5,False),0)
        a.f.enemy.IsImmuneToDamage = lambda _:True
        self.assertLess(hit(a.unit,a.first,a.f.enemy),0)

    def test_rocket_line(self):
        """Recheck the ray and protected area even when the ability ID is unchanged."""
        z = self.z
        self.assertAlmostEqual(35.2,z.rank(0)[1])
        self.assertTrue(z.refresh())
        z.world.VoxelRaytrace_Locations.return_value = True
        self.assertFalse(z.refresh())
        z.world.VoxelRaytrace_Locations.return_value = False
        z.guard.BlastIsSafe.return_value = False
        self.assertFalse(z.refresh())
        z.guard.BlastIsSafe.return_value = True
        z.world.GetActorsOnTile.return_value = UCArray([NS(safe=False)])
        self.assertFalse(z.refresh())

    def test_both_cones(self):
        """Fail on either footprint, the shooter's tile or a replaced owner after recording."""
        self.shredder()
        z,a = self.z,self.a
        z.tiles = [NS(X=3,Y=0),NS(X=5,Y=0)]
        a.f.enemy.TileLocation,a.f.other.TileLocation = z.tiles
        z.world.GetFloorPositionForTile = lambda tile,p:z.floor(tile.X,p)
        self.assertTrue(z.rank(0)[0])
        self.assertTrue(z.refresh())
        for reasons in (['blocked'],['','blocked']):
            self.protection.reason.side_effect = reasons
            self.assertFalse(z.refresh())
        self.protection.reason.side_effect = None
        z.tiles.append(a.unit.TileLocation)
        self.assertFalse(z.refresh())
        z.tiles.pop()
        a.unit.ControllingPlayer = ref(2)
        self.assertFalse(z.refresh())

    def test_salvo_and_duplicates(self):
        """Value only the preserved point and distinct enemies. Loot still prevents firing."""
        z = self.z
        z.actors = [10,11,10]
        self.cost.ConsumeAllPoints = lambda *_:False
        self.assertAlmostEqual(41.2,z.rank(0)[1])
        self.a.unit.NumActionPoints = lambda:1
        self.assertAlmostEqual(35.2,z.rank(0)[1])
        self.a.f.other.HasLoot = lambda:True
        self.assertFalse(z.rank(0)[0])
        z.actors = [10,10]
        self.assertFalse(z.rank(0)[0])

    def test_choice_to_zip(self):
        """Resolve exactly one native activation, preserving the free-aim stage and source."""
        z,a = self.z,self.a
        chosen,score = z.rank(0)
        self.assertTrue(chosen and z.refresh())
        env = a.case.env
        env['PrepareChosenArea'](a.unit,z.action,0,score,z.aim,z.locations)
        env['ChosenAction'](a.unit,z.action,0,score,True)
        env['Emit']('result','|source=1|source_scope=friendly|turn=4|history=44|ability=RocketLauncher'
                    '|ability_id=120|target=0|hit=eHit_Success|interruption=eInterruptionStatus_None')
        text, output = cli('\n'.join(a.case.lines))
        report = output['sessions'][0]['equipment_evidence']
        self.assertEqual(1,report['counts']['resolved'])
        self.assertEqual('heavy_tiles',report['offers'][-1]['checks'][0]['stage'])
        self.assertIn('ability=RocketLauncher',text)
