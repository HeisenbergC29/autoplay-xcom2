"""#384. Verify movement receipts using recorder methods with controlled WOTC boundaries."""
from decision_flow import decision_flow
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_recorder_terminal_limit_v52 as lifecycle
from test_game_scoring import LOG
from test_live_unit_stats import UCArray
from test_ui_gating import function_body
from test_routine_contact_budget_v55 import compile_fragment, CONTROLLER
from test_revealed_shooter_tactics_e2e_v45 import run_synthetic_bundle


def route_tiles():
    """Execute the bounded path encoder shared by the forecast and history readers."""
    body = function_body(lifecycle.SOURCE, "RouteTiles").replace("Route = Route $", "Detail = Route $")
    body = body.replace("Step.Z;", "Step.Z; Route = Detail;")
    return compile_fragment("RouteTiles", "Tiles", body, {})


def move_fields(uc):
    """Compile the real move preview with deterministic out parameters from the native APIs."""
    body = function_body(lifecycle.SOURCE, "MoveFields")
    body = re.sub(r"class'APX_(\w+)'.static\.", r"\1.", body)
    body = re.sub(r"MissionPlanner.GetMoveAttackOptions\(.*?\);",
                  "BestAttackNow, BestAttackAfterMove = ReadOptions();", body, flags=re.S)
    body = re.sub(r"bHasForecast = RepositionPlanner.EvaluateDestination\(.*?\);",
                  "bHasForecast, ForecastTarget, NativeChance, ProjectedChance, NativeAttackValue, "
                  "ProjectedAttackValue = ReadForecast();", body, flags=re.S)
    body = re.sub(r"return ([^;]+);", lambda m: "return " + lifecycle.uc_concat(m[1]) + ";", body)
    env = dict(uc, RouteTiles=route_tiles(), UCArray=UCArray, ReadOptions=lambda: (3, 0), ReadForecast=lambda: (False, 0, 0, 0, 0, 0),
               MissionPlanner=NS(GetVisibleThreats=lambda *_: None, ExposureRisk=lambda *_: 1,
                                 SquadPositionScore=lambda *_: 2),
               HazardKnowledge=NS(IsKnownPoisonCloudAtTile=lambda *_: False, NeedsPoisonEscape=lambda _: False))
    return compile_fragment("MoveFields", "UnitState,Path,Score", body, env)


def controller_move(uc, submit, pathing, stop, recording=True):
    """Run the actual move branch and return handoff in MakeDecision on a controlled route."""
    source = CONTROLLER.read_text(encoding="utf-8-sig")
    make = decision_flow(source)
    prep = make.index("MissionRecorder.PrepareChosenMove(")
    start = make.index("OwnedAbilityID = 0;", prep)
    call = make.index("bSuccess = PC.GameStateMoveUnitSingle(", start)
    trace = make.index("`log(", call)
    response = make.index("MissionRecorder.ChosenMove(", trace)
    rejected = make.index("if (!bSuccess)", response)
    end = make.index("if (bMove || bContactReactionSelected)", rejected)
    prepare = make[prep:make.index(";", prep)+1] if recording else ""
    chosen = make[response:make.index(";", response)+1] if recording else ""
    branch = prepare + make[start:trace] + chosen + make[rejected:end]
    builder = compile_fragment("BuildDispatchedMissionContact",
        "UnitState,Path,Evidence,RemainingTiles,RemainingPairs,RemainingLOS",
        function_body(source, "BuildDispatchedMissionContact"), dict(uc, Log=lambda: None))
    recorder = NS(PrepareChosenMove=uc["PrepareChosenMove"], ChosenMove=uc["ChosenMove"])
    env = dict(bMove=True, bCheckApproach=False, bGrappling=False, bPreparingRun=False,
               PermitSubmission=lambda *_: True, OrderGuard=None, FocusHistoryIndex=42, PlayerRef=NS(ObjectID=1),
               BestAction=None, BestTargetIndex=-1, bArea=False, BestLocations=UCArray(),
               PC=NS(m_kPathingPawn=pathing, GameStateMoveUnitSingle=submit),
               MissionRecorder=recorder if recording else None, XGUnit=lambda obj: obj, StopWithStatus=stop,
               StatusRejected="rejected", BuildDispatchedMissionContact=builder,
               RemainingContactTiles=5, RemainingRoutineContactChecks=10, RemainingContactLOS=15)
    return compile_fragment("DispatchMove", "BestUnit,BestPath,BestScore,BestMovePlanner,BestMissionContactEvidence",
                            'DispatchedContactEvidence = "";' + branch, env)


class MovementReceiptTests(unittest.TestCase):
    """Drive the same preparation and native return with or without contact information."""

    def setUp(self):
        """Use an ordinary stable recording at turn 4 before a two-AP move."""
        self.fixture = lifecycle.TerminalLifecycleTests()
        self.fixture.setUp()
        self.uc, self.history = self.fixture.uc, self.fixture.history
        self.unit = NS(ObjectID=7, NumActionPoints=Mock(return_value=2), GetAssociatedPlayerID=lambda: 1)
        self.path = UCArray([NS(X=x, Y=3, Z=0) for x in range(2)])
        self.unit.TileLocation = self.path[0]
        self.unit.GetVisualizer = lambda: self.unit
        self.unit.IsConcealed = lambda: False
        self.uc.update(OwnerPlayerID=1, PreparedChoiceFields="", TurnAtHistory=Mock(return_value=4),
                       MoveFields=self.preview, RecordMoveThreatPreviews=Mock())
        self.chosen = self.fixture.chosen_move()

    @staticmethod
    def preview(unit, path, score):
        """Freeze only the ordinary move preview fields for the isolated recorder test."""
        return (f"|kind=move|unit={unit.ObjectID}|score={score}|path_tiles={len(path)}"
                f"|x={path[-1].X}|y={path[-1].Y}|z={path[-1].Z}|ap_before={unit.NumActionPoints()}")

    def moves(self):
        """Parse raw rows before any deduplication by the report reader."""
        return [LOG.parse_record(line) for line in self.fixture.logs if "|event=chosen|" in line]

    def test_return_during_update_survives_with_and_without_contact(self):
        """After a stable read either planner must retain one reply with the frozen turn and AP."""
        for contact in ("status=0 steps=1", ""):
            for accepted in (True, False):
                with self.subTest(contact=contact, accepted=accepted):
                    self.setUp()
                    self.uc["PrepareChosenMove"](self.unit, self.path, 40)
                    self.unit.NumActionPoints.return_value = 0
                    self.uc["TurnAtHistory"].return_value = 5
                    self.history.index = 12
                    self.fixture.rules.BuildingLatentGameState = True
                    self.chosen(self.unit, self.path, 40, accepted, "mission", contact)
                    self.fixture.rules.BuildingLatentGameState = False
                    self.assertTrue(self.uc["IsRecordingMission"]())
                    self.assertEqual(1, len(self.moves()))
                    move, = self.moves()
                    self.assertEqual((4, 10, 2, accepted), tuple(move.get(k) for k in
                                     ("turn", "history_before", "ap_before", "accepted")))
                    self.assertEqual(contact or None, move.get("route_contact_assessment"))

    def test_plain_move_cannot_cross_a_replaced_battle(self):
        """A missing contact assessment must never bypass the epoch check."""
        self.uc["PrepareChosenMove"](self.unit, self.path, 40)
        self.history.battle.ObjectID += 1
        self.chosen(self.unit, self.path, 40, True, "exploration")
        self.assertEqual([], self.moves())
        self.assertTrue(self.uc["bRecordingEpochInvalid"])

    def test_duplicate_return_does_not_create_two_orders(self):
        """A repeated notification for one prepared move is still one native reply."""
        self.uc["PrepareChosenMove"](self.unit, self.path, 40)
        for _ in range(2):
            self.chosen(self.unit, self.path, 40, True, "mission", "status=0")
        self.assertEqual(1, len(self.moves()))

    def test_controller_to_zip_keeps_submission_separate_from_execution(self):
        """Mutate AP, tile and turn at submission. A reply is never a completed movement result."""
        for planner, evidence in (("mission", "status=0"), ("exploration", "")):
            for accepted in (False, True):
                with self.subTest(planner=planner, accepted=accepted):
                    self.setUp()
                    self.uc["MoveFields"] = move_fields(self.uc)
                    self.uc["Emit"]("start", "|history=10|mission=Test|revision=mission-report-v101")
                    self.uc["BeginDecision"]()
                    stop, pathing = Mock(), NS(ClearAllWaypoints=Mock())

                    def reply(unit, path):
                        """Simulate a delayed view without placing a result in the history."""
                        self.history.index = 12
                        self.fixture.rules.BuildingLatentGameState = True
                        unit.NumActionPoints.return_value = 0
                        self.uc["TurnAtHistory"].return_value = 5
                        path[-1].X = 44
                        return accepted

                    submit = Mock(side_effect=reply)
                    move = controller_move(self.uc, submit, pathing, stop)
                    move(self.unit, self.path, 40, planner, evidence)
                    self.assertEqual([], self.moves())
                    self.fixture.rules.BuildingLatentGameState = False
                    self.uc["Finish"]("controller_destroyed")
                    self.uc["Finish"]("controller_destroyed")
                    submit.assert_called_once()
                    pathing.ClearAllWaypoints.assert_called_once()
                    self.assertEqual(int(not accepted), stop.call_count)
                    bundle = run_synthetic_bundle(("move", self.fixture.terminal_report_rows()))
                    self.assertEqual([], bundle["malformed_records"])
                    run, = bundle["sessions"]
                    self.assertEqual((int(accepted), int(not accepted), int(accepted)),
                                     (run["accepted_actions"], run["rejected_actions"], run["moves"]))
                    self.assertNotIn("result", run["events"])
                    self.assertEqual(1, run["events"]["end"])
                    decision, = [r for r in run["records"] if r["event"] == "decision"]
                    row, = [r for r in run["records"] if r["event"] == "chosen"]
                    self.assertEqual((4, 10), (decision["turn"], decision["history"]))
                    self.assertEqual((decision["decision"], 7, 4, 10, 2, 1, 3, 0, 2, planner, accepted),
                                     tuple(row[key] for key in ("decision", "unit", "turn", "history_before",
                                           "ap_before", "x", "y", "z", "path_tiles", "move_planner", "accepted")))
                    self.assertEqual("native_return", row["move_response"])
                    self.assertTrue(row["response_deferred"])
                    self.assertEqual(bool(evidence), "route_contact_assessment" in row)
                    if evidence:
                        self.assertIn("history=10 steps=1 end_x=1", row["route_contact_assessment"])

    def test_missing_visualizer_does_not_manufacture_rejection(self):
        """An early controller stop happens before the game receives a move."""
        submit, stop = Mock(), Mock()
        controller_move(self.uc, submit, None, stop)(self.unit, self.path, 10, "mission", "status=0")
        submit.assert_not_called()
        stop.assert_called_once()
        self.assertEqual([], self.moves())
        self.uc["BeginDecision"]()
        self.chosen(self.unit, self.path, 10, False, "mission")
        self.assertEqual([], self.moves())

    def test_deferred_reply_survives_new_decision_with_original_number(self):
        """Retry only the receipt and never change the later current decision."""
        self.uc["PrepareChosenMove"](self.unit, self.path, 40)
        self.fixture.rules.BuildingLatentGameState = True
        self.chosen(self.unit, self.path, 40, True, "mission", "status=0")
        self.uc["BeginDecision"]()
        self.assertEqual(2, self.uc["Decision"])
        self.assertEqual([], self.moves())
        self.fixture.rules.BuildingLatentGameState = False
        self.uc["IsRecordingMission"]()
        self.uc["FlushMoveReceipt"]()
        self.uc["Emit"]("marker", "|kind=later")
        self.assertEqual([1], [r["decision"] for r in self.moves()])
        self.assertEqual(2, LOG.parse_record(self.fixture.logs[-1])["decision"])
        self.assertFalse(self.uc["PendingMoveFields"])

    def test_changed_world_cannot_flush_a_delayed_reply(self):
        """Neither a new map nor an inconclusive teardown can count a stored false as rejection."""
        for change in ("battle", "start_frame", "history", "still_latent"):
            with self.subTest(change=change):
                self.setUp()
                self.uc["PrepareChosenMove"](self.unit, self.path, 40)
                self.fixture.rules.BuildingLatentGameState = True
                self.chosen(self.unit, self.path, 40, False, "mission", "status=1")
                self.fixture.rules.BuildingLatentGameState = change == "still_latent"
                if change == "battle":
                    self.history.battle.ObjectID += 1
                elif change == "start_frame":
                    self.history.start_frame = object()
                elif change == "history":
                    self.uc["XCOMHISTORY"] = lifecycle.History()
                self.uc["Finish"]("controller_destroyed")
                self.assertEqual([], self.moves())
                closing = LOG.parse_record(self.fixture.logs[-1])
                self.assertEqual(("recording_context_lost", 1),
                                 (closing["event"], closing["unverified_move_decision"]))
                self.assertNotIn("accepted", closing)
                self.assertFalse(self.uc["PendingMoveFields"])

    def test_missing_pre_submission_view_does_not_borrow_the_next_turn(self):
        """A missing turn stays unknown even if the native return sees a stable history."""
        self.fixture.rules.BuildingLatentGameState = True
        self.uc["BeginDecision"]()
        self.uc["PrepareChosenMove"](self.unit, self.path, 40)
        self.fixture.rules.BuildingLatentGameState = False
        self.history.index = 12
        self.unit.NumActionPoints.return_value = 0
        self.uc["TurnAtHistory"].return_value = 5
        self.chosen(self.unit, self.path, 40, True, "mission")
        self.uc["Finish"]("controller_destroyed")
        event, = [LOG.parse_record(line) for line in self.fixture.logs if "|event=decision|" in line]
        self.assertEqual((-1, -1), (event["history"], event["turn"]))
        self.assertEqual([], self.moves())

    def test_no_prepared_order_or_wrong_actor_cannot_supply_a_reply(self):
        """Caller identity and a verified pre-dispatch snapshot are required."""
        self.chosen(self.unit, self.path, 40, False, "mission")
        for unit, path in ((None, self.path), (self.unit, UCArray()), (NS(ObjectID=8,
                             GetAssociatedPlayerID=lambda: 99), self.path)):
            self.uc["PrepareChosenMove"](unit, path, 40)
            self.chosen(self.unit, path, 40, False, "mission")
        self.uc["PrepareChosenMove"](self.unit, self.path, 40)
        self.chosen(NS(ObjectID=8), self.path, 40, True, "mission")
        self.assertEqual([], self.moves())
        self.chosen(self.unit, self.path, 40, True, "mission")
        self.assertEqual([7], [r["unit"] for r in self.moves()])

    def test_stop_marker_does_not_spend_the_deferred_reply_slot(self):
        """A stop immediately after a rejected move may occur before stable validation."""
        self.uc.update(Sequence=99, MaxRecords=111)
        self.uc["PrepareChosenMove"](self.unit, self.path, 40)
        self.fixture.rules.BuildingLatentGameState = True
        self.chosen(self.unit, self.path, 40, False, "exploration")
        self.uc["Emit"]("marker", "|kind=autoplay_stop")
        self.fixture.rules.BuildingLatentGameState = False
        self.uc["Finish"]("controller_destroyed")
        move, = self.moves()
        self.assertEqual((100, False, True), (move["seq"], move["accepted"], move["response_deferred"]))

    def test_final_slot_is_reserved_against_optional_previews(self):
        """A last-slot receipt still leaves the separate closing allowance intact."""
        self.uc.update(Sequence=99, MaxRecords=111)
        self.uc["PrepareChosenMove"](self.unit, self.path, 40)
        self.uc["RecordMoveThreatPreviews"].assert_not_called()
        self.fixture.rules.BuildingLatentGameState = True
        self.chosen(self.unit, self.path, 40, True, "mission", "status=1")
        self.fixture.rules.BuildingLatentGameState = False
        self.uc["Finish"]("controller_destroyed")
        rows = [LOG.parse_record(line) for line in self.fixture.logs]
        self.assertEqual(["chosen", "limit", "end"], [r["event"] for r in rows])
        self.assertEqual(100, rows[0]["seq"])
        self.assertTrue(rows[-1]["details_truncated"])

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
    def test_sdk_move_return_does_not_certify_an_arrival(self):
        """Verify the stock return channel and the separate submission call."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        source = (sdk / "XComTacticalController.uc").read_text(encoding="cp1252")
        single = function_body(source, "GameStateMoveUnitSingle")
        group = function_body(source, "GameStateMoveUnit")
        self.assertIn("return GameStateMoveUnit(", single)
        self.assertLess(group.index("SubmitGameStateContext(StateChangeContainer);"), group.index("return true;"))
        make = decision_flow(CONTROLLER.read_text(encoding="utf-8-sig"))
        self.assertEqual(1, make.count("PC.GameStateMoveUnitSingle("))
        self.assertLess(make.index("MoveAPBefore = BestUnit.NumActionPoints()"), make.index("PC.GameStateMoveUnitSingle("))
        self.assertIn('"AP before" @ MoveAPBefore', make)
