"""Cross-check bounded movement recovery, formation and repeated orders."""
from types import SimpleNamespace as NS
import unittest

import test_contact_choice_v139 as contact
import test_sweep_progress_v127 as progress
from test_live_unit_stats import UCArray
from test_map_sweep_fallback_v57 import Tile


class Recovery(unittest.TestCase):
    """Reuse the actual final Sweep gate with a crowded native tile cache."""

    def fixture(self):
        """Keep route memory live without imposing a prior penalty on this soldier."""
        trial = progress.SweepProgressTests()
        trial.setUp()
        f = trial.f
        f.route_tempo = f.route.tempo_memory(Tile(-1200), Tile(999), unit_id=99)
        trial.bind()
        return trial, f

    def test_directions_follow_goal(self):
        """Reverse the goal, then change elevation and verify separate exit classes."""
        _, f = self.fixture()
        for direction in (1, -1):
            goal = Tile(100 * direction)
            points = [(0, direction, 0), (0, -direction, 0), (0, 0, 1), (0, 0, -1), (1, 0, 0)]
            self.assertEqual(list(range(5)), [
                f.sector(Tile(0), goal, NS(X=x, Y=y, Z=z)) for x, y, z in points])

    def test_spare_slots(self):
        """A covered exit outranks a longer open one. Keep good slots and reject bad costs."""
        _, f = self.fixture()
        f.cover[100] = 2
        tiles = UCArray(map(Tile, [-200] * 5 + [100, 200, 300]))
        f.cost_read.side_effect = lambda t: 10 if t == 300 else t / 100
        for row, expected in (([-200]*4, [100, -200, -200, -200]), ([50]*4, [50]*4)):
            samples = UCArray(map(Tile, row))
            f.seed(f.unit, f.cache, Tile(1100), Tile(12000), 4.5, tiles, samples)
            self.assertEqual(expected, samples)

    def test_exit_between_samples(self):
        """Pass both reported squad sizes through endpoint ranking and the path gates."""
        for size in (3, 5):
            trial, f = self.fixture()
            tiles = [-200] * 380
            tiles[3] = 300
            partners = [f.sweep_partner(100+i, []) for i in range(size-1)]
            ok, path, _, detail, route, *_ = trial.decide(tiles, partners)
            self.assertTrue(ok and route, trial.fields)
            self.assertEqual([0, 100, 200, 300], path)
            self.assertIn("route_source=sweep_stop_local", detail)


class QuietTurns(unittest.TestCase):
    """Distinguish a repeated quiet board from useful play between watches."""

    def test_native_opening(self):
        """A possible field alone must not force a wait or allow two idle turns."""
        from test_contact_rescue_v204 import method
        allow = method("Controller", "CanDelayEntry", "OwnerID,Turn", dict(EntryDelayOwner=1, EntryDelayTurn=2))
        api = contact.comparison()
        api.Observe(1, UCArray([1, 2, 3]), 2)
        self.assertTrue(api.StageOpening(1, False, 1))
        self.assertFalse(api.StageOpening(1, False, 0))
        self.assertFalse(api.StageOpening(2, False, 1))
        self.assertTrue(api.StageOpening(2, True, 0))
        self.assertFalse(allow(1, 3))
        self.assertTrue(allow(1, 4))
        self.assertFalse(contact.comparison().StageOpening(1, False, 1))

    def test_second_return(self):
        """Use actual accepted edges. A new lane or a new goal clears the surcharge."""
        import test_reload_reserve_v58 as reloads
        route = reloads.ReloadReserveTests().tempo_fixture(1)
        route.RecordAccepted(1, 0, 1, 8, 1, False)
        route.RecordAccepted(1, 1, 0, 8, 2, False)
        normal = route.PenaltyFor(1, 8, 0, 2)
        route.RecordAccepted(1, 0, 1, 8, 2, False)
        self.assertGreater(route.PenaltyFor(1, 8, 0, 2), normal)
        self.assertEqual(0, route.PenaltyFor(1, 8, 2, 2))
        self.assertEqual(0, route.PenaltyFor(1, 8, 0, 9))
        route.SetGoal(1, 9)
        self.assertEqual(0, route.PenaltyFor(1, 8, 0, 2))

    def test_window_cycle(self):
        """Spend an allowance at A and B. A return to A cannot finance another wait."""
        import test_sweep_reserve as reserve
        f = reserve.WindowTests()
        f.setUp()
        w = f.window
        f.actor.IsConcealed = lambda: False
        f.actor.TileLocation = Tile(1)
        f.board.Roster = [f.actor]
        enemy = NS(ObjectID=21, TileLocation=Tile(20))
        f.board.GetGameStateForObjectID = lambda uid: enemy if uid == 21 else f.actor
        args = Tile(7), Tile(9), UCArray([enemy])
        w.PrepareWindow(*args)
        w.Spend(5, 99, 10)
        for index, tile in ((11, 3), (12, 1)):
            w.NoteMove(1, 99, index-1, f.frames[index-1], UCArray([f.actor.TileLocation, Tile(tile)]))
            f.actor.TileLocation = Tile(tile)
            w.PrepareWindow(*args)
            self.assertEqual(index == 11, f.check(index, index-5))
            if index == 11:
                w.Spend(6, 99, 11)
        self.assertEqual("position_cycle", w.LastGate)
        for changed in ((Tile(5), *args[1:]), (*args[:2], UCArray())):
            w.PrepareWindow(*changed)
            self.assertTrue(f.check(12, 7))
        enemy.TileLocation = Tile(22)
        w.PrepareWindow(*args)
        self.assertTrue(f.check(12, 7))
        w.BreakCycle()
        self.assertEqual(("", "", ""), (w.WindowKey, w.RecentKey, w.OlderKey))


class LinkedOrders(unittest.TestCase):
    """Use actual relationship and candidate readers for both orders in D39."""

    def setUp(self):
        """Install one current source, controlled ally, dependent and independent enemy."""
        import test_area_links as area
        import test_target_alternative_v95 as targets
        fixture = self.links = area.AreaLinks()
        fixture.setUp()
        view = targets.TargetEvidence()
        view.setUp()
        self.api = view.view
        self.api.ReadLinks = fixture.links
        self.api.XCOMHISTORY = NS(GetGameStateForObjectID=fixture.objects.get)
        self.api.XComGameState_Unit = lambda x: x
        self.driver = NS(CanUseAction=lambda *_: True)
        self.source = fixture.case.actor
        self.shooter = area.ref(2)
        self.approach = NS(Ready=lambda *_: True)
        self.strike = self.action(21, [10])
        self.shot = self.action(22, [19, 11])

    @staticmethod
    def action(key, targets):
        """Construct native single-target variants in slot order."""
        ref = lambda identity: NS(ObjectID=identity)
        return NS(AbilityObjectRef=ref(key), AvailableTargets=UCArray(
            [NS(PrimaryTarget=ref(target), AdditionalTargets=UCArray()) for target in targets]))

    def decide(self):
        """Compare assembled actions, always entering through the selected gun slot."""
        return self.api.SourceFirst(self.driver, self.approach, 7, 42, self.shooter, self.shot, 0, 117.165)

    def test_orders(self):
        """A missing link, illegal source or disappearing alternative removes the exchange."""
        for reverse in (True, False):
            for lethal, expected in ((1.0, True), (0.03, False), (0.0, False)):
                self.setUp()
                rows = [(self.strike, 0, 115.9348, lethal), (self.shot, 0, 117.165, 1),
                        (self.shot, 1, 43.36, 0)]
                for act, slot, score, kill in reversed(rows) if reverse else rows:
                    self.api.NoteAttackScore(act.AbilityObjectRef.ObjectID, slot,
                        act.AvailableTargets[slot], score, act is self.strike, "gate", 0, None, kill)
                self.api.RememberSource(self.source, self.strike, 0, 115.9348)
                self.assertEqual(expected, self.decide())
                if expected:
                    self.assertIs(self.api.FirstActor, self.source)
                    self.assertAlmostEqual(115.9348, self.api.FirstScore)
                    self.approach.Ready = lambda *a: a[3] is self.shooter
                    self.assertFalse(self.decide())
                    self.approach.Ready = lambda *_: True
                    self.links.objects[119].bRemoved = True
                    self.assertFalse(self.decide())
                    self.links.objects[119].bRemoved = False
                    self.driver.CanUseAction = lambda *_: False
                    self.assertFalse(self.decide())
                    self.driver.CanUseAction = lambda *_: True
                    self.shot.AvailableTargets.pop()
                    self.assertFalse(self.decide())


class ForecastTests(unittest.TestCase):
    """Discount a dormant contact only when the current player has no sight."""

    def test_quiet_groups(self):
        """Keep all active, pending, visible and unverified enemies at their original price."""
        from test_squad_survival_v206 import method
        foes = UCArray([NS(ObjectID=i, GroupMembershipID=9, bRemoved=False) for i in range(1, 7)])
        groups = [NS(ObjectID=9, m_arrMembers=UCArray([foes[i-1]]), bProcessedScamper=i == 2, bPendingScamper=i == 3, IsEngaged=lambda i=i: i == 4)
                  for i in range(1, 6)] + [None]
        env = dict(UCArray=UCArray, INDEX_NONE=-1, XComGameState_Unit=lambda u: u, Visible=UCArray([foes[0]]),
                   XCOMHISTORY=NS(GetCurrentHistoryIndex=lambda: 7, GetGameStateForObjectID=lambda i: foes[i-1]),
                   APX_ContactEnvelope=NS(VerifiedMeleeContactGroup=lambda u, _: groups[u.ObjectID-1]))
        env['VerifiedMeleeContactGroup'] = env['APX_ContactEnvelope'].VerifiedMeleeContactGroup
        env['APX_ContactEnvelope'].IdleSweepGroup = method('ContactEnvelope', 'IdleSweepGroup', 'Enemy,HistoryIndex', env)
        price = method('MissionPlanner', 'PriceQuietGroups', 'Soldier,Enemies,Weights', env,
            changes=[('GetImmediateThreats(Soldier, Immediate);', 'Immediate = Visible;'),
                     ('for (Index = 0; Index < Enemies.Length; ++Index)', 'for Index in range(Enemies.Length)')])
        weights = UCArray([2] * 6)
        price(None, foes, weights)
        self.assertEqual([2, 2, 2, 2, 1, 2], weights)


class ControllerStages(unittest.TestCase):
    """Check optional setup and final single-order exchange on the shared dispatch structure."""

    def test_create_once(self):
        """Disabled features stay unallocated and existing planner memory survives a refresh."""
        import re
        import test_decision_dispatch as controller
        source = controller.function_body(controller.SOURCE, 'EnsureDecisionPlanners')
        source = re.sub(r"new\(self\) class'APX_\w+'", 'New()', source)
        fields = 'ExplorationPlanner,AreaPlanner,PatrolAmbushPlanner,RouteTempo'
        env = dict.fromkeys(fields.split(','))
        env.update(New=object, ExploreUnseenMap=False, UseExplosiveGrenades=False)
        ensure = controller.compile_method('EnsureDecisionPlanners', '', env, 'global ' + fields + ';' + source)
        ensure()
        self.assertIsNone(env['ExplorationPlanner'])
        self.assertIsNone(env['AreaPlanner'])
        tempo = env['RouteTempo']
        env.update(ExploreUnseenMap=True, UseExplosiveGrenades=True)
        ensure()
        self.assertIs(tempo, env['RouteTempo'])
        self.assertTrue(all(env[key] is not None for key in fields.split(',')))

    def test_final_source_switch(self):
        """An urgent plan remains untouched. Rebind the actual score and identity after a switch."""
        import test_decision_dispatch as controller
        plan = controller.fresh_plan()
        plan.CivilianMargin = -1
        plan.PlayerRef = NS(ObjectID=7)
        plan.Ability = NS(GetMyTemplateName=lambda: 'StandardShot')
        plan.TargetReview = NS(FirstActor=NS(ObjectID=17), FirstScore=115.9348, FirstSlot=0,
            FirstAction=LinkedOrders.action(21, [10]), SourceFirst=controller.Mock(return_value=True),
            BindWinner=controller.Mock())
        env = dict(self=object(), MissionRecorder=None, PatrolAmbushPlanner=NS(HasActiveStaging=lambda: False),
                   DetonationDecisionHistory=-1, INDEX_NONE=-1, XComGameState_Ability=lambda a: a,
                   XCOMHISTORY=NS(GetGameStateForObjectID=lambda aid: NS(ObjectID=aid)))
        switch = controller.compile_method('ReviewLinkedOrder', 'Plan', env)
        plan.bSquadUrgentHealAvailable = True
        switch(plan)
        plan.TargetReview.SourceFirst.assert_not_called()
        plan.bSquadUrgentHealAvailable = False
        switch(plan)
        self.assertEqual((17, 21, 115.9348), (plan.BestUnit.ObjectID, plan.Ability.ObjectID, plan.BestScore))
        plan.TargetReview.BindWinner.assert_called_once_with(plan.BestUnit, plan.BestAction, 0, 115.9348)
