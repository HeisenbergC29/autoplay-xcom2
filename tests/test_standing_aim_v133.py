"""#458. Exercise the planner's retained native slot through the last-soldier order."""
from copy import copy
from itertools import product
import os
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_last_melee_v111 as melee
import test_last_soldier as last
import test_standing_finisher_v132 as finish
import test_standing_shot_v131 as scan
from test_aid_timing import ref
from test_live_unit_stats import UCArray
from test_ui_gating import function_body


def preview(actor, raw, success, crit, graze=0):
    """Supply an explicit native table independent of the raw aim returned by the SDK."""
    def breakdown(target, result):
        """Check the native target object and return the supplied outcome shares."""
        actor.assertIs(target, actor.target)
        result.ResultTable = {'success': success, 'crit': crit, 'graze': graze}
        return raw

    actor.shot.GetShotBreakdown = Mock(side_effect=breakdown)


class StandingAimTests(unittest.TestCase):
    """Use actual scan, comparison and submission fragments with controlled offers and tiles."""

    def setUp(self):
        """Give the same enemy different slots in two three-target offers."""
        self.s = s = scan.StandingShotTests()
        s.setUp()
        for key in (50, 55, 56):
            enemy = copy(s.f.enemy)
            enemy.ObjectID = key
            s.f.objects[key] = enemy
        s.f.visible[:] = [ref(50), ref(55), ref(56)]
        for action, keys in ((s.direct, (56, 55, 50)), (s.strike, (50, 55, 56))):
            action.AvailableTargets = UCArray([NS(PrimaryTarget=ref(k), AdditionalTargets=UCArray()) for k in keys])
        s.scores.update({(120, 50): (63, 1), (120, 55): (64.75, 0.95), (120, 56): (61, 0.8),
                         (140, 50): (65, 1), (140, 55): (60, 0.77), (140, 56): (58, 0.6)})

    def choose(self, raw, success, route, shot_first, recording, retreat=False):
        """Carry the real scan's action, index and retained shot into one fresh controller decision."""
        s = self.s
        s.f.actions[:] = [s.direct, s.strike] if shot_first else [s.strike, s.direct]
        pick = s.choose(recording=recording)
        self.assertIs(s.strike, pick[1])
        self.assertEqual((0, 65), pick[2:4])
        self.assertEqual((55, 64.75, 0.95), s.scan.direct)
        self.assertEqual((6, 6), (len(s.trace), len(set(s.trace))))
        s.scan.env['ReadCache'].assert_called_once()
        v = finish.StandingFinisherTests()
        v.prepare(original=retreat, recording=recording)
        v.shots = s.shots
        v.f.objects[140] = v.f.shot
        v.f.shot.ObjectID = 140
        v.f.action = pick[1]
        v.f.target = pick[1].AvailableTargets[pick[2]]
        v.r.action = s.direct
        v.slot = 2
        v.r.target = s.direct.AvailableTargets[v.slot]
        v.x.case.offers[:] = s.f.actions
        preview(v.r, raw, success, 10)
        choice = v.choose(BestAction=pick[1], BestTargetIndex=pick[2], bCandidateMove=route)
        v.r.shot.GetShotBreakdown.assert_called_once()
        v.t.TACTICALRULES.GetGameRulesCache_Unit.assert_called_once()
        self.assertEqual((120, 2, 50), (v.t.StandingShotID, v.t.StandingShotIndex, v.t.TargetID))
        self.assertEqual((2, ['standard', 'standard']), (v.gun.Ammo, v.f.own.ActionPoints))
        return v, choice

    def test_native_aim_boundary(self):
        """Both scan orders and either route state must preserve the third shot target."""
        aims = ((99, 89), (100, 90), (101, 90), (103, 90), (110, 90))
        for (raw, success), route, shot_first in product(aims, (False, True), (False, True)):
            with self.subTest(raw=raw, route=route, shot_first=shot_first):
                recording = shot_first == route
                v, choice = self.choose(raw, success, route, shot_first, recording)
                if raw == 99:
                    self.assertIs(self.s.strike, choice[5])
                    self.assertEqual((65, 0), (choice[2], choice[6]))
                    self.assertAlmostEqual(0.99, v.t.StandingFinish)
                else:
                    self.assertIs(self.s.direct, choice[5])
                    self.assertEqual((63, 2, 1.0), (choice[2], choice[6], v.t.StandingFinish))
                    self.assertEqual('safer_standing_finish', v.t.Reason)
                    v.verify_submission(choice)
                self.assertEqual((raw, success + 10, 10), (v.r.t.RawAim, v.r.t.FullHit, v.r.t.CritChance))
                self.assertEqual((103, 1.0), (v.t.RawAim, v.t.FinishChance))
                self.assertFalse(v.t.bStandingPreview)
                if recording:
                    self.assertIn('standing_raw_aim=' + str(raw), v.f.markers[0][1])
                else:
                    self.assertFalse(v.f.markers)

    def test_retreat_with_capped_shot(self):
        """Rechecking an equally lethal shot cannot displace the escape from two surviving attackers."""
        for recording in (False, True):
            v, choice = self.choose(110, 90, True, True, recording, retreat=True)
            self.assertEqual((v.x.MOVE, 1.0, 'escape_melee_sum'), (choice[:5], v.t.StandingFinish, v.t.Reason))

    def test_damage_and_grazes(self):
        """At 5 HP only a crit can finish for 3+2. Even a crit fails for 2+2. Grazes stay separate."""
        for raw, success, crit, graze, damage, estimate in (
                (101, 90, 10, 0, 2, 0), (103, 90, 10, 0, 3, 0.1), (95, 65, 10, 20, 5, 0.75)):
            with self.subTest(raw=raw, damage=damage):
                v = finish.StandingFinisherTests()
                v.prepare()
                v.r.low = v.r.high = damage
                preview(v.r, raw, success, crit, graze)
                v.assert_strike()
                self.assertAlmostEqual(estimate, v.t.StandingFinish)
                self.assertEqual((success + crit, crit), (v.r.t.FullHit, v.r.t.CritChance))

    def test_ordinary_shot_against_move_keeps_its_gate(self):
        """The ordinary ranged winner must still reject raw aim above 100 before damage projection."""
        c = last.LastSoldierTests()
        c.setUp()
        c.two_points()
        preview(c, 101, 90, 10)
        c.shot.GetDamagePreview = Mock(side_effect=AssertionError('unexpected preview'))
        choice = last.controller_decision(c.t, with_order=True)
        self.assertIs(c.action, choice[5])
        self.assertEqual((False, 101, -1), (choice[0], c.t.RawAim, c.t.FinishChance))
        c.shot.GetDamagePreview.assert_not_called()

    def test_high_aim_does_not_replace_native_checks(self):
        """A high preview cannot pay a missing cost, recover a stale offer or grant another actor's shot."""
        for missing in ('ammo', 'points', 'owner', 'frame', 'custom'):
            with self.subTest(missing=missing):
                v = finish.StandingFinisherTests()
                v.prepare()
                preview(v.r, 110, 90, 10)
                if missing == 'ammo':
                    v.gun.Ammo = 0
                elif missing == 'points':
                    v.r.template.AbilityCosts[0] = last.reload.ReloadReserveTests.cost(3, consume_all=True)
                elif missing == 'owner':
                    v.r.shot.OwnerStateObject = ref(2)
                elif missing == 'frame':
                    v.x.case.epoch = 6
                else:
                    v.r.aim.Class = 'CustomAim'
                v.assert_strike()
                self.assertEqual(-1, v.t.StandingFinish)


class ArmoredFinisherTests(unittest.TestCase):
    """Run both native preview consumers and the controller, leaving both kill estimates to the mod."""

    def compare(self, strike, shot, raw=110, route=True, recording=True, armor=4,
                pierce=0, ignore=False, hp=3, shield=0, allows=1):
        """Supply (minimum, maximum, crit percent) for each attack against one armored target."""
        v = finish.StandingFinisherTests()
        v.prepare(reverse=True, recording=recording)
        v.f.stats.update(hp=hp, shield=shield)
        v.f.enemy.GetArmorMitigationForUnitFlag = lambda: armor
        for actor, aim, (low, high, crit) in ((v.f, 103, strike), (v.r, raw, shot)):
            preview(actor, aim, 100 - crit, crit)
            actor.hit.bIgnoreArmor = ignore
            actor.shot.GetDamagePreview = Mock(return_value=(
                NS(Damage=low, Pierce=pierce), NS(Damage=high, Pierce=pierce), allows))
        order = v.choose(bCandidateMove=route)
        for actor in (v.f, v.r):
            actor.shot.GetShotBreakdown.assert_called_once()
            actor.shot.GetDamagePreview.assert_called_once_with(actor.target.PrimaryTarget)
        self.assertEqual((103, raw), (v.t.RawAim, v.t.StandingRawAim))
        self.assertEqual(recording, bool(v.f.markers))
        self.assertFalse(order[0])
        self.assertEqual(50, order[5].AvailableTargets[order[6]].PrimaryTarget.ObjectID)
        return v, order

    def test_critical_bonus_precedes_armor(self):
        """A critical bonus cannot restore damage already lost to the one-point floor."""
        cases = (
            ((7, 7, 10), (4, 4, 100), 1, 0, False),
            ((6, 8, 10), (3, 5, 75), 0.70, 0.25, False),
            ((4, 4, 100), (5, 5, 75), 0, 0.75, True),
            ((7, 7, 10), (7, 7, 10), 1, 1, True),
        )
        for (strike, shot, melee_chance, shot_chance, shoot), raw, route in product(
                cases, (100, 110), (False, True)):
            with self.subTest(strike=strike, shot=shot, raw=raw, route=route):
                v, order = self.compare(strike, shot, raw, route, recording=(raw == 110) == route)
                self.assertAlmostEqual(melee_chance, v.t.FinishChance)
                self.assertAlmostEqual(shot_chance, v.t.StandingFinish)
                self.assertIs(order[5], v.r.action if shoot else v.f.action)
                self.assertEqual(1 if shoot else 0, order[6])
                if shoot:
                    v.verify_submission(order)

    def test_rolls_at_damage_floor(self):
        """Only one of five equally likely rolls kills, even when three all deal one damage."""
        v, order = self.compare((4, 8, 0), (2, 6, 100), armor=5)
        self.assertAlmostEqual(0.20, v.t.FinishChance)
        self.assertAlmostEqual(0.20, v.t.StandingFinish)
        self.assertIs(order[5], v.f.action)

    def test_mitigation_and_shields(self):
        """One point of pierce lets the 4+2 critical reach 3 HP, unless a shield absorbs it."""
        for options, chance in (
                (dict(armor=0), 1), (dict(pierce=4), 1), (dict(ignore=True), 1),
                (dict(pierce=1), 1), (dict(pierce=1, shield=1), 0),
                (dict(pierce=1, shield=1, allows=0), 1), (dict(hp=1, armor=8), 1)):
            with self.subTest(options=options):
                v, order = self.compare((10, 10, 10), (4, 4, 100), **options)
                self.assertEqual((1, chance), (v.t.FinishChance, v.t.StandingFinish))
                self.assertIs(v.r.action if chance else v.f.action, order[5])


@unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'requires the WOTC SDK')
class StandingAimSDK(unittest.TestCase):
    """Check how the stock ability exposes raw aim alongside its finalized result table."""

    source = melee.LastMeleeSDK.source

    def test_damage_order(self):
        """Check the SDK order of spread, crit, piercing, mitigation cap and final damage."""
        damage = function_body(self.source('X2Effect_ApplyWeaponDamage'), 'CalculateDamageAmount')
        steps = ('WeaponDamage += DamageSpread', 'WeaponDamage += CritDamage',
                 'ArmorMitigation -= ArmorPiercing', 'ArmorMitigation = WeaponDamage - 1',
                 'TotalDamage = WeaponDamage - ArmorMitigation')
        offsets = [damage.index(step) for step in steps]
        self.assertEqual(sorted(offsets), offsets)

    def test_standard_aim_breakdown(self):
        """The ability forwards the calculation and returns the raw value after table finalization."""
        ability = function_body(self.source('XComGameState_Ability'), 'GetShotBreakdown')
        self.assertIn('AbilityToHitCalc.GetShotBreakdown(self, kTarget, kBreakdown)', ability)
        base = self.source('X2AbilityToHitCalc')
        self.assertIn('return m_ShotBreakdown.FinalHitChance', function_body(base, 'GetShotBreakdown'))
        aim = function_body(self.source('X2AbilityToHitCalc_StandardAim'), 'GetHitChance')
        self.assertLess(aim.index('FinalizeHitChance(m_ShotBreakdown'), aim.index('return m_ShotBreakdown.FinalHitChance'))
        table = function_body(base, 'FinalizeHitChance')
        self.assertLess(table.index('FinalHitChance = m_ShotBreakdown.ResultTable[eHit_Success]'),
                        table.index('min(m_ShotBreakdown.ResultTable[eHit_Success], 100)'))
        self.assertIn('ResultTable[eHit_Graze] = 0', table)
