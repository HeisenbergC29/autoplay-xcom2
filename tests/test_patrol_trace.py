"""Cross-check movement paths, native endpoints and patrol sightings in public ZIP reports."""
import unittest

from tools import mission_evidence as evidence
from test_mission_evidence_v101 import D1, END, MOVE, RESULT, START, cli, render


PLAN = 'p/-1,3,1/3,5,0/4,5,0'
FIELD = 'marker|kind=tile_contact|details=unit=7 history=10 tile=4,5,0 band=1 landing_viewer=24 route='
ORDER = MOVE + '|path_tiles=3|planned_route=' + PLAN
ACTOR = 'move_actor|source=7|ability_id=15|history=12|x=4|y=5|z=0|context_route='
ALERT = 'red_alert_evidence|observer=24|history=14|source=7|analyzed_history=13|known_before=True'


class PatrolTrace(unittest.TestCase):
    """Controller, native movement and subsequent AI reports have independent clocks."""

    def test_path_limits_and_unknown_context(self):
        """Refuse partial XYZ, integer overflow, excess length and repeated actor evidence."""
        for bad in (None, 'missing', 'p/0,0,0', 'p/0,0/0,1,1', 'p' + '/0,1,2' * 49,
                    'p/1,1,0/2,1,2147483648'):
            self.assertIsNone(evidence.read_xyz_route(bad))
        self.assertEqual([-1, 3, 1], evidence.read_xyz_route(PLAN)[0])
        decision = dict(planned_route=PLAN, x=4, y=5, z=0, path_tiles=3)
        self.assertEqual('ambiguous', evidence.movement_review(decision, [{}, {}], [])['context_reason'])
        decision['path_tiles'] = 1
        self.assertEqual('invalid', evidence.movement_review(decision, [], [])['plan_reason'])

    def test_zip_interruption_and_change_of_position(self):
        """A different path, an early endpoint and two alerts must remain independent observations."""
        alternate = PLAN.replace('3,5,0', '3,5,1')
        entries = [D1, FIELD + alternate, FIELD + PLAN, ORDER,
                   ACTOR.replace('history=12', 'history=11').replace('x=4', 'x=2') + alternate,
                   ACTOR.replace('x=4', 'x=3') + alternate,
                   RESULT + '|ability_id=15', ALERT.replace('observer=24','observer=25').replace('history=13','history=11'),
                   ALERT, ACTOR.replace('history=12','history=19') + PLAN,
                   ALERT.replace('history=14','history=22').replace('history=13','history=20'),
                   'phase|phase=autoplay|history=24|history_drained=23|turn=1', 'marker|kind=autoplay_stop', END]
        _, data = cli(render([(0, START.replace('101','202'))] + [(1, row) for row in entries]))
        review = data['sessions'][0]['decision_evidence']['decisions'][0]['movement_review']
        self.assertEqual('different', review['path_comparison'])
        self.assertEqual('24', review['forecast']['landing_viewer'])
        self.assertFalse(review['endpoint_matches'])
        self.assertEqual([[2, 5, 0], [3, 5, 0]], [p['tile'] for p in review['recorded_positions']])
        self.assertEqual('later_move', review['alerts']['status'])
        self.assertEqual([(25,'movement'), (24,'later')],
                         [(r['observer'],r['phase']) for r in review['alerts']['observations']])
