"""#151: real native-action scan, typed AP projection, route and controller gates.

Native own weapons/cost callbacks, available action cache, path geometry and
risk use explicit test doubles. The fixtures do not execute WOTC or submit AP.
"""
from types import SimpleNamespace as NS
from unittest.mock import Mock
import re
import unittest

import test_routine_contact_budget_v55 as previous
from test_live_unit_stats import UCArray
from test_ui_gating import function_body
from uc_math import load_uc_function

COMBAT=previous.CLASSES/"APX_CombatPlanner.uc"
ECONOMY=previous.CLASSES/"APX_ActionEconomy.uc"
CONTROLLER=previous.CONTROLLER
MISSION=previous.MISSION


def compile_actual(name,args,body,env):
    """Adapt only the real code's known array-copy, native out and loop boundaries."""
    for cls,alias in (("APX_ActionEconomy","Economy"),("APX_MissionPlanner","Mission")):
        body=body.replace("class'"+cls+"'.static.",alias+".")
    body=body.replace("class'APX_CombatPlanner'.default.","CombatDefaults.")
    body=body.replace("class'X2AbilityCost_ActionPoints'","'ActionPointsCost'")
    body=body.replace("ClipSize / 3","ClipSize // 3")
    body=body.replace("local array<name> SeenTypes, RemainingPoints;",
                      "local array<name> SeenTypes; local array<name> RemainingPoints;")
    body=body.replace("foreach Ability.GetMyTemplate().AbilityCosts(Cost)",
                      "for Cost in Ability.GetMyTemplate().AbilityCosts")
    body=body.replace("RemainingPoints = UnitState.ActionPoints;",
                      "RemainingPoints = MakePoints(UnitState.ActionPoints);")
    for variable,array in (("Index","Upgrades"),("Index","Action.AvailableTargets"),
                           ("Index","ActionUses"),("TypeIndex","APCost.AllowedTypes"),
                           ("PointIndex","RemainingPoints")):
        body=body.replace(f"for ({variable} = 0; {variable} < {array}.Length; ++{variable})",
                          f"for {variable} in range({array}.Length)")
    body=body.replace("for (TypeIndex = APCost.AllowedTypes.Length - 1;\n            TypeIndex >= 0 && Consumed < Required; --TypeIndex)",
                      "for TypeIndex in range(APCost.AllowedTypes.Length - 1,-1,-1)")
    body=body.replace("for (PointIndex = RemainingPoints.Length - 1;\n                PointIndex >= 0 && Consumed < Required; --PointIndex)",
                      "for PointIndex in range(RemainingPoints.Length - 1,-1,-1)")
    # The original loop conditions also stop once required points were consumed.
    body=body.replace("if (RemainingPoints[PointIndex] == APCost.AllowedTypes[TypeIndex])\n                {",
                      "if (Consumed < Required && RemainingPoints[PointIndex] == APCost.AllowedTypes[TypeIndex])\n                {")
    body=re.sub(r"if \(!Economy.ProjectAfterAction\((.*?)\)\)",
                r"bProjected, RemainingPoints = Economy.ProjectAfterAction(\1); if (!bProjected)",
                body,flags=re.S)
    body=re.sub(r"PointCost = ReadReloadPointCost\((.*?)\);",
                r"PointCost, RetainedTotal, RetainedStandard = ReadReloadPointCost(\1);",
                body,flags=re.S)
    body=re.sub(r"RangedRisk = DefensiveRisk\((.*?)\);",
                r"RangedRisk, RangedThreats, NearbyMelee = DefensiveRisk(\1);",
                body,flags=re.S)
    body=re.sub(r"CandidateScore = ScoreSelfAction\((.*?)\);",
                r"CandidateScore, iDeferReload = ScoreSelfAction(\1);",
                body,flags=re.S)
    return previous.compile_fragment(name,args,body,env)


class ReloadReserveTests(unittest.TestCase):
    """Exercise all new methods and the actual normal self-action/controller flow."""

    def setUp(self):
        """Install two local soldiers, their current native cache, and real scoring helpers."""
        self.route=previous.RoutineContactBudgetTests()
        self.route.setUp()
        self.source=COMBAT.read_text(encoding="utf-8-sig")
        self.controller=CONTROLLER.read_text(encoding="utf-8-sig")
        self.objects={}
        self.caches={}
        self.visible=UCArray()
        self.lane=False
        self.context=NS(combat=False,patrol=False,staging=False,urgent=False,
                        deadline=False,bleeding=False,evac=False,poison=False)
        self.defaults=NS(ReloadAbilities=UCArray(["Reload"]),
                         OverwatchAbilities=UCArray(["Overwatch"]),
                         HunkerAbilities=UCArray(["HunkerDown"]))
        self.history=NS(GetGameStateForObjectID=lambda oid:self.objects.get(oid))
        self.rules=NS(GetLocalClientPlayerObjectID=lambda:1)
        self.helpers={}
        self.env=dict(XCOMHISTORY=self.history,TACTICALRULES=self.rules,
                      XComGameState_Ability=lambda x:x,XComGameState_Item=lambda x:x,
                      X2AbilityCost_ActionPoints=lambda x:x if getattr(x,"kind",None)=="AP" else None,
                      X2WeaponTemplate=lambda x:x if getattr(x,"kind",None)=="weapon" else None,
                      eTeam_XCom="XCom", INDEX_NONE=-1, default=self.defaults,
                      CombatDefaults=self.defaults, Max=max, FMax=max, FMin=min,
                      eInvSlot_PrimaryWeapon="Primary", eStat_HP="HP",
                      MakePoints=previous.RouteCandidateArray,
                      MakeAction=lambda:NS(AbilityObjectRef=NS(ObjectID=0),AvailableTargets=UCArray()),
                      ReadCache=lambda unit:NS(AvailableActions=self.caches[unit.ObjectID]),
                      ReadVisible=lambda:UCArray(self.visible),
                      DefensiveRisk=lambda *_:(0,0,0),
                      HasPlausibleLocalReactionLane=lambda *_:self.lane)
        self.env.update({name:load_uc_function(COMBAT,name) for name in
            ("ScorePartialReload","ScoreEmptyReload","ScoreOverwatchDefense",
             "ScoreHunkerDefense","GuardOverwatchForKnownAlly")})
        self.env["FClamp"]=lambda x,a,b:max(a,min(b,x))
        self.install(1)
        self.install(2)
        self.bind_helpers()

    @staticmethod
    def cost(points=1,free=False,consume_all=False,types=("standard","runandgun"),**overrides):
        """Native exact typed cost; point and consumption APIs are explicit doubles."""
        fields=dict(kind="AP",Class="ActionPointsCost",iNumPoints=points,
                    bMoveCost=False,bAddWeaponTypicalCost=False,bFreeCost=free,
                    AllowedTypes=UCArray(types),
                    GetPointCost=lambda *_:max(1,points) if consume_all else points,
                    ConsumeAllPoints=lambda *_:consume_all)
        fields.update(overrides)
        return NS(**fields)

    def install(self,uid,ammo=1,clip=6,points=("standard","standard")):
        """Register current native self actions and their actual owned source weapon."""
        unit=self.route.fixture.soldier(uid)
        unit.ActionPoints=previous.RouteCandidateArray(points)
        unit.GetAssociatedPlayerID=lambda:1
        unit.GetTeam=lambda:"XCom"
        unit.IsAbleToAct=lambda:True
        unit.GetReference=lambda:NS(ObjectID=uid)
        unit.ControllingPlayer=NS(ObjectID=1)
        unit.NumActionPoints=lambda kind=None:len(unit.ActionPoints) if kind is None else unit.ActionPoints.count(kind)
        unit.GetCurrentStat=lambda _:5
        unit.GetMaxStat=lambda _:5
        unit.IsBurning=lambda:False
        weapon=NS(ObjectID=uid*100+10,bRemoved=False,OwnerStateObject=NS(ObjectID=uid),
                  Ammo=ammo,clip=clip,upgrades=UCArray(),upgrade_names=UCArray(),
                  GetMyTemplate=lambda:NS(kind="weapon"))
        weapon.GetClipSize=lambda:weapon.clip
        weapon.GetMyWeaponUpgradeTemplateNames=lambda:weapon.upgrade_names
        weapon.GetMyWeaponUpgradeTemplates=lambda:weapon.upgrades
        unit.GetItemInSlot=lambda _:weapon
        self.objects[weapon.ObjectID]=weapon
        self.objects[uid]=unit
        self.caches[uid]=UCArray()
        for offset,name in enumerate(("Reload","Overwatch")):
            tpl=NS(AbilityCosts=UCArray([self.cost()]),AbilityMultiTargetStyle=None)
            aid=uid*100+offset+20
            ability=NS(ObjectID=aid,OwnerStateObject=NS(ObjectID=uid),
                       SourceWeapon=NS(ObjectID=weapon.ObjectID),GetMyTemplate=lambda t=tpl:t,
                       GetMyTemplateName=lambda n=name:n)
            self.objects[aid]=ability
            self.caches[uid].AddItem(NS(AbilityObjectRef=NS(ObjectID=aid),bInputTriggered=True,
                AvailableCode="AA_Success",bFreeAim=False,
                AvailableTargets=UCArray([NS(PrimaryTarget=NS(ObjectID=uid))])))
        return unit,weapon,self.objects[uid*100+20]

    def bind(self,name,args,body=None,env=None):
        """Compile actual method or explicitly delimited production fragment."""
        if body is None:
            body=function_body(self.source,name)
        self.helpers[name]=compile_actual(name,args,body,{**self.env,**self.helpers,**(env or {})})
        return self.helpers[name]

    def bind_helpers(self):
        """Use real typed-point projection rather than an invented AP-count rule."""
        body=function_body(ECONOMY.read_text(encoding="utf-8-sig"),"ProjectAfterAction")
        body=body.replace("return false;","return (false,RemainingPoints);")
        body=body.replace("return true;","return (true,RemainingPoints);")
        project=self.bind("ProjectAfterAction","Ability,UnitState,RemainingPoints",body,
                          dict(MeetsPointRequirement=load_uc_function(ECONOMY,"MeetsPointRequirement")))
        self.env["Economy"]=NS(ProjectAfterAction=project)
        self.bind("ReloadCostHasNoUpgradeOverride","Weapon")
        self.bind("IsOwnedReloadSource","UnitState,Ability,Weapon")
        body=function_body(self.source,"ReadReloadPointCost")
        for value in ("-1","Cost"):
            body=body.replace("return "+value+";","return ("+value+",RetainedTotal,RetainedStandard);")
        self.bind("ReadReloadPointCost","UnitState,Ability,Weapon,RetainedTotal,RetainedStandard",body)
        self.bind("DescribeReloadReserve","UnitState,Ability")
        body=function_body(self.source,"ScoreReloadReserve")
        body=re.sub(r"return (.*?);",r"return (\1,iDeferReload);",body,flags=re.S)
        self.bind("ScoreReloadReserve",
            "Ammo,ClipSize,PointCost,RetainedTotal,RetainedStandard,StandardBefore,LegacyScore,iDeferReload",body)
        body=function_body(self.source,"ScoreSelfAction")
        body="RetainedTotal = 0; RetainedStandard = 0; RangedThreats = 0; NearbyMelee = 0;"+body
        # ScoreReloadReserve returns the actual scalar/out pair at this boundary.
        body=re.sub(r"return (?!ScoreReloadReserve\()(.*?);",
                    r"return (\1,iDeferReload);",body,flags=re.S)
        self.bind("ScoreSelfAction","UnitState,Ability,AbilityName,VisibleEnemies,bSquadOverwatchSafe,bRecentContact,bRoutineReloadPolicy,iDeferReload",body)
        self.bind("FindSelfTarget","Action,UnitID")

    def weapon(self,uid=1):
        """Return the installed native own item, not inferred primary metadata."""
        return self.objects[uid*100+10]

    def reload(self,uid=1):
        """Return the installed native reload ability."""
        return self.objects[uid*100+20]

    def set_points(self,uid,*points):
        """Replace fixture AP only to establish another decision snapshot."""
        self.objects[uid].ActionPoints[:]=points

    def choose(self,uid=1,routine=True,recent=False,safe=True):
        """Execute the actual native scan and self-action branch of ChooseAction.

        The fixture cache only contains self actions, so unrelated attack,
        heal and support branches are not compiled in this limited adapter.
        """
        source=function_body(self.source,"ChooseAction")
        end=source.index("AbilityName = Ability.GetMyTemplateName();")+len("AbilityName = Ability.GetMyTemplateName();")
        prefix=source[:end]
        prefix=prefix.replace("Action = EmptyAction;","EmptyAction = MakeAction(); bFound = false; iDeferReload = 0; Action = EmptyAction;")
        prefix=prefix.replace("if (!\x60TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))",
                              "UnitCache = ReadCache(UnitState); if (UnitCache == none)")
        prefix=prefix.replace("class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(\n        UnitState.ControllingPlayer.ObjectID, VisibleEnemies);","VisibleEnemies = ReadVisible();")
        start=source.index("SelfIndex = FindSelfTarget(")
        end=source.rindex("return bFound;")
        branch=source[start:end].rstrip()
        branch=branch[:branch.rfind("}")].rstrip()
        branch=branch[:branch.rfind("}")].rstrip()
        guard_start=source.index("if (AbilityTemplate.AbilityMultiTargetStyle != none")
        guard_end=source.index("if (default.AttackAbilities.Find",guard_start)
        guard=source[guard_start:guard_end]
        body=prefix+guard+branch+"} return bFound;"
        outputs=",Action,TargetIndex,Score,DeferredReload,DeferredReloadTarget,DeferredReloadScore"
        body=body.replace("return false;","return (false"+outputs+");")
        body=body.replace("return bFound;","return (bFound"+outputs+");")
        run=self.bind("ChooseSelf","UnitState,Action,TargetIndex,Score,bSquadOverwatchSafe,bRecentContact,bRoutineReloadPolicy,DeferredReload,DeferredReloadTarget,DeferredReloadScore",body)
        return run(self.objects[uid],None,-1,0,safe,recent,routine,None,-1,0)

    def points(self,uid=1):
        """Read actual supported AP projection, clearing unknown outputs."""
        return self.helpers["ReadReloadPointCost"](self.objects[uid],self.reload(uid),
                                                   self.weapon(uid),99,99)

    def test_native_typed_cost_and_stock_upgrade_unknown(self):
        """Prove cost from actual copy; free-upgrade callback is never invoked."""
        self.assertEqual((1,1,1),self.points())
        self.assertEqual(["standard","standard"],self.objects[1].ActionPoints)
        self.set_points(1,"standard","runandgun")
        self.assertEqual((1,1,1),self.points()) # specific AP consumed first
        self.set_points(1,"standard")
        self.assertEqual((1,0,0),self.points())
        tpl=self.reload().GetMyTemplate()
        tpl.AbilityCosts[:]=[self.cost(free=True)]
        self.assertEqual((0,1,1),self.points())
        self.set_points(1)
        self.assertEqual((-1,-1,-1),self.points()) # native free still requires eligible AP
        self.set_points(1,"standard")
        tpl.AbilityCosts[:]=[self.cost(consume_all=True)]
        self.assertEqual((1,0,0),self.points())
        tpl.AbilityCosts[:]=[]
        self.assertEqual((0,1,1),self.points())
        tpl.AbilityCosts[:]=[self.cost()]
        item=self.weapon()
        callback=Mock(side_effect=AssertionError("would mutate FreeReload counter"))
        item.upgrade_names[:]=["AutoLoader"]
        item.upgrades[:]=[NS(DataName="AutoLoader",FreeReloadCostFn=callback)]
        self.assertFalse(self.helpers["ReloadCostHasNoUpgradeOverride"](item))
        self.assertEqual((-1,-1,-1),self.points())
        callback.assert_not_called()
        item.upgrades[:]=[NS(DataName="AutoLoader",FreeReloadCostFn=None)]
        self.assertTrue(self.helpers["ReloadCostHasNoUpgradeOverride"](item))
        self.assertEqual((1,0,0),self.points())
        item.upgrades[:]=[None]
        self.assertEqual((-1,-1,-1),self.points())
        item.upgrades[:]=[]
        self.assertEqual((-1,-1,-1),self.points())

    def test_invalid_source_owner_and_unmodeled_cost(self):
        """No assumed cost from wrong weapon, foreign owner, duplicate AP type or subclass."""
        unit=self.objects[1]
        item=self.weapon()
        ability=self.reload()
        tpl=ability.GetMyTemplate()
        for cost in (self.cost(Class="CustomAP"),self.cost(bMoveCost=True),
                     self.cost(bAddWeaponTypicalCost=True),self.cost(points=-1),
                     self.cost(types=("standard","standard")),NS(kind="Other")):
            tpl.AbilityCosts[:]=[cost]
            self.assertEqual((-1,-1,-1),self.points())
        tpl.AbilityCosts[:]=[self.cost(),self.cost()]
        self.assertEqual((-1,-1,-1),self.points())
        tpl.AbilityCosts[:]=[self.cost()]
        ability.SourceWeapon.ObjectID=0
        self.assertEqual((-1,-1,-1),self.points())
        ability.SourceWeapon.ObjectID=item.ObjectID
        item.OwnerStateObject.ObjectID=2
        self.assertEqual((-1,-1,-1),self.points())
        item.OwnerStateObject.ObjectID=1
        unit.GetAssociatedPlayerID=lambda:99
        self.assertEqual((-1,-1,-1),self.points())
        unit.GetAssociatedPlayerID=lambda:1
        item.bRemoved=True
        self.assertEqual((-1,-1,-1),self.points())
        item.bRemoved=False
        self.set_points(1,*(["standard"]*17))
        self.assertEqual((-1,-1,-1),self.points())

    def test_reserve_scores_and_empty_combat_policy(self):
        """Differentiate low/full/near-full, verified free and paid final AP."""
        score=self.helpers["ScoreReloadReserve"]
        for args,want in (((1,6,1,1,1,2,12,False),(81,False)),
                          ((2,6,1,1,1,2,12,False),(81,False)),
                          ((3,6,1,1,1,2,12,False),(12,False)),
                          ((5,6,1,1,1,2,12,False),(12,False)),
                          ((5,6,1,0,0,1,12,False),(12,True)),
                          ((1,6,1,0,0,1,12,False),(12,True)),
                          ((0,6,1,0,0,1,18,False),(18,False)),
                          ((5,6,0,1,1,1,12,False),(81,False)),
                          ((5,6,-1,-1,-1,1,12,False),(12,False)),
                          ((6,6,0,1,1,1,12,False),(-10000,False)),
                          ((7,6,1,1,1,2,12,False),(-10000,False))):
            self.assertEqual(want,score(*args))
        self.assertEqual((12,False),score(1,6,1,1,0,1,12,False))
        self.assertEqual(35,self.env["ScoreEmptyReload"](True,False))
        self.assertEqual(35,self.env["ScoreEmptyReload"](False,True))

    def test_actual_self_scan_cost_and_native_availability(self):
        """The current available-action scan retains only native legal deferred candidates."""
        result=self.choose()
        self.assertEqual((True,120,81,-10000),(result[0],result[1].AbilityObjectRef.ObjectID,result[3],result[6]))
        self.weapon().Ammo=5
        self.set_points(1,"standard")
        result=self.choose()
        self.assertEqual((True,121,2,120,12),(result[0],result[1].AbilityObjectRef.ObjectID,
                         result[3],result[4].AbilityObjectRef.ObjectID,result[6]))
        self.caches[1][0].AvailableCode="AA_CannotAfford_ActionPoints"
        self.assertEqual(-10000,self.choose()[6])
        self.caches[1][0].AvailableCode="AA_Success"
        self.caches[1][0].bInputTriggered=False
        self.assertEqual(-10000,self.choose()[6])
        self.caches[1][0].bInputTriggered=True
        self.caches[1][0].AvailableTargets[0].PrimaryTarget.ObjectID=2
        self.assertEqual(-10000,self.choose()[6])
        self.caches[1][0].AvailableTargets[0].PrimaryTarget.ObjectID=1
        self.weapon().Ammo=6
        self.assertEqual(121,self.choose()[1].AbilityObjectRef.ObjectID)
        self.weapon().Ammo=0
        self.visible.AddItem(NS(ObjectID=999))
        self.lane=True
        result=self.choose()
        self.assertEqual((120,35,-10000),(result[1].AbilityObjectRef.ObjectID,result[3],result[6]))
        self.weapon().Ammo=5
        result=self.choose()
        self.assertEqual((121,17,-10000),(result[1].AbilityObjectRef.ObjectID,result[3],result[6]))
        self.visible.Length=0
        self.lane=False
        self.weapon().Ammo=5
        self.reload().GetMyTemplate().AbilityCosts[:]=[self.cost(free=True)]
        result=self.choose()
        self.assertEqual((120,81,-10000),(result[1].AbilityObjectRef.ObjectID,result[3],result[6]))

    def route_proposal(self,uid=1,mode="clear",gain_override=None):
        """Actual route prefix/local scoring and contact gates on a native-cache fixture."""
        unit=self.objects[uid]
        evidence,deferred,checks,records=[],[],[],[]
        if mode=="none":
            candidates=[]
            gain=8
            tempo=None
        elif mode=="memory":
            candidates=[[0,-100,-200,-300,-400,-500,-600]]
            gain=8
            tempo=self.route.tempo_memory(5000,-600,unit_id=uid)
        else:
            candidates=[[0,-100,-200,-300,-400,-500,-600]]
            gain=60
            tempo=None
        if gain_override is not None:
            gain=gain_override
        result=self.route.choose_route(unit,[],candidates,[1024,128,512],records,
                                      local_gain=gain,tempo=tempo,evidence=evidence,
                                      deferred=deferred,path_checks=checks)
        return NS(unit=unit,found=result[0],path=result[1],score=result[2],
                  routine=result[3],ticket=result[4],deferred=deferred[0],
                  deferred_score=deferred[1],evidence=evidence[0],deferred_evidence=evidence[1],
                  checks=checks)

    def controller_selection(self,proposals,visited=(),recent=False,used=()):
        """Real self candidates -> real ordinary squad competition -> deferred reinsertion."""
        make=function_body(self.controller,"MakeDecision")
        start=make.index("if (TraceCandidateAction(UnitState, \"combat\", Candidate,")
        end=make.index("bReadyObjectiveCandidate =",start)
        combat=make[start:end].rstrip()
        combat=combat[:combat.rfind("}")].rstrip()
        start=make.index("if (DeferredReloadScore > -1000.0 && bCandidateMove")
        end=make.index('if (bCandidateMove && MissionMovePlanner == "mission"',start)
        useful=make[start:end]
        start=make.index("if (bCandidateMove\n            && TraceCandidateMove")
        end=make.index('if (MissionMoveOutcome != "selected"',start)
        move=make[start:end]
        start=make.index("if (DeferredReloadScore > -1000.0 && !bUsefulReloadMove")
        end=make.index("if (ExploreUnseenMap",start)
        fallback=make[start:end].rstrip()
        fallback=fallback[:fallback.rfind("}")].rstrip()
        start=make.index("bRoutineReloadPolicy = ")
        end=make.index("bUsefulReloadMove = false;",start)
        scope=make[start:end]
        can_move=previous.compile_fragment("CanUseMove",
            "UnitState,Path,bEmergencyRevisit=False,bVerifiedReposition=False,ScanReason=''",
            function_body(self.controller,"CanUseMove"),
            dict(VisitedPositions=UCArray([NS(UnitID=i,Tile=t,bLeftWhileConcealed=False)
                                           for i,t in visited]),
                 IsPostRevealShotReturn=load_uc_function(CONTROLLER,"IsPostRevealShotReturn")))
        useful_move=self.bind("IsUsefulReloadMove","UnitState,Path,Score",
                    function_body(self.controller,"IsUsefulReloadMove"),dict(CanUseMove=can_move))
        can_action=self.bind("CanUseAction","UnitState,Action,TargetIndex",
            "TargetID = 0;"+function_body(self.controller,"CanUseAction"),
            dict(bSquadOverwatchSafe=True,ActionUses=UCArray(used),MaxSameActionPerTurn=1,
                 Mission=NS(IsRequiredSweepEvacuationBlocked=lambda _:False)))
        env=dict(CanUseMove=can_move,IsUsefulReloadMove=useful_move,CanUseAction=can_action,
                 TraceCandidateMove=lambda *_:True,TraceCandidateAction=lambda *_:True,
                 Mission=NS(HasActiveMissionDeadline=lambda:self.context.deadline,
                            HasBleedingSquadmate=lambda _:self.context.bleeding,
                            ShouldEvacuate=lambda _:self.context.evac),
                 Hazard=NS(NeedsPoisonEscape=lambda _:self.context.poison),
                 PatrolAmbushPlanner=NS(HasActiveStaging=lambda:self.context.staging),
                 ChooseSelf=lambda unit,routine:self.choose(unit.ObjectID,routine,recent),
                 bCombatThreats=self.context.combat,bPatrolActive=self.context.patrol,
                 bSquadUrgentHealAvailable=self.context.urgent)
        body=("BestScore = -10000; BestUnit = none; BestAction = MakeAction();"
              "BestPath = UCArray(); BestLocations = UCArray(); bHavePlan = false; bMove = false; bArea = false;"
              "bSelectedFirstBlue = false; bContactSearch = false; BestMissionContactEvidence = \"\";"
              "BestMovePlanner = \"\"; MissionMovePlanner = \"mission\"; CandidateRouteGoal = 0;"
              "for Proposal in Proposals { UnitState = Proposal.unit;"+scope+
              "bUsefulReloadMove = false;"
              "Found,Candidate,TargetIndex,Score,DeferredReload,DeferredReloadTarget,DeferredReloadScore = ChooseSelf(UnitState,bRoutineReloadPolicy);"
              "if (Found) {"+combat+"}"
              "bCandidateMove = Proposal.found; CandidatePath = Proposal.path; Score = Proposal.score;"
              "iCandidateRoutine = Proposal.routine; iCandidateFirstBlue = Proposal.ticket; iCandidateEmergencyRoute = 0;"
              "DeferredBudgetPrefix = Proposal.deferred; DeferredBudgetScore = Proposal.deferred_score;"
              "CandidateContactEvidence = Proposal.evidence; DeferredContactEvidence = Proposal.deferred_evidence;"
              +useful+move+fallback+"} return (BestUnit,BestAction,BestPath,BestScore,bMove,bHavePlan);")
        run=self.bind("Select","Proposals",body,env)
        return run(proposals)

    def test_e2e_low_reserve_first_and_last_ap_useful_move(self):
        """Native available reload and actual route compete at their real scores."""
        clear=self.route_proposal()
        self.assertEqual((True,80,1),(clear.found,clear.score,clear.routine))
        chosen=self.controller_selection([clear])
        self.assertEqual((1,120,81,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.assertEqual(1,len(clear.checks))
        self.weapon().Ammo=5
        self.set_points(1,"standard")
        memory=self.route_proposal(mode="memory")
        self.assertEqual((True,8,1),(memory.found,memory.score,memory.routine))
        chosen=self.controller_selection([memory])
        self.assertEqual((1,-600,8,True),(chosen[0].ObjectID,chosen[2][-1],chosen[3],chosen[4]))
        self.assertEqual(1,len(memory.checks))
        for mode,visited in (("memory",[(1,-600)]),("none",[])):
            proposal=self.route_proposal(mode=mode)
            chosen=self.controller_selection([proposal],visited=visited)
            self.assertEqual((1,120,12,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,
                                               chosen[3],chosen[4]))
        # Another unit's route is not an alternative to spending this soldier's AP.
        self.weapon(2).Ammo=6
        self.set_points(2,"standard")
        other=self.route_proposal(uid=2,mode="memory")
        chosen=self.controller_selection([self.route_proposal(mode="none"),other])
        self.assertEqual((1,120,12,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        # A legal ordinary proposal need not have a full-intel route ticket.
        # It is useful even when already outscored by another soldier.
        other=self.route_proposal(uid=2,mode="memory",gain_override=18)
        self.assertEqual(10,other.score)
        memory.routine=0
        chosen=self.controller_selection([other,memory])
        self.assertEqual((2,10,True),(chosen[0].ObjectID,chosen[3],chosen[4]))
        # The deferred candidate must still pass the actual action retry gate.
        used=[NS(UnitID=1,AbilityID=120,TargetID=1,Count=1)]
        chosen=self.controller_selection([self.route_proposal(mode="none")],used=used)
        self.assertEqual((121,2,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.reload().GetMyTemplate().AbilityCosts[:]=[self.cost(free=True)]
        chosen=self.controller_selection([memory])
        self.assertEqual((120,81,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))

    def test_e2e_unknown_cost_and_reaction_context_preserved(self):
        """No inferred wasted AP; unchanged urgent/combat and actual reaction competition."""
        self.weapon().Ammo=5
        self.set_points(1,"standard")
        memory=self.route_proposal(mode="memory")
        cb=Mock(side_effect=AssertionError("do not call native free-reload callback"))
        self.weapon().upgrade_names[:]=["Loader"]
        self.weapon().upgrades[:]=[NS(DataName="Loader",FreeReloadCostFn=cb)]
        chosen=self.controller_selection([memory])
        self.assertEqual((120,12,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        cb.assert_not_called()
        self.weapon().upgrade_names.Length=0
        self.weapon().upgrades.Length=0
        for flag in vars(self.context):
            setattr(self.context,flag,True)
            chosen=self.controller_selection([memory])
            self.assertEqual((120,12,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]),flag)
            setattr(self.context,flag,False)
        # Existing verified native reaction lane beats paid partial reload in contact.
        self.context.combat=True
        self.visible.AddItem(NS(ObjectID=999))
        self.lane=True
        chosen=self.controller_selection([self.route_proposal(mode="none")])
        self.assertEqual((121,17,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.weapon().Ammo=0
        chosen=self.controller_selection([self.route_proposal(mode="none")])
        self.assertEqual((120,35,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))

    def test_frozen_selected_reload_fields(self):
        """Actual diagnostic reports the selected item's capacity and supported AP cost."""
        describe=self.helpers["DescribeReloadReserve"]
        expected="|reload_ammo=1|reload_clip=6|reload_ap_cost=1|reload_retained_total=1|reload_retained_standard=1"
        self.assertEqual(expected,describe(self.objects[1],self.reload()))
        self.assertEqual("",describe(self.objects[1],self.objects[121]))
        self.reload().GetMyTemplate().AbilityCosts[:]=[self.cost(free=True)]
        self.assertIn("|reload_ap_cost=0|reload_retained_total=2|reload_retained_standard=2",
                      describe(self.objects[1],self.reload()))
        cb=Mock(side_effect=AssertionError("must not invoke callback"))
        self.weapon().upgrade_names[:]=["Loader"]
        self.weapon().upgrades[:]=[NS(DataName="Loader",FreeReloadCostFn=cb)]
        self.assertEqual("|reload_ammo=1|reload_clip=6|reload_ap_cost=-1|reload_retained_total=-1|reload_retained_standard=-1",
                         describe(self.objects[1],self.reload()))
        cb.assert_not_called()
        self.assertIn("|reload_ammo=-1|reload_clip=-1|reload_ap_cost=-1",
                      describe(self.objects[2],self.reload()))
        recorder=previous.CLASSES/"APX_MissionRecorder.uc"
        prepare=function_body(recorder.read_text(encoding="utf-8-sig"),"PrepareChosenAction")
        self.assertIn("DescribeReloadReserve(UnitState, Ability)",prepare)
        self.assertNotIn("Emit(",prepare)
        # Exercise the actual pre-dispatch recorder statement and then mutate the fixture.
        self.weapon().upgrade_names.Length=0
        self.weapon().upgrades.Length=0
        self.reload().GetMyTemplate().AbilityCosts[:]=[self.cost()]
        body=prepare.replace("class'APX_CombatPlanner'.static.","").replace("PreparedChoiceFields $= ","PreparedChoiceFields += ")
        freeze=self.bind("PrepareChosenAction","UnitState,Action,TargetIndex,Score",
            body+"return PreparedChoiceFields;",dict(ActionFields=lambda *_:"|kind=action"))
        frozen=freeze(self.objects[1],self.caches[1][0],0,81)
        self.weapon().Ammo=6
        self.assertEqual("|kind=action"+expected,frozen)

    def test_source_has_one_search_and_existing_reaction_formula(self):
        """No new scan/path or AP mutation; retained candidate uses actual gates."""
        make=function_body(self.controller,"MakeDecision")
        self.assertEqual(1,make.count("class'APX_MissionPlanner'.static.ChooseMove("))
        self.assertEqual(1,make.count("class'APX_CombatPlanner'.static.ChooseAction("))
        self.assertIn("CanUseAction(UnitState, DeferredReload, DeferredReloadTarget)",make)
        self.assertLess(make.index("DeferredReloadScore > -1000.0 && !bUsefulReloadMove"),
                        make.index("if (bSquadOverwatchSafe && bPatrolActive"))
        self.assertIn("CanUseAction(PatrolSupporter, PatrolReaction, PatrolReactionIndex)",make)
        cost=function_body(self.source,"ReadReloadPointCost")
        self.assertIn("ProjectAfterAction(Ability, UnitState, RemainingPoints)",cost)
        self.assertNotIn("FreeReloadCostFn(",self.source)
        self.assertNotRegex(cost,r"UnitState\.ActionPoints\s*(?:=|\[)")
        self.assertNotIn("GetAllPathableTiles(",function_body(self.controller,"IsUsefulReloadMove"))


if __name__=="__main__":
    unittest.main()
