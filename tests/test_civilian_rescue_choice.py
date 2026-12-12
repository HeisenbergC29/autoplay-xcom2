"""Exercise the actual rescue/attack ranking with current native state and route doubles."""

from copy import copy
from math import dist, sqrt
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_release_attack as combat
import test_reload_reserve_v58 as reload
from test_precontact_poison import Vector
from test_routine_contact_budget_v55 import RouteCandidateArray
import test_civilian_rescue_pressure as stock
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function

MISSION = stock.CLASSES / "APX_MissionPlanner.uc"


def tile(x, y=0, z=1):
    """Provide one tile with independently configurable floor height."""
    return NS(X=x, Y=y, Z=z)


def distance(first, second):
    """Use the planner's tile units in the native positioning fixture."""
    return dist((first.X, first.Y, first.Z * 0.5), (second.X, second.Y, second.Z * 0.5))


class CivilianChoiceTests(unittest.TestCase):
    """Run the read-only roster, native path ranking, and normal controller comparison."""

    def setUp(self):
        """Create an open Sweep and rescue objective, native counter and visible markers."""
        self.observer = stock.CivilianRescuePressureTests()
        self.observer.setUp()
        self.history = self.observer.history
        self.battle = self.history.battles[0]
        self.battle.MapData.ActiveMission.MissionObjectives[0].bIsTacticalObjective = True
        self.history.lists = [stock.objective_list(stock.counter(have=0, available=6))]
        self.history.units = {}
        self.history.spawners = UCArray()
        self.history.GetGameStateForObjectID = self.history.units.get
        self.full_intel = NS(EnableFullIntel=True)
        self.visible = {20, 21}
        self.first = self.unit(20, tile(6))
        self.second = self.unit(21, tile(0, 7))
        self.hostile = self.unit(10, tile(8), "Alien")
        self.history.units.update((unit.ObjectID, unit) for unit in (self.first, self.second, self.hostile))
        self.waypoints = {}
        self.hazards = []
        self.exposure = {}
        self.cache = NS(UpdateTileCacheIfNeeded=Mock(),
                        GetClosestReachableDestination=Mock(side_effect=self.closest),
                        IsTileReachable=lambda dest: self.find_path(dest) is not None,
                        GetPathCostToTile=lambda dest: self.find_path(dest)[1],
                        BuildPathToTile=self.build_path)
        self.soldier = NS(ObjectID=1, TileLocation=tile(0), IsAbleToAct=lambda: True,
                          GetVisualizer=lambda: NS(m_kReachableTilesCache=self.cache, GetMobility=lambda: 8.0))
        self.env = dict(self.observer.helpers, XCOMHISTORY=self.history,
                        XWORLD=NS(IsTileOutOfRange=lambda _:False), FullIntelDefaults=self.full_intel,
                        FullIntel=NS(CanPlanAtTile=lambda *_: True), Rescue=None,
                        eTeam_Neutral="Neutral", eTeam_XCom="XCom",
                        Visibility=NS(IsUnitVisibleToLocalPlayer=lambda oid, _:oid in self.visible),
                        Mission=NS(TileDistance=distance), TileDistance=distance,
                        XComGameState_Unit=lambda obj:obj, XGUnit=lambda obj:obj, copy=copy,
                        FMax=max, FMin=min, Min=min, Max=max, float=float, INDEX_NONE=-1,
                        WORLD_StepSize=96.0, HasLegalMove=lambda _:True,
                        ActionPointsAfterBlueMove=lambda *_:(True, UCArray(["standard"])),
                        IsKnownCombatTile=lambda _: True, IsSupportedAdvanceDestination=lambda *_:True,
                        NearestSupportDistance=lambda *_: 3.0,
                        Hazard=NS(HasBlockingHazard=lambda _, dest:dest in self.hazards),
                        Concealment=NS(InspectPathRisk=lambda *_:False),
                        Cover=NS(InspectRiskAtTile=lambda _unit, _tile, _enemies, budget:(0.0, budget-1)),
                        GetVisibleThreats=lambda _:UCArray(), GetMeleeThreatReaches=lambda *_:None,
                        GetThreatWeights=lambda *_:None,
                        ExposureRisk=lambda _unit, dest, *_:self.exposure.get((dest.X, dest.Y, dest.Z), 0.0))
        for name, args in (
                ("RescueMargin", "Pressure,Required,Rescued,Available"),
                ("IsVisibleRescueCivilian", "UnitState"),
                ("CanCompareFinalEnemy", "History,BattleData"),
                ("ReadRescueOptions", "History,HistoryIndex,BattleData,Civilians,CivilianTiles"),
                ("IsNearRescueCivilian", "Enemy,CivilianTiles")):
            self.env[name] = self.bind(stock.SOURCE, name, args)
        self.env["Rescue"] = NS(IsVisibleRescueCivilian=self.env["IsVisibleRescueCivilian"])
        for name, args in (
                ("ScoreCivilianApproach", "Margin,Progress,bReachesRing,Cost,ExtraRisk,RetainedAP"),
                ("NearestRescueCivilian", "Origin,Civilians,Probed"),
                ("CheckTimedObjectPath", "Soldier,Path,RemainingConcealmentChecks,RemainingTempoCoverChecks"),
                ("ScoreCivilianPath", "Soldier,Visualizer,Civilian,bShort,Margin,RetainedAP,StartSupport,RemainingConcealment,RemainingCover,Path"),
                ("ChooseCivilianMove", "Soldier,Civilians,Margin,HistoryIndex,RemainingProbes,RemainingConcealment,RemainingCover,Result")):
            self.env[name] = self.bind(MISSION, name, args)

    @staticmethod
    def unit(oid, where, team="Neutral"):
        """Supply a native candidate with visible locations handled independently."""
        return NS(ObjectID=oid, GetTeam=lambda:team, IsEnemyTeam=lambda _: team == "Alien",
                  IsCivilian=lambda:team == "Neutral", IsAlive=Mock(return_value=True),
                  IsIncapacitated=Mock(return_value=False), bRemoved=False, bRemovedFromPlay=False,
                  TileLocation=where, RescueRingRadius=3 * 96.0,
                  GetReference=lambda:combat.ref(oid), GetMyTemplate=lambda:NS(bIsCosmetic=False))

    def closest(self, goal):
        """Return the endpoint offered by the native cache for the given query."""
        return self.waypoints.get((goal.X, goal.Y, goal.Z), (self.soldier.TileLocation, 0, ()))[0]

    def find_path(self, destination):
        """Resolve the route indexed by endpoint in the native fixture."""
        return next((entry for entry in self.waypoints.values() if entry[0] == destination), None)

    def build_path(self, destination):
        """Return the path and cost-independent success flag offered by native code."""
        entry = self.find_path(destination)
        return bool(entry and entry[2]), UCArray(entry[2] if entry else ())

    def add_path(self, goal, destination, cost, *intervening):
        """Configure one native query and its complete route."""
        self.waypoints[goal.X, goal.Y, goal.Z] = (
            destination, cost, [self.soldier.TileLocation, *intervening, destination])

    def bind(self, source, name, args):
        """Translate native constants, iteration, and explicit output arguments."""
        body = function_body(source.read_text(encoding="utf-8-sig"), name)
        # This fixture supplies the per-step risk double independently of cached geometry.
        body = body.replace(", ExplosionSnapshot)", ")")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.", "Visibility.")
        body = body.replace("class'APX_CivilianRescueKnowledge'.static.", "Rescue.")
        body = body.replace("class'APX_FullIntel'.default.", "FullIntelDefaults.")
        body = body.replace("class'APX_FullIntel'.static.", "FullIntel.")
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("class'XComWorldData'.const.WORLD_StepSize", "WORLD_StepSize")
        for cls, bucket, variable in (("XComGameState_Unit", "units.values()", "UnitState"),
                                      ("XComGameState_AIReinforcementSpawner", "spawners", "Spawner")):
            body = body.replace(f"foreach History.IterateByClassType(class'{cls}', {variable})",
                                f"for {variable} in History.{bucket}")
        loops = {
            "Index = 0; Index < BattleData.MapData.ActiveMission.MissionObjectives.Length; ++Index":
                "Index in range(BattleData.MapData.ActiveMission.MissionObjectives.Length)",
            "Step = 1; Step < Path.Length; ++Step": "Step in range(1, Path.Length)",
            "Probe = 0; Probe < 2 && RemainingProbes > 0 && RemainingCover > 0; ++Probe": "Probe in range(2)",
            "Branch = 0; Branch < 2 && RemainingProbes > 0 && RemainingCover > 0; ++Branch": "Branch in range(2)",
        }
        for loop, replacement in loops.items():
            native = f"for ({loop})"
            body = body.replace(native, f"for {replacement}")
        if name == "ChooseCivilianMove":
            body = re.sub(r"(for (?:Branch|Probe) in range\(2\)\s*\{)",
                          r"\1 if (RemainingProbes <= 0 || RemainingCover <= 0) break;", body)
        body = body.replace("--RemainingProbes;", "RemainingProbes -= 1;")
        body = body.replace("Goal = Civilian.TileLocation;", "Goal = copy(Civilian.TileLocation);")
        body = body.replace(") / 2;", ") // 2;")
        body = body.replace("Result = Path;", "Result = UCArray(Path);")
        if name == "ReadRescueOptions":
            body = "Inspected = HostileCount = 0;" + body
            body = re.sub(r"Pressure = ReadRescuePressure\((.*?)\);",
                          "Pressure, Phase, Required, Rescued, Available, Lost, Remaining, Reason = "
                          "ReadRescuePressure(History, HistoryIndex, 0, 0, 0, 0, 0, 0, '');", body, flags=re.S)
            body = re.sub(r"return (true|false);", r"return (\1, Margin, LastHostileID, Evidence);", body)
            body = re.sub(r"Evidence = ([^;]*[@$][^;]*);",
                          lambda match: "Evidence = " + " + ".join(
                              "str(" + part.strip() + ")" if i % 2 == 0 else
                              ("' '" if part == "@" else "''")
                              for i, part in enumerate(re.split(r"([@$])", match[1]))) + ";", body)
        if name == "NearestRescueCivilian":
            body = "Nearest = none;" + body
        if name == "CheckTimedObjectPath":
            body = "ConcealmentReason = ''; Reaches = UCArray(); Weights = UCArray();" + body.replace("GetVisibleThreats(Soldier, KnownEnemies);",
                                "KnownEnemies = GetVisibleThreats(Soldier);")
            body = body.replace("|| class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(\n"
                                "                Soldier, Path[Step], KnownEnemies, RemainingTempoCoverChecks) > 0.0",
                                "")
            body = body.replace("StepRisk = ExposureRisk", "CoverRisk, RemainingTempoCoverChecks = Cover.InspectRiskAtTile(Soldier, Path[Step], KnownEnemies, RemainingTempoCoverChecks);"
                                "if (CoverRisk > 0.0) return false; StepRisk = ExposureRisk")
            body = re.sub(r"return (true|false);",
                          r"return (\1, ExtraRisk, RemainingConcealmentChecks, RemainingTempoCoverChecks);", body)
        if name == "ScoreCivilianPath":
            body = body.replace("if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, Path) ||",
                                "Built, Path = Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile); if (!Built ||")
            body = body.replace("|| !CheckTimedObjectPath(Soldier, Path, ExtraRisk, RemainingConcealment, RemainingCover)",
                                "")
            body = body.replace("Score = ScoreCivilianApproach", "Safe, ExtraRisk, RemainingConcealment, RemainingCover = "
                                "CheckTimedObjectPath(Soldier, Path, RemainingConcealment, RemainingCover);"
                                "if (!Safe) return false; Score = ScoreCivilianApproach")
            body = re.sub(r"return (false|Score > 0.0);",
                          r"return (\1, RemainingConcealment, RemainingCover, Path, Score);", body)
        if name == "ChooseCivilianMove":
            body = body.replace("|| !ActionPointsAfterBlueMove(Soldier, RemainingPoints)", "")
            body = body.replace("Visualizer = XGUnit", "Affordable, RemainingPoints = ActionPointsAfterBlueMove(Soldier);"
                                "if (!Affordable) return false; Visualizer = XGUnit")
            body = body.replace("if (!ScoreCivilianPath(", "Found, RemainingConcealment, RemainingCover, Path, CandidateScore = ScoreCivilianPath(")
            body = body.replace("RemainingCover, Path, CandidateScore))", "RemainingCover, Path); if (!Found)")
            body = re.sub(r"return (.*?)\;", r"return (\1, RemainingProbes, RemainingConcealment, RemainingCover, Result, Score, CivilianID);",
                          body)
        return compile_fragment(name, args, body, self.env)

    def options(self):
        """Return the outcome and matching recognized civilians from one decision."""
        civilians, tiles = UCArray(), UCArray()
        result = self.env["ReadRescueOptions"](self.history, self.history.index, self.battle, civilians, tiles)
        return (*result, civilians, tiles)

    def compare(self, combat_score, medical=None, competing=None, can_use_action=lambda *_: True):
        """Use the actual controller block and optionally the full #294 medical comparator."""
        allowed, margin, _, _, civilians, _ = self.options()
        body = function_body(combat.CONTROLLER.read_text(encoding="utf-8-sig"), "MakeDecision")
        start = body.index("if (CivilianMargin >= 0 && BestScore < 107.0")
        end = body.index("if (ChooseCompetitiveReposition", start)
        step = body[start:end].replace(
            "if (CivilianMargin >= 0 && BestScore < 107.0\n"
            "            && class'APX_MissionPlanner'.static.ChooseCivilianMove(",
            "if (CivilianMargin >= 0 && BestScore < 107.0) {"
            "Found, CivilianProbes, RemainingConcealmentChecks, RemainingTempoCoverChecks,"
            " CandidatePath, Score, CivilianCandidateID = ChooseCivilianMove(")
        step = step.replace("CandidatePath, Score, CivilianCandidateID, ExplosionSnapshot)\n            && CanUseMove(",
                            "CandidatePath); if (Found && CanUseMove(") + "}"
        step = step.replace("CivilianMedicalChoice = CompareCivilianSelfHeal(",
                            "CivilianMedicalChoice, CivilianMedicalComparisons, CivilianMedicalChecks,"
                            " CivilianHealAction, CivilianHealTarget, CivilianHealScore, CivilianMedicalEvidence = CompareCivilianSelfHeal(")
        passthrough = ("BestMovePlanner = 'existing_rank'; CivilianApproachScore = 0.0; CivilianApproachID = 0;"
                       "CivilianProbes = 24; RemainingConcealmentChecks = 6; RemainingTempoCoverChecks = 24;"
                       "CandidatePath = UCArray(); bHavePlan = true; bMove = false; bArea = false;"
                       "BestUnit = UnitState; BestAction = Competing; BestTargetIndex = 0;"
                       "CivilianMedicalComparisons = 6; CivilianMedicalChecks = 48; CivilianMedicalChoice = 0;"
                       "CivilianHealAction = none; CivilianHealTarget = -1; CivilianHealScore = -10000.0;"
                       "CivilianMedicalEvidence = ''; ")
        run = compile_fragment("Compare", "UnitState,CivilianMargin,RescueCivilians,FocusHistoryIndex,BestScore,Competing",
                               passthrough + step + "if (!bMove && CivilianMedicalChoice == 1 && BestAction == CivilianHealAction) BestMovePlanner = 'civilian_self_heal';"
                               "return (BestMovePlanner, BestScore, CivilianApproachID);",
                               dict(self.env, CanUseMove=lambda *_:True, TraceCandidateMove=lambda *_:True,
                                    ScoreDetonationMove=lambda _unit, _path, score, _urgent: score,
                                    CompareCivilianSelfHeal=medical or (lambda *args:(0,args[9],args[10],None,-1,-10000,'')),
                                    CanUseAction=can_use_action, TraceCandidateAction=lambda *_:True,
                                    DecisionInterval=0.25, BestLocations=UCArray()))
        return run(self.soldier, margin if allowed else -1, civilians, self.history.index, combat_score, competing)

    def test_margin_unknown_met_or_unattainable(self):
        """Distinguish a last chance from an impossible or already achieved quota."""
        margin = self.env["RescueMargin"]
        self.assertEqual(0, margin(1, 6, 0, 6))
        self.assertEqual(1, margin(1, 6, 2, 5))
        self.assertLess(margin(1, 6, 1, 4), 0)
        self.assertLess(margin(1, 6, 1, -1), 0)
        self.assertLess(margin(0, 6, 6, 3), 0)

    def test_visible_marker_and_full_roster(self):
        """Hidden civilians stay out, disabled enemies count, and an incoming spawner blocks the finish bonus."""
        self.visible.remove(21)
        allowed, margin, last, _, civilians, positions = self.options()
        self.assertEqual((True, 0, 10), (allowed, margin, last))
        self.assertEqual([20], [ref.ObjectID for ref in civilians])
        self.assertEqual([self.first.TileLocation], positions)
        self.assertTrue(self.env["IsVisibleRescueCivilian"](self.first))
        self.first.RescueRingRadius = 0
        self.assertFalse(self.env["IsVisibleRescueCivilian"](self.first))
        self.assertTrue(self.env["IsNearRescueCivilian"](tile(14), positions))
        self.assertFalse(self.env["IsNearRescueCivilian"](tile(15), positions))
        sleeper = self.unit(11, tile(15), "Alien")
        sleeper.IsIncapacitated.return_value = True
        self.history.units[11] = sleeper
        self.assertEqual(0, self.options()[2])
        del self.history.units[11]
        self.history.spawners.append(NS(bRemoved=False))
        self.assertFalse(self.env["CanCompareFinalEnemy"](self.history, self.battle))
        self.assertEqual(0, self.options()[2])
        self.history.spawners.clear()
        self.full_intel.EnableFullIntel = False
        self.assertEqual(0, self.options()[2])

    def test_approach_score_prices_distance_risk_and_remaining_ap(self):
        """Approach utility depends on a real gain, safe exposure, and reachable ring."""
        score = self.env["ScoreCivilianApproach"]
        self.assertGreater(score(0, 1, True, 2, 1, 1), score(0, 4, False, 4, 1, 1))
        self.assertGreater(score(0, 2, True, 2, 1, 1), score(3, 2, True, 2, 1, 0))
        self.assertGreater(score(0, 2, True, 2, 1, 1), score(0, 2, True, 3, 4, 1))
        self.assertLess(score(0, 2, True, 2, 9, 1), 0)
        self.assertLess(score(0, 0, True, 2, 1, 1), 0)

    def test_rescue_ring_uses_native_float_tile_width(self):
        """Use the SDK float directly and distinguish a fractional ring boundary."""
        body = function_body(MISSION.read_text(), "ScoreCivilianPath")
        self.assertNotRegex(body, r"float\s*\(\s*class'XComWorldData'\.const\.WORLD_StepSize")
        self.add_path(self.first.TileLocation, tile(4, 1), 4)
        self.first.RescueRingRadius = 2.2 * 96.0
        outside = self.compare(2.0)
        self.first.RescueRingRadius = 2.3 * 96.0
        inside = self.compare(2.0)
        self.assertEqual(("civilian_rescue", 20), (outside[0], outside[2]))
        self.assertEqual(("civilian_rescue", 20), (inside[0], inside[2]))
        self.assertGreater(inside[1], outside[1])

    def test_native_move_fallback_rejects_bad_tiles_and_compares_two_civilians(self):
        """A blocked near civilian gives way to another legal choice through the controller."""
        self.add_path(self.first.TileLocation, tile(4), 4, tile(2))
        self.add_path(self.second.TileLocation, tile(0, 5), 5, tile(0, 3))
        self.hazards.append(tile(2))
        mode, score, civilian = self.compare(2.0)
        self.assertEqual(("civilian_rescue", 21), (mode, civilian))
        self.assertGreater(score, 2.0)
        self.exposure[0, 3, 1] = 9.0
        self.assertEqual(("existing_rank", 2.0, 0), self.compare(2.0))
        self.add_path(tile(3), tile(1), 1)
        mode, _, civilian = self.compare(2.0)
        self.assertEqual(("civilian_rescue", 20), (mode, civilian))

    def test_e2e_finish_vs_rescue_and_native_attack_availability(self):
        """With six living, a lethal legal shot wins; a graze-heavy or illegal shot yields to rescue."""
        self.add_path(self.first.TileLocation, tile(4), 4)
        fx = combat.BindReleaseTests()
        fx.setUp()
        fx.env["Civilian"].IsNearRescueCivilian = self.env["IsNearRescueCivilian"]
        fx.enemy.TileLocation = self.hostile.TileLocation
        fx.attacker.AffectedByEffects.clear()
        fx.victim.AffectedByEffects.clear()
        fx.actions[0].AvailableTargets = UCArray([fx.targets[0]])
        _, margin, last, _, _, positions = self.options()
        fx.preview[10] = (12, 12, 0, 100, 0)
        args = dict(CivilianMargin=margin, FinalCivilianThreatID=last, RescueCivilianTiles=positions)
        found, _, _, shot = fx.choose(**args)
        self.assertTrue(found)
        self.assertGreaterEqual(shot, 188)
        self.assertEqual("existing_rank", self.compare(shot)[0])
        fx.preview[10] = (12, 12, 0, 40, 35)
        self.assertEqual("civilian_rescue", self.compare(fx.choose(**args)[3])[0])
        fx.actions[0].AvailableCode = "AA_NoTargets"
        self.assertFalse(fx.choose(**args)[0])
        self.assertEqual("civilian_rescue", self.compare(2.0)[0])

    def test_nearby_threat_boost_depends_on_actual_kill_opportunity(self):
        """Expected kills compete with rescue while low relevance and misses have bounded value."""
        score = load_uc_function(stock.SOURCE, "CivilianAttackScore")
        self.assertEqual(44, score(44, 0, 0.0, True, True))
        self.assertEqual(44, score(44, 0, 0.8, False, False))
        self.assertGreater(score(44, 0, 0.8, True, False), score(44, 3, 0.8, True, False))
        self.assertGreater(score(44, 0, 1.0, False, True), score(44, 0, 0.8, False, True))

    def test_quota_unreachable_unknown_or_completed_keeps_existing_rank(self):
        """Disabled rescue policy returns to normal ranking without sampling paths."""
        self.add_path(self.first.TileLocation, tile(4), 4)
        for have, available in ((1, 4), (0, -1), (6, 2)):
            self.history.lists = [stock.objective_list(stock.counter(have=have, available=available))]
            self.assertEqual(("existing_rank", 2.0, 0), self.compare(2.0))
        self.history.battles = [stock.battle(family="Sabotage", targets=False,
                                            objectives=[stock.objective("PlantBomb")])]
        self.assertEqual(("existing_rank", 2.0, 0), self.compare(2.0))
        self.cache.GetClosestReachableDestination.assert_not_called()

    def test_budget_and_path_cost_bound(self):
        """Keep native blue affordability and stop issuing probes after the shared cap."""
        self.add_path(self.first.TileLocation, tile(4), 9)
        _, margin, _, _, civilians, _ = self.options()
        result = self.env["ChooseCivilianMove"](self.soldier, civilians, margin, self.history.index,
                                                1, 6, 12, UCArray())
        self.assertFalse(result[0])
        self.assertEqual(0, result[1])
        self.cache.GetClosestReachableDestination.assert_called_once()


class CivilianMedicalChoiceTests(unittest.TestCase):
    """#294 real controller, medical and threat helpers with controlled SDK boundaries."""

    def setUp(self):
        """One wounded rescuer, a legal blue route and an installed stock self-heal."""
        self.base = CivilianChoiceTests()
        self.base.setUp()
        self.soldier = self.base.soldier
        self.history = self.base.history
        self.base.add_path(self.base.first.TileLocation, tile(4), 4)
        self.soldier.ActionPoints = RouteCandidateArray(["standard", "standard"])
        self.soldier.GetCurrentStat = lambda stat: 4 if stat in ("HP", "eStat_HP") else 0
        self.soldier.GetMaxStat = lambda stat: 7
        self.soldier.GetArmorMitigationForUnitFlag = lambda: 0
        self.soldier.IsAlive = lambda: True
        self.soldier.IsBleedingOut = lambda: False
        self.soldier.bRemoved = self.soldier.bRemovedFromPlay = False
        self.soldier.IsFriendlyUnit = lambda other: other is self.soldier
        self.soldier.GetReference = lambda: combat.ref(1)
        self.soldier.FindAbility = lambda name: combat.ref(101 if name == "StandardMove" else 0)
        self.heal_effect = combat.effect_template("X2Effect_ApplyMedikitHeal", PerUseHP=4,
            IncreasedHealProject="BattlefieldMedicine", IncreasedPerUseHP=6, TargetConditions=UCArray())
        self.heal_cost = reload.ReloadReserveTests.cost(types=("standard",))
        self.move_cost = reload.ReloadReserveTests.cost(types=("standard",), bMoveCost=True)
        self.heal_template = NS(AbilityTargetEffects=UCArray([self.heal_effect]),
            AbilityToHitCalc=NS(Class="X2AbilityToHitCalc_DeadEye"), AbilityCosts=UCArray([self.heal_cost]))
        self.gremlin = NS(HealingBonus=0)
        self.heal = NS(ObjectID=102, OwnerStateObject=combat.ref(1), GetMyTemplate=lambda:self.heal_template,
            GetMyTemplateName=lambda:"GremlinHeal", GetSourceWeapon=lambda:NS(GetMyTemplate=lambda:self.gremlin))
        self.move = NS(ObjectID=101, OwnerStateObject=combat.ref(1),
            GetMyTemplate=lambda:NS(AbilityCosts=UCArray([self.move_cost])))
        self.heal_action = NS(AbilityObjectRef=combat.ref(102), AvailableCode="AA_Success",
            bInputTriggered=True, bFreeAim=False, AvailableTargets=UCArray([
                NS(PrimaryTarget=combat.ref(1), AdditionalTargets=UCArray())]))
        self.actions = UCArray([self.heal_action])
        self.abilities = {101:self.move, 102:self.heal}
        self.hq = NS(IsTechResearched=lambda _:False)
        self.history.GetSingleGameStateObjectForClass = lambda *_:self.hq
        self.weapon = NS(iRange=-1, BaseDamage=NS(Damage=5,Spread=1,PlusOne=0,Pierce=0))
        self.hostile = self.base.hostile
        self.hostile.GetPrimaryWeapon = lambda:NS(GetMyTemplate=lambda:self.weapon)
        self.hostile.GetCurrentStat = lambda stat:30 if stat == "Sight" else 4
        self.hostile.IsMeleeOnly = lambda:False
        self.hostile.GetArmorMitigationForUnitFlag = lambda:0
        self.visible = UCArray([combat.ref(10)])
        for civilian in (self.base.first,self.base.second):
            civilian.GetCurrentStat = lambda stat:1 if stat == "HP" else 0
            civilian.GetArmorMitigationForUnitFlag = lambda:0
        self.occluded = []
        self.see = Mock(side_effect=lambda _,dest,info:dest not in self.occluded)
        self.world = NS(GetPositionFromTileCoordinates=lambda t:Vector(t.X*96,t.Y*96,t.Z*64),
                        CanSeeTileToTile=self.see)
        self.use_action = Mock(side_effect=lambda soldier,action,index:action.AvailableCode == "AA_Success"
            and 0 <= index < action.AvailableTargets.Length)
        self.ruler = False
        self.stationary_hazard = False
        self.attack = combat.BindReleaseTests()
        self.attack.setUp()
        self.attack.enemy.stats["eStat_HP"] = 4
        self.attack.enemy.GetArmorMitigationForUnitFlag.return_value = 0
        self.attack.attacker.AffectedByEffects.clear()
        self.attack.victim.AffectedByEffects.clear()
        self.attack.tpl.AbilityToHitCalc.IsA = lambda _:False
        self.attack.actions[0].AvailableTargets = UCArray([self.attack.targets[0]])
        self.abilities[120] = self.attack.ability
        self.history.GetGameStateForObjectID = lambda object_id,*args: self.abilities.get(object_id, self.history.units.get(object_id))
        self.attack.env["IsReclaimableControlledSquadmate"] = lambda *_:False
        self.env = dict(XCOMHISTORY=self.history,XWORLD=self.world,
            TACTICALRULES=NS(GetGameRulesCache_Unit=lambda *_:(True,NS(AvailableActions=self.actions))),
            XComGameState_Unit=lambda x:x,XComGameState_Ability=lambda x:x,
            XComGameState_HeadquartersXCom=lambda x:x,
            X2Effect_ApplyMedikitHeal=lambda x:x if x.Class=="X2Effect_ApplyMedikitHeal" else None,
            X2GremlinTemplate=lambda x:x if hasattr(x,"HealingBonus") else None,
            X2WeaponTemplate=lambda x:x,
            X2AbilityCost_ActionPoints=lambda x:x if getattr(x,"kind",None)=="AP" else None,
            VSize=lambda v:sqrt(v.squared()), WorldUnitsPerMeter=64.0, WorldStepUnits=96.0,
            TileDistance=distance, eStat_HP="HP",eStat_ShieldHP="Shield",eStat_SightRadius="Sight",
            eHit_Success="success",eHit_Crit="crit", INDEX_NONE=-1,
            FMin=min,FMax=max,Min=min,Max=max,Clamp=combat.BindReleaseTests.clamp,
            FClamp=combat.BindReleaseTests.clamp,MakePoints=RouteCandidateArray,NS=NS,
            GetMeleeThreatReach=lambda _:6.0,GetImmediateThreats=lambda _:UCArray(self.visible),
            CanUseAction=self.use_action,HasAmbushStationaryHazard=lambda _:self.stationary_hazard,Rescue=NS(IsVisibleRescueCivilian=self.base.env["IsVisibleRescueCivilian"]),
            CombatDefaults=NS(HealAbilities=UCArray(["GremlinHeal","MedikitHeal","NanoMedikitHeal"]),
                              AttackAbilities=UCArray(["RenamedShot"]),EmergencyHealthFraction=0.25),
            Combat=NS(IsReclaimableControlledSquadmate=lambda *_:False,
                      IsVisibleHostile=lambda soldier,enemy,refs:enemy is not None and refs.Find("ObjectID",enemy.ObjectID)>=0,
                      ScoreAttack=self.score_attack,ScoreMedical=lambda soldier,target,stabilize:
                          self.attack.env["ScoreMedical"](soldier,target,stabilize)))
        self.bind_ap()
        self.bind_helpers()

    def score_attack(self, ability,target,enemy,*args):
        """Run the stock-fixture real legal damage scoring, with controlled native previews."""
        return self.attack.env["ScoreAttackWithKill"](ability,target,self.attack.enemy,*args)

    def bind_ap(self):
        """Use production typed-cost projection and affordability, not an AP-count policy clone."""
        economy = MISSION.with_name("APX_ActionEconomy.uc")
        body = function_body(economy.read_text(), "ProjectAfterAction")
        body = re.sub(r"return (true|false);",r"return (\1,RemainingPoints);",body)
        project = reload.compile_actual("ProjectAfterAction","Ability,UnitState,RemainingPoints",body,
            dict(self.env,MeetsPointRequirement=load_uc_function(economy,"MeetsPointRequirement")))
        self.env["Economy"] = NS(ProjectAfterAction=project,HasVisibleRulerReaction=lambda *_:self.ruler)
        body = function_body(MISSION.read_text(),"CanAttackWithActionPoints")
        body = body.replace("foreach Ability.GetMyTemplate().AbilityCosts(Cost)","for Cost in Ability.GetMyTemplate().AbilityCosts")
        body = body.replace("for (TypeIndex = 0; TypeIndex < APCost.AllowedTypes.Length; ++TypeIndex)","for TypeIndex in range(APCost.AllowedTypes.Length)")
        body = body.replace("for (PointIndex = 0; PointIndex < Points.Length; ++PointIndex)","for PointIndex in range(Points.Length)")
        affordable = compile_fragment("CanAttackWithActionPoints","Ability,UnitState,Points",body,self.env)
        body = function_body(MISSION.read_text(),"ActionPointsAfterBlueMove")
        body = body.replace("RemainingPoints = UnitState.ActionPoints;","RemainingPoints = MakePoints(UnitState.ActionPoints);")
        body = body.replace("foreach MoveAbility.GetMyTemplate().AbilityCosts(Cost)","for Cost in MoveAbility.GetMyTemplate().AbilityCosts")
        body = re.sub(r"for \(TypeIndex = APCost.AllowedTypes.Length - 1;\s*TypeIndex >= 0 && Consumed < PointCost; --TypeIndex\)",
                      "for TypeIndex in range(APCost.AllowedTypes.Length-1,-1,-1)",body)
        body = re.sub(r"for \(PointIndex = RemainingPoints.Length - 1;\s*PointIndex >= 0 && Consumed < PointCost; --PointIndex\)",
                      "for PointIndex in range(RemainingPoints.Length-1,-1,-1)",body)
        body = body.replace("if (RemainingPoints[PointIndex] == APCost.AllowedTypes[TypeIndex])",
                            "if (Consumed < PointCost && RemainingPoints[PointIndex] == APCost.AllowedTypes[TypeIndex])")
        body = re.sub(r"return (true|false);",r"return (\1,RemainingPoints);",body)
        blue = compile_fragment("ActionPointsAfterBlueMove","UnitState,RemainingPoints",body,self.env)
        self.env["Mission"] = NS(ActionPointsAfterBlueMove=blue,CanAttackWithActionPoints=affordable,TileDistance=distance,
                                  GetImmediateThreats=lambda *_:UCArray(self.visible))
        self.base.env["ActionPointsAfterBlueMove"] = lambda soldier:blue(soldier,UCArray())
        # The route adapter was bound before this replacement; rebind its native cost boundary.
        self.base.env["ChooseCivilianMove"] = self.base.bind(MISSION,"ChooseCivilianMove",
            "Soldier,Civilians,Margin,HistoryIndex,RemainingProbes,RemainingConcealment,RemainingCover,Result")

    def adapt(self, name, args, source):
        """Translate only the real new functions and their native out-argument boundaries."""
        body = function_body(source.read_text(),name)
        for cls,alias in (("APX_MissionPlanner","Mission"),("APX_CombatPlanner","Combat"),
                          ("APX_ActionEconomy","Economy"),("APX_CivilianRescueKnowledge","Rescue")):
            body = body.replace("class'"+cls+"'.static.",alias+".")
        body = body.replace("class'APX_CombatPlanner'.default.","CombatDefaults.")
        body = body.replace("class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER","WorldUnitsPerMeter")
        body = body.replace("class'XComWorldData'.const.WORLD_StepSize","WorldStepUnits")
        body = re.sub(r"class'(\w+)'",r'"\1"',body)
        body = re.sub(r"if \(\+\+(\w+) ([!>=]+) (\d+)\)",r"\1 += 1; if (\1 \2 \3)",body)
        if name == "CivilianSelfHealHP":
            body = "Amount = 0; Matches = 0;" + body
            body = body.replace("if (++Matches != 1", "Matches += 1; if (Matches != 1")
        if name == "CivilianThreatHit":
            body = "Visibility = NS();" + body
        if name == "ReadCivilianMedicalRisk":
            body = "Enemies = UCArray();" + body
            body = body.replace("GetImmediateThreats(Soldier, Enemies);","Enemies = GetImmediateThreats(Soldier);")
            body = re.sub(r"return ([^;]+);",r"return (\1,RemainingChecks,Enemies,StartDamage,EndDamage,RemovedStartDamage,CivilianThreats,RemovedCivilianThreats);",body)
        if name == "FindCivilianSelfHeal":
            body = "Actions = 0; Targets = 0; AfterMove = UCArray(); AfterHeal = UCArray(); HealAction = none;" + body
            body = body.replace("|| !Mission.ActionPointsAfterBlueMove(Soldier, AfterMove)\n        || !`TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference(), Cache)","")
            body = body.replace("Move = XComGameState_Ability", "Affordable, AfterMove = Mission.ActionPointsAfterBlueMove(Soldier, AfterMove);"
                "if (!Affordable) return false; Cached, Cache = TACTICALRULES.GetGameRulesCache_Unit(Soldier.GetReference());"
                "if (!Cached) return false; Move = XComGameState_Ability")
            body = body.replace("if (HP <= 0.0 || !Economy.ProjectAfterAction(Heal, Soldier, AfterHeal))",
                "if (HP <= 0.0) continue; Projected, AfterHeal = Economy.ProjectAfterAction(Heal, Soldier, AfterHeal); if (!Projected)")
            body = body.replace("for (Index = 0; Index < Candidate.AvailableTargets.Length; ++Index)","for Index in range(Candidate.AvailableTargets.Length)")
            body = re.sub(r"return ([^;]+);",r"return (\1,HealAction,HealTarget,HealHP,HealRetainsBlue,MoveRetainsHeal);",body)
        if name == "CivilianAttackOpportunity":
            body = body.replace("Mission.GetImmediateThreats(Soldier, Enemies);","Enemies = Mission.GetImmediateThreats(Soldier);")
            body = body.replace("if (Combat.ScoreAttack(Ability, Target, Enemy, false, -1, false, false, KillChance) <= 0.0)",
                                "Value, KillChance = Combat.ScoreAttack(Ability, Target, Enemy, false, -1, false, false); if (Value <= 0.0)")
            body = body.replace("HitChance = Clamp(Ability.GetShotBreakdown(Target, Breakdown), 0, 100);",
                                "HitChance, Breakdown = Ability.GetShotBreakdown(Target); HitChance = Clamp(HitChance,0,100);")
            body = re.sub(r"return ([^;]+);",r"return (\1,AttackTargetID);",body)
        if name == "CompareCivilianSelfHeal":
            body = "KillChance = 0.0; AttackID = 0;" + body
            body = body.replace("if (!FindCivilianSelfHeal(Soldier, HealAction, HealTarget, HealHP, HealRetainsBlue, MoveRetainsHeal))",
                "Found, HealAction, HealTarget, HealHP, HealRetainsBlue, MoveRetainsHeal = FindCivilianSelfHeal(Soldier); if (!Found)")
            body = body.replace("KillChance = CivilianAttackOpportunity(Soldier, CompetingAction, CompetingTarget, AttackID);",
                                "KillChance, AttackID = CivilianAttackOpportunity(Soldier, CompetingAction, CompetingTarget);")
            body = body.replace("if (!Mission.ReadCivilianMedicalRisk(Soldier, Civilian, Destination,\n        HistoryIndex, AttackID, RemainingChecks, Enemies, StartDamage, EndDamage, RemovedDamage, Threats, RemovedThreats))",
                "Known, RemainingChecks, Enemies, StartDamage, EndDamage, RemovedDamage, Threats, RemovedThreats = Mission.ReadCivilianMedicalRisk(Soldier,Civilian,Destination,HistoryIndex,AttackID,RemainingChecks); if (!Known)")
            body = re.sub(r"Evidence = ([^;]*[@$][^;]*);",lambda m:"Evidence = "+" + ".join(
                'str('+part.strip()+')' if i%2==0 else ('" "' if part=='@' else '""')
                for i,part in enumerate(re.split(r"([@$])",m[1])))+";",body)
            body = re.sub(r"return ([^;]+);",r"return (\1,RemainingComparisons,RemainingChecks,HealAction,HealTarget,HealScore,Evidence);",body)
        return compile_fragment(name,args,body,self.env)

    def bind_helpers(self):
        """Bind every new production helper, preserving caller order and controlled native facts."""
        for name,args in (("CivilianSelfHealHP","Soldier,Ability"),
                          ("CivilianNominalHit","Damage,Spread,PlusOne,Pierce,Armor"),
                          ("CivilianThreatHit","Enemy,Weapon,Subject,Tile,MeleeReach"),
                          ("ReadCivilianMedicalRisk","Soldier,Civilian,Destination,HistoryIndex,AttackTargetID,RemainingChecks"),
                          ("CivilianMedicalPreference","Margin,bReachesRing,CivilianThreats,Health,HealHP,StartDamage,EndDamage,bHealRetainsBlue,bMoveRetainsHeal,KillChance,RemovedStartDamage,RemovedCivilianThreats"),
                          ("CivilianMedicalCompetitionScore","NativeHeal,RescueScore")):
            fn = self.adapt(name,args,MISSION)
            self.env[name] = fn
            setattr(self.env["Mission"],name,fn)
        for name,args in (("FindCivilianSelfHeal","Soldier"),
                          ("CivilianAttackOpportunity","Soldier,Action,TargetIndex"),
                          ("CompareCivilianSelfHeal","Soldier,Path,CivilianID,Margin,HistoryIndex,RescueScore,bCompetingAttack,CompetingAction,CompetingTarget,RemainingComparisons,RemainingChecks,HealAction=None,HealTarget=-1,HealScore=-10000.0,Evidence=''")):
            self.env[name] = self.adapt(name,args,combat.CONTROLLER)

    def comparison(self,margin=2,comparisons=6,checks=48,competing=None,endpoint=None):
        """Execute the actual same-unit comparison on a supplied legal path fixture."""
        return self.env["CompareCivilianSelfHeal"](self.soldier,UCArray([tile(0),endpoint or tile(4)]),20,
            margin,self.history.index,90,competing is not None,competing,0,comparisons,checks)

    def test_self_heal_hp_uses_installed_effect_and_cap(self):
        """Loaded tech and gremlin bonus are capped at actual missing HP; unsupported effects decline."""
        hp = self.env["CivilianSelfHealHP"]
        self.assertEqual(3,hp(self.soldier,self.heal))
        self.heal_effect.PerUseHP=1
        self.assertEqual(1,hp(self.soldier,self.heal))
        self.gremlin.HealingBonus=1
        self.assertEqual(2,hp(self.soldier,self.heal))
        self.hq.IsTechResearched=lambda _:True
        self.assertEqual(3,hp(self.soldier,self.heal))
        self.heal_effect.ApplyChance=50
        self.assertEqual(0,hp(self.soldier,self.heal))
        self.heal_effect.ApplyChance=0
        self.heal_template.AbilityTargetEffects.AddItem(self.heal_effect)
        self.assertEqual(0,hp(self.soldier,self.heal))

    def test_nominal_hit_bounds(self):
        """A stress-case hit uses loaded damage, spread, plus-one and mitigation, not RNG."""
        hit = self.env["CivilianNominalHit"]
        self.assertEqual(6,hit(5,1,0,0,0))
        self.assertEqual(6,hit(5,1,25,1,2))
        self.assertEqual(1,hit(2,0,0,0,9))
        self.assertEqual(-1,hit(0,0,0,0,0))
        self.assertEqual(-1,hit(4,-1,0,0,0))

    def test_threat_geometry_and_budget(self):
        """Origin, destination and civilian use the same nominal envelope and bounded LOS."""
        hit = self.env["CivilianThreatHit"]
        self.assertEqual(6,hit(self.hostile,self.weapon,self.soldier,tile(4),-1))
        self.weapon.iRange=2
        self.assertEqual(0,hit(self.hostile,self.weapon,self.soldier,tile(4),-1))
        self.weapon.iRange=-1
        self.occluded.append(tile(4))
        self.assertEqual(0,hit(self.hostile,self.weapon,self.soldier,tile(4),-1))
        self.hostile.IsMeleeOnly=lambda:True
        self.assertEqual(6,hit(self.hostile,self.weapon,self.soldier,tile(4),6))
        self.assertEqual(-1,hit(self.hostile,self.weapon,self.soldier,tile(4),-1))
        self.hostile.IsMeleeOnly=lambda:False
        risk = self.env["ReadCivilianMedicalRisk"]
        self.see.reset_mock()
        self.assertEqual((True,0,self.visible,6,0,6,1,1),risk(self.soldier,self.base.first,tile(4),self.history.index,10,3))
        self.assertEqual(3,self.see.call_count)
        self.assertFalse(risk(self.soldier,self.base.first,tile(4),self.history.index,10,2)[0])
        self.assertEqual(3,self.see.call_count)
        self.assertFalse(risk(self.soldier,self.base.first,tile(4),self.history.index-1,10,3)[0])
        self.assertEqual(3,self.see.call_count)

    def test_native_self_heal_affordability_and_target(self):
        """One versus two typed AP, unavailable target and rejected controller action."""
        find = self.env["FindCivilianSelfHeal"]
        self.assertEqual((True,self.heal_action,0,3,1,1),find(self.soldier))
        self.soldier.ActionPoints=RouteCandidateArray(["standard"])
        self.assertEqual((True,self.heal_action,0,3,0,0),find(self.soldier))
        self.soldier.ActionPoints=RouteCandidateArray(["other"])
        self.assertFalse(find(self.soldier)[0])
        self.soldier.ActionPoints=RouteCandidateArray(["standard"])
        self.heal_action.AvailableCode="AA_NoTargets"
        self.assertFalse(find(self.soldier)[0])
        self.heal_action.AvailableCode="AA_Success"
        self.heal_action.AvailableTargets[0].PrimaryTarget=combat.ref(2)
        self.assertFalse(find(self.soldier)[0])
        self.heal_action.AvailableTargets[0].PrimaryTarget=combat.ref(1)
        self.use_action.return_value=False
        self.use_action.side_effect=None
        self.assertFalse(find(self.soldier)[0])

    def test_preference_and_competition(self):
        """Do not substitute healing for a safe route, hopeless heal or vital immediate rescue."""
        prefer = self.env["CivilianMedicalPreference"]
        self.assertEqual(1,prefer(2,True,1,4,3,6,6,False,False,0,0,0))
        self.assertEqual(0,prefer(0,True,1,4,3,6,6,False,False,0,0,0))
        self.assertEqual(1,prefer(0,False,1,4,3,6,6,False,False,0,0,0))
        self.assertEqual(0,prefer(2,True,1,4,3,6,3,True,True,0,0,0))
        self.assertEqual(0,prefer(2,True,1,4,3,7,6,True,True,0,0,0))
        self.assertEqual(2,prefer(0,True,1,4,3,6,6,False,False,0.9,6,1))
        self.assertEqual(2,prefer(0,True,1,4,3,6,4,False,False,0.9,6,1))
        self.assertEqual(0,prefer(0,True,1,4,3,6,3,False,False,0.9,6,1))
        self.assertEqual(0,prefer(0,True,2,4,3,6,6,False,False,0.9,6,1))
        score = self.env["CivilianMedicalCompetitionScore"]
        self.assertEqual(90.25,score(32,90))
        self.assertEqual(140,score(140,90))
        self.assertEqual(107,score(32,106.9))

    def test_attack_opportunity_uses_current_full_hit_preview(self):
        """An already legal lethal full-hit attack can beat heal/rescue; graze or unavailable cannot."""
        check = self.env["CivilianAttackOpportunity"]
        self.attack.preview[10]=(8,8,0,100,0)
        self.assertEqual((1,10),check(self.soldier,self.attack.actions[0],0))
        self.attack.preview[10]=(8,8,0,100,40)
        self.assertEqual((0.6,10),check(self.soldier,self.attack.actions[0],0))
        self.attack.actions[0].AvailableCode="AA_NoTargets"
        self.assertEqual((0,0),check(self.soldier,self.attack.actions[0],0))

    def test_e2e_native_counter_path_and_medical_choice(self):
        """Actual counter, route, native cache, risk and controller rank: heal or rescue as stakes change."""
        self.soldier.ActionPoints=RouteCandidateArray(["standard"])
        self.history.lists=[stock.objective_list(stock.counter(have=1,available=7))]
        run=lambda: self.base.compare(32,self.env["CompareCivilianSelfHeal"],self.heal_action,self.use_action)
        self.assertEqual("civilian_self_heal",run()[0])
        self.assertEqual(["standard"],self.soldier.ActionPoints)
        self.history.lists=[stock.objective_list(stock.counter(have=1,available=5))]
        self.assertEqual("civilian_rescue",run()[0])
        self.history.lists=[stock.objective_list(stock.counter(have=1,available=7))]
        self.heal_action.AvailableCode="AA_NoTargets"
        self.assertEqual("civilian_rescue",run()[0])
        self.heal_action.AvailableCode="AA_Success"
        self.occluded.append(tile(4))
        self.assertEqual("civilian_rescue",run()[0])
        self.occluded.clear()
        self.attack.preview[10]=(8,8,0,100,0)
        self.assertEqual("existing_rank",self.base.compare(70,self.env["CompareCivilianSelfHeal"],self.attack.actions[0],self.use_action)[0])
        self.attack.preview[10]=(8,8,0,100,40)
        self.assertEqual("civilian_self_heal",self.base.compare(70,self.env["CompareCivilianSelfHeal"],self.attack.actions[0],self.use_action)[0])
        self.base.hazards.append(tile(4))
        self.assertEqual("existing_rank",run()[0])

    def test_e2e_immediate_rescue_out_of_fire_keeps_priority_over_shot(self):
        """At quota, preserve a legal in-ring rescue when the endpoint breaks the firing lane."""
        self.history.lists = [stock.objective_list(stock.counter(have=1,available=5))]
        self.attack.preview[10] = (8, 8, 0, 90, 0)
        attack = self.attack.actions[0]
        compare = self.env["CompareCivilianSelfHeal"]
        self.assertEqual("existing_rank", self.base.compare(70, compare, attack, self.use_action)[0])

        self.occluded.append(tile(4))
        choice = self.comparison(margin=0, competing=attack)
        self.assertEqual(0, choice[0])
        self.assertIn("medical_nominal_origin=6.0 medical_nominal_endpoint=0.0", choice[-1])
        self.assertIn("medical_civilian_threats=1", choice[-1])
        self.assertIn("medical_kill_estimate=0.9", choice[-1])
        self.assertEqual("civilian_rescue", self.base.compare(70, compare, attack, self.use_action)[0])

    def test_comparison_unknown_budget_and_ruler(self):
        """No new probes after a shared limit; stale and missing damage remain ordinary decisions."""
        self.assertEqual(0,self.comparison(comparisons=0)[0])
        self.assertEqual(0,self.comparison(checks=2)[0])
        self.stationary_hazard=True
        self.assertEqual(0,self.comparison()[0])
        self.stationary_hazard=False
        self.see.assert_not_called()
        self.assertEqual(1,self.comparison()[0])
        self.assertEqual(45,self.comparison()[2])
        self.weapon.iRange=0
        self.assertEqual(0,self.comparison()[0])
        self.weapon.iRange=-1
        self.ruler=True
        self.assertEqual(0,self.comparison(margin=0)[0])
        self.assertEqual(1,self.comparison(margin=2)[0])


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class CivilianMedicalSDKContracts(unittest.TestCase):
    """Check the installed heal metadata against the actual stock effect implementation."""

    def test_stock_heal_effect_amount_and_modifiers(self):
        """The nominal heal reader mirrors the stock effect's per-use tech and gremlin modifiers."""
        sdk=Path(os.environ["APX_SDK_SOURCE_ROOT"])/"XComGame/Classes"
        effect=(sdk/"X2Effect_ApplyMedikitHeal.uc").read_text(encoding="utf-8-sig")
        for token in ("HealAmount = PerUseHP", "IsTechResearched(IncreasedHealProject)",
                      "HealAmount = IncreasedPerUseHP", "HealAmount += GremlinTemplate.HealingBonus",
                      "ModifyCurrentStat(eStat_HP, HealAmount)"):
            self.assertIn(token,effect)
        gremlin=function_body((sdk/"X2Ability_SpecialistAbilitySet.uc").read_text(encoding="utf-8-sig"),"GremlinHeal")
        self.assertIn("new class'X2Effect_ApplyMedikitHeal'",gremlin)
        self.assertIn("ActionPointCost.iNumPoints = 1",gremlin)
        self.assertIn("Template.AbilityTargetStyle = default.SingleTargetWithSelf",gremlin)
