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
import test_routine_overwatch_evidence as recording
from test_mission_log import LOG, record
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
        self.frame = object()
        self.history.GetGameStateFromHistory = lambda _:self.frame
        self.active = NS(Pauser=None, player=1, local=1)
        self.state = NS(bEnabled=True,DetonationCaptureHistory=self.history,DetonationCaptureFrame=self.frame,
                        CivilianProbeHistory=None,CivilianProbeFrame=None,CivilianProbeIndex=-1,CivilianProbePlayerID=0)
        self.delayed = NS(ReadDelayedRisk=lambda _:(0,0,0,1))
        self.can_move = Mock(return_value=True)
        self.full_intel = NS(EnableFullIntel=True)
        self.visible = {20, 21}
        self.first = self.unit(20, tile(6))
        self.second = self.unit(21, tile(0, 7))
        self.hostile = self.unit(10, tile(8), "Alien")
        self.history.units.update((unit.ObjectID, unit) for unit in (self.first, self.second, self.hostile))
        self.waypoints = {}
        self.hazards = []
        self.exposure = {}
        self.support = {}
        self.cache = NS(UpdateTileCacheIfNeeded=Mock(),
                        GetCacheOriginAndMaxCost=lambda:(self.soldier.TileLocation,8.0),
                        GetAllPathableTiles=Mock(),
                        GetClosestReachableDestination=Mock(side_effect=self.closest),
                        IsTileReachable=lambda dest: self.find_path(dest) is not None,
                        GetPathCostToTile=lambda dest: self.find_path(dest)[1],
                        BuildPathToTile=self.build_path)
        self.soldier = NS(ObjectID=1, TileLocation=tile(0), IsAbleToAct=lambda: True, IsConcealed=lambda:False,
                          GetVisualizer=lambda: NS(m_kReachableTilesCache=self.cache, GetMobility=lambda: 8.0))
        self.env = dict(self.observer.helpers, XCOMHISTORY=self.history,
                        XWORLD=NS(IsTileOutOfRange=lambda _:False), FullIntelDefaults=self.full_intel,
                        FullIntel=NS(CanPlanAtTile=lambda *_: True), Rescue=None,
                        eTeam_Neutral="Neutral", eTeam_XCom="XCom",
                        Visibility=NS(IsUnitVisibleToLocalPlayer=lambda oid, _:oid in self.visible),
                        Mission=NS(TileDistance=distance), TileDistance=distance,
                        XComGameState_Unit=lambda obj:obj, XGUnit=lambda obj:obj, copy=copy,
                        NewMemo=lambda:NS(Checked=UCArray(), SafePath=UCArray(), ExtraRisk=0),
                        FMax=max, FMin=min, Min=min, Max=max, float=float, INDEX_NONE=-1,
                        WORLD_StepSize=96.0, HasLegalMove=lambda _:True,
                        ActionPointsAfterBlueMove=lambda *_:(True, UCArray(["standard"])),
                        IsKnownCombatTile=lambda _: True, IsSupportedAdvanceDestination=lambda *_:True,
                        NearestSupportDistance=lambda _s,t:self.support.get((t.X,t.Y),3.0),
                        Hazard=NS(HasBlockingHazard=lambda _, dest:dest in self.hazards),
                        Concealment=NS(InspectPathRisk=lambda _unit, _path, budget: (False, "none", budget, 0)),
                        Cover=NS(InspectRiskAtTile=lambda _unit, _tile, _enemies, budget:(0.0, budget-1, "")),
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
        self.env["ContainsTile"] = self.bind(stock.CLASSES/"APX_PlantInteractionKnowledge.uc",
                                             "ContainsTile", "Tiles,Tile")
        self.env["IsSupportedAdvanceStep"] = load_uc_function(MISSION,"IsSupportedAdvanceStep")
        for name, args in (
                ("ScoreCivilianApproach", "Margin,Progress,bReachesRing,Cost,ExtraRisk,RetainedAP"),
                ("NearestRescueCivilian", "Origin,Civilians,Probed"),
                ("CheckTimedObjectPath", "Soldier,Path,RemainingConcealmentChecks,RemainingTempoCoverChecks"),
                ("ReadDetonationPathAP","Cache,Path,Mobility,MaxAP,CacheLimit=0"),
                ("IsSweepLocalDelayedSafe","Hazards,Tile,UnsafeCount=0"),
                ("CheckSupportedBlueSteps","Soldier,Cache,Path,MaxCost,StartSupport,Hazards"),
                ("CheckCivilianRoute", "Soldier,Visualizer,Tile,StartSupport,Margin,Memo,RemainingConcealment,RemainingCover,Path,Hazards,MaxCost"),
                ("ScoreCivilianPath", "Soldier,Visualizer,Civilian,Tile,Margin,RetainedAP,StartSupport,RemainingConcealment,RemainingCover,Path,Memo,Hazards=None,MaxCost=0,CivilianDelay=None"),
                ("ChooseCivilianMove", "Soldier,Civilians,Margin,HistoryIndex,RemainingProbes,RemainingConcealment,RemainingCover,Result"),
                ("CivilianAlternateTile","Origin,Civilians,Tiles,Tried,Margin,RetainedAP"),
                ("ChooseCivilianAlternative","Soldier,Civilians,Tried,Margin,HistoryIndex,RemainingProbes,RemainingConcealment,RemainingCover,Path,Hazards,CivilianDelay=None")):
            self.env[name] = self.bind(MISSION, name, args)

    @staticmethod
    def unit(oid, where, team="Neutral"):
        """Supply a native candidate with visible locations handled independently."""
        return NS(ObjectID=oid, GetTeam=lambda:team, IsEnemyTeam=lambda _: team == "Alien",
                  IsAlien=lambda:False, IsCivilian=lambda:team == "Neutral", IsAlive=Mock(return_value=True),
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
        body = body.replace("class'APX_PlantInteractionKnowledge'.static.", "")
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
            args += ",Report=False,AvoidedBlast=0"
            body = "Reaches = UCArray(); Weights = UCArray();" + body.replace("GetVisibleThreats(Soldier, KnownEnemies);",
                                "KnownEnemies = GetVisibleThreats(Soldier);")
            body = body.replace("if (class'APX_ConcealmentPlanner'.static.InspectPathRisk(\n"
                                "        Soldier, Path, ConcealmentReason, RemainingConcealmentChecks, RejectStep))",
                                "Risk, ConcealmentReason, RemainingConcealmentChecks, RejectStep = "
                                "Concealment.InspectPathRisk(Soldier, Path, RemainingConcealmentChecks); if (Risk)")
            body = body.replace('"concealment_" $ ConcealmentReason', '"concealment_" + ConcealmentReason')
            body = body.replace("if (class'APX_ExplosiveCoverKnowledge'.static.InspectRiskAtTile(\n"
                                "            Soldier, Path[Step], KnownEnemies, RemainingTempoCoverChecks, "
                                "ExplosionSnapshot, RejectReason) > 0.0)",
                                "CoverRisk, RemainingTempoCoverChecks, RejectReason = Cover.InspectRiskAtTile("
                                "Soldier, Path[Step], KnownEnemies, RemainingTempoCoverChecks); if (CoverRisk > 0.0)")
            body = re.sub(r"return (true|false);",
                          r"return (\1, ExtraRisk, RemainingConcealmentChecks, RemainingTempoCoverChecks,"
                          r" RejectReason, RejectStep)[:4 + 2 * Report];", body)
        if name == "IsSweepLocalDelayedSafe":
            body = body.replace("Risk = Hazards.ReadDelayedRisk(Tile, Damage, Centers, Coverage);",
                                "Risk, Damage, Centers, Coverage = Hazards.ReadDelayedRisk(Tile);")
        if name == "CheckSupportedBlueSteps":
            body = re.sub(r"return (true|false);",r"return (\1,Reason);",body)
        if name == "CivilianAlternateTile":
            body = "Destination = BestCivilian = none; BestEstimate = 0.0;" + body
            body = body.replace("for (Probe = 0; Probe < 2; ++Probe)", "for Probe in range(2)")
            body = body.replace("for (Sample = 0; Sample < Count; ++Sample)", "for Sample in range(Count)")
            body = body.replace("/ Max(1, Count - 1)", "// Max(1, Count - 1)")
            body = body.replace("return BestCivilian;", "return (BestCivilian, Destination);")
        if name in ("ChooseCivilianMove", "ChooseCivilianAlternative"):
            body = body.replace("local CivilianPathMemo Memo;", "Memo=NewMemo();")
        if name == "CheckCivilianRoute":
            body = "ExtraRisk=0;" + body.replace("Memo.SafePath = Path;", "Memo.SafePath = UCArray(Path);")
            body = body.replace("Path = Memo.SafePath;", "Path = UCArray(Memo.SafePath);")
            body = body.replace("if (!Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile, Path) ||",
                                "Built, Path = Visualizer.m_kReachableTilesCache.BuildPathToTile(Tile); if (!Built ||")
            body = re.sub(r"if \(Hazards != none && !CheckSupportedBlueSteps\((.*?), Reason\)\)\s*return false;",
                          r"if (Hazards != none) { Safe, Reason = CheckSupportedBlueSteps(\1); if (!Safe) return false; }",
                          body, flags=re.S)
            body = re.sub(r"if \(!CheckTimedObjectPath\(Soldier, Path, ExtraRisk, RemainingConcealment, RemainingCover,\s*ExplosionSnapshot, Reason\)\)",
                          "Safe, ExtraRisk, RemainingConcealment, RemainingCover, Reason, RejectStep = "
                          "CheckTimedObjectPath(Soldier, Path, RemainingConcealment, RemainingCover, True); if (!Safe)",body)
            body = re.sub(r"return (true|false);",
                          r"return (\1,RemainingConcealment,RemainingCover,Path,ExtraRisk,Reason);", body)
        if name == "ScoreCivilianPath":
            body = re.sub(r"if \(!CheckCivilianRoute\((.*?), Path, ExtraRisk, Reason, ExplosionSnapshot, Hazards, MaxCost\)\)",
                          r"Safe,RemainingConcealment,RemainingCover,Path,ExtraRisk,Reason = CheckCivilianRoute(\1,Path,Hazards,MaxCost); if (!Safe)",
                          body, flags=re.S)
            body = re.sub(r"return (false|Score > 0.0);",
                          r"return (\1, RemainingConcealment, RemainingCover, Path, Score, Reason);", body)
        if name == "ChooseCivilianMove":
            args += ",Tried=None,CivilianDelay=None"
            body = "if (Tried == none) Tried = UCArray();" + body
            body = body.replace("|| !ActionPointsAfterBlueMove(Soldier, RemainingPoints)", "")
            body = body.replace("Visualizer = XGUnit", "Affordable, RemainingPoints = ActionPointsAfterBlueMove(Soldier);"
                                "if (!Affordable) return false; Visualizer = XGUnit")
            body = body.replace("if (!ScoreCivilianPath(", "Found, RemainingConcealment, RemainingCover, Path, CandidateScore, Reason = ScoreCivilianPath(")
            body = body.replace("Path, CandidateScore, Reason, Memo, ExplosionSnapshot, none, 0.0, CivilianDelay))", "Path, Memo, none, 0.0, CivilianDelay); if (!Found)")
            body = re.sub(r"return (.*?)\;", r"return (\1, RemainingProbes, RemainingConcealment, RemainingCover, Result, Score, CivilianID, Kind);",
                          body)
        if name == "ChooseCivilianAlternative":
            body = body.replace("if (!ActionPointsAfterBlueMove(Soldier, RemainingPoints))",
                                "Affordable, RemainingPoints = ActionPointsAfterBlueMove(Soldier); if (!Affordable)")
            body = body.replace("Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);",
                                "Origin, MaxCost = Cache.GetCacheOriginAndMaxCost();")
            body = body.replace("Civilian = CivilianAlternateTile(Origin, Civilians, Tiles, Tried, Margin, RemainingPoints.Length, Destination);",
                                "Civilian, Destination = CivilianAlternateTile(Origin, Civilians, Tiles, Tried, Margin, RemainingPoints.Length);")
            body = body.replace("if (!ScoreCivilianPath(", "Found, RemainingConcealment, RemainingCover, Path, Score, Reason = ScoreCivilianPath(")
            body = body.replace("Path, Score, Reason, Memo, ExplosionSnapshot, Hazards, MaxCost, CivilianDelay))",
                                "Path, Memo, Hazards, MaxCost, CivilianDelay); if (!Found)")
            body = re.sub(r"return (true|false);",r"return (\1,RemainingProbes,RemainingConcealment,RemainingCover,Path,Score,CivilianID,Reason);",body)
        return compile_fragment(name, args, body, self.env)

    def options(self):
        """Return the outcome and matching recognized civilians from one decision."""
        civilians, tiles = UCArray(), UCArray()
        result = self.env["ReadRescueOptions"](self.history, self.history.index, self.battle, civilians, tiles)
        return (*result, civilians, tiles)

    def bind_offers(self, medical, can_use_action):
        """Use actual priority, self-heal handoff and post-squad retry with native boundaries."""
        source = combat.CONTROLLER.read_text(encoding="utf-8-sig")
        env = dict(self.env, CanUseMove=self.can_move, TraceCandidateMove=lambda *_:True,
                   ScoreDetonationMove=lambda _unit, _path, score, _urgent:score,
                   CompareCivilianSelfHeal=medical or (lambda *a:(0,a[9],a[10],None,-1,-10000,'')),
                   CanUseAction=can_use_action, TraceCandidateAction=lambda *_:True,
                   DecisionInterval=0.25, BestLocations=UCArray(), DetonationHazards=self.delayed,
                   MakeOption=lambda:NS(Tried=UCArray()), State=self.state, PlayerRef=NS(ObjectID=1),
                   RescueCivilianTiles=self.options()[-1], OptionList=RouteCandidateArray,
                   WorldInfo=self.active, TACTICALRULES=NS(GetLocalClientPlayerObjectID=lambda:self.active.local,
                       GetCachedUnitActionPlayerRef=lambda:NS(ObjectID=self.active.player)),
                   IsLocalSoldier=lambda u,p:getattr(u,'owner',1)==p)
        body = function_body(source,"PreferCivilianOffer")
        body = "HealAction = none; HealTarget = -1; HealScore = 0.0;" + body.replace(
            "Choice = CompareCivilianSelfHeal(",
            "Choice, Comparisons, Checks, HealAction, HealTarget, HealScore, MedicalEvidence = CompareCivilianSelfHeal(")
        body = re.sub(r"return (\d);",r"return (\1,Comparisons,Checks,MedicalEvidence,BestAction,BestTargetIndex,BestScore);",body)
        self.prefer = compile_fragment("PreferCivilianOffer",
            "Soldier,Path,CivilianID,Margin,HistoryIndex,Score,bCompetingAttack,Comparisons,Checks,"
            "MedicalEvidence,BestAction,BestTargetIndex,BestScore",body,env)
        env["PreferCivilianOffer"] = self.prefer
        frame = function_body(source,"IsCurrentAidDecision")
        frame = re.sub(r"\b(bEnabled|DetonationCaptureHistory|DetonationCaptureFrame)\b",r"State.\1",frame)
        env["IsCurrentAidDecision"] = compile_fragment("IsCurrentAidDecision","HistoryIndex",frame,dict(env,State=self.state))
        env["CurrentFireDecision"] = compile_fragment("CurrentFireDecision", "HistoryIndex,PlayerID",
                                                        function_body(source, "CurrentFireDecision"), env)
        body = function_body(source, "QueueCivilianRetry").replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("for (Index = 0; Index < Options.Length; ++Index)",
                            "for Index in range(Options.Length+1)").replace("if (Entry.Distance <",
                            "if (Index == Options.Length) break; if (Entry.Distance <")
        env["QueueCivilianRetry"] = compile_fragment("QueueCivilianRetry", "Options,Entry,Margin,Markers", body, env)
        body = function_body(source,"FindCivilianAlternative").replace("class'APX_MissionPlanner'.static.","")
        body = re.sub(r"\b(CivilianProbe\w+|DetonationCaptureHistory|DetonationCaptureFrame)\b",r"State.\1",body)
        body = body.replace("class'APX_SquadPlanner'.static.", "")
        body = body.replace("bFound = ChooseCivilianAlternative(",
            "bFound, Probes, Concealment, CoverChecks, Proposal, Value, TargetID, Outcome = ChooseCivilianAlternative(")
        body = body.replace("Proposal, Value, TargetID, Outcome, DetonationHazards, ExplosionSnapshot, CivilianDelay);",
                            "Proposal, DetonationHazards, CivilianDelay);")
        body = body.replace("Path = Proposal;", "Path = UCArray(Proposal);")
        result = "Probes,Concealment,CoverChecks,Rescuer,Path,Score,CivilianID,Reason"
        body = re.sub(r"return ([^;]+);",rf"return (\1,{result});",body)
        self.find_alternate = compile_fragment("FindCivilianAlternative",
            "Options,Civilians,Margin,HistoryIndex,PlayerID,Probes,Concealment,CoverChecks,Path,CivilianDelay=None",body,env)
        env["FindCivilianAlternative"] = self.find_alternate
        return env

    def bind_decision(self, medical=None, can_use_action=lambda *_:True):
        """Connect the two actual MakeDecision fragments across all retained squad offers."""
        env = self.bind_offers(medical,can_use_action)
        env["MissionRecorder"] = None
        body = function_body(combat.CONTROLLER.read_text(encoding="utf-8-sig"), "MakeDecision")
        start = body.index("if (CivilianMargin >= 0 && BestScore < 107.0")
        end = body.index("if (ChooseCompetitiveReposition", start)
        late = body.index("if (CivilianMargin >= 0 && CivilianMargin <= 1)",end)
        self.assertLess(body.index("ChooseLootMove(",end),late)
        self.assertLess(late,body.index("CompareDetonationExits("))
        step = body[start:end].replace("class'APX_SquadPlanner'.static.", "").replace(
            "if (class'APX_MissionPlanner'.static.ChooseCivilianMove(",
            "Found, CivilianProbes, RemainingConcealmentChecks, RemainingTempoCoverChecks,"
            " CandidatePath, Score, CivilianCandidateID, CivilianCandidateKind = ChooseCivilianMove(")
        step = re.sub(r"CandidatePath, Score, CivilianCandidateID, CivilianCandidateKind, CivilianOption.Tried,\s*ExplosionSnapshot, CivilianDelay\) && CanUseMove\(",
                      "CandidatePath, CivilianOption.Tried, CivilianDelay); if (Found && CanUseMove(",step)
        step = ("foreach Soldiers(UnitState) { CivilianOption = MakeOption();" + step + "}"
                + body[late:body.index("if (ExploreUnseenMap",late)])
        step = step.replace("if (FindCivilianAlternative(",
            "Found, CivilianProbes, RemainingConcealmentChecks, RemainingTempoCoverChecks,"
            " CivilianRescuer, CandidatePath, Score, CivilianCandidateID, CivilianRetryReason = FindCivilianAlternative(")
        step = step.replace("CivilianRescuer,\n                CandidatePath, Score, CivilianCandidateID, CivilianRetryReason, ExplosionSnapshot, CivilianDelay))",
                            "CandidatePath, CivilianDelay); if (Found)")
        step = step.replace("CivilianOffer = PreferCivilianOffer(",
            "CivilianOffer, CivilianMedicalComparisons, CivilianMedicalChecks, CivilianMedicalEvidence,"
            " BestAction, BestTargetIndex, BestScore = PreferCivilianOffer(")
        step = step.replace("CivilianEvidence = CivilianEvidence @", "Detail = CivilianEvidence @")
        allocation = body[body.index("if (CivilianMargin <= 1)", body.index("ReadRescueOptions(")):]
        allocation = allocation[:allocation.index(";", allocation.index("CivilianProbes ="))+1]
        initial = ("BestMovePlanner = 'existing_rank'; CivilianApproachScore = 0.0; CivilianApproachID = 0;"
                   "CivilianApproachKind = 'none';"
                   "CivilianReserve = 0;" + allocation + "RemainingConcealmentChecks = Concealment; RemainingTempoCoverChecks = CoverChecks;"
                   "CandidatePath = UCArray(); BestPath = UCArray(); bHavePlan = true; bMove = false; bArea = false;"
                   "BestUnit = Soldiers[0]; BestAction = Competing; BestTargetIndex = 0;"
                   "CivilianMedicalComparisons = 6; CivilianMedicalChecks = 48; CivilianOffer = 0;"
                   "CivilianOptions = OptionList(); CivilianMedicalEvidence = ''; Detail = CivilianEvidence;")
        return compile_fragment("Compare",
            "Soldiers,CivilianMargin,RescueCivilians,FocusHistoryIndex,BestScore,Competing,CivilianEvidence,"
            "bSquadUrgentHealAvailable=False,bAnyReadyObjective=False,Concealment=6,CoverChecks=24,CivilianDelay=None",
            initial + step + "if (!bMove && CivilianOffer == 2) BestMovePlanner = 'civilian_self_heal';"
            "return (BestMovePlanner, BestScore, CivilianApproachID, BestUnit, BestPath, CivilianProbes, Detail);",env)

    def compare(self, combat_score, medical=None, competing=None, can_use_action=lambda *_: True):
        """Preserve the single-soldier interface for the medical and native scoring cases."""
        allowed, margin, _, evidence, civilians, _ = self.options()
        run = self.bind_decision(medical,can_use_action)
        return run([self.soldier], margin if allowed else -1, civilians, self.history.index,
                   combat_score, competing, evidence)[:3]

    def squad(self,count=5,have=0,available=7):
        """Supply independent caches with native direct, midpoint and blue-list calls."""
        self.history.lists = [stock.objective_list(stock.counter(have=have,available=available))]
        self.squad_calls = []
        self.squad_units = []
        for i in range(count):
            soldier = copy(self.soldier)
            soldier.ObjectID = 100+i
            soldier.cache = cache = self.squad_cache(soldier)
            soldier.GetVisualizer = lambda c=cache:NS(m_kReachableTilesCache=c,GetMobility=lambda:8.0)
            self.squad_units.append(soldier)
        return self.squad_units

    def squad_cache(self,soldier):
        """Control native endpoints and paths, without deciding safety or ranking in the fixture."""
        cache = NS(ordinary={},tiles=[],steps=[],costs={},origin=soldier.TileLocation)

        def direct(goal):
            """Record a regular attempt and return its native endpoint or origin."""
            self.squad_calls.append(("ordinary",soldier.ObjectID))
            return cache.ordinary.get((goal.X,goal.Y),soldier.TileLocation)

        def collect(tiles,limit):
            """Charge an alternate list read and enforce the native blue limit."""
            self.assertLessEqual(limit,8)
            self.squad_calls.append(("alternate",soldier.ObjectID))
            tiles[:]=cache.tiles

        def build(dest):
            """Return the configured route, including potentially dangerous intermediate tiles."""
            return True,UCArray([soldier.TileLocation,*cache.steps,dest])

        cache.UpdateTileCacheIfNeeded=Mock()
        cache.GetClosestReachableDestination=direct
        cache.GetCacheOriginAndMaxCost=lambda:(cache.origin,8.0)
        cache.GetAllPathableTiles=collect
        cache.IsTileReachable=lambda dest:dest in cache.tiles or dest in cache.ordinary.values()
        cache.GetPathCostToTile=lambda dest:cache.costs.get((dest.X,dest.Y),distance(soldier.TileLocation,dest))
        cache.BuildPathToTile=Mock(side_effect=build)
        return cache

    def decide(self,score=2.0,urgent=False,ready=False,medical=None,concealment=6,cover=24):
        """Execute all regular offers before the actual controller's single late comparison."""
        allowed,margin,_,evidence,civilians,_ = self.options()
        run = self.bind_decision(medical)
        return run(self.squad_units,margin if allowed else -1,civilians,self.history.index,
                   score,None,evidence,urgent,ready,concealment,cover,getattr(self, "delay", None))

    def test_alternate_five_soldiers_spend_only_the_four_unused_probes(self):
        """D48-like synthetic case. Only the fourth cache has a new safe blue step."""
        units=self.squad()
        units[3].cache.tiles=[tile(2,1)]
        result=self.decide()
        self.assertEqual([("ordinary",u.ObjectID) for u in units for _ in range(4)]
                         +[("alternate",u.ObjectID) for u in units[:4]],self.squad_calls)
        self.assertEqual("civilian_progress",result[0])
        self.assertGreater(result[1],2)
        self.assertEqual(20,result[2])
        self.assertIs(units[3],result[3])
        self.assertEqual([tile(0),tile(2,1)],result[4])
        self.assertEqual(4,result[5])
        self.assertIn("margin=1",result[6])
        self.assertIn("approach_kind=progress",result[6])
        self.assertIn("alternate_probes=4 alternate_reason=progress alternate_choice=move",result[6])
        self.assertEqual([0,0,0,1,0],[u.cache.BuildPathToTile.call_count for u in units])

    def test_alternate_preserves_last_soldier_rescue_and_shares_budgets(self):
        """A last soldier's ordinary ring beats unused probes. A sixth can spend the final four."""
        for size in (5,6):
            with self.subTest(size=size):
                units=self.squad(size)
                units[0].cache.tiles=[tile(2,1)]
                if size==5:
                    units[-1].cache.ordinary[6,0]=tile(4)
                result=self.decide()
                self.assertTrue(all(kind=="ordinary" for kind,_ in self.squad_calls[:size*4-1]))
                self.assertEqual(28-len(self.squad_calls),result[5])
                if size==5:
                    self.assertIs(units[-1],result[3])
                    self.assertEqual("civilian_rescue",result[0])
                    self.assertIn("approach_kind=ring",result[6])
                    self.assertIn("alternate_reason=ordinary_available",result[6])
                else:
                    self.assertEqual(("civilian_progress",20),(result[0],result[2]))
                    self.assertIn("alternate_probes=4 alternate_reason=progress",result[6])

    def test_zero_margin_reserves_four_and_preserves_direct_rescues(self):
        """Check the v156 failure in both actor orders, including each direct target of the sixth soldier."""
        for size, direct in ((5, None), (6, None), (6, 20), (6, 21)):
            for reverse in (False, True):
                with self.subTest(size=size, direct=direct, reverse=reverse):
                    units = self.squad(size, available=6)
                    rescuer, last = units[0], units[-1]
                    rescuer.cache.tiles = [tile(2,1)]
                    if direct == 20:
                        last.cache.ordinary[6,0] = tile(4)
                    elif direct == 21:
                        last.cache.ordinary[0,7] = tile(0,5)
                    if reverse:
                        units.reverse()
                    result = self.decide()
                    ordinary = sum(kind == 'ordinary' for kind, _ in self.squad_calls)
                    self.assertLessEqual(len(self.squad_calls), 28)
                    self.assertEqual(28-len(self.squad_calls), result[5])
                    self.assertIn(f'ordinary_probes={ordinary} reserved_probes=4', result[6])
                    if direct:
                        self.assertEqual(('civilian_rescue', direct), (result[0], result[2]))
                        self.assertIs(last, result[3])
                        self.assertIn('alternate_probes=0 alternate_reason=ordinary_available', result[6])
                        self.assertEqual(ordinary, len(self.squad_calls))
                    else:
                        self.assertEqual(20 if size == 5 else 24, ordinary)
                        self.assertEqual(('civilian_progress', 20), (result[0], result[2]))
                        self.assertIs(rescuer, result[3])
                        self.assertAlmostEqual(55.5126491344, result[1])
                        self.assertEqual(('alternate', 100), self.squad_calls[ordinary])
                        self.assertEqual(4 if size == 5 else 0, result[5])
                    self.history.index += 1
                    self.state.DetonationCaptureFrame = self.frame = object()

    def test_nearer_rescuer_wins_last_probe_and_checks_every_step(self):
        """A nearer actor outranks a smaller ID. An exposed intermediate tile still vetoes the move."""
        units = self.squad(6, available=6)
        last = units[-1]
        last.TileLocation = last.cache.origin = tile(1)
        last.cache.tiles = [tile(4)]
        last.cache.steps = [tile(2,1)]
        self.exposure[2,1,1] = 8.1
        result = self.decide()
        self.assertEqual(('alternate', 105), self.squad_calls[-4])
        last.cache.BuildPathToTile.assert_called_once_with(tile(4))
        self.assertEqual(('existing_rank', 2, 0), result[:3])
        self.assertIn('alternate_probes=4 alternate_reason=exposure alternate_choice=rejected', result[6])
        self.assertIn('alternate_reason=unchanged_frame', self.decide()[6])
        last.cache.BuildPathToTile.assert_called_once()

    def test_same_tile_reuses_safety_but_prices_each_ring(self):
        """The same path may be progress for one civilian and rescue for the other. Cache rejections too."""
        for blocked in (False, True):
            unit = self.squad(1, available=6)[0]
            self.second.TileLocation = tile(6,1)
            self.first.RescueRingRadius = 96
            unit.cache.ordinary.update({(6,0):tile(4), (6,1):tile(4)})
            unit.cache.tiles = [tile(4)]
            if blocked:
                self.hazards.append(tile(4))
            result = self.decide()
            unit.cache.BuildPathToTile.assert_called_once_with(tile(4))
            if blocked:
                self.assertEqual('existing_rank', result[0])
                self.assertIn('alternate_reason=no_new_endpoint', result[6])
            else:
                self.assertEqual(('civilian_rescue', 21), (result[0], result[2]))
                self.assertEqual([tile(0),tile(4)], result[4])
                self.assertIn('cover_left=23', result[6])

    def test_zero_margin_respects_other_budgets_and_control(self):
        """The reserve pays only for a new blue list and cannot grant AP, ownership or clearance."""
        for why in ('cover_budget', 'concealment_budget', 'no_markers', 'no_eligible_soldier',
                    'move_cost', 'player', 'pause', 'off', 'frame'):
            with self.subTest(why=why):
                self.setUp()
                actor = self.squad(1, available=6)[0]
                actor.cache.tiles = [tile(4)]
                if why == 'no_markers':
                    self.full_intel.EnableFullIntel = False
                    self.visible.clear()
                if why == 'no_eligible_soldier':
                    actor.IsAbleToAct = lambda:False
                if why == 'concealment_budget':
                    actor.IsConcealed = lambda:True
                if why == 'move_cost':
                    self.env['ChooseCivilianAlternative'].__globals__['ActionPointsAfterBlueMove'] = lambda _:(False, UCArray())
                if why == 'player':
                    self.active.player = 2
                if why == 'pause':
                    self.active.Pauser = object()
                if why == 'off':
                    self.state.bEnabled = False
                if why == 'frame':
                    self.frame = object()
                result = self.decide(cover=0 if why == 'cover_budget' else 24, concealment=0)
                if why in ('off','frame','pause','player'):
                    self.assertIsNone(result)
                else:
                    self.assertEqual('existing_rank', result[0])
                    self.assertIn(f'alternate_probes=0 alternate_reason={why}', result[6])
                self.assertFalse(any(kind == 'alternate' for kind, _ in self.squad_calls))
                actor.cache.BuildPathToTile.assert_not_called()

    def test_zero_margin_control_changes_after_probe(self):
        """A player switch, pause or OFF while building the path discards even a successful result."""
        for cause in ('pause','local','off','history'):
            self.setUp()
            actor = self.squad(1, available=6)[0]
            actor.cache.tiles = [tile(4)]
            build = actor.cache.BuildPathToTile.side_effect

            def change(tile):
                """Publish a changed decision context at the native path boundary."""
                if cause == 'pause':
                    self.active.Pauser = object()
                elif cause == 'local':
                    self.active.local = 2
                elif cause == 'off':
                    self.state.bEnabled = False
                else:
                    self.history.index += 1
                return build(tile)
            actor.cache.BuildPathToTile.side_effect = change
            self.assertIsNone(self.decide(), cause)
            actor.cache.BuildPathToTile.assert_called_once()
            self.active.Pauser, self.active.local, self.state.bEnabled = None, 1, True
            actor.cache.BuildPathToTile.side_effect = build
            if cause == 'history':
                self.state.DetonationCaptureFrame = self.frame = object()
                self.assertEqual('civilian_rescue', self.decide()[0])
            else:
                self.assertIn('alternate_reason=unchanged_frame', self.decide()[6])
                actor.cache.BuildPathToTile.assert_called_once()

    def test_only_eligible_units_compete_for_reserve(self):
        """A missing native move, wrong owner and exhausted pool cannot consume the last query."""
        units = self.squad(4, available=6)
        for actor in units:
            actor.cache.tiles = [tile(4)]
        units[0].owner = 2
        units[1].IsAbleToAct = lambda:False
        self.env['ChooseCivilianMove'].__globals__['HasLegalMove'] = lambda actor:actor is not units[2]
        result = self.decide()
        self.assertIs(units[3], result[3])
        self.assertEqual('civilian_rescue', result[0])
        self.assertEqual({103}, {unit for _, unit in self.squad_calls})
        self.assertEqual(1, self.squad_calls.count(('alternate', 103)))

    def emit_civilian(self, result, recorder):
        """Pass the real chosen offer and comparison to the controller's existing deferred marker."""
        source = function_body(combat.CONTROLLER.read_text(encoding="utf-8-sig"), 'MakeDecision')
        start = source.index('if (MissionRecorder != none && CivilianEvidence != "")')
        body = recording.adapt_markers(source[start:source.index(';', start)+1])
        planner, score, target, _, _, left, evidence = result
        _, _, final, _, civilians, _ = self.options()
        env = dict(MissionRecorder=recorder, CivilianEvidence=evidence, CivilianMedicalEvidence='',
                   RescueCivilians=civilians, FinalCivilianThreatID=final, CivilianApproachID=target,
                   CivilianApproachScore=score if target else 0, CivilianProbes=left, BestScore=score,
                   bMove=planner.startswith('civilian_'), BestMovePlanner=planner)
        compile_fragment('CivilianMarker', '', body, env)()

    def test_reserve_through_recorder_and_analysis(self):
        """A refusal stays separate from a real probe. Recording consumes no additional path work."""
        for available, size, cover, expected in ((6, 6, 24, 'progress'), (6, 1, 0, 'cover_budget'),
                                                  (7, 6, 24, 'progress')):
            with self.subTest(available=available, size=size, cover=cover):
                self.setUp()
                actor = self.squad(size, available=available)[0]
                actor.cache.tiles = [tile(2,1)]
                result = self.decide(cover=cover)
                budget = recording.RecorderBudgetTests()
                budget.setUp()
                logs, state = budget.install_recorder(100)
                state['Emit']('start', '|player=1|revision=mission-report-v157')
                state['Emit']('decision', f'|turn=3|history={self.history.index}')
                calls = self.squad_calls[:]
                self.emit_civilian(result, None)
                self.emit_civilian(result, budget.recorder)
                self.assertEqual(2, len(logs))
                if expected == 'progress':
                    state['Emit']('chosen', '|kind=move|move_planner=civilian_progress|unit=100|accepted=False'
                                  f'|history_before={self.history.index}|x=2|y=1|z=1')
                budget.recorder.FlushRoutineOverwatchMarkers()
                self.assertEqual(calls, self.squad_calls)
                self.assertEqual(int(expected == 'progress'), actor.cache.BuildPathToTile.call_count)
                self.assertIn('kind=civilian_choice', logs[-1])
                report = LOG.analyze_logs([('Launch.log', '\n'.join(logs))])
                decision, = report['sessions'][0]['decision_evidence']['decisions']
                row = decision['civilian_probes']
                self.assertEqual(expected, row['alternate_reason'])
                self.assertEqual(4, row['reserved_probes'])
                self.assertEqual(len(calls), row['ordinary_probes'] + row['alternate_probes'])
                self.assertEqual(result[5], row['probes_left'])
                self.assertIn('reason='+expected, LOG.human_summary(report))
                if expected == 'progress':
                    self.assertEqual(('rejected', 'move', 20), (decision['status'], row['alternate_choice'],
                                                               row['approach_target']))
                    self.assertIn('ordinary=24 reserved=4 alternate=4 left=0', LOG.human_summary(report))

    def test_bad_probe_evidence(self):
        """Reject conflicting counters, stale frames and duplicate records without altering old sessions."""
        self.squad(6, available=6)[0].cache.tiles = [tile(2,1)]
        recorder = Mock()
        self.emit_civilian(self.decide(), recorder)
        _, detail = recorder.QueueRoutineOverwatchMarker.call_args.args

        def parse(*markers, revision=157, player=1):
            """Read the actual marker after an independent decision clock."""
            lines = [record(1,'start',f'player={player}|revision=mission-report-v{revision}'),
                     record(2,'decision',f'turn=3|history={self.history.index}')]
            for entry in markers:
                lines.append(record(len(lines)+1, 'marker', 'kind=civilian_choice|details='+entry))
            data = LOG.analyze_logs([('Launch.log', '\n'.join(lines))])
            decision, = data['sessions'][0]['decision_evidence']['decisions']
            return decision.get('civilian_probes')

        self.assertEqual('move', parse(detail)['alternate_choice'])
        self.assertIsNone(parse(detail, revision=156))
        self.assertIsNone(parse(detail, player=2))
        self.assertIsNone(parse(detail, detail))
        for key, bad in (('probe_history', -1), ('ordinary_probes', 25), ('probes_left', 5), ('reserved_probes', 0),
                         ('alternate_probes', 5), ('cover_left', -1), ('available', 7), ('alternate_choice', 'skipped')):
            self.assertIsNone(parse(re.sub(rf'\b{key}=\S+', f'{key}={bad}', detail)), key)
        self.assertIsNone(parse(detail+' margin=0'))

    def test_alternate_declines_unsafe_or_unaffordable_steps(self):
        """A clear destination is insufficient when the journey fails any shared gate."""
        for case,reason in (("hazard","tile_hazard"),("exposure","exposure"),
                            ("explosive","explosive_cover"),("concealment","concealment_fixture"),
                            ("delayed","delayed_risk_or_unknown"),("unknown","delayed_risk_or_unknown"),
                            ("cost","path_cost"),("support","support"),("visited","visited"),
                            ("empty","no_new_endpoint"),("stale_cache","cache")):
            with self.subTest(case=case):
                self.setUp()
                cache=self.squad(1)[0].cache
                cache.tiles=[] if case=="empty" else [tile(4,1)]
                cache.steps=[tile(1,1)]
                if case=="hazard": self.hazards.append(tile(1,1))
                if case=="exposure": self.exposure[1,1,1]=8.1
                if case=="explosive":
                    self.env["Cover"].InspectRiskAtTile=lambda _,t,_e,b:(int(t.X==1),b-1,"")
                if case=="concealment":
                    self.env["Concealment"].InspectPathRisk=lambda _s,_p,b:(True,"fixture",b-1,1)
                if case in ("delayed","unknown"):
                    bad=(5,5,0,1) if case=="delayed" else (0,0,0,0)
                    self.delayed.ReadDelayedRisk=lambda t:bad if t.X==1 else (0,0,0,1)
                if case=="cost": cache.costs[1,1]=9
                if case=="support": self.support[1,1]=12
                if case=="visited": self.can_move.return_value=False
                if case=="stale_cache": cache.origin=tile(9)
                result=self.decide()
                self.assertEqual(("existing_rank",2.0,0),result[:3])
                self.assertEqual([],result[4])
                self.assertIn("alternate_reason="+reason,result[6])
                self.assertEqual(0 if case in ("empty","stale_cache") else 1,cache.BuildPathToTile.call_count)

    def test_alternate_never_rebuilds_an_ordinary_path(self):
        """The extra offer skips both rejected destinations and retains the real new route."""
        cache=self.squad(1)[0].cache
        cache.ordinary.update({(6,0):tile(5),(3,0):tile(4)})
        self.hazards.extend([tile(5),tile(4)])
        cache.tiles=[tile(5),tile(4),tile(0),tile(6),tile(-2),tile(2),tile(2)]
        result=self.decide()
        self.assertEqual("civilian_progress",result[0])
        self.assertEqual([tile(5),tile(4),tile(2)],[c.args[0] for c in cache.BuildPathToTile.call_args_list])

    def test_alternate_blocked_direct_and_midpoint_do_not_repeat_on_same_frame(self):
        """Toggling the controller cannot renew the extra scan. A new frame can."""
        cache=self.squad(1)[0].cache
        cache.ordinary.update({(6,0):tile(4),(3,0):tile(4)})
        self.hazards.append(tile(4))
        cache.tiles=[tile(4),tile(-1)]
        first=self.decide()
        self.assertIn("alternate_reason=no_new_endpoint",first[6])
        cache.BuildPathToTile.assert_called_once()
        cache.tiles.append(tile(2))
        self.state.bEnabled=False
        self.assertIsNone(self.decide())
        self.state.bEnabled=True
        repeat=self.decide()
        self.assertIn("alternate_probes=0 alternate_reason=unchanged_frame",repeat[6])
        self.assertEqual([],repeat[4])
        self.history.index+=1
        self.state.DetonationCaptureFrame=self.frame=object()
        self.assertEqual([tile(0),tile(2)],self.decide()[4])
        self.assertEqual(2,self.squad_calls.count(("alternate",100)))

    def test_alternate_tile_uses_two_markers_and_a_bounded_sample(self):
        """Prefer the second ring to mere progress. No extra reads for an absent third target."""
        choose=self.env["CivilianAlternateTile"]
        refs=self.options()[4]
        seen=[]

        class ObservedTiles(UCArray):
            """Record indices consulted in the native cache result."""

            def __getitem__(self,index):
                """Return the unchanged coordinate."""
                seen.append(index)
                return super().__getitem__(index)

        tiles=ObservedTiles([tile(2)]*401)
        tiles[-1]=tile(0,5)
        owner,dest=choose(tile(0),refs,tiles,UCArray(),1,1)
        self.assertEqual((self.second,tile(0,5)),(owner,dest))
        self.assertEqual(48,len(seen))
        self.assertEqual(24,len(set(seen)))
        self.assertEqual((self.first,tile(2)),choose(tile(0),refs,tiles,UCArray([dest]),1,0))
        self.assertEqual((None,None),choose(tile(0),refs,UCArray([tile(6),tile(-1)]),UCArray(),0,1))
        self.assertEqual((None,None),choose(tile(0),UCArray(),tiles,UCArray(),0,1))

    def test_alternate_scores_real_cost_and_risk_across_the_squad(self):
        """Prefer a safer and cheaper route over an earlier identical geometric offer."""
        units=self.squad(3)
        for u in units:
            u.cache.tiles=[tile(4,1)]
        units[0].cache.steps=[tile(2,2)]
        self.exposure[2,2,1]=6
        units[1].cache.costs[4,1]=7
        units[2].cache.costs[4,1]=5
        result=self.decide()
        self.assertIs(units[2],result[3])
        self.assertAlmostEqual(self.env["ScoreCivilianApproach"](1,6-sqrt(5),True,5,0,1),result[1])
        self.assertEqual(13,result[5])
        self.assertIn("alternate_probes=3 alternate_reason=ring alternate_choice=move",result[6])

    def test_alternate_declines_stale_history_or_manual_off(self):
        """Even a verified proposal from the previous soldier must be discarded on change."""
        for change in ("history","frame","off"):
            with self.subTest(change=change):
                self.setUp()
                units=self.squad()
                for u in units: u.cache.tiles=[tile(2)]
                original=units[1].cache.BuildPathToTile.side_effect

                def changed(destination):
                    """Change the live state during the second alternate's native query."""
                    if change=="history": self.history.index+=1
                    if change=="frame": self.frame=object()
                    if change=="off": self.state.bEnabled=False
                    return original(destination)

                units[1].cache.BuildPathToTile.side_effect=changed
                self.assertIsNone(self.decide())
                self.assertEqual([1,1,0,0,0],[u.cache.BuildPathToTile.call_count for u in units])

    def test_alternate_competes_with_native_last_enemy_when_two_plus_four_remain(self):
        """Real lethal scoring, native refusal and rescue rank use the same committed counter."""
        cache=self.squad(1,have=2,available=4)[0].cache
        cache.tiles=[tile(2),tile(4,1)]
        _,margin,last,_,_,positions=self.options()
        self.assertEqual((0,10),(margin,last))
        fx=combat.BindReleaseTests()
        fx.setUp()
        fx.env["Civilian"].IsNearRescueCivilian=self.env["IsNearRescueCivilian"]
        fx.enemy.TileLocation=self.hostile.TileLocation
        fx.attacker.AffectedByEffects.clear()
        fx.victim.AffectedByEffects.clear()
        fx.actions[0].AvailableTargets=UCArray([fx.targets[0]])
        args=dict(CivilianMargin=margin,FinalCivilianThreatID=last,RescueCivilianTiles=positions)
        fx.preview[10]=(12,12,0,100,0)
        found,_,_,shot=fx.choose(**args)
        self.assertTrue(found)
        self.assertGreaterEqual(shot,188)
        keep=self.decide(shot)
        self.assertEqual(("existing_rank",shot,0),keep[:3])
        self.assertIn("alternate_reason=priority",keep[6])
        self.assertFalse(self.squad_calls)
        fx.actions[0].AvailableCode="AA_NoTargets"
        self.assertFalse(fx.choose(**args)[0])
        rescue=self.decide()
        self.assertEqual(("civilian_rescue",20,tile(4,1)),(rescue[0],rescue[2],rescue[4][-1]))
        self.assertIn("approach_kind=ring",rescue[6])
        self.assertIn("alternate_reason=ring alternate_choice=move",rescue[6])
        self.assertEqual(0,self.options()[1])

    def test_alternate_preserves_policy_scope_score_and_emergencies(self):
        """No extra work for larger or unknown margins, emergencies or an adequate existing plan."""
        for have,available in ((0,8),(2,-1),(6,2),(1,4)):
            self.squad(1,have,available)[0].cache.tiles=[tile(4,1)]
            result=self.decide()
            self.assertEqual(("existing_rank",2.0,0),result[:3])
            self.assertNotIn("alternate_probes",result[6])
            self.assertNotIn(("alternate",100),self.squad_calls)
        for flags in (dict(urgent=True),dict(ready=True)):
            self.squad(1)[0].cache.tiles=[tile(4,1)]
            result=self.decide(**flags)
            self.assertIn("alternate_probes=0 alternate_reason=priority",result[6])
        self.squad(1)[0].cache.tiles=[tile(2,1)]
        result=self.decide(70)
        self.assertEqual(("existing_rank",70),result[:2])
        self.assertIn("alternate_reason=progress alternate_choice=kept_plan",result[6])

    def test_margin_unknown_met_or_unattainable(self):
        """Distinguish a last chance from an impossible or already achieved quota."""
        margin = self.env["RescueMargin"]
        self.assertEqual(0, margin(1, 6, 0, 6))
        self.assertEqual(1, margin(1, 6, 2, 5))
        self.assertLess(margin(1, 6, 1, 4), 0)
        self.assertLess(margin(1, 6, 1, -1), 0)
        self.assertLess(margin(0, 6, 6, 3), 0)

    def test_visible_marker_and_full_roster(self):
        """Compare full and restricted map knowledge. Never count an alien decoy as a rescue."""
        self.visible.remove(21)
        allowed, margin, last, _, civilians, positions = self.options()
        self.assertEqual((True, 0, 10), (allowed, margin, last))
        self.assertEqual([20,21],[ref.ObjectID for ref in civilians])
        self.full_intel.EnableFullIntel = False
        self.assertEqual([20],[ref.ObjectID for ref in self.options()[4]])
        self.full_intel.EnableFullIntel = True
        self.second.IsAlien = lambda:True
        _, _, _, _, civilians, positions = self.options()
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
        self.assertEqual(("civilian_progress", 20), (outside[0], outside[2]))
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
        self.assertEqual(("civilian_progress", 20), (mode, civilian))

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
        project = reload.compile_actual("ProjectAfterAction","Ability,UnitState,RemainingPoints,bFromRemaining=False",body,
            dict(self.env,MeetsPointRequirement=load_uc_function(economy,"MeetsPointRequirement")))
        self.env["Economy"] = NS(ProjectAfterAction=project,HasVisibleRulerReaction=lambda *_:self.ruler)
        affordable, blue = reload.bind_movement_points(self.env)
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
