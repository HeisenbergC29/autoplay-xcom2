"""Run point 10 through production scoring, route checks and the native order boundary."""
from decision_flow import decision_flow
from copy import deepcopy
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_ambush_readiness as ambush
import test_opening_readiness as opening
import test_precontact_poison as prep
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CLASSES, CONTROLLER, MISSION, compile_fragment
from test_ui_gating import function_body


SOURCE = (CLASSES / "APX_ContactApproach.uc").read_text()
CONTROL = CONTROLLER.read_text()
MAIN = decision_flow(CONTROL)


def with_outputs(name, body):
    """Adapt Unreal out parameters and integer iteration without implementing route decisions."""
    if name == "SameRoute":
        return body.replace("for (Index = 0; Index < Before.Length; ++Index)", "for Index in range(Before.Length)")
    if name == "Rank":
        body = body.replace("(Path.Length - 1) / 2", "(Path.Length - 1) // 2")
        body = body.replace("for (Index = Steps; Index > 0 && Tiles.Length < 3; --Index)",
                            "for Index in range(Steps,max(Steps-3,0),-1)")
        body = body.replace("Pick = Mission.", "Gain=0; Pick,Gain,ShortGoal,Gate = Mission.")
        return re.sub(r"return ([^;]+);", r"return (\1,Destination);", body)
    if name == "Build":
        return re.sub(r"if \(!Mission.BuildShortPreparationPath\((.*?)\)\)",
                      r"ok,Gate=Mission.BuildShortPreparationPath(\1); if (!ok)", body, flags=re.S)
    if name == "TryShort":
        body = re.sub(r"if \(!Rank\((.*?)\)\s*\|\|", r"ranked,Destination=Rank(\1); if (!ranked ||",
                      "Destination=0;" + body, flags=re.S)
        return re.sub(r"if \(!Mission.TryFinishBudgetPreparation\((.*?), Gate, Snapshot\)\)",
                      r"ok,Checks,Tiles,LOS,CoverChecks,ShortEvidence,Gate="
                      r"Mission.TryFinishBudgetPreparation(\1,Gate); if (!ok)", body, flags=re.S)
    if name == "Ready":
        return "Cache=New(); bFound=false;" + body
    return body.replace("for (Index = 0; Index < Now.AvailableTargets[Slot].AdditionalTargets.Length; ++Index)",
                        "for Index in range(Now.AvailableTargets[Slot].AdditionalTargets.Length)")


def comparison(world=None, **inputs):
    """Bind all methods to one decision object and share the production state between calls."""
    obj = NS(UCArray=UCArray, Min=min, New=NS, XWORLD=world, INDEX_NONE=-1, string=str,
             XComGameState_Ability=lambda v:v, XGUnit=lambda v:v, PartialScouts=UCArray(), UnsupportedScouts=UCArray(), MultipleScouts=UCArray(), GapUnits=UCArray(), GapEnds=UCArray(),
             ShortPath=UCArray(), ShortGoal=0, ShortScore=0, ShortEvidence="", Gate="", OriginalScore=0,
             **inputs)
    for name,args in re.findall(r"\bfunction\s+(?:\w+ )?(\w+)\(([^)]*)\)\s*\{", SOURCE):
        params = ",".join(arg.split()[-1] for arg in args.split(",") if arg.strip())
        body = function_body(SOURCE, name).replace("class'APX_MissionPlanner'.static.", "Mission.")
        if name == "TargetsBind":
            body = body.replace("XComGameState_Unit(`XCOMHISTORY.GetGameStateForObjectID(TargetID,, HistoryIndex))",
                                "PlannedTarget(TargetID, HistoryIndex)")
            body = body.replace("class'X2Ability_Viper'.default.BindSustainedEffectName", "'BindSustainedEffect'")
            vars(obj).setdefault("PlannedTarget", lambda *_: None)
        body = body.replace("class'APX_SquadPlanner'.static.", "Squad.")
        shared = "global World,Rebuilds,ShortScore,ShortGoal,ShortEvidence,OriginalScore,Gate;"
        fn = compile_fragment(name, params, shared + with_outputs(name, body), vars(obj))
        setattr(obj, name, FunctionType(fn.__code__,vars(obj)))
    obj.Begin()
    return obj


def pistol(w):
    """Equip one real secondary slot in the weapon fixture with the SDK's two pistol costs."""
    shot = deepcopy(w.shot)
    cost = shot.AbilityCosts[0]
    cost.Class = "X2AbilityCost_QuickdrawActionPoints"
    cost.GetPointCost = lambda *_:1
    shot.AbilityCosts.append(NS(Class="X2AbilityCost_Ammo", CanAfford=lambda *_:"AA_Success"))
    item = NS(ObjectID=880, OwnerStateObject=NS(ObjectID=w.unit.ObjectID), bRemoved=False, Ammo=3,
              GetMyTemplate=lambda:w.weapon)
    action = w.fx.install_weapon_action(w.unit,item,shot,offset=15)
    action.GetMyTemplateName = lambda:"PistolStandardShot"
    action.GetSourceWeapon = lambda:item
    w.unit.GetItemInSlot = lambda slot:w.item if slot=="primary" else item
    w.fx.weapon_caches[w.unit.ObjectID].append(NS(bInputTriggered=True, bFreeAim=False,
        AvailableCode="AA_NoTargets", AbilityObjectRef=NS(ObjectID=action.ObjectID)))
    return item, shot


class OpeningComparison(unittest.TestCase):
    """Combine the existing native input doubles for the weapon and the competing squad paths."""

    def setUp(self):
        """Feed the real post-blue weapon result into the second scout's first contact."""
        self.w = w = opening.OpeningWeapons()
        w.setUp()
        w.shot.AbilityCosts[0].AllowedTypes = UCArray(["standard"])
        # Quickdraw inherits the native ActionPoints class. Exercise the
        # planner's typed AP check for both the primary and secondary.
        w.fx.env["Mission"].CanAttackWithActionPoints = ambush.bind("CanAttackWithActionPoints",
            "Ability,UnitState,Points",function_body(ambush.MISSION,"CanAttackWithActionPoints"),
            dict(X2AbilityCost_ActionPoints=lambda cost:cost if cost.Class in (
                "X2AbilityCost_ActionPoints","X2AbilityCost_QuickdrawActionPoints") else None))
        self.read = opening.bind_weapons(w.fx,include_loss=True)
        self.case = case = opening.OpeningChoice()
        case.setUp()
        case.s.lanes[1,False,25] = 1
        lanes = case.s.env["Poison"].OpeningShotLanes
        other = lanes.side_effect
        lanes.side_effect = lambda unit,pos,refs,stay,left: (
            self.after(left) if not stay and unit.ObjectID==2 else other(unit,pos,refs,stay,left))

    def after(self, left=12):
        """Read the real costs and lane to the one projected hostile."""
        return self.read(self.w.unit,self.w.fx.preparation[-1],UCArray(self.w.threats[:1]),False,left)

    def test_loss_and_competing_orders(self):
        """A usable but uncovered fallback can lose to a better equipped scout in either order."""
        w = self.w
        self.assertEqual((1,11,0),self.read(w.unit,w.unit.TileLocation,UCArray(w.threats[:1]),True,12))
        self.assertEqual((0,11,2),self.after())
        api = comparison()
        p = self.case.propose(1,gain=12,approach=api)
        q = self.case.propose(2,gain=19,approach=api)
        self.assertEqual((31,27),(p.score,q.score))
        self.assertIn("lost_ap_cost=2 full_ap_gap=1", q.evidence)
        self.assertEqual([2],api.GapUnits)
        self.case.winner([p,q],1)
        self.case.winner([q],2)

    def test_cost_without_a_lane(self):
        """A rifle that cannot reach the first hostile cannot create a full-cost gap."""
        self.w.weapon.iRange = 1
        self.w.shot.AbilityTargetStyle.GetHitRange = lambda _:10
        self.assertEqual((0,11,0),self.after())
        self.assertEqual(36.5,self.case.propose(2,gain=19).score)
        self.w.weapon.iRange = -1
        self.w.item.Ammo = 0
        self.assertEqual((0,12,0),self.after())

    def test_preserve_full_rifle_before_contact(self):
        """D2. No confirmed line after moving, so spend the ordinary rifle's AP first."""
        self.read = opening.bind_weapons(self.w.fx,reserve=True)
        self.w.weapon.iRange = 1
        self.w.shot.AbilityTargetStyle.GetHitRange = lambda _:10
        self.assertEqual((0,11,0,2),self.after())
        rifle = self.case.propose(2,gain=19)
        other = self.case.propose(1,gain=14)
        self.assertIn("full_ap_gap=0 reserve_ap=2",rifle.evidence)
        self.assertEqual(30,rifle.score)
        self.case.winner([rifle,other],1)
        self.w.item.Ammo = 0
        self.assertEqual(36.5,self.case.propose(2,gain=19).score)

    def test_stationary_native_alternative(self):
        """A teammate with an empty magazine can win by reloading in place."""
        self.case.s.fx.weapon(1).Ammo = 0
        p,q = self.case.propose(1,gain=12), self.case.propose(2,gain=19)
        for order in ([p,q],[q,p]):
            unit,action,_,score,move,found = self.case.s.fx.controller_selection(order)
            self.assertEqual((1,120,81,False,True),(unit.ObjectID,action.AbilityObjectRef.ObjectID,score,move,found))

    def test_pistol_is_a_forecast_only(self):
        """Ammo, ownership and a clear ray are required even when a pistol is installed."""
        item, shot = pistol(self.w)
        self.assertEqual((1,10,2),self.after())
        self.assertEqual(-1,self.after(1)[0])
        self.assertEqual(-1,self.after(0)[0])
        armed = self.case.propose(2,gain=19)
        self.assertEqual(38,armed.score)
        self.case.winner([armed,self.case.propose(1,gain=12)],2)
        self.assertEqual("AA_NoTargets",self.w.row.AvailableCode)
        self.w.fx.blocked_weapon_positions.add(self.w.fx.preparation[-1])
        self.assertEqual(0,self.after()[0])
        self.w.fx.blocked_weapon_positions.clear()
        item.OwnerStateObject.ObjectID += 1
        self.assertEqual(0,self.after()[0])
        item.OwnerStateObject.ObjectID -= 1
        shot.AbilityCosts[0].AllowedTypes = UCArray(["move"])
        self.assertEqual(0,self.after()[0])
        shot.AbilityCosts[0].AllowedTypes = UCArray(["standard"])
        shot.AbilityCosts[1].CanAfford = lambda *_:"AA_NoAmmo"
        self.assertEqual(0,self.after()[0])

    def test_supported_two_group_approach_still_compares_staging(self):
        """One proven firing lane need not cover both groups. Retain the normal contact gate."""
        self.case.s.lanes[1,True,25] = 1
        self.case.case.fields = NS(TeamEntryValue=lambda score,path:score, MultipleEntry=lambda:True,
                                   PlanningBand=lambda _:2)
        api = comparison()
        result = self.case.propose(2,gain=19,approach=api)
        self.assertIn("full_ap_gap=0",result.evidence)
        self.assertEqual([2],api.MultipleScouts)
        self.assertIn("multi_entry=2",api.Describe(2,True,20))
        self.assertNotIn("uncovered=",api.Describe(2,True,20))

    def test_support_urgency_and_partial_information(self):
        """Differentiate confirmed help, urgent orders and an incomplete support scan."""
        self.case.s.lanes[1,True,25] = 1
        supported = self.case.propose(2,gain=19)
        self.assertIn("support_id=1",supported.evidence)
        self.assertIn("full_ap_gap=0",supported.evidence)
        self.assertGreater(supported.score,31)
        self.case.s.lanes[1,True,25] = -1
        self.case.case.fields = NS(TeamEntryValue=lambda score,path:score, MultipleEntry=lambda:False, PlanningBand=lambda p: 0)
        clear = self.case.propose(2,gain=19,approach=comparison())
        self.case.case.fields = NS(TeamEntryValue=lambda score,path:score, MultipleEntry=lambda:False, PlanningBand=lambda p: 1)
        api = comparison()
        partial = self.case.propose(2,gain=19,approach=api)
        self.assertIn("readiness_partial=True",partial.evidence)
        self.assertIn("full_ap_gap=2",partial.evidence)
        self.assertEqual(clear.score - 2, partial.score)
        self.assertEqual([2], api.GapUnits)
        self.assertNotIn("full_ap_gap=1",partial.evidence)
        self.assertNotIn("support_id=1",partial.evidence)
        for kwargs in (dict(deadline=True),dict(urgent=True)):
            self.assertEqual(39,self.case.propose(2,gain=19,**kwargs).score)


def support(f):
    """Bind both native shot and funded reaction readers to the actual ambush scenario."""
    def visible(a,b,out):
        """Supply a geometric witness with a controlled native squared distance."""
        out.DefaultTargetDist = 1
        return True
    f.environment["XWORLD"] = NS(CanSeeTileToTile=visible)
    body = function_body(ambush.SOURCE,"HasCurrentOpeningShot").replace(
        "for (Index = 0; Index < Action.AvailableTargets.Length; ++Index)",
        "for Index in range(Action.AvailableTargets.Length)")
    ambush.bind("HasCurrentOpeningShot","Soldier,Enemy",body,f.environment)
    body = function_body(ambush.SOURCE,"CountRangedOpeningSupport").replace(
        "foreach " + chr(96) + "XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Friend)",
        "foreach XCOMHISTORY.Roster(Friend)")
    return ambush.bind("CountRangedOpeningSupport","Opener,Enemy,bCurrentOnly=False",body,f.environment)


def mobility_start():
    """End the shared validity check before the optional free mobility decision, tested separately."""
    return MAIN.index('if (bMove && !bArea && bVisibleThreats && BestMovePlanner', MAIN.index('bCheckAid ='))


def validation():
    """Share the controller's actual pre-receipt decision between both native dispatch paths."""
    gate = MAIN.index("bCheckAid =")
    return "AidTiming=none;ConeReview=none;ConeTeam=none;" + MAIN[gate:mobility_start()]


class ConcealedComparison(unittest.TestCase):
    """Keep the same three soldiers and hostile while changing one actual contribution."""

    def test_arm_reserved_retained(self):
        """The available arm earns credit only after a funded reaction can break concealment."""
        f = ambush.AmbushFixture()
        count = support(f)
        arm, _ = f.ability(f.rear,"Overwatch",[2])
        arm.reaction, _ = f.ability(f.rear,"OverwatchShot",code="AA_Unavailable")
        result = f.select()
        self.assertIs(f.rear,result[0])
        self.assertIn("ready=1",result[-1])
        self.assertIn("reserved=0 armable=1",result[-1])
        self.assertEqual(0,count(f.opener,f.enemy))
        f.rear.ap, f.rear.reserve = 0, ["ow"]
        self.assertEqual(1,count(f.opener,f.enemy))
        self.assertEqual(0,count(f.opener,f.enemy,True))
        result = f.select()
        self.assertIn("ready=2",result[-1])
        self.assertIn("reserved=1 armable=0",result[-1])
        arm.reaction.current_lane = False
        self.assertEqual(0,count(f.opener,f.enemy))
        arm.reaction.current_lane = True
        f.concealment_effect(f.rear,retains=True)
        self.assertEqual(0,count(f.opener,f.enemy))
        f.rear.AffectedByEffects *= 65
        self.assertEqual("unknown",f.squad.ReadAmbushReactionConcealment(f.rear))

    def test_native_arming_order(self):
        """Forward a real concealed preparation to the native boundary or veto a changed offer."""
        f = ambush.AmbushFixture()
        arm, _ = f.ability(f.rear,"Overwatch",[2])
        arm.reaction, _ = f.ability(f.rear,"OverwatchShot",code="AA_Unavailable")
        selected,action,slot,path,*_ = f.select()
        selected.bRemoved = False
        f.rules.GetCachedUnitActionPlayerRef = lambda:ambush.reference(1)
        f.rules.GetLocalClientPlayerObjectID = lambda:1
        api = comparison(NS(NumRebuilds=0),XCOMHISTORY=f.world,TACTICALRULES=f.rules,Squad=f.squad)
        driver = NS(IsCurrentAidDecision=lambda index:index==f.world.GetCurrentHistoryIndex(),
                    CanUseAction=f.environment["CanUseAction"])
        current = compile_fragment("CurrentFireDecision","HistoryIndex,PlayerID",
            function_body(CONTROL,"CurrentFireDecision"),dict(WorldInfo=NS(Pauser=None),TACTICALRULES=f.rules,
                IsCurrentAidDecision=driver.IsCurrentAidDecision))
        first = MAIN.index("if (bCheckApproach && (!Approach.CurrentMap()", MAIN.index("bSuccess = PC.GameStateMoveUnitSingle"))
        final = MAIN[first:MAIN.index("if (FireOrder != none",first)]
        call = MAIN.index("SubmittedContext = class'XComGameStateContext_Ability'")
        send = MAIN[call:MAIN.index(";",call)+1].replace("class'XComGameStateContext_Ability'.static.","Native.")
        native = Mock()
        env = dict(PullView=None,self=driver,Approach=api,BestUnit=selected,BestAction=deepcopy(action),BestTargetIndex=slot,
            BestPath=path,BestLocations=UCArray(),PlayerRef=ambush.reference(1),FocusHistoryIndex=18,
            CurrentFireDecision=current,bMove=False,bArea=False,MissionRecorder=None,bCoordinateOpening=True,
            FMax=max,DecisionInterval=0.1,DetonationCaptureFrame=object(),Native=native)
        for margin, delay, opening in [(-1, None, "correction"), (0, object(), "ordinary")]:
            with self.subTest(margin=margin):
                native.reset_mock()
                action.AvailableCode = "AA_Success"
                env.update(CivilianMargin=margin, CivilianDelay=delay, AmbushOutcome=opening)
                run = compile_fragment("Arm","RejectedContactFrame",validation()+final+send,env)
                run(None)
                native.ActivateAbility_ReturnContext.assert_called_once_with(action,slot,[])
                action.AvailableCode = "AA_NoActionPoints"
                run(None)
                self.assertEqual(1,native.ActivateAbility_ReturnContext.call_count)

    def test_exact_native_target(self):
        """No duplicate, missing, stale, unaffordable, hazardous or obstructed witness."""
        f = ambush.AmbushFixture()
        count = support(f)
        f.world.Roster.insert(0,f.ally)
        shot, row = f.ability(f.ally,"StandardShot",[89])
        self.assertEqual(0,count(f.opener,f.enemy))
        row.AvailableTargets.append(ambush.target(90))
        self.assertEqual(1,count(f.opener,f.enemy))
        f.ally.IsConcealed = lambda:False
        self.assertEqual(1,count(f.opener,f.enemy,True))
        for obj,key,value in ((shot,"bRemoved",True),(row,"AvailableCode","AA_NoTargets"),
                              (shot.GetMyTemplate(),"CanAfford",lambda *_:"AA_NoAmmo"),
                              (f.hazard,"HasBlockingHazard",lambda *_:True),
                              (f.environment["XWORLD"],"CanSeeTileToTile",lambda *_:False)):
            original = getattr(obj,key)
            setattr(obj,key,value)
            self.assertEqual(0,count(f.opener,f.enemy),key)
            setattr(obj,key,original)
        f.world.GetCurrentHistoryIndex = Mock(side_effect=[18,19,19,19])
        self.assertEqual(0,count(f.opener,f.enemy))


class ApproachOrder(unittest.TestCase):
    """Reuse the actual short-blue, current-goal, exposure and scenery checks."""

    def setUp(self):
        """One selected approach, two earlier endpoints, one native path and a current cache."""
        self.fx = f = prep.PreContactPoisonTests()
        f.setUp()
        self.unit = unit = f.preparer
        unit.bRemoved = False
        self.path = UCArray(prep.Tile(i) for i in (96,0,-96,-192,-288))
        self.goal = prep.Tile(-2304)
        self.hazards = set()
        _,self.cache = f.short_search_reader(self.path[:3],[],self.hazards)
        self.m = m = f.env["Mission"]
        m.RankShortPreparationTile.__globals__["PositionScore"] = lambda u,t,*_:abs(t-u.TileLocation)/96*7
        m.ReadDetonationPathAP = compile_fragment("ReadDetonationPathAP","Cache,Path,Mobility,MaxAP,CacheLimit=0",
            function_body(MISSION.read_text(),"ReadDetonationPathAP"),{})
        m.TryFinishBudgetPreparation,self.risk,self.cover = f.finish_budget_reader()
        self.frame = f.history.GetGameStateFromHistory(f.history.index)
        f.world.NumRebuilds = 0
        unit.GetReference = lambda:ambush.reference(unit.ObjectID)
        unit.FindAbility = lambda _:ambush.reference(775)
        self.row = NS(AbilityObjectRef=ambush.reference(775), AvailableCode="AA_Success",
                      bInputTriggered=True, bFreeAim=False, AvailableTargets=UCArray())
        f.weapon_caches[unit.ObjectID] = [self.row]
        f.history.objects[775] = NS(ObjectID=775,bRemoved=False,OwnerStateObject=unit.GetReference())
        self.rules = NS(GetGameRulesCache_Unit=f.read_weapon_cache, GetCachedUnitActionPlayerRef=lambda:ambush.reference(1),
                        GetLocalClientPlayerObjectID=lambda:1)
        self.api = comparison(f.world,XCOMHISTORY=f.history,Mission=m,TACTICALRULES=self.rules,
                              Squad=NS(IsLocalSoldier=lambda u,p:u is unit and p==1))
        self.driver = NS(CanUseMove=Mock(return_value=True),CanUseAction=Mock(return_value=True),
                         HasAmbushStationaryHazard=lambda _:False)
        self.driver.IsCurrentAidDecision = compile_fragment("IsCurrentAidDecision","HistoryIndex",
            function_body(CONTROL,"IsCurrentAidDecision"),dict(XCOMHISTORY=f.history, bEnabled=True,
                DetonationCaptureHistory=f.history,DetonationCaptureFrame=self.frame))
        self.api.Observe(unit.ObjectID,self.path,1)

    def shorter(self, **overrides):
        """Spend the supplied remaining budgets on the selected mover only."""
        values = dict(score=27,goal=self.goal,tempo=None,turn=1,snapshot=None,units=UCArray(),interactives=UCArray(),
                      complete=True,reason="none",index=self.fx.history.index,checks=256,tiles=12,los=32,cover=12,rays=8)
        values.update(overrides)
        return self.api.TryShort(self.driver,self.unit,self.path,*values.values())

    def test_supported_progress_and_budget(self):
        """Trade bounded progress only with enough of every shared budget."""
        for overrides in (dict(checks=0),dict(tiles=0),dict(cover=0),dict(los=0),dict(complete=False),
                          dict(goal=0),dict(index=-1),dict(score=54.51),dict(score=80)):
            self.assertFalse(self.shorter(**overrides),overrides)
        self.fx.urgent = True
        self.assertFalse(self.shorter())
        self.fx.urgent = False
        self.cache.BuildPathToTile.assert_not_called()
        self.assertTrue(self.shorter(score=54.5),self.api.Describe(12,True,27))
        self.assertEqual(self.path[:3],self.api.ShortPath)
        self.cache.BuildPathToTile.assert_called_once()
        self.assertIn("gate=shorter",self.api.Describe(12,True,27))

    def test_comparison_scope(self):
        """Duplicate, over-budget and unrelated winners cannot inherit a shortened route."""
        self.api.Observe(99,self.path,0)
        self.api.Observe(self.unit.ObjectID,UCArray(self.path[:-1]),1)
        for i in range(1,8):
            self.api.Observe(i,self.path,1)
        self.assertTrue(self.api.HasGap())
        self.assertFalse(self.api.Matches(self.unit.ObjectID,UCArray(self.path[:-1])))
        self.assertFalse(self.api.Matches(6,self.path))
        self.assertTrue(self.api.Matches(5,self.path))
        self.assertEqual(6,self.api.Describe(5,True,32).count("uncovered="))
        self.fx.world.NumRebuilds += 1
        self.assertFalse(self.shorter())
        self.cache.BuildPathToTile.assert_not_called()

    def move_order(self, recording=True, planner="mission", **overrides):
        """Join the real winner correction, final validity check and native move on the same state."""
        start = MAIN.index("if (bHavePlan && bMove && bSelectedRoute && BestUnit != none")
        stop = MAIN.index('if (bHavePlan && bMove && BestUnit != none && BestMovePlanner == "mission"',start)
        correction = MAIN[start:stop].replace("class'APX_CivilianRescueKnowledge'.static.","Rescue.")
        correction = correction.replace('Approach.ShortEvidence @ "', 'Approach.ShortEvidence + " ')
        gate = MAIN.index("bCheckApproach =")
        check = validation()
        submit = MAIN.index("MoveAPBefore = BestUnit.NumActionPoints();",gate)
        send = MAIN[submit:MAIN.index(";",MAIN.index("bSuccess = PC.GameStateMoveUnitSingle",submit))+1]
        decision = compile_fragment("CurrentFireDecision","HistoryIndex,PlayerID",
            function_body(CONTROL,"CurrentFireDecision"),dict(WorldInfo=NS(Pauser=None),TACTICALRULES=self.rules,
                IsCurrentAidDecision=self.driver.IsCurrentAidDecision))
        slot = compile_fragment("RevealedOpeningSlot","Evidence",function_body(CONTROL,"RevealedOpeningSlot"),
            dict(InStr=lambda t,key:t.find(key),Len=len,Mid=lambda t,i:t[i:],Left=lambda t,n:t[:n],INDEX_NONE=-1))
        self.submit,self.stop,self.log = Mock(return_value=True),Mock(),Mock()
        env = dict(PullView=None,Approach=self.api,self=self.driver,BestLocations=[], OrderGuard=None, PermitSubmission=lambda *_:True,
        PC=NS(m_kPathingPawn=NS(ClearAllWaypoints=lambda:None),GameStateMoveUnitSingle=self.submit),XGUnit=lambda v:v,
            bHavePlan=True,bMove=True,bArea=False,bSelectedRoute=True,bPreContactPoisonPrepared=False,
            bCombatThreats=False,bPatrolActive=False,PatrolAmbushPlanner=NS(HasActiveStaging=lambda:False),
            DetonationDecisionHistory=-1,INDEX_NONE=-1,bAnyReadyObjective=False,bSquadUrgentHealAvailable=False,
            CivilianMargin=-1,RevealedOpeningSlot=slot,Rescue=NS(RescueObjectivePhase=lambda _:0),FocusBattle=None,
            PlayerState=NS(PlayerTurnCount=1),PlayerRef=ambush.reference(1),FocusHistoryIndex=self.fx.history.index,
            RouteTempo=None,ExplosionSnapshot=None,ContactSnapshotUnits=UCArray(),ContactSnapshotInteractives=UCArray(),
            bContactSnapshotComplete=True,ContactSnapshotReason="none",RemainingRoutineContactChecks=256,
            RemainingContactTiles=12,RemainingContactLOS=32,RemainingTempoCoverChecks=12,RemainingConcealmentChecks=8,
            BestUnit=self.unit,BestAction=self.row,BestTargetIndex=-1,CurrentFireDecision=decision,
            MissionRecorder=self.log if recording else None,DecisionInterval=0.1,FMax=max,
            DetonationCaptureFrame=self.frame,RejectedContactFrame=None,StopWithStatus=self.stop,StatusNoPlan=9)
        env.update(overrides, Planner=planner)
        before = ('global RejectedContactFrame; BestMovePlanner=Planner; bPreContactChoice=false; '
                  'bSelectedFirstBlue=true; BestScore=27; '
                  'BestMissionContactEvidence="status=1 reason=revealed_native_geometry_los opening_slot=2 ";')
        after = "return (bSuccess,BestScore,bPreContactChoice,bSelectedFirstBlue,BestMissionContactEvidence);"
        return compile_fragment("Order","BestPath,BestRouteGoal",before+correction+check+send+after,env)

    def test_actual_submission(self):
        """Send exactly the checked first half, with matching evidence and no second blue ticket."""
        run = self.move_order()
        result = run(self.path,self.goal)
        self.assertEqual((True,33.5,True,False),result[:4])
        self.assertIn("contact_approach=shorter",result[4])
        self.submit.assert_called_once()
        self.assertEqual(self.path[:3],self.submit.call_args.args[1])
        self.log.QueueRoutineOverwatchMarker.assert_called_once()
        self.assertIn("gate=shorter",self.log.QueueRoutineOverwatchMarker.call_args.args[1])
        self.assertEqual(2,self.cover.call_count)
        self.assertEqual(1,self.m.TryFinishBudgetPreparation.call_count)

    def test_without_recorder(self):
        """Disabling evidence leaves both the order and native reconstruction count unchanged."""
        result = self.move_order(False)(self.path,self.goal)
        self.assertEqual((True,33.5,True,False),result[:4])
        self.assertEqual(self.path[:3],self.submit.call_args.args[1])
        self.cache.BuildPathToTile.assert_called_once()
        self.log.QueueRoutineOverwatchMarker.assert_not_called()

    def test_mid_path_hazard(self):
        """A hazard in transit rejects an otherwise better destination."""
        self.hazards.add(self.path[1])
        result = self.move_order()(self.path,self.goal)
        self.assertFalse(result[2])
        self.assertEqual("path_traversal",self.api.Gate)
        self.m.TryFinishBudgetPreparation.assert_not_called()

    def test_mid_path_cost(self):
        """An impossible intermediate cost invalidates the shorter blue even with a cheap endpoint."""
        self.cache.GetPathCostToTile.side_effect = lambda t: 12 if t==self.path[1] else 2
        self.assertFalse(self.shorter())
        self.assertEqual("blue_cost",self.api.Gate)

    def test_repeat_veto(self):
        """The candidate can fail its visit check without suppressing the ordinary winner."""
        self.driver.CanUseMove.side_effect = lambda unit,path:path[-1]!=self.path[2]
        self.assertFalse(self.move_order()(self.path,self.goal)[2])
        self.assertEqual("visited",self.api.Gate)
        self.assertEqual(self.path,self.submit.call_args.args[1])

    def test_contested_path_and_protected_objectives(self):
        """No shortening during priority work or when the short path itself has contact."""
        for overrides in (dict(bPatrolActive=True),dict(CivilianMargin=0),dict(bAnyReadyObjective=True),
                          dict(bSquadUrgentHealAvailable=True),dict(DetonationDecisionHistory=2)):
            self.assertFalse(self.move_order(**overrides)(self.path,self.goal)[2])
        self.cache.BuildPathToTile.assert_not_called()
        self.fx.route.fixture.detectors[self.fx.enemy.ObjectID].TileLocation = self.path[1]
        self.assertFalse(self.shorter(units=self.fx.refs))
        self.assertEqual("contact_rejected",self.api.Gate)

    def test_changed_during_assessment(self):
        """Detect a map rebuild during the last cover check and discard the whole decision."""
        def rebuild(*_):
            """Change the world stamp without changing the route or history ID."""
            self.fx.world.NumRebuilds += 1
            return 0
        self.cover.side_effect = rebuild
        self.assertIsNone(self.move_order()(self.path,self.goal))
        self.assertEqual("stale",self.api.Gate)
        self.submit.assert_not_called()

    def test_changed_during_preview(self):
        """Recheck history after evidence is captured and immediately before native dispatch."""
        run = self.move_order()
        self.log.QueueRoutineOverwatchMarker.side_effect = lambda *_:setattr(self.fx.history,"index",-2)
        self.assertIsNone(run(self.path,self.goal))
        self.submit.assert_not_called()

    def test_inactive_controller(self):
        """OFF, pause and changed local player suppress submission without consuming the retry."""
        for cause in ("off","paused","player"):
            run = self.move_order(bAnyReadyObjective=True)
            self.driver.IsCurrentAidDecision.__globals__["bEnabled"] = cause!="off"
            run.__globals__["CurrentFireDecision"].__globals__["WorldInfo"].Pauser = 1 if cause=="paused" else None
            self.rules.GetLocalClientPlayerObjectID = lambda:2 if cause=="player" else 1
            self.assertIsNone(run(self.path,self.goal))
            self.assertIsNone(run.__globals__["RejectedContactFrame"])
            self.submit.assert_not_called()

    def test_last_civilian_move_checks_live_offer(self):
        """Either rescue planner needs an owned, current move even without a contact correction."""
        for planner in ("civilian_progress", "civilian_rescue"):
            for legal in (True, False):
                self.row.AvailableCode = "AA_Success" if legal else "AA_NoActionPoints"
                run = self.move_order(recording=False, planner=planner, CivilianMargin=0, bSelectedRoute=False)
                result = run(self.path, self.goal)
                self.assertEqual(legal, result is not None)
                self.assertEqual(int(legal), self.submit.call_count)
                if legal:
                    self.assertEqual(self.path, self.submit.call_args.args[1])

    def test_invalid_offer_and_retry(self):
        """An unavailable order never reaches the engine, even if the same frame repeats."""
        self.row.AvailableCode = "AA_NoActionPoints"
        run = self.move_order(bAnyReadyObjective=True)
        self.assertIsNone(run(self.path,self.goal))
        self.stop.assert_not_called()
        self.assertIsNone(run(self.path,self.goal))
        self.stop.assert_called_once()
        self.submit.assert_not_called()

    def test_action_and_targets(self):
        """Compare a real cache read against the saved target, extras, owner and repeat permission."""
        self.row.AvailableTargets.append(ambush.target(90,[ambush.reference(91)]))
        original = deepcopy(self.row)
        def ready():
            """Run the same final read after changing one observed property."""
            return self.api.Ready(self.driver,1,self.fx.history.index,self.unit,False,self.path,original,0)
        self.assertTrue(ready())
        self.row.AvailableTargets[0].AdditionalTargets[0].ObjectID = 93
        self.assertFalse(ready())
        self.row.AvailableTargets[0] = ambush.target(89,[ambush.reference(91)])
        self.assertFalse(ready())
        self.row.AvailableTargets[0] = ambush.target(90,[ambush.reference(91)])
        self.driver.CanUseAction.return_value = False
        self.assertFalse(ready())
        self.driver.CanUseAction.return_value = True
        self.fx.history.objects[775].OwnerStateObject.ObjectID = 9
        self.assertFalse(ready())
