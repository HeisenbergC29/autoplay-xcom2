"""Exercise the team comparison with native action fixtures, independently varied map and status evidence."""
from types import SimpleNamespace as NS
import unittest

import test_last_soldier as last
import test_wounded_lines_v154 as lines
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body
from uc_math import load_uc_function


class SupportTests(unittest.TestCase):
    """One variable per boundary of the opening, combat and lone-soldier comparisons."""

    def test_partial_opening(self):
        """Keep a clear approach ahead of an equally supported risk in either enumeration order."""
        rank = load_uc_function(CLASSES / 'APX_ContactApproach.uc', 'OpeningFieldScore')
        for bands in ((0, 1, 2), (2, 1, 0)):
            self.assertEqual(0, max(bands, key=lambda band: rank(74, band)))
        self.assertLess(rank(74, 2), rank(74, 1))
        self.assertEqual(2.001, rank(2.001, -1))
        self.assertEqual(-10000, rank(-10000, 2))

    def test_support_from_real_ap_scan(self):
        """A rifle outside sight cannot preserve the AP-only value. Unknown geometry stays uncharged."""
        route = lines.Route()
        view = lines.new_lines(route)
        route.actions[0].AvailableTargets.pop()
        route.values[21] = 17.32
        _, ap = route.options(route.unit, route.fx.refs, view)
        self.assertAlmostEqual(17.32, ap)
        shot = view.Pairs[0]
        shot.Target.bRemoved = False
        shot.Target.IsAlive = lambda: True
        shot.Target.FindAbility = lambda _: lines.ref(80)
        shot.Target.TileLocation = 0
        route.unit.GetCurrentStat = lambda _: 27
        view.XComWorldData = NS(WORLD_METERS_TO_UNITS_MULTIPLIER=64, WORLD_StepSize=96)
        view.XWORLD = NS(GetPositionFromTileCoordinates=lambda tile: tile * 96)
        view.XCOMHISTORY = route.history
        view.APX_RepositionPlanner = NS(SupportsForecast=lambda a: True, PoisonExitShotLane=lambda *args: -1,
                                        ReadNominalMissDamage=lambda *args: 1)
        view.APX_LastSoldier = NS(BindEscapeValue=lambda *args: 0)
        view.APX_MissionPlanner = NS(ApplyConstructiveSoftPenalty=load_uc_function(
            CLASSES / "APX_MissionPlanner.uc", "ApplyConstructiveSoftPenalty"))
        view.eStat_SightRadius, view.VSize, view.FMin, view.FMax = 'sight', abs, min, max
        view.X2Ability_Viper = NS(BindAbilityName='Bind')
        self.assertEqual(0, view.RemoteLane(shot, 22))
        self.assertEqual(-1, view.RemoteLane(shot, 16))
        self.assertEqual(0, view.SupportLoss(17, 17, 100, True))
        self.assertEqual(14, view.SupportLoss(10, 0, 10, True))
        self.assertEqual(16, view.SupportLoss(40, 0, 150, True))
        for distance, expected in ((22, 30), (16, 46)):
            tile = NS(X=distance, Y=0, Z=1)
            view.XWORLD.GetPositionFromTileCoordinates = lambda t: 96 * getattr(t, 'X', t)
            self.assertEqual(expected, view.PriceSupport(route.unit, tile, 46, ap, 150, 36, ''))
        view.APX_LastSoldier.BindEscapeValue = lambda *args: 7.4
        self.assertGreater(view.PriceSupport(route.unit, tile, 46, ap, 150, 36, ''), 47)
        view.bPartial = True
        self.assertEqual(46, view.PriceSupport(route.unit, tile, 46, ap, 150, 36, ''))

    def test_escape_from_bind(self):
        """Pin the D13 geometry. Suppress the escape premium with a lethal critical, AP or deadline."""
        f = last.LastSoldierTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        t = f.t
        t.NewStandingPreview = lambda: preview
        preview = NS(ReadBonuses=lambda *args: True, ReadImpact=lambda *args: True, FreeKill=0, FreeFire=0,
                     TargetHealth=6, High=3, CritBonus=1, MissFloor=0)
        t.XWORLD = NS(GetPositionFromTileCoordinates=lambda tile: tile*96)
        t.X2Ability_Viper = NS(BindAbilityName='Bind', BIND_RANGE=96)
        t.APX_RepositionPlanner = NS(SupportsForecast=lambda _: True)
        t.APX_ActionEconomy = NS(ProjectAfterAction=lambda *args: True)
        t.APX_MissionPlanner = NS(HasActiveMissionDeadline=lambda: False, HasBleedingSquadmate=lambda _: False,
                                  ShouldEvacuate=lambda _: False)
        t.APX_CombatPlanner = NS(BindSingleHitEffect=lambda _: NS(bIgnoreBaseDamage=False, DamageTag=''))
        t.VSize = abs
        soldier = NS(ObjectID=11, IsRobotic=lambda: False, IsAlien=lambda: False, IsIncapacitated=lambda: False, TileLocation=1)
        shot = NS(GetMyTemplateName=lambda: 'PistolStandardShot', bRemoved=False, GetMyTemplate=NS,
                  GetSourceWeapon=lambda: NS(OwnerStateObject=lines.ref(11)))
        enemy = NS(ObjectID=21, IsAlive=lambda: True, FindAbility=lambda _: lines.ref(55),
                   TileLocation=0)
        target = NS(PrimaryTarget=lines.ref(21), AdditionalTargets=lines.UCArray())
        args = soldier, shot, enemy, target, 5, 150, 36
        self.assertAlmostEqual(7.4, t.BindEscapeValue(*args))
        self.assertEqual(0, t.BindEscapePremium(6, 4, 150, 36, 96, 96, 96))
        preview.CritBonus = 3
        self.assertEqual(0, t.BindEscapeValue(*args))
        preview.CritBonus = 1
        t.APX_MissionPlanner.HasActiveMissionDeadline = lambda: True
        self.assertEqual(0, t.BindEscapeValue(*args))
        t.APX_MissionPlanner.HasActiveMissionDeadline = lambda: False
        t.APX_ActionEconomy.ProjectAfterAction = lambda a, s, p, *_: not p.append('standard')
        self.assertEqual(0, t.BindEscapeValue(*args))

    def test_last_responder(self):
        """Mindspin and Scything Claws require installed abilities, a susceptible actor and no backup."""
        source = (CLASSES / 'APX_EnemyKnowledge.uc').read_text()
        body = function_body(source, 'SoloPressure').replace("class'APX_LastSoldier'.static.", "Roster.")
        roster = NS(IsAlone=lambda _: True)
        pressure = compile_fragment('SoloPressure', 'Soldier,Enemy', body, dict(
            Roster=roster, eStat_PsiOffense='psi', eStat_Will='will', FClamp=lambda x, a, b: max(a, min(b, x))))
        installed, immune = {'Mindspin'}, set()
        actor = NS(IsEnemyUnit=lambda _: True, IsRobotic=lambda: False, IsImmuneToDamage=immune.__contains__,
                   GetCurrentStat=lambda _: 40)
        enemy = NS(IsAlive=lambda: True, IsIncapacitated=lambda: False, bRemovedFromPlay=False,
                   FindAbility=lambda name: lines.ref(int(name in installed)), GetCurrentStat=lambda _: 60)
        self.assertAlmostEqual(0.16, pressure(actor, enemy))
        immune.add('Mental')
        self.assertEqual(0, pressure(actor, enemy))
        installed.add('ScythingClaws')
        self.assertEqual(0.06, pressure(actor, enemy))
        roster.IsAlone = lambda _: False
        self.assertEqual(0, pressure(actor, enemy))
        immune.clear()
        self.assertAlmostEqual(0.08, pressure(actor, enemy))
        actor.IsRobotic = lambda: True
        self.assertEqual(0, pressure(actor, enemy))
