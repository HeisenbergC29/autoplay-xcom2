"""Exercise the actual rescue/attack ranking with current native state and route doubles."""

from copy import copy
from math import dist
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_release_attack as combat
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

    def compare(self, combat_score):
        """Use the actual controller block to compare a current native score with a legal blue candidate."""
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
        step = step.replace("CandidatePath, Score, CivilianCandidateID)\n            && CanUseMove(",
                            "CandidatePath); if (Found && CanUseMove(") + "}"
        passthrough = ("BestMovePlanner = 'existing_rank'; CivilianApproachScore = 0.0; CivilianApproachID = 0;"
                       "CivilianProbes = 24; RemainingConcealmentChecks = 6; RemainingTempoCoverChecks = 24;"
                       "CandidatePath = UCArray();")
        run = compile_fragment("Compare", "UnitState,CivilianMargin,RescueCivilians,FocusHistoryIndex,BestScore",
                               passthrough + step + "return (BestMovePlanner, BestScore, CivilianApproachID);",
                               dict(self.env, CanUseMove=lambda *_:True, TraceCandidateMove=lambda *_:True,
                                    ScoreDetonationMove=lambda _unit, _path, score, _urgent: score,
                                    BestLocations=UCArray()))
        return run(self.soldier, margin if allowed else -1, civilians, self.history.index, combat_score)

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
