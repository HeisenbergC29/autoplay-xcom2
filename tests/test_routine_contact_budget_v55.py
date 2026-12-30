"""#140: run the real contact assessor and routine prefix/local selection fragments.

Native path, actor, LOS and position scoring are controlled fixtures; no
gameplay prediction or native WOTC execution is claimed.
"""
from decision_flow import decision_flow
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest

from test_live_unit_stats import UCArray, translate_body
from test_ui_gating import function_body
from uc_math import load_uc_function

ROOT = Path(__file__).resolve().parents[1]
CLASSES = ROOT / "AutoplayXCom2/Src/AutoplayXCom2/Classes"
CONTACT = CLASSES / "APX_ContactEnvelope.uc"
MISSION = CLASSES / "APX_MissionPlanner.uc"
CONTROLLER = CLASSES / "APX_Controller.uc"
PATROL = CLASSES / "APX_PatrolAmbushPlanner.uc"
TEMPO = CLASSES / "APX_RouteTempo.uc"
PREPARATION = CLASSES / "APX_PreContactPoison.uc"


def preparation_trace():
    """Package scalar results only for Python assertions (not a UC struct)."""
    return NS(Rank=0,UnitID=0,Stage="",Score=0)


def preparation_helpers():
    """Bind the actual non-native diagnostic helpers for route/controller fixtures."""
    source=PREPARATION.read_text(encoding="utf-8-sig")
    env={}
    for name,args in (("NotePreparationTrace","TraceRank,TraceUnitID,TraceStage,TraceScore,Rank,UnitID,Stage,Score=0"),
                      ("NotePreparationBudget","TraceRank,TraceUnitID,TraceStage,TraceScore,UnitID,ContactStatus,ContactReason"),
                      ("DescribePreparationTrace","TraceRank,TraceUnitID,TraceStage,TraceScore")):
        env[name]=compile_fragment(name,args,function_body(source,name),env)
    return NS(**env)


def compile_fragment(name, params, body, env):
    """Adapt only the syntax of the actual bounded UC fragments."""
    for cls, alias in (("APX_ContactEnvelope", "Contact"),
                       ("APX_DoorCrossing", "Doors"),
                       ("APX_ConcealmentPlanner", "Concealment"),
                       ("APX_ExplosiveCoverKnowledge", "Cover"),
                       ("X2PathSolver", "PathSolver"),
                       ("APX_HazardKnowledge", "Hazard"),
                       ("APX_RepositionPlanner", "Reposition"),
                       ("APX_PreContactPoison", "Poison")):
        body = body.replace("class'" + cls + "'.static.", alias + ".")
        body = body.replace("class'" + cls + "'.default.", alias + "Defaults.")
    if "Poison.NotePreparation" in body and "Poison" not in env:
        env=dict(env,Poison=preparation_helpers())
    # Narrow fixtures pass an independent scenery double. The integrated
    # position fixture provides the real snapshot and risk readers instead.
    if name in ("ChooseApproach", "QualifiesPostOpeningCoverMove", "BlueRouteExplosiveSafe",
                "TryMapSweepFallback", "CheckSweepLocalPath"):
        body = body.replace(", ExplosionSnapshot)", ")")
    # Adapt actual scalar out parameters, not a mutable foreign result struct.
    # Both sides of the tuple are derived from the production argument list.
    body = re.sub(r"((?:Poison\.)?NotePreparation(?:Trace|Budget))\(\s*(\w+),\s*(\w+),\s*(\w+),\s*(\w+),",
                  r"\2, \3, \4, \5 = \1(\2, \3, \4, \5,", body)
    if "PairOpening" in body or "CivilianDelay" in body:
        # Older fragments have no optional pair or civilian comparison.
        env = dict(env)
        env.setdefault("PairOpening", None)
        env.setdefault("ContactOpening", None)
        env.setdefault("ComparedRepeatArmID", 0)
        env.setdefault("SweepRecoveryUnit", None)
        env.setdefault("bSweepReserve", False)
        body = body.replace("class'APX_MissionPlanner'.static.HasSweepMovePoints", "HasSweepMovePoints")
        env.setdefault("CivilianDelay", None)
    if "new class'APX_WoundedShots'" in body:
        # Initialize the optional per-route view before the combat-only branch.
        body = "WoundedShots=none;" + body.replace("new class'APX_WoundedShots'", "NewWoundedShots()")
    body = re.sub(r"Score = Reposition.CompareWoundedMove\((.*?),\s*WoundedMoveEvidence\);",
                  r'Score, WoundedMoveEvidence = Reposition.CompareWoundedMove(\1, "");', body, flags=re.S)
    if 'Marker("wounded_move_comparison"' in body:
        env = dict(env)
        env.setdefault("MissionRecorder", None)
    if name in ("NotePreparationTrace", "NotePreparationBudget"):
        outputs = "return (TraceRank,TraceUnitID,TraceStage,TraceScore);"
        body = body.replace("return;", outputs) + outputs
    body = body.replace("class'XComGameState_ChallengeData'", "'challenge'")
    body = re.sub(r"\x60log\(.*?\);", "Log();", body, flags=re.S)
    body = re.sub(r"--(Remaining\w+);", r"\1 -= 1;", body)
    body = body.replace("for (Step = 1; Step < Path.Length; ++Step)",
                        "for Step in range(1, Path.Length)")
    body = body.replace("for (PathIndex = 1; PathIndex < CandidatePath.Length; ++PathIndex)",
                        "for PathIndex in range(1, CandidatePath.Length)")
    body = body.replace("for (Rank = 0; Rank < PriorityCount; ++Rank)",
                        "for Rank in range(PriorityCount)")
    body = body.replace("for (Index = Rank + 1; Index < Candidates.Length; ++Index)",
                        "for Index in range(Rank + 1, Candidates.Length)")
    for array_name in ("VisitedPositions", "Visits"):
        body = body.replace(f"for (Index = {array_name}.Length - 1; Index >= 0; --Index)",
                            f"for Index in range({array_name}.Length - 1, -1, -1)")
    for name_ in ("KnownUnits", "KnownInteractives"):
        body = body.replace(f"for (Index = 0; Index < {name_}.Length; ++Index)",
                            f"for Index in range({name_}.Length)")
    body = re.sub(r"\belse\s+if\s*\(", "if (__UC_ELIF__ && ", body)
    body = re.sub(r"\belse\b", "if (__UC_ELSE__)", body)
    for target, source in (("RiskyRoute", "Path"), ("LocalFallbackPath", "CandidatePath"),
                           ("Path", "CandidatePath"), ("Path", "RiskyRoute"),
                           ("DeferredBudgetPrefix", "Path"), ("Path", "DeferredBudgetPrefix"),
                           ("Path", "LocalFallbackPath"), ("MemoryFallbackPath", "Path"),
                           ("MemoryFallbackPath", "CandidatePath"), ("Path", "MemoryFallbackPath"),
                           ("BestPath", "CandidatePath"), ("CandidatePath", "DeferredBudgetPrefix"),
                           ("BudgetPreparationPath", "Path"), ("BudgetPreparationPath", "CandidatePath"),
                           ("BudgetPreparationPath", "UnitBudgetPreparationPath"),
                           ("PreContactPath", "BudgetPreparationPath"), ("VisibleEnemies", "ContactUnits")):
        body = body.replace(f"{target} = {source};", f"{target} = UCArray({source});")
    body = body.replace("bInspectContact ? 1 : 0", "1 if bInspectContact else 0")
    if "new(self) class'APX_ControlledGrenadeThreat'" in body:
        # Older decision fixtures supply no controlled grenade observation.
        # The dedicated grenade scenario exercises the bound capture and comparison.
        env = dict(env)
        env.setdefault("DelayedThreatEnemies", UCArray())
        body = "ControlledGrenades = none;" + body
        body = body.replace("new(self) class'APX_ControlledGrenadeThreat'", "NewControlledGrenadeView()")
        body = body.replace("((!bMove && BestUnit == UnitState) ? BestAction.AbilityObjectRef.ObjectID : 0)",
                            "(BestAction.AbilityObjectRef.ObjectID if (!bMove && BestUnit == UnitState) else 0)")
    # Replace the specific conditional expression used for the first-blue ticket.
    body = re.sub(r"\(bSingleBlue && ContactStatus == 0\s*&& bTempoCurrentPathSafe\) \? 1 : 0",
                  "(1 if (bSingleBlue && ContactStatus == 0 && bTempoCurrentPathSafe) else 0)", body)
    body = body.replace("bMemoryFallbackFirstClear ? 1 : 0", "1 if bMemoryFallbackFirstClear else 0")
    body = body.replace("(bInspectContact && !bUsedLocalFallback) ? 1 : 0",
                        "(1 if (bInspectContact && !bUsedLocalFallback) else 0)")
    body = body.replace("(iAcceptedRoutine > 0 && bSingleBlue && bBestBlueFullyClear) ? 1 : 0",
                        "(1 if (iAcceptedRoutine > 0 && bSingleBlue && bBestBlueFullyClear) else 0)")
    def assess_outputs(match):
        """Forward the optional revealed-contact slot only for callers that ask for it."""
        args = match[1]
        outputs = "ContactStatus, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS, ContactReason"
        if args.endswith(", RevealedContactSlot"):
            outputs += ", RevealedContactSlot"
            args = args.removesuffix(", RevealedContactSlot") + ", 0"
        return f"{outputs} = Contact.AssessRoute({args});"

    body = re.sub(r"ContactStatus = Contact.AssessRoute\((.*?)\);", assess_outputs, body, flags=re.S)
    def concat(match):
        """Adapt the real diagnostic's UC string operators, preserving field order."""
        parts=re.split(r"\s*([@$])\s*",match[2])
        value="str("+parts[0]+")"
        for op,part in zip(parts[1::2],parts[2::2]):
            value+=(' + " " + ' if op=="@" else " + ")+"str("+part+")"
        return match[1]+value+";"
    body=re.sub(r"((?:MoveDiagnostic|Detail|Priorities|CurrentContactEvidence|BestContactEvidence|StandardFields)\s*=\s*|return\s+)([^;]*[@$][^;]*);",concat,body)
    body=re.sub(r"\+\+(\w+);",r"\1 += 1;",body)
    translated = re.sub(r"\bif __UC_ELIF__\s+and\s+", "elif ", translate_body(body))
    translated = translated.replace("if __UC_ELSE__:", "else:")
    code = "def " + name + "(" + params + "):\n" + translated
    ns = dict(env, UCArray=UCArray, string=str)
    exec(compile(code, name, "exec"), ns)
    return ns[name]


class RouteCandidateArray(UCArray):
    """Native dynamic array operations for the internal endpoint sample struct."""

    def Remove(self, index, count):
        """Remove the selected contiguous entries."""
        del self[index:index+count]

    def InsertItem(self, index, item):
        """Insert a copied struct at the requested rank."""
        self.insert(index,item)


class DetectorFixture:
    """Stock-state doubles: one nearby detector and seven remote ones."""
    def __init__(self):
        """Keep all eight known references and count actual native pair reads."""
        self.pair_reads = 0
        self.los_reads = 0
        self.detectors = {i: NS(TileLocation=1000 if i == 1 else 10000+i*1000,
                                UnitSize=1, bRemovedFromPlay=False,
                                GetMyTemplate=lambda: NS(bIsCosmetic=False),
                                IsAlive=lambda: True, IsIncapacitated=lambda: False,
                                IsCivilian=lambda: False, GetVisibilityRadius=lambda: 300)
                          for i in range(1,9)}
        self.refs = UCArray([NS(ObjectID=i) for i in self.detectors])
        self.world = NS(IsTileOutOfRange=lambda _:False,
                        GetPositionFromTileCoordinates=lambda tile:tile,
                        CanSeeTileToTile=self.see)
        self.history = NS(GetGameStateForObjectID=self.lookup,
                          GetSingleGameStateObjectForClass=lambda *_:NS())
        self.unknown_los = False

    def lookup(self, object_id):
        """Count each real assessor pair lookup."""
        self.pair_reads += 1
        return self.detectors.get(object_id)

    def see(self, origin, destination, visibility):
        """Native geometry fixture, not a prediction of game LOS."""
        self.los_reads += 1
        visibility.DefaultTargetDist = (origin-destination)**2
        return not self.unknown_los and abs(origin-destination) <= 300

    def soldier(self, number=1, concealed=False):
        """Give a routine unit native legal path origin and current visibility state."""
        return NS(ObjectID=number, TileLocation=0, UnitSize=1,
                  IsConcealed=lambda:concealed, IsEnemyUnit=lambda _:True,
                  UnitBreaksConcealment=lambda _:True,
                  GetConcealmentDetectionDistance=lambda _:300,
                  GetMyTemplate=lambda:NS(bCanTakeCover=False),
                  GetCurrentStat=lambda _:5, GetMaxStat=lambda _:5,
                  NumActionPoints=lambda:2)


class RoutineContactBudgetTests(unittest.TestCase):
    """Exercise the actual assessor, existing route ranking and work limits."""

    def setUp(self):
        """Prepare real functions and native test doubles."""
        self.fixture = DetectorFixture()
        self.contact = CONTACT.read_text(encoding="utf-8-sig")
        self.choose = function_body(MISSION.read_text(encoding="utf-8-sig"), "ChooseMove")
        self.budget = load_uc_function(CONTACT, "RoutineDetectorBudget")
        cover = CLASSES / "APX_ExplosiveCoverKnowledge.uc"
        membership = function_body(cover.read_text(encoding="utf-8-sig"), "IsInReadyExplosionBounds")
        self.ready_explosion_at = compile_fragment("IsInReadyExplosionBounds", "Tile,Bounds",
            membership.replace("for (Index = 0; Index + 1 < Bounds.Length; Index += 2)",
                               "for Index in range(0, Bounds.Length - 1, 2)"),
            dict(BlastExtentsContain=load_uc_function(cover, "BlastExtentsContain")))
        self.preflight = load_uc_function(CONTACT, "HasRoutinePairBudget")
        self.share = load_uc_function(CONTACT, "RoutineContactTileShare")
        self.reserve = load_uc_function(CONTACT, "ContactReserve")
        self.describe = compile_fragment("DescribeRouteContact",
            "Status,Reason,RemainingDetectors,RemainingTiles,RemainingLOS",
            function_body(self.contact,"DescribeRouteContact"),{})
        self.describe_route_source = compile_fragment("DescribeRouteSource", "Evidence,RouteSource",
            function_body(MISSION.read_text(encoding="utf-8-sig"), "DescribeRouteSource"), {})
        self.has_destination = compile_fragment("HasRoutineLocalDestination",
            "Candidates,Destination",
            function_body(MISSION.read_text(encoding="utf-8-sig"),"HasRoutineLocalDestination"),{})
        self.endpoint_blocked = compile_fragment("RoutineEndpointBlocked",
            "Destination,BlockedEndpoints,bPriority,EmergencyRoute",
            function_body(MISSION.read_text(encoding="utf-8-sig"),"RoutineEndpointBlocked"),{})
        self.prioritize = compile_fragment("PrioritizeRoutineLocalCandidates","Candidates",
            function_body(MISSION.read_text(encoding="utf-8-sig"),"PrioritizeRoutineLocalCandidates"),dict(Min=min))
        self.penalty = load_uc_function(CONTACT, "PathStatusPenalty")
        self.penalty.__globals__["default"] = NS(CautionRoutePenalty=24, UnknownRoutePenalty=8)
        self.env = dict(XWORLD=self.fixture.world, XCOMHISTORY=self.fixture.history,
                        XComGameState_Unit=lambda x:x, XComGameState_InteractiveObject=lambda x:x,
                        METERSTOUNITS=lambda x:x, VSizeSq=lambda x:x*x, Square=lambda x:x*x,
                        name=str, string=str, MakeVisibility=NS,
                        SupportsAnchorVisibility=load_uc_function(CONTACT,"SupportsAnchorVisibility"),
                        ConcealedContactPossible=load_uc_function(CONTACT,"ConcealedContactPossible"),
                        CombineRouteStatus=load_uc_function(CONTACT,"CombineRouteStatus"),
                        HasRoutinePairBudget=self.preflight)
        body = function_body(self.contact,"AssessRoute")
        body = body.replace("Reason = SnapshotReason;", "Visibility = MakeVisibility();\nReason = SnapshotReason;")
        body = re.sub(r"return (-1|0|1|Status);",
                      r"return (\1,RemainingDetectors,RemainingTiles,RemainingLOS,Reason,RevealedContactSlot);", body)
        self.assess_with_slot = compile_fragment("Assess",
            "Soldier,Path,KnownUnits,KnownInteractives,bSnapshotComplete,SnapshotReason,HorizonAITurns,RemainingDetectors,RemainingTiles,RemainingLOS,Reason,bRequireFullPairBudget,RevealedContactSlot=0",
            body,self.env)
        self.assess = lambda *args: self.assess_with_slot(*args)[:5]

    def test_budget_and_preflight_boundaries(self):
        """Separate snapshot cap from the bounded routine pair-work limit."""
        for configured, expected in ((0,1024),(-1,1024),(1,1),(64,64),(1024,1024),(100000,1024)):
            self.assertEqual(expected,self.budget(configured))
        for args,expected in (((8,8,64),True),((9,8,64),False),((128,8,1024),True),
                              ((129,0,1024),False),((1,65,1024),False),
                              ((0,8,1024),False),((1,-1,1024),False),
                              ((1,0,1),True),((1,0,0),False)):
            self.assertEqual(expected,self.preflight(*args))

    def test_preflight_saves_work_for_finishable_alternative(self):
        """Insufficient pairs cannot consume the tail of the shared budget."""
        unit = self.fixture.soldier()
        long = UCArray([0,-100,-200,-300])
        short = UCArray([0,-100,-200])
        result = self.assess(unit,long,self.fixture.refs,UCArray(),True,"snapshot",0,16,128,512,"",True)
        self.assertEqual((-1,16,128,512,"detector_pair_budget"),result)
        self.assertEqual(0,self.fixture.pair_reads)
        result = self.assess(unit,short,self.fixture.refs,UCArray(),True,"snapshot",0,*result[1:4],"",True)
        self.assertEqual((0,0,126,512,"clear_current_snapshot_only"),result)
        self.assertEqual(16,self.fixture.pair_reads)
        result = self.assess(unit,short,self.fixture.refs,UCArray(),True,"snapshot",0,*result[1:4],"",True)
        self.assertEqual((-1,0,126,512,"decision_budget"),result)

    def test_middle_contact_and_unknown_native_geometry(self):
        """A contact on the middle tile cannot be erased by the clear endpoint."""
        unit = self.fixture.soldier()
        route = UCArray([0,100,200,300,1000,2000,2100,2200,2300])
        result = self.assess(unit,route,self.fixture.refs,UCArray(),True,"snapshot",0,1024,128,512,"",True)
        self.assertEqual(1,result[0])
        self.assertEqual("revealed_native_geometry_los",result[-1])
        self.assertEqual(25,self.fixture.pair_reads)
        self.fixture.unknown_los = True
        result = self.assess(unit,route,self.fixture.refs,UCArray(),True,"snapshot",0,1024,128,512,"",True)
        self.assertEqual(-1,result[0])
        self.assertEqual("native_peek_unverified",result[-1])
        self.assertEqual(-1,self.assess(unit,route,self.fixture.refs,UCArray(),False,"incomplete",0,1024,128,512,"",True)[0])

    def blocked_endpoints(self, unit_id, visited):
        """Execute controller collection with same per-unit identity as CanUseMove."""
        entries=UCArray([NS(UnitID=uid,Tile=tile,bLeftWhileConcealed=False)
                         for uid,tile in visited])
        collect=compile_fragment("CollectRoutineBlockedEndpoints","UnitID,BlockedEndpoints",
            function_body(CONTROLLER.read_text(encoding="utf-8-sig"),"CollectRoutineBlockedEndpoints"),
            dict(VisitedPositions=entries))
        result=UCArray([999999]) # stale output must be cleared
        collect(unit_id,result)
        return result

    def choose_route(self, unit, path, candidates, remaining, results, preserve=False,
                     local_gain=12, second=False, cover_risk=0, stealth_risk=False, cohesion_gain=0,
                     tempo=None, goal=5000, turn=1, deferred=None, evidence=None,
                     gains=None, prioritize=None, rejected=(), hazards=(), path_checks=None,
                     visited=(), emergency=0, deduplicate=True, goal_source="known_enemy_pursuit",
                     sweep_recovery=None, diagnostic=None, visualizer=None,
                     prefix_risk_reader=None,prefix_attempted=True,prep_trace=None,
                     trace_enabled=True,single=None,blue_checks=None,budget_candidate=None,
                     ready_bounds=(), concealment_urgent=None, budget_observation=None,
                     observe_budget=True, bleeding=False, deadline=False,
                     current_cohesion=0, local_risk=0, origin_risk=0, evacuating=False, immediate_threats=False,
                     sweep_failure=None, explosion=None, snapshot=None, tile_map=None, doors=None, rally=None, spread=None):
        """One invocation of the real prefix/local/fallback flow with shared native doubles."""
        def assess(unit,path,units,interactives,complete,reason,horizon,pairs,tiles,los,detail,require,slot=None):
            """Model UC out parameters and capture the work of each candidate."""
            before = self.fixture.pair_reads
            result = self.assess_with_slot(unit,path,units,interactives,complete,reason,horizon,pairs,tiles,los,detail,require)
            remaining[:] = result[1:4]
            results.append((unit.ObjectID,result[0],self.fixture.pair_reads-before,result[4],path[-1],
                            tiles-result[2],los-result[3],tiles))
            return result[:5] if slot is None else result
        by_destination={p[-1]:p for p in candidates}
        def build(tile, output):
            """Synthetic native path cache; execute the production path gate."""
            if path_checks is not None:
                path_checks.append(tile)
            if tile in rejected:
                return False
            output[:] = by_destination[tile]
            return True

        observer=preparation_helpers() if trace_enabled else NS(
            NotePreparationTrace=lambda *args:args[:4],NotePreparationBudget=lambda *args:args[:4])
        source = MISSION.read_text(encoding="utf-8-sig")
        should_observe = compile_fragment("ShouldObserveBudgetPreparation",
            "Previous,bSingleBlue,ContactStatus,ContactReason",
            function_body(source,"ShouldObserveBudgetPreparation"),{})
        env = dict(Poison=observer, InitialMap=tile_map, InitialStretch=2 if rally else 0,
                   RallyPositions=UCArray([1] if spread else []), SquadStretch=spread,
                   bStretchesPrefix=False, InitialSpacing=0, RallyGain=rally,
                   Doors=doors or NS(CrossingRisk=lambda *_: 0),
                   Contact=NS(AssessRoute=assess,PathStatusPenalty=self.penalty,
                              DescribeRouteContact=self.describe),
                   DescribeRouteSource=self.describe_route_source,
                   bCollectBudgetPreparation=budget_candidate is not None,
                   CanRetainBudgetPreparation=compile_fragment("CanRetainBudgetPreparation",
                       "bCollect,bSingleBlue,bPriority,PathLength,ContactStatus,ContactReason,RemainingTiles,RemainingPairs,RemainingLOS",
                       function_body(source,"CanRetainBudgetPreparation"),{}),
                   ShouldObserveBudgetPreparation=should_observe if observe_budget else lambda *_:False,
                   BudgetPreparationCaptureOutcome=compile_fragment("BudgetPreparationCaptureOutcome",
                       "bSlotTaken,bRiskRejected,bCollect,bEligible,bRetained",
                       function_body(source,"BudgetPreparationCaptureOutcome"),{}),
                   DescribeBudgetPreparationCapture=compile_fragment("DescribeBudgetPreparationCapture",
                       "Source,UnitID,PathLength,Outcome",
                       function_body(source,"DescribeBudgetPreparationCapture"),{}),
                   InitialBudgetPreparationObservation=budget_observation[0] if budget_observation else "",
                   PrioritizeRoutineLocalCandidates=self.prioritize,
                   RoutineEndpointBlocked=self.endpoint_blocked,
                   HasRoutineLocalDestination=self.has_destination if deduplicate else lambda *_:False,
                   MakeCandidateArray=RouteCandidateArray, MakeSample=NS,
                   CanTryMapSweepFallback=compile_fragment("CanTryMapSweepFallback",
                       "GoalSource,bPriority,bSingleBlue,PathLength,DeferredLength",
                       function_body(MISSION.read_text(encoding="utf-8-sig"),"CanTryMapSweepFallback"),{}),
                   TryMapSweepFallback=sweep_recovery,
                   GoalSource=goal_source,
                   RecoveryEnemies=self.fixture.refs if sweep_recovery is not None else UCArray(),
                   Hazard=NS(HasBlockingHazard=lambda _,tile:tile in hazards, NeedsPoisonEscape=lambda _:False),
                   UnitVisualizer=visualizer or NS(m_kReachableTilesCache=NS(BuildPathToTile=build)),
                   ApplyConstructiveSoftPenalty=load_uc_function(MISSION,"ApplyConstructiveSoftPenalty"),
                   ScoreOrdinaryRouteCandidate=load_uc_function(MISSION,"ScoreOrdinaryRouteCandidate"),
                   ScoreRouteAdvance=load_uc_function(MISSION,"ScoreRouteAdvance"),
                   RoutineRouteExposureAllowed=load_uc_function(MISSION,"RoutineRouteExposureAllowed"),
                   ExposureRisk=prefix_risk_reader or (lambda *_:0),
                   ShouldEvacuate=lambda _:evacuating,HasBleedingSquadmate=lambda _:bleeding,
                   HasActiveMissionDeadline=lambda:deadline,bSabotageRush=False,
                   eStat_HP="eStat_HP", OriginRisk=origin_risk,
                   Goal=NS(bBerserkerSabotageGoal=False,bImmediateThreats=immediate_threats),
                   bPrefixAttempted=prefix_attempted,
                   SquadPositionScore=lambda _,tile:cohesion_gain if tile!=unit.TileLocation else current_cohesion,
                   FMin=min,FMax=max,Log=lambda:None,
                   BlueRouteExposureSafe=blue_checks[0] if blue_checks else lambda *_:True,
                   BlueRouteExplosiveSafe=blue_checks[1] if blue_checks else lambda *_:True,
                   FirstBlue=not second if single is None else single,
                   Concealment=NS(RouteConcealmentPenalty=lambda *_:0,
                                  InspectPathRisk=lambda _,route,*__:stealth_risk and len(route)<len(path)),
                   # Existing cover_risk describes a local alternative, not the
                   # earlier prefix. Keep independent native endpoint inputs.
                   ReadyExplosionBounds=UCArray(ready_bounds),
                   ExplosionSnapshot=snapshot, Defaults=NS(MinimumPositionGain=4),
                   Cover=explosion or NS(IsInReadyExplosionBounds=self.ready_explosion_at,
                            StandingRisk=lambda *_:0,
                            InspectRiskAtTile=lambda _,tile,*__:0 if path and tile==path[-1] else cover_risk),
                   RouteTempo=tempo, GoalTile=goal, CurrentTurn=turn,
                   ConcealmentDefaults=NS(ConcealmentRiskPenalty=18))
        # Run the entire existing prefix qualification after its native
        # proposal, including endpoint veto and exposure. Do not reconstruct
        # a reason from the final chosen path.
        start = self.choose.index("Score = ScoreRouteAdvance(")
        end = self.choose.index("UnitVisualizer.m_kReachableTilesCache.GetAllPathableTiles",start)
        prefix = self.choose[start:end].rstrip()
        prefix = prefix[:prefix.rfind("}")].rstrip()
        # Carry the actual ordinary-goal urgency into prefix and local ranking.
        urgency = self.choose[self.choose.index("bCoverUrgent ="):
                              self.choose.index("bPrioritizeRoutineContact =")]
        origin_cost = self.choose[self.choose.index("StandingCoverRisk = 0.0;"):
                                  self.choose.index("GetMeleeThreatReaches(UnitState, VisibleEnemies, MeleeThreatReaches);")]
        thresholds = self.choose[self.choose.index("LocalFallbackScore = CurrentScore", end):
                                 self.choose.index("HealthFraction = UnitState.GetCurrentStat", self.choose.index("LocalFallbackScore = CurrentScore", end))]
        thresholds = thresholds.replace("default.MinimumPositionGain", "Defaults.MinimumPositionGain")
        local_origin = self.choose[self.choose.index("HealthFraction = UnitState.GetCurrentStat", end):
                                   self.choose.index("BestRisk = CurrentRisk;", end)]
        # Reuse actual sampled-endpoint storage/order and the native path/hazard
        # gates; pre-contact position values are fixture inputs, not recalculated.
        sample_start=self.choose.index("if (RoutineEndpointBlocked(Tile, RoutineBlockedEndpoints,")
        sample_end=self.choose.index("\n    }\n    if (bPrioritizeRoutineContact)",sample_start)
        sample_store=self.choose[sample_start:sample_end]
        loop_start=self.choose.index("foreach LocalCandidates(LocalCandidate)",sample_end)
        rank_call=self.choose[sample_end+len("\n    }\n"):loop_start]
        end=self.choose.index("\n    }\n    if (!bSecondBlue && Path.Length < 2 && DeferredBudgetPrefix.Length > 1)",loop_start)
        local=self.choose[loop_start:end+len("\n    }")]
        local = local.replace("default.MinimumPositionGain", "Defaults.MinimumPositionGain")
        fallback=self.choose[end+len("\n    }\n"):]
        # UC out parameters become an explicit tuple only at this actual call.
        # The independent sweep fixture supplies its own optional geometry.
        fallback = fallback.replace("FailedSweepGoal,, ExplosionSnapshot)", "FailedSweepGoal)")
        fallback=re.sub(r"if \(TryMapSweepFallback\((.*?)\)\)",
            r"bSweepRecovered, RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS, RemainingTempoCoverChecks, RemainingConcealmentChecks, Path, Score, SelectedRouteGoal, SelectedContactEvidence, SweepFallbackReason, SweepQueryDiagnostic = TryMapSweepFallback(\1); if (bSweepRecovered)",
            fallback,flags=re.S)
        body = (
            "BudgetPreparationPath = UCArray(); BudgetPreparationScore = 0; BudgetPreparationGoal = 0;"
            "BudgetPreparationObservation = InitialBudgetPreparationObservation;"
            "PreparationRank = 0; PreparationUnitID = 0; PreparationStage = \"\"; PreparationScore = 0;"
            "RiskyRoute = UCArray(); RiskyRouteScore = 0; RiskyRouteCoverRisk = 0;"
            "RiskyContactEvidence = \"\"; CurrentContactEvidence = \"\"; BestContactEvidence = \"\";"
            "LocalContactEvidence = \"\"; MemoryContactEvidence = \"\"; SelectedContactEvidence = \"\"; DeferredContactEvidence = \"\";"
            "DeferredBudgetPrefix = UCArray(); DeferredBudgetScore = 0;"
            "FailedSweepGoal = UCArray(); FailedSweepReason = '';"
            "MemoryFallbackPath = UCArray(); MemoryFallbackScore = 0; MemoryFallbackRank = 0; bMemoryFallbackFirstClear = false;"
            "ContactReason = \"\"; ConcealmentRiskReason = \"\"; bSingleBlue = FirstBlue;"
            "CoverRisk = 0.0; TileMap = InitialMap; bSeekGreen = false; bNoisyPrefix = false; ContactStatus = 0;"
            "VisibleEnemies = RecoveryEnemies; MeleeThreatReaches = UCArray(); ThreatWeights = UCArray();"
            "CurrentRisk = 0; RemainingTempoCoverChecks = 128; RemainingCoverChecks = 128; RemainingConcealmentChecks = 6;"
            "iFirstBlueClear = 0; iAcceptedRoutine = 0; bCombatGoal = false;"
            "Score = 0; SelectedRouteGoal = GoalTile; SweepFallbackReason = \"\"; SweepQueryDiagnostic = \"\"; MoveDiagnostic = \"goal=\" $ GoalSource;"
            + urgency + origin_cost + "bPrefixFound = Path.Length > 1;"
            + "if (Path.Length > 1) {" + prefix + "}"
            + "CurrentRisk = OriginRisk;" + local_origin
            + "CurrentScore = 0;" + thresholds + "BestRisk = CurrentRisk;"
            "LocalFallbackPath = UCArray(); CandidatePath = UCArray();"
            "bBestBlueFullyClear = false; bUsedLocalFallback = false;"
            "SampleCount = len(Candidates); EndpointRejected = 0; GainRejected = 0;"
            "NativePathRejected = 0; UnsafePathRejected = 0;"
            "LocalCandidates = MakeCandidateArray(); bRequireSupport = false;"
            "for CandidatePath in Candidates {"
            "Tile = CandidatePath[CandidatePath.Length - 1]; CandidateScore = LocalGains[Tile]; CandidateRisk = LocalRisks[Tile];"
            "LocalCandidate = MakeSample();"
            + sample_store + "}" + rank_call + local + fallback)
        outputs = ("Path,Score,iAcceptedRoutine,iFirstBlueClear,DeferredBudgetPrefix,DeferredBudgetScore,"
                   "SelectedContactEvidence,DeferredContactEvidence,MoveDiagnostic,SelectedRouteGoal,"
                   "PreparationRank,PreparationUnitID,PreparationStage,PreparationScore,"
                   "BudgetPreparationPath,BudgetPreparationScore,BudgetPreparationGoal,BudgetPreparationObservation,"
                   "FailedSweepGoal,FailedSweepReason")
        body = body.replace("return true;",f"return (true,{outputs});")
        body = body.replace("return false;",f"return (false,{outputs});")
        endpoint_risks = local_risk if isinstance(local_risk, dict) else dict.fromkeys(by_destination, local_risk)
        result = compile_fragment("Choose",
            "UnitState,Path,Candidates,ContactUnits,ContactInteractives,bContactSnapshotComplete,ContactSnapshotReason,RemainingContactDetectors,RemainingContactTiles,RemainingContactLOS,bPreservePatrolContactBudget,LocalGains,LocalRisks,bSecondBlue,bConcealmentUrgent,bPrioritizeRoutineContact,RoutineBlockedEndpoints,iEmergencyRoute",
            body,env)(unit,UCArray(path),[UCArray(p) for p in candidates],self.fixture.refs,UCArray(),
                      True,"snapshot",*remaining,preserve,
                      {p[-1]:local_gain for p in candidates} if gains is None else gains,
                      endpoint_risks,second,not stealth_risk if concealment_urgent is None else concealment_urgent,
                      not preserve if prioritize is None else prioritize,
                      self.blocked_endpoints(unit.ObjectID,visited),emergency)
        if deferred is not None:
            deferred[:] = result[5:7]
        if evidence is not None:
            evidence[:] = result[7:9]
        if diagnostic is not None:
            diagnostic[:] = result[9:11]
        if prep_trace is not None:
            prep_trace[:] = [NS(Rank=result[11],UnitID=result[12],Stage=result[13],Score=result[14])]
        if budget_candidate is not None:
            budget_candidate[:] = result[15:18]
        if budget_observation is not None:
            budget_observation[:] = [result[18]]
        if sweep_failure is not None:
            sweep_failure[:] = result[19:21]
        return result[:5]

    def controller_selection(self, proposals, initial=2, reject=(), visited=(), traces=None,
                             dispatch=None, remaining=(1024,128,512)):
        """Execute the actual controller comparison and native-validation gate."""
        make = decision_flow(CONTROLLER.read_text(encoding="utf-8-sig"))
        start = make.index("if (bCandidateMove\n            && TraceCandidateMove")
        end = make.index("if (MissionMoveOutcome != \"selected\"",start)
        gate = make[start:end]
        body = ("BestScore = Initial; BestUnit = none; BestPath = UCArray(); BestLocations = UCArray();"
                "bHavePlan = true; bSelectedFirstBlue = false; bContactSearch = false;"
                "BestMissionContactEvidence = \"\"; BestMovePlanner = \"\"; DispatchedContactEvidence = \"\";"
                "iCandidateEmergencyRoute = 0; MissionMovePlanner = \"mission\"; CandidateRouteGoal = 0;"
                "for Proposal in Proposals {"
                "UnitState = Proposal.unit; bCandidateMove = Proposal.found;"
                "CandidatePath = Proposal.path; Score = Proposal.score;"
                "iCandidateRoutine = Proposal.routine; iCandidateFirstBlue = Proposal.ticket;"
                "iCandidateEmergencyRoute = Proposal.emergency;"
                "DeferredBudgetPrefix = Proposal.deferred; DeferredBudgetScore = Proposal.deferred_score;"
                "CandidateContactEvidence = Proposal.evidence; DeferredContactEvidence = Proposal.deferred_evidence;"
                +gate+"}"
                "if (BestUnit != none) {"
                + make[make.index('if (BestMovePlanner == "mission")\n            DispatchedContactEvidence = BuildDispatchedMissionContact'):
                       make.index("if (!PermitSubmission(")] +
                "Capture(DispatchedContactEvidence);"
                "} return (BestUnit,BestPath,BestScore,bSelectedFirstBlue);")
        source=CONTROLLER.read_text(encoding="utf-8-sig")
        # Use the actual endpoint gate, not a mock keyed only by unit ID.
        visits=UCArray([NS(UnitID=uid,Tile=tile,bLeftWhileConcealed=False)
                        for uid,tile in visited])
        for proposal in proposals:
            if not hasattr(proposal,"emergency"):
                proposal.emergency=0
            if not hasattr(proposal,"deferred"):
                proposal.deferred,proposal.deferred_score=UCArray(),0
            if not hasattr(proposal,"evidence"):
                proposal.evidence,proposal.deferred_evidence="",""
            if proposal.unit.ObjectID in reject:
                for route in (proposal.path,proposal.deferred):
                    if len(route)>1:
                        visits.append(NS(UnitID=proposal.unit.ObjectID,Tile=route[-1],
                                         bLeftWhileConcealed=False))
        can_use=compile_fragment("CanUseMove",
            "UnitState,Path,bEmergencyRevisit=False,bVerifiedReposition=False,ScanReason=''",
            function_body(source,"CanUseMove"),
            dict(VisitedPositions=visits,IsPostRevealShotReturn=load_uc_function(CONTROLLER,"IsPostRevealShotReturn")))
        trace=compile_fragment("TraceCandidateMove","UnitState,Path,Score",
            function_body(source,"TraceCandidateMove"),
            dict(MissionRecorder=NS(CandidateMove=lambda unit,path,score:
                    traces.append((unit.ObjectID,path[-1],score))) if traces is not None else None,
                 RecordCandidateScores=True))
        # Execute the real pre-dispatch evidence builder; translate 1D fixture tiles.
        marker=compile_fragment("BuildDispatchedMissionContact",
            "UnitState,Path,Evidence,RemainingTiles,RemainingPairs,RemainingLOS",
            function_body(source,"BuildDispatchedMissionContact"),
            dict(XCOMHISTORY=NS(GetCurrentHistoryIndex=lambda:42),Log=lambda:None))
        def record(unit,path,evidence,tiles,pairs,los):
            """Bridge the selected synthetic tile coordinates to TTile fields."""
            return marker(unit,UCArray([NS(X=x,Y=0,Z=0) for x in path]),evidence,tiles,pairs,los)

        def capture(detail):
            """Capture the frozen field, not a recorder event."""
            if detail and dispatch is not None:
                dispatch.append(("route_contact_assessment",detail))

        env = dict(TraceCandidateMove=trace,CanUseMove=can_use,Log=lambda:None,
                   bPenalizedMissionMove=False, bCheckApproach=False,
                   BuildDispatchedMissionContact=record,Capture=capture,RemainingContactTiles=remaining[1],
                   RemainingRoutineContactChecks=remaining[0],RemainingContactLOS=remaining[2])
        return compile_fragment("Select","Proposals,Initial",body,env)(proposals,initial)

    def run_squad(self, configured, preserve, alternative=True, paths=None):
        """Share budgets across actual route flows, then choose through the controller gate."""
        remaining = [configured,128,512]
        results,proposals = [],[]
        if paths is None:
            paths = [[0]+[-100*i for i in range(1,length+1)] for length in (12,8,8,8)]
            paths[-1] = [0,100,200,300,1000,2000,2100,2200,2300]
        for n,path in enumerate(paths,1):
            unit = self.fixture.soldier(n)
            candidates = [[0,-100,-200,-300,-400,-500,-600]] if alternative and n==len(paths) else []
            found,chosen,score,routine,ticket = self.choose_route(unit,path,candidates,remaining,results,preserve)
            proposals.append(NS(unit=unit,found=found,path=chosen,score=score,routine=routine,ticket=ticket))
        return results,proposals,remaining,self.controller_selection(proposals)

    def test_four_soldiers_old_and_new_budget(self):
        """Compare real started/resolved inspections and controller's actual choice."""
        old,proposals,left,chosen = self.run_squad(64,True)
        self.assertEqual((4,1,0),(len(old),sum(x[2]>0 for x in old),sum(x[1]>=0 for x in old)))
        self.assertEqual(0,left[0])
        self.assertEqual(2300,proposals[-1].path[-1])
        self.assertEqual((1,-1200,17,False),(chosen[0].ObjectID,chosen[1][-1],chosen[2],chosen[3]))
        self.fixture.pair_reads = self.fixture.los_reads = 0
        new,proposals,left,chosen = self.run_squad(self.budget(1024),False)
        self.assertEqual((5,5,5),(len(new),sum(x[2]>0 for x in new),sum(x[1]>=0 for x in new)))
        self.assertEqual([0,0,0,1,0],[x[1] for x in new])
        self.assertEqual((4,-600,32,True),(chosen[0].ObjectID,chosen[1][-1],chosen[2],chosen[3]))
        self.assertEqual(297,self.fixture.pair_reads)
        self.assertEqual(727,left[0])
        self.assertGreaterEqual(left[1],0)
        self.assertGreaterEqual(left[2],0)
        # Native CanUseMove and stronger competing action still win.
        self.assertEqual(1,self.controller_selection(proposals,reject=(4,))[0].ObjectID)
        self.assertIsNone(self.controller_selection(proposals,initial=80)[0])

    def test_only_legal_caution_prefix_remains_usable(self):
        """No qualified alternative does not force the squad to idle."""
        results,proposals,_,_ = self.run_squad(self.budget(1024),False,False)
        self.assertEqual(1,results[-1][1])
        self.assertEqual((2300,3,0),(proposals[-1].path[-1],proposals[-1].score,proposals[-1].ticket))

    def test_budget_skipped_prefix_competes_in_same_call(self):
        """Preserved pair work is actually spent on the short qualified route."""
        unit=self.fixture.soldier()
        long=[0]+[-100*i for i in range(1,13)]
        short=[0,-100,-200,-300,-400,-500,-600]
        for candidates,gain,expected,score,ticket in (([short],12,-600,32,1),
                ([],12,-1200,17,0),([short],3,-1200,17,0)):
            remaining,records=[64,128,512],[]
            found,path,value,routine,first=self.choose_route(unit,long,candidates,remaining,records,local_gain=gain)
            self.assertTrue(found)
            self.assertEqual((expected,score,ticket),(path[-1],value,first))
            self.assertEqual((-1,0,"detector_pair_budget"),records[0][1:4])
            if candidates and gain>4:
                self.assertEqual((0,48),records[1][1:3])
                self.assertEqual(16,remaining[0])
            else:
                self.assertEqual(1,len(records))
                self.assertEqual(64,remaining[0])
        # Second blue cannot use the unverified fallback.
        found,_,_,_,ticket=self.choose_route(unit,long,[],[64,128,512],[],second=True)
        self.assertFalse(found)
        self.assertEqual(0,ticket)

    def test_short_alternatives_must_clear_existing_safety_and_score_gates(self):
        """Clear contact alone does not displace a legal prefix."""
        unit=self.fixture.soldier()
        long=[0]+[-100*i for i in range(1,13)]
        short=[0,-100,-200,-300,-400,-500,-600]
        for overrides,expected_score in (
                (dict(local_gain=5,cohesion_gain=8),25), # actual tie
                (dict(stealth_risk=True),17),
                (dict(cover_risk=2),17)):
            with self.subTest(overrides=overrides):
                unit.GetMyTemplate=lambda:NS(bCanTakeCover=True)
                records,trace=[],[]
                found,path,score,routine,ticket=self.choose_route(
                    unit,long,[short],[64,128,512],records,prep_trace=trace,**overrides)
                self.assertEqual((True,-1200,expected_score,0),(found,path[-1],score,ticket))
                self.assertEqual((0,48),records[1][1:3])
                if overrides.get("local_gain")==5:
                    self.assertEqual((3,unit.ObjectID,"deferred_prefix_outscored",25),
                        (trace[0].Rank,trace[0].UnitID,trace[0].Stage,trace[0].Score))
                else:
                    self.assertEqual(2,trace[0].Rank)
                    self.assertEqual("detector_pair_budget",trace[0].Stage)
        # Clear contact without full first-blue exposure/explosion proof is
        # not a checked alternative, even at the same ordinary score.
        for checks in ((lambda *_:False,lambda *_:True),
                       (lambda *_:True,lambda *_:False)):
            trace=[]
            result=self.choose_route(unit,long,[short],[64,128,512],[],
                local_gain=5,cohesion_gain=8,prep_trace=trace,blue_checks=checks)
            self.assertEqual((True,-1200,25,0),(result[0],result[1][-1],result[2],result[4]))
            self.assertEqual(2,trace[0].Rank)
        # A shorter route with positively observed contact cannot displace it.
        unit.GetMyTemplate=lambda:NS(bCanTakeCover=False)
        found,path,score,routine,ticket=self.choose_route(
            unit,long,[[0,1000]],[64,128,512],[])
        self.assertEqual((True,-1200,17,0),(found,path[-1],score,ticket))

    def tempo_memory(self, goal, tile=-600, unit_id=1):
        """Actual soft visit penalty for a prior return tile in the supplied goal."""
        body=function_body(TEMPO.read_text(encoding="utf-8-sig"),"PenaltyFor")
        visits=UCArray([NS(UnitID=unit_id,GoalTile=goal,FromTile=tile,ToTile=0,Turn=1)])
        penalty=compile_fragment("PenaltyFor","UnitID,Goal,Destination,CurrentTurn",body,
            dict(Visits=visits,EnableSoftRouteMemory=True,FMax=max,MaxMemoryTurns=3,
                 ReturnTilePenalty=28,RevisitTilePenalty=12,
                 SoftVisitPenalty=load_uc_function(TEMPO,"SoftVisitPenalty")))
        return NS(PenaltyFor=penalty)

    def test_controller_rechecks_fresh_prefix_after_endpoint_veto(self):
        """Actual ChooseMove -> TraceCandidateMove -> CanUseMove on a single unit."""
        unit=self.fixture.soldier()
        long=[0]+[-100*i for i in range(1,13)]
        short=long[:7]
        tempo=self.tempo_memory(5000)
        self.assertEqual(28,tempo.PenaltyFor(1,5000,-600,1))
        self.assertEqual(0,tempo.PenaltyFor(1,6000,-600,1))
        for goal,gain in ((5000,40),(6000,12)):
            deferred,records,traces,evidence,dispatch=[],[],[],[],[]
            found,path,score,routine,ticket=self.choose_route(unit,long,[short],
                [64,128,512],records,local_gain=gain,tempo=tempo,goal=goal,deferred=deferred,evidence=evidence)
            self.assertEqual((True,-600,32,1),(found,path[-1],score,ticket))
            self.assertEqual((-1200,17),(deferred[0][-1],deferred[1]))
            proposal=NS(unit=unit,found=found,path=path,score=score,routine=routine,ticket=ticket,
                        deferred=deferred[0],deferred_score=deferred[1],
                        evidence=evidence[0],deferred_evidence=evidence[1])
            selected=self.controller_selection([proposal],visited=[(1,-600)],traces=traces,dispatch=dispatch)
            self.assertEqual((1,-1200,17,False),(selected[0].ObjectID,selected[1][-1],selected[2],selected[3]))
            self.assertEqual([(1,-600,32),(1,-1200,17)],traces)
            self.assertEqual(1,len(dispatch))
            self.assertIn("route_source=deferred_prefix",dispatch[0][1])
            self.assertNotIn("route_source=local",dispatch[0][1])
            self.assertEqual(2,len(records)) # no additional path assessment
            selected=self.controller_selection([proposal],visited=[(1,-600),(1,-1200)])
            self.assertIsNone(selected[0])
            selected=self.controller_selection([proposal],initial=18,visited=[(1,-600)])
            self.assertEqual((None,18),(selected[0],selected[2]))
            selected=self.controller_selection([proposal],initial=17,visited=[(1,-600)])
            self.assertIsNone(selected[0])
            selected=self.controller_selection([proposal],visited=[(2,-600)])
            self.assertEqual((-600,32,True),(selected[1][-1],selected[2],selected[3]))
        # A primary fallback is not returned as a duplicate deferred candidate.
        deferred=[]
        found,path,score,routine,ticket=self.choose_route(unit,long,[],[64,128,512],[],deferred=deferred)
        self.assertEqual((True,-1200,17,0),(found,path[-1],score,ticket))
        self.assertEqual((0,0),(len(deferred[0]),deferred[1]))

    def test_route_source_keeps_contact_prefix_and_marks_unassessed_routes(self):
        """The source survives even when the planner has no contact assessment."""
        evidence = self.describe(0, "clear_current_snapshot_only", 50, 5, 25)
        self.assertEqual(evidence + " route_source=local", self.describe_route_source(evidence, "local"))
        self.assertEqual("route_source=prefix", self.describe_route_source("", "prefix"))

    def test_e2e_d61_wounded_medic_keeps_overwatch_or_selects_safer_route(self):
        """Compete the reported local march and an optional safe alternative against legal Overwatch."""
        from test_reload_reserve_v58 import ReloadReserveTests

        native = ReloadReserveTests()
        native.setUp()
        medic = native.objects[1]
        medic.GetCurrentStat = lambda _: 1
        native.weapon().Ammo = native.weapon().GetClipSize()
        exposed = list(range(0, -673, -96))
        safe = [0, -96, -192]
        risks = {0: 8.1109, exposed[-1]: 35.9310, safe[-1]: 9.0}
        remaining_ap = list(medic.ActionPoints)
        for alternatives in ([exposed], [exposed, safe]):
            with self.subTest(alternatives=alternatives):
                queries = []
                budget = [1024, 42, 512]
                found, path, score, routine, ticket = self.choose_route(
                    medic, exposed, alternatives, budget, [], single=False, path_checks=queries,
                    prefix_risk_reader=lambda _, tile, *args: risks[tile], local_risk=risks, origin_risk=risks[0],
                    gains={exposed[-1]: 6.4263, safe[-1]: 5})
                proposal = NS(unit=medic, found=found, path=path, score=score,
                              routine=routine, ticket=ticket, emergency=0,
                              deferred=UCArray(), deferred_score=0, evidence="", deferred_evidence="",
                              poison_path=UCArray(), poison_score=0)
                winner = native.controller_selection([proposal])
                if safe in alternatives:
                    self.assertEqual([safe[-1]], queries)
                    self.assertTrue(winner[4])
                    self.assertEqual(safe, winner[2])
                else:
                    self.assertEqual([], queries)
                    self.assertEqual([1024, 42, 512], budget)
                    self.assertFalse(winner[4])
                    ability = native.objects[winner[1].AbilityObjectRef.ObjectID]
                    self.assertEqual(("Overwatch", 2), (ability.GetMyTemplateName(), winner[3]))
                self.assertEqual(remaining_ap, medic.ActionPoints)

    def test_local_wounded_travel_risk_boundary_and_exceptions(self):
        """Exercise the existing exposure allowance at its boundary and the scope of the new filter."""
        unit = self.fixture.soldier()
        unit.GetMaxStat = lambda _: 100
        path = [0, -96, -192]
        for hp, extra_risk, context, allowed in (
                (34, 12, {}, True), (34, 12.01, {}, False), (35, 40, {}, True),
                (20, 40, {"hazards": [0]}, True), (20, 40, {"deadline": True}, True),
                (20, 40, {"evacuating": True}, True), (20, 40, {"bleeding": True}, True),
                (20, 40, {"immediate_threats": True}, True)):
            with self.subTest(hp=hp, extra_risk=extra_risk, context=context):
                unit.GetCurrentStat = lambda _: hp
                queries = []
                result = self.choose_route(unit, [], [path], [1024, 42, 512], [], single=False,
                    origin_risk=8, local_risk=8 + extra_risk,
                    path_checks=queries, **context)
                self.assertEqual(allowed, result[0])
                self.assertEqual([path[-1]] if allowed else [], queries)

    def test_wounded_traveler_rejects_unassessed_native_endpoint(self):
        """A different endpoint from the native path builder has no qualified risk value."""
        unit = self.fixture.soldier()
        unit.GetCurrentStat = lambda _: 1

        def redirected_path(tile, output):
            """Model a successful native lookup ending one tile beyond the requested sample."""
            output[:] = [0, tile, tile - 96]
            return True

        visualizer = NS(m_kReachableTilesCache=NS(BuildPathToTile=redirected_path))
        records = []
        found, *_ = self.choose_route(unit, [], [[0, -96]], [1024, 42, 512], records,
                                      single=False, visualizer=visualizer)
        self.assertFalse(found)
        self.assertEqual([], records)

    def test_e2e_dispatched_route_source_distinguishes_same_score_and_contact(self):
        """A traveler above the low-health band can still select all four route sources."""
        from test_reload_reserve_v58 import ReloadReserveTests

        native = ReloadReserveTests()
        native.setUp()
        soldier = native.objects[1]
        soldier.GetCurrentStat = lambda _: 2
        soldier.GetMyTemplate = lambda: NS(bCanTakeCover=True, bIsCosmetic=False)
        native.weapon().Ammo = native.weapon().GetClipSize()
        legal, action, _, overwatch_score, *_ = native.choose()
        self.assertTrue(legal)
        self.assertEqual("Overwatch", native.objects[action.AbilityObjectRef.ObjectID].GetMyTemplateName())
        self.assertEqual(2, overwatch_score)

        path = list(range(0, -673, -96))
        goal = -960
        eligible, second, _, _, prioritize, emergency = native.route_entry(soldier, None)
        self.assertTrue(eligible)
        self.assertFalse(second)
        self.assertEqual(0, emergency)
        base_evidence = []
        previously_visited = self.tempo_memory(goal, path[-1])
        for source, destination_risk, current_support, cover_risk, prefix, tempo in (
                ("local", 35.9310, -14.9964, 0, path, None),
                ("prefix", 8.1109, -1.4263, 0, path, None),
                ("local_fallback", 35.9310, -32.9964, 22, [], None),
                ("local_memory_fallback", 35.9310, -42.9964, 0, [], previously_visited)):
            with self.subTest(source=source):
                def exposure(unit, tile, *_):
                    """Hold the reported start risk and supply the endpoint risk for this route."""
                    return 8.1109 if tile == unit.TileLocation else destination_risk

                position = compile_fragment("PositionScore",
                    "UnitState,Tile,GoalTile,bCombatGoal,VisibleEnemies,MeleeThreatReaches,ThreatWeights,MeasuredRisk=-1",
                    function_body(MISSION.read_text(encoding="utf-8-sig"), "PositionScore"),
                    dict(ExposureRisk=exposure, TileDistance=lambda a, b: abs(a - b) / 96,
                         SquadPositionScore=lambda _, tile: current_support if tile == path[0] else 0))
                gain = position(soldier, path[-1], goal, False, [], [], []) - position(
                    soldier, path[0], goal, False, [], [], []) - (len(path) - 1) * 0.25
                remaining, records, queries, evidence, diagnostic = [1024, 42, 512], [], [], [], []
                found, selected, score, routine, ticket = self.choose_route(
                    soldier, prefix, [path], remaining, records, local_gain=gain, goal=goal,
                    prefix_risk_reader=exposure, local_risk=destination_risk, current_cohesion=current_support,
                    cover_risk=cover_risk, single=False, prioritize=prioritize, evidence=evidence, tempo=tempo,
                    path_checks=queries, diagnostic=diagnostic)
                self.assertEqual([] if source == "prefix" else [path[-1]], queries)
                self.assertEqual((1, 0, 56, "clear_current_snapshot_only", path[-1], 7, 0, 42), records[0])
                self.assertEqual(1, len(records))
                if source == "local":
                    self.assertIn("prefix_outcome=exposure_rejected", diagnostic[0])
                proposal = NS(unit=soldier, found=found, path=selected, score=score, routine=routine,
                              ticket=ticket, evidence=evidence[0], deferred_evidence=evidence[1])
                dispatch = []
                winner = self.controller_selection([proposal], initial=overwatch_score,
                                                   dispatch=dispatch, remaining=remaining)
                self.assertEqual((soldier, path), winner[:2])
                self.assertAlmostEqual(26.4263, winner[2], places=4)
                self.assertEqual(1, len(dispatch))
                self.assertEqual("route_contact_assessment", dispatch[0][0])
                original, label = dispatch[0][1].split(" route_source=", 1)
                self.assertTrue(label.startswith(source + " "))
                base_evidence.append(original + label[len(source):])
        self.assertEqual([base_evidence[0]] * 4, base_evidence)

    def test_early_contact_rank_boundary_is_explicit(self):
        """Unknown preflight and observed Caution differ at the exact rank boundary."""
        unit=self.fixture.soldier()
        long=[0,1000]+[2000+i*100 for i in range(11)]
        short=[0,-100,-200,-300,-400,-500,-600]
        old,new=[],[]
        prior=self.choose_route(unit,long,[short],[64,128,512],old,
                                preserve=True,local_gain=4.5,cohesion_gain=8)
        current=self.choose_route(unit,long,[short],[64,128,512],new,
                                  local_gain=4.5,cohesion_gain=8)
        self.assertEqual((1,1),old[0][1:3])
        self.assertEqual((-600,24.5,1),(prior[1][-1],prior[2],prior[4]))
        self.assertEqual((-1,0,"detector_pair_budget"),new[0][1:4])
        self.assertEqual((0,48),new[1][1:3])
        self.assertEqual((long[-1],25,0),(current[1][-1],current[2],current[4]))

    def test_default_budget_tail_can_select_short_route(self):
        """32 detectors and 3 x 10 steps leave 64 pairs for the final alternative."""
        for i in range(9,33):
            self.fixture.detectors[i]=self.fixture.detectors[8]
            self.fixture.refs.append(NS(ObjectID=i))
        remaining,records=[1024,128,512],[]
        for n in range(1,4):
            self.choose_route(self.fixture.soldier(n),[0]+[-100*i for i in range(1,11)],[],remaining,records)
        self.assertEqual(64,remaining[0])
        found,path,score,routine,ticket=self.choose_route(self.fixture.soldier(4),
            [0]+[-100*i for i in range(1,9)],[[0,-100,-200]],remaining,records)
        self.assertEqual((True,-200,32,1),(found,path[-1],score,ticket))
        self.assertEqual(0,remaining[0])
        self.assertEqual([320,320,320,0,64],[r[2] for r in records])

    def test_early_contact_not_certified_by_skipped_preflight(self):
        """An uninspected long route cannot earn a Clear ticket."""
        unit=self.fixture.soldier()
        route=UCArray([0,1000]+[2000+i*100 for i in range(11)])
        legacy=self.assess(unit,route,self.fixture.refs,UCArray(),True,"snapshot",0,64,128,512,"",False)
        self.assertEqual(1,legacy[0])
        records=[]
        found,path,score,routine,ticket=self.choose_route(unit,route,[],[64,128,512],records)
        self.assertEqual((True,route[-1],17,0),(found,path[-1],score,ticket))
        self.assertEqual((-1,0,"detector_pair_budget"),records[0][1:4])

    def budget_flow(self, choose, patrol, ordinary_pairs, routine_pairs, tiles, los,
                    later_units=0, visible=False, search=False, fair=True):
        """Execute controller allowance routing and reconcile actual out parameters."""
        make=function_body(CONTROLLER.read_text(encoding="utf-8-sig"),"MakeDecision")
        start=make.index("if (bPatrolActive)\n                RoutineContactAllowance")
        end=make.index("RemainingRoutineContactChecks = RoutineContactAllowance;",start)+len("RemainingRoutineContactChecks = RoutineContactAllowance;")
        budget_flow=make[start:end]
        call_start=budget_flow.index("bCandidateMove = ")
        call_end=budget_flow.index(";",call_start)+1
        self.assertIn("RoutineContactAllowance, RoutineTileAllowance, RemainingContactLOS",budget_flow[call_start:call_end])
        self.assertIn("CandidateContactEvidence, DeferredContactEvidence, RoutineBlockedEndpoints,",budget_flow[call_start:call_end])
        self.assertIn("UnitPreparationRank, UnitPreparationStage, UnitPreparationScore,",budget_flow[call_start:call_end])
        self.assertIn("UnitBudgetPreparationPath, UnitBudgetPreparationScore, UnitBudgetPreparationGoal, "
                      "ExplosionSnapshot, BudgetPreparationObservation,", " ".join(budget_flow[call_start:call_end].split()))
        budget_flow=budget_flow[:call_start]+(
            "RoutineContactAllowance,RoutineTileAllowance,RemainingContactLOS = "
            "Choose(RoutineContactAllowance,RoutineTileAllowance,RemainingContactLOS,bPatrolActive);"
            "bCandidateMove = false; FailedSweepGoal = UCArray(); SweepOptions = UCArray();"
        )+budget_flow[call_end:]
        budget_flow=('SquadPreparationRank = 0; SquadPreparationUnitID = 0;'
                     'SquadPreparationStage = ""; SquadPreparationScore = 0; BudgetPreparationUnit = none;'+budget_flow)
        budget_flow+="return (RemainingContactDetectors,RemainingRoutineContactChecks,RemainingContactTiles,RemainingContactLOS);"
        share=self.share if fair else lambda available,_:available
        run=compile_fragment("Budget",
            "bPatrolActive,RemainingContactDetectors,RemainingRoutineContactChecks,RemainingContactTiles,RemainingContactLOS,RoutineUnitsRemaining,bVisibleThreats,bContactSearch",
            budget_flow,dict(Max=max,ContactTileReserve=self.reserve(tiles) if fair else 0,PullView=None,Choose=choose,Contact=NS(RoutineContactTileShare=share),
                             RoutineBlockedEndpoints=UCArray(),UnitState=NS(ObjectID=1),
                             CollectRoutineBlockedEndpoints=lambda *_:None,
                             bPreContactPoisonPrepared=False,bCombatThreats=False,
                             UnitPreparationRank=0,UnitPreparationStage="",UnitPreparationScore=0,
                             BudgetPreparationUnit=None,UnitBudgetPreparationPath=UCArray()))
        return run(patrol,ordinary_pairs,routine_pairs,tiles,los,later_units,visible,search)

    def test_final_comparison_reserve(self):
        """Consume the entire initial allocation and keep a bounded late comparison."""
        def exhaust(pairs, tiles, los, preserve):
            """Spend only the tiles granted to the ordinary scan."""
            return pairs, 0, los
        for tiles, reserve in ((2, 0), (32, 0), (35, 3), (128, 8)):
            with self.subTest(tiles=tiles):
                result = self.budget_flow(exhaust, False, 64, 1024, tiles, 64, later_units=0)
                self.assertEqual(reserve, result[2])
                self.assertEqual(0, self.budget_flow(exhaust, True, 64, 1024, tiles, 64, later_units=0)[2])

    def test_active_patrol_preserves_original_los_work(self):
        """Execute controller budget routing, real assessor, lanes and variant score."""
        make=function_body(CONTROLLER.read_text(encoding="utf-8-sig"),"MakeDecision")
        self.fixture.unknown_los=True
        self.fixture.detectors[1].TileLocation=0
        unit=self.fixture.soldier()
        route=UCArray([0]+[100]*12)
        def choose(pairs,tiles,los,preserve):
            """Run actual prefix/local flow on controlled native geometry."""
            remaining=[pairs,tiles,los]
            self.choose_route(unit,route,[],remaining,[],preserve)
            return tuple(remaining)
        active=self.budget_flow(choose,True,64,1024,128,11,later_units=3)
        inactive=self.budget_flow(choose,False,64,1024,128,11,later_units=3)
        self.assertEqual((0,1024,119,3),active)
        self.assertEqual(0,inactive[-1])
        # Variant geometry uses three native LOS samples; adapt vector fields only.
        lanes_body=function_body(PATROL.read_text(encoding="utf-8-sig"),"CountVariantLanes")
        lanes_body=lanes_body.replace("Variant = Target;","Variant = CopyTile(Target);")
        lanes_body=lanes_body.replace("for (Index = 0; Index < 3; ++Index)","for Index in range(3)")
        lanes_body="Lanes = 0; Visibility = MakeVisibility();"+lanes_body
        lanes_body=re.sub(r"return (0|Lanes);",r"return (\1,RemainingLOS);",lanes_body)
        def see(_,__,visibility):
            """All three controlled directional lanes are visible."""
            visibility.DefaultTargetDist=1
            return True
        lanes=compile_fragment("Lanes","Soldier,Position,Target,RemainingLOS",lanes_body,
            dict(XWORLD=NS(IsTileOutOfRange=lambda _:False,CanSeeTileToTile=see),
                 Square=lambda x:x*x,METERSTOUNITS=lambda x:x,MakeVisibility=NS,
                 CopyTile=lambda t:NS(X=t.X,Y=t.Y)))
        shooter=NS(GetVisibilityRadius=lambda:300)
        good=lanes(shooter,NS(X=0,Y=0),NS(X=1,Y=1),active[-1])
        exhausted=lanes(shooter,NS(X=0,Y=0),NS(X=1,Y=1),inactive[-1])
        self.assertEqual((3,0),good)
        self.assertEqual((0,0),exhausted)
        score=load_uc_function(PATROL,"VariantPositionScore")
        self.assertEqual(58,score(4,good[0],False,0,0,-1,8))
        self.assertEqual(62,score(4,good[0],True,0,0,-1,8))
        self.assertEqual(-10000,score(4,exhausted[0],True,0,0,-1,8))

    def test_scope_and_shared_budget_are_wired_to_real_controller(self):
        """Keep nonroutine consumers, snapshot caps and LOS/tile limits unchanged."""
        make = decision_flow(CONTROLLER.read_text(encoding="utf-8-sig"))
        self.assertEqual(2,make.count("RemainingRoutineContactChecks = "))
        self.assertIn("RoutineContactAllowance, RoutineTileAllowance, RemainingContactLOS",make)
        self.assertIn("RemainingContactDetectors = RoutineContactAllowance",make)
        self.assertIn("RemainingContactDetectors, RemainingContactTiles, RemainingContactLOS",make)
        self.assertEqual(2,self.choose.count("RemainingContactLOS, ContactReason, !bPreservePatrolContactBudget, RevealedContactSlot)"))
        self.assertIn("bInspectContact = !bCoverUrgent && !Goal.bImmediateThreats",self.choose)
        self.assertIn("bSecondBlue && ContactStatus != 0",self.choose)
        self.assertIn("if (!bSecondBlue && Path.Length < 2 && RiskyRoute.Length > 1)",self.choose)


if __name__ == "__main__":
    unittest.main()
