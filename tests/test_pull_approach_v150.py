"""#530. Run actual conditional approach, cost, geometry, impact, ranking and report methods."""
from copy import copy
import math
import os
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_bind_impact_v149 as base
import test_flank_shot_geometry as effects
import test_flank_route as terrain
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / "APX_PullApproach.uc").read_text()
tile, key, ref = base.prior.tile, base.prior.key, base.ref
reader = base.prior.LOG.EVIDENCE
FIELDS = ",".join(re.findall(r"^var (?:private|privatewrite) [\w<>]+ ([\w, ]+);",SOURCE,re.M))


def new_route():
    """Initialize a fresh native route output."""
    return NS(Destination=None,Tiles=UCArray(),Cost=0,Spent=0)


def adapt(name, body):
    """Translate scalar out parameters, defaults, structure copies and known UC loop syntax."""
    defaults = dict(ReadMove="Found=none;",SourceStatus="FixedValue=NS();",Budget="Row=NS(Required=0);",
                    OrdinaryPoints="Points=UCArray();",PlainPath="Data=NS();",Solve="Data=NS();",
                    Probe="Route=NewRoute();")
    body = body.replace("class'X2CharacterTemplateManager'.default.", "Character.")
    body = body.replace("class'X2Ability_DefaultAbilitySet'.default.", "DefaultAbilities.")
    body = re.sub(r"class'(\w+)'\.(?:static|const)\.", r"\1.", body)
    body = body.replace("for (Index = 1; Index < Route.Tiles.Length; ++Index)",
                        "for Index in range(1,Route.Tiles.Length)")
    body = body.replace("for (Index = 0; Index < Routes.Length; ++Index)", "for Index in range(len(Routes))")
    for sequence in ("ExcludeEffects", "RequireEffects"):
        body = body.replace(f"for (Index = 0; Index < Effects.{sequence}.Length; ++Index)",
                            f"for Index in range(Effects.{sequence}.Length)")
    for axis in "XY":
        body = body.replace(f"for ({axis} = -1; {axis} <= 1; ++{axis})",f"for {axis} in range(-1,2)")
    body = body.replace("Route.Destination = Source.TileLocation;", "Route.Destination = Copy(Source.TileLocation);")
    body = body.replace("Status = APX_FlankForecast.ReadCost(", "Status, Row.Required = APX_FlankForecast.ReadCost(")
    body = body.replace("Status = APX_FlankForecast.ReadMovementCost(",
                        "Status, Route.Spent = APX_FlankForecast.ReadMovementCost(")
    body = body.replace("Route.Tiles, false, Route.Cost)", "Route.Tiles, false, Route)")
    body = body.replace("DetailHeader", "Detail")
    fields = FIELDS if name != "Evidence" else FIELDS.replace(",Detail","")
    return "global "+fields+";" + defaults.get(name,"") + body


def plans(f):
    """Bind the production class to actual cost and terrain readers and native map doubles."""
    t = f.t
    intel = NS(CanPlanAtTile=lambda *_:True, FullIntel=True)
    ground = compile_fragment("ReadTile","World,OwnUnit,Enemy,Tile,Data",
        function_body(terrain.SOURCE.read_text(),"ReadTile").replace("class'APX_FullIntel'.static.","Intel.")
        .replace("class'APX_FullIntel'.default.EnableFullIntel","Intel.FullIntel")
        .replace("class'APX_FlankForecast'.const.",""),dict(Supported=1,Blocked=0,Unknown=-1,Intel=intel))
    env = dict(NativeClasses=t.scene.facts.uc["NativeClasses"], X2Condition_UnitEffects=lambda condition:condition,
               XWORLD=t.world,XCOMHISTORY=t.f.h,XComGameState_Ability=lambda x:x,XComGameState_Player=lambda x:x,
               X2PathSolver=NS(BuildPath=f.solve,GetPathPointsFromPath=f.points), APX_PullGeometry=t.geo,
               APX_FlankForecast=NS(**f.flank.env),Character=f.flank.standard_ap,
               APX_EnemyKnowledge=NS(HasPlayerInputTrigger=lambda template:template.trigger),
               APX_FlankRoute=NS(ReadTile=ground,CanEndMoveFlag=terrain.CAN_END_MOVE),
               DefaultAbilities=NS(ImmobilizedValueName="fixed"),Max=max,FMin=min,Abs=abs,eStat_Mobility="mobility",
               eTraversal_Normal="walk",INDEX_NONE=-1,Budgets=UCArray(),Tried=UCArray(),Routes=UCArray(),
               Reads=0,bScanned=False,Move=None,Detail="",NS=NS,NewRoute=new_route,Copy=copy,UCArray=UCArray)
    instance = NS(**env)
    for name, params in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{",SOURCE,re.S):
        args = ",".join(part.split()[-1] for part in params.split(",") if part.strip())
        fn = compile_fragment(name,args,adapt(name,function_body(SOURCE,name)),env)
        setattr(instance,name,FunctionType(fn.__code__,vars(instance)))
    return instance


class ApproachTests(unittest.TestCase):
    """Use one supported straight path, with all other directions initially unresolved."""

    def setUp(self):
        """Install both native costs and the existing renamed pull/Bind chain."""
        self.fixture = base.BindTests()
        self.fixture.setUp()
        self.t = t = self.fixture.t
        stock = effects.FlankShotGeometryTests()
        stock.setUp()
        self.flank = f = stock.fixture
        f.env["ReadShotEffectCondition"] = stock.env["ReadShotEffectCondition"]
        self.s,self.e,self.w = s,e,w = t.unit,t.enemy,t.world
        self.s.TileLocation = tile(41)
        self.s.hp = 2
        self.controlling = NS(ObjectID=31,bRemoved=False,GetCooldown=lambda name:self.global_turns.get(name,0))
        self.global_turns = {}
        t.f.objects[31] = self.controlling
        e.ControllingPlayer = ref(31)
        e.ControllingPlayerIsAI = lambda:True
        e.IsAbleToAct = lambda:True
        e.IsUnitAffectedByEffectName = lambda _:False
        e.NumActionPoints = lambda:0
        e.StunnedActionPoints = 0
        e.GetUnitValue = lambda *_:False
        e.GetCurrentStat = lambda name:10 if name=="mobility" else 0
        self.foot = NS(UnitSize=1,bCanUse_eTraversal_Normal=True,bCanUse_eTraversal_Flying=False)
        e.GetMyTemplate = lambda:self.foot
        f.move_template = NS(**(vars(base.pull.template("Walk")) | vars(f.move_template)))
        f.move_template.AbilityTargetStyle.IsA = lambda kind:kind=="X2AbilityTarget_Path"
        f.move_template.trigger = True
        t.scene.install(103,f.move_template,None)
        f.move_template.Hostility = "move"
        self.pull, self.hold, self.move = (t.f.objects[i] for i in (101,102,103))
        self.pull.iCooldown = self.hold.iCooldown = self.move.iCooldown = 0
        t.scene.opener.AbilityCosts = UCArray([f.action_cost])
        t.scene.opener.trigger = True
        self.paths = {(25,20,1):([tile(i) for i in range(20,26)],5)}
        self.solver = Mock(side_effect=self.build)
        self.solve = self.solver
        self.obstacles,self.blockers = set(),set()
        w.IsTileBlockedByUnitFlag = w.AreOtherUnitsOnTile = lambda pos,ignore:key(pos) in self.blockers
        w.CanUnitsEnterTile = lambda pos:key(pos) not in self.obstacles
        w.IsWaterTile = w.TileContainsAcid = lambda _:False
        w.GetTileData = self.data
        w.GetActorsOnTile = self.actors
        w.free = {(26,20,1),(21,20,1)}
        self.traversal = "walk"
        self.height = {}
        t.scene.new_approach = lambda:plans(self)
        t.scene.t.APX_AidExposure = t.scene.view()
        t.view = t.capture()
        self.a = t.view.PlansFor(e)

    def data(self,pos,output):
        """Supply an ordinary flat tile or independently change its supported floor height."""
        output.StaticFlags = terrain.CAN_END_MOVE
        output.DynamicWorldFlags = 0
        output.FloorData = NS(RampDirection=0,FloorLocation=NS(Z=self.height.get(key(pos),0)))

    def actors(self,pos,ignore=False):
        """Ignore only the vacating unit. Objects on the floor remain."""
        if ignore and pos in (self.s.TileLocation,self.e.TileLocation):
            return UCArray()
        return UCArray([] if key(pos) in self.w.free else [object()])

    def build(self,enemy,start,end,output,limit,route):
        """Only read known paths. Capture the number of solver calls and the active source."""
        self.assertIs(enemy,self.e)
        self.assertEqual(tile(20),start)
        self.assertFalse(limit)
        if key(end) not in self.paths:
            return False
        tiles,route.Cost = self.paths[key(end)]
        output.extend(tiles)
        return True

    def points(self,enemy,tiles,out):
        """Model native unit path points without a movement controller or AI behavior object."""
        out.extend(NS(Traversal=self.traversal,Phasing=False) for _ in tiles)

    def evaluate(self,target,view=None):
        """Request the current installed cost, sight and landing for one projected position."""
        return (view or self.a).Evaluate(self.s,target,101,102,288,1152,1,False,96)

    def test_budget(self):
        """Zero leftover AP does not preclude the next nominal allocation of two."""
        a = self.a
        self.assertIs(self.move,a.ReadMove())
        self.assertIs(self.pull,a.Installed(101))
        self.assertIs(a,self.t.view.PlansFor(self.e))
        self.assertEqual(("candidate",0,2),(a.SourceStatus(),a.ObservedAP,a.FreshAP))
        budget = a.Budget(101,102)
        self.assertEqual(("candidate",1,0,0,0),
            (budget.Gate,budget.Required,budget.Personal,budget.Shared,budget.BindWait))
        self.assertTrue(a.ReadyPair(101,102,2))
        self.assertFalse(a.ReadyPair(101,102,40))
        with patch.object(budget, 'BindWait', 1):
            self.assertFalse(a.ReadyPair(101,102,2))
        self.assertEqual("bind_possible",self.evaluate(tile(36)))
        self.assertEqual(24,self.solver.call_count)
        self.assertEqual(1,len(a.Budgets))

    def test_off_axis_probes_share_the_same_read_limit(self):
        """Unusable axial tiles leave exactly four reads. No probe runs after the 24th query."""
        a = self.a
        a.RouteGap = "path_unconfirmed"
        def solve(soldier, route):
            """Model four tiles rejected before the native solver, then record actual query costs."""
            if len(a.Tried) > 4:
                a.Reads += 1
            return "path_unconfirmed"
        a.Solve = Mock(side_effect=solve)
        a.Scan(self.s)
        self.assertEqual((24, 28), (a.Reads, a.Solve.call_count))
        self.assertIn((14,19,1), [key(t) for t in a.Tried])
        a.Probe(self.s, 1, 0, 9)
        self.assertEqual(24, a.Reads)

    def test_unavailable_sources_and_costs(self):
        """Refuse owner changes, nonordinary movement and depleted prospective allocations."""
        a = self.a
        for obj, field, value, reason in (
                (self.foot,"bCanUse_eTraversal_Flying",True,"source_unknown"),
                (self.e,"ControllingPlayerIsAI",lambda:False,"source_unknown"),
                (self.e,"StunnedActionPoints",1,"insufficient_ap"),
                (self.e,"IsAbleToAct",lambda:False,"immobile"),
                (self.move,"bRemoved",True,"move_unknown"),
                (self.move,"OwnerStateObject",ref(12),"move_unknown"),
                (self.move,"iCooldown",1,"move_unknown")):
            with self.subTest(field=field),patch.object(obj,field,value):
                self.assertEqual(reason,a.SourceStatus())
        def held(name,value):
            """Model the unit-value gate even with nonzero mobility."""
            value.fValue=1
            return name=="fixed"

        with patch.object(self.e,"GetUnitValue",held):
            self.assertEqual("immobile",a.SourceStatus())
        with patch.object(self.pull,"GetMyTemplate",lambda:None):
            self.assertIsNone(a.Installed(101))
            self.assertEqual("pull_unknown",a.ReadBudget(102,NS(PullID=101)))
        with patch.object(self.flank.action_cost,"iNumPoints",2):
            self.assertEqual("insufficient_ap",a.ReadBudget(102,NS(PullID=101,Required=0)))
        self.solver.assert_not_called()

    def test_cooldowns(self):
        """Do not decrement a shared or local counter, or spend the Bind-only point on the pull."""
        self.pull.iCooldown = 1
        self.global_turns["RenamedPull"] = 2
        self.assertEqual("not_checked",self.evaluate(tile(36)))
        self.assertEqual("cooldown,0,2,0,1,2,0",self.a.Detail)
        self.solver.assert_not_called()
        self.assertEqual((1,2),(self.pull.iCooldown,self.global_turns["RenamedPull"]))
        self.pull.iCooldown=0
        self.global_turns = {"RenamedHold":1}
        self.assertEqual(1,self.a.BindCooldown(102))
        self.assertEqual(-1,self.a.BindCooldown(0))
        fresh = self.t.capture()
        self.assertTrue(fresh.BeginMovement(self.s,True))
        self.assertAlmostEqual(7.2,fresh.MovementRisk(self.s,tile(36),2))
        self.assertIn("pull_only",fresh.Positions[0].ApproachDetail)
        self.fixture.hit.GetDamagePreview.assert_not_called()

    def test_dlc_exclusion(self):
        """Honor the installed status names rather than an unrelated ranged attack filter."""
        condition = base.pull.exclusions("DLCRestriction")
        condition.RequireEffects = UCArray([NS(EffectName="RedAlert")])
        self.e.IsUnitAffectedByEffectName = lambda status:status=="RedAlert"
        self.assertTrue(self.a.PullEffectsAllow(condition))
        self.e.IsUnitAffectedByEffectName = lambda status:True
        self.assertFalse(self.a.PullEffectsAllow(condition))
        self.e.IsUnitAffectedByEffectName = lambda status:False
        self.assertFalse(self.a.PullEffectsAllow(condition))

    def test_shooter_status(self):
        """A disoriented unit can still move but loses the stock pull while the effect lasts."""
        check = base.pull.exclusions("Disoriented")
        check.RequireEffects = UCArray()
        self.t.scene.opener.AbilityShooterConditions.append(check)
        self.assertTrue(self.a.AllowsShooter(self.t.scene.opener))
        self.e.IsUnitAffectedByEffectName = lambda status:status=="Disoriented"
        self.assertFalse(self.a.AllowsShooter(self.t.scene.opener))
        self.assertEqual("not_checked",self.evaluate(tile(36)))
        self.assertEqual("source_effect,0,2,0,0,0,0",self.a.Detail)
        self.t.scene.opener.AbilityShooterConditions[:] = [None]
        self.assertEqual("source_condition", self.a.ReadBudget(102,NS(PullID=101,Required=0)))
        self.solver.assert_not_called()

    def test_native_paths(self):
        """Reject discontinuities, walls, height changes and paths exhausting both points."""
        a = self.a
        route = new_route()
        route.Destination=tile(25)
        self.assertEqual("supported",a.Solve(self.s,route))
        self.assertEqual(1,route.Spent)
        self.assertTrue(a.OrdinaryPoints(route.Tiles))
        self.assertTrue(a.Conflicts(route,tile(41),tile(22)))
        self.assertTrue(a.Conflicts(route,tile(22),tile(41)))
        self.assertFalse(a.Conflicts(route,tile(36),tile(41)))
        self.traversal="kick_door"
        self.assertFalse(a.PlainPath(self.s,route))
        self.traversal="walk"
        self.height[key(tile(23))]=64
        self.assertFalse(a.PlainPath(self.s,route))
        self.height.clear()
        self.blockers.add(key(tile(24)))
        self.assertFalse(a.PlainPath(self.s,route))
        self.blockers.clear()
        self.obstacles.add(key(tile(21)))
        self.assertFalse(a.PlainPath(self.s,route))
        self.obstacles.clear()
        route.Tiles.pop(2)
        self.assertFalse(a.PlainPath(self.s,route))
        self.paths[(25,20,1)]=([tile(i) for i in range(20,26)],10.1)
        route = new_route()
        route.Destination = tile(25)
        self.assertEqual("exhausted",a.Solve(self.s,route))
        self.assertEqual(2,route.Spent)

    def test_projected_occupancy(self):
        """Only verified vacated tiles become free, and target-specific occupancy cannot leak."""
        g, e, s = self.t.view.Geometry,self.e,self.s
        self.w.free.clear()
        self.assertTrue(g.NearSite(tile(21),tile(20)))
        self.assertFalse(g.NearSite(tile(21),tile(20,20,2)))
        self.assertEqual("bind_possible",g.LandingFrom(e,tile(21),s,tile(32),1,False,96))
        s.TileLocation = tile(24)
        self.assertEqual("bind_possible",g.LandingFrom(e,tile(25),s,tile(32),1,False,96))
        self.assertEqual("occupied",g.LandingFrom(e,tile(25),s,tile(24),1,False,96))
        self.blockers.add(key(tile(24)))
        self.assertEqual("occupied",g.LandingFrom(e,tile(25),s,tile(32),1,False,96))
        self.blockers.clear()
        s.TileLocation = tile(41)
        self.w.free.add(key(tile(26)))
        self.assertEqual("occupied",g.LandingFrom(e,tile(25),s,tile(26),1,False,96))
        self.assertEqual("bind_possible",g.LandingFrom(e,tile(25),s,tile(32),1,False,96))
        self.assertEqual("occupied",g.LandingFrom(e,tile(25),s,tile(26),1,False,96))

    def test_landing_and_projected_line(self):
        """An exposed diagonal only displaces. A missing line, high floor or wall cannot certify Bind."""
        a = self.a
        a.Probe(self.s,1,0,5)
        a.Probe(self.s,1,0,5)
        self.assertEqual(1,self.solver.call_count)
        route, = a.Routes
        budget = a.Budget(101,102)
        self.assertEqual("too_far",self.t.geo.ProjectedLine(self.e,tile(25),tile(37,20,2),288,1152))
        self.assertEqual("projected",self.t.geo.ProjectedLine(self.e,tile(25),tile(37),288,1152))
        self.assertEqual("path_conflict",a.CheckRoute(route,budget,self.s,tile(23),288,1152,1,False,96))
        self.w.walls.add(key(tile(36)))
        self.assertEqual("blocked",a.CheckRoute(route,budget,self.s,tile(36),288,1152,1,False,96))
        self.w.free = {(26,21,1)}
        self.assertEqual("outside_bind",a.CheckRoute(route,budget,self.s,tile(35),288,1152,1,False,96))
        self.assertEqual("too_far",a.CheckRoute(route,budget,self.s,tile(41),288,1152,1,False,96))
        self.assertEqual("exhausted",a.CheckRoute(route,NS(Required=2),self.s,tile(35),288,1152,1,False,96))

    def test_cache_and_unsupported_sample(self):
        """The number of solver calls stays bounded with 96 target tiles and another squad member."""
        v = self.t.view
        self.paths.clear()
        self.assertTrue(v.BeginMovement(self.s,True))
        for x in range(33,129):
            self.assertEqual(4,v.MovementRisk(self.s,tile(x),4))
        self.assertEqual(96,len(v.Positions))
        self.assertEqual(24,self.solver.call_count)
        self.assertEqual("sample_empty,0,2,1,0,0,0,24,0,path_missing",v.Positions[0].ApproachDetail)
        self.assertTrue(v.BeginMovement(self.t.f.source,True))
        self.assertEqual(4,v.MovementRisk(self.t.f.source,tile(36),4))
        self.assertEqual(24,self.solver.call_count)
        self.assertEqual(1,len(v.Approaches))
        self.assertEqual(1,len(self.a.Budgets))

    def test_stale_scan(self):
        """A rebuild on the first read cancels the forecast and remaining queries."""
        def reload(*args):
            """Invalidate geometry during the first unit-specific read."""
            self.w.NumRebuilds += 1
            return self.build(*args)

        self.solver.side_effect = reload
        v = self.t.view
        self.assertTrue(v.BeginMovement(self.s,True))
        self.assertEqual(4,v.MovementRisk(self.s,tile(36),4))
        self.assertFalse(v.Positions)
        self.assertEqual(1,self.solver.call_count)
        self.assertFalse(v.CurrentDecision())

    def test_d3_distance_example(self):
        """Match both D3 distances. A controlled diagonal opens a line to the destination only."""
        self.s.TileLocation = tile(40,29,2)
        self.s.hp = 5
        self.s.NumActionPoints = lambda:2
        end = tile(33,30,2)
        distance = compile_fragment("TileDistance","First,Second","Delta=NS();"+
            function_body(base.prior.MISSION.read_text(),"TileDistance"),
            dict(NS=NS,VSize=lambda d:math.hypot(d.X,d.Y,d.Z)))
        self.assertEqual([21.9374,16.4088],[round(distance(self.e.TileLocation,p),4)
                                          for p in (self.s.TileLocation,end)])
        self.paths = {(27,27,1):([tile(i,i) for i in range(20,28)],9.9)}
        self.w.free = {(27,26,1)}
        self.assertTrue(self.t.rank(end,77.5055,3.6907))
        details = self.t.marker(UCArray([self.s.TileLocation,end]))
        decision,summary = self.t.report(details,revision="v150")
        sample, = decision["pull_geometry"]
        self.assertEqual(("too_far","too_far"),(sample["origin"]["sight"],sample["end"]["sight"]))
        self.assertEqual(("too_far","possible"),(sample["origin"]["approach"]["status"],sample["end"]["approach"]["status"]))
        self.assertAlmostEqual(21.6,sample["end"]["approach_floor"])
        self.assertIn("potential_source=[27, 27, 1]",summary)
        self.assertIn("exhaustive=False",summary)
        self.assertFalse(sample["matches_choice"])

    def test_d43_obstruction_and_competing_actions(self):
        """A blocked current lane and a new line are alternatives even if AI might instead shoot."""
        self.s.TileLocation = tile(31,23)
        end = tile(30,23)
        self.w.current=False
        visible = self.w.CanSeeTileToTile
        def wall(origin,target,info):
            """Block the enemy's initial angle to both positions while leaving the new angle clear."""
            return origin != tile(20) and visible(origin,target,info) if target==end else visible(origin,target,info)

        self.w.CanSeeTileToTile=wall
        self.t.scene.install(104,base.pull.template("AlternativeShot"),self.t.f.aim)
        self.t.view = self.t.capture()
        self.assertFalse(self.t.rank(end,14.0727,4.2218))
        decision,summary = self.t.report(self.t.marker(UCArray(),False),revision="v150")
        sample, = decision["pull_geometry"]
        self.assertEqual(("not_visible","blocked"),(sample["origin"]["sight"],sample["end"]["sight"]))
        for p in (sample["origin"],sample["end"]):
            self.assertAlmostEqual(25.2,p["direct_floor"])
            self.assertAlmostEqual(43.2,p["adjusted"])
            self.assertEqual(1,p["approach"]["ap_after_move"])
        self.assertIn("readiness=unverified",summary)
        self.assertEqual(24,self.solver.call_count)
        self.fixture.hit.GetDamagePreview.assert_called_once()

    def test_order_and_receipt(self):
        """Only an owned, current player move reaches dispatch. No AI action is simulated."""
        self.s.TileLocation=tile(36)
        end = tile(41)
        self.assertTrue(self.t.rank(end,0,0))
        path = UCArray([self.s.TileLocation,end])
        marker = self.t.marker(path)
        choice = "kind=move|unit=12|move_planner=mission|x=41|y=20|z=1|accepted=True"
        decision,summary = self.t.report(marker,choice,"v150")
        sample, = decision["pull_geometry"]
        self.assertTrue(sample["matches_choice"])
        self.assertNotEqual("matched_result",decision["status"])
        self.assertIn("ap_now=0 conditional_ap=2",summary)
        self.assertNotIn("pull_geometry",self.t.report(marker,choice,"v149")[0])
        for old,new in (("possible,0,2","possible,0,1"),("possible,0,2","possible,1,2"),
                        ("24,1,path_missing","25,1,path_missing"),("5,1,bind_possible","5,2,bind_possible"),
                        ("5,1,bind_possible","nan,1,bind_possible"),("25,20,1","36,20,1"),
                        ("bind_possible,103","bind_possible,12"),("origin_approach=","omit=")):
            with self.subTest(token=old):
                self.assertIn(old,marker)
                self.assertNotIn("pull_geometry",self.t.report(marker.replace(old,new),choice,"v150")[0])
        execute = self.t.dispatcher(path)
        with patch.object(self.s,"GetAssociatedPlayerID",lambda:2):
            execute()
        with patch.object(self.t.f.objects[105],"OwnerStateObject",ref(21)):
            execute()
        self.t.send.assert_not_called()
        execute()
        self.t.send.assert_called_once()
        self.assertIs(self.s,self.t.send.call_args.args[0])
        self.assertEqual(tile(20),self.e.TileLocation)
        self.assertEqual(tile(36),self.s.TileLocation)

    def test_analysis_contract(self):
        """Check status reasons, incompatible costs, a missing sample and the independent risk floors."""
        a = self.a
        a.Scan(self.s)
        budget = a.Budget(101,102)
        label = a.Evidence(budget,"possible",0,"bind_possible")
        projection = reader.read_approach(label,[36,20,1],"declared",False)
        self.assertEqual((24,1,1),(projection["path_reads"],projection["routes"],projection["ap_after_move"]))
        self.assertIsNone(reader.read_approach(label,[36,20,1],"declared",True))
        self.assertIsNone(reader.read_approach_route([],projection,[36,20,1],"declared"))
        self.assertIsNone(reader.read_approach(label,[25,20,1],"declared",False))
        stopped = reader.read_approach("cooldown,0,2,0,1,0,0",[36,20,1],"declared",False)
        self.assertEqual(1,stopped["local_cooldown"])
        self.assertIn("cooldowns=1/0",reader.approach_summary(dict(approach=stopped)))
        direct,future = reader.movement_floors(12,"outside_bind",projection,dict(zero_hp_pct=25,last_able=False))
        self.assertEqual((12,27),(direct,future))
        start = dict(approach=projection,tile=[36,20,1],enemy=21,pull=101)
        other = dict(start,approach=dict(projection,local_cooldown=1))
        self.assertFalse(reader.compatible_approaches(start,other,12))
        self.assertTrue(reader.compatible_approaches(start,dict(other,enemy=22,pull=111),12))
        self.assertEqual(0,reader.movement_floors(12,"pull_only",stopped,{})[1])

    def test_dominant_and_unavailable(self):
        """A clear direct Bind skips the scan. A cooling pull must preserve the original uncertain floor."""
        self.s.TileLocation=tile(31)
        v = self.t.view
        self.assertTrue(v.BeginMovement(self.s,True))
        self.assertEqual(72,v.MovementRisk(self.s,self.s.TileLocation,0))
        self.assertEqual("not_checked",v.Positions[0].ApproachDetail)
        self.solver.assert_not_called()
        self.pull.iCooldown=1
        self.w.walls.add(key(tile(30)))
        self.assertTrue(self.t.rank(tile(30),0,1))
        marker = self.t.marker(UCArray([self.s.TileLocation,tile(30)]))
        result,_ = self.t.report(marker,revision="v150")
        sample, = result["pull_geometry"]
        self.assertAlmostEqual(25.2,sample["end"]["adjusted"])
        self.assertEqual("cooldown",sample["end"]["approach"]["status"])
        self.solver.assert_not_called()


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC source")
class NativeApproachTests(unittest.TestCase):
    """Compare the conditional model with installed declarations, leaving actual AI choices to the game."""

    def test_native_movement_and_clocks(self):
        """The unit path has an optional range cap, with explicit traversal points and separate cooldowns."""
        read = base.prior.aid.AidSDKTests.read
        solver = read("X2PathSolver")
        self.assertRegex(solver,r"BuildPath\(XComGameState_Unit Unit,.*LimitToUnitRange = false, optional out float PathCost")
        self.assertIn("GetPathPointsFromPath(XComGameState_Unit Unit",solver)
        distribute = function_body(read("XComGameState_Unit"),"GiveStandardActionPoints")
        self.assertIn("StandardActionsPerTurn",distribute)
        self.assertIn("PointsToGive -= StunnedActionPoints",distribute)
        self.assertIn("StandardActionsPerTurn=2",read("X2CharacterTemplateManager"))
        rules = read("X2TacticalGameRuleset")
        tick = function_body(rules,"UpdateAbilityCooldowns")
        self.assertIn("NewAbilityState.iCooldown--",tick)
        self.assertIn("NewPlayerState.UpdateCooldownAbilities()",tick)
        self.assertIn("GetCooldown(GetMyTemplateName())",function_body(read("XComGameState_Ability"),"IsCoolingDown"))
        for token in ("UpdateAbilityCooldowns(","UpdateCooldownAbilities(","SetTileLocation(","ActivateAbility(",
                      "GameStateMoveUnitSingle(","ModifyStateObject(","UpdateTileCacheIfNeeded(","SYNC_RAND"):
            self.assertNotIn(token,SOURCE)

    @unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT") and os.environ.get("APX_SDK_CONFIG_ROOT"),
                         "requires game and SDK AI config")
    def test_competing_native_options(self):
        """Verify that the last action can be a pull, with competing options in both installations."""
        read = base.prior.aid.AidSDKTests.read
        pull = function_body(read("X2Ability_Viper"),"CreateGetOverHereAbility")
        for token in ("ActionPointCost.iNumPoints = 1","X2AbilityCooldown_LocalAndGlobal",
                      "Cooldown.NumGlobalTurns = 1","Cooldown.iNumTurns = 1","GOHBindActionPoint"):
            self.assertIn(token,pull)
        for key_ in ("APX_GAME_CONFIG_ROOT","APX_SDK_CONFIG_ROOT"):
            config = (Path(os.environ[key_])/"DefaultAI.ini").read_text(encoding="latin1")
            last = config.split("BehaviorName=ViperRedLastActionSelector,",1)[1].split(")",1)[0]
            self.assertLess(last.index("TryPoisonSpit"),last.index("TryGetOverHere"))
            self.assertIn("TryShootOrReloadOrOverwatch",last)
