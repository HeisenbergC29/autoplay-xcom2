"""#662. Preserve the evidence that was missing at the end of long missions."""
import re
import unittest

import test_no_plan_move_scan_v54 as movement
from test_mission_log import LOG
from test_ui_gating import CLASSES


class LongMissionTests(unittest.TestCase):
    """Exercise the current UC detail budget and the independent report readers."""

    def test_long_session_and_stop(self):
        """Drive more than 50k proposed writes through real emitters, then read the stream."""
        marker, logs, uc = movement.NoPlanMoveScanTests().recorder(100)
        config = (CLASSES.parents[2]/'Config'/'XComAutoplayXCom2.ini').read_text()
        uc.update(MaxRecords=int(re.search(r'^MaxRecords=(\d+)',config,re.M)[1]))
        for decision in range(1,321):
            uc['Decision'] = decision
            uc['Emit']('decision','|history='+str(decision))
            for _ in range(55):
                for kind in ('wait','grenade_scan','offensive_reposition_scan'):
                    marker.Marker(kind,'sample')
            uc['Emit']('chosen','|accepted=true')
            uc['Emit']('result','|history='+str(decision))
            uc['Emit']('impact_delta','|history='+str(decision))
        marker.Marker('autoplay_stop','no_plan')
        uc['Emit']('objective_completed','|history=321')
        uc['EmitTerminalScore']('|mission_points=100')
        uc['Emit']('end','|reason=tactical_game_ended',True)
        rows = [LOG.parse_record(line) for line in logs]
        self.assertEqual(list(range(1, len(rows)+1)),[r['seq'] for r in rows])
        for kind in ('decision','chosen','result','impact_delta'):
            self.assertEqual(list(range(1,321)),[r['decision'] for r in rows if r['event']==kind])
        self.assertEqual(1,sum(r.get('kind')=='diagnostic_budget' for r in rows))
        self.assertFalse(any(r['event']=='limit' for r in rows))
        self.assertEqual('autoplay_stop',rows[-4]['kind'])
        self.assertEqual(['objective_completed','game_score','end'],[r['event'] for r in rows[-3:]])

    def test_reserved_transition_and_conflict(self):
        """A late wound has one entry, never another impact, even on duplicate input."""
        extract = LOG.DAMAGE.reserved_transitions
        loss = dict(event='unit_loss',seq=7,id=11,history=22,hp_before=7,hp=3,scope='friendly',
                    alive_before=True,alive=True,dead=False)
        records = [dict(event='limit',seq=6),loss,dict(loss)]
        hit = dict(seq=8,unit=11,history=22,source=30,hp_before=7,hp_after=3)
        data = dict(observed_attack_damage=[hit])
        row, = extract(records,data)
        self.assertEqual((4,30),(row['hp_loss'],row['source']))
        self.assertEqual([],extract(records[1:],data))
        self.assertEqual([],extract(records,dict(data,impact_links=[dict(target=11,history=22)])))
        self.assertEqual([],extract(records+[dict(loss,hp=1)],data))
        for cases, reason in (([], 'no_matching_attack'),([hit,hit],'multiple_attacks'),
                              ([dict(hit,hp_after=0)],'conflicting_hp')):
            ambiguous, = extract(records,dict(observed_attack_damage=cases))
            self.assertIsNone(ambiguous['source'])
            self.assertEqual(reason,ambiguous['evidence'])

    def test_transient_offer_and_verified_decision_window(self):
        """Changing the active cache before the decision cannot imply a skipped shot."""
        reader = LOG.EQUIPMENT
        replay = reader.Replay([])
        offer = dict(seq=5,ability='StandardShot',input=True,code='AA_Success')
        replay.active[3] = {4:reader.Binding({},offer,20,None)}
        replay.observe_ready(1,19)
        self.assertFalse(replay.first_ready)
        replay.observe_ready(2,20)
        replay.observe_ready(3,21)
        for first in (None,replay.first_ready[5]):
            context = reader.missing_evaluation(offer,first)
            self.assertEqual('current_target_and_weapon',context['prerequisite'])
            self.assertEqual('no_linked_assessment' if first else 'no_observed_decision_with_offer',
                             context['evidence'])
            line, = reader.missing_lines([dict(offer,evaluation_context=context)]*2)
            self.assertIn('states=2',line)
        self.assertEqual(2,replay.first_ready[5])
