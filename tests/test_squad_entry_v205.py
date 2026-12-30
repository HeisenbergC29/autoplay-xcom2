"""#655. Run production comparisons with a mutable map, history, AP and ability costs."""
from copy import copy
from math import hypot
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import re
import unittest

import test_cone_retreat as retreat
import test_regeneration_choice_v106 as regen
import test_tile_contact as fields
from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import CLASSES, function_body


def method(source, name, args, env, prefix=""):
    """Translate class references, value copies and fresh out arrays in the selected UC method."""
    body = function_body((CLASSES / ("APX_" + source + ".uc")).read_text(), name)
    body = re.sub(r"class'(?:APX_)?(\w+)'\.(?:static|const)\.", r"\1.", body)
    body = body.replace("Below = Tile;", "Below = Copy(Tile);")
    body = body.replace("local array<name> Points;", "Points=UCArray();")
    body = body.replace("local array<TTile> Others;", "Others=UCArray();")
    body = re.sub(r'"unit=" \$ Soldier.ObjectID.*?\$ Relief', "str(Relief)", body, flags=re.S)
    return compile_fragment(name, args, prefix + body, env)


class EntryTests(unittest.TestCase):
    """Use the game-shaped observer and group doubles shared with the tile planner."""

    def setUp(self):
        """Enable a second dormant group without changing the map's observer identities."""
        f = self.f = fields.FieldCases()
        f.setUp()
        f.fx.groups[41].IsEngaged = lambda: False
        self.other = f.fx.target.ObjectID
        self.state = f.map.State

    def test_intermediate_groups_and_stale_cache(self):
        """Two crossings count even with an empty landing. A new path cannot inherit the union."""
        f = self.f
        f.observe(f.safe)
        f.observe(f.end, self.other)
        f.observe(f.end, self.other)
        f.begin()
        f.map.BeginTeamComparison()
        path = UCArray([f.start, f.safe, f.end, fields.Tile(23, 18, 1)])
        self.assertEqual(2, f.map.PlanningBand(path))
        self.assertEqual([42, 41], self.state.RoadContacts)
        self.assertTrue(f.map.MultipleEntry())
        self.assertAlmostEqual(4, f.map.TeamEntryValue(12, path))
        self.assertIn("entry_groups=2", f.map.DescribeFields(path))
        f.route(f.end)
        self.assertFalse(f.map.MultipleEntry())
        self.assertEqual([41], self.state.RoadContacts)
        f.fx.groups[41].IsEngaged = lambda: True
        f.begin()
        f.route(f.end, f.safe)
        self.assertEqual([42], self.state.RoadContacts)
        f.world.NumRebuilds += 1
        self.assertEqual(12, f.map.TeamEntryValue(12, path))

    def test_break_in_travel_order_and_simultaneous_observers(self):
        """A viewer outside hidden detection becomes relevant only at or after the first alarm."""
        f = self.f
        f.s.IsConcealed.return_value = True
        f.fx.target.DoesUnitBreaksConcealmentIgnoringDistance = lambda: False
        f.s.GetConcealmentDetectionDistance.return_value = 192
        f.observe(f.safe, self.other, 193)
        f.observe(f.end, 25, 100)
        f.begin()
        f.route(f.safe, f.end)
        self.assertFalse(f.map.MultipleEntry())
        f.route(f.end, f.safe)
        self.assertEqual([42], self.state.RoadContacts)
        self.assertEqual([42, 41], self.state.ExposedRoute)
        self.assertTrue(f.map.MultipleEntry())
        f.observe(f.end, self.other, 100)
        f.begin(False)
        self.assertEqual(-1, f.route(f.end))
        self.assertFalse(f.map.MultipleEntry())
        f.begin()
        self.state.bFieldIncomplete = True
        f.route(f.end)
        self.assertTrue(self.state.bRouteIncomplete)
        self.assertTrue(f.map.MultipleEntry())
        self.assertEqual(2, len(self.state.RoadContacts))

    def test_support_is_not_clustering(self):
        """No bonus inside support distance. A farther second floor increases the same cost."""
        f = self.f
        self.state.SupportTiles[:] = [fields.Tile(20, 17, 1)]
        self.state.bCompareTeam = True
        self.state.AfterRevealCount = 0
        self.assertEqual(0, f.map.Separation(f.end))
        far = fields.Tile(29, 17, 3)
        self.assertEqual(4, f.map.Separation(far))
        self.assertEqual(8, f.map.TeamEntryValue(20, UCArray([f.start, far])))
        self.state.AfterRevealCount = 2
        self.state.FieldMover.IsConcealed = lambda: True
        self.assertAlmostEqual(2.01, f.map.TeamEntryValue(20, UCArray([f.start, far])))
        self.assertEqual(20, f.map.TeamEntryValue(20, UCArray([f.start, f.end])))

    def test_one_empty_turn_limit(self):
        """A different player, a rewind and a later turn do not reuse a stalled turn."""
        allow = method("Controller", "CanDelayEntry", "OwnerID,Turn", dict(EntryDelayOwner=7, EntryDelayTurn=3))
        self.assertEqual([False, True, True, True], [allow(7, 4), allow(8, 4), allow(7, 1), allow(7, 5)])

    def test_accepted_movement_invalidates_only_preparation(self):
        """Run the actual success branch for an arm, an unrelated order, and a quiet scout move."""
        body = function_body((CLASSES/"APX_Controller.uc").read_text(), "RecordSubmittedOrder")
        branch = body[body.index("if (Plan.bMove || Plan.bContactReactionSelected)"):body.index("if (Plan.bMove && Plan.bPreContactChoice)")]
        remember = compile_fragment("Remember", "Plan,bRevealedContactPrepared",
                                    branch + "return bRevealedContactPrepared;", {})
        ready = False
        for move, arm, expected in ((False, True, True), (False, False, True), (True, False, False)):
            ready = remember(NS(bMove=move, bContactReactionSelected=arm, ContactOpening=None), ready)
            self.assertEqual(expected, ready)


class ChainTests(unittest.TestCase):
    """Exercise drop, blast, second actor, geometry and a two-point terminal shot."""

    def test_lower_floor_and_reach(self):
        """Count a shared blast once and treat an unknown lower floor as unresolved."""
        site = NS(X=3, Y=4, Z=5)
        ally = NS(X=4, Y=6, Z=1)
        soldier = NS(TileLocation=site, NumActionPoints=lambda _: 2, IsConcealed=lambda: False)
        foe = NS(TileLocation=site, ObjectID=9, IsMeleeOnly=lambda: True)
        visible = UCArray([foe])
        terrain = NS(AdjacentBlast=lambda tile: 7, FloorBelow=lambda *_: 1, LandingWitness=lambda *_: 2)
        env = dict(Copy=copy, FMin=min, Square=lambda v: v*v, INDEX_NONE=-1,
                   XWORLD=NS(TileHasFloorThatIsDestructible=lambda _: True),
                   FullIntel=NS(CanPlanAtTile=lambda *_: True), ConeTerrain=terrain,
                   MissionPlanner=NS(GetMeleeThreatReach=lambda _: 4, CollectRallyPositions=lambda *_: None),
                   UCArray=UCArray, XComGameState_Unit=lambda x: x,
                   CombatPlanner=NS(IsVisibleHostile=lambda *_: True),
                   XCOMHISTORY=NS(GetGameStateForObjectID=lambda _: foe))
        for name, args in (("ChainCost", "DropLevels,Upper,Lower,bShared"), ("NearAlly", "Site,Others"),
                           ("Exposure", "Soldier,Tile,Others"), ("Threatened", "Soldier,TargetID,Enemies"),
                           ("EscapeWeight", "Soldier,Enemies,Reaches"),
                           ("OutsideReach", "Tile,Enemies,Reaches=UCArray()")):
            prefix = "Lower=0;Levels=0;" if name == "Exposure" else ""
            env[name] = method("ChainRisk", name, args, env, prefix)
        self.assertEqual(54, env["Exposure"](soldier, site, [ally]))
        self.assertEqual(5, site.Z)
        self.assertEqual(42, env["Exposure"](soldier, site, []))
        self.assertEqual(18, env["EscapeWeight"](soldier, visible, UCArray([4])))
        self.assertEqual(0, env["EscapeWeight"](soldier, visible, UCArray([-1])))
        self.assertFalse(env["OutsideReach"](ally, visible, UCArray([4])))
        terrain.FloorBelow = lambda *_: -1
        self.assertEqual(-1, env["Exposure"](soldier, site, []))
        self.assertTrue(env["Threatened"](soldier, 9, visible))
        self.assertFalse(env["Threatened"](soldier, 8, visible))
        self.assertFalse(env["OutsideReach"](ally, visible))
        ally.X += 5
        self.assertTrue(env["OutsideReach"](ally, visible))

    def test_two_ap_stock_recovery_requires_final_cost(self):
        """Use an installed tick, 76% ordinary hit and one stock HP on the 24% miss."""
        fixture = regen.RegenerationTests()
        fixture.setUp()
        f, reader = fixture.f, fixture.reader
        f.enemy.AffectedByEffects.append(regen.attacks.ref(222))
        f.attacker.ActionPoints[:] = ["standard", "standard"]
        shot = NS(StandardRecovery=0.76*2 + 0.24)
        args = (f.attacker, f.ability, f.enemy, 54.36, 4, 6, 10, 76, 76, None)
        self.assertEqual(54.36, reader.AdjustShot(*args, shot))
        reader.EndProjection.return_value = True
        self.assertEqual(54.36, reader.AdjustShot(*args, None))
        self.assertAlmostEqual(40.28, reader.AdjustShot(*args, shot))
        reader.Priority.PriorityReason.return_value = "deadline"
        self.assertEqual(54.36, reader.AdjustShot(*args, shot))

    def test_partial_geometry_to_native_submission(self):
        """Use real shot pricing, movement cache and final submission with a missing cone direction."""
        retreat.RetreatTests.setUpClass()
        for outside in (True, False):
            with self.subTest(outside=outside):
                fixture = retreat.RetreatTests()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                fixture.c.b.TileLocation.Z = 1
                fixture.pawn.GetMobility = lambda: 14
                fixture.plan.CollectRallyPositions = lambda *_: None
                fixture.review.APX_ChainRisk = NS(Threatened=lambda *_: True, OutsideReach=lambda *_: outside,
                    Exposure=lambda _, tile, allies: 42 if tile == fixture.path[0] else 0)
                fixture.review.APX_ExplosiveCoverKnowledge.PossibleBlastSource = lambda *_: 0
                fixture.choose()
                self.assertTrue(fixture.review.bChainOnly, fixture.review.Reason)
                self.assertEqual((int(outside), int(not outside)), (fixture.move.call_count, fixture.cast.call_count))


class IsolationTests(unittest.TestCase):
    """Run the actual decision chain against a conditional nonlethal object offer."""

    def setUp(self):
        """Bind one vetted offer and a pair of existing per-tile observations for the same mover."""
        tile = fields.Tile
        source, destination = tile(21, 8, 1), tile(24, 2, 1)
        self.s = NS(ObjectID=7, TileLocation=source, IsEnemyUnit=lambda _: True,
                    ActionPoints=UCArray(["standard"]*2), NumActionPoints=lambda _: 2)
        enemy = NS(ObjectID=8, TileLocation=tile(28, 20, 1), IsAlive=lambda: True, IsIncapacitated=lambda: False,
                   bRemoved=False, bRemovedFromPlay=False)
        self.path = UCArray([source, destination])
        self.offer = NS(SourceID=7, AbilityID=9, Slot=0, bEligible=True, Spent=2, Occupants=UCArray([8]), SurvivorID=8)
        self.offers = [self.offer]
        self.end = NS(Tile=destination, Ordinary=75, FloorValue=0, BindSource=0)
        origin = self.origin = NS(Tile=source, Ordinary=146, FloorValue=0, BindSource=0)
        lane = NS(EnemyID=8, AbilityID=21, BindID=22, BindRange=96, TargetMask=0, BindMask=0, Maximum=1152)
        self.ready = Mock(return_value=True)
        self.last = NS(IsAlone=lambda _: True, PriorityReason=lambda *_: "clear")
        env = dict(IsCurrent=lambda: True, CurrentDecision=lambda: True, Offers=self.offers, MoverID=7,
                   bIncomplete=False, XComWorldData=NS(WORLD_StepSize=96), MissionRecorder=None,
                   XCOMHISTORY=NS(GetGameStateForObjectID=lambda _: enemy), XComGameState_Unit=lambda x: x,
                   Geometry=NS(Owns=lambda s: s is self.s), Positions=UCArray([origin, self.end]), INDEX_NONE=-1,
                   Lanes=[lane], AllowsTarget=lambda *_: True, PlansFor=lambda _: NS(ReadyPair=self.ready),
                   LastSoldier=self.last, AidTiming=NS(IsBlue=lambda *_: True), UCArray=UCArray,
                   MissionPlanner=NS(TileDistance=lambda a, b: hypot(a.X-b.X, a.Y-b.Y),
                                     ActionPointsAfterBlueMove=lambda _, p: not p.append("standard")))
        obj = method("EnvironmentTarget", "SurvivingOccupant", "UnitID,AbilityID,Slot", env, "FoundID=0;")
        self.snapshot = NS(Environment=NS(SurvivingOccupant=obj))
        env["SeparationValue"] = method("AidExposure", "SeparationValue", "Soldier,SurvivorID,Start,Finish", env)
        self.view = NS(IsolationRelief=method("AidExposure", "IsolationRelief", "Soldier,Path,SurvivorID", env))
        self.bonus = method("Controller", "RetreatBeforeBlast", "PullView,ExplosionSnapshot,Soldier,Action,Slot,Path", env)

    def evaluate(self):
        """Keep the original slot, ability and mover fixed between counterfactuals."""
        return self.bonus(self.view, self.snapshot, self.s, NS(AbilityObjectRef=NS(ObjectID=9)), 0, self.path)

    def test_lower_risk_can_outweigh_nonlethal_blast(self):
        """D14-shaped marginal choice. Never claim an observed Bind for an unconfirmed approach."""
        self.assertEqual(9, self.evaluate())
        self.origin.BindSource = 8
        self.assertEqual(14, self.evaluate())
        self.end.BindSource = 10
        self.assertEqual(0, self.evaluate())

    def test_no_credit_for_ambiguous_lethal_or_urgent_action(self):
        """Vary the cost, occupant, remaining responders, opportunity to move and risk separately."""
        for obj, key, value in ((self.offer, "Spent", 1), (self.offer, "SurvivorID", 0), (self.offer, "Slot", 1),
                                (self.offer, "Occupants", UCArray([8, 10])), (self.end, "Ordinary", 125),
                                (self.last, "IsAlone", lambda _: False), (self.last, "PriorityReason", lambda *_: "deadline"),
                                (self.ready, "return_value", False)):
            with self.subTest(key=key), patch.object(obj, key, value):
                self.assertEqual(0, self.evaluate())
        self.offers.append(self.offer)
        self.assertEqual(0, self.evaluate())
