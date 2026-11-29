"""#152: execute the real read-only UC evidence reader on explicit native fixtures.

This tests native history correlation and production controller fragments,
not WOTC execution. No raw gameplay logs are included.
"""
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest

from test_live_unit_stats import UCArray, translate_body
from test_ui_gating import function_body
from uc_math import load_uc_function
import test_reload_reserve_v58 as reload_fixture
import test_routine_contact_budget_v55 as routes

ROOT = Path(__file__).resolve().parents[1]
CLASSES = ROOT / "AutoplayXCom2/Src/AutoplayXCom2/Classes"
SOURCE = CLASSES / "APX_RoutineOverwatchEvidence.uc"


def compile_reader(history):
    """Adapt only native casts, constants, UC zero defaults and fixed loops."""
    source = SOURCE.read_text(encoding="utf-8-sig")
    env = dict(UCArray=UCArray, XCOMHISTORY=history,
               eReturnType_Reference="reference", eTeam_XCom="XCom",
               eGameRule_PlayerTurnEnd="end", eGameRule_PlayerTurnBegin="begin",
               eInterruptionStatus_Interrupt="interrupt", INDEX_NONE=-1,
               Max=max, Min=min)
    for cls, kind in (("XComGameState_Unit", "unit"),
                      ("XComGameState_Player", "player"),
                      ("XComGameState_BattleData", "battle"),
                      ("XComGameStateContext_Ability", "ability"),
                      ("XComGameStateContext_TacticalGameRule", "rule")):
        env[cls] = lambda obj, kind=kind: obj if getattr(obj, "kind", None) == kind else None
    fields = ("WindowHistory WindowStart WindowBattle WindowPlayer WindowTurn LastHistory "
              "QuietStreak CompletedEvidence CompletedTurn CompletedOrders bWindowInvalid "
              "PendingSources PendingAbilities PendingHistories PendingNames").split()
    env.update({field: UCArray() if field.startswith("Pending") else 0 for field in fields})
    env["WindowHistory"] = None
    for name, params in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{",
                                   source, flags=re.S):
        body = function_body(source, name)
        for native, test in (
            ("class'X2CharacterTemplateManager'.default.OverwatchReserveActionPoint", "'rifle'"),
            ("class'X2CharacterTemplateManager'.default.PistolOverwatchReserveActionPoint", "'pistol'"),
            ("class'X2CharacterTemplateManager'.default.ReturnFireActionPoint", "'return'"),
            ("class'XComGameState_BattleData'", "'battle'"),
            ("for (Index = 0; Index < Sources.Length; ++Index)", "for Index in range(Sources.Length)"),
            ("for (Earlier = 0; Earlier < Index; ++Earlier)", "for Earlier in range(Index)"),
            ("for (Cursor = FirstHistory + 1; Cursor <= EndHistory; ++Cursor)", "for Cursor in range(FirstHistory + 1, EndHistory + 1)"),
            ("for (Index = 0; Index < States.Length; ++Index)", "for Index in range(States.Length)"),
            ("local bool bCompleted;", "bCompleted = false;"),
            ("local bool bOwnTurnEnded, bOwnNextTurn, bReaction;", "bOwnTurnEnded = false; bOwnNextTurn = false; bReaction = false;"),
            ("local int Family, BeforeReserve, AfterReserve, BeforeReturn, AfterReturn, ShotEvidence;",
             "BeforeReturn = 0; AfterReturn = 0;")):
            body = body.replace(native, test)
        args = ", ".join(part.strip().split()[-1] for part in params.split(",") if part.strip())
        code = f"def {name}({args}):\n    global " + ", ".join(fields) + "\n" + translate_body(body)
        exec(compile(code, f"{SOURCE.name}:{name}", "exec"), env)
    env["ResetTracking"]()
    return env


def unit(owner=1, **reserves):
    """Historical local or foreign unit with explicit native point counts."""
    return NS(kind="unit", GetAssociatedPlayerID=lambda: owner,
              GetTeam=lambda: "XCom" if owner == 1 else "Alien",
              NumReserveActionPoints=lambda point: reserves.get(point, 0))


def ability(source, ability_id, name, interruption="none"):
    """Committed context, independent of the accepted-order input arrays."""
    return NS(kind="ability", InterruptionStatus=interruption,
              InputContext=NS(SourceObject=NS(ObjectID=source),
                              AbilityRef=NS(ObjectID=ability_id), AbilityTemplateName=name))


def rule(kind, player=1):
    """Native player-turn boundary, not the UI clock or a skip request."""
    return NS(kind="rule", PlayerRef=NS(ObjectID=player), GameRuleType=kind)


class History:
    """Append-only native history fixture with exact snapshots and gap support."""

    def __init__(self, turn=1):
        """Start in the local player's unit-action phase."""
        self.start = 0
        self.battle = 42
        self.frames = []
        self.objects = []
        self.add(None, {1: NS(kind="player", PlayerTurnCount=turn),
                        10: unit(), 11: unit(), 12: unit()})

    def add(self, context, changed=None):
        """Commit a frame, carrying unchanged historical objects forward."""
        objects = self.objects[-1].copy() if self.objects else {}
        objects.update(changed or {})
        self.objects.append(objects)
        self.frames.append(NS(GetContext=lambda: context))
        return len(self.frames) - 1

    def GetCurrentHistoryIndex(self):
        """Return the committed head index."""
        return len(self.frames) - 1

    def FindStartStateIndex(self):
        """Return this mission's native start-state index."""
        return self.start

    def GetSingleGameStateObjectForClass(self, cls, _):
        """Only the current battle identity is supported."""
        return NS(kind="battle", ObjectID=self.battle) if cls == "battle" else None

    def GetGameStateFromHistory(self, index):
        """Return an exact frame or a missing-history sentinel."""
        return self.frames[index] if 0 <= index < len(self.frames) else None

    def GetGameStateForObjectID(self, object_id, _, index):
        """Return the exact historical snapshot for a requested own object."""
        return self.objects[index].get(object_id) if 0 <= index < len(self.objects) else None


class EvidenceTests(unittest.TestCase):
    """Cover every reader helper and its normal completed-window entry."""

    def setup_window(self, turn=1, arm_name="Overwatch", source=10, arm_id=100,
                     arm_committed=True, **reserves):
        """Freeze accepted order inputs and optionally commit the actual arm."""
        self.h = History(turn)
        self.f = compile_reader(self.h)
        self.turn = turn
        self.sources = UCArray([source])
        self.abilities = UCArray([arm_id])
        self.names = UCArray([arm_name])
        self.orders = UCArray([0])
        if arm_committed:
            self.h.add(ability(source, arm_id, arm_name),
                       {source: unit(**(reserves or {"rifle": 1}))})

    def finish(self, end=True, begin=True, delta=1):
        """Close the own turn using native rule frames (or explicit bad fixtures)."""
        if end:
            self.h.add(rule("end"))
        if begin:
            self.h.add(rule("begin"), {1: NS(kind="player", PlayerTurnCount=self.turn+delta)})

    def read(self):
        """Invoke the actual source's normal read-only window API."""
        return self.f["ReadCompletedWindow"](self.h, 0, 42, 1, self.turn,
                                             self.sources, self.abilities, self.names, self.orders)

    def test_stock_families_and_actual_spent_point(self):
        """Names select only supported families; reserve delta proves the reaction."""
        self.setup_window()
        for name in ("Overwatch", "LongWatch", "SniperRifleOverwatch"):
            self.assertEqual(self.f["ArmFamily"](name), 1)
        self.assertEqual(self.f["ArmFamily"]("PistolOverwatch"), 2)
        self.assertEqual(self.f["ArmFamily"]("Custom"), 0)
        self.assertEqual(self.f["ReactionFamily"]("LongWatchShot"), 1)
        self.assertEqual(self.f["ReactionFamily"]("OverwatchShot"), 1)
        self.assertEqual(self.f["ReactionFamily"]("PistolOverwatchShot"), 2)
        self.assertEqual(self.f["ReactionFamily"]("Custom"), 0)
        self.assertEqual(self.f["ClassifyShot"](1, 0, 1, 1), 1)
        self.assertEqual(self.f["ClassifyShot"](1, 1, 1, 0), 0)
        self.assertEqual(self.f["ClassifyShot"](1, 1, 0, 0), -1)

    def test_armed_no_shot_and_reaction_during_native_window(self):
        """An accepted and committed arm is not evidence that a shot fired."""
        self.setup_window()
        self.finish()
        self.assertEqual(self.read(), 0)
        self.setup_window(arm_name="LongWatch")
        self.h.add(rule("end"))
        self.h.add(ability(10, 200, "LongWatchShot"), {10: unit(rifle=0)})
        self.h.add(rule("begin"), {1: NS(kind="player", PlayerTurnCount=2)})
        self.assertEqual(self.read(), 1)

    def test_return_fire_unrelated_source_and_post_begin_shot(self):
        """Do not attribute another source, Return Fire or a later own turn."""
        self.setup_window(arm_name="PistolOverwatch", pistol=1, **{"return": 1})
        self.h.add(ability(10, 200, "PistolOverwatchShot"), {10: unit(pistol=1, **{"return": 0})})
        self.h.add(ability(11, 201, "OverwatchShot"), {11: unit(rifle=0)})
        self.finish()
        self.h.add(ability(10, 202, "PistolOverwatchShot"), {10: unit(pistol=0)})
        self.assertEqual(self.read(), 0)

    def test_rejected_uncommitted_wrong_identity_and_ambiguous_shot(self):
        """A missing arm, wrong ability ID or unproven native result is Unknown."""
        self.setup_window(arm_committed=False)
        self.finish()
        self.assertEqual(self.read(), -1)
        self.setup_window(arm_committed=False)
        self.h.add(ability(10, 999, "Overwatch"), {10: unit(rifle=1)})
        self.finish()
        self.assertEqual(self.read(), -1)
        self.setup_window()
        self.h.add(ability(10, 200, "OverwatchShot"), {10: unit(rifle=1)})
        self.finish()
        self.assertEqual(self.read(), -1)
        self.setup_window()
        self.h.add(ability(10, 200, "OverwatchShot", "interrupt"), {10: unit(rifle=0)})
        self.finish()
        self.assertEqual(self.read(), -1)

    def test_native_boundaries_gaps_epoch_and_owner(self):
        """Counter increments, foreign interrupts and missing frames alone are insufficient."""
        self.setup_window()
        self.assertEqual(self.read(), -1)
        self.finish(end=False)
        self.assertEqual(self.read(), -1)
        self.setup_window()
        self.h.add(rule("end", player=2))
        self.finish(end=False)
        self.assertEqual(self.read(), -1)
        self.setup_window()
        self.h.add(None)
        self.finish()
        self.h.frames[2] = None
        self.assertEqual(self.read(), -1)
        self.setup_window()
        self.finish()
        self.h.battle = 43
        self.assertEqual(self.read(), -1)
        self.h.battle = 42
        self.h.start = 1
        self.assertEqual(self.read(), -1)
        self.setup_window()
        self.h.objects[1][10] = unit(owner=2, rifle=1)
        self.finish()
        self.assertEqual(self.read(), -1)

    def test_multiple_orders_and_bounded_input(self):
        """Every accepted arm must be confirmed; one real reaction resets the squad streak."""
        self.setup_window()
        self.orders.AddItem(1)
        self.sources.AddItem(11)
        self.abilities.AddItem(101)
        self.names.AddItem("PistolOverwatch")
        self.h.add(ability(11, 101, "PistolOverwatch"), {11: unit(pistol=1)})
        self.h.add(ability(11, 201, "PistolOverwatchShot"), {11: unit(pistol=0)})
        self.finish()
        self.assertEqual(self.read(), 1)
        self.sources[1] = 10
        self.assertEqual(self.read(), -1)
        self.sources[1] = 11
        self.orders.pop()
        self.assertEqual(self.read(), -1)

    def test_four_turn_reader_to_streak_and_reset(self):
        """Three verified completed windows permit considering a fallback on the fourth."""
        streak = 0
        for turn, expected in ((1, 1), (2, 2), (3, 3), (4, 3)):
            self.setup_window(turn=turn)
            self.finish()
            streak = self.f["NextStreak"](streak, self.read(), True, True)
            self.assertEqual(streak, expected)
        for evidence, routine, consecutive in ((1, True, True), (-1, True, True),
                                                (0, False, True), (0, True, False)):
            self.assertEqual(self.f["NextStreak"](streak, evidence, routine, consecutive), 0)

    def test_lifecycle_once_per_new_turn_and_reset(self):
        """One persistent history; only complete accepted windows advance the streak."""
        self.setup_window(arm_committed=False)
        h,f=self.h,self.f
        self.assertFalse(f["AdvanceWindow"](h,1,1))
        self.assertTrue(f["IsTracking"]())
        for turn in range(1,5):
            before=h.GetCurrentHistoryIndex()
            h.add(ability(10,100,"Overwatch"),{10:unit(rifle=1)})
            f["NoteAccepted"](1,turn,10,100,"Overwatch",before)
            self.assertEqual([before],f["PendingHistories"])
            self.assertFalse(f["AdvanceWindow"](h,1,turn))
            h.add(rule("end"))
            h.add(rule("begin"),{1:NS(kind="player",PlayerTurnCount=turn+1),10:unit()})
            self.assertTrue(f["AdvanceWindow"](h,1,turn+1))
            self.assertEqual((0,turn,1,min(turn,3)),(f["Evidence"](),f["EvidenceTurn"](),
                                                   f["EvidenceOrders"](),f["Streak"]()))
            self.assertFalse(f["AdvanceWindow"](h,1,turn+1))
            self.assertEqual(min(turn,3),f["Streak"]())
        f["InvalidateTurn"]()
        self.assertEqual(0,f["Streak"]())
        self.assertFalse(f["IsTracking"]())
        f["NoteAccepted"](1,5,10,100,"Overwatch",h.GetCurrentHistoryIndex())
        self.assertEqual([],f["PendingSources"])
        h.add(rule("end"))
        h.add(rule("begin"),{1:NS(kind="player",PlayerTurnCount=6)})
        self.assertTrue(f["AdvanceWindow"](h,1,6))
        self.assertEqual(-1,f["Evidence"]())
        self.assertTrue(f["IsTracking"]())
        f["NoteAccepted"](1,6,10,100,"Overwatch",h.GetCurrentHistoryIndex())
        f["ResetTracking"]()
        self.assertFalse(f["IsTracking"]())
        self.assertEqual([],f["PendingSources"])
        self.assertEqual((-2,-1,0,0),(f["Evidence"](),f["EvidenceTurn"](),
                                       f["EvidenceOrders"](),f["Streak"]()))

    def test_lifecycle_unknown_duplicate_rewind_battle_and_gap(self):
        """Unsupported submissions and changed epochs cannot supply quiet evidence."""
        for case in ("duplicate","unsupported","rewind","battle","start","skipped","missing_begin"):
            with self.subTest(case=case):
                self.setup_window(arm_committed=False)
                h,f=self.h,self.f
                f["AdvanceWindow"](h,1,1)
                before=h.GetCurrentHistoryIndex()
                h.add(ability(10,100,"Overwatch"),{10:unit(rifle=1)})
                f["NoteAccepted"](1,1,10,100,"Overwatch",before)
                if case=="duplicate":
                    f["NoteAccepted"](1,1,10,100,"Overwatch",h.GetCurrentHistoryIndex())
                elif case=="unsupported":
                    f["NoteAccepted"](1,1,11,101,"Custom",h.GetCurrentHistoryIndex())
                elif case=="rewind":
                    h.frames.pop()
                    h.objects.pop()
                    self.assertFalse(f["AdvanceWindow"](h,1,1))
                    self.assertEqual([],f["PendingSources"])
                elif case=="battle":
                    h.battle+=1
                elif case=="start":
                    h.start=1
                if case in ("duplicate","unsupported"):
                    self.assertFalse(f["IsTracking"]())
                    self.assertEqual([],f["PendingSources"])
                h.add(rule("end"))
                next_turn=3 if case=="skipped" else 2
                h.add(None if case=="missing_begin" else rule("begin"),
                      {1:NS(kind="player",PlayerTurnCount=next_turn)})
                f["AdvanceWindow"](h,1,next_turn)
                self.assertEqual(0,f["Streak"]())
                self.assertNotEqual(0,f["Evidence"]())
                self.assertEqual([],f["PendingSources"])

    def test_verified_constructive_score_already_beats_idle_overwatch(self):
        """Establish the current ranking boundary before changing the controller."""
        ow = load_uc_function(CLASSES / "APX_CombatPlanner.uc", "ScoreOverwatchDefense")
        move = load_uc_function(CLASSES / "APX_MissionPlanner.uc", "ScoreOrdinaryRouteCandidate")
        penalty = load_uc_function(CLASSES / "APX_MissionPlanner.uc", "ApplyConstructiveSoftPenalty")
        idle = ow(False, False, 1.0, 0.0, 0, False)
        self.assertEqual(idle, 2.0)
        for gain in (0.0, 4.0, 60.0):
            self.assertGreater(move(gain, False), idle)
            self.assertGreater(penalty(move(gain, False), 100.0), idle)
        self.assertGreater(move(-100.0, True), idle)


def adapt_markers(body):
    """Translate the existing diagnostic concatenations, not their meaning."""
    def marker(match):
        """Keep every real marker field and UC concatenation operand."""
        parts=re.split(r"\s*([@$])\s*",match[2])
        result="str("+parts[0]+")"
        for op,part in zip(parts[1::2],parts[2::2]):
            result+=(' + " " + ' if op=="@" else " + ")+"str("+part+")"
        return 'MissionRecorder.Marker("'+match[1]+'", '+result+');'
    return re.sub(r'MissionRecorder.Marker\("([^"]+)",\s*(.*?)\);',marker,body,flags=re.S)


class ControllerWindowTests(unittest.TestCase):
    """Exercise real self scan, route gates, final choice and submission boundary."""

    def setUp(self):
        """Use one append-only native history and actual existing selection fixtures."""
        self.h=History()
        self.f=compile_reader(self.h)
        self.tracker=NS(**{name:self.f[name] for name in
            ("AdvanceWindow","NoteAccepted","InvalidateTurn","ResetTracking","Streak",
             "Evidence","EvidenceTurn","EvidenceOrders","IsTracking")})
        self.selection=reload_fixture.ReloadReserveTests()
        self.selection.setUp()
        self.selection.weapon(1).Ammo=6
        self.selection.weapon(2).Ammo=6
        self.source=(CLASSES/"APX_Controller.uc").read_text(encoding="utf-8-sig")
        self.decision=function_body(self.source,"MakeDecision")
        self.markers=[]
        self.recorder=NS(Marker=lambda kind,detail:self.markers.append((kind,detail)))
        self.events=[]
        self.diagnostics=UCArray()
        self.patrol=NS(HasActiveStaging=lambda:False,CanWaitForContact=lambda:False)
        self.turn=1
        self.h.add(None,{2:unit()})
        self.scope=load_uc_function(CLASSES/"APX_Controller.uc","IsRoutineOverwatchContext")

    def refresh(self):
        """Run the actual controller refresh hook with its persistent observer."""
        body=function_body(self.source,"RefreshRoutineOverwatch")
        body=body.replace("RoutineOverwatch = new(self) class'APX_RoutineOverwatchEvidence';",
                          "RoutineOverwatch = CreateTracker();")
        env=dict(RoutineOverwatch=self.tracker,CreateTracker=lambda:self.tracker,
                 XCOMHISTORY=self.h,MissionRecorder=self.recorder)
        routes.compile_fragment("RefreshRoutineOverwatch","PlayerID,Turn",
            "global RoutineOverwatch;"+adapt_markers(body),env)(1,self.turn)

    def advance(self,shot=False):
        """Commit native End/Begin; a reaction may be a miss and still spends reserve."""
        self.h.add(rule("end"))
        if shot:
            self.h.add(ability(2,700,"OverwatchShot"),{2:unit(rifle=0)})
        self.turn+=1
        self.h.add(rule("begin"),{1:NS(kind="player",PlayerTurnCount=self.turn),2:unit()})
        self.refresh()

    def choose(self,move=True,uid=2,visited=()):
        """Use actual native self scan, actual full route entry and controller comparison."""
        p=self.selection.route_proposal(uid=uid,mode="clear" if move else "none")
        chosen=self.selection.controller_selection([p],visited=visited)
        start=self.decision.index('if (MissionMoveOutcome != "selected"')
        end=self.decision.index("if (MissionRecorder != none)",start)
        body=self.decision[start:end]
        outcome=routes.compile_fragment("RouteOutcome",
            "MissionMoveOutcome,bCandidateMove,Score,BestScore",
            body+"return MissionMoveOutcome;",{})(
                "selected" if chosen[4] else "not_proposed",p.found,p.score,chosen[3])
        self.diagnostics=UCArray([f"unit={uid} branch=mission outcome={outcome} {p.entry_reason}"])
        return chosen

    def reason(self):
        """Compile real pure decision-description function, including string returns."""
        return routes.compile_fragment("RoutineOverwatchDecisionReason",
            "bHavePlan,BestScore,MeaningfulActions,bAutoEnd",
            function_body(self.source,"RoutineOverwatchDecisionReason"),{})

    def stop(self,reason,status):
        """Record the existing stop boundary; OFF invalidates the observer."""
        self.events.append(("stop",reason,status))
        self.tracker.ResetTracking()

    def final_gate(self,chosen,meaningful,combat=False,patrol=False,preparations=0,auto=True):
        """Execute actual final context, diagnostics and no-plan/wait/skip gates."""
        unit_state,action,path,score,move,have=chosen
        start=self.decision.index("bRoutineOverwatchContext = IsRoutineOverwatchContext(")
        end=self.decision.index("if (!bMove)\n    {",start)
        body=self.decision[start:end]
        body=body.replace("for (MoveStopIndex = 0; MoveStopIndex < MoveStopDiagnostics.Length; ++MoveStopIndex)",
                          "for MoveStopIndex in range(MoveStopDiagnostics.Length)")
        body=body.replace("class'APX_MissionPlanner'.static.","Mission.")
        body=body.replace("return;","return (false,bRoutineOverwatchContext);")
        # The limited statement tokenizer splits on semicolons even in strings.
        # Preserve the exact native messages with an equivalent Python escape.
        body=re.sub(r'"(?:\\.|[^"\\])*"', lambda m:m[0].replace(";","\\x3b"),body)
        diagnostic_body=adapt_markers(function_body(self.source,"RecordRoutineOverwatchDecision"))
        record=routes.compile_fragment("RecordRoutineOverwatchDecision",
            "Turn,bHavePlan,BestScore,MoveDiagnostics,Omitted",diagnostic_body,
            dict(RoutineOverwatch=self.tracker,MissionRecorder=self.recorder,
                 MeaningfulActionsThisTurn=meaningful,AutoEndTurn=auto,
                 RoutineOverwatchDecisionReason=self.reason()))
        env=dict(RoutineOverwatch=self.tracker,IsRoutineOverwatchContext=self.scope,
                 RecordRoutineOverwatchDecision=record,bCombatThreats=combat,bPatrolActive=patrol,
                 PatrolAmbushPlanner=self.patrol,AmbushPreparationActions=preparations,
                 bSquadOverwatchSafe=True,PlayerState=NS(PlayerTurnCount=self.turn),
                 bHavePlan=have,BestScore=score,MeaningfulActionsThisTurn=meaningful,
                 MoveStopDiagnostics=self.diagnostics,
                 MoveStopOmitted=0,AutoEndTurn=auto,FocusBattle=None,PatrolScout=unit_state,
                 Mission=NS(HasActiveMissionDeadline=lambda:False,
                            HasBleedingSquadmate=lambda _:False,ShouldEvacuate=lambda _:False),
                 MissionRecorder=self.recorder,PC=object(),
                 RequestEndTurn=lambda _:self.events.append(("end",self.turn)),
                 StopWithStatus=self.stop,StatusNoPlan="NoPlan",bVisibleThreats=combat,
                 RecentContacts=UCArray())
        return routes.compile_fragment("FinalGate","",adapt_markers(body)+
            "return (true,bRoutineOverwatchContext);",env)()

    def dispatch(self,chosen,routine,accepted=True,committed=True):
        """Execute the actual predispatch capture and accepted-result branch."""
        unit_state,action,path,score,move,have=chosen
        self.assertTrue(have)
        self.assertFalse(move)
        aid=action.AbilityObjectRef.ObjectID
        loaded=self.selection.objects[aid]
        start=self.decision.index("bCaptureRoutineArm = bRoutineOverwatchContext")
        end=self.decision.index("RecordAction(BestUnit, BestAction, BestTargetIndex);",start)
        body=self.decision[start:end]
        body=body.replace("class'APX_CombatPlanner'.default.","CombatDefaults.")
        body=body.replace("class'XComGameStateContext_Ability'.static.ActivateAbility_ReturnContext","Submit")

        def submit(candidate,target,locations):
            """Controlled native activation; success may precede committed history."""
            self.assertEqual(aid,candidate.AbilityObjectRef.ObjectID)
            if not accepted:
                return None
            if committed:
                self.h.add(ability(unit_state.ObjectID,aid,loaded.GetMyTemplateName()),
                           {unit_state.ObjectID:unit(rifle=1)})
            return object()

        env=dict(bRoutineOverwatchContext=routine,RoutineOverwatch=self.tracker,bArea=False,
                 BestScore=score,Ability=loaded,CombatDefaults=self.selection.defaults,
                 OwnedSourceID=unit_state.ObjectID,OwnedAbilityID=aid,
                 PlayerRef=NS(ObjectID=1),PlayerState=NS(PlayerTurnCount=self.turn),
                 XCOMHISTORY=self.h,BestAction=action,BestTargetIndex=0,BestLocations=UCArray(),
                 Submit=submit,INDEX_NONE=-1)
        return routes.compile_fragment("SubmitChosen","",body+"return bSuccess;",env)()

    def count_progress(self,chosen):
        """Execute the actual post-acceptance counter update for a chosen move."""
        body=self.decision[self.decision.rindex("++ActionsThisTurn;"):]
        return routes.compile_fragment("CountAccepted","BestScore",
            "ActionsThisTurn = 0; MeaningfulActionsThisTurn = 0;"+body+
            "return MeaningfulActionsThisTurn;",{})(chosen[3])

    def test_four_turn_normal_competition_and_actual_submission(self):
        """Legal move wins each turn; after progress the existing idle fallback can arm."""
        self.refresh()
        for turn in range(1,5):
            self.assertEqual(turn,self.turn)
            self.refresh()
            self.assertEqual(min(turn-1,3),self.tracker.Streak())
            chosen=self.choose(uid=1)
            self.assertEqual((80,True,True),(chosen[3],chosen[4],chosen[5]))
            self.assertEqual((True,True),self.final_gate(chosen,0))
            # The accepted ordinary move contributes meaningful progress and
            # does not change observation scope. Native geometry is a fixture.
            self.h.add(None)
            meaningful=self.count_progress(chosen)
            self.assertEqual(1,meaningful)
            self.refresh()
            self.assertEqual(min(turn-1,3),self.tracker.Streak())
            idle=self.choose(move=False)
            self.assertEqual((2,False,True),(idle[3],idle[4],idle[5]))
            self.assertEqual((True,True),self.final_gate(idle,meaningful))
            before=self.h.GetCurrentHistoryIndex()
            self.assertTrue(self.dispatch(idle,True))
            self.assertEqual([before],self.f["PendingHistories"])
            self.assertEqual([221],self.f["PendingAbilities"])
            self.refresh()
            self.advance(shot=turn==4)
        self.assertEqual((1,0),(self.tracker.Evidence(),self.tracker.Streak()))
        windows=[detail for kind,detail in self.markers if kind=="routine_overwatch_window"]
        self.assertEqual(4,len(windows))
        self.assertIn("evidence=1",windows[-1])
        choices=[detail for kind,detail in self.markers if kind=="routine_overwatch_decision"]
        self.assertTrue(any("reason=constructive_selected" in x for x in choices))
        self.assertTrue(any("reason=existing_low_score_fallback" in x for x in choices))
        self.assertTrue(any(kind=="routine_overwatch_move_scan" for kind,_ in self.markers))
        idle=self.choose(move=False)
        self.assertEqual((True,True),self.final_gate(idle,1))
        self.assertFalse(self.dispatch(idle,True,accepted=False))
        self.assertEqual([],self.f["PendingSources"])
        self.assertEqual(0,self.tracker.Streak())
        self.assertFalse(self.tracker.IsTracking())

    def test_no_plan_contact_off_and_no_committed_arm(self):
        """Without progress preserve NoPlan; acceptance without commit is Unknown."""
        self.refresh()
        idle=self.choose(move=False)
        self.assertEqual((False,True),self.final_gate(idle,0))
        self.assertEqual("NoPlan",self.events[-1][-1])
        self.assertFalse(self.tracker.IsTracking())
        self.refresh()
        self.assertTrue(self.dispatch(idle,True,committed=False))
        self.advance()
        self.assertEqual((-1,0),(self.tracker.Evidence(),self.tracker.Streak()))
        self.assertEqual((True,True),self.final_gate(idle,1))
        self.assertTrue(self.dispatch(idle,True))
        self.advance()
        self.assertEqual(1,self.tracker.Streak())
        self.assertEqual((True,False),self.final_gate(idle,1,combat=True))
        self.assertFalse(self.tracker.IsTracking())
        self.assertEqual(0,self.tracker.Streak())
        self.assertEqual((True,True),self.final_gate(idle,1))
        self.assertTrue(self.dispatch(idle,True))
        self.assertEqual([],self.f["PendingSources"])
        self.tracker.ResetTracking()
        self.assertFalse(self.tracker.IsTracking())

    def test_no_candidate_after_progress_preserves_existing_end_turn(self):
        """Actual empty native cache and no route preserve skip/disabled branches."""
        self.refresh()
        self.selection.caches[2].clear()
        chosen=self.choose(move=False)
        self.assertFalse(chosen[5])
        self.assertEqual((False,True),self.final_gate(chosen,1))
        self.assertEqual(("end",1),self.events[-1])
        self.assertTrue(any("reason=existing_end_turn" in detail
                            for kind,detail in self.markers
                            if kind=="routine_overwatch_decision"))
        self.assertEqual((False,True),self.final_gate(chosen,1,auto=False))
        self.assertEqual("NoPlan",self.events[-1][-1])
        self.assertTrue(any("reason=auto_end_disabled" in detail
                            for kind,detail in self.markers
                            if kind=="routine_overwatch_decision"))
        for args in ((True,False,False,0,True),(False,True,False,0,True),
                     (False,False,True,0,True),(False,False,False,1,True),
                     (False,False,False,0,False)):
            self.assertFalse(self.scope(*args))

    def test_existing_endpoint_rejection_is_reported_without_second_search(self):
        """Actual route and visited endpoint gate yield the existing rejection reason."""
        self.refresh()
        chosen=self.choose(move=True,visited=[(2,-600)])
        self.assertEqual((2,False,True),(chosen[3],chosen[4],chosen[5]))
        self.assertIn("outcome=controller_rejected",self.diagnostics[0])
        self.assertEqual((True,True),self.final_gate(chosen,1))
        self.assertTrue(any(kind=="routine_overwatch_move_scan" and
                            "outcome=controller_rejected" in detail
                            for kind,detail in self.markers))
        self.assertEqual((False,True),self.final_gate(chosen,0))
        self.assertEqual("NoPlan",self.events[-1][-1])

    def test_real_patrol_wait_budget_remains_separate(self):
        """Run actual accepted setup, request and confirm helpers through three waits."""
        patrol_source=(CLASSES/"APX_PatrolAmbushPlanner.uc").read_text(encoding="utf-8-sig")
        names=("EnablePatrolAmbush","bExpired","GroupID","Phase","PreparedMoves",
               "OrderedReactions","ConfirmedWaits","MaxSetupTurns","PendingWaitTurn",
               "StartTurn","LastCountedWaitTurn","LastTurn","WaitHistory")
        env=dict(EnablePatrolAmbush=True,bExpired=False,GroupID=42,Phase="setup",
                 PreparedMoves=0,OrderedReactions=0,ConfirmedWaits=0,MaxSetupTurns=3,
                 PendingWaitTurn=-1,StartTurn=1,LastCountedWaitTurn=-1,LastTurn=1,
                 WaitHistory=UCArray(),INDEX_NONE=-1,UCArray=UCArray,NS=NS,
                 Clamp=lambda x,a,b:max(a,min(x,b)),
                 CountConfirmedWait=load_uc_function(CLASSES/"APX_PatrolAmbushPlanner.uc","CountConfirmedWait"),
                 CanWaitWindow=load_uc_function(CLASSES/"APX_PatrolAmbushPlanner.uc","CanWaitWindow"))
        for name,args in (("HasActiveStaging",""),("CanWaitForContact",""),
                          ("NoteWaitRequested","Turn"),
                          ("NoteWaitConfirmed","RequestedTurn,Recorder,RosterHistory,Evidence"),
                          ("NoteSubmitted","bMove,bReaction,bOpener,bArmedOverwatch"),
                          ("ConfirmedWaitCount",""),("CurrentGroupID",""),("CurrentPhase","")):
            body=function_body(patrol_source,name)
            body=body.replace("local PatrolWaitHistory Budget;","Budget = NS();")
            # No recorder is installed in this low-level confirmation fixture;
            # keep the native branch but adapt its diagnostic concatenation.
            body=adapt_markers(body.replace("Recorder.Marker(","MissionRecorder.Marker("))
            body=body.replace("MissionRecorder.Marker(","Recorder.Marker(")
            code="def "+name+"("+args+"):\n    global "+", ".join(names)+"\n"+translate_body(body)
            exec(compile(code,name,"exec"),env)
        self.patrol=NS(**{name:env[name] for name in ("HasActiveStaging","CanWaitForContact",
                  "NoteWaitRequested","ConfirmedWaitCount","CurrentGroupID","CurrentPhase")})
        env["NoteSubmitted"](True,False,False,False)
        self.assertTrue(self.patrol.HasActiveStaging())
        self.refresh()
        idle=self.choose(move=False)
        for turn in range(1,4):
            env["LastTurn"]=turn
            self.assertEqual((False,False),self.final_gate(idle,0,patrol=True))
            self.assertEqual(("end",turn),self.events[-1])
            self.assertEqual(turn,env["PendingWaitTurn"])
            # The actual count consumes the native handoff only once.
            self.h.add(rule("end"))
            self.assertTrue(env["NoteWaitConfirmed"](turn,None,self.h.GetCurrentHistoryIndex(),"native"))
            self.assertFalse(env["NoteWaitConfirmed"](turn,None,self.h.GetCurrentHistoryIndex(),"native"))
            self.turn+=1
            self.h.add(rule("begin"),{1:NS(kind="player",PlayerTurnCount=self.turn)})
            self.refresh()
            self.assertEqual(turn,self.patrol.ConfirmedWaitCount())
            self.assertEqual(0,self.tracker.Streak())
        self.assertFalse(self.patrol.CanWaitForContact())
        self.assertEqual((False,False),self.final_gate(idle,0,patrol=True))
        self.assertEqual("stop",self.events[-1][0])

    def test_source_hooks_are_ordered_and_no_extra_route_scan(self):
        """The runtime hook is local-owned, predispatch, accepted-only and OFF-safe."""
        d=self.decision
        self.assertLess(d.index("PC.m_XGPlayer.ObjectID != PlayerRef.ObjectID"),
                        d.index("RefreshRoutineOverwatch("))
        self.assertEqual(1,d.count("RefreshRoutineOverwatch("))
        self.assertLess(d.index("RoutineArmHistory ="),d.index("ActivateAbility_ReturnContext("))
        self.assertLess(d.index("bSuccess = SubmittedContext != none"),d.index("RoutineOverwatch.NoteAccepted("))
        self.assertIn("RoutineOverwatch.ResetTracking()",function_body(self.source,"StopAutoplay"))
        self.assertEqual(1,d.count("class'APX_MissionPlanner'.static.ChooseMove("))
        self.assertIn("HasSquadReloadPriorityVeto(",d)
        self.assertIn("PatrolAmbushPlanner.CanWaitForContact()",d)
        self.assertIn("RoutineOverwatch.InvalidateTurn()",d)


if __name__ == "__main__":
    unittest.main()
