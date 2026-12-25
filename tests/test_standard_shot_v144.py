"""#512. Direct StandardShot scoring and v144 receipts using native API doubles and actual UC methods."""
from copy import copy
import os
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_standard_shot_v143 as direct
from test_bind_release_attack import effect_state, ref
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_single_shot_outcomes import shot
from test_ui_gating import function_body


def attach_shield(f, unit, remaining=1, origin="EnergyShield", oid=401):
    """Apply one supported additive shield, retaining both the grant and the current value."""
    grant = NS(StatType="eStat_ShieldHP", ModOp="add", StatAmount=5 if origin == "EnergyShieldMk3" else 3)
    effect = NS(Class="X2Effect_EnergyShield", EffectName="EnergyShieldEffect", EffectTickedFn=None,
                EffectAddedFn=None, EffectRemovedFn=None, TickTriggers=UCArray(), ApplyOnTick=UCArray(),
                bCanTickEveryAction=False, bRemoveWhenSourceDamaged=False, bRemoveWhenSourceDies=True,
                bEffectForcesBleedout=False, bInfiniteDuration=False, WatchRule="end", m_aStatChanges=UCArray([grant]))
    active = effect_state(oid, effect, source=unit.ObjectID, target=unit.ObjectID)
    active.StatChanges = UCArray([copy(grant)])
    active.iTurnsRemaining = 2
    active.ApplyEffectParameters.EffectRef = NS(SourceTemplateName=origin)
    unit.stats["eStat_ShieldHP"] = remaining
    unit.AffectedByEffects.append(ref(oid))
    f.s.objects[oid] = active
    return active, effect


def link_bind(f):
    """Attach the actual two-sided Bind fixture to target 21 and the other local soldier."""
    actor, enemy, victim = f.unit, f.enemy, f.scene.b
    f.fx.rules.GetLocalClientPlayerObjectID = lambda: actor.GetAssociatedPlayerID()
    actor.IsFriendlyUnit = lambda other: actor.GetTeam() == other.GetTeam()
    f.s.objects[101] = NS(ObjectID=101, OwnerStateObject=ref(enemy.ObjectID))
    for oid, template in ((200, f.fx.sustain), (201, f.fx.bound)):
        f.s.objects[oid] = effect_state(oid, template, source=enemy.ObjectID, target=victim.ObjectID)
        victim.AffectedByEffects.append(ref(oid))
        enemy.AppliedEffects.append(ref(oid))


def report_for(f):
    """Pass the emitted action through the complete public analyzer and text renderer."""
    log = "\n".join((record(1, "start", "revision=mission-report-v144"),
                     record(2, "decision", "turn=2|history=7"),
                     record(3, "chosen", f.recorder.Emit.call_args.args[1].lstrip("|"))))
    analysis = LOG.analyze_logs([("Launch.log", log)])
    row, = analysis["sessions"][0]["decision_evidence"]["decisions"]
    return row["shot_comparison"], LOG.human_summary(analysis)


class ProtectedChoiceTests(unittest.TestCase):
    """Reuse the existing scan fixture without inheriting or re-running its tests."""

    @classmethod
    def setUpClass(cls):
        """Compile the real UC methods for both abilities and the current frame."""
        direct.StandardShotTests.setUpClass()

    def setUp(self):
        """Create a fresh shooter, two enemies and a same-frame recorder."""
        self.f = direct.StandardShotTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def test_energy_shield_variants(self):
        """Recognize the two stock grants but use only current points. Keep pair scans isolated."""
        f = self.f
        active, effect = attach_shield(f, f.enemy)
        self.assertEqual("", f.begin())
        accepts = f.live.EnergyShieldMatches
        self.assertTrue(accepts(active, effect, 1))
        self.assertTrue(f.live.StableEffects(f.enemy, False, 1))
        self.assertFalse(f.live.StableEffects(f.enemy, True))
        self.assertFalse(f.live.StableEffects(f.enemy, False))
        self.assertTrue(f.price())
        self.assertEqual((0.44, 0.98), (f.store.StandardKill, f.store.StandardShieldLoss))
        for obj, field, value in ((effect, "Class", "OtherSubclass"), (effect, "bRemoveWhenSourceDies", False),
                                  (effect, "WatchRule", "begin"), (effect, "EffectAddedFn", Mock()),
                                  (active, "iTurnsRemaining", 0), (active, "StatChanges", UCArray()),
                                  (active.StatChanges[0], "ModOp", "multiply"),
                                  (active.StatChanges[0], "StatAmount", 5),
                                  (active.ApplyEffectParameters.EffectRef, "SourceTemplateName", "Other")):
            with self.subTest(field=field), patch.object(obj, field, value):
                self.assertFalse(accepts(active, effect, 1))
        self.assertFalse(accepts(active, effect, 4))
        with patch.object(active.StatChanges[0], "StatAmount", 3.5), patch.object(
                effect.m_aStatChanges[0], "StatAmount", 3.5):
            self.assertFalse(accepts(active, effect, 1))
        with patch.object(effect, "EffectTickedFn", Mock(side_effect=AssertionError("never run"))):
            self.assertFalse(f.price())
        attach_shield(f, f.enemy, 5, "EnergyShieldMk3", 402)
        self.assertFalse(f.price())
        f.enemy.AffectedByEffects.pop(0)
        self.assertTrue(f.price())
        self.assertEqual((0, 0), (f.store.StandardLoss, f.store.StandardKill))
        f.enemy.stats["eStat_ShieldHP"] = 0
        self.assertFalse(f.price())
        f.enemy.AffectedByEffects.clear()
        self.assertTrue(f.price())
        self.assertEqual(0, f.store.StandardShieldLoss)

    def test_partial_shield_prevents_hp_loss(self):
        """A three-point hit on 1 shield plus 2 armor earns eight damage points and no kill."""
        f = self.f
        attach_shield(f, f.enemy)
        f.item.GetMyTemplate().BaseDamage.Damage = 3
        f.item.GetMyTemplate().BaseDamage.Spread = 0
        f.ability.GetDamagePreview.return_value = direct.offers.bounds(3, 3)
        f.ability.tables[21] = shot(100, 0, 0)["Breakdown"]
        f.enemy.GetArmorMitigationForUnitFlag.return_value = 2
        self.assertEqual("", f.begin())
        result, kill, _ = f.fx.env["ScoreAttackWithEvidence"](f.ability, f.link, f.enemy, True, DirectShots=f.store)
        self.assertEqual((17, 0, 0, 1), (result, kill, f.store.StandardLoss, f.store.StandardShieldLoss))

    def test_stock_changes_choice_and_survives_recording(self):
        """Synthetic D14 crosses the normal chooser, alternative, frozen receipt, JSON and text."""
        f = self.f
        f.item.GetMyTemplate().BaseDamage.Damage = 5
        f.ability.GetDamagePreview.return_value = direct.offers.bounds(4, 6)
        f.enemy.stats["eStat_HP"] = 2
        f.ability.tables[21] = shot(28, 0, 9)["Breakdown"]
        f.ability.tables[22] = shot(65, 0, 0)["Breakdown"]
        attach_shield(f, f.other)
        self.assertEqual(1, f.fx.choose(ContactHistoryIndex=7)[2])
        stock = f.install_stock(2)
        f.item.upgrades[0] = stock.DataName = "MissDamageUpgrade_Adv"
        names = f.item.GetMyWeaponUpgradeTemplateNames = Mock(wraps=f.item.GetMyWeaponUpgradeTemplateNames)
        weapon = f.ability.GetSourceWeapon = Mock(wraps=f.ability.GetSourceWeapon)
        f.ability.GetDamagePreview.reset_mock()
        f.ability.GetShotBreakdown.reset_mock()
        # The fixture runs the same decision once without and once with the recorder.
        self.assertEqual(0, f.view.choose(ContactHistoryIndex=7)[2])
        f.recorder.CandidateAction(f.unit, "combat", *f.view.order[1:], f.view.view)
        f.recorder.Emit.reset_mock()
        f.view.event(after=f.item.upgrades.clear)
        self.assertEqual((2, 2, 2, 4, 4), (names.call_count, weapon.call_count,
                         f.scene.world.manager.FindItemTemplate.call_count, f.ability.GetShotBreakdown.call_count,
                         f.ability.GetDamagePreview.call_count))
        report, text = report_for(f)
        winner, other = report["selected"], report["alternative"]
        self.assertEqual((21, 28, 1, 2, 0), tuple(winner[k] for k in ("target", "hit", "kill", "loss", "shield_loss")))
        self.assertEqual((22, 0.65, 2.3, 1), tuple(other[k] for k in ("target", "kill", "loss", "shield_loss")))
        self.assertEqual("MissDamageUpgrade_Adv", winner["stock"])
        self.assertEqual((2, 0, 0, 0), tuple(other[k] for k in LOG.EVIDENCE.STOCK_FIELDS[1:]))
        self.assertIn("selected target=21 forecast kill=100.00%", text)
        self.assertIn("shield loss=1.000/1 stock=MissDamageUpgrade_Adv miss damage=2", text)

    def test_per_target_miss_immunity(self):
        """Refuse only the immune slot without substituting a zero or losing the other forecast."""
        f = self.f
        f.install_stock(2).BonusDamage.DamageType = "StockType"
        f.enemy.IsImmuneToDamage = lambda tag: tag == "StockType"
        f.view.choose(ContactHistoryIndex=7)
        f.view.event()
        report, text = report_for(f)
        slots = {report[role]["target"]: report[role] for role in ("selected", "alternative")}
        self.assertEqual({"target": 21, "gate": "miss_effect"}, slots[21])
        self.assertEqual(2, slots[22]["miss_damage"])
        self.assertIn("target=21 forecast miss_effect", text)

    def test_bind_uses_only_remaining_misses(self):
        """The real link grants one release benefit. Assisted rolls cannot also count as misses."""
        f = self.f
        f.install_stock(2)
        f.s.player.MissStreak = 1
        f.ability.tables[21] = shot(50, 0, 10)["Breakdown"]
        link_bind(f)
        self.assertEqual("", f.begin())
        self.assertEqual(1, f.fx.env["ReadBindReleaseThreshold"](f.unit, f.enemy))
        score = f.fx.env["ScoreAttackWithEvidence"]
        plain, kill, _ = score(f.ability, f.link, f.enemy, False, DirectShots=f.store)
        linked, same, share = score(f.ability, f.link, f.enemy, True, DirectShots=f.store)
        self.assertEqual((0.55, 0.55, 35), (kill, same, share))
        self.assertAlmostEqual(40 * 0.90, linked - plain)
        f.scene.world.manager.FindItemTemplate.assert_called_once()
        self.assertEqual(0, f.live.StandardBindMiss(3, 0))
        f.enemy.stats["eStat_ShieldHP"] = 1
        score(f.ability, f.link, f.enemy, True, DirectShots=f.store)
        self.assertEqual(35, f.live.StandardBindMiss(1, 0))
        self.assertEqual(0, f.live.StandardBindMiss(1, 2))
        f.scene.world.manager.FindItemTemplate.assert_called_once()

    def test_same_id_replaced_and_invalid_loadout(self):
        """A replacement object invalidates the frozen weapon even if its ID is reused."""
        f = self.f
        self.assertTrue(f.live.SimpleBase(f.item.GetMyTemplate()))
        self.assertEqual("", f.begin())
        self.assertIs(f.item.GetMyTemplate(), f.live.StandardLoadout())
        f.view.choose(ContactHistoryIndex=7)
        with patch.dict(f.s.objects, {f.item.ObjectID: NS(ObjectID=f.item.ObjectID)}):
            self.assertFalse(f.price())
            self.assertIn("changed_weapon", f.view.fields())
        stock = f.install_stock(2)
        f.item.upgrades[0] = stock.DataName = "Broken|Tag"
        self.assertIsNone(f.live.StandardLoadout())

    def test_receipt_requires_complete_consistent_stock(self):
        """Reject truncated or contradictory v144 data. Keep v143's strict hit probability bound."""
        f, analyzer = self.f, LOG.EVIDENCE
        f.view.choose(ContactHistoryIndex=7)
        row = f.view.event()
        basic = analyzer.shot_comparison(row, 7, True)["selected"]
        self.assertTrue(analyzer.protected_inputs(basic))
        self.assertTrue(analyzer.plausible_elimination(basic))
        self.assertTrue(analyzer.plausible_elimination(dict(basic, hp=3, loss=2, kill=0.6667, hit=100)))
        self.assertIn("stock=-", analyzer.forecast_text(basic))
        self.assertNotIn("stock", analyzer.shot_comparison(row, 7)["selected"])
        for field in ("shield", "shield_loss", *analyzer.STOCK_FIELDS):
            bad = dict(row)
            del bad["alt_shot_" + field]
            self.assertIsNone(analyzer.shot_comparison(bad, 7, True), field)
        for key, value in (("shield", -1), ("shield", float("nan")), ("shield_loss", 1), ("stock", "Ghost"),
                           ("miss_damage", 2), ("miss_pierce", -1), ("miss_ignore_armor", True),
                           ("miss_bypass_shields", 2), ("kill", 1), ("loss", 0), ("part", "5/1/0/2/0")):
            with patch.dict(row, {"shot_" + key: value}):
                self.assertIsNone(analyzer.shot_comparison(row, 7, True), key)
        facts = dict(basic, hp=2, loss=2, kill=1, hit=25, shield=1, armor=3, stock="Part", miss_damage=2)
        self.assertFalse(analyzer.plausible_elimination(facts))
        facts.update(miss_bypass_shields=1, miss_ignore_armor=1)
        self.assertTrue(analyzer.plausible_elimination(facts))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class AdventShieldContract(unittest.TestCase):
    """Verify the two shield factories, applied change and expiry against the private WOTC sources."""

    def test_grant_and_expiry(self):
        """Check caster and ally grants, shield depletion, timing and stat removal."""
        sdk = direct.regen.NativeContracts().sdk
        source = sdk("X2Ability_AdventShieldbearer")
        for suffix, amount in (("", "HP"), ("Mk3", "Mk3_HP")):
            create = function_body(source, "CreateEnergyShield" + suffix + "Ability")
            self.assertIn("'EnergyShield" + suffix + "'", create)
            self.assertIn("default.ENERGY_SHIELD_" + amount, create)
            self.assertIn("AddShooterEffect(ShieldedEffect)", create)
            self.assertIn("AddMultiTargetEffect(ShieldedEffect)", create)
        grant = function_body(source, "CreateShieldedEffect")
        self.assertIn("new class'X2Effect_EnergyShield'", grant)
        self.assertIn("default.ENERGY_SHIELD_DURATION, false, true, , eGameRule_PlayerTurnEnd", grant)
        self.assertIn("AddPersistentStatChange(eStat_ShieldHP, ShieldHPAmount)", grant)
        self.assertIn("NewEffectState.StatChanges = m_aStatChanges", sdk("X2Effect_PersistentStatChange"))
        energy = sdk("X2Effect_EnergyShield")
        self.assertIn('EffectName="EnergyShieldEffect"', energy)
        self.assertIn("'ShieldsExpended', EffectGameState.OnShieldsExpended", energy)
        self.assertIn("RemoveEffect(", function_body(sdk("XComGameState_Effect"), "OnShieldsExpended"))
        self.assertIn("UnApplyEffectFromStats", function_body(sdk("X2Effect_ModifyStats"), "OnEffectRemoved"))
