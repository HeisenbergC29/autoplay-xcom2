"""Exercise the Psi Bomb comparison with real UC fragments and native API doubles."""

from copy import copy
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_civilian_rescue_choice as civilian
from test_live_unit_stats import UCArray
import test_pending_detonation as detonation
from test_pending_detonation import Tile, field, ref
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function

CONTROLLER = (CLASSES / "APX_Controller.uc").read_text(encoding="utf-8-sig")
PLANNER = (CLASSES / "APX_MissionPlanner.uc").read_text(encoding="utf-8-sig")


class OutlineFixture:
    """Connect the native active-center reader to the real decision view."""

    def __init__(self, read=None):
        """Use a real stage-two contract, or inject a reader for roster-bound tests."""
        native = detonation.PendingDetonationTests()
        native.setUp()
        self.native = native
        native.damage.EffectDamageValue = NS(Damage=5, PlusOne=62)
        self.visible = UCArray([ref(native.source.ObjectID)])
        self.own = UCArray()
        capture = function_body(native.source_text, "CaptureDecisionDetonations")
        capture = capture.replace("RemainingQueries = 2", "RemainingQueries = [2]")
        capture = capture.replace("for (Index = 0; Index < Min(128, VisibleEnemies.Length); ++Index)",
                                  "for Index in range(Min(128, VisibleEnemies.Length))")
        capture = capture.replace("if (ReadPendingDetonation(", "Field = MakeField(); if (ReadPendingDetonation(")
        capture = capture.replace("return DecisionFields.Length > 0;",
                                  "return (DecisionFields.Length > 0, bDecisionCoverageComplete);")
        env = dict(native.env, **native.helpers, Clamp=lambda n, lo, hi: min(hi, max(lo, n)))
        if read is not None:
            env.update(ReadPendingDetonation=read, XComGameState_Unit=lambda source: source)
        self.capture = compile_fragment("capture", "PlayerID,VisibleEnemies,DecisionFields", capture, env)
        estimate = function_body(native.source_text, "EstimateDetonationExposure")
        estimate = estimate.replace("bComplete = bDecisionCoverageComplete;", "Estimate = 0.0; bComplete = bDecisionCoverageComplete;")
        estimate = estimate.replace("for (Index = 0; Index < DecisionFields.Length; ++Index)",
                                    "for Index in range(DecisionFields.Length)")
        estimate = estimate.replace("foreach DecisionFields[Index].PreviewTiles(PreviewTile)",
                                    "for PreviewTile in DecisionFields[Index].PreviewTiles")
        estimate = re.sub(r"return ([^;]+);", r"return (\1, Coverage);", estimate)
        self.estimate_with_coverage = compile_fragment("estimate", "Tile,DecisionFields,bDecisionCoverageComplete", estimate, env)
        self.estimate = lambda tile, fields, coverage: self.estimate_with_coverage(tile, fields, coverage)[0]

    def view(self, pinions=None):
        """Create a fresh per-decision view with UC-style instance fields."""
        fields = UCArray()
        complete = False

        def capture(player, visible):
            """Populate only this decision's observation."""
            nonlocal complete
            found, complete = self.capture(player, visible, fields)
            return found

        memory = NS(PinionsWitness=None, bDecisionPinions=False, DecisionFields=fields)
        view = NS(CaptureDecisionDetonations=capture,
                  EstimateDetonationExposure=lambda target: self.estimate(target, fields, complete))
        env = dict(self.native.env, Memory=memory, CaptureDecisionDetonations=capture, FMax=max,
                   NewPinions=lambda: pinions or NS(PreparePlanningEstimate=lambda *_:False),
                   EstimatePsi=lambda target: self.estimate_with_coverage(target, fields, complete))
        for name, args in (
                ("CaptureDelayedThreats", "PlayerID,VisibleEnemies"),
                ("ReadDelayedRisk", "Tile"),
                ("CanReduceDelayedRisk", "Tile,Before"),
                ("CheckRetainedPsiExit", "Start,End")):
            body = function_body(self.native.source_text, name)
            body = re.sub(r"\b(PinionsWitness|bDecisionPinions|DecisionFields)\b", r"Memory.\1", body)
            body = body.replace("new(self) class'APX_PinionsKnowledge'", "NewPinions()")
            if name == "ReadDelayedRisk":
                body = "PinionsDamage = PinionsCasts = 0;" + body
                body = body.replace("PsiDamage = EstimateDetonationExposure(Tile, PsiCoverage);",
                                    "PsiDamage, PsiCoverage = EstimatePsi(Tile);")
                body = body.replace("Memory.PinionsWitness.ReadPlanningExposure(Tile, PinionsDamage, PinionsCenters, PinionsCasts, PinionsCoverage);",
                                    "PinionsDamage, PinionsCenters, PinionsCasts, PinionsCoverage = Memory.PinionsWitness.ReadPlanningExposure(Tile);")
                body = re.sub(r"return ([^;]+);", r"return (\1, Damage, PinionsCenters, Coverage, PsiDamage);", body)
            if name == "CanReduceDelayedRisk":
                body = body.replace("After = ReadDelayedRisk(Tile, Damage, Centers, Coverage, PsiDamage);",
                                    "After, Damage, Centers, Coverage, PsiDamage = ReadDelayedRisk(Tile);")
                body = re.sub(r"return ([^;]+);", r"return (\1, Relief);", body)
            if name == "CheckRetainedPsiExit":
                body = re.sub(r"(\w+) = ReadDelayedRisk\((\w+), Damage, Centers, Coverage, PsiDamage\);",
                              r"\1, Damage, Centers, Coverage, PsiDamage = ReadDelayedRisk(\2);", body)
                body = re.sub(r"return (true|false);", r"return (\1, Relief, Reason);", body)
            env[name] = compile_fragment(name, args, body, env)
            setattr(view, name, env[name])
        return view


class DetonationOutlineTests(unittest.TestCase):
    """Check capture budget, overlap, known damage and stale observations."""

    def test_capture_is_current_and_resets_after_expiry(self):
        """An expired effect or replaced committed frame invalidates its old outline."""
        fixture = OutlineFixture()
        fixture.native.offer_preview(fixture.native.center)
        view = fixture.view()
        self.assertTrue(view.CaptureDecisionDetonations(1, fixture.visible))
        self.assertAlmostEqual(5.62, view.EstimateDetonationExposure(fixture.native.center))
        self.assertEqual(0, view.EstimateDetonationExposure(Tile(11, 20, 2)))
        fixture.native.frame = object()
        self.assertEqual(-1, view.EstimateDetonationExposure(fixture.native.center))
        fixture.native.effect.bRemoved = True
        self.assertFalse(view.CaptureDecisionDetonations(1, fixture.visible))
        self.assertEqual(-1, view.EstimateDetonationExposure(fixture.native.center))

    def test_overlap_partial_coverage_and_no_damage_metadata(self):
        """A positive overlap adds nominal damage; partial coverage forbids an outside claim."""
        fixture = OutlineFixture()
        native = fixture.native
        native.offer_preview(native.center)
        _, observed = native.read(budget=[1])
        fields = UCArray([observed, copy(observed)])
        self.assertAlmostEqual(11.24, fixture.estimate(native.center, fields, False))
        self.assertEqual(-1, fixture.estimate(Tile(11, 20, 2), fields, False))
        native.damage.EffectDamageValue.Damage = 0
        self.assertEqual(-1, fixture.estimate(native.center, fields, True))

    def test_retained_exit_requires_complete_psi_and_all_overlapping_outlines(self):
        """Actual estimator rejects a second Psi field, incomplete coverage and a Pinions overlap."""
        fixture=OutlineFixture()
        native=fixture.native
        dest=Tile(11,20,3)
        native.offer_preview(native.center)
        view=fixture.view()
        self.assertTrue(view.CaptureDelayedThreats(1,fixture.visible))
        self.assertEqual((True,5.62,"retained_exit_outline_clear"),
                         view.CheckRetainedPsiExit(native.center,dest))
        self.assertEqual((False,0.0,"retained_exit_no_psi_exposure"),
                         view.CheckRetainedPsiExit(dest,native.center))
        capture=fixture.capture

        def overlap(player,visible,fields):
            """Add a second controlled current native outline to the real estimator."""
            found,complete=capture(player,visible,fields)
            if found:
                second=copy(fields[0])
                second.SourceID=22
                second.Center=dest
                second.PreviewTiles=UCArray([dest])
                fields.AddItem(second)
            return found,complete

        fixture.capture=overlap
        self.assertTrue(view.CaptureDelayedThreats(1,fixture.visible))
        self.assertEqual((False,0.0,"retained_exit_endpoint_exposed"),
                         view.CheckRetainedPsiExit(native.center,dest))
        fixture.capture=capture
        fixture.visible.extend(ref(800+i) for i in range(129))
        self.assertTrue(view.CaptureDelayedThreats(1,fixture.visible))
        self.assertEqual((False,0.0,"retained_exit_origin_unknown"),
                         view.CheckRetainedPsiExit(native.center,dest))
        fixture.visible=UCArray([ref(native.source.ObjectID)])
        pinions=NS(PreparePlanningEstimate=lambda *_:True,
                   ReadPlanningExposure=lambda tile:(4.0,1,1,1) if tile==dest else (0.0,0,0,1))
        mixed=fixture.view(pinions)
        self.assertTrue(mixed.CaptureDelayedThreats(1,fixture.visible))
        self.assertEqual((False,0.0,"retained_exit_endpoint_exposed"),
                         mixed.CheckRetainedPsiExit(native.center,dest))
        native.effect.bRemoved=True
        self.assertTrue(mixed.CaptureDelayedThreats(1,fixture.visible))
        self.assertEqual((False,0.0,"retained_exit_no_psi_exposure"),
                         mixed.CheckRetainedPsiExit(dest,native.center))
        # Pinions-only relief still uses its existing independent witness.
        self.assertEqual((True,4.0),mixed.CanReduceDelayedRisk(native.center,4.0))

    def test_capture_deduplicates_visible_sources(self):
        """Several squad observers can present the same active caster once per observer."""
        fixture = OutlineFixture()
        fixture.native.offer_preview(fixture.native.center)
        repeated = UCArray(fixture.visible * 40)
        fields = UCArray([field()])
        self.assertEqual((True, True), fixture.capture(1, repeated, fields))
        self.assertEqual(1, len(fields))
        self.assertEqual(1, fixture.native.radius.GetValidTilesForLocation.call_count)

    def test_capture_bounds_source_and_preview_work(self):
        """A third supported center or a truncated roster invalidates negative coverage."""
        def read(_player, source, output, budget):
            """Enforce the already tested reader's query budget and source identity."""
            if source is None:
                return False
            output.SourceID = source.ObjectID
            if budget[0] > 0:
                budget[0] -= 1
                output.PreviewTiles.AddItem(Tile(10, 20, 3))
            return True

        fixture = OutlineFixture(read)
        fixture.native.objects.update({999: ref(999), 1000: ref(1000)})
        visible = UCArray([*fixture.visible, ref(999), ref(1000)])
        fields = UCArray()
        self.assertEqual((True, False), fixture.capture(1, visible, fields))
        self.assertEqual([fixture.native.source.ObjectID, 999], [result.SourceID for result in fields])
        self.assertTrue(all(result.PreviewTiles.Length == 1 for result in fields))
        source_truncated = UCArray([ref(i) for i in range(1200, 1232)] + [*fixture.visible])
        self.assertEqual((False, False), fixture.capture(1, source_truncated, fields))
        reference_truncated = UCArray([ref(500)] * 128 + [*fixture.visible])
        self.assertEqual((False, False), fixture.capture(1, reference_truncated, fields))


class DetonationDecisionTests(unittest.TestCase):
    """Run the normal decision gate with actual observation, exit and reload logic."""

    def setUp(self):
        """Share the existing full-path check and supply stable native Unit and cache doubles."""
        self.fixture = OutlineFixture()
        self.native = self.fixture.native
        self.native.offer_preview(self.native.center, Tile(9, 20, 3), Tile(10, 21, 3))
        self.safety = civilian.CivilianChoiceTests()
        self.safety.setUp()
        self.hazards = self.safety.hazards
        self.markers = []
        self.combat = NS(ReadReloadPointCost=Mock(return_value=(1, 1, 1)))
        self.pinions = None
        self.controller = NS(DetonationHazards=None, DetonationDecisionHistory=-1,
                             DetonationCaptureHistory=None, DetonationCaptureFrame=None,
                             RetainedDetonationMoves=UCArray(), MissionRecorder=NS(
            QueueRoutineOverwatchMarker=lambda _, line: self.markers.append(line)))
        self.visits = UCArray()
        self.env = dict(self.safety.env, XCOMHISTORY=self.native.history, ControllerState=self.controller,
                        Combat=self.combat, str=str, X2ReachableTilesCache=lambda cache: cache,
                        X2AbilityCost_ActionPoints=lambda cost: cost,
                        XComGameState_Ability=lambda ability: ability,
                        GetMoveAttackOptions=lambda soldier, _: soldier.attacks,
                        IsSupportedCombatDestination=lambda *_: True,
                        CanUseMove=compile_fragment("CanUseMove",
                            "UnitState,Path,bEmergencyRevisit=False,bVerifiedReposition=False,ScanReason=''",
                            function_body(CONTROLLER, "CanUseMove"), dict(VisitedPositions=self.visits,
                            IsPostRevealShotReturn=load_uc_function(CLASSES / "APX_Controller.uc", "IsPostRevealShotReturn"))),
                        NewView=lambda: self.fixture.view(self.pinions),
                        INDEX_NONE=-1, DecisionInterval=0.25,
                        ScoreDetonationExit=load_uc_function(CLASSES / "APX_MissionPlanner.uc", "ScoreDetonationExit"))
        self.native.history.IterateOwnedUnits = lambda: self.fixture.own
        self.env["ReadDetonationPathAP"] = compile_fragment("path_ap", "Cache,Path,Mobility,MaxAP",
            function_body(PLANNER, "ReadDetonationPathAP"), self.env)
        self.env["ReadPathAPDetails"] = compile_fragment("path_ap_details", "Cache,Path,Mobility,MaxAP",
            re.sub(r"return (0|CostAP);", r"return (\1, RejectReason, RejectStep);",
                   function_body(PLANNER, "ReadDetonationPathAP")), self.env)
        self.env["DescribeDetonationStep"] = compile_fragment("edge", "Path,Step,RouteKind",
            function_body(PLANNER, "DescribeDetonationStep"), self.env)
        self.env["DetonationCostReason"] = compile_fragment("cost_reason", "Cost,Mobility,MaxAP",
            function_body(PLANNER, "DetonationCostReason"), self.env)
        self.env["DescribeDetonationRejection"] = compile_fragment("route_report",
            "ScanReason,ScanLimit,ScanEdge,RetainedDetail,RetainedEdge,bFound",
            function_body(CONTROLLER, "DescribeDetonationRejection"), self.env)
        self.env["ReloadKeepsDetonationExit"] = self.bind_reload()
        self.env["Mission"] = NS(ChooseDetonationExit=self.bind_exit(), ApplyConstructiveSoftPenalty=
            load_uc_function(CLASSES / "APX_MissionPlanner.uc", "ApplyConstructiveSoftPenalty"))
        for method in ("HasLegalMove","IsKnownCombatTile","IsSupportedCombatDestination",
                       "ReadDetonationPathAP","CheckTimedObjectPath","GetMoveAttackOptions","ScoreDetonationExit",
                       "ReadPathAPDetails","DetonationCostReason","DescribeDetonationStep"):
            setattr(self.env["Mission"],method,self.env[method])
        self.env["CaptureDetonationDecision"] = self.bind_capture()
        self.env["IsCurrentDetonationDecision"] = compile_fragment("current_detonation_decision","HistoryIndex",
            self.bind_controller_state(function_body(CONTROLLER,"IsCurrentDetonationDecision")),self.env)
        self.env["CanCompareCurrentDetonationDecision"] = compile_fragment("compare_current_epoch","HistoryIndex",
            self.bind_controller_state(function_body(CONTROLLER,"CanCompareCurrentDetonationDecision")),self.env)
        self.env["SameDetonationPath"] = compile_fragment("same_detonation_path","First,Second",
            function_body(CONTROLLER,"SameDetonationPath").replace(
                "for (Step = 0; Step < First.Length; ++Step)","for Step in range(First.Length)"),self.env)
        self.env["RememberDetonationMove"] = self.bind_remember()
        self.env["VerifyRetainedDetonationPath"] = self.bind_verify_retained()
        self.env["TryRetainedDetonationExit"] = self.bind_try_retained()
        self.env["ReadDetonationMoveIncrease"] = self.bind_move_increase()
        self.env["ScoreDetonationMove"] = self.bind_move_score()
        self.env["TraceCandidateMove"] = compile_fragment("trace_move", "UnitState,Path,Score",
            function_body(CONTROLLER, "TraceCandidateMove"), dict(MissionRecorder=None, RecordCandidateScores=False))
        rank_body = function_body(CONTROLLER, "RankDetonationMove")
        self.rank = compile_fragment("rank_move", "Soldier,Path,Score",
            rank_body.replace("return TraceCandidateMove(Soldier, Path, Score);",
                              "return (TraceCandidateMove(Soldier, Path, Score), Score);"), self.env)
        self.allows_preparation = compile_fragment("allows_preparation", "Soldier,Path,ReferenceUnit,ReferencePath",
            function_body(CONTROLLER, "AllowsDetonationPreparation").replace("MissionRecorder", "ControllerState.MissionRecorder"),
            dict(self.env, ReadDetonationMoveIncrease=lambda *args: self.env["ReadDetonationMoveIncrease"](*args)[0]))
        self.env["CompareDetonationExits"] = self.bind_compare()
        self.env["PickOrdinaryMove"] = self.bind_ordinary()
        self.select = self.bind_gate()

    def soldier(self, oid, origin=None, ap=2, hp=8, attacks=(40.0, 0.0)):
        """Create one squad member with current native melee/ranged and AP observations."""
        start = origin or self.native.center
        cost = NS(Class="X2AbilityCost_ActionPoints", bMoveCost=True, bFreeCost=False,
                  bConsumeAllPoints=False, AllowedTypes=UCArray(["standard", "move"]))
        move = NS(GetMyTemplate=lambda: NS(AbilityCosts=UCArray([cost])))
        self.native.objects[1000 + oid] = move
        unit = NS(ObjectID=oid, GetAssociatedPlayerID=lambda: 1, GetTeam=lambda: "XCom",
                  IsAlive=lambda: True, bRemoved=False, bRemovedFromPlay=False,
                  GetMyTemplate=lambda: NS(bIsCosmetic=False), IsCivilian=lambda: False,
                  TileLocation=start, NumActionPointsForMoving=lambda: ap, IsAbleToAct=lambda: ap > 0,
                  IsConcealed=lambda: False,
                  FindAbility=lambda _: ref(1000 + oid), move_cost=cost,
                  GetCurrentStat=lambda stat: hp if stat == "eStat_HP" else 0,
                  attacks=attacks, routes=[])
        self.fixture.own.AddItem(unit)
        return unit

    def route_cache(self, unit, *routes):
        """Register ordered native endpoints, their measured costs and intervening tiles."""
        path_data = { (dest.X, dest.Y, dest.Z): (cost, UCArray([unit.TileLocation, *steps, dest]))
                     for dest, cost, *steps in routes }
        step_costs = {(step.X, step.Y, step.Z): cost * index / (len(path) - 1)
                      for cost, path in path_data.values() for index, step in enumerate(path)}

        def entry(dest):
            """Use the native cache's coordinate identity for fixture paths."""
            return path_data[dest.X, dest.Y, dest.Z]
        unit.cache = NS(UpdateTileCacheIfNeeded=Mock(),
                  GetCacheOriginAndMaxCost=lambda: (unit.TileLocation, 16.0),
                  GetAllPathableTiles=lambda max_cost: UCArray(
                      dest for dest, cost, *_ in routes if cost <= max_cost),
                  IsTileReachable=lambda _: True, GetPathCostToTile=lambda dest: step_costs[dest.X, dest.Y, dest.Z],
                  BuildPathToTile=Mock(side_effect=lambda dest: (True, UCArray(entry(dest)[1]))))
        unit.GetVisualizer = lambda: NS(m_kReachableTilesCache=unit.cache, GetMobility=lambda: 8.0)

    def bind_reload(self):
        """Translate the real stock Reload and retained StandardMove contract."""
        body = function_body(CONTROLLER, "ReloadKeepsDetonationExit")
        body = body.replace("class'APX_CombatPlanner'.static.", "Combat.")
        body = body.replace("class'X2AbilityCost_ActionPoints'", "'X2AbilityCost_ActionPoints'")
        body = body.replace("return Combat.ReadReloadPointCost(Soldier, Ability,\n        Ability.GetSourceWeapon(), RetainedTotal, RetainedStandard) >= 0",
                            "CostPoints, RetainedTotal, RetainedStandard = Combat.ReadReloadPointCost(Soldier, Ability, Ability.GetSourceWeapon()); return CostPoints >= 0")
        return compile_fragment("reload_keeps_exit", "Soldier,Ability,ExitAP", body, self.env)

    def bind_exit(self):
        """Translate only native outputs and UC loops, executing the production conditions."""
        body = function_body(PLANNER, "ChooseDetonationExit")
        body = "Path = UCArray(); Probes = Sampled = 0; bCheckedPath = false;" + body
        body = body.replace("Cache.GetCacheOriginAndMaxCost(CacheOrigin, MaxCost);",
                            "CacheOrigin, MaxCost = Cache.GetCacheOriginAndMaxCost();")
        body = body.replace("Cache.GetAllPathableTiles(Tiles, MaxCost);", "Tiles = Cache.GetAllPathableTiles(MaxCost);")
        body = body.replace("GetMoveAttackOptions(Soldier, VisibleEnemies, BestNow, BestAfter);",
                            "BestNow, BestAfter = GetMoveAttackOptions(Soldier, VisibleEnemies);")
        body = body.replace("for (Sample = 0; Sample < Count && Probes < 6 && RemainingCover > 0; ++Sample)",
                            "for Sample in range(Count)").replace("Index = (Sample", "if (Probes >= 6 || RemainingCover <= 0) break; Index = (Sample")
        body = body.replace(" / Max(1, Count - 1)", " // Max(1, Count - 1)")
        body = body.replace("if (!Cache.BuildPathToTile(Tile, Path) ||", "Built, Path = Cache.BuildPathToTile(Tile); if (!Built ||")
        body = body.replace("MoveAP = ReadDetonationPathAP(Cache, Path, Mobility, MaxAP, RejectReason, RejectStep);",
                            "MoveAP, RejectReason, RejectStep = ReadPathAPDetails(Cache, Path, Mobility, MaxAP);")
        body = body.replace("if (MoveAP == 0\n            || !CheckTimedObjectPath(Soldier, Path, ExtraRisk, RemainingConcealment, RemainingCover,\n"
                            "                ExplosionSnapshot, RejectReason, RejectStep))",
                            "Safe = false; if (MoveAP != 0) Safe, ExtraRisk, RemainingConcealment, RemainingCover, "
                            "RejectReason, RejectStep = CheckTimedObjectPath(Soldier, Path, RemainingConcealment, RemainingCover, True); if (!Safe)")
        body = body.replace("if (!Hazards.CanReduceDelayedRisk(Tile, Risk, Relief))",
                            "Reduces, Relief = Hazards.CanReduceDelayedRisk(Tile, Risk); if (!Reduces)")
        body = body.replace("Result = Path;", "Result = UCArray(Path);")
        body = re.sub(r"\b(eStat_\w+)\b", r"'\1'", body)
        body = re.sub(r"return ([^;]+);", r"return (\1, RemainingConcealment, RemainingCover, Result, ExitAP, Score,"
                      r" ScanReason, ScanLimit, ScanEdge);", body)
        return compile_fragment("choose_exit", "Soldier,Hazards,Risk,VisibleEnemies,RemainingConcealment,RemainingCover,Result", body, self.env)

    @staticmethod
    def bind_controller_state(body):
        """Bind actual controller instance fields consistently across compiled methods."""
        return re.sub(r"\b(DetonationHazards|DetonationDecisionHistory|DetonationCaptureHistory|"
                      r"DetonationCaptureFrame|RetainedDetonationMoves|MissionRecorder)\b",r"ControllerState.\1",body)

    def bind_remember(self):
        """Execute the actual bounded retention rule with value-copy semantics."""
        body=function_body(CONTROLLER,"RememberDetonationMove")
        body=body.replace("local RetainedDetonationMove Entry;","Entry = MakeEntry();")
        body=body.replace(".Path = Path;",".Path = UCArray(Path);")
        return compile_fragment("remember","Soldier,Path,OrdinaryScore,StartRisk,EndRisk,StartCoverage,EndCoverage",
            self.bind_controller_state(body),dict(self.env,MakeEntry=NS))

    def bind_verify_retained(self):
        """Execute native path revalidation and the existing full-path safety body."""
        body=function_body(CONTROLLER,"VerifyRetainedDetonationPath")
        body=body.replace("class'APX_MissionPlanner'.static.","Mission.")
        body=body.replace("Cache.GetCacheOriginAndMaxCost(Origin, MaxCost);",
                          "Origin, MaxCost = Cache.GetCacheOriginAndMaxCost();")
        body=body.replace("if (!Cache.BuildPathToTile(Destination, NativePath))",
                          "Built, NativePath = Cache.BuildPathToTile(Destination); if (!Built)")
        body=body.replace("ExitAP = Mission.ReadDetonationPathAP(Cache, NativePath, Mobility, MaxAP,\n"
                          "        RetainedDetail, RejectStep);",
                          "ExitAP, RetainedDetail, RejectStep = Mission.ReadPathAPDetails(Cache, NativePath, Mobility, MaxAP);")
        body=body.replace("for (Step = 1; Step < NativePath.Length; ++Step)",
                          "for Step in range(1,NativePath.Length)")
        body,count=re.subn(r"if \(!Mission.CheckTimedObjectPath\((.*?)\)\)",
            r"Safe, ExtraRisk, RemainingConcealment, RemainingCover, RetainedDetail, RejectStep = Mission.CheckTimedObjectPath(Soldier, NativePath, RemainingConcealment, RemainingCover, True); if (!Safe)",body,flags=re.S)
        self.assertEqual(1,count)
        body=re.sub(r"return (true|false);",
            r"return (\1,RemainingConcealment,RemainingCover,ExitAP,MoveCost,ExtraRisk,Reason,"
            r"RetainedDetail,RetainedEdge)[:7 + 2 * Report];",body)
        return compile_fragment("verify_retained_path","Soldier,Path,RemainingConcealment,RemainingCover,Report=False",body,self.env)

    def bind_try_retained(self):
        """Adapt only the real scalar out args and native stat constants of the retained exit."""
        body=function_body(CONTROLLER,"TryRetainedDetonationExit")
        body=body.replace("class'APX_MissionPlanner'.static.","Mission.")
        body,count=re.subn(r"if \(!DetonationHazards.CheckRetainedPsiExit\((.*?)\)\)",
            r"Clear, Relief, Reason = DetonationHazards.CheckRetainedPsiExit(Soldier.TileLocation, CandidatePath[CandidatePath.Length - 1]); if (!Clear)",body,flags=re.S)
        self.assertEqual(2,count)
        body,count=re.subn(r"if \(!VerifyRetainedDetonationPath\((.*?)\)\)",
            r"Safe, RemainingConcealment, RemainingCover, CandidateAP, MoveCost, ExtraRisk, Reason, RetainedDetail, RetainedEdge = VerifyRetainedDetonationPath(Soldier, CandidatePath, RemainingConcealment, RemainingCover, True); if (!Safe)",body,flags=re.S)
        self.assertEqual(1,count)
        body=body.replace("Mission.GetMoveAttackOptions(Soldier, VisibleEnemies, BestNow, BestAfter);",
                          "BestNow, BestAfter = Mission.GetMoveAttackOptions(Soldier, VisibleEnemies);")
        body=body.replace("Path = CandidatePath;","Path = UCArray(CandidatePath);")
        body=re.sub(r"\b(eStat_\w+)\b",r"'\1'",body)
        body=re.sub(r"return (true|false);",
            r"return (\1,RemainingConcealment,RemainingCover,Path,ExitAP,Score,Reason,"
            r"RetainedDetail,RetainedEdge)[:7 + 2 * Report];",body)
        return compile_fragment("try_retained_exit","Soldier,HistoryIndex,VisibleEnemies,RemainingConcealment,RemainingCover,Path,Report=False",
            self.bind_controller_state(body),self.env)

    def bind_capture(self):
        """Run the production capture and share the compiled object's instance fields."""
        body = "VisibleEnemies = UCArray();"+function_body(CONTROLLER, "CaptureDetonationDecision")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.GetAllVisibleEnemiesForPlayer(PlayerID, VisibleEnemies);",
                            "VisibleEnemies = Visible();") + "return VisibleEnemies;"
        body = body.replace("new(self) class'APX_HazardKnowledge'", "NewView()")
        body = self.bind_controller_state(body).replace("return;","return VisibleEnemies;")
        return compile_fragment("capture_decision", "PlayerID,HistoryIndex", body,
                                dict(self.env, Visible=lambda: self.fixture.visible))

    def bind_move_increase(self):
        """Bridge the endpoint read and return the same optional outputs from the production method."""
        body = "StartRisk = EndRisk = 0.0; StartCoverage = EndCoverage = 0;" + function_body(
            CONTROLLER, "ReadDetonationMoveIncrease")
        body = re.sub(r"(\w+) = DetonationHazards.ReadDelayedRisk\(([^,]+), Damage, Centers, (\w+)\);",
                      r"\1, Damage, Centers, \3, PsiDamage = DetonationHazards.ReadDelayedRisk(\2);", body)
        body = self.bind_controller_state(body)
        body = re.sub(r"return ([^;]+);", r"return (\1, StartRisk, EndRisk, StartCoverage, EndCoverage);", body)
        return compile_fragment("move_increase", "Soldier,Path", body, self.env)

    def bind_move_score(self):
        """Pass endpoint measurements to production scoring and diagnostics."""
        body = function_body(CONTROLLER, "ScoreDetonationMove")
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("Increase = ReadDetonationMoveIncrease(Soldier, Path, StartRisk, EndRisk, StartCoverage, EndCoverage);",
                            "Increase, StartRisk, EndRisk, StartCoverage, EndCoverage = ReadDetonationMoveIncrease(Soldier, Path);")
        body = body.replace("MissionRecorder", "ControllerState.MissionRecorder")
        return compile_fragment("move_score", "Soldier,Path,BaseScore,bUrgent=False", body, self.env)

    def bind_compare(self):
        """Execute the actual squad comparison and capture out values and marker text."""
        body = function_body(CONTROLLER, "CompareDetonationExits")
        body = "Path = UCArray(); Evidence = UCArray(); Inspected = 0; ExitUnit = OrdinaryAbility = none;" + body
        body = body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)",
                            "for Soldier in XCOMHISTORY.IterateOwnedUnits()")
        body,count=re.subn(r"bFound = Mission.ChooseDetonationExit\((.*?)\);",
            r"bFound, RemainingConcealment, RemainingCover, Path, ExitAP, Score, ScanReason, ScanLimit, ScanEdge = Mission.ChooseDetonationExit(Soldier, DetonationHazards, Risk, VisibleEnemies, RemainingConcealment, RemainingCover, Path);",body,flags=re.S)
        self.assertEqual(1,count)
        body,count=re.subn(r"bRetainedFound = TryRetainedDetonationExit\((.*?)\);",
            r"bRetainedFound, RemainingConcealment, RemainingCover, Path, ExitAP, Score, RetainedReason, RetainedDetail, RetainedEdge = TryRetainedDetonationExit(Soldier, HistoryIndex, VisibleEnemies, RemainingConcealment, RemainingCover, Path, True);",body,flags=re.S)
        self.assertEqual(1,count)
        body = body.replace("for (Index = 0; Index < Evidence.Length; ++Index)\n            MissionRecorder.QueueRoutineOverwatchMarker(\"detonation_choice\", Evidence[Index] @ Detail);",
                            "for Index in range(Evidence.Length) { MissionRecorder.QueueRoutineOverwatchMarker(\"detonation_choice\", Evidence[Index] @ Detail); }")
        body = re.sub(r"Evidence.AddItem\(([^;]+)\);", lambda match: "Evidence.AddItem(" + " + ".join(
            "str(" + part.strip() + ")" if index % 2 == 0 else ("' '" if part == "@" else "''")
            for index, part in enumerate(re.split(r"([@$])", match[1]))) + ");", body)
        body = body.replace("Evidence[Index] @ Detail", "str(Evidence[Index]) + ' ' + str(Detail)")
        for assignment in ("Risk = DetonationHazards.ReadDelayedRisk(Start, Damage, StartCenters, StartCoverage);",
                           "EndRisk = DetonationHazards.ReadDelayedRisk(End, EndDamage, EndCenters, EndCoverage);"):
            match = re.match(r"(\w+) = (.*)\((\w+), ([^;]+)\);", assignment)
            risk, method, tile, outputs = match.groups()
            body = body.replace(assignment, f"{risk}, {outputs}, PsiDamage = {method}({tile});")
        body = body.replace("if (bMove && BestPath.Length > 1\n                        && (!bRetainedFound || SameDetonationPath(BestPath, Path))\n                        && DetonationHazards.CanReduceDelayedRisk(BestPath[BestPath.Length - 1], Risk, OrdinaryRelief)\n                        && OrdinaryRelief >= ChosenRelief)",
                            "OrdinaryReduces = false; OrdinaryRelief = 0.0; if (bMove && BestPath.Length > 1 && (!bRetainedFound || SameDetonationPath(BestPath, Path))) OrdinaryReduces, OrdinaryRelief = DetonationHazards.CanReduceDelayedRisk(BestPath[BestPath.Length - 1], Risk); if (OrdinaryReduces && OrdinaryRelief >= ChosenRelief)")
        body = self.bind_controller_state(body)
        body = body.replace("ExitPath = Path;", "ExitPath = UCArray(Path);")
        body = body.replace("BestPath = ExitPath;", "BestPath = UCArray(ExitPath);")
        body = re.sub(r"return (false|bSelectExit);", r"return (\1, BestUnit, BestPath, BestScore, RemainingConcealment);", body)
        return compile_fragment("compare", "PlayerID,HistoryIndex,VisibleEnemies,bMove,AbilityID,BestUnit,BestPath,BestScore,RemainingConcealment,bUrgentRescue=False",
                                body, dict(self.env, XComGameState_Unit=lambda unit: unit))

    def bind_ordinary(self):
        """Execute normal mission comparison and its deferred-route gate against a provisional order."""
        make = function_body(CONTROLLER, "MakeDecision")
        score_start = make.index("bPenalizedMissionMove = false;")
        score = make[score_start:make.index("if (iConditionalPaidReload > 0)", score_start)]
        select = make[make.index("if (bCandidateMove\n            && TraceCandidateMove"):
                      make.index('if (MissionMoveOutcome != "selected"')]
        setup = ("CandidatePath = UCArray(Primary); DeferredBudgetPrefix = UCArray(Prefix);"
                 "bCandidateMove = true; bHavePlan = true; bContactSearch = false; BestLocations = UCArray();"
                 'CandidateContactEvidence = "main"; DeferredContactEvidence = "prefix";'
                 'MissionMovePlanner = "mission"; CandidateRouteGoal = 0; iCandidateRoutine = 1; iCandidateFirstBlue = 0;')
        result = "return (BestPath, BestScore, bMove, BestMovePlanner);"
        return compile_fragment("pick_ordinary", "UnitState,Primary,Score,Prefix,DeferredBudgetScore,iCandidateEmergencyRoute,BestPath,BestScore,bMove,BestMovePlanner",
                                setup + score + select + result, self.env)

    def bind_gate(self):
        """Run MakeDecision's real final replacement and assert it precedes native dispatch."""
        body = function_body(CONTROLLER, "MakeDecision")
        start = body.index("if (CompareDetonationExits(")
        stop = body.index('if (bHavePlan && bMove && BestUnit != none && BestMovePlanner == "mission"', start)
        sweep = body.index("if (SweepOptions.Length > 0", stop)
        self.assertLess(stop, sweep)
        self.assertLess(sweep, body.index("PC.GameStateMoveUnitSingle(", sweep))
        capture = body[body.index("CaptureDetonationDecision("):body.index("FocusStartIndex = `XCOMHISTORY")]
        capture = capture.replace("CaptureDetonationDecision(", "DelayedThreatEnemies = CaptureDetonationDecision(")
        capture = capture.replace(", DelayedThreatEnemies);", ");")
        gate = body[start:stop]
        gate = gate.replace("if (CompareDetonationExits(", "Found, BestUnit, BestPath, BestScore, RemainingConcealmentChecks = CompareDetonationExits(")
        gate = gate.replace('CivilianMargin <= 1)), ExplosionSnapshot))', 'CivilianMargin <= 1))); if (Found)')
        gate = "bArea = bSelectedRoute = bSelectedPatrolMove = bSelectedPatrolReaction = bPreContactChoice = true; BestMovePlanner = InitialMovePlanner; bHavePlan = true;" + gate
        rank = ("if (OrdinaryProposal != none) { BestPath, BestScore, bMove, InitialMovePlanner = "
                "PickOrdinaryMove(BestUnit, *OrdinaryProposal, BestPath, BestScore, bMove, InitialMovePlanner); }")
        gate = capture + rank + self.bind_controller_state(gate)
        gate += "return (BestUnit, BestPath, bMove, BestMovePlanner, bArea, bSelectedRoute, bSelectedPatrolMove, bSelectedPatrolReaction, bPreContactChoice);"
        return compile_fragment("gate", "PlayerRef,FocusHistoryIndex,bMove,BestAction,BestUnit,BestPath,BestScore,RemainingConcealmentChecks,InitialMovePlanner='ordinary',CivilianMargin=-1,OrdinaryProposal=None", gate, self.env)

    def decision(self, unit, name="Soulfire", score=41.0, path=(), planner="ordinary", civilian_margin=-1,
                 proposal=None):
        """Evaluate one provisional winner through the normal pre-dispatch gate."""
        self.native.objects[1400] = NS(GetMyTemplateName=lambda: name, GetSourceWeapon=lambda: object())
        return self.select(ref(1), self.native.history.GetCurrentHistoryIndex(), bool(path),
                           NS(AbilityObjectRef=ref(1400)), unit, UCArray(path), score, 6, planner, civilian_margin, proposal)

    def test_score_values_health_and_attack_cost(self):
        """Nominal damage, fragility and retaining an attack raise the value of departure."""
        score = self.env["ScoreDetonationExit"]
        self.assertGreater(score(5.62, 3, 0, 4, 0), score(5.62, 9, 0, 4, 0))
        self.assertGreater(score(5.62, 4, 0, 4, 0), score(5.62, 4, 40, 4, 0))
        self.assertGreater(score(5.62, 4, 0, 4, 0), score(5.62, 4, 0, 8, 2))

    def test_intermediate_dash_threshold_controls_ap(self):
        """The native cost increase at a step matters even when the endpoint costs less."""
        origin, step, end = Tile(0), Tile(1), Tile(2)
        path = UCArray([origin, step, end])
        costs = {1: 9.0, 2: 7.0}
        cache = NS(GetPathCostToTile=lambda pos: costs[pos.X])
        read = self.env["ReadDetonationPathAP"]
        self.assertEqual(0, read(cache, path, 8.0, 1))
        self.assertEqual(2, read(cache, path, 8.0, 2))
        costs[1] = -1.0
        self.assertEqual(0, read(cache, path, 8.0, 2))

    def test_only_one_known_rejected_edge_is_reported(self):
        """Check the formatters for boundary steps, competing examples and eventual success."""
        edge = self.env["DescribeDetonationStep"]
        report = self.env["DescribeDetonationRejection"]
        path = UCArray([Tile(10, 20, 3), Tile(11, 20, 4), Tile(12, 21, 5)])
        for invalid in (-1, 0, len(path)):
            self.assertEqual("", edge(path, invalid, "scan"))
        scan = edge(path, 2, "scan")
        saved = edge(path, 1, "retained")
        self.assertEqual(" reject_route=scan reject_step=2 from_x=11 from_y=20 from_z=4"
                         " to_x=12 to_y=21 to_z=5", scan)
        reasons = " scan_reason=exposure scan_limit=probe_limit retained_detail=tile_hazard"
        for example, found, expected in ((scan, False, scan), ("", False, saved), (scan, True, "")):
            self.assertEqual(reasons + expected,
                report("exposure", "probe_limit", example, "tile_hazard", saved, found))

    def test_failed_middle_edge_first_example_and_success_in_same_scan(self):
        """Drive the decision gate through two vetoes, a spent ally, then a later valid route."""
        unit = self.soldier(1)
        self.soldier(2, ap=0)
        first, blocked, second = Tile(11, 20, 4), Tile(12, 21, 5), Tile(10, 22, 3)
        safe = Tile(12, 20, 3)
        self.hazards.extend([blocked, second])
        self.route_cache(unit, (Tile(13, 21, 5), 6, first, blocked), (safe, 4, second))
        cover = self.env["Cover"]
        cover.InspectRiskAtTile = Mock(wraps=cover.InspectRiskAtTile)
        self.assertEqual((unit, [], False, "ordinary"), self.decision(unit)[:4])
        self.assertEqual(2, len(self.markers))
        rejected, spent = self.markers
        self.assertIn("outcome=no_path", rejected)
        self.assertIn("retained_exit=retained_exit_no_candidate scan_reason=tile_hazard", rejected)
        self.assertIn("reject_route=scan reject_step=2 from_x=11 from_y=20 from_z=4"
                      " to_x=12 to_y=21 to_z=5", rejected)
        self.assertEqual(1, rejected.count("reject_step="))
        self.assertEqual(2, unit.cache.BuildPathToTile.call_count)
        self.assertEqual(1, cover.InspectRiskAtTile.call_count)
        self.assertIn("scan_reason=no_move_ap", spent)
        self.assertNotRegex(spent, "reject_|from_|to_|retained_detail=")
        self.hazards.remove(second)
        self.markers.clear()
        self.assertEqual((unit, [unit.TileLocation, second, safe], True, "detonation_escape"),
                         self.decision(unit)[:4])
        self.assertIn("scan_reason=verified", self.markers[0])
        self.assertNotRegex(self.markers[0], "reject_|from_|to_|retained_detail=|scan_limit=")

    def test_whole_path_budget_precedes_checks_and_has_no_coordinates(self):
        """A 25-step path cannot be inspected with 24 checks. Do not query or invent a tile."""
        unit = self.soldier(1)
        self.route_cache(unit, (Tile(60, 20, 3), 6, *(Tile(30+i, 20, 3) for i in range(24))))
        self.env["Concealment"].InspectPathRisk = Mock()
        self.env["Cover"].InspectRiskAtTile = Mock()
        self.assertEqual("ordinary", self.decision(unit)[3])
        self.assertIn("scan_reason=cover_budget", self.markers[-1])
        self.assertNotRegex(self.markers[-1], "reject_|from_|to_")
        self.env["Concealment"].InspectPathRisk.assert_not_called()
        self.env["Cover"].InspectRiskAtTile.assert_not_called()
        unit.cache.BuildPathToTile.assert_called_once()

    def test_scan_limits_and_move_failure_are_separate_from_path_risk(self):
        """Keep both scan caps and the missing route or legal move visible in the final marker."""
        unit = self.soldier(1)
        routes = [(Tile(40+i, 20, 3), 3) for i in range(65)]
        self.route_cache(unit, *routes[:7])
        unit.cache.BuildPathToTile.side_effect = lambda _: (False, UCArray())
        self.assertEqual("ordinary", self.decision(unit)[3])
        self.assertIn("scan_reason=path_unavailable scan_limit=probe_limit", self.markers[-1])
        self.assertEqual(6, unit.cache.BuildPathToTile.call_count)
        self.route_cache(unit, *routes)
        unit.cache.IsTileReachable = Mock(return_value=False)
        self.assertEqual("ordinary", self.decision(unit)[3])
        self.assertIn("scan_reason=endpoint_unavailable scan_limit=sample_limit", self.markers[-1])
        self.assertEqual(64, unit.cache.IsTileReachable.call_count)
        unit.IsAbleToAct = lambda: False
        self.assertEqual("ordinary", self.decision(unit)[3])
        self.assertIn("scan_reason=move_unavailable", self.markers[-1])
        self.assertNotIn("scan_limit=", self.markers[-1])
        unit.cache.BuildPathToTile.assert_not_called()
        for line in self.markers:
            self.assertNotRegex(line, "reject_|from_|to_")

    def test_cost_refusal_uses_existing_step_queries_on_both_routes(self):
        """Distinguish unknown, AP and cache limits even when the endpoint itself is affordable."""
        unit = self.soldier(1, ap=1)
        path = self.missed_native_exit(unit)
        verify = self.env["VerifyRetainedDetonationPath"]
        read = self.env["ReadPathAPDetails"]
        for step_cost, reason in ((0, "unknown_cost"), (9, "ap_exceeded"), (7, "cache_cost_limit")):
            with self.subTest(step_cost=step_cost):
                unit.cache.GetCacheOriginAndMaxCost = lambda: (unit.TileLocation, 6)
                unit.cache.GetPathCostToTile = Mock(side_effect=[step_cost, 4])
                self.assertEqual(reason, self.env["DetonationCostReason"](step_cost, 8, 1))
                result = verify(unit, path, 6, 24, True)
                self.assertEqual((False, 6, 24, 0, 0, 0, "retained_exit_cost_or_ap", reason), result[:-1])
                self.assertIn("reject_route=retained reject_step=1", result[-1])
                unit.cache.GetPathCostToTile.assert_called_once_with(path[1])
                if step_cost != 7:
                    unit.cache.GetPathCostToTile = Mock(side_effect=[step_cost, 4])
                    self.assertEqual((0, reason, 1), read(unit.cache, path, 8, 1))
                    unit.cache.GetPathCostToTile.assert_called_once_with(path[1])

    def test_first_safety_veto_and_concealment_budget(self):
        """Run the common safety loop with coincident hazards, native cover and concealment doubles."""
        unit = self.soldier(1)
        path = self.missed_native_exit(unit)
        checked = self.env["CheckTimedObjectPath"]
        plan = self.env["FullIntel"].CanPlanAtTile = Mock(return_value=False)
        cover = self.env["Cover"].InspectRiskAtTile = Mock(return_value=(4.0, 23, ""))
        self.safety.exposure[(10, 21, 3)] = 9
        self.hazards.append(path[1])
        self.assertEqual(("tile_hazard", 1), checked(unit, path, 6, 24, True)[-2:])
        plan.assert_not_called()
        self.hazards.clear()
        self.assertEqual(("planning_blocked", 1), checked(unit, path, 6, 24, True)[-2:])
        cover.assert_not_called()
        plan.return_value = True
        self.assertEqual(("explosive_cover", 1), checked(unit, path, 6, 24, True)[-2:])
        cover.return_value = (0.0, 23, "")
        self.assertEqual((False, 9, 6, 23, "exposure", 1), checked(unit, path, 6, 24, True))
        for reason, step in (("visible_unit", 2), ("native_los_budget", 0), ("decision_budget", 0)):
            self.env["Concealment"].InspectPathRisk = Mock(return_value=(True, reason, 0, step))
            self.assertEqual((False, 0, 0, 24, "concealment_" + reason, step),
                             checked(unit, path, 1, 24, True))
        self.assertEqual(2, cover.call_count)

    def test_blast_forecast_reaches_both_exit_markers_without_another_query(self):
        """Connect the real cover forecast and decision gate across four native fixture states."""
        import test_blast_bounds_v92 as blast

        unit = self.soldier(1)
        path = self.missed_native_exit(unit)
        fixture = blast.BlastChoiceTests()
        fixture.setUp()
        fixture.origin = Tile(12, 21, 3)
        fixture.enemy.enemy.TileLocation = Tile(5, 21, 3)
        fixture.install(path[1], path[1])
        issue = NS()

        def inspect(_unit, tile, _enemies, budget):
            """Pass each actual step through the forecast fixture's history and output slot."""
            cost = fixture.uc.InspectRiskAtTile(fixture.unit, tile, fixture.enemy.known, budget,
                                                 fixture.snapshot, issue)
            return cost, budget - 1, issue.value

        cover = self.env["Cover"].InspectRiskAtTile = Mock(side_effect=inspect)
        for condition, reason in (("RemainingPaths", "explosive_cover_limit"),
                                  ("RemainingAbilities", "explosive_cover_limit"),
                                  ("supported", "explosive_cover"),
                                  ("stale", "explosive_cover_unavailable")):
            fixture.snapshot = blast.new_snapshot()
            fixture.uc.ReadDecisionExplosionBounds(fixture.unit, UCArray(), fixture.snapshot)
            if condition.startswith("Remaining"):
                setattr(fixture.snapshot, condition, 0)
            if condition == "stale":
                fixture.actor.history.index += 1
            for kind in ("scan", "retained"):
                with self.subTest(condition=condition, kind=kind):
                    self.missed_native_exit(unit)
                    proposal = (path, 12, (), 0, 0)
                    if kind == "scan":
                        unit.cache.GetAllPathableTiles.return_value = UCArray([path[-1]])
                        proposal = None
                    cover.reset_mock()
                    result = self.decision(unit, "Reload", 35, proposal=proposal)
                    self.assertEqual((unit, [], False, "ordinary"), result[:4])
                    key = "scan_reason" if kind == "scan" else "retained_detail"
                    self.assertIn(f"{key}={reason} ", self.markers[-1])
                    self.assertIn(f"reject_route={kind} reject_step=1 ", self.markers[-1])
                    unit.cache.BuildPathToTile.assert_called_once_with(path[-1])
                    cover.assert_called_once()
        fixture.route.Read.assert_called_once()

    def test_trainyard_two_endangered_units_leave_before_attack(self):
        """Use legal exits in order of fragility, with no displacement of the native dispatcher."""
        first = self.soldier(1, hp=9)
        second = self.soldier(2, Tile(9, 20, 3), hp=4)
        first_end = Tile(11, 20, 3)
        second_end = Tile(8, 20, 3)
        self.route_cache(first, (first_end, 3, Tile(10, 21, 3)))
        self.route_cache(second, (second_end, 3, self.native.center))
        result = self.decision(first)
        self.assertEqual((second, [second.TileLocation, self.native.center, second_end], True, "detonation_escape"), result[:4])
        self.assertEqual((False,) * 5, result[4:])
        second.TileLocation = second_end
        self.assertEqual(first_end, self.decision(first, "StandardShot")[1][-1])
        self.assertTrue(any("estimated_damage=5.62" in line and "ordinary=Soulfire" in line for line in self.markers))

    def test_reload_first_only_with_a_valid_remaining_move(self):
        """A blue exit survives one retained standard AP; a dash and unknown cost do not."""
        soldier = self.soldier(1)
        dest = Tile(11, 20, 3)
        self.route_cache(soldier, (dest, 4))
        self.assertEqual("ordinary", self.decision(soldier, "Reload", 22)[3])
        self.assertIn("outcome=reload_retains_exit", self.markers[-1])
        soldier.NumActionPointsForMoving = lambda: 1
        self.assertEqual("detonation_escape", self.decision(soldier, "StandardShot")[3])
        soldier.NumActionPointsForMoving = lambda: 2
        self.route_cache(soldier, (dest, 11))
        self.assertEqual("detonation_escape", self.decision(soldier, "Reload", 22)[3])
        self.assertIn("escape_ap=2", self.markers[-1])
        self.route_cache(soldier, (dest, 4))
        self.combat.ReadReloadPointCost.return_value = (-1, -1, -1)
        self.assertEqual("detonation_escape", self.decision(soldier, "Reload", 22)[3])
        soldier.move_cost.AllowedTypes = UCArray(["momentum"])
        self.combat.ReadReloadPointCost.return_value = (1, 1, 1)
        self.assertEqual("detonation_escape", self.decision(soldier, "Reload", 22)[3])

    def test_no_ap_other_hazard_and_expiry_fall_back(self):
        """Do not dispatch an illegal exit or reuse a preview after the effect resolves."""
        spent = self.soldier(1, ap=0)
        able = self.soldier(2)
        dest = Tile(11, 20, 3)
        fire = Tile(11, 21, 3)
        self.hazards.append(fire)
        self.route_cache(able, (dest, 4, fire))
        self.assertEqual("ordinary", self.decision(able)[3])
        self.assertTrue(any(f"unit={spent.ObjectID} " in line and "outcome=no_move_ap" in line for line in self.markers))
        self.assertIn("outcome=no_path", self.markers[-1])
        self.native.effect.bRemoved = True
        self.markers.clear()
        self.assertEqual("ordinary", self.decision(able)[3])
        self.assertEqual([], self.markers)

    def test_ordinary_safe_move_and_urgent_order_can_win(self):
        """No extra exit displaces a plan already ending outside or a high-value native order."""
        soldier = self.soldier(1)
        dest = Tile(11, 20, 3)
        self.route_cache(soldier, (dest, 4))
        self.assertEqual("ordinary", self.decision(soldier, path=[soldier.TileLocation, dest])[3])
        self.assertIn("outcome=planned_exit", self.markers[-1])
        self.assertEqual("ordinary", self.decision(soldier, "Stabilize", 200)[3])

    def test_missing_outline_and_unaffordable_dash(self):
        """Unknown coverage and a dash beyond native AP both leave the provisional plan."""
        soldier = self.soldier(1, ap=1)
        dest = Tile(11, 20, 3)
        self.route_cache(soldier, (dest, 11))
        self.assertEqual("ordinary", self.decision(soldier)[3])
        soldier.cache.BuildPathToTile.assert_not_called()
        self.native.offer_preview(Tile(11, 20, 3))  # Native output lacks its required center.
        self.route_cache(soldier, (dest, 4))
        self.assertEqual("ordinary", self.decision(soldier)[3])
        self.assertIn("outcome=unknown_outline", self.markers[-1])
        soldier.cache.BuildPathToTile.assert_not_called()

    def test_move_score_tracks_the_endpoint_and_preserves_urgent_priority(self):
        """Use measured risk differences and keep urgent, crossing and marginal routes usable."""
        soldier = self.soldier(1, Tile(11, 20, 3))
        outside = Tile(11, 21, 3)
        marked = Tile(10, 21, 3)
        self.env["CaptureDetonationDecision"](1, 42)
        into = UCArray([soldier.TileLocation, marked])
        across = UCArray([soldier.TileLocation, marked, outside])
        score = self.env["ScoreDetonationMove"]
        self.assertEqual(3.0, score(soldier, into, 25.0))
        self.assertEqual(2.5, score(soldier, into, 2.5))
        self.assertEqual(2.0, score(soldier, into, 2.0))
        self.assertEqual(25.0, score(soldier, across, 25.0))
        self.assertEqual(25.0, score(soldier, into, 25.0, True))
        self.assertIn("outcome=urgent_priority_retained", self.markers[-1])
        self.assertEqual((True, 3.0), self.rank(soldier, into, 25.0))
        self.assertFalse(self.allows_preparation(soldier, into, None, UCArray()))
        self.assertFalse(self.allows_preparation(soldier, into, soldier, across))
        self.assertTrue(self.allows_preparation(soldier, across, soldier, into))
        self.assertTrue(self.allows_preparation(soldier, into, soldier, into))
        self.assertEqual(1, self.native.radius.GetValidTilesForLocation.call_count)

    def test_escape_then_use_retained_native_route_without_reentering(self):
        """On the remaining AP, a legal native prefix can finish outside via a marked tile."""
        soldier = self.soldier(1)
        first_end = Tile(11, 20, 3)
        second_end = Tile(11, 21, 3)
        marked = Tile(10, 21, 3)
        self.route_cache(soldier, (first_end, 3))
        first = self.decision(soldier)
        self.assertEqual((soldier, [self.native.center, first_end], True, "detonation_escape"), first[:4])

        self.visits.extend(NS(UnitID=soldier.ObjectID, Tile=tile, bLeftWhileConcealed=False) for tile in first[1])
        soldier.TileLocation = first_end
        soldier.NumActionPointsForMoving = lambda: 1
        self.native.history.GetCurrentHistoryIndex.return_value = 43
        self.native.frame = object()
        self.route_cache(soldier, (marked, 2), (second_end, 4, marked))
        _, ingress = soldier.cache.BuildPathToTile(marked)
        _, crossing = soldier.cache.BuildPathToTile(second_end)
        read_ap = self.env["ReadDetonationPathAP"]
        self.assertEqual(1, read_ap(soldier.cache, crossing, 8.0, soldier.NumActionPointsForMoving()))
        self.assertTrue(self.env["CanUseMove"](soldier, ingress))  # This is a different marked tile.
        result = self.decision(soldier, score=2.0, proposal=(ingress, 25.0, crossing, 14.0, 0))
        self.assertEqual((soldier, crossing, True, "mission"), result[:4])
        self.assertEqual(2, self.native.radius.GetValidTilesForLocation.call_count)
        self.assertTrue(any("risk_before=0.0 risk_end=5.62" in line and "outcome=observed_increase" in line
                            for line in self.markers))

        self.visits.append(NS(UnitID=soldier.ObjectID, Tile=second_end, bLeftWhileConcealed=False))
        # A vetoed alternative leaves the constructive, penalized route available.
        self.assertEqual(ingress, self.decision(soldier, score=2.0, proposal=(ingress, 25.0, crossing, 14.0, 0))[1])
        self.assertEqual(ingress, self.decision(soldier, score=2.0, proposal=(ingress, 25.0, (), 0.0, 0))[1])

    def test_partial_coverage_and_expiry_keep_ordinary_ranking(self):
        """A missed source prevents a clean-origin inference; expiry clears the next snapshot."""
        soldier = self.soldier(1, Tile(11, 20, 3), ap=1)
        marked = Tile(10, 21, 3)
        ingress = [soldier.TileLocation, marked]
        crossing = [soldier.TileLocation, marked, Tile(11, 21, 3)]
        proposal = (ingress, 25.0, crossing, 14.0, 0)
        self.fixture.visible.extend(ref(800 + index) for index in range(129))
        result = self.decision(soldier, score=2.0, proposal=proposal)
        self.assertEqual(ingress, result[1])
        self.assertTrue(any("coverage_before=0 coverage_end=0" in line and "outcome=unknown_coverage" in line
                            for line in self.markers))
        self.assertEqual(42, self.controller.DetonationDecisionHistory)

        self.native.history.GetCurrentHistoryIndex.return_value = 43
        self.native.frame = object()
        self.native.effect.bRemoved = True
        self.markers.clear()
        self.assertEqual(25.0, self.env["ScoreDetonationMove"](soldier, UCArray(ingress), 25.0))
        self.assertEqual(ingress, self.decision(soldier, score=2.0, proposal=proposal)[1])
        self.assertEqual(-1, self.controller.DetonationDecisionHistory)
        self.assertEqual([], self.markers)
        self.assertEqual(1, self.native.radius.GetValidTilesForLocation.call_count)

    def missed_native_exit(self,soldier,cost=4):
        """Keep a genuine cache path which the bounded endpoint enumeration did not sample."""
        marked=Tile(10,21,3)
        destination=Tile(13,21,3)
        self.route_cache(soldier,(marked,2),(destination,cost,marked))
        soldier.cache.GetAllPathableTiles=Mock(return_value=UCArray([marked]))
        return UCArray([soldier.TileLocation,marked,destination])

    def retained(self,soldier,history=42,conceal=6,cover=24):
        """Run the actual retained-exit wrapper with fresh output arguments."""
        return self.env["TryRetainedDetonationExit"](soldier,history,self.fixture.visible,conceal,cover,UCArray())

    def test_remember_one_path_per_unit_and_current_epoch(self):
        """Bound retention, copy paths, keep best score/first tie and reject foreign histories."""
        first=self.soldier(1)
        other=self.soldier(2)
        path=UCArray([first.TileLocation,Tile(11,20,3)])
        alternative=UCArray([first.TileLocation,Tile(12,20,3)])
        remember=self.env["RememberDetonationMove"]
        same=self.env["SameDetonationPath"]
        current=self.env["IsCurrentDetonationDecision"]
        capture=self.env["CaptureDetonationDecision"]
        remember(first,path,20,5.62,0,1,1)
        self.assertEqual([],self.controller.RetainedDetonationMoves)
        capture(1,42)
        self.assertTrue(current(42))
        for risk_end,coverage in ((5,1),(0,0)):
            remember(first,path,20,5.62,risk_end,1,coverage)
        self.assertEqual([],self.controller.RetainedDetonationMoves)
        remember(first,path,20,5.62,0,1,1)
        saved=self.controller.RetainedDetonationMoves[0]
        self.assertTrue(same(saved.Path,path))
        self.assertFalse(same(path,alternative))
        self.assertFalse(same(UCArray(),UCArray()))
        self.assertFalse(same(UCArray([Tile(0)]*65),UCArray([Tile(0)]*65)))
        path[1]=Tile(99)
        self.assertEqual(Tile(11,20,3),saved.Path[-1])
        remember(first,alternative,20,5.62,0,1,1)
        self.assertEqual(Tile(11,20,3),saved.Path[-1])
        remember(first,alternative,21,5.62,0,1,1)
        self.assertTrue(same(saved.Path,alternative))
        self.assertEqual("retained_exit_no_candidate",self.retained(other)[-1])
        for oid in range(3,14):
            unit=self.soldier(oid)
            remember(unit,alternative,20,5.62,0,1,1)
        self.assertEqual([1,3,4,5,6,7,8,9],[entry.UnitID for entry in self.controller.RetainedDetonationMoves])
        self.native.frame=object()
        self.assertFalse(current(42))
        self.assertEqual("retained_exit_stale_history",self.retained(first)[-1])
        capture(1,42)
        self.assertTrue(current(42))
        self.assertEqual([],self.controller.RetainedDetonationMoves)

    def test_native_retained_path_verification(self):
        """Zero endpoint risk cannot certify wrong paths, stale cache, AP or another hazard."""
        verify=self.env["VerifyRetainedDetonationPath"]
        for case,reason in (
            ("valid","retained_exit_path_verified"),
            ("unreachable","retained_exit_endpoint_unreachable"),
            ("different_route","retained_exit_native_path_rejected"),
            ("wrong_origin","retained_exit_cache_unavailable"),
            ("dash_with_one_ap","retained_exit_cost_or_ap"),
            ("step_cost_over_cache","retained_exit_cost_or_ap"),
            ("no_ap","retained_exit_move_unavailable"),
            ("budget","retained_exit_inspection_budget"),
            ("fire","retained_exit_other_path_hazard"),
            ("exposure","retained_exit_other_path_hazard")):
            with self.subTest(case=case):
                self.setUp()
                verify=self.env["VerifyRetainedDetonationPath"]
                unit=self.soldier(1)
                path=self.missed_native_exit(unit,11 if case=="dash_with_one_ap" else 4)
                budget=24
                if case=="unreachable": unit.cache.IsTileReachable=lambda _:False
                if case=="different_route":
                    unit.cache.BuildPathToTile.side_effect=lambda _:(True,UCArray([path[0],path[-1]]))
                if case=="wrong_origin": unit.cache.GetCacheOriginAndMaxCost=lambda:(Tile(99),16)
                if case=="dash_with_one_ap": unit.NumActionPointsForMoving=lambda:1
                if case=="step_cost_over_cache": unit.cache.GetCacheOriginAndMaxCost=lambda:(path[0],3)
                if case=="no_ap": unit.NumActionPointsForMoving=lambda:0
                if case=="budget": budget=1
                if case=="fire": self.hazards.append(path[1])
                if case=="exposure": self.safety.exposure[(path[1].X,path[1].Y,path[1].Z)]=9
                result=verify(unit,path,6,budget)
                self.assertEqual((case=="valid",reason),(result[0],result[-1]))
                unit.cache.GetAllPathableTiles.assert_not_called()
                self.assertLessEqual(unit.cache.BuildPathToTile.call_count,1)
                if case=="valid":
                    self.assertEqual((1,4,0.0),result[3:6])
                    self.assertEqual(22,result[2])

    def test_retained_exit_before_reload_when_dash_would_be_lost(self):
        """Actual controller ranking finds no sampled exit, verifies the retained dash and moves."""
        unit=self.soldier(1)
        path=self.missed_native_exit(unit,11)
        result=self.decision(unit,"Reload",35,proposal=(path,12,(),0,0))
        self.assertEqual((unit,path,True,"detonation_escape"),result[:4])
        self.assertEqual((False,)*5,result[4:])
        self.assertIn("retained_exit=retained_exit_verified",self.markers[-1])
        self.assertIn("escape_ap=2",self.markers[-1])
        self.assertIn("escape_selected=True",self.markers[-1])
        unit.cache.GetAllPathableTiles.assert_called_once()
        unit.cache.BuildPathToTile.assert_called_once_with(path[-1])
        self.assertEqual(1,self.native.radius.GetValidTilesForLocation.call_count)
        self.assertEqual(2,unit.NumActionPointsForMoving())

    def test_retained_success_hides_the_failed_scan_edge(self):
        """A usable retained escape suppresses the failed scan's example in the same decision."""
        unit = self.soldier(1)
        saved = UCArray([unit.TileLocation, Tile(10, 21, 3), Tile(13, 21, 3)])
        sampled, blocked = Tile(14, 20, 3), Tile(12, 20, 3)
        self.route_cache(unit, (sampled, 6, blocked), (saved[-1], 11, saved[1]))
        unit.cache.GetAllPathableTiles = Mock(return_value=UCArray([sampled]))
        self.hazards.append(blocked)
        result = self.decision(unit, "Reload", 35, proposal=(saved, 12, (), 0, 0))
        self.assertEqual((unit, saved, True, "detonation_escape"), result[:4])
        self.assertEqual(2, unit.cache.BuildPathToTile.call_count)
        self.assertIn("retained_exit=retained_exit_verified scan_reason=tile_hazard", self.markers[-1])
        self.assertNotRegex(self.markers[-1], "reject_|from_|to_|retained_detail=")

    def test_retained_blue_is_reverified_after_reload_before_detonation(self):
        """One legal remaining AP may permit Reload; replan on its committed history before a shot."""
        unit=self.soldier(1)
        path=self.missed_native_exit(unit,4)
        proposal=(path,12,(),0,0)
        first=self.decision(unit,"Reload",35,proposal=proposal)
        self.assertEqual("ordinary",first[3])
        self.assertIn("outcome=reload_retains_exit",self.markers[-1])
        self.assertIn("retained_exit=retained_exit_verified",self.markers[-1])
        self.native.history.GetCurrentHistoryIndex.return_value=43
        self.native.frame=object()
        unit.NumActionPointsForMoving=lambda:1
        self.assertEqual("retained_exit_stale_history",self.retained(unit,43)[-1])
        second=self.decision(unit,"StandardShot",41,proposal=proposal)
        self.assertEqual((unit,path,True,"detonation_escape"),second[:4])
        self.assertIn("escape_ap=1",self.markers[-1])
        self.assertIn("retained_exit=retained_exit_verified",self.markers[-1])
        self.assertEqual(2,unit.cache.BuildPathToTile.call_count)
        self.assertEqual(2,self.native.radius.GetValidTilesForLocation.call_count)
        # Simulate the committed native move, not a game-state mutation by UC.
        unit.TileLocation=path[-1]
        unit.NumActionPointsForMoving=lambda:0
        self.native.history.GetCurrentHistoryIndex.return_value=44
        self.native.frame=object()
        self.env["CaptureDetonationDecision"](1,44)
        self.assertEqual([],self.controller.RetainedDetonationMoves)
        self.assertEqual((0.0,0.0,0,1,0.0),
                         self.controller.DetonationHazards.ReadDelayedRisk(unit.TileLocation))
        self.assertEqual(2,unit.cache.BuildPathToTile.call_count)

    def test_rejected_retained_path_keeps_native_order_and_records_reason(self):
        """Both planners fail for distinct reasons; an exposed/illegal exit is never substituted."""
        unit=self.soldier(1)
        path=self.missed_native_exit(unit,11)
        self.hazards.append(path[1])
        result=self.decision(unit,"Reload",35,proposal=(path,12,(),0,0))
        self.assertEqual("ordinary",result[3])
        self.assertIn("outcome=no_path",self.markers[-1])
        self.assertIn("retained_exit=retained_exit_other_path_hazard",self.markers[-1])
        self.assertIn("scan_reason=no_candidate retained_detail=tile_hazard",self.markers[-1])
        self.assertIn("reject_route=retained reject_step=1 from_x=10 from_y=20 from_z=3"
                      " to_x=10 to_y=21 to_z=3",self.markers[-1])
        self.assertIn("escape_selected=False",self.markers[-1])
        unit.cache.BuildPathToTile.assert_called_once_with(path[-1])
        self.assertEqual((False,6,0,[],0,-10000.0,"retained_exit_inspection_budget"),
                         self.retained(unit,cover=0))

    def test_retained_path_rechecks_second_outline_before_cache_build(self):
        """A saved zero-risk ranking is not clearance when a second field covers its endpoint."""
        unit=self.soldier(1)
        path=self.missed_native_exit(unit)
        self.pinions=NS(PreparePlanningEstimate=lambda *_:True,
                        ReadPlanningExposure=lambda tile:(4.0,1,1,1) if tile==path[-1] else (0.0,0,0,1))
        self.env["CaptureDetonationDecision"](1,42)
        # Simulate the earlier ranking witness rather than trusting its value.
        # The current actual combined outline reader must veto it independently.
        self.env["RememberDetonationMove"](unit,path,12,5.62,0,1,1)
        result=self.retained(unit)
        self.assertEqual((False,6,24,[],0,-10000.0,"retained_exit_endpoint_exposed"),result)
        unit.cache.GetAllPathableTiles.assert_not_called()
        unit.cache.BuildPathToTile.assert_not_called()

    def test_retained_path_rejects_frame_change_during_native_build(self):
        """A matching history index is insufficient after a native read changes its frame."""
        unit=self.soldier(1)
        path=self.missed_native_exit(unit)
        self.env["CaptureDetonationDecision"](1,42)
        self.env["ScoreDetonationMove"](unit,path,12)
        build=unit.cache.BuildPathToTile.side_effect

        def replace_frame(destination):
            """Return the requested route but replace the committed frame during the read."""
            result=build(destination)
            self.native.frame=object()
            return result

        unit.cache.BuildPathToTile.side_effect=replace_frame
        result=self.retained(unit)
        self.assertEqual((False,[],0,-10000.0,"retained_exit_stale_history"),
                         (result[0],*result[3:]))
        self.assertEqual(42,self.native.history.GetCurrentHistoryIndex())
        self.assertFalse(self.env["IsCurrentDetonationDecision"](42))
        unit.cache.BuildPathToTile.assert_called_once()

    def test_stale_retained_verification_defers_both_orders(self):
        """Actual final MakeDecision guard does not spend AP after same-index frame replacement."""
        unit=self.soldier(1)
        path=self.missed_native_exit(unit,11)
        build=unit.cache.BuildPathToTile.side_effect

        def replace_frame(destination):
            """Rebuild the path in a now-replaced frame."""
            result=build(destination)
            self.native.frame=object()
            return result

        unit.cache.BuildPathToTile.side_effect=replace_frame
        self.assertIsNone(self.decision(unit,"Reload",35,proposal=(path,12,(),0,0)))
        self.assertIn("history=42 outcome=stale_history retained_exit=retained_exit_stale_history",self.markers[-1])
        # The UC-to-Python expression adapter normalizes boolean spellings.
        self.assertIn("escape_selected=false",self.markers[-1].casefold())
        self.assertEqual(2,unit.NumActionPointsForMoving())
        self.assertEqual(1,unit.cache.BuildPathToTile.call_count)

    def test_capture_invalidates_if_history_advances_during_the_read(self):
        """A snapshot collected in a changing frame is unavailable to both ranking stages."""
        capture = self.env["CaptureDetonationDecision"]
        capture(1, 42)
        self.assertEqual(42, self.controller.DetonationDecisionHistory)
        self.native.history.GetCurrentHistoryIndex.return_value = 43
        capture(1, 42)
        self.assertEqual(-1, self.controller.DetonationDecisionHistory)
