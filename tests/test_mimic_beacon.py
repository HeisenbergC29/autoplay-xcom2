"""#299 coverage using planner/controller source and controlled SDK boundaries."""

import os
import re
import unittest
from copy import copy
from math import sqrt
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

from test_bind_release_attack import ref
from test_civilian_rescue_choice import MISSION
import test_flashbang_utility as stock_area
from test_flashbang_utility import CONTROLLER, damage, typed
from test_live_unit_stats import UCArray
from test_precontact_poison import Vector
from test_ui_gating import function_body
from uc_math import load_uc_function


class MimicBeaconTests(unittest.TestCase):
    """Run the same area proposal, rank and revalidation used for a grenade."""

    def setUp(self):
        """Install one wounded soldier, one direct shooter and an owned beacon."""
        self.area = stock_area.FlashbangTests()
        self.area.setUp()
        self.env = self.area.env
        self.shooter = self.area.fx.attacker
        self.wounded = self.area.fx.victim
        self.enemy = self.area.fx.enemy
        self.other = self.area.fx.other
        self.shooter.TileLocation = Vector(0)
        self.wounded.TileLocation = Vector(96, 96)
        self.enemy.TileLocation = Vector(576)
        self.other.TileLocation = Vector(576, 384)
        self.area.fx.visible[:] = [ref(self.enemy.ObjectID)]
        self.area.filtered.clear()
        self.wounded.stats.update(eStat_HP=2, eStat_Defense=0)
        self.enemy.stats.update(eStat_Offense=82, eStat_SightRadius=27)
        self.shooter.NumActionPoints = lambda: self.points
        self.points = 2
        self.blocked = set()
        self.blind_pairs = set()
        self.hazard = False
        self.cover = "CT_None"
        self.area.range = (0, 960)
        for unit in self.area.roster:
            unit.IsMeleeOnly = lambda: False
            unit.IsFriendlyUnit = lambda other: other in (self.shooter, self.wounded)
            unit.IsSoldier = lambda: True
            unit.IsBleedingOut = lambda: False
            unit.FindAbility = lambda _: ref(0)
            unit.GetMyTemplate.return_value.bCanTakeCover = True
            unit.GetVisualizer = lambda: NS(GetGameStateLocation=lambda: Vector(0), GetPawn=object)
        self.rifle = typed("X2WeaponTemplate", BaseDamage=damage(4, Spread=1, Crit=2))
        self.aim = typed("X2AbilityToHitCalc_StandardAim", bMeleeAttack=False, bIndirectFire=False,
                         bIgnoreCoverBonus=False, HIGH_COVER_BONUS=40, LOW_COVER_BONUS=20)
        shot_template = NS(AbilityMultiTargetStyle=None,
                           AbilityTargetStyle=typed("X2AbilityTarget_Single"), AbilityToHitCalc=self.aim)
        self.shot_range = (0, -1)
        self.area.fx.objects[291] = NS(OwnerStateObject=ref(self.enemy.ObjectID),
            GetMyTemplate=lambda: shot_template, GetValidWeaponRange=lambda: self.shot_range,
            GetSourceWeapon=lambda: NS(OwnerStateObject=ref(self.enemy.ObjectID),
                                       bRemoved=False, GetMyTemplate=lambda: self.rifle))
        self.enemy.FindAbility = lambda name: ref(291 if name == "StandardShot" else 0)

        self.spawn = self.persistent("X2Effect_SpawnMimicBeacon", UnitToSpawnName="MimicBeacon",
            bApplyOnHit=True, ApplyChance=0, ApplyChanceFn=None, TargetConditions=UCArray())
        self.lifetime = self.persistent("X2Effect_MimicBeacon", CanAbilityHitUnit=lambda name: name == "StandardShot")
        self.character = NS(bNeverSelectable=True, UnitSize=1,
            Abilities=UCArray(["MimicBeaconInitialize", "GuaranteedToHit"]),
            CharacterBaseStats={"eStat_HP": 12, "eStat_ArmorMitigation": 0})
        source = self.area.template
        source.Hostility = "neutral"
        source.TargetingMethod = "X2TargetingMethod_MimicBeacon"
        source.AbilityToHitCalc = typed("X2AbilityToHitCalc_DeadEye")
        source.AbilityShooterEffects = UCArray([self.spawn, typed("X2Effect_BreakUnitConcealment")])
        source.AbilityCosts[1].ConsumeAllPoints = lambda *_: self.ends_turn
        self.ends_turn = True
        item = typed("X2WeaponTemplate", iRange=10, BaseDamage=damage(),
                     ExtraDamage=UCArray(), BonusWeaponEffects=UCArray())
        self.area.weapon = self.area.make_weapon(item)
        self.area.weapon.Ammo = 1
        self.area.ability.GetMyTemplateName = lambda: "MimicBeaconThrow"
        self.area.ability.GetSourceAmmo = lambda: None
        self.env.update(
            CharacterManager=NS(FindCharacterTemplate=lambda _: self.character),
            AbilityTemplates=NS(FindAbilityTemplate=lambda _: NS(AbilityShooterEffects=UCArray([self.lifetime]))),
            eHostility_Neutral="neutral", eStat_HP="eStat_HP", eStat_Defense="eStat_Defense",
            eStat_ShieldHP="eStat_ShieldHP", eStat_ArmorMitigation="eStat_ArmorMitigation",
            eStat_SightRadius="eStat_SightRadius", eStat_Offense="eStat_Offense",
            CT_None="CT_None", CT_Standing="CT_Standing", CT_MidLevel="CT_MidLevel",
            WorldUnitsPerMeter=64.0, StepUnits=96.0,
            Hazard=NS(HasBlockingHazard=lambda *_: self.hazard),
            ReadFloor=lambda location: (self.area.floor, self.snap(location)),
            SnapFloor=lambda location: (NS(Z=0 if self.area.floor else -1), self.snap(location)),
            VSize=lambda v: sqrt(v.squared()), VSizeSq=lambda v: v.squared(),
            Square=lambda n: n*n, Vector=Vector, Normal=lambda v: v * (1/sqrt(v.squared())),
            MakeShot=lambda: NS(Origin=None, RangeUnits=0.0, MaximumDamage=0.0, ProtectionValue=0.0),
            Copy=copy)
        self.env["XWORLD"].GetFloorTileForPosition = Mock(side_effect=lambda *_: self.area.floor)
        self.env["XWORLD"].CanUnitsEnterTile = lambda tile: tile not in self.blocked
        self.env["XWORLD"].AreOtherUnitsOnTile = lambda tile, _: tile == self.wounded.TileLocation
        self.env["XWORLD"].CanSeeTileToTile = Mock(side_effect=lambda origin, dest, _: (origin,dest) not in self.blind_pairs)
        self.env["XWORLD"].GetCoverTypeForTarget = lambda *_: self.cover
        self.env["Mission"].CivilianNominalHit = load_uc_function(MISSION, "CivilianNominalHit")
        for cls in ("X2Effect_SpawnMimicBeacon", "X2Effect_MimicBeacon"):
            self.env[cls] = lambda obj, kind=cls: obj if getattr(obj, "Class", None) == kind else None
        self.area.bind("IsLegalLocation", "UnitState,Ability,Location")
        self.area.bind_out("ComputeImpact", "UnitState,Ability,AimLocation,PathActor,Impact", "Impact")
        self.bind_helpers()

    @staticmethod
    def persistent(kind, **fields):
        """Describe either one-player-turn stock decoy effect."""
        return typed(kind, iNumTurns=1, bInfiniteDuration=False, bTickWhenApplied=False,
                     bIgnorePlayerCheckOnTick=False, WatchRule="PlayerTurnBegin", **fields)

    @staticmethod
    def snap(location):
        """Use a horizontal floor grid in world units for the native fixtures."""
        return Vector(round(location.X/96)*96, round(location.Y/96)*96, 0)

    def bind_helpers(self):
        """Adapt SDK out values and local UC structs, keeping policy in the original code."""
        for name, args in (
            ("ReadMimicHealth", "Spawn"),
            ("GetSupportedMimicBeacon", "Soldier,Action,Ability=None,Radius=None,BeaconHealth=0,ResourceCost=0"),
            ("HasMimicShotLine", "Origin,Target,RangeUnits"),
            ("MimicProtectionValue", "HitDamage,Health,AimPercent"),
            ("ReadMimicShot", "Enemy,Soldiers,Shot"),
            ("CollectMimicShots", "SourceUnit,VisibleEnemies,Shots"),
            ("ScoreMimicOutcome", "Utility,IncomingDamage,BeaconHealth,ResourceCost"),
            ("EvaluateMimicImpact", "Soldier,Ability,Radius,Impact,Shots,BeaconHealth,ResourceCost,Target,Locations,Score"),
            ("AddCenter", "Center,Centers"),
            ("BuildMimicCenters", "Soldier,Ability,Shots,Centers"),
        ):
            body = function_body(self.area.source, name)
            for original, fixture in (
                ("class'X2CharacterTemplateManager'.static.GetCharacterTemplateManager()", "CharacterManager"),
                ("class'X2AbilityTemplateManager'.static.GetAbilityTemplateManager()", "AbilityTemplates"),
                ("class'XComWorldData'.const.WORLD_METERS_TO_UNITS_MULTIPLIER", "WorldUnitsPerMeter"),
                ("class'XComWorldData'.const.WORLD_StepSize", "StepUnits"),
                ("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Other)", "for Other in Roster"),
                ("if (++Visited > 128)", "Visited += 1; if (Visited > 128)"),
                ("StandardShot.GetValidWeaponRange(MinRange, WeaponRange);", "MinRange, WeaponRange = StandardShot.GetValidWeaponRange();"),
                ("Shots.AddItem(Shot);", "Shots.AddItem(Copy(Shot));"),
                ("`XWORLD.GetFloorTileForPosition(Impact, Floor)", "ReadFloor(Impact)[0]"),
                ("if (Centers.Length >= Clamp(MaxCandidateCenters, 1, 64)\n        || !`XWORLD.GetFloorTileForPosition(Center, Tile))",
                 "Found, FloorCenter = ReadFloor(Center); if (Centers.Length >= Clamp(MaxCandidateCenters,1,64) || !Found)"),
                ("    if (!`XWORLD.GetFloorPositionForTile(Tile, FloorCenter))\n        return;", ""),
                ("class'APX_HazardKnowledge'.static.", "Hazard."),
                ("vect(1,0,0)", "Vector(1,0,0)"), ("vect(0,1,0)", "Vector(0,1,0)"),
            ):
                body = body.replace(original, fixture)
            if name == "ReadMimicShot":
                body = "Angle = 0.0;" + body
            if name == "HasMimicShotLine":
                body = "Visibility = none;" + body
            if name == "CollectMimicShots":
                body = ("Visited = 0; bHasPressure = false; Shot = MakeShot();" + body)
                body = re.sub(r"return ([^;]+);", r"return (\1,Shots);", body)
            if name == "GetSupportedMimicBeacon":
                body = re.sub(r"return ([^;]+);", r"return (\1,Ability,Radius,BeaconHealth,ResourceCost);", body)
            if name == "EvaluateMimicImpact":
                body = "Utility = 0.0; Incoming = 0.0; Floor = ReadFloor(Impact)[1];" + body
                body = re.sub(r"return ([^;]+);", r"return (\1,Target,Locations,Score);", body)
            if name == "BuildMimicCenters":
                body += "return Centers;"
            self.area.bind(name, args, body)

    def shots(self):
        """Get the full current bounded exposure snapshot for the thrower."""
        return self.env["CollectMimicShots"](self.shooter, self.area.fx.visible, UCArray())

    def rank(self, plan, attack_score):
        """Execute the controller's actual handoff from area proposal into action ranking."""
        source = function_body(CONTROLLER.read_text(), "MakeDecision")
        start = source.index("if (bGrenadeCandidate && CanUseAreaPlan")
        end = source.index("if (AreaPlanner == none && UnitState.FindAbility(", start)
        body = source[start:end] + "return (bArea,BestScore);"
        rank = self.area.compile("RankNativeThrow", "bGrenadeCandidate,Candidate,TargetIndex,CandidateLocations,CandidateAim,Score,BestScore,UnitState,bArea", body)
        return rank(*plan, attack_score, self.shooter, False)

    def test_installed_lifetime_and_health(self):
        """Read HP and decline an unsupported timer or incompatible shot."""
        read = self.env["ReadMimicHealth"]
        self.assertEqual(12, read(self.spawn))
        self.character.CharacterBaseStats["eStat_HP"] = 8
        self.assertEqual(8, read(self.spawn))
        self.lifetime.iNumTurns = 2
        self.assertEqual(0, read(self.spawn))
        self.lifetime.iNumTurns = 1
        self.lifetime.CanAbilityHitUnit = lambda _: False
        self.assertEqual(0, read(self.spawn))

    def test_native_cost_and_owner_contract(self):
        """Use the last charge and remaining AP from the owning soldier's native action."""
        read = self.env["GetSupportedMimicBeacon"]
        available, _, _, health, cost = read(self.shooter, self.area.action)
        self.assertEqual((True, 12, 24), (available, health, cost))
        self.area.ability.GetMyTemplateName = lambda: "RenamedDecoy"
        self.assertTrue(read(self.shooter, self.area.action)[0])
        self.spawn.ApplyChance = 40
        self.assertFalse(read(self.shooter, self.area.action)[0])
        self.spawn.ApplyChance = 0
        self.ends_turn = False
        self.assertEqual(18, read(self.shooter, self.area.action)[4])
        self.area.weapon.Ammo = 2
        self.assertEqual(10, read(self.shooter, self.area.action)[4])
        self.area.weapon.Ammo = 0
        self.assertFalse(read(self.shooter, self.area.action)[0])
        self.area.weapon.Ammo = 1
        self.area.action.AvailableCode = "AA_CannotAfford_ActionPoints"
        self.assertFalse(read(self.shooter, self.area.action)[0])
        self.area.action.AvailableCode = "AA_Success"
        self.area.ability.OwnerStateObject = ref(0)
        self.assertFalse(read(self.shooter, self.area.action)[0])

    def test_handler_recognizes_native_targeting_method(self):
        """Log an attempt through the decoy handler even for a renamed offer."""
        recorder = CONTROLLER.with_name("APX_MissionRecorder.uc")
        body = function_body(recorder.read_text(), "AbilityHandler")
        self.env["Combat"].GetActionReason = lambda *_: "outside_combat_allowlist"
        self.env["Mission"].IsObjectiveAbility = lambda _: False
        handler = self.area.compile("AbilityHandler", "UnitState,AbilityName,Ability", body)
        self.assertEqual("decoy", handler(self.shooter, "RenamedDecoy", self.area.ability))
        self.area.template.TargetingMethod = "X2TargetingMethod_Grenade"
        self.assertEqual("unhandled", handler(self.shooter, "RenamedDecoy", self.area.ability))

    def test_direct_shot_envelope_and_cover(self):
        """Use installed reach, damage and directional cover for the protected soldier."""
        line = self.env["HasMimicShotLine"]
        self.assertTrue(line(Vector(0), Vector(96), 96))
        self.assertFalse(line(Vector(0), Vector(96), 95))
        found, shots = self.shots()
        self.assertTrue(found)
        self.assertEqual(7, shots[0].MaximumDamage)
        self.assertAlmostEqual(47.56, shots[0].ProtectionValue)
        self.cover = "CT_Standing"
        self.assertLess(self.shots()[1][0].ProtectionValue, shots[0].ProtectionValue)
        self.shot_range = (0, 96)
        self.assertFalse(self.shots()[0])
        self.shot_range = (0, -1)
        self.enemy.IsFrozen.return_value = True
        self.assertFalse(self.shots()[0])

    def test_snapshot_rejects_duplicate_beacon_and_deduplicates_visible_enemies(self):
        """One unit contributes one shot, and a live friendly decoy prevents a new throw."""
        self.area.fx.visible.append(ref(self.enemy.ObjectID))
        self.assertEqual(1, len(self.shots()[1]))
        self.shooter.GetMyTemplateName = lambda: "MimicBeacon"
        self.assertFalse(self.shots()[0])

    def test_score_uses_turn_health_and_resource_prices(self):
        """Already threatened HP and limited beacon capacity both affect the score."""
        value = self.env["MimicProtectionValue"]
        score = self.env["ScoreMimicOutcome"]
        self.assertAlmostEqual(29, value(4,2,50))
        self.assertEqual(0, value(4,2,0))
        self.assertEqual(-10000, score(0,4,12,10))
        self.assertEqual(26, score(50,22,22,24))
        self.assertAlmostEqual(1, score(50,22,11,24))
        self.assertEqual(-10000, score(50,22,8,24))
        self.assertEqual(95, score(400,10,12,24))

    def test_candidate_centers_snap_to_empty_aim_samples(self):
        """Sample local and forward floor positions with a shared fixed cap."""
        aims = self.env["BuildMimicCenters"](self.shooter, self.area.ability, self.shots()[1], UCArray())
        self.assertIn(Vector(288), aims)
        self.assertIn(Vector(0,192), aims)
        self.assertLessEqual(len(aims), 12)
        self.area.floor = False
        self.assertEqual([], self.env["BuildMimicCenters"](self.shooter, self.area.ability, self.shots()[1], UCArray()))

    def test_impact_counts_other_shots_against_capacity(self):
        """A shooter with no exposed soldier still uses HP if it can hit the decoy."""
        _, shots = self.shots()
        shots.append(NS(Origin=self.other.TileLocation, RangeUnits=1000,
                        MaximumDamage=9, ProtectionValue=0))
        impact = Vector(192)
        radius = self.area.template.AbilityMultiTargetStyle
        evaluate = self.env["EvaluateMimicImpact"]
        result = evaluate(self.shooter, self.area.ability, radius, impact, shots, 12, 24,
                          self.env["MakeTarget"](), UCArray(), 0)
        self.assertTrue(result[0])
        self.assertAlmostEqual(47.56 * 12/16 - 24, result[3])
        self.assertEqual([impact], result[2])
        radius.CheckFilteredMultiTargets = lambda *_: "AA_NoTargets"
        rejected = evaluate(self.shooter, self.area.ability, radius, impact, shots, 12, 24,
                            self.env["MakeTarget"](), UCArray(), 0)
        self.assertFalse(rejected[0])

    def test_e2e_area_wins_protection_and_keeps_stronger_attack(self):
        """Run actual area selection and controller rank for weak and strong native attacks."""
        self.env.update(CanUseAreaPlan=lambda *_: True, TraceCandidateAction=lambda *_: True, CanUseAction=lambda *_: True)
        plan = self.area.choose()
        self.assertTrue(plan[0])
        self.assertAlmostEqual(23.56, plan[-1])
        self.assertEqual([], plan[1].AvailableTargets[0].AdditionalTargets)
        self.assertTrue(self.area.prepare(plan))
        weak = self.area.fx.choose()
        self.assertTrue(weak[0])
        self.assertTrue(self.rank(plan, weak[3])[0])
        self.area.fx.preview[10] = (12,12,0,100,0)
        strong = self.area.fx.choose()
        self.assertEqual((False, strong[3]), self.rank(plan, strong[3]))

    def test_e2e_rejects_blocked_covered_and_changed_landings(self):
        """Location, charge, own safety and fresh protection can all veto dispatch."""
        plan = self.area.choose()
        self.assertTrue(plan[0])
        self.blocked.add(plan[3][0])
        self.assertFalse(self.area.prepare(plan))
        self.blocked.clear()
        self.area.range = (0, 90)
        self.assertFalse(self.area.choose()[0])
        self.area.range = (0, 960)
        self.area.trajectory = False
        self.assertFalse(self.area.choose()[0])
        self.area.trajectory = True
        self.area.landing_visible = False
        self.assertFalse(self.area.choose()[0])
        self.area.landing_visible = True
        self.hazard = True
        self.assertFalse(self.area.choose()[0])
        self.hazard = False
        aims = self.env["BuildMimicCenters"](self.shooter, self.area.ability, self.shots()[1], UCArray())
        self.blind_pairs.update((self.enemy.TileLocation, aim) for aim in aims)
        self.assertFalse(self.area.choose()[0])
        self.assertFalse(self.area.prepare(plan))
        self.assertIn(("prepare","fresh_mimic_protection_rejected"), self.area.rejections)
        self.blind_pairs.clear()
        self.area.action.AvailableCode = "AA_CannotAfford_Ammo"
        self.assertFalse(self.area.prepare(plan))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class MimicBeaconSDKTests(unittest.TestCase):
    """Validate the native shape against the installed SDK and game config."""

    def test_stock_throw_lifetime_and_primary_target_contract(self):
        """The observed stock ability spawns at native impact and survives one turn."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        throw = function_body((sdk / "X2Ability_ItemGrantedAbilitySet.uc").read_text(), "MimicBeacon")
        for fragment in ("AmmoCost.iAmmo = 1;", "ActionPointCost.bConsumeAllPoints = true;",
                         "CursorTarget.bRestrictToWeaponRange = true;",
                         "SpawnMimicBeacon.BuildPersistentEffect(1, false, true, false, eGameRule_PlayerTurnBegin)",
                         "Template.TargetingMethod = class'X2TargetingMethod_MimicBeacon'"):
            self.assertIn(fragment, throw)
        spawn = (sdk / "X2Effect_SpawnMimicBeacon.uc").read_text()
        self.assertIn("AbilityInputContext.TargetLocations[0]", spawn)
        self.assertIn('UnitToSpawnName="MimicBeacon"', spawn)
        layout = (sdk / "X2TargetingMethod_MimicBeacon.uc").read_text()
        self.assertIn("!World.CanUnitsEnterTile(TeleportTile)", layout)
        lifetime = (sdk / "X2Ability_MimicBeacon.uc").read_text()
        self.assertIn("BuildPersistentEffect(default.MIMIC_BEACON_TURNS_LENGTH", lifetime)
        self.assertIn("AddEffectHitModifier(eHit_Success, default.GuaranteedToHitMod", lifetime)

    @unittest.skipUnless(os.environ.get("APX_GAME_CONFIG_ROOT"), "requires private game config")
    def test_stock_game_config_and_enemy_handler(self):
        """Confirm installed turn/range/health and the visible standard shot AI branch."""
        config = Path(os.environ["APX_GAME_CONFIG_ROOT"])
        skills = (config / "DefaultGameData_SoldierSkills.ini").read_text(encoding="utf-8-sig")
        core = (config / "DefaultGameCore.ini").read_text(encoding="utf-8-sig")
        stats = (config / "DefaultGameData_CharacterStats.ini").read_text(encoding="utf-8-sig")
        ai = (config / "DefaultAI.ini").read_text(encoding="utf-8-sig")
        self.assertRegex(skills, r"MIMIC_BEACON_TURNS_LENGTH\s*=\s*1\b")
        self.assertRegex(core, r"MIMICBEACON_RANGE\s*=\s*10\b")
        self.assertIn('ABILITIES_ALLOWED_TO_HIT="StandardShot"', core)
        self.assertRegex(stats, r"(?m)\[MimicBeacon X2CharacterTemplate\][^\[]+\[eStat_AlertLevel\]")
        beacon_stats = re.split(r"\n\[", stats.split("[MimicBeacon X2CharacterTemplate]", 1)[1])[0]
        self.assertIn("CharacterBaseStats[eStat_HP]=12", beacon_stats)
        self.assertIn("BehaviorName=MimicBeaconBehavior, NodeType=Sequence, Child[0]=IsUnitTypeVisible-MimicBeacon", ai)
        self.assertIn("Child[0]=IsAbilityAvailable-StandardShot, Child[1]=SelectMimicBeaconTargetForStandardShot", ai)
