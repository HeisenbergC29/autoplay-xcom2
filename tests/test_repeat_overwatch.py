"""Run #344's real history, geometry, movement and final controller choice with SDK doubles."""
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_map_sweep_fallback_v57 import compile_diagnostic_body as bind
from test_melee_additional_contact import CONTACT, Tile, ref
from test_routine_overwatch_evidence import History, ability, adapt_markers, compile_reader, rule, unit
import test_routine_overwatch_position as position
from test_ui_gating import function_body


MISSION = position.MISSION.read_text(encoding="utf-8-sig")
CONTROLLER = position.CONTROLLER.read_text(encoding="utf-8-sig")
GEOMETRY = CONTACT.read_text(encoding="utf-8-sig")
BUDGET = ("RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,"
          "RemainingTempoCoverChecks,RemainingConcealmentChecks")


def outputs(body, fields):
    """Expose UnrealScript scalar out parameters alongside each return value."""
    return re.sub(r"return ([^;]+);", rf"return (\1,{fields});", body)


def previous_turn(exclude=False, shot=11, interrupted=False, gap=False):
    """Arm two soldiers and complete one native player turn with only one shot."""
    h = History()
    f = compile_reader(h)
    f["AdvanceWindow"](h, 1, 1)
    if exclude:
        f["ExcludeFromStreak"]()
    for actor in (12, 11):
        before = h.GetCurrentHistoryIndex()
        h.add(ability(actor, 100 + actor, 'Overwatch'), {actor: unit(rifle=1)})
        f["NoteAccepted"](1, 1, actor, 100 + actor, 'Overwatch', before)
    h.add(rule("end"))
    h.add(ability(shot, 200, 'OverwatchShot', 'interrupt' if interrupted else 'none'), {shot: unit()})
    if gap:
        h.frames[3] = None
    h.add(rule("begin"), {1: NS(kind="player", PlayerTurnCount=2), 12: unit(), 11: unit()})
    f["AdvanceWindow"](h, 1, 2)
    return h, f


class IndividualEvidence(unittest.TestCase):
    """Separate the calm squad streak from the shooter's own verified history."""

    def test_partner_shot_does_not_clear_another_order(self):
        """One scan gives individual answers even in a non-routine window."""
        for combat in (False, True):
            h, f = previous_turn(combat)
            self.assertEqual(-1 if combat else 1, f["Evidence"]())
            self.assertEqual(0, f["Streak"]())
            self.assertTrue(f["HadSilentOrder"](1, 2, 12, h.GetCurrentHistoryIndex()))
            self.assertFalse(f["HadSilentOrder"](1, 2, 11, h.GetCurrentHistoryIndex()))
            self.assertFalse(f["HadSilentOrder"](1, 2, 99, h.GetCurrentHistoryIndex()))

    def test_independent_ambiguity_and_missing_frame(self):
        """A missing frame affects everyone, a doubtful reserve affects its owner."""
        for gap in (False, True):
            h, f = previous_turn(interrupted=True, gap=gap)
            self.assertEqual(-1, f["Evidence"]())
            self.assertEqual(not gap, f["HadSilentOrder"](1, 2, 12, h.GetCurrentHistoryIndex()))
            self.assertFalse(f["HadSilentOrder"](1, 2, 11, h.GetCurrentHistoryIndex()))

    def test_off_epoch_and_next_turn_without_order(self):
        """Only one consecutive player turn in the same history can consume this evidence."""
        h, f = previous_turn()
        index = h.GetCurrentHistoryIndex()
        for player, turn, frame in ((2, 2, index), (1, 3, index), (1, 2, index-1)):
            self.assertFalse(f["HadSilentOrder"](player, turn, 12, frame))
        f["ResetTracking"]()
        f["AdvanceWindow"](h, 1, 2)
        self.assertFalse(f["HadSilentOrder"](1, 2, 12, index))
        h, f = previous_turn()
        h.add(rule("end"))
        h.add(rule("begin"), {1: NS(kind="player", PlayerTurnCount=3)})
        f["AdvanceWindow"](h, 1, 3)
        self.assertFalse(f["HadSilentOrder"](1, 3, 12, h.GetCurrentHistoryIndex()))


class RepeatDecision(unittest.TestCase):
    """Use production UC through the winning order with controlled movement and visibility."""

    def setUp(self):
        """Give actor 11 a blocked origin, one covered endpoint and a visible target in group 41."""
        self.h, self.f = previous_turn(exclude=True, shot=12)
        self.fx = position.RoutineOverwatchPositionTests()
        self.fx.setUp()
        self.start, self.end = self.fx.start, self.fx.end
        self.c, self.s = self.fx.contacts, self.fx.soldier
        self.c.index = self.h.GetCurrentHistoryIndex()
        self.s.ObjectID = 11
        self.s.IsAbleToAct = lambda: True
        self.s.NumActionPoints = Mock(return_value=2)
        self.s.NumActionPointsForMoving = Mock(return_value=2)
        self.fx.lanes[self.start, 10] = self.fx.lanes[self.start, 25] = "occluded"
        self.paths = {self.end: [self.start, self.end]}
        self.risks = {}
        self.danger = set()
        self.assess = Mock(side_effect=self.assess_route)
        self.cache = NS(GetCacheOriginAndMaxCost=lambda: (self.start, 12),
                        UpdateTileCacheIfNeeded=Mock(), IsTileReachable=lambda tile: tile in self.paths,
                        GetPathCostToTile=self.fx.path_cost, BuildPathToTile=Mock(side_effect=self.build),
                        GetAllPathableTiles=lambda tiles, limit: tiles.extend(self.paths))
        self.s.GetVisualizer = lambda: NS(m_kReachableTilesCache=self.cache, GetMobility=lambda: 12)
        self.api = self.fx.evaluate.__globals__["Mission"]
        self.api.HasLegalMove = Mock(return_value=True)
        self.present = Mock(return_value=False)
        self.arm = self.c.objects[120]
        self.arm.GetMyTemplateName = lambda: "Overwatch"
        self.contact = self.bind_contact()
        self.tempo = NS(PenaltyFor=Mock(return_value=0.0))
        self.support = {}
        self.distance = lambda a, b: abs(a.X-b.X)
        self.position = Mock(side_effect=lambda _, tile: self.support.get(tile, 0.0))
        self.delayed = set()
        self.plan = self.bind_planner()
        self.compare = self.bind_controller()

    def build(self, tile, path):
        """Build the supplied native route without granting pathability elsewhere."""
        path.extend(self.paths[tile])
        return True

    def assess_route(self, soldier, path, units, objects, complete, reason, horizon,
                     pairs, tiles, los, old, full, slot=None):
        """Simulate separate movement observations for other groups and first contact."""
        if slot is not None:
            return 1, pairs-2, tiles-1, los-1, "revealed_native_geometry_los", 1
        return 0, pairs-1, tiles-1, los-1, "clear_current_snapshot_only"

    def bind_contact(self):
        """Run stock range, direct LOS, directional cover and verified group checks from UC."""
        env = vars(self.fx.contact_api)
        body = function_body(GEOMETRY, "RepeatLaneGroup")
        body = "MinRange = 0; MaxRange = 0; Uncovered = 0;" + body
        body = body.replace("class'APX_FullIntel'.default.", "FullIntel.")
        body = body.replace("Shot.GetValidWeaponRange(", "MinRange, MaxRange = Shot.GetValidWeaponRange(")
        body = re.sub(r"if \(MinRange < 0.0 \|\| MaxRange <= MinRange\s*\|\| !ReadRoutineReactionGroups\((.*?)\)"
                      r"\s*\|\| Groups.Length", r"if (MinRange < 0.0 || MaxRange <= MinRange) return -1;"
                      r"Valid, RemainingDetectors, RemainingLOS, Uncovered = ReadRoutineReactionGroups(\1);"
                      r"if (!Valid || Groups.Length", body, flags=re.S)
        lane = bind("RepeatLaneGroup", "Soldier,Shot,Position,HistoryIndex,KnownUnits,RemainingDetectors,RemainingLOS",
                    outputs(body, "RemainingDetectors,RemainingLOS"), env)
        body = "bMemberVisible = false;" + function_body(GEOMETRY, "RepeatRouteDetectors")
        others = bind("RepeatRouteDetectors", "Soldier,LaneGroup,HistoryIndex,bCombat,Immediate,KnownUnits,"
                      "OtherDetectors,RemainingDetectors", outputs(body, "RemainingDetectors"), env)
        return NS(RepeatLaneGroup=lane, RepeatRouteDetectors=others,
                  HasRoutinePairBudget=self.c.uc.HasRoutinePairBudget, AssessRoute=self.assess,
                  DescribeRouteContact=lambda status, reason, *_: f"status={status} reason={reason}")

    def bind_path(self, env):
        """Execute all stock step loops and actual risk thresholds including intermediate steps."""
        body = function_body(MISSION, "BlueRouteExposureSafe").replace(
            "for (Index = 1; Index < Path.Length; ++Index)", "for Index in range(1, Path.Length)")
        env["IsRoutineBlueExposureAllowed"] = bind("Allowed", "StartRisk,PathRisk",
            function_body(MISSION, "IsRoutineBlueExposureAllowed"), {})
        env["BlueRouteExposureSafe"] = bind("BlueRouteExposureSafe",
            "UnitState,Path,VisibleEnemies,MeleeThreatReaches,ThreatWeights,StartRisk,PeakRisk",
            outputs(body, "PeakRisk"), env)
        body = 'ContactReason = ""; ConcealmentReason = "";' + function_body(MISSION, "CheckSweepLocalPath")
        body = re.sub(r"if \(!BlueRouteExposureSafe\((.*?)\)\)",
                      r"Safe, PeakRisk = BlueRouteExposureSafe(\1); if (!Safe)", body, flags=re.S)
        return bind("CheckSweepLocalPath", "UnitState,Cache,MaxCost,Destination,Path,ReadyExplosionBounds,"
                    "Enemies,Reaches,Weights,ContactUnits,ContactInteractives,bContactSnapshotComplete,"
                    "ContactSnapshotReason,Hazards," + BUDGET + ",Evidence,Reason,PeakRisk,ExplosionSnapshot=None,InitialRisk=0,UnsafePaths=0",
                    outputs(body, BUDGET + ",Evidence,Reason,PeakRisk,InitialRisk"), env)

    def bind_planner(self):
        """Bind the native cache and scalar out parameters around the actual search."""
        env = dict(vars(self.api), FullIntel=NS(CanPlanAtTile=lambda *_: True), Contact=self.contact, FMin=min, Min=min, XGUnit=lambda obj: obj,
                   GetImmediateThreats=lambda soldier, out: out.extend(self.c.visible),
                   Combat=NS(ResolveStockReactionShot=lambda *_: self.fx.shot,
                             HasPlausibleLocalReactionLane=self.present),
                   FilterLiveThreats=Mock(), GetMeleeThreatReaches=Mock(), GetThreatWeights=Mock(),
                   Cover=NS(ReadDecisionExplosionBounds=Mock(), IsInReadyExplosionBounds=lambda *_: False),
                   Hazard=NS(HasBlockingHazard=lambda _, tile: tile in self.danger),
                   IsSweepLocalDelayedSafe=lambda _,tile,count: tile not in self.delayed, IsSupportedAdvanceStep=lambda *_: True,
                   SquadPositionScore=self.position,
                   INDEX_NONE=-1, default=NS(MinimumPositionGain=4), FMax=max, NewStep=lambda: NS(bScored=False, Outcome=""),
                   BlueRouteExplosiveSafe=lambda *_: True, Concealment=NS(InspectPathRisk=lambda *_: False),
                   ExposureRisk=lambda _, tile, *args: self.risks.get(tile, 1.0),
                   TileDistance=lambda a, b: self.distance(a, b), IsKnownCombatTile=lambda _: True,
                   IsSupportedCombatDestination=lambda *_: True, IsSupportedAdvanceDestination=lambda *_: True,
                   NearestSupportDistance=lambda *_: 1.0)
        env["RoutineEndpointBlocked"] = bind("Blocked", "Destination,BlockedEndpoints,bPriority,EmergencyRoute",
                                             function_body(MISSION, "RoutineEndpointBlocked"), env)
        env["RepeatEndpointAllowed"] = bind("Endpoint", "Soldier,Cache,Tile,bOpening,StartSupport,BlockedEndpoints",
                                            function_body(MISSION, "RepeatEndpointAllowed"), env)
        body = function_body(MISSION, "RepeatReactionShot").replace("class'APX_CombatPlanner'.static.", "Combat.")
        body = body.replace("class'X2AbilityTarget_Single'", '"single"')
        env["RepeatReactionShot"] = bind("RepeatReactionShot", "Soldier,Arm,Immediate,Reason",
                                         outputs(body, "Reason"), env)
        body = 'ContactReason = "";' + function_body(MISSION, "ConfirmRepeatOpening")
        env["ConfirmRepeatOpening"] = bind("ConfirmRepeatOpening", "Soldier,Path,ContactUnits,ContactInteractives,"
            "RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,Evidence",
            outputs(body, "RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,Evidence"), env)
        env["CheckSweepLocalPath"] = self.bind_path(env)
        env["BuildRepeatPath"] = bind("BuildRepeatPath", "Cache,Tile,bOpening,EnemyCount,RemainingLOS,Path,Reason",
                                      outputs(function_body(MISSION, "BuildRepeatPath"), "RemainingLOS,Reason"), env)
        self.bind_steps(env)
        return self.bind_search(env)

    def bind_steps(self, env):
        """Translate progress ranking and copy the native out values for the path comparison."""
        body = function_body(MISSION, "NoteRepeatStep").replace("local RepeatStep Entry;", "Entry = NewStep();")
        env["NoteRepeatStep"] = bind("NoteRepeatStep","Origin,Tile,Goal,Steps",body,env)
        for name, args in (("RepeatSupport", "Soldier,Steps,Index"),
                           ("PreferRepeatStep", "Candidate,Current"),
                           ("RankRepeatSteps", "Soldier,Steps"),
                           ("DescribeRepeatSteps", "Steps,Checked,Builds,bCutTie")):
            body = function_body(MISSION, name)
            body = body.replace("local bool bCutTie;", "bCutTie=false;")
            for start in ("Rank", "Rank + 1"):
                body = body.replace(f"for (Index = {start}; Index < Steps.Length; ++Index)",
                                    f"for Index in range({start}, Steps.Length)")
            body = body.replace("for (Index = 0; Index < Checked; ++Index)", "for Index in range(Checked)")
            env[name] = bind(name, args, body, env)
        env["SweepLocalGain"] = bind("SweepLocalGain", "Progress,StartRisk,EndRisk,StartSquad,EndSquad,Cost,MemoryPenalty",
                                     function_body(MISSION, "SweepLocalGain"), env)
        body = function_body(MISSION, "CompareRepeatSteps")
        body = 'Checked = 0; Builds = 0; CandidateEvidence = ""; StartRisk = 0; PeakRisk = 0;' + body
        body = body.replace("for (Index = 0; Index < Min(4, Steps.Length); ++Index)", "for Index in range(Min(4, Steps.Length))")
        body = body.replace("LaneGroup = class'APX_ContactEnvelope'.static.RepeatLaneGroup",
                            "LaneGroup, RemainingContactDetectors, RemainingContactLOS = Contact.RepeatLaneGroup")
        body = re.sub(r"if \(!BuildRepeatPath\((.*?)\)\)",
                      r"Built, RemainingContactLOS, Reason = BuildRepeatPath(\1); if (!Built)", body)
        body = re.sub(r"if \(!CheckSweepLocalPath\((.*?)\)\)",
                      rf"Safe, {BUDGET}, CandidateEvidence, Reason, PeakRisk, StartRisk = CheckSweepLocalPath(\1); if (!Safe)",
                      body, flags=re.S)
        body = body.replace("Comparison", "Detail")
        env["CompareRepeatSteps"] = bind("CompareRepeatSteps", "Soldier,Shot,HistoryIndex,Cache,Limit,Steps,Bounds,"
            "Enemies,Reaches,Weights,ContactUnits,ContactInteractives,ExplosionSnapshot,Hazards," + BUDGET +
            ",MarkerGoal,RouteTempo,Turn,ArmScore,Path,Evidence,Reason,ProgressGain,LaneEvidence",
            outputs(body, BUDGET + ",ProgressGain,LaneEvidence,Path,Evidence,Reason"), env)

    def bind_search(self, env):
        """Translate native by-reference returns and bounded enumeration without changing rank logic."""
        body = function_body(MISSION, "ChooseRepeatOverwatchMove")
        body = body.replace("local array<TTile> Tiles, CandidatePath, Bounds;",
                            "Tiles = UCArray(); CandidatePath = UCArray(); Bounds = UCArray();")
        body = body.replace("local array<StateObjectReference> Enemies, Immediate, OtherDetectors;",
                            "Immediate = UCArray(); OtherDetectors = UCArray();")
        body = body.replace("local array<float> Reaches, Weights;", "Reaches = UCArray(); Weights = UCArray();")
        body = 'Probes = 0; Risk = 0; CandidateEvidence = "";' + body
        body = body.replace("Shot = RepeatReactionShot(", "Shot, Reason = RepeatReactionShot(")
        body = re.sub(r"(StartLane|LaneGroup) = class'APX_ContactEnvelope'.static.RepeatLaneGroup",
                      r"\1, RemainingContactDetectors, RemainingContactLOS = Contact.RepeatLaneGroup", body)
        body = body.replace("Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);",
                            "Origin, MaxCost = Cache.GetCacheOriginAndMaxCost();")
        body = body.replace("for (Index = 0; Index < Min(24, Tiles.Length) && Probes < 4; ++Index)",
                            "for Index in range(Min(24, Tiles.Length))").replace(
                            'if (RemainingContactTiles <= 0', 'if (Probes >= 4) break; if (RemainingContactTiles <= 0')
        body = re.sub(r"if \(!class'APX_ContactEnvelope'.static.RepeatRouteDetectors\((.*?)\)\)",
                      r"Valid, RemainingContactDetectors = Contact.RepeatRouteDetectors(\1); if (!Valid)", body, flags=re.S)
        body = re.sub(r"if \(!BuildRepeatPath\((.*?)\)\)",
                      r"Built, RemainingContactLOS, Reason = BuildRepeatPath(\1); if (!Built)", body)
        body = re.sub(r"if \(!CheckSweepLocalPath\((.*?)\)\)",
                      rf"Safe, {BUDGET}, CandidateEvidence, Reason, Risk, InitialRisk = CheckSweepLocalPath(\1); if (!Safe)",
                      body, flags=re.S)
        body = re.sub(r"if \(bOpening && !ConfirmRepeatOpening\((.*?)\)\)\s*continue;",
                      r"if (bOpening) { Opened, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS,"
                      r" CandidateEvidence = ConfirmRepeatOpening(\1); if (!Opened) continue; }", body, flags=re.S)
        # Forward the same out tuple when the progress comparison is the final call.
        body = outputs(body, BUDGET + ",ProgressGain,LaneEvidence,Path,Evidence,Reason")
        body = re.sub(r"return \(CompareRepeatSteps\((.*?)\),RemainingContactDetectors,[^;]*;",
                      r"return CompareRepeatSteps(\1);", body, flags=re.S)
        return bind("ChooseRepeatOverwatchMove", "Soldier,Arm,HistoryIndex,bCombat,BlockedEndpoints,ContactUnits,"
                    "ContactInteractives,ExplosionSnapshot,Hazards," + BUDGET + ",Path,Evidence,Reason,"
                    "bOwnSweep=False,SweepGoal=None,MarkerGoal=None,RouteTempo=None,Turn=2,ArmScore=2,"
                    "ProgressGain=0,LaneEvidence=''", body, env)

    def bind_controller(self):
        """Execute the actual legality checks and queued comparison before the normal dispatch path."""
        body = adapt_markers(function_body(CONTROLLER, "CompareRepeatOverwatch"))
        body = body.replace("class'APX_ContactEnvelope'.static.", "Contact.")
        body = body.replace("class'APX_CombatPlanner'.static.", "Combat.")
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("class'APX_CombatPlanner'.default.", "Defaults.")
        counters = "RemainingDetectors,RemainingTiles,RemainingLOS,RemainingCover,RemainingConcealment"
        body = body.replace("bBetter = Mission.ChooseRepeatOverwatchMove", "bBetter, " + counters +
                            ", ProgressGain, LaneEvidence, Path, Evidence, Reason = Mission.ChooseRepeatOverwatchMove")
        body = 'Hazards = none; bBetter = false;' + body
        self.api.ChooseRepeatOverwatchMove = self.plan
        return bind("CompareRepeatOverwatch", "Soldier,Action,TargetIndex,Turn,HistoryIndex,bCombat,ContactUnits,"
                    "ContactInteractives,ExplosionSnapshot,RemainingDetectors,RemainingTiles,RemainingLOS,"
                    "RemainingCover,RemainingConcealment,Path,Evidence,Sweep,ArmScore,ProgressGain,ComparedArmID",
                    outputs(body, "Path,Evidence,ProgressGain,ComparedArmID"),
                    dict(Mission=self.api, Contact=NS(CompareSharedApproach=lambda *_: 0),
                         Combat=NS(ResolveStockReactionShot=lambda *_:self.fx.shot),
                         RoutineOverwatch=NS(HadSilentOrder=self.f["HadSilentOrder"]),
                         XCOMHISTORY=self.c.history, XComGameState_Ability=lambda obj: obj,
                         MissionRecorder=self.fx.recorder, CanUseAction=self.fx.use_action, CanUseMove=self.fx.use_move,
                         RouteTempo=self.tempo,
                         HasAmbushStationaryHazard=lambda _: False, CollectRoutineBlockedEndpoints=Mock(),
                         DetonationDecisionHistory=-1, INDEX_NONE=-1, Defaults=NS(OverwatchAbilities=UCArray(["Overwatch"]))))

    def search(self, combat=True, pairs=128, los=120, blocked=()):
        """Read the actual search result with caller-owned work limits."""
        return self.plan(self.s, self.arm, self.c.index, combat, UCArray(blocked), self.c.known,
                         UCArray(), None, None, pairs, 20, los, 20, 6, UCArray(), "", "")

    def test_current_occlusion_and_new_covered_line(self):
        """The actor without a reaction can use a covered line to the already visible group."""
        result = self.search()
        self.assertTrue(result[0], result)
        self.assertEqual(self.paths[self.end], result[-3])
        self.assertIn("group=41", result[-2])
        self.assertEqual([25], [r.ObjectID for r in self.assess.call_args.args[2]])

    def test_move_cost_and_current_reaction_are_independent(self):
        """One AP, movement-only points, a two-AP stance or an existing native target all preserve the arm."""
        self.s.NumActionPoints.return_value = 1
        self.assertEqual("not_full_ap", self.search()[-1])
        self.s.NumActionPoints.return_value = 2
        self.s.NumActionPointsForMoving.return_value = 1
        self.assertEqual("not_full_ap", self.search()[-1])
        self.s.NumActionPointsForMoving.return_value = 2
        self.fx.cost.GetPointCost.return_value = 2
        self.assertEqual("move_or_reserve_unavailable", self.search()[-1])
        self.fx.cost.GetPointCost.return_value = 1
        self.present.return_value = True
        self.assertEqual("current_target", self.search()[-1])
        self.cache.BuildPathToTile.assert_not_called()

    def test_no_gain_partial_geometry_and_unsupported_cover(self):
        """A missing ray, a peek, an exposed target line or multiple groups cannot supply the improvement."""
        for case in ("missing", "truncated", "occluded", "peek"):
            self.fx.lanes[self.end, 10] = case
            self.assertFalse(self.search()[0], case)
        self.fx.lanes[self.end, 10] = "clear"
        self.fx.uncovered.add((self.end, self.c.target.TileLocation))
        self.assertFalse(self.search()[0])
        self.fx.uncovered.clear()
        self.fx.lanes[self.end, 25] = "clear"
        self.assertFalse(self.search()[0])
        self.fx.lanes[self.end, 10] = "occluded"
        self.assertEqual("other_or_unknown_group", self.search()[-1])
        self.fx.lanes[self.start, 10] = "clear"
        self.assertEqual("origin_lane_present", self.search()[-1])
        self.cache.BuildPathToTile.assert_not_called()

    def test_failed_or_unsafe_path_and_visited_endpoint(self):
        """Neither an attractive endpoint nor a low final risk justifies an unsafe intermediate step."""
        middle = Tile(1, 3, 0)
        self.paths[self.end].insert(1, middle)
        self.assertFalse(self.search(blocked=[self.end])[0])
        self.cache.BuildPathToTile.assert_not_called()
        self.danger.add(middle)
        self.assertEqual("sweep_local_unsafe_step", self.search()[-1])
        self.danger.clear()
        self.risks[middle] = 20
        self.assertEqual("sweep_local_exposure_rejected", self.search()[-1])
        self.risks.clear()
        self.fx.path_cost.return_value = 14
        self.assertFalse(self.search()[0])

    def test_rank_by_peak_then_shorter_path(self):
        """The lower-risk route wins even when enumerated second. Tied routes prefer fewer steps."""
        second = Tile(1, 3, 0)
        middle = Tile(2, 3, 0)
        self.paths[second] = [self.start, middle, second]
        self.fx.lanes[second, 10], self.fx.lanes[second, 25] = "clear", "occluded"
        self.risks[self.end] = 3.0
        self.risks[middle] = 2.0
        self.assertEqual(self.paths[second], self.search()[-3])
        self.risks[middle] = 3.0
        self.paths = dict(reversed(list(self.paths.items())))
        self.assertEqual(self.paths[self.end], self.search()[-3])

    def test_stationary_for_unknown_work_and_no_new_group(self):
        """An unknown snapshot, insufficient budget or a new observer disqualifies the path."""
        for pairs, los in ((1, 120), (128, 1), (2, 120), (128, 5)):
            self.assertFalse(self.search(pairs=pairs, los=los)[0])
        self.c.full_intel.EnableFullIntel = False
        self.assertFalse(self.search()[0])
        self.c.full_intel.EnableFullIntel = True
        self.assess.side_effect = lambda *_: (1, 20, 10, 10, "revealed_native_geometry_los")
        self.assertFalse(self.search()[0])
        self.c.visible.clear()
        self.assertEqual("other_or_unknown_group", self.search(combat=True)[-1])

    def test_opening_keeps_actual_slot_and_checks_all_concealment_detectors(self):
        """The first revealed contact still carries its real opening slot for the squad preparation gate."""
        self.c.visible.clear()
        result = self.search(combat=False)
        self.assertTrue(result[0], result)
        self.assertTrue(result[-2].startswith("status=1 reason=revealed_native_geometry_los opening_slot=1 "))
        self.assertEqual([25], [r.ObjectID for r in self.assess.call_args_list[0].args[2]])
        self.assertEqual([10, 25], [r.ObjectID for r in self.assess.call_args.args[2]])
        self.paths[self.end].insert(1, Tile(2, 3, 0))
        self.assertFalse(self.search(combat=False)[0])
        self.s.IsConcealed.return_value = True
        self.assertTrue(self.search(combat=False)[0])
        self.assertEqual([10, 25], [r.ObjectID for r in self.assess.call_args.args[2]])

    def test_unconfirmed_first_contact_fails_closed(self):
        """Missing or non-LOS evidence cannot be promoted to an observed opening."""
        self.c.visible.clear()
        self.assess.side_effect = [(0, 40, 10, 40, "clear_current_snapshot_only"),
                                   (-1, 35, 9, 37, "native_peek_unverified", 0)]
        self.assertEqual("opening_unverified", self.search(combat=False)[-1])

    def test_bounded_native_work(self):
        """A large native endpoint list cannot exceed the probe cap, even after rejections."""
        for i in range(30):
            tile = Tile(i, 3, 0)
            self.paths[tile] = [self.start, tile]
            self.fx.lanes[tile, 10], self.fx.lanes[tile, 25] = "clear", "occluded"
        self.cache.BuildPathToTile.side_effect = lambda *_: False
        self.assertFalse(self.search()[0])
        self.assertEqual(4, self.cache.BuildPathToTile.call_count)

    def choose(self, waits=3, score=5.0, urgent=False, combat=True, enabled=True, sweep=None):
        """Execute the actual winning action replacement with the real patrol wait budget and submit doubles."""
        controller = function_body(CONTROLLER, "MakeDecision")
        start = controller.index("if (bHavePlan && !bMove && !bArea && BestUnit != none && BestScore <= 5.0")
        body = controller[start:controller.index('if (bHavePlan && bMove && BestUnit != none && BestMovePlanner', start)]
        body = re.sub(r"if \(CompareRepeatOverwatch\((.*?)\)\)",
                      r"Found, CandidatePath, CandidateContactEvidence, RepeatGain, ComparedRepeatArmID = CompareRepeatOverwatch(\1); if (Found)",
                      body, flags=re.S)
        body += ("if (bMove) { SendMove(BestUnit, BestPath); }"
                 "else { SendArm(BestUnit, BestAction); } return (bMove, BestScore, BestMissionContactEvidence);")
        wait_body = function_body(position.CLASSES.joinpath("APX_PatrolAmbushPlanner.uc").read_text(),
                                  "CanWaitWindow")
        wait = bind("CanWaitWindow", "bEnabled,bWindowExpired,bStaged,bArmed,Moves,Reactions,WaitsCompleted,MaxTurns",
                    wait_body, dict(Clamp=lambda n, lo, hi: min(hi, max(lo, n))))
        env = dict(bHavePlan=True, bArea=False, bContactSnapshotComplete=True, bSquadOverwatchSafe=True,
                   bEnabled=enabled, XCOMHISTORY=self.h, DetonationCaptureHistory=self.h,
                   DetonationCaptureFrame=self.h.GetGameStateFromHistory(self.c.index),
                   bAnyReadyObjective=False, bSquadUrgentHealAvailable=urgent, CivilianMargin=-1,
                   bRoutineOverwatchHold=False, bSelectedPatrolReaction=False, AmbushPreparationActions=0,
                   PatrolAmbushPlanner=NS(CanWaitForContact=lambda: wait(True, False, True, True, 1, 1, waits, 3)),
                   CompareRepeatOverwatch=self.compare, BestUnit=self.s, BestAction=self.fx.arm, BestTargetIndex=0,
                   PlayerState=NS(PlayerTurnCount=2), FocusHistoryIndex=self.c.index, bCombatThreats=combat,
                   ContactSnapshotUnits=self.c.known, ContactSnapshotInteractives=UCArray(), ExplosionSnapshot=None,
                   RemainingRoutineContactChecks=128, RemainingContactTiles=32, RemainingContactLOS=120,
                   RemainingTempoCoverChecks=20, RemainingConcealmentChecks=6, BestLocations=UCArray(),
                   RepeatSweep=sweep or NS(Soldier=None,FailedGoal=None,MarkerGoal=None),
                   SendMove=self.fx.moves, SendArm=self.fx.arms, FMax=max)
        init = ('ComparedRepeatArmID = 0; RepeatGain = 0; Found = false; CandidatePath = UCArray(); CandidateContactEvidence = "";'
                'BestMissionContactEvidence = ""; bMove = false;')
        return bind("Decision", "BestScore", init + body, env)(score)

    def test_fourth_turn_can_reposition_without_replacing_protected_waits(self):
        """Three justified waits are retained. The next turn can move with genuine prior evidence."""
        self.c.visible.clear()
        for waits in range(3):
            self.assertFalse(self.choose(waits, 2.0, combat=False)[0])
        self.cache.BuildPathToTile.assert_not_called()
        move, score, detail = self.choose(3, 2.0, combat=False)
        self.assertTrue(move)
        self.assertGreater(score, 2.0)
        self.assertIn("repeat_overwatch=covered_lane", detail)
        self.fx.moves.assert_called_once_with(self.s, self.paths[self.end])
        self.assertEqual(3, self.fx.arms.call_count)
        self.assertIn("move_preferred=True", self.fx.recorder.QueueRoutineOverwatchMarker.call_args.args[1])

    def test_revalidate_before_replacing_the_order(self):
        """A failed visit check, OFF, an urgent choice or a better order must not dispatch the route."""
        self.assertFalse(self.choose(score=17)[0])
        self.assertFalse(self.choose(urgent=True)[0])
        self.cache.BuildPathToTile.assert_not_called()
        self.fx.use_move.return_value = False
        self.assertFalse(self.choose()[0])
        self.assertIn("move_revalidation_failed", self.fx.recorder.QueueRoutineOverwatchMarker.call_args.args[1])
        self.f["ResetTracking"]()
        self.fx.use_move.return_value = True
        self.assertFalse(self.choose()[0])
        self.fx.moves.assert_not_called()
        self.assertEqual(1, self.cache.BuildPathToTile.call_count)

    def test_combat_order_flows_from_history_to_normal_movement(self):
        """The partner's resolved reaction allows actor 11 to move, without bypassing the normal order."""
        move, _, detail = self.choose()
        self.assertTrue(move)
        self.assertIn("contact_scope=other_groups", detail)
        self.fx.moves.assert_called_once_with(self.s, self.paths[self.end])
        self.fx.arms.assert_not_called()
        self.fx.use_action.assert_called_once()
        self.fx.use_move.assert_called_once()
        self.assertEqual(2, self.api.HasLegalMove.call_count)

    def test_pause_or_replaced_frame_discards_both_orders(self):
        """A stop or a new committed frame during route checks prevents either submission."""
        self.assertIsNone(self.choose(enabled=False))

        def advance_during_path(tile, path):
            """Insert a committed state while the cache returns a legal route."""
            self.h.add(None)
            return self.build(tile, path)

        self.cache.BuildPathToTile.side_effect = advance_during_path
        self.assertIsNone(self.choose())
        self.fx.moves.assert_not_called()
        self.fx.arms.assert_not_called()
