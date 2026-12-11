"""Exercise the wounded combat comparison on actual UC with native APIs doubled."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_precontact_poison import Vector
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_live_unit_stats import UCArray
from test_ui_gating import function_body
from uc_math import load_uc_function


REPOSITION = CLASSES / "APX_RepositionPlanner.uc"
FLANK = CLASSES / "APX_FlankForecast.uc"
MISSION = CLASSES / "APX_MissionPlanner.uc"
CONTROLLER = CLASSES / "APX_Controller.uc"


class WoundedMoveTests(unittest.TestCase):
    """Keep the known weapon, point budget and remote geometry independently controllable."""

    def setUp(self):
        """Fixture for a basic shot and one nominal rifle threat in the same frame."""
        self.start, self.end = NS(X=7, Z=1), NS(X=10, Z=1)
        self.shooter = NS(ObjectID=11, TileLocation=self.start, NumActionPoints=lambda:2, GetArmorMitigationForUnitFlag=lambda:0,
                          GetCurrentStat=lambda stat: 2 if stat == "eStat_HP" else 0)
        self.enemy = NS(ObjectID=21, TileLocation=NS(X=0, Z=1), GetVisibilityRadius=lambda:18,
                        GetArmorMitigationForUnitFlag=lambda:0, IsImmuneToDamage=lambda _:False,
                        GetCurrentStat=lambda stat:8 if stat == "eStat_HP" else 0)
        self.history = NS(GetGameStateForObjectID=lambda *_:self.enemy,
                          GetCurrentHistoryIndex=Mock(return_value=20))
        self.world = NS(GetPositionFromTileCoordinates=lambda tile:Vector(float(tile.X*96)),
                        CanSeeTileToTile=Mock(return_value=True))
        self.weapon = NS(BaseDamage=NS(Damage=4, Spread=1, Pierce=0, PlusOne=0), iRange=-1,
                         RangeAccuracy=UCArray([0]*10 + [-14]))
        self.attack = NS(GetMyTemplate=lambda:NS(AbilityTargetStyle=NS(
            OnlyIncludeTargetsInsideWeaponRange=True,
            ValidatePrimaryTargetOptionFromRemoteLocation=Mock(return_value=True))))
        self.forecast = NS(TargetUnit=self.enemy, Weapon=self.weapon, Ability=self.attack, NativeChance=49,
                           NativeScore=28.32, CoverRecovery=40, CurrentRangeModifier=0, bIgnoreCover=False,
                           bCurrentNativeHeightAdvantage=False, NominalMissDamage=0)
        self.refs = UCArray([NS(ObjectID=21)])
        self.remote_los = True
        self.cover = "high"
        self.upgrade = NS(BonusDamage=NS(Tag="Miss", Damage=1, Spread=0, Pierce=0, DamageType=""))
        self.miss_effect = NS(Class="X2Effect_ApplyWeaponDamage", bApplyOnHit=False, bApplyOnMiss=True,
                              bIgnoreBaseDamage=True, DamageTag="Miss", bAllowWeaponUpgrade=True,
                              TargetConditions=UCArray(), ApplyChance=0, ApplyChanceFn=None, bIgnoreArmor=False)
        self.loaded = NS(GetMyWeaponUpgradeTemplateNames=lambda:UCArray(["RenamedStock"]))
        self.visibility = NS(GetVisibilityInfoFromRemoteLocation=self.read_remote, EvaluateConditions=Mock(return_value=True))
        self.own_stat = dict(XCOMHISTORY=self.history, XWORLD=self.world,
            TACTICALRULES=NS(VisibilityMgr=self.visibility), eReturnType_Reference="reference",
            eStat_HP="eStat_HP", eStat_ShieldHP="eStat_ShieldHP", VSize=lambda vector:abs(vector.X),
            METERSTOUNITS=lambda meters:meters*64, StepUnits=96,
            CT_Standing="high", CT_MidLevel="low", CT_None="open", SightFilter=[], HeightAim=20,
            FMax=max, Max=max, FMin=min, FClamp=self.clamp, Clamp=self.clamp, LowCover=20, HighCover=40,
            X2AbilityTarget_Single=lambda style:style, XComGameState_Unit=lambda unit:unit,
            X2Effect_ApplyWeaponDamage=lambda effect:effect, X2WeaponUpgradeTemplate=lambda upgrade:upgrade,
            ItemTemplates=NS(FindItemTemplate=lambda _:self.upgrade), Struct=NS,
            Combat=NS(PreviewDamageAfterArmor=lambda damage, armor, pierce, _:max(1, damage-max(0, armor-pierce))),
            Mission=NS(ApplyConstructiveSoftPenalty=load_uc_function(MISSION, "ApplyConstructiveSoftPenalty")),
            AuthorizedPair=lambda *_:True, Intel=NS(CanPlanAtTile=lambda *_:True),
            FindProbeActions=Mock(return_value=(True, NS(), self.attack)), SourceTemplate=lambda *_:self.weapon)
        self.bind_actual_helpers()

    @staticmethod
    def clamp(value, lower, upper):
        """Use the Unreal numeric clamp contract in the Python fixtures."""
        return min(upper, max(lower, value))

    def read_remote(self, _soldier, _tile, _target, output):
        """Supply only a cover direction and a remote current-geometry LOS result."""
        output.bClearLOS = self.remote_los
        output.TargetCover = self.cover
        return True

    def bind(self, path, method, args, replacements=()):
        """Translate the stated native syntax without replacing game-policy branches."""
        body = function_body(path.read_text(), method)
        for before, after in (
                ("class'APX_CombatPlanner'.static.", "Combat."), ("class'APX_MissionPlanner'.static.", "Mission."),
                ("class'XComWorldData'.const.WORLD_StepSize", "StepUnits"),
                ("class'X2TacticalGameRuleset'.default.UnitHeightAdvantageBonus", "HeightAim"),
                ("class'X2AbilityToHitCalc_StandardAim'.default.LOW_COVER_BONUS", "LowCover"),
                ("class'X2AbilityToHitCalc_StandardAim'.default.HIGH_COVER_BONUS", "HighCover"),
                ("class'UITacticalHUD_EnemyPreview'.default.LivingHostileGameplayVisibleFilter", "SightFilter"),
                ("class'X2ItemTemplateManager'.static.GetItemTemplateManager()", "ItemTemplates"),
                ("class'X2Effect_ApplyWeaponDamage'", '"X2Effect_ApplyWeaponDamage"'),
                ("class'APX_FullIntel'.static.", "Intel."),
                ("class'APX_FlankForecast'.static.", "Threat."), *replacements):
            body = body.replace(before, after)
        # This translator supports Detail for UC string concatenation.
        body = re.sub(r"\bEvidence\b", "Detail", body)
        fn = compile_fragment(method, args, body, self.own_stat)
        self.own_stat[method] = fn
        return fn

    def bind_actual_helpers(self):
        """Bridge the cache output boundaries and use the exact scoring, threat and geometry methods."""
        for name in ("RangeBandIndex", "ProjectedHitChance", "ProjectedShotScore", "MissDamageValue"):
            self.own_stat[name] = load_uc_function(REPOSITION, name)
        self.bind(REPOSITION, "ReadNominalMissDamage", "Template,Weapon,Target", (
            ("local X2Effect_ApplyWeaponDamage Miss;", "Miss = none;"),
            ("local float Damage, Armor, Health;", "Damage = 0.0;")))
        self.own_stat["Threat"] = NS(EstimateStandingShotDamage=self.bind(
            FLANK, "EstimateStandingShotDamage", "Soldier,Enemy,Destination,HistoryIndex,ObservedEnemies", (
                ("if (!FindProbeActions(Soldier, Enemy, HistoryIndex, ObservedEnemies, Move, Shot))",
                 "Found, Move, Shot = FindProbeActions(Soldier, Enemy, HistoryIndex, ObservedEnemies); if (!Found)"),
                ("local GameRulesCache_VisibilityInfo Visibility;", "Visibility = Struct();"))))
        self.bind(REPOSITION, "ReadDestinationShotThreat", "Soldier,Destination,VisibleEnemies,HistoryIndex,Health", (
            ("local float Damage, Largest;", "Largest = 0;"), ("local bool bIncomplete;", "bIncomplete = false;")))
        self.bind(REPOSITION, "ScoreWoundedMove", "BaseScore,RiskReduction,Health,ThreatDamage,Now,AfterAP,AfterGeometry")
        self.bind(REPOSITION, "ProjectSafeAreaShotAtTile", "Soldier,Tile,Forecasts,NativeScore,ProjectedScore,NativeChance,ProjectedChance,bWoundedComparison=False", (
            ("local GameRulesCache_VisibilityInfo Visibility, EmptyVisibility;", "EmptyVisibility = Struct();"),
            ("return false;", "return (false, NativeScore, ProjectedScore, NativeChance, ProjectedChance);"),
            ("return ProjectedScore > 0.0;", "return (ProjectedScore > 0.0, NativeScore, ProjectedScore, NativeChance, ProjectedChance);")))
        self.own_stat["GatherForecasts"] = Mock(
            side_effect=lambda _soldier, _refs, forecasts, *_options:forecasts.append(self.forecast))
        projection = ("if (ProjectSafeAreaShotAtTile(Soldier, Destination, Forecasts,\n"
                      "            PairedNative, AfterGeometry, NativeChance, ProjectedChance, true))")
        self.compare = self.bind(REPOSITION, "CompareWoundedMove",
            "Soldier,Destination,VisibleEnemies,BaseScore,CurrentRisk,DestinationRisk,BestNow,AfterAP,Detail", (
                ("local XComGameState_Ability OpeningShot;", "OpeningShot = none;"),
                ("local float Health, Damage, AfterGeometry, PairedNative, Score;", "PairedNative = 0;"),
                ("local int HistoryIndex, NativeChance, ProjectedChance;", "NativeChance = 0; ProjectedChance = 0;"),
                (projection, "Found, PairedNative, AfterGeometry, NativeChance, ProjectedChance = "
                 "ProjectSafeAreaShotAtTile(Soldier, Destination, Forecasts, PairedNative, AfterGeometry, NativeChance, ProjectedChance, true); if (Found)"),
                ("return BaseScore;", "return (BaseScore, Evidence);"), ("return Score;", "return (Score, Evidence);")))

    def test_native_miss_upgrade_is_matched_by_damage_tag(self):
        """A 17% legal shot keeps nominal miss value, with no lookup by gun or item label."""
        read = self.own_stat["ReadNominalMissDamage"]
        template = NS(AbilityTargetEffects=UCArray([self.miss_effect]))
        self.assertEqual(1, read(template, self.loaded, self.enemy))
        self.assertAlmostEqual(6.64, self.own_stat["MissDamageValue"](17, 1))
        self.upgrade.BonusDamage.Tag = "Other"
        self.assertEqual(0, read(template, self.loaded, self.enemy))
        self.upgrade.BonusDamage.Tag = "Miss"
        self.miss_effect.bApplyOnMiss = False
        self.assertEqual(0, read(template, self.loaded, self.enemy))

    def test_standing_threat_has_distinct_clear_blocked_and_unknown_outcomes(self):
        """Endpoint risk is geometry plus known installed weapon bounds, never enemy AP or ammunition."""
        estimate = self.own_stat["Threat"].EstimateStandingShotDamage
        args = (self.shooter, self.enemy, self.end, 20, self.refs)
        self.assertEqual(5, estimate(*args))
        self.world.CanSeeTileToTile.return_value = False
        self.assertEqual(0, estimate(*args))
        self.world.CanSeeTileToTile.return_value = True
        self.weapon.iRange = 7
        self.assertEqual(0, estimate(*args))
        self.weapon.iRange = -1
        self.own_stat["FindProbeActions"].return_value = (False, None, None)
        self.assertEqual(-1, estimate(*args))
        self.assertEqual(-1, self.own_stat["ReadDestinationShotThreat"](
            self.shooter, self.end, self.refs, 20, 2))

    def test_wounded_score_retains_a_withdrawal_with_no_standing_enemy_line(self):
        """Safe relief can beat even a strong shot or a shot lost to the last AP."""
        score = self.own_stat["ScoreWoundedMove"]
        self.assertEqual(62, score(62, 16, 2, 0, 49, 0, 0))
        self.assertLess(score(62, 16, 2, 5, 49, 28, 20), 40)
        self.assertGreater(score(62, 16, 2, -1, 49, 28, -1), score(62, 16, 2, 5, 49, 28, 18))
        self.assertEqual(62, score(62, 16, 2, 5, 0, 0, -1))

    def test_e2e_d64_move_competes_using_real_remote_projection(self):
        """Actual compare uses the 49% lane, estimates 35%, and rebalances 62 vs the native shot."""
        body = function_body(MISSION.read_text(), "ChooseMove")
        start = body.index("Score = ScoreCombatReposition(BestScore - CurrentScore, CurrentRisk, BestRisk,")
        end = body.index("\n    }\n    else\n        Score = ScoreOrdinaryRouteCandidate", start)
        run = compile_fragment("combat_route_score", "UnitState,Path,VisibleEnemies,CurrentRisk,BestRisk",
            'HealthFraction = 2.0 / 7.0; BestScore = 40; CurrentScore = 0; iEmergencyRoute = 0; MoveDiagnostic = "";'
            + body[start:end].replace("GetMoveAttackOptions(UnitState, VisibleEnemies, BestAttackNow, BestAttackAfterMove);",
                                      "BestAttackNow = 28.32; BestAttackAfterMove = 28.32;")
            + "return (Score, MoveDiagnostic);", dict(self.own_stat,
                ScoreCombatReposition=load_uc_function(MISSION, "ScoreCombatReposition"),
                Reposition=NS(CompareWoundedMove=self.compare)))
        score, evidence = run(self.shooter, UCArray([self.start, self.end]), self.refs, 126.7054, 10.4147)
        self.assertLess(score, 40.56)
        self.assertIn("wounded_compare=nominal_geometry", evidence)
        self.assertIn("paired_chance_now=49 estimated_chance_after=35", evidence)
        self.assertIn("nominal_incoming_damage=5", evidence)
        self.assertIn("incoming_readiness=unknown", evidence)
        self.world.CanSeeTileToTile.return_value = False
        score, _ = self.compare(self.shooter, self.end, self.refs, 62, 126.7054, 10.4147, 28.32, 0, "")
        self.assertEqual(62, score)

    def test_e2e_low_chance_uses_miss_value_and_missing_post_move_los_stays_unknown(self):
        """A legal 17% shot can outweigh an exposed move; no fabricated future attack is credited."""
        self.forecast.NativeChance, self.forecast.NativeScore, self.forecast.NominalMissDamage = 17, 16.88, 1
        self.remote_los = False
        score, evidence = self.compare(self.shooter, self.end, self.refs, 21, 28, 26, 16.88, 16.88, "")
        self.assertLess(score, 16.88)
        self.assertIn("wounded_compare=unknown", evidence)
        self.assertIn("shot_now=23.52", evidence)
        self.assertIn("shot_after_geometry=-1.0", evidence)
        self.history.GetCurrentHistoryIndex.side_effect = [20, 20, 21]
        score, evidence = self.compare(self.shooter, self.end, self.refs, 21, 28, 26, 16.88, 0, "")
        self.assertEqual((21, "wounded_compare=stale"), (score, evidence))

    def test_runtime_connects_adjusted_move_to_ordinary_native_competition(self):
        """Move scoring runs for the qualified combat route before ordinary competition and logging."""
        planner = function_body(MISSION.read_text(), "ChooseMove")
        self.assertIn("if (HealthFraction < 0.5 && iEmergencyRoute == 0)", planner)
        self.assertLess(planner.index("GetMoveAttackOptions(UnitState, VisibleEnemies, BestAttackNow,"),
                        planner.index("static.CompareWoundedMove(UnitState,"))
        controller = function_body(CONTROLLER.read_text(), "MakeDecision")
        self.assertLess(controller.index('Marker("wounded_move_comparison"'),
                        controller.index("iCandidateEmergencyRoute > 0))\n            bMissionMoveAccepted"))

    def test_native_armor_is_used_directly_and_no_local_shadows_damage_flag(self):
        """Guard the compiler's float result and class-constant name in the two v76 call sites."""
        flank_source = FLANK.read_text()
        hit = function_body(flank_source, "EstimateStandingShotDamage")
        miss = function_body(REPOSITION.read_text(), "ReadNominalMissDamage")
        for body in (hit, miss):
            self.assertIn("GetArmorMitigationForUnitFlag()", body)
            self.assertNotRegex(body, r"\bfloat\s*\(\s*\w+\.GetArmorMitigationForUnitFlag\(")
        constants = {name.lower() for name in re.findall(r"\bconst\s+(\w+)\s*=", flank_source)}
        declared = re.findall(r"\blocal\s+\w+\s+([^;]+);", hit)
        local_names = {name.strip().lower() for names in declared for name in names.split(",")}
        self.assertFalse(constants & local_names)


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "SDK required for stock miss evidence")
class StockMissDamageContractTests(unittest.TestCase):
    """Confirm the damage-tag link against installed SDK source."""

    def test_native_shot_connects_the_miss_effect_to_the_upgrade_damage_tag(self):
        """The nominal miss credit corresponds to the stock separate effect on a miss."""
        source = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        ability = (source / "X2Ability.uc").read_text(encoding="utf-8-sig")
        miss = ability.split("Name=DefaultWeaponUpgradeMissDamage", 1)[1].split("End Object", 1)[0]
        for token in ('bApplyOnMiss=true', 'bIgnoreBaseDamage=true', 'DamageTag="Miss"', 'bAllowWeaponUpgrade=true'):
            self.assertIn(token, miss)
        effect = (source / "X2Effect_ApplyWeaponDamage.uc").read_text(encoding="utf-8-sig")
        self.assertIn("WeaponUpgradeTemplate.BonusDamage.Tag == DamageTag", effect)

    def test_native_armor_reader_already_returns_a_float(self):
        """Confirm the return type against the stock WOTC SDK declaration."""
        source = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes" / "XComGameState_Unit.uc"
        self.assertRegex(source.read_text(encoding="utf-8-sig"),
                         r"\bfunction\s+float\s+GetArmorMitigationForUnitFlag\s*\(")
