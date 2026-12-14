"""#400. Execute the current squad route handoff and a single protected ally's exit."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

import test_area_exit_v93 as v93
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment


def offer_route(case, value, **flags):
    """Run the actual retention block for the mover, with no second path search."""
    decision = v93.aid.DECISION
    start = decision.index("if (AidTiming != none && bCandidateMove")
    end = decision.index("if (UnitOverwatchPosition.UnitID > 0", start)
    body = decision[start:end]
    env = dict(AidTiming=case.routes, AreaExits=case.review, UnitState=case.ally,
               bCandidateMove=True, MissionMovePlanner="mission", iCandidateRoutine=0,
               iCandidateEmergencyRoute=0, bPenalizedMissionMove=False, bPatrolActive=False,
               CandidateContactEvidence="combat", CanUseMove=case.review.CanUseMove,
               CandidatePath=UCArray([300, 100]), Score=value)
    env.update(flags)
    compile_fragment("OfferRoute", "", body, env)()


def post_heal():
    """Start with one remaining move point and native offers after the heal has resolved."""
    case = v93.ExitChoice()
    case.setUp()
    case.routes.Routes.clear()
    case.ally.ActionPoints = UCArray(["standard"])
    case.ally.NumActionPoints = lambda: case.ally.ActionPoints.count("standard")
    return case


class LowValueExit(unittest.TestCase):
    """Vary the already priced movement loss, never the positions, AP or the observed area."""

    def test_move_before_or_after_blocked_center(self):
        """A low standalone score may still beat 12 with a projected area value of 38."""
        for mover_first in (True, False):
            for value in (3, 2, -4):
                with self.subTest(mover_first=mover_first, value=value):
                    case = post_heal()
                    if mover_first:
                        offer_route(case, value)
                    case.rejected()
                    if not mover_first:
                        offer_route(case, value)
                    result = v93.squad_choice(case.review, case.ally, 12)
                    self.assertEqual(value > 2, bool(case.routes.Routes))
                    self.assertEqual((True, "area_exit", case.ally, value, [300, 100]), result,
                                     case.route_fixture.records[-1])
                    self.assertEqual(["standard"], case.ally.ActionPoints)
                    self.assertEqual(300, case.ally.TileLocation)
                    key, detail = case.route_fixture.records[-1]
                    self.assertEqual("area_exit_review", key)
                    for token in ("comparison=qualified", "move_value=" + str(value), "winner_before=12",
                                  "last_point_route=" + str(value <= 2), "sequence_value=" + str(value + 19)):
                        self.assertIn(token, detail)

    def test_strict_gain_and_signed_loss(self):
        """A tie, a stronger order or a nonconstructive pair must stay put."""
        for loss, winning in ((-4, 15), (-4, 16), (-16, 50), (-17, 1)):
            with self.subTest(loss=loss, winning=winning):
                case = post_heal()
                offer_route(case, loss)
                case.rejected()
                self.assertEqual((False, "ordinary", case.source, winning, []),
                                 v93.squad_choice(case.review, case.source, winning))
                detail = case.route_fixture.records[-1][1]
                self.assertIn("comparison=insufficient_gain", detail)
                self.assertIn("sequence_value=" + str(loss + 19), detail)
                self.assertFalse(case.routes.Routes)

    def test_route_veto_precedes_comparison(self):
        """Missing, non-combat, rejected or overlong routes are not manufactured by the review."""
        for reason, flags in (("no_candidate", dict(bCandidateMove=False)),
                              ("not_ordinary", dict(iCandidateEmergencyRoute=1)),
                              ("not_ordinary", dict(MissionMovePlanner="alternate")),
                              ("hazard_or_patrol", dict(bPenalizedMissionMove=True)),
                              ("controller_rejected", dict(CanUseMove=lambda *_:False)),
                              ("invalid_path", dict(CandidatePath=UCArray([300] * 32 + [100]))),
                              ("invalid_path", dict(CandidatePath=UCArray([301, 100])))):
            with self.subTest(reason=reason):
                case = post_heal()
                offer_route(case, -1, **flags)
                case.rejected()
                self.assertFalse(v93.squad_choice(case.review, case.source, 12)[0])
                detail = case.route_fixture.records[-1][1]
                self.assertIn("comparison=" + reason, detail)
                self.assertNotIn("sequence_value=", detail)

    def test_last_standard_point_and_origin_must_still_match(self):
        """No extra, reserved or spent AP. Recheck before reading the offered move."""
        for field in ("extra", "special", "spent", "origin", "cost", "none"):
            with self.subTest(field=field):
                case = post_heal()
                case.rejected()
                if field == "extra":
                    case.ally.ActionPoints.append("standard")
                if field == "special":
                    case.ally.ActionPoints[0] = "special"
                if field != "none":
                    offer_route(case, 2)
                if field == "spent":
                    case.ally.ActionPoints.clear()
                if field == "origin":
                    case.ally.TileLocation = 301
                if field == "cost":
                    case.motion.cache.GetPathCostToTile = lambda _: 20
                reason = dict(extra="not_last_point", special="not_last_point", spent="stale_last_point",
                              origin="stale_last_point", cost="not_blue", none="no_route")[field]
                self.assertFalse(v93.squad_choice(case.review, case.source, 12)[0])
                self.assertIn("comparison=" + reason, case.route_fixture.records[-1][1])

    def test_no_center_still_explains_why(self):
        """Never count a protected body or unavailable actor as a movable ally."""
        for field in ("dead", "unconscious", "out_of_ap", "objective"):
            with self.subTest(field=field):
                case = post_heal()
                if field == "dead":
                    case.ally.IsDead = lambda:True
                    case.ally.IsAlive = lambda:False
                if field == "unconscious":
                    case.ally.IsIncapacitated = lambda:True
                if field == "out_of_ap":
                    case.motion.ap = 0
                if field == "objective":
                    case.fx.objectives.add(2)
                    case.review.Remember(case.source, case.fx.ability, 300, 2, "protected_unit_near_blast")
                self.assertFalse(case.fx.choose()[0])
                self.assertEqual(0, case.review.Count())
                self.assertFalse(v93.squad_choice(case.review, case.source, 12)[0])
                reason = dict(dead="protected_body", objective="protected").get(field, "unavailable_mover")
                self.assertEqual([("area_exit_gate", "centers=0 first_rejection=" + reason)],
                                 case.route_fixture.records)

    def test_initial_gates_are_observable_without_a_candidate(self):
        """Execute the actual initialization before observing a blocked center."""
        decision = v93.aid.DECISION
        start = decision.index("if (bVisibleThreats && DelayedThreatEnemies.Length")
        body = decision[start:decision.index("BestScore = -10000.0;", start)]
        body = body.replace("new(self) class'APX_AidTiming'", "Timing").replace("new(self) class'APX_AreaExit'", "Review")
        for reason, flags in (("urgent_heal", dict(bSquadUrgentHealAvailable=True)),
                              ("civilian_priority", dict(CivilianMargin=3)),
                              ("no_contacts", dict(DelayedThreatEnemies=UCArray())),
                              ("stale_frame", dict(IsCurrentAidDecision=lambda _:False))):
            with self.subTest(reason=reason):
                case = post_heal()
                env = dict(vars(case.review), bVisibleThreats=True, UseExplosiveGrenades=True, Timing=case.routes,
                           Review=case.review, FocusHistoryIndex=2, bSquadUrgentHealAvailable=False, CivilianMargin=-1)
                env.update(flags)
                fn = compile_fragment("Init", "", "AidTiming=none;" + body + "return AidTiming;", env)
                self.assertIsNone(fn())
                self.assertFalse(case.fx.choose()[0])
                self.assertFalse(v93.squad_choice(case.review, case.source, 12, AidTiming=None)[0])
                self.assertEqual([("area_exit_gate", "centers=0 gate=" + reason)], case.route_fixture.records)

    def test_pending_decision_changes_do_not_borrow_safety(self):
        """Interruption or an urgent objective outranks a possible follow-up."""
        for reason in ("world_changed", "stale_frame", "squad_priority", "move_recheck", "delayed"):
            with self.subTest(reason=reason):
                case = post_heal()
                review = case.review
                offer_route(case, -1)
                case.rejected()
                if reason == "world_changed":
                    review.XWORLD.NumRebuilds += 1
                if reason == "stale_frame":
                    review.IsCurrentAidDecision = lambda _:False
                if reason == "move_recheck":
                    review.CanUseMove.side_effect = [True, False]
                if reason == "delayed":
                    review.DetonationDecisionHistory = 2
                self.assertFalse(v93.squad_choice(review, case.source, 12, bAnyReadyObjective=reason=="squad_priority")[0])
                self.assertEqual(("area_exit_gate", "centers=1 gate=" + reason), case.route_fixture.records[-1])

    def test_full_path_and_final_exposure(self):
        """Check the very path retained even if the caller later reuses its array."""
        for field in ("risk", "endpoint", "unsafe", "clear"):
            with self.subTest(field=field):
                case = post_heal()
                path = UCArray([300, 201, 100])
                offer_route(case, -4, CandidatePath=path)
                path.clear()
                case.rejected()
                check = case.review.APX_MissionPlanner.CheckTimedObjectPath
                check.return_value = field != "unsafe"
                case.review.TransitRisk = int(field == "risk")
                case.risks[100] = 28 if field == "endpoint" else 6
                self.assertEqual(field == "clear", v93.squad_choice(case.review, case.source, 12)[0])
                self.assertEqual([300, 201, 100], check.call_args.args[1])
                outcome = dict(endpoint="no_safety_gain", clear="qualified").get(field, "path_unsafe")
                self.assertIn("comparison=" + outcome, case.route_fixture.records[-1][1])


def damaging(case):
    """Use a supported damaging offer instead of the zero-damage disorientation effect."""
    case.fx.item.DataName = "FragGrenade"
    case.fx.item.ThrownGrenadeEffects = UCArray([case.fx.visual])
    case.fx.visual.GetDamagePreview.side_effect = lambda *_:(v93.area.damage(4), v93.area.damage(4), 1)


def drop(tile):
    """Represent an uncollected ground drop independently of native damage targets."""
    return NS(TileLocation=tile, HasLoot=lambda:True, bRemoved=False)


class ExitCollateral(unittest.TestCase):
    """Check collateral during the comparison, a new scan and final preparation."""

    def test_loot_blocks_damaging_review(self):
        """Protect native targets, omitted loot holders, interactive objects and ground drops."""
        for field in ("native", "omitted", "interactive", "ground", "edge", "tile", "unknown", "overflow"):
            with self.subTest(field=field):
                case = post_heal()
                damaging(case)
                offer_route(case, -1)
                case.rejected()
                if field in ("native", "omitted"):
                    case.fx.fx.enemy.HasLoot = lambda:True
                    if field == "omitted":
                        case.fx.raw.remove(case.fx.fx.enemy)
                if field == "interactive":
                    case.fx.interactives.append(NS(IsEnabled=False, bRemoved=False, bRemovedFromPlay=False,
                                                    bBroken=False, HasLoot=lambda:True, TileLocation=302))
                if field in ("ground", "edge", "tile", "unknown"):
                    case.fx.env["Drops"].append(drop(dict(ground=300, edge=400, tile=420, unknown=-1)[field]))
                if field == "tile":
                    radius = case.fx.template.AbilityMultiTargetStyle
                    radius.GetValidTilesForLocation = lambda ability, impact, out:out.extend([300, 420])
                if field == "overflow":
                    case.fx.env["Drops"].extend(drop(500) for _ in range(33))
                self.assertFalse(v93.squad_choice(case.review, case.source, 5)[0])
                self.assertFalse(case.review.bSoleConflict)
                reason = "loot_unknown" if field in ("unknown", "overflow") else "loot_at_risk"
                self.assertIn("comparison=" + reason, case.route_fixture.records[-1][1])
                self.assertIn(("blast", reason), case.fx.rejections)

    def test_safe_area_recomputed_and_preparation_can_still_fail(self):
        """A low-valued move cannot create a later order. Check newly endangered loot and stale targets."""
        case = post_heal()
        damaging(case)
        offer_route(case, -1)
        case.rejected()
        far = drop(401)
        removed = drop(300)
        removed.bRemoved = True
        empty = drop(300)
        empty.HasLoot = lambda:False
        case.fx.env["Drops"].extend([far, removed, empty])
        self.assertEqual((True, "area_exit", case.ally, -1, [300, 100]),
                         v93.squad_choice(case.review, case.source, 5))
        self.assertFalse(case.fx.choose()[0])
        case.ally.TileLocation = 100
        case.fx.raw.remove(case.ally)
        case.review = case.new_review()
        self.assertEqual(0, case.review.Count())
        plan = case.fx.choose()
        self.assertTrue(plan[0])
        self.assertTrue(case.fx.prepare(plan))
        far.TileLocation = 350
        self.assertFalse(case.fx.prepare(plan))
        self.assertFalse(case.fx.choose()[0])
        far.TileLocation = 401
        case.fx.filtered.clear()
        self.assertFalse(case.fx.prepare(plan))
        self.assertFalse(case.fx.choose()[0])

    def test_nondamaging_utility_still_protects_units(self):
        """The verified utility contract does not destroy loot. A second protected actor still vetoes."""
        case = post_heal()
        case.fx.env["Drops"].append(drop(300))
        offer_route(case, -1)
        case.rejected()
        self.assertTrue(v93.squad_choice(case.review, case.source, 12)[0])
        case.source.TileLocation = 305
        self.assertFalse(v93.squad_choice(case.review, case.source, 12)[0])
        self.assertIn("comparison=protected_unit_near_blast", case.route_fixture.records[-1][1])
        case.source.TileLocation = 0
        case.fx.objectives.add(11)
        self.assertFalse(v93.squad_choice(case.review, case.source, 12)[0])

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
    def test_sdk_points_status_and_loot(self):
        """Check SDK contracts for movement, incapacitation and loot before collection."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        unit = (root / "XComGameState_Unit.uc").read_text(encoding="latin1")
        for method in ("IsDead", "IsAlive", "IsIncapacitated", "IsAbleToAct"):
            self.assertIn("native function bool " + method + "(", unit)
        self.assertIn("NumActionPoints(optional name Type=class'X2CharacterTemplateManager'.default.StandardActionPoint)", unit)
        moving = unit.split("event int NumActionPointsForMoving()", 1)[1].split("function int NumActionPoints(", 1)[0]
        self.assertIn("GetStandardMoveAbilityActionTypes()", moving)
        self.assertIn("Count += NumActionPoints(MoveTypes[i])", moving)
        self.assertIn("return HasUnexplodedLoot();", unit)
        self.assertIn("return HasLoot() && IsDead() && !IsBeingCarried();", unit)
        for obj, token in (("LootDrop", "LootableItemRefs.Length > 0"),
                           ("InteractiveObject", "PendingLoot.LootToBeCreated.Length > 0")):
            source = (root / ("XComGameState_" + obj + ".uc")).read_text(encoding="latin1")
            self.assertIn(token, source.split("event bool HasLoot()", 1)[1].split("event bool HasAvailableLoot()", 1)[0])
