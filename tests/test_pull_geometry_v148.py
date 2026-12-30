"""#524. Execute source geometry, real installed conditions, movement ranking and log analysis."""
import math
import os
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_aid_exposure_v94 as aid
import test_aid_choice_v140 as orders
import test_pull_bind_v147 as prior
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_routine_contact_budget_v55 import MISSION, compile_fragment
from test_ui_gating import CLASSES, function_body
from uc_math import load_uc_function

SOURCE = (CLASSES / "APX_PullGeometry.uc").read_text()
CHOOSE = function_body(MISSION.read_text(), "ChooseMove")


def tile(x, y=20, z=1):
    """Use a nonnegative tile in the test world."""
    return NS(X=x, Y=y, Z=z)


def key(t):
    """Copy the coordinates, even when the SDK reuses a temporary TTile."""
    return t.X, t.Y, t.Z


class Vector:
    """Supply world coordinates in native units with independently variable elevation."""

    def __init__(self, t):
        """Scale horizontal tiles by 96 and a test level by 64."""
        self.xyz = (96*t.X, 96*t.Y, 64*t.Z)
        self.tile = key(t)

    def __sub__(self, other):
        """Return the native 3D offset used by VSize."""
        return tuple(a-b for a, b in zip(self.xyz, other.xyz))


class Sites(UCArray):
    """Expose the native append index for the new neighborhood cache."""

    def AddItem(self, row):
        """Append one completed source row."""
        super().AddItem(row)
        return len(self)-1


def geometry(world, history, rules):
    """Adapt UC local defaults, loop syntax and native class construction only."""
    env = dict(UCArray=UCArray, XWORLD=world, XCOMHISTORY=history, TACTICALRULES=rules, NS=NS, Abs=abs, INDEX_NONE=-1,
               NewView=lambda:geometry(world, history, rules), eTeam_XCom="XCOM", CT_Standing="high",
               METERSTOUNITS=lambda meters:meters*64, VSize=lambda v:math.hypot(*v), Neighborhoods=Sites())
    defaults = {
        "PullLine": "Sight=NS();",
        "ProjectedLine": "Sight=NS();",
        "Obstruction": "Sight=NS(); Angle=0;",
        "ReadSites": ("Neighbor=NS(); Sites=NS(Cardinal=0,Diagonal=0,bShooterSpace=false,"
                      "bEffectSpace=false,bMissingFloor=false,bOccupied=false,bOtherLevel=false,Obstacle='');"),
    }
    for name, params in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{", SOURCE, re.S):
        body = function_body(SOURCE, name).replace("new class'APX_PullGeometry'", "NewView()")
        for axis in "XY":
            ident = "Neighbor." + axis
            value = "Sites.Origin." + axis
            body = body.replace(f"for ({ident} = {value} - 1; {ident} <= {value} + 1; ++{ident})",
                                f"for {ident} in range({value}-1,{value}+2)")
        args = ",".join(part.split()[-1] for part in params.split(",") if part.strip())
        fn = compile_fragment(name, args, defaults.get(name, "")+body, env)
        env[name] = FunctionType(fn.__code__, env)
    # UC fields and bound methods must share the same namespace.
    instance = NS(**env)
    for name, value in env.items():
        if isinstance(value, FunctionType) and value.__globals__ is env:
            setattr(instance, name, FunctionType(value.__code__, vars(instance)))
    return instance


class Map:
    """World and visibility doubles. They expose no action or tile selection functions."""

    def __init__(self):
        """Keep one open cardinal and seven occupied positions beside the source."""
        self.NumRebuilds = 0
        self.free = {(21,20,1)}
        self.walls, self.peeks, self.high, self.missing = set(), set(), set(), set()
        self.levels = {}
        self.reads = 0
        self.current = True
        self.radius = 30
        self.rules = NS(GetLocalClientPlayerObjectID=lambda:1, VisibilityMgr=self)
        self.GetPositionFromTileCoordinates = Vector

    def GetVisibilityInfo(self, source, target, info, index):
        """Use a directional current relationship or report missing data."""
        self.relation = source, target, index
        info.bVisibleGameplay = self.current
        return self.current is not None

    def GetActorsOnTile(self, t):
        """Count inspected neighbors and distinguish empty from occupied."""
        self.reads += 1
        return UCArray([] if key(t) in self.free else [object()])

    def GetFloorTileZ(self, t, unlimited):
        """Model the SDK's input-Z fallback, independent of actual floor presence."""
        return self.levels.get(key(t), t.Z)

    def IsFloorTile(self, t):
        """Distinguish a missing floor from a found floor at the input Z."""
        return key(t) not in self.missing

    def IsTileOutOfRange(self, t):
        """Reject a sample off the map."""
        return min(key(t)) < 0

    def CanSeeTileToTile(self, origin, t, info):
        """Return tile LOS separately from default-pose visibility."""
        info.bVisibleFromDefault = key(t) not in self.peeks
        return key(t) not in self.walls

    def GetCoverTypeForTarget(self, origin, destination, angle):
        """Report cover relative to the source, ignoring any stale tile LOS metadata."""
        return "high" if destination.tile in self.high else "none"


class PullGeometryTests(unittest.TestCase):
    """Combine the existing installed ability fixture with real geometry and planner methods."""

    def setUp(self):
        """Install the stock displacement and control under noncanonical names."""
        self.scene = s = aid.AidExposureTests()
        s.setUp()
        self.f = f = s.fx
        self.world = w = Map()
        self.unit, self.enemy = actor, enemy = f.mover, f.enemy
        enemy.TileLocation = tile(20)
        enemy.CanTakeCover = enemy.IsAlive = lambda:True
        enemy.GetVisibilityRadius = lambda:w.radius
        enemy.IsIncapacitated = lambda:False
        enemy.bRemoved = False
        for soldier, x in ((actor,25),(f.source,26),(f.other,27)):
            soldier.TileLocation = tile(x)
            soldier.GetTeam = lambda:"XCOM"
            soldier.IsEnemyUnit = lambda u:u is enemy
            soldier.bRemoved = soldier.bRemovedFromPlay = False
            soldier.IsConcealed = lambda:False
            soldier.NumActionPoints = lambda:1
        s.t.XWORLD = w
        s.t.APX_MissionPlanner.GetVisibleThreats = lambda observer, contacts:contacts.extend(f.visible)
        self.index = f.h.GetCurrentHistoryIndex()
        s.geometry = geometry(w, f.h, w.rules)
        s.t.APX_AidExposure = s.view()
        self.view = self.capture()
        self.geo = self.view.Geometry

    def capture(self):
        """Run capture from the known threats for this decision."""
        return self.scene.t.APX_AidExposure.CaptureMovement(self.f.source, self.index)

    def landing(self, mode=1, visible=False, maximum=96):
        """Open a new decision fixture after each map edit."""
        return self.capture().Geometry.Landing(self.enemy, self.unit, self.unit.TileLocation, mode, visible, maximum)

    def test_floor_and_occupancy(self):
        """Exercise ordinary neighbor, effect elevation and missing-floor evidence separately."""
        self.world.free.clear()
        self.assertEqual("occupied", self.landing())
        self.assertEqual("occupied", self.landing(2))
        self.world.free.add((21,20,1))
        self.world.levels[(21,20,1)] = 2
        self.assertEqual("wrong_floor", self.landing())
        self.world.levels[(20,20,1)] = 2
        self.assertEqual("wrong_floor", self.landing())
        self.world.levels.clear()
        self.world.levels[(20,20,1)] = 2
        self.assertEqual("no_space", self.landing())
        self.world.levels.clear()
        self.world.missing.add((21,20,1))
        self.assertEqual("floor_unknown", self.landing())

    def test_nonbinding_fallback(self):
        """Either visibility requirement vetoes fallback. The free neighbor alone cannot bind."""
        for problem, gate in (("walls","wall"),("peeks","peek"),("high","high_cover")):
            with self.subTest(filter=problem):
                blocked = getattr(self.world, problem)
                blocked.update(self.world.free)
                self.assertEqual(gate, self.landing())
                self.assertTrue(self.geo.CanDisplace(gate))
                self.assertEqual("visible_required", self.landing(2))
                self.assertEqual("visible_required", self.landing(1, True))
                blocked.clear()
        self.world.high.update(self.world.free)
        self.world.free.add((20,21,1))
        self.world.peeks.add((20,21,1))
        self.assertEqual("mixed", self.landing())

    def test_diagonal_and_real_followup_range(self):
        """A preferred diagonal can displace beyond control range even beside a fallback cardinal."""
        self.world.free = {(21,21,1)}
        self.assertEqual("outside_bind", self.landing())
        self.world.free.add((21,20,1))
        self.world.high.add((21,20,1))
        self.assertEqual("outside_bind", self.landing())
        self.scene.hold.AbilityTargetConditions[0].WithinRange = 136
        modified = self.capture()
        self.assertEqual(136, modified.Lanes[0].BindRange)
        self.assertTrue(modified.BeginMovement(self.unit, True))
        self.assertEqual(36, modified.MovementRisk(self.unit, self.unit.TileLocation, 0))
        self.world.high.clear()
        self.assertEqual("bind_possible", self.landing())
        self.assertEqual("outside_bind", self.landing(maximum=95))

    def test_declaration_ambiguity(self):
        """Unknown predicates, missing chains and unmapped Bind visibility remain distinct."""
        self.assertEqual("condition_unknown", self.landing(-1))
        self.assertEqual("bind_unknown", self.landing(maximum=-1))
        self.assertEqual("pull_only", self.landing(maximum=0))
        self.scene.hold.AbilityTargetConditions[-1].bCannotPeek = False
        self.assertEqual(-1, self.capture().Lanes[0].BindRange)
        self.scene.opener.AbilityShooterConditions[-1].RequireVisible = True
        self.assertEqual(2, self.capture().Lanes[0].ShooterMode)
        self.scene.opener.AbilityShooterConditions.pop()
        self.assertEqual(0, self.capture().Lanes[0].ShooterMode)
        self.scene.opener.AbilityTargetConditions[-1].bActAsSquadsight = True
        self.assertEqual(-1, self.capture().Lanes[0].ShooterMode)

    def test_world_distance_and_sight(self):
        """Test the 288 and 1152 limits and the extra distance of a different level."""
        for end, expected in ((tile(22),"too_close"),(tile(23),"projected"),(tile(32),"projected"),
                              (tile(32,20,2),"too_far"),(tile(33),"too_far"),(tile(-1),"stale")):
            with self.subTest(end=end):
                self.assertEqual(expected,self.geo.PullLine(self.enemy,self.unit,end,288,1152))
        self.world.radius = 4
        self.assertEqual("beyond_sight",self.geo.PullLine(self.enemy,self.unit,tile(23),288,1152))
        self.world.radius = 0
        self.assertEqual("sight_unknown",self.geo.PullLine(self.enemy,self.unit,tile(23),288,1152))

    def test_current_visibility_and_projected_peek(self):
        """Actual gameplay sight at the origin and estimates at a remote tile are distinct."""
        for value, expected in ((True,"current"),(False,"not_visible"),(None,"sight_unknown")):
            self.world.current = value
            self.assertEqual(expected,self.geo.PullLine(self.enemy,self.unit,self.unit.TileLocation,288,1152))
            self.assertEqual((21,12,self.index),self.world.relation)
        end = tile(26)
        self.world.high.add(key(end))
        self.world.peeks.add(key(end))
        self.assertEqual("projected",self.geo.PullLine(self.enemy,self.unit,end,288,1152))
        self.enemy.CanTakeCover = lambda:False
        self.assertEqual("blocked",self.geo.PullLine(self.enemy,self.unit,end,288,1152))
        self.assertEqual("occupancy_unknown",self.geo.Landing(self.enemy,self.unit,tile(21),1,False,96))
        self.unit.TileLocation = tile(21)
        self.assertEqual("vacancy_unknown",self.geo.Landing(self.enemy,self.unit,end,1,False,96))

    def test_reuse_and_invalidation(self):
        """Duplicate endpoints, another mover and Aid share one neighborhood, never another map."""
        v = self.view
        self.assertTrue(v.BeginMovement(self.unit, True))
        self.assertEqual(36, v.MovementRisk(self.unit, self.unit.TileLocation, 14))
        self.assertEqual(36, v.MovementRisk(self.unit, tile(26), 4))
        self.assertEqual(36, v.MovementRisk(self.unit, tile(26), 4))
        self.assertEqual(2, len(v.Positions))
        self.assertTrue(v.BeginMovement(self.f.source, True))
        self.assertEqual(48, v.MovementRisk(self.f.source, self.f.source.TileLocation, 48))
        cast = v.Capture(self.f.source, self.f.aid, self.f.visible, v)
        self.assertIs(cast.Geometry, v.Geometry)
        self.assertTrue(cast.Threatens(self.enemy, self.unit, self.unit.TileLocation))
        self.assertEqual(8, self.world.reads)
        self.world.NumRebuilds += 1
        self.assertFalse(v.CurrentDecision())
        self.assertEqual(4, v.MovementRisk(self.f.source, self.f.source.TileLocation, 4))
        self.assertIsNone(v.Capture(self.f.source,self.f.aid,self.f.visible,v))

    def test_snapshot_and_owner(self):
        """Same-index replacement, duty transfer and a different world cancel the comparison."""
        self.assertIsNone(self.scene.geometry.Open(self.index+1))
        self.assertTrue(self.geo.Owns(self.unit))
        with patch.object(self.unit,"GetAssociatedPlayerID",lambda:2):
            self.assertFalse(self.view.BeginMovement(self.unit,True))
            self.assertIsNone(self.scene.t.APX_AidExposure.CaptureMovement(self.unit,self.index))
        with patch.object(self.geo,"XWORLD",Map()):
            self.assertFalse(self.geo.Current())
        self.f.h.frames[-1] = object()
        self.assertFalse(self.view.CurrentDecision())

    def rank(self, end, before, after, gain=20, urgent=False, combat=True):
        """Join the real origin adjustment to sample pricing and the normal final-AP qualification."""
        start = CHOOSE.index("bPricePull =")
        origin = CHOOSE[start:CHOOSE.index("HealthFraction =",start)]
        start = CHOOSE.index("if (bPricePull)",CHOOSE.index("CandidateRisk = ExposureRisk(UnitState, Tile,",start))
        destination = CHOOSE[start:CHOOSE.index("if (Goal.bRangedFocusGoal",start)]
        start = CHOOSE.index("CandidateScore -= PathCost",start)
        destination += CHOOSE[start:CHOOSE.index("if (RoutineEndpointBlocked(",start)]
        destination = destination.replace("++GainRejected;", "").replace("continue;", "return false;")
        position = compile_fragment("PositionScore",
            "UnitState,Tile,GoalTile,bCombatGoal,VisibleEnemies,MeleeThreatReaches,ThreatWeights,MeasuredRisk=-1",
            function_body(MISSION.read_text(),"PositionScore"),
            dict(SquadPositionScore=lambda *_:0, OffensivePositionScore=lambda u,t,_:0 if t==u.TileLocation else gain,
                 TileDistance=lambda *_:0,ExposureRisk=Mock(side_effect=AssertionError("repeated exposure"))))
        env = dict(UnitState=self.unit, PullView=self.view, FMax=max, bCoverUrgent=urgent, EscapeWeight=0,
                   bSingleBlue=False, bCombatGoal=combat, iEmergencyRoute=0, PathCost=1, Hazard=NS(NeedsPoisonEscape=lambda _:False),
                   GoalTile=end, VisibleEnemies=self.f.visible, MeleeThreatReaches=(), ThreatWeights=(),
                   PositionScore=position,StandingCoverRisk=0,IsUsefulReposition=load_uc_function(MISSION,"IsUsefulReposition"))
        body = origin + destination.replace("class'APX_ChainRisk'.static.", "Chain.") + "return true;"
        return compile_fragment("Rank","Tile,CurrentRisk,CandidateRisk",
                                body.replace("default.MinimumPositionGain","1"),env)(end,before,after)

    def marker(self, path, proposed=True):
        """Collect the real controller marker before selection, as it appears in the mission report."""
        start = orders.MAIN.index("if (PullView != none && MissionRecorder != none)")
        body = orders.MAIN[start:orders.MAIN.index('if (MissionRecorder != none && InStr(',start)]
        rows = []
        compile_fragment("Record","CandidatePath,bCandidateMove",body,dict(UnitState=self.unit,
            MissionRecorder=NS(Marker=lambda kind,detail:rows.append((kind,detail))),PullView=self.view))(path,proposed)
        if not rows:
            return ""
        self.assertEqual(["pull_geometry"],[row[0] for row in rows])
        return rows[0][1]

    def report(self, details, choice="", revision="v148"):
        """Use the production parser and human summary, also with a different squad winner."""
        rows = [record(1,"start","revision=mission-report-"+revision),
                record(2,"decision",f"turn=12|history={self.index}"),
                record(3,"marker","kind=pull_geometry|details="+details)]
        if choice:
            rows.append(record(4,"chosen",choice))
        return prior.AidChainTests.analyze("\n".join(rows))

    def test_s9_last_point(self):
        """With two obstructed angles a modest change of cover no longer earns the last AP."""
        self.unit.TileLocation = tile(31,23)
        end = tile(30,23)
        self.world.current = False
        self.world.walls.add(key(end))
        self.assertTrue(self.rank(end,14.0727,4.2218,urgent=True))
        self.assertFalse(self.rank(end,14.0727,4.2218))
        decision, summary = self.report(self.marker(UCArray(),False),
            "kind=action|unit=11|ability=AidProtocol|target=12|accepted=True")
        proposal, = decision["pull_geometry"]
        self.assertEqual(("risk_veto",False), (proposal["scope"], proposal["matches_choice"]))
        self.assertEqual(("not_visible","blocked"),
                         (proposal["origin"]["sight"],proposal["end"]["sight"]))
        self.assertAlmostEqual(14.0727,proposal["origin"]["adjusted"])
        self.assertAlmostEqual(12.6,proposal["end"]["adjusted"])
        self.assertIn("landing=bind_possible floor=12.6 readiness=unverified",summary)
        self.assertEqual(8,self.world.reads)

    def test_observation_outside_combat(self):
        """A routine route outside range remains observational even with hidden contacts."""
        self.unit.TileLocation = tile(42)
        end = tile(36)
        self.assertTrue(self.rank(end,77,3.7,combat=False))
        self.assertFalse(self.view.ComparedMovers)
        details = self.marker(UCArray([self.unit.TileLocation,end]))
        decision,_ = self.report(details)
        proposal, = decision["pull_geometry"]
        self.assertEqual(("observation",None,False), (proposal["scope"],proposal["end"]["ordinary"],
                                                       proposal["matches_choice"]))
        self.assertEqual("too_far",proposal["origin"]["sight"])
        self.assertFalse(self.view.ComparedMovers)
        self.assertEqual(0,self.world.reads)

    def test_partner_premium_in_decision_and_report(self):
        """Apply one partner warning even above the floor, then verify the serialized pair."""
        end = tile(26)
        self.world.walls.add(key(end))
        self.view.Paired = NS(Begin=lambda _:None, Cost=lambda u,t,source:18 if t == u.TileLocation and source else 0)
        self.assertTrue(self.rank(end,77,4))
        self.assertEqual(95, self.view.MovementRisk(self.unit,self.unit.TileLocation,77))
        details = self.marker(UCArray([self.unit.TileLocation,end]))
        choice = "kind=move|unit=12|move_planner=mission|x=26|y=20|z=1|accepted=True"
        decision, _ = self.report(details,choice)
        sample, = decision["pull_geometry"]
        self.assertEqual((18,95),(sample["origin"]["pair_cost"],sample["origin"]["adjusted"]))
        self.assertNotIn("pair_cost",sample["end"])
        self.assertNotIn("pull_geometry",self.report(details.replace("origin_pair_cost=18","origin_pair_cost=36"),choice)[0])

    def test_proposal_and_damaged_evidence(self):
        """A different actor, endpoint, revision or malformed row cannot claim this movement."""
        end = tile(26)
        self.world.walls.add(key(end))
        self.assertTrue(self.rank(end,77,4))
        path = UCArray([self.unit.TileLocation,end])
        details = self.marker(path)
        choice = "kind=move|unit=12|move_planner=mission|x=26|y=20|z=1|accepted=True"
        decision,summary = self.report(details,choice)
        sample, = decision["pull_geometry"]
        self.assertEqual((True,36,77), (sample["matches_choice"],sample["origin"]["floor"],
                                         sample["origin"]["adjusted"]))
        self.assertIn("sight=blocked",summary)
        self.assertNotEqual("matched_result",decision["status"])
        for different in (choice.replace("12","11"),choice.replace("x=26","x=27"),
                          choice.replace("mission","rescue")):
            self.assertFalse(self.report(details,different)[0]["pull_geometry"][0]["matches_choice"])
        self.assertNotIn("pull_geometry",self.report(details,choice,"v147")[0])
        for old,new in (("unit=12","unit=12 unit=12"), ("history=2","history=3"),
                        ("ready=unverified","ready=yes"), ("end_sight=blocked","end_sight=current"),
                        ("origin_floor=36","origin_floor=nan"), ("end_pull=101","end_pull=0"),
                        ("end_enemy=21","end_enemy=22"), ("origin_base=77","origin_base=-1"),
                        ("origin_link=102","origin_link=0"), ("end_chain=declared","end_chain=link_unknown"),
                        ("end_landing=bind_possible","end_landing=occupied")):
            with self.subTest(field=old):
                self.assertIn(old,details)
                self.assertNotIn("pull_geometry",self.report(details.replace(old,new),choice)[0])
        self.assertEqual("",self.marker(UCArray([self.unit.TileLocation,tile(29)])))

    def test_landing_downgrades_aid(self):
        """A real high-cover fallback is worth only displacement to a player choosing Aid."""
        self.world.high.update(self.world.free)
        v = self.view.Capture(self.f.source,self.f.aid,self.f.visible,self.view)
        self.assertTrue(v.Threatens(self.enemy,self.unit,self.unit.TileLocation))
        self.assertEqual((101,0,3.6,"high_cover"), (v.PullID,v.BindID,v.Bonus,v.LandingGate))
        self.scene.opener.AbilityTargetEffects[0].RequireVisibleTile = True
        fresh = self.capture()
        blocked = fresh.Capture(self.f.source,self.f.aid,self.f.visible,fresh)
        self.assertFalse(blocked.Threatens(self.enemy,self.unit,self.unit.TileLocation))
        self.assertEqual(0,blocked.Bonus)

    def test_aid_analyzer_version(self):
        """In v148 retain the link when geometry prevents the higher control premium."""
        scene = prior.AidChainTests()
        scene.setUp()
        raw = scene.report(scene.choose(37.2)).replace("v147","v148")
        raw = raw.replace("origin_landing=bind_possible","origin_landing=high_cover")
        raw = raw.replace("origin_bind=102","origin_bind=0").replace("origin_control_value=7.2","origin_control_value=2.4")
        choice,summary = scene.analyze(raw)
        before,after = choice["pull_control"]["samples"]
        self.assertEqual((102,None,2.4),(before["linked_ability"],before["bind"],before["control_value"]))
        self.assertEqual((102,7.2),(after["bind"],after["control_value"]))
        self.assertIn("landing=high_cover",summary)
        for changed in (raw.replace("high_cover","unknown"),raw.replace("origin_bind=0","origin_bind=102"),
                        raw.replace("origin_landing=high_cover",""),raw.replace("v148","v147")):
            self.assertNotIn("pull_control",scene.analyze(changed)[0])

    def dispatcher(self, path):
        """Run MakeDecision's live frame, actor and ability checks through the native move boundary."""
        t = self.f.t
        rules = self.world.rules
        offer = orders.offer(105)
        move = NS(ObjectID=105,bRemoved=False,OwnerStateObject=self.unit.GetReference())
        self.f.objects[105] = move
        rules.GetCachedUnitActionPlayerRef = lambda:orders.ref(1)
        def cache(unit, row):
            """Return the native player's single available action in this frame."""
            row.UnitObjectRef = unit
            row.LastUpdateHistoryIndex = self.index
            row.AvailableActions = UCArray([offer])
            return True

        rules.GetGameRulesCache_Unit = cache
        approach = orders.orders.comparison(self.world,XCOMHISTORY=self.f.h,TACTICALRULES=rules,
            Squad=NS(IsLocalSoldier=lambda u,p:u.GetAssociatedPlayerID()==p))
        current = compile_fragment("CurrentFireDecision","HistoryIndex,PlayerID",
            function_body(orders.aid.CONTROLLER,"CurrentFireDecision"),dict(WorldInfo=NS(Pauser=None),
            TACTICALRULES=rules,IsCurrentAidDecision=t.IsCurrentAidDecision))
        self.unit.GetVisualizer = lambda:self.unit
        self.send = Mock(return_value=True)
        env = dict(vars(t),CurrentFireDecision=current,PlayerRef=orders.ref(1),FocusHistoryIndex=self.index,
                   PullView=self.view,Approach=approach,RepeatRisk=None,ConeReview=None,ConeTeam=None,
                   BestUnit=self.unit,BestAction=offer,BestTargetIndex=-1,BestPath=path,BestMovePlanner="mission",
                   bArea=False,bMove=True,bSelectedRoute=False,AidTiming=None,DecisionInterval=0.1,
                   MissionRecorder=None,BestLocations=[], OrderGuard=None, PermitSubmission=lambda *_:True,
                   PC=NS(m_kPathingPawn=NS(ClearAllWaypoints=lambda:None),GameStateMoveUnitSingle=self.send))
        main = orders.MAIN
        start = main.index("if (!bEnabled || (PullView")
        gate = main[start:orders.orders.mobility_start()]
        start = main.index("MoveAPBefore = BestUnit.NumActionPoints();",start)
        call = main[start:main.index(";",main.index("bSuccess = PC.GameStateMoveUnitSingle",start))+1]
        return compile_fragment("Dispatch","RejectedContactFrame=None",gate+call,env)

    def test_player_choice_to_native_order(self):
        """An evaluated safe step is submitted once for the soldier, never for the enemy."""
        end = tile(33)
        self.assertTrue(self.rank(end,40,4))
        path = UCArray([self.unit.TileLocation,end])
        execute = self.dispatcher(path)
        with patch.object(self.unit,"GetAssociatedPlayerID",lambda:2):
            execute()
        with patch.object(self.f.objects[105],"OwnerStateObject",orders.ref(21)):
            execute()
        with patch.object(self.world,"NumRebuilds",1):
            execute()
        with patch.object(self.world.rules,"GetCachedUnitActionPlayerRef",lambda:orders.ref(2)):
            execute()
        self.send.assert_not_called()
        execute()
        self.send.assert_called_once()
        self.assertIs(self.unit,self.send.call_args.args[0])
        self.assertEqual(path,self.send.call_args.args[1])
        self.assertEqual(tile(20),self.enemy.TileLocation)
        self.assertEqual(tile(25),self.unit.TileLocation)

    def test_incomplete_knowledge_preserves_ordinary_aid(self):
        """Missing visibility or floor data cannot certify a safe target or a full control bonus."""
        self.f.exposed = {self.unit.TileLocation.X:25}
        self.scene.t.APX_MissionPlanner.ThreatRiskAtTile = lambda u,e,t:self.f.exposed[t.X]
        v = self.view.Capture(self.f.source,self.f.aid,self.f.visible,self.view)
        self.world.current = None
        self.assertEqual(35,v.RiskAt(self.unit,self.unit.TileLocation,self.f.visible))
        self.assertEqual(0,v.Bonus)
        self.world.current = True
        self.world.missing.update(self.world.free)
        self.assertEqual(35,v.RiskAt(self.unit,self.unit.TileLocation,self.f.visible))
        self.assertEqual(0,v.Bonus)

    def test_loaded_weight_and_declared_range(self):
        """One link provides the same base weight in movement and on the defense scale."""
        v = self.view
        self.assertEqual((12,36),(v.Consequence(False),v.Consequence(True)))
        self.assertEqual(0.2 * v.Consequence(True),v.ControlValue(20,True))
        self.assertEqual(-1,v.FollowupRange(-1,UCArray(),UCArray()))
        self.assertFalse(self.geo.CanDisplace("wrong_floor"))
        self.assertTrue(self.geo.CanDisplace("outside_bind"))
        self.assertTrue(self.geo.CanDisplace("bind_unknown"))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativeGeometryTests(unittest.TestCase):
    """Check stock native interfaces and assumptions against the user's private installation."""

    def test_available_and_preferred_spaces(self):
        """The neighbor test and relocation use distinct elevation comparisons and pose filters."""
        read = aid.AidSDKTests.read
        shooter = function_body(read("X2Condition_UnblockedNeighborTile"),"CallMeetsCondition")
        self.assertLess(shooter.index("RequireVisible"),shooter.index("HasBindableNeighborTile"))
        self.assertIn("FindAvailableNeighborTile(",shooter)
        ordinary = function_body(read("Helpers"),"FindAvailableNeighborTile")
        weighted = function_body(read("XComGameState_Unit"),"FindAvailableNeighborTileWeighted")
        self.assertIn("World.GetFloorTileZ(HomeTile, false)",ordinary)
        self.assertIn("== TileLocation.Z",weighted)
        self.assertIn("CardinalScore > BestCardinalScore",weighted)
        for body in (ordinary,weighted):
            self.assertIn("GetActorsOnTile(",body)
            self.assertIn("TileActors.Length == 0",body)
        valid = function_body(read("X2Effect_GetOverHere"),"IsTileValidForBind")
        for field in ("CanSeeTileToTile","bVisibleFromDefault","GetCoverTypeForTarget","!= CT_Standing"):
            self.assertIn(field,valid)
        for action in ("FindAvailableNeighborTile", "HasBindableNeighborTile", "SetVisibilityLocation",
                       "GameStateMoveUnitSingle", "ActivateAbility", "SYNC_RAND"):
            self.assertNotIn(action,SOURCE)

    @unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT") and os.environ.get("APX_SDK_CONFIG_ROOT"),
                         "requires game and SDK configs")
    def test_installed_limits_and_visibility(self):
        """Verify both configuration files and the actual visibility declarations for these examples."""
        viper = aid.AidSDKTests.read("X2Ability_Viper")
        opener = function_body(viper,"CreateGetOverHereAbility")
        bind = function_body(viper,"CreateBindAbility")
        for body in (opener,bind):
            self.assertIn("bRequireGameplayVisible = true",body)
        for clause in ("bCannotPeek = true","bRequireNotMatchCoverType = true","TargetCover = CT_Standing"):
            self.assertNotIn(clause,opener)
            self.assertIn(clause,bind)
        for var in ("APX_GAME_CONFIG_ROOT","APX_SDK_CONFIG_ROOT"):
            config = (Path(os.environ[var])/"DefaultGameData_SoldierSkills.ini").read_text(encoding="latin1")
            for key_,value in (("GET_OVER_HERE_MIN_RANGE",288),("GET_OVER_HERE_MAX_RANGE",1152),("BIND_RANGE",96)):
                self.assertEqual([str(value)],re.findall(rf"^{key_}\s*=\s*(\d+)",config,re.M))
