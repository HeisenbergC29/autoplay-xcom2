"""Run the stock Pinions witness and recorder pipeline with native history doubles."""

from copy import copy
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray, UnitFixture
from test_pending_detonation import Tile, forbidden, native, ref
from test_recorder_terminal_limit_v52 import uc_concat
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import function_body

SOURCE = (CLASSES / "APX_PinionsKnowledge.uc").read_text(encoding="utf-8-sig")
RECORDER = (CLASSES / "APX_MissionRecorder.uc").read_text(encoding="utf-8-sig")


def blank_field():
    """Use UC zero-valued struct defaults for a fresh observation."""
    return NS(SourceID=0, Stage2ID=0, CastHistory=0, ExpectedCount=0, ResultHistory=0,
              DelayID=0, MarkerID=0, WorldFXID=0, Stage2Name="", bDelayRemoved=False,
              NominalDamage=0.0, bPlanningComplete=False,
              bMarkerRemoved=False, bWorldFXRemoved=False, Impacts=UCArray(), LastReport="")


def new_impact():
    """Use UC zero-valued preview fields on a new observed center."""
    return NS(PreviewTiles=UCArray(), bPreviewCurrent=False, Tile=Tile(), Position=Tile(), Slot=0)


def reset_field(field):
    """Implement assignment of an empty UC struct to the caller's out value."""
    field.__dict__.update(blank_field().__dict__)


class PinionsFixture:
    """Create the actual stage templates and move history independently of visibility."""

    def __init__(self):
        """Wire the stock shape with three active effects and two 3D impacts."""
        self.marker_name = "BlazingPinionsStage1Effect"
        self.source = UnitFixture(21, "Archon", 2, "Alien")
        self.source.Abilities = UCArray([ref(201), ref(202)])
        self.source.FindAbility = Mock(side_effect=lambda name: ref({
            "BlazingPinionsStage1": 201, "BlazingPinionsStage2": 202}.get(name, 0)))
        self.source.NumActionPoints = forbidden
        self.source.GetItemInSlot = forbidden
        self.source.AffectedByEffects = UCArray([ref(101), ref(102), ref(103)])
        self.source.AppliedEffects = UCArray(self.source.AffectedByEffects)
        self.trigger_fn = object()
        self.delay = native("X2Effect_DelayedAbilityActivation", "X2Effect_Persistent",
            bInfiniteDuration=False, iNumTurns=1, bIgnorePlayerCheckOnTick=False,
            WatchRule="PlayerTurnBegin", TriggerEventName="PinionsFire", EffectRemovedFn=object(),
            bRemoveWhenSourceDies=False, bRemoveWhenTargetDies=False)
        self.marker = native("X2Effect_Persistent", EffectName=self.marker_name, bInfiniteDuration=True)
        self.fx = native("X2Effect_ApplyBlazingPinionsTargetToWorld", "X2Effect_Persistent",
                         EffectName="ApplyBlazingPinionsTargetToWorld")
        self.first = NS(DataName="BlazingPinionsStage1", TargetingMethod="X2TargetingMethod_BlazingPinions",
                        AbilityMultiTargetStyle=native("X2AbilityMultiTarget_BlazingPinions", NumTargetsRequired=4),
                        AbilityShooterEffects=UCArray([self.delay, self.marker, self.fx]),
                        TwoTurnAttackAbility="BlazingPinionsStage2")
        self.listener = native("X2AbilityTrigger_EventListener", ListenerData=NS(
            EventID=self.delay.TriggerEventName, Deferral="OnSubmitted", Filter="Unit",
            OverrideListenerSource=None, EventFn=self.trigger_fn))
        self.cleanup = native("X2Effect_RemoveEffects", EffectNamesToRemove=UCArray([self.marker_name, self.fx.EffectName]))
        self.radius = native("X2AbilityMultiTarget_Radius", fTargetRadius=3.75,
            bUseWeaponRadius=False, bUseWeaponBlockingCoverFlag=False, bUseSourceWeaponLocation=False,
            AbilityBonusRadii=UCArray(), GetValidTilesForLocation=Mock(
                side_effect=lambda _ability, position, tiles:tiles.AddItem(position)))
        self.weapon = native("X2WeaponTemplate", DataName="Archon_Blazing_Pinions_WPN",
                             BaseDamage=NS(Damage=5, PlusOne=50))
        self.second = NS(AbilityMultiTargetStyle=self.radius,
                         AbilityTriggers=UCArray([self.listener]), AbilityShooterEffects=UCArray([self.cleanup]),
                         AbilityMultiTargetEffects=UCArray([native("X2Effect_ApplyWeaponDamage",
                             bApplyWorldEffectsForEachTargetLocation=True)]))
        self.stage1 = NS(ObjectID=201, bRemoved=False, OwnerStateObject=ref(21), GetMyTemplate=lambda: self.first)
        self.stage2 = NS(ObjectID=202, bRemoved=False, OwnerStateObject=ref(21), GetMyTemplate=lambda: self.second,
                         GetMyTemplateName=lambda: self.first.TwoTurnAttackAbility, CanActivateAbility=forbidden,
                         GetSourceWeapon=lambda:NS(GetMyTemplate=lambda:self.weapon))
        self.positions = UCArray([Tile(77, 88, 9), Tile(12, 21, 2), Tile(12, 21, 4)])
        self.stage1_context = self.context(201, self.positions)
        self.cast_frame = NS(HistoryIndex=40, GetContext=lambda: self.stage1_context)
        self.instances = {101 + slot: NS(ObjectID=101 + slot, bRemoved=False, iTurnsRemaining=1,
            GetX2Effect=lambda effect=effect: effect, GetParentGameState=lambda: self.cast_frame,
            ApplyEffectParameters=NS(AbilityStateObjectRef=ref(201), SourceStateObjectRef=ref(21),
                 TargetStateObjectRef=ref(21), EffectRef=NS(LookupType="ShooterEffects",
                    SourceTemplateName=self.first.DataName, TemplateEffectLookupArrayIndex=slot),
                 AbilityInputContext=NS(TargetLocations=UCArray(self.positions))))
            for slot, effect in enumerate(self.first.AbilityShooterEffects)}
        self.objects = dict(self.instances)
        self.objects.update({21:self.source, 201:self.stage1, 202:self.stage2})
        self.frames = {40:self.cast_frame}
        self.index = 40
        self.prior_objects = {}
        self.history = NS(GetGameStateForObjectID=Mock(side_effect=self.read_object),
                          GetGameStateFromHistory=lambda i:self.frames.get(i), GetCurrentHistoryIndex=lambda:self.index)
        self.visible = True
        self.hidden_tiles = []
        self.visibility = NS(CanSquadSeeTarget=Mock(side_effect=lambda *_:self.visible),
                             CanSquadSeeLocation=Mock(side_effect=lambda _, tile:tile not in self.hidden_tiles))
        self.world = NS(IsTileOutOfRange=lambda _:False, GetTileCoordinatesFromPosition=Mock(side_effect=copy))
        self.state = NS(Fields=UCArray(), WitnessFrame=None, WitnessHistory=None, WitnessWorld=None,
                        bRosterComplete=False, bPlanningUnresolved=False)
        self.events = NS(IsRegistered=Mock(side_effect=lambda ability,event,deferral,callback:
            ability is self.stage2 and event == self.listener.ListenerData.EventID
            and deferral == self.listener.ListenerData.Deferral and callback is self.listener.ListenerData.EventFn))
        self.env = dict(XCOMHISTORY=self.history, XWORLD=self.world, XEVENTMGR=self.events,
            TACTICALRULES=NS(GetLocalClientPlayerObjectID=lambda:1), Memory=self.state, Min=min, Max=max, Clamp=lambda n, lo, hi:min(hi,max(lo,n)),
            INDEX_NONE=-1, TELT_AbilityShooterEffects="ShooterEffects", eTeam_XCom="XCom",
            eReturnType_Reference="Reference",
            eFilter_Unit="Unit", ELD_OnStateSubmitted="OnSubmitted", eGameRule_PlayerTurnBegin="PlayerTurnBegin",
            eInterruptionStatus_Interrupt="Interrupt", NativePinionsListener=self.trigger_fn,
            NativeMarker=self.marker_name, NativeVisibility=self.visibility, NewField=blank_field, ResetField=reset_field,
            NewImpact=new_impact, Copy=copy, Join=lambda *parts:"".join(map(str, parts)),
            XComGameState_Unit=lambda obj:obj if isinstance(obj,UnitFixture) else None,
            XComGameState_Ability=lambda obj:obj if hasattr(obj,"OwnerStateObject") else None,
            XComGameState_Effect=lambda obj:obj if hasattr(obj,"GetX2Effect") else None,
            XComGameStateContext_Ability=lambda obj:obj if hasattr(obj,"InputContext") else None,
            XComGameStateContext_EffectRemoved=lambda obj:obj if hasattr(obj,"RemovedEffects") else None)
        for cls in ("X2AbilityTrigger_EventListener", "X2Effect_RemoveEffects", "X2Effect_ApplyWeaponDamage",
                    "X2AbilityMultiTarget_BlazingPinions", "X2Effect_DelayedAbilityActivation",
                    "X2Effect_Persistent", "X2Effect_ApplyBlazingPinionsTargetToWorld", "X2AbilityMultiTarget_Radius", "X2WeaponTemplate"):
            self.env[cls] = lambda obj, kind=cls: obj if obj is not None and obj.IsA(kind) else None
        self.helpers = {}
        for name, args in (
                ("HasPinionsListener", "Stage2,Delay,MarkerName,WorldFXName"),
                ("ReadPinionsEffects", "Source,Stage1,CastEffects"),
                ("ReadPublicImpacts", "PlayerID,Marker,WorldFX,MaxImpacts,HistoryIndex,Field"),
                ("ReadVisibleCast", "PlayerID,Source,HistoryIndex,Field"),
                ("IsWitnessEpochCurrent", ""),
                ("IsPinionsResult", "Context,Field"),
                ("MarkerPrecedesResult", "Field,ResultIndex"),
                ("ObserveFrame", "Frame"),
                ("IsWitnessedRemoval", "EffectID,bRemovalRecorded"),
                ("ReadWitnessPhase", "Field,bPending,bHistoryDrained"),
                ("DescribeField", "PlayerID,Field,bSourceVisible,bPending,bHistoryDrained"),
                ("MergeImpacts", "Fresh,Prior"),
                ("CaptureVisibleCasts", "PlayerID,HistoryIndex,VisibleEnemies,ActiveMarkers"),
                ("ReadPinionsNominalDamage", "Stage2"),
                ("ReadPinionsRadius", "Stage2"),
                ("RefreshPinionsImpact", "PlayerID,Stage2,Radius,Impact,RemainingQueries"),
                ("RefreshPlanningField", "PlayerID,bPending,Field,RemainingQueries"),
                ("CountPinionsOutlines", "Tile,Field"),
                ("Observe", "PlayerID,DrainedThrough,VisibleEnemies,Reports,bForPlanning=False"),
                ("ReadPlanningExposure", "Tile"),
                ("PreparePlanningEstimate", "PlayerID,VisibleEnemies")):
            self.helpers[name] = self.bind(name, args)

    def read_object(self, oid, _kind=None, index=None):
        """Use a per-frame override when a known object was removed before a result."""
        return self.prior_objects.get((index, oid), self.objects.get(oid))

    def context(self, ability, positions, mode="None"):
        """Build a committed input context; the tests control interruptions separately."""
        return NS(InterruptionStatus=mode, InputContext=NS(SourceObject=ref(21), AbilityRef=ref(ability),
                  AbilityTemplateName=f"BlazingPinionsStage{ability - 200}", TargetLocations=UCArray(positions)))

    def frame(self, index, context=None):
        """Commit a frame in this mission with independently supplied native result."""
        self.index = max(self.index, index)
        self.frames[index] = NS(HistoryIndex=index, GetContext=lambda:context)
        return self.frames[index]

    def bind(self, name, args):
        """Adapt UC class literals, value-copy, iteration and out syntax only."""
        body = function_body(SOURCE, name)
        body = body.replace("class'XComGameState_Ability'.static.AbilityTriggerEventListener_BlazingPinions", "NativePinionsListener")
        body = body.replace("class'X2Ability_Archon'.default.BlazingPinionsStage1EffectName", "NativeMarker")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.", "NativeVisibility.")
        body = re.sub(r"class'([^']+)'", r"'\1'", body)
        for field in ("WitnessFrame", "WitnessHistory", "WitnessWorld", "Fields", "bRosterComplete", "bPlanningUnresolved"):
            body = re.sub(r"\b" + field + r"\b", "Memory." + field, body)
        body = body.replace("local PinionsImpact Impact;", "Impact = NewImpact();")
        body = body.replace("Field = Empty;", "ResetField(Field);")
        body = body.replace("CastEffects.Length = 3;", "CastEffects[:] = [none] * 3;")
        body = body.replace("Field.Impacts.AddItem(Impact);", "Field.Impacts.AddItem(Copy(Impact));")
        body = body.replace("for (Slot = 1; Slot < Count; ++Slot)", "for Slot in range(1, Count)")
        body = body.replace("for (Index = 0; Index < Memory.Fields.Length; ++Index)", "for Index in range(Memory.Fields.Length)")
        body = body.replace("for (Index = Memory.Fields.Length - 1; Index >= 0; --Index)", "for Index in range(Memory.Fields.Length - 1, -1, -1)")
        if name == "CaptureVisibleCasts":
            body = body.replace("for (Index = 0; Index < Min(128, VisibleEnemies.Length); ++Index)",
                                "for Index in range(Min(128, VisibleEnemies.Length))")
            body = body.replace("SourceID = VisibleEnemies[Index].ObjectID;",
                                "SourceID = VisibleEnemies[Index].ObjectID; Fresh = NewField();")
        if name == "Observe":
            body = body.replace("Memory.Fields.Remove(Index, 1);", "del Memory.Fields[Index];")
            body = body.replace("Report = DescribeField", "Report, Phase = DescribeField")
            body = body.replace("bPending, DrainedThrough == HistoryIndex, Phase)", "bPending, DrainedThrough == HistoryIndex)")
            body = body.replace("RemainingQueries = 8;", "RemainingQueries = [8];")
        if name == "RefreshPinionsImpact":
            body = "bHasCenter = false;" + body.replace("RemainingQueries <= 0", "RemainingQueries[0] <= 0")
            body = body.replace("--RemainingQueries;", "RemainingQueries[0] -= 1;")
            body = body.replace("BoundsMin = Center;", "BoundsMin = Copy(Center);")
            body = body.replace("BoundsMax = Center;", "BoundsMax = Copy(Center);")
        if name == "RefreshPlanningField":
            body = "Radius = Stage2 = none;" + body
            body = body.replace("for (Index = 0; Index < Field.Impacts.Length; ++Index)",
                                "for Index in range(Field.Impacts.Length)")
        if name == "CountPinionsOutlines":
            body = "Hits = 0;" + body
        if name == "ReadPlanningExposure":
            body = body.replace("return;", "return (Damage, Centers, Casts, Coverage);")
            body += "return (Damage, Centers, Casts, Coverage);"
        if name == "PreparePlanningEstimate":
            body = body.replace("for (Index = Max(Memory.WitnessFrame.HistoryIndex + 1, Current - 63); Index <= Current; ++Index)",
                                "for Index in range(Max(Memory.WitnessFrame.HistoryIndex + 1, Current - 63), Current + 1)")
        if name == "DescribeField":
            body = "Centers = Positions = Slots = Visibility = '';" + body.replace('";"', 'chr(59)')
            body = re.sub(r"(\w+)\s*\$=\s*([^;]+);",
                          lambda match: match[1]+" = "+match[1]+" + "+uc_concat(match[2])+";", body)
            body = re.sub(r"return ([^;]+);", r"Detail = \1; return (Detail, Phase);", body)
        return compile_fragment(name, args, body, dict(self.env, **self.helpers))

    def observe(self, references=None, drained_through=None):
        """Run the normal public-roster observation and return emitted fields."""
        reports = UCArray()
        drained = self.index if drained_through is None else drained_through
        self.helpers["Observe"](1, drained, UCArray([ref(21)] if references is None else references), reports)
        return reports

    def plan_api(self):
        """Expose the same native-witness planning entry points the hazard view calls."""
        return NS(PreparePlanningEstimate=self.helpers["PreparePlanningEstimate"],
                  ReadPlanningExposure=self.helpers["ReadPlanningExposure"])

    def read(self):
        """Run exact installed-mechanism recognition with a fresh out value."""
        field = blank_field()
        return self.helpers["ReadVisibleCast"](1, self.source, self.index, field), field


class PinionsObservationTests(unittest.TestCase):
    """Pin the SDK mechanism, recorded centers and conservative lifecycle."""

    def test_listener_requires_exact_event_link_and_cleanup(self):
        """Matching names alone supply no evidence of an installed mechanism."""
        fixture = PinionsFixture()
        listen = fixture.helpers["HasPinionsListener"]
        args = (fixture.stage2, fixture.delay, fixture.marker_name, fixture.fx.EffectName)
        self.assertTrue(listen(*args))
        fixture.events.IsRegistered.return_value = False
        fixture.events.IsRegistered.side_effect = None
        self.assertFalse(listen(*args))
        fixture.events.IsRegistered.return_value = True
        fixture.cleanup.EffectNamesToRemove[1] = "Other"
        self.assertFalse(listen(*args))

    def test_effect_link_rejects_replaced_foreign_and_duplicate_witness(self):
        """The three recorded self-effects must be attached to this cast and owned source."""
        fixture = PinionsFixture()
        self.assertTrue(fixture.read()[0])
        fixture.instances[103].ApplyEffectParameters.TargetStateObjectRef = ref(999)
        self.assertFalse(fixture.read()[0])
        fixture.instances[103].ApplyEffectParameters.TargetStateObjectRef = ref(21)
        fixture.source.AffectedByEffects.AddItem(ref(103))
        self.assertFalse(fixture.read()[0])
        fixture.source.AffectedByEffects.pop()
        fixture.source.AppliedEffects.pop()
        self.assertFalse(fixture.read()[0])

    def test_one_and_many_centers_skip_flight_preserve_z(self):
        """Use actual stored positions with two different heights on the same XY."""
        fixture = PinionsFixture()
        ok, field = fixture.read()
        self.assertTrue(ok)
        self.assertEqual([(1, Tile(12, 21, 2)), (2, Tile(12, 21, 4))],
                         [(impact.Slot, impact.Tile) for impact in field.Impacts])
        self.assertEqual(2, fixture.world.GetTileCoordinatesFromPosition.call_count)
        fixture.stage1_context.InputContext.TargetLocations.pop()
        for effect in fixture.instances.values():
            effect.ApplyEffectParameters.AbilityInputContext.TargetLocations.pop()
        ok, field = fixture.read()
        self.assertTrue(ok)
        self.assertEqual(1, field.ExpectedCount)
        self.assertEqual(1, len(field.Impacts))

    def test_interrupted_or_mismatched_opening_is_rejected(self):
        """A proposed targeting context or conflicting world FX does not establish a mark."""
        fixture = PinionsFixture()
        fixture.stage1_context.InterruptionStatus = "Interrupt"
        self.assertFalse(fixture.read()[0])
        fixture.stage1_context.InterruptionStatus = "Resume"
        self.assertTrue(fixture.read()[0])
        fixture.instances[103].ApplyEffectParameters.AbilityInputContext.TargetLocations[2] = Tile(12,21,5)
        self.assertFalse(fixture.read()[0])

    def test_capture_is_bounded_and_deduplicates_visible_sources(self):
        """Duplicate visibility entries and a large roster do not repeat or extend native reads."""
        fixture = PinionsFixture()
        fixture.visibility.CanSquadSeeTarget.reset_mock()
        read = fixture.helpers["CaptureVisibleCasts"]
        read(1, 40, UCArray([ref(21)] * 100 + [ref(i) for i in range(1000, 1100)]), UCArray())
        self.assertEqual(1, len(fixture.state.Fields))
        fixture.visibility.CanSquadSeeTarget.assert_called_once_with(1, 21)
        self.assertNotIn(1028, [call.args[0] for call in fixture.history.GetGameStateForObjectID.call_args_list])
        fixture.state.Fields.clear()
        self.assertEqual([], fixture.observe([ref(i) for i in range(1000, 1032)] + [ref(21)]))

    def test_full_witness_table_still_refreshes_tracked_casts(self):
        """An untracked fifth cast cannot hide later tracked casts from revalidation."""
        fixture = PinionsFixture()
        for source_id in range(21, 26):
            fixture.objects[source_id] = UnitFixture(source_id, "Archon", 2, "Alien")
        for source_id in range(21, 25):
            field = blank_field()
            field.MarkerID = 1000 + source_id
            fixture.state.Fields.AddItem(field)

        def read_cast(_player, caster, _history, field):
            """Supply the confirmed current marker for each visible caster."""
            field.MarkerID = 1000 + caster.ObjectID
            return True

        fixture.helpers["ReadVisibleCast"] = read_cast
        capture = fixture.bind("CaptureVisibleCasts", "PlayerID,HistoryIndex,VisibleEnemies,ActiveMarkers")
        active = UCArray()
        capture(1, 40, UCArray(ref(source_id) for source_id in (25, 21, 22, 23, 24)), active)
        self.assertEqual([1021, 1022, 1023, 1024], list(active))
        self.assertEqual([1021, 1022, 1023, 1024], [field.MarkerID for field in fixture.state.Fields])
        self.assertFalse(fixture.state.bRosterComplete)

    def test_partial_visibility_merges_and_reports_only_witnessed_centers(self):
        """A previously hidden point becomes available when the squad sees it."""
        fixture = PinionsFixture()
        fixture.hidden_tiles = [fixture.positions[1]]
        initial = fixture.observe()[0]
        self.assertIn("|declared_centers=2|observed_centers=1|", initial)
        self.assertIn("|center_slots=2|center_tiles=12,21,4|", initial)
        self.assertNotIn("12,21,2", initial)
        self.assertEqual([], fixture.observe())
        fixture.hidden_tiles = [fixture.positions[2]]
        updated = fixture.observe()[0]
        self.assertIn("|declared_centers=2|observed_centers=2|", updated)
        self.assertIn("|center_slots=2,1|center_tiles=12,21,4;12,21,2|", updated)
        self.assertIn("|center_visible=False,True", updated)

    def test_death_and_disappearance_keep_witness_unknown(self):
        """Neither lost caster nor absent clock establishes that a mark was consumed."""
        fixture = PinionsFixture()
        self.assertIn("|phase=pending|", fixture.observe()[0])
        fixture.visible = False
        fixture.source.IsAlive = forbidden
        fixture.source.FindAbility = forbidden
        fixture.objects.pop(101)
        report = fixture.observe([])[0]
        self.assertIn("|phase=unknown|source=21|source_visible=False|", report)
        self.assertIn("|center_tiles=12,21,2;12,21,4|", report)
        self.assertEqual(1, len(fixture.state.Fields))
        self.assertEqual([], fixture.observe([]))

    def test_expiry_requires_explicit_removal_of_all_witnessed_effects(self):
        """Leaving a world mark with an expired clock stays unknown."""
        fixture = PinionsFixture()
        fixture.observe()
        fixture.instances[101].iTurnsRemaining = 0
        self.assertIn("|phase=unknown|", fixture.observe()[0])
        fixture.helpers["ObserveFrame"](fixture.frame(41, NS(RemovedEffects=UCArray([ref(101),ref(102)]))))
        self.assertEqual([], fixture.observe())
        for effect_id in (101,102,103):
            fixture.objects.pop(effect_id)
        removal = fixture.frame(42, NS(RemovedEffects=UCArray([ref(103)])))
        fixture.helpers["ObserveFrame"](removal)
        self.assertEqual([], fixture.observe(drained_through=41))
        self.assertIn("|phase=expired|", fixture.observe()[0])
        self.assertEqual([], fixture.state.Fields)

    def test_matching_result_after_lag_and_interrupted_result(self):
        """History drain can catch up after the latest observation passed the impact."""
        fixture = PinionsFixture()
        fixture.observe()
        fixture.frame(42)
        fixture.frame(44)
        fixture.observe()
        match = fixture.helpers["IsPinionsResult"]
        tracked = fixture.state.Fields[0]
        self.assertFalse(match(fixture.context(202,fixture.positions[1:],"Interrupt"), tracked))
        self.assertFalse(match(fixture.context(202,[fixture.positions[1], Tile(12,21,8)]), tracked))
        caught_up = fixture.frame(43, fixture.context(202,fixture.positions[1:],"Resume"))
        fixture.helpers["ObserveFrame"](caught_up)
        self.assertIn("|phase=resolved|", fixture.observe()[0])
        self.assertEqual([], fixture.state.Fields)

    def test_same_caster_later_result_cannot_consume_old_marks(self):
        """The active marker in the prior frame must be the one witnessed at cast time."""
        fixture = PinionsFixture()
        fixture.observe()
        fixture.frame(42)
        tracked = fixture.state.Fields[0]
        precedes = fixture.helpers["MarkerPrecedesResult"]
        self.assertTrue(precedes(tracked, 43))
        fixture.prior_objects[42, 102] = None
        self.assertFalse(precedes(tracked, 43))
        result = fixture.frame(43, fixture.context(202,fixture.positions[1:]))
        fixture.helpers["ObserveFrame"](result)
        self.assertEqual(0, tracked.ResultHistory)

    def test_stale_epoch_drops_coordinates(self):
        """Even a reused index needs the same frame identity to reuse witnesses."""
        fixture = PinionsFixture()
        fixture.observe()
        fixture.frame(40)
        self.assertFalse(fixture.helpers["IsWitnessEpochCurrent"]())
        self.assertEqual(["|mechanism=blazing_pinions_world_fx|phase=unknown|reason=epoch"], fixture.observe([]))
        self.assertEqual([], fixture.state.Fields)

    def test_normal_recorder_observation_through_native_result(self):
        """Carry a public mark through the actual recorder tail and frame hook."""
        fixture = PinionsFixture()
        records = []
        body = function_body(RECORDER, "RecordPinionsObservation")
        body = body.replace("new(self) class'APX_PinionsKnowledge'", "NewObserver()")
        body = body.replace("PinionsKnowledge", "Recorder.PinionsKnowledge")
        body = body.replace('Emit("pinions_field", "|history=" $ RecordedHistory.GetCurrentHistoryIndex() $ Report)',
                            'Emit("pinions_field", Join("|history=", RecordedHistory.GetCurrentHistoryIndex(), Report))')
        body = body.replace('foreach Reports(Report)\n        Emit("pinions_field", Join("|history=", RecordedHistory.GetCurrentHistoryIndex(), Report));',
                            'for Report in Reports { Emit("pinions_field", Join("|history=", RecordedHistory.GetCurrentHistoryIndex(), Report)); }')
        state = NS(PinionsKnowledge=None)
        env = dict(fixture.env, Recorder=state, NewObserver=lambda:NS(Observe=fixture.helpers["Observe"],
                    ObserveFrame=fixture.helpers["ObserveFrame"]), OwnerPlayerID=1, HistoryCursor=40, bLimitReported=False,
                    RecordedHistory=fixture.history, Emit=lambda event, data:records.append((event,data)))
        observe = compile_fragment("record_pinions", "VisibleEnemies", body, env)
        results = function_body(RECORDER, "RecordResults")
        start = results.index("if (!bLimitReported && PinionsKnowledge != none)")
        stop = results.index("BeforeHistoryIndex = ResultPreviousHistoryIndex", start)
        drain = compile_fragment("drain_pinions", "HistoryState", results[start:stop].replace("PinionsKnowledge", "Recorder.PinionsKnowledge"), env)
        normal = function_body(RECORDER, "Observe")
        begin = normal.rindex("RecordResults();")
        end = normal.index("RecordPatrolDrain();", begin)
        frames = []
        tail = compile_fragment("observe", "VisibleEnemies", normal[begin:end],
               dict(env, RecordResults=lambda:[drain(frame) for frame in frames], RecordPinionsObservation=observe))
        tail(UCArray([ref(21)]))
        self.assertIn(("pinions_field",), [record[:1] for record in records])
        self.assertIn("|phase=pending|", records[0][1])
        fixture.visible = False
        frames.append(fixture.frame(41, fixture.context(202,fixture.positions[1:])))
        tail(UCArray())
        self.assertIn("|phase=resolved|source=21|source_visible=False|", records[-1][1])
