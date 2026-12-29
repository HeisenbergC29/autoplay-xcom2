"""Run poison-exit UC from declared costs and status through path selection and recording.

The native movement cache, visibility and action offers are deterministic doubles.
No WOTC VM, future combat hit or enemy readiness is simulated.
"""
from copy import copy
from math import sqrt
from types import SimpleNamespace as NS
from unittest.mock import Mock
import re
import unittest

import test_active_poison_effect as effects
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function


MISSION = CLASSES / "APX_MissionPlanner.uc"
REPOSITION = CLASSES / "APX_RepositionPlanner.uc"


def tile(x, y=0, z=1):
    """Provide one native tile footprint with value equality."""
    return NS(X=x, Y=y, Z=z)


def cast(kind):
    """Accept only native fields with the requested fixture class."""
    return lambda obj: obj if getattr(obj, "Class", "") == kind else None


def cost(points):
    """Create one ordinary action cost independent of the action name."""
    return NS(Class="X2AbilityCost_ActionPoints", AllowedTypes=UCArray(["standard"]),
              bAddWeaponTypicalCost=False, GetPointCost=Mock(return_value=points))


class PoisonExitTests(unittest.TestCase):
    """Check one nominal cone, two own shots, movement AP and the current poison effect."""

    def setUp(self):
        """Use the actual effect readers and separate own and hostile movement caches."""
        self.poison = effects.ActivePoisonEffectTests()
        self.poison.setUp()
        self.effect = self.poison.install(65, effects.stock_poison())
        self.own = self.poison.fx.own
        self.enemy = self.poison.fx.enemy
        self.history = self.poison.fx.history
        self.frame = object()
        self.history.GetGameStateFromHistory = lambda idx:self.frame if idx == self.history.index else None
        self.history.GetGameStateForObjectID.side_effect = lambda oid, mode="reference", index=None: (
            self.history.lookup(oid, mode, self.history.index if index is None else index))
        self.own.TileLocation = tile(8)
        self.own.stats["eStat_HP"] = 4
        self.own.GetArmorMitigationForUnitFlag.return_value = 0
        self.own.IsAbleToAct = lambda: True
        self.own.GetReference = lambda: NS(ObjectID=11)
        self.own.ActionPoints = UCArray(["standard", "standard"])
        self.enemy.UnitSize = 1
        self.enemy.IsMeleeOnly = lambda: True
        self.enemy.TileLocation = tile(0)
        self.enemy.stats["eStat_Mobility"] = 14
        self.enemy.Abilities = UCArray([NS(ObjectID=101)])
        self.hit = NS(Class="X2Effect_ApplyWeaponDamage", bApplyOnHit=True, DamageTag="",
                      TargetConditions=UCArray(), ApplyChance=0, ApplyChanceFn=None, bIgnoreBaseDamage=False,
                      EffectDamageValue=NS(Damage=3, Pierce=0), bIgnoreArmor=False)
        self.cone = NS(Class="X2AbilityMultiTarget_Cone", GetHitRange=lambda _:96 * sqrt(3**2 + 2.5**2),
                       GetConeLength=lambda _:288)
        self.attack = NS(AbilityTargetStyle=NS(Class="X2AbilityTarget_Cursor"), AbilityMultiTargetStyle=self.cone,
                         AbilityToHitCalc=NS(IsA=lambda kind:kind == "X2AbilityToHitCalc_StandardMelee"),
                         Hostility="offensive", AbilityCosts=UCArray([cost(1)]),
                         AbilityTargetEffects=UCArray([self.hit]), AbilityMultiTargetEffects=UCArray([self.hit]))
        self.skill = NS(OwnerStateObject=NS(ObjectID=21), bRemoved=False, SourceWeapon=NS(ObjectID=0),
                        GetMyTemplate=lambda:self.attack)
        self.history.objects[101] = self.skill
        self.costs = {5:4.5, 11:5.0}
        self.routes = {5:[8, 7, 6, 5], 11:[8, 9, 10, 11]}
        self.enemy_costs = {}
        self.poisoned = {8}
        self.other_hazards = set()
        self.hidden = set()
        self.lost_lanes = set()
        self.rejected = set()
        self.risks = {}
        self.own_cache = NS(UpdateTileCacheIfNeeded=Mock(), GetAllPathableTiles=self.list_tiles,
            GetPathCostToTile=lambda dest:self.costs[dest.X], BuildPathToTile=Mock(side_effect=self.build))
        self.enemy_cache = NS(UpdateTileCacheIfNeeded=Mock(),
            GetCacheOriginAndMaxCost=Mock(return_value=(tile(0), 28)), IsTileReachable=Mock(return_value=True),
            GetPathCostToTile=Mock(side_effect=lambda dest:self.enemy_costs.get(dest.X, abs(dest.X)*1.5)))
        self.enemy.GetVisualizer = Mock(return_value=NS(m_kReachableTilesCache=self.enemy_cache))
        self.own.GetVisualizer = lambda:NS(m_kReachableTilesCache=self.own_cache, GetMobility=lambda:10)
        self.world = NS(NumRebuilds=1, CanSeeTileToTile=Mock(side_effect=self.sight))
        self.recorder = NS(Marker=Mock())
        self.visibility = NS(GetVisibilityInfoFromRemoteLocation=Mock(side_effect=self.remote),
                             EvaluateConditions=Mock(return_value=True))
        self.rules = NS(VisibilityMgr=self.visibility, GetGameRulesCache_Unit=Mock(side_effect=self.actions))
        self.offers = UCArray()
        self.rifle = self.shot(201, 2, 45)
        self.pistol = self.shot(202, 1, 21)
        self.env = self.native_environment()
        self.bind_readers()
        self.bind_search()

    def shot(self, oid, points, value):
        """Install a legal single-target offer with an arbitrary display name and configured AP cost."""
        style = NS(Class="X2AbilityTarget_Single", IsA=lambda _:False,
                   ValidatePrimaryTargetOptionFromRemoteLocation=Mock(return_value=True))
        aim = NS(Class="X2AbilityToHitCalc_StandardAim", IsA=lambda _:False, bMeleeAttack=False,
                 bIndirectFire=False, bReactionFire=False, bMultiTargetOnly=False)
        template = NS(AbilityToHitCalc=aim, TargetingMethod=None, AbilityTargetStyle=style,
                      AbilityMultiTargetStyle=None, AbilityCosts=UCArray([cost(points)]))
        ability = NS(OwnerStateObject=NS(ObjectID=11), GetMyTemplateName=lambda:"RenamedShot",
                     GetMyTemplate=lambda:template, score=value, bRemoved=False)
        self.history.objects[oid] = ability
        self.offers.AddItem(NS(bInputTriggered=True, AvailableCode="AA_Success", bFreeAim=False,
            AbilityObjectRef=NS(ObjectID=oid), AvailableTargets=UCArray([NS(PrimaryTarget=NS(ObjectID=21))])))
        return ability

    def actions(self, ref, cache):
        """Restrict the action cache to the player-controlled actor."""
        self.assertEqual(11, ref.ObjectID)
        cache.AvailableActions = self.offers
        return True

    def list_tiles(self, output, budget):
        """Provide candidate destinations only within the requested blue search."""
        self.assertEqual(10, budget)
        output.extend(tile(x) for x in self.routes)

    def build(self, destination, output):
        """Return the native path or simulate an unavailable path."""
        output.extend(tile(x) for x in self.routes[destination.X])
        return destination.X not in self.rejected

    def sight(self, origin, destination, visibility):
        """Supply terrain LOS only, without invoking a hostile attack."""
        visibility.bVisibleDefaultToDefault = origin.X not in self.hidden
        return True

    def remote(self, owner, destination, target, visibility):
        """Support an independently blocked retained shot."""
        self.assertEqual((11, 21), (owner, target))
        visibility.bClearLOS = destination.X not in self.lost_lanes
        return True

    def exposure(self, soldier, position, enemies, reaches, weights):
        """Retain the production melee floor unless a test adds a separate threat."""
        self.assertEqual(len(enemies), len(reaches))
        return self.risks.get(position.X, self.env["MeleeReachRisk"](abs(position.X), reaches[0]))

    def native_environment(self):
        """Provide stock types, units and native-only boundaries to the UC translator."""
        env = dict(XCOMHISTORY=self.history, XWORLD=self.world, TACTICALRULES=self.rules,
            XComGameState_Unit=lambda x:x, XComGameState_Ability=lambda x:x, XGUnit=lambda x:x,
            X2WeaponTemplate=lambda x:x, eHostility_Offensive="offensive", eStat_HP="eStat_HP",
            eStat_ShieldHP="eStat_ShieldHP", eStat_Mobility="eStat_Mobility",
            StandardActions=2, StandardPoint="standard", MetersToUnits=64, StepSize=96,
            MeleeRange=2.4, INDEX_NONE=-1, MaxCandidateTiles=64, AttackAbilities=UCArray(["RenamedShot"]),
            New=NS, Copy=copy, FMax=max, FMin=min, Max=max, Min=min,
            Clamp=lambda n, low, high:min(max(low, n), high), SightFilter=[],
            Intel=NS(EnableFullIntel=True, CanPlanAtTile=lambda *_:True),
            VisibilityHelpers=NS(CanSquadSeeLocation=lambda _id, pos:pos.X not in self.hidden),
            IsKnownCombatTile=lambda _:True, IsSupportedCombatDestination=lambda *_:True,
            NearestSupportDistance=lambda *_:3, ShouldEvacuate=lambda _:False, HasLegalMove=lambda _:True,
            IsSupportedAdvanceDestination=lambda *_:True, IsSupportedAdvanceStep=lambda *_:True,
            GetVisibleThreats=lambda soldier, out:out.AddItem(NS(ObjectID=21)),
            GetThreatWeights=lambda soldier, enemies, out:out.extend([1]*len(enemies)),
            ExposureRisk=self.exposure, TileDistance=lambda a,b:sqrt((a.X-b.X)**2+(a.Y-b.Y)**2+0.25*(a.Z-b.Z)**2),
            Hazard=NS(NeedsPoisonEscape=lambda unit:unit.TileLocation.X in self.poisoned,
                HasBlockingHazard=lambda _,pos:pos.X in self.poisoned or pos.X in self.other_hazards,
                CanCrossStartingPoisonTile=lambda _,pos,left:not left and pos.X in self.poisoned and pos.X not in self.other_hazards),
            Combat=NS(ScoreAttack=lambda ability,*_:ability.score, IsVisibleHostile=lambda *_:True,
                AdditionalTargetsAreSafe=lambda *_:True,
                PreviewDamageAfterArmor=load_uc_function(CLASSES / "APX_CombatPlanner.uc", "PreviewDamageAfterArmor")),
            ActionPointsAfterBlueMove=lambda unit,points:points.extend(unit.ActionPoints[:-1]) is None,
            ReadEffect=self.poison.read, ReadClock=self.poison.read_clock, ReadTick=self.poison.read_damage)
        for kind in ("X2AbilityTarget_Single", "X2AbilityTarget_Cursor", "X2AbilityTarget_MovingMelee",
                     "X2AbilityCost_ActionPoints", "X2AbilityMultiTarget_Cone", "X2Effect_ApplyWeaponDamage",
                     "X2AbilityToHitCalc_StandardAim"):
            env[kind] = cast(kind)
        for name in ("MeleeReachRisk", "MeleeMovementActions", "MeleeReachFromBudget", "PoisonApproachPenalty",
                     "ScorePoisonEscape", "PoisonLaneTempo", "PoisonExitRank", "ApplyConstructiveSoftPenalty"):
            env[name] = load_uc_function(MISSION, name)
        return env

    def bind(self, method, params, changes=(), source=MISSION):
        """Adapt class syntax, value copies and out arguments of actual UC helpers."""
        body = function_body(source.read_text(), method)
        for old, new in changes:
            self.assertIn(old, body, method)
            body = body.replace(old, new)
        for old, new in (
                ("class'APX_FullIntel'.default.", "Intel."), ("class'APX_FullIntel'.static.", "Intel."),
                ("class'APX_CombatPlanner'.static.", "Combat."), ("class'APX_RepositionPlanner'.static.", ""),
                ("class'X2TacticalVisibilityHelpers'.static.", "VisibilityHelpers."),
                ("class'APX_CombatPlanner'.default.AttackAbilities", "AttackAbilities"),
                ("class'UITacticalHUD_EnemyPreview'.default.LivingHostileGameplayVisibleFilter", "SightFilter"),
                ("class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER", "MetersToUnits"),
                ("class'XComWorldData'.const.WORLD_StepSize", "StepSize"),
                ("class'XComWorldData'.const.WORLD_Melee_Range_Meters", "MeleeRange"),
                ("class'X2CharacterTemplateManager'.default.StandardActionsPerTurn", "2"),
                ("class'X2CharacterTemplateManager'.default.StandardActionPoint", "StandardPoint"),
                ("default.MaxCandidateTiles", "MaxCandidateTiles"),
                ("local GameRulesCache_VisibilityInfo Visibility;", "Visibility = New();"),
                ("foreach Ability.GetMyTemplate().AbilityCosts(Cost)", "for Cost in Ability.GetMyTemplate().AbilityCosts"),
                ("foreach Ability.GetMyTemplate().AbilityTargetEffects(Effect)",
                 "for Effect in Ability.GetMyTemplate().AbilityTargetEffects"),
                ("for (Index = 0; Index < Enemies.Length; ++Index)", "for Index in range(Enemies.Length)"),
                ("for (Sample = 0; Sample < Count; ++Sample)", "for Sample in range(Count)"),
                ("for (Step = 1; Step < CandidatePath.Length; ++Step)", "for Step in range(1, CandidatePath.Length)")):
            body = body.replace(old, new)
        body = body.replace("ClockEvidence = ClockEvidence @ ", 'ClockEvidence = ClockEvidence + " " + ')
        if method == "PoisonExitTick":
            body = body.replace("ClockEvidence", "Detail")
            body = re.sub(r"return ([^;]+);", r"return (\1, Detail);", body)
        if method == "GetMoveAttackOptions":
            body += "return (BestNow, BestAfterMove, RetainedAbility, RetainedTarget, BackupAfterMove, BackupAbility, BackupTarget);"
        body = re.sub(r"class'(X2\w+)'", r'"\1"', body)
        self.env[method] = compile_fragment(method, params, body, self.env)

    def bind_readers(self):
        """Wire scalar outputs through the actual AP, poison and melee metadata readers."""
        self.bind("GetMeleeThreatReach", "Enemy,ReachAbility=None,StrikeTiles=0,MoveBudgetAP=0", (
            ("return -1.0;", "return (-1.0, ReachAbility, StrikeTiles, MoveBudgetAP);"),
            ("return BestReach;", "return (BestReach, ReachAbility, StrikeTiles, MoveBudgetAP);")))
        self.bind("CanAttackWithActionPoints", "Ability,UnitState,Points", (
            ("for (TypeIndex = 0; TypeIndex < APCost.AllowedTypes.Length; ++TypeIndex)",
             "for TypeIndex in range(APCost.AllowedTypes.Length)"),
            ("for (PointIndex = 0; PointIndex < Points.Length; ++PointIndex)",
             "for PointIndex in range(Points.Length)")))
        self.bind("GetMoveAttackOptions", "UnitState,VisibleEnemies,Lines=None", (
            ("local GameRulesCache_Unit Cache;", "Cache = New();"),
            ("return;", "return (BestNow, BestAfterMove, RetainedAbility, RetainedTarget, BackupAfterMove, BackupAbility, BackupTarget);"),))
        self.bind("PoisonExitTick", "Soldier,HistoryIndex", (
            ("if (!class'APX_UnitStats'.static.ReadActivePoisonEffect(",
             "Valid, EffectID = ReadEffect("),
            ("Soldier.ObjectID, EffectID))", "Soldier.ObjectID, 0); if (!Valid)"),
            ("if (!class'APX_UnitStats'.static.ReadActivePoisonClock(", "Valid, Remaining, ClockUnit = ReadClock("),
            ("EffectID, Remaining, ClockUnit)", 'EffectID, 0, ""); if (!Valid'),
            ("if (!class'APX_UnitStats'.static.ReadActivePoisonTickDamage(",
             "Valid, TickDamage = ReadTick("),
            ("EffectID, TickDamage))", "EffectID, 0); if (!Valid)")))
        self.bind("PoisonMeleeHit", "Ability,Armor")
        self.bind("PoisonApproachCache", "Enemy", (
            ("Visualizer.m_kReachableTilesCache.GetCacheOriginAndMaxCost(Origin, CacheLimit);",
             "Origin, CacheLimit = Visualizer.m_kReachableTilesCache.GetCacheOriginAndMaxCost();"),))
        self.bind("GatherPoisonApproaches", "Soldier,BlueMobility,Enemies,Reaches,Profiles", (
            ("local PoisonMeleeProfile Profile;", "Profile = New();"),
            ("Reaches[Index] = GetMeleeThreatReach(Enemy, Ability, StrikeTiles, MoveAP);",
             "Reaches[Index], Ability, StrikeTiles, MoveAP = GetMeleeThreatReach(Enemy);"),
            ("Profiles.AddItem(Profile);", "Profiles.AddItem(Copy(Profile));")))

    def bind_search(self):
        """Keep all original safety, budget, ranking and marker branches in the fixture."""
        self.bind("PoisonApproachCost", "Soldier,Destination,Profile,Distance", (
            ("FromTile = Profile.Origin;", "FromTile = Copy(Profile.Origin);"),))
        self.bind("EvaluatePoisonApproaches", "Soldier,Destination,Profiles,Health,TickDamage,Result")
        self.bind("PoisonExitShotLane", "Soldier,Tile,Ability,Target", source=REPOSITION)
        self.bind("DescribePoisonExit", "UnitID,Destination,Risk,TickDamage,Now,AfterAP,Lane,BaseScore,Rank,Score,ClockEvidence,BackupAP,BackupLane")
        self.bind("IsCleanPoisonExit", "UnitState,CandidatePath,Tile,bRequireSupport,Support")
        self.bind("ChoosePoisonEscape", "UnitState,Path,Recorder", (
            ("local array<TTile> Tiles, CandidatePath;", "Tiles = UCArray(); CandidatePath = UCArray();"),
            ("local array<float> Reaches, Weights;", "Reaches = UCArray(); Weights = UCArray();"),
            ("local PoisonExitRisk ExitRisk, BestExitRisk;", "ExitRisk = New();"),
            ("BestExitRisk = ExitRisk;", "BestExitRisk = Copy(ExitRisk);"),
            ("TickDamage = PoisonExitTick(UnitState, HistoryIndex, ClockEvidence);",
             "TickDamage, ClockEvidence = PoisonExitTick(UnitState, HistoryIndex);"),
            ("GetMoveAttackOptions(UnitState, Enemies, BestNow, BestAfter, none, RetainedAbility, RetainedTarget,\n"
             "        BackupAfter, BackupAbility, BackupTarget);",
             "BestNow, BestAfter, RetainedAbility, RetainedTarget, BackupAfter, BackupAbility, BackupTarget = "
             "GetMoveAttackOptions(UnitState, Enemies);"),
            ("/ Max(1, Count - 1)", "// Max(1, Count - 1)"),
            ("return false;", "return (false, Path, Score);"),
            ("return Path.Length > 1;", "return (Path.Length > 1, Path, Score);")))

    def choose(self):
        """Start the planner with a stale output path that must always be replaced."""
        self.recorder.Marker.reset_mock()
        return self.env["ChoosePoisonEscape"](self.own, UCArray([tile(99)]), self.recorder)

    def test_two_clean_exits_prefer_the_more_expensive_enemy_approach(self):
        """Actual UC entry, declaration, cache, three-step paths, candidate ranking and diagnostic."""
        found, path, score = self.choose()
        self.assertTrue(found)
        self.assertEqual(tile(11), path[-1])
        self.assertGreater(score, 0)
        self.recorder.Marker.assert_called_once()
        kind, detail = self.recorder.Marker.call_args.args
        self.assertEqual("poison_exit_candidate", kind)
        for part in ("unit=11", "end_x=11", "approach=cached_cost", "nominal_hit=3", "possible_tick=1",
                     "attack_now=45", "attack_after_ap=21", "remote_lane=1"):
            self.assertIn(part, detail)
        self.assertEqual(1, self.enemy_cache.UpdateTileCacheIfNeeded.call_count)
        self.assertEqual(1, self.rules.GetGameRulesCache_Unit.call_count)
        self.assertEqual(["standard", "standard"], self.own.ActionPoints)
        self.assertEqual(tile(0), self.enemy.TileLocation)

    def profiles(self):
        """Read a fresh aligned threat array and independent approach records."""
        reaches, profiles = UCArray(), UCArray()
        self.env["GatherPoisonApproaches"](self.own, 10, UCArray([NS(ObjectID=21)]), reaches, profiles)
        return reaches, profiles

    def test_longest_installed_attack_keeps_its_own_geometry_and_cost(self):
        """A longer strike with no movement cannot borrow the cheaper action's move."""
        read = self.env["GetMeleeThreatReach"]
        reach, ability, strike, points = read(self.enemy)
        self.assertAlmostEqual(14/1.5 + sqrt(15.25), reach)
        self.assertEqual((self.skill, sqrt(15.25), 1), (ability, strike, points))
        other = copy(self.skill)
        template = copy(self.attack)
        template.AbilityTargetStyle = NS(Class="X2AbilityTarget_Single", OnlyIncludeTargetsInsideWeaponRange=True,
                                         GetHitRange=lambda _:6*96)
        template.AbilityMultiTargetStyle = None
        template.AbilityCosts = UCArray([cost(2)])
        other.GetMyTemplate = lambda:template
        self.enemy.Abilities.AddItem(NS(ObjectID=102))
        self.history.objects[102] = other
        self.assertEqual((reach, ability, strike, points), read(self.enemy))
        self.skill.bRemoved = True
        self.assertEqual((6, other, 6, 0), read(self.enemy))
        template.AbilityCosts = UCArray([cost(3)])
        self.assertEqual(-1, read(self.enemy)[0])

    def test_movement_budget_respects_separate_attack_and_moving_melee(self):
        """A two-point independent strike can hit in place, a moving strike uses its adjustment."""
        self.attack.AbilityCosts = UCArray([cost(2)])
        reaches, profiles = self.profiles()
        self.assertAlmostEqual(sqrt(15.25), reaches[0])
        self.assertEqual((0, 3, None), (profiles[0].MoveBudget, profiles[0].StrikeTiles, profiles[0].Cache))
        self.enemy.GetVisualizer.assert_not_called()
        estimate = self.env["PoisonApproachCost"]
        self.assertEqual(0, estimate(self.own, tile(3), profiles[0], 3))
        self.assertEqual(-1, estimate(self.own, tile(4), profiles[0], 4))
        self.attack.AbilityTargetStyle = NS(Class="X2AbilityTarget_MovingMelee", MovementRangeAdjustment=1)
        self.attack.AbilityMultiTargetStyle = None
        self.assertEqual(14, self.profiles()[1][0].MoveBudget)
        self.attack.AbilityTargetStyle.MovementRangeAdjustment = 0
        self.assertEqual(28, self.profiles()[1][0].MoveBudget)
        self.attack.AbilityTargetStyle.MovementRangeAdjustment = -1
        self.assertEqual(([-1], []), self.profiles())

    def test_hit_uses_template_and_source_once_with_armor_and_pierce(self):
        """The cone shares an effect on both lists. A source may supply additional damage."""
        read = self.env["PoisonMeleeHit"]
        self.assertEqual(2, read(self.skill, 1))
        self.skill.SourceWeapon.ObjectID = 33
        self.skill.GetSourceWeapon = lambda:NS(OwnerStateObject=NS(ObjectID=21),
            GetMyTemplate=lambda:NS(BaseDamage=NS(Damage=2, Pierce=1)))
        self.assertEqual(4, read(self.skill, 2))
        self.hit.bIgnoreBaseDamage = True
        self.hit.bIgnoreArmor = True
        self.assertEqual(3, read(self.skill, 5))
        self.hit.ApplyChance = 40
        self.assertEqual(-1, read(self.skill, 0))
        self.assertEqual(-1, read(None, 0))

    def test_tick_reads_one_possible_hit_and_preserves_unknown(self):
        """Remaining time, absence, stale history and an unsupported tick are distinct."""
        read = self.env["PoisonExitTick"]
        self.assertEqual((1, "poison_clock=turns poison_remaining=3"), read(self.own, 42))
        self.assertEqual((-1, "poison_clock=unknown"), read(self.own, 41))
        self.effect.GetX2Effect().ApplyOnTick[0].EffectDamageValue.Spread = 1
        self.assertEqual((-1, "poison_clock=turns poison_remaining=3"), read(self.own, 42))
        self.effect.bRemoved = True
        self.assertEqual((0, "poison_clock=absent"), read(self.own, 42))

    def test_projection_keeps_only_the_affordable_target(self):
        """A valid rifle offer loses its AP while the pistol still needs a remote line."""
        read = self.env["GetMoveAttackOptions"]
        refs = UCArray([NS(ObjectID=21)])
        self.assertEqual((45, 21, self.pistol, self.enemy, 0, None, None), read(self.own, refs))
        self.own.ActionPoints.pop()
        self.offers[0].AvailableCode = "AA_CannotAfford_ActionPoints"
        self.assertEqual((21, 0, None, None, 0, None, None), read(self.own, refs))
        self.rules.GetGameRulesCache_Unit.return_value = False
        self.rules.GetGameRulesCache_Unit.side_effect = None
        self.assertEqual((0, 0, None, None, 0, None, None), read(self.own, refs))

    def test_remote_lane_and_rank_are_bounded(self):
        """Distinguish a blocked line, no observation and a positive remote target."""
        lane = self.env["PoisonExitShotLane"]
        args = (self.own, tile(11), self.pistol, self.enemy)
        self.assertEqual(1, lane(*args))
        self.lost_lanes.add(11)
        self.assertEqual(0, lane(*args))
        self.lost_lanes.clear()
        self.pistol.GetMyTemplate().AbilityTargetStyle.ValidatePrimaryTargetOptionFromRemoteLocation.return_value = False
        self.assertEqual(0, lane(*args))
        self.pistol.GetMyTemplate().AbilityToHitCalc.bReactionFire = True
        self.assertEqual(-1, lane(*args))
        rank = self.env["PoisonExitRank"]
        self.assertEqual([20, 67, 70], [rank(80, 10, 100, status) for status in (0, -1, 1)])
        self.assertEqual(70, rank(80, 10, 0, -1))

    def test_approach_cache_requires_full_intel_and_current_origin(self):
        """Do not infer a future turn budget from the cache or read it through fog."""
        read = self.env["PoisonApproachCache"]
        self.env["Intel"].EnableFullIntel = False
        self.assertIsNone(read(self.enemy))
        self.enemy.GetVisualizer.assert_not_called()
        self.env["Intel"].EnableFullIntel = True
        self.enemy_cache.GetCacheOriginAndMaxCost.return_value = (tile(4), 20)
        self.assertIsNone(read(self.enemy))
        self.enemy_cache.GetCacheOriginAndMaxCost.return_value = (tile(0), 999)
        self.assertIs(self.enemy_cache, read(self.enemy))
        self.assertEqual(14, self.profiles()[1][0].MoveBudget)

    def test_over_budget_missing_and_blocked_approaches_are_uncertain(self):
        """Only a measured approach within residual mobility and direct LOS is supported."""
        profile = self.profiles()[1][0]
        read = self.env["PoisonApproachCost"]
        args = (self.own, tile(11), profile, 11)
        self.assertEqual(12, read(*args))
        probe = self.enemy_cache.GetPathCostToTile.call_args.args[0]
        self.assertEqual(tile(8), probe)
        self.enemy_costs[probe.X] = 14
        self.assertEqual(14, read(*args))
        for value in (14.1, 0, -1):
            self.enemy_costs[probe.X] = value
            self.assertEqual(-1, read(*args))
        self.enemy_costs.clear()
        self.hidden.add(probe.X)
        self.assertEqual(-1, read(*args))
        self.hidden.clear()
        self.enemy_cache.IsTileReachable.return_value = False
        self.assertEqual(-1, read(*args))
        self.assertEqual(-1, read(self.own, tile(3, z=2), profile, 3))

    def test_poison_plus_one_hit_and_shield_change_pressure(self):
        """An otherwise survivable hit can cross the nominal threshold with one tick."""
        risk = self.env["PoisonApproachPenalty"]
        known = risk(6, 13, 3, 5, 14, 3, 4, 1)
        self.assertGreater(known, risk(6, 13, 3, 5, 14, 3, 4, 0))
        self.assertGreater(known, risk(6, 13, 3, 5, 14, 3, 5, 1))
        self.assertGreater(known, risk(6, 13, 3, 11, 14, 3, 4, 1))
        self.assertGreater(known, risk(6, 13, 3, -1, 14, 3, 4, 1))
        self.assertGreater(risk(6, 13, 3, -1, 14, -1, 4, -1), 0)
        self.assertEqual(0, risk(14, 13, 3, -1, 14, 3, 4, 1))

    def test_multiple_contacts_reuse_maximum_and_clear_stale_fields(self):
        """No duplicate penalty for the same threat and no scored residue on a later exit."""
        evaluate = self.env["EvaluatePoisonApproaches"]
        profile = self.profiles()[1][0]
        state = NS()
        evaluate(self.own, tile(5), UCArray([profile]), 4, 1, state)
        once = state.Penalty
        evaluate(self.own, tile(5), UCArray([profile, profile]), 4, 1, state)
        self.assertEqual(once, state.Penalty)
        evaluate(self.own, tile(20), UCArray([profile]), 4, 1, state)
        self.assertEqual(("outside_sample", 0, -1), (state.Basis, state.Penalty, state.Hit))
        evaluate(self.own, tile(5), UCArray(), 4, 1, state)
        self.assertEqual("no_profile", state.Basis)

    def test_route_must_match_origin_and_endpoint_and_only_cross_a_poison_prefix(self):
        """Actual route helper rejects wrong paths, a second cloud and hidden steps."""
        check = self.env["IsCleanPoisonExit"]
        self.poisoned.add(7)
        for xs, expected in (([8,7,6,5], True), ([8,7], False), ([8,7,6,7,5], False),
                             ([7,6,5], False), ([8,7,6], False), ([8]*64 + [5], False)):
            self.assertEqual(expected, check(self.own, UCArray(map(tile, xs)), tile(5), True, 3))
        self.hidden.add(6)
        self.assertFalse(check(self.own, UCArray(map(tile, [8,7,6,5])), tile(5), True, 3))

    def test_single_exit_no_exit_and_stale_world_never_override_guards(self):
        """Keep the sole admissible exit constructive and distinguish its base from squad utility."""
        self.other_hazards.add(10)
        found, path, score = self.choose()
        self.assertTrue(found)
        self.assertEqual(tile(5), path[-1])
        detail = dict(pair.split("=") for pair in self.recorder.Marker.call_args.args[1].split())
        self.assertAlmostEqual(73.35, float(detail["base_score"]))
        self.assertAlmostEqual(73.35 - 24*(1-0.3*3/14), score)
        self.assertGreater(score, 2)
        self.other_hazards.add(6)
        self.assertEqual((False, [], -10000), self.choose())
        self.recorder.Marker.assert_not_called()
        self.other_hazards.clear()
        self.risks.update({5:34, 11:35})
        self.assertEqual((False, [], -10000), self.choose())
        self.risks.clear()

        def change_world(destination, output):
            """Model an intervening world rebuild during the native path request."""
            self.world.NumRebuilds += 1
            return self.build(destination, output)

        self.own_cache.BuildPathToTile.side_effect = change_world
        self.assertEqual((False, [], -10000), self.choose())
        self.recorder.Marker.assert_not_called()

    def test_exit_choice_responds_to_the_lane_and_cache_uncertainty(self):
        """Remote shot geometry decides a close comparison with unchanged current AP."""
        self.attack.AbilityCosts = UCArray([cost(2)])
        # Isolate LOS. The ordinary directional risk otherwise vetoes the near exit.
        self.risks.update({5:10, 8:10, 11:10})
        self.assertEqual(tile(5), self.choose()[1][-1])
        self.lost_lanes.add(5)
        self.assertEqual(tile(11), self.choose()[1][-1])
        self.lost_lanes.clear()
        self.risks.clear()
        self.attack.AbilityCosts = UCArray([cost(1)])
        self.enemy.GetVisualizer.return_value = None
        self.assertEqual(tile(11), self.choose()[1][-1])
        detail = self.recorder.Marker.call_args.args[1]
        self.assertIn("approach=unverified cost=-1", detail)
        self.assertNotIn("enemy=", detail)
        self.assertNotIn("target=", detail)

    def test_strict_exposure_gate_beats_a_retained_shot(self):
        """A blocked shot at the far exit cannot admit the vetoed near destination."""
        self.attack.AbilityCosts = UCArray([cost(2)])
        self.lost_lanes.add(11)
        self.assertEqual(tile(11), self.choose()[1][-1])
        self.rejected.add(11)
        self.assertEqual((False, [], -10000), self.choose())
