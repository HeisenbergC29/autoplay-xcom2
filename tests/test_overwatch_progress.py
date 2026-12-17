"""#436. Run the Sweep capture and repeat-order comparison using controlled native observations."""
from types import SimpleNamespace as NS
from unittest.mock import Mock
import unittest

import test_repeat_overwatch as repeat
from test_reload_reserve_v58 import bind_movement_points
from test_routine_contact_budget_v55 import RouteCandidateArray
from test_live_unit_stats import UCArray
from test_melee_additional_contact import Tile
from test_ui_gating import function_body


class RepeatProgress(unittest.TestCase):
    """No direct fire now, one accepted unused reserve and a failed long query by the winner."""

    def setUp(self):
        """Install two short routes with no direct line. Only the longer one normally beats the arm."""
        self.r = r = repeat.RepeatDecision()
        r.setUp()
        r.c.visible.clear()
        self.bind_movement(r)
        r.fx.lanes[r.end,10] = "occluded"
        self.far = Tile(3,2,0)
        self.goal = r.c.target.TileLocation
        self.marker_goal = Tile(12,5,0)
        self.add(self.far, [r.end])
        r.cache.GetAllPathableTiles = Mock(side_effect=lambda tiles, limit: tiles.extend(r.paths))
        body = function_body(repeat.CONTROLLER, "MakeDecision")
        start = body.index('if (!bCandidateMove && FailedSweepGoal.Length == 1 && FailedSweepReason')
        body = body[start:body.index('if (BudgetPreparationUnit == none',start)]
        self.keep = repeat.bind("RememberWinner", "RepeatSweep,BestUnit,UnitState,FailedSweepGoal,CandidateRouteGoal,"
            "FailedSweepReason,MeaningfulActionsThisTurn,bCandidateMove,bPatrolActive,bCombatThreats",
            body+"return RepeatSweep;",dict(bMove=False,bArea=False,PatrolAmbushPlanner=NS(HasActiveStaging=lambda:False)))

    def bind_movement(self, r):
        """Use production movement and arm affordability on copies of the actor's standard points."""
        r.s.ActionPoints = UCArray(["standard","standard"])
        r.s.FindAbility = lambda _: NS(ObjectID=321)
        cost = NS(bFreeCost=False,ConsumeAllPoints=lambda *_:False,AllowedTypes=UCArray(["standard"]),
                  GetPointCost=lambda *_:1)
        move = NS(GetMyTemplate=lambda:NS(AbilityCosts=UCArray([cost])))
        affordable,blue = bind_movement_points(dict(MakePoints=RouteCandidateArray,
            X2AbilityCost_ActionPoints=lambda x:x,XComGameState_Ability=lambda x:x,
            XCOMHISTORY=NS(GetGameStateForObjectID=lambda uid:move if uid==321 else None)))

        def project(soldier,points):
            """Expose the movement method's output buffer to the repeat-order reader."""
            success,after = blue(soldier,points)
            points[:] = after
            return success

        r.api.ActionPointsAfterBlueMove = project
        r.api.CanAttackWithActionPoints = affordable
        r.plan = r.bind_planner()
        r.compare = r.bind_controller()

    def add(self, destination, via):
        """Add a path to the native sample, including the actual start and intermediate tiles."""
        self.r.paths[destination] = [self.r.start,*via,destination]
        for enemy in (10,25):
            self.r.fx.lanes[destination,enemy] = "occluded"

    def capture(self, reason="sweep_native_path_unavailable", count=3, found=False, patrol=False, combat=False):
        """Run the production ownership and failed-query gate before the final choice."""
        r = self.r
        return self.keep(NS(Soldier=None,FailedGoal=None,MarkerGoal=None),r.s,r.s,UCArray([self.goal]),
                         self.marker_goal,reason,count,found,patrol,combat)

    def choose(self, sweep=None, **kw):
        """Invoke the history-to-order fixture with the outcome of that soldier's route search."""
        return self.r.choose(combat=False,sweep=sweep or self.capture(),**dict({"score":2.0},**kw))

    def marker(self):
        """Obtain the comparison recorded before the controller dispatches a real command."""
        return self.r.fx.recorder.QueueRoutineOverwatchMarker.call_args.args[1]

    def test_move_after_others_and_no_invented_target(self):
        """One short move wins. The full detector list is checked and no follow-up is auto-issued."""
        r = self.r
        original = list(r.s.ActionPoints)
        moved,score,detail = self.choose()
        self.assertTrue(moved)
        self.assertEqual(5,score)
        self.assertIn("repeat_overwatch=sweep_progress followup=ap_only",detail)
        self.assertIn("origin_lane=0 new_lane=0 progress=2 travel_cost=4",self.marker())
        self.assertIn("step_gain=5",self.marker())
        self.assertNotIn("los_left=120 ",self.marker())
        self.assertNotIn("pairs_left=128 ",self.marker())
        r.cache.GetAllPathableTiles.assert_called_once()
        r.fx.moves.assert_called_once_with(r.s,r.paths[self.far])
        r.fx.arms.assert_not_called()
        self.assertEqual(original,r.s.ActionPoints)
        for call in r.assess.call_args_list:
            self.assertEqual(r.c.known,call.args[2])
        r.tempo.PenaltyFor.assert_any_call(r.s.ObjectID,self.marker_goal,self.far,2)

    def test_no_borrowing_failed_goal_or_intercepting_stop(self):
        """A different actor, no prior progress, a real path or a protected phase never opens this branch."""
        for case in (dict(count=0),dict(patrol=True),dict(combat=True),dict(found=True),
                     dict(reason="sweep_native_path_invalid_result"),dict(reason="sweep_contact_rejected")):
            sweep = self.capture(**case)
            self.assertIsNone(sweep.Soldier)
            self.assertFalse(self.choose(sweep)[0],case)
        wrong = self.capture()
        wrong.Soldier = self.r.c.target
        self.assertFalse(self.choose(wrong)[0])
        self.assertFalse(self.choose(urgent=True)[0])
        self.r.cache.BuildPathToTile.assert_not_called()

    def test_old_or_new_covered_line_has_priority_in_both_orders(self):
        """A current lane preserves the order. The original safe covered opening still wins if available."""
        r = self.r
        r.fx.lanes[r.start,10] = "clear"
        self.assertFalse(self.choose()[0])
        self.assertIn("origin_lane_present",self.marker())
        r.cache.GetAllPathableTiles.assert_not_called()
        r.fx.lanes[r.start,10] = "occluded"
        r.fx.lanes[r.end,10] = "clear"
        for _ in range(2):
            r.paths = dict(reversed(list(r.paths.items())))
            self.assertIn("repeat_overwatch=covered_lane",self.choose()[2])
            self.assertIn("new_lane=41",self.marker())
        self.assertEqual(2,r.cache.BuildPathToTile.call_count)

    def test_unknown_sight_or_extra_group_does_not_certify_progress(self):
        """Unverified origin, destination, path or contact cannot be treated as clear."""
        r = self.r
        for tile in (r.start,self.far):
            for state in ("missing","truncated","peek"):
                r.fx.lanes[tile,10] = state
                self.assertFalse(self.choose()[0],(tile,state))
            r.fx.lanes[tile,10] = "occluded"
        r.fx.lanes[self.far,10] = "clear"
        self.assertFalse(self.choose()[0])
        r.fx.lanes[self.far,10] = "occluded"
        for status in (-1,1):
            r.assess.side_effect = lambda *args: (status,64,5,32,"unsafe")
            self.assertFalse(self.choose()[0])
        r.fx.moves.assert_not_called()

    def test_last_ap_typed_points_and_stationary_sniper(self):
        """Neither the last AP nor a reaction requiring both points is exchanged for progress."""
        r = self.r
        r.s.NumActionPoints.return_value = 1
        self.assertFalse(self.choose()[0])
        self.assertIn("not_full_ap",self.marker())
        r.s.NumActionPoints.return_value = 2
        r.fx.cost.GetPointCost.return_value = 2
        self.assertFalse(self.choose()[0])
        self.assertIn("move_or_reserve_unavailable",self.marker())
        r.fx.cost.GetPointCost.return_value = 1
        r.fx.cost.AllowedTypes = UCArray(["unavailable"])
        self.assertFalse(self.choose()[0])
        r.cache.GetAllPathableTiles.assert_not_called()

    def test_only_confirmed_forward_step_can_gain_from_spacing(self):
        """Keep an adjacent no-lane step eligible, without rewarding sideways or backward motion."""
        r = self.r
        del r.paths[self.far]
        self.assertFalse(self.choose()[0])
        self.assertIn("step_gain_insufficient",self.marker())
        r.support[r.end] = 4
        self.assertTrue(self.choose()[0])
        r.fx.moves.assert_called_once_with(r.s,r.paths[r.end])
        for goal in (Tile(1,9,0),Tile(0,2,0)):
            sweep = self.capture()
            sweep.FailedGoal = goal
            self.assertFalse(self.choose(sweep)[0])
            self.assertIn("origin_lane=0 new_lane=0",self.marker())

    def test_gain_support_memory_and_tie(self):
        """Cost, risk and separation can outweigh progress. A tie leaves the current order intact."""
        r = self.r
        self.assertFalse(self.choose(score=5)[0])
        r.support[self.far] = -2
        self.assertFalse(self.choose()[0])
        r.support.clear()
        r.tempo.PenaltyFor.return_value = 8
        self.assertFalse(self.choose()[0])
        r.tempo.PenaltyFor.return_value = 0
        r.risks[r.end] = 3.0
        self.assertFalse(self.choose()[0])
        r.risks.clear()
        r.fx.path_cost.return_value = 4.6
        self.assertFalse(self.choose()[0])
        r.fx.path_cost.return_value = 4
        self.assertTrue(self.choose()[0])

    def test_full_path_obstacles_and_dispatch_recheck(self):
        """An excellent endpoint does not authorize an unsafe path or override native legality."""
        r = self.r
        for hazard in (r.delayed,r.danger):
            hazard.add(r.end)
            self.assertFalse(self.choose()[0])
            hazard.clear()
        r.risks[r.end] = 8
        self.assertFalse(self.choose()[0])
        r.risks.clear()
        r.fx.use_move.return_value = False
        self.assertFalse(self.choose()[0])
        self.assertIn("move_revalidation_failed",self.marker())
        r.fx.moves.assert_not_called()

    def test_progress_order_ranking_and_duplicate_limits(self):
        """The best of the checked paths wins, with no second sample and no duplicate build."""
        r = self.r
        other = Tile(4,2,0)
        self.add(other,[r.end,self.far])
        for reverse in (False,True):
            tiles = list(r.paths)
            if reverse:
                tiles.reverse()
            r.cache.GetAllPathableTiles.side_effect = lambda out,limit:out.extend(tiles*10)
            r.cache.BuildPathToTile.reset_mock()
            self.assertTrue(self.choose()[0])
            self.assertEqual(r.paths[other],r.fx.moves.call_args.args[1])
            self.assertEqual(3,r.cache.BuildPathToTile.call_count)
        r.risks[other] = 5.0
        self.assertTrue(self.choose()[0])
        self.assertEqual(r.paths[self.far],r.fx.moves.call_args.args[1])

    def test_limited_work_and_no_return_to_visited_tile(self):
        """Test the bounded planner itself with exhausted checks, a blocked goal and a full sample."""
        r = self.r
        def plan(pairs=128,tiles=16,los=120,cover=20,blocked=()):
            """Call the extracted UC planner with a shared pool and the original actor's goal."""
            return r.plan(r.s,r.arm,r.c.index,False,UCArray(blocked),r.c.known,UCArray(),None,None,
                          pairs,tiles,los,cover,6,UCArray(),"","",True,self.goal,self.marker_goal,r.tempo)
        for limit in (dict(pairs=2),dict(tiles=0),dict(los=1),dict(cover=0),dict(blocked=[self.far])):
            result = plan(**limit)
            self.assertFalse(result[0],limit)
            self.assertGreaterEqual(min(result[1:6]),0)
        for i in range(32):
            self.add(Tile(3,i+4,0),[r.end])
        r.cache.GetAllPathableTiles.reset_mock()
        r.cache.BuildPathToTile.reset_mock()
        r.cache.BuildPathToTile.side_effect = lambda *_:False
        self.assertFalse(plan()[0])
        r.cache.GetAllPathableTiles.assert_called_once()
        self.assertEqual(4,r.cache.BuildPathToTile.call_count)
        self.assertTrue(all(call.args[0] in list(r.paths)[:24] for call in r.cache.BuildPathToTile.call_args_list))

    def test_verified_wait_ends_after_three_and_spent_reserve_is_not_silence(self):
        """Keep all protected waits. A shot consumes the reserve even without evidence of damage."""
        r = self.r
        for waits in range(3):
            self.assertFalse(self.choose(waits=waits)[0])
        self.assertTrue(self.choose(waits=3)[0])
        for shot,gap in ((11,False),(12,True)):
            r.h,r.f = repeat.previous_turn(shot=shot,gap=gap)
            r.compare = r.bind_controller()
            self.assertFalse(self.choose()[0])
        self.assertEqual(1,r.fx.moves.call_count)
