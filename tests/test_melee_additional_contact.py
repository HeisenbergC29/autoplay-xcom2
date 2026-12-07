"""#188 runs the actual group, geometry and SwordSlice competition code.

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

    def read_object(self, object_id, _return_type="reference", epoch=None):
        """Look up references only in the declared current simulation frame."""
        return self.objects.get(object_id) if epoch in (None, self.index) else None

    def ray(self, source, tile):
        """Return an SDK ray result with an independent native squared distance."""
        if source != self.detector.TileLocation:
            raise AssertionError("native ray must originate at the verified detector")
        visible, distance = self.rays.get(tile, (False, 0))
        return visible, NS(DefaultTargetDist=distance)

    def bind_methods(self):
        """Adapt stock casts, syntax and out values while preserving production decisions."""
        env = dict(XCOMHISTORY=self.history, XWORLD=self.world, FullIntel=self.full_intel,
                   INDEX_NONE=-1, eReturnType_Reference="reference", Square=lambda n: n * n,
                   METERSTOUNITS=lambda n: n * 100, VSizeSq=lambda p: p.x ** 2 + p.y ** 2 + p.z ** 2,
                   XComGameState_AIGroup=lambda obj: obj if hasattr(obj, "m_arrMembers") else None,
                   XComGameState_Unit=lambda obj: obj if isinstance(obj, UnitFixture) else None)
        for name in ("SupportsAnchorVisibility", "ConcealedContactPossible", "HasRoutinePairBudget"):
            env[name] = load_uc_function(CONTACT, name)
        source = CONTACT.read_text(encoding="utf-8-sig")
        for name, args in (
            ("VerifiedMeleeContactGroup", "UnitState,HistoryIndex"),
            ("IsUnseenMeleeContactGroup", "Group,TargetGroupID,VisibleEnemies,ObservedUnits"),
            ("HasMeleeContactGeometry", "Soldier,Detector,Tile,RemainingLOS"),
            ("CollectNewMeleeDetectors",
             "Soldier,TargetGroupID,KnownUnits,VisibleEnemies,ObservedUnits,HistoryIndex,RemainingDetectors,RemainingLOS,Detectors"),
            ("FindAdditionalMeleeContact",
             "Soldier,Target,Path,KnownUnits,VisibleEnemies,ObservedUnits,HistoryIndex,RemainingDetectors,RemainingTiles,RemainingLOS")
        ):
            body = function_body(source, name)
            body = body.replace("class'APX_FullIntel'.default.EnableFullIntel", "FullIntel.EnableFullIntel")
            body = body.replace("for (Step = 1; Step < Path.Length; ++Step)", "for Step in range(1, Path.Length)")
            if name == "HasMeleeContactGeometry":
                body = body.replace("if (!`XWORLD.CanSeeTileToTile(DetectorTile, Tile, Visibility)",
                    "bLOS, Visibility = XWORLD.CanSeeTileToTile(DetectorTile, Tile); if (!bLOS")
                body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS);", body)
            if name == "CollectNewMeleeDetectors":
                body = body.replace(
                    "if (!HasMeleeContactGeometry(Soldier, Detector, Soldier.TileLocation, RemainingLOS)",
                    "bContact, RemainingLOS = HasMeleeContactGeometry(Soldier, Detector, Soldier.TileLocation, "
                    "RemainingLOS); if (!bContact")
                returned = "return (RemainingDetectors, RemainingLOS);"
                body = body.replace("return;", returned) + returned
            if name == "FindAdditionalMeleeContact":
                body = body.replace("CollectNewMeleeDetectors(Soldier,",
                                    "RemainingDetectors, RemainingLOS = CollectNewMeleeDetectors(Soldier,")
                body = body.replace("if (HasMeleeContactGeometry(Soldier, Detector, Tile, RemainingLOS)",
                    "bContact, RemainingLOS = HasMeleeContactGeometry(Soldier, Detector, Tile, RemainingLOS); if (bContact")
                body = re.sub(r"return ([^;]+);",
                              r"return (\1, RemainingDetectors, RemainingTiles, RemainingLOS);", body)
            env[name] = compile_fragment(name, args, body, env)
        return env

    def find(self, pairs=20, tiles=10, rays=10):
        """Run the real route entry with finite shared budgets and return unspent work."""
        return self.uc.FindAdditionalMeleeContact(self.soldier, self.target, self.path,
            self.known, self.visible, self.observed, self.index, pairs, tiles, rays)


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
        self.assertTrue(self.fx.uc.IsUnseenMeleeContactGroup(group, 41, self.fx.visible, self.fx.observed))
        group.m_arrMembers.AddItem(ref(23))
        self.fx.visible.AddItem(ref(23))
        self.assertFalse(self.fx.uc.IsUnseenMeleeContactGroup(group, 41, self.fx.visible, self.fx.observed))
        self.assertEqual(0, self.fx.find()[0])
        self.fx.visible.pop()
        self.fx.observed.AddItem(23)
        self.assertEqual(0, self.fx.find()[0])
        self.fx.detector.GroupMembershipID = 41
        self.fx.groups[41].m_arrMembers.AddItem(ref(25))
        self.assertEqual(0, self.fx.find()[0])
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
        self.assertEqual((1, 2), remaining)
        self.fx.world.CanSeeTileToTile.assert_called_once_with(
            self.fx.detector.TileLocation, self.fx.path[0])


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
        mission = self.combat.env["Mission"]
        mission.HasActiveMissionDeadline = Mock(return_value=False)
        mission.HasBleedingSquadmate = Mock(return_value=False)
        mission.ApplyConstructiveSoftPenalty = load_uc_function(MISSION, "ApplyConstructiveSoftPenalty")
        self.combat.env.update(Contact=NS(FindAdditionalMeleeContact=self.find,
                                          PathStatusPenalty=lambda _: 24.0), FMin=min)
        self.args = dict(MeleeContactChecks=1, ContactUnits=self.contact.known,
                         ObservedContactUnits=self.contact.observed,
                         ContactHistoryIndex=self.contact.index, RemainingContactDetectors=20,
                         RemainingContactTiles=10, RemainingContactLOS=10)

    def winner(self, **overrides):
        """Return native proposed ability, target and score from the real rank."""
        found, action, target_index, score = self.combat.choose(**{**self.args, **overrides})
        self.assertTrue(found)
        return action.AbilityObjectRef.ObjectID, action.AvailableTargets[target_index].PrimaryTarget.ObjectID, score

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
        self.contact.visible.pop()
        self.contact.observed.AddItem(23)
        self.assertEqual((121, 10), self.winner()[:2])
        self.contact.observed.pop()
        self.assertEqual((121, 10), self.winner(RemainingContactTiles=0)[:2])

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
        self.assertEqual((121, 10, full - 12.0), self.winner())
        self.combat.visible.AddItem(ref(11))
        self.attack.sword.AvailableTargets.AddItem(self.combat.targets[1])
        self.find.reset_mock()
        self.assertEqual((121, 11), self.winner()[:2])
        self.find.assert_called_once()

    def test_urgent_deadline_leaves_native_ranking(self):
        """The soft contact assessor does not run for expiry-sensitive objective work."""
        self.combat.env["Mission"].HasActiveMissionDeadline.return_value = True
        self.assertEqual((121, 10), self.winner()[:2])
        self.find.assert_not_called()

    def test_controller_reuses_one_snapshot_and_three_shared_limits(self):
        """The controller wires both inputs and the three limits in declaration order."""
        controller = (CLASSES / "APX_Controller.uc").read_text(encoding="utf-8-sig")
        make_decision = function_body(controller, "MakeDecision")
        self.assertEqual(1, make_decision.count("MeleeContactChecks = 1;"))
        self.assertIn("if (bContactSnapshotComplete && !bSquadUrgentHealAvailable)", make_decision)
        self.assertIn("MeleeObservedUnits.AddItem(ObservedContact.UnitID);", make_decision)
        call = make_decision.split(".ChooseAction(", 1)[1].split(") && iConditionalPaidReload", 1)[0]
        tail = [part.strip() for part in call.split(",")[-13:-3]]
        self.assertEqual([
            "iConditionalPaidReload", "ExplosionSnapshot", "ContactSnapshotUnits",
            "MeleeObservedUnits", "FocusHistoryIndex", "MeleeContactChecks",
            "RemainingRoutineContactChecks", "RemainingContactTiles", "RemainingContactLOS",
            "AdditionalMeleeGroupID",
        ], tail)
        planner = (CLASSES / "APX_CombatPlanner.uc").read_text(encoding="utf-8-sig")
        signature = planner.split("static function bool ChooseAction(", 1)[1].split(")", 1)[0]
        self.assertEqual([
            "iConditionalPaidReload", "ExplosionSnapshot", "ContactUnits",
            "ObservedContactUnits", "ContactHistoryIndex", "MeleeContactChecks",
            "RemainingContactDetectors", "RemainingContactTiles", "RemainingContactLOS",
            "AdditionalMeleeGroupID",
        ], [part.split()[-1] for part in signature.split(",")[-13:-3]])
        self.assertLess(make_decision.index("BuildSnapshot("), make_decision.index("MeleeContactChecks = 1;"))
        self.assertLess(make_decision.index("MeleeContactChecks = 1;"), make_decision.index(".ChooseAction("))
        self.assertIn('MissionRecorder.Marker("melee_route_contact"', make_decision)


if __name__ == "__main__":
    unittest.main()
