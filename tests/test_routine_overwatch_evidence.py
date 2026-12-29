"""#152: execute the real read-only UC evidence reader on explicit native fixtures.

This tests native history correlation and production controller fragments,
not WOTC execution. No raw gameplay logs are included.
"""
from decision_flow import decision_flow
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest

from test_live_unit_stats import UCArray, translate_body
from test_ui_gating import function_body
from uc_math import load_uc_function
import test_reload_reserve_v58 as reload_fixture
import test_routine_contact_budget_v55 as routes
from test_recorder_terminal_limit_v52 import compile_lifecycle, uc_concat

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
              "bOutsideRoutine SilentSources PendingSources PendingAbilities PendingHistories PendingNames "
              "PriorActors PriorArms PriorStates PriorIndex PriorBoundary").split()
    env.update({field: UCArray() if field.startswith(("Pending", "Silent", "PriorA", "PriorS")) else 0 for field in fields})
    env["WindowHistory"] = None
    for name, params in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{",
                                   source, flags=re.S):
        body = function_body(source, name)
        for native, test in (
            ("class'X2CharacterTemplateManager'.default.OverwatchReserveActionPoint", "'rifle'"),
            ("class'X2CharacterTemplateManager'.default.PistolOverwatchReserveActionPoint", "'pistol'"),
            ("class'X2CharacterTemplateManager'.default.ReturnFireActionPoint", "'return'"),
            ("class'XComGameState_BattleData'", "'battle'"),
            ("for (Index = 0; Index < PriorActors.Length; ++Index)", "for Index in range(PriorActors.Length)"),
            ('Detail = Detail @ "arm_" $ PriorActors[Index] $ "=" $ PriorArmID(PriorActors[Index]) $ "_" $ Outcome;',
             'Detail = Detail + " arm_" + str(PriorActors[Index]) + "=" + str(PriorArmID(PriorActors[Index])) + "_" + Outcome;'),
            ("for (Index = 0; Index < Sources.Length; ++Index)", "for Index in range(Sources.Length)"),
            ("for (Earlier = 0; Earlier < Index; ++Earlier)", "for Earlier in range(Index)"),
            ("for (Cursor = FirstHistory + 1; Cursor <= EndHistory; ++Cursor)", "for Cursor in range(FirstHistory + 1, EndHistory + 1)"),
            ("for (Index = 0; Index < States.Length; ++Index)", "for Index in range(States.Length)"),
            ("PriorActors = PendingSources;", "PriorActors = UCArray(PendingSources);"),
            ("PriorArms = PendingAbilities;", "PriorArms = UCArray(PendingAbilities);"),
            ("ResolvedStates = States;", "ResolvedStates.extend(States);"),
            ("local bool bCompleted;", "bCompleted = false;"),
            ("local bool bOwnTurnEnded, bOwnNextTurn, bReaction, bUnknown;",
             "bOwnTurnEnded = false; bOwnNextTurn = false; bReaction = false; bUnknown = false;"),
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
    return NS(kind="rule", PlayerRef=NS(ObjectID=player), GameRuleType=kind, InterruptionStatus="none")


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
        return NS(kind="battle", ObjectID=self.battle,
                  MapData=NS(ActiveMission=NS(sType="Test"))) if cls in (
                      "battle","XComGameState_BattleData") else None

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
                                             self.sources, self.abilities, self.names, self.orders, UCArray(), UCArray())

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
            self.assertEqual(" arm_10=100_unused", f["WindowDetail"]())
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
    body = body.replace('SweepReserveGate @ "limit_reason=" $', 'SweepReserveGate + " limit_reason=" +')

    def marker(match):
        """Keep every real marker field and UC concatenation operand."""
        parts=re.split(r"\s*([@$])\s*",match[3])
        result="str("+parts[0]+")"
        for op,part in zip(parts[1::2],parts[2::2]):
            result+=(' + " " + ' if op=="@" else " + ")+"str("+part+")"
        return 'MissionRecorder.'+match[1]+'("'+match[2]+'", '+result+');'
    return re.sub(r'MissionRecorder\.(Marker|QueueRoutineOverwatchMarker)\("([^"]+)",\s*(.*?)\);',marker,body,flags=re.S)


class ControllerWindowTests(unittest.TestCase):
    """Exercise real self scan, route gates, final choice and submission boundary."""

    def setUp(self):
        """Use one append-only native history and actual existing selection fixtures."""
        self.h=History()
        self.f=compile_reader(self.h)
        self.tracker=NS(**{name:self.f[name] for name in
            ("AdvanceWindow","NoteAccepted","InvalidateTurn","ExcludeFromStreak","ResetTracking","Streak",
             "Evidence","EvidenceTurn","EvidenceOrders","IsTracking","WindowDetail")})
        self.selection=reload_fixture.ReloadReserveTests()
        self.selection.setUp()
        self.selection.weapon(1).Ammo=6
        self.selection.weapon(2).Ammo=6
        self.source=(CLASSES/"APX_Controller.uc").read_text(encoding="utf-8-sig")
        self.decision=decision_flow(self.source)
        self.markers=[]
        # Unbounded capture for the existing behavioral fixtures; the real
        # deferred queue and Emit are exercised by the recorder-budget tests.
        capture=lambda kind,detail:self.markers.append((kind,detail))
        self.recorder=NS(Marker=capture,QueueRoutineOverwatchMarker=capture)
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

    def install_bleeding_context(self, soldier, active_deadline):
        """Read an owned casualty and timer from the modeled current native state."""
        mission = routes.MISSION.read_text(encoding="utf-8-sig")
        casualty = NS(ObjectID=3, IsAlive=lambda: True, bRemoved=False, bRemovedFromPlay=False,
                      GetTeam=lambda: "XCom", GetMyTemplate=lambda: NS(bIsCosmetic=False),
                      GetAssociatedPlayerID=lambda: 1, IsBleedingOut=lambda: True,
                      IsBeingCarried=lambda: False)
        timer = NS(bRemoved=False, IsTimer=True, ShouldShow=True,
                   IsSuspended=lambda: not active_deadline)
        bleeding = function_body(mission, "HasBleedingSquadmate").replace(
            "`XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Friendly)", "BoardUnits(Friendly)")
        deadline = function_body(mission, "HasActiveMissionDeadline").replace(
            "`XCOMHISTORY.IterateByClassType(class'XComGameState_UITimer', TimerState)", "BoardTimers(TimerState)")
        self.selection.context.bleeding = routes.compile_fragment(
            "HasBleedingSquadmate", "UnitState", bleeding, dict(BoardUnits=[casualty], eTeam_XCom="XCom"))(soldier)
        self.selection.context.deadline = routes.compile_fragment(
            "HasActiveMissionDeadline", "", deadline, dict(BoardTimers=[timer]))()
        self.assertTrue(self.selection.context.bleeding)
        self.assertEqual(active_deadline, self.selection.context.deadline)

        # The installed medikit has no charges, so neither direct treatment
        # nor an advance toward the casualty can draw on a ready stabilize.
        stabilize_ref = NS(ObjectID=127)
        soldier.IsFriendlyUnit = lambda other: other is casualty
        soldier.Abilities = UCArray([stabilize_ref])
        self.selection.objects[127] = NS(
            OwnerStateObject=NS(ObjectID=soldier.ObjectID), GetMyTemplateName=lambda: "Stabilize",
            IsAbilityInputTriggered=lambda: True, IsAbilityFreeAiming=lambda: False,
            GetMyTemplate=lambda: NS(Hostility="Defensive", AbilityTargetStyle=NS(Class="Single"),
                                     AbilityMultiTargetStyle=None),
            CanActivateAbility=lambda _: "AA_CannotAfford_Charges")
        self.selection.caches[soldier.ObjectID].AddItem(NS(
            AbilityObjectRef=stabilize_ref, AvailableCode="AA_CannotAfford_Charges",
            bInputTriggered=False, AvailableTargets=UCArray()))
        self.selection.bind("IsRescuePatient", "SourceUnit,TargetUnit")
        stabilize = function_body(self.selection.source, "GetReadyStabilizeAbility").replace(
            "class'X2AbilityTarget_Single'", '"Single"')
        ready = self.selection.bind("GetReadyStabilizeAbility", "SourceUnit,TargetUnit", stabilize,
                                    dict(eHostility_Defensive="Defensive"))
        self.assertIsNone(ready(soldier, casualty))

    def choose_bleeding_route(self, destination_risk, active_deadline=False, current_cohesion=0):
        """Compete a native map prefix and the same sampled tile against actual Overwatch."""
        soldier = self.selection.objects[1]
        route = self.selection.route
        self.install_bleeding_context(soldier, active_deadline)
        self.selection.context.combat = True
        path = [0, -96, -192, -288, -384, -480, -576]
        goal = -960

        def exposure(unit, tile, *_):
            """Reuse the two threat estimates for prefix and local scoring."""
            return 16.5942 if tile == unit.TileLocation else destination_risk

        mission = routes.MISSION.read_text(encoding="utf-8-sig")
        position = routes.compile_fragment(
            "PositionScore", "UnitState,Tile,GoalTile,bCombatGoal,VisibleEnemies,MeleeThreatReaches,ThreatWeights,MeasuredRisk=-1",
            function_body(mission, "PositionScore"), dict(ExposureRisk=exposure,
                TileDistance=lambda a, b: abs(a - b) / 96,
                SquadPositionScore=lambda _, tile: current_cohesion if tile == path[0] else -7.3197))
        # Position values are relative to the origin in the route fixture.
        position_gain = position(soldier, path[-1], goal, False, [], [], []) - position(
            soldier, path[0], goal, False, [], [], [])
        position_gain -= (len(path) - 1) * 0.25
        tempo = self.selection.tempo_fixture(soldier.ObjectID)
        legal, second, single, _, prioritize, emergency = self.selection.route_entry(soldier, tempo)
        self.assertTrue(legal)
        self.assertEqual((False, False, False), (second, single, prioritize))
        diagnostics, local_queries = [], []
        found, chosen_path, score, routine, ticket = route.choose_route(
            soldier, path, [path], [1024, 128, 512], [], local_gain=position_gain, goal=goal,
            goal_source="map_objective", diagnostic=diagnostics, path_checks=local_queries,
            prefix_risk_reader=exposure, local_risk=destination_risk, cohesion_gain=-7.3197,
            current_cohesion=current_cohesion, single=single, second=second, prioritize=prioritize,
            bleeding=self.selection.context.bleeding, deadline=self.selection.context.deadline)
        proposal = NS(unit=soldier, found=found, path=chosen_path, score=score, routine=routine,
                      ticket=ticket, emergency=emergency, deferred=UCArray(), deferred_score=0,
                      evidence="", deferred_evidence="", poison_path=UCArray(), poison_score=0)
        return self.selection.controller_selection([proposal]), diagnostics[0], local_queries

    def test_bleeding_prefix_rejection_keeps_native_overwatch(self):
        """D35-like high exposure loses to an owned, available reaction at dispatch."""
        chosen, diagnostic, local_queries = self.choose_bleeding_route(51.6591)
        self.assertIn("prefix_outcome=exposure_rejected", diagnostic)
        self.assertIn("gain_risk_rejected=1", diagnostic)
        self.assertEqual([], local_queries)
        self.assertEqual((2.0, False, True), chosen[3:])
        self.assertEqual("Overwatch", self.selection.objects[chosen[1].AbilityObjectRef.ObjectID].GetMyTemplateName())
        allowed, routine = self.final_gate(chosen, meaningful=1, combat=True)
        self.assertTrue(allowed)
        self.assertTrue(self.dispatch(chosen, routine))

    def test_bleeding_prefix_allows_moderate_exposure_and_active_deadline(self):
        """A tolerable delta and a visible unsuspended timer keep their existing routes."""
        for risk, deadline, expected in ((26.5942, False, 13.0), (51.6591, True, 3.0)):
            with self.subTest(risk=risk, deadline=deadline):
                self.setUp()
                chosen, diagnostic, local_queries = self.choose_bleeding_route(risk, deadline)
                self.assertIn("prefix_outcome=accepted", diagnostic)
                self.assertEqual((expected, True, True), chosen[3:])
                self.assertEqual([], local_queries)

    def test_bleeding_prefix_rejection_keeps_independent_local_ranking(self):
        """Sufficient measured formation gain can qualify the same legal local endpoint."""
        chosen, diagnostic, local_queries = self.choose_bleeding_route(51.6591, current_cohesion=-42.0)
        self.assertIn("prefix_outcome=exposure_rejected", diagnostic)
        self.assertEqual([-576], local_queries)
        self.assertEqual((-576, True, True), (chosen[2][-1], chosen[4], chosen[5]))
        self.assertAlmostEqual(36.1154, chosen[3])

    def reason(self):
        """Compile real pure decision-description function, including string returns."""
        return routes.compile_fragment("RoutineOverwatchDecisionReason",
            "bHavePlan,BestScore,MeaningfulActions,bAutoEnd",
            function_body(self.source,"RoutineOverwatchDecisionReason"),{})

    def stop(self,reason,status):
        """Record the existing stop boundary; OFF invalidates the observer."""
        self.events.append(("stop",reason,status))
        self.tracker.ResetTracking()

    def request_end(self,pc):
        """Capture the native end-turn request boundary in behavioral fixtures."""
        self.events.append(("end",self.turn))

    def final_gate(self,chosen,meaningful,combat=False,patrol=False,preparations=0,auto=True,civilian_evidence="",medical_evidence=""):
        """Execute actual final context, diagnostics and no-plan/wait/skip gates."""
        unit_state,action,path,score,move,have=chosen
        start=self.decision.index("bRoutineOverwatchContext = IsRoutineOverwatchContext(")
        # Stop after the no-plan gate, before the separate two-shooter comparison.
        end=self.decision.index("if (FireOrder != none && !bMove && !bArea)",start)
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
                 SweepOptions=UCArray(),
                 RecordRoutineOverwatchDecision=record,bCombatThreats=combat,bPatrolActive=patrol,
                 PatrolAmbushPlanner=self.patrol,AmbushPreparationActions=preparations,
                 bSquadOverwatchSafe=True,PlayerState=NS(PlayerTurnCount=self.turn),
                 bHavePlan=have,BestScore=score,MeaningfulActionsThisTurn=meaningful,
                 MoveStopDiagnostics=self.diagnostics,
                 MoveStopOmitted=0,AutoEndTurn=auto,FocusBattle=None,PatrolScout=unit_state,
                 Mission=NS(HasActiveMissionDeadline=lambda:False,
                            HasBleedingSquadmate=lambda _:False,ShouldEvacuate=lambda _:False),
                 MissionRecorder=self.recorder,PC=object(),CivilianEvidence=civilian_evidence,
                 CivilianMedicalEvidence=medical_evidence,
                 RescueCivilians=UCArray(),FinalCivilianThreatID=0,CivilianApproachID=0,
                 CivilianApproachScore=0,CivilianProbes=24,bMove=move,BestMovePlanner="",string=str,
                 RequestEndTurn=self.request_end,
                 StopWithStatus=self.stop,StatusNoPlan="NoPlan",bVisibleThreats=combat,
                 RecentContacts=UCArray())
        return routes.compile_fragment("FinalGate","","global CivilianEvidence;bSweepReserve=false;"+adapt_markers(body)+
            "return (true,bRoutineOverwatchContext);",env)()

    def dispatch(self,chosen,routine,accepted=True,committed=True):
        """Execute the actual predispatch capture and accepted-result branch."""
        unit_state,action,path,score,move,have=chosen
        self.assertTrue(have)
        self.assertFalse(move)
        aid=action.AbilityObjectRef.ObjectID
        loaded=self.selection.objects[aid]
        start=self.decision.index("bCaptureRoutineArm = !bArea")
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

        env=dict(bRoutineOverwatchContext=routine,RoutineOverwatch=self.tracker,bArea=False,bSweepReserve=False,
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
        self.assertEqual([idle[0].ObjectID],self.f["PendingSources"])
        self.assertFalse(self.tracker.IsTracking())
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


class RecorderBudgetTests(unittest.TestCase):
    """Run actual deferred recording and native-result branches at the detail cap."""

    # Reuse the actual controller fragment adapters without rediscovering tests.
    setUp=ControllerWindowTests.setUp
    refresh=ControllerWindowTests.refresh
    choose=ControllerWindowTests.choose
    reason=ControllerWindowTests.reason
    final_gate=ControllerWindowTests.final_gate
    dispatch=ControllerWindowTests.dispatch

    def install_recorder(self,remaining):
        """Compile real Marker/Emit/epoch/queue/flush/chosen on the same history."""
        source=(CLASSES/"APX_MissionRecorder.uc").read_text(encoding="utf-8-sig")
        logs=[]
        index=self.h.GetCurrentHistoryIndex()
        uc=compile_lifecycle(dict(
            bStarted=True,bFinished=False,bLimitReported=False,bRecordingEpochInvalid=False,
            bEndPending=False,LastEndHistory=0,Sequence=100-remaining,MaxRecords=111,
            Decision=56,SessionID="fixture",HistoryCursor=index,RecordingStartHistory=index,
            LastObservedMissionHistory=index,RecordedHistory=self.h,XCOMHISTORY=self.h,
            RecordedStartStateIndex=self.h.start,RecordedBattleID=self.h.battle,
            RecordedStartFrame=self.h.frames[self.h.start],ConfirmedFrame=self.h.frames[index],
            eInterruptionStatus_Interrupt="interrupt",
            RecordedMissionType="Test",Clamp=lambda v,lo,hi:max(lo,min(hi,v)),Max=max,
            Safe=str,XComGameState_BattleData=lambda x:x,Join=lambda *xs:"".join(map(str,xs)),
            Log=logs.append,OwnerPlayerID=1,eReturnType_Reference="reference",
            XComGameState_Player=lambda x:x,PendingRoutineKinds=UCArray(),
            PendingEnvironmentChoice="", PendingEnvironmentTargets=UCArray(),PendingRoutineDetails=UCArray(),PreparedChoiceFields="|kind=action|unit=2|score=2"))
        specs=(("TurnAtHistory","HistoryIndex"),("Marker","Kind,Details"),
               ("QueueRoutineOverwatchMarker","Kind,Details"),("FlushRoutineOverwatchMarkers",""),("FlushEnvironmentTargets",""),
               ("ChosenAction","UnitState,Action,TargetIndex,Score,bAccepted"))
        for name,args in specs:
            body=function_body(source,name)
            body=body.replace("local int CurrentHistory;","local int CurrentHistory; Clock = \"\";")
            body=body.replace("PlayerState != none ? PlayerState.PlayerTurnCount : -1",
                              "(PlayerState.PlayerTurnCount if PlayerState != none else -1)")
            body=body.replace("for (Index = 0; Index < PendingRoutineKinds.Length; ++Index)",
                              "for Index in range(PendingRoutineKinds.Length)")
            body=re.sub(r"(Clock = |PreparedChoiceFields = )([^;]*\$[^;]*);",
                        lambda m:m[1]+uc_concat(m[2])+";",body,flags=re.S)
            body=re.sub(r'Emit\("([^"]+)",\s*(.*?)\);',
                        lambda m:'Emit("'+m[1]+'",'+uc_concat(m[2])+');',body,flags=re.S)
            code=("def "+name+"("+args+"):\n    global PreparedChoiceFields, PendingEnvironmentChoice\n"+
                  translate_body(body))
            exec(compile(code,name,"exec"),uc)
        self.recorder=NS(RecordCombatCheck=lambda *_: None, **{name:uc[name] for name,_ in specs})
        return logs,uc

    def stop(self,reason,status):
        """Execute actual tracker reset and StopAutoplay's existing stop marker."""
        self.events.append(("stop",reason,status))
        body=function_body(self.source,"StopAutoplay")
        start=body.index("if (RoutineOverwatch != none)")
        end=body.index("if (PatrolAmbushPlanner != none)",start)
        reset=body[start:end]
        start=body.index("if (MissionRecorder != none)")
        end=body.index(";",start)+1
        routes.compile_fragment("StopAutoplay","Reason",reset+body[start:end],
            dict(RoutineOverwatch=self.tracker,MissionRecorder=self.recorder))(reason)

    def request_end(self,pc):
        """Run actual native submission and request marker; poll is a fixture."""
        self.events.append(("end",self.turn))
        body=function_body(self.source,"RequestEndTurn")
        start=body.index("bNativeReturn = PC.PerformEndTurn(")
        body=adapt_markers(body[start:])
        routes.compile_fragment("RequestEndTurn","PC",body,
            dict(MissionRecorder=self.recorder,EndTurnPlayerID=1,
                 EndTurnPlayerTurn=self.turn,EndTurnRequestHistory=self.h.GetCurrentHistoryIndex(),
                 ePlayerEndTurnType_PlayerInput="input",string=str,
                 PollEndTurnRequest=lambda _:None))(
                     NS(PerformEndTurn=lambda _:False))

    def confirm_end(self):
        """Execute existing confirmation marker on a distinct native handoff."""
        body=function_body(self.source,"ConfirmEndTurnRequest")
        start=body.index("if (MissionRecorder != none)")
        routes.compile_fragment("ConfirmEndTurnRequest","Evidence,EvidenceHistory",
            adapt_markers(body[start:]),dict(MissionRecorder=self.recorder,
                EndTurnPlayerID=1,EndTurnPlayerTurn=self.turn))("native",self.h.GetCurrentHistoryIndex())

    def chosen_result(self,chosen,accepted):
        """Run actual controller result/stop boundary with the real ChosenAction."""
        unit_state,action,path,score,move,have=chosen
        start=self.decision.index("if (MissionRecorder != none)\n    {\n        if (bMove)\n            MissionRecorder.ChosenMove(")
        end=self.decision.index("if (bMove && bPreContactChoice)",start)
        body=self.decision[start:end]
        routes.compile_fragment("ChosenResult","",body,
            dict(MissionRecorder=self.recorder,bMove=move,bArea=False,FireOrder=None,BestUnit=unit_state,
                 bGrappling=False,bPreparingRun=False,
                 BestAction=action,BestTargetIndex=0,BestScore=score,bSuccess=accepted,
                 bContactReactionSelected=False, StopWithStatus=self.stop,StatusRejected="Rejected"))()

    def tick_decision(self,decision):
        """Execute actual Tick call and flush tail, including early-returned decisions."""
        tick=function_body(self.source,"Tick")
        start=tick.index("MakeDecision(PC);")
        routes.compile_fragment("TickDecision","",tick[start:],
            dict(MakeDecision=lambda _:decision(),PC=object(),MissionRecorder=self.recorder))()

    def previous_window(self):
        """Make a confirmed, accepted prior arm and advance without yet reading it."""
        self.refresh()
        chosen=self.choose(move=False)
        self.assertTrue(self.dispatch(chosen,True))
        self.h.add(rule("end"))
        self.turn+=1
        self.h.add(rule("begin"),{1:NS(kind="player",PlayerTurnCount=self.turn),2:unit()})

    def test_limit_no_plan_stop_precedes_new_markers(self):
        """Optional routine and civilian records leave the last slot for the real stop."""
        for remaining in (1,8):
            with self.subTest(remaining=remaining):
                self.setUp()
                self.previous_window()
                logs,uc=self.install_recorder(remaining)
                chosen=self.choose(move=False)
                def decide():
                    """Execute the actual refresh and final NoPlan gate before Tick flush."""
                    self.refresh()
                    self.assertEqual(0,self.tracker.Evidence())
                    self.assertEqual([],logs)
                    self.assertEqual((False,True),self.final_gate(chosen,0,civilian_evidence="margin=0",
                        medical_evidence="medical_choice=1 medical_heal_hp=3"))
                self.tick_decision(decide)
                self.assertIn("|kind=autoplay_stop|",logs[0])
                self.assertIn(f"|history={self.h.GetCurrentHistoryIndex()}|turn=2",logs[0])
                if remaining==1:
                    self.assertIn("|seq=100|event=marker|",logs[0])
                    self.assertIn("|event=limit|",logs[1])
                    self.assertEqual(2,len(logs))
                    self.assertTrue(uc["bLimitReported"])
                else:
                    self.assertIn("|kind=no_plan_move_scan|",logs[1])
                    self.assertEqual(1,sum("|kind=no_plan_move_scan|" in x for x in logs))
                    self.assertFalse(any("routine_overwatch_move_scan" in x for x in logs))
                    self.assertTrue(any("routine_overwatch_window" in x and "evidence=0" in x for x in logs))
                    self.assertTrue(any("routine_overwatch_decision" in x and "reason=no_plan" in x for x in logs))
                    self.assertTrue(any("|kind=civilian_choice|" in x and "margin=0" in x
                        and "medical_choice=1 medical_heal_hp=3" in x for x in logs[2:]))
                self.assertEqual([],uc["PendingRoutineKinds"])
                self.assertEqual([],uc["PendingRoutineDetails"])

    def test_limit_native_end_turn_request_and_confirmation(self):
        """Protect the old request and later confirmation, without new limit events."""
        for remaining in (1,2,8):
            with self.subTest(remaining=remaining):
                self.setUp()
                self.previous_window()
                logs,uc=self.install_recorder(remaining)
                self.selection.caches[2].clear()
                chosen=self.choose(move=False)
                def decide():
                    """Use the ordinary no-candidate end-turn branch."""
                    self.refresh()
                    self.assertEqual([],logs)
                    self.assertEqual((False,True),self.final_gate(chosen,1))
                self.tick_decision(decide)
                self.assertIn("|kind=end_turn_requested|",logs[0])
                if remaining<=2:
                    self.assertEqual(1,len(logs))
                    self.assertFalse(uc["bLimitReported"])
                self.h.add(rule("end"))
                self.confirm_end()
                if remaining==1:
                    self.assertIn("|event=limit|",logs[-1])
                else:
                    self.assertIn("|kind=end_turn_confirmed|",logs[-1])
                    self.assertFalse(uc["bLimitReported"])
                if remaining==8:
                    self.assertTrue(any("routine_overwatch_window" in x and "evidence=0" in x for x in logs))
                    self.assertTrue(any("routine_overwatch_decision" in x and "reason=existing_end_turn" in x for x in logs))
                self.assertEqual([],uc["PendingRoutineKinds"])

    def test_limit_chosen_accepted_or_rejected_action(self):
        """Native result keeps its last slot; rejection stop retains its second slot."""
        for remaining,accepted in ((1,True),(1,False),(2,False),(8,True)):
            with self.subTest(remaining=remaining,accepted=accepted):
                self.setUp()
                self.previous_window()
                logs,uc=self.install_recorder(remaining)
                chosen=self.choose(move=False)
                def decide():
                    """Run actual final gate, native submission and chosen result."""
                    self.refresh()
                    self.assertEqual([],logs)
                    self.assertEqual((True,True),self.final_gate(chosen,1))
                    success=self.dispatch(chosen,True,accepted=accepted)
                    self.assertEqual(accepted,success)
                    self.chosen_result(chosen,success)
                self.tick_decision(decide)
                self.assertIn("|event=chosen|",logs[0])
                self.assertIn("|accepted="+str(accepted),logs[0])
                if remaining==1:
                    self.assertIn("|seq=100|event=chosen|",logs[0])
                    self.assertEqual(1 if accepted else 2,len(logs))
                if remaining==2:
                    self.assertIn("|kind=autoplay_stop|",logs[1])
                if remaining==8:
                    self.assertTrue(any("routine_overwatch_window" in x and "evidence=0" in x for x in logs))
                self.assertEqual([],uc["PendingRoutineKinds"])

    def test_optional_queue_bounds_spare_slot_and_epoch(self):
        """Real queue/flush never grow past 18 or spend the last ordinary slot."""
        for remaining in (0,1,2,25):
            with self.subTest(remaining=remaining):
                self.setUp()
                logs,uc=self.install_recorder(remaining)
                for index in range(25):
                    self.recorder.QueueRoutineOverwatchMarker("routine_overwatch_window",str(index))
                self.assertEqual(18,len(uc["PendingRoutineKinds"]))
                self.assertEqual([],logs)
                self.recorder.FlushRoutineOverwatchMarkers()
                self.assertEqual(min(18,max(0,remaining-1)),len(logs))
                self.assertFalse(uc["bLimitReported"])
                self.assertEqual([],uc["PendingRoutineKinds"])
                self.assertEqual([],uc["PendingRoutineDetails"])
                before=list(logs)
                self.recorder.FlushRoutineOverwatchMarkers()
                self.assertEqual(before,logs)
        for mutation in ("battle","rewind","finished"):
            with self.subTest(mutation=mutation):
                self.setUp()
                logs,uc=self.install_recorder(25)
                self.recorder.QueueRoutineOverwatchMarker("routine_overwatch_window","turn=1 evidence=0")
                if mutation=="battle":
                    self.h.battle+=1
                elif mutation=="rewind":
                    self.h.frames.pop()
                    self.h.objects.pop()
                else:
                    uc["bFinished"]=True
                self.recorder.FlushRoutineOverwatchMarkers()
                self.assertEqual([],logs)
                self.assertEqual([],uc["PendingRoutineKinds"])
                self.assertEqual([],uc["PendingRoutineDetails"])



if __name__ == "__main__":
    unittest.main()
