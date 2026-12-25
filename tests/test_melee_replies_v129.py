"""Run #450's actual UC forecast, controller decision and deferred marker on native doubles."""
from copy import copy
from math import hypot
import os
from pathlib import Path
import re
from types import FunctionType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_flank_forecast as flank
import test_last_melee_v111 as melee
import test_last_soldier as last
import test_routine_overwatch_evidence as recording
from test_aid_timing import ref
from test_live_unit_stats import UCArray
from test_mission_evidence_v101 import LOG
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, CHECKS, function_body
from uc_math import load_uc_function


SOURCE = CHECKS.without_comments((CLASSES / 'APX_MeleeReplies.uc').read_text())


def adapt(body):
    """Adapt UC out scalars, native casts, local defaults and value-copy tiles."""
    body = re.sub(r"class'(\w+)'\.(?:static|default|const)\.", r"\1.", body)
    body = re.sub(r"class'(\w+)'", r"'\1'", body)
    body = body.replace("local X2Effect_ApplyWeaponDamage Impact;", "Impact=NS(value=None);")
    body = re.sub(r"(?<!, )\bImpact\b(?!=)", "Impact.value", body)
    body = body.replace("Checks = 4;", "Checks=NS(value=4);")
    body = re.sub(r"\bChecks (?=[<>-])", "Checks.value ", body)
    body = body.replace("local X2WeaponTemplate Weapon;", "Weapon=none;")
    body = body.replace("local int StandardAP, Status, Points;", "Points=0;")
    body = body.replace("local int Points;", "Points=0;")
    body = body.replace("Status = APX_FlankForecast.ReadCost(", "Status,Points=APX_FlankForecast.ReadCost(")
    body = body.replace("ReadCost(Template, none, 1, Points) == 1", "ReadCost(Template, none, 1, Points)[0] == 1")
    body = body.replace("local int StandardAP, MovePoints, Step;", "MovePoints=NS(value=0);")
    body = re.sub(r'\bMovePoints (?=[<+>])', 'MovePoints.value ', body)
    body = body.replace("local ReplySource Source;", "Source=NS(Walk=None,Cache=None,Strikes=UCArray(),bIncomplete=False);")
    body = body.replace("local ReplyBand AtMove, AtStrike, AtOrigin;",
                        "AtMove=Band(); AtStrike=Band(); AtOrigin=Band();")
    body = body.replace("local string MoveDetail, OriginDetail;", 'OriginDetail="";')
    body = body.replace("local ReplyOffer Offer;", "Offer=NS(Low=0,High=0);")
    if "RawLow = 0;" in body:
        body = re.sub(r"return (true|false);", r"return (\1,RawLow,RawHigh,Pierce);", body)
    body = body.replace("local GameRulesCache_VisibilityInfo Visibility;", "Visibility=NS();")
    body = body.replace("Anchor = Destination;", "Anchor=Copy(Destination);")
    body = body.replace("Candidate = Anchor;", "Candidate=Copy(Anchor);")
    body = body.replace("for (Index = 0; Index < 9; ++Index)", "for Index in range(9)")
    return body.replace("(Index / 3)", "int(Index / 3)")


def band():
    """Initialize a zeroed result struct."""
    return NS(Low=0, High=0, Hits=0, Missing=0)


def tile(x, y=0, z=0):
    """Provide value equality for world grid coordinates."""
    return NS(X=x, Y=y, Z=z)


def part(damage, spread=0, plus=0, pierce=0):
    """Declare one numeric stock weapon or effect component."""
    return NS(Damage=damage, Spread=spread, PlusOne=plus, Pierce=pierce)


class Impact:
    """Use reference identity even for two effects with identical numbers."""

    def __init__(self, value):
        """One unconditional on-hit stock effect."""
        self.Class = "X2Effect_ApplyWeaponDamage"
        self.EffectDamageValue = value
        self.bAppliesDamage = self.bApplyOnHit = True
        self.bIgnoreArmor = self.bIgnoreBaseDamage = self.bBypassShields = False
        self.TargetConditions = UCArray()
        self.MinStatContestResult = self.MaxStatContestResult = 0
        self.ApplyChance = 0
        self.ApplyChanceFn = None
        self.DamageTag = ''


def cast(kind):
    """Match the native targeting class in the fixture."""
    return lambda obj: obj if getattr(obj, 'Class', None) == kind else None


class ReplyTests(unittest.TestCase):
    """Compute one fresh forecast per comparison, with no private enemy readiness data."""

    def setUp(self):
        """Reuse the actual flank readers for source identity, AP and walk cost."""
        self.f = flank.FlankForecastTests()
        self.f.setUp()
        self.f.objects.clear()
        self.visible = UCArray()
        self.soldier = NS(ObjectID=1, GetArmorMitigationForUnitFlag=lambda: self.armor)
        self.armor = 0
        self.moving = cast('X2AbilityTarget_MovingMelee')
        self.moving.IsValidAttackTile = Mock(return_value=True)
        self.world = NS(CanSeeTileToTile=self.see, AreOtherUnitsOnTile=lambda *_: False,
                        IsTileBlockedByUnitFlag=lambda *_: False)
        self.intel = NS(CanPlanAtTile=lambda *_: True)
        self.plan = NS(TileDistance=lambda a,b: hypot(a.X-b.X, a.Y-b.Y),
                       PoisonApproachCache=lambda enemy: enemy.cache,
                       MeleeMovementActions=load_uc_function(last.MISSION, "MeleeMovementActions"),
                       MeleeReachFromBudget=load_uc_function(last.MISSION, "MeleeReachFromBudget"))
        self.combat = NS(IsVisibleHostile=lambda u,e,refs: e.hostile and refs.Find('ObjectID',e.ObjectID)>=0,
                         PreviewDamageAfterArmor=load_uc_function(last.COMBAT, "PreviewDamageAfterArmor"))
        self.f.move_template.AbilityTriggers = UCArray([1])
        self.methods = {}
        for name, args in re.findall(r"\bfunction\s+(?:\w+\s+)?(\w+)\(([^)]*)\)", SOURCE, re.S):
            params = ','.join(arg.split()[-1] for arg in args.split(',') if arg.strip())
            body = ('global MoveBand,StrikeBand,TargetBand,OtherBand,OriginBand,OriginOthers,'
                    'bReadOrigin,bNoRetreat,EffectiveHealth,SoldierID,TargetID,Frame;'
                    + adapt(function_body(SOURCE, name)))
            self.methods[name] = compile_fragment(name, params, body, {}).__code__

    def see(self, origin, destination, result):
        """A clean default ray independent of the native movement verdict."""
        result.bVisibleDefaultToDefault = True
        return True

    def movement(self, enemy, walk, cost, standard, points):
        """Convert the actual cost reader's tuple into an integer out parameter."""
        status, points.value = self.f.env["ReadMovementCost"](enemy, walk, cost, standard, 0)
        return status

    def bind(self):
        """Bind every production method to the same short-lived forecast object."""
        t = NS(**self.f.env)
        env = vars(t)
        env.update(NS=NS, Copy=copy, Band=band, UCArray=UCArray, Min=min, FMin=min,
                   MoveBand=band(), StrikeBand=band(), OtherBand=band(), TargetBand=band(), SoldierID=0,
                   OriginBand=band(), OriginOthers=band(), bReadOrigin=False, bNoRetreat=False,
                   XComGameState_Unit=lambda e:e, XWORLD=self.world, eStat_ArmorPiercing="pierce",
                   APX_CombatPlanner=self.combat, APX_MissionPlanner=self.plan, APX_FullIntel=self.intel,
                   APX_EnemyKnowledge=NS(HasPlayerInputTrigger=lambda t:bool(t.AbilityTriggers)),
                   APX_FlankForecast=NS(**(self.f.env | dict(ReadMovementCost=self.movement))),
                   X2CharacterTemplateManager=self.f.standard_ap, X2AbilityTarget_MovingMelee=self.moving,
                   XComWorldData=NS(WORLD_METERS_TO_UNITS_MULTIPLIER=1, WORLD_StepSize=1,
                                    WORLD_Melee_Range_Meters=1.5))
        for kind in ('X2AbilityTarget_Single','X2AbilityTarget_Cursor','X2AbilityMultiTarget_Cone'):
            env[kind] = cast(kind)
        for name, code in self.methods.items():
            env[name] = FunctionType(code, env)
        return t

    def for_controller(self):
        """Convert the controller fixture's one-dimensional positions to grid tiles."""
        t = self.bind()
        evaluate = t.Evaluate

        def grid(unit, h, refs, move, hit, key, hp):
            """Adapt the actor's current tile as well as both optional endpoints."""
            actor = copy(unit)
            actor.TileLocation = tile(unit.TileLocation)
            return evaluate(actor, h, refs, tile(move), tile(hit), key, hp)

        t.Evaluate = grid
        return t

    def foe(self, key, x=6, damage=4, mobility=4):
        """One distinct visible enemy with a stock move and an effect-only cone attack."""
        origin = tile(x)
        enemy = NS(ObjectID=key, TileLocation=origin, GetMyTemplate=lambda:NS(), UnitSize=1, hostile=True,
                   Abilities=UCArray(), InventoryItems=UCArray(), IsMeleeOnly=lambda:True, bRemovedFromPlay=False,
                   GetCurrentStat={'mobility':mobility,'pierce':0}.__getitem__)
        enemy.cache = NS(IsTileReachable=lambda *_:True,
                         GetPathCostToTile=lambda end:self.plan.TileDistance(origin, end),
                         BuildPathToTile=Mock(side_effect=lambda end,path:path.extend([origin, copy(end)]) or True))
        self.f.objects[key] = enemy
        self.visible.AddItem(ref(key))
        self.install(enemy, self.f.move_template)
        enemy.strike = self.strike(enemy, damage)
        return enemy

    def install(self, enemy, template):
        """Install an owned ability reference, independent of weapon binding."""
        key = 1000 + len(self.f.objects)
        ability = NS(ObjectID=key, OwnerStateObject=ref(enemy.ObjectID), bRemoved=False, SourceWeapon=ref(0),
                     GetMyTemplate=lambda:template)
        self.f.objects[key] = ability
        enemy.Abilities.AddItem(ref(key))
        return ability

    def strike(self, enemy, damage):
        """A shared primary/multi-target effect as on the SDK cone."""
        hit = Impact(part(damage))
        template = self.f.template(self.f.cost(iNumPoints=1, bConsumeAllPoints=True),
                                   AbilityTriggers=UCArray([1]), AbilityTargetEffects=UCArray([hit]),
                                   AbilityMultiTargetEffects=UCArray([hit]),
                                   AbilityTargetStyle=NS(Class='X2AbilityTarget_Cursor',
                                                         FixedAbilityRange=2, GetCursorRangeMeters=lambda _:2,
                                                         bRestrictToWeaponRange=False),
                                   AbilityMultiTargetStyle=NS(Class='X2AbilityMultiTarget_Cone',
                                                              GetHitRange=lambda _:2.5, GetConeLength=lambda _:2))
        template.AbilityToHitCalc.bMeleeAttack = True
        ability = self.install(enemy, template)
        ability.hit = hit
        return ability

    def weapon(self, enemy, value):
        """Link a stock single-target attack to an owned source item."""
        key = 2000 + len(self.f.objects)
        enemy.InventoryItems.AddItem(ref(key))
        self.f.objects[key] = NS(OwnerStateObject=ref(enemy.ObjectID), bRemoved=False,
                                 GetMyTemplate=lambda:NS(BaseDamage=value, iTypicalActionCost=1))
        enemy.strike.SourceWeapon = ref(key)
        template = enemy.strike.GetMyTemplate()
        template.AbilityMultiTargetStyle = None
        template.AbilityMultiTargetEffects = UCArray()
        template.AbilityTargetStyle = NS(Class='X2AbilityTarget_Single', OnlyIncludeTargetsInsideWeaponRange=True,
                                         GetHitRange=lambda _:2)
        return self.f.objects[key]

    def forecast(self, hp=7, target=50, move=16, strike=11):
        """Run the actual public reader at the two decision endpoints."""
        t = self.bind()
        self.assertTrue(t.Evaluate(self.soldier, 7, self.visible, tile(move), tile(strike), target, hp))
        return t

    def test_two_hits_and_thresholds(self):
        """Separate sub-lethal hits can combine to reach a lethal total."""
        a, b = self.foe(51), self.foe(52)
        self.visible.AddItem(ref(52))
        t = self.forecast()
        self.assertEqual('0,0,0,0,0', t.DescribeBand(t.MoveBand))
        self.assertEqual('8,8,2,0,2', t.DescribeBand(t.StrikeBand))
        for e in (a, b):
            e.strike.hit.EffectDamageValue = part(3, plus=50)
        self.assertIn('after_kill=6,8,2,0,1', self.forecast().Describe())
        self.assertIn('after_kill=6,8,2,0,0', self.forecast(hp=9).Describe())
        self.armor = 2
        self.assertIn('strike=2,4,2,0,0', self.forecast().Describe())
        self.armor = 9
        self.assertIn('strike=2,2,2,0,0', self.forecast().Describe())

    def test_only_selected_target_removed_and_alternatives_exclusive(self):
        """One foe's two different attacks set extrema. Extra copies cannot add hits."""
        e = self.foe(50, x=10, damage=3)
        self.strike(e, 6)
        e.Abilities.AddItem(ref(e.strike.ObjectID))
        self.foe(51)
        self.foe(52)
        self.visible.AddItem(ref(50))
        t = self.forecast()
        self.assertIn('target_only=3,6,1,0,0', t.Describe())
        self.assertIn('strike=11,14,3,0,2', t.Describe())
        self.assertIn('after_kill=8,8,2,0,2', t.Describe())
        self.assertIn('move=3,6,1,0,0', t.Describe())
        e.strike.hit.bBypassShields = True
        t = self.forecast()
        self.assertIn('strike=14,14,3,1,-1', t.Describe())
        self.assertIn('after_kill=8,8,2,0,2', t.Describe())

    def test_weapon_binding_piercing_and_effect(self):
        """Each component contributes its own spread and PlusOne prior to armor."""
        e = self.foe(50)
        item = self.weapon(e, part(5, spread=1, plus=45, pierce=1))
        e.strike.hit.EffectDamageValue = part(3, spread=1, plus=100, pierce=1)
        e.GetCurrentStat = {'mobility':4,'pierce':1}.__getitem__
        self.armor = 5
        self.assertIn('strike=5,10,1,0,1', self.forecast().Describe())
        e.strike.hit.bIgnoreArmor = True
        self.assertIn('strike=7,12,1,0,2', self.forecast().Describe())
        e.strike.hit.bIgnoreBaseDamage = True
        self.assertIn('strike=3,5,1,0,0', self.forecast().Describe())
        item.OwnerStateObject = ref(52)
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())

    def test_damage_unknown_and_once_per_effect(self):
        """Miss-only damage is irrelevant. Separate on-hit effects require more data."""
        e = self.foe(50)
        template = e.strike.GetMyTemplate()
        extra = Impact(part(4))
        extra.bApplyOnHit = False
        template.AbilityMultiTargetEffects.AddItem(extra)
        self.assertIn('strike=4,4,1,0,0', self.forecast().Describe())
        extra.bApplyOnHit = True
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())
        template.AbilityMultiTargetEffects.clear()
        for value in (part(0), part(4, plus=101), part(2, spread=3), part(3, pierce=-1)):
            e.strike.hit.EffectDamageValue = value
            self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())

    def test_walk_must_leave_an_attack(self):
        """A separate blue move cannot be paid before a two-point strike."""
        e = self.foe(50)
        cost = e.strike.GetMyTemplate().AbilityCosts[0]
        self.weapon(e, part(0))
        cost.bAddWeaponTypicalCost = True
        self.assertIn('strike=0,0,0,0,0', self.forecast().Describe())
        self.assertIn('strike=4,4,1,0,0', self.forecast(strike=8).Describe())
        cost.iNumPoints = 2
        self.assertIn('strike=0,0,0,0,0', self.forecast(strike=8).Describe())
        cost.bAddWeaponTypicalCost = False
        cost.iNumPoints = 1
        e.cache.GetPathCostToTile = lambda _:5
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())
        self.assertEqual(0, e.cache.BuildPathToTile.call_count)
        e.cache.GetPathCostToTile = lambda _:3
        self.f.movement_cost.bConsumeAllPoints = True
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())
        self.assertIn('strike=4,4,1,0,0', self.forecast(strike=8).Describe())
        cost.AllowedTypes = UCArray(['special'])
        self.assertIn('strike=0,0,0,0,0', self.forecast(strike=8).Describe())

    def test_moving_strike_uses_its_own_budget_and_native_geometry(self):
        """An integrated attack can spend both moves unless its adjustment restricts it."""
        e = self.foe(50, x=4)
        e.Abilities.pop(0)
        template = e.strike.GetMyTemplate()
        template.AbilityMultiTargetStyle = None
        template.AbilityMultiTargetEffects.clear()
        target = template.AbilityTargetStyle = NS(Class='X2AbilityTarget_MovingMelee', MovementRangeAdjustment=0)
        self.assertIn('strike=4,4,1,0,0', self.forecast().Describe())
        self.moving.IsValidAttackTile.assert_called_with(e, tile(10), tile(11), e.cache)
        target.MovementRangeAdjustment = 1
        self.assertIn('strike=0,0,0,0,0', self.forecast().Describe())
        target.MovementRangeAdjustment = 0
        self.moving.IsValidAttackTile.return_value = False
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())

    def test_neighbor_recovers_a_blocked_probe_and_path_limit(self):
        """First failure does not certify safety. Explore alternatives within a shared cap."""
        e = self.foe(50, x=7, mobility=5)
        self.world.AreOtherUnitsOnTile = lambda source,_:source == tile(9)
        self.assertIn('strike=4,4,1,0,0', self.forecast().Describe())
        self.assertNotEqual(tile(9), e.cache.BuildPathToTile.call_args.args[0])
        self.world.AreOtherUnitsOnTile = lambda *_:False
        self.strike(e, 3)
        e.cache.BuildPathToTile = Mock(return_value=False)
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())
        self.assertEqual(4, e.cache.BuildPathToTile.call_count)

    def test_cone_outer_radius_is_not_a_direct_hit(self):
        """A corner of the cone or a distant cursor cannot prove an axial attack."""
        e = self.foe(50, x=9)
        template = e.strike.GetMyTemplate()
        template.AbilityCosts[0].iNumPoints = 2
        template.AbilityTargetStyle.GetCursorRangeMeters = lambda _:1.8
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())
        template.AbilityTargetStyle.GetCursorRangeMeters = lambda _:3
        template.AbilityMultiTargetStyle.GetConeLength = lambda _:1.9
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())
        template.AbilityMultiTargetStyle.GetConeLength = lambda _:2
        self.assertIn('strike=4,4,1,0,0', self.forecast().Describe())

    def test_unknown_line_cache_path_and_visibility(self):
        """A path through the projected victim or a stale origin never proves a reply."""
        e = self.foe(50)
        for route in ([tile(6),tile(11)], [tile(4)], []):
            e.cache.BuildPathToTile = lambda end,path:path.extend([*route, end]) or True
            self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())
        e.cache = None
        self.assertIn('move=0,0,0,0,0 strike=0,0,0,1,-1', self.forecast().Describe())
        self.assertIn('strike=4,4,1,0,0', self.forecast(strike=8).Describe())
        self.world.CanSeeTileToTile = lambda *_:False
        self.assertIn('strike=0,0,0,1,-1', self.forecast(strike=8).Describe())
        self.intel.CanPlanAtTile = lambda *_:False
        self.assertIn('move=0,0,0,1,-1', self.forecast().Describe())

    def test_visible_mixed_kits_and_limits(self):
        """Only the supplied visible hostiles contribute, even with mixed loadouts."""
        e = self.foe(50)
        e.IsMeleeOnly = lambda:False
        self.foe(51).hostile = False
        self.foe(52).bRemovedFromPlay = True
        self.foe(53)
        self.visible.pop()
        self.assertIn('strike=4,4,1,0,0', self.forecast().Describe())
        template = e.strike.GetMyTemplate()
        template.AbilityToHitCalc.bMeleeAttack = False
        self.assertIn('strike=0,0,0,0,0', self.forecast().Describe())
        template.AbilityToHitCalc.bMeleeAttack = True
        template.AbilityTriggers.clear()
        self.assertIn('strike=0,0,0,0,0', self.forecast().Describe())
        e.Abilities = UCArray([ref(999)] * 65)
        self.assertIn('strike=0,0,0,1,-1', self.forecast().Describe())
        self.visible.AddItem(ref(599))
        self.assertIn('strike=0,0,0,2,-1', self.forecast().Describe())

    def test_epoch_and_single_use(self):
        """Reject a stale comparison or a second call on the same instance."""
        self.foe(50)
        t = self.forecast()
        args = (self.soldier, 7, self.visible, tile(16), tile(11), 50, 7)
        self.assertFalse(t.Evaluate(*args))
        self.assertFalse(self.bind().Evaluate(*args[:2], UCArray(self.visible * 9), *args[3:]))
        self.f.history_index = 8
        self.assertFalse(self.bind().Evaluate(*args))
        self.f.history.GetCurrentHistoryIndex = Mock(side_effect=[7,8])
        self.assertFalse(self.bind().Evaluate(*args))

    def test_controller_preserves_choice_and_captures_effective_health(self):
        """Run MakeDecision's selection blocks with and without the real forecast."""
        def run(with_forecast):
            """Use the same endpoints and two melee foes for both decisions."""
            case = melee.LastMeleeTests()
            case.setUp()
            case.add_peer()
            f = case.f
            f.own.GetCurrentStat = {'hp':5, 'shield':2}.__getitem__
            f.planner.PoisonMeleeHit = lambda *_:4
            if with_forecast:
                f.t.NewReplyForecast = self.for_controller
            return case.choose(), f.markers
        self.foe(50, x=9)
        self.foe(55)
        previous, before = run(False)
        result, markers = run(True)
        self.assertEqual(previous, result)
        self.assertEqual(before, markers[:1])
        self.assertIn('move_replies=0', markers[0][1])
        self.assertIn('strike_replies_estimate=0', markers[0][1])
        self.assertEqual('last_soldier_melee', markers[1][0])
        self.assertIn('health=7 move=0,0,0,0,0 strike=8,8,2,0,2 after_kill=4,4,1,0,0', markers[1][1])

    def test_recorder_size_and_parser(self):
        """Write and parse a wide row through the production deferred recorder."""
        t = self.bind()
        t.SoldierID = t.TargetID = t.Frame = 2147483647
        t.EffectiveHealth = 2147483647.125
        t.MoveBand = t.StrikeBand = t.OtherBand = t.TargetBand = NS(Low=1000000000, High=2147483647,
                                                                    Hits=8, Missing=8)
        f = recording.RecorderBudgetTests()
        f.setUp()
        lines, uc = f.install_recorder(12)
        uc.update(SessionID="2026-12-31_23-59-59-999_2147483647", Sequence=99484, MaxRecords=100000,
                  Decision=2147483647)
        f.recorder.QueueRoutineOverwatchMarker("last_soldier_melee", t.Describe())
        f.recorder.FlushRoutineOverwatchMarkers()
        wrapped = "[123456.78] AutoplayXCom2: " + lines[0] + "\r\n"
        self.assertLess(len(wrapped.encode()), 1024)
        row = LOG.parse_record(wrapped)
        self.assertEqual('last_soldier_melee', row['kind'])
        details = LOG.marker_details(row)
        for name in ('move','strike','after_kill','target_only'):
            self.assertEqual('1000000000,2147483647,8,8,-1', details[name])
        self.assertEqual('unknown', details['enemy_readiness'])

    def test_no_readiness_or_rng_in_reader(self):
        """Do not probe current enemy availability or predict its next roll."""
        self.assertNotRegex(SOURCE, r'\b(?:ActionPoints|NumActionPoints|Ammo|LoadedAmmo|Cooldown|iCharges|'
                                    r'CanAfford|CanActivateAbility|GetGameRulesCache_Unit|SYNC_RAND|Rand)\b')
        for label in ('ScythingClaws', 'Faceless', 'SwordSlice'):
            self.assertNotIn(label, SOURCE)


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class ReplySDK(unittest.TestCase):
    """Check stock declarations and ordinary hit arithmetic against the supplied SDK."""

    source = melee.LastMeleeSDK.source

    def test_shared_effect_and_source(self):
        """The cone uses one effect reference and base damage requires a bound weapon."""
        claws = function_body(self.source('X2Ability_Faceless'), 'CreateScythingClawsAbility')
        for name in ('AddTargetEffect', 'AddMultiTargetEffect'):
            self.assertIn('Template.' + name + '(PhysicalDamageEffect)', claws)
        self.assertIn("new class'X2AbilityToHitCalc_StandardMelee'", claws)
        self.assertIn('FACELESS_MELEEAOE_BASEDAMAGE', claws)
        base = function_body(self.source('XComGameState_Item'), 'GetBaseWeaponDamageValue')
        self.assertIn('DamageValue = WeaponTemplate.BaseDamage', base)

    def test_native_movement_and_rolls(self):
        """Native spatial tests and a fresh AP adjustment are separate from armor and rolls."""
        moving = self.source("X2AbilityTarget_MovingMelee")
        self.assertIn("int MovementRangeAdjustment", moving)
        self.assertIn("static native function bool IsValidAttackTile", moving)
        effect = self.source("X2Effect_ApplyWeaponDamage")
        hit = function_body(effect, 'CalculateDamageAmount')
        for token in ('!bIgnoreBaseDamage', 'GetBaseWeaponDamageValue(', 'PlusOneDamage(BaseDamageValue.PlusOne)',
                      'PlusOneDamage(BonusEffectDamageValue.PlusOne)', 'ArmorMitigation -= ArmorPiercing',
                      'eStat_ArmorPiercing', 'ArmorMitigation = WeaponDamage - 1'):
            self.assertIn(token, hit)
        self.assertIn('SYNC_RAND(100) < Chance', function_body(effect, 'PlusOneDamage'))

    @unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT"), "requires private WOTC game settings")
    def test_config_range(self):
        """Check the installed cone component's 3–4 interval against the game config."""
        ini = Path(os.environ["APX_GAME_CONFIG_ROOT"]) / "DefaultGameData_WeaponData.ini"
        raw = ini.read_text(encoding="latin-1")
        self.assertRegex(raw, r'(?i)Faceless_MeleeAoE_BaseDamage\s*=\s*\(Damage\s*=\s*3,\s*Spread\s*=\s*0,\s*PlusOne\s*=\s*50,')
