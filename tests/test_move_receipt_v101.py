"""#384. Verify movement receipts using recorder methods with controlled WOTC boundaries."""
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_recorder_terminal_limit_v52 as lifecycle
from test_game_scoring import LOG
from test_live_unit_stats import UCArray, translate_body
from test_ui_gating import function_body


class MovementReceiptTests(unittest.TestCase):
    """Drive the same preparation and native return with or without contact information."""

    def setUp(self):
        """Use an ordinary stable recording at turn 4 before a two-AP move."""
        self.fixture = lifecycle.TerminalLifecycleTests()
        self.fixture.setUp()
        self.uc, self.history = self.fixture.uc, self.fixture.history
        self.unit = NS(ObjectID=7, NumActionPoints=Mock(return_value=2), GetAssociatedPlayerID=lambda: 1)
        self.path = UCArray([NS(X=x, Y=3, Z=0) for x in range(2)])
        self.uc.update(OwnerPlayerID=1, PreparedChoiceFields="", TurnAtHistory=Mock(return_value=4),
                       MoveFields=self.preview, RecordMoveThreatPreviews=Mock())
        self.chosen = self.fixture.chosen_move()
        body = function_body(lifecycle.SOURCE, "PrepareChosenMove")
        body = re.sub(r"(PreparedChoiceFields = )([^;]+);",
                      lambda m: m[1]+lifecycle.uc_concat(m[2])+";", body)
        code = ("def PrepareChosenMove(UnitState,Path,Score):\n"
                "    global PreparedChoiceFields\n" + translate_body(body))
        exec(compile(code, "APX_MissionRecorder.uc:PrepareChosenMove", "exec"), self.uc)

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
