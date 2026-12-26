"""#186: run the ready environmental explosion readers on explicit SDK fixtures.

The actual UnrealScript controls the read and validation flow. Current history,
visibility, actor state and native blast extents are test doubles.
"""

from dataclasses import dataclass
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray
from test_routine_contact_budget_v55 import CLASSES, compile_fragment
from test_ui_gating import CHECKS, function_body
from uc_math import load_uc_function


COVER = CLASSES / "APX_ExplosiveCoverKnowledge.uc"
METHODS = (
    "ActiveDestructionFuseTarget",
    "CollectDestructionFuseIDs",
    "AppendReadyExplosionBounds",
    "ReadReadyExplosiveActor",
    "ReadyExplosionPlayerID",
    "CollectReadyExplosionBounds",
    "ReadDecisionExplosionBounds",
    "IsInReadyExplosionBounds",
)
FUSE = "X2Effect_DelayedDestruction"
PERSISTENT = "TELT_PersistantEffect"
EFFECT_STATE = "XComGameState_Effect"
DESTRUCTIBLE_STATE = "XComGameState_Destructible"
ACTOR = "XComDestructibleActor"
RADIAL = "XComDestructibleActor_Action_RadialDamage"


@dataclass(frozen=True)
class Tile:
    """A stock tile value with three independent axes."""

    X: int
    Y: int
    Z: int


def ref(object_id):
    """Create a stock state-object reference with only its identifier."""
    return NS(ObjectID=object_id)


def cast(value, kind):
    """Model cast success only for a fixture installed with that native class."""
    return value if getattr(value, "kind", None) == kind else None


def bind_readers(source, environment):
    """Adapt native iteration and out parameters and execute the production reader bodies."""
    declarations = CHECKS.without_comments(source)
    env = dict(environment, INDEX_NONE=-1, TELT_PersistantEffect=PERSISTENT,
               eReturnType_Reference="reference", eTeam_XCom="xcom",
               BlastExtentsContain=load_uc_function(COVER, "BlastExtentsContain"),
               FutureBlastStillPossible=load_uc_function(COVER, "FutureBlastStillPossible"))
    for key, value in re.findall(r"\bconst\s+(\w+)\s*=\s*(\d+)\s*;", declarations):
        env[key] = int(value)
    for kind in (FUSE, ACTOR, RADIAL):
        env[kind] = lambda value, kind=kind: cast(value, kind)

    for name in METHODS:
        signature = re.search(r"\bfunction\s+(?:\w+\s+)?" + name + r"\s*\(([^)]*)\)", declarations)
        args = ", ".join(part.split()[-1] for part in signature[1].split(","))
        args = args.replace(", Future, Origin", ", Future=None, Origin=None")
        args = args.replace(", Snapshot, RemainingFutureEvents", ", Snapshot=None, RemainingFutureEvents=0")
        if args.endswith(", Snapshot"):
            args += "=None"
        body = function_body(declarations, name)
        body = body.replace("local array<int> FuseIDs, SeenIDs;", "FuseIDs = UCArray(); SeenIDs = UCArray();")
        if name == "ReadReadyExplosiveActor":
            body = body.replace("AppendReadyExplosionBounds(", "RemainingFutureEvents = AppendReadyExplosionBounds(")
            body = re.sub(r"return (none|Destructible);", r"return (\1, RemainingFutureEvents);", body)
        body = body.replace("Destructible = ReadReadyExplosiveActor(",
                            "Destructible, RemainingFutureEvents = ReadReadyExplosiveActor(")
        body = body.replace("class'X2TacticalVisibilityHelpers'.static.", "Visibility.")
        body = re.sub(r"\blocal int ([^;]+);",
                      lambda match: "".join(f"{key.strip()} = 0;" for key in match[1].split(",")), body)
        body = re.sub(
            r"foreach\s+(`?\w+)\.IterateByClassType\(\s*class'(\w+)'\s*,\s*(\w+)\s*(,\s*[^)]*)?\)",
            r"for \3 in \1.iter_rows('\2'\4)", body)
        body = re.sub(r"class'(\w+)'", r"'\1'", body)
        body = body.replace(
            "for (Index = 0; Index < Destructible.DestroyedEvents.Length && RemainingEvents > 0; ++Index)\n    {",
            "for Index in range(Destructible.DestroyedEvents.Length)\n    {\n"
            "        if (!(RemainingEvents > 0)) break;")
        body = body.replace("for (Index = 0; Index + 1 < Bounds.Length; Index += 2)",
                            "for Index in range(0, Bounds.Length - 1, 2)")
        body = re.sub(r"(\w+)\.GetBlastExtents\((\w+)\s*,\s*(\w+)\);",
                      r"\2, \3 = \1.GetBlastExtents();", body)
        # UC copies an array to the caller's out slot; model that write in place.
        body = body.replace("Bounds = Snapshot.SnapshotBounds;", "Bounds[:] = Snapshot.SnapshotBounds;")
        if name == "AppendReadyExplosionBounds":
            body = body.replace("return;", "return RemainingEvents;") + "\nreturn RemainingEvents;"
        body = re.sub(r"AppendReadyExplosionBounds\((\w+)\s*,\s*(\w+)\s*,\s*(\w+)\);",
                      r"\3 = AppendReadyExplosionBounds(\1, \2, \3);", body)
        env[name] = compile_fragment(name, args, body, env)
    api = NS(**{name: env[name] for name in METHODS})
    api.ReadReadyExplosiveActor = lambda *args: env["ReadReadyExplosiveActor"](*args)[0]
    return api


class StockHistory:
    """A single current snapshot with observable native row iteration."""

    def __init__(self):
        """Store current lookups independently of the objects an iterator yields."""
        self.rows = {EFFECT_STATE: [], DESTRUCTIBLE_STATE: []}
        self.visits = {EFFECT_STATE: 0, DESTRUCTIBLE_STATE: 0}
        self.objects = {}
        self.index = 30
        self.frame = object()

    def GetGameStateFromHistory(self, index):
        """Return the identity of this history frame even when its index is later reused."""
        return self.frame if index == self.index else None

    def iter_rows(self, kind, return_type="reference", unlimited=False, index=-1):
        """Enforce current-epoch reference reads and count rows made available."""
        if return_type != "reference" or unlimited or index not in (-1, self.index):
            raise AssertionError("Expected bounded reads of current tactical state")
        for row in self.rows[kind]:
            self.visits[kind] += 1
            yield row

    def GetCurrentHistoryIndex(self):
        """Read the current fixture epoch."""
        return self.index

    def GetGameStateForObjectID(self, object_id, return_type="reference", index=-1):
        """Resolve an object from the current fixture read only."""
        if return_type != "reference" or index not in (-1, self.index):
            raise AssertionError("Expected current tactical state reference")
        return self.objects.get(object_id)


class StockObserver:
    """A unit state with native identity and current player/team inputs."""

    def __init__(self):
        """Make a local, visible-play XCOM unit at the fixture's known ID."""
        self.ObjectID = 11
        self.bRemoved = self.bRemovedFromPlay = False
        self.player_id = 1
        self.team = "xcom"

    def GetAssociatedPlayerID(self):
        """Read the unit's associated player."""
        return self.player_id

    def GetTeam(self):
        """Return the current team from the fixture."""
        return self.team


class ReadyExplosionTests(unittest.TestCase):
    """Exercise the read-only environmental inputs to the melee destination veto."""

    def setUp(self):
        """Install local observer, current visibility and independent native actors."""
        self.history = StockHistory()
        self.observer = StockObserver()
        self.history.objects[11] = self.observer
        self.visibility = NS(CanSquadSeeTarget=Mock(return_value=False),
                             CanSquadSeeLocation=Mock(return_value=True))
        self.rules = NS(GetLocalClientPlayerObjectID=Mock(return_value=1))
        self.world = NS(IsTileOutOfRange=Mock(return_value=False))
        self.source = COVER.read_text(encoding="utf-8-sig")
        self.uc = bind_readers(self.source, dict(XCOMHISTORY=self.history,
            TACTICALRULES=self.rules, XWORLD=self.world, Visibility=self.visibility))
        self.low = Tile(4, 7, 1)
        self.high = Tile(8, 9, 3)

    def fuse(self, target=40):
        """Create the stock persistent effect linkage with a one-turn expiry."""
        return NS(kind=EFFECT_STATE, bRemoved=False, iTurnsRemaining=1,
                  GetX2Effect=Mock(return_value=NS(kind=FUSE)),
                  ApplyEffectParameters=NS(SourceStateObjectRef=ref(target),
                      TargetStateObjectRef=ref(target),
                      EffectRef=NS(LookupType=PERSISTENT, SourceTemplateName=FUSE)))

    def radial(self, low=None, high=None, unit_damage=5, enabled=True):
        """Return documented radial metadata and an independently given native extent."""
        return NS(kind=RADIAL, UnitDamage=unit_damage, bEnabled=enabled,
                  GetBlastExtents=Mock(return_value=(self.low if low is None else low, self.high if high is None else high)))

    def destructible(self, object_id=40, *actions, ready=False):
        """Install a current actor/state pair with explicit readiness and event data."""
        actor = NS(kind=ACTOR, ObjectID=object_id, Health=3, destroyed_states=set(),
                   bDeleteMe=False, bDamaged=True, Toughness=NS(bInvincible=False), AnnihilatedEvents=UCArray(),
                   IsReadyToExplode=Mock(return_value=ready),
                   HasRadialDamage=Mock(return_value=any(cast(item, RADIAL) for item in actions)),
                   DestroyedEvents=UCArray(NS(Action=action) for action in actions))
        actor.IsInState = Mock(side_effect=actor.destroyed_states.__contains__)
        current = NS(kind=DESTRUCTIBLE_STATE, ObjectID=object_id, bRemoved=False,
                     Health=3, TileLocation=Tile(6, 8, 1), GetVisualizer=Mock(return_value=actor))
        self.history.rows[DESTRUCTIBLE_STATE].append(current)
        self.history.objects[object_id] = current
        return current, actor

    def test_active_fuse_requires_stock_template_and_exact_positive_object_identity(self):
        """Reject generic effects, expired rows, and different source/target objects."""
        read = self.uc.ActiveDestructionFuseTarget
        self.assertEqual(40, read(self.fuse()))
        self.assertEqual(0, read(None))
        pending = self.fuse()
        pending.iTurnsRemaining = 3
        self.assertEqual(40, read(pending))
        for owner, field, value in (
                ("state", "bRemoved", True), ("state", "iTurnsRemaining", 0),
                ("state", "iTurnsRemaining", -1),
                ("params", "SourceStateObjectRef", ref(41)),
                ("params", "TargetStateObjectRef", ref(0)),
                ("template", "LookupType", "ability"),
                ("template", "SourceTemplateName", "other")):
            with self.subTest(field=field, value=value):
                effect = self.fuse()
                params = effect.ApplyEffectParameters
                setattr({"state": effect, "params": params, "template": params.EffectRef}[owner],
                        field, value)
                self.assertEqual(0, read(effect))
        self.assertEqual(0, read(self.fuse(0)))
        effect = self.fuse()
        effect.GetX2Effect.return_value = NS(kind="other")
        self.assertEqual(0, read(effect))

    def test_fuse_collection_resets_deduplicates_and_bounds_invalid_entries(self):
        """Consume rejected effect rows within the same budget as accepted ones."""
        expired = self.fuse(99)
        expired.iTurnsRemaining = 0
        beyond_budget = self.fuse(42)
        self.history.rows[EFFECT_STATE] = (
            [self.fuse(), self.fuse()] + [expired] * 253 + [self.fuse(41), beyond_budget])
        output = UCArray([888])
        self.uc.CollectDestructionFuseIDs(self.history, output)
        self.assertEqual([40, 41], output)
        beyond_budget.GetX2Effect.assert_not_called()
        self.assertLessEqual(self.history.visits[EFFECT_STATE], 257)
        self.uc.CollectDestructionFuseIDs(None, output)
        self.assertEqual([], output)

    def test_actor_requires_live_matching_observed_destructible(self):
        """The native tile-visibility fallback can observe a nontargetable prop."""
        state, actor = self.destructible()
        read = self.uc.ReadReadyExplosiveActor
        self.assertIs(actor, read(state, 1, True))
        self.visibility.CanSquadSeeLocation.assert_called_with(1, state.TileLocation)
        self.visibility.CanSquadSeeTarget.return_value = True
        self.visibility.CanSquadSeeLocation.return_value = False
        self.assertIs(actor, read(state, 1, True))
        self.visibility.CanSquadSeeTarget.return_value = False
        self.assertIsNone(read(state, 1, True))
        actor.IsReadyToExplode.return_value = True
        self.assertIsNone(read(state, 1, False))
        actor.IsReadyToExplode.assert_not_called()
        self.visibility.CanSquadSeeLocation.return_value = True
        self.world.IsTileOutOfRange.return_value = True
        self.visibility.CanSquadSeeLocation.reset_mock()
        self.assertIsNone(read(state, 1, True))
        self.visibility.CanSquadSeeLocation.assert_not_called()
        self.world.IsTileOutOfRange.return_value = False
        self.assertIsNone(read(None, 1, True))
        for field, value in (("bRemoved", True), ("Health", 0), ("ObjectID", 0)):
            with self.subTest(field=field):
                previous = getattr(state, field)
                setattr(state, field, value)
                self.assertIsNone(read(state, 1, True))
                setattr(state, field, previous)
        actor.bDeleteMe = True
        self.assertIsNone(read(state, 1, True))
        actor.bDeleteMe = False
        actor.ObjectID = 41
        self.assertIsNone(read(state, 1, True))

    def test_actor_requires_a_known_fuse_or_native_ready_flag(self):
        """Recognize native ready fallback without consulting it on confirmed fuses."""
        state, actor = self.destructible()
        read = self.uc.ReadReadyExplosiveActor
        actor.bDamaged = False
        self.assertIsNone(read(state, 1, False))
        actor.bDamaged = True
        actor.IsReadyToExplode.return_value = True
        self.assertIs(actor, read(state, 1, False))
        actor.IsReadyToExplode.reset_mock()
        actor.Toughness = None
        self.assertIsNone(read(state, 1, False))
        actor.IsReadyToExplode.assert_not_called()
        self.assertIs(actor, read(state, 1, True))
        actor.IsReadyToExplode.assert_not_called()
        for name in ("_Destroyed", "Dead", "_DestructionStarted"):
            with self.subTest(name=name):
                actor.destroyed_states.add(name)
                self.assertIsNone(read(state, 1, True))
                actor.destroyed_states.remove(name)

    def test_pristine_actor_with_alternate_annihilation_events_is_unconfirmed(self):
        """The stock destroyed extent belongs to a different event branch in this case."""
        state, actor = self.destructible(40, self.radial())
        read = self.uc.ReadReadyExplosiveActor
        actor.AnnihilatedEvents = UCArray([NS(Action=NS())])
        actor.bDamaged = False
        self.assertIsNone(read(state, 1, True))
        actor.bDamaged = True
        self.assertIs(actor, read(state, 1, True))
        actor.DestroyedEvents = UCArray([NS(Action=None)] * 65)
        self.assertIsNone(read(state, 1, True))

    def test_radial_reader_uses_only_enabled_positive_unit_damage_and_valid_xyz(self):
        """Charge every event, including nonradial and geometrically invalid ones."""
        disabled = self.radial(enabled=False)
        no_unit_damage = self.radial(unit_damage=0)
        inverted = self.radial(self.high, self.low)
        valid = self.radial()
        surplus = self.radial()
        _, actor = self.destructible(40, None, disabled, no_unit_damage, inverted, valid, surplus)
        bounds = UCArray()
        remaining = self.uc.AppendReadyExplosionBounds(actor, bounds, 5)
        self.assertEqual(0, remaining)
        self.assertEqual([self.low, self.high], bounds)
        for event in (disabled, no_unit_damage, surplus):
            event.GetBlastExtents.assert_not_called()
        inverted.GetBlastExtents.assert_called_once_with()
        valid.GetBlastExtents.assert_called_once_with()
        self.assertEqual(5, self.uc.AppendReadyExplosionBounds(None, bounds, 5))
        self.assertEqual([self.low, self.high], bounds)

    def test_box_membership_is_inclusive_on_each_axis_with_no_cross_box_pairs(self):
        """Evaluate native bounds as pairs, including max corner and floor separation."""
        second = Tile(20, 21, 4)
        bounds = UCArray([self.low, self.high, second, second])
        for tile in (self.low, self.high, Tile(6, 8, 2), second):
            self.assertTrue(self.uc.IsInReadyExplosionBounds(tile, bounds), tile)
        for tile in (Tile(3, 8, 2), Tile(6, 6, 2), Tile(6, 8, 4), Tile(12, 13, 3)):
            self.assertFalse(self.uc.IsInReadyExplosionBounds(tile, bounds), tile)
        self.assertFalse(self.uc.IsInReadyExplosionBounds(self.low, UCArray()))
        self.assertFalse(self.uc.IsInReadyExplosionBounds(self.low, UCArray([self.low])))

    def test_snapshot_requires_current_local_observer_and_resets_caller_output(self):
        """An old observer, foreign player, or missing observer cannot reuse the snapshot."""
        self.destructible(40, self.radial(), ready=True)
        output = UCArray([Tile(-1, -1, -1)])
        self.uc.CollectReadyExplosionBounds(self.observer, output)
        self.assertEqual([self.low, self.high], output)
        self.uc.CollectReadyExplosionBounds(None, output)
        self.assertEqual([], output)
        self.observer.player_id = 2
        self.uc.CollectReadyExplosionBounds(self.observer, output)
        self.assertEqual([], output)
        self.observer.player_id = 1
        self.history.objects[11] = StockObserver()
        self.uc.CollectReadyExplosionBounds(self.observer, output)
        self.assertEqual([], output)

    def test_snapshot_drops_bounds_if_the_epoch_advances_while_reading(self):
        """A coherent partial read cannot survive an intervening native epoch change."""
        event = self.radial()
        self.destructible(40, event, ready=True)

        def advancing_extent():
            """Simulate history changing during a native geometry read."""
            self.history.index += 1
            return self.low, self.high

        event.GetBlastExtents.side_effect = advancing_extent
        output = UCArray()
        self.uc.CollectReadyExplosionBounds(self.observer, output)
        event.GetBlastExtents.assert_called_once_with()
        self.assertEqual([], output)

    def test_snapshot_reads_verified_fuse_and_bounds_current_native_work(self):
        """Use fuses from current history, with shared event and destructible budgets."""
        first = self.radial()
        next_actor = self.radial()
        unscanned = self.radial()
        self.history.rows[EFFECT_STATE].append(self.fuse())
        self.destructible(40, first, *([None] * 63))
        self.destructible(41, next_actor, ready=True)
        output = UCArray()
        self.uc.CollectReadyExplosionBounds(self.observer, output)
        self.assertEqual([self.low, self.high], output)
        next_actor.GetBlastExtents.assert_not_called()

        self.history.rows[DESTRUCTIBLE_STATE].clear()
        for object_id in range(100, 356):
            self.destructible(object_id)
        self.destructible(356, unscanned, ready=True)
        self.uc.CollectReadyExplosionBounds(self.observer, output)
        self.assertEqual([], output)
        unscanned.GetBlastExtents.assert_not_called()

    def test_reader_uses_observational_native_apis(self):
        """Do not enumerate blast volume or mutate history to predict the explosion."""
        bodies = "\n".join(function_body(self.source, name) for name in METHODS)
        self.assertIn("GetBlastExtents(", bodies)
        self.assertNotRegex(bodies, r"\b(?:GetRadialDamageTiles|GetUnitsInBlastRadius|"
                            r"CreateNewGameState|ModifyStateObject|SubmitGameState)\s*\(")


if __name__ == "__main__":
    unittest.main()
