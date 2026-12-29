"""#151: real native-action scan, typed AP projection, route and controller gates.

Native own weapons/cost callbacks, available action cache, path geometry and
risk use explicit test doubles. The fixtures do not execute WOTC or submit AP.
"""
from types import SimpleNamespace as NS
from unittest.mock import Mock
import re
import unittest

import test_routine_contact_budget_v55 as previous
import test_required_sweep_evac_v51 as evac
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
    body=body.replace("class'X2AbilityCost_QuickdrawActionPoints'","'QuickdrawCost'")
    if name == "ProjectAfterAction":
        args += ",bAllowQuickdraw=False"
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
                r"CandidateScore, iConditionalCandidate = ScoreSelfAction(\1);",body,flags=re.S)
    body=re.sub(r"KeepOrdinaryAction\((.*?)\);",
                r"OrdinaryAction, OrdinaryTarget, OrdinaryScore = KeepOrdinaryAction(\1);",body,flags=re.S)
    return previous.compile_fragment(name,args,body,env)


def bind_movement_points(env):
    """Adapt both production typed movement methods for shared sequence fixtures."""
    body = function_body(MISSION.read_text(),"CanAttackWithActionPoints")
    body = body.replace("foreach Ability.GetMyTemplate().AbilityCosts(Cost)","for Cost in Ability.GetMyTemplate().AbilityCosts")
    body = body.replace("for (TypeIndex = 0; TypeIndex < APCost.AllowedTypes.Length; ++TypeIndex)","for TypeIndex in range(APCost.AllowedTypes.Length)")
    body = body.replace("for (PointIndex = 0; PointIndex < Points.Length; ++PointIndex)","for PointIndex in range(Points.Length)")
    affordable = previous.compile_fragment("CanAttackWithActionPoints","Ability,UnitState,Points",body,env)
    body = function_body(MISSION.read_text(),"ActionPointsAfterBlueMove")
    body = body.replace("RemainingPoints = UnitState.ActionPoints;","RemainingPoints = MakePoints(UnitState.ActionPoints);")
    body = body.replace("foreach MoveAbility.GetMyTemplate().AbilityCosts(Cost)","for Cost in MoveAbility.GetMyTemplate().AbilityCosts")
    body = re.sub(r"for \(TypeIndex = APCost.AllowedTypes.Length - 1;\s*TypeIndex >= 0 && Consumed < PointCost; --TypeIndex\)",
                  "for TypeIndex in range(APCost.AllowedTypes.Length-1,-1,-1)",body)
    body = re.sub(r"for \(PointIndex = RemainingPoints.Length - 1;\s*PointIndex >= 0 && Consumed < PointCost; --PointIndex\)",
                  "for PointIndex in range(RemainingPoints.Length-1,-1,-1)",body)
    body = body.replace("if (RemainingPoints[PointIndex] == APCost.AllowedTypes[TypeIndex])",
                        "if (Consumed < PointCost && RemainingPoints[PointIndex] == APCost.AllowedTypes[TypeIndex])")
    body = re.sub(r"return (true|false);",r"return (\1,RemainingPoints);",body)
    blue = previous.compile_fragment("ActionPointsAfterBlueMove","UnitState,RemainingPoints",body,env)
    return affordable, blue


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
        self.poison_units=set()
        self.context=NS(combat=False,patrol=False,staging=False,urgent=False,
                        deadline=False,bleeding=False,evac=False,poison=False)
        self.defaults=NS(ReloadAbilities=UCArray(["Reload"]),
                         OverwatchAbilities=UCArray(["Overwatch"]),
                         HunkerAbilities=UCArray(["HunkerDown"]),
                         HealAbilities=UCArray(["MedikitHeal"]),
                         StabilizeAbilities=UCArray(["Stabilize"]),EmergencyHealthFraction=0.25)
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
        self.install_rescue_context()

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
        unit.IsAlive=lambda:True
        unit.IsCivilian=lambda:False
        unit.IsUnitAffectedByEffectName=lambda _:False
        unit.GetUnitAffectedByEffectState=lambda _:None
        unit.GetMyTemplate=lambda:NS(bCanTakeCover=False,bIsCosmetic=False)
        unit.native_move=True
        unit.FindAbility=lambda name:NS(ObjectID=uid*100+30 if name=="StandardMove" else 0)
        unit.NumActionPointsForMoving=lambda:unit.NumActionPoints("standard")
        unit.GetVisualizer=lambda:NS(m_kReachableTilesCache=NS())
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
            tpl=NS(AbilityCosts=UCArray([self.cost()]),AbilityMultiTargetStyle=None,
                   BuildNewGameStateFn=Mock(side_effect=AssertionError("never execute the builder in planning")))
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
        project=self.bind("ProjectAfterAction","Ability,UnitState,RemainingPoints,bFromRemaining=False",body,
                          dict(MeetsPointRequirement=load_uc_function(ECONOMY,"MeetsPointRequirement")))
        self.env["Economy"]=NS(ProjectAfterAction=project,
            ScoreWithRetainedAttack=lambda unit,ability,score,enemies,*_: (score,0,0,0))
        self.bind("ReloadCostHasNoUpgradeOverride","Weapon")
        self.bind("IsOwnedReloadSource","UnitState,Ability,Weapon")
        body=function_body(self.source,"ReadReloadPointCost")
        for value in ("-1","Cost"):
            body=body.replace("return "+value+";","return ("+value+",RetainedTotal,RetainedStandard);")
        self.bind("ReadReloadPointCost","UnitState,Ability,Weapon,RetainedTotal,RetainedStandard",body)
        self.bind("DescribeReloadReserve","UnitState,Ability")
        self.bind("IsFragileSearcher","Health,Maximum")
        self.bind("SearchReloadValue","Soldier,Ability,Weapon,LegacyScore",
                  "RetainedTotal = 0; RetainedStandard = 0;"+function_body(self.source,"SearchReloadValue"))
        self.bind("ScoreReloadReserve",
            "Ammo,ClipSize,PointCost,RetainedTotal,RetainedStandard,StandardBefore,LegacyScore")
        self.bind("IsConditionalPaidPartialReload",
                  "Ammo,PointCost,StandardBefore,LegacyScore,ReserveScore")
        self.bind("KeepOrdinaryAction",
                  "Candidate,CandidateTarget,CandidateScore,OrdinaryAction,OrdinaryTarget,OrdinaryScore",
                  function_body(self.source,"KeepOrdinaryAction")+
                  "return (OrdinaryAction,OrdinaryTarget,OrdinaryScore);")
        body=function_body(self.source,"ScoreSelfAction")
        body=re.sub(r"return ([^;]+);",r"return (\1,iConditionalPaidReload);",body)
        body="RetainedTotal = 0; RetainedStandard = 0; RangedThreats = 0; NearbyMelee = 0;"+body
        body = "Guard = none;" + body.replace("new class'APX_HunkerDefense'", "NewGuard()")
        self.bind("ScoreSelfAction","UnitState,Ability,AbilityName,VisibleEnemies,bSquadOverwatchSafe,bRecentContact,bRoutineReloadPolicy,iConditionalPaidReload,ContactHistoryIndex=0,HunkerRecorder=None",body)
        self.bind("FindSelfTarget","Action,UnitID")
        self.bind("ScoreMedical","SourceUnit,TargetUnit,bStabilize")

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
        """Execute native scan, actual self-action and medical branches.

        The fixture cache contains only self and optional medical actions;
        retained attack and removable-effect queries have explicit doubles.
        """
        source=function_body(self.source,"ChooseAction")
        end=source.index("AbilityName = Ability.GetMyTemplateName();")+len("AbilityName = Ability.GetMyTemplateName();")
        prefix=source[:end]
        prefix=prefix.replace("Action = EmptyAction;","EmptyAction = MakeAction(); bFound = false; iConditionalCandidate = 0; Action = EmptyAction;",1)
        prefix=prefix.replace("if (!\x60TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))",
                              "UnitCache = ReadCache(UnitState); if (UnitCache == none)")
        prefix=prefix.replace("class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(\n        UnitState.ControllingPlayer.ObjectID, VisibleEnemies);","VisibleEnemies = ReadVisible();")
        start=source.index("SelfIndex = FindSelfTarget(")
        end=source.index("if (bFound && CivilianDelay")
        branch=source[start:end].rstrip()
        branch=branch[:branch.rfind("}")].rstrip()
        branch=branch[:branch.rfind("}")].rstrip()
        guard_start=source.index("if (AbilityTemplate.AbilityMultiTargetStyle != none")
        guard_end=source.index("if (default.AttackAbilities.Find",guard_start)
        guard=source[guard_start:guard_end]
        medical_start=source.index("else if (default.HealAbilities.Find")
        medical_end=source.index("else if (default.SupportAbilities.Find",medical_start)
        medical=source[medical_start:medical_end].replace("else if (","if (",1)
        medical=medical.replace("class'APX_MedicalApproach'.static.","Medical.")
        medical=medical.replace("for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)",
                                "for Index in range(Candidate.AvailableTargets.Length)")
        medical=medical.replace("CandidateScore = Economy.ScoreWithRetainedAttack(",
                                "CandidateScore, FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue = Economy.ScoreWithRetainedAttack(")
        medical=medical.replace("CandidateScore = class'APX_ActionEconomy'.static.ScoreWithRetainedAttack(",
                                "CandidateScore, FollowUpAbilityID, FollowUpTargetID, RetainedAttackValue = Economy.ScoreWithRetainedAttack(")
        body=prefix+guard+medical+"else {"+branch+"}} return bFound;"
        outputs=",Action,TargetIndex,Score,OrdinaryAction,OrdinaryTarget,OrdinaryScore,iConditionalPaidReload"
        body=body.replace("return false;","return (false"+outputs+");")
        body=body.replace("return bFound;","return (bFound"+outputs+");")
        run=self.bind("ChooseSelf","UnitState,Action,TargetIndex,Score,bSquadOverwatchSafe,bRecentContact,bRoutineReloadPolicy,"
            "StandingShots=None,AidReview=None,ContactHistoryIndex=0,HunkerRecorder=None",
            "FollowUpAbilityID = 0; FollowUpTargetID = 0; RetainedAttackValue = 0;"+body,
            # This cache offers no primary attacks or other low magazines.
            dict(RangedFocusTargetID=0,CivilianMargin=-1,CanStageReload=lambda *args:False,
                 XComGameState_Unit=lambda x:x,Medical=NS(HasRemovableEffect=lambda *_:False,
                 HasConfirmedPoisonRemoval=lambda *_:False,
                 PreserveLastTreatment=lambda a,t,value,n:value, ScoreUsefulHealing=lambda score,*_:score)))
        return run(self.objects[uid],None,-1,0,safe,recent,routine)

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
        builder=tpl.BuildNewGameStateFn
        tpl.BuildNewGameStateFn=None
        self.assertEqual((-1,-1,-1),self.points())
        tpl.BuildNewGameStateFn=builder
        self.assertEqual((1,1,1),self.points())
        builder.assert_not_called()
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
        for args,want in (((1,6,1,1,1,2,12),81),
                          ((2,6,1,1,1,2,12),81),
                          ((3,6,1,1,1,2,12),12),
                          ((5,6,1,1,1,2,12),12),
                          ((5,6,1,0,0,1,12),12),
                          ((1,6,1,0,0,1,12),12),
                          ((0,6,1,0,0,1,18),18),
                          ((5,6,0,1,1,1,12),81),
                          ((5,6,-1,-1,-1,1,12),12),
                          ((6,6,0,1,1,1,12),-10000),
                          ((7,6,1,1,1,2,12),-10000)):
            self.assertEqual(want,score(*args))
        self.assertEqual(12,score(1,6,1,1,0,1,12))
        self.assertEqual(35,self.env["ScoreEmptyReload"](True,False))
        self.assertEqual(35,self.env["ScoreEmptyReload"](False,True))

    def test_actual_self_scan_cost_and_native_availability(self):
        """The native scan returns the best legal ordinary self action."""
        result=self.choose()
        self.assertEqual((True,120,81),(result[0],result[1].AbilityObjectRef.ObjectID,result[3]))
        self.weapon().Ammo=5
        self.set_points(1,"standard")
        result=self.choose()
        self.assertEqual((True,120,12),(result[0],result[1].AbilityObjectRef.ObjectID,result[3]))
        self.caches[1][0].AvailableCode="AA_CannotAfford_ActionPoints"
        self.assertEqual((121,2),(self.choose()[1].AbilityObjectRef.ObjectID,self.choose()[3]))
        self.caches[1][0].AvailableCode="AA_Success"
        self.caches[1][0].bInputTriggered=False
        self.assertEqual((121,2),(self.choose()[1].AbilityObjectRef.ObjectID,self.choose()[3]))
        self.caches[1][0].bInputTriggered=True
        self.caches[1][0].AvailableTargets[0].PrimaryTarget.ObjectID=2
        self.assertEqual((121,2),(self.choose()[1].AbilityObjectRef.ObjectID,self.choose()[3]))
        self.caches[1][0].AvailableTargets[0].PrimaryTarget.ObjectID=1
        self.weapon().Ammo=6
        self.assertEqual(121,self.choose()[1].AbilityObjectRef.ObjectID)
        self.weapon().Ammo=0
        self.visible.AddItem(NS(ObjectID=999))
        self.lane=True
        result=self.choose()
        self.assertEqual((120,35),(result[1].AbilityObjectRef.ObjectID,result[3]))
        self.weapon().Ammo=5
        result=self.choose()
        self.assertEqual((121,17),(result[1].AbilityObjectRef.ObjectID,result[3]))
        self.visible.Length=0
        self.lane=False
        self.weapon().Ammo=5
        self.reload().GetMyTemplate().AbilityCosts[:]=[self.cost(free=True)]
        result=self.choose()
        self.assertEqual((120,81),(result[1].AbilityObjectRef.ObjectID,result[3]))

    def needs_poison_escape(self,unit):
        """Public harmful-cloud fixture; only local units should reach this API."""
        return self.context.poison or unit.ObjectID in self.poison_units

    def squad_reload_veto(self,units,player=1,history=True):
        """Execute the actual bounded context scan and rescue exception."""
        body=function_body(self.controller,"HasSquadReloadPriorityVeto")
        body=body.replace("class'XComGameState_EvacZone'.static.GetEvacZone","ReadEvac")
        body=body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)",
                          "for Soldier in Units")
        run=self.bind("HasSquadReloadPriorityVeto","PlayerID",
            "Checked = 0;"+body,dict(XCOMHISTORY=self.history if history else None,
                                    Units=units,Hazard=NS(NeedsPoisonEscape=self.needs_poison_escape),
                                    ReadEvac=self.read_evac_zone,
                                    Mission=NS(IsRescueEvacuation=self.evac_uc["IsRescueEvacuation"])))
        return run(player)

    def install_rescue_context(self):
        """Use the existing Sweep policy and actual native evacuation goal branch."""
        self.zone=None
        self.zone_reads=0
        self.carried=[]
        self.commander=evac.objective("KillCommander",completed=True,strategy=True)
        self.sweep=evac.objective("Sweep",tactical=True)
        goals=UCArray([self.commander,self.sweep])
        self.battle=NS(bMissionAborted=False,MapData=NS(
            ActiveMission=NS(sType="NeutralizeFieldCommander",MissionObjectives=goals)))
        self.battle.AllStrategyObjectivesCompleted=lambda:all(
            g.bCompleted for g in goals if g.bIsStrategyObjective)
        self.history.GetSingleGameStateObjectForClass=lambda *_:self.battle
        source=MISSION.read_text(encoding="utf-8-sig")
        self.evac_uc=evac.compile_gate(source,dict(
            XCOMHISTORY=self.history,XComGameState_BattleData=lambda x:x,
            eTeam_XCom="XCom",CarryName="carry",CarriedName="carried",
            CarriedUnits=self.carried,HasObjectiveInfo=lambda unit:unit.objective,
            INDEX_NONE=-1))
        evac.compile_evac_branches(source,self.evac_uc)

    def read_evac_zone(self,team):
        """Count the one current native zone query; no path probe."""
        self.assertEqual("XCom",team)
        self.zone_reads+=1
        return self.zone

    def should_evacuate(self,unit):
        """Use unchanged production policy plus the existing urgency fixture."""
        return self.context.evac or self.evac_uc["ShouldEvacuate"](unit)

    def tempo_fixture(self,uid,first_blue=False,memory=False):
        """Run actual RouteTempo methods with real accepted-visit state."""
        source=previous.TEMPO.read_text(encoding="utf-8-sig")
        visits=previous.RouteCandidateArray()
        goals=previous.RouteCandidateArray()
        env=dict(Visits=visits,Goals=goals,INDEX_NONE=-1,NS=NS,
                 EnableSequentialBlue=True,MaxVisitEntries=128,
                 EnableSoftRouteMemory=True,MaxMemoryTurns=3,
                 ReturnTilePenalty=28,RevisitTilePenalty=12,
                 Clamp=lambda x,a,b:max(a,min(x,b)),FMax=max,
                 SoftVisitPenalty=load_uc_function(previous.TEMPO,"SoftVisitPenalty"))
        body=function_body(source,"SetGoal").replace("local RouteGoal Entry;","Entry = NS();")
        body=body.replace("for (Index = 0; Index < Goals.Length; ++Index)",
                          "for Index in range(Goals.Length)")
        env["SetGoal"]=previous.compile_fragment("SetGoal","UnitID,Tile",body,env)
        body=function_body(source,"RecordAccepted").replace("local RouteVisit Visit;","Visit = NS();")
        record=previous.compile_fragment("RecordAccepted","UnitID,Start,End,Goal,CurrentTurn,bFirstBlueClear",body,env)
        ticket=previous.compile_fragment("HasFirstBlueTicket","UnitID,Goal,CurrentTile,CurrentTurn",
                      function_body(source,"HasFirstBlueTicket"),env)
        penalty=previous.compile_fragment("PenaltyFor","UnitID,Goal,Destination,CurrentTurn",
                      function_body(source,"PenaltyFor"),env)
        # Represents an accepted previous move, never a ticket granted by Reload.
        if first_blue or memory:
            record(uid,-600 if memory else 100,0,5000,1,first_blue)
        return NS(SetGoal=env["SetGoal"],HasFirstBlueTicket=ticket,
                  PenaltyFor=penalty,RecordAccepted=record,Visits=visits)

    def legal_move(self,unit):
        """Execute HasLegalMove with a native StandardMove availability-cache double."""
        body=function_body(MISSION.read_text(encoding="utf-8-sig"),"HasLegalMove")
        body=body.replace("if (MoveRef.ObjectID == 0\n        || !`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))",
                          "UnitCache = ReadMoveCache(UnitState); if (MoveRef.ObjectID == 0 || UnitCache == none)")
        body=body.replace("for (Index = 0; Index < UnitCache.AvailableActions.Length; ++Index)",
                          "for Index in range(UnitCache.AvailableActions.Length)")
        cache=NS(AvailableActions=UCArray([NS(
            AbilityObjectRef=unit.FindAbility("StandardMove"),bInputTriggered=True,
            AvailableCode="AA_Success" if unit.native_move and unit.NumActionPointsForMoving()>0
            else "AA_CannotAfford_ActionPoints")]))
        run=previous.compile_fragment("HasLegalMove","UnitState",body,
                                      dict(ReadMoveCache=lambda _:cache))
        return run(unit)

    def route_entry(self,unit,tempo,full_intel=True,ready_objective=False):
        """Execute full ChooseMove entry through native cache presence.

        FindGoal and native world/cache availability are explicit fixture APIs;
        the actual AP, context, ticket, objective and reserve gates run before
        any path evaluation. No test may force bSecondBlue past these gates.
        """
        source=function_body(MISSION.read_text(encoding="utf-8-sig"),"ChooseMove")
        start=source.index("BudgetPreparationPath.Length = 0;")
        end=source.index("UnitVisualizer.m_kReachableTilesCache.UpdateTileCacheIfNeeded();")
        body=source[start:end]
        body=re.sub(r"if \(!FindGoal\((.*?)\)\)","if (!ReadGoal(UnitState))",body,flags=re.S)
        for uc,fixture in (("class'APX_RouteTempo'.static.","TempoRules."),
                           ("class'APX_RouteTempo'.default.","TempoDefaults."),
                           ("class'APX_FullIntel'.default.","IntelDefaults."),
                           ("class'XComGameState_EvacZone'.static.GetEvacZone","ReadEvac")):
            body=body.replace(uc,fixture)
        body=body.replace("return false;","return (false,bSecondBlue,bSingleBlue,MoveDiagnostic,bPrioritizeRoutineContact,iEmergencyRoute);")
        body=("Path = UCArray(); DeferredBudgetPrefix = UCArray(); BudgetPreparationPath = UCArray(); EmptyPreparationGoal = 0;"
              "bSecondBlue = false; bSingleBlue = false; bPrioritizeRoutineContact = false;"
              +body+"return (true,bSecondBlue,bSingleBlue,MoveDiagnostic,bPrioritizeRoutineContact,iEmergencyRoute);")
        goal=NS(Tile=5000,bCombat=False,bImmediateThreats=False,bFound=False,
                bBerserkerSabotageGoal=False)
        has_evac_goal=self.evac_uc["EvacGoalBranch"](unit,self.zone,goal)
        env=dict(ReadGoal=lambda _:True,Goal=goal,VisibleEnemies=UCArray(),
                 GoalSource="evac" if has_evac_goal else "known_enemy_pursuit",
                 ReadEvac=lambda _:self.zone,eTeam_XCom="XCom",XGUnit=lambda x:x,
                 ShouldEvacuate=self.should_evacuate,
                 HasBleedingSquadmate=lambda _:self.context.bleeding,
                 HasActiveMissionDeadline=lambda:self.context.deadline,
                 Hazard=NS(NeedsPoisonEscape=self.needs_poison_escape),
                 Concealment=NS(ConcealmentIsUrgent=load_uc_function(
                     previous.CLASSES/"APX_ConcealmentPlanner.uc","ConcealmentIsUrgent")),
                 TempoRules=NS(IsRoutineTempoContext=load_uc_function(previous.TEMPO,"IsRoutineTempoContext"),
                              CanUseSecondBlue=load_uc_function(previous.TEMPO,"CanUseSecondBlue")),
                 TempoDefaults=NS(EnableSequentialBlue=True),IntelDefaults=NS(EnableFullIntel=full_intel),
                 RouteTempo=tempo,CurrentTurn=1,bContactSnapshotComplete=True,
                 bPreservePatrolContactBudget=self.context.patrol,bRecentContact=False,
                 bActivePatrolPreparation=self.context.staging,
                 ReadyObjectiveAction=None,ReadyObjectiveTarget=-1,ReadyObjectiveScore=0,
                 ChooseInteraction=lambda *_:ready_objective,
                 NearestSupportDistance=lambda *_:0,HasLegalMove=self.legal_move,
                 **{name:load_uc_function(MISSION,name) for name in
                    ("RequiresCombatMovement","EmergencyRouteRevisitAllowed","CanUseRoutineRoute")})
        return previous.compile_fragment("ChooseMoveEntry","UnitState",body,env)(unit)

    def route_proposal(self,uid=1,mode="clear",gain_override=None,first_blue=False,
                       tempo=None,full_intel=True,ready_objective=False,visited=(),
                       prefix=False,cohesion_gain=0):
        """Real entry gate, then existing actual route/contact/fallback fragments."""
        unit=self.objects[uid]
        evidence,deferred,checks,records=[],[],[],[]
        if tempo is None:
            tempo=self.tempo_fixture(uid,first_blue,mode=="memory")
        eligible,second,single,reason,prioritize,emergency=self.route_entry(unit,tempo,full_intel,ready_objective)
        if not eligible:
            return NS(unit=unit,found=False,path=UCArray(),score=0,routine=0,ticket=0,
                      deferred=UCArray(),deferred_score=0,evidence="",deferred_evidence="",
                      checks=checks,entry_reason=reason,second=second,tempo=tempo,
                      poison_path=UCArray(),poison_score=0,emergency=emergency)
        candidates=[] if mode=="none" else [[0,-100,-200,-300,-400,-500,-600]]
        gain=8 if mode=="memory" else 60
        if gain_override is not None:
            gain=gain_override
        budget=[1,128,512] if mode=="unknown" else [1024,128,512]
        prefix_path=candidates[0] if prefix and candidates else []
        result=self.route.choose_route(unit,prefix_path,[] if prefix else candidates,budget,records,
                                      local_gain=gain,tempo=tempo,evidence=evidence,
                                      cohesion_gain=cohesion_gain,
                                      deferred=deferred,path_checks=checks,second=second,
                                      prioritize=prioritize,visited=visited)
        return NS(unit=unit,found=result[0],path=result[1],score=result[2],
                  routine=result[3],ticket=result[4],deferred=deferred[0],
                  deferred_score=deferred[1],evidence=evidence[0],deferred_evidence=evidence[1],
                  checks=checks,entry_reason=reason,second=second,tempo=tempo,
                  poison_path=UCArray(),poison_score=0,emergency=emergency)

    def controller_selection(self,proposals,visited=(),recent=False,used=(),legacy_reload=False):
        """Real self candidates, poison and mission route in ordinary squad competition."""
        make=function_body(self.controller,"MakeDecision")
        start=make.index("if (TraceCandidateAction(UnitState, \"combat\", Candidate,")
        end=make.index('if (MeleeContactEvidence != ""',start)
        combat=make[start:end].rstrip()
        combat=combat[:combat.rfind("}")].rstrip()
        start=make.index("if (bCandidateMove\n            && TraceCandidateMove")
        end=make.index('if (MissionMoveOutcome != "selected"',start)
        move=make[start:end]
        start=make.index("bRoutineReloadPolicy = ")
        end=make.index("AidReview = none;",start)
        scope=make[start:end]
        start=make.index("if (iConditionalPaidReload > 0)",end)
        pending=make[start:make.index("bReadyObjectiveCandidate =",start)]
        start=make.index("if (iConditionalPaidReload > 0)",make.index("RemainingContactTiles -= RoutineTilesBefore"))
        resolve=make[start:make.index("if (bCandidateMove && MissionMovePlanner",start)]
        resolve=resolve.replace("class'APX_SquadPlanner'.static.","Squad.")
        start=make.index("if (!bCombatThreats)\n        bSquadReloadPriorityVeto")
        squad_scope=make[start:make.index(";",start)+1]
        start=make.index("if (class'APX_MissionPlanner'.static.ChoosePoisonEscape(")
        end=make.index("if (ChooseCompetitiveReposition(",start)
        poison=make[start:end].replace("class'APX_SquadPlanner'.static.","Squad.").replace(
            "if (class'APX_MissionPlanner'.static.ChoosePoisonEscape(UnitState, CandidatePath, Score, MissionRecorder)",
            "CandidatePath = Proposal.poison_path; Score = Proposal.poison_score; if (CandidatePath.Length > 1")
        can_move=previous.compile_fragment("CanUseMove",
            "UnitState,Path,bEmergencyRevisit=False,bVerifiedReposition=False,ScanReason=''",
            function_body(self.controller,"CanUseMove"),
            dict(VisitedPositions=UCArray([NS(UnitID=i,Tile=t,bLeftWhileConcealed=False)
                                           for i,t in visited]),
                 IsPostRevealShotReturn=load_uc_function(CONTROLLER,"IsPostRevealShotReturn")))
        can_action=self.bind("CanUseAction","UnitState,Action,TargetIndex",
            "TargetID = 0;"+function_body(self.controller,"CanUseAction"),
            dict(bSquadOverwatchSafe=True,ActionUses=UCArray(used),MaxSameActionPerTurn=1,
                 Mission=NS(IsRequiredSweepEvacuationBlocked=self.evac_uc["IsRequiredSweepEvacuationBlocked"])))
        qualified=self.bind("HasQualifiedReloadBlue",
            "UnitState,bProposed,PlannerName,Path,MoveScore,Routine,Emergency,DeferredPath,DeferredScore",
            function_body(self.controller,"HasQualifiedReloadBlue"),dict(CanUseMove=can_move))
        self.qualified=qualified
        env=dict(CanUseMove=can_move,CanUseAction=can_action,HasQualifiedReloadBlue=qualified,
                 bPenalizedMissionMove=False,RecentSearch=recent,TargetReview=None,
                 ProposedPlanner="contact_search" if recent else "mission",
                 WinsDelayedCombatComparison=load_uc_function(CONTROLLER,"WinsDelayedCombatComparison"),
                 Squad=NS(UnsupportedOpeningPenaltyForAction=lambda *_:0),
                 TraceCandidateMove=lambda *_:True,TraceCandidateAction=lambda *_:True,
                 Mission=NS(HasActiveMissionDeadline=lambda:self.context.deadline,
                            HasBleedingSquadmate=lambda _:self.context.bleeding,
                            ShouldEvacuate=self.should_evacuate,
                            ApplyConstructiveSoftPenalty=load_uc_function(MISSION,"ApplyConstructiveSoftPenalty")),
                 HasSquadReloadPriorityVeto=lambda pid:self.squad_reload_veto([self.objects[1],self.objects[2]],pid),
                 PlayerRef=NS(ObjectID=1),
                 PatrolAmbushPlanner=NS(HasActiveStaging=lambda:self.context.staging),
                 ChooseSelf=lambda unit,routine:self.choose(unit.ObjectID,routine and not legacy_reload,recent),
                 bCombatThreats=self.context.combat,bPatrolActive=self.context.patrol,CivilianMargin=-1,
                 bSquadUrgentHealAvailable=self.context.urgent, MissionRecorder=None)
        body=("BestScore = -10000; BestUnit = none; BestAction = MakeAction();"
              "BestPath = UCArray(); BestLocations = UCArray(); bHavePlan = false; bMove = false; bArea = false;"
              "bSelectedFirstBlue = false; bContactSearch = RecentSearch; BestMissionContactEvidence = \"\";"
              "BestMovePlanner = \"\"; MissionMovePlanner = ProposedPlanner; CandidateRouteGoal = 0;"
              "bSquadReloadPriorityVeto = false;"+squad_scope+
              "for Proposal in Proposals { UnitState = Proposal.unit;"+scope+
              "Found,Candidate,TargetIndex,Score,OrdinaryCombatAction,OrdinaryCombatTarget,OrdinaryCombatScore,iConditionalPaidReload = ChooseSelf(UnitState,bRoutineReloadPolicy);"
              "if (Found && iConditionalPaidReload == 0) {"+combat+"}"+pending+poison+
              "bCandidateMove = Proposal.found; CandidatePath = Proposal.path; Score = Proposal.score;"
              "iCandidateRoutine = Proposal.routine; iCandidateFirstBlue = Proposal.ticket; iCandidateEmergencyRoute = Proposal.emergency;"
              "DeferredBudgetPrefix = Proposal.deferred; DeferredBudgetScore = Proposal.deferred_score;"
              "CandidateContactEvidence = Proposal.evidence; DeferredContactEvidence = Proposal.deferred_evidence;"
              +resolve+move+"} return (BestUnit,BestAction,BestPath,BestScore,bMove,bHavePlan);")
        run=self.bind("Select","Proposals",body,env)
        return run(proposals)

    def apply_reload_snapshot(self,chosen):
        """Apply fixture's accepted stock refill using actual typed AP projection.

        This is not a game submission. It changes only the test snapshot,
        never RouteTempo; the next controller decision reads the new state.
        """
        uid=chosen[0].ObjectID
        self.assertFalse(chosen[4])
        self.assertEqual(self.reload(uid).ObjectID,chosen[1].AbilityObjectRef.ObjectID)
        projected,remaining=self.helpers["ProjectAfterAction"](
            self.reload(uid),self.objects[uid],UCArray())
        self.assertTrue(projected)
        self.set_points(uid,*remaining)
        self.weapon(uid).Ammo=self.weapon(uid).GetClipSize()

    def apply_first_blue_snapshot(self,chosen,proposal):
        """Apply one native accepted-move fixture, using the real route record.

        The test controls standard AP expenditure and position; no runtime
        AP mutation or invented ticket. For the next fixture route, there is
        no further legal path to the goal, so ordinary Reload may compete.
        """
        uid=chosen[0].ObjectID
        self.assertTrue(chosen[4])
        self.assertEqual(uid,proposal.unit.ObjectID)
        self.assertGreater(proposal.ticket,0)
        start=proposal.unit.TileLocation
        end=chosen[2][-1]
        proposal.tempo.RecordAccepted(uid,start,end,5000,1,True)
        proposal.unit.TileLocation=end
        self.set_points(uid,"standard")
        self.assertTrue(proposal.tempo.HasFirstBlueTicket(uid,5000,end,1))

    def test_e2e_two_partial_reserves_move_before_paid_reload(self):
        """Fresh native state: both orders preserve the first qualified move."""
        for order in ((1,2),(2,1)):
            with self.subTest(order=order):
                self.setUp()
                for uid in order:
                    self.weapon(uid).clip=4
                tempos={uid:self.tempo_fixture(uid) for uid in order}
                first=[self.route_proposal(uid=uid,tempo=tempos[uid]) for uid in order]
                self.assertEqual([80,80],[p.score for p in first])
                for uid in order:
                    original=self.choose(uid)
                    self.assertEqual((81,12,1),(original[3],original[6],original[7]))
                chosen=self.controller_selection(first)
                self.assertEqual((order[0],80,True),(chosen[0].ObjectID,chosen[3],chosen[4]))
                self.apply_first_blue_snapshot(chosen,first[0])
                # The other unit still has its first blue; it wins over
                # the first soldier's ordinary last-AP Reload12.
                first_after=self.route_proposal(uid=order[0],mode="none",tempo=tempos[order[0]])
                other=self.route_proposal(uid=order[1],tempo=tempos[order[1]])
                self.assertTrue(first_after.second)
                chosen=self.controller_selection([first_after,other])
                self.assertEqual((order[1],80,True),(chosen[0].ObjectID,chosen[3],chosen[4]))
                self.apply_first_blue_snapshot(chosen,other)
                after=[self.route_proposal(uid=uid,mode="none",tempo=tempos[uid]) for uid in order]
                chosen=self.controller_selection(after)
                self.assertEqual((order[0],12,False),(chosen[0].ObjectID,chosen[3],chosen[4]))
                self.apply_reload_snapshot(chosen)
                chosen=self.controller_selection([after[1]])
                self.assertEqual((order[1],12,False),(chosen[0].ObjectID,chosen[3],chosen[4]))
                self.apply_reload_snapshot(chosen)
                for uid in order:
                    self.assertEqual(4,self.weapon(uid).Ammo)
                    self.assertEqual([],self.objects[uid].ActionPoints)

    def test_other_native_medical_action_survives_partial_reload_demotion(self):
        """Actual medical candidate 32 beats a useful low route25, not just Reload12."""
        a,b=self.objects[1],self.objects[2]
        a.IsFriendlyUnit=lambda other:True
        b.bRemoved=False
        b.bRemovedFromPlay=False
        b.IsBleedingOut=lambda:False
        b.IsPoisoned=lambda:False
        b.GetCurrentStat=lambda _:2
        b.GetMaxStat=lambda _:5
        aid=125
        tpl=NS(AbilityMultiTargetStyle=None)
        self.objects[aid]=NS(ObjectID=aid,OwnerStateObject=NS(ObjectID=1),
                             GetMyTemplate=lambda:tpl,GetMyTemplateName=lambda:"MedikitHeal")
        self.caches[1].AddItem(NS(AbilityObjectRef=NS(ObjectID=aid),bInputTriggered=True,
            bFreeAim=False,AvailableCode="AA_Success",
            AvailableTargets=UCArray([NS(PrimaryTarget=NS(ObjectID=2))])))
        route=self.route_proposal(gain_override=5)
        self.assertEqual(25,route.score)
        for reverse in (False,True):
            if reverse:
                self.caches[1].reverse()
            ranked=self.choose()
            self.assertEqual((120,81,125,32,1),(ranked[1].AbilityObjectRef.ObjectID,ranked[3],
                ranked[4].AbilityObjectRef.ObjectID,ranked[6],ranked[7]))
            chosen=self.controller_selection([route])
            self.assertEqual((125,32,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
            chosen=self.controller_selection([route],visited=[(1,-600)])
            self.assertEqual((120,81,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.caches[1][0].AvailableCode="AA_CannotAfford_ActionPoints" # medical first after reverse
        self.assertEqual(120,self.choose()[4].AbilityObjectRef.ObjectID)
        self.assertTrue(self.controller_selection([route])[4])

    def test_mixed_partial_and_empty_gas_station(self):
        """One of two 1/4 and 0/4 units retains the deliberately unchanged empty policy."""
        self.weapon(1).clip=4
        self.weapon(2).clip=4
        self.weapon(2).Ammo=0
        a=self.route_proposal(uid=1)
        b=self.route_proposal(uid=2)
        for proposals in ([a,b],[b,a]):
            chosen=self.controller_selection(proposals)
            self.assertEqual((2,220,81,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.apply_reload_snapshot(chosen)
        after=self.route_proposal(uid=2,tempo=b.tempo)
        self.assertIn("reserve_ap_gate",after.entry_reason)
        chosen=self.controller_selection([after,a])
        self.assertEqual((1,80,True),(chosen[0].ObjectID,chosen[3],chosen[4]))

    def test_paid_empty_free_unknown_and_unavailable_at_two_ap(self):
        """Actual native two-AP scan preserves all nonconditional reserve cases."""
        self.weapon().clip=4
        route=self.route_proposal()
        absent=self.route_proposal(mode="none")
        tpl=self.reload().GetMyTemplate()
        for ammo,cost,raw,conditional,with_route,without_route in (
                (0,self.cost(),81,0,(120,81,False),(120,81,False)),
                (1,self.cost(free=True),81,0,(120,81,False),(120,81,False)),
                (1,self.cost(Class="CustomAP"),12,0,(0,80,True),(120,12,False)),
                (2,self.cost(),12,0,(0,80,True),(120,12,False)),
                (1,self.cost(),81,1,(0,80,True),(120,81,False))):
            self.weapon().Ammo=ammo
            tpl.AbilityCosts[:]=[cost]
            ranked=self.choose()
            self.assertEqual((raw,conditional),(ranked[3],ranked[7]))
            for proposal,expected in ((route,with_route),(absent,without_route)):
                chosen=self.controller_selection([proposal])
                action_id=0 if chosen[4] else chosen[1].AbilityObjectRef.ObjectID
                self.assertEqual(expected,(action_id,chosen[3],chosen[4]))
        # Native unavailable and retry-vetoed candidates must not be sent.
        self.caches[1][0].AvailableCode="AA_CannotAfford_ActionPoints"
        self.assertEqual((121,0),(self.choose()[1].AbilityObjectRef.ObjectID,self.choose()[7]))
        self.assertTrue(self.controller_selection([route])[4])
        self.caches[1][0].AvailableCode="AA_Success"
        used=[NS(UnitID=1,AbilityID=120,TargetID=1,Count=1)]
        self.assertFalse(self.controller_selection([absent],used=used)[5])
        self.assertTrue(self.controller_selection([route],used=used)[4])
        # Do not bypass the squad-wide #163 veto or a pre-existing hazard.
        for flag in ("poison","evac","combat","staging"):
            setattr(self.context,flag,True)
            chosen=self.controller_selection([absent])
            self.assertEqual((120,12,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
            setattr(self.context,flag,False)
        self.assertEqual(["standard","standard"],self.objects[1].ActionPoints)

    def test_ordinary_candidate_ties_keep_native_scan_order(self):
        """Pure helper retains the first winner, including equal raw scores."""
        keep=self.helpers["KeepOrdinaryAction"]
        first=self.caches[1][0]
        second=self.caches[1][1]
        best=keep(first,0,12,None,-1,-10000)
        self.assertEqual((first,0,12),best)
        self.assertEqual(best,keep(second,0,12,*best))
        self.assertEqual((second,0,13),keep(second,0,13,*best))

    def test_conditional_scope_and_own_route_independent_of_global_best(self):
        """Actual gate ignores squad winner, but respects all existing hard rejects."""
        conditional=self.helpers["IsConditionalPaidPartialReload"]
        self.assertTrue(conditional(1,1,2,12,81))
        for args in ((0,1,2,18,81),(1,0,2,12,81),(1,-1,2,12,12),
                     (1,1,1,12,12),(1,1,3,12,81),(3,1,2,12,12)):
            self.assertFalse(conditional(*args),args)
        clear=self.route_proposal()
        for p,visits in ((self.route_proposal(mode="none"),()),(clear,[(1,-600)])):
            chosen=self.controller_selection([p],visited=visits)
            self.assertEqual((120,81,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.objects[1].native_move=False
        chosen=self.controller_selection([self.route_proposal()])
        self.assertEqual((120,81,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.objects[1].native_move=True
        # A higher competing squad move must not stop evaluation of the
        # lower-scored own blue: second soldier's Reload81 is still demoted.
        self.weapon(1).Ammo=6
        first=self.route_proposal(uid=1)
        second=self.route_proposal(uid=2,gain_override=5)
        self.assertEqual(25,second.score)
        for proposals in ([first,second],[second,first]):
            chosen=self.controller_selection(proposals)
            self.assertEqual((1,80,True),(chosen[0].ObjectID,chosen[3],chosen[4]))
        gate=self.qualified
        self.assertTrue(gate(second.unit,True,"mission",second.path,25,1,0,UCArray(),0))
        self.assertTrue(gate(second.unit,True,"mission",UCArray(),0,0,0,second.path,25))
        for args in ((False,"mission",1,0),(True,"contact_search",1,0),
                     (True,"mission",0,0),(True,"mission",1,1)):
            found,planner,routine,emergency=args
            self.assertFalse(gate(second.unit,found,planner,second.path,25,routine,emergency,UCArray(),0))
        compare=load_uc_function(CONTROLLER,"WinsDelayedCombatComparison")
        self.assertTrue(compare(81,81,80,True))
        self.assertFalse(compare(81,81,81,True))
        self.assertFalse(compare(81,81,80,False))
        self.assertTrue(compare(81,80,80,False))

    def test_qualified_second_blue_needs_no_reload_deferral(self):
        """A low-scoring legal Clear prefix already beats unchanged partial Reload12."""
        self.weapon().Ammo=5
        self.set_points(1,"standard")
        prefix=self.route_proposal(first_blue=True,prefix=True,cohesion_gain=-6)
        self.assertTrue(prefix.second)
        self.assertEqual((True,19,1),(prefix.found,prefix.score,prefix.routine))
        # Actual scoring functions give the conservative exposure-adjusted
        # lower bound for an accepted routine second-blue prefix: 19-1.8.
        exposure=load_uc_function(MISSION,"IsRoutineBlueExposureAllowed")
        soft=load_uc_function(MISSION,"ApplyConstructiveSoftPenalty")
        self.assertTrue(exposure(0,3))
        self.assertFalse(exposure(0,3.01))
        self.assertAlmostEqual(17.2,soft(prefix.score,3*0.6))
        local=self.route_proposal(first_blue=True,gain_override=5)
        self.assertTrue(local.second)
        self.assertEqual((True,25,1),(local.found,local.score,local.routine))
        self.assertEqual(12,self.choose()[3])
        self.assertEqual(12,self.choose(routine=False)[3])
        for route in (prefix,local):
            for legacy in (False,True):
                chosen=self.controller_selection([route],legacy_reload=legacy)
                self.assertEqual((1,-600,route.score,True),
                                 (chosen[0].ObjectID,chosen[2][-1],chosen[3],chosen[4]))
            rejected=self.controller_selection([route],visited=[(1,-600)])
            self.assertEqual((1,120,12,False),
                             (rejected[0].ObjectID,rejected[1].AbilityObjectRef.ObjectID,
                              rejected[3],rejected[4]))

    def test_e2e_low_reserve_first_and_last_ap_useful_move(self):
        """Compare qualified native routes and self actions, including post-Reload AP."""
        clear=self.route_proposal()
        self.assertEqual((True,80,1),(clear.found,clear.score,clear.routine))
        # No qualified path retains the original early paid premium and its
        # known reserve-AP tradeoff. A qualified route is covered above.
        self.assertEqual(1,len(clear.checks))
        chosen=self.controller_selection([clear],visited=[(1,-600)])
        self.assertEqual((1,120,81,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        # Fixture's accepted stock Reload outcome: typed point projection
        # and ammo refill, without fabricating a blue ticket.
        self.apply_reload_snapshot(chosen)
        self.assertEqual(["standard"],self.objects[1].ActionPoints)
        self.assertEqual(0,len(clear.tempo.Visits))
        after=self.route_proposal(tempo=clear.tempo)
        self.assertFalse(after.found)
        self.assertIn("reserve_ap_gate",after.entry_reason)
        self.assertEqual([],after.checks)
        chosen=self.controller_selection([after])
        self.assertEqual((121,2,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        # A near-full last AP with a real, accepted first blue can move again.
        self.weapon().Ammo=5
        second=self.route_proposal(first_blue=True)
        self.assertTrue(second.second)
        self.assertEqual((True,80,1),(second.found,second.score,second.routine))
        chosen=self.controller_selection([second])
        self.assertEqual((1,-600,80,True),(chosen[0].ObjectID,chosen[2][-1],chosen[3],chosen[4]))
        # No ticket, unknown contact, soft-memory fallback below threshold, no
        # legal route, and a hard-visited destination cannot displace Reload.
        for mode,first,visits in (("clear",False,[]),("unknown",True,[]),
                                  ("memory",True,[]),("none",True,[]),
                                  ("clear",True,[(1,-600)])):
            proposal=self.route_proposal(mode=mode,first_blue=first)
            chosen=self.controller_selection([proposal],visited=visits)
            self.assertEqual((1,120,12,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,
                                               chosen[3],chosen[4]),(mode,first,visits))
            if not first:
                self.assertIn("reserve_ap_gate",proposal.entry_reason)
                self.assertEqual([],proposal.checks)
            elif not visits:
                self.assertTrue(proposal.second)
                self.assertFalse(proposal.found,mode)
        # Other unit with two AP may legally have a soft return of 8. This
        # does not suppress unit 1's fallback without a first-blue ticket.
        self.weapon(2).Ammo=6
        other=self.route_proposal(uid=2,mode="memory")
        self.assertEqual((True,8),(other.found,other.score))
        chosen=self.controller_selection([self.route_proposal(),other])
        self.assertEqual((1,120,12,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        # A retry-vetoed Reload cannot be submitted. With no other proposal,
        # the ordinary comparison has no plan; do not invent a fallback.
        used=[NS(UnitID=1,AbilityID=120,TargetID=1,Count=1)]
        chosen=self.controller_selection([self.route_proposal()],used=used)
        self.assertIsNone(chosen[0])
        self.assertFalse(chosen[5])
        self.reload().GetMyTemplate().AbilityCosts[:]=[self.cost(free=True)]
        chosen=self.controller_selection([second])
        self.assertEqual((120,81,False),(chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))

    def test_full_entry_gate_rejects_bad_ticket_context_and_native_move(self):
        """Full entry enforces objective, current unit/goal/turn and actual move cache."""
        self.set_points(1,"standard")
        ticket=self.tempo_fixture(1,True)
        for kwargs in (dict(full_intel=False),dict(ready_objective=True)):
            p=self.route_proposal(tempo=ticket,**kwargs)
            self.assertFalse(p.found)
            self.assertIn("reserve_ap_gate",p.entry_reason)
        for field,value in (("UnitID",2),("Turn",0),("GoalTile",4999),("ToTile",100),
                            ("bFirstBlueClear",False)):
            ticket=self.tempo_fixture(1,True)
            setattr(ticket.Visits[0],field,value)
            p=self.route_proposal(tempo=ticket)
            self.assertFalse(p.found,field)
            self.assertIn("reserve_ap_gate",p.entry_reason)
        self.objects[1].native_move=False
        p=self.route_proposal(first_blue=True)
        self.assertFalse(p.found)
        self.assertEqual("reason=no_legal_move",p.entry_reason)

    def test_squad_poison_guard_and_normal_two_soldier_competition(self):
        """Preserve existing escape score regardless of squad iteration order."""
        first,second=self.objects[1],self.objects[2]
        self.assertFalse(self.squad_reload_veto([first,second]))
        self.poison_units.add(2)
        self.assertTrue(self.squad_reload_veto([first,second]))
        self.assertTrue(self.squad_reload_veto([second,first]))
        second.IsAbleToAct=lambda:False
        self.assertFalse(self.squad_reload_veto([first,second]))
        second.IsAbleToAct=lambda:True
        second.GetAssociatedPlayerID=lambda:99
        self.assertFalse(self.squad_reload_veto([first,second]))
        second.GetAssociatedPlayerID=lambda:1
        self.assertTrue(self.squad_reload_veto([first],player=0))
        self.assertTrue(self.squad_reload_veto([first],history=False))
        self.assertTrue(self.squad_reload_veto([first]*257))
        self.weapon(2).Ammo=6
        # Native planner boundary supplies a qualified escape; the real
        # scoring function and controller competition run unmodified.
        escape=load_uc_function(MISSION,"ScorePoisonEscape")(0,0,1,0,1)
        self.assertEqual(77.5,escape)
        reload=self.route_proposal(mode="none")
        hazard=self.route_proposal(uid=2,mode="none")
        hazard.poison_path=UCArray([0,-100])
        hazard.poison_score=escape
        for proposals in ([reload,hazard],[hazard,reload]):
            chosen=self.controller_selection(proposals)
            self.assertEqual((2,-100,77.5,True),(chosen[0].ObjectID,chosen[2][-1],chosen[3],chosen[4]))
        hazard.poison_path=UCArray()
        chosen=self.controller_selection([reload,hazard])
        self.assertEqual((1,120,12,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.poison_units.clear()
        chosen=self.controller_selection([reload,hazard])
        self.assertEqual((1,120,81,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))

    def rescue_prefix(self,unit,blocked=False):
        """Run actual native-prefix qualification using a controlled A* and tile cache."""
        body=function_body(MISSION.read_text(encoding="utf-8-sig"),"ChooseRoutePrefix")
        # Urgent rescue uses the default prefix policy without an optional quiet approach.
        body="bQuietApproach=false; bFoundQuiet=false;" + body
        body=body.replace("local array<TTile> FullPath, CandidatePath;",
                          "local array<TTile> FullPath; local array<TTile> CandidatePath;")
        body=body.replace("for (Index = FullPath.Length - 1; Index > 0; --Index)",
                          "for Index in range(FullPath.Length - 1,0,-1)")
        route=[unit.TileLocation,self.zone.CenterLocation]

        def build_global(_unit,start,end,out,_flag):
            """Controlled A* path from actual fixture start to native evac center."""
            self.assertEqual(route,[start,end])
            out[:]=route
            return True

        def build_local(tile,out):
            """Native reachable-cache path for the selected endpoint."""
            self.assertEqual(route[-1],tile)
            out[:]=route
            return True

        visualizer=NS(GetMobility=lambda:12,m_kReachableTilesCache=NS(
            IsTileReachable=lambda _:True,GetPathCostToTile=lambda _:1,
            BuildPathToTile=build_local))
        env=dict(ShouldEvacuate=self.should_evacuate,
                 NearestSupportDistance=lambda *_:0,
                 PathSolver=NS(BuildPath=build_global),
                 TileDistance=lambda a,b:abs(a-b),
                 IsSupportedCombatDestination=lambda *_:True,
                 IsSupportedAdvanceDestination=lambda *_:True,
                 IsSupportedAdvanceStep=lambda *_:True,
                 Hazard=NS(HasBlockingHazard=lambda *_:blocked),
                 AdvanceCoverLevel=lambda *_:0,SquadPositionScore=lambda *_:0,
                 AdvanceEndpointScore=load_uc_function(MISSION,"AdvanceEndpointScore"))
        path=UCArray()
        found=previous.compile_fragment("ChooseRoutePrefix",
            "UnitState,UnitVisualizer,GoalTile,Path,bCombatRoute,RouteTempo,CurrentTurn",
            body.replace("return Path.Length > 1;","return (Path.Length > 1,Path);")
                .replace("return false;","return (false,Path);"),env)(
                    unit,visualizer,self.zone.CenterLocation,path,False,None,1)
        return found

    def rescue_route_proposal(self,uid,blocked=False):
        """Real evacuation goal, full entry, native prefix guards and score."""
        unit=self.objects[uid]
        proposal=self.route_proposal(uid=uid,mode="none")
        self.assertIn("goal=evac",proposal.entry_reason)
        self.assertEqual(1,proposal.emergency)
        found,path=self.rescue_prefix(unit,blocked)
        if not found:
            return proposal
        # The production ChooseMove prefix applies exposure and the existing
        # emergency guard before returning; no contact/tempo penalty in evac.
        source=function_body(MISSION.read_text(encoding="utf-8-sig"),"ChooseMove")
        start=source.index("Score = ScoreRouteAdvance(")
        end=source.index("UnitVisualizer.m_kReachableTilesCache.GetAllPathableTiles",start)
        body=source[start:end].rstrip()
        body=body[:body.rfind("}")].rstrip()
        body=body.replace("return true;","return (true,Path,Score,iAcceptedRoutine,iFirstBlueClear,SelectedContactEvidence);")
        endpoint=self.bind("RoutineEndpointBlocked","Destination,BlockedEndpoints,bPriority,EmergencyRoute",
            function_body(MISSION.read_text(encoding="utf-8-sig"),"RoutineEndpointBlocked"))
        env=dict(SquadPositionScore=lambda *_:0,ExposureRisk=lambda *_:0,
                 DescribeRouteSource=self.route.describe_route_source,
                 RoutineEndpointBlocked=endpoint,RoutineBlockedEndpoints=UCArray(),
                 Cover=NS(IsInReadyExplosionBounds=self.route.ready_explosion_at), ReadyExplosionBounds=UCArray(),
                 bPrioritizeRoutineContact=False,iEmergencyRoute=proposal.emergency,
                 bSabotageRush=False,bCoverUrgent=True,bInspectContact=False,StandingCoverRisk=0,
                 bSecondBlue=False,bSingleBlue=False,bConcealmentUrgent=True,RallyPositions=UCArray(),
                 ContactStatus=0,CurrentContactEvidence="",RouteTempo=None,
                 VisibleEnemies=UCArray(),MeleeThreatReaches=UCArray(),ThreatWeights=UCArray(),
                 ShouldEvacuate=self.should_evacuate,HasBleedingSquadmate=lambda _:False,
                 HasActiveMissionDeadline=lambda:False,FMax=max,
                 **{name:load_uc_function(MISSION,name) for name in
                    ("ScoreRouteAdvance","RoutineRouteExposureAllowed","ApplyConstructiveSoftPenalty")})
        run=previous.compile_fragment("EvacPrefix","UnitState,Path",
            'CurrentContactEvidence = ""; MoveDiagnostic = ""; '+body+'return (false,Path,0,0,0,"");',env)
        proposal.found,proposal.path,proposal.score,proposal.routine,proposal.ticket,proposal.evidence=run(unit,path)
        return proposal

    def test_rescue_context_uses_existing_exception_and_zone(self):
        """Bounded scan covers civilian/carrier, ownership, active AP and absent zone."""
        a,b=self.objects[1],self.objects[2]
        self.zone=NS(CenterLocation=-100)
        self.assertFalse(self.squad_reload_veto([a,b]))
        b.IsCivilian=lambda:True
        self.zone_reads=0
        self.assertTrue(self.squad_reload_veto([a,b]))
        self.assertEqual(1,self.zone_reads)
        self.zone=None
        self.assertFalse(self.squad_reload_veto([a,b]))
        self.zone=NS(CenterLocation=-100)
        b.GetAssociatedPlayerID=lambda:99
        self.assertFalse(self.squad_reload_veto([a,b]))
        b.GetAssociatedPlayerID=lambda:1
        b.IsAbleToAct=lambda:False
        self.assertFalse(self.squad_reload_veto([a,b]))
        b.IsAbleToAct=lambda:True
        b.IsCivilian=lambda:False
        b.IsUnitAffectedByEffectName=lambda name:name=="carry"
        for carried in (evac.soldier(99,carrier_id=2,objective_unit=False),
                        evac.soldier(99,carrier_id=1,objective_unit=True),
                        evac.soldier(99,objective_unit=True)):
            self.carried[:]=[carried]
            self.assertFalse(self.squad_reload_veto([a,b]))
        self.carried[:]=[evac.soldier(99,carrier_id=2,objective_unit=True)]
        self.assertTrue(self.squad_reload_veto([a,b]))
        self.assertFalse(self.should_evacuate(a))
        self.assertTrue(self.should_evacuate(b))

    def test_e2e_rescue_evacuation_beats_other_soldier_reload(self):
        """Both native rescue forms win 25 over Reload12 in either unit order."""
        a,b=self.objects[1],self.objects[2]
        self.zone=NS(CenterLocation=-100)
        self.weapon(2).Ammo=6
        self.set_points(2,"standard")
        for civilian in (True,False):
            b.IsCivilian=lambda:civilian
            b.IsUnitAffectedByEffectName=lambda name:not civilian and name=="carry"
            self.carried[:]=[] if civilian else [evac.soldier(99,carrier_id=2,objective_unit=True)]
            self.assertFalse(self.should_evacuate(a))
            self.assertTrue(self.should_evacuate(b))
            reload=self.route_proposal(mode="none")
            rescue=self.rescue_route_proposal(2)
            self.assertEqual((True,25,1,-100),(rescue.found,rescue.score,rescue.emergency,rescue.path[-1]))
            self.assertEqual("route_source=prefix",rescue.evidence)
            self.assertEqual(81,self.choose()[3])
            for proposals in ([reload,rescue],[rescue,reload]):
                self.zone_reads=0
                chosen=self.controller_selection(proposals)
                self.assertEqual((2,-100,25,True),(chosen[0].ObjectID,chosen[2][-1],chosen[3],chosen[4]))
                self.assertEqual(1,self.zone_reads)
            # Known rescue context is not a guaranteed route; no safe prefix
            # leaves ordinary legacy Reload legal.
            blocked=self.rescue_route_proposal(2,blocked=True)
            self.assertFalse(blocked.found)
            chosen=self.controller_selection([reload,blocked])
            self.assertEqual((1,120,12,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        self.zone=None
        absent=self.route_proposal(uid=2,mode="none")
        chosen=self.controller_selection([reload,absent])
        self.assertEqual((1,120,81,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))

    def test_ordinary_carried_casualty_and_sweep_evac_gate(self):
        """Ordinary carried casualties grant neither rescue priority nor Evac permission."""
        a,b=self.objects[1],self.objects[2]
        self.zone=NS(CenterLocation=-100)
        b.IsUnitAffectedByEffectName=lambda name:name=="carry"
        self.carried[:]=[evac.soldier(99,carrier_id=2,objective_unit=False)]
        self.weapon(2).Ammo=6
        chosen=self.controller_selection([self.route_proposal(mode="none"),
                                          self.route_proposal(uid=2,mode="none")])
        self.assertEqual((1,120,81,False),(chosen[0].ObjectID,chosen[1].AbilityObjectRef.ObjectID,chosen[3],chosen[4]))
        use=self.bind("CanUseAction","UnitState,Action,TargetIndex",
            "TargetID = 0;"+function_body(self.controller,"CanUseAction"),
            dict(bSquadOverwatchSafe=True,ActionUses=UCArray(),MaxSameActionPerTurn=1,
                 Mission=NS(IsRequiredSweepEvacuationBlocked=self.evac_uc["IsRequiredSweepEvacuationBlocked"])))
        for unit in (a,b):
            aid=unit.ObjectID*100+40
            self.objects[aid]=NS(ObjectID=aid,OwnerStateObject=NS(ObjectID=unit.ObjectID),
                                 GetMyTemplateName=lambda:"Evac")
            candidate=NS(AbilityObjectRef=NS(ObjectID=aid),AvailableCode="AA_Success",
                         AvailableTargets=UCArray())
            self.assertFalse(self.evac_uc["EvacGoalBranch"](unit,self.zone,NS(bFound=False)))
            self.assertFalse(self.evac_uc["EvacActionBranch"](unit,"Evac",[candidate]))
            self.assertFalse(use(unit,candidate,-1))
        self.carried[:]=[evac.soldier(99,carrier_id=2,objective_unit=True)]
        self.assertTrue(self.evac_uc["EvacActionBranch"](b,"Evac",[candidate]))
        self.assertTrue(use(b,candidate,-1))
        candidate.AvailableCode="AA_CannotAfford_ActionPoints"
        self.assertFalse(use(b,candidate,-1))
        self.sweep.bCompleted=True
        self.assertFalse(self.evac_uc["IsRequiredSweepEvacuationBlocked"](a))
        self.assertTrue(self.should_evacuate(a))

    def test_e2e_unknown_cost_and_reaction_context_preserved(self):
        """No inferred wasted AP; unchanged urgent/combat and actual reaction competition."""
        self.weapon().Ammo=5
        self.set_points(1,"standard")
        memory=self.route_proposal(mode="none",first_blue=True)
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
        freeze=self.bind("PrepareChosenAction","UnitState,Action,TargetIndex,Score,TargetFields='',Review=None",
            body+"return PreparedChoiceFields;",dict(ActionFields=lambda *_:"|kind=action"))
        frozen=freeze(self.objects[1],self.caches[1][0],0,81)
        self.weapon().Ammo=6
        self.assertEqual("|kind=action"+expected,frozen)

    def test_source_has_one_search_and_existing_reaction_formula(self):
        """No new scan/path or AP mutation; retained candidate uses actual gates."""
        make=function_body(self.controller,"MakeDecision")
        self.assertEqual(1,make.count("class'APX_MissionPlanner'.static.ChooseMove("))
        self.assertEqual(1,make.count("class'APX_CombatPlanner'.static.ChooseAction("))
        self.assertIn("CanUseAction(UnitState, Candidate, TargetIndex)",make)
        self.assertNotIn("DeferredReload",make)
        self.assertNotIn("iDeferReload",self.source)
        choose = function_body(self.source, "ChooseAction")
        # A paid-reload bonus still keeps the ordinary reload score for comparison.
        self.assertRegex(choose, r"if \(iConditionalCandidate > 0\)\s+"
                                 r"KeepOrdinaryAction\(Candidate, SelfIndex, ScorePartialReload\(false, false\)")
        self.assertIn("OrdinaryCombatScore, iConditionalPaidReload",make)
        self.assertEqual(1,make.count("HasQualifiedReloadBlue("))
        self.assertNotIn("ChooseMove(",function_body(self.controller,"HasQualifiedReloadBlue"))
        self.assertEqual(1,make.count("HasSquadReloadPriorityVeto("))
        self.assertIn("CanUseAction(PatrolSupporter, PatrolReaction, PatrolReactionIndex)",make)
        cost=function_body(self.source,"ReadReloadPointCost")
        self.assertIn("ProjectAfterAction(Ability, UnitState, RemainingPoints)",cost)
        self.assertNotIn("FreeReloadCostFn(",self.source)
        self.assertNotRegex(cost,r"UnitState\.ActionPoints\s*(?:=|\[)")
        self.assertNotIn("IsUsefulReloadMove",self.controller)


if __name__=="__main__":
    unittest.main()
