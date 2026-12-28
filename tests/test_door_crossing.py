"""#600. Confirm one closed door, actual socket pair, route edge, activation and report."""
from copy import copy
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import test_run_and_gun as movement
from native_skill_fixture import CLASSES, UCArray, compile_fragment, ref
from test_mission_evidence_v101 import cli
from test_ui_gating import CHECKS, function_body


def door_methods(env):
    """Compile the real door methods with engine outputs, default arguments and value semantics."""
    source = (CLASSES/'APX_DoorCrossing.uc').read_text(encoding='utf-8-sig')
    api = NS()
    for name,params in re.findall(r'function \w+ (\w+)\(([^)]*)\)',source):
        args = ','.join(part.split()[-1] for part in params.split(',') if part.strip())
        body = function_body(source,name)
        for cls,alias in (('APX_MissionPlanner','Planner'),('APX_NativeSkill','NativeSkill'),
                          ('APX_RepositionPlanner','Reposition'),('WorldInfo','WorldInfo'),
                          ('X2Condition_UnitInteractions','Interactions'),('Helpers','Helpers')):
            body = body.replace("class'"+cls+"'.static.",alias+'.')
        body = body.replace("class'APX_FullIntel'.default.", "Intel.")
        body = body.replace("class'SeqEvent_OnInteractiveObjectInteracted'", "'InteractionEvent'")
        body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Other)",'foreach Units(Other)')
        body = body.replace("GetEnum(enum'EInteractionSocket', Link.SrcSocket)",'Link.SrcSocket')
        body = body.replace("GetEnum(enum'EInteractionSocket', Link.DestSocket)",'Link.DestSocket')
        body = body.replace('local int Matches;', 'Matches=0;').replace('local int Checked;', 'Checked=0;')
        body = body.replace('local vector ExitLocation;', 'ExitLocation=NS(); ExitRotation=NS();')
        body = body.replace('local AvailableAction Fresh;', 'Fresh=NS();')
        if name == 'FindSlot':
            args = args.replace('Recorder,RouteValue','Recorder=None,RouteValue=0')
            body = body.replace('local GameRulesCache_Unit Cache;', 'Cache=NS(); Count=0;')
            body = body.replace('for (Index = 0; Index < Order.AvailableTargets.Length; ++Index)',
                                'for Index in range(Order.AvailableTargets.Length)')
        setattr(api,name,compile_fragment(name,args,body,dict(env, **vars(api))))
    return api


class DoorTests(unittest.TestCase):
    """An ordinary mission move goes from tile zero through a door to tile two."""

    def setUp(self):
        """Use a native interaction and an unrelated adjacent point that must never be selected."""
        m = self.m = movement.RunTests()
        m.setUp()
        a = self.a = m.a
        u = a.unit
        u.UnitSize = 1
        u.GetVisibilityRadius = lambda:10
        u.IsEnemyUnit = lambda other:other is a.f.enemy
        u.FindAbility = lambda name:ref(120 if name == 'Interact_OpenDoor' else 122)
        u.GetVisualizer = lambda:NS(m_bCanOpenWindowsAndDoors=True)
        a.first.GetMyTemplateName = lambda:'Interact_OpenDoor'
        m.template.AbilityTargetStyle = NS(bAllowInteractiveObjects=True)
        m.template.AbilityTargetConditions = UCArray([NS(InteractionType='normal',RequiredAbilityName='Interact_OpenDoor')])
        m.template.AbilityTargetEffects = UCArray()
        m.template.AbilityShooterEffects = UCArray()
        m.template.AbilityMultiTargetEffects = UCArray()
        self.link = NS(SrcSocket='Inside',DestSocket='Outside')
        self.visual = v = NS(ObjectID=91,IsDoor=lambda:True,IsOpenDoor=lambda _:False,
                            bDeleteMe=False,bMustDestroy=False,bTouchActivated=False,CachedLockInfo=None,
                            InteractionAbilityTemplateName='Interact_OpenDoor',GetInteractiveState=lambda:self.door,
                            InteractionPoints=UCArray([self.link]),GetSocketTransform=self.socket)
        self.door = a.f.objects[91] = NS(ObjectID=91,bRemoved=False,bRemovedFromPlay=False,bBroken=False,
            IsEnabled=True,IsDoor=lambda:True,HasLoot=lambda:False,GetRequiresObjectiveGlint=lambda:False,
            DetectionRange=0,bOffersTacticalHackRewards=False,bOffersStrategyHackRewards=False,MustBeHacked=lambda:False,
            GetVisualizer=lambda:v,CanInteractNormally=lambda _:True)
        a.order.AvailableTargets = UCArray([NS(PrimaryTarget=ref(i),AdditionalTargets=UCArray()) for i in (90,91)])
        a.case.gear.fx.observe(u,0)
        self.points = UCArray([NS(InteractiveActor=NS(ObjectID=90)),
                               NS(InteractiveActor=v,Location=NS(tile=0),InteractSocketName='Inside')])
        enemy = a.f.enemy
        enemy.UnitSize = 1
        enemy.TileLocation = 32
        enemy.GetVisibilityRadius = lambda:12
        self.events = []
        self.game = NS(FindSeqObjectsByClass=lambda cls,recursive,out:out.extend(self.events))
        self.info = NS(GetGameSequence=lambda:self.game)
        self.helpers = NS(IsObjectiveTarget=lambda _:False)
        self.intel = NS(EnableFullIntel=True)
        env = dict(m.env,WorldInfo=NS(GetWorldInfo=lambda:self.info),Units=UCArray([u,enemy]),
                   XWORLD=NS(GetPositionFromTileCoordinates=lambda tile:tile,IsTileOutOfRange=lambda _:False,
                             GetTileCoordinatesFromPosition=lambda p:p.tile),
                   Interactions=NS(GetUnitInteractionPoints=lambda *_:self.points),Helpers=self.helpers,
                   Reposition=m.api, Intel=self.intel, Square=lambda x:x*x,VSizeSq=lambda x:x*x,
                   METERSTOUNITS=lambda x:x,TILESTOUNITS=lambda x:x,eInteractionType_Normal='normal',XGSOCKET_None='')
        for cast in ('XComGameState_InteractiveObject','XComInteractiveLevelActor','X2AbilityTarget_Single','X2Condition_Interactive'):
            env[cast] = lambda x:x
        self.api = door_methods(env)
        self.approach = NS(CurrentMap=lambda:True)

    def socket(self,name,position,rotation):
        """Read the opposite physical tile through the actor's native socket lookup."""
        position.tile = 2
        return name == 'Outside'

    def find(self):
        """Return the sole eligible position in a fresh native target list."""
        return self.api.FindSlot(self.a.unit,self.m.path,42,NS())

    def send(self):
        """Execute the actual controller revalidation with an intercepted native send."""
        return self.a.dispatch(1,Approach=self.approach,CanUseMove=lambda *_:True,DoorCrossing=self.api,BestPath=self.m.path)

    def select(self,**changes):
        """Execute only the production post-selection crossing branch of MakeDecision."""
        source = (CLASSES/'APX_Controller.uc').read_text(encoding='utf-8-sig')
        route = function_body(source, 'PrepareSelectedRoute').replace('Plan.', '')
        body = route[route.index('if (bMove && !bArea && !bVisibleThreats'):]
        body = body.replace("class'APX_MissionPlanner'.static.",'').replace("class'APX_DoorCrossing'.static.",'Doors.')
        env = dict(Doors=self.api,bArea=False,bVisibleThreats=False,FireOrder=None,BestMovePlanner='mission',
            bCheckApproach=False,bSquadUrgentHealAvailable=False,bAnyReadyObjective=False,bPatrolActive=False,
            CivilianMargin=-1,DetonationDecisionHistory=-1,INDEX_NONE=-1,BestScore=22,BestUnit=self.a.unit,
            HasActiveMissionDeadline=lambda:False,HasBleedingSquadmate=lambda _:False,CanUseMove=lambda *_:True,
            BestPath=self.m.path,CurrentFireDecision=lambda *_:True,FocusHistoryIndex=42,PlayerRef=ref(1),
            Approach=self.approach,RunAction=NS(),MissionRecorder=self.a.case.recorder,
            CanUseAction=self.a.budget,BestLocations=UCArray())
        env.update(changes)
        return compile_fragment('SelectDoor','bMove=True,BestTargetIndex=-1',body+'return (bMove,BestTargetIndex);',env)()

    def test_input(self):
        """A point is required, the price must be free and the input cannot be a hack."""
        for obj,key,value in ((self.m.cost,'bFreeCost',False),(self.m.cost,'GetPointCost',lambda *_:2),
                              (self.m.template.AbilityTargetConditions[0],'InteractionType','hack'),
                              (self.a.order,'bFreeAim',True),(self.a.unit,'IsConcealed',lambda:True),
                              (self.a.unit,'NumActionPointsForMoving',lambda:0)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertEqual(-1,self.find())

    def test_exact_crossing(self):
        """No fallback to point zero, a parallel door, a stale visualizer or an ambiguous edge."""
        self.assertEqual(1,self.find())
        for obj,key,value in ((self,'points',self.points[:1]),(self,'points',self.points+[self.points[1]]),
                              (self.m,'path',UCArray([0,5])),(self.link,'DestSocket',''),
                              (self.visual,'GetInteractiveState',lambda:None),(self.visual,'ObjectID',92)):
            with self.subTest(key=key), patch.object(obj,key,UCArray(value) if key=='points' else value):
                self.assertEqual(-1,self.find())

    def test_script_and_contact(self):
        """Respect a scripted interaction, uncertain intel and the enemy's longer sight radius."""
        api,u = self.api,self.a.unit
        self.assertTrue(api.QuietCrossing(u,2))
        self.events.append(1)
        self.assertFalse(api.NoScriptedInteraction())
        self.assertEqual(-1,self.find())
        self.events.clear()
        self.a.f.enemy.TileLocation = 17
        self.assertFalse(api.QuietCrossing(u,2))
        self.a.f.enemy.TileLocation += 1
        self.assertTrue(api.QuietCrossing(u,2))
        self.intel.EnableFullIntel = False
        self.assertFalse(api.QuietCrossing(u,2))

    def test_plain_door(self):
        """Never close, break, unlock, loot or operate a mission object."""
        for obj,key,value in ((self.visual,'IsOpenDoor',lambda _:True),(self.visual,'bMustDestroy',True),
                              (self.visual,'CachedLockInfo',NS()),(self.door,'HasLoot',lambda:True),
                              (self.door,'bBroken',True),(self.door,'IsEnabled',False),
                              (self.helpers,'IsObjectiveTarget',lambda _:True),
                              (self.m.template,'CheckTargetConditions',lambda *_:'AA_NoTargets')):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(self.api.PlainDoor(self.a.unit,self.a.first,91,2,42))

    def test_refresh(self):
        """Changing control, target order, door state or action availability cancels dispatch."""
        a = self.a
        self.assertEqual(120,self.send())
        replacement = copy(a.order)
        replacement.AvailableTargets = UCArray(reversed(a.order.AvailableTargets))
        for obj,key,value in ((a.unit,'ControllingPlayer',ref(2)),(a.order,'AvailableCode','AA_NoTargets'),
                              (a.cache,'AvailableActions',UCArray([replacement])),(self.visual,'IsOpenDoor',lambda _:True)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertIsNone(self.send())

    def test_choice_to_zip(self):
        """Respect tactical urgency and preserve a single order to the correct interactive object."""
        for options in (dict(bVisibleThreats=True),dict(CivilianMargin=0),dict(bSquadUrgentHealAvailable=True),
                        dict(HasActiveMissionDeadline=lambda:True),dict(BestMovePlanner='poison_escape')):
            self.assertEqual((True,-1),self.select(**options))
        self.assertEqual((False,1),self.select())
        self.assertEqual(120,self.send())
        self.a.f.preview[91] = (0,0,0,100,0)
        self.a.receipt(1,22,'eHit_Success')
        text,data = cli('\n'.join(self.a.case.lines))
        report = data['sessions'][0]['equipment_evidence']
        self.assertEqual(1,report['counts']['orders'])
        self.assertEqual(1,report['counts']['resolved'])
        self.assertEqual(['door_crossing']*2,[x['stage'] for x in report['offers'][-1]['checks']])
        self.assertIn('ability=Interact_OpenDoor',text)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'),'Requires WOTC declarations')
    def test_native_fallback(self):
        """Verify the SDK fallback and the difference between selecting and paying for an action."""
        folder = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT']))/'XComGame/Classes'
        source = (folder/'X2Ability_DefaultAbilitySet.uc').read_text(encoding='utf-8-sig')
        self.assertIn('InteractionPointID = 0;',function_body(source,'InteractAbility_BuildGameState'))
        for clause in ('bFreeCost = true','iNumPoints = 1','bAllowInteractiveObjects = true'):
            self.assertIn(clause,function_body(source,'AddInteractAbility'))
