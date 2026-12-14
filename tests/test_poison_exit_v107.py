"""#398. Follow a cloud exit from the native path offers into the squad comparison."""
from types import SimpleNamespace as NS
from unittest.mock import Mock
import unittest

import test_poison_exit_comparison as exits
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import function_body


CONTROLLER = (CLASSES / "APX_Controller.uc").read_text(encoding="utf-8-sig")


def controller(f, alternative, first=True):
    """Run the planner and actual MakeDecision comparison fragments with controlled action scores."""
    source = function_body(CONTROLLER, "MakeDecision")
    start = source.index('if (TraceCandidateAction(UnitState, "combat"')
    combat = source[start:source.index("if (MeleeContactEvidence", start)].rstrip().removesuffix("}")
    start = source.index("if (class'APX_MissionPlanner'.static.ChoosePoisonEscape(")
    exit_body = source[start:source.index("if (ControlledGrenades == none", start)]
    exit_body = exit_body.replace(
        "if (class'APX_MissionPlanner'.static.ChoosePoisonEscape(UnitState, CandidatePath, Score, MissionRecorder)",
        "Found, CandidatePath, Score = ChoosePoisonEscape(UnitState, CandidatePath, MissionRecorder); if (Found")
    move = compile_fragment("CanUseMove", "UnitState,Path,bEmergencyRevisit=False",
                            function_body(CONTROLLER, "CanUseMove"), f.env)
    ally = NS(ObjectID=12)
    f.history.objects[207] = NS(OwnerStateObject=NS(ObjectID=12), GetMyTemplateName=lambda: "Alternative")
    offer = NS(AbilityObjectRef=NS(ObjectID=207), AvailableCode="AA_Success",
               AvailableTargets=UCArray([NS(PrimaryTarget=NS(ObjectID=21))]))
    can = function_body(CONTROLLER, "CanUseAction").replace(
        "for (Index = 0; Index < ActionUses.Length; ++Index)", "for Index in range(ActionUses.Length)")
    can = can.replace("class'APX_MissionPlanner'.static.", "").replace(
        "class'APX_CombatPlanner'.default.", "")
    env = dict(f.env, bSquadOverwatchSafe=True, ActionUses=UCArray(), TargetReview=None,
               CanUseMove=move, MissionRecorder=f.recorder, TraceCandidateAction=lambda *_: True,
               TraceCandidateMove=Mock(return_value=True), Candidate=offer, TargetIndex=0, Ally=ally)
    env["CanUseAction"] = compile_fragment("CanUseAction", "UnitState,Action,TargetIndex", can, env)
    combat = "UnitState = Ally; Score = OtherScore;" + combat
    exit_body = "UnitState = Soldier; CandidatePath = UCArray();" + exit_body
    start = ('BestScore = -10000; BestUnit = none; BestPath = UCArray(); BestLocations = UCArray();'
             'BestMovePlanner = ""; bHavePlan = false; bMove = false; bArea = false;')
    compare = (exit_body + combat) if first else (combat + exit_body)
    finish = 'return (BestUnit.ObjectID, bMove, BestScore);'
    run = compile_fragment("Choose", "Soldier,OtherScore", start + compare + finish, env)
    f.recorder.Marker.reset_mock()
    result = run(f.own, alternative)
    return result, env["TraceCandidateMove"].call_args.args


class ExitComparison(unittest.TestCase):
    """Two legal blue routes with different melee costs and an independent squad action."""

    def setUp(self):
        """Use the integrated poison reader, own AP, remote line, enemy profile and route fixture."""
        self.f = exits.PoisonExitTests()
        self.f.setUp()

    def test_squad_compares_the_rank_of_the_selected_tile(self):
        """The lower pressure path wins locally, but its corrected value still loses to 60."""
        f = self.f
        for reverse in (False, True):
            if reverse:
                f.routes = dict(reversed(list(f.routes.items())))
            for first in (True, False):
                with self.subTest(reverse=reverse, first=first):
                    winner, (_, path, score) = controller(f, 60, first)
                    self.assertEqual(11, path[-1].X)
                    self.assertEqual((12, False, 60), winner)
                    self.assertAlmostEqual(73.1 - 24*(1-0.3*12/14), score)
