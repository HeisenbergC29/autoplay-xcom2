"""#374 — the native Bind release score on a qualified damage-on-miss outcome."""
from copy import deepcopy
from itertools import product
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_bind_release_attack as attacks
import test_target_alternative_v95 as evidence
from test_live_unit_stats import UCArray
from test_ui_gating import CHECKS, CLASSES, function_body


def damage(amount, tag="Miss"):
    """Build a numeric damage declaration with no extra random component."""
    return NS(Damage=amount, Tag=tag, Spread=0, Pierce=0, Rupture=0, Shred=0,
              PlusOne=0, Crit=0, DamageType="")


class BindMissTests(unittest.TestCase):
    """Use a current ability, equipped item, loaded upgrade and active two-sided link."""

    def setUp(self):
        """Install the stock effect shape under arbitrary fixture template names."""
        f = self.fx = attacks.BindReleaseTests()
        f.setUp()
        f.miss.bApplyOnMiss = True
        f.miss.bIgnoreBaseDamage = f.miss.bAllowWeaponUpgrade = True
        f.miss.bAllowFreeKill = f.miss.bBypassShields = False
        f.miss.DamageTag = "Miss"
        f.miss.TargetConditions, f.miss.DamageTypes = UCArray(), UCArray()
        f.miss.EffectDamageValue = damage(0, "")
        f.hit.bApplyOnMiss = f.hit.bIgnoreBaseDamage = False
        f.hit.DamageTag = ""
        f.tpl.bAllowBonusWeaponEffects = f.tpl.bAllowAmmoEffects = True
        f.tpl.AbilityToHitCalc.bReactionFire = f.tpl.AbilityToHitCalc.bIndirectFire = False
        f.tpl.AbilityToHitCalc.bMultiTargetOnly = False
        f.enemy.IsImmuneToDamage = Mock(return_value=False)
        self.weapon = NS(ExtraDamage=UCArray(), BonusWeaponEffects=UCArray())
        self.upgrade = NS(DataName="RenamedPart", BonusDamage=damage(2),
                          GetBonusAmountFn=Mock(side_effect=AssertionError("upgrade callback")))
        self.names = UCArray([self.upgrade.DataName])
        self.item = NS(ObjectID=301, InventorySlot="primary", OwnerStateObject=attacks.ref(1), bRemoved=False,
                       GetMyTemplate=lambda: self.weapon, HasLoadedAmmo=lambda: False,
                       GetMyWeaponUpgradeTemplateNames=lambda: UCArray(self.names))
        f.objects[301] = self.item
        f.attacker.InventoryItems = UCArray([attacks.ref(301)])
        f.attacker.stats["eStat_ArmorPiercing"] = 0
        f.ability.SourceAmmo = attacks.ref(0)
        f.ability.SourceWeapon = attacks.ref(301)
        f.ability.GetSourceWeapon = lambda: self.item
        f.ability.bRemoved = False
        self.manager = NS(FindItemTemplate=Mock(side_effect=lambda key:
            self.upgrade if key == "RenamedPart" else None))
        f.item_manager = self.manager

    def test_miss_counts_once_without_graze(self):
        """60% full hits plus 30% misses qualify, 10% grazes do not."""
        self.assertAlmostEqual(36, self.fx.bonus())
        self.upgrade.GetBonusAmountFn.assert_not_called()

    def test_native_buckets_and_invalid_table(self):
        """Crit is already inside the hit chance and graze is not a miss."""
        share = self.fx.env["MissShare"]
        _, roll = self.fx.shot_preview(self.fx.targets[0])
        roll.ResultTable.update(success=40, crit=20)
        self.assertEqual(30, share(roll, 70))
        roll.ResultTable.update(success=-5, crit=65)
        self.assertEqual(30, share(roll, 70))
        for key, value in (("miss", 40), ("graze", 0), ("crit", -1), ("success", -66)):
            with self.subTest(key=key):
                bad = deepcopy(roll)
                bad.ResultTable[key] = value
                self.assertEqual(0, share(bad, 70))
        for chance in (-1, 69, 100, 110):
            self.assertEqual(0, share(roll, chance))

    def test_threshold_uses_minimum_and_independent_miss_pierce(self):
        """The stock can qualify on a miss alone. Ignore chance-only and critical damage."""
        f = self.fx
        f.sustain.FragileAmount = 2
        value = self.upgrade.BonusDamage
        value.Damage, value.Spread, value.PlusOne, value.Crit = 3, 1, 100, 5
        self.assertEqual(0, f.bonus())
        value.Pierce = 1
        self.assertEqual(12, f.bonus())
        value.Pierce = 0
        f.attacker.stats["eStat_ArmorPiercing"] = 1
        self.assertEqual(12, f.bonus())
        f.attacker.stats["eStat_ArmorPiercing"] = 0
        f.hit.bIgnoreArmor = True
        self.assertEqual(24, f.bonus())
        f.miss.bIgnoreArmor = True
        self.assertEqual(36, f.bonus())
        f.sustain.FragileAmount = 3
        self.assertEqual(0, f.bonus())

    def test_native_damage_floor_and_shields(self):
        """Native mitigation leaves one point from positive damage before shield absorption."""
        f = self.fx
        floor = f.env["PostShieldDamage"]
        for args, result in (((1, 4, 0, 0), 1), ((1, 4, 0, 1), 0), ((3, 1, 0, 1), 1),
                             ((3, 1, 1, 1), 2), ((3, 1, 3, 3), 0), ((0, 3, 0, 0), 0),
                             ((2, -1, 0, 0), 0), ((2, 0, -1, 0), 0), ((2, 0, 0, -1), 0)):
            self.assertEqual(result, floor(*args), args)
        f.enemy.stats["eStat_ShieldHP"] = 1
        self.assertEqual(0, f.bonus())
        self.upgrade.BonusDamage.Damage = 3
        self.assertEqual(12, f.bonus())
        f.enemy.stats["eStat_ShieldHP"] = 3
        self.assertEqual(0, f.bonus())
        f.miss.bBypassShields = True
        self.assertEqual(12, f.bonus())

    def test_all_small_damage_combinations(self):
        """Compare 1512 cases with the SDK's two-step mitigation and shield spill calculation."""
        estimate = self.fx.env["PostShieldDamage"]
        for raw, armor, pierce, shield in product(range(1, 7), range(6), range(6), range(7)):
            blocked = max(0, armor - pierce)
            if blocked >= raw:
                blocked = raw - 1
            post_armor = raw - blocked
            after_shield = post_armor + blocked - shield
            expected = after_shield - blocked if after_shield > blocked else 0
            self.assertEqual(expected, estimate(raw, armor, pierce, shield), (raw, armor, pierce, shield))

    def test_tle_style_second_upgrade_and_renamed_shot(self):
        """An unrelated installed attachment does not invalidate the only matched tag."""
        f = self.fx
        f.tpl.AbilityTargetEffects.insert(0, attacks.effect_template("X2Effect_HoloTarget", bApplyOnMiss=True))
        f.tpl.AbilityTargetEffects[1].bApplyOnMiss = True
        extra = NS(DataName="Magazine", BonusDamage=damage(0, ""))
        self.names.append(extra.DataName)
        self.manager.FindItemTemplate.side_effect = {"Magazine": extra, "RenamedPart": self.upgrade}.get
        for amount in (1, 2, 3):
            self.upgrade.BonusDamage.Damage = amount
            self.assertAlmostEqual(36, f.bonus())
        self.names.reverse()
        self.assertAlmostEqual(36, f.bonus())
        self.names.remove("RenamedPart")
        self.assertEqual(24, f.bonus())

    def test_full_hit_and_miss_never_pay_twice(self):
        """Validate one utility cap even if both branches meet the threshold."""
        f = self.fx
        for hit, graze in ((100, 0), (90, 0), (70, 10), (40, 40), (1, 0)):
            f.preview[10] = (2, 2, 0, hit, graze)
            self.assertAlmostEqual(40 * (100 - graze) / 100, f.bonus())
        self.assertEqual(40, f.env["BindReleaseBonus"](1, 8, 0, 0, 0, 100, 100))
        self.assertEqual(0, f.env["BindReleaseBonus"](0, 8, 0, 0, 0, 100, 100))

    def test_miss_effect_needs_exact_contract(self):
        """Reject hit-only, mixed, conditional or ambiguous damage without calling delegates."""
        f = self.fx
        find = f.env["MissEffect"]
        self.assertIs(f.miss, find(f.tpl))
        callback = Mock(side_effect=AssertionError("effect callback"))
        for key, invalid in (("Class", "ModEffect"), ("bApplyOnHit", True), ("bApplyOnMiss", False),
                             ("bAppliesDamage", False), ("DamageTag", ""), ("bAllowWeaponUpgrade", False),
                             ("bIgnoreBaseDamage", False), ("bAllowFreeKill", True), ("ApplyChanceFn", callback),
                             ("ApplyChance", 50), ("MinStatContestResult", 1), ("MaxStatContestResult", 2),
                             ("TargetConditions", UCArray([object()])), ("IsExplosiveDamage", lambda: True),
                             ("EffectDamageValue", damage(3))):
            with self.subTest(key=key):
                old = getattr(f.miss, key)
                setattr(f.miss, key, invalid)
                self.assertIsNone(find(f.tpl))
                setattr(f.miss, key, old)
        callback.assert_not_called()
        f.tpl.AbilityTargetEffects.append(deepcopy(f.miss))
        self.assertEqual(24, f.bonus())
        f.tpl.AbilityTargetEffects.pop()
        f.tpl.AbilityToHitCalc.bMeleeAttack = True
        self.assertEqual(24, f.bonus())

    def test_installed_tags_and_unknown_contributors(self):
        """Only one installed matching declaration can supply the estimate."""
        f = self.fx
        read = f.env["InstalledDamage"]
        self.assertIs(self.upgrade, read(self.item, "Miss"))
        self.assertIsNone(read(self.item, "DifferentTag"))
        f.miss.DamageTag = self.upgrade.BonusDamage.Tag = "SameModTag"
        self.assertEqual(36, f.bonus())
        for entries in ([], [""], ["Unresolved"], ["RenamedPart", "Unresolved"],
                        ["RenamedPart", "RenamedPart"], ["RenamedPart"] * 33):
            self.names[:] = entries
            self.assertEqual(24, f.bonus(), entries)
        self.names[:] = ["RenamedPart"]
        self.upgrade.DataName = "WrongInstance"
        self.assertEqual(24, f.bonus())
        self.upgrade.DataName = "RenamedPart"
        for key, invalid in (("Damage", 0), ("Spread", 2), ("Spread", -1), ("Pierce", -1),
                             ("Rupture", 1), ("Tag", "AnotherTag")):
            with self.subTest(key=key):
                old = getattr(self.upgrade.BonusDamage, key)
                setattr(self.upgrade.BonusDamage, key, invalid)
                self.assertEqual(24, f.bonus())
                setattr(self.upgrade.BonusDamage, key, old)
        f.item_manager = None
        self.assertEqual(24, f.bonus())

    def test_source_weapon_identity_and_slot(self):
        """Swapped weapons, ammo-sourced abilities and backpack copies cannot lend a stock."""
        f = self.fx
        resolve = f.env["EquippedItem"]
        args = f.history, f.attacker, f.ability, f.miss
        self.assertIs(self.item, resolve(*args))
        for obj, key, value in ((f.ability, "SourceAmmo", attacks.ref(401)),
                                (f.ability, "SourceWeapon", attacks.ref(302)),
                                (f.ability, "GetSourceWeapon", lambda: None),
                                (self.item, "OwnerStateObject", attacks.ref(2)),
                                (self.item, "InventorySlot", "backpack"), (self.item, "InventorySlot", "unknown"),
                                (self.item, "bRemoved", True), (f.attacker, "InventoryItems", UCArray()),
                                (self.weapon, "ExtraDamage", UCArray([damage(3)]))):
            with self.subTest(key=key):
                old = getattr(obj, key)
                setattr(obj, key, value)
                self.assertIsNone(resolve(*args))
                setattr(obj, key, old)
        f.objects[301] = NS(ObjectID=301, StateRevision=2)
        self.assertEqual(24, f.bonus())
        f.objects[301] = self.item
        f.objects[120] = NS()
        self.assertEqual(24, f.bonus())

    def test_secondary_effects_cannot_replace_the_event(self):
        """Reject another effect on a miss. Ordinary hit-only ammo remains supported."""
        f = self.fx
        extras = f.env["HitOnlyExtras"]
        self.assertTrue(extras(UCArray([f.hit])))
        for effects in ([f.miss], [None], [f.hit] * 33):
            self.assertFalse(extras(UCArray(effects)))
        self.item.HasLoadedAmmo = lambda: True
        self.item.GetLoadedAmmoTemplate = lambda _: NS(TargetEffects=UCArray([f.hit]))
        self.assertEqual(36, f.bonus())
        self.item.GetLoadedAmmoTemplate = lambda _: NS(TargetEffects=UCArray([f.miss]))
        self.assertEqual(24, f.bonus())
        self.item.HasLoadedAmmo = lambda: False
        self.weapon.BonusWeaponEffects.append(f.miss)
        self.assertEqual(24, f.bonus())

    def test_immunity_and_redirect(self):
        """Respect both effect resistance and upgrade damage immunity before counting a miss."""
        f = self.fx
        check = f.env["CanAffectSource"]
        args = f.enemy, f.miss, self.upgrade
        self.assertTrue(check(*args))
        f.enemy.IsImmuneToDamage.side_effect = lambda tag: tag == "Immune"
        f.miss.DamageTypes.append("Immune")
        self.assertFalse(check(*args))
        f.miss.DamageTypes.clear()
        self.upgrade.BonusDamage.DamageType = "Immune"
        self.assertEqual(24, f.bonus())
        self.upgrade.BonusDamage.DamageType = "Ordinary"
        f.redirectors.append("Redirect")
        f.enemy.GetUnitAffectedByEffectState = lambda _: object()
        self.assertEqual(24, f.bonus())
        f.enemy.GetUnitAffectedByEffectState = lambda _: None
        self.assertEqual(36, f.bonus())

    def test_active_link_and_epoch_are_required(self):
        """Never retain the miss contribution if history advances or the victim has been freed."""
        f = self.fx
        args = (f.attacker, f.enemy, f.ability, f.shot_preview(f.targets[0])[1], 70, 1, 1, 0)
        read = f.env["QualifiedShare"]
        self.assertEqual(30, read(*args))
        f.history.GetGameStateFromHistory = Mock(side_effect=[f.frame, object()])
        self.assertEqual(0, read(*args))
        f.history.GetGameStateFromHistory = lambda _: f.frame
        f.history.GetCurrentHistoryIndex = Mock(side_effect=[42, 43])
        self.assertEqual(0, read(*args))
        f.history.GetCurrentHistoryIndex = lambda: 43
        f.victim.AffectedByEffects.clear()
        self.manager.FindItemTemplate.reset_mock()
        self.assertEqual(0, f.bonus())
        self.manager.FindItemTemplate.assert_not_called()

    def chosen(self):
        """Run production ChooseAction, comparison, pre-dispatch capture and public parser."""
        review = evidence.TargetEvidence()
        review.install(self.fx)
        review.choose()
        return review.event()

    def test_e2e_stock_changes_target_and_records_only_its_share(self):
        """The installed effect changes a close ranking and disappears with the link."""
        f = self.fx
        f.preview[11] = (7, 7, 0, 70, 10)
        self.names.clear()
        initial = self.chosen()
        self.assertEqual((11, 10), (initial["target"], initial["alt_target"]))
        self.assertNotIn("alt_bind_miss_pct", initial)
        self.names.append("RenamedPart")
        for _ in range(2):
            row = self.chosen()
            self.assertEqual((10, 11, 30), (row["target"], row["alt_target"], row["bind_miss_pct"]))
            self.assertAlmostEqual(initial["alt_score"] + 12, row["target_score"])
            self.assertAlmostEqual(initial["target_score"], row["alt_score"])
            self.assertNotIn("alt_bind_miss_pct", row)
            f.targets.reverse()
        f.enemy.AppliedEffects.clear()
        released = self.chosen()
        self.assertEqual(11, released["target"])
        self.assertNotIn("alt_bind_miss_pct", released)

    def test_e2e_urgent_elimination_still_wins(self):
        """A high-value elimination outranks the capped release bonus. Its runner-up is explained."""
        f = self.fx
        f.preview[11] = (12, 12, 0, 70, 10)
        row = self.chosen()
        self.assertEqual((11, 10, 30), (row["target"], row["alt_target"], row["alt_bind_miss_pct"]))
        self.assertNotIn("bind_miss_pct", row)
        self.assertGreater(row["target_score"], row["alt_score"])
        f.visible.pop(0)
        row = self.chosen()
        self.assertEqual("none", row["alt_status"])
        self.assertNotIn("alt_bind_miss_pct", row)

    def test_e2e_no_legality_or_kill_inflation(self):
        """No opt-in, no contact, or an existing native veto cannot be bypassed by an upgrade."""
        f = self.fx
        score = f.env["ScoreAttackWithEvidence"]
        args = f.ability, f.targets[0], f.enemy
        base, kill, miss = score(*args, False)
        bonus, enriched_kill, share = score(*args, True)
        self.assertEqual((kill, 0, 30), (enriched_kill, miss, share))
        self.assertAlmostEqual(36, bonus - base)
        f.targets.pop()
        row = self.chosen()
        self.assertEqual(("single_target", 30), (row["alt_reason"], row["bind_miss_pct"]))
        f.defaults.MinimumHitChance = 71
        self.assertFalse(f.choose()[0])
        f.defaults.MinimumHitChance = 1
        f.actions[0].AvailableCode = "AA_CannotAfford_ActionPoints"
        self.assertFalse(f.choose()[0])


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "Private WOTC SDK needed")
class BindMissSDK(unittest.TestCase):
    """Stop relying on the estimate if stock event or calculation contracts change."""

    @classmethod
    def setUpClass(cls):
        """Locate the original WOTC classes without copying any private file."""
        cls.sdk = CHECKS.find_sdk_root(Path(os.environ["APX_SDK_SOURCE_ROOT"])) / "XComGame/Classes"

    def body(self, source, method):
        """Normalize formatting of a stock function or event for ordering checks."""
        code = (self.sdk / (source + ".uc")).read_text(encoding="utf-8-sig")
        return "".join(function_body(code, method).split())

    @unittest.skipUnless(os.getenv("APX_GAME_DLC_ROOT") and os.getenv("APX_GAME_CONFIG_ROOT"),
                         "Private TLE and game configuration needed")
    def test_blast_grenadier_upgrade_chain(self):
        """Check the supplied seven loadouts, acquisition guards and default numeric progression."""
        config = Path(os.environ["APX_GAME_CONFIG_ROOT"])
        tle = Path(os.environ["APX_GAME_DLC_ROOT"]) / "TLE" / "Config"
        files = [config/"DefaultGameCore.ini", config/"DefaultGameData_SoldierSkills.ini",
                 tle/"XComGameData_WeaponData.ini", tle/"XComTQL.ini",
                 self.sdk.parents[1]/"TLE"/"Classes"/"X2Item_TLE_Weapons.uc"]
        if not all(path.is_file() for path in files):
            self.skipTest("TLE acquisition and squad declarations are optional private inputs")
        core, skills, upgrades, squads, weapons = [path.read_text(encoding="utf-8-sig") for path in files]
        self.assertRegex(skills, r"(?m)^BIND_FRAGILE_AMOUNT\s*=\s*1\b")
        for mission, tier in enumerate(("CV", "CV", "MG", "MG", "BM", "BM", "BM"), start=1):
            start = squads.index(f'SoldierID="BlastFromThePast_Grenadier_Mission{mission}"')
            soldier = squads[start:].split("+Soldiers=", 1)[0]
            self.assertIn(f'PrimaryWeaponTemplate="TLE_Cannon_{tier}"', soldier)
        for level, tier in enumerate(("Bsc", "Adv", "Sup"), start=1):
            acquire = function_body(weapons, f"OnTLE{level}CannonAcquired")
            self.assertIn("GetMyWeaponUpgradeTemplateNames().Length == 0", acquire)
            self.assertIn(f"default.TLE{level}CannonUpgrades", acquire)
            self.assertIn(f'+TLE{level}CannonUpgrades="MissDamageUpgrade_{tier}"', upgrades)
            entry = re.search(rf"(?m)^MISS_DAMAGE_{tier.upper()}\s*=\s*\(([^)]+)\)", core)
            self.assertIsNotNone(entry)
            self.assertIn(f"Damage={level}", entry[1])
            self.assertIn('Tag="Miss"', entry[1])
        self.assertIn("ApplyWeaponUpgradeTemplate(", function_body(weapons, "ApplyWeaponUpgrades"))

    def test_post_shield_listener_contract(self):
        """The submitted source event reads post-shield damage and uses an inclusive threshold."""
        sustain = self.body("X2Effect_Sustained", "RegisterForEvents")
        self.assertIn("'UnitTakeEffectDamage',EffectGameState.OnSourceUnitTookEffectDamage,"
                      "ELD_OnStateSubmitted,,SourceUnitState", sustain)
        listener = self.body("XComGameState_Effect", "OnSourceUnitTookEffectDamage")
        self.assertIn("GetUnitValue('LastEffectDamage',LastEffectDamage)", listener)
        self.assertLess(listener.index("DamageTakenThisFullTurn+=LastEffectDamage.fValue"),
                        listener.index("DamageTakenThisFullTurn>=SustainedEffectTemplate.FragileAmount"))
        take = self.body("XComGameState_Unit", "TakeDamage")
        self.assertLess(take.index("DmgResult.DamageAmount=PostShield_DamageAmount"),
                        take.index("SetUnitFloatValue('LastEffectDamage',DmgResult.DamageAmount"))
        self.assertLess(take.index("SetUnitFloatValue('LastEffectDamage',DmgResult.DamageAmount"),
                        take.index("TriggerEvent('UnitTakeEffectDamage'"))
        self.assertIn("DamageAmountBeforeArmorMinusShield=DamageAmountBeforeArmor-ShieldHP", take)

    def test_native_miss_effect_and_item_path(self):
        """The miss effect uses the selected item and loaded numeric tag, outside the hit preview."""
        hit = self.body("X2AbilityToHitCalc", "FinalizeHitChance")
        self.assertIn("ResultTable[eHit_Miss]=100-m_ShotBreakdown.FinalHitChance", hit)
        apply = self.body("X2Ability", "ApplyEffectsToTarget")
        self.assertIn("Effects[EffectIndex].bApplyOnMiss&&bMiss", apply)
        self.assertIn("kSourceAbility.GetSourceWeapon().GetReference()", apply)
        self.assertIn("AddTargetEffect(default.WeaponUpgradeMissDamage)",
                      self.body("X2Ability_WeaponCommon", "Add_StandardShot"))
        source = "X2Effect_ApplyWeaponDamage"
        self.assertIn("if(!bApplyOnHit)return;", self.body(source, "GetDamagePreview"))
        calc = self.body(source, "CalculateDamageAmount")
        for formula in ("kAbility.SourceAmmo.ObjectID>0", "kSourceItem.GetMyWeaponUpgradeTemplates()",
                        "WeaponUpgradeTemplate.BonusDamage.Tag==DamageTag",
                        "ArmorMitigation=WeaponDamage-1", "TotalDamage=WeaponDamage-ArmorMitigation"):
            self.assertIn(formula, calc)
        self.assertIn("TakeEffectDamage(self,iDamage,iMitigated", self.body(source, "OnEffectAdded"))
        self.assertIn("TakeDamage(NewGameState,DamageAmount,MitigationAmount",
                      self.body("XComGameState_Unit", "TakeEffectDamage"))


class BindMissBoundary(unittest.TestCase):
    """Keep the new reader observational and inside the existing native attack path."""

    def test_only_uses_installed_names_and_no_rolls(self):
        """Do not populate the item's template cache, activate a shot or sample RNG."""
        source = CHECKS.without_comments((CLASSES / "APX_BindMiss.uc").read_text())
        self.assertIn("GetMyWeaponUpgradeTemplateNames()", source)
        for token in ("GetMyWeaponUpgradeTemplates(", "GetBonusAmountFn(", "SYNC_RAND",
                      "GetDamagePreview(", "CalculateDamageAmount(", "ActivateAbility(",
                      "ModifyStateObject(", "SubmitGameState(", "GetUnitValue("):
            self.assertNotIn(token, source)
        score = function_body(attacks.COMBAT.read_text(), "ScoreBindReleaseAttack")
        self.assertLess(score.index("ReadBindReleaseThreshold("), score.index(".QualifiedShare("))
        self.assertLess(score.index(".QualifiedShare("), score.index("if (DamageEffect.bIgnoreArmor)"))
