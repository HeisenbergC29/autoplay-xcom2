"""#173: actual native-area entry, utility, safety and activation recheck.

Trajectory, floor, native history, effects' read-only immunity check, target
lists, exposure and geometry are explicit controlled inputs, not WOTC execution.
"""
import re
import unittest
from copy import copy
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

import test_bind_release_attack as bind
from test_live_unit_stats import UCArray, UnitFixture
from test_routine_contact_budget_v55 import compile_fragment, CLASSES
from test_ui_gating import function_body
from uc_math import load_uc_function

SOURCE = CLASSES / "APX_AreaAttackPlanner.uc"
CONTROLLER = CLASSES / "APX_Controller.uc"


def damage(points=0, **overrides):
    """Native preview struct, including non-HP armour effects."""
    fields=dict(Damage=points, Spread=0, PlusOne=0, Crit=0, Pierce=0, Shred=0, Rupture=0)
    fields.update(overrides)
    return NS(**fields)


def typed(cls, **fields):
    """Exact native class identity for a stock-shaped declaration."""
    return NS(Class=cls, **fields)


def stock_item(added):
    """Reconstruct relevant installed Flashbang declarations, without using item name."""
    common=dict(bApplyOnHit=True,bApplyOnMiss=False,ApplyChance=0,ApplyChanceFn=None,
                MinStatContestResult=0,MaxStatContestResult=0,DamageTypes=UCArray(["Disorient"]))
    status=typed("X2Effect_PersistentStatChange",**common,bAppliesDamage=False,
        EffectName="Disoriented",EffectAddedFn=added,EffectRemovedFn=None,EffectTickedFn=None,
        EffectAppliedEventName="",GameStateEffectClass="XComGameState_Effect",iNumTurns=2,
        WatchRule="PlayerTurnBegin",bUseSourcePlayerState=False,bIgnorePlayerCheckOnTick=False,
        bInfiniteDuration=False,bTickWhenApplied=False,bCanTickEveryAction=True,bConvertTurnsToActions=True,
        TickTriggers=UCArray(),ApplyOnTick=UCArray(),iInitialShedChance=0,iPerTurnShedChance=0,
        bRemoveWhenSourceDies=False,bRemoveWhenTargetDies=True,bRemoveWhenSourceDamaged=False,
        bRemoveWhenTargetConcealmentBroken=False,bUniqueTarget=False,bStackOnRefresh=False,
        bDupeForSameSourceOnly=False,bEffectForcesBleedout=False,DuplicateResponse="refresh",
        bIsImpairing=False,bIsImpairingMomentarily=True,
        TargetConditions=UCArray([typed("X2Condition_UnitProperty",ExcludeRobotic=True,ExcludeOrganic=False)]),
        m_aStatChanges=UCArray([NS(StatType="mobility",ModOp="addition",StatAmount=-6),
                               NS(StatType="eStat_Offense",ModOp="addition",StatAmount=-20)]),
        TargetIsValidForAbility=Mock(return_value=True))
    visual=typed("X2Effect_ApplyWeaponDamage",**common,bAppliesDamage=True,bExplosiveDamage=True,
        bAlwaysKillsCivilians=False,bAllowWeaponUpgrade=False,DamageTag="",EnvironmentalDamageAmount=0,
        TargetConditions=UCArray(),EffectDamageValue=damage(),bIgnoreArmor=False,
        GetDamagePreview=Mock(side_effect=lambda *_:(damage(),damage(),0)))
    return typed("X2GrenadeTemplate",DataName="RenamedUtility",iEnvironmentDamage=0,
        BaseDamage=damage(),ExtraDamage=UCArray(),BonusWeaponEffects=UCArray(),
        ThrownGrenadeEffects=UCArray([status,visual]),LaunchedGrenadeEffects=UCArray([status,visual]))


def native_template(builder,launch=False):
    """Stock throw or launch contracts with read-only cost and mine-condition APIs."""
    aim=typed("X2AbilityToHitCalc_StandardAim",bIndirectFire=True,bAllowCrit=False,bMeleeAttack=False)
    ammo=typed("X2AbilityCost_Ammo",iAmmo=1,bFreeCost=False,bConsumeAllAmmo=False,
               UseLoadedAmmo=launch,CanAfford=Mock(return_value="AA_Success"))
    ap=typed("X2AbilityCost_ActionPoints",iNumPoints=1,bConsumeAllPoints=True,bFreeCost=False,
             bAddWeaponTypicalCost=False,bMoveCost=False,CanAfford=Mock(return_value="AA_Success"))
    mine=typed("X2Effect_ProximityMine",TargetConditions=UCArray([
        typed("X2Condition_AbilitySourceWeapon",MatchGrenadeType="ProximityMine",
              AbilityMeetsCondition=Mock(return_value="AA_WeaponIncompatible"))]))
    return NS(Hostility="offensive",TargetingMethod="X2TargetingMethod_Grenade",
        bUseThrownGrenadeEffects=not launch,bUseLaunchedGrenadeEffects=launch,
        AbilityTargetStyle=typed("X2AbilityTarget_Cursor",bRestrictToWeaponRange=True),
        AbilityMultiTargetStyle=typed("X2AbilityMultiTarget_Radius",bUseWeaponRadius=True,
                                     bUseWeaponBlockingCoverFlag=True),
        AbilityToHitCalc=aim,AbilityCosts=UCArray([ammo,ap]),
        AbilityTargetEffects=UCArray(),AbilityMultiTargetEffects=UCArray(),
        AbilityShooterEffects=UCArray([mine]),AbilityTargetConditions=UCArray(),
        AbilityMultiTargetConditions=UCArray([typed("X2Condition_UnitProperty"),
            typed("X2Condition_AbilitySourceWeapon",CheckGrenadeFriendlyFire=True)]),
        bAllowAmmoEffects=False,bAllowBonusWeaponEffects=False,
        AbilityEventListeners=UCArray(),PostActivationEvents=UCArray(),bIsPassive=False,
        AbilityTriggers=UCArray([typed("X2AbilityTrigger_PlayerInput")]),BuildNewGameStateFn=builder)


class FlashbangTests(unittest.TestCase):
    """Actual source fragments with explicit native data boundaries."""

    def setUp(self):
        """Install two visible enemies, an owned item and the ordinary attack fixture."""
        self.fx=bind.BindReleaseTests()
        self.fx.setUp()
        self.source=SOURCE.read_text(encoding="utf-8-sig")
        self.added=Mock(side_effect=AssertionError("never execute gameplay delegate"))
        self.item=stock_item(self.added)
        self.stock_builder=Mock(side_effect=AssertionError("never build state"))
        self.template=native_template(self.stock_builder)
        self.status,self.visual=self.item.ThrownGrenadeEffects
        self.roster=[self.fx.attacker,self.fx.victim,self.fx.enemy,self.fx.other]
        self.fx.enemy.AppliedEffects.clear()
        self.fx.victim.AffectedByEffects.clear()
        self.fx.preview={10:(2,2,0,50,0),11:(2,2,0,50,0)}
        for unit,tile in zip(self.roster,(0,-500,300,320)):
            unit.HasLoot=lambda:False
            unit.IsImmuneToDamage=lambda _:False
            unit.TileLocation=tile
            unit.GetVisualizer=lambda:NS(GetGameStateLocation=lambda:0,GetPawn=lambda:object())
            for name in ("IsRobotic","IsDisoriented","IsImpaired","IsStunned","IsPanicked",
                         "IsInStasis","IsFrozen","IsDazed","IsInVoidConduit","IsConcealed"):
                setattr(unit,name,Mock(return_value=False))
            unit.IsUnitAffectedByEffectName=Mock(return_value=False)
        self.raw=[self.fx.enemy,self.fx.other]
        self.filtered=UCArray([bind.ref(10),bind.ref(11)])
        self.objectives=set()
        self.objective_infos=UCArray()
        self.interactives=UCArray()
        self.risk=Mock(return_value=24.0)
        self.rejections=[]
        self.trajectory=True
        self.aims=[300]
        self.range=(0,600)
        self.landing_visible=True
        self.floor=True
        self.path=NS(TouchEvents=UCArray(),iNumKeyframes=0)
        self.path.ClearOverrideTargetLocation=lambda:None
        self.path.SetWeaponAndTargetLocation=self.set_aim
        self.path.CalculateTrajectoryToTarget=self.calculate
        self.path.GetEndPosition=lambda:self.path.aim
        self.weapon=self.make_weapon(self.item)
        self.launcher=self.make_weapon(typed("Launcher",WeaponPrecomputedPathData=object()))
        self.ammo=None
        self.ability=NS(ObjectID=126,OwnerStateObject=bind.ref(1),
            GetMyTemplate=lambda:self.template,GetMyTemplateName=lambda:"ThrowGrenade",
            GetSourceWeapon=lambda:self.weapon,GetSourceAmmo=lambda:self.ammo,
            GetValidWeaponRange=lambda:self.range,
            GatherAdditionalAbilityTargetsForLocation=self.gather,
            GatherAbilityTargetLocationsForLocation=self.locations)
        self.action=NS(AbilityObjectRef=bind.ref(126),AvailableTargets=UCArray(),
                       AvailableCode="AA_Success",bInputTriggered=True,bFreeAim=True)
        self.fx.objects[126]=self.ability
        self.fx.actions.append(self.action)
        self.bind_radius()
        self.env=dict(self.fx.env, Drops=UCArray(),Square=lambda x:x*x,
            XWORLD=NS(GetTileCoordinatesFromPosition=lambda x:x,IsTileOutOfRange=lambda x:x<0,
            GetPositionFromTileCoordinates=lambda x:x,GetActorsOnTile=lambda *_:UCArray()),
            X2StatusEffects=NS(),StockAddedDelegate=self.added,StockBuilderDelegate=self.stock_builder,DisorientName="Disoriented",
            DisorientType="Disorient",DisorientTurns=2,DisorientMobility=-6,DisorientAim=-20,
            eStat_Mobility="mobility",eStat_Offense="eStat_Offense",MODOP_Addition="addition",eDupe_Refresh="refresh",
            eGameRule_PlayerTurnBegin="PlayerTurnBegin",eHostility_Offensive="offensive",
            LinkState=NS(value=""), Mission=NS(ThreatRiskAtTile=self.risk),Combat=NS(
                GetKnownSourceBenefits=lambda *_:(0,0,""),
                ScoreSourceBenefits=load_uc_function(CLASSES / "APX_CombatPlanner.uc", "ScoreSourceBenefits"),
                IsVisibleHostile=self.fx.env["IsVisibleHostile"],
                IsReclaimableControlledSquadmate=self.fx.env["IsReclaimableControlledSquadmate"],
                ScoreDamage=self.fx.env["ScoreDamage"],
                PreviewDamageAfterArmor=self.fx.env["PreviewDamageAfterArmor"]),
            Helpers=NS(IsObjectiveTarget=lambda oid:oid in self.objectives),
            XComGameState_Unit=lambda x:x if isinstance(x,UnitFixture) else None,
            XComGameState_Destructible=lambda x:x if getattr(x,"Class",None)=="Destructible" else None,
            XComGameState_InteractiveObject=lambda x:x if getattr(x,"Class",None)=="Interactive" else None,
            X2GameRulesetVisibilityInterface=lambda x:x,
            XGUnit=lambda x:x,XGWeapon=lambda x:x,XComWeapon=lambda x:x,
            X2WeaponTemplate=lambda x:x, XComDestructibleActor=lambda _:None,
            Visibility=NS(CanSquadSeeLocation=lambda *_:self.landing_visible),
            XGItem=NS(CreateVisualizer=Mock(side_effect=AssertionError("existing visualizer"))),
            Roster=self.roster,Objectives=self.objective_infos,Interactives=self.interactives,
            FootprintNearImpact=lambda obj,impact,radius,*_:abs(obj.TileLocation-impact)<=radius,
            HasDangerousScenery=lambda _:False,RejectBlast=self.reject_blast,
            RejectScan=lambda stage,reason:self.rejections.append((stage,reason)),
            RejectPreparation=self.reject_preparation,LastBlastReason="fixture",
            LastFootprintGeometry="fixture",SafetyBufferTiles=0,MinimumTargets=2,MaxCandidateCenters=64,
            TILESTOUNITS=lambda x:x*96,VSize=abs,VSizeSq=lambda x:x*x,
            SnapFloor=lambda x:(NS(Z=0 if self.floor else -1),x),
            ExitReview=None,Failure=NS(ID=0,Reason=""),bCollectDiagnostics=False,SecondWaveEnabled=lambda _:False,CoverOpeningValue=lambda *_:0,
            HasQualifiedFollowup=lambda *_:False,BestOrdinaryAttackScore=lambda *_:0,
            MakeTarget=lambda:NS(PrimaryTarget=bind.ref(0),AdditionalTargets=UCArray()),
            MakeAction=lambda:NS(AbilityObjectRef=bind.ref(0),AvailableTargets=UCArray()),
            ReadCenters=lambda *_:UCArray(self.aims),ReadVisible=lambda:UCArray(self.fx.visible),
            ReadVisibleObjects=lambda:UCArray(),ReadCache=lambda _:NS(AvailableActions=self.fx.actions),
            EnsurePreviewPath=lambda:True,PreviewPath=self.path,PRECOMPUTEDPATH=self.path,
            EndScan=lambda x:x,CopyAction=self.copy_action,ZeroDamage=damage,
            GetSupportedMimicBeacon=lambda *_:(False,None,None,0,0),
            EmptyScan=NS(Centers=0,Evaluated=0,Accepted=0,Available=0,Supported=0))
        for cls in ("X2GrenadeTemplate","X2Effect_PersistentStatChange","X2Effect_ApplyWeaponDamage",
                    "X2Condition_UnitProperty","X2Condition_AbilitySourceWeapon","X2AbilityTarget_Cursor",
                    "X2AbilityMultiTarget_Radius","X2AbilityToHitCalc_StandardAim","X2AbilityCost_Ammo",
                    "X2AbilityCost_ActionPoints"):
            self.env[cls]=lambda obj,c=cls:obj if getattr(obj,"Class",None)==c else None
        self.env["XComGameState_Ability"]=lambda x:x
        for name,args in (
            ("HasOnlyDisorientType","Effect"),("IsZeroUtilityDamage","Damage"),
            ("IsPlainUtilityHit","Effect"),("ReadFlashbangEffect","Template,Grenade"),
            ("IsSupportedFlashbang","UnitState,Ability,Grenade,Radius,SourceWeapon,Ammo"),
            ("IsFreshDisorientationTarget","SourceUnit,Ability,Status,Enemy"),
            ("FlashbangThreatValue","Risk"),("ScoreFlashbangOutcome","Count,RequiredTargets,Utility"),
            ("IsProtectedUnit","SourceUnit,OtherUnit"),("ImpactVeto",""),
            ("BlastIsSafe","UnitState,Ability,Radius,Impact,Payload,Review=None"),
            ("IsLegalLocation","UnitState,Ability,Location"),("TrajectoryIsSafe","PathActor"),
            ("ScoreFlashbang","UnitState,Ability,Grenade,Target,VisibleEnemies"),
            ("ScoreGrenadeOutcome","Count,LethalCount,RequiredTargets,DamageValue,bSingleOpportunity=False"),
            ("IsUsefulSingleGrenade","MinDamage,MaxDamage,Health,bQualifiedFollowup,GrenadeScore,OrdinaryScore"),
            ("BlastLinkValue", "Soldier,Source,DirectTargets,Minimum,Health,Links"),
            ("BlastGeometry", "Impact,Target"),
            ("ScoreBlast","UnitState,Ability,Grenade,Target,VisibleEnemies"),
            ("LandingMatches","DistanceSquared"),("TargetCountsMatch","ExpectedCount,FreshCount")):
            self.bind(name,args)
        self.bind_out("GetSupportedGrenade","UnitState,Action", "Ability,Grenade,Radius")
        self.bind_out("ComputeImpact","UnitState,Ability,AimLocation,PathActor,Impact","Impact")
        self.bind_out("EvaluateImpact","UnitState,Ability,Grenade,Radius,Impact,VisibleEnemies,Target,Locations,Score,ExitReview=None",
                      "Target,Locations,Score")

    def make_weapon(self,template):
        """Owned current source item with existing native visualizer."""
        template.WeaponPrecomputedPathData=object()
        template.iEnvironmentDamage=getattr(template,"iEnvironmentDamage",0)
        pawn=NS(m_kPawn=object())
        return NS(bRemoved=False,OwnerStateObject=bind.ref(1),GetMyTemplate=lambda:template,
                  GetLoadedAmmoTemplate=lambda _:self.item,HasLoadedAmmo=lambda:False,
                  GetItemEnvironmentDamage=lambda:template.iEnvironmentDamage,
                  GetMyWeaponUpgradeTemplateNames=lambda:UCArray(),
                  GetVisualizer=lambda:NS(GetEntity=lambda:pawn))

    def bind_radius(self):
        """Native radius supplies unfiltered safety objects and valid tiles."""
        radius=self.template.AbilityMultiTargetStyle
        radius.GetTargetRadius=lambda _:100
        radius.GetTargetedStateObjects=lambda ability,impact,out:out.extend(self.raw)
        radius.GetValidTilesForLocation=lambda ability,impact,out:out.append(impact)
        radius.CheckFilteredMultiTargets=lambda *_:"AA_Success"

    def set_aim(self,weapon,team,aim,data):
        """Record the native preview request; no action is submitted."""
        self.path.aim=aim

    def calculate(self,data):
        """Native trajectory response: no keyframes is failure."""
        self.path.iNumKeyframes=int(self.trajectory)

    def gather(self,impact,target):
        """Native filtered list, independently of unfiltered collateral."""
        target.AdditionalTargets[:]=self.filtered

    @staticmethod
    def locations(impact,target,out):
        """Stock one-location payload."""
        out.append(impact)

    def reject_blast(self,reason,*args):
        """Capture the original collateral veto."""
        self.rejections.append(("blast",reason))
        if self.env.get("ExitReview") is not None:
            self.env["Failure"].Reason = reason
            self.env["Failure"].ID = getattr(args[1], "ObjectID", 0)
        return False

    def reject_preparation(self,reason):
        """Capture final revalidation failure."""
        self.rejections.append(("prepare",reason))
        return False

    @staticmethod
    def copy_action(candidate):
        """UC AvailableAction struct copies its target array on assignment."""
        action=copy(candidate)
        action.AvailableTargets=UCArray(candidate.AvailableTargets)
        return action

    def compile(self,name,args,body):
        """Adapt known native types, struct defaults and out/loop boundaries only."""
        for actual,fixture in (
            ("class'X2Item_DefaultDamageTypes'.default.DisorientDamageType","DisorientType"),
            ("class'X2AbilityTemplateManager'.default.DisorientedName","DisorientName"),
            ("class'X2StatusEffects'.static.DisorientedAdded","StockAddedDelegate"),
            ("class'X2Ability'.static.TypicalAbility_BuildGameState","StockBuilderDelegate"),
            ("class'X2Ability_Grenades'.static.TypicalAbility_BuildGameState","StockBuilderDelegate"),
            ("class'X2StatusEffects'.default.DISORIENTED_TURNS","DisorientTurns"),
            ("class'X2StatusEffects'.default.DISORIENTED_MOBILITY_ADJUST","DisorientMobility"),
            ("class'X2StatusEffects'.default.DISORIENTED_AIM_ADJUST","DisorientAim")):
            body=body.replace(actual,fixture)
        for actual,fixture in (("APX_CombatPlanner","Combat"),("APX_MissionPlanner","Mission"),
                               ("Helpers","Helpers"),("X2TacticalVisibilityHelpers","Visibility"),
                               ("XGItem","XGItem")):
            body=body.replace("class'"+actual+"'.static.",fixture+".")
        body=body.replace("class'XComGameState_Unit', OtherUnit)","class'XComGameState_Unit', OtherUnit)")
        for cls,var,arr in (("XComGameState_Unit","OtherUnit","Roster"),
                            ("XComGameState_ObjectiveInfo","Objective","Objectives"),
                            ("XComGameState_LootDrop","Drop","Drops"),
                            ("XComGameState_InteractiveObject","Interactive","Interactives")):
            body=body.replace("foreach `XCOMHISTORY.IterateByClassType(class'"+cls+"', "+var+")",
                              "for "+var+" in "+arr)
        body=re.sub(r"class'(\w+)'",r"'\1'",body)
        body=body.replace("for (Index = 1; Index < PathActor.TouchEvents.Length; ++Index)",
                          "for Index in range(1,PathActor.TouchEvents.Length)")
        body=body.replace("Ability.GetValidWeaponRange(MinRange, MaxRange);",
                          "MinRange, MaxRange = Ability.GetValidWeaponRange();")
        body=body.replace("SnapTile = `XWORLD.GetTileCoordinatesFromPosition(Impact);\n    while (SnapTile.Z >= 0 && !`XWORLD.GetFloorPositionForTile(SnapTile, Impact))\n        --SnapTile.Z;",
                          "SnapTile, Impact = SnapFloor(Impact);")
        # UC initializes every local array, including comma-separated declarations.
        body=re.sub(r"local array<(\w+)> ([\w, ]+);",
                    lambda m:"; ".join("local array<"+m[1]+"> "+v.strip() for v in m[2].split(","))+";",body)
        body=body.replace("local WeaponDamageValue MinDamage, MaxDamage, EmptyDamage;",
                          "EmptyDamage = ZeroDamage();")
        body=re.sub(r"(VisualHit|Effect)\.GetDamagePreview\(TargetRef, Ability, false, MinDamage, MaxDamage, AllowsShield\);",
                    r"MinDamage, MaxDamage, AllowsShield = \1.GetDamagePreview(TargetRef, Ability, false);",body)
        body=body.replace("Target = EmptyTarget;","Target = MakeTarget();")
        body=body.replace("Action = EmptyAction;","Action = MakeAction();")
        body=body.replace("Action = Candidate;","Action = CopyAction(Candidate);")
        body=body.replace("Locations = CandidateLocations;","Locations = UCArray(CandidateLocations);")
        body=body.replace("class'X2TacticalVisibilityHelpers'.static.","Visibility.")
        for arr,reader in (("VisibleEnemies","ReadVisible"),("ScanVisibleObjects","ReadVisibleObjects")):
            body=re.sub(r"Visibility.GetAllVisible(?:Enemies|Objects)ForPlayer\(\s*UnitState.ControllingPlayer.ObjectID, "+arr+r"\);",
                        arr+" = "+reader+"();",body)
        body=body.replace("BuildCandidateCenters(UnitState, Ability, Radius, EnemyCenters, Centers);",
                          "Centers = ReadCenters(UnitState, Ability, Radius, EnemyCenters);")
        body=body.replace("if (!GetSupportedGrenade(UnitState, Candidate, Ability, Grenade, Radius))",
                          "bSupported, Ability, Grenade, Radius = GetSupportedGrenade(UnitState,Candidate); if (!bSupported)")
        body=body.replace("bAvailable = GetSupportedGrenade(UnitState, CurrentAction, Ability, Grenade, Radius);",
                          "bAvailable, Ability, Grenade, Radius = GetSupportedGrenade(UnitState,CurrentAction);")
        body=re.sub(r"bMimic = !bTriedMimic && GetSupportedMimicBeacon\(UnitState, Candidate, Ability, Radius,\s*BeaconHealth, ResourceCost\);",
                    "bMimic = false; if (!bTriedMimic) bMimic, Ability, Radius, BeaconHealth, ResourceCost = GetSupportedMimicBeacon(UnitState,Candidate);",body)
        body=re.sub(r"bMimic = GetSupportedMimicBeacon\(UnitState, CurrentAction, Ability, Radius,\s*BeaconHealth, ResourceCost\);",
                    "bMimic, Ability, Radius, BeaconHealth, ResourceCost = GetSupportedMimicBeacon(UnitState,CurrentAction);",body)
        body=body.replace("if (!ComputeImpact(UnitState, Ability, Center, PreviewPath, Impact))",
                          "bImpact, Impact = ComputeImpact(UnitState,Ability,Center,PreviewPath,0); if (!bImpact)")
        for action_target,locations,score in (("Target","CandidateLocations","CandidateScore"),
                                              ("FreshTarget","FreshLocations","Score")):
            body=re.sub(r"if \(!EvaluateImpact\(UnitState, Ability, Grenade, Radius, Impact,\s*VisibleEnemies, "
                        +action_target+r", "+locations+r", "+score+r"(, ExitReview)?\)\)",
                        f"bEval, {action_target}, {locations}, {score} = EvaluateImpact(UnitState,Ability,Grenade,Radius,Impact,"
                        r"VisibleEnemies,MakeTarget(),UCArray(),0\1); if (!bEval)",
                        body)
            body=re.sub(r"if \(!EvaluateMimicImpact\(UnitState, Ability, Radius, Impact, MimicShots,\s*"
                        r"BeaconHealth, ResourceCost, "+action_target+r", "+locations+r", "+score+r"\)\)",
                        f"bEval, {action_target}, {locations}, {score} = EvaluateMimicImpact(UnitState,Ability,Radius,Impact,"
                        "MimicShots,BeaconHealth,ResourceCost,MakeTarget(),UCArray(),0); if (!bEval)",
                        body)
        body=body.replace("if (!CollectMimicShots(UnitState, VisibleEnemies, MimicShots))",
                          "bPressure, MimicShots = CollectMimicShots(UnitState,VisibleEnemies,UCArray()); if (!bPressure)")
        body=body.replace("BuildMimicCenters(UnitState, Ability, MimicShots, Centers);",
                          "Centers = BuildMimicCenters(UnitState,Ability,MimicShots,UCArray());")
        body=body.replace("if (!ComputeImpact(UnitState, Ability, AimLocation, `PRECOMPUTEDPATH, Impact))",
                          "bImpact, Impact = ComputeImpact(UnitState,Ability,AimLocation,PRECOMPUTEDPATH,0); if (!bImpact)")
        return compile_fragment(name,args,body,self.env)

    def bind(self,name,args,body=None):
        """Execute the actual UC method, with explicit zero-initialized scalar locals."""
        if body is None:
            body=function_body(self.source,name)
        if name in ("BlastIsSafe", "ImpactVeto"):
            body=body.replace("LastBlastReason", "Failure.Reason")
        if name=="BlastIsSafe":
            body="DropCount=0; Checked=0; bMatched=false;"+body.replace("Delta.Z = 0.0;", "")
            body=body.replace("class'APX_AreaExit'.static.ContainsTile(BlastTiles, Drop.TileLocation)",
                              "(Drop.TileLocation in BlastTiles)")
        if name=="ScoreFlashbang":
            body="Count = 0; Utility = 0;"+body
        if name == "BlastLinkValue":
            body = re.sub(r"class'APX_CombatPlanner'.static.GetKnownSourceBenefits\(.*?\);",
                "Released, Linked, Identities = Combat.GetKnownSourceBenefits(Soldier,Source,DirectTargets);", body, flags=re.S)
            body = body.replace('Links $= Source.ObjectID $ "-" $ Identities $ "/";',
                                'LinkState.value += str(Source.ObjectID) + "-" + Identities + "/";')
        if name == "BlastGeometry":
            body = 'Count=0; IDs="";' + body.replace('IDs $= Ref.ObjectID $ ",";', 'IDs += str(Ref.ObjectID) + ",";')
            body = body.replace("LastBlastLinks", "LinkState.value")
        if name=="ScoreBlast":
            body = body.replace("LastBlastLinks", "LinkState.value")
            body="Count = 0; LethalCount = 0; Result = 0; bSingleOpportunity = false;"+body
        self.env[name]=self.compile(name,args,body)
        return self.env[name]

    def bind_out(self,name,args,outputs):
        """Propagate the original UC out parameters into the caller's fixture."""
        body=function_body(self.source,name)
        body=body.replace("return false;","return (false,"+outputs+");")
        body=body.replace("return true;","return (true,"+outputs+");")
        if name=="EvaluateImpact":
            # Share the fields written by RejectBlast across fixture function globals.
            body=body.replace("Impact, ScanBlastBlockerID, LastBlastReason);", "Impact, Failure.ID, Failure.Reason);")
        if name=="ComputeImpact":
            body=body.replace("return IsLegalLocation(UnitState, Ability, Impact);",
                              "return (IsLegalLocation(UnitState, Ability, Impact),Impact);")
        return self.bind(name,args,body)

    def choose(self,recorder=None):
        """Execute normal native area scan through actual qualification, trajectory and safety."""
        body=function_body(self.source,"ChooseAction")
        body=body.replace("|| !`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache)","|| UnitCache == none")
        body="UnitCache = ReadCache(UnitState); bFound = false; ScanVisibleObjects = UCArray(); OfferCount=0;"+body
        body=body.replace("Offer = EmptyOffer;", "Offer = NewOffer();")
        self.env["PointVector"] = lambda x: NS(X=x,Y=0,Z=0)
        body=body.replace("BlastGeometry(Impact, Target)", "BlastGeometry(PointVector(Impact), Target)")
        body=body.replace("return EndScan(false);","return (false,Action,TargetIndex,Locations,AimLocation,Score);")
        body=body.replace("return EndScan(bFound);","return (bFound,Action,TargetIndex,Locations,AimLocation,Score);")
        return self.compile("ChooseAreaFixture","UnitState,Locations,AimLocation,Recorder",body)(
            self.fx.attacker,UCArray(),0,recorder)

    def prepare(self,plan):
        """Execute the unchanged normal fresh activation gate for the actual chosen payload."""
        body=function_body(self.source,"PrepareForActivation")
        body=body.replace("if (!`TACTICALRULES.GetGameRulesCache_Unit(UnitState.GetReference(), UnitCache))",
                          "UnitCache = ReadCache(UnitState); if (UnitCache == none)")
        body="bFoundAbility = false; bAvailable = false; bMimic = false;"+body
        return self.compile("PrepareFixture","UnitState,Action,AimLocation,Locations",body)(
            self.fx.attacker,plan[1],plan[4],plan[3])

    def supported(self):
        """Run the actual native availability/source item guard."""
        return self.env["GetSupportedGrenade"](self.fx.attacker,self.action)[0]

    def read(self):
        """Read the actual delivery-mode effect, not the item's display name."""
        return self.env["ReadFlashbangEffect"](self.template,self.item)

    def test_exact_effect_shape_and_damage_channel(self):
        """All new effect helpers reject unknown, damaging and mental variants."""
        self.assertIs(self.status,self.read())
        self.assertTrue(self.env["HasOnlyDisorientType"](self.status))
        self.assertTrue(self.env["IsZeroUtilityDamage"](damage()))
        self.assertTrue(self.env["IsPlainUtilityHit"](self.status))
        for field,val in (("ApplyChance",80),("bApplyOnMiss",True),("MinStatContestResult",1),
                          ("ApplyChanceFn",Mock()),("EffectAddedFn",Mock()),("iNumTurns",3),
                          ("bInfiniteDuration",True),("DamageTypes",UCArray(["Disorient","Mental"])),
                          ("Class","Unknown")):
            with self.subTest(field=field):
                old=getattr(self.status,field)
                setattr(self.status,field,val)
                self.assertIsNone(self.read())
                setattr(self.status,field,old)
        self.item.BaseDamage=damage(1)
        self.assertIsNone(self.read())
        self.item.BaseDamage=damage()
        self.visual.EffectDamageValue=damage(Shred=1)
        self.assertIsNone(self.read())
        self.visual.EffectDamageValue=damage()
        self.template.bUseLaunchedGrenadeEffects=True
        self.assertIsNone(self.read())
        self.template.bUseThrownGrenadeEffects=False
        self.item.LaunchedGrenadeEffects=UCArray([self.visual])
        self.assertIsNone(self.read())
        self.added.assert_not_called()

    def test_cost_and_owned_actual_throw_or_launch(self):
        """Only native affordable one charge plus AP, correct mode and actual owned item."""
        self.assertTrue(self.supported())
        for obj,field,val in ((self.template.AbilityCosts[0],"iAmmo",2),
                              (self.template.AbilityCosts[1],"bFreeCost",True),
                              (self.template.AbilityCosts[1],"iNumPoints",2),
                              (self.template.AbilityToHitCalc,"bIndirectFire",False),
                              (self.template,"BuildNewGameStateFn",Mock()),
                              (self.template,"AbilityTriggers",UCArray()),
                              (self.weapon,"bRemoved",True),
                              (self.weapon,"OwnerStateObject",bind.ref(9))):
            old=getattr(obj,field)
            setattr(obj,field,val)
            self.assertFalse(self.supported())
            setattr(obj,field,old)
        self.action.AvailableCode="AA_CannotAfford_ActionPoints"
        self.assertFalse(self.supported())
        self.action.AvailableCode="AA_Success"
        self.template.AbilityCosts[0].CanAfford.return_value="AA_CannotAfford_AmmoCost"
        self.assertFalse(self.supported())
        self.template=native_template(self.stock_builder,launch=True)
        self.bind_radius()
        self.ability.GetMyTemplateName=lambda:"LaunchGrenade"
        self.ammo=self.weapon
        self.weapon=self.launcher
        self.assertTrue(self.supported())
        plan=self.choose()
        self.assertEqual((True,38),(plan[0],plan[5]))
        self.assertTrue(self.prepare(plan))
        # Only launched list matters when the actual grenade is loaded.
        self.item.ThrownGrenadeEffects=UCArray([self.visual])
        self.assertTrue(self.choose()[0])
        self.weapon.GetMyTemplate().iEnvironmentDamage=50
        self.assertFalse(self.supported())
        self.weapon.GetMyTemplate().iEnvironmentDamage=0
        self.ammo=None
        self.assertFalse(self.supported())

    def test_target_status_and_numeric_score(self):
        """Only fresh susceptible threat receives credit; cap and minimum are real functions."""
        qualify=self.env["IsFreshDisorientationTarget"]
        self.assertTrue(qualify(self.fx.attacker,self.ability,self.status,self.fx.enemy))
        for flag in ("IsRobotic","IsDisoriented","IsImpaired","IsStunned","IsPanicked","IsInStasis","IsFrozen","IsDazed","IsInVoidConduit"):
            method=getattr(self.fx.enemy,flag)
            method.return_value=True
            self.assertFalse(qualify(self.fx.attacker,self.ability,self.status,self.fx.enemy))
            method.return_value=False
        self.status.TargetIsValidForAbility.return_value=False
        self.assertFalse(qualify(self.fx.attacker,self.ability,self.status,self.fx.enemy))
        value=self.env["FlashbangThreatValue"]
        outcome=self.env["ScoreFlashbangOutcome"]
        self.assertEqual(0,value(5))
        self.assertEqual(0,value(float("nan")))
        self.assertEqual(28,value(24))
        self.assertEqual(-10000,outcome(1,1,28))
        self.assertEqual(38,outcome(2,2,56))
        self.assertEqual(55,outcome(5,2,140))

    def test_e2e_native_area_and_ordinary_attack(self):
        """Normal entry ranks two fresh threats against a real ordinary shot and rechecks."""
        plan=self.choose()
        self.assertTrue(plan[0])
        self.assertEqual((126,0,38),(plan[1].AbilityObjectRef.ObjectID,plan[2],plan[5]))
        self.assertEqual([10,11],[x.ObjectID for x in plan[1].AvailableTargets[0].AdditionalTargets])
        self.assertEqual([300],plan[3])
        self.assertTrue(self.prepare(plan))
        ordinary=self.fx.choose()
        self.assertTrue(ordinary[0])
        self.assertGreater(plan[5],ordinary[3])
        self.fx.preview[10]=(12,12,0,100,0)
        self.assertLess(plan[5],self.fx.choose()[3])
        for name in ("FlashbangGrenade","AlienGrenade","FragGrenade"):
            self.item.DataName=name
            self.assertEqual((True,38),(self.choose()[0],self.choose()[5]))
        self.item.DataName="FlashbangGrenade"
        self.status.Class="Unknown"
        self.assertFalse(self.choose()[0])
        self.template.BuildNewGameStateFn.assert_not_called()

    def test_e2e_immunity_refresh_and_zero_damage_only(self):
        """No utility from immune, old, nonthreatening, invisible or damaging mixed targets."""
        self.status.TargetIsValidForAbility.side_effect=lambda enemy,*_:enemy.ObjectID!=10
        self.assertFalse(self.choose()[0])
        self.status.TargetIsValidForAbility.side_effect=None
        self.fx.enemy.IsDisoriented.return_value=True
        self.assertFalse(self.choose()[0])
        self.fx.enemy.IsDisoriented.return_value=False
        self.risk.return_value=5
        self.assertFalse(self.choose()[0])
        self.risk.return_value=24
        self.visual.GetDamagePreview.side_effect=lambda *_:(damage(),damage(1),0)
        self.assertFalse(self.choose()[0])
        self.visual.GetDamagePreview.side_effect=lambda *_:(damage(),damage(Shred=1),0)
        self.assertFalse(self.choose()[0])
        self.visual.GetDamagePreview.side_effect=lambda *_:(damage(),damage(),0)
        self.fx.visible.pop()
        self.assertFalse(self.choose()[0])
        self.fx.visible.append(bind.ref(11))
        self.filtered.append(bind.ref(999))
        self.assertFalse(self.choose()[0])

    def test_e2e_native_range_trajectory_protection_and_refresh(self):
        """Normal safety and activation entry retain vetoes, including omitted friendlies."""
        plan=self.choose()
        self.assertTrue(plan[0])
        self.trajectory=False
        self.assertFalse(self.choose()[0])
        self.assertFalse(self.prepare(plan))
        self.trajectory=True
        self.range=(0,300)
        self.assertFalse(self.choose()[0])
        self.range=(0,600)
        self.landing_visible=False
        self.assertFalse(self.choose()[0])
        self.landing_visible=True
        self.floor=False
        self.assertFalse(self.choose()[0])
        self.floor=True
        self.fx.victim.TileLocation=310
        self.assertFalse(self.choose()[0]) # filtered out friendly still protected by footprint
        self.fx.victim.TileLocation=-500
        self.objectives.add(11)
        self.assertFalse(self.choose()[0])
        self.objectives.clear()
        self.fx.enemy.IsCivilian.return_value=True
        self.assertFalse(self.choose()[0])
        self.fx.enemy.IsCivilian.return_value=False
        original=self.env["Combat"].IsReclaimableControlledSquadmate
        self.env["Combat"].IsReclaimableControlledSquadmate=lambda source,target:target.ObjectID==10
        self.assertFalse(self.choose()[0])
        self.env["Combat"].IsReclaimableControlledSquadmate=original
        self.assertTrue(self.choose()[0])
        self.fx.enemy.IsDisoriented.return_value=True
        self.assertFalse(self.prepare(plan))

    def test_e2e_ordinary_frag_damage_unchanged(self):
        """Existing direct damage score retains its original numeric formula."""
        self.item.DataName="FragGrenade"
        self.item.ThrownGrenadeEffects=UCArray([self.visual])
        self.visual.GetDamagePreview.side_effect=lambda *_:(damage(3),damage(3),1)
        result=self.choose()
        self.assertTrue(result[0])
        score=self.fx.env["ScoreDamage"]
        expected=2*score(2,2,10,100,1,0)-18
        self.assertAlmostEqual(expected,result[5])
