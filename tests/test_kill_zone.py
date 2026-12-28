"""#596. Execute the real free-aim scan with two independent native cone positions."""
from copy import copy
import math
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_run_and_gun as movement
from native_skill_fixture import CLASSES, UCArray, compile_fragment, ref
from test_environment_choice_v103 import Vector
from test_mission_evidence_v101 import cli
from test_ui_gating import CHECKS, function_body

SOURCE = (CLASSES / 'APX_WeaponArea.uc').read_text(encoding='utf-8-sig')


def adapt_weapon(name, body):
    """Translate class names, vector outputs and value copies at the native UC boundary."""
    for cls in ('NativeSkill','AidTiming','CombatPlanner','AreaExit','AreaAttackPlanner','RegenerationChoice','EnvironmentTarget'):
        body = body.replace("class'APX_"+cls+"'.static.",cls+'.')
    body = body.replace("class'X2TacticalVisibilityHelpers'.static.",'')
    for cls in ('X2AbilityTarget_Single','X2TargetingMethod_Cone','X2AbilityMultiTarget_Radius',
                'X2AbilityMultiTarget_Cone','X2TargetingMethod_RocketLauncher'):
        body = body.replace("class'"+cls+"'", repr(cls))
    body = body.replace("new class'APX_EnvironmentTarget'",'NewProtection()')
    body = body.replace('local VoxelRaytraceCheckResult Trace;', 'Trace=NS();')
    body = body.replace('Endpoint = Aim;', 'Assign(Endpoint,Aim);')
    body = body.replace('Effect.GetDamagePreview(Enemy.GetReference(), Ability, false, Low, High, AllowsShield);',
                        'Low,High,AllowsShield=Effect.GetDamagePreview(Enemy.GetReference(),Ability,false);')
    if name == 'HeavyValue':
        body = 'Total=0;' + body
    body = body.replace("class'XComWorldData'.const.WORLD_HalfFloorHeight",'Half')
    body = body.replace('local GameRulesCache_Unit Cache;', 'Cache=NS();')
    body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Other)",
                        'foreach Units(Other)')
    body = body.replace('Endpoint = Origin + Normal(Direction) * Length;', 'Assign(Endpoint, Origin + Normal(Direction) * Length);')
    body = body.replace('Target = Empty;', 'Assign(Target,NewTarget());')
    body = body.replace('local AvailableAction Order;','Order=NS();')
    body = body.replace('local AvailableAction Fresh;','Fresh=NS();')
    body = body.replace('local AvailableTarget Target;', 'Target=NewTarget();')
    body = body.replace('local vector Endpoint;', 'Endpoint=NewPoint();')
    body = body.replace('local vector Point, Endpoint;', 'Point=NewPoint(); Endpoint=NewPoint();')
    body = body.replace('Action = Order;', 'Assign(Action,Order); Action.AvailableTargets=UCArray();')
    body = body.replace('AddItem(Target);', 'AddItem(copy(Target));')
    body = body.replace('Locations.AddItem(Endpoint);','Locations.AddItem(copy(Endpoint));')
    body = body.replace('Aim = Point;', 'Assign(Aim,Point);')
    body = body.replace('for (Index = 0; Index < Target.AdditionalTargets.Length; ++Index)',
                        'for Index in range(Target.AdditionalTargets.Length)')
    if name == 'Choose':
        body = re.sub(r'return ([^;]+);',r'return (\1,Score);',body)
    return body


def bind(env):
    """Keep cost checks, shape, selection, comparison and refresh in the implementation under test."""
    api = NS()
    for name,params in re.findall(r'function\s+\w+\s+(\w+)\(([^)]*)\)', SOURCE):
        body = adapt_weapon(name,function_body(SOURCE,name))
        args = ','.join(part.split()[-1] for part in params.split(','))
        if name == 'Choose':
            args = args.rsplit(',',1)[0]+",InputName='KillZone'"
        setattr(api,name,compile_fragment(name,args,body,dict(env, **vars(api))))
    return api


class ZoneTests(unittest.TestCase):
    """A two-round weapon, engine-linked reaction and one safe line through two enemies."""

    def setUp(self):
        """Give the cursor and actual activation different distances and independent protected units."""
        self.m = m = movement.RunTests()
        m.setUp()
        a = self.a = m.a
        a.unit.FindAbility = lambda name:ref({'KillZone':120,'KillZoneShot':121}.get(name,0))
        a.first.GetMyTemplateName = lambda:'KillZone'
        a.first.SourceWeapon = ref(50)
        a.link.GetMyTemplateName = lambda:'KillZoneShot'
        a.order.bFreeAim = True
        a.order.AvailableTargets.clear()
        a.cache.AvailableActions = UCArray([a.order])
        a.case.gear.fx.observe(a.unit,0)
        self.actors = [10,11]
        self.tiles = [3,5]
        self.shape = NS(GetConeLength=lambda _:12, CheckFilteredMultiTargets=lambda *_:'AA_Success',
                        GetValidTilesForLocation=self.mark)
        self.cursor = NS(bRestrictToWeaponRange=True,bRestrictToSquadsightRange=False)
        t = m.template
        t.Hostility = 'defensive'
        t.TargetingMethod = 'X2TargetingMethod_Cone'
        t.AbilityTargetStyle = self.cursor
        t.AbilityMultiTargetStyle = self.shape
        t.AbilityShooterEffects = UCArray([NS(ReserveType='KillZone',NumPoints=1),
                                           NS(AbilityToMark='KillZoneShot',OnlyUseTargetLocation=False)])
        t.AbilityCosts = UCArray([NS(bFreeCost=True,iAmmo=1),NS(bFreeCost=True,bConsumeAllPoints=True,bAddWeaponTypicalCost=True)])
        follow = a.f.tpl
        follow.AbilityTriggers = UCArray([NS(ListenerData=NS(EventID=event)) for event in ('ObjectMoved','AbilityActivated')])
        follow.AbilityCosts = UCArray([NS(bFreeCost=False,iAmmo=1),
                                       NS(bFreeCost=True,iNumPoints=1,AllowedTypes=UCArray(['KillZone']))])
        follow.AbilityToHitCalc.bGuaranteedHit = False
        follow.AbilityToHitCalc.bReactionFire = True
        a.first.GetAbilityCursorRangeMeters = lambda:9
        a.first.GatherAdditionalAbilityTargetsForLocation = self.gather
        self.visual = NS(GetShootAtLocation=lambda *_:Vector(0,0,1.3),Location=Vector(0,0,0),
                         GetVisualizedStateReference=lambda:ref(1))
        a.unit.GetVisualizer = lambda:self.visual
        for u,x in ((a.f.enemy,3),(a.f.other,5)):
            u.TileLocation = x
            u.IsInStasis = lambda:False
            u.IsUnitAffectedByEffectName = lambda _:False
        self.protected = NS(ObjectID=2,GetVisibilityLocation=lambda tiles:tiles.append(7))
        self.units = UCArray([a.unit,a.f.enemy,a.f.other,self.protected])
        self.guard = NS(IsLegalLocation=lambda *_:True,IsProtectedUnit=lambda _,other:other is self.protected)
        self.world = NS(GetTileCoordinatesFromPosition=lambda p:int(p.X),
                        GetPositionFromTileCoordinates=lambda tile:Vector(tile,0,0),
                        GetFloorPositionForTile=self.floor,GetFloorZForPosition=lambda *_:0)
        self.action = NS()
        self.aim = Vector(0,0,0)
        self.locations = UCArray()
        m.env.update(Units=self.units,copy=copy,Half=1,Reposition=m.api,XWORLD=self.world,
                     AidTiming=NS(AimMode=m.env['AimMode']),CombatPlanner=NS(IsVisibleHostile=m.env['IsVisibleHostile']),
                     AreaExit=NS(ContainsTile=lambda tiles,tile:tile in tiles),
                     AreaAttackPlanner=NS(FiniteGeometryCoordinate=math.isfinite), eHit_Success='eHit_Success',
                     eHostility_Defensive='defensive', VSize=lambda v:math.sqrt(v.norm2()),
                     Normal=lambda v:v*(1/math.sqrt(v.norm2())),METERSTOUNITS=lambda x:x,
                     CanSquadSeeLocation=lambda *_:True,Min=min,NewPoint=lambda:Vector(0,0,0),
                     NewTarget=lambda:NS(PrimaryTarget=ref(0),AdditionalTargets=UCArray()))
        for cls in ('X2AbilityCost_Ammo','X2AbilityCost_ReserveActionPoints','X2Effect_MarkValidActivationTiles',
                    'X2AbilityMultiTarget_Cone','X2AbilityTarget_Cursor','X2GameRulesetVisibilityInterface'):
            m.env[cls] = lambda x:x
        self.api = bind(m.env)

    def floor(self,tile,point):
        """Write native floor coordinates at the selected enemy tile."""
        point.X,point.Y,point.Z = tile,0,0
        return True

    def mark(self,ability,location,tiles):
        """Require the actual endpoint, distinct from the visible cursor position."""
        self.assertIs(ability,self.a.first)
        self.assertEqual(Vector(12,0,1.3),location)
        tiles.extend(self.tiles)

    def gather(self,aim,target):
        """Use only the original player aim location for native target acquisition."""
        self.assertIn(aim.X,(3,5))
        target.AdditionalTargets.extend(ref(i) for i in self.actors)

    def choose(self):
        """Scan eligible native aims once and retain the best slot."""
        a = self.a
        return self.api.Choose(self.guard,a.unit,42,a.f.visible,self.action,self.aim,self.locations,0,a.case.recorder)

    def refresh(self):
        """Run the actual final validation on the retained aim and source."""
        a = self.a
        return self.api.Refresh(self.guard,a.unit,a.first,42,self.action,self.aim,self.locations,a.f.visible)

    def test_reserve(self):
        """A missing trigger, wrong reserve type or unpayable follow-up excludes the cone."""
        a = self.a
        self.assertTrue(self.api.Reaction(a.link))
        for obj,key,value in ((a.gun,'Ammo',1),(a.f.tpl.AbilityTriggers[1].ListenerData,'EventID','Other'),
                              (self.m.template.AbilityShooterEffects[0],'ReserveType','Other'),
                              (self.m.template.AbilityShooterEffects[1],'OnlyUseTargetLocation',True)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(self.choose()[0])

    def test_squad_visibility_at_final_endpoint(self):
        """Check the final tile at scan and refresh, skipping the API for unrestricted cursors."""
        visible = Mock(return_value=True)
        self.m.env['CanSquadSeeLocation'] = visible
        self.api = bind(self.m.env)
        self.assertTrue(self.choose()[0])
        visible.assert_not_called()
        self.cursor.bRestrictToSquadsightRange = True
        self.assertTrue(self.choose()[0])
        self.assertGreater(visible.call_count, 0)
        expected = (self.a.unit.ControllingPlayer.ObjectID, 12)
        self.assertTrue(all(call.args == expected for call in visible.call_args_list))
        visible.reset_mock()
        visible.return_value = False
        self.assertFalse(self.refresh())
        visible.assert_called_once_with(*expected)
        self.assertFalse(self.choose()[0])

    def test_geometry_and_targets(self):
        """Filtered civilians remain protected. Repeated or unmarked actors give no extra value."""
        self.assertEqual(22,self.api.ZoneValue(5,2))
        self.assertEqual(50,self.api.ZoneValue(5,9))
        for obj,key,value in ((self,'tiles',[3,5,7]),(self,'tiles',[3]),(self,'actors',[10,10]),
                              (self.a.first,'GetAbilityCursorRangeMeters',lambda:2),
                              (self.shape,'CheckFilteredMultiTargets',lambda *_:'AA_NoTargets'),
                              (self.a.f.enemy,'IsUnitAffectedByEffectName',lambda _:True)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(self.choose()[0])

    def test_refresh(self):
        """Veto changed control, actor set, endpoint, marked tiles or cooldown."""
        self.assertTrue(self.choose()[0])
        self.assertTrue(self.refresh())
        for obj,key,value in ((self,'actors',[11,10]),(self,'tiles',[5]),(self.a.unit,'ControllingPlayer',ref(2)),
                              (self,'locations',UCArray([Vector(12,0,1)])),(self.a.order,'AvailableCode','AA_Cooldown')):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(self.refresh())

    def rank(self, current, safe=True, explosives=True):
        """Check the real controller comparison and the independent squad reaction veto."""
        source = function_body((CLASSES/'APX_Controller.uc').read_text(encoding='utf-8-sig'),'MakeDecision')
        start = source.index("for (AreaIndex = 0;")
        body = source[start:source.index("CandidatePath.Length = 0;", start)]
        body = body.replace('for (AreaIndex = 0; AreaIndex < 3; ++AreaIndex)', 'for AreaIndex in range(3)')
        body = re.sub(r"if \(!class'APX_WeaponArea'.static.Choose(\([^;]+?AreaInput\))",
                      r"Selected,Score=Choose\1; if (!Selected",body)
        env = dict(bSquadOverwatchSafe=safe, UseExplosiveGrenades=explosives, UnitState=self.a.unit, AreaPlanner=self.guard,
                   FocusHistoryIndex=42, DelayedThreatEnemies=self.a.f.visible, Candidate=self.action,
                   CandidateAim=self.aim, CandidateLocations=self.locations, MissionRecorder=self.a.case.recorder,
                   CanUseAreaPlan=lambda *_:True, TraceCandidateAction=lambda *_:True, CanUseAction=self.a.budget,
                   Choose=self.api.Choose)
        return compile_fragment('Rank','BestScore,Score=0,bArea=False',body+'return (bArea,BestScore);',env)(current)

    def test_choice_to_zip(self):
        """Record one reserve activation with no invented response by the enemy or the shooter."""
        a = self.a
        self.assertEqual((False,9),self.rank(9,False))
        self.assertEqual((False,50),self.rank(50))
        self.assertEqual((True,22),self.rank(9))
        self.assertTrue(self.refresh())
        env = a.case.env
        env['PrepareChosenArea'](a.unit,self.action,0,22,self.aim,self.locations)
        env['ChosenAction'](a.unit,self.action,0,22,True)
        env['Emit']('result','|source=1|source_scope=friendly|turn=4|history=44|ability=KillZone'
                    '|ability_id=120|target=0|hit=eHit_Success|interruption=eInterruptionStatus_None')
        text, output = cli('\n'.join(a.case.lines))
        report = output['sessions'][0]['equipment_evidence']
        self.assertEqual(1,report['counts']['resolved'])
        self.assertEqual(1,report['counts']['orders'])
        self.assertEqual('zone_tiles',report['offers'][-1]['checks'][0]['stage'])
        self.assertIn('ability=KillZone',text)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'Requires WOTC declarations')
    def test_sdk_zone(self):
        """Check the cursor, submitted aim and actual reaction events against installed classes."""
        folder = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT']))/'XComGame/Classes'
        cursor = (folder/'X2TargetingMethod_Cone.uc').read_text(encoding='utf-8-sig')
        self.assertIn('TargetLocations.AddItem(AimingLocation)',cursor)
        self.assertIn('GatherAdditionalAbilityTargetsForLocation(NewTargetLocation',cursor)
        shot = (folder/'X2Ability_SharpshooterAbilitySet.uc').read_text(encoding='utf-8-sig')
        for clause in ("EventID = 'ObjectMoved'","EventID = 'AbilityActivated'","AllowedTypes.AddItem('KillZone')"):
            self.assertIn(clause,function_body(shot,'KillZoneShot'))
