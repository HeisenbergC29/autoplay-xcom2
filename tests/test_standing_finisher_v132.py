"""#456. Run the two attack previews, visible replies and final controller choice on native doubles."""
from itertools import product
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_last_soldier as last
import test_melee_retreat_v130 as retreat
import test_standing_shot_v131 as scan
from test_aid_timing import ref
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from uc_math import load_uc_function


class StandingFinisherTests(unittest.TestCase):
    """Reproduce the v131 observation with a real same-target shot in the current rules cache."""

    def prepare(self, reverse=False, original=False, peak=21, score=64, recording=True):
        """Install the stock costs and previews, then bind the retained native slot from the scan."""
        self.x = x = retreat.RetreatTests()
        x.setUp()
        self.f = f = x.f
        self.t = t = f.t
        self.gun = gun = x.case.primary
        self.r = r = last.LastSoldierTests()
        r.setUp()
        gun.GetMyTemplate = lambda: r.weapon
        gun.HasLoadedAmmo = lambda: False
        r.item = gun
        r.shot.SourceWeapon = ref(gun.ObjectID)
        r.shot.ObjectID = 120
        r.action.AbilityObjectRef = ref(120)
        r.shot.GetMyTemplateName = lambda: 'RenamedShot'
        r.chance, r.crit, r.low, r.high = 100, 0, 5, 7
        self.ammo = NS(Class='X2AbilityCost_Ammo', CanAfford=Mock(
            side_effect=lambda a,u: 'AA_Success' if gun.Ammo > 0 else 'AA_CannotAfford_AmmoCost'))
        r.template.AbilityCosts.AddItem(self.ammo)
        f.objects[120] = r.shot
        f.shot.GetMyTemplateName = lambda: 'RenamedStrike'
        f.shot.ObjectID = 40
        r.t.XCOMHISTORY = t.XCOMHISTORY
        t.NewStandingPreview = Mock(return_value=r.t)
        t.X2AbilityCost_Ammo = lambda cost: cost if cost is self.ammo else None
        t.Abs = abs
        t.APX_SquadPlanner.UnsupportedOpeningPenaltyForAction = Mock(return_value=0)
        f.planner.ApplyConstructiveSoftPenalty = load_uc_function(last.MISSION, 'ApplyConstructiveSoftPenalty')
        if not original:
            f.risks.update({10:18, 13:peak, 16:14, 9:25, 8:32, 7:50, 6:68})
            f.planner.ExposureRisk = lambda u,tile,known,*_: (
                f.risks[tile] if known.Find("ObjectID",50) != -1 else (55 if tile == 6 else 12))
            x.case.attack = [10,9,8,7,6]
            for key, pos in ((50,5), (55,1), (56,2)):
                f.objects[key].TileLocation = pos
                x.c.f.objects[key].TileLocation.X = pos
        self.uses = UCArray()
        driver = scan.controller(NS(history=t.XCOMHISTORY), self.uses)
        driver.IsCurrentAidDecision = t.IsCurrentAidDecision
        t.XCOMHISTORY.GetGameStateFromHistory.return_value = t.DetonationCaptureFrame
        t.CanUseAction = Mock(side_effect=driver.CanUseAction)
        x.case.offers[:] = [f.action, r.action]
        if reverse:
            x.case.offers.reverse()
            r.action.AvailableTargets.insert(0, NS(PrimaryTarget=ref(55), AdditionalTargets=UCArray()))
        self.slot = int(reverse)
        self.shots = shots = scan.allocate(driver)
        shots.BeginScan(1, NS(UnitObjectRef=ref(1), LastUpdateHistoryIndex=7), 7)
        shots.NoteStrike(40, 0, 50)
        shots.NoteShot(f.own, r.action, self.slot, score, 1.0)
        shots.EndScan(f.action, 0)
        self.assertEqual(120, shots.Selected.AbilityID)
        t.TACTICALRULES.GetGameRulesCache_Unit = Mock(side_effect=x.case.cache)
        t.RoutePeak = Mock(side_effect=t.RoutePeak)
        if not recording:
            t.MissionRecorder = None

    def choose(self, **changes):
        """Return the controller's route, score, native action and target index before dispatch."""
        return self.x.choose(UnitShots=self.shots, with_order=True, **changes)

    def verify_submission(self, choice):
        """Run the actual ordinary submission fragment once against the native activation double."""
        start = last.DECISION.index("SubmittedContext = class'XComGameStateContext_Ability'.static.")
        end = last.DECISION.index("if (bSuccess && bRoutineOverwatchHold)", start)
        issue = Mock()
        record = Mock()
        env = dict(XComGameStateContext_Ability=NS(ActivateAbility_ReturnContext=issue),
                   bCaptureRoutineArm=False, bEntryDelay=False, BestUnit=self.f.own, BestAction=choice[5],
                   BestTargetIndex=choice[6], BestLocations=UCArray(), RecordAction=record)
        compile_fragment('Submit', '', last.adapt(last.DECISION[start:end]), env)()
        issue.assert_called_once_with(self.r.action, self.slot, [])
        record.assert_called_once_with(self.f.own, self.r.action, self.slot)

    def test_controlled_orders(self):
        """Both slot orders and recorder settings must agree on each of the four v131 rows."""
        for peak, original, route in ((21,False,True), (16,False,True), (21,False,False), (47,True,True)):
            for reverse, recording in product((False,True), repeat=2):
                with self.subTest(peak=peak, route=route, slot=int(reverse), recording=recording):
                    self.prepare(reverse, original, peak, recording=recording)
                    choice = self.choose(bCandidateMove=route)
                    t = self.t
                    self.assertEqual((1,1,103,100), (t.FinishChance, t.StandingFinish, t.RawAim, self.r.t.RawAim))
                    self.assertEqual((10, ['standard','standard'], 2),
                                     (self.f.own.TileLocation, self.f.own.ActionPoints, self.gun.Ammo))
                    t.TACTICALRULES.GetGameRulesCache_Unit.assert_called_once()
                    t.NewStandingPreview.assert_called_once()
                    t.NewReplyForecast.assert_called_once()
                    self.ammo.CanAfford.assert_called_once_with(self.r.shot, self.f.own)
                    self.assertEqual(2 if route else 1, t.RoutePeak.call_count)
                    self.assertEqual(2 if recording else 0, len(self.f.markers))
                    if original:
                        self.assertEqual(self.x.MOVE, choice[:5])
                        self.assertEqual('escape_melee_sum', t.Reason)
                        self.assertFalse(t.bStandingChosen)
                        continue
                    self.assertEqual((False, [], 64, '', ''), choice[:5])
                    self.assertIs(self.r.action, choice[5])
                    self.assertEqual(self.slot, choice[6])
                    self.verify_submission(choice)
                    self.assertEqual('safer_standing_finish', t.Reason)
                    self.assertIn('origin=0,0,0,0,0', t.ReplyForecast.Describe())
                    self.assertIn('after_kill=8,8,2,0,2', t.ReplyForecast.Describe())
                    if not route:
                        t.CanUseMove.assert_not_called()
                        self.assertIn('move=unavailable', t.ReplyForecast.Describe())
                        self.assertEqual((-1,-1,-1), (t.PeakRisk, t.EndRisk, t.MoveReplies))
                    if recording:
                        self.assertIn('reason=safer_standing_finish', self.f.markers[0][1])
                        self.assertIn('standing_chosen=True', self.f.markers[0][1])

    def assert_strike(self, **changes):
        """Confirm that a rejected alternative did not overwrite any part of the winning order."""
        choice = self.choose(**changes)
        self.assertEqual(self.x.STRIKE, choice[:5])
        self.assertIs(self.f.action, choice[5])
        self.assertEqual(0, choice[6])
        self.assertFalse(self.t.bStandingChosen)

    def test_native_offer(self):
        """Reject a missing or ambiguous offer, wrong identity, extra targets and invalid slots."""
        for problem in ('missing', 'duplicate', 'index', 'target', 'area', 'disabled', 'owner', 'source', 'frame'):
            with self.subTest(problem=problem):
                self.prepare(reverse=True)
                offer = self.r.action
                if problem == 'missing':
                    self.x.case.offers.remove(offer)
                elif problem == 'duplicate':
                    self.x.case.offers.AddItem(offer)
                elif problem == 'index':
                    offer.AvailableTargets.pop()
                elif problem == 'target':
                    offer.AvailableTargets.reverse()
                elif problem == 'area':
                    self.r.target.AdditionalTargets.AddItem(ref(55))
                elif problem == 'disabled':
                    offer.AvailableCode = 'AA_NoTargets'
                elif problem == 'owner':
                    self.r.shot.OwnerStateObject = ref(2)
                elif problem == 'source':
                    self.r.shot.SourceWeapon = ref(71)
                else:
                    self.x.case.epoch = 6
                self.assert_strike()

    def test_cost_and_elimination(self):
        """The native preview must confirm affordability and at least the strike's chance."""
        for problem in ('ammo', 'unaffordable', 'keeps_ap', 'lower_chance', 'low_damage'):
            with self.subTest(problem=problem):
                self.prepare()
                if problem == 'ammo':
                    self.gun.Ammo = 0
                elif problem == 'unaffordable':
                    self.r.template.AbilityCosts[0] = last.reload.ReloadReserveTests.cost(3, consume_all=True)
                elif problem == 'keeps_ap':
                    self.r.template.AbilityCosts[0] = last.reload.ReloadReserveTests.cost(1)
                elif problem == 'lower_chance':
                    self.r.chance = 99
                else:
                    self.r.low = 4
                self.assert_strike()
                self.assertEqual((103, 5, 7, 1), (self.t.RawAim, self.t.Low, self.t.High, self.t.FinishChance))

    def test_score_after_one_opening_adjustment(self):
        """Exactly twelve points is eligible, any larger difference retains the strike."""
        for penalty, expected in ((2,53), (2.1,65)):
            with self.subTest(penalty=penalty):
                self.prepare(score=55)
                opening = self.t.APX_SquadPlanner.UnsupportedOpeningPenaltyForAction
                opening.return_value = penalty
                choice = self.choose(bCandidateMove=False, MissionMoveDiagnostic='reason=no_qualified_route')
                self.assertEqual(expected, choice[2])
                self.assertEqual('planner_rejected', self.t.RouteStatus)
                opening.assert_called_once_with(self.f.own, self.r.action, 0)
                self.t.CanUseMove.assert_not_called()

    def test_origin_hazards_and_priority(self):
        """Missing movement cannot bypass safety, mixed fire, active control or mission gates."""
        for problem in ('blast', 'hazard', 'exposure', 'ranged', 'control', 'deadline', 'objective', 'rejected'):
            with self.subTest(problem=problem):
                self.prepare()
                if problem == 'blast':
                    self.x.case.ready.add(10)
                elif problem == 'hazard':
                    self.f.hazards.add(10)
                elif problem == 'exposure':
                    self.f.risks[10] = 60
                elif problem == 'ranged':
                    self.f.objects[55].IsMeleeOnly = lambda: False
                elif problem == 'control':
                    self.x.case.effects = (1,0)
                elif problem == 'deadline':
                    self.f.planner.HasActiveMissionDeadline = lambda: True
                elif problem == 'rejected':
                    self.t.CanUseMove.return_value = False
                self.assert_strike(bCandidateMove=problem == 'rejected', bAnyReadyObjective=problem == 'objective')
                if problem in ('deadline','objective','rejected'):
                    self.t.NewStandingPreview.assert_not_called()

    def test_unknown_and_removed_sources(self):
        """Unknown paths, one remaining hitter or removal of the only hitter cannot justify a switch."""
        for problem in ('incomplete', 'single', 'target_only'):
            with self.subTest(problem=problem):
                self.prepare()
                if problem == 'incomplete':
                    self.x.peers[0].cache.BuildPathToTile = Mock(return_value=False)
                else:
                    for peer in self.x.peers[:1 if problem == 'single' else 2]:
                        peer.TileLocation.X = self.f.objects[peer.ObjectID].TileLocation = 30
                self.assert_strike()
                if problem == 'incomplete':
                    self.assertIn('after_kill=4,4,1,1,-1', self.t.ReplyForecast.Describe())
                if problem == 'target_only':
                    self.assertIn('after_kill=0,0,0,0,0', self.t.ReplyForecast.Describe())

    def test_uncertain_target_reply(self):
        """A possible eight at the origin must still count if the target may remain alive."""
        self.prepare()
        self.assertEqual(64, self.choose()[2])
        forecast = self.t.ReplyForecast
        forecast.OriginBand.Low = forecast.OriginBand.High = 8
        forecast.OriginBand.Hits = 1
        self.assertTrue(forecast.StandingAdvantage(1))
        self.assertFalse(forecast.StandingAdvantage(0.99))
        forecast.OriginBand.Missing = 1
        self.assertFalse(forecast.StandingAdvantage(1))

    def test_repeat_veto(self):
        """The action limit may be reached after collection and before the final choice."""
        self.prepare(reverse=True)
        self.uses.AddItem(NS(UnitID=1, AbilityID=120, TargetID=50, Count=1))
        self.assert_strike()
        self.assertEqual('recheck_failed', self.t.Reason)
        self.t.CanUseAction.assert_called_with(self.f.own, self.r.action, self.slot)

    def test_strike_lost(self):
        """Do not fall back to a strike that lost its own action check."""
        self.prepare()
        self.t.CanUseAction.side_effect = [True, False]
        self.assertIsNone(self.choose())
        self.assertTrue(self.t.bStaleMelee)

    def test_same_uncertain_finish(self):
        """Compare equally likely finishes with and without a lethal answer from the target."""
        for damage, expected in ((3,64), (8,65)):
            with self.subTest(damage=damage):
                self.prepare()
                self.f.chance = self.r.chance = 90
                enemy = self.x.c.f.objects[50]
                self.f.enemy.TileLocation = enemy.TileLocation.X = 8
                enemy.strike.hit.EffectDamageValue = retreat.replies.part(damage)
                self.assertEqual(expected, self.choose(bCandidateMove=False)[2])
                self.assertAlmostEqual(0.9, self.t.StandingFinish)
                self.assertEqual(damage, self.t.ReplyForecast.OriginBand.High)
                self.assertEqual(0, self.t.ReplyForecast.OriginOthers.High)

    def test_changed_epoch_during_final_check(self):
        """Rebuilding the map or advancing history inside the final guard cancels both orders."""
        for change in ('world','history'):
            with self.subTest(change=change):
                self.prepare()
                guard = self.t.CanUseAction.side_effect

                def change_epoch(actor, action, index):
                    """Simulate invalidation after all forecasts and before the guard returns."""
                    allowed = guard(actor, action, index)
                    if action is self.r.action:
                        if change == 'world':
                            self.f.world.NumRebuilds += 1
                        else:
                            self.f.current += 1
                    return allowed

                self.t.CanUseAction.side_effect = change_epoch
                self.assertIsNone(self.choose(bCandidateMove=False))
                self.assertTrue(self.t.bStaleMelee)
                self.assertFalse(self.t.bStandingChosen)
                self.assertEqual(['last_soldier'], [key for key, _ in self.f.markers])
