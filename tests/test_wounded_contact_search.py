"""Execute #340's contact search and squad competition using actual UC fragments.

Only the map, paths, risk samples, and native state are fixtures. The existing
reload fixture executes the current self-action scan, cost and controller gates.
The contact fixture executes roster validation and detection against supplied rays.
"""
from decision_flow import decision_flow
import re
from types import SimpleNamespace as NS
from unittest.mock import Mock
import unittest

import test_reload_reserve_v58 as reloads
from test_live_unit_stats import UCArray, UnitFixture
from test_melee_additional_contact import ContactFixture, Tile
from test_routine_contact_budget_v55 import CONTROLLER, MISSION, RouteCandidateArray, compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function


def tile(x, y=2, z=0):
    """Provide one tile with value equality for native prefix comparisons."""
    return Tile(x, y, z)


class ContactSearchTests(unittest.TestCase):
    """Compare movements and self actions from the same contact-loss snapshot."""

    def setUp(self):
        """Install two local actors and an observed group plus an independent group."""
        self.fx = reloads.ReloadReserveTests()
        self.fx.setUp()
        self.fx.context.combat = True
        self.soldier = self.fx.objects[1]
        self.partner = self.fx.objects[2]
        self.soldier.GetCurrentStat = lambda _:1
        self.fx.weapon(2).Ammo = 4
        self.paths = {1:[tile(x) for x in range(1, 6)], 2:[tile(x, 3) for x in range(1, 6)]}
        self.contacts = UCArray([NS(UnitID=10, LastSeenTile=tile(9))])
        self.contact = ContactFixture(self.soldier, UnitFixture(10, "Other", 9, "Alien"), self.paths[1])
        self.contact.world.NumRebuilds = 0
        self.contact.rays.clear()
        self.contact.target.TileLocation = tile(11)
        self.risks = {1:[10, 10, 10, 10, 10], 2:[10, 10, 10, 10, 10]}
        self.blocked = set()
        self.cover = {}
        self.visits = UCArray()
        self.cache = {}
        self.ap_left = True
        self.legal = True
        self.recorder = NS(Marker=Mock())
        for unit in (self.soldier, self.partner):
            uid = unit.ObjectID
            unit.UnitSize = 1
            unit.TileLocation = self.paths[uid][0]
            unit.IsEnemyUnit = lambda other:other.GetTeam() != "XCom"
            cache = NS(UpdateTileCacheIfNeeded=Mock(), IsTileReachable=lambda t:t not in self.blocked,
                       GetPathCostToTile=lambda t:abs(t.X-1), BuildPathToTile=Mock(side_effect=self.rebuild))
            self.cache[uid] = cache
            unit.GetVisualizer = lambda c=cache:NS(m_kReachableTilesCache=c, GetMobility=lambda:6)
        self.mission = NS(
            TileDistance=lambda a,b:((a.X-b.X)**2+(a.Y-b.Y)**2+(a.Z-b.Z)**2)**0.5,
            NearestSupportDistance=lambda *_:4, HasLegalMove=lambda _:self.legal,
            ActionPointsAfterBlueMove=self.project, ChooseRoutePrefix=Mock(side_effect=self.build),
            AdvanceCoverLevel=lambda _,t,goal:self.cover.get(t,0),
            FilterLiveThreats=Mock(), GetMeleeThreatReaches=Mock(), GetThreatWeights=Mock(),
            ExposureRisk=Mock(side_effect=lambda u,t,*_:self.risks[u.ObjectID][t.X-1]),
            **{name:load_uc_function(MISSION,name) for name in
               ("AdvanceEndpointScore","ApplyConstructiveSoftPenalty","IsSupportedAdvanceDestination")})
        self.source = CONTROLLER.read_text(encoding="utf-8-sig")
        self.env = dict(Contact=self.contact.uc, Mission=self.mission, Combat=NS(**self.fx.helpers),
            FullIntel=self.contact.full_intel, XCOMHISTORY=self.contact.history, XWORLD=self.contact.world,
            INDEX_NONE=-1, FMin=min, FMax=max, FClamp=lambda x,l,h:max(l,min(h,x)), XGUnit=lambda x:x,
            X2WeaponTemplate=lambda x:x, eStat_HP="HP", eInvSlot_PrimaryWeapon="Primary",
            MissionRecorder=self.recorder, RecentContacts=self.contacts, ContactSearchDistance=4,
            VisitedPositions=self.visits, IsPostRevealShotReturn=load_uc_function(CONTROLLER,"IsPostRevealShotReturn"),
            NewInfo=lambda:NS(Risk=UCArray(),ReadyBounds=UCArray(),Scenery=UCArray(),DetectorID=0,RememberedID=0))
        self.bind_contact()
        self.bind_route()
        self.bind_ranking()

    def project(self, soldier, points):
        """Simulate the native blue-move AP projection independently of the current list."""
        if self.ap_left:
            points.extend(soldier.ActionPoints[:-1])
        return True

    def build(self, soldier, visualizer, goal, path):
        """Supply the protected route returned by the existing blue path planner."""
        path.extend(self.paths[soldier.ObjectID])
        return len(path) > 1

    def rebuild(self, destination, path):
        """Supply the cache path only up to the proposed new stop."""
        route = self.paths[destination.Y-1]
        path.extend(route[:route.index(destination)+1])
        return True

    def bind(self, method, params, changes=(), outputs="", prefix=""):
        """Adapt UC syntax, array copying and scalar out parameters without replacing decisions."""
        body = function_body(self.source,method)
        for old,new in changes:
            self.assertIn(old,body)
            body = body.replace(old,new)
        body = body.replace("class'APX_MissionPlanner'.static.","Mission.")
        body = body.replace("class'APX_CombatPlanner'.static.","Combat.")
        body = body.replace("class'APX_FullIntel'.default.","FullIntel.")
        body = body.replace("class'APX_ContactEnvelope'.static.","Contact.")
        body = body.replace("for (Index = 0; Index < RecentContacts.Length; ++Index)",
                            "for Index in range(RecentContacts.Length)")
        body = body.replace("for (Index = 1; Index < Path.Length; ++Index)",
                            "for Index in range(1, Path.Length)")
        body = body.replace("for (Index = 0; Index < Rebuilt.Length; ++Index)",
                            "for Index in range(Rebuilt.Length)")
        if outputs:
            body = re.sub(r"return ([^;]+);",r"return (\1,"+outputs+");",body)
        self.env[method] = compile_fragment(method,params,prefix+body,self.env)

    def bind_contact(self):
        """Bridge the native scenery and response observations and execute the actor comparison."""
        self.ready, self.future, self.unsafe = set(), {}, set()
        self.lanes = {}
        self.roster = [self.soldier, self.partner]
        for actor in self.roster:
            actor.bRemoved = False
        self.env.update(Min=min, Roster=self.roster,
            HasAmbushStationaryHazard=lambda u:u.ObjectID in self.unsafe,
            Squad=NS(IsLocalSoldier=lambda u,p:u.GetAssociatedPlayerID()==p and u.IsAlive()),
            Cover=NS(ReadDecisionExplosionBounds=lambda u,b,s:b.extend(self.ready),
                     IsInReadyExplosionBounds=lambda t,b:t in b,
                     RiskAtTile=Mock(side_effect=lambda u,t,*_:self.future.get(t,0))),
            Poison=NS(ContactResponse=Mock(side_effect=self.response)))
        self.mission.SquadSupportDistance = 8
        self.bind("ReadSearchScenery","Soldier,Path,ExplosionSnapshot,RemainingCover,Info",
            (("Info.Scenery.AddItem(Risk);\n    }","Info.Scenery.AddItem(Risk); } return RemainingCover;"),))
        self.bind("ReadContactSupport","Soldier,Destination,ContactID,ReadyBounds,RemainingLOS",(
            ("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Partner)","foreach Roster(Partner)"),
            ("class'APX_SquadPlanner'.static.","Squad."),
            ("class'APX_MissionPlanner'.default.","Mission."),
            ("Lane = class'APX_PreContactPoison'","Lane,RemainingLOS = class'APX_PreContactPoison'")),
            "RemainingLOS","Checked=0; Scanned=0;")
        self.bind("ContactReadinessCost","Health,Maximum,Response,SupportID,bOpening,bPressure")
        self.bind("ReviewContactMover","Soldier,Destination,ContactID,bOpening,bPressure,ReadyBounds,RemainingLOS,Detail",(
            ("Response = class'APX_PreContactPoison'","Response,Budget = class'APX_PreContactPoison'"),
            ("SupportID = ReadContactSupport(","SupportID,Budget = ReadContactSupport(")),
            "RemainingLOS,Detail")

    def response(self, soldier, position, focus, stationary, budget):
        """Provide a forecast lane to one contact and debit one fixture ray."""
        return self.lanes.get((soldier.ObjectID,stationary,focus),0), budget-1

    def bind_route(self):
        """Run actual contact selection, group filtering and budget accounting."""
        self.bind("CanUseMove","UnitState,Path,bEmergencyRevisit=False,bVerifiedReposition=False,ScanReason=''")
        self.bind("BuildContactSearchPath","UnitState,Visualizer,Path,GoalTile=None",outputs="GoalTile")
        self.bind("CanEndSearchPrefix","Soldier,Visualizer,Path,Step,Support")
        self.bind("NewSearchGroupStep","Soldier,Path,Enemies,HistoryIndex,RemainingChecks,RemainingLOS,DetectorID",(
            ("class'APX_ContactEnvelope'.static.CollectNewMeleeDetectors(",
             "RemainingChecks, RemainingLOS, Unused = Contact.CollectNewMeleeDetectors("),
            ("if (class'APX_ContactEnvelope'.static.HasMeleeContactGeometry(\n                Soldier, Detector, Path[Step], RemainingLOS))",
             "Seen, RemainingLOS = Contact.HasMeleeContactGeometry(Soldier, Detector, Path[Step], RemainingLOS); if (Seen)")),
            "RemainingChecks,RemainingLOS,DetectorID")
        budget = "RemainingChecks,RemainingTiles,RemainingLOS"
        self.bind("ReadContactSearchRisk","Soldier,GoalTile,Path,KnownUnits,bComplete,HistoryIndex,"+budget+",Info",(
            ("Enemies = KnownUnits;","Enemies = UCArray(KnownUnits);"),
            ("local array<float> Reaches, Weights;","local array<float> Reaches; local array<float> Weights;"),
            ("return;","return ("+budget+");"),
            ("Info.NewGroupStep = NewSearchGroupStep(","Info.NewGroupStep,RemainingChecks,RemainingLOS,Info.DetectorID = NewSearchGroupStep("),
            ("RemainingLOS, Info.DetectorID);","RemainingLOS, Info.DetectorID); return ("+budget+");")))

    def bind_ranking(self):
        """Execute all stops, native revalidation and the real search marker."""
        self.bind("SearchExposurePenalty","Origin,Peak,Destination,GroupStep,Step,bFragile,bPressure")
        self.bind("SearchOrderValue","Penalty,Ammo,bFragile,bPressure")
        self.bind("RankContactSearch","Soldier,Visualizer,GoalTile,Info,Path,Score,Evidence,RemainingLOS",(
            ("ReadinessCost = ReviewContactMover(","ReadinessCost,RemainingLOS,Readiness = ReviewContactMover("),
            ("Evidence = \"search_steps=\"", "Detail = \"search_steps=\""),
            ("if (BestStep < Path.Length - 1)", "Evidence = Detail; if (BestStep < Path.Length - 1)")),
            "Score,Evidence,RemainingLOS","BestStep = 0; Options = 0; ReadyStops=0; bSceneryLimited=false; Readiness='';")
        budget = "RemainingChecks,RemainingTiles,RemainingLOS"
        self.bind("ChooseContactSearchMove","UnitState,Path,KnownUnits,bComplete,bPressure,HistoryIndex,"+budget+",ExplosionSnapshot=None,RemainingCover=48",(
            ("ReadSearchScenery(UnitState,", "RemainingCover = ReadSearchScenery(UnitState,"),
            ("local ContactSearchInfo Info;","Info = NewInfo();"),
            ("if (!BuildContactSearchPath(UnitState, Visualizer, Path, GoalTile))",
             "Built, GoalTile = BuildContactSearchPath(UnitState, Visualizer, Path); if (!Built)"),
            ("ReadContactSearchRisk(UnitState,",budget+" = ReadContactSearchRisk(UnitState,"),
            ("if (!RankContactSearch(UnitState, Visualizer, GoalTile, Info, Path, Score, Evidence, RemainingLOS)",
             "Ranked, Score, Evidence, RemainingLOS = RankContactSearch(UnitState, Visualizer, GoalTile, Info, Path, Score, Evidence, RemainingLOS); if (!Ranked"),
            ('MissionRecorder.Marker("contact_search_candidate", "unit=" $ UnitState.ObjectID @ Evidence);',
             'MissionRecorder.Marker("contact_search_candidate", "unit=" + str(UnitState.ObjectID) + " " + Evidence);')),
            "Score,Evidence,"+budget)

    def proposal(self, uid=1, pressure=False, complete=True, budget=(1024,128,512), epoch=37):
        """Run the exact chooser with stale caller outputs and return the controller inputs."""
        path = RouteCandidateArray([tile(99)])
        unit = self.fx.objects[uid]
        result = self.env["ChooseContactSearchMove"](unit,path,self.contact.known,complete,pressure,epoch,*budget)
        return NS(unit=unit,path=path,found=result[0],score=result[1],evidence=result[2],left=result[3:],
                  routine=0,ticket=0,emergency=0,poison_path=UCArray(),poison_score=0,
                  deferred=UCArray(),deferred_score=0,deferred_evidence="")

    def test_shorter_stop_precedes_exposure_spike(self):
        """Retain a safe stop before the new sight line even with cover at the far end."""
        self.risks[1] = [10,11,12,95,85]
        self.cover[tile(5)] = 2
        proposal = self.proposal()
        self.assertTrue(proposal.found)
        self.assertEqual(self.paths[1][:3],proposal.path)
        self.assertIn("risk_peak=12",proposal.evidence)
        self.recorder.Marker.assert_called_once_with("contact_search_candidate","unit=1 "+proposal.evidence)

    def select(self, order=(1,), pressure=False):
        """Forward actual route outputs to native self-action and squad selection fragments."""
        proposals = []
        budget = (1024,128,512)
        for uid in order:
            proposal = self.proposal(uid,pressure,budget=budget)
            proposals.append(proposal)
            budget = proposal.left
        return self.fx.controller_selection(proposals,recent=True)

    def test_partner_competes_regardless_of_iteration_order(self):
        """The lower-risk partner wins even with a legal reload for the injured soldier."""
        self.risks[1] = [10,70,80,85,90]
        for order in ((1,2),(2,1)):
            for pressure in (True,False):
                unit, _, path, score, move, found = self.select(order,pressure)
                self.assertTrue(found and move)
                self.assertEqual((self.partner,self.paths[2]),(unit,path))
                self.assertGreater(score,12)
        self.blocked.update(self.paths[2][1:])
        self.assertEqual(120,self.select((2,1))[1].AbilityObjectRef.ObjectID)

    def test_pressure_changes_a_close_choice_but_does_not_force_extreme_risk(self):
        """A moderate move can beat a paid refill under pressure, a severe spike still loses."""
        self.risks[1] = [10,35,35,35,35]
        _, action, _, score, move, _ = self.select()
        self.assertFalse(move)
        self.assertEqual((120,12),(action.AbilityObjectRef.ObjectID,score))
        self.assertTrue(self.select(pressure=True)[4])
        self.risks[1] = [10,100,100,100,100]
        self.assertFalse(self.select(pressure=True)[4])
        self.assertEqual(["standard","standard"],self.soldier.ActionPoints)
        self.assertEqual(1,self.fx.weapon().Ammo)

    def test_no_other_order_keeps_an_expensive_legal_move(self):
        """A lone actor has no forced standstill when no reload, guard or safer path exists."""
        self.risks[1] = [10,180,180,180,180]
        self.fx.caches[1].clear()
        _, _, path, score, move, found = self.select()
        self.assertTrue(found and move)
        self.assertGreater(score,2)
        self.assertLess(score,5)
        self.assertEqual(self.paths[1],path)
        self.blocked.update(path)
        self.assertFalse(self.select()[5])

    def test_native_empty_unavailable_and_free_reload(self):
        """A paid search refill needs a legal self target. Empty and free reloads retain priority."""
        self.fx.weapon().Ammo = 0
        self.assertEqual(35,self.select(pressure=True)[3])
        self.fx.weapon().Ammo = 1
        self.fx.reload().GetMyTemplate().AbilityCosts[:] = [self.fx.cost(free=True)]
        self.assertEqual(21,self.select()[3])
        self.fx.caches[1][0].AvailableCode = "AA_CannotAfford_ActionPoints"
        self.assertTrue(self.select()[4])
        self.fx.caches[1][0].AvailableCode = "AA_Success"
        self.fx.caches[1][0].AvailableTargets[0].PrimaryTarget.ObjectID = 2
        self.assertTrue(self.select()[4])

    def test_refill_requires_owned_primary_and_standard_remainder(self):
        """Unknown costs, low AP, healthy actors, and non-primary reloads do not get the premium."""
        value = self.fx.helpers["SearchReloadValue"]
        args = (self.soldier,self.fx.reload(),self.fx.weapon(),1)
        self.assertEqual(12,value(*args))
        self.fx.set_points(1,"standard")
        self.assertEqual(1,value(*args))
        self.fx.set_points(1,"move","standard")
        self.assertEqual(1,value(*args))
        self.fx.set_points(1,"standard","standard")
        self.fx.reload().SourceWeapon.ObjectID = 99
        self.assertEqual(1,value(*args))
        self.fx.reload().SourceWeapon.ObjectID = self.fx.weapon().ObjectID
        self.fx.weapon().clip = 1
        self.assertEqual(1,value(*args))
        self.fx.weapon().clip = 6
        self.fx.weapon().Ammo = 2
        self.assertEqual(1,value(*args))
        self.fx.weapon().Ammo = 1
        self.soldier.GetItemInSlot = lambda _:self.fx.weapon(2)
        self.assertEqual(1,value(*args))
        self.assertFalse(self.fx.helpers["IsFragileSearcher"](2,2))
        self.assertTrue(self.fx.helpers["IsFragileSearcher"](2,4))
        self.assertTrue(self.fx.helpers["IsFragileSearcher"](3,10))
        self.assertFalse(self.fx.helpers["IsFragileSearcher"](4,10))
        self.assertFalse(self.fx.helpers["IsFragileSearcher"](0,10))

    def test_reload_context_is_limited_to_lost_contact(self):
        """An ordinary guard, real visible contact and ordinary reload retain their prior ranking."""
        self.assertEqual(12,self.fx.choose(1,False,True)[3])
        self.assertEqual(12,self.fx.choose(1,False,False)[3])
        self.assertEqual(5,self.fx.choose(2,False,True)[3])
        self.fx.visible.AddItem(NS(ObjectID=10))
        self.assertEqual(5,self.fx.choose(1,False,True)[3])
        self.fx.visible.clear()
        self.fx.weapon().Ammo = 2
        self.assertEqual(5,self.fx.choose(1,False,True)[3])

    def test_middle_group_contact_persists_past_the_sighting(self):
        """Use actual roster filtering and new LOS on a transit tile, excluding recent peers."""
        self.contact.rays[tile(3)] = (True,200**2)
        found = self.proposal()
        self.assertEqual(tile(2),found.path[-1])
        self.assertIn("other_group_step=2",found.evidence)
        self.assertEqual(124,found.left[1])
        self.assertLess(found.left[2],512-10)
        self.contact.groups[42].m_arrMembers.AddItem(NS(ObjectID=44))
        self.contacts.AddItem(NS(UnitID=44,LastSeenTile=tile(25)))
        remembered = self.proposal()
        self.assertIn("other_group_step=0",remembered.evidence)
        self.assertEqual(tile(5),remembered.path[-1])
        self.contacts.pop()
        self.contact.rays[tile(1)] = (True,150**2)
        self.assertIn("other_group_step=0",self.proposal().evidence)

    def test_peak_includes_a_tile_that_cannot_be_a_stop(self):
        """A blocked intermediate stop still contributes to the risk of following tiles."""
        self.blocked.update([tile(2),tile(3),tile(4)])
        self.risks[1] = [10,10,110,15,12]
        result = self.proposal()
        self.assertEqual(tile(5),result.path[-1])
        self.assertIn("legal_stops=1",result.evidence)
        self.assertIn("risk_peak=110 risk_end=12",result.evidence)
        self.risks[1][2] = 15
        self.assertGreater(self.proposal().score,result.score)

    def test_unknown_snapshot_or_budget_never_fabricates_exposure(self):
        """No omitted data, incomplete snapshot or exhausted budget is reported as safe."""
        for complete, budget in ((False,(100,100,100)),(True,(9,100,100)),
                                 (True,(100,3,100)),(True,(100,100,9))):
            result = self.proposal(complete=complete,budget=budget)
            self.assertTrue(result.found)
            self.assertEqual(budget,result.left)
            self.assertIn("risk_start=-1",result.evidence)
            self.assertIn("other_group_step=-1",result.evidence)
        # A complete snapshot can be filtered before the pair budget is known.
        self.assertEqual(2,self.mission.FilterLiveThreats.call_count)
        self.mission.FilterLiveThreats.reset_mock()
        self.contact.full_intel.EnableFullIntel = False
        self.assertIn("risk_peak=-1",self.proposal().evidence)
        self.mission.FilterLiveThreats.assert_not_called()
        self.contact.history.GetGameStateForObjectID.assert_not_called()
        self.mission.ExposureRisk.assert_not_called()
        self.contact.full_intel.EnableFullIntel = True
        result = self.proposal(budget=(10,4,10))
        self.assertEqual((0,0,0),result.left)
        self.assertIn("risk_peak=10",result.evidence)
        self.assertIn("other_group_step=-1",result.evidence)

    def test_no_legal_move_or_response_discards_path(self):
        """A stale path, spent response point or absent memory cannot initiate a search."""
        self.legal = False
        self.assertFalse(self.proposal().found)
        self.legal = True
        self.ap_left = False
        self.assertFalse(self.proposal().found)
        self.ap_left = True
        self.fx.set_points(1,"standard")
        self.assertFalse(self.proposal().found)
        self.fx.set_points(1,"standard","standard")
        self.contacts[0].LastSeenTile = tile(2)
        self.assertFalse(self.proposal().found)
        self.contacts.clear()
        self.assertFalse(self.proposal().found)
        self.mission.ChooseRoutePrefix.assert_not_called()
        self.recorder.Marker.assert_not_called()

    def test_visit_cost_support_and_rebuilt_path_are_hard_gates(self):
        """Skip a visited endpoint and reject stops reached by a different path."""
        self.visits.AddItem(NS(UnitID=1,Tile=tile(5),bLeftWhileConcealed=False))
        self.assertEqual(tile(4),self.proposal().path[-1])
        self.mission.NearestSupportDistance = lambda u,t:12 if t.X >= 4 else 4
        self.assertEqual(tile(3),self.proposal().path[-1])
        self.cache[1].GetPathCostToTile = lambda t:7 if t.X >= 3 else 1
        self.assertEqual(tile(2),self.proposal().path[-1])

        def mismatch(destination, path):
            """Substitute an unverified origin and preserve the original endpoint."""
            path.extend([tile(22),destination])
            return True

        self.cache[1].BuildPathToTile.side_effect = mismatch
        result = self.proposal()
        self.assertEqual((False,[],0,""),(result.found,result.path,result.score,result.evidence))

    def test_nearest_memory_and_distance_height_limits(self):
        """The stored goal stays fixed and both limits apply before the risk loop."""
        self.contacts.AddItem(NS(UnitID=19,LastSeenTile=tile(7)))
        self.paths[1].append(tile(6))
        self.assertEqual(tile(5),self.proposal().path[-1])
        self.assertEqual(tile(7),self.mission.ChooseRoutePrefix.call_args.args[2])
        self.paths[1][2] = tile(3,z=2)
        self.assertEqual(tile(2),self.proposal().path[-1])
        self.paths[1][0] = tile(0)
        self.assertFalse(self.proposal().found)

    def test_map_rebuild_or_history_change_discards_the_proposal(self):
        """Stale inputs or a changed world must suppress the candidate marker too."""
        self.assertFalse(self.proposal(epoch=36).found)

        def mutate(destination,path):
            """Simulate a world rebuild during the last native path verification."""
            self.contact.world.NumRebuilds += 1
            return self.rebuild(destination,path)

        self.cache[1].BuildPathToTile.side_effect = mutate
        result = self.proposal()
        self.assertEqual((False,[],0,""),(result.found,result.path,result.score,result.evidence))
        self.recorder.Marker.assert_not_called()

    def test_order_and_exposure_penalties_are_monotonic(self):
        """A worse threat, smaller magazine or earlier additional contact cannot improve a score."""
        penalty = self.env["SearchExposurePenalty"]
        score = self.env["SearchOrderValue"]
        for pressure in (True,False):
            for fragile in (True,False):
                values = [score(p,1,fragile,pressure) for p in range(100)]
                self.assertTrue(all(2 < b < a <= 20 for a,b in zip(values,values[1:])))
                self.assertGreater(score(6,4,fragile,pressure),score(6,1,fragile,pressure))
                self.assertGreater(score(6,1,fragile,pressure),score(6,0,fragile,pressure))
                self.assertGreater(penalty(10,30,20,2,2,fragile,pressure),
                                   penalty(10,30,20,3,2,fragile,pressure))
                self.assertGreater(penalty(10,30,20,0,2,fragile,pressure),
                                   penalty(10,20,20,0,2,fragile,pressure))

    def test_decision_pressure_and_dispatched_evidence(self):
        """Read the actual urgency branch and the dispatch-only evidence for search moves."""
        make = decision_flow(self.source)
        start = make.index("bSearchPressure =")
        body = make[start:make.index(";",start)+1].replace("class'APX_MissionPlanner'.static.","Mission.")
        run = compile_fragment("Pressure","bContactSearch,CivilianMargin",body+"return bSearchPressure;",
                               dict(Mission=NS(HasActiveMissionDeadline=lambda:self.fx.context.deadline)))
        self.assertFalse(run(True,-1))
        self.assertTrue(run(True,0))
        self.fx.context.deadline = True
        self.assertTrue(run(True,-1))
        self.assertFalse(run(False,0))
        start = make.index('if (BestMovePlanner == "contact_search")')
        end = make.index("if (!PermitSubmission(",start)
        check = compile_fragment("SearchRecord","BestMovePlanner,BestMissionContactEvidence",
            'DispatchedContactEvidence = "";'+make[start:end]+"return DispatchedContactEvidence;",
            dict(BestUnit=NS(NumActionPoints=lambda: 2), bCheckApproach=False))
        evidence = self.proposal().evidence
        self.assertEqual(evidence,check("contact_search",evidence))
        self.assertEqual("",check("rescue",evidence))
