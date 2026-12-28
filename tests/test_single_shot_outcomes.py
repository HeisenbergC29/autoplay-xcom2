"""#506. Execute the isolated UC estimator and compare it with exhaustive discrete rolls.

The fixture supplies confirmed inputs, not an engine execution or a native firing order.
"""
from collections import Counter
from itertools import product
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_regeneration_choice_v106 as regen
import test_shot_offers as offers
from test_live_unit_stats import UCArray
from test_ui_gating import function_body


def shot(raw=98, crit=0, graze=32, assisted=None, damage=4, spread=1, plus=0, bonus=2,
         pierce=0, hp=3, armor=0, multiplier=0.5):
    """Build matching native bounds and a finalized table, retaining signed success."""
    hit = min(raw, 100)
    table = regen.shot_table(hit)
    table.FinalHitChance = raw
    table.ResultTable[:3] = [hit - crit - graze, crit, graze]
    part = offers.weapon_damage()
    part.Damage, part.Spread, part.PlusOne = damage, spread, plus
    part.Crit, part.Pierce, part.BonusDamageInfo = bonus, pierce, UCArray()
    low, high, allowance = offers.bounds(damage - spread, damage + spread + int(plus > 0), pierce)
    return dict(Breakdown=table, RawChance=raw, EffectiveChance=hit if assisted is None else assisted,
                bEffectsConfirmed=True, Part=part, Low=low, High=high, AllowsShield=allowance,
                Health=hp, Shield=0, Armor=armor, MissDamage=0, GrazeMultiplier=multiplier,
                KillChance=99, ExpectedLoss=99)


def aim_counts(table, assisted):
    """Count first matching thresholds for all 100 rolls, including converted misses."""
    counts = Counter()
    for roll in range(100):
        threshold = 0
        for index in range(3):
            threshold += table.ResultTable[index]
            if roll < threshold:
                counts[index] += 1
                break
        else:
            counts[0 if roll < assisted else 3] += 1
    return counts


def reference(case):
    """Enumerate spread and all +1 rolls separately, then count HP outcomes with integer weights."""
    part, hp = case["Part"], case["Health"]
    chances = aim_counts(case["Breakdown"], case["EffectiveChance"])
    base = Counter(part.Damage + offset + int(bonus < part.PlusOne)
                   for offset in range(-part.Spread, part.Spread + 1) for bonus in range(100))
    losses = Counter()
    for damage, weight in base.items():
        values = (damage, damage + part.Crit, int(damage * case["GrazeMultiplier"]), 0)
        for key, raw in enumerate(values):
            mitigation = min(max(0, raw - 1), max(0, case["Armor"] - part.Pierce))
            losses[min(hp, raw - mitigation)] += chances[key] * weight
    total = sum(losses.values())
    return losses[hp] / total, sum(n * amount for amount, n in losses.items()) / total


class SingleShotTests(unittest.TestCase):
    """Use one compiled set of actual UC methods, including spread and armor helpers."""

    @classmethod
    def setUpClass(cls):
        """Share the existing UC translation and native slot ordering across all cases."""
        regen.FollowUpTests.setUpClass()
        cls.reader = regen.FollowUpTests.reader

    def test_table_shape(self):
        """Reject special slots and metadata before accepting a mixed ordinary shot."""
        table = shot()["Breakdown"]
        self.assertTrue(self.reader.HasSingleShotTable(table))
        # OrdinaryHitChance already exercises every special slot and flag.
        self.assertEqual(-1, self.reader.OrdinaryHitChance(table, 98))
        with patch.object(table, "bIsMultiShot", True):
            self.assertFalse(self.reader.HasSingleShotTable(table))
            self.assertFalse(self.reader.ReadSingleShotShares(table, 98, 98, NS()))
        table.ResultTable[4] = 1
        self.assertFalse(self.reader.HasSingleShotTable(table))

    def test_signed_shares(self):
        """Check crit saturation, graze priority, raw overcap and assistance on the same roll."""
        for raw, crit, graze, assisted in ((25, 30, 8, 25), (50, 49, 1, 65), (35, 40, 35, 35),
                                           (70, 10, 12, 95), (103, 120, 0, 100), (0, 9, 0, 0)):
            case = shot(raw, crit, graze, assisted)
            tally = NS()
            self.assertTrue(self.reader.ReadSingleShotShares(case["Breakdown"], raw, assisted, tally))
            expected = aim_counts(case["Breakdown"], assisted)
            self.assertEqual((expected[0], expected[1], expected[2]),
                             (tally.NormalShare, tally.CritShare, tally.GrazeShare))

    def test_damage_contract(self):
        """Require one known component and unmodified pre-armor endpoints, even at 100% +1."""
        case = shot(plus=100)
        valid = self.reader.ValidSingleShotDamage
        args = [case[k] for k in ("Part", "Low", "High", "AllowsShield")]
        self.assertTrue(valid(*args))
        for obj, field, value in ((0, "Rupture", 1), (0, "Shred", 1), (0, "Crit", -1),
                                  (0, "Spread", 4), (0, "PlusOne", -1), (0, "Pierce", -1),
                                  (0, "Crit", 16777211), (0, "Damage", 2**31 - 1),
                                  (0, "BonusDamageInfo", UCArray([1])), (1, "Damage", 4),
                                  (1, "Rupture", 1), (2, "Rupture", 1), (2, "Damage", 5),
                                  (1, "BonusDamageInfo", UCArray([1]))):
            with self.subTest(field=field, value=value), patch.object(args[obj], field, value):
                self.assertFalse(valid(*args))

    def test_add_damage(self):
        """Zero damage stays zero under armor, a real hit keeps one and overkill is capped."""
        tally = NS(Armor=3, Pierce=1, Shield=0, Health=3, LethalWeight=0, LossWeight=0, ShieldWeight=0,
                   DamageThreshold=4, ThresholdWeight=0, HealBudget=2, HealWeight=0)
        for damage, weight in ((0, 13), (1, 5), (9, 2), (7, 0)):
            self.reader.AddSingleShotDamage(damage, weight, tally)
        self.assertEqual((2, 11), (tally.LethalWeight, tally.LossWeight))
        self.assertEqual(2, tally.ThresholdWeight)
        self.assertEqual(5, tally.HealWeight)

    def test_add_roll(self):
        """Armor follows both the critical bonus and integer graze truncation."""
        tally = NS(Armor=1, Pierce=0, Health=5, NormalShare=30, CritShare=10, GrazeShare=25,
                   Shield=0, LethalWeight=0, LossWeight=0, ShieldWeight=0, DamageThreshold=0, HealBudget=0)
        self.reader.AddSingleShotRoll(5, 7, 2, 0.5, tally)
        self.assertEqual((70, 7 * (30 * 4 + 10 * 5 + 25)), (tally.LethalWeight, tally.LossWeight))

    def test_gas_station_and_zero(self):
        """Use synthetic splits for D12 and D14. Neither shot reconstructs the missing game table."""
        for case, kill, loss in ((shot(), 0.66, 377 / 150),
                                 (shot(28, 0, 9, damage=5, hp=2), 0.28, 0.56),
                                 (shot(0, 0, 0), 0, 0),
                                 (shot(50, 0, 50, damage=1, spread=0), 0, 0),
                                 (shot(100, 100, 0, damage=3, spread=0, hp=5), 1, 5)):
            known, actual_kill, actual_loss = self.reader.EstimateSingleShot(**case)
            self.assertTrue(known)
            self.assertAlmostEqual(kill, actual_kill)
            self.assertAlmostEqual(loss, actual_loss)

    def test_unavailable_clears_outputs(self):
        """Reject uncertain shots and inconsistent preview fields before building a distribution."""
        estimate = self.reader.EstimateSingleShot
        forbidden = Mock(side_effect=AssertionError("Unconfirmed distribution"))
        with patch.dict(self.reader.AddShotHits.__globals__, BuildHitOutcomes=forbidden):
            for field, value in (("bEffectsConfirmed", False), ("MissDamage", 1), ("MissDamage", -1),
                                 ("Shield", -1), ("Shield", 1), ("Armor", -1), ("Armor", 0.5),
                                 ("Health", 0), ("Health", float("nan")), ("GrazeMultiplier", 0),
                                 ("Health", 2**25), ("Armor", 2**25), ("GrazeMultiplier", -1),
                                 ("GrazeMultiplier", 1.5), ("AllowsShield", 0), ("RawChance", -1),
                                 ("RawChance", 97), ("EffectiveChance", -1), ("EffectiveChance", 97),
                                 ("EffectiveChance", 101)):
                case = shot()
                case[field] = value
                with self.subTest(field=field, value=value):
                    self.assertEqual((False, 0, 0), estimate(**case))
            for case in (shot(100, 0, 1), shot(40, -1, 1), shot(40, 1, -1), shot(10, 0, 11)):
                self.assertEqual((False, 0, 0), estimate(**case))
            for index in range(4):
                case = shot()
                case["Breakdown"].ResultTable[index] += 1
                self.assertEqual((False, 0, 0), estimate(**case))

    def test_end_to_end_distribution(self):
        """Cross the public entry, native bounds, hit shares, +1, armor and HP cap against enumeration."""
        tables = ((98, 0, 32, 98), (28, 0, 9, 28), (25, 30, 8, 25), (60, 10, 10, 75),
                  (100, 15, 0, 100), (103, 120, 0, 100))
        for table, spread, plus, hp, defenses in product(tables, range(4), (0, 25, 75, 100),
                                                          (1, 3, 5, 8), ((0, 0), (3, 1), (2, 4))):
            armor, pierce = defenses
            case = shot(*table, spread=spread, plus=plus, hp=hp, armor=armor, pierce=pierce)
            kill, loss = reference(case)
            with self.subTest(table=table, spread=spread, plus=plus, hp=hp, defenses=defenses):
                known, actual_kill, actual_loss = self.reader.EstimateSingleShot(**case)
                self.assertTrue(known)
                self.assertAlmostEqual(kill, actual_kill)
                self.assertAlmostEqual(loss, actual_loss)


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class SingleShotContracts(unittest.TestCase):
    """Verify the ordering used by the independent oracle against the private WOTC source."""

    def assert_ordered(self, body, *steps):
        """Check each operation after its predecessor, even when a token repeats."""
        pos = 0
        for step in steps:
            found = body.find(step, pos)
            self.assertGreaterEqual(found, pos, step)
            pos = found + len(step)

    def test_signed_thresholds(self):
        """Check the deductions from success and the first matching cumulative threshold."""
        sdk = regen.NativeContracts().sdk
        finalize = function_body(sdk("X2AbilityToHitCalc"), "FinalizeHitChance")
        roll = function_body(sdk("X2AbilityToHitCalc_StandardAim"), "InternalRollForAbilityHit")
        self.assert_ordered(finalize, "ResultTable[eHit_Success] -= m_ShotBreakdown.ResultTable[eHit_Crit]",
                            "FinalGraze = Round(GrazeScale)", "ResultTable[eHit_Success] -= FinalGraze",
                            "ResultTable[eHit_Miss] = 100 - m_ShotBreakdown.FinalHitChance")
        self.assert_ordered(roll, "i < eHit_Miss", "Current += m_ShotBreakdown.ResultTable[i]",
                            "if (RandRoll < Current)", "Result = EAbilityHitResult(i)", "break;",
                            "RandRoll < ModifiedHitChance")

    def test_damage_order(self):
        """Keep the integer graze operation between raw damage and armor."""
        source = regen.NativeContracts().sdk("X2Effect_ApplyWeaponDamage")
        body = function_body(source, "CalculateDamageAmount")
        self.assertIn("return `SYNC_RAND(100) < Chance", function_body(source, "PlusOneDamage"))
        self.assert_ordered(body, "WeaponDamage -= `SYNC_RAND(DamageSpread * 2 + 1)",
                            "PlusOneDamage(BaseDamageValue.PlusOne)", "WeaponDamage += CritDamage",
                            "WeaponDamage *= GRAZE_DMG_MULT", "ArmorMitigation -= ArmorPiercing",
                            "ArmorMitigation = WeaponDamage - 1")
        core = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "Core/Classes/Object.uc"
        self.assertIn("int *= ( out int A, float B )", " ".join(core.read_text(encoding="cp1252").split()))

    @unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT"), "requires private WOTC configuration")
    def test_graze_and_cannon(self):
        """Trace the D14 fixture's base component and graze multiplier without assuming a harmless miss."""
        from test_unit_config import CONFIG
        root = Path(os.environ["APX_GAME_CONFIG_ROOT"])
        core = CONFIG.IniDocument.read(root / "DefaultGameCore.ini")
        mult, = core.entries("XComGame.X2Effect_ApplyWeaponDamage", "GRAZE_DMG_MULT")
        cannon = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "TLE/Classes/X2Item_TLE_Weapons.uc"
        if not cannon.is_file():
            self.skipTest("TLE sources are optional private inputs")
        create = function_body(cannon.read_text(encoding="utf-8-sig"), "CreateTLE1Cannon")
        self.assertIn("class'X2Item_DefaultWeapons'.default.LMG_CONVENTIONAL_BASEDAMAGE", create)
        weapons = CONFIG.IniDocument.read(root / "DefaultGameData_WeaponData.ini")
        base, = weapons.entries("XComGame.X2Item_DefaultWeapons", "LMG_Conventional_BaseDamage")
        case = shot(28, 0, 9, damage=5, hp=2)
        self.assertEqual(mult["value"], case["GrazeMultiplier"])
        for key in ("Damage", "Spread", "PlusOne", "Crit", "Pierce", "Shred"):
            self.assertEqual(base["value"][key], getattr(case["Part"], key), key)
