"""Execute the current pending-detonation reader and native preview contract.

Native history, visibility, coordinate conversion and effect/template declarations
are controlled fixtures. Native preview tiles are explicit fixture inputs.
"""
import os
from dataclasses import dataclass
from pathlib import Path
import re
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from test_live_unit_stats import UCArray, UnitFixture
import test_no_plan_move_scan_v54 as no_plan
from test_recorder_terminal_limit_v52 import uc_concat
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import CHECKS, function_body

SOURCE=CLASSES/"APX_HazardKnowledge.uc"
RECORDER=no_plan.RECORDER


@dataclass
class Tile:
    """Three native tile coordinates; equality deliberately includes height."""
    X: int=0
    Y: int=0
    Z: int=0


def ref(oid):
    """Native state-object reference."""
    return NS(ObjectID=oid)


def field():
    """Fresh zeroed output, with explicit Unknown supplied by the actual reader."""
    return NS(SourceID=0,EffectID=0,Stage2ID=0,Center=Tile(),
              NominalRadiusMeters=0,CoveragePercentage=0,GeometryStatus=0,
              PreviewHistory=None,PreviewWorld=None,PreviewFrame=None,PreviewHistoryIndex=0,
              PreviewTiles=UCArray(),PreviewMinZ=0,PreviewMaxZ=0)


def reset_field(out):
    """Model the UC struct copy to reset the caller's out parameter."""
    out.__dict__.update(field().__dict__)


def copy_tile(out,tile):
    """Model a native TTile out-value assignment, not a geometry calculation."""
    out.X,out.Y,out.Z=tile.X,tile.Y,tile.Z


def native(cls,*parents,**fields):
    """Exact class and explicit ancestry of one installed template object."""
    obj=NS(Class=cls,**fields)
    obj.IsA=lambda name:obj.Class==name or name in parents
    return obj


def forbidden(*_):
    """Fail if a planner starts evaluating/activating an enemy's future action."""
    raise AssertionError("not a permitted active-field observation")


class PendingDetonationTests(unittest.TestCase):
    """Current self-effect link, recorded input, actual stage-two declaration."""

    def setUp(self):
        """Install the stock mechanism shape with arbitrary names and actual 3D center."""
        self.source_text=SOURCE.read_text(encoding="utf-8-sig")
        self.source=UnitFixture(21,"RenamedCaster",2,"Alien")
        self.source.GetMyTemplateName=lambda:"RenamedCaster"
        self.source.TileLocation=Tile(1,2,0)
        self.source.AppliedEffects=UCArray([ref(101)])
        self.source.AffectedByEffects=UCArray([ref(101)])
        self.source.Abilities=UCArray([ref(201),ref(202)])
        self.source.FindAbility=Mock(side_effect=lambda name:ref(202 if name==self.mark.AbilityToMark else 0))
        self.source.NumActionPoints=Mock(side_effect=forbidden)
        self.source.GetItemInSlot=Mock(side_effect=forbidden)
        self.center=Tile(10,20,3)
        self.location=NS(X=960,Y=1920,Z=192)
        self.remove_fn=object()
        self.valid_listener=object()
        self.delay=native("X2Effect_DelayedAbilityActivation","X2Effect_Persistent",
            TriggerEventName="RenamedEvent",EffectRemovedFn=self.remove_fn,
            bInfiniteDuration=False,iNumTurns=1,bRemoveWhenSourceDies=False,
            bRemoveWhenTargetDies=False,bIgnorePlayerCheckOnTick=False,bConvertTurnsToActions=True,
            WatchRule="PlayerTurnBegin")
        self.mark=native("X2Effect_MarkValidActivationTiles",
            AbilityToMark="RenamedSecondStage",OnlyUseTargetLocation=True)
        self.radius=native("X2AbilityMultiTarget_Radius",fTargetRadius=6.0,
            fTargetCoveragePercentage=0.0,bUseWeaponRadius=False,bUseWeaponBlockingCoverFlag=False,
            bIgnoreBlockingCover=True,bUseSourceWeaponLocation=False,AbilityBonusRadii=UCArray(),
            bAddPrimaryTargetAsMultiTarget=False,bExcludeSelfAsTargetIfWithinRadius=False,
            bAllowDeadMultiTargetUnits=False,GetValidTilesForLocation=Mock(side_effect=forbidden),
            GetMultiTargetsForLocation=Mock(side_effect=forbidden),GetTargetRadius=Mock(side_effect=forbidden))
        self.first=NS(DataName="RenamedFirstStage",TwoTurnAttackAbility=self.mark.AbilityToMark,
            AdditionalAbilities=UCArray([self.mark.AbilityToMark]),
            AbilityTargetStyle=native("X2AbilityTarget_Cursor"),
            AbilityMultiTargetStyle=native("X2AbilityMultiTarget_Radius",fTargetRadius=99.0),
            AbilityShooterEffects=UCArray([self.mark,self.delay]),
            AbilityMultiTargetEffects=UCArray([native("X2Effect_DisableWeapon")]))
        self.listener=native("X2AbilityTrigger_EventListener",ListenerData=NS(
            EventID=self.delay.TriggerEventName,Deferral="OnStateSubmitted",Filter="Unit",
            OverrideListenerSource=None,EventFn=self.valid_listener))
        self.damage=native("X2Effect_ApplyWeaponDamage",
            bAppliesDamage=True,bApplyOnHit=True,bIgnoreArmor=True)
        self.living=native("X2Condition_UnitProperty",ExcludeFriendlyToSource=False,
            ExcludeHostileToSource=False,ExcludeAlive=False,ExcludeDead=True,FailOnNonUnits=True)
        self.second=NS(DataName=self.mark.AbilityToMark,
            AbilityTargetStyle=native("X2AbilityTarget_Self"),
            AbilityToHitCalc=native("X2AbilityToHitCalc_DeadEye"),
            AbilityMultiTargetStyle=self.radius,
            AbilityTriggers=UCArray([self.listener]),AbilityMultiTargetEffects=UCArray([self.damage]),
            AbilityMultiTargetConditions=UCArray([self.living]),
            bUseThrownGrenadeEffects=False,bUseLaunchedGrenadeEffects=False)
        self.stage1=NS(ObjectID=201,bRemoved=False,OwnerStateObject=ref(21),
            GetMyTemplate=Mock(return_value=self.first),CanActivateAbility=Mock(side_effect=forbidden))
        self.stage2=NS(ObjectID=202,bRemoved=False,OwnerStateObject=ref(21),
            GetMyTemplate=Mock(return_value=self.second),ValidActivationTiles=UCArray([self.center]),
            CanActivateAbility=Mock(side_effect=forbidden),
            GatherAdditionalAbilityTargetsForLocation=Mock(side_effect=forbidden))
        self.context=NS(AbilityRef=ref(201),SourceObject=ref(21),
            AbilityTemplateName=self.first.DataName,TargetLocations=UCArray([self.location]))
        self.effect=NS(ObjectID=101,bRemoved=False,iTurnsRemaining=1,
            GetX2Effect=Mock(return_value=self.delay),
            ApplyEffectParameters=NS(SourceStateObjectRef=ref(21),TargetStateObjectRef=ref(21),
                AbilityStateObjectRef=ref(201),AbilityInputContext=self.context,
                EffectRef=NS(LookupType="ShooterEffects",SourceTemplateName=self.first.DataName,
                             TemplateEffectLookupArrayIndex=1)))
        self.objects={21:self.source,101:self.effect,201:self.stage1,202:self.stage2}
        self.frame=object()
        self.history=NS(GetGameStateForObjectID=Mock(side_effect=self.objects.get),
                        GetCurrentHistoryIndex=Mock(return_value=42),
                        GetGameStateFromHistory=Mock(side_effect=lambda _:self.frame))
        self.world=NS(GetTileCoordinatesFromPosition=Mock(return_value=self.center),
                      GetPositionFromTileCoordinates=Mock(return_value=NS(X=960,Y=1920,Z=196)),
                      IsTileOutOfRange=Mock(return_value=False))
        self.visibility=NS(CanSquadSeeTarget=Mock(return_value=True),
                           CanSquadSeeLocation=Mock(return_value=True))
        self.rules=NS(GetLocalClientPlayerObjectID=Mock(return_value=1))
        self.events=NS(IsRegistered=Mock(side_effect=lambda ability,event,deferral,callback:
            ability is self.stage2 and event==self.listener.ListenerData.EventID
            and deferral==self.listener.ListenerData.Deferral
            and callback is self.listener.ListenerData.EventFn))
        self.env=dict(XCOMHISTORY=self.history,XWORLD=self.world,TACTICALRULES=self.rules,XEVENTMGR=self.events,
            XComGameState_Effect=lambda obj:obj if obj is not None and hasattr(obj,"GetX2Effect") else None,
            XComGameState_Ability=lambda obj:obj if obj is not None and hasattr(obj,"OwnerStateObject") else None,
            XComGameState_Unit=lambda obj:obj if isinstance(obj,UnitFixture) else None,
            Visibility=self.visibility,NativeDelayRemoved=self.remove_fn,NativeLocationListener=self.valid_listener,
            eGameRule_PlayerTurnBegin="PlayerTurnBegin",ELD_OnStateSubmitted="OnStateSubmitted",
            eFilter_Unit="Unit",eTeam_XCom="XCom",TELT_AbilityShooterEffects="ShooterEffects",
            INDEX_NONE=-1,ResetField=reset_field,MakeField=field,CopyTile=copy_tile,MakeTile=Tile,
            Min=min,Max=max,Join=lambda *parts:"".join(map(str,parts)))
        for cls in ("X2Effect_DelayedAbilityActivation","X2Effect_MarkValidActivationTiles",
                    "X2AbilityMultiTarget_Radius","X2AbilityTrigger_EventListener",
                    "X2Effect_ApplyWeaponDamage","X2Condition_UnitProperty"):
            self.env[cls]=lambda obj,kind=cls:obj if obj is not None and obj.IsA(kind) else None
        self.helpers={}
        for name,args in (
                ("ReadActiveDelay","History,Source"),
                ("ReadDelayMark","Template,Delay,EffectIndex"),
                ("ReadDetonationRadius","Template,TriggerEvent"),
                ("HasNativeDetonationListener","Stage2,TriggerEvent"),
                ("ReadObservedDetonationCenter","World,PlayerID,EffectState,Stage2,Center"),
                ("ValidateDetonationPreview","World,PreviewCenter,Tiles"),
                ("ReadDetonationPreview","History,World,Stage2,Radius,HistoryIndex,Field,RemainingPreviewQueries"),
                ("IsDetonationPreviewCurrent","History,World,Frame,HistoryIndex,TileCount"),
                ("ClassifyDetonationPreviewTile","Tile,Fields,bComplete"),
                ("ReadPendingDetonation","PlayerID,Source,Field,RemainingPreviewQueries=None"),
                ("DescribeDetonationPreviewProbes","PlayerID,Field,OwnProbes"),
                ("DescribePendingDetonation","PlayerID,Source,RemainingPreviewQueries=None,OwnProbes=None,RecorderWitness=None,WitnessReport=None")):
            self.bind(name,args)

    def bind(self,name,args):
        """Translate only known UC class/enum, struct-copy and default boundaries."""
        body=function_body(self.source_text,name)
        body=body.replace("class'XComGameState_Ability'.static.AbilityTriggerEventListener_ValidAbilityLocation",
                          "NativeLocationListener")
        body=body.replace("class'X2TacticalVisibilityHelpers'.static.","Visibility.")
        body=re.sub(r"class'([^']+)'",r"'\1'",body)
        body=body.replace("local XComGameState_Effect EffectState, Selected;","Selected = none;")
        body=body.replace("local X2Effect_MarkValidActivationTiles Mark;","Mark = none;")
        body=body.replace("local TTile Center;","Center = MakeTile();")
        body=body.replace("Center = SavedCenter;","CopyTile(Center,SavedCenter);")
        body=body.replace("Field = Empty;","ResetField(Field);")
        body=body.replace("local PendingDetonationField Field;","Field = MakeField();")
        for op in (" > 0", " <= 0"):
            body=body.replace("RemainingPreviewQueries"+op,"RemainingPreviewQueries[0]"+op)
        body=body.replace("--RemainingPreviewQueries;", "RemainingPreviewQueries[0] -= 1;")
        body=body.replace("for (Index = 0; Index < Min(4, Fields.Length); ++Index)",
                          "for Index in range(Min(4, Fields.Length))")
        body=body.replace("foreach Fields[Index].PreviewTiles(PreviewTile)",
                          "for PreviewTile in Fields[Index].PreviewTiles")
        body=body.replace("for (Index = 0; Index < Min(8, OwnProbes.Length); ++Index)",
                          "for Index in range(Min(8, OwnProbes.Length))")
        body=re.sub(r"(Preview = )([^;]*\$[^;]*);",
                    lambda m:m[1]+uc_concat(m[2])+";",body)
        body=re.sub(r"Details\s*\$=\s*([^;]*);",
                    lambda m:"Details = Details + "+uc_concat(m[1])+";",body)
        if name in ("ReadPendingDetonation","DescribePendingDetonation"):
            body="if (RemainingPreviewQueries == none) RemainingPreviewQueries = [0];"+body
        if name=="DescribePendingDetonation":
            body="if (OwnProbes == none) OwnProbes = UCArray();"+body
        if name=="DescribeDetonationPreviewProbes":
            body="Details = ''; Fields = UCArray();"+body
        if name=="ValidateDetonationPreview":
            body="bHasCenter = false;"+re.sub(
                r"return (false|bHasCenter);",r"return (\1, MinZ, MaxZ);",body)
        if name=="ReadDetonationPreview":
            body="Tiles = UCArray();"+body.replace(
                "if (!ValidateDetonationPreview(World, QueryCenter, Tiles, MinZ, MaxZ))",
                "Valid, MinZ, MaxZ = ValidateDetonationPreview(World, QueryCenter, Tiles); if (!Valid)")
        self.helpers[name]=compile_fragment(name,args,body,dict(self.env,**self.helpers))
        return self.helpers[name]

    def read(self,out=None,player=1,source=None,budget=None):
        """Run the actual public reader, preserving caller output for failure tests."""
        out=field() if out is None else out
        return self.helpers["ReadPendingDetonation"](player,self.source if source is None else source,out,budget),out

    def offer_preview(self, *tiles):
        """Supply the native API's output without deriving geometry in the test."""
        self.radius.GetValidTilesForLocation.side_effect=lambda _ability, _location, out:out.extend(tiles)

    def assert_unknown(self,out=None):
        """No previously valid center or radius survives a failed read."""
        ok,result=self.read(out)
        self.assertFalse(ok)
        self.assertEqual((0,0,0,Tile(),0,0,-1),
            (result.SourceID,result.EffectID,result.Stage2ID,result.Center,
             result.NominalRadiusMeters,result.CoveragePercentage,result.GeometryStatus))
        return result

    def test_native_compiler_contract_for_effect_identifier_and_position(self):
        """Guard the two reported compiler restrictions, not a general UC compiler."""
        source=CHECKS.without_comments(self.source_text)
        for method in ("ReadActiveDelay","ReadObservedDetonationCenter","ReadPendingDetonation"):
            with self.subTest(method=method):
                signature=re.search(r"\bfunction\s+\w+\s+"+method+r"\s*\([^)]*\)",source)
                self.assertIsNotNone(signature)
                body=function_body(source,method)
                self.assertNotRegex(signature.group(0)+body,r"(?i)\bstate\b")
        body=function_body(source,"ReadObservedDetonationCenter")
        self.assertRegex(body,r"\blocal\s+vector\s+SavedPosition\s*;")
        gate=body.index("TargetLocations.Length != 1")
        reject=body.index("return false;",gate)
        copy=body.index("SavedPosition = EffectState.ApplyEffectParameters.AbilityInputContext.TargetLocations[0];")
        convert=body.index("SavedCenter = World.GetTileCoordinatesFromPosition(SavedPosition);")
        self.assertLess(gate,reject)
        self.assertLess(reject,copy)
        self.assertLess(copy,convert)
        self.assertEqual(1,body.count("GetTileCoordinatesFromPosition("))
        self.assertNotRegex(body,r"GetTileCoordinatesFromPosition\s*\([^;]*\[\s*\d+\s*\]")

    def test_missing_or_multiple_location_never_reaches_native_conversion(self):
        """Actual center helper exits before reading a missing/ambiguous array element."""
        for locations,tiles in (([],[self.center]),([self.location,self.location],[self.center]),
                                ([self.location],[]),([self.location],[self.center,self.center])):
            with self.subTest(locations=len(locations),tiles=len(tiles)):
                self.context.TargetLocations=UCArray(locations)
                self.stage2.ValidActivationTiles=UCArray(tiles)
                out=Tile(7,8,9)
                self.assertFalse(self.helpers["ReadObservedDetonationCenter"](
                    self.world,1,self.effect,self.stage2,out))
                self.assertEqual(Tile(7,8,9),out)
                self.world.GetTileCoordinatesFromPosition.assert_not_called()
                self.visibility.CanSquadSeeLocation.assert_not_called()

    def test_exact_native_mechanism_and_dynamic_radius(self):
        """Every new helper reads current linked mechanism, not unit/ability names."""
        self.assertIs(self.effect,self.helpers["ReadActiveDelay"](self.history,self.source))
        self.assertIs(self.mark,self.helpers["ReadDelayMark"](self.first,self.delay,1))
        self.assertIs(self.radius,self.helpers["ReadDetonationRadius"](self.second,"RenamedEvent"))
        self.assertTrue(self.helpers["HasNativeDetonationListener"](self.stage2,"RenamedEvent"))
        out_tile=Tile()
        self.assertTrue(self.helpers["ReadObservedDetonationCenter"](self.world,1,self.effect,self.stage2,out_tile))
        self.assertEqual(Tile(10,20,3),out_tile)
        ok,out=self.read()
        self.assertTrue(ok)
        self.assertEqual((21,101,202,Tile(10,20,3),6.0,-1),
            (out.SourceID,out.EffectID,out.Stage2ID,out.Center,out.NominalRadiusMeters,out.GeometryStatus))
        self.radius.fTargetRadius=9.25
        self.radius.fTargetCoveragePercentage=0.5
        ok,out=self.read(out)
        self.assertTrue(ok)
        self.assertEqual((9.25,0.5,-1),(out.NominalRadiusMeters,out.CoveragePercentage,out.GeometryStatus))
        # Stage-one radius 99 is never used. Stage-two name was arbitrary.
        self.assertEqual(99.0,self.first.AbilityMultiTargetStyle.fTargetRadius)
        self.world.GetTileCoordinatesFromPosition.assert_called_with(self.location)
        self.visibility.CanSquadSeeLocation.assert_called_with(1,self.center)
        self.source.FindAbility.assert_called_with("RenamedSecondStage")
        self.events.IsRegistered.assert_called_with(self.stage2,"RenamedEvent","OnStateSubmitted",self.valid_listener)
        self.assertIn("|detonation_z=3|detonation_nominal_radius_m=9.25",
                      self.helpers["DescribePendingDetonation"](1,self.source))
        self.assert_no_future_reads()

    def assert_no_future_reads(self):
        """No native activation/readiness, target projection or invented tile geometry."""
        for call in (self.stage1.CanActivateAbility,self.stage2.CanActivateAbility,
                     self.source.NumActionPoints,self.source.GetItemInSlot,
                     self.radius.GetTargetRadius,self.radius.GetValidTilesForLocation,
                     self.radius.GetMultiTargetsForLocation,
                     self.stage2.GatherAdditionalAbilityTargetsForLocation):
            call.assert_not_called()

    def test_cleared_expired_marker_only_and_duplicate_links(self):
        """Current effect is essential; a retained native center after expiry is not evidence."""
        for case in ("removed","expired","cleared","missing","stale_id","missing_applied",
                     "duplicate_applied","duplicate_affected","too_many_affected","too_many_applied",
                     "unresolved","derived","wrong_source","wrong_target"):
            with self.subTest(case=case):
                self.setUp()
                ok,out=self.read()
                self.assertTrue(ok)
                self.stage2.GetMyTemplate.reset_mock()
                if case=="removed": self.effect.bRemoved=True
                elif case=="expired": self.effect.iTurnsRemaining=0
                elif case=="cleared": self.source.AffectedByEffects.clear(); self.source.AppliedEffects.clear()
                elif case=="missing": del self.objects[101]
                elif case=="stale_id": self.effect.ObjectID=999
                elif case=="missing_applied": self.source.AppliedEffects.clear()
                elif case=="duplicate_applied": self.source.AppliedEffects.append(ref(101))
                elif case=="duplicate_affected": self.source.AffectedByEffects.append(ref(101))
                elif case=="too_many_affected": self.source.AffectedByEffects[:]=[ref(101)]*65
                elif case=="too_many_applied": self.source.AppliedEffects[:]=[ref(101)]*65
                elif case=="unresolved": self.effect.GetX2Effect.return_value=None
                elif case=="derived": self.delay.Class="DerivedDelay"; self.delay.IsA=lambda _:True
                elif case=="wrong_source": self.effect.ApplyEffectParameters.SourceStateObjectRef=ref(99)
                elif case=="wrong_target": self.effect.ApplyEffectParameters.TargetStateObjectRef=ref(99)
                self.assert_unknown(out)
                self.assertEqual([self.center],self.stage2.ValidActivationTiles)
                self.stage2.GetMyTemplate.assert_not_called()
                self.assertEqual("|pending_detonation=unknown",
                    self.helpers["DescribePendingDetonation"](1,self.source))
                self.assert_no_future_reads()

    def test_mismatched_application_and_ability_links(self):
        """The saved committed input and both actual owned ability identities must agree."""
        for case in ("unowned_first","first_owner","first_ref","first_missing","first_removed",
                     "input_ability","input_source","input_name","effect_name","effect_lookup",
                     "effect_index","second_missing","second_ref","second_removed","second_owner",
                     "unowned_second","second_name","too_many_abilities"):
            with self.subTest(case=case):
                self.setUp()
                if case=="unowned_first": self.source.Abilities[:]=[ref(202)]
                elif case=="first_owner": self.stage1.OwnerStateObject=ref(99)
                elif case=="first_ref": self.stage1.ObjectID=999
                elif case=="first_missing": del self.objects[201]
                elif case=="first_removed": self.stage1.bRemoved=True
                elif case=="input_ability": self.context.AbilityRef=ref(202)
                elif case=="input_source": self.context.SourceObject=ref(99)
                elif case=="input_name": self.context.AbilityTemplateName="Different"
                elif case=="effect_name": self.effect.ApplyEffectParameters.EffectRef.SourceTemplateName="Other"
                elif case=="effect_lookup": self.effect.ApplyEffectParameters.EffectRef.LookupType="TargetEffects"
                elif case=="effect_index": self.effect.ApplyEffectParameters.EffectRef.TemplateEffectLookupArrayIndex=0
                elif case=="second_missing": del self.objects[202]
                elif case=="second_ref": self.stage2.ObjectID=999
                elif case=="second_removed": self.stage2.bRemoved=True
                elif case=="second_owner": self.stage2.OwnerStateObject=ref(99)
                elif case=="unowned_second": self.source.Abilities[:]=[ref(201)]
                elif case=="second_name": self.second.DataName="Different"
                elif case=="too_many_abilities": self.source.Abilities[:]=[ref(201)]*129
                self.assert_unknown()
                self.assert_no_future_reads()

    def test_first_stage_mechanism_rejects_lookalikes(self):
        """Reject ambiguous declarations rather than infer a field from a disarm."""
        for case in ("no_trigger","callback","duration","infinite","watch_rule",
                     "source_death","target_death","other_player_tick","cursor","radius",
                     "duplicate_mark","duplicate_delay","mark_shape","different_mark",
                     "no_additional","no_disable","wrong_disable","duplicate_disable",
                     "too_many_effects","too_many_links"):
            with self.subTest(case=case):
                self.setUp()
                if case=="no_trigger": self.delay.TriggerEventName=""
                elif case=="callback": self.delay.EffectRemovedFn=None
                elif case=="duration": self.delay.iNumTurns=2
                elif case=="infinite": self.delay.bInfiniteDuration=True
                elif case=="watch_rule": self.delay.WatchRule="Action"
                elif case=="source_death": self.delay.bRemoveWhenSourceDies=True
                elif case=="target_death": self.delay.bRemoveWhenTargetDies=True
                elif case=="other_player_tick": self.delay.bIgnorePlayerCheckOnTick=True
                elif case=="cursor": self.first.AbilityTargetStyle.Class="Other"
                elif case=="radius": self.first.AbilityMultiTargetStyle.Class="Other"
                elif case=="duplicate_mark": self.first.AbilityShooterEffects.append(self.mark)
                elif case=="duplicate_delay": self.first.AbilityShooterEffects.append(self.delay)
                elif case=="mark_shape": self.mark.OnlyUseTargetLocation=False
                elif case=="different_mark": self.mark.AbilityToMark="Other"
                elif case=="no_additional": self.first.AdditionalAbilities.clear()
                elif case=="no_disable": self.first.AbilityMultiTargetEffects.clear()
                elif case=="wrong_disable": self.first.AbilityMultiTargetEffects[0].Class="Other"
                elif case=="duplicate_disable": self.first.AbilityMultiTargetEffects.append(self.first.AbilityMultiTargetEffects[0])
                elif case=="too_many_effects": self.first.AbilityShooterEffects[:]=[self.mark]*33
                elif case=="too_many_links": self.first.AdditionalAbilities[:]=["Other"]*33
                self.assertIsNone(self.helpers["ReadDelayMark"](self.first,self.delay,1))
                self.assert_unknown()

    def test_second_stage_listener_and_radius_contract(self):
        """No unsupported geometry, custom target resolver or event callback is accepted."""
        for case in ("cursor","aim","radius_class","extra_trigger","wrong_trigger","event",
                     "deferral","filter","source_override","callback","zero_radius","nan_radius","bad_coverage",
                     "huge_radius","weapon_radius","weapon_cover","blocking_cover","weapon_origin",
                     "bonus_radius","primary_multi","exclude_self","allow_dead",
                     "extra_damage","custom_damage","no_damage","not_hit","armor",
                     "condition","friendly","hostile","alive","dead","nonunits","grenade"):
            with self.subTest(case=case):
                self.setUp()
                if case=="cursor": self.second.AbilityTargetStyle.Class="Other"
                elif case=="aim": self.second.AbilityToHitCalc.Class="Other"
                elif case=="radius_class": self.radius.Class="X2AbilityMultiTarget_Cylinder"
                elif case=="extra_trigger": self.second.AbilityTriggers.append(self.listener)
                elif case=="wrong_trigger": self.listener.Class="Other"
                elif case=="event": self.listener.ListenerData.EventID="Other"
                elif case=="deferral": self.listener.ListenerData.Deferral="Immediate"
                elif case=="filter": self.listener.ListenerData.Filter="None"
                elif case=="source_override": self.listener.ListenerData.OverrideListenerSource=object()
                elif case=="callback": self.listener.ListenerData.EventFn=None
                elif case=="zero_radius": self.radius.fTargetRadius=0
                elif case=="nan_radius": self.radius.fTargetRadius=float("nan")
                elif case=="bad_coverage": self.radius.fTargetCoveragePercentage=float("nan")
                elif case=="huge_radius": self.radius.fTargetRadius=1001
                elif case=="weapon_radius": self.radius.bUseWeaponRadius=True
                elif case=="weapon_cover": self.radius.bUseWeaponBlockingCoverFlag=True
                elif case=="blocking_cover": self.radius.bIgnoreBlockingCover=False
                elif case=="weapon_origin": self.radius.bUseSourceWeaponLocation=True
                elif case=="bonus_radius": self.radius.AbilityBonusRadii.append(object())
                elif case=="primary_multi": self.radius.bAddPrimaryTargetAsMultiTarget=True
                elif case=="exclude_self": self.radius.bExcludeSelfAsTargetIfWithinRadius=True
                elif case=="allow_dead": self.radius.bAllowDeadMultiTargetUnits=True
                elif case=="extra_damage": self.second.AbilityMultiTargetEffects.append(self.damage)
                elif case=="custom_damage": self.damage.Class="Other"
                elif case=="no_damage": self.damage.bAppliesDamage=False
                elif case=="not_hit": self.damage.bApplyOnHit=False
                elif case=="armor": self.damage.bIgnoreArmor=False
                elif case=="condition": self.living.Class="Other"
                elif case=="friendly": self.living.ExcludeFriendlyToSource=True
                elif case=="hostile": self.living.ExcludeHostileToSource=True
                elif case=="alive": self.living.ExcludeAlive=True
                elif case=="dead": self.living.ExcludeDead=False
                elif case=="nonunits": self.living.FailOnNonUnits=False
                elif case=="grenade": self.second.bUseThrownGrenadeEffects=True
                self.assertIsNone(self.helpers["ReadDetonationRadius"](self.second,self.delay.TriggerEventName))
                self.assert_unknown()
                self.assert_no_future_reads()

    def test_actual_registered_listener_not_declaration_alone(self):
        """Actual native registration of the stock location listener is required."""
        check=self.helpers["HasNativeDetonationListener"]
        self.assertFalse(check(None,"RenamedEvent"))
        self.assertFalse(check(self.stage2,""))
        self.events.IsRegistered.assert_not_called()
        self.assertTrue(check(self.stage2,"RenamedEvent"))
        self.listener.ListenerData.EventFn=object()
        self.assertFalse(check(self.stage2,"RenamedEvent"))
        self.assert_unknown()
        self.listener.ListenerData.EventFn=self.valid_listener
        self.events.IsRegistered.return_value=False
        self.events.IsRegistered.side_effect=None
        self.assert_unknown()
        self.assert_no_future_reads()

    def test_center_height_visibility_and_epoch(self):
        """Same XY/different Z must fail; no radius-based guess of floor membership."""
        for case in ("z","x","y","no_mark","multiple_marks","no_location","multiple_locations",
                     "outside","hidden_center","history_changed","hidden_source","stale_source","foreign_player"):
            with self.subTest(case=case):
                self.setUp()
                if case=="z": self.stage2.ValidActivationTiles[0]=Tile(10,20,4)
                elif case=="x": self.stage2.ValidActivationTiles[0]=Tile(11,20,3)
                elif case=="y": self.stage2.ValidActivationTiles[0]=Tile(10,21,3)
                elif case=="no_mark": self.stage2.ValidActivationTiles.clear()
                elif case=="multiple_marks": self.stage2.ValidActivationTiles.append(Tile(10,20,4))
                elif case=="no_location": self.context.TargetLocations.clear()
                elif case=="multiple_locations": self.context.TargetLocations.append(self.location)
                elif case=="outside": self.world.IsTileOutOfRange.return_value=True
                elif case=="hidden_center": self.visibility.CanSquadSeeLocation.return_value=False
                elif case=="history_changed": self.history.GetCurrentHistoryIndex.side_effect=[42,43]
                elif case=="hidden_source": self.visibility.CanSquadSeeTarget.return_value=False
                elif case=="stale_source": self.objects[21]=UnitFixture(21,"Other",2,"Alien")
                elif case=="foreign_player": self.rules.GetLocalClientPlayerObjectID.return_value=2
                self.assert_unknown()
                if case in ("hidden_source","foreign_player"):
                    self.history.GetGameStateForObjectID.assert_not_called()
                    self.source.GetAssociatedPlayerID.assert_not_called()
                    self.stage1.GetMyTemplate.assert_not_called()
                if case in ("z","x","y","no_mark","multiple_marks","no_location","multiple_locations"):
                    self.visibility.CanSquadSeeLocation.assert_not_called()
                self.assert_no_future_reads()

    def record_unit(self,emit,units):
        """Actual RecordUnit snapshot/dedup/emit path; no additional record type."""
        body=function_body(RECORDER.read_text(encoding="utf-8-sig"),"RecordUnit")
        body=re.sub(r"(Fields\s*=\s*)([^;]*\$[^;]*);",
                    lambda m:m[1]+uc_concat(m[2])+";",body)
        body=re.sub(r"Fields\s*\$=\s*([^;]*);",
                    lambda m:"Fields = Fields + "+uc_concat(m[1])+";",body)
        env=dict(self.env,Emit=emit,Units=units,UnitIndex=lambda _:0,RecordAvailability=forbidden,
                 RecordStatChange=lambda *_:None,RecordActiveEffects=lambda *_:None,RecordItemDetails=lambda *_:None,
                 Join=lambda *xs:"".join(map(str,xs)),eStat_HP="eStat_HP",eStat_ShieldHP="eStat_ShieldHP")
        return compile_fragment("RecordUnit","UnitState,bFriendly,bForce,DelayedFieldDiagnostic=''",body,env)

    def visible_observe(self,record_unit,describe,own_probes=(),limit_reported=False):
        """Execute the actual existing visible-unit loop, including its new fixed read cap."""
        body=function_body(RECORDER.read_text(encoding="utf-8-sig"),"Observe")
        start=body.index("DelayedPreviewQueries = 2;")
        end=body.index("for (Index = 0; Index < PreviousVisibleIDs.Length",start)
        body=body[start:end].replace("DelayedPreviewQueries = 2;", "DelayedPreviewQueries[0] = 2;")
        body=body.replace("new(self) class'APX_HazardKnowledge'", "MakeWitness()")
        body=re.sub(r'Emit\("psi_bomb_mark",\s*([^;]+)\);',
                    lambda match: 'Emit("psi_bomb_mark", ' + uc_concat(match[1]) + ');', body)
        return compile_fragment("VisibleObserve","VisibleEnemies",
            "DelayedSourcesRead = 0; DelayedPreviewQueries = [0]; VisibleIDs = UCArray(); PsiBombWitness = none;"+body,
            dict(self.env,OwnerPlayerID=1,PreviousVisibleIDs=UCArray([21]),
                 Hazard=NS(DescribePendingDetonation=describe),RecordUnit=record_unit,
                 DetonationProbeUnits=UCArray(own_probes),bLimitReported=limit_reported,
                 MakeWitness=lambda: NS(AddRecordedDetonation=lambda *_: ""),
                 RecordVisibleEnemyScoreRule=lambda *_:None,RecordEnemyKnowledge=lambda *_:None))

    def test_e2e_active_center_expiry_and_existing_recorder_cap(self):
        """Ordinary observed unit path exports active then Unknown, not a stale zone."""
        _,logs,recorder=no_plan.NoPlanMoveScanTests().recorder(2)
        self.offer_preview(self.center, Tile(10,20,4))
        inside=UnitFixture(23,"Soldier",1,"XCom")
        outside=UnitFixture(24,"Soldier",1,"XCom")
        inside.TileLocation=Tile(10,20,4)
        outside.TileLocation=Tile(10,20,2)
        self.objects.update({23:inside,24:outside})
        units=UCArray([NS(Snapshot="",ItemReadings=UCArray())])
        observe=self.visible_observe(self.record_unit(recorder["Emit"],units),
                                      self.helpers["DescribePendingDetonation"],[ref(23),ref(24),ref(21)])
        observe(UCArray([ref(21)]))
        self.assertEqual(1,len(logs))
        self.assertIn("|event=unit|",logs[0])
        self.assertIn("|pending_detonation=active_center|detonation_geometry=unknown",logs[0])
        self.assertIn("|detonation_effect=101|detonation_stage2=202|detonation_x=10|detonation_y=20|detonation_z=3",logs[0])
        self.assertIn("|detonation_preview=native_tiles_estimate|detonation_preview_tiles=2"
                      "|detonation_preview_min_z=3|detonation_preview_max_z=4", logs[0])
        self.assertIn("|detonation_preview_own=23:10:20:4:1,24:10:20:2:0", logs[0])
        self.assertNotIn(",21:", logs[0])
        observe(UCArray([ref(21)]))
        self.assertEqual(1,len(logs))  # unchanged native snapshot is still deduplicated
        self.source.AffectedByEffects.clear()
        self.source.AppliedEffects.clear()
        observe(UCArray([ref(21)]))
        self.assertEqual(2,len(logs))
        self.assertIn("|pending_detonation=unknown",logs[1])
        self.assertNotIn("detonation_nominal_radius_m",logs[1])
        self.assertEqual([self.center],self.stage2.ValidActivationTiles)
        self.source.AffectedByEffects.append(ref(101))
        self.source.AppliedEffects.append(ref(101))
        observe(UCArray([ref(21)]))
        self.assertEqual(3,len(logs))
        self.assertIn("|event=limit|",logs[-1])
        self.assertEqual(3,self.radius.GetValidTilesForLocation.call_count)
        self.stage2.CanActivateAbility.assert_not_called()
        self.stage2.GatherAdditionalAbilityTargetsForLocation.assert_not_called()

    def test_visible_source_budget(self):
        """The existing loop observes at most 32 sources; no hidden source is added."""
        refs=UCArray()
        for oid in range(1000,1033):
            self.objects[oid]=UnitFixture(oid,"Other",2,"Alien")
            refs.append(ref(oid))
        record,describe=Mock(),Mock(return_value="|pending_detonation=unknown")
        self.visible_observe(record,describe)(refs)
        self.assertEqual(32,describe.call_count)
        self.assertEqual(33,record.call_count)
        self.assertEqual("|pending_detonation=unknown_budget",record.call_args.args[-1])
        self.assertEqual([r.ObjectID for r in refs[:32]],[call.args[1].ObjectID for call in describe.call_args_list])

    def test_native_preview_budget_is_shared_by_the_recorder(self):
        """One observation spends at most two native outline calls, and none after the record limit."""
        self.offer_preview(self.center)
        record=Mock()
        describe=self.helpers["DescribePendingDetonation"]
        refs=UCArray([ref(21)] * 3)
        self.visible_observe(record,describe)(refs)
        self.assertEqual(2,self.radius.GetValidTilesForLocation.call_count)
        self.assertIn("detonation_preview=native_tiles_estimate", record.call_args_list[1].args[-1])
        self.assertIn("detonation_preview=unknown", record.call_args_list[2].args[-1])
        self.visible_observe(record,describe,limit_reported=True)(refs)
        self.assertEqual(3, record.call_count)
        self.assertEqual(2,self.radius.GetValidTilesForLocation.call_count)

    def test_no_tactical_consumer_or_native_damage_geometry_claim(self):
        """Only the native outline read uses a geometry query in this source."""
        reader=function_body(self.source_text,"ReadPendingDetonation")
        self.assertNotRegex(reader,r"ActivateAbility|GetAmmo|Cooldown|GetAllPathableTiles|BuildPath")
        self.assertEqual(1,self.source_text.count(".GetValidTilesForLocation("))
        self.assertNotRegex(self.source_text,r"\.GatherAdditionalAbilityTargetsForLocation\(|\.GetMultiTargetsForLocation\(")
        self.assertIn("Field.GeometryStatus = -1;",reader)
        self.assertIn("DescribePendingDetonation",function_body(RECORDER.read_text(encoding="utf-8-sig"),"Observe"))
        for name in ("HasBlockingHazard","NeedsPoisonEscape","CanCrossStartingPoisonTile"):
            self.assertNotIn("PendingDetonation",function_body(self.source_text,name))

    def test_preview_center_parameter_compiler_form_and_height_range(self):
        """Use a distinct parameter and keep the range from the full native outline."""
        body = function_body(self.source_text, "ValidateDetonationPreview")
        self.assertNotRegex(body, r"\bCenter\s*\.")
        validate = self.helpers["ValidateDetonationPreview"]
        lower = Tile(self.center.X, self.center.Y, self.center.Z - 1)
        upper = Tile(self.center.X, self.center.Y, self.center.Z + 2)
        self.assertEqual((True, lower.Z, upper.Z),
                         validate(self.world, self.center, UCArray([upper, self.center, lower])))
        self.assertFalse(validate(self.world, self.center, UCArray([upper, lower]))[0])

    def test_native_preview_center_border_and_height(self):
        """Use the listener's snapped center and preserve full native tile identity."""
        edge = Tile(14,20,3)
        upper = Tile(10,20,4)
        self.offer_preview(self.center, edge, upper)
        budget = [1]
        ok, snapshot = self.read(budget=budget)
        self.assertTrue(ok)
        self.assertEqual([0], budget)
        self.assertEqual(-1, snapshot.GeometryStatus)
        use = self.helpers["ClassifyDetonationPreviewTile"]
        for present in (self.center, edge, upper):
            self.assertEqual(1, use(present, UCArray([snapshot]), True))
        for missing in (Tile(14,20,4), Tile(15,20,3), Tile(10,20,2)):
            self.assertEqual(0, use(missing, UCArray([snapshot]), True))
        self.world.GetPositionFromTileCoordinates.assert_called_once_with(self.center)
        location = self.world.GetPositionFromTileCoordinates.return_value
        self.assertNotEqual(self.location.Z, location.Z)
        self.radius.GetValidTilesForLocation.assert_called_once_with(self.stage2, location, snapshot.PreviewTiles)
        self.stage2.GatherAdditionalAbilityTargetsForLocation.assert_not_called()

    def test_overlap_unknown_coverage_and_excess_fields(self):
        """A known inside wins on overlaps; outside requires every relevant outline."""
        shared = Tile(12,20,3)
        self.offer_preview(self.center, shared)
        _, first = self.read(budget=[1])
        other = Tile(15,21,4)
        second = NS(**vars(first))
        second.Center = other
        second.EffectID = 303
        second.PreviewTiles = UCArray([shared, other])
        use = self.helpers["ClassifyDetonationPreviewTile"]
        outside = Tile(18,21,4)
        self.assertEqual(1, use(shared, UCArray([first,second]), True))
        self.assertEqual(1, use(other, UCArray([first,second]), False))
        self.assertEqual(0, use(outside, UCArray([first,second]), True))
        self.assertEqual(-1, use(outside, UCArray([first,field()]), True))
        self.assertEqual(-1, use(outside, UCArray([first,second]), False))
        self.assertEqual(-1, use(outside, UCArray([first,second,first,second,first]), True))
        self.assertEqual(-1, use(outside, UCArray(), True))

    def test_preview_budget_and_output_validation(self):
        """Fail closed on empty, oversized, off-map or missing-center outlines."""
        invalid = Tile(0,0,9)
        for list_, off_map in (([], False), ([Tile(10,20,2)], False),
                               ([self.center] * 2049, False), ([self.center,invalid], True)):
            with self.subTest(length=len(list_), off_map=off_map):
                self.world.IsTileOutOfRange.side_effect=lambda tile:off_map and tile == invalid
                self.offer_preview(*list_)
                budget = [1]
                ok, snapshot = self.read(budget=budget)
                self.assertTrue(ok)
                self.assertEqual([0], budget)
                self.assertEqual([], snapshot.PreviewTiles)
                self.assertEqual(-1, self.helpers["ClassifyDetonationPreviewTile"](
                    self.center, UCArray([snapshot]), True))
        self.radius.GetValidTilesForLocation.reset_mock()
        self.radius.fTargetRadius=12.01
        ok, snapshot = self.read(budget=[1])
        self.assertTrue(ok)
        self.assertEqual([], snapshot.PreviewTiles)
        self.radius.GetValidTilesForLocation.assert_not_called()
        self.radius.fTargetRadius=6.0
        self.read(budget=[0])
        self.radius.GetValidTilesForLocation.assert_not_called()

    def test_preview_expiry_and_same_index_replacement(self):
        """Reject a cached outline on expiry, rewind, or replacement of its committed frame."""
        self.offer_preview(self.center)
        _, snapshot = self.read(budget=[1])
        use = self.helpers["ClassifyDetonationPreviewTile"]
        self.frame = object()
        self.assertEqual(-1, use(self.center, UCArray([snapshot]), True))
        _, snapshot = self.read(budget=[1])
        self.effect.iTurnsRemaining=0
        self.history.GetCurrentHistoryIndex.return_value=43
        self.assertEqual(-1, use(self.center, UCArray([snapshot]), True))
        ok, snapshot = self.read(snapshot, budget=[1])
        self.assertFalse(ok)
        self.assertEqual([], snapshot.PreviewTiles)
        self.assertEqual([self.center], self.stage2.ValidActivationTiles)

    def test_native_query_must_finish_in_the_same_frame(self):
        """Drop even center evidence when the committed frame is replaced mid-query."""
        def transition(_ability,_position,tiles):
            """Insert the returned center while replacing the committed frame."""
            tiles.append(self.center)
            self.frame=object()
        self.radius.GetValidTilesForLocation.side_effect=transition
        ok, snapshot = self.read(budget=[1])
        self.assertFalse(ok)
        self.assertEqual(0, snapshot.EffectID)
        self.assertEqual([], snapshot.PreviewTiles)


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires installed WOTC SDK source")
class DetonationPreviewSDKTests(unittest.TestCase):
    """Audit the independent native methods and the listener's actual inputs."""

    def test_installed_preview_and_damage_use_separate_native_methods(self):
        """The marked tile conversion is shared, but the native membership APIs are distinct."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        radius = (sdk / "X2AbilityMultiTarget_Radius.uc").read_text(encoding="utf-8-sig")
        self.assertIn("native function GetMultiTargetsForLocation(", radius)
        self.assertIn("native function GetValidTilesForLocation(", radius)
        actor = (sdk / "XComGameState_Ability.uc").read_text(encoding="utf-8-sig")
        listener = function_body(actor,"AbilityTriggerEventListener_ValidAbilityLocation")
        self.assertIn("ValidTile = ValidActivationTiles[0];", listener)
        self.assertIn("World.GetPositionFromTileCoordinates(ValidTile)", listener)
        self.assertIn("GatherAdditionalAbilityTargetsForLocation(ValidActiviationLocation, Targets)", listener)
        gather = function_body(actor,"GatherAdditionalAbilityTargetsForLocation")
        self.assertIn(".GetMultiTargetsForLocation(self, vLocation, Target)", gather)
        self.assertIn(".CheckMultiTargetConditions(", gather)
        self.assertNotIn("GetValidTilesForLocation(", gather)


if __name__=="__main__":
    unittest.main()
