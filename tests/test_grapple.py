"""#592. Verify the player's actual picker, contact checks and coordinate-only order."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_run_and_gun as movement
from native_skill_fixture import UCArray, compile_fragment, ref
from test_mission_evidence_v101 import cli
from test_ui_gating import CHECKS, function_body


def grapple_methods(api, env):
    """Supply native out parameters while executing the actual selection and recheck bodies."""
    for name,args in [('GrappleInput','Soldier,Ability,Order'),('GrapplePoint','Soldier,Destination,Point'),
                      ('AlreadyActive','Ref,Visible,HistoryIndex'),('ClearLanding','Soldier,Destination,Visible,HistoryIndex'),
                      ('PrepareGrapple','Soldier,Destination,Visible,HistoryIndex,Order,Locations,ExpectedID=0,Recorder=None,RouteValue=0')]:
        body = function_body(movement.SOURCE,name)
        body = body.replace("class'APX_MissionPlanner'.static.",'Planner.')
        body = body.replace("class'APX_NativeSkill'.static.",'NativeSkill.')
        body = body.replace("class'X2TargetingMethod_Grapple'","'hook'").replace("class'X2AbilityTarget_Cursor'","'cursor'")
        body = body.replace("class'X2GrapplePuck'.static.",'Picker.')
        body = body.replace('local int Found;', 'Found=0; Peek=none; Overhang=none; Window=NS(value=none);')
        body = body.replace('Window == none', 'Window.value == none')
        body = body.replace('Point = Option.TileLocation;', 'Point.value=Option.TileLocation;')
        body = body.replace('++Found;', 'Found+=1;')
        body = body.replace('local string SnapshotReason, Reason;', 'SnapshotReason=""; Reason="";')
        body = body.replace('local vector Point;', 'Point=NS(); Cache=NS();')
        body = body.replace('Locations[0] == Point','Locations[0] == Point.value')
        body = body.replace('Locations.AddItem(Point);','Locations.AddItem(Point.value);')
        body = body.replace('bReady ? RouteValue : -10000.0','(-10000.0,RouteValue)[int(bReady)]')
        setattr(api,name,compile_fragment(name,args,body,dict(env, **vars(api))))


class GrappleTests(unittest.TestCase):
    """Keep mobility selection and free-aim target validation in the same live combat fixture."""

    def setUp(self):
        """One equipped hook, one matching landing, one active enemy and one uncertain patrol."""
        self.m = m = movement.RunTests()
        m.setUp()
        a = self.a = m.a
        a.first.GetMyTemplateName = lambda:'Grapple'
        a.first.SourceWeapon = ref(50)
        a.order.bFreeAim = True
        a.order.AvailableTargets.clear()
        m.template.AbilityTargetStyle = NS(Class='cursor')
        m.template.AbilityTargetEffects.clear()
        m.template.Hostility = 'movement'
        m.template.TargetingMethod = 'hook'
        m.unit.FindAbility = lambda name:ref(120 if name == 'Grapple' else 0)
        a.case.gear.fx.observe(m.unit,0)
        self.point = (4.25,2.0,3.0)
        self.options = [NS(Tile=4,TileLocation=self.point,WillBreakWindow=False)]
        self.world = NS(IsTileOutOfRange=lambda _:False, IsTileOccupied=lambda _:False,
                        GetTileCoordinatesFromPosition=lambda p:int(p[0]), IsValidGrappleDestination=self.valid)
        self.window = None
        self.group = NS(bProcessedScamper=True,bPendingScamper=False)
        self.contact = NS(BuildSnapshot=lambda _,units,*args:units.extend([ref(10),ref(12)]) or True,
                          VerifiedMeleeContactGroup=lambda *_:self.group, AssessRoute=Mock(return_value=0))
        self.hazard = NS(HasBlockingHazard=lambda *_:False)
        self.approach = NS(CurrentMap=lambda:True)
        m.env.update(XWORLD=self.world,Picker=NS(HasGrappleLocations=lambda u,opts:opts.extend(self.options) or True),
                     eHostility_Movement='movement', Hazard=self.hazard,Contact=self.contact,
                     Clamp=lambda v,l,h:max(l,min(h,v)),ContactDefaults=NS(MaxGroups=32,MaxMembers=128,MaxDetectors=64,MaxLOS=512))
        self.api = m.api
        grapple_methods(self.api,m.env)
        self.locations = UCArray()

    def valid(self,tile,unit,peek,overhang,window):
        """Pass the separate native window result independently of the picker warning."""
        window.value = self.window
        return tile == 4 and unit == self.a.unit

    def choose(self):
        """Run the actual substitution and retain its native coordinates."""
        return self.m.select(Approach=self.approach,GrappleLocations=self.locations)

    def send(self):
        """Check again immediately before the single free-aim dispatch."""
        return self.a.dispatch(-1,bGrappling=True,Approach=self.approach,CanUseMove=lambda *_:True,
                               BestPath=self.m.path,BestLocations=self.locations,Reposition=self.api,
                               MobilityDestination=4,DelayedThreatEnemies=self.a.f.visible)

    def test_exact_picker(self):
        """Do not synthesize points, infer a safe window or choose ambiguous locations."""
        self.assertTrue(self.choose())
        self.assertEqual([self.point],self.locations)
        for obj,key,value in ((self.options[0],'WillBreakWindow',True),(self.options[0],'TileLocation',(3,2,1)),
                              (self,'window',object()),(self.world,'IsTileOccupied',lambda _:True),
                              (self,'options',[]),(self,'options',self.options*2)):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertFalse(self.choose())
                self.assertIsNone(self.send())

    def test_landing(self):
        """Only verified active units are excluded, preserving even unseen patrol checks."""
        self.assertTrue(self.choose())
        self.assertEqual(([0,4],[ref(12)]),self.contact.AssessRoute.call_args.args[1:3])
        self.group.bPendingScamper = True
        self.contact.AssessRoute.return_value = 1
        self.assertFalse(self.choose())
        self.assertEqual([ref(10),ref(12)], self.contact.AssessRoute.call_args.args[2])
        self.contact.AssessRoute.return_value = -1
        self.assertFalse(self.choose())
        self.contact.AssessRoute.return_value = 0
        self.hazard.HasBlockingHazard = lambda *_:True
        self.assertFalse(self.choose())

    def test_source_and_recheck(self):
        """Changed controller, source, map, cooldown, picker coordinate or area effect vetoes activation."""
        self.assertTrue(self.choose())
        for obj,key,value in ((self.a.unit,'ControllingPlayer',ref(2)),(self.a.gun,'bMergedOut',True),
                              (self.approach,'CurrentMap',lambda:False),(self.a.order,'AvailableCode','AA_Cooldown'),
                              (self.options[0],'TileLocation',(4.01,2,3)),(self.m.template,'AbilityMultiTargetStyle',object())):
            with self.subTest(key=key), patch.object(obj,key,value):
                self.assertIsNone(self.send())

    def test_choice_to_zip(self):
        """A coordinate-only action should bind to the equipped source and a native result."""
        self.assertTrue(self.choose())
        self.assertEqual(120,self.send())
        self.assertEqual([self.point],self.locations)
        self.a.receipt(-1,22,'eHit_Success')
        text, output = cli('\n'.join(self.a.case.lines))
        report = output['sessions'][0]['equipment_evidence']
        self.assertEqual(1,report['counts']['resolved'])
        self.assertEqual(1,report['counts']['orders'])
        self.assertEqual('grapple_landing',report['offers'][-1]['checks'][0]['stage'])
        self.assertIn('ability=Grapple',text)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'Requires WOTC declarations')
    def test_sdk_picker(self):
        """Verify the same picker and single coordinate used for stock Grapple."""
        folder = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        ability = (folder/'X2Ability_DefaultAbilitySet.uc').read_text(encoding='utf-8-sig')
        picker = (folder/'X2GrapplePuck.uc').read_text(encoding='utf-8-sig')
        self.assertIn('HasGrappleLocations(UnitState, GrappleLocations)',picker)
        self.assertIn('GrappleLocations[SelectedGrappleLocation].TileLocation',picker)
        for clause in ('TargetLocations.Length == 1','IsValidGrappleDestination','WindowToBreak != none'):
            self.assertIn(clause,function_body(ability,'Grapple_BuildGameState'))
