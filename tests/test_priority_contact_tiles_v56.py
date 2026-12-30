"""#146: priority contact work within the existing decision budgets.

The real assessor, local route ranking/path gates, shared allowance routing,
controller endpoint gate and dispatch marker are linked. Native positions,
reachable paths, preliminary position values and the recorder sink are fixtures.
No native WOTC gameplay or claim of a safe route in the reported mission.
"""
from decision_flow import decision_flow
from types import SimpleNamespace as NS
import unittest

import test_routine_contact_budget_v55 as previous
from test_live_unit_stats import UCArray
from test_ui_gating import function_body


class PriorityContactTileTests(unittest.TestCase):
    """Exercise the new priority helpers and actual controller/route fragments."""

    def setUp(self):
        """Reuse the previous real-UC fixture without duplicating its test suite."""
        self.route = previous.RoutineContactBudgetTests()
        self.route.setUp()

    @staticmethod
    def clear_path(length, tag=0):
        """Synthetic native path with a distinct safe endpoint, in world units."""
        return [0]+[-100*(i+1)-1000*tag for i in range(length)]

    @staticmethod
    def caution_prefix():
        """Four moved tiles; the last hits the first of eight detectors."""
        return [0,100,200,300,1000]

    def test_tile_share_stock_integer_division(self):
        """Check integral results and conservation across the supported budget."""
        source=function_body(previous.CONTACT.read_text(encoding="utf-8-sig"),
                             "RoutineContactTileShare")
        self.assertIn("RemainingTiles / Max(1, UnitsRemaining)",source)
        self.assertNotIn("int(",source)
        for remaining in range(-2,129):
            for units in range(-2,129):
                actual=self.route.share(remaining,units)
                expected=0 if remaining<=0 else min(remaining,max(1,remaining//max(1,units)))
                self.assertIs(type(actual),int)
                self.assertEqual(expected,actual)

    def test_share_bounds_and_unused_work_flows_forward(self):
        """Share the existing tiles; never allocate extra or negative work."""
        for available, units, expected in ((128,4,32),(95,3,31),(5,2,2),
                (1,9,1),(0,4,0),(-1,4,0),(128,0,128)):
            self.assertEqual(expected,self.route.share(available,units))
        observed=[]
        def consume(pairs,tiles,los,preserve):
            """Spend only seven tiles; expose the actual controller allowance."""
            observed.append((pairs,tiles,los,preserve))
            return pairs-56,tiles-7,los-2

        result=self.route.budget_flow(consume,False,64,1024,128,512,later_units=3)
        self.assertEqual([(1024,30,512,False)],observed)
        self.assertEqual((64,968,121,510),result)
        self.assertEqual(37,self.route.share(result[2]-self.route.reserve(128),3))
        # Patrol and existing/recent contact keep the unsliced tile pool.
        observed.clear()
        active=self.route.budget_flow(consume,True,64,1024,128,512,later_units=3)
        self.assertEqual((8,1024,121,510),active)
        self.assertEqual([(64,128,512,True)],observed)
        for kwargs in (dict(visible=True),dict(search=True)):
            observed.clear()
            self.route.budget_flow(consume,False,64,1024,128,512,later_units=3,**kwargs)
            self.assertEqual([(1024,128,512,False)],observed)

    def test_count_only_acting_own_units(self):
        """Run the actual roster filter; disabled/dead/other-team actors do not reserve."""
        source=previous.CONTROLLER.read_text(encoding="utf-8-sig")
        body=function_body(source,"CountRoutineContactUnits")
        body=body.replace("foreach \x60XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', UnitState)",
                          "for UnitState in Units")
        run=previous.compile_fragment("CountRoutineContactUnits","PlayerID,Units",
            "Count = 0;"+body,dict(eTeam_XCom="XCom"))

        def unit(player=1,team="XCom",alive=True,able=True,template=True,cosmetic=False):
            """Fixture for the same read-only own-unit API used in the decision loop."""
            return NS(GetAssociatedPlayerID=lambda:player,GetTeam=lambda:team,
                      IsAlive=lambda:alive,IsAbleToAct=lambda:able,
                      GetMyTemplate=lambda:NS(bIsCosmetic=cosmetic) if template else None)

        units=[unit(),unit(),unit(player=2),unit(team="Alien"),unit(alive=False),
               unit(able=False),unit(template=False),unit(cosmetic=True)]
        self.assertEqual(2,run(1,units))
        self.assertEqual(0,run(3,units))

    def test_priority_scope_and_evidence_contract(self):
        """Check the actual routine guard and candidate-specific counter formatting."""
        choose=function_body(previous.MISSION.read_text(encoding="utf-8-sig"),"ChooseMove")
        start=choose.index("bPrioritizeRoutineContact = ")
        end=choose.index(";",start)+1
        guard=previous.compile_fragment("PriorityGate",
            "bInspectContact,bContactSnapshotComplete,bPreservePatrolContactBudget,bRecentContact",
            choose[start:end]+"return bPrioritizeRoutineContact;",{})
        self.assertTrue(guard(True,True,False,False))
        for args in ((False,True,False,False),(True,False,False,False),
                     (True,True,True,False),(True,True,False,True)):
            self.assertFalse(guard(*args))
        self.assertEqual("status=-1 reason=decision_budget tile_allowance_left=4 pairs_left=182 los_left=453",
                         self.route.describe(-1,"decision_budget",182,4,453))
        controller=decision_flow(previous.CONTROLLER.read_text(encoding="utf-8-sig"))
        self.assertLess(controller.index("CountRoutineContactUnits(PlayerRef.ObjectID)"),
                        controller.index("--RoutineUnitsRemaining;"))
        self.assertLess(controller.index("RemainingContactTiles -= RoutineTilesBefore - RoutineTileAllowance"),
                        controller.index("if (bCandidateMove\n            && TraceCandidateMove"))
        self.assertLess(controller.index("DispatchedContactEvidence = BuildDispatchedMissionContact(BestUnit, BestPath"),
                        controller.index("bSuccess = PC.GameStateMoveUnitSingle"))

    def test_priority_shortlist_stable_keeps_every_sample(self):
        """The top eight use descending optimistic score; ties and tail are stable."""
        scores=[2,10,3,10,7,9,1,6,8,4,11,0]
        samples=previous.RouteCandidateArray(
            NS(Destination=i,PositionValue=value,Risk=i+0.5)
            for i,value in enumerate(scores))
        self.route.prioritize(samples)
        expected=sorted(range(len(scores)),key=lambda i:-scores[i])[:8]
        expected += [i for i in range(len(scores)) if i not in expected]
        self.assertEqual(expected,[s.Destination for s in samples])
        self.assertEqual([i+0.5 for i in expected],[s.Risk for s in samples])
        empty=previous.RouteCandidateArray()
        self.route.prioritize(empty)
        self.assertEqual([],empty)
        small=previous.RouteCandidateArray([NS(PositionValue=1,Destination=9)])
        self.route.prioritize(small)
        self.assertEqual(9,small[0].Destination)

    def test_exact_endpoint_identity_and_first_sample_retained(self):
        """Use full tile identity; neither coordinate aliases nor rank replace the first copy."""
        tile=NS(X=12,Y=34,Z=1)
        same=NS(X=12,Y=34,Z=1)
        above=NS(X=12,Y=34,Z=2)
        samples=previous.RouteCandidateArray()
        self.assertFalse(self.route.has_destination(samples,tile))
        first=NS(Destination=tile,PositionValue=5,Risk=2)
        samples.append(first)
        self.assertTrue(self.route.has_destination(samples,same))
        self.assertFalse(self.route.has_destination(samples,above))
        self.assertIs(first,samples[0])
        choose=function_body(previous.MISSION.read_text(encoding="utf-8-sig"),"ChooseMove")
        insert=choose.index("Tiles.InsertItem(0, ClosestTile)")
        sample=choose.index("Tile = Tiles[Index]",insert)
        dedup=choose.index("if (bPrioritizeRoutineContact && HasRoutineLocalDestination(LocalCandidates, Tile))",sample)
        self.assertLess(sample,dedup)
        self.assertLess(dedup,choose.index("LocalCandidates.AddItem(LocalCandidate)",dedup))
        self.assertLess(dedup,choose.index("PrioritizeRoutineLocalCandidates(LocalCandidates)",dedup))

    def test_duplicate_closest_endpoint_cannot_starve_fresh_blue(self):
        """Same 15 tiles, prefix, and closest/fresh/closest samples; real assessor and selection."""
        unit=self.route.fixture.soldier()
        nearest=[0,100,200,300,1100]
        fresh=self.clear_path(7,4)
        gains={nearest[-1]:30,fresh[-1]:25}
        # Use the real ordinary soft return penalty to retain the better fresh
        # route in the original unsorted reference; it is not a hard visit.
        tempo=self.route.tempo_memory(5000,nearest[-1])
        self.assertEqual(28,tempo.PenaltyFor(1,5000,nearest[-1],1))
        for second in (False,True):
            for priority,dedup in ((False,True),(True,False),(True,True)):
                with self.subTest(second=second,priority=priority,dedup=dedup):
                    records,evidence,deferred,checks=[],[],[],[]
                    remaining=[1024,15,512]
                    found,path,score,routine,ticket=self.route.choose_route(
                        unit,self.caution_prefix(),[nearest,fresh,nearest],remaining,records,
                        gains=gains,tempo=tempo,prioritize=priority,deduplicate=dedup,
                        second=second,evidence=evidence,deferred=deferred,path_checks=checks)
                    broken=priority and not dedup
                    expected_checks=([nearest[-1],nearest[-1],fresh[-1]] if broken
                        else [nearest[-1],fresh[-1]] if priority
                        else [nearest[-1],fresh[-1],nearest[-1]])
                    self.assertEqual(expected_checks,checks)
                    self.assertEqual([self.caution_prefix()[-1]]+expected_checks,
                                     [r[4] for r in records])
                    self.assertEqual([1,1,1,-1] if broken else
                        [1,1,0] if priority else [1,1,0,-1],[r[1] for r in records])
                    self.assertEqual([4,4,4,0] if broken else
                        [4,4,7] if priority else [4,4,7,0],[r[5] for r in records])
                    self.assertEqual([949,3,509] if broken else [918,0,510],remaining)
                    self.assertEqual(1024-remaining[0],sum(r[2] for r in records))
                    self.assertEqual(15-remaining[1],sum(r[5] for r in records))
                    self.assertEqual(512-remaining[2],sum(r[6] for r in records))
                    if broken and second:
                        self.assertFalse(found)
                        self.assertEqual(0,ticket)
                        self.assertEqual("",evidence[0])
                    else:
                        self.assertEqual((True,fresh[-1],37 if broken else 45,
                                          0 if broken or second else 1),
                                         (found,path[-1],score,ticket))
                        self.assertIn("status=-1 reason=decision_budget" if broken
                            else "status=0 reason=clear_current_snapshot_only",evidence[0])
                    proposal=NS(unit=unit,found=found,path=path,score=score,routine=routine,ticket=ticket,
                        deferred=deferred[0],deferred_score=deferred[1],
                        evidence=evidence[0],deferred_evidence=evidence[1])
                    dispatch=[]
                    chosen=self.route.controller_selection([proposal],dispatch=dispatch,remaining=remaining)
                    if broken and second:
                        self.assertIsNone(chosen[0])
                        self.assertEqual([],dispatch)
                    else:
                        self.assertEqual((fresh[-1],37 if broken else 45,
                                          not (broken or second)),
                                         (chosen[1][-1],chosen[2],chosen[3]))
                        self.assertIn("steps=7 end_x="+str(fresh[-1]),dispatch[0][1])
                        self.assertIn("status=-1" if broken else "status=0",dispatch[0][1])

    def test_duplicate_filter_does_not_change_active_patrol_sampling(self):
        """Active patrol retains the former sample order, including repeated endpoints."""
        unit=self.route.fixture.soldier()
        nearest=[0,100,200,300,1100]
        fresh=self.clear_path(7,4)
        checks=[]
        self.route.choose_route(unit,self.caution_prefix(),[nearest,fresh,nearest],
            [64,15,512],[],preserve=True,
            gains={nearest[-1]:30,fresh[-1]:25},path_checks=checks,
            tempo=self.route.tempo_memory(5000,nearest[-1]))
        self.assertEqual([nearest[-1],fresh[-1],nearest[-1]],checks)

    def squad(self, prioritized):
        """Four units, eight detectors, multiple local routes and one 7-step winner.

        The reference run disables only the new order/allowance policy in the
        same production fragments. The full native path cache is synthetic.
        """
        remaining=(64,1024,128,512)
        records,proposals,checks=[],[],[]
        for n in range(1,5):
            unit=self.route.fixture.soldier(n)
            candidates=[self.clear_path(7 if n<4 else 6,n*10+j) for j in range(4)]
            gains={path[-1]:gain for path,gain in zip(candidates,(6,8,10,12))}
            if n==4:
                winner=self.clear_path(7,99)
                candidates.append(winner)
                gains[winner[-1]]=40

            def choose(pairs,tiles,los,preserve):
                """Bridge real ChooseMove fragment out parameters to the controller."""
                local=[pairs,tiles,los]
                deferred,evidence=[],[]
                found,path,score,routine,ticket=self.route.choose_route(
                    unit,self.caution_prefix(),candidates,local,records,
                    preserve=preserve,gains=gains,prioritize=prioritized,
                    deferred=deferred,evidence=evidence,path_checks=checks)
                proposals.append(NS(unit=unit,found=found,path=path,score=score,
                    routine=routine,ticket=ticket,deferred=deferred[0],
                    deferred_score=deferred[1],evidence=evidence[0],
                    deferred_evidence=evidence[1]))
                return tuple(local)

            remaining=self.route.budget_flow(choose,False,*remaining,later_units=4-n,
                                             fair=prioritized)
        dispatch=[]
        final=(remaining[1],remaining[2],remaining[3])
        selected=self.route.controller_selection(proposals,dispatch=dispatch,remaining=final)
        return NS(records=records,remaining=final,selected=selected,dispatch=dispatch,
                  winner=winner,checks=checks)

    def test_four_soldiers_best_route_resolved_in_same_budget(self):
        """Reproduce seven required tiles with four left, then prioritize that winner."""
        old=self.squad(False)
        self.assertEqual(21,len(old.records))
        self.assertEqual((4,-1,0,"decision_budget",old.winner[-1],0,0,4),old.records[-1])
        self.assertEqual((60,4,508),old.remaining)
        self.assertEqual((4,old.winner[-1],52,False),
            (old.selected[0].ObjectID,old.selected[1][-1],old.selected[2],old.selected[3]))
        self.assertEqual(17,len(old.checks))
        self.assertEqual(1,len(old.dispatch))
        self.assertIn("status=-1 reason=decision_budget tile_allowance_left=4",old.dispatch[0][1])
        self.assertIn("steps=7",old.dispatch[0][1])
        new=self.squad(True)
        self.assertEqual(8,len(new.records))
        self.assertEqual((4,0,56,"clear_current_snapshot_only",new.winner[-1],7,0,83),new.records[-1])
        self.assertEqual((700,84,508),new.remaining)
        self.assertEqual((4,new.winner[-1],60,True),
            (new.selected[0].ObjectID,new.selected[1][-1],new.selected[2],new.selected[3]))
        self.assertEqual(4,len(new.checks))
        self.assertEqual(1,len(new.dispatch))
        self.assertEqual("route_contact_assessment",new.dispatch[0][0])
        self.assertIn("unit=4 history=42 steps=7 end_x="+str(new.winner[-1]),new.dispatch[0][1])
        self.assertIn("status=0 reason=clear_current_snapshot_only",new.dispatch[0][1])
        self.assertIn("global_tiles_left=84 global_routine_pairs_left=700 global_los_left=508",new.dispatch[0][1])
        # Every reported work counter is from the actual assessor calls.
        for run in (old,new):
            self.assertEqual(128-run.remaining[1],sum(row[5] for row in run.records))
            self.assertEqual(1024-run.remaining[0],sum(row[2] for row in run.records))
            self.assertEqual(512-run.remaining[2],sum(row[6] for row in run.records))

    def test_middle_contact_competes_and_native_hazard_gates_remain(self):
        """A high-ranked unsafe middle step is not erased by a safe endpoint."""
        unit=self.route.fixture.soldier()
        risky=[0,-100,-200,1000,-400,-500,-600,-700]
        clear=self.clear_path(7,4)
        records,evidence=[],[]
        found,path,score,routine,ticket=self.route.choose_route(
            unit,self.caution_prefix(),[clear,risky],[1024,128,512],records,
            gains={risky[-1]:40,clear[-1]:20},evidence=evidence)
        self.assertTrue(found)
        self.assertEqual([1,1,0],[r[1] for r in records])
        self.assertEqual((clear[-1],40,1),(path[-1],score,ticket))
        self.assertIn("status=0",evidence[0])
        found,path,score,routine,ticket=self.route.choose_route(
            unit,self.caution_prefix(),[risky],[1024,128,512],[],
            gains={risky[-1]:40},evidence=evidence)
        self.assertTrue(found)
        self.assertEqual((risky[-1],36,0),(path[-1],score,ticket))
        self.assertIn("status=1",evidence[0])

        rejected=self.clear_path(7,5)
        checks,records=[],[]
        found,path,score,routine,ticket=self.route.choose_route(
            unit,self.caution_prefix(),[clear,risky,rejected],[1024,128,512],records,
            gains={rejected[-1]:50,risky[-1]:40,clear[-1]:20},
            rejected=[rejected[-1]],hazards=[-200],path_checks=checks)
        self.assertEqual([rejected[-1],risky[-1],clear[-1]],checks)
        self.assertEqual([1,0],[r[1] for r in records])
        self.assertEqual((True,clear[-1],40,1),(found,path[-1],score,ticket))

    def test_visited_endpoint_cannot_starve_fresh_route(self):
        """Actual hard visits, soft memory, assessor and final controller selection."""
        unit=self.route.fixture.soldier()
        fresh=self.clear_path(7,4)
        visited=self.clear_path(7,5)
        tempo=self.route.tempo_memory(5000,visited[-1])
        self.assertEqual(28,tempo.PenaltyFor(1,5000,visited[-1],1))
        self.assertEqual(0,tempo.PenaltyFor(1,5000,fresh[-1],1))
        gains={fresh[-1]:20,visited[-1]:49}
        visits=[(1,visited[-1]),(2,fresh[-1])]
        for priority,hard_visits,expected,expected_score,ticket,contact_status in (
                (False,visits,fresh,40,1,0),
                (True,[],visited,41,1,0), # reproduce previous omission
                (True,visits,fresh,40,1,0),
                (True,[(2,visited[-1])],visited,41,1,0)):
            with self.subTest(priority=priority,hard_visits=hard_visits):
                records,evidence,deferred,checks=[],[],[],[]
                remaining=[1024,11,512]
                found,path,score,routine,first=self.route.choose_route(
                    unit,self.caution_prefix(),[fresh,visited],remaining,records,
                    gains=gains,tempo=tempo,prioritize=priority,visited=hard_visits,
                    deferred=deferred,evidence=evidence,path_checks=checks)
                self.assertEqual((True,expected[-1],expected_score,ticket),
                                 (found,path[-1],score,first))
                self.assertEqual((0,943,511),(remaining[1],remaining[0],remaining[2]))
                self.assertEqual(81,sum(r[2] for r in records))
                self.assertIn("status="+str(contact_status),evidence[0])
                proposal=NS(unit=unit,found=found,path=path,score=score,routine=routine,ticket=first,
                    deferred=deferred[0],deferred_score=deferred[1],
                    evidence=evidence[0],deferred_evidence=evidence[1])
                dispatch=[]
                chosen=self.route.controller_selection([proposal],
                    visited=visits if not hard_visits else hard_visits,dispatch=dispatch,
                    remaining=remaining)
                if priority and not hard_visits:
                    self.assertIsNone(chosen[0])
                    self.assertEqual([],dispatch)
                else:
                    self.assertEqual((expected[-1],expected_score,True),
                                     (chosen[1][-1],chosen[2],chosen[3]))
                    self.assertIn("status=0 reason=clear_current_snapshot_only",dispatch[0][1])
                if priority and hard_visits==visits:
                    self.assertEqual([fresh[-1]],checks)
                    self.assertEqual([1,0],[r[1] for r in records])
                    self.assertEqual([4,7],[r[5] for r in records])

    def test_blocked_prefix_skips_contact_but_exceptions_stay_available(self):
        """Only this unit and ordinary #146 scope can suppress an endpoint."""
        unit=self.route.fixture.soldier()
        prefix=self.clear_path(7,1)
        fresh=self.clear_path(7,2)
        visits=[(1,prefix[-1]),(2,fresh[-1])]
        self.assertEqual([prefix[-1]],self.route.blocked_endpoints(1,visits))
        self.assertEqual([fresh[-1]],self.route.blocked_endpoints(2,visits))
        self.assertEqual([],self.route.blocked_endpoints(3,visits))
        blocked=self.route.blocked_endpoints(1,visits)
        for args,expected in (((prefix[-1],blocked,True,0),True),
                ((fresh[-1],blocked,True,0),False),
                ((prefix[-1],blocked,False,0),False),
                ((prefix[-1],blocked,True,1),False)):
            self.assertEqual(expected,self.route.endpoint_blocked(*args))
        for preserve,emergency,expected in ((False,0,fresh),(True,0,prefix),(False,1,prefix)):
            records=[]
            found,path,score,routine,ticket=self.route.choose_route(
                unit,prefix,[fresh],[1024,11,512],records,visited=visits,
                preserve=preserve,emergency=emergency)
            self.assertTrue(found)
            self.assertEqual(expected[-1],path[-1])
            self.assertEqual([expected[-1]],[r[4] for r in records])

    def test_tile_skipped_prefix_veto_preserves_score_and_assessment(self):
        """Dispatch the actually selected fallback, not the rejected Clear endpoint."""
        unit=self.route.fixture.soldier()
        prefix=self.clear_path(12)
        short=self.clear_path(6,5)
        records,deferred,evidence=[],[],[]
        remaining=[1024,6,512]
        found,path,score,routine,ticket=self.route.choose_route(
            unit,prefix,[short],remaining,records,local_gain=12,
            deferred=deferred,evidence=evidence)
        self.assertEqual((True,short[-1],32,1),(found,path[-1],score,ticket))
        self.assertEqual((prefix[-1],17),(deferred[0][-1],deferred[1]))
        self.assertIn("status=0",evidence[0])
        self.assertIn("status=-1 reason=decision_budget tile_allowance_left=6",evidence[1])
        proposal=NS(unit=unit,found=found,path=path,score=score,routine=routine,ticket=ticket,
                    deferred=deferred[0],deferred_score=deferred[1],
                    evidence=evidence[0],deferred_evidence=evidence[1])
        dispatch=[]
        chosen=self.route.controller_selection([proposal],visited=[(1,short[-1])],
                                               dispatch=dispatch,remaining=remaining)
        self.assertEqual((prefix[-1],17,False),(chosen[1][-1],chosen[2],chosen[3]))
        self.assertEqual(1,len(dispatch))
        self.assertIn("steps=12 end_x="+str(prefix[-1]),dispatch[0][1])
        self.assertIn("status=-1 reason=decision_budget tile_allowance_left=6",dispatch[0][1])
        self.assertIn("global_tiles_left=0",dispatch[0][1])
        self.assertEqual(2,len(records))
        for kwargs in (dict(initial=18),dict(visited=[(1,short[-1]),(1,prefix[-1])])):
            dispatch.clear()
            kwargs.setdefault("visited",[(1,short[-1])])
            rejected=self.route.controller_selection([proposal],dispatch=dispatch,**kwargs)
            self.assertIsNone(rejected[0])
            self.assertEqual([],dispatch)

    def test_exhausted_tile_allowance_retains_legal_unknown_not_second_blue(self):
        """No fully checked candidate does not turn a legal advance into an idle stop."""
        unit=self.route.fixture.soldier()
        prefix=self.clear_path(12)
        short=self.clear_path(7,1)
        evidence,records=[],[]
        found,path,score,routine,ticket=self.route.choose_route(
            unit,prefix,[short],[1024,4,512],records,evidence=evidence)
        self.assertEqual((True,prefix[-1],17,0),(found,path[-1],score,ticket))
        self.assertEqual([-1,-1],[r[1] for r in records])
        self.assertEqual([0,0],[r[5] for r in records])
        self.assertIn("status=-1 reason=decision_budget",evidence[0])
        found,_,_,_,ticket=self.route.choose_route(
            unit,prefix,[short],[1024,4,512],[],second=True)
        self.assertFalse(found)
        self.assertEqual(0,ticket)

    def test_active_patrol_keeps_original_local_order(self):
        """The local priority policy is not enabled for active patrol preparation."""
        unit=self.route.fixture.soldier()
        candidates=[self.clear_path(1,i) for i in range(1,4)]
        checks=[]
        self.route.choose_route(unit,self.caution_prefix(),candidates,[64,128,512],[],
            preserve=True,gains={p[-1]:g for p,g in zip(candidates,(6,8,12))},
            path_checks=checks)
        self.assertEqual([p[-1] for p in candidates],checks)


if __name__ == "__main__":
    unittest.main()
