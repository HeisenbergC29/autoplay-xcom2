"""#532. Execute linked Bind, native-slot ranking, order checks and v151 report parsing on engine doubles."""
from copy import copy, deepcopy
import os
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_aid_choice_v140 as orders
import test_shield_miss_damage as split
import test_standard_shot_v144 as prior
from test_bind_release_attack import effect_state, ref
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_single_shot_outcomes import shot
from test_ui_gating import function_body


def binding(f):
    """Complete the old victim-only fixture with the SDK's source-side child, never executing callbacks."""
    prior.link_bind(f)
    f.scene.b.IsAbleToAct = lambda: False
    f.enemy.AppliedEffectNames = UCArray(["BindSustainedEffect", "BoundStatus", "BoundStatus"])
    link, bound = f.fx.sustain, copy(f.fx.bound)
    link.EffectName = "BindSustainedEffect"
    link.EffectsToRemoveFromSource = UCArray(["BoundStatus"])
    for template in (link, bound):
        template.bInfiniteDuration = template.bRemoveWhenSourceDies = True
        template.WatchRule = "begin"
    vars(bound).update(EffectTickedFn=None, ApplyOnTick=UCArray(), TickTriggers=UCArray(),
                       bCanTickEveryAction=True, bRemoveWhenSourceDamaged=False, bEffectForcesBleedout=False)
    child = effect_state(202, bound, source=21, target=21)
    f.s.objects[202] = child
    f.enemy.AppliedEffects.append(ref(202))
    f.enemy.AffectedByEffects.append(ref(202))
    return child


def read_order(f, revision="v151"):
    """Read the real prepared and emitted slot fields through both public analyzer outputs."""
    text = "\n".join((record(1, "start", "revision=mission-report-" + revision),
                      record(2, "decision", "turn=3|history=7"),
                      record(3, "chosen", f.recorder.Emit.call_args.args[1].lstrip("|"))))
    analysis = LOG.analyze_logs([("Launch.log", text)])
    decision, = analysis["sessions"][0]["decision_evidence"]["decisions"]
    return decision["shot_comparison"], LOG.human_summary(analysis)


def dispatch_case(f):
    """Use the production Ready and MakeDecision fragments, substituting only native interfaces."""
    actor, action, slot, score = f.view.order
    rules = f.scene.world.rules
    world = NS(NumRebuilds=0)
    target = Mock(side_effect=lambda oid, index: f.s.objects.get(oid) if index == 7 else None)
    approach = orders.orders.comparison(world, XCOMHISTORY=f.fx.history, TACTICALRULES=rules,
                                        PlannedTarget=target, Squad=f.live.APX_SquadPlanner)
    driver = f.view.driver
    timing = NS(self=driver, MatchesOrder=lambda *_: False, XCOMHISTORY=f.fx.history,
                TACTICALRULES=rules, WorldInfo=NS(Pauser=None), IsCurrentAidDecision=driver.IsCurrentAidDecision,
                MissionRecorder=None, DetonationCaptureFrame=f.s.frame, FMax=max)
    return NS(before=deepcopy(action), order=(False, actor, slot, score, UCArray(), None), index=7,
              t=timing, map=approach, pawn=timing.WorldInfo, move=Mock(), cast=Mock())


class BindShotTests(unittest.TestCase):
    """Share one compiled set of UC methods. Reset the live history and the native action per test."""

    @classmethod
    def setUpClass(cls):
        """Compile once without inheriting historical tests."""
        prior.direct.StandardShotTests.setUpClass()

    def setUp(self):
        """Provide a local rifle, active sustain, living squadmate and one competing legal target."""
        f = self.f = prior.direct.StandardShotTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.child = binding(f)
        f.fx.env["Regeneration"].AdjustShot = f.reader.AdjustShot
        self.enterContext(patch.dict(f.reader.AdjustShot.__globals__, XCOMHISTORY=f.fx.history))
        self.score = f.fx.env["ScoreAttackWithEvidence"]

    def d14(self, stock=1, competing=72):
        """Set the D14 raw range and HP with a controlled graze share and competing shot."""
        f = self.f
        f.item.GetMyTemplate().BaseDamage.Damage = 5
        f.ability.GetDamagePreview.return_value = prior.direct.offers.bounds(4, 6)
        f.enemy.stats["eStat_HP"] = 2
        f.ability.tables[21] = shot(28, 0, 9)["Breakdown"]
        f.ability.tables[22] = shot(competing, 0, 0)["Breakdown"]
        if stock:
            f.install_stock(stock)

    def test_source_link_and_missing_evidence(self):
        """Accept only the matching child with one mobility change and the correct removal rule."""
        f = self.f
        read = f.live.APX_CombatPlanner.ReadBindingSource
        self.assertIs(f.s.objects[200], read(f.unit, f.enemy, self.child))
        effect = self.child.GetX2Effect()
        for obj, key, wrong in ((self.child, "bRemoved", True), (effect, "bCanTickEveryAction", False),
                                (effect, "WatchRule", "end"), (effect, "m_aStatChanges", UCArray(effect.m_aStatChanges * 2)),
                                (self.child.ApplyEffectParameters, "AbilityStateObjectRef", ref(102)),
                                (self.child.ApplyEffectParameters, "SourceStateObjectRef", ref(22)),
                                (f.s.objects[201], "bRemoved", True), (f.fx.sustain, "bRemoveWhenSourceDies", False),
                                (f.fx.sustain, "EffectsToRemoveFromSource", UCArray(["Other"])),
                                (f.enemy, "AppliedEffects", UCArray(f.enemy.AppliedEffects[:2]))):
            with self.subTest(field=key), patch.object(obj, key, wrong):
                self.assertIsNone(read(f.unit, f.enemy, self.child))
        self.assertEqual("", f.begin())
        self.assertFalse(f.live.StableEffects(f.enemy, True))
        with patch.object(effect, "EffectTickedFn", Mock(side_effect=AssertionError("callback"))):
            self.assertFalse(f.price())
        f.enemy.AffectedByEffects.append(ref(202))
        self.assertFalse(f.price())

    def test_d14_to_local_order_and_analysis(self):
        """Check one frozen target decision with or without recording and no speculative follow-up."""
        f = self.f
        self.d14()
        self.assertEqual(0, f.view.choose(ContactHistoryIndex=7)[2])
        case = dispatch_case(f)
        # With the same kill and injury model, omitting 9 graze points would reverse the ranking.
        score = f.view.order[3]
        self.assertAlmostEqual(75.3066666667, score)
        self.assertLess(score - 40 * 0.09, 74.2)
        self.assertFalse(case.map.HasGap())
        self.assertTrue(case.map.TargetsBind(case.before, 0, 7))
        self.assertFalse(case.map.TargetsBind(case.before, -1, 7))
        self.assertFalse(case.map.TargetsBind(case.before, 2, 7))
        receipt = f.view.event(after=lambda: orders.submission(case, 9))
        self.assertAlmostEqual(74.2, receipt["alt_score"])
        case.cast.assert_called_once_with(case.before, 0, [])
        case.move.assert_not_called()
        self.assertEqual(4, f.ability.GetShotBreakdown.call_count)
        self.assertEqual(4, f.ability.GetDamagePreview.call_count)
        f.s.objects[200].bRemoved = True
        f.enemy.AffectedByEffects.clear()
        f.enemy.AppliedEffects.clear()
        f.enemy.AppliedEffectNames.clear()
        f.scene.b.AffectedByEffects.clear()
        report, text = read_order(f)
        winner = report["selected"]
        self.assertEqual((21, 0.28, 1.28), (winner["target"], winner["kill"], winner["loss"]))
        self.assertEqual(dict(gate="priced", effect=200, victim=2, threshold=1, reached=1, release=1,
                              miss_pct=72), winner["bind"])
        self.assertNotIn("bind", report["alternative"])
        self.assertIn("release=100.00% qualifying misses=72%", text)
        self.assertNotIn("bind", read_order(f, "v150")[0]["selected"])
        self.assertEqual(1, f.fx.choose(ContactHistoryIndex=7)[2])

    def test_damage_only_changes_choice(self):
        """A qualifying graze rescues without killing. A shield can make every graze harmless."""
        f = self.f
        self.d14(stock=0, competing=38)
        f.enemy.stats["eStat_HP"] = 8
        f.enemy.GetMaxStat.return_value = 8
        self.assertEqual("", f.begin())
        plain, kill, _ = self.score(f.ability, f.link, f.enemy, False, DirectShots=f.store)
        linked, same, miss = self.score(f.ability, f.link, f.enemy, True, DirectShots=f.store)
        self.assertEqual((0, 0, 0), (kill, same, miss))
        self.assertAlmostEqual(40 * 0.28, linked - plain)
        prior.attach_shield(f, f.enemy, 3)
        f.view.choose(ContactHistoryIndex=7)
        f.view.event()
        report, _ = read_order(f)
        self.assertNotIn("bind", report["selected"])
        self.assertEqual(0.19, report["alternative"]["bind"]["release"])

    def test_partial_link_retains_previous_price(self):
        """A missing source child keeps the older minimum-hit estimate, clearly identified in v151."""
        f = self.f
        self.d14()
        f.enemy.AffectedByEffects.clear()
        f.enemy.AppliedEffects.pop()
        self.assertEqual(1, f.view.choose(ContactHistoryIndex=7)[2])
        receipt = f.view.event()
        report, text = read_order(f)
        self.assertAlmostEqual(75.3066666667 - 40 * 0.09, receipt["alt_score"])
        self.assertEqual({"gate": "source_unverified"}, report["alternative"]["bind"])
        self.assertIn("Bind=source_unverified", text)

    def test_assisted_slot_with_armor_and_piercing(self):
        """Keep five converted hits out of the stock branch and count each piercing source once."""
        f = self.f
        self.d14()
        f.s.player.MissStreak = 1
        f.ability.tables[21] = shot(90, 15, 20)["Breakdown"]
        f.unit.stats["eStat_ArmorPiercing"] = 1
        f.enemy.GetArmorMitigationForUnitFlag.return_value = 2
        prior.attach_shield(f, f.enemy, 1)
        f.view.choose(ContactHistoryIndex=7)
        f.view.event()
        winner = read_order(f)[0]["selected"]
        self.assertEqual((95, 0), (winner["hit"], winner["bind"]["miss_pct"]))
        self.assertAlmostEqual(0.75, winner["kill"])
        self.assertAlmostEqual(0.75 + 0.20 / 3, winner["bind"]["release"])

    def test_verified_zero_and_stale_slot(self):
        """No residual HP damage gives a verified zero. A different target or epoch gives no forecast."""
        f = self.f
        prior.attach_shield(f, f.enemy, 5, "EnergyShieldMk3")
        self.assertEqual("", f.begin())
        self.assertTrue(f.price())
        value = f.live.StandardBindValue
        self.assertEqual(0, value(1, f.unit, f.ability, f.enemy))
        self.assertLess(value(1, f.unit, f.ability, f.other), 0)
        self.assertLess(value(2, f.unit, f.ability, f.enemy), 0)
        with patch.object(f.scene.world.rules, "GetCachedUnitActionPlayerRef", return_value=ref(8)):
            self.assertLess(value(1, f.unit, f.ability, f.enemy), 0)
        with patch.object(f.enemy, "IsImmuneToDamage", return_value=True):
            self.assertFalse(f.price())
            self.assertLess(value(1, f.unit, f.ability, f.enemy), 0)

    def test_threshold_versus_death(self):
        """An inclusive damage threshold above remaining HP overlaps death, never add both."""
        f = self.f
        self.d14(stock=0)
        f.fx.sustain.FragileAmount = 5
        f.view.choose(ContactHistoryIndex=7)
        f.view.event()
        result = read_order(f)[0]["alternative"]
        self.assertAlmostEqual(0.19 * 2 / 3, result["bind"]["reached"])
        self.assertEqual(0.28, result["bind"]["release"])

    def test_unavailable_or_last_soldier(self):
        """Native ammo, AP, LOS, lost control and D47 without another living member exclude rescue."""
        f = self.f
        self.d14()
        for code in ("AA_CannotAfford_AmmoCost", "AA_CannotAfford_ActionPoints", "AA_NoTargets"):
            with patch.object(f.action, "AvailableCode", code):
                self.assertFalse(f.fx.choose(ContactHistoryIndex=7)[0])
        f.ability.GetShotBreakdown.assert_not_called()
        with patch.object(f.fx, "visible", UCArray([ref(22)])):
            self.assertEqual(1, f.fx.choose(ContactHistoryIndex=7)[2])
        for obj, method, value in ((f.scene.b, "IsAlive", False), (f.unit, "GetAssociatedPlayerID", 8)):
            with patch.object(obj, method, return_value=value):
                self.assertEqual(0, f.fx.env["ReadBindReleaseThreshold"](f.unit, f.enemy))
        with patch.object(f.s.objects[200].ApplyEffectParameters, "TargetStateObjectRef", ref(1)):
            self.assertEqual(0, f.fx.env["ReadBindReleaseThreshold"](f.unit, f.enemy))

    def test_revalidate_before_order(self):
        """A changed local turn, weapon owner, unit, cache or target cancels the real dispatch fragment."""
        f = self.f
        self.d14()
        f.view.choose(ContactHistoryIndex=7)
        case = dispatch_case(f)
        for obj, field, value in ((f.unit, "GetAssociatedPlayerID", lambda: 8),
                                  (f.ability, "OwnerStateObject", ref(21)),
                                  (f.action, "AvailableCode", "AA_CannotAfford_AmmoCost"),
                                  (f.link, "PrimaryTarget", ref(22)), (f.cache, "LastUpdateHistoryIndex", 8),
                                  (f.scene.world.rules, "GetCachedUnitActionPlayerRef", lambda: ref(8)),
                                  (case.pawn, "Pauser", 1)):
            with self.subTest(field=field), patch.object(obj, field, value):
                orders.submission(case, 9)
                case.cast.assert_not_called()
        with patch.object(f.fx.history, "GetCurrentHistoryIndex", return_value=8):
            orders.submission(case, 9)
            case.cast.assert_not_called()

    def test_fallback_and_malformed_receipt(self):
        """Invalidate a contradictory forecast. Missing native tables keep v150 and a reason."""
        f = self.f
        self.d14()
        f.view.choose(ContactHistoryIndex=7)
        receipt = f.view.event()
        compare = LOG.EVIDENCE.shot_comparison
        self.assertIsNotNone(compare(receipt, 7, True, True))
        for key, wrong in (("shot_bind_reached", 0.91), ("shot_bind_threshold", 0), ("bind_miss_pct", 71),
                           ("shot_bind_release", 0.99), ("shot_bind_effect", None), ("shot_bind_victim", 1),
                           ("shot_table", "29/0/-1/72"), ("shot_part", "5/4/0/2/0"), ("shot_kill", 0.21)):
            with patch.dict(receipt, {key: wrong}):
                self.assertIsNone(compare(receipt, 7, True, True), key)
        f.ability.tables[21].ResultTable[0] += 1
        self.assertEqual("", f.begin())
        fallback = self.score(f.ability, f.link, f.enemy, True)
        self.assertEqual(fallback, self.score(f.ability, f.link, f.enemy, True, DirectShots=f.store))
        self.assertEqual("|shot_gate=preview_or_table", f.store.StandardFields)

    def test_distributions_and_private_counter(self):
        """Use two HP limits in an independent SDK replay. Do not credit any previous injury."""
        estimate = self.f.reader.EstimateProtectedShot
        for threshold in (1, 2, 4, 7):
            for args in ((25, 30, 8, 57), (50, 5, 15, 65)):
                case = split.protected(*args, damage=4, spread=2, plus=37, armor=2, pierce=1, shield=1,
                                       miss=3, stock_pierce=1, hp=3)
                ok, kill, _, _, reached = estimate(**case, DamageThreshold=threshold, ThresholdChance=99)
                self.assertTrue(ok)
                self.assertAlmostEqual(split.enumerate_losses(dict(case, Health=threshold))[0], reached)
                self.assertAlmostEqual(split.enumerate_losses(case)[0], kill)
        for value in (-1, 2**24 + 1):
            self.assertEqual((False, 0, 0, 0, 0), estimate(**case, DamageThreshold=value, ThresholdChance=99))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC source")
class BindShotSDK(unittest.TestCase):
    """Complement the v96 listener and configuration tests with source linkage and reset timing."""

    def test_source_status_and_reset(self):
        """Pin the source-side exception and the private counter's lifetime to the supplied SDK."""
        sdk = prior.direct.regen.NativeContracts().sdk
        create = function_body(sdk("X2Ability_Viper"), "CreateBindAbility")
        self.assertIn("CreateBoundStatusEffect(1, true, false)", create)
        self.assertIn("Template.AddShooterEffect(BoundEffect)", create)
        self.assertIn("EffectsToRemoveFromSource.AddItem(BoundEffect.EffectName)", create)
        self.assertIn("bCanTickEveryAction = true", function_body(sdk("X2StatusEffects"), "CreateBoundStatusEffect"))
        self.assertIn("var private float DamageTakenThisFullTurn", sdk("XComGameState_Effect"))
        self.assertIn("DamageTakenThisFullTurn = 0", function_body(sdk("XComGameState_Effect"), "TickEffect"))
        removal = function_body(sdk("X2Effect_Sustained"), "OnEffectRemoved")
        for side in ("Source", "Target"):
            self.assertIn("EffectsToRemoveFrom" + side + ".Find(PersistentEffect.EffectName)", removal)
