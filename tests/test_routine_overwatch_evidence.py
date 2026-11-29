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
    for name, params in re.findall(r"\bfunction\s+\w+\s+(\w+)\s*\(([^)]*)\)\s*\{",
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
            ("local int Family, BeforeReserve, AfterReserve, BeforeReturn, AfterReturn, Evidence;",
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


if __name__ == "__main__":
    unittest.main()
