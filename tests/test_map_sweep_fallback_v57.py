"""#153: native mission qualification and one bounded alternative after marker failure.

The test connects real FindGoal tail, original local selection, fallback helpers,
contact assessor, blue exposure/cover gates and the controller's stop/endpoint
gates. Native path geometry, positions, cache, visibility and risk are explicit
fixtures. It is not a replay of the user's Trainyard or the WOTC engine.
"""
from math import hypot
from types import SimpleNamespace as NS
from unittest.mock import Mock
import re
import unittest

import test_routine_contact_budget_v55 as previous
import test_no_plan_move_scan_v54 as no_plan
from test_live_unit_stats import UCArray
from test_ready_explosion_melee import Tile as Tile3D
from test_ui_gating import function_body
from uc_math import load_uc_function


class Tile(int):
    """One-dimensional native tile fixture with the diagnostic coordinate fields."""

    @property
    def X(self):
        """Return the synthetic X coordinate."""
        return int(self)

    @property
    def Y(self):
        """The fixture is on one row."""
        return 0

    @property
    def Z(self):
        """The fixture is on one elevation."""
        return 0


def objective(name="Sweep", tactical=True, strategy=True, completed=False):
    """A native mission objective fixture; do not infer completion from enemies."""
    return NS(ObjectiveName=name,bIsTacticalObjective=tactical,
              bIsStrategyObjective=strategy,bCompleted=completed)


def battle(*objectives, aborted=False):
    """Mission state with a generic marker, separate from the actual objective list."""
    return NS(bMissionAborted=aborted,
              MapData=NS(ObjectiveLocation=Tile(-1200),
                         ActiveMission=NS(MissionObjectives=UCArray(objectives))))


def short_trace():
    """Supply a fresh local SweepShortTrace for one soldier's search."""
    return NS(Tiles=UCArray(),CostLimit=0,Probes=0,Outcome="",EndpointSummary="",
              Steps=previous.RouteCandidateArray(),StepOutcome="",Origin=None,
              UnsafeEnds=0,UnsafePaths=0,Ranked=0,bIncomplete=False)


def endpoint_counts():
    """Model the zero-initialized, per-call SweepEndpointCounts value."""
    return NS(Repeated=0, Origin=0, LowProgress=0, Blocked=0, Unreachable=0,
              UnknownTile=0, Unsupported=0, Separated=0, Hazard=0, Explosion=0,
              Delayed=0, ConfirmedDelay=0, BadCost=0, Exposed=0, LowGain=0, ShortEnds="")


def compile_actual(source, name, args, env, replacements=()):
    """Translate only explicit source fragments and the UC out-parameter boundary."""
    body=function_body(source,name)
    for old,new in replacements:
        if old not in body:
            raise AssertionError(name+": missing fragment "+old)
        body=body.replace(old,new)
    return compile_diagnostic_body(name,args,body,env)


def compile_diagnostic_body(name,args,body,env):
    """Adapt the real string concatenations in the recovery methods."""
    # The existing adapter handles $/@ in common diagnostic fields. Extend
    # only these output variables for the recovery methods.
    def concat(match):
        """Preserve the actual diagnostic field order."""
        parts=re.split(r"\s*([@$])\s*",match[2])
        result="str("+parts[0]+")"
        for op,part in zip(parts[1::2],parts[2::2]):
            result+=(' + " " + ' if op=="@" else " + ")+"str("+part+")"
        return match[1]+result+";"
    body=re.sub(r"((?:Reason|Evidence|QueryDiagnostic|Trial\.Query)\s*=\s*)([^;]*[@$][^;]*);",concat,body)
    return previous.compile_fragment(name,args,body,env)


class MapSweepRecoveryTests(unittest.TestCase):
    """Exercise all new helpers and the existing actual decision gates."""

    def setUp(self):
        """Create a common controlled native snapshot and compile production bodies."""
        self.route=previous.RoutineContactBudgetTests()
        self.route.setUp()
        self.source=previous.MISSION.read_text(encoding="utf-8-sig")
        self.state=battle(objective())
        self.unit=self.route.fixture.soldier(99)
        self.unit.TileLocation=Tile(0)
        self.unit.IsConcealed=lambda:False
        self.history=self.route.fixture.history
        self.history.GetSingleGameStateObjectForClass=lambda cls,*_:self.state if cls=="battle" else NS()
        self.enemies=self.route.fixture.refs
        for enemy in self.route.fixture.detectors.values():
            enemy.TileLocation=Tile(enemy.TileLocation)
            enemy.GetMyTemplateName=lambda:"Alien"
            enemy.controlled=False
            enemy.DoesUnitBreaksConcealmentIgnoringDistance=lambda:False
        self.route.fixture.detectors[1].TileLocation=Tile(1100)
        self.mobility=5
        self.hazard_tiles=set()
        self.unknown_tiles=set()
        self.unsupported_tiles=set()
        self.support={}
        self.risk={}
        self.cover={}
        self.concealment_risk=False
        self.native_rejected=False
        self.forced_path=None
        self.local_tiles=[]
        self.local_hazards=None
        self.reachability=Mock(side_effect=lambda tile:0<self.cost(tile)<=self.mobility)
        self.cost_read=Mock(side_effect=self.cost)
        self.native_build=Mock(side_effect=self.build_blue)
        self.solver=Mock(side_effect=self.build_long)
        self.cache=NS(IsTileReachable=self.reachability,GetPathCostToTile=self.cost_read,
                      BuildPathToTile=self.native_build,
                      GetAllPathableTiles=Mock(side_effect=AssertionError("second full scan")))
        self.visualizer=NS(m_kReachableTilesCache=self.cache,GetMobility=lambda:self.mobility)
        self.cover_read=Mock(side_effect=lambda _,tile,*__:self.cover.get(tile,0))
        self.exposure_read=Mock(side_effect=lambda _,tile,*__:self.risk.get(tile,0))
        self.combat=NS(IsReclaimableControlledSquadmate=lambda _,enemy:enemy.controlled)
        self.fullintel=NS(CanPlanAtTile=lambda _,tile:tile not in self.unknown_tiles)
        self.env=dict(Min=min,Max=max,FMin=min,FMax=max,TileDistance=self.distance,
                      XCOMHISTORY=self.history,XWORLD=self.route.fixture.world,
                      XComGameState_Unit=lambda x:x,XComGameState_BattleData=lambda x:x,
                      Combat=self.combat,FullIntel=self.fullintel,
                      PathSolver=NS(BuildPath=self.solver),
                      IsKnownCombatTile=lambda tile:tile not in self.unknown_tiles,
                      IsSupportedCombatDestination=lambda _,tile:tile not in self.unsupported_tiles,
                      IsSupportedAdvanceDestination=load_uc_function(previous.MISSION,"IsSupportedAdvanceDestination"),
                      IsSupportedAdvanceStep=load_uc_function(previous.MISSION,"IsSupportedAdvanceStep"),
                      NearestSupportDistance=lambda _,tile:self.support.get(tile,4),
                      RoutineEndpointBlocked=self.route.endpoint_blocked,
                      Hazard=NS(HasBlockingHazard=lambda _,tile:tile in self.hazard_tiles),
                      ExposureRisk=self.exposure_read,
                      SquadPositionScore=lambda *_:0,
                      IsRoutineBlueExposureAllowed=load_uc_function(previous.MISSION,"IsRoutineBlueExposureAllowed"),
                      Cover=NS(RiskAtTile=self.cover_read, IsInReadyExplosionBounds=self.route.ready_explosion_at),
                      default=NS(MinimumPositionGain=4),
                      MakeGoal=lambda:NS(bFound=False,bCombat=False,Value=0,Tile=0))
        self.compile_helpers()
        self.no_plan=no_plan.NoPlanMoveScanTests()
        self.no_plan.setUp()

    @staticmethod
    def distance(first,second):
        """Synthetic tile distances, consistent with the assessor's world coordinates."""
        return abs(first-second)/100.0

    @staticmethod
    def cost(tile):
        """Native cache fixture: cost from the occupied start tile."""
        return abs(tile)/100.0

    def build_long(self,unit,start,goal,path,limit):
        """Native A* double: blocked marker, a valid path to the selected enemy."""
        if goal==self.state.MapData.ObjectiveLocation or self.native_rejected:
            return False
        sign=1 if goal>=start else -1
        path[:]=[Tile(start+sign*100*i) for i in range(int(abs(goal-start)/100)+1)]
        return True

    def build_blue(self,destination,path):
        """Native reachable-cache double, optionally returning a mismatched/unsafe path."""
        if self.native_rejected:
            return False
        if self.forced_path is not None:
            path[:]=self.forced_path
        else:
            sign=1 if destination>=0 else -1
            path[:]=[Tile(sign*100*i) for i in range(int(abs(destination)/100)+1)]
        return True

    def compile_helpers(self):
        """Bind actual native qualification, selection, path and safety helpers."""
        source=self.source
        self.qualify=compile_actual(source,"HasSolePendingSweep","BattleData",{})
        self.scope=compile_actual(source,"CanTryMapSweepFallback",
            "GoalSource,bPriority,bSingleBlue,PathLength,DeferredLength",{})
        self.consider=compile_actual(source,"ConsiderGoal",
            "UnitState,CandidateTile,Priority,bCombat,Goal",self.env)
        self.select=compile_actual(source,"SelectMapSweepFallbackGoal",
            "UnitState,Enemies,Destination,ExcludedSweepGoal=UCArray(),RequiredGoal=UCArray()",
            dict(self.env,ConsiderGoal=self.consider),
            (("class'APX_CombatPlanner'.static.","Combat."),
             ("local MissionGoal AlternativeGoal;","AlternativeGoal = MakeGoal();"),
             ("return false;","return (false,Destination);"),
             ("return true;","return (true,Destination);")))
        self.build=compile_actual(source,"BuildMapSweepFallbackPath",
            "UnitState,UnitVisualizer,GoalTile,BlockedEndpoints,StartSupport,Path,Reason,QueryDiagnostic=\"\",ReadyExplosionBounds=UCArray()",self.env,
            (("Path.Length = 0;\n    QueryDiagnostic =","Path.Length = 0; bFound = false;\n    QueryDiagnostic ="),
             ("for (Index = 1; Index < Min(64, FullPath.Length); ++Index)",
              "for Index in range(1,Min(64,FullPath.Length))"),
             ("for (Index = 1; Index < Path.Length; ++Index)","for Index in range(1,Path.Length)"),
             ("return false;","return (false,Reason,QueryDiagnostic);"),
             ("return true;","return (true,Reason,QueryDiagnostic);")))
        self.position=compile_actual(source,"PositionScore",
            "UnitState,Tile,GoalTile,bCombatGoal,VisibleEnemies,MeleeThreatReaches,ThreatWeights,MeasuredRisk=-1",
            self.env)
        self.exposure=compile_actual(source,"BlueRouteExposureSafe",
            "UnitState,Path,VisibleEnemies,MeleeThreatReaches,ThreatWeights,StartRisk",self.env,
            (("for (Index = 1; Index < Path.Length; ++Index)","for Index in range(1,Path.Length)"),))
        self.explosive=compile_actual(source,"BlueRouteExplosiveSafe",
            "UnitState,Path,VisibleEnemies,RemainingTempoCoverChecks",self.env,
            (("for (Index = 1; Index < Path.Length; ++Index)","for Index in range(1,Path.Length)"),
             ("return false;","return (false,RemainingTempoCoverChecks);"),
             ("return true;","return (true,RemainingTempoCoverChecks);")))
        conceal_path=previous.MISSION.with_name("APX_ConcealmentPlanner.uc")
        self.conceal=compile_actual(conceal_path.read_text(encoding="utf-8-sig"),
            "InspectPathRisk","Soldier,Path,Reason,RemainingChecks",
            dict(ShouldInspectConcealmentPath=load_uc_function(conceal_path,"ShouldInspectConcealmentPath"),
                 RemainingConcealmentBudget=load_uc_function(conceal_path,"RemainingConcealmentBudget"),
                 PathRisksRevealing=lambda *_:(self.concealment_risk,"fixture_risk"),
                 Log=lambda:None),
            (("bRisk = PathRisksRevealing(Soldier, Path, Reason, RiskStep);",
              "bRisk, Reason = PathRisksRevealing(Soldier, Path, Reason);"),
             ("return false;","return (false,Reason,RemainingChecks);"),
             ("return true;","return (true,Reason,RemainingChecks);"),
             ("return bRisk;","return (bRisk,Reason,RemainingChecks);")))
        self.contact_records=[]
        def assess(*args):
            """Retain the actual contact assessment and consumed work."""
            result=self.route.assess(*args)
            self.contact_records.append(result)
            return result
        env=dict(self.env,HasSolePendingSweep=self.qualify,
                 SelectMapSweepFallbackGoal=self.select,BuildMapSweepFallbackPath=self.build,
                 PositionScore=self.position,BlueRouteExposureSafe=self.exposure,
                 BlueRouteExplosiveSafe=self.explosive,
                 Contact=NS(AssessRoute=assess,DescribeRouteContact=self.route.describe),
                 Concealment=NS(InspectPathRisk=self.conceal),
                 ScoreOrdinaryRouteCandidate=load_uc_function(previous.MISSION,"ScoreOrdinaryRouteCandidate"))
        body=function_body(source,"TryMapSweepFallback")
        for method,outputs,flag in (
            ("SelectMapSweepFallbackGoal","AlternativeGoal","bSelected"),
            ("BuildMapSweepFallbackPath","Reason, QueryDiagnostic","bBuilt"),
            ("BlueRouteExplosiveSafe","RemainingTempoCoverChecks","bCoverSafe")):
            body,count=re.subn(r"if \(!"+method+r"\((.*?)\)\)",
                lambda m:flag+", "+outputs+" = "+method+"("+m[1]+"); if (!"+flag+")",
                body,flags=re.S)
            self.assertEqual(1,count)
        body,count=re.subn(r"if \(class'APX_ConcealmentPlanner'\.static\.InspectPathRisk\((.*?)\)\)",
            r"bRisk, ConcealmentReason, RemainingConcealmentChecks = Concealment.InspectPathRisk(\1); if (bRisk)",
            body,flags=re.S)
        self.assertEqual(1,count)
        # Locals have UE zero/default initialization; arrays are adapted by
        # translate_body. Keep the output tuple identical on all exits.
        body=body.replace("Reason = \"sweep_context_unavailable\";",
            'AlternativeGoal = 0; ContactReason = ""; ConcealmentReason = ""; Reason = "sweep_context_unavailable";')
        outputs=",RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,RemainingTempoCoverChecks,RemainingConcealmentChecks,Path,Score,SelectedRouteGoal,Evidence,Reason,QueryDiagnostic"
        body=body.replace("return false;","return (false"+outputs+");")
        body=body.replace("return true;","return (true"+outputs+");")
        # Translate the actual body using the helper's diagnostic adapter.
        def concat(match):
            """Translate only the real Reason and Evidence concatenations."""
            parts=re.split(r"\s*([@$])\s*",match[2])
            value="str("+parts[0]+")"
            for op,part in zip(parts[1::2],parts[2::2]):
                value+=(' + " " + ' if op=="@" else " + ")+"str("+part+")"
            return match[1]+value+";"
        body=re.sub(r"((?:Reason|Evidence|QueryDiagnostic)\s*=\s*)([^;]*[@$][^;]*);",concat,body)
        self.recover=previous.compile_fragment("TryMapSweepFallback",
            "UnitState,UnitVisualizer,VisibleEnemies,MeleeThreatReaches,ThreatWeights,ContactUnits,ContactInteractives,BlockedEndpoints,bContactSnapshotComplete,ContactSnapshotReason,RouteTempo,CurrentTurn,RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,RemainingTempoCoverChecks,RemainingConcealmentChecks,Path,Score,SelectedRouteGoal,Evidence,Reason,QueryDiagnostic=\"\",ReadyExplosionBounds=UCArray(),AttemptedSweepGoal=UCArray(),ExcludedSweepGoal=UCArray(),ExplosionSnapshot=None",
            body.replace("class'XComGameState_BattleData'","'battle'"),env)

    def test_native_sweep_qualification_and_scope(self):
        """Only the sole incomplete required Sweep and first-blue marker failure qualify."""
        self.assertTrue(self.qualify(battle(objective())))
        for state in (None,battle(),battle(objective(completed=True)),
                      battle(objective(tactical=False)),battle(objective(strategy=False)),
                      battle(objective("Rescue")),battle(objective(),objective("Rescue",completed=True)),
                      battle(objective(),aborted=True)):
            self.assertFalse(self.qualify(state))
        self.assertTrue(self.scope("map_objective",True,True,0,0))
        for args in (("mission_object",True,True,0,0),("native_objective",True,True,0,0),
                     ("x4_map_marker_unverified",True,True,0,0),("map_objective",False,True,0,0),
                     ("map_objective",True,False,0,0),("map_objective",True,True,2,0),
                     ("map_objective",True,True,0,2)):
            self.assertFalse(self.scope(*args))

    def test_select_one_current_authorized_enemy(self):
        """Nearest authorized target; no live enemy actions or new roster scan."""
        self.assertEqual((True,1100),self.select(self.unit,self.enemies,0))
        self.assertEqual((True,12000),self.select(self.unit,self.enemies,0,UCArray([Tile(1100)])))
        self.assertEqual((False,0),self.select(self.unit,UCArray(self.enemies[:1]),0,UCArray([Tile(1100)])))
        nearest=self.route.fixture.detectors[1]
        nearest.controlled=True
        self.assertEqual((True,12000),self.select(self.unit,self.enemies,0))
        nearest.controlled=False
        nearest.IsAlive=lambda:False
        self.assertEqual((True,12000),self.select(self.unit,self.enemies,0))
        self.assertEqual((False,0),self.select(self.unit,UCArray(),0))
        self.assertEqual((False,0),self.select(self.unit,UCArray(self.enemies*9),0))

    def test_sweep_points_require_two_standard_and_two_movement_points(self):
        """One typed or missing point cannot fund the pre-stop approach."""
        self.bind_stop_planner()
        self.assertFalse(self.sweep_points(None))
        for standard,movement in ((2,2),(1,3),(3,1)):
            self.unit.NumActionPoints=lambda kind:standard if kind=="standard" else 0
            self.unit.NumActionPointsForMoving=lambda:movement
            self.assertEqual(min(standard,movement)>=2,self.sweep_points(self.unit))

    def test_partner_rank_checks_the_actual_eligible_tile_in_one_pass(self):
        """The required tile must survive every ordinary filter even if another goal wins."""
        self.bind_stop_planner()
        fixture=self.route.fixture
        first,shared=UCArray([Tile(1100)]),UCArray([Tile(12000)])
        enemy=fixture.detectors[2]
        rank=self.partner_rank
        self.assertEqual("shared_goal",rank(self.unit,self.enemies,first,shared))
        fixture.detectors[3].TileLocation=Tile(1150)
        for refs in (self.enemies,UCArray(reversed(self.enemies))):
            fixture.pair_reads=0
            self.assertEqual("shared_other",rank(self.unit,refs,first,shared))
            self.assertEqual(len(refs),fixture.pair_reads)
        for changes in (dict(IsAlive=lambda:False),dict(IsCivilian=lambda:True),
                        dict(IsIncapacitated=lambda:True),dict(GetMyTemplate=lambda:None),
                        dict(GetMyTemplate=lambda:NS(bIsCosmetic=True)),dict(bRemovedFromPlay=True),
                        dict(GetMyTemplateName=lambda:"HostileVIPCivilian"),dict(controlled=True)):
            fixture.detectors[2]=NS(**(vars(enemy)|changes))
            self.assertEqual("",rank(self.unit,self.enemies,first,shared),changes)
        fixture.detectors[2]=enemy
        for missing in (UCArray(),first,UCArray([Tile(11999)]),UCArray(shared*2)):
            self.assertEqual("",rank(self.unit,self.enemies,first,missing))
        self.assertEqual("",rank(self.unit,UCArray(self.enemies[2:]),first,shared))
        self.assertEqual("",rank(self.unit,self.enemies,UCArray(),shared))
        self.assertFalse(self.select(self.unit,self.enemies,0,first,UCArray(shared*2))[0])
        self.unknown_tiles.add(Tile(12000))
        self.assertEqual("",rank(self.unit,self.enemies,first,shared))
        self.solver.assert_not_called()

    def test_partner_height_and_visibility_mode(self):
        """Require the enemy at the exact elevation and obey both native visibility policies."""
        self.bind_stop_planner()
        self.consider.__globals__["TileDistance"]=compile_actual(self.source,"TileDistance","First,Second",
            dict(NS=NS,VSize=lambda v:hypot(v.X,v.Y,v.Z)),(("local vector Delta;","Delta = NS();"),))
        visible=set()
        settings=NS(EnableFullIntel=False)
        policy=(previous.CLASSES/"APX_FullIntel.uc").read_text()
        self.fullintel.CanPlanAtTile=compile_actual(policy,"CanPlanAtTile","UnitState,Tile",
            dict(default=settings,XWORLD=self.route.fixture.world,
                 Visibility=NS(CanSquadSeeLocation=lambda p,t:p==1 and t in visible)),
            (("class'X2TacticalVisibilityHelpers'.static.","Visibility."),))
        self.unit.ControllingPlayer=NS(ObjectID=1)
        self.unit.TileLocation=Tile3D(19,57,2)
        first,shared=Tile3D(20,18,1),Tile3D(17,17,2)
        higher=Tile3D(shared.X,shared.Y,shared.Z+1)
        for index,tile in enumerate((first,shared,higher),1):
            self.route.fixture.detectors[index].TileLocation=tile
        args=(self.unit,UCArray(self.enemies[:3]),UCArray([first]),UCArray([shared]))
        visible.update([first,higher])
        self.assertEqual("",self.partner_rank(*args))
        settings.EnableFullIntel=True
        self.assertEqual("shared_goal",self.partner_rank(*args))
        settings.EnableFullIntel=False
        visible.add(shared)
        self.assertEqual("shared_goal",self.partner_rank(*args))

    def test_native_blue_path_caps_and_actual_steps(self):
        """One A* and one cache path, checked end-to-end including support and identity."""
        path=UCArray()
        self.assertEqual((True,"sweep_blue_path_ready","sweep_goal_x=1000 sweep_goal_y=0 sweep_goal_z=0 sweep_query=valid_start sweep_path_length=11"),self.build(self.unit,self.visualizer,Tile(1000),
            UCArray(),4,path,""))
        self.assertEqual([0,100,200,300,400,500],path)
        self.solver.assert_called_once()
        self.native_build.assert_called_once()
        self.cache.GetAllPathableTiles.assert_not_called()
        for kind,expected in (("blocked","sweep_blue_path_ready"),("hazard","sweep_unsafe_step"),
                              ("support","sweep_unsafe_step"),("wrong_end","sweep_native_blue_path_rejected"),
                              ("wrong_start","sweep_native_blue_path_rejected"),
                              ("unknown","sweep_unsafe_step"),("no_reachable","sweep_no_progressing_blue_endpoint")):
            with self.subTest(kind=kind):
                self.setUp()
                blocked=UCArray([Tile(500)]) if kind=="blocked" else UCArray()
                if kind=="hazard": self.hazard_tiles.add(200)
                if kind=="support": self.support[200]=11
                if kind=="unknown": self.unknown_tiles.add(200)
                if kind=="wrong_end": self.forced_path=UCArray([0,100,400])
                if kind=="wrong_start": self.forced_path=UCArray([100,300,500])
                if kind=="no_reachable": self.mobility=0
                path=UCArray()
                ok,reason,query=self.build(self.unit,self.visualizer,Tile(1000),blocked,4,path,"")
                self.assertIn("sweep_query=valid_start",query)
                self.assertEqual((kind=="blocked",expected),(ok,reason))
                self.assertEqual([0,100,200,300,400] if kind=="blocked" else [],path)
                self.solver.assert_called_once()
                self.assertLessEqual(self.native_build.call_count,1)
        self.setUp()
        self.mobility=100
        self.assertEqual((True,"sweep_blue_path_ready","sweep_goal_x=10000 sweep_goal_y=0 sweep_goal_z=0 sweep_query=valid_start sweep_path_length=101"),self.build(self.unit,self.visualizer,Tile(10000),
            UCArray(),4,path,""))
        self.assertEqual(6300,path[-1])
        self.assertEqual(64,len(path))
        self.assertEqual(63,self.reachability.call_count)

    def recovery(self,remaining=(1024,128,512),cover=64,conceal=6,complete=True,visited=(),tempo=None):
        """Execute the actual recovery function and return all of its out parameters."""
        return self.recover(self.unit,self.visualizer,self.enemies,UCArray(),UCArray(),
            self.enemies,UCArray(),UCArray(visited),complete,"snapshot",tempo,1,
            *remaining,cover,conceal,UCArray(),0,Tile(-1200),"","")

    def test_recovery_rejects_missing_budget_and_unsafe_alternatives(self):
        """No Unknown/Caution/unsafe path or missing objective can become progress."""
        for case,reason in (
            ("mixed","sweep_not_sole_pending_objective"),
            ("no_enemy","sweep_no_authorized_enemy"),
            ("budget","sweep_inspection_budget"),
            ("incomplete","sweep_context_unavailable"),
            ("native","sweep_native_path_unavailable"),
            ("cost_changed","sweep_native_blue_cost_changed"),
            ("gain","sweep_gain_risk_rejected"),
            ("exposure","sweep_exposure_rejected"),
            ("contact","sweep_contact_rejected_1_revealed_native_geometry_los"),
            ("unknown","sweep_contact_rejected_-1_native_peek_unverified"),
            ("pair_budget","sweep_contact_rejected_-1_detector_pair_budget"),
            ("tile_budget","sweep_contact_rejected_-1_decision_budget"),
            ("cover","sweep_explosive_or_cover_budget"),
            ("cover_budget","sweep_explosive_or_cover_budget"),
            ("concealment","sweep_concealment_rejected_fixture_risk")):
            with self.subTest(case=case):
                self.setUp()
                remaining=(1024,128,512)
                cover=64
                complete=True
                if case=="mixed": self.state.MapData.ActiveMission.MissionObjectives.AddItem(objective("Rescue"))
                if case=="no_enemy":
                    for enemy in self.route.fixture.detectors.values(): enemy.controlled=True
                if case=="budget": remaining=(1024,0,512)
                if case=="incomplete": complete=False
                if case=="native": self.native_rejected=True
                if case=="cost_changed":
                    self.cost_read.side_effect=lambda tile:-1 if self.native_build.call_count else self.cost(tile)
                if case=="gain": self.mobility=1
                if case=="exposure": self.risk[200]=4
                if case in ("contact","unknown"): self.mobility=8
                if case=="unknown": self.route.fixture.unknown_los=True
                if case=="pair_budget": remaining=(39,128,512)
                if case=="tile_budget": remaining=(1024,4,512)
                if case=="cover": self.cover[200]=1
                if case=="cover_budget": cover=4
                if case=="concealment":
                    self.unit.IsConcealed=lambda:True
                    self.concealment_risk=True
                result=self.recovery(remaining,cover,complete=complete)
                self.assertFalse(result[0])
                self.assertEqual(reason,result[-2])
                if case in ("mixed","no_enemy","budget","incomplete"):
                    self.assertEqual("sweep_query=not_checked",result[-1])
                elif case=="native":
                    self.assertIn("sweep_query=failed",result[-1])
                else:
                    self.assertIn("sweep_query=valid_start",result[-1])
                self.assertEqual(([],0,-1200,""),tuple(result[6:10]))
                self.assertLessEqual(self.solver.call_count,1)
                self.assertLessEqual(self.native_build.call_count,1)
                self.assertLessEqual(result[1],remaining[0])
                self.assertLessEqual(result[2],remaining[1])
                self.assertLessEqual(result[3],remaining[2])
                self.cache.GetAllPathableTiles.assert_not_called()

    def test_marker_memory_is_not_reset_by_temporary_pursuit(self):
        """The actual soft return penalty remains keyed to the original mission marker."""
        tempo=self.route.tempo_memory(Tile(-1200),Tile(500),unit_id=99)
        self.assertEqual(28,tempo.PenaltyFor(99,-1200,500,1))
        self.assertEqual(0,tempo.PenaltyFor(99,1100,500,1))
        result=self.recovery(tempo=tempo)
        self.assertFalse(result[0])
        self.assertEqual("sweep_gain_risk_rejected",result[-2])
        self.assertEqual((1024,128,512),tuple(result[1:4]))
        self.assertEqual(-1200,result[8])
        self.assertEqual([],self.contact_records)

    def test_sweep_query_outcomes_from_actual_single_native_call(self):
        """False return, short result and wrong origin preserve distinct native evidence."""
        for case,returned,tiles,expected in (
                ("failure",False,[0,100],"failed"),
                ("empty",True,[],"too_short"),
                ("one",True,[0],"too_short"),
                ("wrong_start",True,[100,200],"wrong_start")):
            with self.subTest(case=case):
                self.setUp()

                def query(unit,start,goal,path,flag):
                    """Controlled return and output of the one native A* query."""
                    self.assertEqual((self.unit,0,1100,False),(unit,start,goal,flag))
                    path[:]=[Tile(tile) for tile in tiles]
                    return returned

                self.solver.side_effect=query
                result=self.recovery()
                self.assertFalse(result[0])
                self.assertEqual("sweep_native_path_unavailable" if not returned else
                                 "sweep_native_path_invalid_result",result[-2])
                detail=result[-1]
                self.assertIn("sweep_goal_x=1100 sweep_goal_y=0 sweep_goal_z=0",detail)
                self.assertIn("sweep_query="+expected,detail)
                if returned:
                    self.assertIn("sweep_path_length="+str(len(tiles)),detail)
                else:
                    self.assertNotIn("sweep_path_length=",detail)
                self.assertEqual(([],0,-1200,""),tuple(result[6:10]))
                self.solver.assert_called_once()
                self.native_build.assert_not_called()
                self.cache.GetAllPathableTiles.assert_not_called()

    def actual_marker_prefix(self,marker,doors=None):
        """Execute all of ChooseRoutePrefix using the existing native cache."""
        body=function_body(self.source,"ChooseRoutePrefix")
        body="bFoundQuiet=false;" + body
        body=body.replace("local array<TTile> FullPath, CandidatePath;",
                          "local array<TTile> FullPath; local array<TTile> CandidatePath;")
        body=body.replace("for (Index = FullPath.Length - 1; Index > 0; --Index)",
                          "for Index in range(FullPath.Length - 1,0,-1)")
        body=body.replace("return Path.Length > 1;","return (Path.Length > 1,Path);")
        body=body.replace("return false;","return (false,Path);")
        env=dict(self.env,Doors=doors,bQuietApproach=doors is not None,ShouldEvacuate=lambda _:False,AdvanceCoverLevel=lambda *_:0,
                 AdvanceEndpointScore=load_uc_function(previous.MISSION,"AdvanceEndpointScore"))
        return previous.compile_fragment("ChooseRoutePrefix",
            "UnitState,UnitVisualizer,GoalTile,Path,bCombatRoute,RouteTempo,CurrentTurn",
            body,env)(self.unit,self.visualizer,marker,UCArray(),False,None,1)

    def rejected_prefix_flow(self,reason,query):
        """Join real native prefix, existing route ranking and existing NoPlan reporter."""
        source,marker=self.marker_goal()
        def native_query(unit,start,goal,path,flag):
            """Return the original legal prefix, or one controlled Sweep result."""
            self.assertEqual((self.unit,0,False),(unit,start,flag))
            if goal==marker:
                path[:]=[Tile(0),Tile(-100)]
                return True
            self.assertEqual(1100,goal)
            if query=="too_short":
                path[:]=[Tile(0)]
                return True
            if query=="wrong_start":
                path[:]=[Tile(100),Tile(200)]
                return True
            return False
        self.solver.side_effect=native_query
        found,prefix=self.actual_marker_prefix(marker)
        self.assertTrue(found)
        self.assertEqual([0,-100],prefix)
        self.risk[0]=1
        self.risk[-100]=15 if reason=="exposure" else 1
        local=[Tile(0),Tile(100)]
        gain=self.position(self.unit,local[-1],marker,False,self.enemies,[],[])-self.position(
            self.unit,local[0],marker,False,self.enemies,[],[])-self.cost(local[-1])*0.25
        self.assertLess(gain,4)
        # Separate the fixture preparation of local sample gain from the
        # actual early prefix gate and any subsequent Sweep risk reads.
        self.exposure_read.reset_mock()
        diagnostic=[]
        evidence=[]
        deferred=[]
        remaining=[1024,128,512]
        visited=[(self.unit.ObjectID,-100)] if reason=="endpoint" else []
        result=self.route.choose_route(self.unit,prefix,[local],remaining,[],
            goal=marker,goal_source=source,visualizer=self.visualizer,visited=visited,
            gains={local[-1]:gain},sweep_recovery=self.recover,
            diagnostic=diagnostic,evidence=evidence,deferred=deferred,
            prefix_risk_reader=self.exposure_read)
        moved,path,score,routine,ticket=result
        proposal=NS(unit=self.unit,found=moved,path=path,score=score,routine=routine,ticket=ticket,
                    emergency=0,deferred=deferred[0],deferred_score=deferred[1],
                    evidence=evidence[0],deferred_evidence=evidence[1])
        selected=self.route.controller_selection([proposal])
        recorder,logs,_=self.no_plan.recorder(5)
        if moved:
            self.assertFalse(self.no_plan.emit_stop(recorder,diagnostic[0],selected[2],True))
        else:
            self.no_plan.unit=self.unit
            best,have,detail=self.no_plan.selected_stop_inputs(recorder,False,moved,diagnostic[0])
            self.assertEqual((2,True),(best,have))
            self.assertTrue(self.no_plan.emit_stop(recorder,detail,best,have))
        return NS(moved=moved,path=path,score=score,diagnostic=diagnostic[0],
                  logs=logs,selected=selected)

    def test_e2e_found_prefix_rejected_and_sweep_unavailable(self):
        """Both early rejection causes survive through the actual existing report record."""
        for reason in ("endpoint","exposure"):
            for query in ("failed","too_short","wrong_start"):
                with self.subTest(reason=reason,query=query):
                    self.setUp()
                    result=self.rejected_prefix_flow(reason,query)
                    self.assertFalse(result.moved)
                    self.assertEqual([],result.path)
                    self.assertIn("|kind=autoplay_stop|",result.logs[0])
                    self.assertIn("|kind=no_plan_move_scan|",result.logs[1])
                    log=result.logs[1]
                    self.assertIn("unit=99 ap=2 branch=mission outcome=not_proposed",log)
                    self.assertIn("prefix_found=True",log)
                    self.assertIn("goal=map_objective",log)
                    self.assertIn("gain_risk_rejected=1",log)
                    self.assertIn("sweep_fallback="+("sweep_native_path_unavailable" if query=="failed"
                                  else "sweep_native_path_invalid_result"),log)
                    self.assertIn("sweep_goal_x=1100 sweep_goal_y=0 sweep_goal_z=0",log)
                    self.assertIn("sweep_query="+query,log)
                    if reason=="endpoint":
                        self.assertIn("prefix_outcome=hard_endpoint_rejected",log)
                        self.assertIn("prefix_exposure=not_checked",log)
                        self.assertNotIn("prefix_risk_before=",log)
                        self.exposure_read.assert_not_called()
                    else:
                        self.assertIn("prefix_outcome=exposure_rejected",log)
                        self.assertIn("prefix_exposure=checked",log)
                        self.assertIn("prefix_risk_before=1 prefix_risk_after=15",log)
                        self.assertEqual([0,-100],[call.args[1] for call in self.exposure_read.call_args_list])
                    self.assertEqual([-1200,1100],[call.args[2] for call in self.solver.call_args_list])
                    self.native_build.assert_called_once()
                    self.cache.GetAllPathableTiles.assert_not_called()

    def test_accepted_prefix_has_no_no_plan_or_sweep_query(self):
        """Ordinary accepted motion wins without diagnostic-driven retry or stop."""
        result=self.rejected_prefix_flow("accepted","failed")
        self.assertTrue(result.moved)
        self.assertEqual([0,-100],result.path)
        self.assertGreater(result.score,2)
        self.assertIn("prefix_outcome=accepted",result.diagnostic)
        self.assertEqual([],result.logs)
        self.solver.assert_called_once()
        self.native_build.assert_called_once()
        self.cache.GetAllPathableTiles.assert_not_called()
        self.assertEqual(2,self.exposure_read.call_count)

    def test_no_returned_prefix_and_not_checked_are_not_exposure_rejections(self):
        """Missing or skipped prefix is not a failed safety test."""
        for attempted,status in ((True,"no_prefix_returned"),(False,"not_checked")):
            with self.subTest(attempted=attempted):
                diagnostic=[]
                found,*_=self.route.choose_route(self.unit,[],[],[1024,128,512],[],
                    goal=Tile(-1200),goal_source="map_objective",prioritize=False,
                    diagnostic=diagnostic,prefix_attempted=attempted,
                    prefix_risk_reader=self.exposure_read)
                self.assertFalse(found)
                self.assertIn("prefix_outcome="+status,diagnostic[0])
                self.assertIn("prefix_exposure=not_checked",diagnostic[0])
                self.assertIn("sweep_query=not_checked",diagnostic[0])
                self.assertNotIn("prefix_risk_before=",diagnostic[0])
        self.exposure_read.assert_not_called()
        self.solver.assert_not_called()

    def test_existing_marker_route_or_second_blue_does_not_replan(self):
        """A usable original route wins; a failed second blue cannot change the goal."""
        recovery=Mock(side_effect=AssertionError("unexpected recovery"))
        found,path,_,_,ticket=self.route.choose_route(self.unit,[Tile(0),Tile(-100)],[],
            [1024,128,512],[],goal=Tile(-1200),goal_source="map_objective",
            sweep_recovery=recovery)
        self.assertEqual((True,-100,1),(found,path[-1],ticket))
        diagnostic=[]
        found,_,_,_,ticket=self.route.choose_route(self.unit,[],[],
            [1024,128,512],[],goal=Tile(-1200),goal_source="map_objective",
            second=True,sweep_recovery=recovery,diagnostic=diagnostic)
        self.assertFalse(found)
        self.assertEqual(0,ticket)
        self.assertIn("sweep_fallback=not_qualified_first_blue",diagnostic[0])
        recovery.assert_not_called()

    def marker_goal(self):
        """Run the actual FindGoal tail on the same mission/hostile snapshot."""
        body=function_body(self.source,"FindGoal")
        body=body[body.index('if (Goal.bFound)\n        GoalSource = "mission_object";'):]
        body=body.replace("return Goal.bFound;","return (Goal.bFound,GoalSource);")
        env=dict(self.env,VSizeSq=lambda v:v*v,FullIntel=True,
                 XWORLD=NS(GetTileCoordinatesFromPosition=lambda v:v),
                 ShouldPursueKnownEnemies=load_uc_function(previous.MISSION,"ShouldPursueKnownEnemies"),
                 ConsiderGoal=self.consider)
        goal=NS(bFound=False,bCombat=False,Value=0,Tile=0)
        run=no_plan.compile_fragment("MarkerGoal",
            "UnitState,VisibleEnemies,Goal,bSkipUnverifiedPlantMarker,GoalSource",body,env)
        found,source=run(self.unit,self.enemies,goal,False,"none")
        self.assertTrue(found)
        self.assertEqual(("map_objective",-1200,False),(source,goal.Tile,goal.bCombat))
        return source,goal.Tile

    def e2e(self, rejected=False, enabled=True):
        """Blocked native marker -> actual local score gate -> recovery -> actual stop gate."""
        source,marker=self.marker_goal()
        # The real early A* failure condition precedes the local scan.
        prefix=function_body(self.source,"ChooseRoutePrefix")
        prefix=prefix[:prefix.index("for (Index = FullPath.Length")]
        check=previous.compile_fragment("MarkerPrefix",
            "UnitState,UnitVisualizer,GoalTile,Path","FullPath = UCArray();"+prefix+"return true;",
            dict(self.env,ShouldEvacuate=lambda _:False))
        original=UCArray()
        self.assertFalse(check(self.unit,self.visualizer,marker,original))
        self.assertEqual([],original)
        if rejected:
            self.mobility=8 # true native detector Caution on the proposed endpoint
        local=[Tile(0),Tile(100),Tile(200)]
        gain=self.position(self.unit,local[-1],marker,False,self.enemies,[],[])-self.position(
            self.unit,local[0],marker,False,self.enemies,[],[])-self.cost(local[-1])*0.25
        self.assertLess(gain,4)
        evidence,deferred,diagnostic=[],[],[]
        failure=[]
        remaining=[1024,128,512]
        # Wrap UC out args; propagate actual remaining counters to the same decision pool.
        def recover(*args):
            """Forward the real recovery results to the actual ChooseMove continuation."""
            result=self.recover(*args)
            remaining[:]=result[1:4]
            return result
        result=self.route.choose_route(self.unit,original,[local],remaining,[],
            goal=marker,goal_source=source,prioritize=enabled,visualizer=self.visualizer,
            gains={local[-1]:gain},sweep_recovery=recover,diagnostic=diagnostic,
            evidence=evidence,deferred=deferred,sweep_failure=failure)
        found,path,score,routine,ticket=result
        proposal=NS(unit=self.unit,found=found,path=path,score=score,routine=routine,ticket=ticket,
                    deferred=deferred[0],deferred_score=deferred[1],
                    evidence=evidence[0],deferred_evidence=evidence[1])
        dispatch=[]
        selected=self.route.controller_selection([proposal],dispatch=dispatch,remaining=remaining)
        stop=self.no_plan.stop_gate(best=selected[2],have=True)
        return NS(found=found,path=path,score=score,routine=routine,ticket=ticket,
                  evidence=evidence,diagnostic=diagnostic,selected=selected,
                  dispatch=dispatch,stop=stop,remaining=remaining,
                  failed_goal=failure[0],primary_reason=failure[1])

    def fill_local_tiles(self,tiles,max_cost):
        """Supply the controlled native blue endpoint list without choosing any route."""
        self.assertLessEqual(max_cost,self.mobility)
        tiles[:]=self.local_tiles

    def bind_short_samples(self,env):
        """Bind the real intervening indices, ranking, replacement and exact tile membership."""
        plant=(previous.CLASSES/"APX_PlantInteractionKnowledge.uc").read_text(encoding="utf-8-sig")
        env.update(ContainsTile=compile_actual(plant,"ContainsTile","Tiles,Tile",{}),
                   INDEX_NONE=-1,NewShortTrace=short_trace)
        body=function_body(self.source,"SweepReplacementSlot")
        body=body.replace("class'APX_PlantInteractionKnowledge'.static.","")
        body=body.replace("for (Index = 0; Index < Samples.Length; ++Index)",
                          "for Index in range(Samples.Length)")
        self.replace_slot=previous.compile_fragment("SweepReplacementSlot",
            "Samples,Origin,FirstGoal,SecondGoal,ShortLimit,bSpareOnly=False",body,env)
        env["SweepReplacementSlot"]=self.replace_slot
        body=function_body(self.source,"AddSweepApproaches")
        body=body.replace("for (Rank = 0; Rank < Min(Nearby.Length, SlotsLeft); ++Rank)",
                          "for Rank in range(Min(Nearby.Length, SlotsLeft))")
        self.add_approaches=previous.compile_fragment("AddSweepApproaches",
            "Nearby,Origin,FirstGoal,SecondGoal,ShortLimit,Samples,ShortCheck,bSpareOnly",
            body.replace(" / "," // "),env)
        env["AddSweepApproaches"]=self.add_approaches
        body=function_body(self.source,"IncludeShortSweepTiles")
        body=body.replace("class'APX_PlantInteractionKnowledge'.static.","")
        body=body.replace("local array<LocalRouteCandidate> Nearby, Diagonal;",
                          "Nearby = RouteCandidateArray(); Diagonal = RouteCandidateArray();")
        body=body.replace("local LocalRouteCandidate Candidate;","Candidate = MakeCandidate();")
        body=body.replace(".AddItem(Candidate);",".AddItem(CopyCandidate(Candidate));")
        body=body.replace("for (Gap = 1; Gap < Count; ++Gap)","for Gap in range(1,Count)")
        body=body.replace("for (Offset = 1; Offset <= Width; ++Offset)","for Offset in range(1,Width+1)")
        self.short_sample=previous.compile_fragment("IncludeShortSweepTiles",
            "Tiles,Origin,FirstGoal,SecondGoal,ShortLimit,Samples,ShortCheck,Cache=None",body.replace(" / "," // "),env)
        env["IncludeShortSweepTiles"]=self.short_sample

    def bind_endpoint_counts(self, env):
        """Bind the safety checks and the exact compact endpoint format."""
        blocker = function_body(self.source, "SweepEndpointBlocker")
        blocker = blocker.replace("if (!IsSweepLocalDelayedSafe(Hazards, Tile, Counts.ConfirmedDelay))",
            "Safe, Counts.ConfirmedDelay = CheckDelay(Hazards, Tile, Counts.ConfirmedDelay); if (!Safe)")
        self.blocker = previous.compile_fragment("SweepEndpointBlocker",
            "UnitState,Cache,Tile,StartSupport,BlockedEndpoints,ReadyExplosionBounds,Hazards,Counts",
            re.sub(r"\+\+(Counts\.\w+);", r"\1 += 1;", blocker), env)
        note = function_body(self.source, "NoteShortEndpoint").replace(" $ ", " + ")
        self.note_short = previous.compile_fragment("NoteShortEndpoint", "Counts,bShort,Result", note, {})
        self.describe_ends = compile_actual(self.source, "DescribeSweepEndpoints", "Counts,Ranked", {})
        env.update(NewEndpointCounts=endpoint_counts, NoteShortEndpoint=self.note_short,
                   SweepEndpointBlocker=self.blocker, DescribeSweepEndpoints=self.describe_ends)

    def bind_local_step(self,env):
        """Execute all actual local helpers; adapt UC structs and scalar out parameters."""
        source=self.source
        self.local_progress=load_uc_function(previous.MISSION,"SweepLocalProgress")
        self.local_gain=load_uc_function(previous.MISSION,"SweepLocalGain")
        body=function_body(source,"IsSweepLocalDelayedSafe").replace(
            "Risk = Hazards.ReadDelayedRisk(Tile, Damage, Centers, Coverage);",
            "Risk, Damage, Centers, Coverage = Hazards.ReadDelayedRisk(Tile);")
        delay=previous.compile_fragment("IsSweepLocalDelayedSafe","Hazards,Tile,UnsafeCount=0",
            re.sub(r"return ([^;]+);",r"return (\1,UnsafeCount);",body),{})
        self.local_delayed_safe=lambda *args:delay(*args)[0]
        contains=compile_actual(source,"HasRoutineLocalDestination","Candidates,Destination",{})
        sort=compile_actual(source,"PrioritizeRoutineLocalCandidates","Candidates",dict(Min=min))
        env=dict(env,SweepLocalProgress=self.local_progress,SweepLocalGain=self.local_gain,
                 CheckDelay=delay,HasRoutineLocalDestination=contains,
                 PrioritizeRoutineLocalCandidates=sort,MakeCandidate=NS,
                 CopyCandidate=lambda candidate:NS(**candidate.__dict__),
                 RouteCandidateArray=previous.RouteCandidateArray,
                 ReadDetonationPathAP=compile_actual(source,"ReadDetonationPathAP",
                     "Cache,Path,Mobility,MaxAP,CacheLimit=0",{}),
                 BlueRouteExposureSafe=self.exposure,BlueRouteExplosiveSafe=self.explosive,
                 Contact=NS(AssessRoute=self.route.assess,DescribeRouteContact=self.route.describe),
                 Concealment=NS(InspectPathRisk=self.conceal),
                 ScoreOrdinaryRouteCandidate=load_uc_function(previous.MISSION,"ScoreOrdinaryRouteCandidate"))
        self.bind_short_samples(env)
        self.sector = previous.compile_fragment("SweepSector", "Origin,Goal,Tile",
            function_body(source, "SweepSector"), dict(float=float))
        seed = function_body(source, "SeedSweepExits").replace("class'APX_PlantInteractionKnowledge'.static.", "")
        for key in ("Slots", "Picks", "Values"):
            seed = re.sub(r"local array<\w+> "+key+";", key+" = UCArray();", seed)
        for key, end in (("Index", "Samples.Length"), ("Index", "Count"), ("Sector", "5")):
            seed = seed.replace(f"for ({key} = 0; {key} < {end}; ++{key})", f"for {key} in range({end})")
        self.seed = previous.compile_fragment("SeedSweepExits",
            "Soldier,Cache,FirstGoal,SecondGoal,ShortLimit,Tiles,Samples", seed.replace(" / ", " // "),
            dict(env, SweepSector=self.sector, AdvanceCoverLevel=lambda _, t, goal: self.cover.get(t, 0)))
        env["SeedSweepExits"] = self.seed
        self.bind_endpoint_counts(env)
        self.worth_step=load_uc_function(previous.MISSION,"WorthSweepStep")
        env["WorthSweepStep"]=self.worth_step
        self.edge_world = NS(IsAdjacentTileBlocked=lambda a, b: False)
        env["OpensSweepEdge"] = previous.compile_fragment("OpensSweepEdge",
            "Tile,Samples,FirstGoal,SecondGoal,StartFirst,StartSecond",
            function_body(self.source, "OpensSweepEdge"), dict(env, XWORLD=self.edge_world))
        self.sole_sweeper = False
        env["IsAlone"] = lambda soldier: self.sole_sweeper
        collect_args=("UnitState,Cache,MaxCost,FirstGoal,SecondGoal,MarkerGoal,BlockedEndpoints,"
                      "ReadyExplosionBounds,Enemies,Reaches,Weights,RouteTempo,CurrentTurn,Hazards,"
                      "Candidates,Sampled,Reason,SampleLimit=48,ShortCheck=None")
        body=function_body(source,"CollectSweepLocalCandidates")
        body=body.replace("local SweepEndpointCounts Counts;", "Counts = NewEndpointCounts();")
        body=re.sub(r"\+\+(Counts\.\w+);", r"\1 += 1;", body)
        body="if (ShortCheck == none) ShortCheck = NewShortTrace();"+body
        body=body.replace("class'APX_PlantInteractionKnowledge'.static.","")
        body=body.replace("class'APX_LastSoldier'.static.", "")
        body=body.replace("local LocalRouteCandidate Candidate;","Candidate = MakeCandidate();")
        body=body.replace("for (Sample = 0; Sample < Count; ++Sample)","for Sample in range(Count)")
        body=body.replace("(Sample * Max(0, Tiles.Length - 1)) / Max(1, Count - 1)",
                          "(Sample * Max(0, Tiles.Length - 1)) // Max(1, Count - 1)")
        body=body.replace(".AddItem(Candidate);",".AddItem(CopyCandidate(Candidate));")
        self.local_collect=previous.compile_fragment("CollectSweepLocalCandidates",collect_args,
            body+"return (Sampled,Reason);",env)
        remaining=("RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,"
                   "RemainingTempoCoverChecks,RemainingConcealmentChecks")
        check_args=("UnitState,Cache,MaxCost,Destination,Path,ReadyExplosionBounds,Enemies,Reaches,Weights,"
                    "ContactUnits,ContactInteractives,bContactSnapshotComplete,ContactSnapshotReason,Hazards,"
                    +remaining+",Evidence,Reason,PeakRisk=0,ExplosionSnapshot=None,InitialRisk=0,UnsafePaths=0")
        exposure=function_body(source,"BlueRouteExposureSafe").replace(
            "for (Index = 1; Index < Path.Length; ++Index)", "for Index in range(1, Path.Length)")
        env["BlueRouteExposureSafe"]=previous.compile_fragment("BlueRouteExposureSafe",
            "UnitState,Path,VisibleEnemies,MeleeThreatReaches,ThreatWeights,StartRisk,PeakRisk",
            re.sub(r"return (true|false);",r"return (\1,PeakRisk);",exposure),env)
        body=function_body(source,"CheckSweepLocalPath").replace(", ExplosionSnapshot)", ")")
        body=body.replace("if (!IsSweepLocalDelayedSafe(Hazards, Path[Step], UnsafePaths)",
            "DelaySafe, UnsafePaths = CheckDelay(Hazards, Path[Step], UnsafePaths); if (!DelaySafe")
        body=re.sub(r"if \(!BlueRouteExposureSafe\((.*?)\)\)",
                    r"Safe, PeakRisk = BlueRouteExposureSafe(\1); if (!Safe)",body,flags=re.S)
        body='ContactReason = ""; ConcealmentReason = "";'+body
        body,count=re.subn(r"if \(!BlueRouteExplosiveSafe\((.*?)\)\)",
            r"bCoverSafe, RemainingTempoCoverChecks = BlueRouteExplosiveSafe(\1); if (!bCoverSafe)",body,flags=re.S)
        self.assertEqual(1,count)
        body,count=re.subn(r"if \(class'APX_ConcealmentPlanner'\.static\.InspectPathRisk\((.*?)\)\)",
            r"bRisk, ConcealmentReason, RemainingConcealmentChecks = Concealment.InspectPathRisk(\1); if (bRisk)",
            body,flags=re.S)
        self.assertEqual(1,count)
        body=re.sub(r"return (true|false);",rf"return (\1,{remaining},Evidence,Reason,PeakRisk,InitialRisk,UnsafePaths);",body)
        self.local_check=compile_diagnostic_body("CheckSweepLocalPath",check_args,body,env)
        args=("UnitState,UnitVisualizer,FirstGoal,SecondGoal,MarkerGoal,BlockedEndpoints,ReadyExplosionBounds,"
              "Enemies,Reaches,Weights,ContactUnits,ContactInteractives,bContactSnapshotComplete,"
              "ContactSnapshotReason,RouteTempo,CurrentTurn,Hazards,"+remaining+",Path,Score,Evidence,Reason,Sampled,Probes,SampleLimit=48,ProbeLimit=6,ShortCheck=None,ExplosionSnapshot=None,bStepPass=False")
        body=function_body(source,"TrySweepLocalStep").replace("class'APX_LastSoldier'.static.", "")
        body="PeakRisk = 0; InitialRisk = 0; if (ShortCheck == none) ShortCheck = NewShortTrace();"+body
        body=body.replace("class'APX_PlantInteractionKnowledge'.static.","")
        body=body.replace("++ShortCheck.Probes;","ShortCheck.Probes += 1;")
        body=body.replace("local array<LocalRouteCandidate> Candidates;","Candidates = RouteCandidateArray();")
        body=body.replace("Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);",
                          "Origin, MaxCost = Cache.GetCacheOriginAndMaxCost();")
        body=body.replace("CollectSweepLocalCandidates(UnitState,", "Sampled, Reason = CollectSweepLocalCandidates(UnitState,")
        body=body.replace("for (Index = 0; Index < Min(ProbeLimit, Candidates.Length); ++Index)",
                          "for Index in range(Min(ProbeLimit, Candidates.Length))")
        body,count=re.subn(r"if \(!Cache.BuildPathToTile\(Destination, CandidatePath\)\s*"
            r"\|\| !CheckSweepLocalPath\((.*?)\)\)",
            "bSafe = false; if (Cache.BuildPathToTile(Destination, CandidatePath)) "
            rf"bSafe, {remaining}, Evidence, Reason, PeakRisk, InitialRisk, ShortCheck.UnsafePaths = CheckSweepLocalPath(\1); if (!bSafe)",body,flags=re.S)
        self.assertEqual(1,count)
        outputs=remaining+",Path,Score,Evidence,Reason,Sampled,Probes"
        body=re.sub(r"return (true|false);",rf"return (\1,{outputs});",body)
        self.local_step=compile_diagnostic_body("TrySweepLocalStep",args,body,
            dict(env,CollectSweepLocalCandidates=self.local_collect,CheckSweepLocalPath=self.local_check))
        return self.local_step

    def bind_stop_planner(self):
        """Execute the retry wrapper, both original queries and the new local route checks."""
        self.stop_ap=2
        self.stop_legal=True
        self.unit.IsAbleToAct=lambda:True
        self.unit.NumActionPoints=lambda *_:self.stop_ap
        self.unit.NumActionPointsForMoving=lambda:self.stop_ap
        self.unit.GetVisualizer=lambda:self.visualizer
        self.cache.UpdateTileCacheIfNeeded=Mock()
        self.cache.GetCacheOriginAndMaxCost=Mock(side_effect=lambda:(self.unit.TileLocation,self.mobility))
        self.cache.GetAllPathableTiles=Mock(side_effect=self.fill_local_tiles)

        def threats(_unit,enemies):
            """Use the fixture's current authorized enemy snapshot."""
            enemies[:]=self.enemies

        def bounds(_unit, result, _snapshot):
            """Expose this actor's ready explosive extents to both passes."""
            result[:]=getattr(self,"ready_bounds",())

        self.sweep_points=compile_actual(self.source,"HasSweepMovePoints","UnitState",{})
        self.work_share=compile_actual(self.source,"SweepWorkShare","Available,SoldiersLeft",{},
            (("Available / SoldiersLeft","Available // SoldiersLeft"),))
        self.partner_rank=compile_actual(self.source,"SweepPartnerRank",
            "UnitState,Enemies,FailedSweepGoal,SharedRetryGoal",dict(SelectMapSweepFallbackGoal=self.select),
            (("local TTile Preferred;","Preferred = 0;"),
             ("if (!SelectMapSweepFallbackGoal(UnitState, Enemies, Preferred, FailedSweepGoal, SharedRetryGoal))",
              "found,Preferred=SelectMapSweepFallbackGoal(UnitState, Enemies, Preferred, FailedSweepGoal, SharedRetryGoal); if (!found)")))
        body=function_body(self.source,"ChooseSweepStopAlternative")
        body=re.sub(r"\b(SweepSampled|SweepProbed)\b",r"Owner.\1",body)
        body=body.replace("HasSweepSteps()", "Owner.HasSweepSteps()")
        out=("RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,"
             "RemainingTempoCoverChecks,RemainingConcealmentChecks,Path,Score")
        tail="Evidence,Reason"
        body=re.sub(r"if \(TryMapSweepFallback\((.*?)\)\)",
            rf"Found, {out}, RetainedMarker, {tail}, Trial.Query = TryMapSweepFallback(\1); if (Found)",body,flags=re.S)
        body,count=re.subn(r"bLocalFound = TrySweepLocalStep\((.*?)\);",
            rf"bLocalFound, {out}, Evidence, Reason, LocalSampled, LocalProbes = TrySweepLocalStep(\1);",body,flags=re.S)
        self.assertEqual(1,count)
        body=re.sub(r"return (true|false|bLocalFound);",rf"return (\1,{out},{tail},SamplesLeft,ProbesLeft);",body)
        body="Trial = Owner.Trial; AttemptedSweepGoal = UCArray(); LocalSampled = 0; LocalProbes = 0;" + body
        env=dict(self.env,TryMapSweepFallback=self.recover,NewShortTrace=short_trace,HasSweepMovePoints=self.sweep_points,
                 HasLegalMove=lambda _:self.stop_legal and self.stop_ap>0,
                 XGUnit=lambda visualizer:visualizer,GetVisibleThreats=threats,
                 GetMeleeThreatReaches=lambda *_:None,GetThreatWeights=lambda *_:None,PriceQuietGroups=lambda *_:None,
                 Cover=NS(**self.env["Cover"].__dict__,ReadDecisionExplosionBounds=bounds),
                 DescribeRouteSource=self.route.describe_route_source)
        args=("Owner,UnitState,MarkerGoal,FailedSweepGoal,BlockedEndpoints,ContactUnits,ContactInteractives,"
              "bContactSnapshotComplete,ContactSnapshotReason,RouteTempo,CurrentTurn,ExplosionSnapshot,"
              +out+","+tail+",SharedRetryGoal,SoldiersLeft,SamplesLeft,ProbesLeft,FirstReason='',LocalHazards=None,bStepPass=False")
        env.update(TrySweepLocalStep=self.bind_local_step(env),SweepWorkShare=self.work_share,
                   SweepPartnerRank=self.partner_rank)
        choose=compile_diagnostic_body("ChooseSweepStopAlternative",args,body,env)
        unsafe=compile_actual(self.source,"HasUnsafeSweep","Trial,SweepSampled,SweepProbed",{})
        has=compile_actual(self.source,"HasSweepSteps","Trial",{})
        describe=compile_actual(self.source,"DescribeSweepTrial","Trial,SweepSampled,SweepProbed",{})

        def new_planner():
            """Create the same per-soldier transient state as the controller."""
            trial=NS(Enemies=UCArray(),Reaches=UCArray(),Weights=UCArray(),Bounds=UCArray(),
                     Trace=short_trace(),Query="",LocalReason="")
            owner=NS(Trial=trial,SweepSampled=0,SweepProbed=0,SweepOutcome="")
            owner.HasUnsafeSweep=lambda:unsafe(trial,owner.SweepSampled,owner.SweepProbed)
            owner.HasSweepSteps=lambda:has(trial)
            owner.DescribeSweepTrial=lambda:describe(trial,owner.SweepSampled,owner.SweepProbed)
            owner.ChooseSweepStopAlternative=lambda *params:choose(owner,*params)
            return owner

        self.new_planner=new_planner
        return new_planner

    def bind_controller_probe(self,planner,visited):
        """Execute the real controller's frame claim, diagnosis and endpoint gate."""
        source=previous.CONTROLLER.read_text(encoding="utf-8-sig")
        self.stop_history=1560
        self.stop_frame=object()
        self.history.GetCurrentHistoryIndex=lambda:self.stop_history
        self.history.GetGameStateFromHistory=lambda i:self.stop_frame if i==self.stop_history else None
        self.stop_state=NS(bEnabled=True,SweepProbeHistory=None,SweepProbeFrame=None,
                           SweepProbeIndex=-1,SweepProbePlayerID=0,
                           DetonationDecisionHistory=1560 if self.local_hazards is not None else -1,
                           DetonationHazards=self.local_hazards)
        self.stop_markers=[]
        visits=UCArray(NS(UnitID=self.unit.ObjectID,Tile=t,bLeftWhileConcealed=False) for t in visited)

        def bind_state(body):
            """Expose the persistent controller fields shared by both checked functions."""
            return re.sub(r"\b(bEnabled|SweepProbe\w+|DetonationDecisionHistory|DetonationHazards)\b",r"State.\1",body)

        claim=previous.compile_fragment("ClaimSweepStopProbe","PlayerID,HistoryIndex",
            bind_state(function_body(source,"ClaimSweepStopProbe")),dict(self.env,State=self.stop_state))
        self.claim_stop_probe=claim
        self.claim_current=previous.compile_fragment("SweepClaimCurrent","PlayerID,HistoryIndex",
            bind_state(function_body(source,"SweepClaimCurrent")),dict(self.env,State=self.stop_state))
        can_move=previous.compile_fragment("CanUseMove",
            "UnitState,Path,bEmergencyRevisit=False,bVerifiedReposition=False,ScanReason=''",
            function_body(source,"CanUseMove"),dict(VisitedPositions=visits,IsPostRevealShotReturn=lambda *_:False))
        blocked=previous.compile_fragment("CollectRoutineBlockedEndpoints","UnitID,BlockedEndpoints",
            function_body(source,"CollectRoutineBlockedEndpoints"),dict(VisitedPositions=visits))
        marker=NS(QueueRoutineOverwatchMarker=lambda kind,detail:self.stop_markers.append((kind,detail)))
        self.trace_option=previous.compile_fragment("TraceSweepOption",
            "Entry,HistoryIndex,Reason,QueryDiagnostic,SamplesLeft,ProbesLeft",
            function_body(source,"TraceSweepOption"),dict(MissionRecorder=marker))
        trace_trials=compile_actual(source,"TraceSweepTrials","Options,Trials,HistoryIndex",
            dict(TraceSweepOption=self.trace_option),
            (("for (Index = 0; Index < Trials.Length; ++Index)","for Index in range(Trials.Length)"),))
        body=bind_state(function_body(source,"TrySweepAlternativeBeforeStop"))
        body=body.replace("new(self) class'APX_MissionPlanner'","NewPlanner()")
        body=body.replace("for (Index = 0; Index < Trials.Length; ++Index)","for Index in range(Trials.Length)")
        body=body.replace("for (Phase = 0; Phase < 2; ++Phase)","for Phase in range(2)")
        body=body.replace("for (Index = 0; Index < Options.Length; ++Index)","for Index in range(Options.Length)")
        out=("RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,"
             "RemainingTempoCoverChecks,RemainingConcealmentChecks,Path,Score,Evidence")
        body=re.sub(r"if \(Planner\.ChooseSweepStopAlternative\((.*?)\)\)",
            rf"Planned, {out}, Reason, SamplesLeft, ProbesLeft = Planner.ChooseSweepStopAlternative(\1); if (Planned)",body,flags=re.S)
        out+=",SelectedSoldier,SelectedMarker"
        body=re.sub(r"return (false|true);",rf"return (\1,{out});",body)
        body=("bFound = false; LocalHazards = none; BlockedEndpoints = UCArray(); FailedSweepGoal = UCArray();"
              "Reason = '';"+body)
        args=("Options,PlayerID,HistoryIndex,CurrentTurn,ContactUnits,ContactInteractives,"
              "bContactSnapshotComplete,ContactSnapshotReason,ExplosionSnapshot,"+out+",RiskActors")
        return previous.compile_fragment("TrySweepAlternativeBeforeStop",args,body,
            dict(self.env,State=self.stop_state,ClaimSweepStopProbe=claim,CanUseMove=can_move,
                 SweepClaimCurrent=self.claim_current,TraceSweepOption=self.trace_option,
                 CollectRoutineBlockedEndpoints=blocked,NewPlanner=planner,TraceSweepTrials=trace_trials,
                 ScoreDetonationMove=lambda _unit,_path,score:score,MissionRecorder=marker,
                 RouteTempo=getattr(self,"route_tempo",None)))

    def bind_stop_decision(self,primary_reason,visited=(),turn=2):
        """Run the actual squad-level selection immediately before the existing stop."""
        probe=self.bind_controller_probe(self.bind_stop_planner(),visited)
        make=self.no_plan.decision
        begin=make.index("if (SweepOptions.Length > 0")
        end=make.index("bRoutineOverwatchContext =",begin)
        self.assertLess(make.index("if (CompareDetonationExits("),begin)
        self.assertLess(end,make.index("if ((!bHavePlan"))
        self.assertLess(end,make.index("PC.GameStateMoveUnitSingle("))
        out=("RemainingRoutineContactChecks,RemainingContactTiles,RemainingContactLOS,"
             "RemainingTempoCoverChecks,RemainingConcealmentChecks,CandidatePath,Score,CandidateContactEvidence")
        out+=",SweepRecoveryUnit,SweepRecoveryMarker"
        body=re.sub(r"&& TrySweepAlternativeBeforeStop\((.*?)\)\)",
            rf") {{ Found, {out} = TrySweepAlternativeBeforeStop(\1); }} if (Found)",make[begin:end],flags=re.S)
        init=("Found = bMove = bSelectedRoute = false; bSelectedFirstBlue = true; BestPath = UCArray();"
              "CandidatePath = UCArray(); Score = 0; CandidateContactEvidence = '';"
              "BestMissionContactEvidence = ''; BestLocations = UCArray(); BestRouteGoal = 0;"
              "SweepRecoveryUnit = none; SweepRecoveryMarker = 0; BestUnit = none; SelectedRouteUnitID = 0;"
              "RemainingTempoCoverChecks = 64; RemainingConcealmentChecks = 6;")
        args=("SweepOptions,FocusHistoryIndex,BestScore,bHavePlan,"
              "RemainingRoutineContactChecks,RemainingContactTiles,RemainingContactLOS,"
              "bCombatThreats=False,bPatrolActive=False,bAnyReadyObjective=False,"
              "bSquadUrgentHealAvailable=False,CivilianMargin=-1,MeaningfulActionsThisTurn=0")
        self.risk_actors=UCArray()
        gate=previous.compile_fragment("SweepStopGate",args,init+body+
            "return (bHavePlan,BestPath,BestScore,BestMissionContactEvidence,bSelectedRoute,bSelectedFirstBlue,"
            "BestRouteGoal,BestUnit,SelectedRouteUnitID,RemainingRoutineContactChecks,RemainingContactTiles);",
            dict(TrySweepAlternativeBeforeStop=probe,SweepRiskActors=self.risk_actors,PlayerRef=NS(ObjectID=1),PlayerState=NS(PlayerTurnCount=turn),
                 ContactSnapshotUnits=self.enemies,ContactSnapshotInteractives=UCArray(),
                 bContactSnapshotComplete=True,ContactSnapshotReason="snapshot",ExplosionSnapshot=None))

        def run(unit,failed,*args,partners=(),**kwargs):
            """Pass the real retained options into the gate and expose its dispatch identity."""
            first=NS(unit=unit,found=False,goal=failed,marker=Tile(-1200),reason=primary_reason)
            self.risk_actors.Length=0
            options=self.retain_sweep_soldier([first,*partners])
            result=gate(options,*args,**kwargs)
            self.stop_selection=result[7:]
            return result[:7]

        return run

    def failed_primary(self,alternative_available):
        """Run the normal marker and first Sweep rejection, preserving its actual query output."""
        def native_query(unit,start,goal,path,flag):
            """Only a second, distinct enemy's tile may yield an alternate path."""
            return alternative_available and goal==12000 and self.build_long(unit,start,goal,path,flag)
        self.solver.side_effect=native_query
        original=self.e2e()
        self.assertFalse(original.found)
        self.assertTrue(original.stop)
        self.assertEqual([1100],original.failed_goal)
        self.assertEqual("sweep_native_path_unavailable",original.primary_reason)
        self.assertEqual([-1200,1100],[c.args[2] for c in self.solver.call_args_list])
        return original

    def test_squad_stop_uses_one_distinct_legal_native_approach(self):
        """Marker and A fail first. B passes the same tests and keeps the original marker memory."""
        original=self.failed_primary(alternative_available=True)
        run=self.bind_stop_decision(original.primary_reason)
        plan,path,score,evidence,route,second,marker=run(
            self.unit,original.failed_goal,1560,2,True,*original.remaining)
        self.assertEqual([0,100,200,300,400,500],path)
        self.assertTrue(plan and route)
        self.assertFalse(second)
        self.assertGreater(score,2)
        self.assertEqual(-1200,marker)
        self.assertFalse(self.no_plan.stop_gate(best=score,have=plan))
        self.assertIn("route_source=sweep_stop_alternative",evidence)
        self.assertIn("goal_x=12000",evidence)
        self.assertEqual([-1200,1100,12000],[c.args[2] for c in self.solver.call_args_list])
        self.assertIn("sweep_blue_end_x=500",self.stop_markers[-1][1])
        self.assertIn("first_outcome=sweep_native_path_unavailable",self.stop_markers[-1][1])
        self.cache.GetAllPathableTiles.assert_not_called()

    def test_squad_stop_preserves_failure_and_does_not_repeat_the_same_frame(self):
        """A second rejection keeps NoPlan, including after OFF and ON at the same history."""
        original=self.failed_primary(alternative_available=False)
        run=self.bind_stop_decision(original.primary_reason)
        call=(self.unit,original.failed_goal,1560,2,True,*original.remaining)
        first=run(*call)
        self.assertTrue(self.no_plan.stop_gate(best=first[2],have=first[0]))
        self.assertFalse(first[1])
        self.assertIn("outcome=sweep_local_no_progress",self.stop_markers[-1][1])
        self.assertIn("sweep_query=failed",self.stop_markers[-1][1])
        self.cache.GetAllPathableTiles.assert_called_once()
        self.stop_state.bEnabled=False
        run(*call)
        self.stop_state.bEnabled=True
        run(*call)
        self.assertEqual([-1200,1100,12000],[c.args[2] for c in self.solver.call_args_list])
        self.cache.GetAllPathableTiles.assert_called_once()
        self.assertIn("outcome=sweep_retry_unchanged_or_stale_history",self.stop_markers[-1][1])
        self.stop_history=1561
        self.stop_frame=object()
        self.assertTrue(self.claim_stop_probe(1,1561))
        self.assertFalse(self.claim_stop_probe(1,1561))
        self.stop_frame=object()
        self.assertTrue(self.claim_stop_probe(1,1561))

    def test_local_progress_gain_and_delayed_coverage(self):
        """Actual numeric helpers and delayed-threat gate: no progress or unknown safety credit."""
        self.bind_stop_planner()
        self.assertEqual(5,self.local_progress(11,120,6,115))
        self.assertEqual(-1,self.local_progress(11,120,12,119))
        self.assertEqual(2,self.local_progress(11,12,13,9))
        self.assertEqual(9.75,self.local_gain(5,2,3,1,2,5,4))
        self.assertTrue(self.local_delayed_safe(None,Tile(100)))
        for risk,coverage,expected in ((0,1,True),(0,0,False),(-1,0,False),(1,1,False)):
            hazards=NS(ReadDelayedRisk=lambda _:(risk,0,0,coverage))
            self.assertEqual(expected,self.local_delayed_safe(hazards,Tile(100)))

    def retain_sweep_soldier(self,proposals):
        """Execute the actual MakeDecision retention block for one or several soldiers."""
        source=self.no_plan.decision
        start=source.index("if (!bCandidateMove && FailedSweepGoal.Length == 1)")
        body=source[start:source.index(";",start)+1]
        remember=compile_actual(previous.CONTROLLER.read_text(encoding="utf-8-sig"),"RememberSweepOption",
            "Options,Soldier,FailedGoal,MarkerGoal,FirstReason",dict(NewEntry=NS),
            (("local SweepRecoveryOption Entry;", "Entry = NewEntry();"),
             ("Entry.Soldier = Soldier;", "Entry = NewEntry(); Entry.Soldier = Soldier;")))
        run=previous.compile_fragment("RetainSweep","Proposals",
            "SweepOptions = UCArray();"
            "for Proposal in Proposals { UnitState = Proposal.unit; bCandidateMove = Proposal.found;"
            "FailedSweepGoal = Proposal.goal; CandidateRouteGoal = Proposal.marker;"
            "FailedSweepReason = Proposal.reason;"+body+"}"
            "return SweepOptions;",dict(RememberSweepOption=remember))
        return run(proposals)

    def test_two_failed_queries_choose_one_local_blue_for_squad_or_lone_soldier(self):
        """Original marker and two distant native goals fail, then one checked local move wins."""
        for turn,extra_soldiers in ((1,True),(24,False)):
            with self.subTest(turn=turn):
                self.setUp()
                original=self.failed_primary(alternative_available=False)
                first=NS(unit=self.unit,found=False,goal=original.failed_goal,
                         marker=Tile(-1200),reason=original.primary_reason)
                proposals=[first]
                if extra_soldiers:
                    proposals += [NS(unit=NS(ObjectID=100),found=False,goal=UCArray([Tile(12000)]),
                                     marker=Tile(-1300),reason=original.primary_reason),
                                  NS(unit=NS(ObjectID=101),found=False,goal=UCArray(),
                                     marker=Tile(-1200),reason="")]
                options=self.retain_sweep_soldier(proposals)
                self.assertEqual(1,len(options))
                self.assertIs(options[0].Soldier,self.unit)
                self.assertEqual((-1200,1100),(options[0].MarkerGoal,options[0].FailedGoal))
                self.local_tiles=[Tile(t) for t in (100,200,300,400,500)]
                run=self.bind_stop_decision(options[0].FirstReason,turn=turn)
                call=(self.unit,original.failed_goal,1560,2,True,*original.remaining)
                plan,path,score,evidence,route,second,marker=run(*call)
                self.assertTrue(plan and route)
                self.assertFalse(second)
                self.assertEqual([0,100,200,300,400,500],path)
                self.assertEqual(33.75,score)
                self.assertEqual(2,self.stop_ap)
                self.assertEqual(-1200,marker)
                self.assertFalse(self.no_plan.stop_gate(best=score,have=plan))
                self.assertIn("route_source=sweep_stop_local",evidence)
                self.assertIn("goal_source=map_objective_sweep_local",evidence)
                self.assertIn("memory_goal_x=-1200",evidence)
                self.assertEqual([-1200,1100,12000],[c.args[2] for c in self.solver.call_args_list])
                self.native_build.assert_called_once()
                self.cache.GetAllPathableTiles.assert_called_once()
                self.assertIn("sweep_query=failed",self.stop_markers[-1][1])
                self.assertIn("sweep_local_sampled=5 sweep_local_probes=1",self.stop_markers[-1][1])
                self.assertIn("outcome=sweep_local_clear_progress",self.stop_markers[-1][1])
                # Even a successful local proposal does not earn another probe
                # on the very same history (e.g. if dispatch was not committed).
                self.assertFalse(run(*call)[1])
                self.assertIn("outcome=sweep_retry_unchanged_or_stale_history",self.stop_markers[-1][1])
                self.cache.GetAllPathableTiles.assert_called_once()
                self.native_build.assert_called_once()

    def sweep_partner(self, number, destinations, start=-100):
        """Use an independent native cache and the partner's real primary Sweep rejection."""
        unit=self.route.fixture.soldier(number)
        unit.TileLocation=Tile(start)
        unit.IsAbleToAct=lambda:True
        unit.NumActionPoints=lambda *_:2
        unit.NumActionPointsForMoving=lambda:2

        def collect(tiles, max_cost):
            """Supply only this soldier's native destinations."""
            self.assertLessEqual(max_cost,self.mobility)
            tiles[:]=[Tile(n) for n in destinations]

        def build(destination, path):
            """Return the cache path from this soldier's own position."""
            path[:]=[Tile(n) for n in range(start,destination+1,100)]
            return True

        cache=NS(GetCacheOriginAndMaxCost=lambda:(unit.TileLocation,self.mobility),
                 GetAllPathableTiles=Mock(side_effect=collect),UpdateTileCacheIfNeeded=Mock(),
                 IsTileReachable=lambda t:0<self.distance(t,start)<=self.mobility,
                 GetPathCostToTile=lambda t:self.distance(t,start),BuildPathToTile=Mock(side_effect=build))
        visualizer=NS(m_kReachableTilesCache=cache,GetMobility=lambda:self.mobility)
        unit.GetVisualizer=lambda:visualizer
        failed=UCArray()
        marker=Tile(-1300-number)
        result=self.recover(unit,visualizer,self.enemies,UCArray(),UCArray(),self.enemies,UCArray(),
                            UCArray(),True,"snapshot",None,2,1024,128,512,64,6,UCArray(),0,marker,"","",
                            AttemptedSweepGoal=failed)
        self.assertFalse(result[0])
        self.assertEqual("sweep_native_path_unavailable",result[-2])
        return NS(unit=unit,found=False,goal=failed,marker=marker,reason=result[-2],cache=cache)

    def cemetery_squad(self):
        """Five real primary failures, five caches and synthetic endpoints like the v111 stop."""
        original=self.failed_primary(False)
        run=self.bind_stop_decision(original.primary_reason,turn=7)
        self.stop_history=884
        self.local_tiles=[Tile(t) for t in range(451,488)]
        lists=[list(range(351,388)) for _ in range(4)]
        self.unsupported_tiles.update(self.local_tiles+lists[0])
        partners=[self.sweep_partner(100+i,tiles) for i,tiles in enumerate(lists)]

        def decide():
            """Use the current history, with the same retained failures and shares."""
            return run(self.unit,original.failed_goal,self.stop_history,2,True,
                       *original.remaining,partners=partners)

        return decide,partners,lists

    def test_short_sweep_fifth_soldier_only(self):
        """The old 10 indices miss the only legal exit. Use the last partner's route."""
        decide,partners,lists=self.cemetery_squad()
        self.assertNotIn(1,[i*36//9 for i in range(10)])
        lists[-1][1]=200
        before=self.solver.call_count
        plan,path,score,evidence,selected,second,marker=decide()
        self.assertEqual((True,True,False,partners[-1].marker),(plan,selected,second,marker))
        self.assertEqual([-100,0,100,200],path)
        self.assertFalse(self.no_plan.stop_gate(best=score,have=plan))
        self.assertIs(partners[-1].unit,self.stop_selection[0])
        self.assertIn("route_source=sweep_stop_local",evidence)
        self.assertEqual(1,self.solver.call_count-before)
        self.assertEqual(5,len(self.stop_markers))
        for cache,share,(kind,detail) in zip([self.cache]+[p.cache for p in partners],
                                            (9,9,10,10,10),self.stop_markers):
            cache.GetAllPathableTiles.assert_called_once()
            self.assertEqual("sweep_stop_alternative",kind)
            self.assertIn(f"sweep_local_sampled={share} ",detail)
        partners[-1].cache.BuildPathToTile.assert_called_once()
        self.assertIn("sweep_samples_left=0 sweep_probes_left=5",detail)
        self.assertIn("sweep_short_sampled=1 sweep_short_probes=1 sweep_short_outcome=verified",detail)
        self.assertIn("sweep_short_ends=ranked ", detail)
        self.assertIn("sweep_ranked=1 ", detail)
        for _, earlier in self.stop_markers[:-1]:
            self.assertIn("sweep_ranked=0 ", earlier)
            self.assertNotIn("sweep_short_ends=", earlier)

    def test_short_sweep_stops_without_an_exit_and_retries_only_on_new_history(self):
        """A missing exit cannot cause repeated work or an unsafe move after OFF/ON."""
        decide,partners,lists=self.cemetery_squad()
        before=self.solver.call_count
        plan,path,score,_,selected,*_=decide()
        self.assertEqual(([],False),(path,selected))
        self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
        self.assertEqual(5,len(self.stop_markers))
        for _,detail in self.stop_markers:
            self.assertIn("sweep_local_outcome=sweep_local_no_safe_endpoint",detail)
            self.assertIn("sweep_short_sampled=0 sweep_short_probes=0 sweep_short_outcome=no_match",detail)
        self.assertIn("sweep_samples_left=0 sweep_probes_left=6",detail)
        lists[-1][1]=200
        self.stop_state.bEnabled=False
        self.assertFalse(decide()[1])
        self.stop_state.bEnabled=True
        self.assertFalse(decide()[1])
        self.assertIn("sweep_retry_unchanged_or_stale_history",self.stop_markers[-1][1])
        self.assertNotIn("sweep_reject=", self.stop_markers[-1][1])
        self.assertNotIn("sweep_ranked=", self.stop_markers[-1][1])
        self.assertEqual(1,self.solver.call_count-before)
        for cache in [self.cache]+[p.cache for p in partners]:
            cache.GetAllPathableTiles.assert_called_once()
            cache.BuildPathToTile.assert_not_called()
        self.stop_history+=1
        self.stop_frame=object()
        self.assertEqual([-100,0,100,200],decide()[1])
        self.assertEqual(2,self.solver.call_count-before)

    def test_solo_turn_uses_blue_detour(self):
        """A longer path to a nearby tile requires the ordinary sweep gain and all path checks."""
        decide, partners, lists = self.cemetery_squad()
        self.sole_sweeper = True
        lists[-1][1] = 200
        partners[-1].cache.GetPathCostToTile = lambda t: 4.8 if t == 200 else self.distance(t, -100)
        self.assertEqual([-100, 0, 100, 200], decide()[1])

    def test_short_sweep_rechecks_cost_safety_and_live_state(self):
        """A close coordinate cannot override the ordinary checks or a stale claim."""
        for case,probes,reason in (
                ("low_gain",0,"endpoint_rejected"),
                ("endpoint_cost",0,"endpoint_rejected"),
                ("step_cost",1,"sweep_local_native_path_rejected"),
                ("hazard",1,"sweep_local_unsafe_step"),
                ("delayed",1,"sweep_local_unsafe_step"),
                ("cover",1,"sweep_local_explosive_or_cover_budget"),
                ("concealment",1,"sweep_local_concealment_rejected_"),
                ("lost_ap",1,"sweep_local_move_no_longer_legal"),
                ("stale",1,"verified")):
            with self.subTest(case=case):
                self.setUp()
                decide,partners,lists=self.cemetery_squad()
                last=partners[-1]
                lists[-1][1]=0 if case=="low_gain" else 200
                if case=="low_gain": self.risk[0]=2  # 2.75 gain minus two exposure points.
                if case in ("endpoint_cost","step_cost"):
                    costly=200 if case=="endpoint_cost" else 100
                    last.cache.GetPathCostToTile=lambda t:4.8 if t==costly else self.distance(t,-100)
                if case=="hazard": self.hazard_tiles.add(100)
                if case=="delayed":
                    self.stop_state.DetonationDecisionHistory=self.stop_history
                    self.stop_state.DetonationHazards=NS(ReadDelayedRisk=lambda t:
                        (5,5,0,1) if t==100 else (0,0,0,1))
                if case=="cover": self.cover[100]=1
                if case=="concealment":
                    last.unit.IsConcealed=lambda:True
                    self.concealment_risk=True
                if case in ("lost_ap","stale"):
                    build=last.cache.BuildPathToTile.side_effect

                    def changed(destination,path):
                        """Simulate a state change inside the native call."""
                        if case=="stale":
                            self.stop_frame=object()
                        else:
                            last.unit.NumActionPoints=lambda *_:1
                        return build(destination,path)

                    last.cache.BuildPathToTile.side_effect=changed
                plan,path,score,_,selected,*_=decide()
                self.assertEqual(([],False),(path,selected))
                self.assertIsNone(self.stop_selection[0])
                self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
                self.assertEqual(probes,last.cache.BuildPathToTile.call_count)
                detail=self.stop_markers[-1][1]
                self.assertIn(f"sweep_short_sampled=1 sweep_short_probes={probes} sweep_short_outcome={reason}",detail)
                expected = {"low_gain": "gain", "endpoint_cost": "cost"}.get(case, "ranked")
                self.assertIn(f"sweep_short_ends={expected} ", detail)
                if case=="stale":
                    self.assertIn("outcome=sweep_retry_controller_rejected",detail)

    def test_short_sweep_shared_build_cap_and_duplicates(self):
        """Two distinct short entries per actor share six builds, even with repeated tiles."""
        decide,partners,lists=self.cemetery_squad()
        self.local_tiles[1:4]=[Tile(n) for n in (300,300,200)]
        for tiles in lists:
            tiles[1:4]=[200,200,100]
        builds=[self.native_build]+[p.cache.BuildPathToTile for p in partners]
        for build in builds:
            build.side_effect=lambda *_:False
        before=self.solver.call_count
        plan,path,score,_,selected,*_=decide()
        self.assertEqual(([],False),(path,selected))
        self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
        self.assertEqual(1,self.solver.call_count-before)
        self.assertEqual([1,1,1,1,2],[f.call_count for f in builds])
        for build,(_,detail) in zip(builds,self.stop_markers):
            self.assertEqual(build.call_count,len({c.args[0] for c in build.call_args_list}))
            self.assertIn(f"sweep_short_sampled=2 sweep_short_probes={build.call_count} ",detail)
            self.assertIn("sweep_short_outcome=sweep_local_native_path_rejected",detail)
        self.assertIn("sweep_samples_left=0 sweep_probes_left=0",detail)

    def test_short_sweep_keeps_original_approach_when_a_gap_offers_another(self):
        """200 is the only safe ordinary move. A smaller gain in a gap must defer."""
        decide,partners,lists=self.cemetery_squad()
        last=partners[-1].cache
        self.hazard_tiles.add(300)
        for ordinary,gap,reason in ((200,0,"ranked"),(200,300,"endpoint_rejected"),
                                    (300,200,"verified")):
            for index in range(0,37,4):
                with self.subTest(index=index,ordinary=ordinary,gap=gap):
                    self.stop_history+=1
                    self.stop_frame=object()
                    lists[-1][:]=range(351,388)
                    lists[-1][index]=ordinary
                    lists[-1][1]=gap
                    last.BuildPathToTile.reset_mock()
                    self.assertEqual([-100,0,100,200],decide()[1])
                    self.assertIs(partners[-1].unit,self.stop_selection[0])
                    last.BuildPathToTile.assert_called_once()
                    detail=self.stop_markers[-1][1]
                    self.assertIn("sweep_short_sampled=1 ",detail)
                    self.assertIn("sweep_short_outcome="+reason,detail)
                    self.assertIn("sweep_samples_left=0 sweep_probes_left=5",detail)

    def test_short_sweep_full_sample_of_short_approaches_is_preserved(self):
        """Unique advancing short coordinates need no exchange, even before safety is known."""
        decide,partners,lists=self.cemetery_squad()
        lists[-1][:]=range(201,238)
        self.unsupported_tiles.update(lists[-1])
        lists[-1][0]=200
        lists[-1][1]=300
        self.hazard_tiles.add(300)
        self.assertEqual([-100,0,100,200],decide()[1])
        partners[-1].cache.GetAllPathableTiles.assert_called_once()
        self.assertIn("sweep_short_sampled=0 sweep_short_probes=0 sweep_short_outcome=already_short",
                      self.stop_markers[-1][1])

    def test_short_sweep_ordinary_gain_wins_and_rejections_are_checked_once(self):
        """A new short entry competes with the normal sample and has no priority bonus."""
        decide,partners,lists=self.cemetery_squad()
        lists[-1][:]=[370]*37
        lists[-1][1]=200
        lists[-1][8]=400
        cache=partners[-1].cache
        cache.IsTileReachable=Mock(wraps=cache.IsTileReachable)
        self.assertEqual([-100,0,100,200,300,400],decide()[1])
        self.assertEqual(1,sum(c.args[0]==370 for c in cache.IsTileReachable.call_args_list))
        cache.BuildPathToTile.assert_called_once()
        self.assertEqual(400,cache.BuildPathToTile.call_args.args[0])
        self.assertIn("sweep_short_sampled=1 sweep_short_probes=0 sweep_short_outcome=ranked",
                      self.stop_markers[-1][1])

    def test_short_sweep_gap_reads_are_bounded_and_disjoint(self):
        """Count actual coordinate reads, including tiny gaps and very long native lists."""
        self.bind_stop_planner()
        reads=[]

        class CountingTiles(UCArray):
            """Record every integer index into the native list after ordinary sampling."""

            def __getitem__(self,index):
                """Observe the index without changing the returned coordinate."""
                reads.append(index)
                return super().__getitem__(index)

        for count in (3,4,7,8,9,10,16,24,48):
            for length in (count,count+1,37+count,10000):
                with self.subTest(count=count,length=length):
                    indices=[i*(length-1)//(count-1) for i in range(count)]
                    tiles=CountingTiles([Tile(500)]*length)
                    for i in indices:
                        tiles[i]=Tile(-100)
                    samples=UCArray(tiles[i] for i in indices)
                    trace=short_trace()
                    reads.clear()
                    self.short_sample(tiles,Tile(0),Tile(1100),Tile(12000),4.5,samples,trace)
                    self.assertFalse(set(indices).intersection(reads))
                    self.assertEqual(sorted(set(reads)),reads)
                    self.assertLessEqual(len(reads),min(240,length-count))
                    if count<4 or length==count:
                        self.assertEqual([],reads)
                        self.assertEqual("not_needed",trace.Outcome)
                    else:
                        self.assertGreater(len(reads),0)
                        self.assertEqual("no_match",trace.Outcome)
                    self.assertEqual([],trace.Tiles)

    def test_short_sweep_replacement_keeps_distinct_entries_and_the_stronger_approach(self):
        """Only unused, advancing coordinates qualify. The second goal may be closer."""
        self.bind_stop_planner()
        args=(Tile(0),Tile(-12000),Tile(1100))
        self.assertEqual(-1,self.replace_slot(UCArray(),*args,4.5))
        self.assertEqual(1,self.replace_slot(UCArray([400,400,200]),*args,4.5))
        self.assertEqual(2,self.replace_slot(UCArray([400,200,-100]),*args,4.5))
        self.assertEqual(-1,self.replace_slot(UCArray([400,200,450]),*args,4.5))
        self.assertEqual(2,self.replace_slot(UCArray([500,200,451]),*args,4.5))
        self.assertEqual(0,self.replace_slot(UCArray([400,200,300]),*args,3.0))
        for count in (4,8,10):
            samples=UCArray([Tile(200)]*count)
            tiles=UCArray([Tile(200)]*(2*count-1))
            for i,t in enumerate((300,450,400,450,200,99,451,0,-200)[:count-1]):
                tiles[i*2+1]=Tile(t)
            trace=short_trace()
            self.short_sample(tiles,*args,4.5,samples,trace)
            self.assertEqual([450,400][:count//4],trace.Tiles)
            self.assertEqual(count,len(samples))
            self.assertEqual(count-len(trace.Tiles),samples.count(200))
            self.assertTrue(all(samples.count(t)==1 for t in trace.Tiles))

    def test_cached_path_cost_breaks_geometric_detour(self):
        """One short slot prefers a smaller gain with a real blue cost to a longer detour."""
        self.bind_stop_planner()
        samples = UCArray([Tile(200)]*4)
        tiles = UCArray([Tile(x) for x in (200,400,200,300,200,0,200)])
        cache = NS(GetPathCostToTile=Mock(side_effect=lambda t: 6 if t==400 else 3))
        trace = short_trace()
        self.short_sample(tiles,Tile(0),Tile(1100),Tile(12000),4.5,samples,trace,cache)
        self.assertEqual([300],trace.Tiles)
        self.assertEqual(2,cache.GetPathCostToTile.call_count)

    def test_sweep_partner_owns_route_after_first_actor_cannot_progress(self):
        """Exercise actual primary failures, shared recovery and MakeDecision route handoff."""
        original=self.failed_primary(False)
        run=self.bind_stop_decision(original.primary_reason,visited=(Tile(400),))
        partner=self.sweep_partner(100,[400])
        spare=self.sweep_partner(101,[300],start=-200)
        self.local_tiles=[Tile(400)]*60
        call=(self.unit,original.failed_goal,1560,2,True,*original.remaining)
        plan,path,score,evidence,selected,second,marker=run(*call,partners=[partner,spare])
        self.assertEqual((True,True,False,partner.marker),(plan,selected,second,marker))
        self.assertIs(partner.unit,self.stop_selection[0])
        self.assertEqual(100,self.stop_selection[1])
        self.assertEqual([-100,0,100,200,300,400],path)
        self.assertGreater(score,2)
        self.assertIn("route_source=sweep_stop_local",evidence)
        self.assertIn("memory_goal_x=-1400",evidence)
        self.assertLess(self.stop_selection[2],original.remaining[0])
        self.assertLess(self.stop_selection[3],original.remaining[1])
        self.assertFalse(self.no_plan.stop_gate(best=score,have=plan))
        self.assertEqual([-1200,1100,1100,1100,12000],[c.args[2] for c in self.solver.call_args_list])
        self.assertEqual(2,len(self.stop_markers))
        self.assertIn("sweep_local_sampled=16 sweep_local_probes=0",self.stop_markers[0][1])
        self.assertIn("unit=100 ",self.stop_markers[1][1])
        self.assertIn("sweep_query=shared_goal",self.stop_markers[1][1])
        self.assertIn("sweep_samples_left=31 sweep_probes_left=5",self.stop_markers[1][1])
        spare.cache.GetAllPathableTiles.assert_not_called()
        self.assertFalse(run(*call,partners=[partner])[1])
        partner.cache.BuildPathToTile.assert_called_once()

    def test_sweep_work_share_and_option_bound(self):
        """Reserve a fair share and retain at most six distinct, matching native failures."""
        self.bind_stop_planner()
        for work,count,expected in [(48,1,48),(48,6,8),(6,3,2),(5,2,2),(0,1,0),(6,0,0)]:
            self.assertEqual(expected,self.work_share(work,count))
        group=[NS(unit=NS(ObjectID=n),found=False,goal=UCArray([Tile(1100)]),marker=Tile(n),
                  reason="sweep_native_path_unavailable") for n in range(10)]
        group[1].reason="sweep_native_path_invalid_result"
        group[2].goal[0]=Tile(12000)
        group[3].found=True
        options=self.retain_sweep_soldier([group[0],*group])
        self.assertEqual([0,4,5,6,7,8],[o.Soldier.ObjectID for o in options])
        self.assertEqual(1,len(self.retain_sweep_soldier(group[1:])))

    def test_sweep_shared_limits_and_all_paths_blocked(self):
        """Three individual cache scans consume 48 samples, six paths and one extra A* in total."""
        original=self.failed_primary(False)
        self.mobility=20
        run=self.bind_stop_decision(original.primary_reason)
        self.local_tiles=[Tile(i*100) for i in range(2,18)]
        partners=[self.sweep_partner(100,self.local_tiles),self.sweep_partner(101,self.local_tiles)]
        builds=[self.native_build]+[p.cache.BuildPathToTile for p in partners]
        for build in builds:
            build.side_effect=lambda *_:False
        before=self.solver.call_count
        plan,path,score,evidence,selected,*_=run(self.unit,original.failed_goal,1560,2,True,
                                               *original.remaining,partners=partners)
        self.assertEqual(([],False,""),(path,selected,evidence))
        self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
        self.assertEqual([2,2,2],[f.call_count for f in builds])
        self.assertEqual(1,self.solver.call_count-before)
        self.assertEqual(3,len(self.stop_markers))
        for kind,detail in self.stop_markers:
            self.assertEqual("sweep_stop_alternative",kind)
            self.assertIn("sweep_local_sampled=16 sweep_local_probes=2",detail)
            self.assertIn("outcome=sweep_local_native_path_rejected",detail)
        self.assertIn("sweep_samples_left=0 sweep_probes_left=0",self.stop_markers[-1][1])

    def test_sweep_partner_eligibility_and_real_path_guards(self):
        """A missing goal, insufficient AP, or an unsafe intermediate step cannot produce a move."""
        for case,reason in (("goals","sweep_local_partner_goal_unconfirmed"),
                            ("ap","sweep_retry_not_qualified"),("hazard","sweep_local_unsafe_step")):
            with self.subTest(case=case):
                self.setUp()
                original=self.failed_primary(False)
                run=self.bind_stop_decision(original.primary_reason)
                partner=self.sweep_partner(100,[400])
                if case=="ap":
                    partner.unit.NumActionPoints=lambda *_:1
                if case=="hazard":
                    self.hazard_tiles.add(200)
                if case=="goals":
                    partner.unit.IsEnemyUnit=lambda enemy:enemy.TileLocation==1100
                plan,path,score,*_=run(self.unit,original.failed_goal,1560,2,True,
                                       *original.remaining,partners=[partner])
                self.assertFalse(path)
                self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
                self.assertIn("outcome="+reason,self.stop_markers[-1][1])
                self.assertEqual(int(case=="hazard"),partner.cache.BuildPathToTile.call_count)

    def test_sweep_partner_cannot_refill_contact_work_spent_by_first_path(self):
        """Exhaust contact work before cover rejection and verify the next cache stays untouched."""
        original=self.failed_primary(False)
        run=self.bind_stop_decision(original.primary_reason)
        partner=self.sweep_partner(100,[400])
        self.local_tiles=[Tile(300)]
        self.cover[200]=1
        plan,path,score,*_=run(self.unit,original.failed_goal,1560,2,True,24,3,512,partners=[partner])
        self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
        self.assertEqual([],path)
        self.assertEqual((0,0),self.stop_selection[2:])
        self.assertIn("outcome=sweep_local_explosive_or_cover_budget",self.stop_markers[0][1])
        self.assertIn("outcome=sweep_local_inspection_budget",self.stop_markers[1][1])
        partner.cache.GetAllPathableTiles.assert_not_called()

    def test_sweep_stops_on_manual_off_or_replaced_frame(self):
        """Suppress later cache work and stale dispatch even after a valid route was found."""
        for case in ("off","frame"):
            with self.subTest(case=case):
                self.setUp()
                original=self.failed_primary(False)
                run=self.bind_stop_decision(original.primary_reason)
                partner=self.sweep_partner(100,[400])
                self.local_tiles=[Tile(300)]

                def changed(destination,path):
                    """Invalidate the claim during native path construction."""
                    if case=="off":
                        self.stop_state.bEnabled=False
                    else:
                        self.stop_frame=object()
                    return self.build_blue(destination,path)

                self.native_build.side_effect=changed
                result=run(self.unit,original.failed_goal,1560,2,True,*original.remaining,partners=[partner])
                self.assertFalse(result[1])
                self.assertFalse(result[4])
                self.assertIsNone(self.stop_selection[0])
                self.assertIn("sweep_retry_controller_rejected",self.stop_markers[-1][1])
                self.assertFalse(self.claim_current(1,1560))
                partner.cache.GetAllPathableTiles.assert_not_called()

    def test_local_sweep_stop_has_precise_failure_and_no_unsafe_dispatch(self):
        """No progressing endpoint, hazards, costly paths or unknown contact keep the actual stop."""
        for case,reason in (
            ("backward","sweep_local_no_progress"),
            ("visited","sweep_local_no_safe_endpoint"),
            ("hazard","sweep_local_no_safe_endpoint"),
            ("endpoint_risk","sweep_local_no_safe_endpoint"),
            ("detonation","sweep_local_no_safe_endpoint"),
            ("unknown_detonation","sweep_local_no_safe_endpoint"),
            ("step_hazard","sweep_local_unsafe_step"),
            ("step_risk","sweep_local_exposure_rejected"),
            ("step_detonation","sweep_local_unsafe_step"),
            ("step_cost","sweep_local_native_path_rejected"),
            ("stale_cache","sweep_local_cache_unavailable"),
            ("contact_unknown","sweep_local_contact_rejected_-1_native_peek_unverified"),
            ("cover","sweep_local_explosive_or_cover_budget")):
            with self.subTest(case=case):
                self.setUp()
                original=self.failed_primary(alternative_available=False)
                self.local_tiles=[Tile(500)]
                visited=()
                if case=="backward": self.local_tiles=[Tile(-100),Tile(-500)]
                if case=="visited": visited=(Tile(500),)
                if case=="hazard": self.hazard_tiles.add(500)
                if case=="endpoint_risk": self.risk[500]=4
                if case in ("detonation","unknown_detonation","step_detonation"):
                    marked=200 if case=="step_detonation" else 500
                    self.local_hazards=NS(ReadDelayedRisk=lambda tile:(
                        (0,0,0,0) if case=="unknown_detonation" and tile==marked else
                        (5,5,0,1) if tile==marked else (0,0,0,1)))
                run=self.bind_stop_decision(original.primary_reason,visited=visited)
                if case=="step_hazard": self.hazard_tiles.add(200)
                if case=="step_risk": self.risk[200]=4
                if case=="step_cost": self.cost_read.side_effect=lambda tile:6 if tile==200 else self.cost(tile)
                if case=="stale_cache": self.cache.GetCacheOriginAndMaxCost.side_effect=lambda:(Tile(100),5)
                if case=="contact_unknown":
                    self.mobility=8
                    self.local_tiles=[Tile(800)]
                    self.route.fixture.unknown_los=True
                if case=="cover": self.cover[200]=1
                plan,path,score,*_=run(self.unit,original.failed_goal,1560,2,True,*original.remaining)
                self.assertEqual([],path)
                self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
                self.assertIn("outcome="+reason,self.stop_markers[-1][1])
                danger=case in ("hazard","endpoint_risk","detonation","step_hazard","step_risk","step_detonation")
                self.assertEqual([99] if danger else [],self.risk_actors)
                self.assertEqual([-1200,1100,12000],[c.args[2] for c in self.solver.call_args_list])
                recorder,logs,_=self.no_plan.recorder(5)
                self.assertTrue(self.no_plan.emit_stop(recorder,self.stop_markers[-1][1],score,plan))
                self.assertIn("|kind=autoplay_stop|",logs[0])
                self.assertIn(reason,logs[1])

    def test_risk_belongs_to_a_complete_sample_for_one_actor(self):
        """Only fully rejected ranked routes and positive danger count. Check movement first."""
        primary=self.failed_primary(False)
        decide=self.bind_stop_decision(primary.primary_reason)
        self.local_tiles=[Tile(400)]
        for index,(danger,unknown,partner,expected,move) in enumerate((
            ([],[],[],[],400), ([400],[],[300],[],300), ([300],[400],[300],[100],None),
            ([200],[],[300],[99,100],None), ([200],[400],[],[],None))):
            with self.subTest(case=index):
                self.stop_history=1560+index
                self.stop_frame=object()
                self.hazard_tiles.clear()
                self.hazard_tiles.update(danger)
                self.unknown_tiles.clear()
                self.unknown_tiles.update(unknown)
                partners=[self.sweep_partner(100,partner)] if partner else []
                result=decide(self.unit,primary.failed_goal,self.stop_history,2,True,
                              *primary.remaining,partners=partners)
                self.assertEqual(expected,list(self.risk_actors))
                self.assertEqual([move] if move else [],result[1][-1:])
                self.assertEqual(31 if move else 2,result[2])

    def test_risk_excludes_partial_search_and_native_failures(self):
        """A proven unsafe endpoint alone cannot compensate for a missing ranked path."""
        owner=self.bind_stop_planner()()
        valid=owner.HasUnsafeSweep
        trace=owner.Trial.Trace
        self.assertFalse(valid())
        owner.SweepSampled=3
        trace.UnsafeEnds=1
        trace.Ranked=2
        owner.SweepProbed=trace.UnsafePaths=1
        self.assertFalse(valid())
        owner.SweepProbed=2
        self.assertFalse(valid())
        trace.UnsafePaths=2
        self.assertTrue(valid())
        trace.bIncomplete=True
        self.assertFalse(valid())

    def test_local_sweep_sampling_and_probe_caps(self):
        """A long native cache list and repeated build failures cannot exceed the declared work cap."""
        original=self.failed_primary(alternative_available=False)
        self.mobility=200
        # The cache order need not follow a straight line. Put nine distinct
        # progressing endpoints at sampled indices, with non-progressing
        # filler tiles, so the test actually reaches the six-build cap.
        self.local_tiles=[Tile(-i*100) for i in range(1,151)]
        for sample in range(9):
            self.local_tiles[sample*149//47]=Tile((sample+2)*100)
        run=self.bind_stop_decision(original.primary_reason)
        self.native_build.side_effect=lambda *_:False
        plan,path,score,*_=run(self.unit,original.failed_goal,1560,2,True,*original.remaining)
        self.assertEqual([],path)
        self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
        self.assertEqual(6,self.native_build.call_count)
        self.cache.GetAllPathableTiles.assert_called_once()
        self.assertIn("sweep_local_sampled=48 sweep_local_probes=6",self.stop_markers[-1][1])
        self.assertIn("sweep_ranked=9 ", self.stop_markers[-1][1])
        self.assertEqual([],self.risk_actors)
        self.assertIn("outcome=sweep_local_native_path_rejected",self.stop_markers[-1][1])
        self.assertEqual(3,self.solver.call_count)

    def test_local_sweep_requires_two_actual_native_failures(self):
        """A malformed native result or a successful query with rejected safety is not a double failure."""
        for case in ("first_invalid","second_invalid","second_unsafe"):
            with self.subTest(case=case):
                self.setUp()
                original=self.failed_primary(alternative_available=case=="second_unsafe")
                self.local_tiles=[Tile(500)]
                if case=="second_invalid":
                    def malformed(unit,start,goal,path,flag):
                        """Controlled successful A* call with no usable path."""
                        self.assertEqual(12000,goal)
                        path[:]=[Tile(0)]
                        return True
                    self.solver.side_effect=malformed
                run=self.bind_stop_decision("sweep_native_path_invalid_result" if case=="first_invalid"
                                            else original.primary_reason)
                if case=="second_unsafe": self.hazard_tiles.add(200)
                plan,path,score,*_=run(self.unit,original.failed_goal,1560,2,True,*original.remaining)
                self.assertEqual([],path)
                self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
                self.cache.GetAllPathableTiles.assert_not_called()
                self.assertNotIn("sweep_local_sampled=",self.stop_markers[-1][1])
                self.assertEqual(3,self.solver.call_count)

    def test_local_sweep_prefers_ranked_safe_path_and_spends_shared_budget(self):
        """Best endpoint fails the full path; the next safe option uses the same checks and memory."""
        self.bind_stop_planner()
        self.local_tiles=[Tile(t) for t in (300,400,500)]
        tempo=self.route.tempo_memory(Tile(-1200),Tile(500),unit_id=99)
        candidates=previous.RouteCandidateArray()
        sampled,reason=self.local_collect(self.unit,self.cache,5,Tile(1100),Tile(12000),Tile(-1200),
            UCArray(),UCArray(),self.enemies,UCArray(),UCArray(),tempo,1,None,candidates,0,"")
        self.assertEqual((3,"sweep_local_candidates_ready"),(sampled,reason))
        self.assertEqual([400,300],[c.Destination for c in candidates])
        self.hazard_tiles.add(-100)

        def alternate_path(destination,path):
            """The top-ranked endpoint is safe but its actual path crosses a hazard."""
            if destination==400:
                path[:]=[Tile(0),Tile(100),Tile(-100),Tile(400)]
                return True
            return self.build_blue(destination,path)

        self.native_build.side_effect=alternate_path
        result=self.local_step(self.unit,self.visualizer,Tile(1100),Tile(12000),Tile(-1200),
            UCArray(),UCArray(),self.enemies,UCArray(),UCArray(),self.enemies,UCArray(),True,"snapshot",
            tempo,1,None,1024,128,512,64,6,UCArray(),0,"","",0,0)
        self.assertTrue(result[0])
        self.assertEqual([0,100,200,300],result[6])
        self.assertLess(result[1],1024)
        self.assertLess(result[2],128)
        self.assertLess(result[4],64)
        self.assertEqual((3,2),result[-2:])
        self.assertEqual([400,300],[call.args[0] for call in self.native_build.call_args_list])
        # An empty work pool is never replenished by a fresh cache scan.
        self.cache.GetAllPathableTiles.reset_mock()
        result=self.local_step(self.unit,self.visualizer,Tile(1100),Tile(12000),Tile(-1200),
            UCArray(),UCArray(),self.enemies,UCArray(),UCArray(),self.enemies,UCArray(),True,"snapshot",
            tempo,1,None,1024,0,512,64,6,UCArray(),0,"","",0,0)
        self.assertFalse(result[0])
        self.assertEqual("sweep_local_inspection_budget",result[-3])
        self.assertEqual((0,0),result[-2:])
        self.cache.GetAllPathableTiles.assert_not_called()

    def test_squad_retry_rejects_a_native_blue_path_crossing_a_hazard(self):
        """The second A* may succeed while its actual cached route still fails validation."""
        original=self.failed_primary(alternative_available=True)
        run=self.bind_stop_decision(original.primary_reason)
        self.hazard_tiles.add(200)
        plan,path,score,*_=run(self.unit,original.failed_goal,1560,2,True,*original.remaining)
        self.assertEqual([],path)
        self.assertTrue(self.no_plan.stop_gate(best=score,have=plan))
        self.native_build.assert_called_once()
        self.assertIn("sweep_query=valid_start",self.stop_markers[-1][1])
        self.assertIn("outcome=sweep_unsafe_step",self.stop_markers[-1][1])

    def test_stop_retry_leaves_native_priorities_and_civilian_pressure_ahead(self):
        """Defer B until the actual squad has no constructive order."""
        original=self.failed_primary(alternative_available=True)
        run=self.bind_stop_decision(original.primary_reason)
        for veto in (dict(bCombatThreats=True),dict(CivilianMargin=0),dict(bAnyReadyObjective=True),
                     dict(bPatrolActive=True),dict(bSquadUrgentHealAvailable=True),dict(MeaningfulActionsThisTurn=1)):
            with self.subTest(veto=veto):
                self.assertFalse(run(self.unit,original.failed_goal,1560,2,True,*original.remaining,**veto)[1])
        self.assertFalse(run(self.unit,original.failed_goal,1560,41,True,*original.remaining)[1])
        self.assertFalse(run(self.unit,UCArray(),1560,2,True,*original.remaining)[1])
        self.assertEqual(2,self.solver.call_count)
        self.assertEqual([],self.stop_markers)
        self.stop_ap=1
        run(self.unit,original.failed_goal,1560,2,True,*original.remaining)
        self.assertEqual(2,self.solver.call_count)
        self.assertIn("outcome=sweep_retry_not_qualified",self.stop_markers[-1][1])

    def test_blocked_marker_recovers_clear_blue_or_preserves_no_plan(self):
        """Same marker and sample with/without an eligible clear alternative."""
        old=self.e2e(enabled=False)
        self.assertFalse(old.found)
        self.assertTrue(old.stop)
        self.assertEqual(1,self.solver.call_count)
        self.assertEqual(0,self.native_build.call_count)
        self.setUp()
        success=self.e2e()
        self.assertEqual((True,500,33.75,1,0),
                         (success.found,success.path[-1],success.score,success.routine,success.ticket))
        self.assertFalse(success.stop)
        self.assertEqual(99,success.selected[0].ObjectID)
        self.assertEqual(-1200,success.diagnostic[1])
        self.assertEqual([984,123,512],success.remaining)
        self.assertEqual(5,self.cover_read.call_count)
        self.assertEqual(2,self.solver.call_count) # original + one alternative A*
        self.native_build.assert_called_once()
        self.cache.GetAllPathableTiles.assert_not_called()
        self.assertIn("goal_source=map_objective_sweep_fallback",success.dispatch[0][1])
        self.assertIn("goal_x=1100 goal_y=0 goal_z=0",success.dispatch[0][1])
        self.assertIn("memory_goal_x=-1200",success.dispatch[0][1])
        self.assertIn("status=0 reason=clear_current_snapshot_only",success.dispatch[0][1])
        self.setUp()
        denied=self.e2e(rejected=True)
        self.assertFalse(denied.found)
        self.assertTrue(denied.stop)
        self.assertEqual([],denied.dispatch)
        self.assertEqual([967,120,509],denied.remaining)
        self.cover_read.assert_not_called()
        self.assertIn("goal=map_objective",denied.diagnostic[0])
        self.assertIn("sweep_fallback=sweep_contact_rejected_1",denied.diagnostic[0])
        self.assertIn("reason=no_qualified_route",denied.diagnostic[0])
        self.assertIn("gain_risk_rejected=1",denied.diagnostic[0])
        self.assertEqual(2,self.solver.call_count)
        self.native_build.assert_called_once()

    def test_real_first_blue_gate_preserves_native_action_reserve(self):
        """Use the actual ready-interaction and AP conditions before recovery eligibility."""
        choose=function_body(self.source,"ChooseMove")
        start=choose.index("if (bTempoCandidate && ChooseInteraction(")
        ready=choose[start:choose.index("if (RouteTempo != none && bInspectContact)",start)]
        start=choose.index("bSingleBlue = bTempoCandidate && !bSecondBlue")
        gate=choose[start:choose.index(";",start)+1]
        run=previous.compile_fragment("FirstBlue",
            "bTempoCandidate,bSecondBlue,UnitState,Ready",
            ready+gate+"return bSingleBlue;",
            dict(ChooseInteraction=lambda *_:self.ready,
                 ReadyObjectiveAction=NS(),ReadyObjectiveTarget=0,ReadyObjectiveScore=0))
        for context,second,ready,total,standard,moving,expected in (
                (True,False,False,2,2,2,True),(False,False,False,2,2,2,False),
                (True,True,False,2,2,2,False),(True,False,True,2,2,2,False),
                (True,False,False,1,2,2,False),(True,False,False,2,1,2,False),
                (True,False,False,2,2,1,False)):
            self.ready=ready
            unit=NS(NumActionPoints=lambda kind=None:standard if kind else total,
                    NumActionPointsForMoving=lambda:moving)
            actual=run(context,second,unit,ready)
            self.assertEqual(expected,actual)
            self.assertEqual(expected,self.scope("map_objective",True,actual,0,0))

    def test_production_scope_and_one_scan_contract(self):
        """One fallback after original route fallbacks, using the existing first-blue gate."""
        choose=function_body(self.source,"ChooseMove")
        call=choose.index("if (CanTryMapSweepFallback(")
        self.assertLess(choose.index("if (Path.Length < 2 && MemoryFallbackPath.Length > 1)"),call)
        self.assertLess(call,choose.index('MoveDiagnostic = MoveDiagnostic @ "reason=no_qualified_route"'))
        self.assertEqual(1,choose.count("GetAllPathableTiles("))
        self.assertEqual(1,choose.count("TryMapSweepFallback(UnitState,"))
        self.assertIn("bSingleBlue = bTempoCandidate && !bSecondBlue",choose)
        self.assertIn("UnitState.NumActionPoints('standard') >= 2",choose)
        self.assertIn("UnitState.NumActionPointsForMoving() >= 2",choose)
        self.assertIn("bTempoCandidate && ChooseInteraction(",choose)
        fallback=function_body(self.source,"TryMapSweepFallback")
        build=function_body(self.source,"BuildMapSweepFallbackPath")
        self.assertNotIn("GetAllPathableTiles(",fallback+build)
        self.assertEqual(1,build.count("BuildPathToTile("))
        self.assertEqual(1,build.count("static.BuildPath("))


if __name__=="__main__":
    unittest.main()
