"""#398. Follow a cloud exit from the native path offers into the squad comparison."""
from decision_flow import decision_flow
from types import SimpleNamespace as NS
from unittest.mock import Mock
import os
from pathlib import Path
import unittest

import test_poison_exit_comparison as exits
from test_reload_reserve_v58 import bind_movement_points
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CLASSES, RouteCandidateArray, compile_fragment
from test_ui_gating import function_body


CONTROLLER = (CLASSES / "APX_Controller.uc").read_text(encoding="utf-8-sig")


def enable_move_cost(f):
    """Use actual typed AP consumption on a copy, with a native move offer and cost callback."""
    cost = exits.cost(1)
    cost.bFreeCost = False
    cost.ConsumeAllPoints = Mock(return_value=False)
    f.own.FindAbility = lambda name: NS(ObjectID=203 if name == "StandardMove" else 0)
    f.history.objects[203] = NS(GetMyTemplate=lambda: NS(AbilityCosts=UCArray([cost])))
    _, blue = bind_movement_points(dict(f.env, MakePoints=RouteCandidateArray))

    def apply(unit, points):
        """Forward the out parameter while preserving the original AP array."""
        ok, remaining = blue(unit, points)
        points[:] = remaining
        return ok

    f.env["ActionPointsAfterBlueMove"] = apply
    f.bind_readers()
    f.bind_search()
    return cost


def details(marker, kind):
    """Read the actual emitted fields and fail on duplicate keys or markers."""
    marker.assert_called_once()
    observed, text = marker.call_args.args
    assert observed == kind
    fields = dict(pair.split("=") for pair in text.split())
    assert len(fields) == len(text.split())
    return fields


def controller(f, alternative, first=True, other_exit=None, recording=True, current=True):
    """Run the planner and actual MakeDecision comparison fragments with controlled action scores."""
    source = decision_flow(CONTROLLER)
    start = source.index('if (TraceCandidateAction(UnitState, "combat"')
    combat = source[start:source.index("if (MeleeContactEvidence", start)].rstrip().removesuffix("}")
    start = source.index("if (class'APX_MissionPlanner'.static.ChoosePoisonEscape(")
    exit_body = source[start:source.index("if (ControlledGrenades == none", start)]
    exit_body = exit_body.replace(
        "if (class'APX_MissionPlanner'.static.ChoosePoisonEscape(UnitState, CandidatePath, Score, MissionRecorder)",
        "Found, CandidatePath, Score = ChoosePoisonEscape(UnitState, CandidatePath, MissionRecorder); if (Found")
    move = compile_fragment("CanUseMove", "UnitState,Path,bEmergencyRevisit=False",
                            function_body(CONTROLLER, "CanUseMove"), f.env)
    ally = NS(ObjectID=12)
    f.history.objects[207] = NS(OwnerStateObject=NS(ObjectID=12), GetMyTemplateName=lambda: "Alternative")
    offer = NS(AbilityObjectRef=NS(ObjectID=207), AvailableCode="AA_Success",
               AvailableTargets=UCArray([NS(PrimaryTarget=NS(ObjectID=21))]))
    can = function_body(CONTROLLER, "CanUseAction").replace(
        "for (Index = 0; Index < ActionUses.Length; ++Index)", "for Index in range(ActionUses.Length)")
    can = can.replace("class'APX_MissionPlanner'.static.", "").replace(
        "class'APX_CombatPlanner'.default.", "")
    env = dict(f.env, bSquadOverwatchSafe=True, ActionUses=UCArray(), TargetReview=None,
               CanUseMove=move, MissionRecorder=f.recorder, TraceCandidateAction=lambda *_: True,
               TraceCandidateMove=Mock(return_value=True), Candidate=offer, TargetIndex=0, Ally=ally)
    env["CanUseAction"] = compile_fragment("CanUseAction", "UnitState,Action,TargetIndex", can, env)
    combat = "UnitState = Ally; Score = OtherScore;" + combat
    other = "UnitState = Ally; CandidatePath = UCArray();" + exit_body
    exit_body = "UnitState = Soldier; CandidatePath = UCArray();" + exit_body
    if other_exit is not None:
        env["OtherExit"] = other_exit
        env["SecondPath"] = UCArray([exits.tile(14), exits.tile(15)])
        other = other.replace("ChoosePoisonEscape(UnitState, CandidatePath, MissionRecorder)",
                              "(true, SecondPath, OtherExit)")
        combat = other + combat
    if not recording:
        env["MissionRecorder"] = None
    env["IsCurrentAidDecision"] = lambda _: current
    env["FocusHistoryIndex"] = f.history.index
    env["DescribePoisonChoice"] = compile_fragment("DescribePoisonChoice",
        "Offers,ExitUnitID,ExitScore,WinnerID,WinnerScore,bMove,bArea,MovePlanner",
        function_body(CONTROLLER, "DescribePoisonChoice"), env)
    f.recorder.QueueRoutineOverwatchMarker = Mock()
    start = ('PoisonExitOffers = 0; PoisonExitUnitID = 0; PoisonExitScore = 0;'
             'BestScore = -10000; BestUnit = none; BestPath = UCArray(); BestLocations = UCArray();'
             'BestMovePlanner = ""; bHavePlan = false; bMove = false; bArea = false;')
    compare = (exit_body + combat) if first else (combat + exit_body)
    record = source[source.index("if (PoisonExitOffers > 0"):source.index("if (RegenReview != none)")]
    finish = record + 'return (BestUnit.ObjectID, bMove, BestScore);'
    run = compile_fragment("Choose", "Soldier,OtherScore", start + compare + finish, env)
    f.recorder.Marker.reset_mock()
    result = run(f.own, alternative)
    traced = env["TraceCandidateMove"].call_args
    return result, traced.args if traced else None


class ExitComparison(unittest.TestCase):
    """Two legal blue routes with different melee costs and an independent squad action."""

    def setUp(self):
        """Use the integrated poison reader, own AP, remote line, enemy profile and route fixture."""
        self.f = exits.PoisonExitTests()
        self.f.setUp()
        self.move = enable_move_cost(self.f)

    def test_squad_compares_the_rank_of_the_selected_tile(self):
        """The lower pressure path wins locally, but its corrected value still loses to 60."""
        f = self.f
        for reverse in (False, True):
            if reverse:
                f.routes = dict(reversed(list(f.routes.items())))
            for first in (True, False):
                with self.subTest(reverse=reverse, first=first):
                    winner, (_, path, score) = controller(f, 60, first)
                    self.assertEqual(11, path[-1].X)
                    self.assertEqual((12, False, 60), winner)
                    self.assertAlmostEqual(73.1 - 24*(1-0.3*12/14), score)
                    candidate = details(f.recorder.Marker, "poison_exit_candidate")
                    chosen = details(f.recorder.QueueRoutineOverwatchMarker, "poison_exit_choice")
                    self.assertAlmostEqual(73.1, float(candidate["base_score"]))
                    for value in (candidate["score"], candidate["exit_rank"], chosen["exit_score"]):
                        self.assertAlmostEqual(score, float(value))
                    self.assertEqual(("11", "12", "other_higher", "action"),
                                     tuple(chosen[k] for k in ("exit_unit", "winner_unit", "comparison", "selected")))

    def test_two_soldiers_and_urgent_action_in_either_order(self):
        """Compare a second checked exit with both the higher base and the lower adjusted value."""
        f = self.f
        for first in (False, True):
            for other, action, actor, score in ((63, 54, 12, 63), (51, 54, 11, 55.2714285714),
                                                (63, 118, 12, 118)):
                with self.subTest(first=first, other=other, action=action):
                    result, _ = controller(f, action, first, other)
                    self.assertEqual((actor, score != 118), result[:2])
                    self.assertAlmostEqual(score, result[2])
                    chosen = details(f.recorder.QueueRoutineOverwatchMarker, "poison_exit_choice")
                    self.assertEqual("2", chosen["offers"])
                    self.assertEqual("12" if other == 63 else "11", chosen["exit_unit"])
                    self.assertEqual(str(actor), chosen["winner_unit"])
                    self.assertEqual("other_higher" if score == 118 else "exit_selected", chosen["comparison"])
                    self.assertEqual("action" if score == 118 else "poison_escape", chosen["selected"])
                    self.assertAlmostEqual(score, float(chosen["winner_score"]))

    def test_cost_then_remote_lane_then_actual_native_offer(self):
        """Check the two-point shot, cheaper one, blocked and unknown geometry, and no AP left."""
        f = self.f
        snapshot = list(f.own.ActionPoints)
        f.risks.update({5: 10, 8: 10, 11: 10})
        f.attack.AbilityCosts = UCArray([exits.cost(2)])
        f.rejected.add(5)
        for lane in (1, 0, -1):
            with self.subTest(lane=lane):
                f.lost_lanes = {11} if lane == 0 else set()
                f.visibility.GetVisibilityInfoFromRemoteLocation.side_effect = (
                    f.remote if lane >= 0 else lambda *_: False)
                result, (_, _, score) = controller(f, 69)
                evidence = details(f.recorder.Marker, "poison_exit_candidate")
                self.assertEqual(("45", "21", "24", str(lane)),
                                 tuple(evidence[k] for k in ("attack_now", "attack_after_ap",
                                                             "lost_attack_ap_value", "remote_lane")))
                self.assertAlmostEqual(73.1, float(evidence["base_score"]))
                self.assertAlmostEqual(73.1 - float(evidence["lane_penalty"]), score)
                self.assertEqual(lane != 0, result[1])
                self.assertEqual(snapshot, f.own.ActionPoints)
        for mode in ("consume_all", "unavailable", "wrong_type"):
            self.move.ConsumeAllPoints.return_value = mode == "consume_all"
            f.offers[1].AvailableCode = "AA_Cooldown" if mode == "unavailable" else "AA_Success"
            if mode == "wrong_type":
                f.pistol.GetMyTemplate().AbilityCosts[0].AllowedTypes = UCArray(["special"])
            f.visibility.GetVisibilityInfoFromRemoteLocation.reset_mock()
            result, (_, _, score) = controller(f, 69)
            evidence = details(f.recorder.Marker, "poison_exit_candidate")
            self.assertEqual("0.0", evidence["attack_after_ap"])
            self.assertAlmostEqual(62.6, score)
            self.assertFalse(result[1])
            self.assertEqual(snapshot, f.own.ActionPoints)
            f.visibility.GetVisibilityInfoFromRemoteLocation.assert_not_called()

    def test_poison_status_and_cloud_are_separate(self):
        """A longer clock does not multiply the one possible tick or clear the effect on exit."""
        f = self.f
        for remaining in (1, 4):
            f.effect.iTurnsRemaining = remaining
            result, _ = controller(f, 60)
            self.assertFalse(result[1])
            evidence = details(f.recorder.Marker, "poison_exit_candidate")
            self.assertEqual(("turns", str(remaining), "1"),
                             tuple(evidence[k] for k in ("poison_clock", "poison_remaining", "possible_tick")))
            self.assertEqual(remaining, f.effect.iTurnsRemaining)
        f.poisoned.clear()
        self.assertEqual(((12, False, 60), None), controller(f, 60))
        f.recorder.Marker.assert_not_called()
        f.recorder.QueueRoutineOverwatchMarker.assert_not_called()
        f.poisoned.add(8)
        f.effect.bRemoved = True
        result, _ = controller(f, 60)
        evidence = details(f.recorder.Marker, "poison_exit_candidate")
        self.assertEqual(("absent", "-1", "possible"),
                         (evidence["poison_clock"], evidence["possible_tick"], evidence["reapplication"]))
        self.assertTrue(result[1])
        self.assertNotIn("poison_remaining", evidence)

    def test_enemy_must_have_a_paid_strike_after_approach(self):
        """The same stationary two-point strike no longer reaches either exit after moving."""
        f = self.f
        f.risks.update({5: 10, 8: 10, 11: 10})
        for cost, expected, endpoint in ((1, False, 11), (2, True, 5)):
            f.attack.AbilityCosts = UCArray([exits.cost(cost)])
            result, (_, path, _) = controller(f, 60)
            self.assertEqual(expected, result[1])
            self.assertEqual(endpoint, path[-1].X)
            evidence = details(f.recorder.Marker, "poison_exit_candidate")
            self.assertEqual("outside_sample" if expected else "cached_cost", evidence["approach"])
            self.assertEqual(0 if expected else 14, float(evidence["move_budget"]))
        self.assertEqual(exits.tile(0), f.enemy.TileLocation)
        self.assertEqual(exits.tile(8), f.own.TileLocation)

    def test_only_route_keeps_constructive_floor_after_safety(self):
        """A soft cost cannot erase the last useful route, rescue a veto or change a stronger priority."""
        f = self.f
        f.other_hazards.add(10)
        f.rifle.score = 182
        result, (_, path, _) = controller(f, 2)
        self.assertEqual(5, path[-1].X)
        self.assertEqual((11, True, 3.0), result)
        fields = details(f.recorder.Marker, "poison_exit_candidate")
        self.assertAlmostEqual(4.85, float(fields["base_score"]))
        self.assertLess(float(fields["exit_rank"]), 0)
        self.assertEqual(3, float(fields["score"]))
        self.assertEqual((12, False, 120), controller(f, 120)[0])
        f.other_hazards.add(6)
        self.assertEqual(((12, False, 2), None), controller(f, 2))
        f.recorder.Marker.assert_not_called()
        f.recorder.QueueRoutineOverwatchMarker.assert_not_called()

    def test_replaced_frame_and_optional_recorder(self):
        """Never keep a stale proposal or emit a cross-frame comparison. Logging cannot affect rank."""
        f = self.f
        expected, _ = controller(f, 48)
        self.assertEqual(expected, controller(f, 48, recording=False)[0])
        f.recorder.Marker.assert_not_called()
        f.recorder.QueueRoutineOverwatchMarker.assert_not_called()
        controller(f, 48, current=False)
        f.recorder.QueueRoutineOverwatchMarker.assert_not_called()

        def swap(dest, path):
            """Rewind to a new frame at the same numeric history index during path building."""
            f.frame = object()
            return f.build(dest, path)

        f.own_cache.BuildPathToTile.side_effect = swap
        self.assertEqual(((12, False, 48), None), controller(f, 48))
        f.recorder.Marker.assert_not_called()
        f.recorder.QueueRoutineOverwatchMarker.assert_not_called()
        f.history.objects[11] = None
        self.assertEqual((False, [], -10000), f.choose())

    def test_reason_does_not_infer_execution_or_priority(self):
        """Ties and later replacements are labelled using final selection and actual scores."""
        describe = compile_fragment("DescribePoisonChoice",
            "Offers,ExitUnitID,ExitScore,WinnerID,WinnerScore,bMove,bArea,MovePlanner",
            function_body(CONTROLLER, "DescribePoisonChoice"), {})
        self.assertIn("selected=area comparison=equal_score", describe(1, 11, 50, 12, 50, False, True, ""))
        self.assertIn("selected=rescue comparison=lower_score_selected",
                      describe(1, 11, 50, 11, 48, True, False, "rescue"))

    def test_blocked_primary_only_retains_a_verified_second_offer(self):
        """Do not charge twice for the two-point shot or value a blocked cheaper shot as available."""
        f = self.f
        f.risks.update({5: 10, 8: 10, 11: 10})
        f.attack.AbilityCosts = UCArray([exits.cost(2)])
        f.other_hazards.add(6)
        f.pistol.GetMyTemplate().AbilityTargetStyle.ValidatePrimaryTargetOptionFromRemoteLocation.return_value = False
        result, (_, _, score) = controller(f, 67)
        self.assertAlmostEqual(62.6, score)
        self.assertFalse(result[1])
        backup = f.shot(208, 1, 16)
        for reverse in (False, True):
            if reverse:
                f.offers.reverse()
            for visible in (True, False):
                with self.subTest(reverse=reverse, visible=visible):
                    backup.GetMyTemplate().AbilityTargetStyle.ValidatePrimaryTargetOptionFromRemoteLocation.return_value = visible
                    f.visibility.GetVisibilityInfoFromRemoteLocation.reset_mock()
                    result, (_, _, score) = controller(f, 67)
                    evidence = details(f.recorder.Marker, "poison_exit_candidate")
                    self.assertEqual("0", evidence["remote_lane"])
                    self.assertEqual("16", evidence["backup_after_ap"])
                    self.assertEqual(str(int(visible)), evidence["backup_lane"])
                    self.assertEqual(visible, result[1])
                    self.assertAlmostEqual(62.6 + (8 if visible else 0), score)
                    self.assertLessEqual(f.visibility.GetVisibilityInfoFromRemoteLocation.call_count, 4)
        backup.GetMyTemplate().AbilityTargetStyle.ValidatePrimaryTargetOptionFromRemoteLocation.return_value = True
        f.pistol.GetMyTemplate().AbilityTargetStyle.ValidatePrimaryTargetOptionFromRemoteLocation.return_value = True
        f.visibility.GetVisibilityInfoFromRemoteLocation.reset_mock()
        _, (_, _, score) = controller(f, 67)
        self.assertAlmostEqual(73.1, score)
        # Both endpoints are scored before the full path check rejects the one crossing tile 6.
        calls = f.visibility.GetVisibilityInfoFromRemoteLocation.call_args_list
        self.assertEqual([5, 11], sorted(c.args[1].X for c in calls))

    def test_duplicates_unavailable_and_stale_backup_are_ignored(self):
        """A duplicated primary cannot occupy both slots and cache failure clears all offers."""
        f = self.f
        f.offers.append(f.offers[1])
        backup = f.shot(208, 1, 16)
        read = f.env["GetMoveAttackOptions"]
        refs = UCArray([NS(ObjectID=21)])
        self.assertEqual((45, 21, f.pistol, f.enemy, 16, backup, f.enemy), read(f.own, refs))
        f.offers[-1].AvailableCode = "AA_Cooldown"
        self.assertEqual((45, 21, f.pistol, f.enemy, 0, None, None), read(f.own, refs))
        f.rules.GetGameRulesCache_Unit.side_effect = None
        f.rules.GetGameRulesCache_Unit.return_value = False
        self.assertEqual((0, 0, None, None, 0, None, None), read(f.own, refs))

    def test_lost_lane_cannot_add_value_and_unknown_is_not_a_confirmed_block(self):
        """Score only the difference to a supported backup and never gain utility from losing LOS."""
        rank = self.f.env["PoisonExitRank"]
        for primary, backup in ((21, 0), (21, 16), (21, 21), (0, 0), (70, 18)):
            with self.subTest(primary=primary, backup=backup):
                self.assertEqual(60, rank(70, 10, primary, 1, backup, 1))
                self.assertEqual(60 - (primary-backup)*0.5, rank(70, 10, primary, 0, backup, 1))
                for lane in (-1, 0):
                    self.assertEqual(60-primary*0.5, rank(70, 10, primary, 0, backup, lane))
                self.assertLessEqual(rank(70, 10, primary, -1, backup, 1), 60)
                self.assertGreaterEqual(rank(70, 10, primary, -1, backup, 1),
                                        rank(70, 10, primary, 0, backup, 1))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativeExitContracts(unittest.TestCase):
    """Check stock movement, attack cost sources, cloud and effect duration separately."""

    def sdk(self, name):
        """Read one privately installed WOTC class for the exercised native contracts."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        return (root / (name + ".uc")).read_text(encoding="cp1252")

    def test_cloud_duration_does_not_determine_poison_duration(self):
        """The world tile and refreshed unit status have distinct clocks and shedding is possible."""
        cloud = self.sdk("X2Effect_ApplyPoisonToWorld")
        self.assertIn("GetTileEnteredEffects()", cloud)
        self.assertIn("static.CreatePoisonedStatusEffect()", cloud)
        self.assertIn("InitialTileData.NumTurns = GetTileDataNumTurns()", cloud)
        self.assertIn("return default.Duration", function_body(cloud, "GetTileDataNumTurns"))
        status = function_body(self.sdk("X2StatusEffects"), "CreatePoisonedStatusEffect")
        for field in ("eDupe_Refresh", "default.POISONED_TURNS", "eGameRule_PlayerTurnBegin",
                      "default.POISONED_PER_TURN_SHED", "ApplyOnTick.AddItem(DamageEffect)",
                      "default.POISONED_DAMAGE", "eStat_Mobility", "eStat_Offense"):
            self.assertIn(field, status)

    def test_typical_weapon_cost_and_residual_action(self):
        """The stock long shot uses the equipped template, a secondary shot its own cost class."""
        offers = self.sdk("X2Ability_WeaponCommon")
        long_shot = function_body(offers, "Add_SniperStandardFire")
        self.assertIn("ActionPointCost.bAddWeaponTypicalCost = true", long_shot)
        template = function_body(self.sdk("X2Item_DefaultWeapons"), "CreateTemplate_SniperRifle_Conventional")
        self.assertIn("Template.iTypicalActionCost = 2", template)
        cheap = function_body(offers, "Add_PistolStandardShot")
        self.assertIn("ActionPointCost.iNumPoints = 1", cheap)
        self.assertIn("X2AbilityCost_QuickdrawActionPoints", cheap)
        self.assertIn("extends X2AbilityCost_ActionPoints", self.sdk("X2AbilityCost_QuickdrawActionPoints"))
        cost = self.sdk("X2AbilityCost_ActionPoints")
        self.assertIn("iTypicalActionCost", function_body(cost, "GetPointCost"))
        self.assertIn("NumActionPoints(AllowedTypes[i])", function_body(cost, "CanAfford"))
        self.assertIn("ValidatePrimaryTargetOptionFromRemoteLocation(", self.sdk("X2AbilityTarget_Single"))
        self.assertIn("StandardActionsPerTurn=2", self.sdk("X2CharacterTemplateManager"))
        self.assertIn("int MovementRangeAdjustment;", self.sdk("X2AbilityTarget_MovingMelee"))
