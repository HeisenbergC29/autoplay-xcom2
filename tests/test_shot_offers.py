"""#486, #488. Execute the current shot readers, conditional damage and opening comparison."""
from copy import copy
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace as NS
import os
import re
import unittest
from unittest.mock import Mock, patch

import test_bind_miss_v96 as miss
import test_bind_release_attack as attacks
import test_regeneration_choice_v106 as regen
import test_reload_reserve_v58 as reload
from test_live_unit_stats import UCArray, UnitFixture
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body
from uc_math import load_uc_function

SOURCE = (CLASSES / "APX_ShotOffers.uc").read_text()
FIELDS = "RifleA|RifleB|ScanFailure|ComparisonFailure|Offers|History|Frame|HistoryIndex|PlayerID|SoldierA|SoldierB|Plans|RiskX|RiskY"
FIELDS += ("|StandardShooter|StandardAbility|StandardPlayer|StandardWeapon|StandardLiving|StandardStreak"
           "|EffectFailure|StandardLevel|StandardAmmoID|StandardAmmoPierce|StandardGraze|StandardPierce|StandardGate|StandardItemID|StandardHit|StandardRaw|StandardMin|StandardMax"
           "|StandardShred|SurvivingShred|StandardKill|StandardLoss|StandardFields|StandardShield|StandardShieldLoss|StandardMiss|StandardStock"
           "|MissDamage|MissPierce|bIgnoreMissArmor|bBypassMissShields|StockName|StandardItem|bRetreatPreview"
           "|bCheckRecovery|StandardRecovery|StandardBind|StandardThreshold|StandardReached|PricedTarget")
ref = attacks.ref


def reply_inputs():
    """Zero-initialize fresh conditional outcomes just like the UC struct."""
    return NS(Opening=0, HitSame=0, MissSame=0, SamePart=regen.component(),
              KillHit=0, LossHit=0, KillMiss=0, LossMiss=0)


def adapt_comparison(name, body):
    """Keep the caller's X,Y ordering in tuple outputs and UC value-copy semantics."""
    body = body.replace("local ReplyInputs Inputs;", "Inputs = Replies();")
    body = body.replace("local FireOutcome Result;", "Result = New(bAvailable=false);")
    body = body.replace("local FirePlan Plan;", "Plan = New(Focus=New(bAvailable=false),"
                        "Split=New(bAvailable=false),Flexible=New(bAvailable=false));")
    if name == "ClearComparison":
        body = body.replace("local ReplyRisk Empty;", "Empty = New(TargetID=0);")
        body = body.replace("= Empty;", "= Copy(Empty);")
    if name == "PriceReply":
        body = body.replace("if (!PriceAlternative(Row, Chance, Kill, Plan.Flexible.Loss))",
                            "Plan.Flexible.KillX=0; Plan.Flexible.KillY=0;"
                            "ok,Kill,Plan.Flexible.Loss=PriceAlternative(Row,Chance,0,0); if (!ok)")
    if name == "PriceReplies":
        body = "ChanceX=0; ChanceY=0;" + body
        body = re.sub(r"if \(!APX_RegenerationChoice.CurrentReplyChances\((.*?)\)\)",
                      r"ok,ChanceX,ChanceY=APX_RegenerationChoice.CurrentReplyChances(\1); if (!ok)",
                      body, flags=re.S)
    if name == "ReadReplies":
        body = "HitX=0; HitY=0; MissX=0; MissY=0;" + body
        body = re.sub(r"if \(!APX_RegenerationChoice.ReadFollowUpChances\((.*?)\)\)",
                      r"ok,Inputs.Opening,HitX,HitY,MissX,MissY=APX_RegenerationChoice.ReadFollowUpChances(\1); if (!ok)",
                      body, flags=re.S)
        body = body.replace("if (!PriceAlternative(Y, HitY, Inputs.KillHit, Inputs.LossHit))",
                            "ok,Inputs.KillHit,Inputs.LossHit=PriceAlternative(Y,HitY,Inputs.KillHit,Inputs.LossHit);"
                            "if (!ok)")
        body = body.replace("return PriceAlternative(Y, MissY, Inputs.KillMiss, Inputs.LossMiss);",
                            "ok,Inputs.KillMiss,Inputs.LossMiss=PriceAlternative(Y,MissY,Inputs.KillMiss,Inputs.LossMiss);"
                            "return ok;")
    if name == "PricePolicy":
        body = "Inputs=Copy(Inputs); Result.KillX=0; Result.KillY=0; Result.Loss=0;" + body
        body = re.sub(r"bKnown = EvaluateReplies\((.*?), (Result.Kill[XY]), (Result.Kill[XY]), Result.Loss\);",
                      r"bKnown,\2,\3,Result.Loss=EvaluateReplies(\1,\2,\3,Result.Loss);", body)
    if name == "ReadPlan":
        body = re.sub(r"return (\w+);", r"return (\1,KillX,KillY,Loss,Risk,Score);", body)
    if name == "Recommend":
        body = re.sub(r"return (\w+);", r"return (\1,SoldierID,AbilityID,TargetID,Margin);", body)
    return body


def adapt(name, body):
    """Translate instance fields, array loops and UC out parameters, preserving branch conditions."""
    body = re.sub(r"class'(\w+)'\.(?:static|default)\.", r"\1.", body)
    body = body.replace("class'X2AbilityCost_ActionPoints'", "'ActionPointsCost'")
    body = body.replace("class'X2AbilityCost_QuickdrawActionPoints'", "'QuickdrawCost'")
    body = re.sub(r"class'(\w+)'", r"'\1'", body)
    body = re.sub(r"(?<!\.)\b(" + FIELDS + r")\b", r"Store.\1", body)
    body = body.replace("`TacticalDifficultySetting", "DifficultyIndex()")
    if name == "OnlyPassiveExtras":
        body = "Found = MakePoints();" + body
    if name == "CacheDifference":
        body = "Found = MakePoints();" + body.replace("Counts =", "Detail =").replace("return Counts", "return Detail")
    if name == "ReadSoldier":
        body = body.replace("Store.ScanFailure = Store.ScanFailure @ ", 'Store.ScanFailure = Store.ScanFailure + " " + ')
    if name == "CurrentShooterModifier":
        body = body.replace("local int PoisonID, Tick;", "Tick=0;")
        body = body.replace("return Effect.Class == 'X2Effect_PersistentStatChange'",
            "PoisonID=PoisonRef(Active); return Effect.Class == 'X2Effect_PersistentStatChange'")
    if name == "StableEffects":
        body = body.replace('Store.EffectFailure = "trigger|', 'Detail = "trigger|')
        body = body.replace("Effect.Class.Name", "Effect.Class").replace('Store.EffectFailure = "class|', 'Detail = "class|').replace(
            '$ "/" $ Effect.EffectName;', '$ "/" $ EffectLabel(Effect); Store.EffectFailure = Detail;')
    if name == "RecoveryBudget":
        body = body.replace("if (Health > Maximum || APX_RegenerationChoice.ReadTick(Store.History, Enemy, Heal, Detail) !=",
            'Gate,Heal,Detail=APX_RegenerationChoice.ReadTick(Store.History,Enemy,0,""); if (Health > Maximum || Gate !=')
    if name == "ExportConeShot":
        body = 'Heal=0; Detail="";' + body.replace("Gate = APX_RegenerationChoice.ReadTick(",
            "Gate,Heal,Detail=APX_RegenerationChoice.ReadTick(")
    if name == "CarriedWeapon":
        # Ordinary loadout callers omit the optional rejection output.
        body = "Requested = Reason != none;" + re.sub(
            r"return (none|Weapon);", r"return (\1, (\1, Reason))[Requested];", body)
    if name == "ReadAction":
        body = body.replace("Weapon = CarriedWeapon(", "Weapon,Reason = CarriedWeapon(")
    if name == "StandardLoadout":
        body = body.replace("Item = APX_BindMiss.StockSource(", "Item, Store.StandardStock = APX_BindMiss.StockSource(")
    if name == "PriceStandard":
        body = body.replace("ImpactLow = Low;", "ImpactLow = Copy(Low);").replace("ImpactHigh = High;", "ImpactHigh = Copy(High);")
        body = body.replace('"|shot_gate=" $ ', '"|shot_gate=" + ')
        body = re.sub(r"if \(!APX_RegenerationChoice.EstimateProtectedShot\((.*?)\)\)",
                      r"ok,Store.StandardKill,Store.StandardLoss,Store.StandardShieldLoss,Store.StandardReached,Store.StandardRecovery="
                      r"APX_RegenerationChoice.EstimateProtectedShot(\1); if (!ok)",
                      body, flags=re.S)
    body = body.replace("foreach Ability.GetMyTemplate().AbilityCosts(Cost)",
                        "for Cost in Ability.GetMyTemplate().AbilityCosts")
    body = re.sub(r"for \(Index = 0; Index < ([\w.]+).Length; \+\+Index\)", r"for Index in range(\1.Length)", body)
    body = body.replace("local GameRulesCache_Unit Cache;", "Cache = New();")
    body = body.replace("local DirectShotOffer Row;", "Row = New(Heal=0);")
    body = body.replace("local WeaponDamageValue Empty;", "Empty = EmptyPartValue();")
    body = body.replace("Gate = APX_RegenerationChoice.ReadTick(Store.History, Enemy, Row.Heal, Detail);",
                        'Gate, Row.Heal, Detail = APX_RegenerationChoice.ReadTick(Store.History, Enemy, 0, "");')
    body = body.replace("Row.RawChance = Row.Ability.GetShotBreakdown(Target, Row.Preview);",
                        "Row.RawChance, Row.Preview = Row.Ability.GetShotBreakdown(Target);")
    body = body.replace("Row.Ability.GetDamagePreview(Target.PrimaryTarget, Low, High, AllowsShield);",
                        "Low, High, AllowsShield = Row.Ability.GetDamagePreview(Target.PrimaryTarget);")
    body = body.replace("Row.Part = Weapon.BaseDamage;", "Row.Part = Copy(Weapon.BaseDamage);")
    if name == "PriceChoice":
        body = body.replace("return false;", "return (False,0,0,0);")
    if name == "EstimateChoice":
        body = re.sub(r"if \(!PriceChoice\((.*?)\) \|\| !Current\(\)\)",
                      r"ok,LocalX,LocalY,LocalLoss=PriceChoice(\1); if (!ok || !Current())", body, flags=re.S)
        body = "LocalX=0; LocalY=0; LocalLoss=0;" + body
        body = re.sub(r"return (\w+);", r"return (\1,KillX,KillY,Loss);", body)
    return adapt_comparison(name, body)


def bind_risk(world):
    """Execute the actual risk projection against controlled tiles, visibility and capabilities."""
    mission = CLASSES / "APX_MissionPlanner.uc"
    env = dict(XWORLD=world.geometry, EnemyKnowledge=world.knowledge, FMax=max, CT_Standing=2, CT_MidLevel=1,
               TileDistance=lambda a, b: abs(a - b), FClamp=attacks.BindReleaseTests.clamp)
    source = mission.read_text()
    methods = dict(KnownThreatRisk="Risk,bClearLOS,bMeleeOnly",
                   DirectionalRisk="CoverLevel,Distance,bCanTakeCover,bMeleeOnly",
                   MeleeReachRisk="Distance,Reach", ThreatRiskAtTile="UnitState,Enemy,Tile,KnownMeleeReach,KnownThreatWeight")
    for name, params in methods.items():
        body = function_body(source, name)
        if name == "ThreatRiskAtTile":
            body = "Angle=0; Visibility=New();" + body
        env[name] = compile_fragment(name, params, body, dict(env, New=NS))
    return env["ThreatRiskAtTile"]


def bind_offers(world, reader):
    """Compile real scan, visibility, spending, upgrade and 9B–9F methods once per suite."""
    f = attacks.BindReleaseTests()
    f.setUp()
    squad = function_body((CLASSES / "APX_SquadPlanner.uc").read_text(), "IsLocalSoldier")
    env = dict(f.env, XCOMHISTORY=world.history, TACTICALRULES=world.rules, XWORLD=world.geometry,
               Replies=reply_inputs, APX_EnemyKnowledge=world.knowledge, APX_MissionPlanner=world.mission,
               X2Effect_Shredder=NS(ConventionalShred=1, MagneticShred=2, BeamShred=3),
               X2Ability=NS(CounterattackDodgeEffectName="CounterattackDodgeEffect"),
               Max=max, FMax=max, FClamp=attacks.BindReleaseTests.clamp,
               New=NS, Copy=copy, EffectLabel=lambda e: getattr(e, "EffectName", "None"), Store=world.store, EmptyPartValue=regen.component, MaxInt=2**31-1,
               X2Effect_APRounds=lambda obj: obj, X2AmmoTemplate=lambda obj: obj,
               X2Effect_EnergyShield=lambda obj: obj, XComGameState_Item=lambda obj: obj,
               MODOP_Addition="add", eGameRule_PlayerTurnEnd="end",
               InStr=str.find, Chr=chr,
               DifficultyIndex=lambda: world.level, **{"eHit_" + key: i for i, key in enumerate(regen.HIT_RESULTS)},
               XComGameState_Player=lambda obj: obj,
               APX_RegenerationChoice=reader, APX_RepositionPlanner=reader,
               APX_CombatPlanner=NS(**f.env), APX_BindMiss=NS(**f.env),
               APX_SquadPlanner=NS(IsLocalSoldier=compile_fragment("IsLocalSoldier", "UnitState,PlayerID", squad, f.env)),
               X2TacticalGameRulesetDataStructures=NS(InventorySlotIsEquipped=lambda slot: slot == "primary"),
               X2ItemTemplateManager=NS(GetItemTemplateManager=lambda: world.manager),
               X2StatusEffects=NS(BleedingName="Bleeding"), X2TacticalVisibilityHelpers=world.visibility,
               X2AbilityTemplateManager=NS(BoundName="BoundStatus"),
               PoisonRef=lambda effect: getattr(effect, "confirmed", 0), eGameRule_PlayerTurnBegin="begin",
               eStat_Defense="defense",
               APX_UnitStats=NS(ReadActivePoisonEffect=lambda h, i, s, p: p > 0,
                                  ReadActivePoisonTickDamage=lambda h, i, s, p, tick: p > 0),
               eTeam_Alien="Alien", eHostility_Offensive="offensive",
               X2AbilityCost_ActionPoints=lambda obj: obj if getattr(obj, "kind", "") == "AP" else None,
               MakePoints=reload.previous.RouteCandidateArray,
               MeetsPointRequirement=load_uc_function(reload.ECONOMY, "MeetsPointRequirement"))
    for cls in ("X2Condition_UnitEffectsOnSource", "X2Condition_AbilityProperty", "X2Effect_Persistent",
                "X2Effect_Knockback", "X2WeaponUpgradeTemplate"):
        env[cls] = lambda obj: obj
    projection = function_body(reload.ECONOMY.read_text(), "ProjectAfterAction")
    projection = re.sub(r"return (true|false);", r"return (\1,RemainingPoints);", projection)
    project = reload.compile_actual("ProjectAfterAction", "Ability,UnitState,RemainingPoints,bFromRemaining=False",
                                    projection, env)

    def spend(ability, soldier, points, carried, quickdraw):
        """Forward the production projection's output into the caller's private array."""
        ok, remaining = project(ability, soldier, UCArray(), carried, quickdraw)
        points[:] = remaining
        return ok

    ruler = function_body(reload.ECONOMY.read_text(), "HasVisibleRulerReaction").replace(
        "local int Count;", "Count = 0;")
    env["APX_ActionEconomy"] = NS(ProjectAfterAction=spend, HasVisibleRulerReaction=compile_fragment(
        "HasVisibleRulerReaction", "UnitState,VisibleEnemies", adapt("HasVisibleRulerReaction", ruler), env))
    for name, args in re.findall(r"\bfunction\s+(?:\w+ )?(\w+)\(([^)]*)\)\s*\{", SOURCE):
        params = ",".join(arg.split()[-1] for arg in args.split(",") if arg)
        if name == "InactiveRider":
            params = params.replace("bDirect", "bDirect=False")
        if name == "OrdinaryEffects":
            params = params.replace("bPriceShred", "bPriceShred=False")
        if name == "CarriedWeapon":
            params = params.replace("Reason", "Reason=None")
        if name == "AddOffer":
            params = params.replace("SourceReason", 'SourceReason=""')
        if name == "StableEffects":
            params = params.replace("DirectShield,bDirectTarget", "DirectShield=0,bDirectTarget=False")
        if name == "BeginStandard":
            params = params.replace("bRetreat,KnownLiving", "bRetreat=False,KnownLiving=0")
        env[name] = compile_fragment(name, params, adapt(name, function_body(SOURCE, name)), env)
    return NS(**env)


def rifle_effects():
    """Model the six ordinary WOTC StandardShot effects, including inactive prerequisites."""
    effect = attacks.effect_template
    riders = [effect("X2Effect_HoloTarget", bApplyOnMiss=True, TargetConditions=UCArray([
        NS(Class="X2Condition_AbilityProperty", OwnerHasSoldierAbilities=UCArray([perk]))]))
        for perk in ("ChosenHoloTargeting", "HoloTargeting")]
    hit = effect("X2Effect_Shredder", bAppliesDamage=True, TargetConditions=UCArray(), DamageTypes=UCArray(),
                 bIgnoreBaseDamage=False, bBypassShields=False, DamageTag="", EffectDamageValue=miss.damage(0, ""))
    stock = effect("X2Effect_ApplyWeaponDamage", bApplyOnHit=False, bApplyOnMiss=True, bAppliesDamage=True,
                   bIgnoreBaseDamage=True, bAllowWeaponUpgrade=True, bAllowFreeKill=False, DamageTag="Miss",
                   TargetConditions=UCArray(), DamageTypes=UCArray(), EffectDamageValue=miss.damage(0, ""))
    stock.EffectDamageValue.BonusDamageInfo = UCArray()
    stock.bBypassShields = False
    condition = NS(Class="X2Condition_UnitEffectsOnSource", RequireEffects=UCArray([
        NS(EffectName="AdventStilettoRoundsEffect")]))
    bleed = effect("X2Effect_Persistent", "Bleeding", TargetConditions=UCArray([NS(), condition]))
    return UCArray(riders + [hit, stock, effect("X2Effect_Knockback", OnlyOnDeath=True), bleed])


def weapon_damage():
    """Conventional rifle component, retaining a critical bonus unused on ordinary hits."""
    part = miss.damage(4, "")
    part.Spread, part.Crit, part.DamageType = 1, 2, "Projectile_Conventional"
    return part


def bounds(low=3, high=5, pierce=0):
    """Return independent raw native endpoints and shield allowance."""
    return tuple(NS(Damage=d, Shred=0, Rupture=0, Pierce=pierce, BonusDamageInfo=UCArray())
                 for d in (low, high)) + (high,)


def actor(scene, ability, targets):
    """Supply one equipped rifle and an exact cache for one local soldier."""
    owner = ability.OwnerStateObject.ObjectID
    unit = UnitFixture(owner, "Soldier", 9, "XCom")
    unit.stats["eStat_ArmorPiercing"] = 0
    unit.IsConcealed = unit.IsMindControlled = unit.IsUnitAffectedByEffectName = lambda *_: False
    unit.IsAbleToAct = lambda: True
    unit.perks = set()
    unit.HasSoldierAbility = unit.perks.__contains__
    unit.ActionPoints = UCArray(["standard", "standard"])
    unit.GetReference = lambda: ref(owner)
    unit.Abilities = UCArray([ref(ability.ObjectID)])
    weapon = NS(WeaponTech="conventional", BaseDamage=weapon_damage(), ExtraDamage=UCArray(), BonusWeaponEffects=UCArray())
    weapon.BaseDamage.BonusDamageInfo = UCArray()
    item = NS(ObjectID=owner+30, bRemoved=False, OwnerStateObject=ref(owner), InventorySlot="primary",
              GetMyTemplate=lambda: weapon, HasLoadedAmmo=lambda: False, upgrades=UCArray())
    item.GetMyWeaponUpgradeTemplateNames = lambda: item.upgrades
    unit.InventoryItems = UCArray([ref(item.ObjectID)])
    ability.GetSourceWeapon = lambda: item
    ability.SourceAmmo, ability.SourceWeapon = ref(0), ref(item.ObjectID)
    ability.CanActivateAbility = Mock(return_value="AA_Success")
    template = ability.GetMyTemplate()
    aim = template.AbilityToHitCalc
    vars(template).update(vars(attacks.ability_template(rifle_effects())))
    template.bAllowAmmoEffects = template.bAllowBonusWeaponEffects = True
    item.GetLoadedAmmoTemplate = lambda _: None
    template.AbilityTargetEffects[2].GRAZE_DMG_MULT = 0.5
    template.AbilityToHitCalc = aim
    template.AbilityCosts = UCArray([reload.ReloadReserveTests.cost(consume_all=True), NS(Class="X2AbilityCost_Ammo")])
    template.AbilityShooterEffects = UCArray()
    template.CheckTargetConditions = Mock(return_value="AA_Success")
    tables = {oid: regen.shot_table(85 if oid == 22 else 80) for oid in (21, 22)}
    ability.tables = tables
    ability.GetShotBreakdown = Mock(side_effect=lambda target: (tables[target.PrimaryTarget.ObjectID].FinalHitChance,
                                                               tables[target.PrimaryTarget.ObjectID]))
    ability.GetDamagePreview = Mock(return_value=bounds())
    links = UCArray(NS(PrimaryTarget=ref(target), AdditionalTargets=UCArray()) for target in targets)
    action = NS(AbilityObjectRef=ref(ability.ObjectID), AvailableTargets=links,
                AvailableCode="AA_Success", bInputTriggered=True, bFreeAim=False)
    scene.caches[owner] = NS(UnitObjectRef=ref(owner), LastUpdateHistoryIndex=7, AvailableActions=UCArray([action]))
    scene.objects.update({owner: unit, item.ObjectID: item})
    return unit


def enemy(oid):
    """Model a visible, living, unarmored target with no active effects."""
    unit = UnitFixture(oid, "Trooper", 8, "Alien")
    unit.Abilities = UCArray()
    unit.stats["eStat_HP"] = 3
    unit.GetMaxStat.return_value = 3
    unit.IsMindControlled = unit.IsImmuneToDamage = lambda *_: False
    unit.GetMyTemplateName = lambda: "Trooper"
    unit.FindAbility = lambda _: ref(0)
    unit.GetRupturedValue = lambda: 0
    unit.GetArmorMitigationForUnitFlag.return_value = 0
    return unit


class ShotOffersTests(unittest.TestCase):
    """Run each case against fresh data with one shared translation of the actual UC methods."""

    @classmethod
    def setUpClass(cls):
        """Reuse the 9F suite's actual estimators and bind mutable engine interfaces once."""
        regen.FollowUpTests.setUpClass()
        cls.reader = regen.FollowUpTests.reader
        cls.world = NS(history=NS(), rules=NS(), store=NS(StandardShooter=None, Offers=UCArray(), Plans=UCArray()),
                       visibility=NS(), manager=NS(), geometry=NS(), knowledge=NS(), mission=NS())
        cls.tile_risk = staticmethod(bind_risk(cls.world))
        cls.offers = bind_offers(cls.world, cls.reader)

    def setUp(self):
        """Bind A to X and Y, B to X. Never use a saved cache from another test."""
        stack = ExitStack()
        self.addCleanup(stack.close)
        s = self.s = stack.enter_context(regen.aim_scene(self.reader))
        stack.enter_context(patch.dict(self.reader.ReadTick.__globals__, INDEX_NONE=-1, XComGameState_Effect=lambda obj: obj))
        self.offers.SelectRifles(0,0)
        self.offers.ClearOffers()
        s.caches = {}
        self.a, self.b = actor(s, s.first, (21, 22)), actor(s, s.second, (21,))
        self.x, self.y = enemy(21), enemy(22)
        s.objects.update({21: self.x, 22: self.y})
        s.history.Units = [self.a, self.b, self.x, self.y]
        self.visible = [ref(21), ref(22)]
        self.world.visibility.GetAllVisibleEnemiesForPlayer = lambda player, output: output.extend(self.visible)
        self.world.manager.FindItemTemplate = Mock(return_value=None)
        self.world.history.__dict__.update(vars(s.history))
        self.world.rules.GetLocalClientPlayerObjectID = s.rules.GetLocalClientPlayerObjectID
        self.world.rules.GetCachedUnitActionPlayerRef = lambda: ref(9)
        self.world.rules.GetGameRulesCache_Unit = Mock(side_effect=self.cache)
        self.a.TileLocation, self.b.TileLocation = 1, 2
        self.a.GetMyTemplate().bCanTakeCover = self.b.GetMyTemplate().bCanTakeCover = True
        self.x.TileLocation, self.y.TileLocation = 11, 12
        self.x.IsMeleeOnly = self.y.IsMeleeOnly = lambda: False
        self.cover = {}
        self.world.geometry.GetPositionFromTileCoordinates = lambda tile: tile
        self.world.geometry.IsTileOutOfRange = lambda tile: tile < 0
        self.world.geometry.GetCoverTypeForTarget = lambda source, tile, angle: self.cover.get((source, tile), 0)
        self.world.geometry.CanSeeTileToTile = lambda *_: True
        self.world.knowledge.TargetThreat = Mock(return_value=1)
        self.world.knowledge.TargetStatusWeight = lambda unit: 1
        self.world.mission.GetMeleeThreatReach = Mock(return_value=12)
        self.world.mission.ThreatRiskAtTile = Mock(side_effect=self.tile_risk)

    def cache(self, owner, out):
        """Return the cache only for its owner and preserve native output behavior."""
        if owner.ObjectID not in self.s.caches:
            return False
        vars(out).update(vars(self.s.caches[owner.ObjectID]))
        return True

    def scan(self):
        """Use the public frame-bound entry point."""
        return self.offers.Scan(self.s.frame, self.a, self.b)

    def estimate(self):
        """Price the constrained actor first and supply stale outputs on purpose."""
        return self.offers.EstimateChoice(2, 1, 21, 22, 1, 1, 9, 9, 9)

    def plan(self, soldier, enemy_id, policy="flexible"):
        """Request the public output with nonzero stale values for all five fields."""
        return self.offers.ReadPlan(soldier, enemy_id, policy, 9, 9, 9, 9, 9)

    def recommend(self):
        """Read only the proposed opening and its margin in planner points."""
        return self.offers.Recommend(99, 99, 99, 99)

    def test_commander_fire_order(self):
        """E2E from one exclusive native target to all three orders and the first offer ID."""
        self.assertTrue(self.scan())
        with patch.object(self.reader, "ReadFollowUpChances", wraps=self.reader.ReadFollowUpChances) as chances:
            self.assertTrue(self.offers.ComparePair(21, 22))
            self.assertEqual(3, chances.call_count)
        for soldier, target, kill_x, kill_y in ((2, 21, .99, .68), (1, 21, .99, 0), (1, 22, .8225, .85)):
            ok, x, y, loss, risk, score = self.plan(soldier, target)
            self.assertTrue(ok)
            self.assertAlmostEqual(kill_x, x)
            self.assertAlmostEqual(kill_y, y)
            self.assertAlmostEqual(3 * (kill_x + kill_y), loss)
            self.assertAlmostEqual(26 * (2 - kill_x - kill_y), risk)
            self.assertAlmostEqual(89 * (kill_x + kill_y) - 52, score)
        self.assertEqual(self.plan(1, 21), self.plan(1, 21, "focus"))
        self.assertEqual(self.plan(1, 22), self.plan(1, 22, "split"))
        for args in ((1, 21, "split"), (1, 22, "focus"), (2, 22), (2, 21, "unknown")):
            self.assertEqual((False, 0, 0, 0, 0, 0), self.plan(*args))
        self.assertAlmostEqual(.87, self.plan(2, 21, "split")[2])
        self.assertEqual((True, 1, 11, 22), self.recommend()[:4])
        self.assertAlmostEqual(.2225, self.recommend()[4])
        self.assertEqual(2, self.world.rules.GetGameRulesCache_Unit.call_count)
        self.assertEqual(2, self.world.knowledge.TargetThreat.call_count)
        self.assertEqual(4, self.world.mission.ThreatRiskAtTile.call_count)
        for ability, count in ((self.s.first, 2), (self.s.second, 1)):
            self.assertEqual(count, ability.GetShotBreakdown.call_count)
            self.assertEqual(count, ability.GetDamagePreview.call_count)
        self.assertEqual(0, self.s.player.MissStreak)
        self.assertEqual(["standard", "standard"], self.b.ActionPoints)

    def test_two_shared_targets_and_permutations(self):
        """Price four openings, preserving target orientation and exact ties when both can shoot Y."""
        a = self.s.caches[1].AvailableActions[0].AvailableTargets
        b = self.s.caches[2].AvailableActions[0].AvailableTargets
        b.append(a[1])
        self.assertTrue(self.scan())
        self.assertTrue(self.offers.ComparePair(21, 22))
        self.assertEqual((False, 0, 0, 0, 0), self.recommend())
        self.s.second.tables[22] = regen.shot_table(60)
        self.assertTrue(self.scan())
        with patch.object(self.reader, "EstimateConditionalFollowUp",
                          wraps=self.reader.EstimateConditionalFollowUp) as estimates:
            self.assertTrue(self.offers.ComparePair(21, 22))
            self.assertEqual(12, estimates.call_count)
        keys = [(actor_id, target, mode) for actor_id in (1, 2) for target in (21, 22)
                for mode in ("focus", "split", "flexible")]
        prices = {key: self.plan(*key) for key in keys}
        self.assertTrue(all(v[0] for v in prices.values()))
        self.assertAlmostEqual(.98, prices[2, 22, "flexible"][2])
        self.assertAlmostEqual(.48, prices[2, 22, "flexible"][1])
        winner = self.recommend()
        self.assertEqual((True, 1, 11, 22), winner[:4])
        a.reverse()
        b.reverse()
        self.assertTrue(self.offers.Scan(self.s.frame, self.b, self.a))
        self.assertTrue(self.offers.ComparePair(22, 21))
        self.assertEqual(winner[:4], self.recommend()[:4])
        self.assertAlmostEqual(winner[4], self.recommend()[4])
        for key, (ok, x, y, loss, risk, score) in prices.items():
            reverse = self.plan(*key)
            self.assertEqual(ok, reverse[0])
            for expected, value in zip((y, x, loss, risk, score), reverse[1:], strict=True):
                self.assertAlmostEqual(expected, value)

    def test_regeneration_changes_reply_with_observed_damage(self):
        """At 9 HP and heal 2, switch after 3 damage but focus after 4 or 5 before seeing A's roll."""
        _, tick = self.install_regeneration(9)
        self.s.first.tables[21] = self.s.second.tables[21] = regen.shot_table(100)
        self.s.first.tables[22] = regen.shot_table(40)
        self.assertTrue(self.scan())
        self.assertTrue(self.offers.ComparePair(21, 22))
        focus, split, flexible = (self.plan(2, 21, mode) for mode in ("focus", "split", "flexible"))
        self.assertAlmostEqual(59 / 9, focus[3])
        self.assertAlmostEqual(3.2, split[3])
        self.assertAlmostEqual(1 / 3, flexible[1])
        self.assertAlmostEqual(.4 / 3, flexible[2])
        self.assertAlmostEqual((2.2 + 20 / 3 + 8) / 3, flexible[3])
        self.assertGreater(flexible[5], max(focus[5], split[5]))
        self.assertEqual((True, 2, 12, 21), self.recommend()[:4])
        self.assertAlmostEqual(1.2, self.recommend()[4])
        tick.assert_not_called()

    def test_cover_changes_order_without_changing_accuracy(self):
        """X sees A in the open. B opens on X, leaving A a choice after B's outcome."""
        self.cover.update({(12, 1): 2, (12, 2): 2, (11, 2): 1})
        self.assertTrue(self.scan())
        self.assertTrue(self.offers.ComparePair(21, 22))
        self.assertEqual([30, 10, 3, 3], [self.offers.Exposure(a, e) for e in (21, 22) for a in (1, 2)])
        self.assertEqual(-1, self.offers.Exposure(1, 99))
        self.assertEqual(-1, self.offers.Exposure(99, 21))
        self.assertEqual((True, 2, 12, 21), self.recommend()[:4])
        self.assertAlmostEqual(3.7555, self.recommend()[4])
        _, x, y, _, risk, _ = self.plan(2, 21)
        self.assertAlmostEqual(.99, x)
        self.assertAlmostEqual(.68, y)
        self.assertAlmostEqual(.01 * 26 + .32 * 2.6, risk)
        self.assertAlmostEqual(.8225, self.plan(1, 22)[1])
        self.assertAlmostEqual(.85, self.plan(1, 22)[2])

    def test_risk_sources_and_score(self):
        """Reuse reach and capability weights, bound risk, and never sum two shots from one enemy."""
        api = self.offers
        self.assertTrue(self.scan())
        self.x.IsMeleeOnly = lambda: True
        self.assertTrue(api.CaptureRisks(21, 22))
        self.world.mission.GetMeleeThreatReach.assert_called_once_with(self.x)
        self.world.mission.GetMeleeThreatReach.return_value = -1
        self.assertFalse(api.ReadRisk(21, self.a, self.b, NS()))
        with patch.object(self.y, "Abilities", UCArray([ref(77)] * 129)):
            self.assertFalse(api.ReadRisk(22, self.a, self.b, NS()))
        self.world.knowledge.TargetThreat.return_value = 1.5
        self.y.TileLocation = 3
        with patch.object(self.world.knowledge, "TargetStatusWeight", return_value=1.5):
            self.assertTrue(api.ReadRisk(22, self.a, self.b, self.world.store.RiskY))
        self.assertEqual(1.5, self.world.store.RiskY.Weight)
        result = NS(KillX=1, KillY=0, Loss=3)
        api.ScoreOutcome(result)
        self.assertAlmostEqual(58.5, result.Risk)
        self.assertAlmostEqual(4.5, result.Score)
        self.assertTrue(result.bAvailable)
        self.y.TileLocation = -1
        self.assertFalse(api.CaptureRisks(22, 21))
        self.a.TileLocation = -1
        self.assertFalse(api.CaptureRisks(21, 22))

    def test_one_reply_and_private_policy_copy(self):
        """Unavailable alternatives never enter an order, even after evaluating both fixed policies."""
        api = self.offers
        self.assertTrue(self.scan())
        self.assertTrue(api.CaptureRisks(21, 22))
        x, y, b = self.world.store.Offers
        inputs = reply_inputs()
        self.assertFalse(api.ReadReplies(b, x, y, False, False, inputs))
        self.assertFalse(api.ReadReplies(b, y, x, True, True, inputs))
        self.assertTrue(api.ReadReplies(b, x, y, True, True, inputs))
        self.assertEqual((80, 80, 95), (inputs.Opening, inputs.HitSame, inputs.MissSame))
        self.assertAlmostEqual(.85, inputs.KillHit)
        self.assertAlmostEqual(.95, inputs.KillMiss)
        original = vars(inputs).copy()
        self.assertFalse(api.PricePolicy(b, inputs, False, False, NS()))
        for focus, split in ((True, False), (False, True)):
            self.assertTrue(api.PricePolicy(b, inputs, focus, split, NS()))
            self.assertEqual(original, vars(inputs))
        ok, kx, ky, loss = api.EvaluateReplies(b, inputs, 1, 1, 9, 9, 9)
        self.assertEqual((ok, kx, ky, loss), self.estimate())
        self.assertFalse(api.PriceOpening(b, -2, 1))
        self.assertFalse(api.PriceOpening(b, -1, -1))
        self.assertTrue(api.PriceOpening(x, 2, -1))
        self.assertFalse(self.plan(1, 21, "split")[0])
        api.ClearComparison()
        self.assertFalse(self.world.store.Plans)
        self.assertEqual(0, self.world.store.RiskX.TargetID)
        self.assertTrue(api.CaptureRisks(21, 22))
        self.assertTrue(api.PriceOpenings())
        self.assertEqual(3, len(self.world.store.Plans))

    def test_completeness_and_rejected_comparison(self):
        """Reject a third target, unpriced or insufficient links and a failed final price."""
        api = self.offers
        self.assertTrue(self.scan())
        self.assertTrue(api.ReadyPair(21, 22))
        self.assertFalse(api.ReadyPair(21, 21))
        self.assertFalse(api.ReadyPair(21, 23))
        self.assertFalse(api.ComparePair(21, 23))
        self.assertEqual("pair/links/0/0/0/0", api.FailureDetail())
        self.assertTrue(api.ComparePair(21, 22))
        self.assertEqual("", api.FailureDetail())
        original = api.PriceOpening

        def fail_third(*args):
            """Let the first two plans reach storage before the last opening fails."""
            if len(self.world.store.Plans) == 2:
                return False
            return original(*args)

        with patch.dict(api.PriceOpenings.__globals__, PriceOpening=fail_third):
            self.assertFalse(api.ComparePair(21, 22))
        self.assertEqual("pair/policies/0/0/0/0", api.FailureDetail())
        self.assertFalse(self.world.store.Plans)
        self.assertEqual((False, 0, 0, 0, 0), self.recommend())
        self.assertEqual(-1, api.Exposure(1, 21))
        self.assertEqual((False, 0, 0, 0, 0, 0), self.plan(1, 22))
        self.s.first.tables[22].ResultTable[:4] = [75, 10, 0, 15]
        self.assertTrue(self.scan())
        self.assertEqual("unpriced", api.OfferStatus(1, 22))
        self.assertFalse(api.ComparePair(21, 22))
        a = self.s.caches[1].AvailableActions[0].AvailableTargets
        a.pop()
        self.assertTrue(self.scan())
        self.assertFalse(api.ComparePair(21, 22))
        self.s.objects[23] = enemy(23)
        self.visible.append(ref(23))
        self.s.first.tables[22] = self.s.first.tables[23] = regen.shot_table(70)
        a.extend([NS(PrimaryTarget=ref(i), AdditionalTargets=UCArray()) for i in (22, 23)])
        self.assertTrue(self.scan())
        self.assertFalse(api.ComparePair(21, 22))
        del self.s.caches[1]
        self.assertFalse(self.scan())
        self.assertEqual("unknown", api.OfferStatus(1, 22))
        self.assertFalse(api.ComparePair(21, 22))

    def test_comparison_epoch_and_close_scores(self):
        """Invalidate plans after a scan or rollback, and apply tolerance only to the actual top two."""
        api = self.offers
        self.assertTrue(self.scan())
        self.assertTrue(api.ComparePair(21, 22))
        plans = self.world.store.Plans
        for plan, score in zip(plans, (1, 1.0008, 1.0016), strict=True):
            plan.Flexible.Score = score
        self.assertEqual((False, 0, 0, 0, 0), self.recommend())
        plans.reverse()
        self.assertEqual((False, 0, 0, 0, 0), self.recommend())
        self.assertTrue(self.scan())
        self.assertFalse(self.recommend()[0])
        with patch.object(self.world.history, "GetCurrentHistoryIndex", side_effect=[7, 8]):
            self.assertFalse(api.ComparePair(21, 22))
        self.assertFalse(plans)
        self.assertTrue(self.scan())
        self.assertTrue(api.ComparePair(21, 22))
        with patch.object(self.world.history, "GetGameStateFromHistory", return_value=Mock(HistoryIndex=7)):
            self.assertFalse(self.recommend()[0])
        self.assertFalse(plans)
        self.assertFalse(self.plan(1, 22)[0])

    def test_from_native_offers_to_conditional_choice(self):
        """Use a real cache scan, spending projection, both previews and all estimators through 9E."""
        self.assertTrue(self.scan())
        self.assertEqual("missing", self.offers.OfferStatus(2, 22))
        self.assertEqual("ready", self.offers.OfferStatus(1, 22))
        ok, x, y, loss = self.estimate()
        self.assertTrue(ok)
        for expected, value in zip((.99, .68, 5.01), (x, y, loss), strict=True):
            self.assertAlmostEqual(expected, value)

        self.assertEqual((ok, x, y, loss), self.estimate())
        self.assertEqual(2, self.world.rules.GetGameRulesCache_Unit.call_count)
        for ability, ids in ((self.s.first, [21, 22]), (self.s.second, [21])):
            ability.CanActivateAbility.assert_called_once()
            self.assertEqual(ids, [c.args[0].PrimaryTarget.ObjectID for c in ability.GetShotBreakdown.call_args_list])
            self.assertEqual(ids, [c.args[0].ObjectID for c in ability.GetDamagePreview.call_args_list])
        self.assertEqual(["standard", "standard"], self.a.ActionPoints)
        self.assertEqual(0, self.s.player.MissStreak)

    def test_order_and_exclusivity(self):
        """Swap actors, actions and target arrays. Preserve an alternative even if it cannot be priced."""
        a, b = self.s.caches[1], self.s.caches[2]
        a.AvailableActions[0].AvailableTargets.reverse()
        self.a.Abilities.append(ref(55))
        self.s.objects[55] = regen.aim_shot(55, 1)
        a.AvailableActions.insert(0, NS(AbilityObjectRef=ref(55), AvailableCode="AA_CannotAfford_Ammo"))
        self.assertTrue(self.offers.Scan(self.s.frame, self.b, self.a))
        ids = UCArray([99])
        self.assertTrue(self.offers.ListTargets(1, ids))
        self.assertCountEqual([21, 22], ids)
        self.assertTrue(self.offers.ListTargets(2, ids))
        self.assertEqual([21], ids)
        self.assertAlmostEqual(.99, self.estimate()[1])
        self.assertEqual("missing", self.offers.OfferStatus(2, 22))
        b.AvailableActions[0].AvailableTargets.append(a.AvailableActions[1].AvailableTargets[0])
        self.assertTrue(self.scan())
        self.assertEqual("ready", self.offers.OfferStatus(2, 22))
        self.s.second.tables[22].ResultTable[:4] = [75, 10, 0, 15]
        self.assertTrue(self.scan())
        self.assertEqual("unpriced", self.offers.OfferStatus(2, 22))
        self.assertTrue(self.offers.ListTargets(2, ids))
        self.assertCountEqual([21, 22], ids)
        self.assertEqual((False, 0, 0, 0), self.estimate())

    def test_clear_and_missing_offer(self):
        """A missing Y or an empty native cache never reuses a previous price."""
        self.assertTrue(self.scan())
        self.s.caches[1].AvailableActions[0].AvailableTargets.pop()
        self.assertTrue(self.scan())
        self.assertEqual(-1, self.offers.FindOffer(1, 22))
        self.assertEqual((False, 0, 0, 0), self.estimate())
        del self.s.caches[2]
        self.assertFalse(self.scan())
        self.assertEqual("scan/cache/2/0/0/0", self.offers.FailureDetail())
        self.assertEqual("unknown", self.offers.OfferStatus(2, 22))
        self.assertFalse(self.world.store.Offers)
        ids = UCArray([22])
        self.assertFalse(self.offers.ListTargets(2, ids))
        self.assertEqual([], ids)

    def test_current(self):
        """A changed frame at the same index discards the snapshot, even after rollback."""
        self.assertTrue(self.scan())
        self.assertTrue(self.offers.Current())
        with patch.object(self.world.history, "GetGameStateFromHistory", return_value=Mock(HistoryIndex=7)):
            self.assertFalse(self.offers.Current())
        self.assertEqual("unknown", self.offers.OfferStatus(1, 21))
        self.assertEqual((False, 0, 0, 0), self.estimate())
        with patch.object(self.world.rules, "GetCachedUnitActionPlayerRef", return_value=ref(8)):
            self.assertFalse(self.scan())

    def test_first_block_survives_cleanup_only_for_this_scan(self):
        """Keep the original veto through a later stale cache and clear it before the next scan."""
        api = self.offers
        with patch.object(self.x, "IsImmuneToDamage", lambda *_: True), patch.object(
                self.s.caches[2], "LastUpdateHistoryIndex", 6):
            self.assertFalse(self.scan())
            self.assertEqual([], self.world.store.Offers)
            self.assertEqual("shot/immunity/1/11/31/21", api.FailureDetail())
        self.assertTrue(self.scan())
        self.assertEqual("", api.FailureDetail())
        self.assertFalse(api.BlockScan("scan", "target", 2, 12, 32, -1))
        self.assertEqual("scan/target/2/12/32/0", api.FailureDetail())
        self.assertTrue(self.scan())
        self.assertTrue(api.ComparePair(21, 22))
        self.assertEqual("", api.FailureDetail())

    def test_source_and_snapshot_rejections(self):
        """Name the failed constraint without retrying suppressed reads or inventing a weapon."""
        api, ability = self.offers, self.s.first
        self.assertTrue(self.scan())
        self.assertEqual("actor_effect", api.SourceBlock(self.a, ability, ability.GetMyTemplate(), False))
        self.assertEqual("weapon_link", api.WeaponBlock(self.a, ability, None))
        self.assertEqual("weapon_missing", api.ReadPrice(self.a, self.x, None, None, NS()))
        self.assertEqual("", api.SourceBlock(self.a, ability, ability.GetMyTemplate(), True))
        self.world.rules.GetGameRulesCache_Unit.reset_mock()
        self.assertFalse(api.ReadActors(self.a, self.b, UCArray([ref(21)] * 129), False))
        self.world.rules.GetGameRulesCache_Unit.assert_not_called()
        self.assertEqual("scan/visible_limit/0/0/0/0", api.FailureDetail())
        with patch.object(self.x.GetArmorMitigationForUnitFlag, "return_value", -1):
            self.assertTrue(self.scan())
            self.assertFalse(api.ComparePair(21, 22))
            self.assertEqual("shot/defense/1/11/31/21", api.FailureDetail())

    def test_cache_difference_and_recovery(self):
        """Keep two independent counts and witnesses. An incomplete list must never fund a split."""
        cache = self.s.caches[self.b.ObjectID]
        self.b.Abilities.append(ref(71))
        self.assertFalse(self.scan())
        self.assertIn("cache_count/2/0/0/0 cache_lists=2/1/71/0", self.offers.FailureDetail())
        self.b.Abilities.pop()
        self.assertTrue(self.scan())
        self.assertEqual("", self.offers.FailureDetail())
        cache.AvailableActions.append(NS(AbilityObjectRef=ref(72)))
        self.assertFalse(self.scan())
        self.assertTrue(self.offers.FailureDetail().endswith("cache_lists=1/2/0/72"))

    def test_verified_passive_child(self):
        """One proven passive subsystem is harmless. Active, foreign or incomplete rows still block."""
        soldier = self.b
        cache = self.s.caches[soldier.ObjectID]
        soldier.ComponentObjectIds = UCArray([83])
        child = NS(ObjectID=83, bRemoved=False, m_bSubsystem=True, OwningObjectId=soldier.ObjectID,
                   Abilities=UCArray([ref(84)]))
        ability = NS(ObjectID=84, bRemoved=False, GetMyTemplate=NS, IsAbilityInputTriggered=lambda: False,
                     OwnerStateObject=ref(83))
        self.s.objects.update({83: child, 84: ability})
        extra = NS(AbilityObjectRef=ref(84), bInputTriggered=False)
        cache.AvailableActions.append(extra)
        self.assertTrue(self.scan())
        self.assertTrue(self.offers.ComparePair(21, 22))
        for obj, attr, value in ((extra, 'bInputTriggered', True), (ability, 'IsAbilityInputTriggered', lambda: True),
                                 (child, 'OwningObjectId', 99), (child, 'm_bSubsystem', False)):
            with self.subTest(attr=attr), patch.object(obj, attr, value):
                self.assertFalse(self.scan())
        cache.AvailableActions.append(extra)
        self.assertFalse(self.scan())

    def test_partial_scan(self):
        """Reject wrong owner, missing links, wrong epoch, duplicates and over-budget lists."""
        cache = self.s.caches[2]
        action = cache.AvailableActions[0]
        for obj, field, value in (
                (cache, "UnitObjectRef", ref(1)), (cache, "LastUpdateHistoryIndex", 6),
                (cache, "AvailableActions", UCArray()), (self.s.second, "OwnerStateObject", ref(1)),
                (self.b, "GetAssociatedPlayerID", lambda: 5), (self.b, "Abilities", UCArray([ref(77)])),
                (self.b, "Abilities", UCArray([ref(12)]*129)), (action, "AvailableCode", "AA_UnknownError"),
                (action, "bFreeAim", True), (action, "bInputTriggered", False),
                (action, "AvailableTargets", UCArray()), (action, "AvailableTargets", UCArray(action.AvailableTargets*17))):
            with self.subTest(field=field), patch.object(obj, field, value):
                self.assertFalse(self.scan())
                self.assertEqual("unknown", self.offers.OfferStatus(2, 22))
        self.b.Abilities.append(ref(12))
        cache.AvailableActions.append(action)
        self.assertFalse(self.scan())

    def test_target_legality(self):
        """No full-intel or stale availability shortcut to an attack on a target."""
        with patch.object(self, "visible", [ref(21)]):
            self.assertFalse(self.scan())
        for obj, field, value in (
                (self.x, "IsMindControlled", lambda: True), (self.x, "IsCivilian", lambda: True),
                (self.b, "IsEnemyUnit", lambda _: False), (self.x, "FindAbility", lambda _: ref(85)),
                (self.s.second, "CanActivateAbility", lambda _: "AA_CannotAfford_Ammo"),
                (self.s.second.GetMyTemplate(), "CheckTargetConditions", lambda *_: "AA_NotVisible")):
            with self.subTest(field=field), patch.object(obj, field, value):
                self.assertFalse(self.scan())
        self.s.caches[2].AvailableActions[0].AvailableTargets[0].AdditionalTargets.append(ref(22))
        self.assertTrue(self.scan())
        self.assertEqual("unpriced", self.offers.OfferStatus(2, 21))

    def test_duplicate_link(self):
        """A duplicated link invalidates the cache without a second preview of the same shot."""
        action = self.s.caches[1].AvailableActions[0]
        action.AvailableTargets.append(action.AvailableTargets[0])
        self.assertFalse(self.scan())
        self.assertEqual(2, self.s.first.GetShotBreakdown.call_count)
        self.assertEqual("unknown", self.offers.OfferStatus(1, 21))
        self.assertEqual((False, 0, 0, 0), self.estimate())

    def test_readers_and_ambiguous_offers(self):
        """Check individual readers and preserve two distinct abilities aimed at one target."""
        api, rows = self.offers, self.world.store.Offers
        self.assertTrue(self.scan())
        visible = UCArray(self.visible)
        action = self.s.caches[2].AvailableActions[0]
        rows.clear()
        with patch.object(action, "AvailableCode", "AA_NoTargets"):
            self.assertTrue(api.ReadAction(self.b, action, visible, True))
            self.assertFalse(rows)
            with patch.object(self.s.second, "OwnerStateObject", ref(1)):
                self.assertFalse(api.ReadAction(self.b, action, visible, True))
        self.assertTrue(api.ReadSoldier(self.b, visible))
        self.assertEqual(0, api.FindOffer(2, 21))
        other = regen.aim_shot(56, 2)
        other.SourceWeapon = ref(0)
        other.GetMyTemplate().CheckTargetConditions = self.s.second.GetMyTemplate().CheckTargetConditions
        other_action = copy(action)
        other_action.AbilityObjectRef = ref(56)
        self.assertTrue(api.AddOffer(self.b, other, None, other_action, 0, visible))
        self.assertEqual(-2, api.FindOffer(2, 21))
        self.assertEqual("unpriced", api.OfferStatus(2, 21))
        api.ClearOffers()
        self.assertFalse(rows)
        self.assertIsNone(self.world.store.Frame)
        self.assertEqual(-1, self.world.store.HistoryIndex)

    def test_price_read_and_reuse(self):
        """Reject immunity before preview and price Y once if both follow-up chances coincide."""
        self.s.level = 3
        self.assertTrue(self.scan())
        api = self.offers
        x, y, b = self.world.store.Offers
        target = self.s.caches[2].AvailableActions[0].AvailableTargets[0]
        weapon = self.s.second.GetSourceWeapon().GetMyTemplate()
        with patch.object(self.x, "IsImmuneToDamage", return_value=True):
            self.assertEqual("immunity", api.ReadPrice(self.b, self.x, weapon, target, NS(Heal=0)))
        self.s.second.GetShotBreakdown.assert_called_once()
        ok, kill, loss = api.PriceAlternative(y, 85, 9, 9)
        self.assertTrue(ok)
        self.assertAlmostEqual(.85, kill)
        self.assertAlmostEqual(2.55, loss)
        price = Mock(wraps=api.PriceAlternative)
        with patch.dict(api.ReadReplies.__globals__, PriceAlternative=price):
            ok, kx, ky, loss = api.PriceChoice(b, x, y, 1, 1, 9, 9, 9)
            self.assertTrue(ok)
            price.assert_called_once()
            for expected, value in zip((.8, .85, 4.95), (kx, ky, loss), strict=True):
                self.assertAlmostEqual(expected, value)
            with patch.object(x, "Shield", 1):
                self.assertFalse(api.PriceChoice(b, x, y, 1, 1, 9, 9, 9)[0])
            with patch.object(y, "Ability", b.Ability):
                self.assertFalse(api.PriceChoice(b, x, y, 1, 1, 9, 9, 9)[0])
            price.assert_called_once()

    def test_ends_action(self):
        """Require a paid final shot and preserve all current points."""
        check = self.offers.EndsAction
        cost = self.s.first.GetMyTemplate().AbilityCosts[0]
        self.assertTrue(check(self.a, self.s.first))
        self.assertEqual("", self.offers.FinalShotBlock(self.a, self.s.first))
        for field, value, reason in (("bFreeCost", True, "free_cost"),
                                     ("ConsumeAllPoints", lambda *_: False, "ap_remaining"),
                                     ("GetPointCost", lambda *_: 3, "ap_projection"), ("Class", "Other", "cost_shape")):
            with patch.object(cost, field, value):
                self.assertFalse(check(self.a, self.s.first))
                self.assertEqual(reason, self.offers.FinalShotBlock(self.a, self.s.first))
        self.a.perks.add("DeathFromAbove")
        self.assertFalse(check(self.a, self.s.first))
        self.assertEqual(["standard", "standard"], self.a.ActionPoints)

    def test_ordinary_effects(self):
        """Require inactive prerequisites for both Holo effects, Shredder and Stiletto rounds."""
        template = self.s.first.GetMyTemplate()
        check = self.offers.OrdinaryEffects
        self.assertTrue(check(self.a, template))
        for perk in ("HoloTargeting", "ChosenHoloTargeting", "Shredder"):
            self.a.perks.add(perk)
            self.assertFalse(check(self.a, template))
            self.a.perks.clear()
        with patch.object(self.a, "IsUnitAffectedByEffectName", return_value=True):
            self.assertFalse(check(self.a, template))
        holo, _, hit, stock, knock, bleed = template.AbilityTargetEffects
        for rider in (holo, knock, bleed):
            self.assertTrue(self.offers.InactiveRider(self.a, rider))
        self.assertFalse(self.offers.InactiveRider(self.a, hit))
        for obj, field, value in ((holo, "TargetConditions", UCArray()), (knock, "OnlyOnDeath", False),
                                  (bleed, "EffectName", "Other"), (hit, "bIgnoreArmor", True),
                                  (hit, "bBypassShields", True), (hit, "bApplyOnMiss", True),
                                  (hit.EffectDamageValue, "PlusOne", 20), (stock.EffectDamageValue, "Shred", 1)):
            with self.subTest(field=field), patch.object(obj, field, value):
                self.assertFalse(check(self.a, template))
        template.AbilityTargetEffects.append(hit)
        self.assertFalse(check(self.a, template))

    def test_upgrade_contract(self):
        """A scope is harmless. Reject a stock, unknown name, bonus damage, free kill or free action."""
        item = self.s.second.GetSourceWeapon()
        item.upgrades.append("AimUpgrade_Bsc")
        self.assertFalse(self.offers.SafeUpgrades(item))
        upgrade = NS(DataName="AimUpgrade_Bsc", BonusDamage=miss.damage(0, ""), BonusAbilities=UCArray(),
                     FreeKillFn=None, FreeFireCostFn=None)
        self.world.manager.FindItemTemplate.return_value = upgrade
        self.assertTrue(self.offers.SafeUpgrades(item))
        self.assertTrue(self.scan())
        self.assertTrue(self.estimate()[0])
        callback = Mock(side_effect=AssertionError("upgrade must not run"))
        for field, value in (("FreeKillFn", callback), ("FreeFireCostFn", callback),
                             ("BonusAbilities", UCArray(["Unknown"])), ("DataName", "Wrong")):
            with patch.object(upgrade, field, value):
                self.assertFalse(self.offers.SafeUpgrades(item))
        item.upgrades[0] = upgrade.DataName = "MissDamageUpgrade_Bsc"
        upgrade.BonusDamage = miss.damage(1)
        self.assertTrue(self.scan())
        self.assertEqual("unpriced", self.offers.OfferStatus(2, 21))
        self.assertEqual((False, 0, 0, 0), self.estimate())
        callback.assert_not_called()

    def test_weapon_binding_and_empty_part(self):
        """Resolve the actual carried weapon without hiding a second independent damage source."""
        item = self.s.first.GetSourceWeapon()
        weapon = item.GetMyTemplate()
        self.assertTrue(self.scan())
        self.assertIs(weapon, self.offers.CarriedWeapon(self.a, self.s.first))
        for obj, field, value in ((self.s.first, "SourceAmmo", ref(70)), (item, "HasLoadedAmmo", lambda: True),
                                  (item, "OwnerStateObject", ref(2)), (item, "InventorySlot", "backpack"),
                                  (self.a, "InventoryItems", UCArray()), (weapon, "ExtraDamage", UCArray([miss.damage(1)])),
                                  (weapon, "BonusWeaponEffects", UCArray([NS()])), (weapon.BaseDamage, "Shred", 1)):
            with self.subTest(field=field), patch.object(obj, field, value):
                self.assertIsNone(self.offers.CarriedWeapon(self.a, self.s.first))
        part = miss.damage(0, "")
        self.assertTrue(self.offers.EmptyPart(part))
        for field in ("Damage", "Spread", "PlusOne", "Shred", "Rupture", "Pierce", "Crit"):
            with patch.object(part, field, 1):
                self.assertFalse(self.offers.EmptyPart(part))

    def test_preview_and_pierce(self):
        """Compare pre-armor endpoints, combine piercing once and preserve the template."""
        check = self.reader.MatchesPreview
        part = self.s.second.GetSourceWeapon().GetMyTemplate().BaseDamage
        part.PlusOne, part.Pierce = 25, 1
        self.assertFalse(check(part, *bounds(3, 5, 1)))
        self.assertFalse(check(part, *bounds(3, 6, 2)))
        self.assertTrue(check(part, *bounds(3, 6, 1)))
        self.s.second.GetDamagePreview.return_value = bounds(3, 6, 1)
        self.b.stats["eStat_ArmorPiercing"] = 2
        self.x.GetArmorMitigationForUnitFlag.return_value = 3
        self.x.stats["eStat_ShieldHP"] = 1
        self.assertTrue(self.scan())
        row = self.world.store.Offers[self.offers.FindOffer(2, 21)]
        self.assertEqual((3, 25, 3, 1), (row.Part.Pierce, row.Part.PlusOne, row.Armor, row.Shield))
        self.assertEqual(1, part.Pierce)
        self.assertTrue(self.estimate()[0])
        self.s.second.GetDamagePreview.return_value = bounds(3, 5, 1)
        self.assertTrue(self.scan())
        self.assertEqual("unpriced", self.offers.OfferStatus(2, 21))

    def test_active_effect(self):
        """Never call a result-changing effect on either side or interpret a broken link as safe."""
        change = Mock(side_effect=AssertionError("no speculative callback"))
        for unit in (self.b, self.x):
            effect = NS(Class="X2Effect_Untouchable", ChangeHitResultForTarget=change)
            unit.AffectedByEffects.append(ref(55))
            self.s.objects[55] = attacks.effect_state(55, effect, target=unit.ObjectID)
            self.assertTrue(self.scan())
            self.assertFalse(self.offers.StableEffects(unit, unit is self.x))
            self.assertEqual((False, 0, 0, 0), self.estimate())
            del self.s.objects[55]
            self.assertFalse(self.offers.StableEffects(unit, unit is self.x))
            unit.AffectedByEffects.clear()
        change.assert_not_called()

    def install_regeneration(self, health):
        """Attach a known two-HP tick to X with no initial wounds."""
        tick = Mock(side_effect=AssertionError("no speculative tick"))
        effect = NS(Class="X2Effect_Regeneration", is_regen=True, HealAmount=2, WatchRule="begin",
                    bInfiniteDuration=True, bTickWhenApplied=False, bIgnorePlayerCheckOnTick=False,
                    bCanTickEveryAction=False, bRemoveWhenSourceDamaged=False, RegenerationTicked=tick,
                    EffectTickedFn=tick, EventToTriggerOnHeal="", ApplyOnTick=UCArray(), TickTriggers=UCArray(),
                    HealthRegeneratedName="", MaxHealAmount=0)
        state = attacks.effect_state(55, effect, source=21, target=21)
        state.ApplyEffectParameters.PlayerStateObjectRef = ref(8)
        self.s.objects[55] = state
        self.x.AffectedByEffects.append(ref(55))
        self.x.stats["eStat_HP"] = self.x.GetMaxStat.return_value = health
        return state, tick

    def test_regeneration_and_defense(self):
        """Only a certified self-owned tick may enter the projected loss."""
        state, tick = self.install_regeneration(10)
        self.assertTrue(self.scan())
        row = NS(Heal=99)
        self.assertTrue(self.offers.ReadDefense(self.x, row))
        self.assertEqual((10, 2), (row.Health, row.Heal))
        self.assertTrue(self.estimate()[0])
        state.ApplyEffectParameters.SourceStateObjectRef = ref(22)
        self.assertTrue(self.scan())
        self.assertEqual((False, 0, 0, 0), self.estimate())
        tick.assert_not_called()

    def test_stale_preview_and_recheck(self):
        """A history change while reading the last target or during the estimate invalidates the result."""
        self.assertTrue(self.scan())
        self.assertEqual((False, 0, 0, 0), self.offers.EstimateChoice(1, 1, 21, 22, 1, 1, 1, 1, 1))
        with patch.object(self.world.history, "GetCurrentHistoryIndex", side_effect=[7, 8]):
            self.assertEqual((False, 0, 0, 0), self.estimate())
        self.assertFalse(self.world.store.Offers)
        with patch.object(self.world.history, "GetCurrentHistoryIndex", side_effect=[7, 8]):
            self.assertFalse(self.scan())
        self.assertFalse(self.world.store.Offers)

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
    def test_stock_shot_contract(self):
        """Check why each stock effect in the positive fixture can leave the reply unchanged."""
        def sdk(name):
            """Use the stock UTF-8 encoding, including non-ASCII comments in the Chosen class."""
            root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame/Classes"
            return (root / (name + ".uc")).read_text(encoding="utf-8-sig")

        shot = function_body(sdk("X2Ability_WeaponCommon"), "Add_StandardShot")
        self.assertEqual(len(rifle_effects()) - 1, shot.count("Template.AddTargetEffect("))
        self.assertIn("AddStilettoRoundsEffect(Template)", shot)
        self.assertIn("default.WeaponUpgradeMissDamage", shot)
        for source, perk in (("X2Ability_Chosen", "ChosenHoloTargeting"),
                             ("X2Ability_GrenadierAbilitySet", "HoloTargeting")):
            holo = function_body(sdk(source), "HoloTargetEffect")
            self.assertIn(f"OwnerHasSoldierAbilities.AddItem('{perk}')", holo)
            self.assertEqual(1, holo.count("TargetConditions.AddItem("))
        bleed = function_body(sdk("X2StrategyElement_XpackDarkEvents"), "AddStilettoRoundsEffect")
        self.assertIn("AddRequireEffect('AdventStilettoRoundsEffect'", bleed)
        self.assertIn("OnlyOnDeath=true", sdk("X2Effect_Knockback"))
        shred = function_body(sdk("X2Effect_Shredder"), "GetBonusEffectDamageValue")
        self.assertIn("SourceUnit.HasSoldierAbility('Shredder')", shred)
        preview = function_body(sdk("X2Effect_ApplyWeaponDamage"), "GetDamagePreview")
        self.assertIn("AllowsShield += MaxDamagePreview.Damage", preview)

    @unittest.skipUnless(all(os.environ.get(key) for key in
                             ("APX_SDK_SOURCE_ROOT", "APX_GAME_CONFIG_ROOT", "APX_GAME_DLC_ROOT")),
                         "requires private SDK, weapon config and TLE")
    def test_rifle_config(self):
        """Derive the tested rifle and distinguish its installed upgrade from the TLE cannon's."""
        from test_unit_config import CONFIG
        path = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "TLE/Classes/X2Item_TLE_Weapons.uc"
        upgrades = Path(os.environ["APX_GAME_DLC_ROOT"]) / "TLE/Config/XComGameData_WeaponData.ini"
        if not path.is_file() or not upgrades.is_file():
            self.skipTest("TLE sources and loadouts are optional private inputs")
        rifle = function_body(path.read_text(encoding="utf-8-sig"), "CreateTLE1AssaultRifle")
        self.assertIn("class'X2Item_DefaultWeapons'.default.ASSAULTRIFLE_CONVENTIONAL_BASEDAMAGE", rifle)
        self.assertIn("Template.Abilities.AddItem('StandardShot')", rifle)
        data = CONFIG.IniDocument.read(Path(os.environ["APX_GAME_CONFIG_ROOT"]) / "DefaultGameData_WeaponData.ini")
        base, = data.entries("XComGame.X2Item_DefaultWeapons", "AssaultRifle_Conventional_BaseDamage")
        self.assertEqual(vars(weapon_damage()), {"Rupture": 0, **base["value"]})
        tle = CONFIG.IniDocument.read(upgrades)
        for key, name in (("TLE1AssaultRifleUpgrades", "AimUpgrade_Bsc"), ("TLE1CannonUpgrades", "MissDamageUpgrade_Bsc")):
            self.assertEqual([name], [row["value"] for row in tle.entries("TLE.X2Item_TLE_Weapons", key)])
