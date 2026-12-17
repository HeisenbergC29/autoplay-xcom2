"""Run the installed grenade estimate and the native-route comparison using UC bodies."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_poison_field_facts as poison
import test_detonation_escape as detonation
import test_precontact_poison as preparation
from test_detonation_escape import CONTROLLER, PLANNER
from test_pending_detonation import Tile, ref
from test_precontact_poison import Vector
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import function_body


SOURCE = (CLASSES / "APX_ControlledGrenadeThreat.uc").read_text(encoding="utf-8-sig")


class ControlledGrenadeTests(unittest.TestCase):
    """Use actual metadata, geometry, path gates and comparison; fixtures supply native calls."""

    def setUp(self):
        """Provide a visible former ally with a renamed loaded grenade and a wounded soldier."""
        self.native = detonation.DetonationDecisionTests()
        self.native.setUp()
        self.victim = self.native.soldier(11, Tile(9, 20, 3), ap=1, hp=3, attacks=(0.0, 0.0))
        self.victim.UnitSize = 1
        self.caster = NS(ObjectID=21, TileLocation=Tile(0, 20, 3), IsAlive=lambda: True,
                         IsIncapacitated=lambda: False, bRemovedFromPlay=False, controlled=True)
        self.hunker = NS(GetMyTemplateName=lambda: "HunkerDown")
        self.native.native.objects.update({21: self.caster, 501: self.hunker})
        self.refs = poison.UCArray([ref(21)])
        self.good, self.edge = Tile(13, 20, 3), Tile(10, 20, 3)
        self.native.route_cache(self.victim, (self.good, 4, self.edge))
        self.markers = []

        self.facts = poison.PoisonFieldTests()
        self.facts.setUp()
        self.read_fields = Mock(wraps=self.read_installed_grenade)
        self.grenade = self.facts.weapon
        self.grenade.iRange, self.grenade.iRadius = 10, 3
        self.grenade.BaseDamage = NS(Damage=3)
        self.grenade.ThrownGrenadeEffects = poison.UCArray([
            poison.effect("X2Effect_ApplyWeaponDamage", bIgnoreBaseDamage=False)])
        self.template = poison.loaded("RenamedThrow")
        self.template.bUseThrownGrenadeEffects = True
        self.template.TargetingMethod = NS(Name="X2TargetingMethod_Grenade")
        self.template.Hostility = "offensive"
        self.template.AbilityTriggers = poison.UCArray([NS(player=True)])
        self.template.AbilityMultiTargetStyle = poison.effect("X2AbilityMultiTarget_Radius",
            bUseWeaponRadius=True, fTargetRadius=0.0, AbilityBonusRadii=poison.UCArray())
        self.installed = self.facts.install(101, self.template)
        env = self.facts.uc
        for name in ("X2AbilityMultiTarget_Radius", "X2TargetingMethod_Grenade", "X2Effect_ApplyWeaponDamage"):
            env["NativeClasses"][name] = NS(Name=name)
        self.template.TargetingMethod = env["NativeClasses"]["X2TargetingMethod_Grenade"]
        env.update(X2GrenadeTemplate=lambda item: item if item is self.grenade else None,
                   X2AbilityMultiTarget_Radius=poison.cast_as("X2AbilityMultiTarget_Radius"),
                   X2Effect_ApplyWeaponDamage=poison.cast_as("X2Effect_ApplyWeaponDamage"),
                   eHostility_Offensive="offensive")

        self.frame = object()
        self.history = NS(GetGameStateForObjectID=lambda aid, *_: self.native.native.objects.get(aid),
                          GetCurrentHistoryIndex=self.facts.fixture.history.GetCurrentHistoryIndex,
                          GetGameStateFromHistory=lambda _: self.frame,
                          Owned=lambda: self.native.fixture.own)
        self.view = self.bind_forecast()
        self.bind_movement_comparison()
        self.bind_controller_selection()

    def read_installed_grenade(self, _history, epoch, observer, caster, *outputs):
        """Connect the native installed-reader doubles to the forecast snapshot."""
        return self.facts.uc["ReadKnownThrownGrenades"](
            self.facts.fixture.history, epoch, observer, caster, *outputs)

    def capture(self):
        """Capture the same index used by the authorized inventory reader."""
        return self.view.Capture(self.victim, self.history.GetCurrentHistoryIndex(), self.refs)

    def bind_forecast(self):
        """Bind real capture and geometry, modeling only value-copy and native vectors."""
        geometry = preparation.PreContactPoisonTests()
        geometry.setUp()
        memory = NS(History=None, Envelopes=poison.UCArray(), Squad=poison.UCArray())
        env = dict(XCOMHISTORY=self.history, Memory=memory, Struct=NS, Vector=Vector,
                   XWORLD=NS(IsTileOutOfRange=lambda _: False,
                             GetPositionFromTileCoordinates=lambda tile: Vector(tile.X*96, tile.Y*96, tile.Z*96)),
                   WorldUnitsToMeters=1/64, XComGameState_Unit=lambda unit:unit, eTeam_XCom="XCom", INDEX_NONE=-1,
                   eReturnType_Reference="reference", VSizeSq=lambda point:point.squared(),
                   FMax=max, Square=lambda value:value**2, Sqrt=lambda value:value**0.5,
                   Combat=NS(IsReclaimableControlledSquadmate=lambda _, caster:caster.controlled),
                   Stats=NS(ReadKnownThrownGrenades=self.read_fields), Poison=NS(**geometry.helpers))
        for name, args in (("PositionMeters", "Tile"), ("IsCurrent", ""),
                           ("CaptureCaster", "Observer,Caster,bOrdinaryEnemies=False"),
                           ("Capture", "Observer,HistoryIndex,VisibleEnemies,bOrdinaryEnemies=False"),
                           ("InsideGrenadeReach", "Point,Caster,Throw,Radius"),
                           ("CanShareGrenade", "Point,Other,Caster,Throw,Radius"),
                           ("SharedDamage", "MovingID,Tile,Victims,bOriginalOnly"),
                           ("EstimateRisk", "MovingID,Tile")):
            body = function_body(SOURCE, name)
            body = re.sub(r"\b(History|ObservedFrame|ObservedIndex|Envelopes|Squad)\b", r"Memory.\1", body)
            for native, fixture in (
                    ("class'XComWorldData'.const.WORLD_UNITS_TO_METERS_MULTIPLIER", "WorldUnitsToMeters"),
                    ("class'APX_CombatPlanner'.static.", "Combat."), ("class'APX_UnitStats'.static.", "Stats."),
                    ("local array<float> Throws, Radii, Damages;", "Throws = UCArray(); Radii = UCArray(); Damages = UCArray();"),
                    ("Envelope.Caster = PositionMeters(Caster.TileLocation);", "Origin = PositionMeters(Caster.TileLocation);"),
                    ("Envelope.Throw = Throws[Index];", "Envelope = Struct(Caster=Origin); Envelope.Throw = Throws[Index];"),
                    ("for (Index = 0; Index < Throws.Length; ++Index)", "for Index in range(Throws.Length)"),
                    ("foreach Memory.History.IterateByClassType(class'XComGameState_Unit', Soldier)", "for Soldier in Memory.History.Owned()"),
                    ("Footprint.UnitID = Soldier", "Footprint = Struct(); Footprint.UnitID = Soldier"),
                    ("PlaneOther.X = Sqrt(DistanceSquared);", "PlaneOther = Vector(Sqrt(DistanceSquared));"),
                    ("PlaneCaster.X = (RelativeCaster dot Separation) / PlaneOther.X;",
                     "Parallel = (RelativeCaster.X * Separation.X + RelativeCaster.Y * Separation.Y + RelativeCaster.Z * Separation.Z) / PlaneOther.X;"),
                    ("PlaneCaster.Y = Sqrt(FMax(0.0, VSizeSq(RelativeCaster) - Square(PlaneCaster.X)));",
                     "PlaneCaster = Vector(Parallel, Sqrt(FMax(0.0, VSizeSq(RelativeCaster) - Square(Parallel))));"),
                    ("vect(0,0,0)", "Vector(0)"), ("local float Risk, Damage;", "Risk = 0.0;")):
                body = body.replace(native, fixture)
            if name == "SharedDamage":
                body = "Worst = 0.0;" + body
            env[name] = compile_fragment(name, args, body, env)
        return NS(**env)

    def bind_movement_comparison(self):
        """Translate only the stock cache and out parameter boundaries in the real move comparison."""
        env = dict(self.native.env, XCOMHISTORY=self.history,
                   MissionRecorder=NS(Marker=lambda kind, fields: self.markers.append((kind, fields))),
                   AllowsDetonationPreparation=Mock(return_value=True), VisitedPositions=self.native.visits)
        self.allow_detonation = env["AllowsDetonationPreparation"]
        env["CollectRoutineBlockedEndpoints"] = compile_fragment("blocked", "UnitID,BlockedEndpoints",
            function_body(CONTROLLER, "CollectRoutineBlockedEndpoints"), env)
        env["RoutineEndpointBlocked"] = compile_fragment("endpoint_blocked", "Destination,BlockedEndpoints,bPriority,EmergencyRoute",
            function_body(PLANNER, "RoutineEndpointBlocked"), env)
        env["ScoreControlledGrenadeDispersal"] = compile_fragment("score", "Before,After,Health,LostAttack,MoveCost,ExtraRisk",
            function_body(PLANNER, "ScoreControlledGrenadeDispersal"), env)
        self.score = env["ScoreControlledGrenadeDispersal"]
        path = "Path = UCArray(); Probes = 0;" + function_body(PLANNER, "ChooseControlledGrenadeDispersal")
        for native, fixture in (
                ("Cache.GetCacheOriginAndMaxCost(CacheOrigin, MaxCost);", "CacheOrigin, MaxCost = Cache.GetCacheOriginAndMaxCost();"),
                ("Cache.GetAllPathableTiles(Tiles, MaxCost);", "Tiles = Cache.GetAllPathableTiles(MaxCost);"),
                ("GetMoveAttackOptions(Soldier, VisibleEnemies, BestNow, BestAfter);", "BestNow, BestAfter = GetMoveAttackOptions(Soldier, VisibleEnemies);"),
                ("for (Sample = 0; Sample < Count && Probes < 6 && RemainingCover > 0; ++Sample)", "for Sample in range(Count)"),
                ("Index = (Sample", "if (Probes >= 6 || RemainingCover <= 0) break; Index = (Sample"),
                (" / Max(1, Count - 1)", " // Max(1, Count - 1)"),
                ("if (!Cache.BuildPathToTile(Tile, Path) ||", "Built, Path = Cache.BuildPathToTile(Tile); if (!Built ||"),
                ("if (MoveAP == 0\n            || !CheckTimedObjectPath(Soldier, Path, ExtraRisk, RemainingConcealment, RemainingCover, ExplosionSnapshot))",
                 "if (MoveAP == 0) continue; Safe, ExtraRisk, RemainingConcealment, RemainingCover = CheckTimedObjectPath(Soldier, Path, RemainingConcealment, RemainingCover); if (!Safe)"),
                ("Result = Path;", "Result = UCArray(Path);")):
            path = path.replace(native, fixture)
        path = re.sub(r"\b(eStat_\w+)\b", r"'\1'", path)
        path = re.sub(r"return ([^;]+);", r"return (\1, RemainingConcealment, RemainingCover, Result, Score);", path)
        env["Mission"] = NS(ChooseControlledGrenadeDispersal=compile_fragment("choose", "Soldier,Forecast,Before,VisibleEnemies,BlockedEndpoints,RemainingConcealment,RemainingCover,Result", path, env))
        body = function_body(CONTROLLER, "CompareControlledGrenadeMove")
        body = "bCompetitive = false; Score = -10000;" + body.replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = re.sub(r"if \(Mission.ChooseControlledGrenadeDispersal\((.*?)\)\)",
                      r"Found, RemainingConcealment, RemainingCover, Path, Score = Mission.ChooseControlledGrenadeDispersal(\1); if (Found)", body, flags=re.S)
        body = body.replace("RemainingConcealment, RemainingCover, Path, Score, ExplosionSnapshot);", "RemainingConcealment, RemainingCover, Path);")
        body = re.sub(r"return ([^;]+);", r"return (\1, Path, Score);", body)
        self.compare = compile_fragment("compare", "Soldier,Forecast,VisibleEnemies,WinningScore,WinningAbilityID,RemainingConcealment,RemainingCover,Path", body, env)

    def bind_controller_selection(self):
        """Run the actual decision branch against a retained legal native order."""
        body = function_body(CONTROLLER, "MakeDecision")
        start = body.index("if (ControlledGrenades == none && DelayedThreatEnemies.Length > 0)")
        finish = body.index("if (CivilianMargin >= 0", start)
        body = body[start:finish]
        body = re.sub(r"&& CompareControlledGrenadeMove\((.*?)\)\)\s*\{",
                      r") { Competes, CandidatePath, Score = CompareControlledGrenadeMove(\1); } else { Competes = false; } if (Competes) {", body, flags=re.S)
        body = body.replace("RemainingConcealmentChecks, RemainingTempoCoverChecks, CandidatePath, Score, ExplosionSnapshot);",
                            "RemainingConcealmentChecks, RemainingTempoCoverChecks, CandidatePath);")
        preamble = ("bMove = false; bArea = false; BestUnit = UnitState;"
                    'BestMovePlanner = ""; BestPath = UCArray(); CandidatePath = UCArray(); BestLocations = UCArray();')
        self.select = compile_fragment("select", "UnitState,BestAction,BestScore,FocusHistoryIndex,DelayedThreatEnemies",
            preamble + body + "return (bMove, BestPath, BestScore, BestMovePlanner);",
            dict(NewControlledGrenadeView=lambda: self.view, CompareControlledGrenadeMove=self.compare,
                 RemainingConcealmentChecks=6, RemainingTempoCoverChecks=24))

    def test_declared_grenade_uses_the_installed_item_not_its_name(self):
        """Check units, compatible effect shape, ownership and missing equipment independently."""
        facts = self.facts.uc
        declared = facts["ReadDeclaredGrenade"]
        self.assertTrue(facts["HasDirectThrownDamage"](self.grenade))
        self.assertEqual((True, 15, 3, 3), declared(self.template, self.grenade, 0, 0, 0))
        geometry = [poison.UCArray() for _ in range(3)]
        self.assertTrue(self.read_installed_grenade(None, self.history.GetCurrentHistoryIndex(), 11, 21, *geometry))
        self.assertEqual([[15], [3], [3]], geometry)
        self.template.AbilityMultiTargetStyle.AbilityBonusRadii.AddItem(NS())
        self.assertFalse(declared(self.template, self.grenade, 0, 0, 0)[0])
        self.template.AbilityMultiTargetStyle.AbilityBonusRadii.Length = 0
        self.facts.item.OwnerStateObject.ObjectID = 99
        self.assertTrue(self.read_installed_grenade(None, self.history.GetCurrentHistoryIndex(), 11, 21, *geometry))
        self.assertEqual([[], [], []], geometry)
        self.grenade.ThrownGrenadeEffects[0].bIgnoreBaseDamage = True
        self.assertFalse(facts["HasDirectThrownDamage"](self.grenade))
        self.assertFalse(declared(self.template, self.grenade, 0, 0, 0)[0])

    def test_geometry_reaches_single_and_shared_targets_in_three_dimensions(self):
        """Check stock units, reach cutoff, and tilted/vertical pair bounds."""
        self.assertEqual(Vector(13.5, 30, 4.5), self.view.PositionMeters(self.victim.TileLocation))
        self.assertTrue(self.view.InsideGrenadeReach(Vector(18), Vector(0), 15, 3))
        self.assertFalse(self.view.InsideGrenadeReach(Vector(18.001), Vector(0), 15, 3))
        share = self.view.CanShareGrenade
        self.assertTrue(share(Vector(12, 0, 2), Vector(14, 0, 6), Vector(0), 15, 3))
        self.assertFalse(share(Vector(12, 0, 0), Vector(12, 0, 6.001), Vector(0), 15, 3))
        self.assertTrue(share(Vector(12, 0, 2), Vector(12, 0, 2), Vector(0), 15, 3))
        self.assertFalse(share(Vector(20), Vector(24), Vector(0), 15, 3))
        self.assertTrue(self.capture())
        ally = self.native.soldier(12, Tile(9, 21, 3))
        ally.UnitSize = 1
        self.assertTrue(self.capture())
        self.assertAlmostEqual(4.05, self.view.EstimateRisk(11, self.victim.TileLocation))
        self.assertEqual(0, self.view.EstimateRisk(11, self.good))
        self.frame = object()
        self.assertFalse(self.view.IsCurrent())
        self.assertEqual(-1, self.view.EstimateRisk(11, self.good))
        self.assertTrue(self.capture())
        self.facts.fixture.history.index += 1
        self.assertFalse(self.view.IsCurrent())

    def test_forecast_does_not_authorize_an_unchanged_or_unobserved_ally(self):
        """Gate source equipment on visible, recoverable side change before reading it."""
        self.caster.controlled = False
        self.assertFalse(self.capture())
        self.caster.controlled = True
        self.refs.Length = 0
        self.assertFalse(self.capture())
        self.read_fields.assert_not_called()
        self.refs.AddItem(ref(21))
        self.installed.SourceWeapon.ObjectID = 800
        self.assertFalse(self.capture())
        self.read_fields.assert_called_once()

    def test_score_requires_relief_and_penalizes_lost_actions_and_path_risk(self):
        """Preserve urgent orders and reject stale/unchanged endpoint values."""
        self.assertEqual(-10000, self.score(3, -1, 3, 0, 2, 0))
        self.assertEqual(-10000, self.score(3, 3, 3, 0, 2, 0))
        self.assertGreater(self.score(3, 0, 3, 0, 2, 0), self.score(3, 0, 3, 40, 4, 2))
        self.assertEqual(100, self.score(30, 0, 3, 0, 0, 0))

    def test_e2e_dispersal_competes_with_legal_hunker(self):
        """Run D59-shaped known gear, candidate movement and ordinary-order competition."""
        for case in ("exit", "shared_only", "no_relief", "path_hazard", "detonation_risk", "native_blocked",
                     "visited", "visited_other_floor", "higher_priority", "ownership_unchanged", "no_item"):
            with self.subTest(case=case):
                self.setUp()
                if case == "no_relief":
                    self.native.route_cache(self.victim, (self.edge, 2))
                if case == "shared_only":
                    ally = self.native.soldier(12, Tile(9, 18, 3))
                    ally.UnitSize = 1
                    self.native.route_cache(self.victim, (Tile(9, 23, 3), 2))
                if case == "path_hazard":
                    self.native.hazards.append(self.edge)
                if case == "detonation_risk":
                    self.allow_detonation.return_value = False
                if case == "native_blocked":
                    self.victim.cache.IsTileReachable = lambda _: False
                if case == "visited":
                    self.native.visits.AddItem(NS(UnitID=11, Tile=self.good, bLeftWhileConcealed=False))
                if case == "visited_other_floor":
                    below = Tile(self.good.X, self.good.Y, self.good.Z - 1)
                    self.native.visits.AddItem(NS(UnitID=11, Tile=below, bLeftWhileConcealed=False))
                if case == "ownership_unchanged":
                    self.caster.controlled = False
                if case == "no_item":
                    self.installed.SourceWeapon.ObjectID = 800
                opening_score = 130 if case == "higher_priority" else (15 if case == "shared_only" else 40)
                hunker = NS(AbilityObjectRef=ref(501))
                selected, path, score, planner = self.select(self.victim, hunker, opening_score,
                    self.history.GetCurrentHistoryIndex(), self.refs)
                self.assertEqual(case in ("exit", "shared_only", "visited_other_floor"), selected)
                if case in ("ownership_unchanged", "no_item"):
                    self.assertEqual([], self.markers)
                    self.victim.cache.BuildPathToTile.assert_not_called()
                    continue
                self.assertEqual(1, len(self.markers))
                self.assertEqual("controlled_grenade_comparison", self.markers[0][0])
                self.assertIn("certainty=nominal_geometry readiness=unknown", self.markers[0][1])
                self.assertIn("ability=HunkerDown", self.markers[0][1])
                if selected:
                    self.assertEqual("controlled_grenade_disperse", planner)
                    self.assertGreater(score, opening_score)
                    self.assertEqual(self.victim.TileLocation, path[0])
                    self.assertEqual(Tile(9, 23, 3) if case == "shared_only" else self.good, path[-1])
                else:
                    self.assertEqual(([], opening_score), (path, score))
                if case in ("no_relief", "native_blocked", "visited"):
                    self.victim.cache.BuildPathToTile.assert_not_called()

    def test_regular_decision_calls_the_comparison_before_native_dispatch(self):
        """Connect a winning comparison to the existing native StandardMove path."""
        body = function_body(CONTROLLER, "MakeDecision")
        self.assertIn("ControlledGrenades.Capture(UnitState, FocusHistoryIndex, DelayedThreatEnemies)", body)
        start = body.index("&& CompareControlledGrenadeMove(")
        self.assertIn('BestMovePlanner = "controlled_grenade_disperse"', body[start:start+800])
        self.assertLess(start,body.index("if (CompareDetonationExits("))


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires WOTC SDK")
class StockGrenadeThreatContractTests(unittest.TestCase):
    """Check the relevant native mechanisms against local stock source."""

    def test_hunker_stats_and_frag_shape(self):
        """Hunker changes Dodge and Defense; ThrowGrenade is indirect with loaded blast radius."""
        classes = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        throw = function_body((classes / "X2Ability_Grenades.uc").read_text(), "ThrowGrenade")
        self.assertIn("StandardAim.bIndirectFire = true;", throw)
        self.assertIn("Template.bUseThrownGrenadeEffects = true;", throw)
        self.assertIn("RadiusMultiTarget.bUseWeaponRadius = true;", throw)
        item = function_body((classes / "X2Item_DefaultGrenades.uc").read_text(encoding="cp1252"), "CreateFragGrenade")
        self.assertIn("Template.ThrownGrenadeEffects.AddItem(WeaponDamageEffect);", item)
        hunker = function_body((classes / "X2Ability_DefaultAbilitySet.uc").read_text(), "AddHunkerDownAbility")
        self.assertIn("AddPersistentStatChange(eStat_Defense,", hunker)
        self.assertIn("AddPersistentStatChange(eStat_Dodge,", hunker)
        self.assertNotIn("eStat_ArmorMitigation", hunker)
