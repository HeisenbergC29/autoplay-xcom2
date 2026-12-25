"""#368. A blocked area can justify reviewing a move, never approving a throw."""
from pathlib import Path
import os
import re
from types import FunctionType, SimpleNamespace as NS
from unittest.mock import Mock
import unittest

import test_aid_timing as aid
import test_flashbang_utility as area
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body

EXIT = (CLASSES / "APX_AreaExit.uc").read_text(encoding="utf-8-sig")
SQUAD = (CLASSES / "APX_SquadPlanner.uc").read_text(encoding="utf-8-sig")
FIELDS = ("Entries,Current,Source,Mover,Path,BlastTiles,bSoleConflict,SafeRadius,"
          "MoveScore,AreaScore,OriginRisk,EndRisk,Outcome,ExitRoutes,CapturedWorld,CapturedRebuilds,"
          "FirstVeto,bObserved,Gate,Incumbent,bCompared,bLastPointRoute")
CONTROLS = ("AreaDeferralGate", "QualifyAreaExit", "ApplyAreaExit")


def adapt(name, body):
    """Bridge UC value types, one-dimensional tile geometry and scalar out parameters."""
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
    if name == "Remember":
        body = body.replace("Entry.SourceID = Soldier.ObjectID;", "Entry=NS(); Entry.SourceID = Soldier.ObjectID;")
    if name == "NoteRoute":
        body = "Route=NS(Tiles=UCArray(),Value=0);" + body.replace("Route.Tiles = CandidatePath;", "Route.Tiles=UCArray(CandidatePath);")
    if name == "LoadLastPoint":
        body = body.replace("Path = ExitRoutes[Slot].Tiles;", "Path=UCArray(ExitRoutes[Slot].Tiles);")
    if name == "Load":
        body = "Cache=NS();" + body.replace(
            "if (!Routes.ReadRetainedMove(Current.MoverID, Path, MoveScore) && !LoadLastPoint())",
            "Found, Path, MoveScore=Routes.ReadRetainedMove(Current.MoverID, Path, MoveScore); if (!Found && !LoadLastPoint())")
        body = body.replace("Action = Candidate;", "Action.__dict__.update(vars(Candidate));")
    if name == "ClearsFootprint":
        body = body.replace("Delta.Z = 0.0;", "")
    if name == "ReadValue":
        body = "Target=MakeTarget();" + body.replace(
            "if (!Planner.GetSupportedGrenade(Source, Action, Ability, Grenade, Radius)",
            "Found, Ability, Grenade, Radius=Planner.GetSupportedGrenade(Source, Action); if (!Found")
    if name == "SaferRoute":
        body = "ExtraRisk=TransitRisk;" + body
    if name == "ApplyAreaExit":
        body = "Action=NS(); SelectedUnit=none; BestValue=0;" + body
        body = body.replace("for (Index = 0; Index < Review.Count(); ++Index)", "for Index in range(Review.Count())")
        body = body.replace("SelectedPath = Review.Path;", "SelectedPath=UCArray(Review.Path);")
        body = aid.expose(body, "BestUnit,BestScore,BestPath")
    return "global " + FIELDS + ";" + body


def bind_review(review):
    """Bind the entire exit reader and all controller methods to the same decision."""
    env = vars(review)
    for source in (EXIT, aid.CONTROLLER):
        for name, params in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)\s*\{", source, re.S):
            if source is aid.CONTROLLER and name not in CONTROLS:
                continue
            args = ",".join(part.split()[-1] for part in params.split(",") if part.strip())
            fn = compile_fragment(name, args, adapt(name, function_body(source, name)), env)
            env[name] = FunctionType(fn.__code__, env)
    return review


def squad_choice(review, winner, score, **overrides):
    """Execute the actual MakeDecision substitution block with an existing squad winner."""
    start = aid.DECISION.index("if (AreaExits != none && AreaExits.Count()")
    body = aid.DECISION[start:aid.DECISION.index("if (AidTiming != none && bHavePlan", start)]
    body = body.replace("&& ApplyAreaExit(", ") { Replace, BestUnit, BestScore, BestPath = ApplyAreaExit(")
    body = body.replace("BestUnit, BestScore, BestPath))", "BestUnit, BestScore, BestPath); if (Replace)")
    body = body.replace("BestLocations.Length = 0;", "BestLocations.Length = 0; }")
    body += "return (bMove,BestMovePlanner,BestUnit,BestScore,BestPath);"
    env = dict(vars(review), AreaExits=review, AidTiming=review.APX_AidTiming, bHavePlan=True, bArea=False,
               bAnyReadyObjective=False, bPatrolActive=False, PatrolAmbushPlanner=NS(HasActiveStaging=lambda:False),
               bSquadUrgentHealAvailable=False, CivilianMargin=-1, bNativeStrikeOnly=False, FocusHistoryIndex=2,
               BestAction=NS(AbilityObjectRef=aid.ref(76)), BestTargetIndex=0, BestLocations=UCArray(),
               ExplosionSnapshot=NS(), RemainingConcealmentChecks=200, RemainingTempoCoverChecks=200)
    env.update(overrides)
    run = compile_fragment("SquadChoice", "BestUnit,BestScore,BestPath,bMove,BestMovePlanner", body, env)
    return run(winner, score, UCArray(), False, "ordinary")


class AreaExitTests(unittest.TestCase):
    """Use the real collateral checks over controlled native targets and footprints."""

    def setUp(self):
        """Install two visible enemies and one local ally in the proposed area."""
        self.fx = area.FlashbangTests()
        self.fx.setUp()
        self.ally = self.fx.fx.victim
        self.ally.TileLocation = 300
        self.fx.raw.insert(0, self.ally)
        self.review = NS(Mover=self.ally, bSoleConflict=False, BlastTiles=UCArray())
        self.fx.env["LastFootprintGeometry"] = "near_footprint"
        self.check = self.fx.bind("BlastIsSafe", "UnitState,Ability,Radius,Impact,Payload,Review=None")

    def inspect(self):
        """Run the same area veto for the current candidate and the optional review."""
        args = (self.fx.fx.attacker, self.fx.ability, self.fx.template.AbilityMultiTargetStyle, 300, self.fx.item)
        self.assertFalse(self.check(*args))
        self.assertFalse(self.check(*args, self.review))
        return self.review.bSoleConflict

    def test_repeated_identity_is_one_blocker_and_never_opens_the_area(self):
        """An ally in native targets and the independent footprint counts once."""
        self.assertTrue(self.inspect())
        self.fx.objectives.add(self.fx.fx.other.ObjectID)
        self.assertFalse(self.inspect())

    def test_second_protected_body_or_dangerous_scenery_blocks_review(self):
        """Continue beyond the first native veto through the independent safety checks."""
        self.fx.fx.attacker.TileLocation = 301
        self.assertFalse(self.inspect())
        self.fx.fx.attacker.TileLocation = 0
        self.fx.env["XWORLD"].GetActorsOnTile = lambda *_: UCArray(["car"])
        self.fx.env["HasDangerousScenery"] = lambda actor: actor == "car"
        self.check = self.fx.bind("BlastIsSafe", "UnitState,Ability,Radius,Impact,Payload,Review=None")
        self.assertFalse(self.inspect())

    def test_unknown_object_and_stale_identity(self):
        """Neither a missing object nor an absent blocker may reuse the previous verdict."""
        self.assertTrue(self.inspect())
        self.fx.raw.append(None)
        self.assertFalse(self.inspect())
        self.fx.raw.remove(None)
        self.fx.raw.remove(self.ally)
        self.ally.TileLocation = 100
        args = (self.fx.fx.attacker, self.fx.ability, self.fx.template.AbilityMultiTargetStyle, 300, self.fx.item)
        self.assertTrue(self.check(*args))
        self.assertFalse(self.check(*args, self.review))
        self.assertFalse(self.review.bSoleConflict)

    def test_footprint_only_match_and_incomplete_checks(self):
        """An unknown footprint or a truncated search cannot identify a sole conflict."""
        self.fx.raw.remove(self.ally)
        self.assertTrue(self.inspect())
        self.fx.env["LastFootprintGeometry"] = "empty_unit_footprint"
        self.check = self.fx.bind("BlastIsSafe", "UnitState,Ability,Radius,Impact,Payload,Review=None")
        self.assertFalse(self.inspect())
        self.fx.raw.extend([self.fx.fx.enemy] * 63)
        self.assertFalse(self.inspect())
        self.assertEqual([], self.review.BlastTiles)


class ExitChoice(unittest.TestCase):
    """Join the real area scan, route reader, squad choice and fresh area preparation."""

    def setUp(self):
        """Supply one local mover, a competing action and two visible targets."""
        self.fx = area.FlashbangTests()
        self.fx.setUp()
        self.source, self.ally = self.fx.roster[:2]
        self.ally.TileLocation = 300
        self.fx.raw.insert(0, self.ally)
        self.fx.env["LastFootprintGeometry"] = "near_footprint"
        self.fx.bind("BlastIsSafe", "UnitState,Ability,Radius,Impact,Payload,Review=None")
        self.source.NumActionPoints = Mock(return_value=1)
        self.fx.ability.CanActivateAbility = Mock(return_value="AA_Success")
        self.motion = aid.soldier(2, 300, 1)
        self.motion.tiles = [100]
        self.ally.IsDead = lambda:False
        self.ally.IsAbleToAct = self.motion.IsAbleToAct
        self.ally.NumActionPointsForMoving = self.motion.NumActionPointsForMoving
        self.ally.GetVisualizer = self.motion.GetVisualizer
        self.ally.GetVisibilityForLocation = lambda dest, out: out.append(dest)
        self.fx.fx.objects[76] = NS(GetMyTemplateName=lambda: "attack")
        self.route_fixture = aid.AidChoice()
        self.route_fixture.setUp()
        self.routes = self.route_fixture.t
        self.routes.RememberMove(self.ally, UCArray([300, 100]), 20, "combat")
        self.risks = {300: 28, 100: 6}
        self.visible = UCArray(self.fx.fx.visible)
        self.review = self.new_review()

    def cache(self, ref, out):
        """Return the source's native cache only to its owner."""
        out.AvailableActions = self.fx.fx.actions
        return ref.ObjectID == self.source.ObjectID

    def new_review(self):
        """Create a fresh, decision-local instance with controlled native operations."""
        mission = NS(CheckTimedObjectPath=Mock(return_value=True), HasActiveMissionDeadline=Mock(return_value=False),
                     HasBleedingSquadmate=lambda _:False, ShouldEvacuate=lambda _:False,
                     GetVisibleThreats=lambda soldier, out: out.extend(self.visible),
                     ExposureRisk=lambda soldier, tile, threats: self.risks[tile])
        local = compile_fragment("IsLocalSoldier", "UnitState,PlayerID", function_body(SQUAD, "IsLocalSoldier"),
                                 {"eTeam_XCom":"XCom"})
        review = NS(Entries=UCArray(), Path=UCArray(), BlastTiles=UCArray(), NS=NS, UCArray=UCArray,
                    ExitRoutes=UCArray(), Gate="", FirstVeto="", bObserved=False, Incumbent=0,
                    bCompared=False, bLastPointRoute=False, FMax=max,
                    INDEX_NONE=-1, FMin=min, Square=lambda v:v*v, VSizeSq=lambda v:v*v, string=str,
                    XComGameState_Unit=self.fx.env["XComGameState_Unit"], XComGameState_Ability=lambda x:x,
                    XCOMHISTORY=NS(GetGameStateForObjectID=self.fx.fx.objects.get),
                    TACTICALRULES=NS(GetLocalClientPlayerObjectID=lambda:1, GetGameRulesCache_Unit=self.cache),
                    XWORLD=NS(NumRebuilds=1, GetPositionFromTileCoordinates=lambda x:x, IsTileOutOfRange=lambda x:x<0,
                              GetTileCoordinatesFromPosition=lambda x:NS(X=x,Y=0,Z=0)),
                    APX_SquadPlanner=NS(IsLocalSoldier=local), APX_AidTiming=self.routes, APX_MissionPlanner=mission,
                    APX_ExplosiveCoverKnowledge=NS(ReadDecisionExplosionBounds=lambda *_:None,
                                                   IsInReadyExplosionBounds=Mock(return_value=False)),
                    MakeTarget=self.fx.env["MakeTarget"], Helpers=self.fx.env["Helpers"], TransitRisk=0,
                    APX_CombatPlanner=NS(AttackAbilities=UCArray(["attack"]), OverwatchAbilities=UCArray(["watch"]),
                                         HunkerAbilities=UCArray(["hunker"])),
                    APX_ActionEconomy=self.routes.APX_ActionEconomy, MissionRecorder=self.routes.MissionRecorder,
                    HasAmbushStationaryHazard=self.routes.HasAmbushStationaryHazard, DetonationDecisionHistory=-1,
                    IsCurrentAidDecision=self.routes.IsCurrentAidDecision, CanUseAction=Mock(return_value=True),
                    CanUseMove=Mock(return_value=True), CanUseAreaPlan=Mock(return_value=True),
                    AreaPlanner=NS(**self.fx.env), DelayedThreatEnemies=self.visible)
        review.self = review.APX_AreaExit = review
        self.fx.env["ExitReview"] = review
        bind_review(review)
        review.Begin()
        return review

    def rejected(self):
        """A blocked native plan never returns a throw, even when review is possible."""
        self.assertFalse(self.fx.choose()[0])
        self.assertEqual(1, self.review.Count())

    def test_move_then_new_native_scan_and_prepare(self):
        """A forecast yields just the retained move, followed by a fresh native decision."""
        self.rejected()
        self.assertEqual((True, "area_exit", self.ally, 20, [300, 100]), squad_choice(self.review, self.source, 25))
        self.assertEqual(300, self.ally.TileLocation)
        key, detail = self.route_fixture.records[-1]
        self.assertEqual("area_exit_review", key)
        for token in ("source=1 blocker=2", "rejected=protected_unit_in_blast", "impact=300,0,0",
                      "comparison=qualified", "origin_risk=28 end_risk=6", "area_estimate=38"):
            self.assertIn(token, detail)
        self.ally.TileLocation = 100
        self.fx.raw.remove(self.ally)
        self.review = self.new_review()
        plan = self.fx.choose()
        self.assertTrue(plan[0])
        self.assertEqual(0, self.review.Count())
        self.assertTrue(self.fx.prepare(plan))
        self.ally.TileLocation = 305
        self.assertFalse(self.fx.prepare(plan))
        self.assertEqual(0, self.review.Count())

    def test_native_filter_rejection_does_not_inherit_the_last_blocker(self):
        """Only the first landing fails safety, the next fails a different native check."""
        self.fx.aims = [300, 500]
        radius = self.fx.template.AbilityMultiTargetStyle
        radius.GetTargetedStateObjects = lambda ability, impact, out: out.extend(
            self.fx.raw if impact == 300 else self.fx.raw[1:])
        radius.CheckFilteredMultiTargets = lambda *_: "AA_NoTargets"
        self.rejected()
        self.assertEqual(300, self.review.Entries[0].Impact)
        self.assertIn(("targets", "native_target_filter"), self.fx.rejections)
        self.assertFalse(squad_choice(self.review, self.source, 25)[0])

    def test_move_then_changed_roster_or_targets_invalidates_area(self):
        """After execution no previously rejected center is injected into the next order."""
        self.rejected()
        self.assertTrue(squad_choice(self.review, self.ally, 25)[0])
        self.ally.TileLocation = 100
        self.fx.raw.remove(self.ally)
        self.review = self.new_review()
        self.fx.objectives.add(11)
        self.assertFalse(self.fx.choose()[0])
        self.assertEqual(0, self.review.Count())
        self.fx.objectives.clear()
        self.fx.filtered.pop()
        self.assertFalse(self.fx.choose()[0])
        self.assertEqual(0, self.review.Count())
        self.fx.filtered.append(aid.ref(11))
        self.fx.trajectory = False
        self.assertFalse(self.fx.choose()[0])

    def test_frag_with_ally_in_both_lists(self):
        """The damage estimate counts hostile targets only, preserving the original native list."""
        self.fx.item.DataName = "FragGrenade"
        self.fx.item.ThrownGrenadeEffects = UCArray([self.fx.visual])
        self.fx.visual.GetDamagePreview.side_effect = lambda *_:(area.damage(4), area.damage(4), 1)
        self.fx.filtered.append(aid.ref(2))
        self.rejected()
        self.assertTrue(squad_choice(self.review, self.source, 25)[0])
        self.assertEqual([10, 11, 2], [r.ObjectID for r in self.fx.filtered])
        self.assertFalse(self.fx.choose()[0])

    def test_retained_route_and_two_distinct_ap_budgets(self):
        """The native move, available action and actual source cost are independent vetoes."""
        self.rejected()
        r = self.review
        self.assertEqual((False, [], 0), self.routes.ReadRetainedMove(30, UCArray([1]), 8))
        found, path, score = self.routes.ReadRetainedMove(2, UCArray(), 0)
        self.assertEqual((True, [300, 100], 20), (found, path, score))
        path.clear()
        self.assertTrue(r.Load(0, self.routes, NS()))
        self.assertEqual([300, 100], r.Path)
        for obj, attr, value in ((self.motion, "ap", 0), (self.motion, "tiles", []),
                                 (self.motion.cache, "GetPathCostToTile", lambda _: 20),
                                 (self.source, "NumActionPoints", lambda:0),
                                 (self.fx.action, "AvailableCode", "AA_Unavailable"),
                                 (self.fx.action, "bFreeAim", False),
                                 (self.fx.ability, "CanActivateAbility", lambda _:"AA_CannotAfford"),
                                 (self.fx.ability.OwnerStateObject, "ObjectID", 2),
                                 (self.routes, "Routes", UCArray())):
            with self.subTest(field=attr):
                old = getattr(obj, attr)
                setattr(obj, attr, value)
                self.assertEqual((False, "ordinary", self.source, 25, []), squad_choice(r, self.source, 25))
                setattr(obj, attr, old)
        self.assertTrue(squad_choice(r, self.source, 25)[0])

    def test_rejection_identity_visibility_and_work_limit(self):
        """Ignore the caster, hostiles, hidden IDs, objective units and repeated centers."""
        r = self.review
        for blocker in (0, 1, 10, 12345):
            r.Remember(self.source, self.fx.ability, 300, blocker, "protected_unit_in_blast")
        self.fx.objectives.add(2)
        r.Remember(self.source, self.fx.ability, 300, 2, "protected_unit_in_blast")
        self.fx.objectives.clear()
        r.Remember(self.source, self.fx.ability, 300, 2, "dangerous_scenery_on_blast_tile")
        self.assertEqual(0, r.Count())
        for impact in [300, 300, 301, 302, 303, 304, 305, 306]:
            r.Remember(self.source, self.fx.ability, impact, 2, "protected_unit_near_blast")
        self.assertEqual(list(range(300, 306)), [entry.Impact for entry in r.Entries])
        self.assertFalse(r.Load(6, self.routes, NS()))
        self.assertTrue(squad_choice(r, self.source, 25)[0])
        self.assertEqual(["area_exit_review"] * 6 + ["area_exit_gate"], [key for key, _ in self.route_fixture.records])
        self.assertIn("first_rejection=not_reviewable", self.route_fixture.records[-1][1])

    def test_all_projected_tiles_and_strict_margin(self):
        """Check the destination, other occupied tiles and the full horizontal safety margin."""
        self.rejected()
        r = self.review
        self.assertTrue(squad_choice(r, self.source, 25)[0])
        self.assertTrue(r.ContainsTile(r.BlastTiles, 300))
        self.assertTrue(r.ClearsFootprint(199))
        self.assertFalse(r.ClearsFootprint(200))
        r.BlastTiles.append(110)
        for occupied in ([], [120], [100, 110], [100, 200], [100, -1], [100] * 33):
            with self.subTest(occupied=occupied):
                self.ally.GetVisibilityForLocation = lambda dest, out: out.extend(occupied)
                self.assertFalse(r.ClearsFootprint(100))

    def test_no_safer_exit_or_incomplete_route(self):
        """Unknown exposure, an equal destination or even one unsafe step prevents deferral."""
        self.rejected()
        r = self.review
        self.assertTrue(squad_choice(r, self.source, 25)[0])
        for risk in (-1, 28, 29):
            self.risks[100] = risk
            self.assertFalse(squad_choice(r, self.source, 25)[0])
        self.risks[100] = 5
        r.TransitRisk = 0.1
        self.assertFalse(squad_choice(r, self.source, 25)[0])
        r.TransitRisk = 0
        r.APX_ExplosiveCoverKnowledge.IsInReadyExplosionBounds.return_value = True
        self.assertFalse(squad_choice(r, self.source, 25)[0])
        r.APX_ExplosiveCoverKnowledge.IsInReadyExplosionBounds.return_value = False
        r.APX_MissionPlanner.CheckTimedObjectPath.return_value = False
        self.assertFalse(squad_choice(r, self.source, 25)[0])

    def test_priority_and_competing_order(self):
        """Only improve an eligible combat decision without borrowing the next action's whole value."""
        self.rejected()
        r = self.review
        self.assertEqual(39, r.ComparisonValue(20, 38))
        self.assertEqual(50, r.ComparisonValue(20, 200))
        self.assertFalse(r.PreferExit(20, 38, 38))
        self.assertFalse(r.PreferExit(20, 200, 50))
        self.assertTrue(r.PreferExit(20, 200, 49))
        self.assertFalse(squad_choice(r, self.fx.fx.other, 25)[0])
        for flags in (dict(bAnyReadyObjective=True), dict(bPatrolActive=True), dict(bSquadUrgentHealAvailable=True),
                      dict(CivilianMargin=3), dict(bArea=True), dict(bNativeStrikeOnly=True)):
            self.assertFalse(squad_choice(r, self.source, 25, **flags)[0])
        self.route_fixture.ruler = True
        self.assertFalse(squad_choice(r, self.source, 25)[0])
        self.route_fixture.ruler = False
        r.DetonationDecisionHistory = 2
        self.assertFalse(squad_choice(r, self.source, 25)[0])
        r.DetonationDecisionHistory = -1
        r.APX_MissionPlanner.HasActiveMissionDeadline.return_value = True
        self.assertFalse(squad_choice(r, self.source, 25)[0])
        r.APX_MissionPlanner.HasActiveMissionDeadline.return_value = False
        for name, usable in (("aid", False), ("watch", True), ("hunker", True)):
            self.fx.fx.objects[76].GetMyTemplateName = lambda:name
            self.assertEqual(usable, squad_choice(r, self.source, 25)[0])

    def test_changed_world_and_final_move_veto(self):
        """Rebuilds, a new frame or a new movement veto cancel even a qualifying choice."""
        self.rejected()
        r = self.review
        r.CanUseMove.side_effect = [True, False]
        self.assertFalse(squad_choice(r, self.source, 25)[0])
        r.CanUseMove.side_effect = None
        r.IsCurrentAidDecision = Mock(side_effect=[True, False])
        self.assertFalse(squad_choice(r, self.source, 25)[0])
        r.IsCurrentAidDecision = self.routes.IsCurrentAidDecision

        def rebuild(*args):
            """Invalidate the route while reading the native filtering result."""
            r.XWORLD.NumRebuilds += 1
            return "AA_Success"

        self.fx.template.AbilityMultiTargetStyle.CheckFilteredMultiTargets = rebuild
        self.assertFalse(squad_choice(r, self.source, 25)[0])


class ExitContract(unittest.TestCase):
    """Cover native and dispatch boundaries that the fixture cannot execute."""

    def test_one_order_and_separate_evidence(self):
        """Keep the suspected exit decision-local and dispatch only through the stock branch."""
        decision = aid.DECISION
        self.assertIn("local APX_AreaExit AreaExits;", decision)
        self.assertIn("CandidateLocations, CandidateAim, Score, AreaExits, MissionRecorder)", decision)
        self.assertNotRegex(EXIT, r"\.TileLocation\s*=(?!=)|GameStateMoveUnitSingle|ActivateAbility\s*\(.*Target")
        marker = function_body(aid.CONTROLLER, "ApplyAreaExit")
        self.assertIn('QueueRoutineOverwatchMarker("area_exit_review", Review.Describe())', marker)
        move = decision.index('BestMovePlanner = "area_exit";')
        check = decision.index("CompareDetonationExits(", move)
        dispatch = decision.index("PC.GameStateMoveUnitSingle(", check)
        result = decision.index("MissionRecorder.ChosenMove(BestUnit, BestPath, BestScore, bSuccess, BestMovePlanner", dispatch)
        self.assertLess(move, check)
        self.assertLess(check, dispatch)
        self.assertLess(dispatch, result)
        self.assertIn("AreaPlanner.PrepareForActivation(", decision[dispatch:result])

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
    def test_sdk_cost_target_and_projected_tile_contracts(self):
        """Use SDK declarations and filter bodies without claiming execution of native geometry."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        ability = (root / "XComGameState_Ability.uc").read_text(encoding="latin1")
        self.assertIn("m_Template.CanAfford(", function_body(ability, "CanActivateAbility"))
        self.assertIn("CheckMultiTargetConditions(", function_body(ability, "GatherAdditionalAbilityTargetsForLocation"))
        self.assertIn("!GrenadeTemplate.bFriendlyFire",
                      (root / "X2Condition_AbilitySourceWeapon.uc").read_text(encoding="latin1"))
        unit = (root / "XComGameState_Unit.uc").read_text(encoding="latin1")
        self.assertRegex(unit, r"native function GetVisibilityForLocation\(const out TTile \w+, out array<TTile>")
