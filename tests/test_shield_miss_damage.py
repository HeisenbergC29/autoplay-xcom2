"""#510. Read an equipped stock and compare the UC forecast with discrete WOTC outcomes."""
from itertools import product
import os
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_bind_miss_v96 as bind
import test_regeneration_choice_v106 as regen
from test_live_unit_stats import UCArray
from test_single_shot_outcomes import aim_counts, shot
from test_ui_gating import function_body


def protected(*args, shield=0, miss=0, stock_pierce=0, ignore=False, bypass=False, **kwargs):
    """Extend a #506 fixture with independent, pre-mitigation miss data and dirty outputs."""
    case = shot(*args, **kwargs)
    case.update(Shield=shield, MissDamage=miss, MissPierce=stock_pierce, bIgnoreMissArmor=ignore,
                bBypassMissShields=bypass, ExpectedShieldLoss=99)
    return case


def take_damage(raw, armor, pierce, shield, hp):
    """Replay the SDK split and recombination, including the partial-shield branch."""
    mitigation = max(0, armor - pierce)
    if mitigation >= raw:
        mitigation = max(0, raw - 1)
    damage = raw - mitigation
    absorbed = 0
    if shield:
        before = damage + mitigation
        if before <= shield:
            damage, absorbed = 0, before
        else:
            absorbed = shield
            residue = before - shield
            damage = residue - mitigation if residue > mitigation else 0
    return int(damage >= hp), min(hp, damage), absorbed


def enumerate_losses(case):
    """Count individual aim, spread and +1 rolls. The miss never uses either hit roll."""
    part, hp = case["Part"], case["Health"]
    chances = aim_counts(case["Breakdown"], case["EffectiveChance"])
    armor, shield = case["Armor"], case["Shield"]
    miss = take_damage(case["MissDamage"], 0 if case["bIgnoreMissArmor"] else armor,
                       case["MissPierce"], 0 if case["bBypassMissShields"] else shield, hp)
    rolls = 100 * (2 * part.Spread + 1)
    totals = [value * rolls * chances[3] for value in miss]
    for offset, bonus in product(range(-part.Spread, part.Spread + 1), range(100)):
        base = part.Damage + offset + int(bonus < part.PlusOne)
        for slot, raw in enumerate((base, base + part.Crit, int(base * case["GrazeMultiplier"]))):
            outcome = take_damage(raw, armor, part.Pierce, shield, hp)
            for index, value in enumerate(outcome):
                totals[index] += value * chances[slot]
    return tuple(value / (100 * rolls) for value in totals)


class ProtectedShotTests(unittest.TestCase):
    """Exercise the actual UC tally with controlled native tables, without executing a shot."""

    @classmethod
    def setUpClass(cls):
        """Compile the shared estimator once for the arithmetic cases."""
        regen.FollowUpTests.setUpClass()
        cls.reader = regen.FollowUpTests.reader

    def test_defense_contract(self):
        """Unknowns, fractions and inconsistent dormant stocks cannot become free damage."""
        valid = self.reader.ValidShotDefense
        self.assertTrue(valid(0, 0, 0, 0))
        self.assertTrue(valid(4, 3, 1, 7))
        for args in ((1.5, 0, 2, 0), (0, 0.5, 2, 0), (0, -1, 0, 0), (0, 0, -1, 0),
                     (0, 0, 2, -1), (0, 0, 0, 1), (0, float("nan"), 2, 1),
                     (0, 2**24 + 1, 0, 0), (0, 0, 2**24 + 1, 0), (0, 0, 2, 2**24 + 1)):
            self.assertFalse(valid(*args), args)

    def test_hits_then_miss(self):
        """One shared starting shield, independent piercing and no second armor floor."""
        tally = NS(Armor=2, Shield=1, Health=2, LethalWeight=0, LossWeight=0, ShieldWeight=0,
                   NormalShare=50, CritShare=0, GrazeShare=0, DamageThreshold=0, HealBudget=0)
        case = protected(50, 0, 0, damage=3, spread=0, pierce=2)
        point = self.reader.AddShotHits(case["Part"], 0.5, tally)
        self.assertEqual((100, 5000, 10000, 5000), (point, tally.LethalWeight, tally.LossWeight, tally.ShieldWeight))
        self.reader.AddShotMiss(3, 0, False, False, 50 * point, tally)
        self.assertEqual((5000, 10000, 10000), (tally.LethalWeight, tally.LossWeight, tally.ShieldWeight))

    def test_police_station_effects(self):
        """Synthetic loss sizes from H744 and H751, without modeling reaction accuracy or gear."""
        estimate = self.reader.EstimateProtectedShot
        first = protected(100, 0, 0, hp=7, shield=3, armor=1, damage=9, spread=0)
        self.assertEqual((True, 0, 5, 3), estimate(**first))
        second = protected(0, 0, 0, hp=2, miss=2)
        for value in (2, 3):
            second["MissDamage"] = value
            self.assertEqual((True, 1, 2, 0), estimate(**second))
        second.update(MissDamage=3, Shield=4)
        self.assertEqual((True, 0, 0, 3), estimate(**second))
        second.update(MissDamage=0)
        self.assertEqual((True, 0, 0, 0), estimate(**second))

    def test_assisted_misses_are_disjoint(self):
        """A converted miss can even cost a kill if the miss alone bypasses shields."""
        for assisted in (40, 65, 100):
            case = protected(40, 0, 0, assisted, hp=2, shield=8, damage=3, spread=0, miss=3, bypass=True)
            known, kill, loss, shield = self.reader.EstimateProtectedShot(**case)
            self.assertTrue(known)
            self.assertAlmostEqual((100 - assisted) / 100, kill)
            self.assertAlmostEqual(2 * kill, loss)
            self.assertAlmostEqual(3 * assisted / 100, shield)

    def test_bad_evidence_zeros_all_outputs(self):
        """An unconfirmed stock, preview or aim must not yield a partial shield forecast."""
        for key, value in (("bEffectsConfirmed", False), ("MissDamage", -1), ("MissPierce", -1),
                           ("Shield", 0.5), ("AllowsShield", 0), ("EffectiveChance", 1)):
            case = protected(miss=2, shield=3)
            case[key] = value
            self.assertEqual((False, 0, 0, 0), self.reader.EstimateProtectedShot(**case), key)

    def test_protected_distribution(self):
        """Vary only combinations with shields or stocks beyond the #506 hit matrix."""
        tables = ((28, 0, 9, 28), (25, 30, 8, 57), (65, 11, 16, 100))
        defenses = ((0, 3, 0), (1, 3, 2), (3, 0, 0), (4, 1, 3), (10, 4, 1))
        stocks = ((0, 0, False, False), (1, 0, False, False), (3, 2, False, False),
                  (2, 0, True, False), (3, 0, False, True), (2, 0, True, True))
        for table, (shield, armor, pierce), (miss, other, ignore, bypass) in product(tables, defenses, stocks):
            if not shield and not miss:
                continue
            case = protected(*table, hp=2, spread=3, plus=37, armor=armor, pierce=pierce, shield=shield,
                             miss=miss, stock_pierce=other, ignore=ignore, bypass=bypass)
            with self.subTest(table=table, shield=shield, miss=miss, ignore=ignore, bypass=bypass):
                known, *actual = self.reader.EstimateProtectedShot(**case)
                self.assertTrue(known)
                for observed, expected in zip(actual, enumerate_losses(case), strict=True):
                    self.assertAlmostEqual(expected, observed)


class InstalledStockTests(unittest.TestCase):
    """Verify the exact reader against the same history and native identities as Bind."""

    def setUp(self):
        """Equip an arbitrarily named stock and supply a normal direct-shot effect."""
        source = self.source = bind.BindMissTests()
        source.setUp()
        f = self.fx = source.fx
        f.ability.GetMyTemplateName = lambda: "StandardShot"
        f.miss.EffectDamageValue.BonusDamageInfo = UCArray()
        self.stock = source.upgrade
        self.stock.BonusDamage.BonusDamageInfo = UCArray()
        self.stock.FreeKillFn = self.stock.FreeFireCostFn = None
        self.stock.BonusAbilities = UCArray()

    def read(self):
        """Pass a stale output to verify it is cleared even on an early rejection."""
        f = self.fx
        return f.env["ReadStock"](f.attacker, f.enemy, f.ability, f.miss, object())

    def test_simple_upgrade(self):
        """Reject random, compound, callback-driven or mismatched damage declarations."""
        simple = self.fx.env["SimpleUpgrade"]
        self.assertTrue(simple(self.stock, "Miss"))
        self.assertFalse(simple(self.stock, "Other"))
        for key, value in (("Spread", 1), ("Crit", 1), ("PlusOne", 100), ("Rupture", 1), ("Shred", 1),
                           ("Pierce", -1), ("Damage", 0), ("BonusDamageInfo", UCArray([1]))):
            with self.subTest(key=key), patch.object(self.stock.BonusDamage, key, value):
                self.assertFalse(simple(self.stock, "Miss"))
        for key, value in (("FreeKillFn", Mock()), ("FreeFireCostFn", Mock()), ("BonusAbilities", UCArray([1]))):
            with self.subTest(key=key), patch.object(self.stock, key, value):
                self.assertFalse(simple(self.stock, "Miss"))

    def test_resolve_complete_list(self):
        """A harmless companion can coexist. An unknown later slot invalidates the first match."""
        other = NS(DataName="Magazine", BonusDamage=bind.damage(0, ""), FreeKillFn=None,
                   FreeFireCostFn=None, BonusAbilities=UCArray())
        other.BonusDamage.BonusDamageInfo = UCArray()
        source = self.source
        source.manager.FindItemTemplate.side_effect = {u.DataName: u for u in (other, self.stock)}.get
        for names, valid, result in (([], True, None), (["", "Magazine"], True, None),
                                     (["Magazine", "RenamedPart"], True, self.stock),
                                     (["RenamedPart", "Unknown"], False, None),
                                     (["RenamedPart", "RenamedPart"], False, None)):
            source.names[:] = names
            self.assertEqual((valid, result), self.fx.env["ResolveInstalled"](source.item, "Miss", True, object()))
            resolved, stock = self.fx.env["StockSource"](self.fx.history, self.fx.attacker, self.fx.ability,
                                                        self.fx.miss, object())
            self.assertIs(source.item if valid else None, resolved)
            self.assertIs(result, stock)
            self.assertEqual((valid, result), self.read())

    def test_stock_item_identity(self):
        """Require the actual effect and item. Reaction shots and intrinsic damage stay outside."""
        f, source = self.fx, self.source
        item = f.env["StockItem"]
        args = f.history, f.attacker, f.ability, f.miss
        self.assertIs(source.item, item(*args))
        for obj, key, value in ((f.miss.EffectDamageValue, "Crit", 1), (f.miss.EffectDamageValue, "Shred", 1),
                                (f.tpl.AbilityToHitCalc, "bReactionFire", True),
                                (source.weapon, "ExtraDamage", UCArray([bind.damage(1, "Other")])),
                                (f.ability, "GetMyTemplateName", lambda: "OverwatchShot"),
                                (f.ability, "SourceAmmo", bind.attacks.ref(401)),
                                (f.ability, "GetSourceWeapon", lambda: None)):
            with self.subTest(key=key), patch.object(obj, key, value):
                self.assertIsNone(item(*args))
        self.assertIsNone(item(*args[:3], NS(DamageTag="Miss")))
        with patch.object(f.tpl, "bAllowAmmoEffects", False), patch.object(source.item, "HasLoadedAmmo", lambda: True):
            self.assertIsNone(item(*args))

    def test_immune_or_stale_is_unknown(self):
        """Never treat redirection, immunity or an advanced frame as proof of no stock."""
        f = self.fx
        self.assertEqual((True, self.stock), self.read())
        for obj, key, value in ((f.enemy, "IsImmuneToDamage", lambda _: True),
                                (f.enemy, "GetRupturedValue", lambda: 1), (f.attacker, "bRemoved", True),
                                (f.history, "GetGameStateFromHistory", Mock(side_effect=[f.frame, object()])),
                                (f.history, "GetCurrentHistoryIndex", Mock(side_effect=[42, 43]))):
            with self.subTest(key=key), patch.object(obj, key, value):
                self.assertEqual((False, None), self.read())
        f.redirectors.append("Redirect")
        f.enemy.GetUnitAffectedByEffectState = lambda _: object()
        self.assertEqual((False, None), self.read())

    def test_d14_from_equipped_stock_to_forecast(self):
        """Follow real UC item and effect readers through a synthetic D14 table to all three outputs."""
        regen.FollowUpTests.setUpClass()
        estimate = regen.FollowUpTests.reader.EstimateProtectedShot
        effect = self.fx.env["MissEffect"](self.fx.tpl)
        for amount, shield, expected in ((0, 0, (0.28, 0.56, 0)), (1, 0, (0.28, 1.28, 0)),
                                         (2, 0, (1, 2, 0)), (3, 1, (0.94, 1.94, 1))):
            self.source.names[:] = [self.stock.DataName] if amount else []
            self.stock.BonusDamage.Damage = amount
            valid, stock = self.read()
            self.assertTrue(valid)
            case = protected(28, 0, 9, damage=5, hp=2, shield=shield, miss=stock.BonusDamage.Damage if stock else 0,
                             stock_pierce=stock.BonusDamage.Pierce if stock else 0,
                             ignore=effect.bIgnoreArmor, bypass=effect.bBypassShields)
            case["bEffectsConfirmed"] = valid
            self.assertEqual((True, *expected), estimate(**case))
        self.stock.GetBonusAmountFn.assert_not_called()


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class ShieldStockContracts(unittest.TestCase):
    """Cover native branches beyond the existing Bind, fixed armor and TLE config tests."""

    def test_partial_shield_recomputation(self):
        """Check the partial-shield zero case and the actual shield debit before HP resolution."""
        take = function_body(regen.NativeContracts().sdk("XComGameState_Unit"), "TakeDamage")
        tokens = ("!bIgnoreShields", "DamageAmountBeforeArmor = DamageAmount + MitigationAmount",
                  "if (DamageAmountBeforeArmorMinusShield > 0)", "DamageAbsorbedByShield = ShieldHP",
                  "if (PostShield_MitigationAmount > MitigationAmount)",
                  "PostShield_DamageAmount = (DamageAmountBeforeArmorMinusShield - MitigationAmount)",
                  "PostShield_DamageAmount = 0", "DamageAbsorbedByShield = DamageAmountBeforeArmor",
                  "DmgResult.ShieldHP = DamageAbsorbedByShield", "ModifyCurrentStat( eStat_ShieldHP",
                  "OverkillDamage = (GetCurrentStat( eStat_HP )) - DmgResult.DamageAmount")
        offset = 0
        for token in tokens:
            offset = take.index(token, offset) + len(token)

    def test_stock_value_path(self):
        """Verify each factory and distinguish the display callback from applied damage."""
        sdk = regen.NativeContracts().sdk
        default = sdk("X2Ability").split("Name=DefaultWeaponUpgradeMissDamage", 1)[1].split("End Object", 1)[0]
        for field in ("bApplyOnHit=false", "bApplyOnMiss=true", "bIgnoreBaseDamage=true",
                      'DamageTag="Miss"', "bAllowWeaponUpgrade=true", "bAllowFreeKill=false"):
            self.assertIn(field, default)
        upgrades = sdk("X2Item_DefaultUpgrades")
        for factory, tier in (("Basic", "Bsc"), ("Advanced", "Adv"), ("Superior", "Sup")):
            create = function_body(upgrades, f"Create{factory}MissDamageUpgrade")
            self.assertIn(f"'MissDamageUpgrade_{tier}'", create)
            self.assertIn(f"Template.BonusDamage = default.MISS_DAMAGE_{tier.upper()}", create)
        self.assertIn("MISS_DAMAGE_EMPOWER_BONUS", function_body(upgrades, "GetDamageBonusAmount"))
        effect = sdk("X2Effect_ApplyWeaponDamage")
        calc = function_body(effect, "CalculateDamageAmount")
        self.assertNotRegex(calc, r"GetBonusAmountFn|GetDamageBonusAmount|MISS_DAMAGE_EMPOWER_BONUS")
        self.assertIn("UpgradeTemplateBonusDamage = WeaponUpgradeTemplate.BonusDamage", calc)
        self.assertIn("UpgradeDamageValue.Pierce += UpgradeTemplateBonusDamage.Pierce", calc)
        self.assertIn("UpgradeDamageValue.Damage += UpgradeTemplateBonusDamage.Damage", calc)
        self.assertIn("&& !bIgnoreArmor", calc)
        self.assertIn("|| bBypassShields", function_body(effect, "OnEffectAdded"))
