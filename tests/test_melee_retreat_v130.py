"""#452. Run the actual melee forecasts and last-soldier selection with controlled native inputs."""
import unittest
from unittest.mock import Mock

import test_last_melee_v111 as melee
import test_melee_replies_v129 as replies
from test_aid_timing import ref, soldier


class AdvantageTests(unittest.TestCase):
    """Check both ends of a range against the unit's effective health."""

    def setUp(self):
        """Two separate possible hits for 3–4 after the selected foe is removed."""
        self.c = replies.ReplyTests()
        self.c.setUp()
        self.c.foe(50, x=9)
        for key in (51, 52):
            self.c.foe(key).strike.hit.EffectDamageValue = replies.part(3, plus=50)

    def test_thresholds(self):
        """No probabilities are inferred for a total of 6–8."""
        for hp, expected in ((6, 2), (7, 1), (8, 1), (9, 0)):
            with self.subTest(hp=hp):
                t = self.c.forecast(hp=hp)
                self.assertEqual('6,8,2,0,' + str(expected), t.DescribeBand(t.OtherBand))
                self.assertEqual(expected, t.RetreatAdvantage())

    def test_require_strict_separation(self):
        """Even a nonlethal retreat can overlap the range after a successful finisher."""
        e = self.c.foe(53, x=17, damage=5)
        e.strike.GetMyTemplate().AbilityCosts[0].iNumPoints = 2
        for high, expected in ((5, 1), (6, 0), (7, 0)):
            with self.subTest(high=high):
                e.strike.hit.EffectDamageValue = replies.part(high)
                t = self.c.forecast()
                self.assertEqual(high, t.MoveBand.High)
                self.assertEqual(expected, t.RetreatAdvantage())

    def test_incomplete_even_with_two_proven_hits(self):
        """Unknown access at either endpoint, including the selected enemy, blocks the switch."""
        e = self.c.foe(53, x=20)
        e.cache = None
        for x, target in ((20, 50), (6, 50), (6, 53)):
            with self.subTest(x=x, target=target):
                e.TileLocation.X = x
                t = self.c.forecast(target=target)
                self.assertGreaterEqual(t.OtherBand.Hits, 2)
                self.assertEqual(0, t.RetreatAdvantage())

    def test_single_attacker_is_left_to_existing_ranking(self):
        """Duplicate visibility cannot turn one survivor into two."""
        self.c.visible.pop()
        self.c.visible.AddItem(ref(51))
        t = self.c.forecast(hp=3)
        self.assertEqual('3,4,1,0,2', t.DescribeBand(t.OtherBand))
        self.assertEqual(0, t.RetreatAdvantage())


class RetreatTests(unittest.TestCase):
    """Exercise the actual MakeDecision selection blocks, before native dispatch."""

    STRIKE = (False, [], 65, '', '')
    MOVE = (True, [10, 13, 16], 60, 'mission', 'route')

    def setUp(self):
        """Reproduce the v129 finisher from #452 with two additional visible attackers."""
        self.case = case = melee.LastMeleeTests()
        case.setUp()
        self.f = f = case.f
        case.primary.Ammo = 2
        f.enemy.TileLocation = 12
        f.own.GetCurrentStat = {'hp':5, 'shield':2}.__getitem__
        f.planner.GetMeleeThreatReach = lambda e,*_: 2.5 if e.ObjectID == 50 else 6.5
        f.planner.PoisonMeleeHit = lambda *_: 4
        f.risks[16] = 10
        f.planner.ExposureRisk = lambda u,t,known,*_: f.risks[t] if known.Find("ObjectID",50) != -1 else 12
        self.c = c = replies.ReplyTests()
        c.setUp()
        target = c.foe(50, x=12, damage=3)
        target.strike.GetMyTemplate().AbilityCosts[0].iNumPoints = 2
        self.peers = []
        for key, x in ((55, 6), (56, 7)):
            peer = soldier(key, x)
            peer.bRemovedFromPlay = False
            peer.IsMeleeOnly = lambda: True
            f.objects[key] = peer
            f.visible.AddItem(ref(key))
            f.known.append(ref(key))
            self.peers.append(c.foe(key, x=x))
        f.t.NewReplyForecast = Mock(side_effect=c.for_controller)
        # Reject a fictitious reload even if the ordinary action guard is otherwise permissive.
        f.t.CanUseAction = Mock(side_effect=lambda u,a,i: a is f.action and i == 0)
        f.t.CanUseMove = Mock(return_value=True)

    def choose(self, attack=65, **changes):
        """Give the current action a five-point lead over the retained ordinary route."""
        return self.case.choose(attack=attack, move=60, **changes)

    def test_loaded_finisher_keeps_the_exact_route(self):
        """8 > 7 after the kill. The original attack, movement and score must be rechecked."""
        self.assertEqual(self.MOVE, self.choose())
        f = self.f
        self.assertEqual((1, 0, 0, 1), (f.t.FinishChance, f.t.MoveReplies, f.t.StrikeReplies, f.t.RemainingAP))
        self.assertEqual((60, 47, 10, 12), (f.t.OriginRisk, f.t.PeakRisk, f.t.EndRisk, f.t.ExpectedRisk))
        self.assertIn('reason=escape_melee_sum', f.markers[0][1])
        self.assertIn('move=0,0,0,0,0 strike=11,11,3,0,2 after_kill=8,8,2,0,2', f.markers[1][1])
        self.assertEqual((2, 2), (f.t.CanUseAction.call_count, f.t.CanUseMove.call_count))
        f.t.NewReplyForecast.assert_called_once_with()
        for e in self.peers:
            self.assertEqual(1, e.cache.BuildPathToTile.call_count)
        self.assertEqual(['standard','standard'], f.own.ActionPoints)
        self.assertEqual(2, self.case.primary.Ammo)

    def test_possible_lethal_roll_has_distinct_reason(self):
        """The high total reaches HP plus shield and the retreat avoids even the low total."""
        for e in self.peers:
            e.strike.hit.EffectDamageValue = replies.part(3, plus=50)
        self.assertEqual(self.MOVE, self.choose())
        self.assertIn('reason=escape_melee_risk', self.f.markers[0][1])
        self.assertIn('after_kill=6,8,2,0,1', self.f.markers[1][1])

    def test_armor_prevents_lethal_total(self):
        """Mitigate both replies before comparing with HP plus shield."""
        self.f.own.GetArmorMitigationForUnitFlag = lambda: 1
        self.assertEqual(self.STRIKE, self.choose())
        self.assertIn('strike=8,8,3,0,2 after_kill=6,6,2,0,0', self.f.markers[1][1])

    def test_killing_target_removes_the_lethal_reply(self):
        """The post-kill band alone no longer reaches seven."""
        self.peers[0].strike.hit.EffectDamageValue = replies.part(1)
        self.assertEqual(self.STRIKE, self.choose())
        self.assertIn('strike=8,8,3,0,2 after_kill=5,5,2,0,0', self.f.markers[1][1])

    def test_blocked_approach_is_incomplete(self):
        """An unconfirmed approach by one of the two peers must not count as a hit."""
        self.peers[0].cache.BuildPathToTile = Mock(return_value=False)
        self.assertEqual(self.STRIKE, self.choose())
        self.assertIn('after_kill=4,4,1,1,-1', self.f.markers[1][1])

    def test_lethal_at_both_positions(self):
        """Moving still allows eight points of melee damage."""
        for x, e in zip((14, 15), self.peers):
            e.TileLocation.X = self.f.objects[e.ObjectID].TileLocation = x
        self.assertEqual(self.STRIKE, self.choose())
        self.assertIn('move=8,8,2,0,2', self.f.markers[1][1])

    def test_high_intermediate_risk(self):
        """An attractive endpoint cannot override the risk of getting there."""
        self.f.risks[13] = 61
        self.assertEqual(self.STRIKE, self.choose())
        self.assertEqual('keep_ranking', self.f.t.Reason)

    def test_lethal_ranged_reply_at_retreat(self):
        """A mixed attacker could still shoot the mover even outside its melee reach."""
        self.peers[0].IsMeleeOnly = self.f.objects[55].IsMeleeOnly = lambda: False
        self.f.flank.EstimateStandingShotDamage = lambda s,e,d,*_: 7 if d == 16 else 0
        self.assertEqual(self.STRIKE, self.choose())
        self.assertEqual(1, self.f.t.MoveReplies)
        self.assertIn('move=0,0,0,0,0', self.f.markers[1][1])

    def test_active_link(self):
        """A likely elimination with an active control benefit keeps priority."""
        self.case.effects = (1, 0)
        self.assertEqual(self.STRIKE, self.choose())

    def test_urgent_objective(self):
        """An urgent mission decision never calls the new comparison."""
        self.assertEqual(self.STRIKE, self.choose(bAnyReadyObjective=True))
        self.f.t.NewReplyForecast.assert_not_called()

    def test_score_gap_and_other_threats(self):
        """Check the existing 12-point limit, exposure bound and single lethal reply veto."""
        self.assertEqual((False, [], 73, '', ''), self.choose(attack=73))
        t = self.f.t
        t.ShotScoreBefore = 72
        self.assertTrue(t.RankMelee())
        t.MoveReplies = 1
        self.assertFalse(t.RankMelee())
        t.MoveReplies = 0
        t.EndRisk = t.ExpectedRisk
        self.assertFalse(t.RankMelee())

    def test_recording_disabled(self):
        """A recorder must not be needed to retrieve the stored comparison."""
        self.f.t.MissionRecorder = None
        self.assertEqual(self.MOVE, self.choose())
        self.assertFalse(self.f.markers)

    def test_move_recheck_veto(self):
        """Losing movement legality preserves the original attack."""
        self.f.t.CanUseMove = Mock(side_effect=[True, False])
        self.assertEqual(self.STRIKE, self.choose())
        self.assertEqual('recheck_failed', self.f.t.Reason)

    def test_attack_recheck_veto(self):
        """The movement comparison still requires the retained attack to be usable."""
        self.f.t.CanUseAction = Mock(side_effect=[True, False])
        self.assertEqual(self.STRIKE, self.choose())
        self.assertEqual('recheck_failed', self.f.t.Reason)

    def test_stale_history(self):
        """A changed frame between evaluation and selection cancels the entire pass."""
        def update_history(*args):
            """Advance the controller's epoch during the last step of the real comparison."""
            result = evaluate(*args)
            self.f.current += 1
            return result
        forecast = self.c.for_controller()
        evaluate = forecast.Evaluate
        forecast.Evaluate = update_history
        self.f.t.NewReplyForecast = lambda: forecast
        self.assertIsNone(self.choose())
        self.assertTrue(self.f.t.bStaleMelee)
        self.assertEqual('recheck_failed', self.f.t.Reason)
        self.assertFalse(any(k == 'last_soldier_melee' for k,_ in self.f.markers))

    def test_paid_reload_keeps_move_first(self):
        """When both paid orders are available, recommend the verified move first."""
        self.case.primary.Ammo = 0
        self.f.t.CanUseAction = Mock(return_value=True)
        self.assertEqual(self.MOVE, self.choose())
        self.assertTrue(self.f.t.bMoveThenReload and self.f.t.bReloadThenMove)
        self.assertFalse(self.f.t.bReloadFirst)
        self.assertIs(self.case.reload_offer, self.f.t.CanUseAction.call_args.args[1])

    def test_paid_reload_rechecked_after_move_proposal(self):
        """A projected paid refill is still checked and may veto the combination."""
        self.case.primary.Ammo = 0
        self.assertEqual(self.STRIKE, self.choose())
        self.assertTrue(self.f.t.bMoveThenReload)
        self.assertEqual('recheck_failed', self.f.t.Reason)
        self.assertIs(self.case.reload_offer, self.f.t.CanUseAction.call_args.args[1])

    def test_free_reload_still_first(self):
        """A verified free reload remains the only order selected on this pass."""
        self.case.primary.Ammo = 0
        self.case.refill.GetMyTemplate().AbilityCosts[0] = self.case.reloads.cost(free=True)
        self.f.t.CanUseAction = Mock(return_value=True)
        self.assertEqual((False, [], 35, '', ''), self.choose())
        self.assertTrue(self.f.t.bReloadFirst)
        self.assertIs(self.case.reload_offer, self.f.t.CanUseAction.call_args.args[1])
