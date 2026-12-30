"""Run v207 decision paths against the same fake native objects as earlier revisions."""
from types import SimpleNamespace as NS
import re
import unittest

import test_civilian_delay_v158 as delay
import test_detonation_escape as blasts
import test_medical_approach_v43 as medical
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body


class RescueTimeTests(unittest.TestCase):
    """Check time, source completeness and civilian identity independently."""

    def test_pace_tracks_one_turn_not_each_decision(self):
        """Unchanged turns and rescues cannot inflate loss rate. Rewind clears the anchor."""
        state = NS(RescueHistory=None)
        frames = {i:object() for i in range(5)}
        history = NS(GetGameStateFromHistory=frames.get)
        body = function_body((CLASSES/'APX_Controller.uc').read_text(), 'ObserveRescuePace')
        body = re.sub(r'\b(Rescue\w+)',r'State.\1',body)
        pace = compile_fragment('pace','PlayerID,LocalTurn,Margin,FrameIndex',body,
                                dict(State=state,XCOMHISTORY=history,Clamp=lambda v,a,b:min(b,max(a,v))))
        self.assertEqual([1,1,2,2,0], [pace(1,t,m,i) for i,(t,m) in enumerate(
            [(1,7),(1,7),(2,5),(2,5),(3,5)])])
        self.assertEqual(1,pace(1,1,7,0))
        self.assertEqual(1,pace(2,2,3,1))
        frames[1] = object()
        self.assertEqual(1,pace(2,3,1,2))

    def test_clock_and_partial_direct_intervention(self):
        """One unsupported enemy must not erase the other lethal shot."""
        f = delay.CivilianDelayTests()
        f.setUp()
        f.med.visible.append(delay.ref(1019))
        self.assertEqual('direct',f.begin())
        self.assertEqual(1,f.d.UnknownSources)
        self.assertEqual(56,f.d.PriceAttack(f.s,f.wait,10,44,.8,True))
        f.d.SetWindow(7,1)
        early = f.d.ApproachCredit(9,6,False)
        self.assertGreater(f.d.ApproachCredit(9,4,False),early)
        f.d.SetWindow(1,2)
        self.assertGreater(f.d.ApproachCredit(9,6,False),early)
        self.assertEqual(0,f.d.ApproachCredit(5,5,False))
        self.assertEqual(11,f.d.ApproachCredit(5,1,True))
        f.c.first.IsAlien = lambda:True
        self.assertFalse(f.c.env['IsVisibleRescueCivilian'](f.c.first))

    def test_early_rescue_receipt_and_partial_lane(self):
        """An unknown lane on one marker must not reduce the other marker's intervention."""
        f = delay.CivilianDelayTests()
        f.setUp()
        f.markers.insert(0,delay.ref(21))
        f.d.DirectHit = lambda profile,unit: -1 if unit.ObjectID==21 else 9
        self.assertEqual("direct",f.begin())
        self.assertEqual(1,f.d.UnknownPairs)
        self.assertEqual(68,f.d.PriceAttack(f.s,f.wait,10,44,.8,True))
        fields = dict(margin="3",reserved_probes="0",ordinary_probes="15",alternate_probes="0",
                      probes_left="9",eligible="9",cover_left="5",concealment_left="4",
                      required="6",rescued="0",available="9",approach_target="20",alternate_reason="early_window")
        mission_evidence = delay.LOG.EVIDENCE
        self.assertEqual(3,mission_evidence.civilian_probe_counts(fields)["margin"])
        with self.assertRaises(ValueError):
            mission_evidence.civilian_probe_counts(dict(fields,alternate_probes="1"))

    def test_live_delay_outlasts_missing_caster_and_expires(self):
        """Rebuild the outline after death without ever offering the caster as a target."""
        f = blasts.OutlineFixture()
        n = f.native
        n.offer_preview(n.center)
        view = f.view()
        self.assertTrue(view.CaptureDelayedThreats(1,f.visible))
        del n.objects[n.source.ObjectID]
        n.history.GetCurrentHistoryIndex.return_value = 43
        self.assertTrue(view.CaptureDelayedThreats(1,UCArray()))
        self.assertAlmostEqual(5.62,view.EstimateDetonationExposure(n.center))
        n.effect.bRemoved = True
        self.assertFalse(view.CaptureDelayedThreats(1,UCArray()))
        self.assertEqual(-1,view.EstimateDetonationExposure(n.center))

    def test_preserve_last_cure_in_quiet_full_intel(self):
        """Reproduce D80's exact score, HP, eight distant contacts and last charge."""
        heal = NS(GetMyTemplateName=lambda:'GremlinHeal', GetCharges=lambda:1)
        patient = NS(GetCurrentStat=lambda _:7, GetMaxStat=lambda _:10,
                     IsBleedingOut=lambda:False,engaged=False)
        fixture = medical.DirectDetoxTests()
        fixture.setUp()
        rank = fixture.combat.env['Medical'].PreserveLastTreatment
        self.assertEqual(1,rank(heal,patient,32,8))
        patient.engaged = True
        self.assertEqual(32,rank(heal,patient,32,8))
        patient.engaged,patient.removable = False,True
        self.assertEqual(32,rank(heal,patient,32,0))
