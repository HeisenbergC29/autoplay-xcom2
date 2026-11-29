"""#140: run actual installed poison reader, route gates and one preparation comparison.

Native history, positions, paths, AP responses and LOS are controlled fixtures;
no game replay, enemy readiness or forecasted native hit list is asserted.
"""
from dataclasses import dataclass
from types import SimpleNamespace as NS
from unittest.mock import Mock
import re
import unittest

import test_poison_field_facts as facts
import test_routine_contact_budget_v55 as previous
from test_live_unit_stats import UCArray, UnitFixture
from test_ui_gating import function_body
from uc_math import load_uc_function


SOURCE=previous.MISSION.with_name("APX_PreContactPoison.uc")


@dataclass(frozen=True)
class Vector:
    """Native world-vector arithmetic for the controlled metric geometry."""
    X: float
    Y: float=0
    Z: float=0

    def __add__(self, other):
        """Add two positions component by component."""
        return Vector(self.X+other.X,self.Y+other.Y,self.Z+other.Z)

    def __sub__(self, other):
        """Compute the native displacement."""
        return Vector(self.X-other.X,self.Y-other.Y,self.Z-other.Z)

    def __mul__(self, scale):
        """Scale world units to meters."""
        return Vector(self.X*scale,self.Y*scale,self.Z*scale)

    def squared(self):
        """Return the squared Euclidean norm."""
        return self.X**2+self.Y**2+self.Z**2


class Tile(int):
    """One-row world-unit coordinate with the native tile height field."""

    @property
    def Z(self):
        """All default sample tiles share one level."""
        return 0


def compile_actual(name,args,body,env):
    """Translate only the real new helper/controller statements and out boundaries."""
    body=re.sub(r"class'APX_UnitStats'\.const\.(\w+)",r"Facts['\1']",body)
    body=body.replace("class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER","WorldUnitsToMeters")
    for cls,alias in (("APX_UnitStats","Stats"),("APX_CombatPlanner","Combat"),
                      ("APX_MissionPlanner","Mission"),("APX_PreContactPoison","Poison")):
        body=body.replace("class'"+cls+"'.static.",alias+".")
    for variable,array,start in (("Index","AbilityIDs","0"),("FirstIndex","Positions","0"),
                                  ("SecondIndex","Positions","FirstIndex + 1")):
        body=body.replace(f"for ({variable} = {start}; {variable} < {array}.Length; ++{variable})",
                          f"for {variable} in range({start},{array}.Length)")
    body=body.replace("foreach \x60XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', FriendUnit)",
                      "for FriendUnit in Roster")
    body=body.replace("local array<int> AbilityIDs, SourceIDs, Status;",
                      "local array<int> AbilityIDs; local array<int> SourceIDs; local array<int> Status;")
    body=body.replace("local PoisonEnvelope Envelope;", "")
    body=body.replace("local OwnPosition Entry;", "")
    body=body.replace("Envelope.CasterMeters =","Envelope = MakeStruct(); Envelope.CasterMeters =")
    body=body.replace("Entry.UnitID =","Entry = MakeStruct(); Entry.UnitID =")
    # Python needs the explicit default of the UC local int.
    body=body.replace("local int FirstIndex, SecondIndex, Count;","Count = 0;")

    def concat(match):
        """Preserve the actual diagnostic strings and field order."""
        parts=re.split(r"\s*([@$])\s*",match[2])
        result="str("+parts[0]+")"
        for op,part in zip(parts[1::2],parts[2::2]):
            result+=(' + " " + ' if op=="@" else " + ")+"str("+part+")"
        return match[1]+result+";"
    body=re.sub(r"((?:Reason|PreContactEvidence|BestMissionContactEvidence)\s*=\s*)([^;]*[@$][^;]*);",
                concat,body)
    body=re.sub(r"bPreContactChoice = Poison.ComparePreparation\((.*?)\);",
                r"bPreContactChoice, PreContactComparedScore, PreContactReason = Poison.ComparePreparation(\1);",
                body,flags=re.S)
    return previous.compile_fragment(name,args,body,env)


class PreContactPoisonTests(unittest.TestCase):
    """Tests of every helper and the existing actual controller decision gates."""

    def setUp(self):
        """Use #145's real reader and eight hostiles in the shared contact fixture."""
        self.facts=facts.PoisonFieldTests()
        self.facts.setUp()
        self.reader=self.facts.fixture
        self.facts.install(101,facts.loaded("RenamedPersistentField"))
        self.enemy=self.reader.enemy
        self.opener=self.reader.own
        self.preparer=UnitFixture(12,"OtherSoldier")
        self.reader.history.objects[12]=self.preparer
        self.roster=[self.opener,self.preparer,self.enemy,self.reader.other]
        self.enemy.TileLocation=Tile(640)
        self.reader.other.TileLocation=Tile(12000)
        for n in range(6):
            other=UnitFixture(30+n,"UnknownHostile",2,"Alien")
            other.TileLocation=Tile(14000+1000*n)
            other.Abilities=UCArray()
            other.InventoryItems=UCArray()
            self.reader.history.objects[other.ObjectID]=other
            self.reader.allowed.append(other.ObjectID)
            self.roster.append(other)
        self.opener.TileLocation=Tile(0)
        self.preparer.TileLocation=Tile(96)
        for unit in self.roster:
            self.prepare_unit(unit)
        self.history=self.reader.history
        self.history.GetGameStateForObjectID.side_effect=lambda oid,return_type="reference",history_index=None: \
            self.history.lookup(oid,return_type,self.history.index if history_index is None else history_index)
        self.route=previous.RoutineContactBudgetTests()
        self.route.setUp()
        self.route.fixture.detectors={u.ObjectID:u for u in self.roster if u.GetTeam()=="Alien"}
        self.refs=UCArray([NS(ObjectID=oid) for oid in self.route.fixture.detectors])
        self.route.fixture.refs=self.refs
        self.world=NS(GetPositionFromTileCoordinates=lambda tile:Vector(float(tile),0,tile.Z*96),
                      IsTileOutOfRange=lambda _:False)
        self.legal_move=True
        self.urgent=False
        self.poison_escape=False
        self.read_fields=Mock(side_effect=self.facts.uc["ReadUnitPoisonFields"])
        self.env=dict(Facts=self.facts.uc,WorldUnitsToMeters=1/64,
                      XCOMHISTORY=self.history,XWORLD=self.world,Roster=self.roster,
                      XComGameState_Unit=lambda x:x,XGUnit=lambda x:x,
                      Stats=NS(ReadUnitPoisonFields=self.read_fields),
                      Combat=NS(IsReclaimableControlledSquadmate=lambda *_:False),
                      Mission=NS(HasLegalMove=lambda _:self.legal_move,
                          HasActiveMissionDeadline=lambda:self.urgent,
                          HasBleedingSquadmate=lambda _:False,ShouldEvacuate=lambda _:False),
                      Hazard=NS(NeedsPoisonEscape=lambda _:self.poison_escape),
                      eTeam_XCom="XCom",InStr=lambda s,part:s.find(part),
                      Min=min,FMin=min,Square=lambda x:x*x,VSizeSq=lambda v:v.squared(),
                      MakeStruct=NS)
        self.helpers={}
        self.bind("NotePreparationTrace","Trace,Rank,UnitID,Stage,Score=0")
        self.bind("NotePreparationBudget","Trace,UnitID,ContactStatus,ContactReason")
        self.bind("DescribePreparationTrace","Trace")
        self.bind("IsContactOpeningEvidence","Evidence")
        self.bind("IsClearPreparationEvidence","Evidence,FirstBlue,EmergencyRoute")
        self.bind("MayPrepare","bAlreadyPrepared,bCombatThreats,bPatrolActive,bUrgent,bSnapshotComplete,MovePlanner,Evidence")
        self.bind("HasPersistentPoisonRow","Values,Status,Start,SourceID")
        self.bind("CanSharePoisonMidpoint","FirstMeters,SecondMeters,CasterMeters,bSameLevel,RadiusMeters,ThrowMeters")
        self.bind("ScorePreparation","CurrentPairs,OpeningPairs,PreparedPairs,OrdinaryScore,OpeningScore")
        self.bind("CollectPoisonEnvelopes","Observer,HistoryIndex,Enemies,Envelopes")
        self.bind("CollectOwnPositions","Observer,Positions")
        self.bind("CountPotentialPairs","Positions,Envelopes,MovingID,Destination")
        self.bind("ComparePreparation","Opener,OpeningPath,OpeningScore,Preparer,PreparationPath,OrdinaryScore,Enemies,HistoryIndex,Score,Reason",
                  (("return false;","return (false,Score,Reason);"),
                   ("return true;","return (true,Score,Reason);")))
        self.opening=UCArray([Tile(x) for x in (0,96,192,288,384,480)])
        self.preparation=UCArray([Tile(x) for x in (96,0,-96,-192,-288,-384,-480,-576)])
        self.caution="status=1 reason=revealed_native_geometry_los tile_allowance_left=32"
        self.clear="status=0 reason=clear_current_snapshot_only tile_allowance_left=32"

    @staticmethod
    def prepare_unit(unit):
        """Supply only current own AP/geometry and native metadata fixture APIs."""
        unit.UnitSize=1
        unit.GetMyTemplate.return_value.bCanTakeCover=False
        unit.IsFriendlyUnit=lambda other:unit.GetTeam()==other.GetTeam()
        unit.IsConcealed=lambda:False
        unit.UnitBreaksConcealment=lambda _:True
        unit.GetConcealmentDetectionDistance=lambda _:300
        unit.DoesUnitBreaksConcealmentIgnoringDistance=lambda:False
        unit.GetVisibilityRadius=lambda:300
        unit.NumActionPoints=lambda kind=None:2
        unit.NumActionPointsForMoving=lambda:2
        unit.IsAbleToAct=lambda:True
        unit.GetVisualizer=lambda:NS(GetMobility=lambda:10,
            m_kReachableTilesCache=NS(GetPathCostToTile=lambda tile:abs(tile-unit.TileLocation)/96))

    def bind(self,name,args,replacements=()):
        """Bind real code, sharing the previously compiled helper dependencies."""
        body=function_body(SOURCE.read_text(encoding="utf-8-sig"),name)
        for old,new in replacements:
            self.assertIn(old,body)
            body=body.replace(old,new)
        self.helpers[name]=compile_actual(name,args,body,dict(self.env,**self.helpers))
        return self.helpers[name]

    def compare(self,score=33,opening_score=41,preparation=None,history_index=None):
        """Execute all actual comparison helpers and return the scalar result/evidence."""
        return self.helpers["ComparePreparation"](self.opener,self.opening,opening_score,
            self.preparer,self.preparation if preparation is None else preparation,score,self.refs,
            self.history.index if history_index is None else history_index,0,"")

    def test_exact_contact_and_scope(self):
        """Only actual Caution opener and existing first-blue Clear qualify."""
        opening=self.helpers["IsContactOpeningEvidence"]
        clear=self.helpers["IsClearPreparationEvidence"]
        scope=self.helpers["MayPrepare"]
        self.assertTrue(opening(self.caution))
        self.assertTrue(opening("status=1 reason=moving_soldier_detection pairs_left=1"))
        for evidence in ("",self.clear,"status=-1 reason=decision_budget pairs_left=1",
                         "status=1 reason=destructive_traversal pairs_left=1",
                         "status=1 reason=revealed_native_geometry_los_fake pairs_left=1"):
            self.assertFalse(opening(evidence))
        self.assertTrue(clear(self.clear,1,0))
        for args in ((self.caution,1,0),(self.clear,0,0),(self.clear,1,1)):
            self.assertFalse(clear(*args))
        self.assertTrue(scope(False,False,False,False,True,"mission",self.caution))
        for args in ((True,False,False,False,True),(False,True,False,False,True),
                     (False,False,True,False,True),(False,False,False,True,True),
                     (False,False,False,False,False)):
            self.assertFalse(scope(*args,"mission",self.caution))
        self.assertFalse(scope(False,False,False,False,True,"contact_search",self.caution))

    def test_installed_row_contract_uses_known_values_and_source(self):
        """Read actual equipped ability; names do not supply a field or its range."""
        ok,rows=self.facts.read()
        self.assertTrue(ok)
        _,values,status=rows[0]
        qualify=self.helpers["HasPersistentPoisonRow"]
        self.assertTrue(qualify(UCArray(values),UCArray(status),0,201))
        for name in ("PoisonSource","PoisonWorldEffect","PoisonCylinder","PoisonGroundOnly",
                     "PoisonThrowMeters","PoisonRadiusMeters","PoisonHeightMeters","PoisonFieldTurns"):
            i=self.facts.uc[name]
            bad=UCArray(status)
            bad[i]=0
            self.assertFalse(qualify(UCArray(values),bad,0,201),name)
            if name!="PoisonSource":
                bad_values=UCArray(values)
                bad_values[i]=0
                self.assertFalse(qualify(bad_values,UCArray(status),0,201),name)
        self.assertFalse(qualify(UCArray(values),UCArray(status),0,0))
        self.assertFalse(qualify(UCArray(values),UCArray(status[:-1]),0,201))
        self.assertFalse(qualify(UCArray(values),UCArray(status),1,201))
        self.assertFalse(qualify(UCArray(values),UCArray(status),-1,201))
        values[3]=float("nan")
        self.assertFalse(qualify(UCArray(values),UCArray(status),0,201))

    def test_midpoint_metric_and_pair_deduplication(self):
        """A pair on one level, within diameter and nominal throw; duplicate fields count once."""
        inside=self.helpers["CanSharePoisonMidpoint"]
        self.assertTrue(inside(Vector(0),Vector(8),Vector(22),True,4,18))
        self.assertFalse(inside(Vector(0),Vector(8.01),Vector(22),True,4,18))
        self.assertFalse(inside(Vector(0),Vector(8),Vector(22.01),True,4,18))
        self.assertFalse(inside(Vector(0),Vector(1),Vector(0),False,4,18))
        self.assertFalse(inside(Vector(0),Vector(1),Vector(0),True,0,18))
        self.assertFalse(inside(Vector(0),Vector(1),Vector(0),True,4,0))
        envs=UCArray()
        self.assertTrue(self.helpers["CollectPoisonEnvelopes"](self.opener,self.history.index,self.refs,envs))
        self.assertEqual(1,len(envs))
        self.assertEqual((18,4,Vector(10)),(envs[0].ThrowMeters,envs[0].RadiusMeters,envs[0].CasterMeters))
        positions=UCArray()
        self.assertTrue(self.helpers["CollectOwnPositions"](self.opener,positions))
        self.assertEqual([11,12],[p.UnitID for p in positions])
        count=self.helpers["CountPotentialPairs"]
        self.assertEqual(1,count(positions,UCArray(envs*2),0,Tile(0)))
        self.assertEqual(1,count(positions,envs,11,Tile(480)))
        self.assertEqual(0,count(positions,envs,12,Tile(-576)))
        self.assertEqual([0,96],[p.Tile for p in positions])

    def test_bounded_roster_and_installed_snapshot(self):
        """Oversized roster or invalid source cannot certify an alternative."""
        collect=self.helpers["CollectPoisonEnvelopes"]
        envs=UCArray()
        self.assertFalse(collect(self.opener,self.history.index,UCArray(self.refs*3),envs))
        self.assertEqual(0,self.read_fields.call_count)
        self.assertFalse(collect(self.opener,self.history.index+1,self.refs,envs))
        self.assertEqual(0,self.read_fields.call_count)
        self.facts.item.OwnerStateObject.ObjectID=999
        self.assertFalse(collect(self.opener,self.history.index,self.refs,envs))
        self.assertEqual([],envs)
        self.facts.item.OwnerStateObject.ObjectID=21
        self.assertTrue(collect(self.opener,self.history.index,self.refs,envs))
        self.assertEqual(1,len(envs))
        positions=UCArray()
        self.preparer.UnitSize=2
        self.assertFalse(self.helpers["CollectOwnPositions"](self.opener,positions))
        self.preparer.UnitSize=1
        for n in range(11):
            unit=UnitFixture(1000+n,"Own")
            unit.TileLocation=Tile(0)
            self.prepare_unit(unit)
            self.roster.append(unit)
        self.assertFalse(self.helpers["CollectOwnPositions"](self.opener,positions))

    def test_score_requires_reduction_and_competition(self):
        """A modest bounded bonus cannot bypass existing native value or a tie."""
        score=self.helpers["ScorePreparation"]
        self.assertEqual(46,score(1,1,0,33,41))
        self.assertEqual(55,score(4,3,0,33,41))
        for args in ((1,1,1,33,41),(0,1,0,33,41),(1,0,0,33,41),
                     (1,1,-1,33,41),(1,1,0,2,41),(1,1,0,33,46),
                     (1,1,0,33,200)):
            self.assertEqual(-10000,score(*args))

    def test_compare_actual_reader_and_current_native_blue(self):
        """Exercise actual full comparison and preserve the ordinary opener on failure."""
        ok,score,reason=self.compare()
        self.assertTrue(ok)
        self.assertEqual(46,score)
        self.assertIn("pairs_current=1 pairs_opening=1 pairs_prepared=0 envelopes=1",reason)
        self.assertEqual(0,self.opener.TileLocation)
        self.assertEqual(96,self.preparer.TileLocation)
        self.facts.weapon.iRadius=5
        self.assertFalse(self.compare()[0]) # 9m separation still inside changed 10m diameter
        self.facts.weapon.iRadius=4
        self.facts.weapon.iRange=2
        self.assertFalse(self.compare()[0]) # current pair outside nominal throw
        self.facts.weapon.iRange=12
        self.facts.uc["PoisonFieldDuration"]=0
        self.assertIn("no_confirmed_persistent_poison",self.compare()[2])
        self.facts.uc["PoisonFieldDuration"]=2
        self.assertFalse(self.compare(opening_score=80)[0])
        self.assertFalse(self.compare(history_index=self.history.index+1)[0])
        self.assertFalse(self.compare(preparation=UCArray([Tile(0),Tile(-576)]))[0])
        self.preparer.NumActionPoints=lambda kind=None:1
        self.assertEqual("native_blue_unavailable",self.compare()[2])
        self.preparer.NumActionPoints=lambda kind=None:2
        self.preparer.NumActionPointsForMoving=lambda:1
        self.assertFalse(self.compare()[0])
        self.preparer.NumActionPointsForMoving=lambda:2
        self.legal_move=False
        self.assertFalse(self.compare()[0])
        self.legal_move=True
        self.poison_escape=True
        self.assertFalse(self.compare()[0])
        self.poison_escape=False
        self.preparer.GetVisualizer=lambda:NS(GetMobility=lambda:5,
            m_kReachableTilesCache=NS(GetPathCostToTile=lambda _:7))
        self.assertFalse(self.compare()[0])

    def proposals(self):
        """Run real prefix/local route gates and contact assessor on the same positions."""
        remaining=[1024,128,512]
        records=[]
        proposals=[]
        for unit,prefix,candidates,gain,cohesion in (
            (self.opener,self.opening[:-1],[self.opening],45,0),
            (self.preparer,self.preparation,[],12,8)):
            evidence,deferred=[],[]
            found,path,score,routine,ticket=self.route.choose_route(
                unit,prefix,candidates,remaining,records,local_gain=gain,
                cohesion_gain=cohesion,evidence=evidence,deferred=deferred)
            proposals.append(NS(unit=unit,found=found,path=path,score=score,routine=routine,ticket=ticket,
                evidence=evidence[0],deferred=deferred[0],deferred_score=deferred[1],
                deferred_evidence=evidence[1]))
        self.assertEqual((True,41,0),(proposals[0].found,proposals[0].score,proposals[0].ticket))
        self.assertEqual((True,33,1),(proposals[1].found,proposals[1].score,proposals[1].ticket))
        self.assertTrue(self.helpers["IsContactOpeningEvidence"](proposals[0].evidence))
        self.assertTrue(self.helpers["IsClearPreparationEvidence"](proposals[1].evidence,1,0))
        return proposals,remaining,records

    def controller(self,proposals,visited=(),already=False,ready=False,patrol=False,threats=False,
                   trace_enabled=True,endpoint_reads=None,reject_final=False):
        """Execute the actual retention, ordinary comparison, final prep and accept guard."""
        source=previous.CONTROLLER.read_text(encoding="utf-8-sig")
        make=function_body(source,"MakeDecision")
        start=make.index('if (bCandidateMove && MissionMovePlanner == "mission"')
        end=make.index('if (MissionMoveOutcome != "selected"',start)
        ordinary=make[start:end]
        merge_start=make.index("if (!bPreContactPoisonPrepared && !bCombatThreats && !bPatrolActive)")
        merge=make[merge_start:make.index("RemainingContactTiles -=",merge_start)]
        start=make.index('if (bHavePlan && bMove && BestUnit != none && BestMovePlanner == "mission"')
        end=make.index('bRoutineOverwatchContext = IsRoutineOverwatchContext(',start)
        compare=make[start:end]
        accept=make[make.index("if (bMove && bPreContactChoice)"):
                    make.index("if (!bMove && bNativeStrikeOnly",make.index("if (bMove && bPreContactChoice)"))]
        can_use=previous.compile_fragment("CanUseMove",
            "UnitState,Path,bEmergencyRevisit=False,bVerifiedReposition=False,ScanReason=''",
            function_body(source,"CanUseMove"),
            dict(VisitedPositions=UCArray([NS(UnitID=i,Tile=t,bLeftWhileConcealed=False)
                                           for i,t in visited]),
                 IsPostRevealShotReturn=load_uc_function(previous.CONTROLLER,"IsPostRevealShotReturn")))
        endpoint_counts={}
        def endpoint_gate(unit,path,*args):
            """Record calls to the existing native/controller endpoint gate."""
            key=unit.ObjectID
            endpoint_counts[key]=endpoint_counts.get(key,0)+1
            if endpoint_reads is not None:
                endpoint_reads.append((key,path[-1]))
            # Preparation candidate may pass retention, yet fail the final recheck.
            if reject_final and key==self.preparer.ObjectID and endpoint_counts[key]==2:
                return False
            return can_use(unit,path,*args)
        trace=previous.compile_fragment("TraceCandidateMove","UnitState,Path,Score",
            function_body(source,"TraceCandidateMove"),dict(MissionRecorder=None,RecordCandidateScores=False))
        body=(
            "BestScore = 2; BestUnit = none; BestPath = UCArray(); BestLocations = UCArray();"
            'BestMovePlanner = ""; BestMissionContactEvidence = ""; bHavePlan = false; bMove = false;'
            "bSelectedFirstBlue = false; bContactSearch = false; PreContactUnit = none; PreContactScore = 0;"
            'PreContactPath = UCArray(); PreContactEvidence = ""; PreContactReason = ""; PreContactComparedScore = 0;'
            'PreContactGoal = 0; bPreContactChoice = false; MissionMovePlanner = "mission";'
            "iCandidateEmergencyRoute = 0; CandidateRouteGoal = 0;"
            "for Proposal in Proposals {UnitState = Proposal.unit; bCandidateMove = Proposal.found;"
            "CandidatePath = Proposal.path; Score = Proposal.score; iCandidateRoutine = Proposal.routine;"
            "iCandidateFirstBlue = Proposal.ticket; CandidateContactEvidence = Proposal.evidence;"
            "DeferredBudgetPrefix = Proposal.deferred; DeferredBudgetScore = Proposal.deferred_score;"
            "DeferredContactEvidence = Proposal.deferred_evidence;"
            "UnitPreparationTrace = ReadTrace(Proposal);"+merge+ordinary+"}"+compare
            +"if (Accepted) {"+accept+"} return (BestUnit,BestPath,BestScore,bSelectedFirstBlue,BestMissionContactEvidence,bPreContactPoisonPrepared);")
        helper=dict(self.helpers)
        if not trace_enabled:
            helper.update(NotePreparationTrace=lambda *_:None,DescribePreparationTrace=lambda *_:"")
        env=dict(self.env,Poison=NS(**helper),TraceCandidateMove=trace,CanUseMove=endpoint_gate,
                 SquadPreparationTrace=previous.preparation_trace(),
                 ReadTrace=lambda proposal:getattr(proposal,"prep_trace",previous.preparation_trace()),
                 PatrolAmbushPlanner=NS(HasActiveStaging=lambda:patrol),bSquadUrgentHealAvailable=False,
                 bContactSnapshotComplete=True,ContactSnapshotUnits=self.refs,FocusHistoryIndex=self.history.index)
        run=compile_actual("Controller","Proposals,bPreContactPoisonPrepared,bAnyReadyObjective,bPatrolActive,bCombatThreats,Accepted",body,env)
        accepted=run(proposals,already,ready,patrol,threats,True)
        endpoint_counts.clear()
        env["SquadPreparationTrace"].__dict__.update(previous.preparation_trace().__dict__)
        rejected=run(proposals,already,ready,patrol,threats,False)
        return accepted,rejected

    def test_e2e_actual_contact_routes_and_native_endpoint_gate(self):
        """Before contact: ordinary opener wins without the pair benefit; clear preparation wins with it."""
        proposals,remaining,records=self.proposals()
        self.assertEqual(3,len(records))
        self.assertEqual([1,1,0],[r[1] for r in records])
        self.assertEqual([4,4,7],[r[5] for r in records])
        self.assertEqual([25,25,56],[r[2] for r in records])
        self.assertEqual([918,113,506],remaining)
        snapshot=remaining[:]
        accepted,rejected=self.controller(proposals)
        self.assertEqual((12,-576,46,False),(accepted[0].ObjectID,accepted[1][-1],accepted[2],accepted[3]))
        self.assertIn("status=0 reason=clear_current_snapshot_only",accepted[4])
        self.assertIn("aoe_preparation=prepared pairs_current=1 pairs_opening=1 pairs_prepared=0",accepted[4])
        self.assertTrue(accepted[-1])
        self.assertFalse(rejected[-1])
        self.assertEqual(snapshot,remaining)
        self.assertEqual(3,len(records)) # no additional contact assessment
        for kwargs in (dict(visited=[(12,-576)]),dict(already=True),dict(ready=True),
                       dict(patrol=True),dict(threats=True)):
            with self.subTest(kwargs=kwargs):
                baseline,_=self.controller(proposals,**kwargs)
                self.assertEqual((11,480,41),(baseline[0].ObjectID,baseline[1][-1],baseline[2]))
                self.assertIn("status=1 reason=revealed_native_geometry_los",baseline[4])
                self.assertIn("aoe_preparation=",baseline[4])
        self.urgent=True
        baseline,_=self.controller(proposals)
        self.assertEqual(11,baseline[0].ObjectID)
        self.assertIn("context_not_qualified",baseline[4])
        self.urgent=False
        self.facts.weapon.iRadius=5
        baseline,_=self.controller(proposals)
        self.assertEqual(11,baseline[0].ObjectID)
        self.assertIn("no_competitive_reduction",baseline[4])

    def test_dispatch_and_reset_contract(self):
        """Evidence follows the actual chosen route; limit only after native acceptance."""
        source=previous.CONTROLLER.read_text(encoding="utf-8-sig")
        make=function_body(source,"MakeDecision")
        self.assertLess(make.index("BestMissionContactEvidence = PreContactEvidence;"),
                        make.index("BuildDispatchedMissionContact(BestUnit, BestPath"))
        self.assertLess(make.index("if (!bSuccess)"),make.index("if (bMove && bPreContactChoice)"))
        self.assertEqual(1,make.count("ComparePreparation("))
        self.assertEqual(1,make.count("class'APX_MissionPlanner'.static.ChooseMove("))
        self.assertIn("DispatchedContactEvidence);",make)
        self.assertGreaterEqual(make.count("bPreContactPoisonPrepared = false;"),2)
        self.assertIn("bPreContactPoisonPrepared = false;",function_body(source,"StopAutoplay"))
        helper=SOURCE.read_text(encoding="utf-8-sig")
        for forbidden in ("GetAllPathableTiles(","BuildPathToTile(","AssessRoute(","GetCurrentStat(",
                          "GetAmmo", "GetCooldown", "IsEngaged", "HasAbsoluteKnowledge"):
            self.assertNotIn(forbidden,helper)


if __name__=="__main__":
    unittest.main()
