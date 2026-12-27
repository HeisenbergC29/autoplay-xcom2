"""#534. Use the actual installed chain, path scan, last shooter and deferred marker on one shared actor."""
from copy import copy, deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock, patch

import test_aid_choice_v140 as orders
import test_last_soldier as last
import test_pull_approach_v150 as paths
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
import test_pull_bind_v147 as prior
from test_pull_geometry_v148 import tile

reader = LOG.EVIDENCE


class LastPullTests(TestCase):
    """Connect the existing native doubles without importing a second copy of their test suites."""

    def setUp(self):
        """One disoriented-scenario rifle preview, a lethal firing lane and a renamed Viper chain."""
        self.route = a = paths.ApproachTests()
        a.setUp()
        self.world = g = a.t
        self.view, self.actor = g.view, a.s
        self.last = f = last.LastSoldierTests()
        f.setUp()
        self.option = t = f.t
        f.current = g.index
        f.hazards = []
        t.own = f.own = a.s
        a.s.hp = 3
        a.s.NumActionPoints = lambda kind='standard': a.s.ActionPoints.count(kind)
        f.two_points()
        g.f.h.members = t.Members = [a.s]
        f.objects[12] = a.s
        for item in (f.objects[105], f.shot, f.item):
            item.OwnerStateObject = a.s.GetReference()
        f.chance, f.crit, f.stats['hp'] = 54, 0, 8
        f.enemy.IsMeleeOnly = lambda: False
        f.flank.EstimateStandingShotDamage = lambda actor, enemy, pos, *_: 4 if pos == actor.TileLocation else 0
        self.risk = [60, 25, 15]
        f.planner.ThreatRiskAtTile = lambda actor, enemy, pos, *_: self.risk[t.route.index(pos)]
        t.XWORLD = a.w
        self.path(36, 31)

    def path(self, start, end):
        """Give the retained native blue route one intermediate tile and a test destination."""
        self.actor.TileLocation = tile(start)
        self.actor.tiles = [tile(end)]
        self.option.route = UCArray([tile(start), tile((start+end)//2), tile(end)])

    def decide(self, **changes):
        """Run MakeDecision capture and winner selection with both original scores from D47."""
        return last.controller_decision(self.option, FocusHistoryIndex=self.world.index,
            PullView=self.view, ShotScore=24.44, Score=20.7781, **changes)

    def report(self, details=None, revision='v152', choice='kind=action|unit=12|target=50|accepted=True'):
        """Process the real deferred marker after an independent chosen event, as in Gas Station."""
        if details is None:
            (kind, details), = self.last.markers
            self.assertEqual('last_soldier', kind)
        rows = [record(1, 'start', 'revision=mission-report-' + revision),
                record(2, 'decision', f'turn=14|history={self.world.index}'),
                record(3, 'chosen', choice), record(4, 'marker', 'kind=last_soldier|details=' + details)]
        return prior.AidChainTests.analyze('\n'.join(rows))

    def test_direct_control(self):
        """A 60 to 15 route fails the absolute gain after applying the direct 58.5 floor."""
        self.assertFalse(self.decide()[0])
        self.assertEqual('insufficient_relief', self.option.Reason)
        self.assertEqual((60, 58.5, 0.35), (self.option.OriginRisk, self.option.EndRisk, self.option.RequiredReduction))
        row, summary = self.report()
        end = row['last_soldier']['end']
        self.assertEqual((15, 58.5, 21, True), (end['ordinary'], end['floor'], end['enemy'], end['bind_line']))
        self.assertIn('bind_source=21', summary)

    def test_after_move_and_shared_budget(self):
        """Reject 45 to 35.1 on relative gain alone and reuse the exact two ranked positions."""
        self.path(41, 36)
        self.risk[0] = 45
        self.world.rank(tile(36), 99, 4)
        self.assertEqual(2, len(self.view.Positions))
        with patch.object(self.view, 'MovementValue', side_effect=AssertionError('repeated lane')):
            self.assertFalse(self.decide()[0])
        self.assertEqual(24, self.route.solver.call_count)
        self.assertEqual('insufficient_relief', self.option.Reason)
        review = self.report()[0]['last_soldier']
        self.assertEqual((45, 15, 99), (review['origin']['ordinary'], review['end']['ordinary'],
                                       self.view.Positions[0].Ordinary))
        self.assertAlmostEqual(35.1, review['after'])
        self.assertEqual('bind_possible', review['end']['after_move'])

    def test_escape_shot_still_bound(self):
        """The numerical 60 to 35.1 gain and escape from gunfire still leave a witnessed Bind."""
        self.path(41, 36)
        self.assertFalse(self.decide()[0])
        self.assertEqual(('bind_remains', 1, 21), (self.option.Reason, self.option.Escaped, self.option.BindReply))
        self.assertIn('bind_remains', self.report()[1])
        self.submit_shot()

    def submit_shot(self):
        """Send the sole retained player shot only after the real target, turn and owner checks."""
        g, t = self.world, self.option
        rules = g.world.rules
        self.last.shot.ObjectID = 40
        g.f.objects[40] = self.last.shot
        live = orders.offer(40, 50)
        self.route.fixture.actions[:] = [live]
        guard = orders.orders.comparison(g.world, XCOMHISTORY=g.f.h, TACTICALRULES=rules,
            Squad=NS(IsLocalSoldier=lambda actor, player: actor.GetAssociatedPlayerID() == player))
        timing = NS(self=t, PullView=self.view, MatchesOrder=lambda *_: False, XCOMHISTORY=g.f.h,
                    TACTICALRULES=rules, WorldInfo=NS(Pauser=None), IsCurrentAidDecision=t.IsCurrentAidDecision,
                    MissionRecorder=None, DetonationCaptureFrame=t.DetonationCaptureFrame, FMax=max)
        case = NS(before=deepcopy(self.last.action), order=(False, self.actor, 0, 24.44, UCArray(), None),
                  index=g.index, t=timing, map=guard, pawn=timing.WorldInfo, move=Mock(), cast=Mock())
        for obj, key, value in ((self.actor, 'GetAssociatedPlayerID', lambda: 2),
                                (live, 'AvailableCode', 'AA_NoTargets'),
                                (live.AvailableTargets[0], 'PrimaryTarget', last.ref(21)),
                                (self.last.shot, 'OwnerStateObject', last.ref(21))):
            with self.subTest(field=key), patch.object(obj, key, value):
                orders.submission(case)
                case.cast.assert_not_called()
        orders.submission(case)
        case.cast.assert_called_once_with(case.before, 0, [])
        case.move.assert_not_called()

    def test_escape_from_both(self):
        """A reduced control floor permits a genuine lethal escape even when ordinary risks tie."""
        self.path(31, 41)
        self.risk[:] = [15, 15, 15]
        move, path, *_ = self.decide()
        self.assertTrue(move)
        self.assertEqual((58.5, 15, 'escape_lethal_reply'),
                         (self.option.OriginRisk, self.option.EndRisk, self.option.Reason))
        self.assertEqual([], self.view.ComparedMovers)
        self.assertEqual(12, self.view.RetreatMoverID)
        execute = self.world.dispatcher(path)
        with patch.object(self.actor, 'GetAssociatedPlayerID', lambda: 2):
            execute()
        with patch.object(self.world.f.objects[105], 'OwnerStateObject', last.ref(21)):
            execute()
        self.world.send.assert_not_called()
        execute()
        self.world.send.assert_called_once()
        self.assertIs(self.actor, self.world.send.call_args.args[0])
        self.assertEqual(path, self.world.send.call_args.args[1])
        self.assertEqual((tile(20), tile(31)), (self.route.e.TileLocation, self.actor.TileLocation))
        row, summary = self.report(choice='kind=move|unit=12|move_planner=mission|x=41|y=20|z=1|accepted=True')
        self.assertTrue(row['last_soldier']['prefer_move'])
        self.assertNotEqual('matched_result', row['status'])
        self.assertIn('after_move=unconfirmed', summary)

    def test_no_escape_credit_from_empty_scan(self):
        """An absent route and a blocked angle cannot on their own earn escape credit."""
        self.path(31, 32)
        self.route.w.walls.add((32, 20, 1))
        self.route.paths.clear()
        self.last.flank.EstimateStandingShotDamage = lambda *_: 0
        self.assertFalse(self.decide()[0])
        self.assertEqual('no_lethal_reply_removed', self.option.Reason)
        end = self.report()[0]['last_soldier']['end']
        self.assertEqual(('blocked', 'unconfirmed', False), (end['sight'], end['after_move'], end['bind_line']))
        self.assertAlmostEqual(58.5 * 0.35, end['floor'])
        self.assertEqual(24, self.route.solver.call_count)

    def test_displacement_only(self):
        """A pull without an installed Bind keeps its own weight and does not invent a control veto."""
        self.view.Lanes[0].BindRange = 0
        self.view.Lanes[0].BindID = 0
        self.assertTrue(self.decide()[0])
        end = self.report()[0]['last_soldier']['end']
        self.assertEqual(('pull_only', 12, 15, 0), (end['landing'], end['floor'], end['adjusted'], self.option.BindReply))

    def test_intermediate_veto_d47(self):
        """Show the exact offending direction, even when only a later tile would have been safe."""
        self.risk[:] = [11.4289, 8, 0]
        self.last.known.append(last.ref(21))
        self.last.objects[21] = self.route.e
        ordinary = self.last.planner.ThreatRiskAtTile
        self.last.planner.ThreatRiskAtTile = lambda s, e, p, *args: (
            [1, 9, 0][self.option.route.index(p)] if e is self.route.e else ordinary(s, e, p))
        self.assertFalse(self.decide()[0])
        self.assertFalse(self.view.Positions)
        self.route.solver.assert_not_called()
        row, summary = self.report()
        veto = row['last_soldier']
        self.assertEqual(('new_exposure', 1, 21, 11.4289, None, None),
                         tuple(veto[k] for k in ('reason', 'stop_step', 'stop_source', 'before', 'ordinary_peak', 'after')))
        self.assertIn('step=1 source=21', summary)
        self.assertNotIn('last_soldier', self.report(revision='v151')[0])

    def test_hazard_and_missing_snapshot(self):
        """On the ranged entry point, preserve both an early hazard and measured zero without a pull view."""
        t = self.option
        t.Path = t.route
        self.last.hazards.append(t.route[-1])
        self.assertFalse(t.PriceRoute(self.actor, self.last.action, self.world.index))
        self.assertEqual(('route_hazard', 2, 0, -1), (t.Reason, t.StopStep, t.StopSource, t.EndRisk))
        self.assertIn('stop_step=2 stop_source=0', t.DescribeRetreat())
        self.last.hazards.clear()
        self.risk[2] = 0
        self.view = None
        self.assertTrue(self.decide()[0])
        row = self.report()[0]['last_soldier']
        self.assertEqual(('unavailable', 0, 25), (row['gate'], row['after'], row['ordinary_peak']))
        t.bMelee = True
        self.assertEqual('', t.DescribeRetreat())

    def test_other_mover_and_epoch(self):
        """Never reuse a different actor's tile rows. Invalidate either endpoint on an owner or frame change."""
        v, s, h = self.view, self.actor, self.world.index
        self.assertTrue(v.BeginMovement(self.world.f.source, False))
        v.MovementRisk(self.world.f.source, tile(41), 71)
        self.assertTrue(v.PriceRetreat(s, h, tile(31), 60, 15))
        self.assertEqual((12, 12, 2), (v.MoverID, v.RetreatMoverID, len(v.Positions)))
        self.assertEqual(24, self.route.solver.call_count)
        self.assertFalse(v.PriceRetreat(s, h + 1, tile(31), 60, 15))
        self.assertFalse(v.PriceRetreat(s, h, s.TileLocation, 60, 15))
        self.assertFalse(v.PriceRetreat(s, h, tile(31), 60, -1))
        with patch.object(s, 'GetAssociatedPlayerID', lambda: 2):
            self.assertFalse(v.PriceRetreat(s, h, tile(31), 60, 15))
        self.world.f.h.frames[-1] = object()
        self.assertIsNone(self.decide())
        self.assertEqual((0, 'incomplete', 'unverified_pull'), (v.RetreatMoverID, self.option.PullGate, self.option.Reason))

    def test_scan_invalidated_at_destination(self):
        """Changing the map in a read of the second endpoint cannot publish a partial pair."""
        self.path(31, 41)
        read = self.route.build
        def rebuild(*args):
            """Replace the world data only once a solver probe is needed."""
            self.route.w.NumRebuilds += 1
            return read(*args)
        self.route.solver.side_effect = rebuild
        self.assertIsNone(self.decide())
        self.assertEqual((0, 1, 1), (self.view.RetreatMoverID, len(self.view.Positions), self.route.solver.call_count))

    def test_second_actor_and_urgent_priority(self):
        """An available partner or urgent objective precludes this entire comparison."""
        self.option.Members.append(self.world.f.other)
        self.assertFalse(self.decide()[0])
        self.assertFalse(self.last.markers)
        self.option.Members.pop()
        self.assertFalse(self.decide(bAnyReadyObjective=True)[0])
        self.assertEqual('priority', self.option.Reason)
        self.assertFalse(self.view.Positions)

    def test_distinct_bind_source(self):
        """A stronger uncertain floor must not hide another enemy's witnessed post-move Bind."""
        v = self.view
        extra = copy(v.Lanes[0])
        extra.EnemyID, extra.AbilityID = 22, 111
        v.Lanes.append(extra)
        def price(lane, enemy, actor, pos):
            """Provide the independent outputs of two lanes with differing impact and line evidence."""
            v.LastLanding, v.LastFuture = 'not_checked', 'unconfirmed'
            v.LastImpact, v.LastApproach = 'not_applicable', 'not_checked'
            v.LastSight = 'too_far'
            if pos == actor.TileLocation:
                return 0
            if lane.EnemyID == 22:
                v.LastSight, v.LastLanding = 'blocked', 'bind_possible'
                v.LastImpact = 'preview,3,0,0,0,3,3,0,100,1,1,1'
                return 25.2
            v.LastFuture, v.LastImpact = 'bind_possible', 'preview_unknown'
            return 21.6
        with patch.object(v, 'MovementValue', price):
            self.assertFalse(self.decide()[0])
        review = self.report()[0]['last_soldier']
        self.assertEqual((22, 21, 'bind_remains', 25.2),
                         (review['end']['enemy'], review['bind_source'], review['reason'], review['after']))

    def test_compact_evidence(self):
        """Unit-check the serialized samples, arithmetic, frame and contradictory or duplicate markers."""
        v, s, h = self.view, self.actor, self.world.index
        self.assertTrue(v.PriceRetreat(s, h, tile(31), 60, 15))
        compact = v.RetreatPosition(15, v.Positions[1])
        self.assertEqual('15,58.5,21,101,projected,bind_possible,not_checked,preview,3,0,0,-1,2,3,25,25,1,3,2',
                         compact)
        self.assertEqual(58.5, reader.retreat_price(compact, 'end', 12, 58.5)['adjusted'])
        for bad in (compact.replace('58.5', 'nan'), compact.replace('25,25', '25,0'),
                    compact.replace('not_checked', 'bind_possible'), compact.replace('21,101', '12,101')):
            self.assertIsNone(reader.retreat_price(bad, 'end', 12, 58.5))
        self.assertFalse(self.decide()[0])
        marker = dict(seq=4, details=self.last.markers[0][1])
        fields = reader.detail_fields(marker)
        self.assertEqual(21, reader.retreat_pair(fields, 12, 60, 58.5)['bind_source'])
        self.assertIsNone(reader.last_retreat([marker, marker], h, 2))
        self.assertIsNone(reader.last_retreat([marker], h+1, 2))
        self.assertIsNone(reader.last_retreat([marker], h, 4))
        for wrong in (dict(bind_reply='0'), dict(risk_after='-1'), dict(risk_after='inf'),
                      dict(stop_source='21'), dict(prefer_move='True'), dict(price_before='x')):
            mangled = dict(marker, details=' '.join(f'{k}={v}' for k, v in (fields | wrong).items()))
            self.assertIsNone(reader.last_retreat([mangled], h, 2), wrong)
