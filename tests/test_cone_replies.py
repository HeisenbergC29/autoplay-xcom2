"""#514. Execute the UC contact reader, reach, cone and route checks on WOTC API doubles."""
from copy import copy
from itertools import permutations, product
from math import hypot
import os
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_melee_replies_v129 as melee
import test_poison_exit_comparison as reach
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_shield_miss_damage import take_damage
from test_ui_gating import CLASSES, CHECKS, function_body
from uc_math import load_uc_function

SOURCE = CHECKS.without_comments((CLASSES / "APX_ConeReplies.uc").read_text())
FIELDS = "History Frame Victim AssessedTile OriginScan HistoryIndex PlayerID Health Shield Armor Contacts Hits bReady " \
         "FirstGate RejectedUnit RejectedObject Missing Outside Standing Approaching OrdinaryHigh CriticalLow RawLow RawHigh LossLow LossHigh ShieldLow ShieldHigh"
tile, ref = melee.tile, melee.ref


def compile_cones():
    """Adapt UC local defaults, loops and stock out parameters, keeping the production control flow."""
    methods = {}
    for name, args in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\(([^)]*)\)", SOURCE, re.S):
        params = ",".join(arg.split()[-1] for arg in args.split(",") if arg.strip())
        body = function_body(SOURCE, name)
        body = re.sub(r"class'(\w+)'\.static\.", r"\1.", body)
        body = re.sub(r"class'(\w+)'", r"'\1'", body)
        body = body.replace("local X2WeaponTemplate Weapon;", "Weapon=none;")
        body = body.replace("local XComGameState_Unit Enemy;", "Enemy=none;")
        body = body.replace("local ConeHit Hit;", "Hit=NS();")
        if name == "StrikeAt":
            body = re.sub(r"return ([^;]+);", r"return (\1,Enemy,Weapon,Position);", body)
        body = body.replace("for (Mask = 1; Mask < Loss.Length; ++Mask)", "for Mask in range(1, Loss.Length)")
        body = body.replace("for (Index = 0; Index < Hits.Length; ++Index)", "for Index in range(Hits.Length)")
        body = body.replace("Reach = APX_MissionPlanner.GetMeleeThreatReach(Enemy, Ability, OuterTiles, MoveAP);",
                            "Reach,Ability,OuterTiles,MoveAP = APX_MissionPlanner.GetMeleeThreatReach(Enemy);")
        body = re.sub(r"if \(!APX_MeleeReplies.ConeDamage\((.*?), Weapon,\s*Hit.Low, Hit.High, Hit.Pierce\)\)",
                      r"ok,Hit.Low,Hit.High,Hit.Pierce = APX_MeleeReplies.ConeDamage(\1,Weapon,0,0,0); if (!ok)", body)
        methods[name] = compile_fragment(name, params, "global " + ",".join(FIELDS.split()) + ";" + body, {}).__code__
    return methods


def brute_force(rows, hp, shield, armor):
    """Enumerate all attack orders and endpoints using the independent SDK damage split from #510."""
    totals = []
    for order in permutations(rows):
        for rolls in product(*[(r.Low, r.High) for r in order]):
            remaining, life = shield, hp
            for damage, row in zip(rolls, order):
                _, lost, spent = take_damage(damage, armor, row.Pierce, remaining, life)
                remaining -= spent
                life -= lost
            totals.append(hp - life)
    return min(totals), max(totals)


def component(amount=3, bonus=50, pierce=0):
    """One simple melee component, retaining a critical bonus outside the ordinary range."""
    part = melee.part(amount, plus=bonus, pierce=pierce)
    vars(part).update(DamageType="Melee", Crit=2, Shred=0, Rupture=0, Tag="", BonusDamageInfo=UCArray())
    return part


class ConeTests(unittest.TestCase):
    """Reuse the last-soldier route and flank doubles without inheriting their test suites."""

    @classmethod
    def setUpClass(cls):
        """Compile the new reader once and share the existing reach and shield adapters."""
        cls.methods = compile_cones()
        other = reach.PoisonExitTests()
        other.setUp()
        cls.reach_code = other.env["GetMeleeThreatReach"].__code__
        cls.damage = staticmethod(load_uc_function(CLASSES / "APX_BindMiss.uc", "PostShieldDamage"))
        squad = (CLASSES / "APX_SquadPlanner.uc").read_text()
        combat = (CLASSES / "APX_CombatPlanner.uc").read_text()
        cls.local = staticmethod(compile_fragment("IsLocalSoldier", "UnitState,PlayerID",
                                                 function_body(squad, "IsLocalSoldier"), dict(eTeam_XCom="XCom")))
        cls.hostile = staticmethod(compile_fragment("IsVisibleHostile", "SourceUnit,TargetUnit,VisibleEnemies",
                                                   function_body(combat, "IsVisibleHostile"), dict(INDEX_NONE=-1)))

    def setUp(self):
        """Install the actual D15 positions in a four-soldier history with a fresh visible list."""
        self.f = f = melee.ReplyTests()
        f.setUp()
        f.combat.IsVisibleHostile = self.hostile
        self.frame = Mock(HistoryIndex=7)
        self.history = f.f.history
        self.history.GetGameStateFromHistory = lambda i: self.frame if i == 7 else None
        self.objects = f.f.objects
        self.victim = f.soldier
        self.stats = {"hp": 5, "shield": 0}
        vars(self.victim).update(ObjectID=63480, TileLocation=tile(26, 13, 5), bRemoved=False,
                                 GetAssociatedPlayerID=lambda:77, GetTeam=lambda:"XCom", IsAlive=lambda:True,
                                 IsIncapacitated=lambda:False, IsCivilian=lambda:False, bRemovedFromPlay=False,
                                 GetMyTemplate=lambda:NS(bIsCosmetic=False), IsEnemyUnit=lambda enemy:enemy.hostile,
                                 IsMindControlled=lambda:False, IsConcealed=lambda:False,
                                 AffectedByEffects=UCArray(), GetCurrentStat=self.stats.__getitem__,
                                 GetRupturedValue=lambda:0, GetMaxStat=lambda _:12, IsImmuneToDamage=lambda _:False)
        self.objects[self.victim.ObjectID] = self.victim
        for key in (63474, 63468, 63486):
            self.objects[key] = NS(**(vars(self.victim) | dict(ObjectID=key)))
        self.a = self.foe(63506, 27, 13, 5)
        self.b = self.foe(63507, 23, 13, 5)
        self.rules = NS(GetLocalClientPlayerObjectID=lambda:77, GetCachedUnitActionPlayerRef=lambda:ref(77))
        self.f.world.GetPositionFromTileCoordinates = lambda pos:pos
        self.f.plan.PoisonApproachCache = Mock(side_effect=lambda enemy:enemy.cache)
        self.calls = Mock(wraps=self.history.GetGameStateForObjectID)
        self.history.GetGameStateForObjectID = self.calls

    def foe(self, key, x, y, z):
        """Construct one installed one-AP melee cone with an effect shared by both target lists."""
        enemy = self.f.foe(key, x, damage=3, mobility=14)
        enemy.TileLocation.Y, enemy.TileLocation.Z = y, z
        enemy.bRemoved = False
        vars(enemy).update(IsAlive=lambda:True, IsIncapacitated=lambda:False, IsCivilian=lambda:False,
                           GetMyTemplate=lambda:NS(bIsCosmetic=False), GetMyTemplateName=lambda:"Faceless")
        enemy.AffectedByEffects = UCArray()
        attack = enemy.strike
        attack.SourceAmmo = ref(0)
        attack.GetSourceWeapon = Mock(side_effect=lambda:self.objects.get(attack.SourceWeapon.ObjectID))
        attack.hit.EffectDamageValue = component()
        attack.hit.DamageTypes, attack.hit.bApplyOnMiss = UCArray(), False
        template = attack.GetMyTemplate()
        template.AbilityCosts[0].GetPointCost = Mock(return_value=1)
        aim = template.AbilityToHitCalc
        # Ordinary-only fixtures keep their original isolation of the shield model.
        aim.bAllowCrit = aim.bHitsAreCrits = False
        aim.Class = "X2AbilityToHitCalc_StandardMelee"
        aim.IsA = lambda kind:kind == aim.Class
        cursor = template.AbilityTargetStyle
        cursor.FixedAbilityRange, cursor.GetCursorRangeMeters = 288, lambda _:288
        enemy.cone = template.AbilityMultiTargetStyle
        vars(enemy.cone).update(GetHitRange=Mock(return_value=96*hypot(3, 2.5)), GetConeLength=lambda _:288,
                                GetConeEndDiameter=lambda _:480,
                                GetCollisionValidTilesForLocation=Mock(side_effect=lambda _,p,valid,bad:valid.append(p)))
        return enemy

    def reader(self):
        """Connect UC source identity, actual reach, route, effect and post-shield damage helpers."""
        replies = self.f.bind()
        replies.XComWorldData.WORLD_StepSize = 96
        replies.XComWorldData.WORLD_METERS_TO_UNITS_MULTIPLIER = 64
        replies.X2AbilityToHitCalc_StandardAim = lambda x:x
        bindings = dict(vars(replies) | vars(self.f.plan), StandardPoint="standard", StepSize=96, MetersToUnits=64,
                        MeleeRange=2.4, FMax=max, X2AbilityCost_ActionPoints=melee.cast("X2AbilityCost_ActionPoints"))
        self.f.plan.GetMeleeThreatReach = FunctionType(self.reach_code, bindings, argdefs=(None, 0, 0))
        view = NS(**bindings)
        env = vars(view)
        env.update({k:0 for k in FIELDS.split()})
        env.update(FirstGate="", History=None, Hits=UCArray(), Contacts=UCArray(), TACTICALRULES=self.rules,
                   X2AbilityToHitCalc_StandardAim=lambda x:x, X2Effect_ApplyWeaponDamage=lambda x:x,
                   APX_MeleeReplies=replies, APX_BindMiss=NS(PostShieldDamage=self.damage),
                   APX_SquadPlanner=NS(IsLocalSoldier=self.local),
                   XComGameState_Effect=lambda x:x, eStat_HP="hp", eStat_ShieldHP="shield", NS=NS)
        for name, code in self.methods.items():
            default = (0,) if name in ("OrderedLoss", "EndpointLoss") else (None,) if name == "Evaluate" else None
            env[name] = FunctionType(code, env, argdefs=default)
        env["Square"] = lambda value:value * value
        return view

    def scan(self, destination=None, *, valid=True):
        """Enter through the full one-soldier scan. Neither kind of proposal issues an order."""
        t = self.reader()
        self.assertEqual(valid, t.Evaluate(self.victim, 7, self.f.visible, destination or self.victim.TileLocation))
        return t

    def test_single_critical_cone(self):
        """v205 D38. Keep the critical endpoint separate and apply shield and HP caps once."""
        self.f.visible[:] = [ref(63507)]
        strike = self.objects[63507].strike
        aim = strike.GetMyTemplate().AbilityToHitCalc
        aim.bAllowCrit = True
        for hp in range(4, 8):
            self.stats["hp"] = hp
            t = self.scan()
            self.assertEqual((3,4,5,6), (t.RawLow,t.OrdinaryHigh,t.CriticalLow,t.RawHigh))
            self.assertEqual((min(hp,6), int(hp <= 6)), (t.LossHigh,t.Threat()))
        self.stats.update(hp=5,shield=2)
        self.assertEqual((4,0), (self.scan().LossHigh,self.scan().Threat()))
        aim.bAllowCrit = False
        self.assertEqual(4, self.scan().RawHigh)
        aim.bHitsAreCrits = True
        self.assertEqual(6, self.scan().RawHigh)
        strike.hit.EffectDamageValue.Crit = -1
        self.assertEqual(-1, self.scan().Threat())

    def test_roof(self):
        """D13–17 share the roof threat. Two distinct responses survive duplicate entries."""
        self.f.visible.append(ref(63506))
        t = self.scan()
        self.assertEqual((2, 0, 0, 0), (t.Standing, t.Approaching, t.Outside, t.Missing))
        self.assertEqual((6, 8, 5, 5, 2), (t.RawLow, t.RawHigh, t.LossLow, t.LossHigh, t.Threat()))
        self.assertEqual((1, 1, -1), tuple(t.PositionFor(key) for key in (63506, 63507, 99)))
        self.f.plan.PoisonApproachCache.assert_not_called()
        for enemy in (self.a, self.b):
            enemy.cone.GetHitRange.assert_called_once()
            enemy.strike.GetSourceWeapon.assert_called_once()
            enemy.cone.GetCollisionValidTilesForLocation.assert_called_once()
            enemy.strike.GetMyTemplate().AbilityCosts[0].GetPointCost.assert_called_once()
            self.assertEqual(1, sum(c.args[0] == enemy.ObjectID for c in self.calls.call_args_list))
        self.f.visible[:] = [ref(63507)]
        one = self.scan()
        self.assertEqual((3, 4, 3, 4, 0), (one.RawLow, one.RawHigh, one.LossLow, one.LossHigh, one.Threat()))
        self.assertEqual(tile(26, 13, 5), self.victim.TileLocation)

    def test_decision_tiles(self):
        """Check D6, D13, D15–17 and D18 snapshots without fabricating a route down from the roof."""
        self.f.visible.clear()
        group = (self.foe(63501, 24, 28, 1), self.foe(63502, 26, 24, 1))
        for where in (tile(27, 16, 5), tile(26, 13, 5)):
            t = self.scan(where)
            self.assertEqual((2, -1), (t.Missing, t.Threat()))
        for enemy in group:
            enemy.cache.BuildPathToTile.assert_not_called()
        self.f.visible[:] = [ref(63506), ref(63507)]
        for where in (tile(30, 8, 1), tile(20, 14, 1), tile(16, 26, 1)):
            self.assertEqual(2, self.scan(where).Missing)
        # D15's proposed move still admits two nominal walk-and-hit paths on an unobstructed double.
        t = self.scan(tile(31, 14, 5))
        self.assertEqual((2, 2, 2), (t.Approaching, t.PositionFor(63506), t.Threat()))
        self.assertEqual(2, self.f.plan.PoisonApproachCache.call_count)
        for enemy in (self.a, self.b):
            enemy.cache.BuildPathToTile.assert_called_once()
            enemy.cone.GetCollisionValidTilesForLocation.assert_not_called()
        # D18's other victim has 7 HP. One contact was last seen on a different level.
        self.stats["hp"] = 7
        self.victim = self.objects[63474]
        self.victim.TileLocation = tile(30, 8, 1)
        self.b.TileLocation.X, self.b.TileLocation.Z = 27, 1
        t = self.scan()
        self.assertEqual((1, 1, 4, -1), (t.Approaching, t.Missing, t.RawHigh, t.Threat()))

    def test_route_and_collision(self):
        """Separate a collision veto, failed samples, occlusion and beyond-envelope evidence."""
        self.f.visible[:] = [ref(63506)]
        cone = self.a.cone
        cone.GetCollisionValidTilesForLocation.side_effect = lambda _, p, good, bad: bad.append(p)
        with patch.object(self.a, "cache", None):
            t = self.scan()
            self.assertEqual((-1, 1, 0), (t.PositionFor(63506), t.Missing, t.RawHigh))
        self.a.cache.BuildPathToTile.side_effect = lambda *_:False
        self.assertEqual(-1, self.scan().Threat())
        self.assertEqual(4, self.a.cache.BuildPathToTile.call_count)
        self.a.cache.BuildPathToTile.reset_mock()
        with patch.object(self.f.world, "CanSeeTileToTile", return_value=False):
            self.assertEqual(-1, self.scan().Threat())
        self.a.cache.BuildPathToTile.assert_not_called()
        distant = self.scan(tile(41, 13, 5))
        self.assertEqual((1, 0, 0), (distant.Outside, distant.Threat(), distant.PositionFor(63506)))
        with patch.object(cone, "GetConeEndDiameter", return_value=0):
            self.assertEqual(-1, self.scan().Threat())
        with patch.object(cone, "GetConeLength", return_value=48), patch.object(self.a, "cache", None):
            self.assertEqual(-1, self.scan().Threat())
        self.assertFalse(t.APX_MeleeReplies.CoversTile(cone, self.a.strike, self.victim.TileLocation))

    def test_source_and_component(self):
        """A bound weapon contributes once. An unresolved binding cannot become effect-only."""
        t = self.reader()
        self.f.visible[:] = [ref(63506)]
        shot = self.a.strike
        template = shot.GetMyTemplate()
        raw = t.APX_MeleeReplies
        self.assertTrue(raw.PlainComponent(shot.hit.EffectDamageValue))
        self.assertEqual((True, 3, 4, 0), raw.ConeDamage(template, None, 9, 9, 9))
        shot.SourceWeapon = ref(701)
        self.assertEqual(-1, self.scan().Threat())
        weapon = NS(BaseDamage=component(2, 100, 1), BonusWeaponEffects=UCArray(), ExtraDamage=UCArray())
        self.objects[701] = NS(ObjectID=701, bRemoved=False, OwnerStateObject=ref(63506), GetMyTemplate=lambda:weapon)
        self.a.InventoryItems.append(ref(701))
        self.f.armor = 3
        self.a.GetCurrentStat = {"mobility":14, "pierce":1}.__getitem__
        self.stats["hp"] = 6
        hit = NS()
        self.assertTrue(t.Evaluate(self.victim, 7, self.f.visible, self.victim.TileLocation))
        self.assertTrue(t.ReadHit(self.a, shot, hit))
        self.assertEqual((6,7,2), (hit.Low,hit.High,hit.Pierce))
        self.assertEqual((5,6,1), (t.LossLow, t.LossHigh, t.Threat()))
        with patch.object(shot, "GetSourceWeapon", return_value=None):
            self.assertEqual(-1, self.scan().Threat())
        with patch.object(shot.hit, "bIgnoreBaseDamage", True):
            self.assertEqual(3, self.scan().RawLow)
        for obj, attr, value in ((weapon, "ExtraDamage", UCArray([1])), (weapon.BaseDamage, "Shred", 1),
                                 (shot, "SourceAmmo", ref(2)), (shot, "bRemoved", True),
                                 (self.objects[701], "OwnerStateObject", ref(63507))):
            with self.subTest(attr=attr), patch.object(obj, attr, value):
                self.assertEqual(-1, self.scan().Threat())

    def test_neutral_roles(self):
        """Never pass an attack damage bonus on the enemy or a renamed protection effect."""
        reader = self.reader()
        for cls, name, defense, attack in (
                ("RedAlert", "RedAlert", True, True),
                ("PersistentStatChangeRestoreDefault", "RedAlert", True, True),
                ("RedAlert", "Other", False, False),
                ("Unkillable", "UnkillableEffect", True, False),
                ("Squadsight", "", True, False), ("BonusWeaponDamage", "", True, False),
                ("LaserSight", "", True, False), ("ToHitModifier", "", True, False)):
            effect = NS(Class="X2Effect_" + cls, EffectName=name)
            self.assertEqual((defense,attack), tuple(reader.NeutralForImpact(effect,b) for b in (True,False)))

    def test_defender_effects_and_first_refusal(self):
        """Aid and non-melee immunity preserve damage. Unknown effects retain their identity."""
        for index, name in enumerate(("AidProtocol", "DamageImmunity"), 300):
            template = NS(Class="X2Effect_" + name, EffectName=name, EffectTickedFn=None,
                TickTriggers=UCArray(), ApplyOnTick=UCArray(), bCanTickEveryAction=False,
                bEffectForcesBleedout=False, bRemoveWhenSourceDamaged=False)
            self.objects[index] = NS(ObjectID=index, bRemoved=False, GetX2Effect=lambda t=template:t,
                ApplyEffectParameters=NS(TargetStateObjectRef=ref(self.victim.ObjectID)))
            self.victim.AffectedByEffects.append(ref(index))
        self.assertEqual(self.scan().LossLow, 5)
        self.victim.IsImmuneToDamage = lambda kind: kind == "Melee"
        self.assertEqual(self.scan(valid=False).FirstGate, "defense")
        template.Class = "Unknown"
        result = self.scan(valid=False)
        self.assertFalse(result.Decline("later", 3, 5))
        self.assertEqual(result.FirstGate, "effect_modifier")
        detail = result.DescribeRefusal()
        self.assertIn("actor=" + str(self.victim.ObjectID), detail)
        self.assertIn("object=301", detail)
        self.assertIn("tile=", detail)

    def test_incomplete(self):
        """A second independent effect, invalid source or unknown modifier leaves the first hit intact."""
        t = self.scan()
        action = self.b.strike
        template = action.GetMyTemplate()
        self.assertTrue(t.SupportedStrike(self.b, action))
        self.assertEqual(1, t.Probe(self.b, self.victim.TileLocation, NS()))
        self.assertTrue(t.PlainEffects(self.a))
        self.objects[303] = NS(ObjectID=303, bRemoved=False, ApplyEffectParameters=NS(TargetStateObjectRef=ref(63507)),
                               GetX2Effect=lambda:NS(Class="Other"))
        self.b.AffectedByEffects.append(ref(303))
        self.assertFalse(t.PlainEffects(self.b))
        self.assertEqual(-1, self.scan().Threat())
        self.objects[303].GetX2Effect = lambda:NS(Class="X2Effect_Regeneration")
        self.assertTrue(t.PlainEffects(self.b))
        self.assertEqual(2, self.scan().Threat())
        for obj, attr, value in ((template, "AbilityMultiTargetEffects", UCArray([copy(action.hit)])),
                                 (template, "AbilityShooterEffects", UCArray([object()])),
                                 (action.hit, "bBypassShields", True), (action.hit, "bApplyOnMiss", True),
                                 (action.hit, "ApplyChanceFn", Mock(side_effect=AssertionError("do not call"))),
                                 (action.hit.EffectDamageValue, "PlusOne", 101),
                                 (template.AbilityCosts[0], "bFreeCost", True), (self.b, "UnitSize", 2),
                                 (action, "OwnerStateObject", ref(123))):
            with self.subTest(attr=attr), patch.object(obj, attr, value):
                u = self.scan()
                self.assertEqual((1,1,3,4,-1), (u.Standing,u.Missing,u.RawLow,u.RawHigh,u.Threat()))
        self.f.visible.append(ref(999))
        self.assertEqual(-1, self.scan().Threat())

    def test_epoch_and_inputs(self):
        """Reject obsolete history, invisible goals and unsupported defense without a zero risk verdict."""
        t = self.reader()
        self.assertEqual(-1, t.Threat())
        self.assertFalse(t.Evaluate(self.victim, 6, self.f.visible, self.victim.TileLocation))
        for value in (0.25, -1, float("inf"), float("nan"), 65536):
            self.assertFalse(t.PointsKnown(value))
            with patch.dict(self.stats, shield=value):
                self.scan(valid=False)
        with patch.object(self.f.intel, "CanPlanAtTile", return_value=False):
            self.scan(valid=False)
        with patch.object(self.victim, "IsImmuneToDamage", return_value=True):
            self.scan(valid=False)
        with patch.object(self.rules, "GetCachedUnitActionPlayerRef", return_value=ref(99)):
            self.scan(valid=False)
        with patch.object(self.history, "GetGameStateFromHistory", side_effect=[self.frame, self.frame, NS(HistoryIndex=7)]):
            self.assertEqual(-1, self.scan(valid=False).Threat())
        t = self.scan()
        self.assertTrue(t.SameFrame())
        self.assertTrue(t.ReadDefense())
        self.assertFalse(t.Evaluate(self.victim, 7, self.f.visible, tile(30, 13, 5)))
        self.assertEqual(-1, t.Threat())
        t = self.scan()
        self.frame = NS(HistoryIndex=7)
        self.assertEqual((-1,-1), (t.PositionFor(63506), t.Threat()))
        self.f.visible.extend([ref(99)]*7)
        self.scan(valid=False)

    def test_shield_order(self):
        """Compare every possible order of mixed piercing hits with a separate SDK-style simulator."""
        self.stats.update(hp=10,shield=3)
        self.f.armor = 2
        self.b.strike.hit.EffectDamageValue.Pierce = 2
        t = self.scan()
        self.assertEqual((3,3,1,4), (t.ShieldLow,t.ShieldHigh,t.LossLow,t.LossHigh))
        self.assertEqual((1,4), (t.OrderedLoss(False),t.OrderedLoss(True)))
        self.assertEqual(4, t.EndpointLoss(True,8))
        self.f.visible.reverse()
        rev = self.scan()
        self.assertEqual((t.LossLow,t.LossHigh), (rev.LossLow,rev.LossHigh))
        self.foe(63509, 26, 15, 5).strike.hit.EffectDamageValue = component(2,100,1)
        for hp, armor, shield in product((1,5,11), (0,1,4), (0,1,3,6,12)):
            self.stats.update(hp=hp,shield=shield)
            self.f.armor = armor
            case = self.scan()
            self.assertEqual(brute_force(case.Hits, hp, shield, armor), (case.LossLow,case.LossHigh))
            self.assertEqual((min(shield,9),min(shield,11)), (case.ShieldLow,case.ShieldHigh))
            for hit in case.Hits:
                # The remaining shield must be allocated anew after removing one source.
                survivors = [row for row in case.Hits if row.SourceID != hit.SourceID]
                self.assertEqual(brute_force(survivors, hp, shield, armor),
                                 tuple(case.LossWithout(hit.SourceID, high) for high in (False,True)))
        self.assertEqual(case.LossLow,case.LossWithout(999,False))
        self.assertEqual(case.LossHigh,case.LossWithout(999,True))
        self.assertEqual(-1,case.LossWithout(0,False))
        self.frame = None
        self.assertEqual(-1,case.LossWithout(63507,True))

    def test_scope_and_budget(self):
        """A contact list cannot count an outsider or grant a mixed kit a melee-only profile."""
        t = self.scan()
        t.Observe(63506, self.f.visible, self.victim.TileLocation)
        self.assertEqual(2, t.Hits.Length)
        self.f.visible[:] = [ref(63506)]
        t = self.scan()
        t.Observe(63507, self.f.visible, self.victim.TileLocation)
        self.assertEqual(-1, t.PositionFor(63507))
        with patch.object(self.a, "IsMeleeOnly", return_value=False):
            self.assertEqual(-1, self.scan().Threat())
        for key in range(10, 17):
            self.foe(key, 26, 12, 5)
        self.stats["shield"] = 6
        self.f.armor = 1
        full = self.scan()
        self.assertEqual((8, 24, 32, 6, 5, 5), (full.Standing, full.RawLow, full.RawHigh, full.ShieldHigh,
                                                full.LossLow, full.LossHigh))
        self.assertNotRegex(SOURCE, r"\b(?:ActionPoints|NumActionPoints|Ammo|LoadedAmmo|Cooldown|iCharges|"
                                    r"CanAfford|CanActivateAbility|GetGameRulesCache_Unit|SYNC_RAND|Rand)\b")
        self.assertNotRegex(SOURCE, "ScythingClaws|Faceless")


class ConeContracts(unittest.TestCase):
    """Cover native source binding, collision and difficulty contracts beyond the #450 tests."""

    source = melee.ReplySDK.source

    @unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
    def test_skill_origin_and_collision(self):
        """Verify character skill versus separate weapon, effect source and the actual collision query."""
        unit = function_body(self.source("X2Character_DefaultCharacters"), "CreateTemplate_Faceless")
        self.assertIn("CharTemplate.Abilities.AddItem('ScythingClaws')", unit)
        self.assertIn("CharTemplate.bIsMeleeOnly = true", unit)
        self.assertIn("CharTemplate.DefaultLoadout='Faceless_Loadout'", unit)
        weapon = function_body(self.source("X2Item_DefaultWeapons"), "CreateTemplate_Faceless_MeleeAoE")
        self.assertIn("Template.Abilities.AddItem('StandardMelee')", weapon)
        self.assertNotIn("'ScythingClaws'", weapon)
        self.assertIn("kAbility.SourceWeapon = ItemRef", function_body(self.source("X2TacticalGameRuleset"),
                                                                          "InitAbilityForUnit"))
        self.assertIn("ApplyData.ItemStateObjectRef = kSourceAbility.GetSourceWeapon()", self.source("X2Ability"))
        effect = self.source("X2Effect_ApplyWeaponDamage")
        self.assertIn("return EffectDamageValue", function_body(effect, "GetBonusEffectDamageValue"))
        self.assertIn("ApplyEffectParameters.ItemStateObjectRef.ObjectID", function_body(effect, "CalculateDamageAmount"))
        skill = function_body(self.source("X2Ability_Faceless"), "CreateScythingClawsAbility")
        for field in ("ConeEndDiameter", "ConeLength", "FixedAbilityRange", "EnvironmentalDamageAmount",
                      "ActionPointCost.iNumPoints = 1", "ActionPointCost.bConsumeAllPoints = true"):
            self.assertIn(field, skill)
        for file in ("X2AbilityMultiTarget_Cone", "X2TargetingMethod_Cone"):
            self.assertIn("GetCollisionValidTilesForLocation", self.source(file))

    @unittest.skipUnless(all(os.getenv(k) for k in ("APX_GAME_CONFIG_ROOT", "APX_GAME_DLC_ROOT",
                                                    "APX_SDK_CONFIG_ROOT")), "requires game, SDK and TLE settings")
    def test_tle_group_and_difficulty(self):
        """Distinguish encounter choice from Diff_2 stats and verify the installed cone dimensions."""
        tle = Path(os.environ["APX_GAME_DLC_ROOT"]) / "TLE/Config"
        data = (tle / "XComEncounters.ini").read_text(encoding="latin-1")
        for group in ("GasPumps", "ConvenienceStore"):
            entry = data.split(f'EncounterID="GasStationDiner_{group}_Hard"', 1)[1].split(")", 1)[0]
            self.assertEqual(2, entry.count('="Faceless"'))
        for source in ("APX_GAME_CONFIG_ROOT", "APX_SDK_CONFIG_ROOT"):
            root = Path(os.environ[source])
            stats = (root / "DefaultGameData_CharacterStats.ini").read_text(encoding="latin-1")
            diff = stats.split("[Faceless_Diff_2 X2CharacterTemplate]", 1)[1].split("\n[", 1)[0]
            for field, number in (("HP",10), ("Mobility",14), ("Offense",75), ("CritChance",15)):
                self.assertIn(f"CharacterBaseStats[eStat_{field}]={number}\n", diff)
            skill = (root / "DefaultGameData_SoldierSkills.ini").read_text(encoding="latin-1")
            for key, value in (("SCYTHING_CLAWS_LENGTH_TILES",3), ("SCYTHING_CLAWS_END_DIAMETER_TILES",5),
                               ("AREA_MELEE_ENVIRONMENT_DAMAGE",15)):
                self.assertIn(f"{key}={value}\n", skill)
            self.assertNotIn("faceless_loadout", (root / "DefaultGameData.ini").read_text(encoding="latin-1").lower())
        for path in tle.glob("*.ini"):
            self.assertNotRegex(path.read_text(encoding="latin-1"),
                                r"(?i)Faceless_Loadout|Faceless_MeleeAoE_BaseDamage|\[Faceless_Diff_2 |SCYTHING_CLAWS_")
