"""Exercise #406 through the retained attack and route in the real last-soldier controller."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

import test_last_soldier as last
from test_live_unit_stats import UCArray
from test_aid_timing import ref


class LastMeleeTests(unittest.TestCase):
    """Use one controlled native attack and the same blue alternative in both rankings."""

    def setUp(self):
        """One wounded actor, an empty primary, a close hostile and a move still inside its reach."""
        self.f = f = last.LastSoldierTests()
        f.setUp()
        f.two_points()
        f.template.AbilityTargetStyle.Class = 'X2AbilityTarget_MovingMelee'
        f.template.TargetingMethod = NS(default=NS(ProvidesPath=True))
        f.aim.Class = 'X2AbilityToHitCalc_StandardMelee'
        f.aim.bMeleeAttack = True
        f.hit.Class = 'X2Effect_ApplyWeaponDamage'
        f.chance = 103
        f.low, f.high, f.stats['hp'] = 5, 7, 5
        f.enemy.TileLocation = 9
        self.primary = NS(ObjectID=70, Ammo=0, bRemoved=False, OwnerStateObject=ref(1), GetClipSize=lambda:4)
        f.own.GetItemInSlot = lambda _:self.primary
        f.planner.GetMeleeThreatReach = lambda *_:13.24
        self.attack = [10, 11]
        f.risks.update({10:60, 11:52, 13:47, 16:40})

    def choose(self, attack=57, move=62, **changes):
        """Run capture, ordinary ranking and last-combatant reconsideration before dispatch."""
        return last.controller_decision(self.f.t, ShotScore=attack, Score=move, **changes)

    def test_move_still_inside_lethal_reach(self):
        """The lower initial attack score can win when withdrawal still permits a lethal reply."""
        choice = self.choose()
        self.assertFalse(choice[0])
        self.assertEqual(57, choice[2])
        self.assertEqual([], choice[1])

    def test_actual_escape_without_a_likely_elimination(self):
        """A low-damage strike cannot outrank genuine relief simply because it is available."""
        self.f.stats['hp'] = 14
        self.f.planner.GetMeleeThreatReach = lambda *_:5
        self.f.risks[16] = 10
        self.assertTrue(self.choose(move=51)[0])
