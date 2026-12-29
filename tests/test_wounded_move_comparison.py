"""Exercise the wounded combat comparison on actual UC with native APIs doubled."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_precontact_poison import Vector
import test_routine_contact_budget_v55 as route_fixtures
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_live_unit_stats import UCArray
from test_ui_gating import function_body
from uc_math import load_uc_function


REPOSITION = CLASSES / "APX_RepositionPlanner.uc"
FLANK = CLASSES / "APX_FlankForecast.uc"
MISSION = CLASSES / "APX_MissionPlanner.uc"
CONTROLLER = CLASSES / "APX_Controller.uc"
COMBAT = CLASSES / "APX_CombatPlanner.uc"


class WoundedMoveTests(unittest.TestCase):
    """Keep the known weapon, point budget and remote geometry independently controllable."""

    def setUp(self):
        """Fixture for a basic shot and one nominal rifle threat in the same frame."""
        self.start, self.end = NS(X=7, Y=2, Z=1), NS(X=10, Y=2, Z=1)
        self.shooter = NS(ObjectID=11, TileLocation=self.start, NumActionPoints=lambda:2, GetArmorMitigationForUnitFlag=lambda:0,
                          GetCurrentStat=lambda stat: 2 if stat == "eStat_HP" else 0,
                          GetMyTemplate=lambda:NS(bCanTakeCover=True))
        self.enemy = NS(ObjectID=21, TileLocation=NS(X=0, Z=1), GetVisibilityRadius=lambda:18,
                        GetArmorMitigationForUnitFlag=lambda:0, IsImmuneToDamage=lambda _:False,
                        IsMeleeOnly=lambda:False,
                        GetCurrentStat=lambda stat:8 if stat == "eStat_HP" else 0)
        self.enemies = {21:self.enemy}
        self.history = NS(GetGameStateForObjectID=lambda unit_id,*_:self.enemies.get(unit_id),
                          GetCurrentHistoryIndex=Mock(return_value=20))
        self.world = NS(GetPositionFromTileCoordinates=lambda tile:Vector(float(tile.X*96)),
                        CanSeeTileToTile=Mock(return_value=True))
        self.weapon = NS(BaseDamage=NS(Damage=4, Spread=1, Pierce=0, PlusOne=0), iRange=-1,
                         RangeAccuracy=UCArray([0]*10 + [-14]))
        self.aim = NS(bIgnoreCoverBonus=False)
        self.attack = NS(GetMyTemplate=lambda:NS(AbilityToHitCalc=self.aim, AbilityTargetStyle=NS(
            OnlyIncludeTargetsInsideWeaponRange=True,
            ValidatePrimaryTargetOptionFromRemoteLocation=Mock(return_value=True))))
        self.forecast = NS(PairIndex=0, TargetUnit=self.enemy, Weapon=self.weapon, Ability=self.attack, NativeChance=49,
                           NativeScore=28.32, CoverRecovery=40, CurrentRangeModifier=0, bIgnoreCover=False,
                           bCurrentNativeHeightAdvantage=False, NominalMissDamage=0)
        self.refs = UCArray([NS(ObjectID=21)])
        self.remote_los = True
        self.lines = NS(Current=lambda *_:True, AllExcluded=lambda:False, Describe=lambda *_:"",
                        Observe=Mock())
        self.directional_cover = {}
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
            X2AbilityToHitCalc_StandardAim=lambda aim:aim,
            X2Effect_ApplyWeaponDamage=lambda effect:effect, X2WeaponUpgradeTemplate=lambda upgrade:upgrade,
            ItemTemplates=NS(FindItemTemplate=lambda _:self.upgrade), Struct=NS,
            Combat=NS(PreviewDamageAfterArmor=lambda damage, armor, pierce, _:max(1, damage-max(0, armor-pierce))),
            Mission=NS(ApplyConstructiveSoftPenalty=load_uc_function(MISSION, "ApplyConstructiveSoftPenalty"),
                       AdvanceCoverLevel=lambda _soldier,destination,origin:self.directional_cover.get((origin.X,destination.X),0),
                       DirectionalRisk=load_uc_function(MISSION,"DirectionalRisk")),
            AuthorizedPair=lambda *_:True, Intel=NS(CanPlanAtTile=lambda *_:True),
            FindProbeActions=Mock(return_value=(True, NS(), self.attack)), SourceTemplate=lambda *_:self.weapon)
        self.bind_actual_helpers()

    @staticmethod
    def clamp(value, lower, upper):
        """Use the Unreal numeric clamp contract in the Python fixtures."""
        return min(upper, max(lower, value))

    def read_remote(self, _soldier, _tile, _target, output):
        """Supply only a cover direction and a remote current-geometry LOS result."""
        if self.remote_los is None:
            return False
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
        self.bind(FLANK, "StandingShotExposure", "Soldier,Shot,Origin,Destination,Distance", (
            ("local int CoverLevel;", "CoverLevel = 0;"),))
        self.own_stat["Threat"] = NS(EstimateStandingShotDamage=self.bind(
            FLANK, "EstimateStandingShotDamage", "Soldier,Enemy,Destination,HistoryIndex,ObservedEnemies,Exposure=0", (
                ("if (!FindProbeActions(Soldier, Enemy, HistoryIndex, ObservedEnemies, Move, Shot))",
                 "Found, Move, Shot = FindProbeActions(Soldier, Enemy, HistoryIndex, ObservedEnemies); if (!Found)"),
                ("local GameRulesCache_VisibilityInfo Visibility;", "Visibility = Struct();"),
                ("return -1.0;", "return (-1.0, Exposure);"),
                ("return 0.0;", "return (0.0, Exposure);"),
                ("Soldier.GetArmorMitigationForUnitFlag(), float(Max(0, Weapon.BaseDamage.Pierce)), 1);",
                 "Soldier.GetArmorMitigationForUnitFlag(), float(Max(0, Weapon.BaseDamage.Pierce)), 1), Exposure);"),
                ("return Combat.PreviewDamageAfterArmor", "return (Combat.PreviewDamageAfterArmor"))))
        self.bind(REPOSITION, "RemainingStandingThreat", "EndDamage,StartExposure,EndExposure,Health")
        self.bind(REPOSITION, "ReadWoundedShotExposure",
            "Soldier,Destination,VisibleEnemies,HistoryIndex,Health,BeforeDamage=0,AfterDamage=0,Coverage=''", (
                ("local float StartDamage, EndDamage, StartExposure, EndExposure, LargestWeight;",
                 "StartExposure = 0; EndExposure = 0; LargestWeight = 0;"),
                ("StartDamage = Threat.", "StartDamage, StartExposure = Threat."),
                ("EndDamage = Threat.", "EndDamage, EndExposure = Threat."),
                ("return 0.5;", "return (0.5,BeforeDamage,AfterDamage,Coverage);"),
                ("return LargestWeight;", "return (LargestWeight,BeforeDamage,AfterDamage,Coverage);")))
        self.bind(REPOSITION, "RemoteShotGate", "Soldier,Tile,Forecast,bWoundedComparison,Visibility")
        self.bind(REPOSITION, "EscapePremium", "Relief,Health,BeforeDamage,AfterDamage,Coverage,Basis,ShotValue")
        self.bind(REPOSITION, "ScoreWoundedMove",
                  "BaseScore,RiskReduction,Health,ThreatWeight,Now,AfterAP,AfterGeometry,Credit=0", (
            ("return BaseScore;", "return (BaseScore, Credit);"),
            ("return Mission.ApplyConstructiveSoftPenalty(BaseScore, Loss + RetreatPenalty);",
             "return (Mission.ApplyConstructiveSoftPenalty(BaseScore, Loss + RetreatPenalty), Credit);")))
        self.bind(REPOSITION, "ProjectSafeAreaShotAtTile", "Soldier,Tile,Forecasts,NativeScore,ProjectedScore,NativeChance,ProjectedChance,bWoundedComparison=False,Lines=None", (
            ("local GameRulesCache_VisibilityInfo Visibility, EmptyVisibility;", "EmptyVisibility = Struct();"),
            ("Visibility = EmptyVisibility;", "Visibility = Struct();"),
            ("return false;", "return (false, NativeScore, ProjectedScore, NativeChance, ProjectedChance);"),
            ("return ProjectedScore > 0.0;", "return (ProjectedScore > 0.0, NativeScore, ProjectedScore, NativeChance, ProjectedChance);")))
        self.own_stat["GatherForecasts"] = Mock(
            side_effect=lambda _soldier, _refs, forecasts, *_options:forecasts.append(self.forecast))
        projection = ("if (ProjectSafeAreaShotAtTile(Soldier, Destination, Forecasts,\n"
                      "            PairedNative, AfterGeometry, NativeChance, ProjectedChance, true, Lines))")
        self.compare_with_lines = self.bind(REPOSITION, "CompareWoundedMove",
            "Soldier,Destination,VisibleEnemies,BaseScore,CurrentRisk,DestinationRisk,BestNow,AfterAP,Lines,Detail", (
                ("local XComGameState_Ability OpeningShot;", "OpeningShot = none;"),
                ("local float Health, BeforeDamage, AfterDamage, ThreatWeight, AfterGeometry, PairedNative, Score;",
                 "PairedNative = 0; BeforeDamage = 0; AfterDamage = 0; ThreatCoverage = '';"),
                ("ThreatWeight = ReadWoundedShotExposure(",
                 "ThreatWeight, BeforeDamage, AfterDamage, ThreatCoverage = ReadWoundedShotExposure("),
                ("local int HistoryIndex, NativeChance, ProjectedChance;", "NativeChance = 0; ProjectedChance = 0; Credit = -1;"),
                (projection, "Found, PairedNative, AfterGeometry, NativeChance, ProjectedChance = "
                 "ProjectSafeAreaShotAtTile(Soldier, Destination, Forecasts, PairedNative, AfterGeometry, NativeChance, ProjectedChance, true, Lines); if (Found)"),
                ("Score = ScoreWoundedMove(", "Score, Credit = ScoreWoundedMove("),
                ("return BaseScore;", "return (BaseScore, Evidence);"), ("return Score;", "return (Score, Evidence);")))

    def compare(self, *args):
        """Pass the local observer to isolated scoring tests without a native offer inventory."""
        return self.compare_with_lines(*args[:-1], self.lines, args[-1])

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
        self.assertEqual((5,30), estimate(*args))
        self.world.CanSeeTileToTile.return_value = False
        self.assertEqual((0,0), estimate(*args))
        self.world.CanSeeTileToTile.return_value = True
        self.weapon.iRange = 7
        self.assertEqual((0,0), estimate(*args))
        self.weapon.iRange = -1
        self.own_stat["FindProbeActions"].return_value = (False, None, None)
        self.assertEqual((-1,0), estimate(*args))
        self.assertEqual((0.5,0,0,"partial"), self.paired_exposure())

    def test_wounded_score_retains_a_withdrawal_with_no_standing_enemy_line(self):
        """Safe relief can beat even a strong shot or a shot lost to the last AP."""
        score = lambda *args: self.own_stat["ScoreWoundedMove"](*args)[0]
        self.assertEqual(62, score(62, 16, 2, 0, 49, 0, 0))
        self.assertLess(score(62, 16, 2, 1, 49, 28, 20), 40)
        self.assertGreater(score(62, 16, 2, 0.5, 49, 28, -1), score(62, 16, 2, 1, 49, 28, 18))
        self.assertEqual(62, score(62, 16, 2, 1, 0, 0, -1))

    def bind_route_score(self, current_shot=None, options=None, create=None, pair=None):
        """Use ChooseMove's actual combat branch with a known native attack offer."""
        body = function_body(MISSION.read_text(), "ChooseMove")
        start = body.index("Score = ScoreCombatReposition(BestScore - CurrentScore, CurrentRisk, BestRisk,")
        end = body.index("\n    }\n    else\n        Score = ScoreOrdinaryRouteCandidate", start)
        branch = body[start:end].replace(
            "GetMoveAttackOptions(UnitState, VisibleEnemies, BestAttackNow, BestAttackAfterMove, WoundedShots);",
            "BestAttackNow, BestAttackAfterMove = ReadOptions(UnitState, VisibleEnemies, WoundedShots);")
        return compile_fragment("combat_route_score", "UnitState,Path,VisibleEnemies,CurrentRisk,BestRisk",
            'HealthFraction = 2.0 / 5.0; BestScore = 40; CurrentScore = 0; iEmergencyRoute = 0; MoveDiagnostic = "";'
            + branch + "return (Score, MoveDiagnostic);", dict(self.own_stat,
                ScoreCombatReposition=load_uc_function(MISSION, "ScoreCombatReposition"),
                NewWoundedShots=create or (lambda:self.lines), PairOpening=pair,
                ReadOptions=options or (lambda *_:(current_shot, current_shot)),
                Reposition=NS(CompareWoundedMove=self.compare_with_lines)))

    def paired_exposure(self):
        """Read the nominal exposure of all fixture enemies from one current snapshot."""
        return self.own_stat["ReadWoundedShotExposure"](self.shooter,self.end,self.refs,20,2)

    def test_standing_shot_uses_directional_cover_unless_the_attack_bypasses_it(self):
        """A covered target takes the same damage per hit with a lower exposure weight."""
        estimate=self.own_stat["Threat"].EstimateStandingShotDamage
        args=(self.shooter,self.enemy,self.end,20,self.refs)
        self.directional_cover[(0,10)]=2
        self.assertEqual((5,3),estimate(*args))
        self.directional_cover[(0,10)]=1
        self.assertEqual((5,10),estimate(*args))
        self.aim.bIgnoreCoverBonus=True
        self.assertEqual((5,12),estimate(*args))
        self.aim.bIgnoreCoverBonus=False
        self.shooter.GetMyTemplate=lambda:NS(bCanTakeCover=False)
        self.assertEqual((5,12),estimate(*args))

    def test_remaining_threat_pairs_relief_with_damage_and_distinguishes_unknown(self):
        """Check the boundaries of the heuristic and unknown exposure."""
        remaining=self.own_stat["RemainingStandingThreat"]
        for args,expected in (((5,30,3,2),0.1),((1,30,15,2),0.25),((5,3,30,2),1),
                              ((5,0,3,2),1),((5,30,3,0),0),((0,30,0,2),0),((-1,30,0,2),0.5)):
            self.assertAlmostEqual(expected,remaining(*args))

    def test_new_flank_is_not_hidden_by_cover_from_a_different_enemy(self):
        """Combine per-enemy results without offsetting an exposed new direction."""
        self.directional_cover[(0,10)]=2
        self.assertEqual((0.1,5,5,"complete"),self.paired_exposure())
        self.enemies[22]=NS(**vars(self.enemy))
        self.enemies[22].ObjectID=22
        self.enemies[22].TileLocation=NS(X=17,Z=1)
        self.refs.AddItem(NS(ObjectID=22))
        self.world.CanSeeTileToTile.side_effect=lambda origin,dest,_:origin.X!=17 or dest.X==10
        self.assertEqual((1,5,5,"complete"),self.paired_exposure())
        self.enemies[22].IsMeleeOnly=lambda:True
        self.assertEqual((0.1,5,5,"complete"),self.paired_exposure())
        self.refs.Length=0
        self.assertEqual((0.5,-1,-1,"unavailable"),self.paired_exposure())

    def test_partial_pair_does_not_get_credit_from_an_unverified_origin(self):
        """A missing origin cannot count as relief and an unknown endpoint retains caution."""
        self.weapon.iRange=12
        self.own_stat["FindProbeActions"].side_effect=[
            (False,None,None),(True,NS(),self.attack)]
        self.directional_cover[(0,10)]=2
        self.assertEqual((1,0,5,"partial"),self.paired_exposure())
        self.own_stat["FindProbeActions"].side_effect=[
            (True,NS(),self.attack),(False,None,None)]
        self.assertEqual((0.5,5,0,"partial"),self.paired_exposure())

    def test_e2e_worse_shot_and_no_directional_relief_keep_full_correction(self):
        """Qualified route with a 49% shot dropping to 35% and no cover improvement."""
        run=self.bind_route_score(28.32)
        score, evidence = run(self.shooter, UCArray([self.start, self.end]), self.refs, 126.7054, 10.4147)
        self.assertLess(score, 40.56)
        self.assertIn("wounded_compare=nominal_geometry", evidence)
        self.assertIn("paired_chance_now=49 estimated_chance_after=35", evidence)
        self.assertIn("nominal_incoming_damage=5", evidence)
        self.assertIn("incoming_readiness=unknown", evidence)
        self.world.CanSeeTileToTile.side_effect = lambda _,tile,__ : tile != self.end
        score, _ = self.compare(self.shooter, self.end, self.refs, 62, 126.7054, 10.4147, 28.32, 0, "")
        self.assertEqual(62, score)

    def test_d42_losing_fire_and_escape_vs_standing_with_aid(self):
        """Keep zero retained fire visible while the exit beats a close standing score."""
        premium = self.own_stat["EscapePremium"]
        args = [110.7254, 2, 5, 0, "complete", "excluded", 52.4767]
        self.assertAlmostEqual(4.973472, premium(*args))
        # A later wounded soldier can have more effective HP and face stronger weapons.
        self.assertEqual(premium(*args), premium(args[0], 7, 9, *args[3:]))
        for index, value in enumerate((40, 6, 1, 1, "partial", "unknown", 180)):
            changed = list(args)
            changed[index] = value
            self.assertEqual(premium(*changed), 0)
        self.world.CanSeeTileToTile.side_effect = lambda _, tile, __: tile != self.end
        self.remote_los = False
        self.lines.AllExcluded = lambda: True
        score, diagnostic = self.bind_route_score(52.4767)(
            self.shooter, UCArray([self.start, self.end]), self.refs, 125.3495, 14.6241)
        self.assertGreater(score, 64.6367)
        self.assertIn("wounded_compare=excluded", diagnostic)
        self.assertIn("shot_after_geometry=0", diagnostic)

    def test_e2e_cover_and_retained_shot_rank_against_legal_partner_protection(self):
        """Run route and controller scoring with a legal protection offer already ranked."""
        self.forecast.NativeChance=43
        self.forecast.NativeScore=24.35
        self.weapon.RangeAccuracy[-1]=-8
        self.cover="low"
        run=self.bind_route_score(24.35)
        route=route_fixtures.RoutineContactBudgetTests()
        route.setUp()
        aid=load_uc_function(COMBAT,"ScoreAidDefense")(2/7,50,1)
        path=UCArray([self.start,self.end])
        for incoming_cover,expected in ((0,False),(2,True)):
            with self.subTest(incoming_cover=incoming_cover):
                self.directional_cover[(0,10)]=incoming_cover
                score,evidence=run(self.shooter,path,self.refs,137.5,11)
                proposal=NS(unit=self.shooter,found=True,path=path,score=score,routine=0,ticket=0)
                picked=route.controller_selection([proposal],initial=aid)
                self.assertEqual(expected,picked[0] is self.shooter)
                self.assertIn("paired_chance_now=43 estimated_chance_after=55",evidence)
                self.assertRegex(evidence,r"nominal_incoming_before=5(?:\.0+)? nominal_incoming_damage=5\b")
                self.assertIn("standing_threat_coverage=complete",evidence)
        self.assertAlmostEqual(60.4,score)

    def test_e2e_low_chance_uses_miss_value_and_missing_post_move_los_stays_unknown(self):
        """A legal 17% shot can outweigh an exposed move; no fabricated future attack is credited."""
        self.forecast.NativeChance, self.forecast.NativeScore, self.forecast.NominalMissDamage = 17, 16.88, 1
        self.remote_los = None
        score, evidence = self.compare(self.shooter, self.end, self.refs, 21, 28, 26, 16.88, 16.88, "")
        self.assertLess(score, 16.88)
        self.assertIn("wounded_compare=unknown", evidence)
        self.assertIn("shot_now=23.52", evidence)
        self.assertIn("shot_after_geometry=-1.0", evidence)
        self.history.GetCurrentHistoryIndex.side_effect = [20, 20, 20, 21]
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
