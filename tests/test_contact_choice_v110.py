"""Exercise #404 at the search and squad boundaries using controlled map observations."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

from opening_readiness_fixture import bind_ordinary
import test_precontact_poison as preparation
import test_wounded_contact_search as search
from test_live_unit_stats import UCArray
from test_ui_gating import CHECKS, function_body
from test_routine_contact_budget_v55 import compile_fragment, MISSION
from uc_math import load_uc_function
from test_wounded_contact_search import tile


class ContactChoice(unittest.TestCase):
    """Compare two legal prefixes while varying just one observation at a time."""

    def setUp(self):
        """Keep two HP on the first mover, with the same risk samples and AP on both paths."""
        self.s = search.ContactSearchTests()
        self.s.setUp()
        self.s.soldier.GetCurrentStat = lambda _:2
        self.s.fx.weapon().Ammo = 3
        self.s.fx.weapon(2).Ammo = 1

    def winner(self, uid, pressure=False):
        """Require one winning route, independent of which actor was scanned first."""
        for order in ((1, 2), (2, 1)):
            with self.subTest(order=order):
                unit, _, path, _, move, found = self.s.select(order, pressure)
                self.assertTrue(move and found)
                self.assertEqual((uid, self.s.paths[uid]), (unit.ObjectID, path))

    def test_second_group_with_no_stationary_help(self):
        """A last round alone should not send the frail actor through the same new contact."""
        for path in self.s.paths.values():
            self.s.contact.rays[path[1]] = (True, 200**2)
        self.winner(2)

    def test_two_hp_can_still_take_the_better_route(self):
        """A hard-coded health veto would discard the actor who avoids the new group."""
        self.s.contact.rays[self.s.paths[2][1]] = (True, 200**2)
        self.winner(1)

    def test_support_is_for_the_same_contact_and_requires_an_action(self):
        """One available partner can cover the wounded approach, until that state changes."""
        for path in self.s.paths.values():
            self.s.contact.rays[path[1]] = (True, 200**2)
        self.s.lanes[2, True, 10] = 1
        self.winner(2)
        self.s.lanes[2, True, 25] = 1
        self.winner(1)
        self.assertIn("contact_id=25 opening_forecast=True response_lane=0 support_id=2",
                      self.s.proposal().evidence)
        self.s.unsafe.add(2)
        self.winner(2)
        self.s.unsafe.clear()
        self.s.fx.set_points(2, "standard")
        self.assertIn("support_id=2", self.s.proposal().evidence)
        self.s.fx.set_points(2)
        self.assertIn("support_id=0", self.s.proposal().evidence)

    def test_action_and_support_geometry_change_the_comparison(self):
        """A qualifying lane changes the winner. Distance, hazard and team remain hard filters."""
        self.winner(1)
        self.s.lanes[2, False, 10] = 1
        self.winner(2)
        self.s.lanes[2, True, 10] = 1
        self.s.partner.TileLocation = tile(13)
        self.assertIn("support_id=2", self.s.proposal().evidence)
        self.s.partner.TileLocation = tile(14)
        self.assertIn("support_id=0", self.s.proposal().evidence)
        self.s.partner.TileLocation = tile(13)
        self.s.ready.add(tile(13))
        self.assertIn("support_id=0", self.s.proposal().evidence)
        self.s.ready.clear()
        self.s.partner.GetAssociatedPlayerID = lambda:99
        self.assertIn("support_id=0", self.s.proposal().evidence)

    def test_ready_landing_and_possible_blast_on_a_transit_tile(self):
        """Cross a pending field, skip its endpoint, price one possible object at most once."""
        self.s.ready.add(tile(5))
        self.assertEqual(tile(4), self.s.proposal().path[-1])
        self.s.ready.add(tile(3))
        crossed = self.s.proposal()
        self.assertEqual(tile(4), crossed.path[-1])
        self.assertIn("ready_stops_skipped=2", crossed.evidence)
        self.s.ready.clear()
        self.s.blocked.update(self.s.paths[1][1:-1])
        self.s.future[tile(3)] = 24
        risk = self.s.proposal()
        self.assertIn("scenery_peak=24 scenery_cost=6", risk.evidence)
        self.s.future[tile(5)] = 24
        self.assertEqual(risk.score, self.s.proposal().score)
        self.assertIn("scenery_cost=3", self.s.proposal(pressure=True).evidence)
        self.winner(2)
        self.s.ready.add(tile(5))
        self.assertFalse(self.s.proposal().found)
        self.s.future.clear()
        self.s.ready.clear()
        self.winner(1)

    def test_bounded_route_and_snapshot_unknown(self):
        """The helper probes no concealed data when disabled and never invents a witness."""
        self.s.contact.full_intel.EnableFullIntel = False
        p = self.s.proposal()
        self.assertIn("contact_id=0", p.evidence)
        self.assertIn("response_lane=-1 support_id=-1", p.evidence)
        self.s.env["Poison"].ContactResponse.assert_not_called()
        self.s.env["Cover"].RiskAtTile.assert_not_called()
        self.s.contact.full_intel.EnableFullIntel = True
        self.assertIn("other_group_step=-1", self.s.proposal(complete=False).evidence)
        self.assertIn("contact_id=0", self.s.proposal(complete=False).evidence)
        self.s.env["Poison"].ContactResponse.assert_not_called()
        info = self.s.env["NewInfo"]()
        remaining = self.s.env["ReadSearchScenery"](self.s.soldier, UCArray(self.s.paths[1]), None, 2, info)
        self.assertEqual((0, [0,0,0,-1,-1]), (remaining, info.Scenery))

    def test_uninspected_path_and_overloaded_support_stay_unknown(self):
        """Uninspected terrain cannot win a free discount or erase an earlier observation."""
        info = self.s.env["NewInfo"]()
        path = UCArray(self.s.paths[1])
        self.s.future[tile(2)] = 16
        self.s.env["ReadSearchScenery"](self.s.soldier,path,None,1,info)
        info.Risk = UCArray(self.s.risks[1])
        info.NewGroupStep, info.bPressure, info.Health, info.bFragile, info.Ammo = 0, False, 2, True, 3
        self.s.blocked.update(path[1:-1])
        found, _, detail, _ = self.s.env["RankContactSearch"](
            self.s.soldier, self.s.soldier.GetVisualizer(), tile(9), info, path, 0, "", 12)
        self.assertTrue(found)
        self.assertIn("scenery_peak=16 scenery_cost=10.5 scenery_limited=True", detail)
        self.s.roster[:] = [self.s.soldier]*96 + [self.s.partner]
        self.assertIn("support_id=-1", self.s.proposal().evidence)

    def test_changed_world_after_lane_read_discards_evidence(self):
        """A rebuild during the last forecast invalidates the search before it is recorded."""
        def change_world(*args):
            """Model a native map change between reading the lane and returning to the controller."""
            self.s.contact.world.NumRebuilds += 1
            return self.s.response(*args)

        self.s.env["Poison"].ContactResponse.side_effect = change_world
        self.assertFalse(self.s.proposal().found)
        self.s.recorder.Marker.assert_not_called()
        self.s.env["Poison"].ContactResponse.side_effect = self.s.response
        self.assertTrue(self.s.proposal().found)

    def test_first_detector_beyond_stop_is_not_the_contact(self):
        """Retain the remembered contact if the winning prefix ends before the new sighting."""
        self.s.contact.rays[tile(3)] = (True, 200**2)
        p = self.s.proposal()
        self.assertEqual(tile(2), p.path[-1])
        self.assertIn("other_group_step=2", p.evidence)
        self.assertIn("contact_id=10 opening_forecast=False", p.evidence)
        self.assertIn("after_move_ap=1", p.evidence)
        self.assertEqual(["standard","standard"], self.s.soldier.ActionPoints)

    def test_response_cost_and_budget(self):
        """Only charge missing backup on the exposed prefix and never overdraw LOS."""
        cost = self.s.env["ContactReadinessCost"]
        self.assertEqual(0, cost(2,5,1,2,True,False))
        self.assertEqual(0, cost(2,5,1,0,False,False))
        self.assertGreater(cost(2,7,0,0,True,False), cost(2,4,0,0,True,False))
        self.assertEqual(cost(2,5,0,0,True,False), 2 * cost(2,5,-1,-1,True,True))
        review = self.s.env["ReviewContactMover"]
        _, left, trace = review(self.s.soldier, tile(5),25,True,False,[],1,"")
        self.assertEqual(0, left)
        self.assertIn("support_id=-1", trace)
        self.assertEqual(1, self.s.env["Poison"].ContactResponse.call_count)

    def ordinary(self, uid, evidence="status=1 reason=revealed_native_geometry_los opening_slot=2 route_source=Local",
                 epoch=37, urgent=False, deadline=False, checks=96, tiles=12, los=64, gain=100, later=0, approach=None):
        """Execute the ordinary decision gate, including its real opening-slot parser and diagnostics."""
        s = self.s
        s.env.update(InStr=lambda text, key:text.find(key), Len=len, Mid=lambda t,i:t[i:],
                     Left=lambda t,n:t[:n], PatrolAmbushPlanner=NS(HasActiveStaging=lambda:False))
        s.bind("RevealedOpeningSlot","Evidence")
        s.mission.HasActiveMissionDeadline = lambda:deadline
        s.mission.HasBleedingSquadmate = lambda _:False
        s.mission.ShouldEvacuate = lambda _:False
        bind_ordinary(s)
        s.bind("ScoreRoutineContact","Soldier,Path,BaseScore,Contacts,HistoryIndex,ExplosionSnapshot,RemainingLOS,Evidence,RemainingChecks,RemainingTiles,LaterUnits,Approach",(
            (" / SharingUnits"," // SharingUnits"),
            ("Cost = ReviewOpening(","Cost,PairsLeft,RemainingTiles,SightLeft,Detail,Gap = ReviewOpening("),
            ("Evidence = Evidence @ Detail;",'Evidence = Evidence + " " + Detail;'),
            ('"unit=" $ Soldier.ObjectID @ Detail','"unit=" + str(Soldier.ObjectID) + " " + Detail')),
            "RemainingLOS,Evidence,RemainingChecks,RemainingTiles","Detail=''; Gap=0;")
        make = function_body(s.source, "MakeDecision")
        start = make.index("if (bCandidateMove && iCandidateRoutine > 0 && iCandidateEmergencyRoute == 0")
        body = make[start:make.index("if (bCandidateMove && TileMap == none",start)]
        body = body.replace("Score = ScoreRoutineContact(", "Score,RemainingContactLOS,CandidateContactEvidence,RemainingRoutineContactChecks,RoutineTileAllowance = ScoreRoutineContact(")
        body = body.replace("class'APX_ContactApproach'.static.", "ContactApproach.")
        body = body.replace("class'APX_MissionPlanner'.static.HasActiveMissionDeadline()", "false")
        body = body.replace('"unit=" $ UnitState.ObjectID @ "adjusted=" $ Score',
                            '"unit=" + str(UnitState.ObjectID) + " adjusted=" + str(Score)')
        env = dict(s.env, UnitOverwatchPosition=NS(UnitID=0), TileMap=getattr(self, 'fields', None),
                   ContactApproach=NS(OpeningFieldScore=load_uc_function(MISSION.parent / "APX_ContactApproach.uc", "OpeningFieldScore")),
                   Approach=approach, RoutineUnitsRemaining=later, iCandidateRoutine=1, iCandidateEmergencyRoute=0, bCombatThreats=False,
                   bPatrolActive=False, bContactSnapshotComplete=True, CivilianMargin=-1,
                   bSquadUrgentHealAvailable=urgent, bAnyReadyObjective=False, bPreContactPoisonPrepared=False,
                   ContactSnapshotUnits=s.contact.known, FocusHistoryIndex=epoch, ExplosionSnapshot=None)
        gate = compile_fragment("RoutineGate","UnitState,CandidatePath,Score,CandidateContactEvidence,RemainingRoutineContactChecks,RoutineTileAllowance,RemainingContactLOS",
            "bCandidateMove=true; RemainingContactTiles=RoutineTileAllowance;"+body+
            "return (bCandidateMove,Score,CandidateContactEvidence,RemainingRoutineContactChecks,RemainingContactTiles,RemainingContactLOS);", env)
        p = s.proposal(uid)
        p.unit.IsConcealed = lambda:False
        p.routine = 1
        base = load_uc_function(MISSION,"ScoreOrdinaryRouteCandidate")(gain,False)
        p.found, p.score, p.evidence, p.checks, p.tiles, p.los = gate(p.unit, p.path, base, evidence, checks, tiles, los)
        return p

    def test_ordinary_opening_after_expiry(self):
        """Distinguish two saturated scores and preserve a separate, clear first blue."""
        self.s.fx.context.combat = False
        for first, other in ((1,2),(2,1)):
            pair = [self.ordinary(first), self.ordinary(other)]
            self.assertTrue(all("base_score=80" in p.evidence and "contact_id=25" in p.evidence for p in pair))
            self.assertEqual(2, self.s.fx.controller_selection(pair)[0].ObjectID)
            pair = [self.ordinary(uid,"status=0 reason=clear_current_snapshot_only opening_slot=0")
                    if uid == 1 else self.ordinary(uid) for uid in (first,other)]
            self.assertEqual(1, self.s.fx.controller_selection(pair)[0].ObjectID)
        self.assertIn("routine_contact_candidate", [c.args[0] for c in self.s.recorder.Marker.call_args_list])

    def test_ordinary_priorities_slot_and_history(self):
        """Ignore non-opener evidence and leave urgent actions untouched. Discard a stale proposal."""
        self.assertEqual(80, self.ordinary(1, urgent=True).score)
        self.assertEqual(80, self.ordinary(1, deadline=True).score)
        self.assertEqual(80, self.ordinary(1, "status=2 reason=incomplete opening_slot=1").score)
        self.assertEqual(80, self.ordinary(1, "status=1 reason=revealed_native_geometry_los opening_slot=5").score)
        self.assertFalse(self.ordinary(1, epoch=36).found)


class RealResponse(unittest.TestCase):
    """Run the actual primary and geometry reader, separate from the two-soldier route fixture."""

    def test_single_target_action_cost_owner_and_lane(self):
        """A two-point primary can cover from rest, a one-point action can survive a move."""
        f = preparation.PreContactPoisonTests()
        f.setUp()
        unit = f.preparer
        weapon, _, _, action = f.install_primary(unit, cost=2)
        f.weapon_caches[unit.ObjectID][0].AvailableCode = "AA_NoTargets"
        f.env["Intel"].EnableFullIntel = True
        response = f.bind("ContactResponse", "Soldier,Position,ContactID,bStationary,RemainingLOS", (
            ("class'APX_FullIntel'.default.", "Intel."),
            ("local StateObjectReference Focus;", "Focus = MakeStruct();"),
            ("Options = ReadPreparationWeaponOptions(", "Options,RemainingLOS,_,_ = ReadPreparationWeaponOptions("),
            ("RemainingLOS,,, bStationary", "RemainingLOS,'',0,bStationary")))
        destination = f.preparation[-1]
        enemy = f.enemy.ObjectID
        self.assertEqual(0, response(unit,destination,enemy,False,12))
        self.assertEqual(1, response(unit,unit.TileLocation,enemy,True,12))
        self.assertEqual(-1, response(unit,destination,enemy,True,12))
        weapon.iTypicalActionCost = 1
        self.assertEqual(1, response(unit,destination,enemy,False,12))
        f.blocked_weapon_positions.add(destination)
        self.assertEqual(0, response(unit,destination,enemy,False,12))
        unit.ActionPoints[:] = ["standard"]
        self.assertEqual(1, response(unit,unit.TileLocation,enemy,True,12))
        self.assertEqual(-1, response(unit,destination,enemy,False,12))
        action.OwnerStateObject.ObjectID = 999
        self.assertEqual(0, response(unit,unit.TileLocation,enemy,True,12))
        self.assertEqual(-1, response(unit,unit.TileLocation,enemy,True,0))

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
    def test_sdk_contact_evidence(self):
        """Audit the cache epoch, typed AP, visibility and weapon-range interfaces used here."""
        root = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"])) / "XComGame" / "Classes"
        rules = (root / "X2TacticalGameRuleset.uc").read_text(encoding="latin-1")
        self.assertIn("OutCacheData.LastUpdateHistoryIndex = CurrentHistoryIndex",
                      function_body(rules, "GetGameRulesCache_Unit"))
        costs = (root / "X2AbilityCost_ActionPoints.uc").read_text(encoding="latin-1")
        self.assertIn("AllowedTypes.Length - 1", function_body(costs,"ApplyCost"))
        unit = (root / "XComGameState_Unit.uc").read_text(encoding="latin-1")
        for signature in ("GetCurrentStat(", "GetMaxStat(", "NumActionPoints(", "IsAbleToAct("):
            self.assertIn(signature, unit)
        self.assertIn("CanSeeTileToTile(", (root/"XComWorldData.uc").read_text(encoding="latin-1"))
        self.assertIn("GetHitRange(", (root/"X2AbilityTarget_Single.uc").read_text(encoding="latin-1"))
