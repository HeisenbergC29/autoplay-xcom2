"""#602. Exercise the common order boundary and replay separate grenade owners in one session."""
from decision_flow import decision_flow
from copy import copy
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_equipment_report_v125 as reports
from native_skill_fixture import CLASSES, SkillFixture, UCArray, compile_fragment, ref
from test_mission_evidence_v101 import cli, render
from test_ui_gating import function_body

SOURCE = (CLASSES/'APX_OrderGuard.uc').read_text(encoding='utf-8-sig')
CONTROLLER = (CLASSES/'APX_Controller.uc').read_text(encoding='utf-8-sig')


def compile_guard(env):
    """Adapt object fields and value-copy assignments, leaving comparisons and lookups intact."""
    api = NS()
    for name,args in re.findall(r'function (?:bool )?(\w+)\(([^)]*)\)', SOURCE):
        body = function_body(SOURCE,name)
        body = re.sub(r'(?<!\.)\b(Selected|InputName|Weapon|Ammo|WeaponID|AmmoID|MapData|MapVersion)\b',r'Guard.\1',body)
        body = body.replace("class'APX_NativeSkill'.static.",'NativeSkill.')
        body = body.replace("class'APX_EvacPlanner'.static.",'Evac.')
        body = body.replace("class'X2TacticalGameRulesetDataStructures'.static.InventorySlotIsEquipped",'Equipped')
        body = body.replace('local AvailableAction Fresh;', 'Fresh=NS();')
        body = body.replace('local GameRulesCache_Unit Cache;', 'Cache=NS(); Count=0;')
        body = body.replace('Fresh = Candidate;', 'Assign(Fresh,Candidate);')
        body = body.replace('for (Index = 0; Index < Planned.AvailableTargets[Slot].AdditionalTargets.Length; ++Index)',
                            'for Index in range(Planned.AvailableTargets[Slot].AdditionalTargets.Length)')
        params = ','.join(part.split()[-1] for part in args.split(','))
        setattr(api,name,compile_fragment(name,params,body,dict(env,Guard=api,**vars(api))))
    return api


def controller_guard(env):
    """Run the actual controller permission and retry policy, including repeated refusal in one frame."""
    body = function_body(CONTROLLER,'PermitSubmission')
    body = body.replace('RejectedSkillFrame','Retry.previous')
    body = body.replace('"history=" $ HistoryIndex @ "move=" $ bMove', 'str((HistoryIndex,bMove))')
    return compile_fragment('PermitSubmission',
        'PC,Guard,Soldier,HistoryIndex,PlayerID,bMove,Path,Planned,Slot,bArea,Locations',body,env)


class GuardTests(unittest.TestCase):
    """Provide one controlled soldier and separate snapshots for planning and submission."""

    def setUp(self):
        """Use real history and cache identity gates with a mutable local player and live equipment."""
        a = self.a = SkillFixture(182)
        a.unit.bDisabled = False
        a.first.IsAbilityInputTriggered = lambda:True
        a.first.IsAbilityFreeAiming = lambda:a.order.bFreeAim
        a.first.GetSourceAmmo = lambda:None
        a.f.tpl.bIsPassive = False
        a.f.rules.UnitActionPlayerIsAI = lambda:False
        self.visual = NS(ObjectID=1)
        a.unit.GetVisualizer = lambda:self.visual
        self.map = NS(NumRebuilds=4,GetTileCoordinatesFromPosition=lambda p:p)
        self.evac = NS(AreaIsSafe=Mock(return_value=True))
        self.path = UCArray([0,2])
        self.locations = UCArray()
        self.plan = copy(a.order)
        self.plan.AvailableTargets = UCArray(copy(x) for x in a.order.AvailableTargets)
        self.guard = compile_guard(dict(a.f.env,XWORLD=self.map,XGUnit=lambda x:x,Evac=self.evac,
            Equipped=lambda slot:slot not in ('eInvSlot_Loot','eInvSlot_Backpack'),
            X2GrenadeTemplate=lambda x:x if getattr(x,'grenade',False) else None,
            Assign=lambda x,y:vars(x).update(vars(y))))
        self.pc = NS(m_XGPlayer=ref(1),m_kPathingPawn=NS(ClearAllWaypoints=Mock()),GameStateMoveUnitSingle=Mock())
        self.state = NS(previous=None)
        self.env = dict(Retry=self.state,DetonationCaptureFrame=a.f.frame,StatusNoPlan=9,
                        StopWithStatus=a.stop,CurrentFireDecision=a.current,MissionRecorder=Mock(),DecisionInterval=.1,FMax=max)
        self.permit = controller_guard(self.env)
        self.guard.Capture(a.unit,False,self.plan)

    def permit_order(self,move=False,slot=0,area=False):
        """Use the same committed frame for movement, directed and cursor inputs."""
        return self.permit(self.pc,self.guard,self.a.unit,42,1,move,self.path,self.plan,slot,area,self.locations)

    def as_move(self):
        """Install the stock StandardMove input and its actual visualizer."""
        a = self.a
        a.first.GetMyTemplateName = lambda:'StandardMove'
        a.unit.FindAbility = lambda name:ref(120 if name == 'StandardMove' else 0)
        a.unit.NumActionPointsForMoving = lambda:2
        a.order.AvailableTargets.clear()
        a.first.SourceWeapon = ref(0)
        a.first.GetSourceWeapon = lambda:None
        self.guard.Capture(a.unit,True,self.plan)

    def as_launcher(self):
        """Supply two interchangeable-looking ammunition items under different object IDs."""
        a = self.a
        a.first.GetMyTemplateName = lambda:'LaunchGrenade'
        a.order.AvailableTargets.clear()
        self.plan.AvailableTargets = UCArray([NS(PrimaryTarget=ref(0),AdditionalTargets=UCArray([ref(10)]))])
        a.order.bFreeAim = self.plan.bFreeAim = True
        self.locations.append(2)
        for identity in (55,56):
            a.unit.InventoryItems.append(ref(identity))
            a.f.objects[identity] = NS(ObjectID=identity,OwnerStateObject=ref(1),bRemoved=False,bMergedOut=False,
                InventorySlot='eInvSlot_Utility',GetMyTemplate=lambda:NS(grenade=True))
        a.first.SourceAmmo = ref(55)
        a.first.GetSourceAmmo = lambda:a.f.objects[a.first.SourceAmmo.ObjectID]
        self.guard.Capture(a.unit,False,self.plan)

    def test_owner_transition(self):
        """No order during lost control, foreign turn, AI turn, disabled state or passive activation."""
        a = self.a
        self.assertTrue(self.permit_order())
        for obj,key,value in ((a.unit,'ControllingPlayer',ref(2)),(a.unit,'GetAssociatedPlayerID',lambda:2),
                              (a.f.rules,'UnitActionPlayerIsAI',lambda:True),(a.unit,'bDisabled',True),
                              (self.pc,'m_XGPlayer',ref(2)),(a.first,'IsAbilityInputTriggered',lambda:False),
                              (a.f.tpl,'bIsPassive',True),(a.first,'CanActivateAbility',lambda _:'AA_Cooldown')):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(self.permit_order())
        self.assertTrue(self.permit_order())

    def test_directed_slots(self):
        """Reject missing slot, substituted primary or changed secondary ordering. Preserve true selfless inputs."""
        a = self.a
        self.assertFalse(self.permit_order(slot=-1))
        self.plan.AvailableTargets[0].PrimaryTarget = ref(11)
        self.assertFalse(self.permit_order())
        self.plan.AvailableTargets[0].PrimaryTarget = ref(10)
        self.plan.AvailableTargets[0].AdditionalTargets = UCArray([ref(11),ref(12)])
        a.order.AvailableTargets[0].AdditionalTargets = UCArray([ref(12),ref(11)])
        self.assertFalse(self.permit_order())
        a.order.AvailableTargets[0].AdditionalTargets.reverse()
        self.assertTrue(self.permit_order())
        self.plan.AvailableTargets.clear()
        a.order.AvailableTargets.clear()
        self.assertTrue(self.permit_order(slot=-1))

    def test_live_cache_and_retry(self):
        """An invalidated frame cannot send. Stop only after a repeated refusal on the same live frame."""
        a = self.a
        a.current.return_value = False
        self.assertFalse(self.permit_order())
        self.assertIsNone(self.state.previous)
        a.current.return_value = True
        a.cache.AvailableActions.append(a.order)
        self.assertFalse(self.permit_order())
        a.stop.assert_not_called()
        a.cache.AvailableActions.pop()
        a.cache.LastUpdateHistoryIndex = 41
        self.assertFalse(self.permit_order())
        a.stop.assert_called_once()
        a.cache.LastUpdateHistoryIndex = 42
        self.map.NumRebuilds += 1
        self.assertFalse(self.permit_order())

    def test_move_submission(self):
        """Run the final move branch and confirm no waypoint clearing or motion after control is lost."""
        self.as_move()
        body = decision_flow(CONTROLLER)
        start = body.index('if (!PermitSubmission(')
        end = body.index(';',body.index('bSuccess = PC.GameStateMoveUnitSingle',start))
        dispatch = compile_fragment('Move','',body[start:end+1],dict(PermitSubmission=self.permit,PC=self.pc,
            OrderGuard=self.guard,BestUnit=self.a.unit,FocusHistoryIndex=42,PlayerRef=ref(1),BestPath=self.path,
            BestAction=self.plan,BestTargetIndex=0,BestLocations=self.locations,bArea=False,XGUnit=lambda x:x))
        for obj,key,value in ((self.a.unit,'ControllingPlayer',ref(2)),(self.visual,'ObjectID',2),
                              (self.a.unit,'TileLocation',1),(self.a.unit,'NumActionPointsForMoving',lambda:0)):
            with self.subTest(key=key),patch.object(obj,key,value):
                dispatch()
        self.pc.m_kPathingPawn.ClearAllWaypoints.assert_not_called()
        self.pc.GameStateMoveUnitSingle.assert_not_called()
        dispatch()
        self.pc.m_kPathingPawn.ClearAllWaypoints.assert_called_once()
        self.pc.GameStateMoveUnitSingle.assert_called_once_with(self.visual,self.path)

    def test_ability_submission(self):
        """Only the still-owned input reaches the controller send and its recording in the ZIP."""
        body = decision_flow(CONTROLLER)
        start = body.index('if (!PermitSubmission(',body.index('bSuccess = PC.GameStateMoveUnitSingle'))
        end = body.index('bSuccess = SubmittedContext',start)
        code = body[start:end].replace("class'XComGameStateContext_Ability'.static.ActivateAbility_ReturnContext",'Send')
        code = code.replace("class'APX_CombatPlanner'.default.OverwatchAbilities", 'Overwatch')
        a = self.a
        send = Mock(side_effect=lambda order,slot,locations:a.receipt(slot,58,'eHit_Success'))
        dispatch = compile_fragment('Activate','',code,dict(PermitSubmission=self.permit,PC=self.pc,OrderGuard=self.guard,
            BestUnit=a.unit,FocusHistoryIndex=42,PlayerRef=ref(1),BestPath=self.path,BestAction=self.plan,
            BestTargetIndex=0,BestLocations=self.locations,bArea=False,Ability=a.first,Overwatch=UCArray(),
            INDEX_NONE=-1,bSweepReserve=False,Send=send))
        with patch.object(a.unit,'ControllingPlayer',ref(2)):
            dispatch()
        send.assert_not_called()
        dispatch()
        send.assert_called_once_with(self.plan,0,self.locations)
        text,data = cli('\n'.join(a.case.lines))
        self.assertIn('Linked orders=1, accepted=1, confirmed results=1',text)
        report = data['sessions'][0]['equipment_evidence']
        self.assertEqual(1,report['counts']['resolved'])
        self.assertEqual(['ChainShot'],[offer['ability'] for offer in report['offers'] if offer['orders']])

    def test_grenade_sources(self):
        """Same template does not excuse a rebound round, unowned item, removed ammo or merged source."""
        self.as_launcher()
        a = self.a
        self.assertTrue(self.permit_order(area=True))
        ammo = a.f.objects[55]
        for obj,key,value in ((a.first,'SourceAmmo',ref(56)),(a.first,'SourceWeapon',ref(56)),
                              (a.first,'GetSourceAmmo',lambda:a.f.objects[56]),(ammo,'bMergedOut',True),
                              (ammo,'InventorySlot','eInvSlot_Backpack'),(a.gun,'OwnerStateObject',ref(2)),
                              (ammo,'bRemoved',True),(a.first,'GetSourceWeapon',lambda:None)):
            with self.subTest(key=key),patch.object(obj,key,value):
                self.assertFalse(self.permit_order(area=True))
        a.first.SourceAmmo = ref(0)
        a.first.GetSourceAmmo = lambda:None
        self.guard.Capture(a.unit,False,self.plan)
        self.assertFalse(self.permit_order(area=True))
        a.first.SourceWeapon = ref(55)
        a.first.GetSourceWeapon = lambda:ammo
        a.first.GetMyTemplateName = lambda:'ThrowGrenade'
        self.guard.Capture(a.unit,False,self.plan)
        self.assertTrue(self.permit_order(area=True))

    def test_cursor_variants(self):
        """A rechecked area, grapple and evac zone have different target shapes."""
        self.as_launcher()
        self.assertFalse(self.permit_order(area=False))
        self.plan.AvailableTargets.clear()
        self.a.first.GetMyTemplateName = lambda:'Grapple'
        self.assertFalse(self.permit_order(slot=-1))
        self.a.first.SourceAmmo = ref(0)
        self.a.first.GetSourceAmmo = lambda:None
        self.guard.Capture(self.a.unit,False,self.plan)
        self.assertTrue(self.permit_order(slot=-1))
        self.a.first.GetMyTemplateName = lambda:'PlaceEvacZone'
        self.guard.Capture(self.a.unit,False,self.plan)
        self.assertTrue(self.permit_order(slot=-1))
        self.evac.AreaIsSafe.return_value = False
        self.assertFalse(self.permit_order(slot=-1))

    def test_two_soldiers_to_zip(self):
        """Keep both owners, launcher instances, rounds, offers and native results separate across decisions."""
        rows = [(0,reports.START.replace('v125','v182'))]
        for n in (1,2):
            actor,launcher,ammo,ability = n,50*n,50*n+1,200+n
            history = 37+5*n
            rows.extend([(n,f'decision|turn=4|history={history}'),
                         (n,f'equipment|unit={actor}|history={history}|complete=True|gear=g/{launcher}:eInvSlot_SecondaryWeapon:0:Launcher'
                            f'/{ammo}:eInvSlot_Utility:0:Frag|sealed=1'),
                         (n,f'ability_set|unit={actor}|history={history}|base=0|slots=s,x|sealed=1')])
            batch = len(rows)
            events = [reports.OFFER.replace('batch=4',f'batch={batch}').replace('weapon_id=50',f'weapon_id={launcher}')
                      .replace('ammo_id=51',f'ammo_id={ammo}'),reports.CANDIDATE,reports.ORDER,
                      reports.RESULT.replace('history=44',f'history={history+2}').replace('source=1',f'source={actor}')]
            if n==2:
                events[-1] = events[-1].replace('eHit_Miss','eHit_Success')
            rows.extend((n,s.replace('unit=1',f'unit={actor}').replace('ability_id=201',f'ability_id={ability}')) for s in events)
        text,output = cli(render(rows,'double'))
        data = output['sessions'][0]['equipment_evidence']
        self.assertEqual(2,data['counts']['resolved'])
        self.assertFalse(data['unlinked']+data['gaps'])
        self.assertEqual([(1,201,50,51,'eHit_Miss'),(2,202,100,101,'eHit_Success')],
            [(o['unit'],o['ability_id'],o['source_weapon_id'],o['source_ammo_id'],o['orders'][0]['outcome']['hit'])
             for o in data['offers']])
        for pair in ('weapon=50 ammo=51','weapon=100 ammo=101'):
            self.assertIn(pair,text)
