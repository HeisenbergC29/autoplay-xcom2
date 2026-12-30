"""#188 and #261 run the actual group, geometry and moving melee competition code.

Native state, line-of-sight responses and movement paths are controlled SDK
doubles. The fixtures do not emulate reflex moves or run the Windows game.
"""
from dataclasses import dataclass
import re
from types import SimpleNamespace as NS
from unittest.mock import Mock
import unittest

from test_live_unit_stats import UCArray, UnitFixture
import test_ready_explosion_attack_selection as attacks
from test_ready_explosion_melee import Tile, ref
from test_ready_explosion_move import new_snapshot
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import function_body
from uc_math import load_uc_function


CONTACT = CLASSES / "APX_ContactEnvelope.uc"
MISSION = CLASSES / "APX_MissionPlanner.uc"
ENEMY = CLASSES / "APX_EnemyKnowledge.uc"


@dataclass(frozen=True)
class Point:
    """Stock world position restricted to the vector subtraction used in the planner."""

    x: int
    y: int
    z: int

    def __sub__(self, other):
        """Return the difference of two independently specified world positions."""
        return Point(self.x - other.x, self.y - other.y, self.z - other.z)


class ContactFixture:
    """Bind real UnrealScript bodies to a single current history and native rays."""

    def __init__(self, soldier, target, path):
        """Install one visible target group and one currently unseen hostile group."""
        self.soldier, self.target, self.path = soldier, target, UCArray(path)
        self.soldier.TileLocation = path[0]
        self.soldier.IsConcealed = Mock(return_value=False)
        self.soldier.UnitBreaksConcealment = Mock(return_value=True)
        self.soldier.GetConcealmentDetectionDistance = Mock(return_value=150)
        self.detector = UnitFixture(25, "UnknownHostile", 9, "Alien")
        self.detector.TileLocation = Tile(5, 4, 0)
        self.detector.GetVisibilityRadius = Mock(return_value=4)
        self.detector.DoesUnitBreaksConcealmentIgnoringDistance = Mock(return_value=False)
        self.detector.GroupMembershipID = 42
        self.configure_member(self.detector)
        self.target.GroupMembershipID = 41
        self.soldier.UnitSize = self.detector.UnitSize = 1
        self.groups = {41: self.group(41, target.ObjectID), 42: self.group(42, 25)}
        self.objects = {soldier.ObjectID: soldier, target.ObjectID: target, 25: self.detector,
                        **self.groups}
        self.visible = UCArray([ref(target.ObjectID)])
        self.observed = UCArray()
        self.known = UCArray([ref(target.ObjectID), ref(self.detector.ObjectID)])
        self.index = 37
        self.history = NS(GetGameStateForObjectID=Mock(side_effect=self.read_object),
                          GetCurrentHistoryIndex=lambda: self.index)
        self.rays = {path[-1]: (True, 200 ** 2)}
        self.world = NS(IsTileOutOfRange=lambda _: False,
                        GetPositionFromTileCoordinates=lambda tile: Point(tile.X * 96, tile.Y * 96, tile.Z * 96),
                        CanSeeTileToTile=Mock(side_effect=self.ray))
        self.full_intel = NS(EnableFullIntel=True)
        self.uc = NS(**self.bind_methods())

    @staticmethod
    def group(group_id, *members):
        """Install reciprocal-ready native group metadata with an explicit roster."""
        return NS(ObjectID=group_id, bRemoved=False, m_arrMembers=UCArray(ref(n) for n in members))

    @staticmethod
    def configure_member(member, damage=3.0, aim=65.0, flags=0):
        """Install base facts while leaving transient enemy resources unreadable."""
        member.GetBaseStat=Mock(return_value=aim)
        member.GetPrimaryWeapon=Mock(return_value=NS(GetMyTemplate=lambda:NS(Aim=0,BaseDamage=NS(Damage=damage,PlusOne=0))))
        member.capability_flags=flags
        member.TurnStartLocation=Tile(8,4,0)

    def read_object(self, object_id, _return_type="reference", epoch=None):
        """Look up references only in the declared current simulation frame."""
        return self.objects.get(object_id) if epoch in (None, self.index) else None

    def ray(self, source, tile):
        """Return an SDK ray result with an independent native squared distance."""
        if source not in {unit.TileLocation for unit in self.objects.values()
                          if isinstance(unit, UnitFixture) and unit.GroupMembershipID==42}:
            raise AssertionError("native ray must originate at the verified detector")
        visible, distance = self.rays.get(tile, (False, 0))
        return visible, NS(DefaultTargetDist=distance)

    def bind_methods(self):
        """Adapt stock casts, syntax and out values while preserving production decisions."""
        env = dict(XCOMHISTORY=self.history, XWORLD=self.world, FullIntel=self.full_intel,
                   INDEX_NONE=-1, eReturnType_Reference="reference", Square=lambda n: n * n,
                   METERSTOUNITS=lambda n: n * 100, VSizeSq=lambda p: p.x ** 2 + p.y ** 2 + p.z ** 2,
                   XComGameState_AIGroup=lambda obj: obj if hasattr(obj, "m_arrMembers") else None,
                   XComGameState_Unit=lambda obj: obj if isinstance(obj, UnitFixture) else None,
                   Mission=NS(TileDistance=lambda a,b:abs(a.X-b.X)+abs(a.Y-b.Y)+abs(a.Z-b.Z)))
        self.soldier.GroupMembershipID=0
        enemy_env=dict(env, FClamp=lambda x,l,h:max(l,min(x,h)),CapabilityFlags=lambda actor:actor.capability_flags,
                       Capability_Control=1,Capability_Area=2,Capability_Support=4,eTeam_TheLost="Lost",
                       eStat_Offense="eStat_Offense",X2WeaponTemplate=lambda template:template)
        for name in ("MeanWeaponDamage","WeaponThreatWeight","TargetThreatValue"):
            enemy_env[name]=load_uc_function(ENEMY,name)
        enemy_source=ENEMY.read_text(encoding="utf-8-sig")
        enemy_env["PrimaryWeaponMeanDamage"]=compile_fragment("PrimaryWeaponMeanDamage","Enemy",
            function_body(enemy_source,"PrimaryWeaponMeanDamage"),enemy_env)
        env["EnemyKnowledge"]=NS(TargetThreat=compile_fragment("TargetThreat","Enemy,bBaseAim=False",
            function_body(enemy_source,"TargetThreat"),enemy_env))
        for name in ("SupportsAnchorVisibility", "ConcealedContactPossible", "HasRoutinePairBudget"):
            env[name] = load_uc_function(CONTACT, name)
        source = CONTACT.read_text(encoding="utf-8-sig")
        for name, args in (
            ("VerifiedMeleeContactGroup", "UnitState,HistoryIndex"),
            ("IsUnseenMeleeContactGroup", "Group,TargetGroupID,VisibleEnemies,ObservedUnits"),
            ("HasMeleeContactGeometry", "Soldier,Detector,Tile,RemainingLOS"),
            ("CollectNewMeleeDetectors",
             "Soldier,TargetGroupID,KnownUnits,VisibleEnemies,ObservedUnits,HistoryIndex,RemainingDetectors,RemainingLOS,Detectors,Evidence='contact_unconfirmed'"),
            ("FindAdditionalMeleeContact",
             "Soldier,Target,Path,KnownUnits,VisibleEnemies,ObservedUnits,HistoryIndex,RemainingDetectors,RemainingTiles,RemainingLOS,Evidence=''"),
            ("ReadMeleeGroupStrength","Soldier,GroupID,KnownUnits,HistoryIndex"),
            ("WasMeleeGroupApproaching","Soldier,GroupID,VerifiedPatrolGroupID,HistoryIndex"),
        ):
            body = function_body(source, name)
            body = body.replace("class'APX_FullIntel'.default.EnableFullIntel", "FullIntel.EnableFullIntel")
            body = body.replace("class'APX_EnemyKnowledge'.static.","EnemyKnowledge.")
            body = body.replace("class'APX_MissionPlanner'.static.","Mission.")
            body = body.replace("for (Step = 1; Step < Path.Length; ++Step)", "for Step in range(1, Path.Length)")
            if name == "IsUnseenMeleeContactGroup":
                body = re.sub(r"return ([^;]+);", r"return (\1, ObservedMemberID);", body)
            if name == "HasMeleeContactGeometry":
                body = body.replace("if (!`XWORLD.CanSeeTileToTile(DetectorTile, Tile, Visibility)",
                    "bLOS, Visibility = XWORLD.CanSeeTileToTile(DetectorTile, Tile); if (!bLOS")
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS);", body)
            if name == "CollectNewMeleeDetectors":
                body = body.replace(
                    "if (!IsUnseenMeleeContactGroup(Group, TargetGroupID, VisibleEnemies, ObservedUnits, ObservedMemberID))",
                    "bUnseen, ObservedMemberID = IsUnseenMeleeContactGroup(Group, TargetGroupID, VisibleEnemies, ObservedUnits); "
                    "if (!bUnseen)")
                body = body.replace(
                    "if (!HasMeleeContactGeometry(Soldier, Detector, Soldier.TileLocation, RemainingLOS)",
                    "bContact, RemainingLOS = HasMeleeContactGeometry(Soldier, Detector, Soldier.TileLocation, "
                    "RemainingLOS); if (!bContact")
                returned = "return (RemainingDetectors, RemainingLOS, Evidence);"
                body = body.replace("return;", returned) + returned
            if name == "FindAdditionalMeleeContact":
                body = body.replace("CollectNewMeleeDetectors(Soldier,",
                                    "RemainingDetectors, RemainingLOS, Evidence = CollectNewMeleeDetectors(Soldier,")
                body = body.replace("if (HasMeleeContactGeometry(Soldier, Detector, Tile, RemainingLOS)",
                    "bContact, RemainingLOS = HasMeleeContactGeometry(Soldier, Detector, Tile, RemainingLOS); if (bContact")
                body = re.sub(r"return ([^;]+);",
                              r"return (\1, RemainingDetectors, RemainingTiles, RemainingLOS, Evidence);", body)
            if name == "ReadMeleeGroupStrength":
                body = "Strength = 0.0;"+body
                body = re.sub(r"return ([^;]+);",r"return (\1, VerifiedMembers, RosterSize);",body)
            env[name] = compile_fragment(name, args, body, env)
        return env

    def find(self, pairs=20, tiles=10, rays=10, evidence=False):
        """Run the real route entry with finite shared budgets and return unspent work."""
        read=self.uc.FindAdditionalMeleeContact(self.soldier, self.target, self.path,
            self.known, self.visible, self.observed, self.index, pairs, tiles, rays)
        return read if evidence else read[:4]


class MeleeContactReadTests(unittest.TestCase):
    """Pure and native-adapter tests for the positive contact evidence."""

    def setUp(self):
        """Use a route with an out-of-contact origin and two movement steps."""
        self.fx = ContactFixture(UnitFixture(1, "Soldier"), UnitFixture(10, "Target", 9, "Alien"),
                                 [Tile(1, 2, 0), Tile(3, 2, 0), Tile(5, 2, 0)])

    def test_membership_requires_current_reciprocal_roster(self):
        """A missing, stale, mismatched or malformed group yields zero."""
        group = self.fx.groups[42]
        self.assertIs(group, self.fx.uc.VerifiedMeleeContactGroup(self.fx.detector, self.fx.index))
        self.assertIsNone(self.fx.uc.VerifiedMeleeContactGroup(self.fx.detector, self.fx.index - 1))
        for field, value in (("ObjectID", 44), ("bRemoved", True), ("m_arrMembers", UCArray([ref(99)]))):
            with self.subTest(field=field):
                self.fx.objects[42] = self.fx.group(42, 25)
                setattr(self.fx.objects[42], field, value)
                self.assertEqual(0, self.fx.find()[0])

    def test_whole_visible_and_target_groups_are_excluded(self):
        """One currently visible member excludes an otherwise hidden detector."""
        group = self.fx.groups[42]
        classify = self.fx.uc.IsUnseenMeleeContactGroup
        self.assertEqual((True, 0), classify(group, 41, self.fx.visible, self.fx.observed))
        group.m_arrMembers.AddItem(ref(23))
        self.fx.visible.AddItem(ref(23))
        self.assertEqual((False, 23), classify(group, 41, self.fx.visible, self.fx.observed))
        self.assertEqual((False, 0), classify(group, 42, self.fx.visible, self.fx.observed))
        self.assertEqual(0, self.fx.find()[0])
        self.fx.visible.pop()
        self.fx.observed.AddItem(23)
        self.assertEqual(0, self.fx.find()[0])
        self.fx.detector.GroupMembershipID = 41
        self.fx.groups[41].m_arrMembers.AddItem(ref(25))
        self.assertEqual(0, self.fx.find()[0])
        self.fx.world.CanSeeTileToTile.assert_not_called()

    def test_invalid_member_reference_leaves_an_unobserved_group_unconfirmed(self):
        """A missing member reference does not prove a squad observation or justify a ray."""
        for invalid_id in (0, -1):
            with self.subTest(invalid_id=invalid_id):
                self.fx.groups[42].m_arrMembers[:] = [ref(invalid_id), ref(25)]
                self.assertEqual((0, 18, 10, 10, "contact_unconfirmed"), self.fx.find(evidence=True))
        self.fx.world.CanSeeTileToTile.assert_not_called()

    def test_native_range_height_and_concealment(self):
        """LOS alone is insufficient beyond sight or current concealment detection."""
        read = self.fx.uc.HasMeleeContactGeometry
        landing = self.fx.path[-1]
        unit, detector = self.fx.soldier, self.fx.detector
        self.assertEqual((True, 2), read(unit, detector, landing, 3))
        self.fx.rays[landing] = (True, 401 ** 2)
        self.assertEqual((False, 2), read(unit, detector, landing, 3))
        self.fx.rays[landing] = (True, 200 ** 2)
        unit.IsConcealed.return_value = True
        self.assertEqual((False, 2), read(unit, detector, landing, 3))
        detector.DoesUnitBreaksConcealmentIgnoringDistance.return_value = True
        self.assertEqual((True, 2), read(unit, detector, landing, 3))
        detector.UnitSize = 2
        self.assertEqual((False, 3), read(unit, detector, landing, 3))

    def test_origin_geometry_and_epoch_changes_do_not_prove_new_contact(self):
        """Starting in the detector's current ray or losing freshness earns no penalty."""
        self.fx.rays[self.fx.path[0]] = (True, 399 ** 2)
        self.assertEqual(0, self.fx.find()[0])
        del self.fx.rays[self.fx.path[0]]
        self.fx.world.CanSeeTileToTile.side_effect = self.changing_ray
        self.assertEqual(0, self.fx.find()[0])

    def changing_ray(self, source, tile):
        """Advance the same native history during the one positive ray."""
        result = self.fx.ray(source, tile)
        if result[0]:
            self.fx.index += 1
        return result

    def test_shared_budgets_and_unavailable_inputs(self):
        """Inspect existing known entries once, spend actual rays and require current inputs."""
        self.assertEqual((42, 16, 8, 7), self.fx.find())
        self.assertEqual((0, 5, 10, 10), self.fx.find(pairs=5))
        self.assertEqual((0, 20, 1, 10), self.fx.find(tiles=1))
        self.assertEqual((0, 18, 10, 0), self.fx.find(rays=1))
        self.fx.full_intel.EnableFullIntel = False
        self.assertEqual((0, 20, 10, 10), self.fx.find())
        self.fx.full_intel.EnableFullIntel = True
        self.fx.detector.IsIncapacitated.return_value = True
        self.assertEqual((0, 18, 10, 10), self.fx.find())

    def test_detector_collection_excludes_visible_and_uses_pair_budget(self):
        """Collect just the verified unseen detector and charge the origin check."""
        output = UCArray([self.fx.target])
        remaining = self.fx.uc.CollectNewMeleeDetectors(self.fx.soldier, 41,
            self.fx.known, self.fx.visible, self.fx.observed, self.fx.index, 3, 3, output)
        self.assertEqual([self.fx.detector], output)
        self.assertEqual((1, 2, "contact_unconfirmed"), remaining)
        self.fx.world.CanSeeTileToTile.assert_called_once_with(
            self.fx.detector.TileLocation, self.fx.path[0])

    def test_group_profile_reads_base_facts_for_authorized_members_only(self):
        """Known installed damage and effect types change strength. An unlisted unit stays unread."""
        read=self.fx.uc.ReadMeleeGroupStrength
        group=self.fx.groups[42]
        group.m_arrMembers.AddItem(ref(77))
        args=(self.fx.soldier,42,self.fx.known,self.fx.index)
        self.assertEqual((1.0,1,2),read(*args))
        self.assertNotIn(77,[call.args[0] for call in self.fx.history.GetGameStateForObjectID.call_args_list])
        self.fx.configure_member(self.fx.detector,damage=6.0,aim=80.0,flags=3)
        self.assertEqual((1.5,1,2),read(*args))
        self.fx.detector.GetCurrentStat.assert_not_called()
        self.assertEqual((0.0,0,0),read(self.fx.soldier,42,self.fx.known,self.fx.index-1))

    def test_preexisting_observation_and_verified_past_patrol_motion_are_distinct(self):
        """A visible arrival is not new; a completed approach never predicts the next turn."""
        approaching=self.fx.uc.WasMeleeGroupApproaching
        self.assertTrue(approaching(self.fx.soldier,42,42,self.fx.index))
        self.assertFalse(approaching(self.fx.soldier,42,0,self.fx.index))
        self.fx.detector.TurnStartLocation=Tile(2,2,0)
        self.assertFalse(approaching(self.fx.soldier,42,42,self.fx.index))
        self.fx.visible.AddItem(ref(25))
        self.assertEqual("already_observed_contact",self.fx.find(evidence=True)[-1])
        self.fx.visible.pop()
        self.assertEqual("new_route_contact",self.fx.find(evidence=True)[-1])
        self.assertEqual("contact_unconfirmed",self.fx.find(rays=0,evidence=True)[-1])


class MeleeContactSelectionTests(unittest.TestCase):
    """Exercise normal ChooseAction, its real native path verifier and the real contact read."""

    def setUp(self):
        """Put a lethal sword strike close enough in score to a safe rifle shot."""
        self.attack = attacks.ReadyExplosionAttackSelectionTests()
        self.attack.setUp()
        self.combat = self.attack.combat
        self.contact = ContactFixture(self.attack.source, self.combat.enemy,
            [*self.attack.path, self.attack.landing])
        self.combat.visible = self.contact.visible
        self.combat.preview[10] = (11, 11, 95, 95, 0)
        self.find = Mock(side_effect=self.contact.uc.FindAdditionalMeleeContact)
        self.support = UnitFixture(80, "Squadmate", team=self.attack.source.GetTeam())
        self.support.IsAbleToAct = Mock(return_value=True)
        self.support.NumActionPoints = Mock(return_value=2)
        self.squad = [self.attack.source, self.support]
        self.project_points = Mock(return_value=(True, UCArray()))
        mission = self.combat.env["Mission"]
        mission.HasActiveMissionDeadline = Mock(return_value=False)
        mission.HasBleedingSquadmate = Mock(return_value=False)
        mission.ApplyConstructiveSoftPenalty = load_uc_function(MISSION, "ApplyConstructiveSoftPenalty")
        self.combat.env.update(Contact=NS(FindAdditionalMeleeContact=self.find,
                                          ReadMeleeGroupStrength=self.contact.uc.ReadMeleeGroupStrength,
                                          WasMeleeGroupApproaching=self.contact.uc.WasMeleeGroupApproaching,
                                          PathStatusPenalty=lambda _: 24.0), FMin=min)
        self.bind_risk_methods()
        self.args = dict(MeleeContactChecks=1, ContactUnits=self.contact.known,
                         ObservedContactUnits=self.contact.observed,
                         ContactHistoryIndex=self.contact.index, RemainingContactDetectors=20,
                         RemainingContactTiles=10, RemainingContactLOS=10)

    def bind_risk_methods(self):
        """Bind the compiled risk calculation to controlled own-unit AP and native contact reads."""
        planner = CLASSES / "APX_CombatPlanner.uc"
        self.penalty = load_uc_function(planner, "AdditionalMeleeRiskPenalty")
        body = "Members = 0; Wounds = AttackerWounds = 0.0;" + function_body(self.combat.source, "ReadMeleeSquadWounds")
        body = body.replace("if (class'APX_ActionEconomy'.static.ProjectAfterAction(Ability, Attacker, RetainedPoints))",
                            "Projected, RetainedPoints = ProjectAfterAction(Ability, Attacker); if (Projected)")
        body = body.replace("foreach `XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Ally)",
                            "for Ally in OwnScan()")
        body = re.sub(r"return ([^;]+);", r"return (\1, ResponsePoints);", body)
        self.wounds = compile_fragment("ReadMeleeSquadWounds", "Attacker,Ability", body,
            dict(XCOMHISTORY=self.contact.history, FClamp=lambda x, low, high: max(low, min(x, high)),
                 Clamp=lambda x, low, high: max(low, min(x, high)), FMax=max, Max=max,
                 eTeam_XCom=self.attack.source.GetTeam(), eStat_HP="eStat_HP", OwnScan=lambda: self.squad,
                 ProjectAfterAction=self.project_points))
        body = function_body(self.combat.source, "ScoreAdditionalMeleeRisk")
        body = body.replace("Strength = class'APX_ContactEnvelope'", "Strength, VerifiedMembers, RosterSize = class'APX_ContactEnvelope'")
        body = body.replace("HistoryIndex, VerifiedMembers, RosterSize);", "HistoryIndex);")
        body = body.replace("Wounds = ReadMeleeSquadWounds(Soldier, Ability, ResponsePoints);",
                            "Wounds, ResponsePoints = ReadMeleeSquadWounds(Soldier, Ability);")
        body = re.sub(r"return ([^;]+);", r"return (\1, Detail);", body)
        self.score_risk = compile_fragment("ScoreAdditionalMeleeRisk",
            "Soldier, Ability, GroupID, HistoryIndex, VerifiedPatrolGroupID, ContactUnits, KillChance, Detail",
            body, dict(Contact=self.combat.env["Contact"], ReadMeleeSquadWounds=self.wounds,
                       AdditionalMeleeRiskPenalty=self.penalty))
        self.combat.env["ScoreAdditionalMeleeRisk"] = self.score_risk

    def add_hostiles(self, count):
        """Extend the observed-intel roster with numerically strong, distinct members."""
        for offset in range(count):
            member = UnitFixture(26 + offset, "ArbitraryModName", 9, "Alien")
            member.GroupMembershipID = 42
            member.TileLocation = Tile(5, 5 + offset, 0)
            member.UnitSize = 1
            member.GetVisibilityRadius = Mock(return_value=4)
            member.DoesUnitBreaksConcealmentIgnoringDistance = Mock(return_value=False)
            self.contact.configure_member(member, damage=6.0, aim=80.0, flags=3)
            reference = ref(member.ObjectID)
            self.contact.objects[member.ObjectID] = member
            self.contact.known.AddItem(reference)
            self.contact.groups[42].m_arrMembers.AddItem(reference)

    def winner(self, **overrides):
        """Return native proposed ability, target and score from the real rank."""
        found, action, target_index, score = self.combat.choose(**{**self.args, **overrides})
        self.assertTrue(found)
        return action.AbilityObjectRef.ObjectID, action.AvailableTargets[target_index].PrimaryTarget.ObjectID, score

    def test_landing_changes_choice(self):
        """D13 shape with no fresh pod. Two distinct cones outweigh a close rifle alternative."""
        body = function_body(self.combat.source, "ScoreLanding").replace("class'APX_MissionPlanner'.static.", "Mission.")
        body = body.replace("class'APX_ConeTerrain'.static.", "Terrain.")
        body = re.sub(r"return ([^;]+);", r"return (\1,Detail);", body)
        enemies = {k:NS(ObjectID=k, bRemoved=False, IsMeleeOnly=lambda:True,
                        TileLocation=Tile(27,13,5)) for k in (91,92)}
        env = dict(XCOMHISTORY=NS(GetGameStateForObjectID=enemies.get), XComGameState_Unit=lambda e:e,
                   eStat_HP="eStat_HP", eStat_ShieldHP="eStat_ShieldHP", Terrain=NS(LandingWitness=lambda e,t:2, DropCost=lambda s,t:12,
                       AdjacentBlast=lambda t:0, BlastCost=lambda n,h:18), IsVisibleHostile=lambda *a:True,
                   UCArray=UCArray, INDEX_NONE=-1, XWORLD=NS(TileHasFloorThatIsDestructible=lambda t:False),
                   Mission=NS(LandingSupportCost=lambda *_:0), Cover=NS(PossibleBlastSource=lambda *a:0))
        score = compile_fragment("ScoreLanding","Soldier,Target,Tile,VisibleEnemies,Snapshot,Detail",
            "Penalty=0; OtherLevel=0; BlastID=0; FloorRisk=0; WorldCount=0; Seen=UCArray();" + body, env)
        self.combat.env["ScoreLanding"] = score
        self.combat.visible.extend([ref(91),ref(91)])
        self.assertEqual(121,self.winner(RemainingContactTiles=0)[0])
        self.assertIn("landing_xy=1",self.combat.last_contact_evidence)
        self.combat.visible.append(ref(92))
        self.assertEqual(120,self.winner(RemainingContactTiles=0)[0])
        self.assertIn("other_level=2",self.combat.last_contact_evidence)
        env["XWORLD"].TileHasFloorThatIsDestructible = lambda t:True
        env["Cover"].PossibleBlastSource = lambda *a:77
        self.winner(RemainingContactTiles=0)
        self.assertIn("landing_penalty=48",self.combat.last_contact_evidence)

    def test_other_group_changes_the_winner_and_reuses_native_path(self):
        """A positive estimate can promote the safe legal shot within its score range."""
        self.assertEqual((121, 10), self.winner(MeleeContactChecks=0)[:2])
        self.attack.cache.BuildPathToTile.reset_mock()
        self.assertEqual((120, 10), self.winner()[:2])
        self.attack.cache.BuildPathToTile.assert_called_once()
        self.find.assert_called_once()
        self.assertEqual(self.contact.path, self.find.call_args.args[2])

    def test_target_group_known_group_or_unknown_add_no_penalty(self):
        """Neither same-group LOS, current squad visibility nor lack of evidence changes rank."""
        detector = self.contact.detector
        detector.GroupMembershipID = 41
        self.contact.groups[41].m_arrMembers.AddItem(ref(25))
        self.assertEqual((121, 10), self.winner()[:2])
        detector.GroupMembershipID = 42
        self.contact.groups[42].m_arrMembers.AddItem(ref(23))
        self.contact.visible.AddItem(ref(23))
        self.assertEqual((121, 10), self.winner()[:2])
        self.assertIn("evidence=already_observed_contact", self.combat.last_contact_evidence)
        self.contact.visible.pop()
        self.contact.observed.AddItem(23)
        self.assertEqual((121, 10), self.winner()[:2])
        self.contact.observed.pop()
        self.assertEqual((121, 10), self.winner(RemainingContactTiles=0)[:2])
        self.assertIn("evidence=contact_unconfirmed", self.combat.last_contact_evidence)

    def test_rank_reports_a_malformed_group_and_a_real_observation_distinctly(self):
        """An explicit observation counts even when an earlier roster reference is unusable."""
        detector_id = self.contact.detector.ObjectID
        self.contact.groups[42].m_arrMembers[:] = [ref(0), ref(detector_id)]
        original = self.winner(MeleeContactChecks=0)
        self.assertEqual(original, self.winner())
        self.assertIn("evidence=contact_unconfirmed", self.combat.last_contact_evidence)
        self.contact.observed.AddItem(detector_id)
        self.assertEqual(original, self.winner())
        self.assertIn("evidence=already_observed_contact", self.combat.last_contact_evidence)
        self.contact.world.CanSeeTileToTile.assert_not_called()

    def test_stationary_or_explosive_landing_is_not_a_contact_candidate(self):
        """The existing hard explosion guard and stationary action keep precedence."""
        self.attack.destinations[10] = self.attack.origin
        self.assertEqual((121, 10), self.winner()[:2])
        self.attack.destinations[10] = self.attack.landing
        reader = self.attack.native
        reader.destructible(40, reader.radial(self.attack.landing, self.attack.landing), ready=True)
        self.assertEqual((120, 10), self.winner()[:2])
        self.find.assert_not_called()

    def test_decision_snapshot_veto_precedes_new_group_assessment(self):
        """A blocked landing spends no contact probe; fresh clear evidence permits one."""
        reader = self.attack.native
        _, actor = reader.destructible(
            40, reader.radial(self.attack.landing, self.attack.landing), ready=True)
        snapshot = new_snapshot()
        self.combat.env["ExplosionSnapshot"] = snapshot
        self.assertEqual((120, 10), self.winner()[:2])
        self.assertEqual(2, snapshot.SnapshotBounds.Length)
        self.find.assert_not_called()

        actor.IsReadyToExplode.return_value = False
        self.combat.env["ExplosionSnapshot"] = new_snapshot()
        self.assertEqual((120, 10), self.winner()[:2])
        self.find.assert_called_once()

    def test_penalty_is_bounded_and_the_probe_is_spent_once(self):
        """Keep a strong legal kill and share a single assessment across competing blades."""
        self.combat.preview[10] = (2, 2, 0, 70, 0)
        _, _, full = self.winner(MeleeContactChecks=0)
        ability, target, score = self.winner()
        self.assertEqual((121, 10), (ability, target))
        self.assertGreater(full, score)
        self.assertLessEqual(full - score, 160)
        self.combat.visible.AddItem(ref(11))
        self.attack.sword.AvailableTargets.AddItem(self.combat.targets[1])
        self.find.reset_mock()
        self.assertEqual((121, 11), self.winner()[:2])
        self.find.assert_called_once()

    def test_strong_group_promotes_the_same_shot_that_a_weak_group_does_not(self):
        """Run the full legal rank with identical abilities and different group facts."""
        self.combat.preview[10] = (2, 2, 0, 70, 0)
        self.assertEqual((121, 10), self.winner()[:2])
        self.add_hostiles(3)
        self.contact.configure_member(self.contact.detector, damage=6.0, aim=80.0, flags=3)
        self.attack.source.stats["eStat_HP"] = 3.0
        self.support.NumActionPoints.return_value = 0
        self.assertEqual((121, 10), self.winner(MeleeContactChecks=0)[:2])
        self.assertEqual((120, 10), self.winner(VerifiedPatrolGroupID=42)[:2])
        self.assertIn("members_measured=4", self.combat.last_contact_evidence)
        self.assertIn("prior_patrol_advance=observed", self.combat.last_contact_evidence)

    def test_cost_scales_with_strength_wounds_available_ap_and_kill(self):
        """Penalty is bounded and each isolated tactical input has the intended effect."""
        baseline = self.penalty(1.0, 0.2, 2, 0.8)
        self.assertGreater(self.penalty(2.0, 0.2, 2, 0.8), baseline)
        self.assertGreater(self.penalty(1.0, 0.6, 2, 0.8), baseline)
        self.assertGreater(self.penalty(1.0, 0.2, 0, 0.8), baseline)
        self.assertGreater(self.penalty(1.0, 0.2, 2, 0.1), baseline)
        self.assertEqual(0, self.penalty(0.0, 1.0, 0, 0.0))
        self.assertEqual(160, self.penalty(100.0, 1.0, 0, 0.0))

    def test_response_counts_exact_standard_points_of_current_own_units(self):
        """Separate the attacker's projected points from acting allies' current points."""
        self.squad.append(self.contact.detector)
        self.attack.source.stats["eStat_HP"] = 3.0
        self.project_points.return_value = (True, UCArray(["standard", "move", "special"]))
        self.assertEqual((0.7, 3), self.wounds(self.attack.source, None))
        self.contact.detector.GetCurrentStat.assert_not_called()
        self.project_points.return_value = (False, UCArray(["standard"]))
        self.support.IsAbleToAct.return_value = False
        self.assertEqual((0.7, 0), self.wounds(self.attack.source, None))

    def test_score_explains_partial_roster_and_unavailable_native_facts(self):
        """Partial coverage is a measured subtotal and stale evidence earns no estimate."""
        self.contact.groups[42].m_arrMembers.AddItem(ref(77))
        args = (self.attack.source, None, 42, self.contact.index, 0, self.contact.known, 0.9, "")
        cost, detail = self.score_risk(*args)
        self.assertGreater(cost, 0)
        self.assertIn("roster_coverage=partial", detail)
        self.contact.index += 1
        cost, detail = self.score_risk(*args)
        self.assertEqual(0, cost)
        self.assertIn("group_strength=unknown", detail)

    def test_urgent_deadline_leaves_native_ranking(self):
        """The soft contact assessor does not run for expiry-sensitive objective work."""
        self.combat.env["Mission"].HasActiveMissionDeadline.return_value = True
        self.assertEqual((121, 10), self.winner()[:2])
        self.find.assert_not_called()

    def test_single_civilian_to_spare_keeps_the_urgent_attack(self):
        """A narrow civilian margin preserves the urgent score of a legal attack."""
        self.add_hostiles(3)
        self.combat.preview[10] = (11, 11, 0, 70, 0)
        normal = self.winner(CivilianMargin=3, FinalCivilianThreatID=10)
        self.assertEqual((120, 10), normal[:2])
        self.find.reset_mock()
        urgent = self.winner(CivilianMargin=1, FinalCivilianThreatID=10)
        self.assertEqual((121, 10), urgent[:2])
        self.find.assert_not_called()

    def test_controller_reuses_one_snapshot_and_three_shared_limits(self):
        """The controller wires both inputs and the three limits in declaration order."""
        controller = (CLASSES / "APX_Controller.uc").read_text(encoding="utf-8-sig")
        make_decision = function_body(controller, "MakeDecision")
        self.assertEqual(1, make_decision.count("MeleeContactChecks = 1;"))
        self.assertIn("if (bContactSnapshotComplete && !bSquadUrgentHealAvailable)", make_decision)
        self.assertIn("MeleeObservedUnits.AddItem(ObservedContact.UnitID);", make_decision)
        call = re.search(r"\.ChooseAction\((.*?)\)\s*&& iConditionalPaidReload", make_decision, re.S)
        self.assertIsNotNone(call)
        arguments = [part.strip() for part in call[1].split(",")]
        start = arguments.index("iConditionalPaidReload")
        self.assertEqual([
            "iConditionalPaidReload", "ExplosionSnapshot", "ContactSnapshotUnits",
            "MeleeObservedUnits", "FocusHistoryIndex", "MeleeContactChecks",
            "RemainingRoutineContactChecks", "RemainingContactTiles", "RemainingContactLOS",
            "AdditionalMeleeGroupID",
        ], arguments[start:start + 10])
        planner = (CLASSES / "APX_CombatPlanner.uc").read_text(encoding="utf-8-sig")
        signature = planner.split("static function bool ChooseAction(", 1)[1].split(")", 1)[0]
        parameters = [part.split()[-1] for part in signature.split(",")]
        start = parameters.index("iConditionalPaidReload")
        self.assertEqual([
            "iConditionalPaidReload", "ExplosionSnapshot", "ContactUnits",
            "ObservedContactUnits", "ContactHistoryIndex", "MeleeContactChecks",
            "RemainingContactDetectors", "RemainingContactTiles", "RemainingContactLOS",
            "AdditionalMeleeGroupID",
        ], parameters[start:start + 10])
        self.assertEqual(["RescueCivilianTiles", "MeleeContactEvidence", "AmbushPatrolRef.ObjectID", "StasisEvidence",
                          "TargetReview", "RegenReview", "UnitShots", "PullView", "AidReview", "MissionRecorder", "PairOpening", "CivilianDelay"], arguments[-12:])
        self.assertEqual(["TargetReview", "RegenReview", "StandingShots", "SharedPulls", "AidReview", "HunkerRecorder", "PairOpening", "CivilianDelay"], parameters[-8:])
        self.assertEqual(len(arguments), len(parameters))
        self.assertLess(make_decision.index("BuildSnapshot("), make_decision.index("MeleeContactChecks = 1;"))
        self.assertLess(make_decision.index("MeleeContactChecks = 1;"), make_decision.index(".ChooseAction("))
        self.assertIn('MissionRecorder.Marker("melee_route_contact"', make_decision)


if __name__ == "__main__":
    unittest.main()
