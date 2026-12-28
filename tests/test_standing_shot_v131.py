"""#454. Execute the planner scan, original-slot handoff and last-soldier choice on native doubles."""
from copy import copy
from itertools import permutations
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_last_melee_v111 as melee
import test_last_soldier as last
import test_melee_retreat_v130 as retreat
import test_single_target_stasis as stasis
from test_aid_timing import ref
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_target_alternative_v95 import controller
from test_ui_gating import CLASSES, function_body

SOURCE = (CLASSES / 'APX_StandingShot.uc').read_text()


def collector(driver):
    """Adapt only the UC object, local struct and array operations in the production methods."""
    obj = NS(Outer=driver, APX_Controller=lambda outer: outer, NS=NS, Offers=UCArray(),
             Selected=NS(AbilityID=0), INDEX_NONE=-1, copy=copy)
    env = vars(obj)
    fields = 'Driver,ActorID,Frame,StrikeID,StrikeIndex,StrikeTarget,Selected'
    for name, params in re.findall(r'function (\w+)\(([^)]*)\)\s*\{', SOURCE):
        args = ','.join(arg.split()[-1] for arg in params.split(','))
        body = function_body(SOURCE, name).replace('local ShotOffer Offer;', 'Offer=NS();')
        body = body.replace('Selected = Offers[Index];', 'Selected = copy(Offers[Index]);')
        fn = compile_fragment(name, args, 'global '+fields+';'+body, env)
        env[name] = FunctionType(fn.__code__, env)
    return obj


def allocate(driver, **changes):
    """Run the actual per-actor controller allocation, including clearing a previous actor."""
    start = last.DECISION.index('UnitShots = none;')
    end = last.DECISION.index('bRoutineReloadPolicy =', start)
    body = last.DECISION[start:end].replace("new(self) class'APX_StandingShot'", 'Create()')
    env = dict(APX_LastSoldier=NS(IsAlone=lambda u: True), UnitState=NS(ObjectID=1),
               bVisibleThreats=True, LastSoldier=None, DelayedThreatEnemies=UCArray([ref(10), ref(11)]),
               Create=lambda: collector(driver))
    env.update(changes)
    return compile_fragment('Allocate', 'UnitShots', last.adapt(body)+'return UnitShots;', env)(object())


def option(**changes):
    """Only these identity fields of a fresh APX_LastSoldier are needed for direct binding."""
    state = dict(UnitID=1, ShotID=140, ShotIndex=0, TargetID=10, StandingShotID=0)
    state.update(changes)
    return NS(**state)


class StandingShotTests(unittest.TestCase):
    """Exercise exact #454 values with real eligibility, ranking and action-use limits."""

    def setUp(self):
        """Supply controlled damage scores and melee paths for the two visible enemies."""
        self.scan = c = stasis.SingleTargetStasisTests()
        c.setUp()
        self.f = f = c.fx
        f.index = 7
        self.uses = UCArray()
        self.driver = controller(f, self.uses)
        self.direct = f.actions[0]
        f.ability.bRemoved = False
        self.strike = copy(self.direct)
        self.strike.AbilityObjectRef = ref(140)
        self.strike.AvailableTargets = UCArray([copy(f.targets[0])])
        self.template = tpl = copy(f.tpl)
        tpl.AbilityToHitCalc = copy(f.tpl.AbilityToHitCalc)
        tpl.AbilityToHitCalc.bMeleeAttack = True
        tpl.AbilityTargetStyle = NS(Class='X2AbilityTarget_MovingMelee')
        tpl.TargetingMethod = NS(default=NS(ProvidesPath=True))
        f.objects[140] = NS(ObjectID=140, OwnerStateObject=ref(1), bRemoved=False,
                            GetMyTemplate=lambda:tpl, GetMyTemplateName=lambda:'RenamedStrike')
        f.defaults.AttackAbilities.AddItem('RenamedStrike')
        f.actions[:] = [self.direct, self.strike]
        self.cache = NS(UnitObjectRef=ref(1), LastUpdateHistoryIndex=7, AvailableActions=f.actions)
        self.scores = {(120,10):(61,0.88), (120,11):(64,0.95), (140,10):(65,1.0)}
        self.trace = []

        def score(a, target, *args):
            """Count each native slot exactly once."""
            key = a.ObjectID, target.PrimaryTarget.ObjectID
            self.trace.append(key)
            return (*self.scores[key], 0, "attack_value")

        self.path = Mock(side_effect=lambda u,e,t,v: (True,0,1,UCArray([0,1])) if t is tpl
                         else (True,0,0,UCArray()))
        c.env.update(Cover=NS(ReadDecisionExplosionBounds=lambda *_:None, IsInReadyExplosionBounds=lambda *_:False),
                     ReadCache=Mock(return_value=self.cache), HasRequiredMeleePath=self.path,
                     ScoreAttackWithGate=score)

    def choose(self, routine=False, recording=False):
        """Take the same native scan with or without the independent recorder observer."""
        self.shots = allocate(self.driver)
        self.trace.clear()
        self.path.reset_mock()
        self.scan.env['ReadCache'].reset_mock()
        return self.scan.choose(routine, StandingShots=self.shots, ContactHistoryIndex=7,
                                TargetReview=Mock() if recording else None)

    def bind(self, frame=7, **changes):
        """Use the exact winning slot unless a test explicitly changes its identity."""
        dest = option(**changes)
        self.shots.BindToStrike(dest, frame)
        return dest

    def test_orders_through_controller(self):
        """All four permutations pass the original shot index to the actual melee comparison."""
        f = self.f
        for order in permutations((self.direct, self.strike)):
            for idx in (0, 1):
                with self.subTest(first=order[0].AbilityObjectRef.ObjectID, slot=idx):
                    f.actions[:] = order
                    result = self.choose(recording=bool(idx))
                    self.assertEqual((True, self.strike, 0, 65), result[:4])
                    self.assertEqual((-1, -10000), result[5:7])
                    self.assertEqual((11,64,0.95), self.scan.direct)
                    self.assertFalse(self.shots.Offers)
                    self.assertCountEqual(self.scores.keys(), self.trace)
                    self.assertEqual(3, self.path.call_count)
                    self.assertEqual(1, self.scan.env['ReadCache'].call_count)
                    case = melee.LastMeleeTests()
                    case.setUp()
                    actor = case.f
                    actor.enemy.ObjectID = 10
                    actor.target = result[1].AvailableTargets[result[2]]
                    actor.objects.update({10:actor.enemy, 140:actor.shot})
                    actor.visible[:] = [ref(10)]
                    actor.known[:] = [ref(10)]
                    case.offers[:] = f.actions
                    case.primary.Ammo = 2
                    if not idx:
                        actor.t.MissionRecorder = None
                    choice = case.choose(attack=result[3], move=60, BestAction=result[1],
                                         BestTargetIndex=result[2], UnitShots=self.shots)
                    self.assertEqual((False, [], 65, '', ''), choice)
                    t = actor.t
                    self.assertEqual((1,10,140,0), (t.UnitID,t.TargetID,t.ShotID,t.ShotIndex))
                    self.assertEqual((120,idx,7,61,0.88), (t.StandingShotID,t.StandingShotIndex,
                                     t.StandingHistory,t.StandingPlannerScore,t.StandingKillChance))
                    if idx:
                        self.assertIn('standing_ability=120 standing_index=1 standing_history=7', actor.markers[0][1])
                        self.assertIn('standing_score_before_opening=61 standing_kill_estimate=0.88', actor.markers[0][1])
                    else:
                        self.assertFalse(actor.markers)
                    self.direct.AvailableTargets.reverse()

    def test_alternatives_and_ties(self):
        """A higher shot replaces the first. A tie or a repeated action cannot displace it."""
        second = copy(self.direct)
        second.AbilityObjectRef = ref(121)
        second.AvailableTargets = UCArray([self.f.targets[0]])
        alt = copy(self.f.ability)
        alt.ObjectID = 121
        self.f.objects[121] = alt
        self.f.actions.append(second)
        for points, expected in ((61,120), (63,121), (60,120)):
            self.scores[121,10] = points, 0.77
            self.assertEqual(self.strike, self.choose(True)[4])
            self.assertEqual(expected, self.bind().StandingShotID)
        self.scores[121,10] = 63, 0.77
        self.uses.AddItem(NS(UnitID=1, AbilityID=121, TargetID=10, Count=1))
        self.choose()
        self.assertEqual(120, self.bind().StandingShotID)
        self.uses.AddItem(NS(UnitID=1, AbilityID=120, TargetID=10, Count=1))
        self.choose()
        self.assertEqual(0, self.bind().StandingShotID)

    def test_stale_identity_and_epoch(self):
        """Replacements at the same history number and unrelated winners cannot inherit a shot."""
        self.choose()
        for change in (dict(UnitID=2),dict(ShotID=141),dict(ShotIndex=1),dict(TargetID=11),dict(frame=6)):
            self.assertEqual(0, self.bind(**change).StandingShotID)
        self.f.index += 1
        self.assertEqual(0, self.bind().StandingShotID)
        self.f.index -= 1
        self.f.history.GetGameStateFromHistory.return_value = object()
        self.assertEqual(0, self.bind().StandingShotID)

    def test_other_cache_or_absent_scan(self):
        """The actor, cache and current decision must agree before the first score."""
        self.cache.UnitObjectRef = ref(2)
        self.choose()
        self.assertEqual(0, self.bind().StandingShotID)
        self.cache.UnitObjectRef = ref(1)
        self.cache.LastUpdateHistoryIndex = 6
        self.choose()
        self.assertEqual(0, self.bind().StandingShotID)
        self.cache.LastUpdateHistoryIndex = 7
        self.choose()
        self.shots.BeginScan(1, self.cache, 7)
        self.assertEqual(0, self.bind().StandingShotID)
        self.assertEqual([], self.shots.Offers)

    def test_eligibility(self):
        """Discard ineligible slots without borrowing the higher shot on target 11."""
        f = self.f
        for obj, field, invalid in (
            (self.direct, 'AvailableCode', 'AA_NoAmmo'), (self.direct, 'bInputTriggered', False),
            (self.direct, 'bFreeAim', True), (f.ability, 'OwnerStateObject', ref(2)), (f.ability, 'bRemoved', True),
            (f.targets[0], 'AdditionalTargets', UCArray([ref(11)])), (f.tpl.AbilityToHitCalc, 'bReactionFire', True),
            (f.tpl.AbilityToHitCalc, 'bMeleeAttack', True), (f.tpl.AbilityToHitCalc, 'bIndirectFire', True),
            (f.tpl.AbilityToHitCalc, 'bMultiTargetOnly', True), (f.tpl, 'TargetingMethod', NS(default=NS(ProvidesPath=True)))):
            with self.subTest(field=field):
                old = getattr(obj, field)
                setattr(obj, field, invalid)
                try:
                    self.choose()
                    self.assertEqual(0, self.bind().StandingShotID)
                finally:
                    setattr(obj, field, old)
        self.scores[120,10] = -1000, 0
        self.choose()
        self.assertEqual(0, self.bind().StandingShotID)
        self.scores[120,10] = 61, 0.88
        f.visible.pop(0)
        self.choose()
        self.assertNotIn((120,10), self.trace)
        self.assertEqual(0, self.bind().StandingShotID)

    def test_no_moving_winner(self):
        """A stationary melee shortcut and a losing strike do not bind the offer."""
        self.scores[140,10] = 12, 0.2
        self.assertIs(self.direct,self.choose()[1])
        self.assertEqual(0,self.bind().StandingShotID)
        self.scores[140,10] = 65, 1.0
        self.path.side_effect = lambda *_:(True,0,0,UCArray())
        self.choose()
        self.assertEqual(0,self.bind().StandingShotID)

    def test_later_winner_discards_earlier_strike(self):
        """A temporary melee lead cannot be resurrected by an unrelated controller choice."""
        self.f.actions.reverse()
        self.scores[120,11] = 66, 0.6
        self.assertIs(self.direct, self.choose()[1])
        self.assertEqual(0, self.bind().StandingShotID)
        self.assertFalse(self.shots.Offers)

    def test_stasis_and_ordinary_unchanged(self):
        """Compare real Stasis evidence, main and ordinary rankings with and without collection."""
        self.scan.prepare_threat()
        for order in permutations((self.direct, self.strike, self.scan.action)):
            self.f.actions[:] = order
            for routine in (False, True):
                baseline = self.scan.choose(routine, ContactHistoryIndex=7)
                self.assertIn('shot_target=11', baseline[7])
                self.assertEqual(baseline, self.choose(routine))
                self.assertEqual(0, self.bind().StandingShotID)

    def test_capacity(self):
        """Retain eight distinct targets. Overflow invalidates even the first retained row."""
        self.shots = allocate(self.driver)
        for count, expected in ((8,120), (9,0), (10,0)):
            self.shots.BeginScan(1, self.cache, 7)
            self.shots.NoteStrike(140, 0, 10)
            for target in range(10,10+count):
                action = copy(self.direct)
                action.AvailableTargets = UCArray([NS(PrimaryTarget=ref(target))])
                self.shots.NoteShot(self.f.attacker, action, 0, 51, 0.3)
                self.assertLessEqual(len(self.shots.Offers), 8)
            self.shots.EndScan(self.strike, 0)
            self.assertFalse(self.shots.Offers)
            self.assertEqual(expected, self.bind().StandingShotID)

    def test_allocation_limits(self):
        """A second actor, unsupported roster or excess contacts cannot carry an old scan."""
        for changes in (dict(LastSoldier=option()), dict(bVisibleThreats=False), dict(DelayedThreatEnemies=UCArray()),
                        dict(DelayedThreatEnemies=UCArray(range(9))), dict(APX_LastSoldier=NS(IsAlone=lambda u:False))):
            self.assertIsNone(allocate(self.driver, **changes))

    def test_loaded_retreat_keeps_priority(self):
        """Inject a retained shot into #452 with its real sum of two melee replies."""
        case = retreat.RetreatTests()
        case.setUp()
        shots = allocate(self.driver)
        shots.BeginScan(1, self.cache, 7)
        self.direct.AvailableTargets[0].PrimaryTarget = ref(50)
        shots.NoteShot(self.f.attacker, self.direct, 0, 63, 0.9)
        shots.NoteStrike(40, 0, 50)
        shots.EndScan(case.f.action, 0)
        self.assertEqual(case.MOVE, case.choose(UnitShots=shots))
        self.assertEqual(120, case.f.t.StandingShotID)
        self.assertIn('reason=escape_melee_sum', case.f.markers[0][1])
        self.assertIn('standing_ability=120', case.f.markers[0][1])
