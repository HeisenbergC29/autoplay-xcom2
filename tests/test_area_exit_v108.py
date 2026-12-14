"""#400. Execute the current squad route handoff and a single protected ally's exit."""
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
    case.ally.NumActionPoints = lambda: len(case.ally.ActionPoints)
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
