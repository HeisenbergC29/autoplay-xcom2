"""#657. Disambiguate two shots only with positive cross-phase evidence."""
import unittest

import test_mission_evidence_v101 as logs
from test_mission_log import LOG


class SurvivalEvidence(unittest.TestCase):
    """Use public ZIP fixtures, independent of any player or map identifier."""

    def test_panic_receipt_through_zip(self):
        """Own shot, hostile Mindspin, involuntary movement and shot with the very same weapon."""
        same = "result|source_scope=friendly|turn=1|source=7|ability=StandardShot|ability_id=23|target=42"
        rows = [(0,logs.START.replace("v101","v206")), (1,logs.D1),
                (1,"chosen|kind=action|accepted=True|unit=7|ability=StandardShot|ability_id=23|target=42|chance=98|shot_history=10"),
                (1,"phase|phase=autoplay|turn=1|history=12|history_drained=10|active_team=eTeam_XCom"),
                (1,same+"|history=11|chance=98|hit=eHit_Success"),
                (1,"phase|phase=autoplay|turn=1|history=20|history_drained=12|active_team=eTeam_Alien"),
                (1,"result|source_scope=visible_enemy|source=8|turn=1|target=7|ability=Mindspin|hit=eHit_Success|history=14"),
                (1,logs.RESULT.replace("history=12","history=15")+"|hit=eHit_Success"),
                (1,same+"|history=16|chance=56|hit=eHit_Miss"),
                (1,"effect_observation|unit=7|history=21|effect_name=Panicked|effect_class=X2Effect_Panicked|applied_by=8|via_ability=44|sealed=1"),
                (1,logs.END)]
        batches = [rows]
        for position, old, new in ((4,"98","97"),(5,"Alien","XCom"),(6,"Success","Miss"),
                                   (7,"15","13"),(8,"23","25"),(9,"sealed=1","sealed=0")):
            batches.append(rows[:position]+[(1,rows[position][1].replace(old,new))]+rows[position+1:])
        batches.append(rows[:7]+[(1,"unit_control|unit=7|history=14")]+rows[7:])
        batches.append(rows[:7]+[(1,"phase|phase=manual|history=14|turn=1")]+rows[7:])
        _, report = logs.cli(*(logs.render(batch,"case"+str(i)) for i,batch in enumerate(batches)))
        self.assertEqual(len(batches),len(report["sessions"]))
        for session in report["sessions"]:
            with self.subTest(session=session["session"]):
                chosen, = session["decision_evidence"]["decisions"]
                if session["session"]=="case0":
                    self.assertEqual(("matched_result",11,"before_panic"),
                                     (chosen["status"],chosen.get("result_history"),chosen.get("result_basis")))
                    self.assertGreater(chosen["panic_shot_seq"],chosen["result_seq"])
                elif session["session"] == "case8":
                    # The manual boundary closes the window after the first shot.
                    self.assertEqual(11, chosen["result_history"])
                    self.assertNotIn("panic_shot_seq", chosen)
                else:
                    self.assertNotEqual("matched_result",chosen["status"])
                    self.assertNotIn("panic_shot_seq",chosen)

    def test_gross_hp_and_cleanup(self):
        """Preserve first known owner, separate recovery, and exclude off-map and conflicting samples."""
        records = [dict(event="unit",id=4,scope=s) for s in ("friendly","visible_enemy")]
        hit = dict(history=11,target=4,hp_loss=3,hp_gain=0,cosmetic=False,off_map=False,finish_frame=False)
        rows = [hit,dict(hit,history=12,hp_gain=2,hp_loss=0),dict(hit,history=13,off_map=True),
                dict(hit,history=14,finish_frame=True),dict(hit,history=15,accounting="cleanup"),
                dict(hit,history=16),dict(hit,history=16),dict(hit,target=7)]
        self.assertEqual(dict(friendly=dict(loss=3,gain=2,net_change=-1),
                              unknown=dict(loss=3,gain=0,net_change=-3),ambiguous_frames=1,excluded_frames=3),
                         LOG.DAMAGE.impact_totals(records,rows))

    def test_radial_hint_is_not_an_attribution(self):
        """Several radial events from one prop never identify the actual damage event or its owner."""
        first = dict(source_ref=71,cause_ref=0,radial=True,damages_units=False,terrain_event=1,parent_history=40)
        second = dict(first,terrain_event=2)
        find = LOG.DAMAGE.radial_candidates
        self.assertEqual(dict(radial_object_hint=dict(parent=40,object_id=71,events=[1,2])),
                         find([first,second],42,set(),{41:[71]}))
        for change, gaps, destruction in (({}, {41}, {41:[71]}), (dict(source_ref=72),set(),{41:[71]}),
                                          (dict(parent_history=-1),set(),{41:[71]}), ({},set(),{})):
            self.assertEqual({},find([first,dict(second,**change)],42,gaps,destruction))
