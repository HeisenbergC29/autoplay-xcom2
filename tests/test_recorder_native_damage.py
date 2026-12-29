"""Native damage recording via production history drain with SDK test doubles."""

import os
import re
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import test_recorder_terminal_limit_v52 as recorder
from test_game_scoring import LOG
from test_live_unit_stats import UCArray, translate_body
from test_ui_gating import function_body


def ref(identity):
    """Model the public object ID part of a native state reference."""
    return NS(ObjectID=identity)


class NativeContext:
    """Distinct native context identity for each committed frame."""

    def __init__(self, kind, source=0, primary=0, extra=()):
        """Expose normal ability input only if the underlying context is an ability."""
        self.kind = kind
        self.Class = NS(Name=kind)
        self.InputContext = NS(SourceObject=ref(source), PrimaryTarget=ref(primary),
                               AbilityTemplateName="FrameAttack", AbilityRef=ref(42),
                               MultiTargets=UCArray(map(ref, extra)))
        self.ResultContext = NS(HitResult="eHit_Success", CalculatedHitChance=80,
                                MultiTargetHitResults=UCArray(["eHit_Success"] * len(extra)))
        self.InterruptionStatus = "eInterruptionStatus_None"
        self.AssociatedState = None


def unit(identity, owner=7, hp=6, shield=0, results=(), bleeding=False):
    """Expose the committed target stats and its carried native damage list."""
    stats = {"HP": hp, "ShieldHP": shield}
    return NS(ObjectID=identity, DamageResults=UCArray(results),
              LowestHP=hp, HighestHP=10, MissingHP=0, GetBaseStat=lambda stat: 10,
              GetAssociatedPlayerID=lambda: owner, GetCurrentStat=stats.__getitem__,
              IsMindControlled=lambda: False, bRemovedFromPlay=False,
              IsAlive=lambda: hp > 0, IsIncapacitated=lambda: False, IsBleedingOut=lambda: bleeding)


def hit(context, hp=0, shield=0, source=0, types=(), target=2):
    """Construct the native result independently of net target health in the frame."""
    return NS(Context=context, DamageAmount=hp, ShieldHP=shield, MitigationAmount=0, Shred=0,
              bImmuneToAllDamage=False, bFreeKill=False, DamageTypes=UCArray(types),
              SourceEffect=NS(SourceStateObjectRef=ref(source), TargetStateObjectRef=ref(target), AbilityStateObjectRef=ref(42),
                  ItemStateObjectRef=ref(43), AbilityInputContext=NS(AbilityTemplateName="PrivateAttack"),
                  EffectRef=NS(SourceTemplateName="PrivateEffect", LookupType="TELT_AbilityTargetEffects",
                               TemplateEffectLookupArrayIndex=0, ApplyOnTickIndex=1)))


def tick_fixture(context, damage, status_name="Poisoned", success="AA_Success"):
    """Model the effect's application record and native successful or rejected child tick."""
    from copy import deepcopy

    applied = deepcopy(damage.SourceEffect)
    applied.EffectRef.ApplyOnTickIndex = -1
    effect = NS(ApplyEffectParameters=applied, bRemoved=True, iTurnsRemaining=0, GetX2Effect=lambda: NS(
        EffectName=status_name, ApplyOnTick=UCArray([None, NS(bAppliesDamage=True)])))
    context.TickedEffect = ref(701)
    context.arrTickSuccess = UCArray(["AA_Success", success])
    context.AssociatedState = NS(GetGameStateForObjectID=lambda identity: effect if identity == 701 else None)
    return effect


def destructible(identity, name="TerrorBarCar", health=0):
    """Model a native destructible's historical state without consulting its visualizer."""
    return NS(ObjectID=identity, Health=health, ActorId=NS(ActorName=name, OuterName="Block", Location=(2, 1, 0)))


def explosion(identity, source, target=0, cause=0, damages_units=True, radial=True, affected=()):
    """Describe a native environmental event independently of the unit damage result."""
    return NS(ObjectID=identity, DamageSource=ref(source), DamageTarget=ref(target), DamageCause=ref(cause),
              DamageTypeTemplateName="Explosion", bDamagesUnits=damages_units, bRadialDamage=radial,
              IsAffectedDestructibleActor=lambda actor: actor in affected)


def while_condition(condition):
    """Run a translated UC while-loop with a fresh condition at each iteration."""
    while condition():
        yield None


class History:
    """Expose delta frames separately from history lookups of complete unit states."""

    def __init__(self):
        """Start the observer on the already-committed frame 10."""
        self.frames = {}
        self.current = 10
        self.visibility = {}
        self.object_viewers = {}
        self.object_visibility_reads = []
        self.visibility_reads = []
        self.transition_reads = []
        self.put(10, NativeContext("other"), (unit(2), unit(3)))

    def put(self, index, context, changed, events=(), objects=()):
        """Store only objects changed by this native frame."""
        frame = NS(HistoryIndex=index, ParentGameState=None, GetContext=lambda: context, ChangedUnits=list(changed),
                   EnvironmentEvents=list(events), OtherObjects=list(objects))
        previous = context.AssociatedState
        def delta_object(identity):
            """Query a changed object in the delta before consulting specialized context doubles."""
            for obj in frame.OtherObjects:
                if obj.ObjectID == identity:
                    return obj
            return previous.GetGameStateForObjectID(identity) if previous else None

        frame.GetGameStateForObjectID = delta_object
        context.AssociatedState = frame
        self.frames[index] = frame
        self.current = max(self.current, index)

    def GetCurrentHistoryIndex(self):
        """Return the committed head of the mocked native timeline."""
        return self.current

    def GetGameStateFromHistory(self, index):
        """Reject the unbounded sentinel and expose the requested frame only."""
        assert index >= 0
        self.transition_reads.append(index)
        return self.frames.get(index)

    def GetGameStateForObjectID(self, identity, return_type, index):
        """Resolve the latest revision of this object at or before the specific frame."""
        assert index >= 0 and return_type == "reference"
        for frame in sorted(self.frames, reverse=True):
            if frame <= index:
                changed = self.frames[frame]
                match = next((item for item in changed.ChangedUnits + changed.OtherObjects
                              if item.ObjectID == identity), None)
                if match is not None:
                    return match
        return None

    def visible_at(self, owner, index):
        """Record exactly which player's frame was used for redaction."""
        self.visibility_reads.append((owner, index))
        return UCArray(map(ref, self.visibility.get(index, ())))

    def viewers_at(self, identity, index):
        """Provide historical gameplay viewers of only the requested destructible."""
        self.object_visibility_reads.append((identity, index))
        return UCArray(map(ref, self.object_viewers.get((identity, index), ())))


def adapt_uc(body):
    """Translate strings, bounded loops, and the fixture's native out boundaries."""
    body = body.replace("local array<StateObjectReference> VisibleEnemies, BeforeActionEnemies;",
                        "local array<StateObjectReference> VisibleEnemies; local array<StateObjectReference> BeforeActionEnemies;")
    body = body.replace("foreach HistoryState.IterateByClassType(class'XComGameState_Unit', Target)",
                        "for Target in HistoryState.ChangedUnits")
    body = body.replace("foreach Damage.Context.AssociatedState.IterateByClassType(class'XComGameState_EnvironmentDamage', EventState)",
                        "for EventState in Damage.Context.AssociatedState.EnvironmentEvents")
    body = body.replace("foreach Parent.IterateByClassType(class'XComGameState_EnvironmentDamage', EventState)",
                        "for EventState in Parent.EnvironmentEvents")
    body = body.replace("for (Index = Blast.HistoryIndex - 1; Index >= Parent.HistoryIndex - 1; --Index)",
                        "for Index in range(Blast.HistoryIndex-1, Parent.HistoryIndex-2, -1)")
    body = body.replace("class'X2TacticalVisibilityHelpers'.static.GetVisibilityMgr()", 'VisibilityManager')
    body = body.replace("class'X2StatusEffects'.default.BurningName", '"Burning"')
    body = body.replace("class'APX_FullIntel'.default.EnableFullIntel", 'EnableFullIntel')
    body = body.replace("class'X2Effect_Regeneration'", '"X2Effect_Regeneration"')
    body = body.replace("class'X2StatusEffects'.default.AcidBurningName", '"Acid"')
    body = body.replace("if (++Visited > 256)", "Visited += 1; if (Visited > 256)")
    body = body.replace("if (++Visited > 64)", "Visited += 1; if (Visited > 64)")
    body = body.replace("while (First > Earliest && Target.DamageResults[First - 1].Context == FrameContext)",
                        "for _ in While(lambda: First > Earliest and Target.DamageResults[First - 1].Context == FrameContext)")
    body = body.replace("while (HistoryCursor < EndIndex && !bLimitReported)",
                        "for _ in While(lambda: HistoryCursor < EndIndex and not bLimitReported)")
    body = body.replace("for (Index = 0; Index < Min(Types.Length, 16); ++Index)",
                        "for Index in range(Min(Types.Length,16))")
    body = body.replace("for (FrameIndex = HistoryIndex; FrameIndex >= Max(RecordingStartHistory, HistoryIndex - 1); --FrameIndex)",
                        "for FrameIndex in range(HistoryIndex,Max(RecordingStartHistory,HistoryIndex-1)-1,-1)")
    body = body.replace("for (ViewerIndex = 0; ViewerIndex < Min(Viewers.Length, 64); ++ViewerIndex)",
                        "for ViewerIndex in range(Min(Viewers.Length,64))")
    body = body.replace("for (TargetIndex = 0; TargetIndex < Context.InputContext.MultiTargets.Length; ++TargetIndex)",
                        "for TargetIndex in range(Context.InputContext.MultiTargets.Length)")
    body = re.sub(r"(foreach Context.InputContext.MultiTargets\(TargetRef\))\s*(bOwnTarget = [^;]+;)",
                  r"\1 { \2 }", body)
    body = re.sub(r"for \(Index = First; Index < Target.DamageResults.Length && !bDamageLimitReached; \+\+Index\)\s*\{",
                  "for Index in range(First,Target.DamageResults.Length) { if (bDamageLimitReached) break;", body)
    body = body.replace("for (Index = ScanStart; Index <= Head.HistoryIndex && !bDamageLimitReached; ++Index)\n    {",
                        "for Index in range(ScanStart, Head.HistoryIndex + 1) { if (bDamageLimitReached) break;")
    body = re.sub(r'EmitDamage\("([^"]+)",\s*([\w.]+),\s*(.*?)\);',
                  lambda m: 'EmitDamage("' + m[1] + '",' + m[2] + ',' + recorder.uc_concat(m[3]) + ');', body, flags=re.S)
    body = re.sub(r"--(First|HistoryCursor|RemainingHits);", r"\1 -= 1;", body)
    body = body.replace('RecordNativeUnitDamage(Target, BeforeUnit, FrameContext, HistoryIndex,',
                        'RemainingHits = RecordNativeUnitDamage(Target, BeforeUnit, FrameContext, HistoryIndex,')
    body = re.sub(r"class'X2TacticalVisibilityHelpers'\.static\.GetAllVisibleEnemiesForPlayer\(\s*"
                  r"OwnerPlayerID, (\w+), ([\w.]+)\);", r"\1 = ReadVisibility(OwnerPlayerID, \2);", body)
    body = re.sub(r"VisibilityMgr.GetAllViewersOfTarget\(ObjectID, Viewers, class'XComGameState_Unit', FrameIndex,\s*"
                  r"class'X2TacticalVisibilityHelpers'.default.GameplayVisibleFilter\);",
                  "Viewers = VisibilityMgr.viewers_at(ObjectID, FrameIndex);", body)
    body = re.sub(r'(\b\w+)\s*\$=\s*([^;]+);',
                  lambda m: m[1] + " = " + recorder.uc_concat(m[1] + " $ " + m[2]) + ";", body)
    body = re.sub(r'(\b(?:HealthFields|GroupField|Group|SourceFields|AbilityIdentity|Detail|Prefix)\s*=(?!=)\s*)([^;{}]*\$[^;{}]*);',
                  lambda m: m[1] + recorder.uc_concat(m[2]) + ";", body)
    body = re.sub(r'return\s+([^;{}]*\$[^;{}]*);',
                  lambda m: "return " + recorder.uc_concat(m[1]) + ";", body)
    body = re.sub(r'Emit\("([^"]+)",\s*(.*?)\);',
                  lambda m: 'Emit("' + m[1] + '",' + recorder.uc_concat(m[2]) + ');', body, flags=re.S)
    return body


class NativeDamageRecorderTests(unittest.TestCase):
    """Run the actual recorder tail and preserve legacy ability results."""

    def setUp(self):
        """Bind recorder runtime globals and only the native fixture boundaries."""
        self.history = History()
        self.logs = []
        self.uc = recorder.compile_lifecycle(dict(
            bStarted=True, bFinished=False, bLimitReported=False, Sequence=0, MaxRecords=1000,
            SessionID="damage", Decision=1, Log=self.logs.append, Join=lambda *args: "".join(map(str, args)),
            HistoryCursor=10, LastNativeDamageHistory=10, RecordingStartHistory=10,
            RecordedStartStateIndex=2, RecordedHistory=self.history, XCOMHISTORY=self.history,
            RecordedStartFrame=None, bRecordingEpochInvalid=False,
            OwnerPlayerID=7, MaxHistoryFramesPerObserve=64, eReturnType_Reference="reference",
            # This harness has no AI data. Alert frames run in test_second_contact.
            RecordAlertFrame=lambda *_: None,
            RecordTerrainFrame=lambda *_: None, RecordImpactDelta=lambda *_: None,
            PinionsKnowledge=None, PsiBombWitness=None, eStat_HP="HP", eStat_ShieldHP="ShieldHP",
            eInterruptionStatus_Interrupt="eInterruptionStatus_Interrupt",
            Max=max, Min=min, While=while_condition, UCArray=UCArray, Clamp=lambda val, lo, hi: max(lo,min(hi,val)),
            XComGameState_Unit=lambda value: value if hasattr(value, "DamageResults") else None,
            XComGameState_Destructible=lambda value: value if hasattr(value, "ActorId") else None,
            Repl=lambda text, old, new: text.replace(old, new), VisibilityManager=self.history,
            Chr=chr, string=str, TurnAtHistory=lambda _: 4, ReadVisibility=self.history.visible_at,
            XComGameStateContext_Falling=lambda c: c if c.kind == "falling" else None,
            XComGameStateContext_Ability=lambda c: c if c.kind == "ability" else None,
            XComGameStateContext_AreaDamage=lambda c: c if c.kind == "area_damage" else None,
            XComGameStateContext_TickEffect=lambda c: c if c.kind == "effect_tick" else None,
            XComGameState_Effect=lambda value: value, PoisonStatusName="Poisoned",
            EnableFullIntel=True, eTeam_Alien="alien", eTeam_TheLost="lost",
            X2Effect_Regeneration=lambda value: value if hasattr(value, "HealAmount") else None,
            X2Effect_BleedingOut=lambda value: value if value.EffectName == "BleedingOut" else None,
            PatrolReactionFields=lambda *_: "", RecordScoreDeltas=lambda _: None,
            ReconciledHistory=0, ReconcileMissionDeltas=lambda _: False,
            HunkerResultFields=lambda *_: "",
        ))
        self.methods()

    def methods(self):
        """Layer the new actual recorder methods into the existing Emit fixture."""
        for name, args, setup in (
            ("Safe", "Value", ""),
            ("DamageGroupKey", "HistoryIndex,TargetID", ""),
            ("IsPublicDamageType", "DamageType", ""),
            ("NativeDamageTypes", "Types,bSourceDisclosed", 'Names = ""; bRedacted = false;'),
            ("MatchesTickDamage", "Hit,Applied,TargetID", ""),
            ("TickedDamageStatusFields", "Damage,TargetID,bSourceDisclosed", ""),
            ("TickedEffectInFrame", "TickContext", ""),
            ("EnemyHealthIncreased", "BeforeUnit,Target", ""),
            ("RecordOwnershipChange", "BeforeUnit,Target,HistoryIndex", ""),
            ("RecordEnemyRegeneration", "BeforeUnit,Target,TickContext,HistoryIndex", ""),
            ("RecordBleedoutDeath", "Target,BeforeUnit,TickContext,HistoryIndex", ""),
            ("EnvironmentReferenceStrength", "Damage,EventState,TargetID,bSingleHit", ""),
            ("ObservedEnvironmentObject", "ObjectID,HistoryIndex", ""),
            ("EnvironmentCauseFields", "CauseID,HistoryIndex,VisibleEnemies", ""),
            ("EnvironmentParent", "Blast", ""),
            ("DestroyedInParent", "Parent,ObjectState", ""),
            ("EarlierBlastObject", "Blast,ObjectID", ""),
            ("DestructionEvent", "Parent,ObjectState", "Visited = 0; Match = none;"),
            ("MatchesDestructionAction", "Context,TriggerEvent", ""),
            ("EnvironmentTriggerFields", "Blast,ObjectState,BlastEvent,VisibleEnemies", ""),
            ("EnvironmentMatchFields", "Blast,Match,MatchObject,Strength,VisibleEnemies", ""),
            ("RadialTraceFields", "Damage,Candidate,TraceCount,TargetID,HistoryIndex,bSingleHit", ""),
            ("UnresolvedEnvironmentFields", "Radial,CompatibleTargets,PotentialObjects,Conflicts", ""),
            ("EnvironmentDamageFields", "Damage,TargetID,HistoryIndex,bSingleHit,VisibleEnemies",
             "Visited = 0; Potential = 0; PotentialObjects = 0; BestStrength = 0; BestCount = 0; Match = none;"
             "Radial = 0; UnitEvents = 0; Conflicts = 0; TraceCount = 0; TraceEvent = none;"),
            ("PreviousVisibleActor", "Context,HistoryIndex,BeforeHistoryIndex,VisibleEnemies", ""),
            ("MatchesDamageAction", "Damage,TargetID", ""),
            ("EmitNativeDamage", "Damage,TargetID,HistoryIndex,ResultIndex,ContextKind,HealthFields,bSingleHit,VisibleEnemies,PreviousActorID",
             'SourceFields = ""; EnvironmentFields = ""; bSourceDisclosed = false; bDirectResult = false;'),
            ("NativeDamageSuffixStart", "Target,FrameContext,Limit", ""),
            ("RecordNativeUnitDamage", "Target,BeforeUnit,FrameContext,HistoryIndex,ContextKind,VisibleEnemies,PreviousActorID,RemainingHits",
             'HealthFields = "";'),
            ("RecordNativeDamageFrame", "HistoryState,BeforeHistoryIndex",
             "Visited = 0; PreviousActorID = 0; bSawVisibility = false; bCheckedBeforeFrame = false; bHasBeforeFrame = false;"),
            ("ResultPreviousHistoryIndex", "ResultHistoryIndex,StartStateIndex", ""),
            ("ResultInvolvesLocalUnit", "bOwnSourceAfter,bOwnSourceBefore,bOwnTargetEither", ""),
            ("IsOwnUnitAt", "ObjectID,HistoryIndex", ""),
            ("IsOwnUnitAcrossResult", "ObjectID,ResultHistoryIndex,BeforeHistoryIndex", ""),
            ("ObservedTargetHealthFields", "BeforeUnit,AfterUnit", ""),
            ("TargetHealthFields", "TargetID,HistoryIndex", 'GroupField = "";'),
            ("RecordReservedDamage", "Head,Budget", ""),
            ("RecordResults", "NotificationHead=None", ""),
        ):
            body = setup + function_body(recorder.SOURCE, name)
            if name == "RecordNativeUnitDamage":
                body += "return RemainingHits;"
            code = (f"def {name}({args}):\n    global HistoryCursor, LastNativeDamageHistory, LastPsiGap\n"
                    + translate_body(adapt_uc(body)))
            exec(compile(code, f"APX_MissionRecorder.uc:{name}", "exec"), self.uc)

    def drain(self):
        """Run production RecordResults and parse its published APXREC text."""
        self.uc["ConfirmedFrame"] = NS(HistoryIndex=self.history.current)
        self.uc["RecordResults"]()
        return [LOG.parse_record(row) for row in self.logs]

    def test_native_fall_after_late_start_is_emitted_once(self):
        """Ignore prior context entries and log the new native fall with net health."""
        before, fall = NativeContext("other"), NativeContext("falling")
        old, injury = hit(before, 2), hit(fall, 1)
        self.history.put(10, before, (unit(2, hp=5, results=[old]),))
        self.history.put(11, fall, (unit(2, hp=4, results=[old, injury]),))
        self.history.put(12, NativeContext("other"), (unit(2, hp=4, results=[old, injury]),))
        rows = self.drain()
        self.assertEqual(["damage_result"], [row["event"] for row in rows])
        self.assertEqual(("11:2:1", "falling", 1, 5, 4), tuple(rows[0][key] for key in
            ("damage_key","damage_context","native_hp_damage","target_hp_before","target_hp_after")))
        self.assertEqual("unattributed", rows[0]["source_scope"])
        self.assertNotIn("ability", rows[0])
        self.assertEqual(rows, self.drain())
        self.uc["HistoryCursor"] = 10
        self.assertEqual(rows, self.drain())
        self.assertEqual([(7, 11)], self.history.visibility_reads)

    def test_reset_and_multiple_results_keep_separate_amounts_and_keys(self):
        """Same-frame and reset entries retain individual native shield/HP values."""
        prior, frame, later = NativeContext("other"), NativeContext("ability", source=8, primary=2), NativeContext("other")
        self.history.put(10, prior, (unit(2, shield=4, results=[hit(prior, 1), hit(prior, 2)]),))
        first = hit(frame, shield=3)
        second = hit(frame, hp=2, shield=1)
        self.history.put(11, frame, (unit(2, hp=4, results=[first, second]),))
        self.history.put(12, later, (unit(2, hp=3, results=[hit(later, hp=1)]),))
        rows = self.drain()
        hits = [row for row in rows if row["event"] == "damage_result"]
        self.assertEqual(["11:2:0","11:2:1","12:2:0"], [row["damage_key"] for row in hits])
        self.assertEqual([(0,3),(2,1),(1,0)], [(r["native_hp_damage"],r["native_shield_absorbed"]) for r in hits])
        self.assertTrue(all("target_hp_before" not in row for row in hits[:2]))
        ability = next(row for row in rows if row["event"] == "result")
        self.assertEqual("11:2", ability["damage_group"])
        self.assertEqual(ability["damage_group"], hits[1]["damage_group"])

    def test_hidden_source_does_not_expose_metadata_but_keeps_public_damage_type(self):
        """Attribute from the actual damage result, with current-frame source visibility."""
        frame = NativeContext("ability", source=7, primary=2, extra=[3])
        self.history.put(11, frame, (unit(2, hp=5, results=[hit(frame, 1, source=90,
                          types=["Poison", "ViperCrush", "PrivateModType"])]),
                                    unit(3, owner=9, hp=5, results=[hit(frame, 1, source=7, types=["Fire"])]),
                                    unit(99, owner=8, hp=5, results=[hit(frame, 1, source=7)])))
        self.history.put(10, NativeContext("other"), (unit(2), unit(3), unit(7), unit(90, owner=8)))
        self.history.visibility[10] = [90]
        damage = [row for row in self.drain() if row["event"] == "damage_result"]
        self.assertEqual([2,3], [row["target"] for row in damage])
        hidden, friendly = damage
        self.assertEqual((0, "unseen_other", "Poison", True),
                         tuple(hidden[key] for key in ("source", "source_scope", "damage_types", "damage_types_redacted")))
        for key in ("ability", "ability_id", "item_id", "effect_template", "effect_lookup"):
            self.assertNotIn(key, hidden)
        self.assertEqual((7,"friendly","PrivateAttack","PrivateEffect",1), tuple(friendly[key] for key in
            ("source","source_scope","ability","effect_template","effect_tick_index")))
        second = next(row for row in self.drain() if row["event"] == "result_target")
        self.assertEqual(friendly["damage_group"], second["damage_group"])

    def test_visible_source_and_shield_only_survive_missing_before_frame(self):
        """Use an authoritative native amount without inventing net HP evidence."""
        frame = NativeContext("other")
        self.history.put(12, frame, (unit(2, hp=6, shield=1, results=[hit(frame, shield=2, source=90)]),))
        self.history.visibility[12] = [90]
        rows = self.drain()
        row = next(row for row in rows if row["event"] == "damage_result")
        self.assertEqual((90,"visible_enemy",0,2),
                         tuple(row[key] for key in ("source","source_scope","native_hp_damage","native_shield_absorbed")))
        self.assertNotIn("health_delta_scope", row)
        self.assertIn("patrol_history_gap", [row["event"] for row in rows])

    def test_native_immunity_result_is_kept_with_zero_hp_loss(self):
        """A committed zero-damage result can explain why HP was unchanged."""
        frame = NativeContext("other")
        immune = hit(frame, types=["Acid"])
        immune.bImmuneToAllDamage = True
        self.history.put(11, frame, (unit(2, results=[immune]),))
        row, = self.drain()
        self.assertEqual("damage_result", row["event"])
        self.assertTrue(row["immune"])
        self.assertEqual((0, 0, 6, 6), tuple(row[key] for key in
            ("native_hp_damage", "native_shield_absorbed", "target_hp_before", "target_hp_after")))

    def test_native_entry_and_record_caps_leave_explicit_gaps(self):
        """Bound each target and whole-frame work without reusing net health."""
        frame = NativeContext("other")
        targets = [unit(identity, results=[hit(frame, 1) for _ in range(65)]) for identity in (2,3,4)]
        self.history.put(11, frame, targets)
        rows = self.drain()
        native = [row for row in rows if row["event"] == "damage_result"]
        self.assertEqual(128, len(native))
        self.assertTrue(all("target_hp_before" not in row for row in native))
        self.assertEqual(["entry_budget","entry_budget","frame_entry_budget"],
                         [row["reason"] for row in rows if row["event"] == "damage_history_gap"])

        self.setUp()
        self.uc["Sequence"] = 98
        self.uc["MaxRecords"] = 100
        self.history.put(11, frame, targets[:1])
        ended = self.drain()
        self.assertEqual(["limit", "damage_result", "damage_history_gap"], [row["event"] for row in ended])
        self.assertEqual(10, self.uc["HistoryCursor"])
        self.assertEqual(ended, self.drain())

    def test_changed_unit_and_type_caps_report_incomplete_coverage(self):
        """A large delta or unusual metadata cannot expand the runtime budget."""
        frame = NativeContext("other")
        self.history.put(11, frame, [unit(identity) for identity in range(20, 277)])
        self.assertEqual("changed_unit_budget", self.drain()[-1]["reason"])
        types = self.uc["NativeDamageTypes"](UCArray(["Fire"] * 17), True)
        self.assertIn("|damage_types_truncated=True", types)
        self.assertEqual(16, types.count("Fire"))

    def test_active_poison_tick_uses_the_committed_effect_and_masks_hidden_caster(self):
        """A last tick from a poison status yields one public status and no private metadata."""
        frame = NativeContext("effect_tick")
        injury = hit(frame, 1, source=90, types=["Poison"])
        tick_fixture(frame, injury)
        self.history.visibility[10] = [90]
        self.history.put(11, frame, (unit(2, hp=5, results=[injury]),))
        row, = self.drain()
        self.assertEqual(("effect_tick", "Poisoned", 701, 0, "unseen_other"), tuple(row[key] for key in (
            "damage_context", "tick_status", "tick_effect_id", "source", "source_scope")))
        self.assertFalse({"ability", "effect_template", "effect_tick_index"} & row.keys())
        analysis = LOG.DAMAGE.summarize_damage([row], 0, False, ())
        self.assertEqual(["11:2:0"], [loss["damage_key"] for loss in analysis["periodic_damage"]])
        self.assertEqual([], analysis["resolved_target_losses"])

    def test_effect_link_proof_rejects_mismatched_application_and_child(self):
        """Check every parent signature part and reject missing or unsuccessful child evidence."""
        frame = NativeContext("effect_tick")
        injury = hit(frame, 1, source=90)
        effect = tick_fixture(frame, injury)
        matches = self.uc["MatchesTickDamage"]
        data = effect.ApplyEffectParameters
        self.assertTrue(matches(injury.SourceEffect, data, 2))
        self.assertFalse(matches(injury.SourceEffect, data, 3))
        fields = self.uc["TickedDamageStatusFields"]
        self.assertIn("tick_effect_id=701", fields(injury, 2, True))
        for field in ("TargetStateObjectRef", "SourceStateObjectRef", "AbilityStateObjectRef", "ItemStateObjectRef"):
            with self.subTest(field=field):
                original = getattr(data, field)
                setattr(data, field, ref(99))
                self.assertEqual("", fields(injury, 2, True))
                setattr(data, field, original)
        for field in ("SourceTemplateName", "LookupType", "TemplateEffectLookupArrayIndex"):
            with self.subTest(field=field):
                original = getattr(data.EffectRef, field)
                setattr(data.EffectRef, field, "different")
                self.assertEqual("", fields(injury, 2, True))
                setattr(data.EffectRef, field, original)
        for slot in (-1, 0, 2):
            with self.subTest(slot=slot):
                injury.SourceEffect.EffectRef.ApplyOnTickIndex = slot
                self.assertEqual("", fields(injury, 2, True))
        injury.SourceEffect.EffectRef.ApplyOnTickIndex = 1
        tick_fixture(frame, injury, success="AA_UnitIsImmune")
        self.assertEqual("", fields(injury, 2, True))
        frame.AssociatedState = None
        self.assertEqual("", fields(injury, 2, True))

    def test_custom_hidden_tick_status_keeps_the_native_damage(self):
        """Keep the loss while exposing custom status names only for a public caster."""
        frame = NativeContext("effect_tick")
        injury = hit(frame, 1, source=90)
        tick_fixture(frame, injury, status_name="CustomPrivateStatus")
        fields = self.uc["TickedDamageStatusFields"]
        self.assertEqual("", fields(injury, 2, False))
        self.assertIn("tick_status=CustomPrivateStatus", fields(injury, 2, True))
        self.history.put(11, frame, (unit(2, hp=5, results=[injury]),))
        row, = self.drain()
        self.assertNotIn("tick_effect_id", row)
        self.assertEqual(1, row["native_hp_damage"])

    def test_environment_damage_and_bleedout_run_through_the_mission_analyzer(self):
        """The primary attack, actual blast and later bleedout are distinct native frames."""
        setup = NativeContext("ability", source=7, primary=51)
        blast = NativeContext("area_damage")
        bleed = NativeContext("effect_tick")
        self.history.put(10, NativeContext("other"), (unit(2, hp=4), unit(7), unit(90, owner=8)),
                         objects=[destructible(51)])
        self.history.put(11, setup, (unit(2, hp=4),), events=[explosion(310, 7, target=51, damages_units=False)])
        injury = hit(blast, 3, source=311, types=["Explosion"])
        self.history.put(12, blast, (unit(2, hp=1, results=[injury], bleeding=True),),
                         events=[explosion(311, 51, target=2, cause=90)])
        self.history.visibility[11] = [90]
        self.history.object_viewers[51, 11] = [7]
        tick_fixture(bleed, hit(bleed), status_name="BleedingOut")
        self.history.put(13, bleed, (unit(2, hp=0, results=[injury]),))
        self.uc["Emit"]("start", "|history=10")
        rows = self.drain()
        wound, = [row for row in rows if row['event'] == 'damage_result']
        self.assertEqual(("12:2:0", "event_ref", 51, "unseen_other"), tuple(wound[key] for key in (
            "damage_key", "environment_link", "environment_object", "environment_cause_scope")))
        self.assertNotIn("environment_cause", wound)
        self.assertEqual([(51, 12), (51, 11)], self.history.object_visibility_reads)
        self.uc["Emit"]("end", "|history=13|outcome=win")
        report = LOG.analyze_logs([('Launch.log', '\n'.join(self.logs))])['sessions'][0]['unattributed_damage']
        damage, = report['environmental_damage']
        death, = report['bleedout_deaths']
        self.assertEqual((12, 3, "TerrorBarCar", ['masked_environment_initiator']),
                         (damage['history'], damage['hp_loss'], damage['environment_object_name'], damage['reasons']))
        self.assertEqual((13, 1, 0), (death['history'], death['hp_before'], death['hp_after']))
        self.assertFalse(report['resolved_target_losses'])

    def test_shooting_the_car_never_matches_the_soldier_and_hidden_objects_stay_hidden(self):
        """Require a unit-affecting blast rather than a terrain event in the same context."""
        frame = NativeContext("area_damage")
        damage = hit(frame, 2, source=51, types=["Explosion"])
        self.history.put(11, frame, (unit(2, hp=4, results=[damage]),), objects=[destructible(51)],
                         events=[explosion(301, 51, target=51), explosion(302, 51, target=2, damages_units=False)])
        fields = self.uc["EnvironmentDamageFields"]
        self.assertEqual("|environment_link=reference_mismatch", fields(damage, 2, 11, True, UCArray()))
        frame.AssociatedState.EnvironmentEvents = [explosion(303, 51)]
        row, = self.drain()
        self.assertEqual("hidden_object", row['environment_link'])
        self.assertFalse({'environment_object', 'environment_event', 'environment_object_name'} & row.keys())

    def test_overlapping_blasts_require_a_native_reference_and_keep_each_key(self):
        """Distinguish two exact sources while leaving an unlinked same-frame hit ambiguous."""
        frame = NativeContext("area_damage")
        hits = [hit(frame, 1, source=source, types=["Explosion"]) for source in (301, 52, 0)]
        self.history.put(11, frame, (unit(2, hp=3, results=hits),),
                         events=[explosion(301, 51, cause=7), explosion(302, 52, cause=90)],
                         objects=[destructible(51), destructible(52, "SecondCar")])
        self.history.visibility[11] = [90]
        for object_id in (51, 52):
            self.history.object_viewers[object_id, 11] = [2]
        rows = self.drain()
        self.assertEqual(["event_ref", "object_ref", "ambiguous"], [row['environment_link'] for row in rows])
        self.assertEqual(["11:2:0", "11:2:1", "11:2:2"], [row['damage_key'] for row in rows])
        self.assertEqual(90, rows[1]['environment_cause'])
        self.assertNotIn('environment_object', rows[2])

    def test_exact_environment_target_requires_one_compatible_native_loss(self):
        """A sole typed, targeted blast can bind an omitted source, while proximity cannot."""
        frame = NativeContext("area_damage")
        damage = hit(frame, 2, types=["Explosion"])
        targeted = explosion(301, 51, target=2)
        self.history.put(11, frame, (unit(2, hp=4, results=[damage]),), events=[targeted], objects=[destructible(51)])
        self.history.object_viewers[51, 11] = [2]
        fields = self.uc["EnvironmentDamageFields"]
        self.assertIn('target_ref', fields(damage, 2, 11, True, UCArray()))
        self.assertIn('candidate', fields(damage, 2, 11, False, UCArray()))
        self.assertEqual('|environment_link=unmatched', fields(damage, 2, 12, True, UCArray()))
        targeted.DamageTarget = ref(0)
        self.assertIn('candidate', fields(damage, 2, 11, True, UCArray()))
        frame.AssociatedState.EnvironmentEvents = [targeted] * 65
        self.assertIn('entry_budget', fields(damage, 2, 11, True, UCArray()))

    def test_bleedout_death_requires_expiry_in_an_adjacent_frame(self):
        """Missing history and unrelated removal cannot identify a terminal tick."""
        bleed = NativeContext("effect_tick")
        effect = tick_fixture(bleed, hit(bleed), status_name="BleedingOut")
        effect.iTurnsRemaining = 1
        before, dead = unit(2, hp=1, bleeding=True), unit(2, hp=0)
        self.history.put(12, bleed, (dead,))
        self.uc['RecordBleedoutDeath'](dead, before, bleed, 12)
        self.assertEqual([], self.logs)
        effect.iTurnsRemaining = 0
        self.assertEqual(['patrol_history_gap'], [row['event'] for row in self.drain()])


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativeDamageSDKTests(unittest.TestCase):
    """Validate how stock units stamp, retain and apply results."""

    def test_native_damage_context_shield_fields_and_fall(self):
        """Check SDK provenance for append, reset, shield and non-ability damage."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        source = (sdk / "XComGameState_Unit.uc").read_text(encoding="cp1252")
        damage = function_body(source, "TakeDamage")
        for native_field in ("DmgResult.Context = NewGameState.GetContext", "DamageResults.AddItem",
                             "DmgResult.ShieldHP = DamageAbsorbedByShield",
                             "DmgResult.DamageAmount = PostShield_DamageAmount"):
            self.assertIn(native_field, damage)
        self.assertLess(damage.index("DamageResults.AddItem"), damage.index("ModifyCurrentStat( eStat_HP"))
        self.assertIn("DamageResults.Length = 0;", source)
        falling = (sdk / "XComGameStateContext_Falling.uc").read_text(encoding="cp1252")
        self.assertIn("extends XComGameStateContext", falling)
        self.assertIn("TakeDamage(NewGameState, FallingDamage", falling)

    def test_stock_poison_is_a_tick_child_of_the_persistent_status(self):
        """Verify native application, successful child index and committed status references."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        context = (sdk / "XComGameStateContext_TickEffect.uc").read_text(encoding="cp1252")
        self.assertIn("container.TickedEffect = EffectState.GetReference()", context)
        self.assertIn("AssociatedState.GetGameStateForObjectID(TickedEffect.ObjectID)", context)
        persistent = (sdk / "X2Effect_Persistent.uc").read_text(encoding="cp1252")
        for token in ("TickData = ApplyEffectParameters", "TickData.EffectRef.ApplyOnTickIndex++",
                      "arrTickSuccess.AddItem( TickEffect.ApplyEffect(TickData, NewTargetState, NewGameState)"):
            self.assertIn(token, persistent)
        statuses = (sdk / "X2StatusEffects.uc").read_text(encoding="cp1252")
        poison = function_body(statuses, "CreatePoisonedStatusEffect")
        self.assertIn("ApplyOnTick.AddItem(DamageEffect)", poison)
        self.assertIn("POISONED_DAMAGE", poison)
        cloud = (sdk / "X2Effect_ApplyPoisonToWorld.uc").read_text(encoding="cp1252")
        self.assertIn("CreatePoisonedStatusEffect()", cloud)

    def test_sdk_environment_fields_and_bleedout_are_distinct(self):
        """Verify native field definitions and a bleedout death without a hit record."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        events = (sdk / "XComGameState_EnvironmentDamage.uc").read_text(encoding="cp1252")
        for field in ('DamageCause', 'DamageSource', 'DamageTarget', 'bDamagesUnits', 'bRadialDamage'):
            self.assertIn(field, events)
        terrain = (sdk / "XComGameState_Destructible.uc").read_text(encoding="cp1252")
        self.assertIn('DamageEvent.DamageTarget = GetReference', terrain)
        self.assertIn('DamageEvent.DamageSource = DamageEvent.DamageCause', terrain)
        radial = (sdk / "XComDestructibleActor_Action_RadialDamage.uc").read_text(encoding="cp1252")
        self.assertIn('native function NativePreActivateResponse', radial)
        statuses = (sdk / "X2StatusEffects.uc").read_text(encoding="cp1252")
        bleed = function_body(statuses, 'BleedingOutEffectRemoved')
        self.assertIn('UnitState.SetCurrentStat(eStat_HP, 0)', bleed)
        self.assertIn('UnitState.OnUnitBledOut', bleed)
        self.assertNotIn('TakeDamage', bleed)
