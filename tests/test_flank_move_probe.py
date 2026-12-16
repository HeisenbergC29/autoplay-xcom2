"""Exercise the recorder's single flank sample from selected path to parsed fields."""
from copy import copy
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_flank_route as route_fixture
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_recorder_terminal_limit_v52 import uc_concat
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import CHECKS, function_body


SOURCE = CHECKS.without_comments((CLASSES / "APX_MissionRecorder.uc").read_text(encoding="utf-8-sig"))


def compile_probe(name, args, env):
    """Adapt UC value copies and out arguments while executing the recorder body."""
    body = function_body(SOURCE, name)
    for uc, fixture in (("APX_FlankForecast", "Forecast"), ("APX_FlankRoute", "Route"),
                        ("APX_MissionPlanner", "Mission"), ("APX_CombatPlanner", "Combat")):
        body = body.replace(f"class'{uc}'.static.", f"{fixture}.")
    body = body.replace("class'APX_FlankForecast'.const.Unknown", "Forecast.Unknown")
    if name == "NominateFlankProbeTile":
        body = body.replace("FiringTile = EnemyTile", "FiringTile = CopyTile(EnemyTile)")
        body = re.sub(r"\((Delta[XY]) < 0 \? -1 : 1\)", r"SideStep(\1)", body)
        body = re.sub(r"return (true|false);", r"return (\1, FiringTile);", body)
    if name == "DescribeFlankModifierCosts":
        body = re.sub(r"Fields = ([^;]+);",
                      lambda match: "Fields = " + uc_concat(match[1]) + ";", body)
    if name == "DescribeFlankProbe":
        body = re.sub(r"if \(!NominateFlankProbeTile\((.*?)\)\)",
                      r"bNominated, FiringTile = NominateFlankProbeTile(\1); if (!bNominated)", body)
        body = re.sub(r"if \(!Forecast.FindProbeActions\((.*?)\)\)",
                      r"bFound, Move, Shot = Forecast.FindProbeActions(\1); if (!bFound)", body, flags=re.S)
        body = body.replace("RouteStatus = Route.Read(",
                            "RouteStatus, Path, PathCost, RouteReason, DiagnosticSolverCost, "
                            "DiagnosticPlainCost, DiagnosticModifierSum, DiagnosticMeasurementReason, "
                            "RejectedTraversalCount = Route.Read(")
        body = re.sub(r"TraversalEvidence = ([^;]+);",
                      lambda match: "TraversalEvidence = " + uc_concat(match[1]) + ";", body)
        body = body.replace("Assessment = Forecast.Assess(",
                            "Assessment, EffectFlags, ShotCoverLevel, PostMoveAP = Forecast.Assess(")
        body = "FiringTile = none; Move = none; Shot = none;\n" + body
    if name == "RecordMoveThreatPreviews":
        body = ("Count = 0; Angle = 0; CurrentVisibility = MakeVisibility(); "
                "DestinationVisibility = MakeVisibility();\n" + body)
        body = re.sub(r'Emit\("move_threat_preview",\s*(.*?)\);',
                      lambda match: 'Emit("move_threat_preview", ' + uc_concat(match[1]) + ');',
                      body, flags=re.S)
    return compile_fragment(name, args, body, env)


class FlankMoveProbeTests(unittest.TestCase):
    """Bound the observation to one candidate using controlled native test doubles."""

    def setUp(self):
        """Prepare two known threats, one selected move and traced reader boundaries."""
        self.own = NS(ObjectID=1, TileLocation=NS(X=3, Y=3, Z=0), IsConcealed=Mock(return_value=False),
                      GetAssociatedPlayerID=lambda: 77)
        self.enemy = self.make_enemy(2, 0, 0)
        self.other = self.make_enemy(3, 5, 6)
        self.contacts = [NS(ObjectID=2), NS(ObjectID=3)]
        self.destination = NS(X=4, Y=2, Z=0)
        self.path = UCArray([self.own.TileLocation, self.destination])
        self.selected = (NS(ObjectID=20), NS(ObjectID=21))
        self.history_index = 7
        self.history = NS(GetCurrentHistoryIndex=lambda: self.history_index,
                          GetGameStateForObjectID={2: self.enemy, 3: self.other}.get)
        self.world = NS(NumRebuilds=4, GetPositionFromTileCoordinates=lambda tile: tile,
                        GetCoverTypeForTarget=lambda *args: "low", CanSeeTileToTile=Mock(return_value=True))
        self.emit = Mock()
        self.snapshot = Mock(side_effect=lambda _, contacts: contacts.extend(self.contacts))
        self.find = Mock(return_value=(True, *self.selected))
        self.route = Mock(return_value=(1, UCArray([self.enemy.TileLocation, NS(X=0, Y=1, Z=0)]),
                                      6.0, "supported", 0.0, 0.0, 0.0, "", -1))
        self.shot = Mock(return_value=1)
        self.assess = Mock(return_value=(1, 8, 0, 1))
        self.env = dict(XCOMHISTORY=self.history, XWORLD=self.world, Abs=abs, CopyTile=copy,
                        SideStep=lambda delta: -1 if delta < 0 else 1,
                        Forecast=NS(Unknown=-1, FindProbeActions=self.find, ReadDirectShot=self.shot,
                                    Assess=self.assess), Route=NS(Read=self.route),
                        OwnerPlayerID=77, Sequence=5, DetailLimit=lambda: 100, IsRecordingMission=lambda: True,
                        XComGameState_Unit=lambda unit: unit, Clamp=lambda val, lo, hi: min(max(val, lo), hi),
                        Combat=NS(IsVisibleHostile=lambda own, enemy, contacts: enemy is not None),
                        Mission=NS(GetVisibleThreats=self.snapshot, GetMeleeThreatReach=lambda foe: 0,
                                   TileDistance=lambda *args: 4, ThreatRiskAtTile=lambda *args: 0.5),
                        EnemyKnowledge=NS(KnownMarkedAimBonus=lambda unit: 0,
                                          TargetStatusWeight=lambda unit: 1, ThreatWeight=lambda foe: 2),
                        MakeVisibility=lambda: NS(bVisibleFromDefault=True),
                        Join=lambda *fields: "".join(map(str, fields)), Emit=self.emit)
        for name, args in (("NominateFlankProbeTile", "EnemyTile,TargetTile,FiringTile=None"),
                           ("DescribeFlankModifierCosts", "SolverCost,PlainCost,ModifierSum,MeasurementReason"),
                           ("DescribeFlankProbe", "UnitState,Enemy,Destination,VisibleEnemies"),
                           ("RecordMoveThreatPreviews", "UnitState,Path")):
            self.env[name] = compile_probe(name, args, self.env)

    @staticmethod
    def make_enemy(object_id, x, y):
        """Create a grounded ranged foe that can qualify for the first sample."""
        template = NS(UnitSize=1, bCanUse_eTraversal_Normal=True, bCanUse_eTraversal_Flying=False)
        return NS(ObjectID=object_id, TileLocation=NS(X=x, Y=y, Z=0),
                  IsMeleeOnly=lambda: False, GetMyTemplate=lambda: template,
                  GetMyTemplateName=lambda: "RenamedRangedEnemy")

    def parsed_probe(self):
        """Run the selected-move record path and parse its actual diagnostic fields."""
        self.env["RecordMoveThreatPreviews"](self.own, self.path)
        return [LOG.parse_record(record(i, event, fields.lstrip("|")))
                for i, ((event, fields), _) in enumerate(self.emit.call_args_list, 1)]

    def test_nominate_one_same_height_side_step(self):
        """Respect either dominant axis and preserve the original tile."""
        nominate = self.env["NominateFlankProbeTile"]
        origin = self.enemy.TileLocation
        self.assertEqual((True, NS(X=0, Y=-1, Z=0)), nominate(origin, NS(X=4, Y=-2, Z=0)))
        self.assertEqual((True, NS(X=-1, Y=0, Z=0)), nominate(origin, NS(X=-2, Y=4, Z=0)))
        self.assertEqual((True, NS(X=0, Y=1, Z=0)), nominate(origin, NS(X=4, Y=0, Z=0)))
        self.assertEqual((False, origin), nominate(origin, NS(X=4, Y=0, Z=1)))
        self.assertEqual((False, NS(X=0, Y=0, Z=0)), nominate(origin, origin))

    def test_optional_enemy_rows_leave_one_slot_for_the_move(self):
        """Two visible threats share a single remaining diagnostic slot."""
        scope = self.env["RecordMoveThreatPreviews"].__globals__
        scope["Sequence"] = 98

        def write_preview(*_):
            scope["Sequence"] += 1

        self.emit.side_effect = write_preview
        self.assertEqual([2], [r["enemy"] for r in self.parsed_probe()])
        self.assertEqual(99, scope["Sequence"])

    def test_selected_move_uses_one_contact_snapshot_and_the_same_endpoints(self):
        """The existing records carry one sample and remain parseable with the native result."""
        first, second = self.parsed_probe()
        contacts = self.snapshot.call_args.args[1]
        firing = NS(X=0, Y=1, Z=0)
        self.snapshot.assert_called_once()
        self.find.assert_called_once_with(self.own, self.enemy, 7, contacts, None, None)
        self.route.assert_called_once_with(self.own, self.enemy, 7, self.enemy.TileLocation, firing, [], 0.0, contacts,
                                           "snapshot_unconfirmed", 0.0, 0.0, 0.0, "", -1)
        self.shot.assert_called_once_with(self.own, self.enemy, self.selected[1], 7, firing, self.destination, contacts)
        self.assess.assert_called_once_with(self.own, self.enemy, *self.selected, 7, firing, self.destination,
                                           self.route.return_value[1], 6.0, 1, 1, 0, -1, contacts, -1)
        self.assertTrue(all(call.args[index] is contacts for call, index in (
            (self.find.call_args, 3), (self.route.call_args, 7),
            (self.shot.call_args, 6), (self.assess.call_args, 13))))
        self.assertEqual((2, 3), (first["enemy"], second["enemy"]))
        self.assertNotIn("flank_probe", second)
        self.assertEqual("nominal_adjacent", first["flank_probe"])
        expected = dict(flank_history=7, flank_x=0, flank_y=1, flank_z=0, flank_move_ability=20, flank_shot_ability=21,
                        flank_route_status=1, flank_route_reason="supported", flank_path_cost=6.0,
                        flank_shot_status=1, flank_assessment=1,
                        flank_ap_after_move=1, flank_shot_cover=0)
        self.assertEqual(expected, {key: first[key] for key in expected})
        self.assertNotIn("flank_modifier_solver_cost", first)
        self.assertNotIn("flank_rejected_traversal_count", first)
        native = LOG.parse_record(record(3, "chosen", "kind=move|accepted=true"))
        self.assertEqual(native["decision"], first["decision"])

    def test_distinguishes_sprint_from_blocked_shot(self):
        """A blocked shot and exhausted movement budget remain distinguishable in the log."""
        path = self.route.return_value[1]
        for cost, shot_status, ap in ((7.0, 1, 0), (6.0, 0, -1)):
            with self.subTest(cost=cost, shot=shot_status):
                self.emit.reset_mock()
                self.route.return_value = (1, path, cost, "supported", 0.0, 0.0, 0.0, "", -1)
                self.shot.return_value = shot_status
                self.assess.return_value = (0, 0, -1, ap)
                fields, _ = self.parsed_probe()
                self.assertEqual((1, cost, shot_status, 0, ap),
                                 tuple(fields[key] for key in ("flank_route_status", "flank_path_cost",
                                     "flank_shot_status", "flank_assessment", "flank_ap_after_move")))

    def test_rejected_route_reason_survives_the_existing_record(self):
        """Associate the failed route's reason with the accepted move in parsed output."""
        self.route.return_value = (-1, UCArray(), 0.0, "cost_mismatch", 0.0, 0.0, 0.0, "", -1)
        self.assess.return_value = (-1, 0, -1, -1)
        first, second = self.parsed_probe()
        chosen = LOG.parse_record(record(3, "chosen", "kind=move|accepted=true"))
        self.assertEqual((chosen["session"], chosen["decision"]), (first["session"], first["decision"]))
        self.assertEqual((-1, "cost_mismatch", 0.0),
                         (first["flank_route_status"], first["flank_route_reason"], first["flank_path_cost"]))
        self.assertNotIn("flank_route_reason", second)
        self.assertNotIn("flank_modifier_solver_cost", first)
        self.assertNotIn("flank_modifier_measurement_reason", first)

    def test_modifier_cost_fields_distinguish_unknown_from_measured_zero(self):
        """Only modifier candidates have diagnostic fields and zero can be a measured sum."""
        describe = self.env["DescribeFlankModifierCosts"]
        self.assertEqual("", describe(0, 0, 0, ""))
        self.assertEqual("|flank_modifier_solver_cost=2|flank_modifier_measurement_reason=step_path_object"
                         "|flank_modifier_plain_cost=unknown|flank_modifier_sum=unknown",
                         describe(2, 0, 0, "step_path_object"))
        self.assertEqual("|flank_modifier_solver_cost=2|flank_modifier_measurement_reason=complete"
                         "|flank_modifier_plain_cost=2|flank_modifier_sum=0", describe(2, 2, 0, "complete"))

    def test_e2e_modifier_costs_reach_report_without_a_confirmed_move(self):
        """Deliver the real reader's measurements to the parsed selected-move record."""
        fixture = route_fixture.FlankRouteTests()
        fixture.setUp()
        fixture.history_index = self.history_index
        fixture.destination = route_fixture.Tile(0, 1)
        fixture.set_route([fixture.origin, fixture.destination], cost=1.5)
        edge = fixture.geometry[fixture.origin].FloorData.Neighbors[0]
        edge.AStarG_Modifier = 0.5
        self.assess.return_value = (-1, 0, -1, -1)

        def read_route(*args):
            """Route the recorder's nominated tile through the real bounded reader."""
            self.assertEqual(fixture.history_index, args[2])
            self.assertEqual(fixture.destination, route_fixture.Tile(args[4].X, args[4].Y, args[4].Z))
            return fixture.read(history=args[2], diagnostics=True)

        self.route.side_effect = read_route
        for solver_cost, traversals, plain, modifier, reason in (
                (1.5, ["normal"], 1.0, 0.5, "complete"), (1.0, ["normal"], 1.0, 0.5, "complete"),
                (1.5, ["climb"], "unknown", "unknown", "step_traversal_type"),
                (1.5, [], "unknown", "unknown", "step_traversal_count"),
                (1.5, ["normal", "climb"], "unknown", "unknown", "step_traversal_count")):
            with self.subTest(solver_cost=solver_cost, traversals=traversals):
                fixture.native_cost = solver_cost
                edge.TraversalTypes = UCArray(traversals)
                self.emit.reset_mock()
                fixture.solver.reset_mock()
                first, second = self.parsed_probe()
                self.assertEqual((-1, "step_cost_modifier", 0.0, -1),
                                 tuple(first[key] for key in ("flank_route_status", "flank_route_reason",
                                     "flank_path_cost", "flank_ap_after_move")))
                self.assertEqual((solver_cost, plain, modifier, reason),
                                 tuple(first[key] for key in ("flank_modifier_solver_cost",
                                     "flank_modifier_plain_cost", "flank_modifier_sum",
                                     "flank_modifier_measurement_reason")))
                self.assertNotIn("flank_modifier_solver_cost", second)
                self.assertNotIn("flank_modifier_measurement_reason", second)
                self.assertNotIn("flank_rejected_traversal_count", second)
                if reason == "complete":
                    self.assertNotIn("flank_rejected_traversal_count", first)
                else:
                    self.assertEqual(len(traversals), first["flank_rejected_traversal_count"])
                self.assertEqual((0.0, -1), self.assess.call_args.args[8:10])
                fixture.solver.assert_called_once()

    def test_culls_early_failures_before_reading_any_route(self):
        """Concealment, missing line and unsupported templates do not probe more contacts."""
        for concealed, line, expected in ((True, True, None), (False, False, None),
                                          (False, True, "unsupported_actions")):
            with self.subTest(concealed=concealed, line=line):
                self.emit.reset_mock()
                self.find.reset_mock()
                self.own.IsConcealed.return_value = concealed
                self.world.CanSeeTileToTile.return_value = line
                self.find.return_value = (False, None, None)
                first, second = self.parsed_probe()
                self.assertEqual(expected, first.get("flank_probe"))
                self.assertNotIn("flank_probe", second)
                self.assertEqual(int(expected is not None), self.find.call_count)
                self.route.assert_not_called()

    def test_discard_results_after_world_or_history_changes(self):
        """The recorder emits only a stale marker if the readers lose their common frame."""
        for index, world in ((8, 4), (7, 5)):
            with self.subTest(index=index, world=world):
                self.emit.reset_mock()
                self.history_index, self.world.NumRebuilds = 7, 4
                self.route.return_value = (-1, UCArray(), 0.0, "step_cost_modifier", 1.5, 0.0, 0.0,
                                           "step_traversal_count", 0)

                def advance_frame(*args):
                    """Simulate a snapshot invalidation during the final native read."""
                    self.history_index, self.world.NumRebuilds = index, world
                    return (1, 8, 0, 1)

                self.assess.side_effect = advance_frame
                first, second = self.parsed_probe()
                self.assertEqual({"flank_probe": "stale"},
                                 {key: value for key, value in first.items() if key.startswith("flank_")})
                self.assertNotIn("flank_probe", second)
