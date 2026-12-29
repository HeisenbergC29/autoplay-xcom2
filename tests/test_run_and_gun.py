"""#590. Exercise a free native preparation, its prospective point and a single actual order."""
from copy import copy
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from native_skill_fixture import CLASSES, SkillFixture, UCArray, compile_fragment, ref
from test_mission_evidence_v101 import cli
from test_ui_gating import CHECKS, function_body

SOURCE = (CLASSES / 'APX_RepositionPlanner.uc').read_text(encoding='utf-8-sig')


def mobility_methods(env):
    """Translate the live mobility gates. Only engine cache writes and struct outputs need adapters."""
    api = NS()
    for name in ('MobilityOffer', 'FreeMobilityCost', 'RunInput', 'SpendsLastMove', 'RunShot', 'PrepareRun'):
        body = function_body(SOURCE, name)
        params = re.search(r'function bool ' + name + r'\(([^)]*)\)', SOURCE)[1]
        args = ','.join(part.split()[-1] for part in params.split(','))
        body = body.replace("class'APX_MissionPlanner'.static.", 'Planner.')
        body = body.replace("class'APX_NativeSkill'.static.", 'NativeSkill.')
        body = body.replace("class'APX_BindReload'.static.", '')
        body = body.replace("class'X2AbilityTarget_Self'", "'X2AbilityTarget_Self'")
        body = body.replace("class'X2CharacterTemplateManager'.default.", "Types.")
        body = body.replace('local int Count;', 'Count=0;').replace('++Count;', 'Count+=1;')
        body = body.replace('Order = Candidate;', 'Assign(Order,Candidate);')
        body = body.replace('Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);',
                            'Origin,MaxCost=Cache.GetCacheOriginAndMaxCost();')
        body = body.replace('Available, , , MaxCost', 'Available, None, None, MaxCost')
        body = body.replace('local bool bReady;', 'bReady=false; Cache=NS();')
        body = body.replace('bReady ? RouteValue : -10000.0', '(-10000.0,RouteValue)[int(bReady)]')
        if name == 'PrepareRun':
            args = args.replace('ExpectedID,Recorder,RouteValue','ExpectedID=0,Recorder=None,RouteValue=0')
        setattr(api, name, compile_fragment(name, args, body, dict(env, **vars(api))))
    return api


class RunTests(unittest.TestCase):
    """A player self ability plus one legal standard shot at a visible hostile."""

    def setUp(self):
        """Provide two ordinary points, a route spending both and one real live-cache self slot."""
        a = self.a = SkillFixture(176)
        self.unit = u = a.unit
        self.path = UCArray([0,2,4])
        self.grant = NS(NumActionPoints=1, bApplyOnlyWhenOut=False, SkipWithEffect=UCArray(), PointType='run')
        self.cost = NS(bFreeCost=True, GetPointCost=lambda *_:1)
        self.template = t = copy(a.f.tpl)
        t.AbilityTargetStyle = NS(Class='X2AbilityTarget_Self')
        t.AbilityTargetEffects = UCArray([self.grant])
        t.AbilityCosts = UCArray([self.cost])
        t.AbilityCooldown = NS(iNumTurns=3)
        t.Hostility = 'neutral'
        a.link.GetMyTemplate = lambda:a.f.tpl
        a.link.GetMyTemplateName = lambda:'StandardShot'
        a.first.GetMyTemplate = lambda:t
        a.first.GetMyTemplateName = lambda:'RunAndGun'
        a.first.SourceWeapon = ref(0)
        self.shot = copy(a.order)
        self.shot.AbilityObjectRef = ref(121)
        a.order.AvailableTargets = UCArray([NS(PrimaryTarget=ref(1),AdditionalTargets=UCArray())])
        a.case.gear.objects[121] = a.link
        self.shot.AvailableTargetCurrIndex = 0
        a.cache.AvailableActions = UCArray([a.order,self.shot])
        a.case.gear.fx.observe(u,0)
        u.FindAbility = lambda name:ref({'RunAndGun':120,'StandardMove':122}.get(name,0))
        u.IsConcealed = lambda:False
        u.ActionPoints = UCArray(['std','std'])
        u.NumActionPointsForMoving = lambda:2
        u.NumActionPoints = u.ActionPoints.count
        self.move = NS(AllowedTypes=UCArray(['std']))
        a.f.objects[122] = NS(bRemoved=False, OwnerStateObject=ref(1),
                              GetMyTemplate=lambda:NS(AbilityCosts=UCArray([self.move])))
        self.reach = NS(GetCacheOriginAndMaxCost=lambda:(0,20))
        u.GetVisualizer = lambda:NS(m_kReachableTilesCache=self.reach, GetMobility=lambda:10)
        self.lane = Mock(return_value=1)
        self.planner = NS(HasLegalMove=lambda _:True, ReadDetonationPathAP=Mock(return_value=2),
                          ShouldEvacuate=lambda _:False, CanAttackWithActionPoints=Mock(return_value=True))
        self.env = dict(a.f.env, Planner=self.planner, UCArray=UCArray,
            Assign=lambda x,y:vars(x).update(vars(y)), Types=NS(RunAndGunActionPoint='run',StandardActionPoint='std'),
            HasVisibleRuler=lambda _:False, X2AbilityCost_ActionPoints=lambda x:x, XGUnit=lambda x:x,
            ValidCost=lambda *_:True, X2Effect_GrantActionPoints=lambda x:x, eHostility_Neutral='neutral',
            SupportsForecast=lambda x:x == a.link, PoisonExitShotLane=self.lane)
        self.api = mobility_methods(self.env)

    def prepare(self):
        """Request one input and retain the real route score with no ordered movement."""
        return self.api.PrepareRun(self.unit,self.path,self.a.f.visible,42,NS(),0,self.a.case.recorder,22)

    def send(self):
        """Use the controller guard with the actual retained path and selected instance."""
        return self.a.dispatch(0, bPreparingRun=True, CanUseMove=lambda *_:True, Reposition=self.api,
                               BestPath=self.path, DelayedThreatEnemies=self.a.f.visible)

    def test_self_and_grant(self):
        """A changed recipient, foreign point or conditional grant cannot preserve the shot."""
        a = self.a
        self.assertTrue(self.api.RunInput(self.unit,a.first,a.order))
        for obj,key,value in ((self.grant,'PointType','std'), (self.grant,'bApplyOnlyWhenOut',True),
                              (self.cost,'bFreeCost',False), (self.template,'AbilityCooldown',None),
                              (a.order.AvailableTargets[0],'PrimaryTarget',ref(10))):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(self.prepare())

    def test_path(self):
        """The selected path consumes all ordinary points and movement excludes the new point."""
        self.assertTrue(self.api.SpendsLastMove(self.unit,self.path))
        self.planner.ReadDetonationPathAP.return_value = 1
        self.assertFalse(self.prepare())
        self.planner.ReadDetonationPathAP.return_value = 2
        self.move.AllowedTypes.append('run')
        self.assertFalse(self.prepare())
        self.move.AllowedTypes.pop()
        self.unit.ActionPoints[1] = 'run'
        self.assertFalse(self.prepare())

    def test_forecast(self):
        """One projected point must suffice for a legal shot with a corresponding remote lane."""
        a = self.a
        self.assertTrue(self.api.RunShot(self.unit,self.shot,a.f.visible,4,42))
        self.assertEqual(['run'],self.planner.CanAttackWithActionPoints.call_args.args[-1])
        self.lane.assert_called_once_with(self.unit,4,a.link,a.f.enemy)
        self.lane.return_value = 0
        self.assertFalse(self.prepare())
        self.lane.return_value = 1
        self.planner.CanAttackWithActionPoints.side_effect = lambda ab,*_:ab is not a.link
        self.assertFalse(self.prepare())

    def test_revalidate(self):
        """A stale cache, changed ownership, repeated instance or loss of the lane vetoes dispatch."""
        a = self.a
        self.assertTrue(self.prepare())
        for obj,key,value in ((a.cache,'LastUpdateHistoryIndex',40), (self.unit,'ControllingPlayer',ref(11)),
                              (a.cache,'AvailableActions',UCArray([a.order,a.order,self.shot])),
                              (a.order,'AvailableCode','AA_CannotAfford_ActionPoints'),
                              (self.lane,'return_value',-1)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertIsNone(self.send())

    def select(self, **changes):
        """Exercise actual controller routing for a combat movement outside the routine travel branch."""
        source = (CLASSES / 'APX_Controller.uc').read_text(encoding='utf-8-sig')
        route = function_body(source, 'PrepareSelectedRoute').replace('Plan.', '')
        body = route[route.index('if (bMove'):route.index('if (bMove && !bArea && (!bVisibleThreats')]
        body = re.sub(r'//[^\n]*','',body).replace("class'APX_MissionPlanner'.static.",'')
        env = dict(bVisibleThreats=True,bArea=False,BestMovePlanner='mission',bSelectedRoute=False,
                   MobilityUnitID=1,MobilityDestination=4,bCheckApproach=False,bSquadUrgentHealAvailable=False,
                   bAnyReadyObjective=False,bPatrolActive=False,CivilianMargin=-1,DetonationDecisionHistory=-1,
                   INDEX_NONE=-1,BestScore=22,HasActiveMissionDeadline=lambda:False,HasBleedingSquadmate=lambda _:False,
                   BestUnit=self.unit,BestPath=self.path,CanUseMove=lambda *_:True,CurrentFireDecision=lambda *_:True,
                   FocusHistoryIndex=42,PlayerRef=ref(1),Reposition=self.api,DelayedThreatEnemies=self.a.f.visible,
                   MissionRecorder=self.a.case.recorder,RunAction=NS(),CanUseAction=self.a.budget,BestLocations=UCArray())
        env.update(changes)
        return compile_fragment('Select','bMove=True,bPreparingRun=False,bGrappling=False,BestLocations=BestLocations',
                                body+'return (bPreparingRun || bGrappling) && !bMove;',env)()

    def test_priorities(self):
        """No substitution after an urgent, different or otherwise disqualified route wins."""
        for key,value in [('MobilityUnitID',0),('MobilityDestination',5),('bCheckApproach',True),
                          ('HasActiveMissionDeadline',lambda:True),('bSquadUrgentHealAvailable',True)]:
            with self.subTest(key=key):
                self.assertFalse(self.select(**{key:value}))

    def test_order_to_zip(self):
        """Only the native self input enters the order log. The prospective shot is never executed."""
        a = self.a
        self.assertTrue(self.select())
        self.assertEqual(120,self.send())
        self.assertEqual(['std','std'],self.unit.ActionPoints)
        a.f.preview[1] = (0,0,0,100,0)
        a.receipt(0,22,'eHit_Success')
        text, output = cli('\n'.join(a.case.lines))
        report = output['sessions'][0]['equipment_evidence']
        self.assertEqual(1,report['counts']['resolved'])
        self.assertEqual(1,report['counts']['orders'])
        self.assertEqual('run_lane',report['offers'][-2]['checks'][0]['stage'])
        self.assertIn('ability=RunAndGun',text)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'Requires WOTC declarations')
    def test_point_types_sdk(self):
        """Check the grant and the exclusion applied by the installed movement template."""
        folder = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        source = (folder/'X2Ability_RangerAbilitySet.uc').read_text(encoding='utf-8-sig')
        body = function_body(source,'RunAndGunAbility')
        for clause in ('bFreeCost = true','NumActionPoints = 1','default.RunAndGunActionPoint','default.SelfTarget'):
            self.assertIn(clause,body)
        movement = (folder/'X2Ability_DefaultAbilitySet.uc').read_text(encoding='utf-8-sig')
        self.assertIn("AllowedTypes.RemoveItem(class'X2CharacterTemplateManager'.default.RunAndGunActionPoint)", movement)
