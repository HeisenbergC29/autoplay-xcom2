"""#508. Exercise the live StandardShot branch through target selection and the frozen receipt.

The existing doubles supply native action caches and WOTC state. The aim, eligibility,
ranking, comparison and recorder functions executed here come from the mod's UC.
"""
import os
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_bind_miss_v96 as miss
import test_bind_release_attack as attacks
import test_equipment_identity_v125 as equipment
import test_regeneration_choice_v106 as regen
import test_shot_offers as offers
import test_target_alternative_v95 as evidence
from test_live_unit_stats import UCArray
from test_mission_log import LOG, record
from test_single_shot_outcomes import shot
from test_ui_gating import function_body


class StandardShotTests(unittest.TestCase):
    """Reuse the direct-shot and comparison fixtures without collecting their test methods twice."""

    @classmethod
    def setUpClass(cls):
        """Compile the real shot readers once for this group of independent decisions."""
        offers.ShotOffersTests.setUpClass()

    def setUp(self):
        """Provide two current legal targets for one equipped conventional rifle."""
        fixture = self.scene = offers.ShotOffersTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.live, self.reader, self.store = fixture.offers, fixture.reader, fixture.world.store
        self.s = fixture.s
        self.unit, self.enemy, self.other = fixture.a, fixture.x, fixture.y
        self.unit.ControllingPlayer = attacks.ref(9)
        self.unit.GetMyTemplateName = lambda: "Soldier"
        self.enemy.AppliedEffects, self.other.AppliedEffects = UCArray(), UCArray()
        self.ability = self.s.first
        self.item = self.ability.GetSourceWeapon()
        self.cache = self.s.caches[self.unit.ObjectID]
        self.action = self.cache.AvailableActions[0]
        self.link = self.action.AvailableTargets[0]
        self.ability.tables[21] = shot()["Breakdown"]
        self.ability.tables[22] = regen.shot_table(80)
        fixture.world.level = self.s.level
        self.live.ResolveInstalled.__globals__["ItemTemplateManager"] = lambda: fixture.world.manager
        self.store.BeginStandard = self.live.BeginStandard
        self.store.PriceStandard = self.live.PriceStandard
        self.store.StandardBindMiss = self.live.StandardBindMiss
        self.store.StandardBindValue = self.live.StandardBindValue
        self.fx = attacks.BindReleaseTests()
        self.fx.setUp()
        self.fx.attacker = self.unit
        self.fx.visible = UCArray(fixture.visible)
        self.fx.history.__dict__.update(vars(self.s.history))
        self.fx.index = 7
        self.fx.defaults.AttackAbilities.append("StandardShot")
        self.fx.env.update(NewDirectShots=lambda: self.store, ReadCache=lambda _: self.cache)
        # Preserve the optional active effect output alongside the numeric threshold.
        self.fx.env.update(eGameRule_PlayerTurnBegin="begin")
        body = function_body(self.fx.source, "ReadBindReleaseThreshold")
        body = "ActiveBind=none;" + body.replace("return 0;", "return (0, none);").replace(
            "return Threshold;", "return (Threshold, ActiveBind);")
        self.fx.bind("ReadActiveBind", "Attacker,Enemy", body)
        body = function_body(self.fx.source, "ReadBindingSource").replace(
            "if (ReadBindReleaseThreshold(Attacker, Enemy, Link) <= 0",
            "Threshold, Link = ReadActiveBind(Attacker, Enemy); if (Threshold <= 0")
        self.live.APX_CombatPlanner.ReadBindingSource = self.fx.bind(
            "ReadBindingSource", "Attacker,Enemy,Child", body)
        for name in ("ScoreAttackWithGate", "ScoreBindReleaseAttack", "MissShare"):
            self.fx.env[name].__globals__.update(
                {"eHit_" + key: i for i, key in enumerate(regen.HIT_RESULTS)})
        self.view = evidence.TargetEvidence()
        self.view.install(self.fx)
        self.fx.history.GetGameStateFromHistory.return_value = self.s.frame
        self.view.driver.IsCurrentAidDecision.__globals__["DetonationCaptureFrame"] = self.s.frame
        self.recorder = self.view.recorder
        vars(self.recorder).update(string=str, UCArray=UCArray, OwnerPlayerID=9, eTeam_XCom="XCom", XComGameState_Unit=lambda x: x,
                                   GetActionReason=lambda *_: "attack", GetKnownSourceBenefits=lambda *_: None,
                                   Join=lambda *parts: "".join(map(str, parts)))
        equipment.bind_recorder(vars(self.recorder))

    def begin(self, margin=-1):
        """Bind the same native ability and owner as the current action cache."""
        self.live.BeginStandard(self.unit, self.ability, self.cache, 7, margin)
        return self.store.StandardGate

    def price(self):
        """Execute the UC entry with the already available D12 preview."""
        return self.live.PriceStandard(self.unit, self.ability, self.enemy, self.link,
                                       self.ability.tables[21], 98, *offers.bounds(), 0)

    def add_passive(self, actor, kind, name, item=0):
        """Install one current self-applied passive with the default removal flag."""
        key = 1900 + len(self.s.objects)
        effect = attacks.effect_template("X2Effect_" + kind, name, EffectTickedFn=None, ApplyOnTick=UCArray(),
            TickTriggers=UCArray(), bRemoveWhenSourceDamaged=False, bEffectForcesBleedout=False,
            bCanTickEveryAction=False, bRemoveWhenSourceDies=True)
        active = attacks.effect_state(key, effect, source=actor.ObjectID, target=actor.ObjectID)
        active.ApplyEffectParameters.ItemStateObjectRef = attacks.ref(item)
        self.s.objects[key] = active
        actor.AffectedByEffects.append(attacks.ref(key))
        return active

    def test_distinct_weapon_and_alert(self):
        """D8/18. Keep the sword off a shotgun, reject on-weapon bonuses and modified ticks."""
        active = self.add_passive(self.unit, "BonusWeaponDamage", "Blademaster", 32)
        self.add_passive(self.unit, "Unkillable", "UnkillableEffect")
        self.add_passive(self.unit, "ToHitModifier", "BlademasterAim", 32)
        self.add_passive(self.unit, "LaserSight", "LaserSight", 31)
        self.add_passive(self.enemy, "Regeneration", "Regeneration")
        self.add_passive(self.enemy, "Persistent", "Regeneration")
        alert = self.add_passive(self.enemy, "RedAlert", "RedAlert")
        self.assertEqual("", self.begin())
        self.assertTrue(self.price())
        self.assertEqual(0.66, self.store.StandardKill)
        alert.GetX2Effect().EffectTickedFn = Mock()
        self.assertFalse(self.price())
        self.assertEqual("|shot_gate=target_trigger|shot_blocker=X2Effect_RedAlert/RedAlert", self.store.StandardFields)
        active.ApplyEffectParameters.ItemStateObjectRef = attacks.ref(31)
        self.assertEqual("source_class|shot_blocker=X2Effect_BonusWeaponDamage/Blademaster", self.begin())

    def test_zombie_alert_and_foreign_callback(self):
        """Allow the native alert with a passive sire link but reject a callback on either."""
        self.add_passive(self.enemy, "DamageImmunity", "ZombieInitialization")
        for color in ("YellowAlert", "RedAlert"):
            self.add_passive(self.enemy, color, color)
            self.add_passive(self.enemy, "PersistentStatChangeRestoreDefault", color)
        link = self.add_passive(self.enemy, "Persistent", "SireZombieLink")
        link.ApplyEffectParameters.SourceStateObjectRef = attacks.ref(77)
        link.GetX2Effect().bRemoveWhenSourceDies = False
        self.assertEqual("", self.begin())
        self.assertTrue(self.price())
        link.GetX2Effect().bRemoveWhenSourceDamaged = True
        self.assertFalse(self.price())
        self.assertEqual("|shot_gate=target_trigger|shot_blocker=X2Effect_Persistent/SireZombieLink", self.store.StandardFields)

    def test_scope_and_sight(self):
        """Accept only the exact companion perk and its tier, never a mixed upgrade."""
        check = self.fx.env["SightOnly"]
        for tier in ("Bsc","Adv","Sup"):
            upgrade = NS(DataName="CritUpgrade_"+tier, BonusAbilities=UCArray(["LaserSight_"+tier]))
            self.assertTrue(check(upgrade))
            upgrade.BonusAbilities.append("Second")
            self.assertFalse(check(upgrade))
            upgrade.BonusAbilities.pop(0)
            self.assertFalse(check(upgrade))
        self.add_passive(self.unit, "Squadsight", "Squadsight")
        self.add_passive(self.enemy, "MeleeDamageAdjust", "VulnerabilityMelee")
        self.assertEqual("", self.begin())
        self.assertTrue(self.price())

    def test_surviving_heal_budget(self):
        """D5 versus D17. Prior wounds absorb the tick, a lethal hit never receives healing."""
        active, tick = self.scene.install_regeneration(9)
        self.assertEqual("", self.begin())
        self.ability.tables[21] = shot(raw=98,graze=0)["Breakdown"]
        self.assertTrue(self.price())
        self.assertAlmostEqual(1.96, self.store.StandardRecovery)
        self.enemy.stats["eStat_HP"] = 7
        self.assertTrue(self.price())
        self.assertEqual(0, self.store.StandardRecovery)
        self.enemy.stats["eStat_HP"] = self.enemy.GetMaxStat.return_value = 3
        self.assertTrue(self.price())
        self.assertEqual(0, self.store.StandardRecovery)
        tick.assert_not_called()

    def test_retained_price_matches_native_score(self):
        """Use the current attack evaluator on both sides of preparation. Keep the focus exactly once."""
        body = function_body(self.fx.source, 'RetainedStandardPrice')
        body = body.replace("new class'APX_ShotOffers'", "NewDirectShots()").replace("Kill, MissRelease, none,", "none,")
        self.fx.env['Kill'] = 0.0
        self.fx.env['Focus'] = NS(Qualifies=lambda *_:True, LegalShotFocusBonus=lambda *args: 6)
        price = self.fx.bind('RetainedStandardPrice', 'Soldier,WeaponAction,Target,Enemy,Cache,FocusID,Prices=None', body)
        self.assertEqual("", self.begin())
        shot = self.fx.env['ScoreAttack'](self.ability, self.link, self.enemy, True, DirectShots=self.store)
        args = self.unit, self.ability, self.link, self.enemy, self.cache
        self.assertGreater(shot, 5)
        self.assertEqual(shot, price(*args, 0))
        self.assertEqual(shot + 6, price(*args, 21, self.store))
        self.fx.env['Focus'].Qualifies = lambda *_:False
        self.assertEqual(shot, price(*args, 21, self.store))
        self.cache.LastUpdateHistoryIndex -= 1
        self.assertEqual(0, price(*args, 21))

    def test_preparation_receipt_scope(self):
        """Forward this decision's focus and rescue context to the follow-up read on a support receipt."""
        self.ability.GetMyTemplateName = lambda: 'AidProtocol'
        reader = Mock(return_value=False)
        review = NS(ComboFocusID=21, ComboCivilianMargin=-1)
        env = self.recorder.ActionFields.__globals__
        with patch.dict(env, IsSupportedPreparation=lambda name: name == 'AidProtocol',
                        GetVisibleThreats=lambda *args: None, VisibleEnemies=UCArray(), GetRetainedAttack=reader):
            self.recorder.ActionFields(self.unit, 'action', self.action, -1, 25, review)
        self.assertEqual((None, 21, -1), reader.call_args.args[-3:])

    def test_stationary_offers(self):
        """A stationary rifle or pistol enters the same outcome model. Unsupported actions stay blocked."""
        for name in ('SniperStandardFire', 'PistolStandardShot', 'OtherShot'):
            with self.subTest(name=name):
                self.ability.GetMyTemplateName = lambda: name
                if name == 'PistolStandardShot':
                    # The stock pistol has one normal hit and knockback, no stock miss rider.
                    template = self.ability.GetMyTemplate()
                    hit, knockback = template.AbilityTargetEffects[2], template.AbilityTargetEffects[4]
                    hit.Class = 'X2Effect_ApplyWeaponDamage'
                    template.AbilityTargetEffects = UCArray([hit, knockback])
                if name == 'OtherShot':
                    self.assertEqual("stale", self.begin())
                else:
                    self.assertEqual("", self.begin())
                    self.assertTrue(self.price())

    def test_v203_stationary_receipt_and_rejection(self):
        """Freeze both stationary previews without another native read and expose the exact blocking effect."""
        self.ability.GetMyTemplateName = lambda: 'SniperStandardFire'
        self.fx.defaults.AttackAbilities.append('SniperStandardFire')
        self.add_passive(self.unit, 'UnknownRider', 'Changed')
        self.view.choose(ContactHistoryIndex=7)
        self.ability.GetShotBreakdown.reset_mock()
        row = self.view.event()
        self.ability.GetShotBreakdown.assert_not_called()
        self.assertIsNone(LOG.EVIDENCE.shot_comparison(row, 7, True, True))
        fields = self.recorder.Emit.call_args.args[1].lstrip('|')
        log = "\n".join((record(1, "start", "revision=mission-report-v203"),
                         record(2, "decision", "turn=2|history=7"), record(3, "chosen", fields)))
        for family in ('SniperStandardFire', 'PistolStandardShot'):
            data = LOG.analyze_logs([('Launch.log', log.replace('SniperStandardFire', family))])
            text = LOG.human_summary(data)
            self.assertIn(f"{family} item=31", text)
            self.assertIn("effect=X2Effect_UnknownRider/Changed", text)

    def test_select_and_freeze(self):
        """D12 loses to an 80 percent lethal shot only when grazes are counted correctly."""
        before = self.fx.choose(ContactHistoryIndex=6)
        self.add_passive(self.unit, "DamageImmunity", "MedikitBonus")
        self.add_passive(self.unit, "Persistent", "IntrusionProtocolPassive")
        for target in (self.enemy, self.other):
            self.add_passive(target, "RedAlert", "RedAlert")
            self.add_passive(target, "PersistentStatChangeRestoreDefault", "RedAlert")
        self.assertEqual(0, before[2])
        self.ability.GetShotBreakdown.reset_mock()
        self.ability.GetDamagePreview.reset_mock()
        with patch.object(self.reader, "CountAimSoldiers", wraps=self.reader.CountAimSoldiers) as count:
            chosen = self.fx.choose(TargetReview=self.view.view, ContactHistoryIndex=7)
            count.assert_called_once()
        self.assertEqual(1, chosen[2])
        self.view.order = (self.unit, *chosen[1:])
        self.recorder.CandidateAction(self.unit, "combat", *chosen[1:], self.view.view)
        candidate = self.recorder.Emit.call_args.args[1]
        self.assertIn("|chance=80|raw_min_damage=3|raw_max_damage=5", candidate)
        self.assertNotIn("shot_gate", candidate)
        self.recorder.Emit.reset_mock()
        self.view.view.BindWinner(*self.view.order)
        row = self.view.event(after=self.ability.tables.clear)
        self.assertEqual((2, 2), (self.ability.GetShotBreakdown.call_count, self.ability.GetDamagePreview.call_count))
        self.assertEqual((22, 21, 31), (row["target"], row["alt_target"], row["shot_item"]))
        self.assertEqual(("80/0/0/20", "66/0/32/2"), (row["shot_table"], row["alt_shot_table"]))
        self.assertEqual((0.8, 0.66), (row["shot_kill"], row["alt_shot_kill"]))
        self.assertAlmostEqual(377 / 150, row["alt_shot_loss"])
        self.assertAlmostEqual(5 + 8 * 2.4 + 65 * 0.8 + 4 * 0.8, row["target_score"])
        self.assertAlmostEqual(5 + 8 * 377 / 150 + 65 * 0.66 + 4 * 0.98, row["alt_score"])
        new_fields = ("shield", "shield_loss", *LOG.EVIDENCE.STOCK_FIELDS)
        archived_fields = "|".join(part for part in self.recorder.Emit.call_args.args[1].split("|")
                                   if part and part.split("=")[0].removeprefix("alt_").removeprefix("shot_")
                                   not in new_fields)
        log = "\n".join((record(1, "start", "revision=mission-report-v143"),
                         record(2, "decision", "turn=2|history=7"),
                         record(3, "chosen", archived_fields)))
        data = LOG.analyze_logs([("Launch.log", log)])
        report = data["sessions"][0]["decision_evidence"]["decisions"][0]["shot_comparison"]
        self.assertEqual((22, 0.66), (report["selected"]["target"], report["alternative"]["kill"]))
        self.assertIn("alternative target=21 forecast kill=66.00%", LOG.human_summary(data))
        archived = LOG.analyze_logs([("Launch.log", log.replace("v143", "v142"))])
        self.assertNotIn("shot_comparison", archived["sessions"][0]["decision_evidence"]["decisions"][0])

    def test_action_and_single_owner(self):
        """Do not invent a second shooter or carry aim state across a player or cache change."""
        self.scene.world.history.Units = [self.unit]
        self.assertEqual("", self.begin())
        self.assertEqual(1, self.store.StandardLiving)
        self.assertEqual("", self.begin(margin=0))
        for obj, key, wrong in ((self.cache, "LastUpdateHistoryIndex", 6), (self.unit, "Abilities", UCArray()),
                                (self.cache, "UnitObjectRef", attacks.ref(2)), (self.ability, "bRemoved", True),
                                (self.s.player, "MissStreak", -1), (self.s.player, "bRemoved", True)):
            with self.subTest(field=key), patch.object(obj, key, wrong):
                self.assertEqual("stale", self.begin())
        with patch.object(self.scene.world.rules, "GetCachedUnitActionPlayerRef", return_value=attacks.ref(7)):
            self.assertEqual("stale", self.begin())

    def test_effective_chance_and_critical(self):
        """Convert misses with the current streak. Preserve crit, count it only once and cap overkill."""
        chance = self.reader.StandardChance
        self.assertEqual(65, chance(self.ability, 2, 2, 1, 50))
        self.assertEqual(100, chance(self.ability, 2, 2, 1, 112))
        for args in ((0, 2, 0, 50), (2, 4, 0, 50), (2, 1, 0, 50), (2, 2, -1, 50), (2, 2, 1, -1)):
            self.assertEqual(-1, chance(self.ability, *args))
        self.s.player.MissStreak = 1
        self.enemy.stats["eStat_HP"] = 6
        self.enemy.GetMaxStat.return_value = 6
        self.ability.tables[21] = shot(50, 20, 0)["Breakdown"]
        self.assertEqual("", self.begin())
        value, kill, _ = self.fx.env["ScoreAttackWithEvidence"](
            self.ability, self.link, self.enemy, True, DirectShots=self.store)
        # 45% ordinary at mean 4 HP. Two of three critical rolls kill, the third removes 5 HP.
        self.assertAlmostEqual(0.20 * 2 / 3, kill)
        loss = 0.45 * 4 + 0.20 * 17 / 3
        self.assertAlmostEqual(5 + loss * 8 + kill * 65 + 0.65 * 4, value)
        self.assertEqual(1, self.s.player.MissStreak)
        self.assertEqual(5 + 0.65 * 4, self.fx.env["ScoreDamage"](3, 5, 6, 65, 1, 0, True, 0, 0))

    def install_stock(self, damage):
        """Attach one numeric upgrade to the actual fixture weapon, retaining its native miss effect."""
        self.item.upgrades[:] = ["MissDamageUpgrade_Bsc"]
        upgrade = NS(DataName=self.item.upgrades[0], BonusDamage=miss.damage(damage), BonusAbilities=UCArray(),
                     FreeKillFn=None, FreeFireCostFn=None)
        upgrade.BonusDamage.BonusDamageInfo = UCArray()
        self.scene.world.manager.FindItemTemplate.return_value = upgrade
        return upgrade

    def test_d14_stock_and_unknown_upgrade(self):
        """Only verified installed damage yields a forecast. A basic stock raises loss but not lethality."""
        self.item.GetMyTemplate().BaseDamage.Damage = 5
        self.enemy.stats["eStat_HP"] = 2
        self.ability.tables[21] = shot(28, 0, 9)["Breakdown"]
        self.ability.GetDamagePreview.return_value = offers.bounds(4, 6)
        score = self.fx.env["ScoreAttackWithEvidence"]
        self.assertEqual("", self.begin())
        _, kill, _ = score(self.ability, self.link, self.enemy, True, DirectShots=self.store)
        self.assertEqual((0.28, 0.56), (kill, self.store.StandardLoss))
        self.assertIn("shot_gate=priced", self.store.StandardFields)
        self.item.upgrades.append("MissDamageUpgrade_Bsc")
        self.assertEqual("weapon_or_upgrade", self.live.StandardSource())
        self.assertFalse(self.price())
        self.assertEqual((0, 0), (self.store.StandardLoss, self.store.StandardKill))
        self.install_stock(1)
        self.assertEqual("", self.begin())
        _, kill, _ = score(self.ability, self.link, self.enemy, True, DirectShots=self.store)
        self.assertEqual((0.28, 1.28), (kill, self.store.StandardLoss))
        self.assertIn("|shot_miss_damage=1|", self.store.StandardFields)

    def test_follow_on_benefits_and_nonlethal_graze(self):
        """Value a released ally once at the returned kill probability, even when that chance is zero."""
        score = self.fx.env["ScoreAttackWithEvidence"]
        self.assertEqual("", self.begin())
        base, kill, _ = score(self.ability, self.link, self.enemy, True, DirectShots=self.store)
        with patch.dict(self.fx.env["ScoreAttackWithGate"].__globals__, GetKnownSourceBenefits=lambda *_: (1, 0)):
            linked, chance, _ = score(self.ability, self.link, self.enemy, True, DirectShots=self.store)
        self.assertEqual((0.66, 0.66), (kill, chance))
        self.assertAlmostEqual(45 * kill, linked - base)
        self.ability.tables[21] = shot(50, 0, 50)["Breakdown"]
        with patch.dict(self.fx.env["ScoreAttackWithGate"].__globals__, GetKnownSourceBenefits=Mock(side_effect=AssertionError("not lethal"))):
            _, chance, _ = score(self.ability, self.link, self.enemy, True, DirectShots=self.store)
        self.assertEqual(0, chance)
        self.assertGreater(self.store.StandardLoss, 0)
        self.assertIn("shot_gate=priced", self.store.StandardFields)

    def test_defenses_and_fallback(self):
        """Require integral protection and include soldier and weapon piercing once."""
        self.unit.stats["eStat_ArmorPiercing"] = 1
        self.item.GetMyTemplate().BaseDamage.Pierce = 1
        self.assertEqual("", self.begin())
        self.assertTrue(self.live.PriceStandard(self.unit, self.ability, self.enemy, self.link,
                                               self.ability.tables[21], 98, *offers.bounds(3, 5, 1), 3))
        self.assertAlmostEqual(0.44, self.store.StandardKill)
        self.assertIn("shot_part=4/1/0/2/1", self.store.StandardFields)
        check = self.live.StandardDefense
        self.assertEqual("armor", check(self.enemy, self.link, 0.5))
        with patch.dict(self.enemy.stats, eStat_ShieldHP=0.5):
            self.assertEqual("shield", check(self.enemy, self.link, 0))
            self.assertFalse(self.price())
            self.assertEqual("|shot_gate=shield", self.store.StandardFields)
        with patch.object(self.link, "AdditionalTargets", UCArray([attacks.ref(22)])):
            self.assertEqual("target", check(self.enemy, self.link, 0))
        with patch.object(self.enemy, "AffectedByEffects", UCArray([attacks.ref(999)])):
            self.assertEqual("target_reference", check(self.enemy, self.link, 0))
        with patch.object(self.enemy, "IsImmuneToDamage", return_value=True):
            self.assertEqual("target_immunity", check(self.enemy, self.link, 0))
        self.assertFalse(self.price())
        self.assertEqual("|shot_gate=preview_or_table", self.store.StandardFields)

    def test_single_source(self):
        """A changed multiplier is consumed from the instance. Never assume a stock hit or calculator."""
        template = self.ability.GetMyTemplate()
        with patch.object(template.AbilityTargetEffects[2], "GRAZE_DMG_MULT", 1.0):
            self.assertEqual("", self.begin())
            self.assertTrue(self.price())
            self.assertEqual(0.98, self.store.StandardKill)
        with patch.object(template.AbilityToHitCalc, "bReactionFire", True):
            self.assertEqual("calculator", self.begin())
        self.unit.perks.add("Shredder")
        self.assertEqual("", self.begin())
        self.assertFalse(self.price())  # contradictory preview still has zero shred
        self.unit.perks.clear()
        with patch.dict(self.unit.stats, eStat_ArmorPiercing=0.25):
            self.assertEqual("pierce", self.begin())
        with patch.object(self.item, "HasLoadedAmmo", return_value=True):
            self.assertEqual("weapon_or_upgrade", self.begin())

    def test_tracer_shape_before_damage_read(self):
        """Check shape and condition before accessing the modifier's damage in the UC helper."""
        check = self.live.IsPlainTracer
        self.assertFalse(check(None))
        ammo = NS(DataName="TracerRounds", DamageModifiers=UCArray())
        self.assertFalse(check(ammo))
        ammo.DamageModifiers.append(NS(TargetCondition=object()))
        self.assertFalse(check(ammo))
        ammo.DamageModifiers.append(NS())
        self.assertFalse(check(ammo))
        ammo.DataName = "OtherRounds"
        ammo.DamageModifiers[:] = [NS()]
        self.assertFalse(check(ammo))

    def test_verified_cartridge_and_holo(self):
        """Use native accuracy and apply AP once, including under rescue pressure."""
        self.unit.perks.add("HoloTargeting")
        self.assertEqual("",self.begin(0))
        args = (self.unit,self.ability,self.enemy,self.link,self.ability.tables[21],98)
        self.assertTrue(self.live.PriceStandard(*args,*offers.bounds(),2))
        plain = self.store.StandardLoss
        code = 807
        active = self.add_passive(self.unit,"APRounds","Piercing",code)
        effect = active.GetX2Effect()
        effect.Pierce, effect.CritDamage = 5,0
        ammo = NS(DataName="APRounds",bBypassShields=False,TargetEffects=UCArray(),DamageModifiers=UCArray())
        self.s.objects[code] = NS(ObjectID=code,bRemoved=False,OwnerStateObject=attacks.ref(self.unit.ObjectID),
                                  GetMyTemplate=lambda:ammo)
        self.unit.InventoryItems.append(attacks.ref(code))
        self.item.HasLoadedAmmo = lambda:True
        self.item.LoadedAmmo = attacks.ref(code)
        self.item.GetLoadedAmmoTemplate = lambda _:ammo
        self.assertEqual("",self.begin(1))
        low,high,shield = offers.bounds()
        self.assertFalse(self.live.PriceStandard(*args,low,high,shield,7))
        low.Pierce = high.Pierce = 5
        self.assertTrue(self.live.PriceStandard(*args,low,high,shield,7))
        self.assertEqual((plain,5,5),(self.store.StandardLoss,low.Pierce,high.Pierce))
        effect.CritDamage = 1
        self.assertIn("source_class",self.begin())
        effect.Class = "X2Effect_TracerRounds"
        ammo.DataName = "TracerRounds"
        ammo.DamageModifiers.append(NS(TargetCondition=None,DamageValue=NS(**vars(regen.component()),Crit=0,Shred=0,Rupture=0)))
        self.assertEqual("",self.begin())
        self.assertTrue(self.live.PriceStandard(*args,*offers.bounds(),2))
        self.assertEqual(plain,self.store.StandardLoss)
        ammo.DamageModifiers[0].DamageValue.Damage = 1
        self.assertIn("source_class",self.begin())
        self.item.LoadedAmmo = attacks.ref(code+1)
        ammo.DamageModifiers[0].DamageValue.Damage = 0
        self.assertIn("source_class",self.begin())

    def test_armor_is_not_removed_before_the_impact(self):
        """Price the same shot with and without shred and retain native preview inputs."""
        self.add_passive(self.enemy, "ToHitModifier", "CounterattackDodgeEffect")
        self.add_passive(self.enemy, "Persistent", "CounterattackDescription")
        self.assertEqual("", self.begin())
        args = (self.unit, self.ability, self.enemy, self.link, self.ability.tables[21], 98)
        self.assertTrue(self.live.PriceStandard(*args, *offers.bounds(), 2))
        plain = self.store.StandardLoss
        self.unit.perks.add("Shredder")
        weapon = self.item.GetMyTemplate()
        for tier, amount in (("conventional",1), ("magnetic",2), ("beam",3)):
            weapon.WeaponTech = tier
            self.assertEqual(amount, self.live.InstalledShred(weapon))
            self.assertEqual("", self.begin())
            low, high, shield = offers.bounds()
            low.Shred = high.Shred = amount
            self.assertTrue(self.live.PriceStandard(*args,low,high,shield,2))
            self.assertEqual((low.Shred, high.Shred), (amount, amount))
            self.assertAlmostEqual(self.store.StandardLoss, plain)
            self.assertGreater(self.store.SurvivingShred, 0)
            self.assertLessEqual(self.store.SurvivingShred, min(2,amount))
            self.assertIn("shot_shred=" + str(amount), self.store.StandardFields)
            high.Shred += 1
            self.assertFalse(self.live.PriceStandard(*args,low,high,shield,2))
        weapon.WeaponTech = "unknown"
        self.assertEqual("shred_tech", self.begin())

    def test_stale_after_estimate(self):
        """An epoch change during a preview invalidates even a completed numerical result."""
        self.assertEqual("", self.begin())
        self.assertTrue(self.live.StandardCurrent(self.unit, self.ability, self.enemy))
        for obj, field, value in ((self.scene.world, "level", 1), (self.s.player, "MissStreak", 1),
                                  (self.ability, "SourceWeapon", attacks.ref(99))):
            with patch.object(obj, field, value):
                self.assertFalse(self.price())
                self.assertEqual("|shot_gate=stale", self.store.StandardFields)
        calculate = self.reader.EstimateProtectedShot

        def advance(*args):
            """Replace the frame with a different object carrying the same history index."""
            result = calculate(*args)
            self.s.frame = Mock(HistoryIndex=7)
            return result

        with patch.object(self.reader, "EstimateProtectedShot", side_effect=advance):
            self.assertFalse(self.price())
            self.assertEqual("|shot_gate=stale", self.store.StandardFields)

    def test_cached_identity(self):
        """Do not reuse a candidate for another actor, weapon, slot or frame."""
        self.view.choose(ContactHistoryIndex=7)
        review = self.view.view
        low, high, _ = offers.bounds(0, 0)
        self.assertEqual(98, review.ReadPreview(self.unit, self.action, 0, low, high))
        self.assertEqual((3, 5), (low.Damage, high.Damage))
        self.assertFalse(review.SameWeapon(self.scene.b, review.Rows[0]))
        with patch.object(self.ability, "SourceWeapon", attacks.ref(99)):
            self.assertEqual(-1, review.ReadPreview(self.unit, self.action, 0, low, high))
            self.assertEqual("|alt_status=unknown|alt_reason=changed_weapon", self.view.fields())
        with patch.object(self.fx.history, "GetGameStateFromHistory", return_value=Mock(HistoryIndex=7)):
            self.assertEqual(-1, review.ReadPreview(self.unit, self.action, 0, low, high))
        review.Rows.append(review.Rows[0])
        self.assertEqual(-1, review.ReadPreview(self.unit, self.action, 0, low, high))

    def test_missing_and_malformed_evidence(self):
        """Protect the analyzer from partial or mixed receipts and never fill in fallback values."""
        self.view.choose(ContactHistoryIndex=7)
        row = self.view.event()
        compare = LOG.EVIDENCE.shot_comparison
        self.assertEqual(0.66, compare(row, 7)["alternative"]["kill"])
        self.assertIsNone(compare(row, 8))
        for key, wrong in (("unit", False), ("shot_item", 0), ("alt_target", row["target"]),
                           ("alt_index", row["target_index"]), ("shot_hp", 0), ("shot_table", "bad"),
                           ("shot_table", "80/1/0/20"), ("shot_hit", 79), ("shot_loss", 10**400),
                           ("shot_loss", float("nan")), ("alt_shot_kill", 1.2), ("shot_mult", None)):
            with patch.dict(row, {key: wrong}):
                self.assertIsNone(compare(row, 7), key)
        row["alt_shot_gate"] = "shield"
        self.assertEqual({"target": 21, "gate": "shield"}, compare(row, 7)["alternative"])

    def test_partial_comparison_and_legacy_path(self):
        """An unknown defense on one target preserves that target's old score and its reason."""
        self.enemy.stats["eStat_ShieldHP"] = 1.5
        _, _, slot, _ = self.view.choose(ContactHistoryIndex=7)
        self.assertEqual(1, slot)
        row = self.view.event()
        self.assertEqual(("priced", "shield"), (row["shot_gate"], row["alt_shot_gate"]))
        self.assertNotIn("alt_shot_kill", row)
        legacy = self.fx.env["ScoreAttack"](self.ability, self.link, self.enemy)
        self.assertEqual(legacy, row["alt_score"])
        self.assertEqual("shield", LOG.EVIDENCE.shot_comparison(row, 7)["alternative"]["gate"])

    def test_stale_cache_falls_back_without_repricing(self):
        """A stale native cache can never supply an estimated distribution for a new frame."""
        self.cache.LastUpdateHistoryIndex = 6
        with patch.object(self.reader, "EstimateProtectedShot", side_effect=AssertionError("stale")):
            self.view.choose(ContactHistoryIndex=7)
            row = self.view.event()
        self.assertEqual(("stale", "stale"), (row["shot_gate"], row["alt_shot_gate"]))
        self.assertNotIn("shot_kill", row)
        self.assertEqual(98, row["chance"])


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class StandardShotContract(unittest.TestCase):
    """Verify the damage-side half of the unit flag contract against real WOTC."""

    def test_fixed_armor(self):
        """The damage path sums armor then subtracts shred without another roll."""
        sdk = regen.NativeContracts().sdk
        armor = function_body(sdk("X2AbilityArmorHitRolls"), "RollArmorMitigation")
        self.assertIn("Results.TotalMitigation = UnitState.GetCurrentStat(eStat_ArmorMitigation)", armor)
        self.assertIn("Results.TotalMitigation += ArmorEffect.GetArmorMitigation", armor)
        self.assertNotRegex(armor, r"SYNC_RAND|DoRoll\(")
        unit = function_body(sdk("XComGameState_Unit"), "GetArmorMitigation")
        self.assertLess(unit.index("RollArmorMitigation("), unit.index("Total -= Shredded"))
        self.assertIn("var config float GRAZE_DMG_MULT", sdk("X2Effect_ApplyWeaponDamage"))
