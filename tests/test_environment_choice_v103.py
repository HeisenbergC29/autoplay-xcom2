"""#390. Compare the original four native slots with three confirmed nearby hostiles."""
from decision_flow import decision_flow
from copy import copy
from dataclasses import dataclass
import math
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
from unittest.mock import Mock
import unittest

import test_environment_target_v102 as forecast
from test_live_unit_stats import CLASSES, UCArray, translate_body
from test_ui_gating import function_body


@dataclass
class Vector:
    """Synthetic map in tile units for the native position boundary."""
    X: float
    Y: float
    Z: float

    def __add__(self, other):
        """Add two positions."""
        return Vector(self.X + other.X, self.Y + other.Y, self.Z + other.Z)

    def __sub__(self, other):
        """Return the displacement."""
        return Vector(self.X - other.X, self.Y - other.Y, self.Z - other.Z)

    def __mul__(self, scale):
        """Scale a displacement."""
        return Vector(self.X * scale, self.Y * scale, self.Z * scale)

    def norm2(self):
        """Return the squared displacement."""
        return self.X**2 + self.Y**2 + self.Z**2


def bind(env):
    """Run the production methods. Adapt UC out parameters, iterators and zero initialization."""
    source = forecast.SOURCE.read_text(encoding="utf-8-sig")
    area = (CLASSES / "APX_AreaAttackPlanner.uc").read_text(encoding="utf-8-sig")
    methods = [
        (source, "BeginDecision", "HistoryIndex"),
        (source, "IsCurrent", ""),
        (source, "HasOtherEffect", "Events,Allowed=None"),
        (source, "ClearScenery", "Info"),
        (source, "ProtectedReason", "Soldier,Info"),
        (source, "ExistingCountdown", "Info"),
        (source, "ReadCost", "Soldier,Info"),
        (source, "PriceOccupants", "Soldier,VisibleEnemies,Info"),
        (source, "Assess", "Soldier,Action,Slot,ExpectedID,VisibleEnemies,Info"),
        (source, "Evaluate", "Soldier,Action,Slot,VisibleEnemies"),
        (source, "SameOffer", "Before,After"),
        (source, "Refresh", "Soldier,Before,Order"),
        (source, "Approve", "Soldier,Order,Slot"),
        (source, "ChoiceReason", ""),
        (area, "IsProtectedUnit", "SourceUnit,OtherUnit"),
        (area, "FootprintNearImpact", "VisibleObject,Impact,SafeRadius,KnownState=None"),
        (forecast.alt.CONTROLLER, "CheckEnvironmentOrder", "Options,Soldier,Order,Slot,HistoryIndex"),
        (forecast.alt.RECORDER, "NoteEnvironmentChoice", "HistoryIndex,Reason")]
    for code, name, args in methods:
        body = function_body(code, name)
        body = re.sub(r"class'(\w+)'\.static\.", r"\1.", body)
        body = body.replace("class'APX_CombatPlanner'.default.", "CombatDefaults.")
        body = body.replace("new(self) class'APX_AreaAttackPlanner'", "Area")
        body = body.replace("class'X2AbilityCost_ActionPoints'", '"ap"').replace("class'X2AbilityCost_Ammo'", '"ammo"')
        body = body.replace('local int X, Y, Z, Checked;', 'Checked = 0;')
        body = body.replace('local TTile Tile;', 'Tile = NewTile();')
        body = body.replace('local int Checked;', 'Checked = 0;').replace("local int Matches;", "Matches = 0;")
        body = body.replace('local int Damaged;', 'Damaged = 0; Result = 0.0;')
        body = body.replace('local EnvironmentForecast Info;', 'Info = NS();')
        body = body.replace('local EnvironmentForecast After;', 'After = NS();')
        body = body.replace('local GameRulesCache_Unit Cache;', 'Cache = NewCache();')
        body = body.replace('local bool bUnitFallback, bNear;', 'bUnitFallback = false; GeometryBounds = NS();')
        body = body.replace("Order = Fresh;", "Assign(Order, Fresh);")
        body = body.replace("Info.Radial.GetUnitsInBlastRadius(Units);", "Units = Info.Radial.GetUnitsInBlastRadius();")
        body = body.replace("foreach Info.Ability.GetMyTemplate().AbilityCosts(Cost)",
                            "Costs = Info.Ability.GetMyTemplate().AbilityCosts; foreach Costs(Cost)")
        body = re.sub(r"foreach DecisionHistory.IterateByClassType\(class'XComGameState_(\w+)', (\w+)\)",
                      r"foreach Collections.\1(\2)", body)
        body = body.replace("for (Index = 0; Index < Events.Length; ++Index)", "for Index in range(Events.Length)")
        body = re.sub(r"for \((\w) = Info.MinTile.\1; \1 <= Info.MaxTile.\1; \+\+\1\)",
                      r"for \1 in range(Info.MinTile.\1, Info.MaxTile.\1 + 1)", body)
        body = re.sub(r'(\w+) \? ("[^"]+") : ("[^"]+")', r'(\2 if \1 else \3)', body)
        body = body.replace('"|history=" $ HistoryIndex $ "|reason=" $ Reason', '"|history=" + str(HistoryIndex) + "|reason=" + Reason')
        translated = translate_body(body)
        header = (f"def {name}({args}):\n    global DecisionIndex, DecisionHistory, DecisionFrame, Protection, "
                  "CheckedOffers, LastReason, RejectedEnvironmentFrame, UntilDecision, PendingEnvironmentChoice\n")
        exec(compile(header + translated, name, "exec"), env)
    return NS(**{name: env[name] for _, name, _ in methods})


def prepare(case):
    """Provide fresh player, state, visibility, cost and native map queries to the shared forecast."""
    c, f = case.c, case.f
    env = c.env
    c.radial.TileEffect = None
    c.prop.AffectedChildren = UCArray()
    c.prop.HasRadialDamage = lambda: True
    c.prop.IsReadyToExplode = lambda: False
    c.case.view.Helpers = c.gate
    f.attacker.IsConcealed = lambda: False
    f.attacker.ActionPoints = UCArray(["standard", "standard"])
    f.attacker.TileLocation = forecast.tile(18, 19, 1)
    for unit in (f.attacker, *case.units):
        unit.HasLoot = lambda: False
        unit.IsImmuneToDamage = lambda _: False
        unit.GetVisibilityLocation = lambda out, u=unit: out.append(u.TileLocation)
        if unit is not f.attacker:
            unit.TileLocation = forecast.tile(3 + unit.ObjectID % 3, 5, 1)
    case.ammo = NS(Class="ammo", UseLoadedAmmo=False, CanAfford=lambda *_: "AA_Success",
                   CalcAmmoCost=Mock(return_value=1))
    f.ability.GetSourceWeapon = lambda: NS(HasInfiniteAmmo=lambda: False)
    f.tpl.AbilityCosts = UCArray([NS(Class="ap"), case.ammo])
    case.collections = NS(Effect=UCArray(), Unit=UCArray([f.attacker, *case.units]), ObjectiveInfo=UCArray(),
                          InteractiveObject=UCArray(), LootDrop=UCArray())
    case.actors = UCArray([c.prop])
    world = env['XWORLD']
    world.GetPositionFromTileCoordinates = lambda t: Vector(t.X, t.Y, t.Z)
    world.GetActorsOnTile = lambda t, _: case.actors if t == c.prop_tile else []
    c.prop_tile = c.obj.TileLocation

    def reset(info):
        """Supply the additional fields of the empty forecast struct."""
        forecast.reset(info)
        info.Occupants = UCArray()
        info.AmmoSpent = 0

    def assign(order, fresh):
        """Apply UC struct-copy behavior to the outgoing order."""
        vars(order).update(vars(fresh))

    combat = NS(**{k: f.env[k] for k in ("IsVisibleHostile", "IsReclaimableControlledSquadmate",
                                         "PreviewDamageAfterArmor", "ScoreDamage")})
    c.case.visible.GetAllVisibleEnemiesForPlayer = lambda _, out: out.extend(f.visible)
    env.update(NS=NS, UCArray=UCArray, Offers=UCArray(), CheckedOffers=0, LastReason="", Collections=case.collections,
               APX_CombatPlanner=combat, CombatDefaults=f.defaults, APX_EnemyKnowledge=f.env["EnemyKnowledge"],
               APX_ActionEconomy=NS(ProjectAfterAction=Mock(return_value=True)), Assign=assign, Reset=reset,
               X2AbilityCost_Ammo=lambda a: a if a.Class == "ammo" else None,
               XComDestructibleActor_Action_RemoteEvent=lambda a: a if hasattr(a, "RemoteEvent") else None,
               X2GameRulesetVisibilityInterface=lambda o: o, NewTile=forecast.tile, INDEX_NONE=-1,
               SecondWaveEnabled=lambda _: False, eStat_HP="eStat_HP", eStat_ShieldHP="eStat_ShieldHP",
               TILESTOUNITS=lambda x: x, VSize=lambda v: math.sqrt(v.norm2()), VSizeSq=Vector.norm2,
               Square=lambda v: v*v, FMax=max, DecisionInterval=0.1, RejectedEnvironmentFrame=0,
               UntilDecision=0, MissionRecorder=None, CanUseAction=Mock(return_value=True))
    env.update(APX_Controller=lambda obj: obj, Outer=NS(CanUseAction=c.case.driver.CanUseAction),
               APX_ExplosiveCoverKnowledge=NS(ActiveDestructionFuseTarget=lambda effect: effect.target_id))
    api = bind(env)
    env['Area'] = NS(SafetyBufferTiles=1, IsProtectedUnit=api.IsProtectedUnit, FootprintNearImpact=api.FootprintNearImpact)
    api.BeginDecision(42)
    f.env["ExplosionSnapshot"] = NS(Environment=api)
    return api



class ChoiceTests(unittest.TestCase):
    """Use the real single-target attack loop with a synthetic WOTC radial query."""

    def setUp(self):
        """Keep the original slot, identity, score and ordinary alternatives from #388."""
        self.c = forecast.EnvironmentalTargetTests()
        self.c.setUp()
        self.f = self.c.f
        self.units = UCArray(self.f.objects[i] for i in (10, 11, 12))
        self.c.radial.GetUnitsInBlastRadius = Mock(return_value=self.units)
        self.api = prepare(self)

    def test_three_hostiles_on_native_list(self):
        """The profitable object in slot zero must beat the direct shot in slot one."""
        ok, action, index, value = self.f.choose()
        self.assertTrue(ok)
        self.assertEqual([90, 11, 10, 12], [slot.PrimaryTarget.ObjectID for slot in action.AvailableTargets])
        self.assertEqual((0, 90), (index, action.AvailableTargets[index].PrimaryTarget.ObjectID))
        self.assertGreater(value, 65)
        self.c.radial.GetUnitsInBlastRadius.assert_called_once()

    def select(self):
        """Freeze the order as a value, independently of the mutable native cache."""
        ok, action, index, value = self.f.choose()
        self.assertTrue(ok)
        order = copy(action)
        order.AvailableTargets = UCArray(action.AvailableTargets)
        return order, index, value

    def submit_gate(self, order, index):
        """Use the final controller gate without executing a native order."""
        return self.api.CheckEnvironmentOrder(self.api, self.f.attacker, order, index, 42)

    def verify_direct(self, reason):
        """The original direct shot stays available when the object fails a check."""
        order, index, score = self.select()
        self.assertEqual((11, 65), (order.AvailableTargets[index].PrimaryTarget.ObjectID, score))
        self.assertTrue(self.submit_gate(order, index))
        self.assertEqual(reason, self.api.ChoiceReason())

    def nearby(self, identity):
        """Synthetic occupied footprint for an independent protection scan."""
        obj = NS(ObjectID=identity, bRemoved=False, bRemovedFromPlay=False, bBroken=False, IsEnabled=True,
                 TileLocation=forecast.tile(4, 5, 1), HasLoot=lambda: False, GetRequiresObjectiveGlint=lambda: True)
        obj.GetVisibilityLocation = lambda out: out.append(obj.TileLocation)
        return obj

    def test_choice_is_independent_of_recording_and_original_index(self):
        """Move the native object once before planning. The approved order retains its actual index."""
        for recording, seq in ((False, 1), (True, 1), (True, 100)):
            with self.subTest(recording=recording, seq=seq):
                self.setUp()
                self.f.targets[0], self.f.targets[2] = self.f.targets[2], self.f.targets[0]
                self.c.env.update(Sequence=seq, MissionRecorder=self.api if recording else None)
                if recording:
                    self.c.scan()
                order, index, score = self.select()
                self.assertEqual((2, 90, 109), (index, order.AvailableTargets[index].PrimaryTarget.ObjectID, score))
                self.assertTrue(self.submit_gate(order, index))
                self.assertEqual("selected", self.api.ChoiceReason())
                self.assertEqual(2, self.c.radial.GetUnitsInBlastRadius.call_count)
                self.c.env["FlushEnvironmentTargets"]()
                if recording and seq < 100:
                    self.assertEqual("environment_choice|history=42|reason=selected", self.c.rows[0][1])
                    self.assertIn("|target_index=2|object_id=90|", self.c.rows[1][1])
                else:
                    self.assertEqual([], self.c.rows)

    def test_low_value_preserves_better_direct_attack(self):
        """A low hit chance, a single victim or duplicate references cannot earn the group score."""
        self.f.preview[90] = (1, 1, 0, 40, 0)
        self.verify_direct("other_action")
        self.setUp()
        self.c.radial.GetUnitsInBlastRadius.return_value = UCArray([self.units[0]] * 3)
        self.verify_direct("other_action")
        self.setUp()
        self.c.radial.GetUnitsInBlastRadius.return_value = UCArray()
        self.verify_direct("unverified_occupants")
        self.setUp()
        self.f.preview[11] = (12, 12, 0, 100, 0)
        order, index, score = self.select()
        self.assertEqual(11, order.AvailableTargets[index].PrimaryTarget.ObjectID)
        self.assertGreater(score, 109)
        self.assertTrue(self.submit_gate(order, index))

    def test_cost_damage_protection_and_elimination(self):
        """One projected payment, per-unit armor and shields, threat-scaled kill value and immunity."""
        def price():
            """Run just the offer gate with the same current action."""
            return self.api.Evaluate(self.f.attacker, self.c.action, 0, self.f.visible)

        self.assertEqual(109, price())
        self.ammo.CalcAmmoCost.return_value = 3
        self.assertEqual(93, price())
        self.ammo.CalcAmmoCost.return_value = 1
        self.c.env["APX_ActionEconomy"].ProjectAfterAction.side_effect = (
            lambda _, soldier, out: out.extend(soldier.ActionPoints) or True)
        self.assertEqual(125, price())
        self.c.env["APX_ActionEconomy"].ProjectAfterAction.side_effect = None
        self.units[0].GetArmorMitigationForUnitFlag = lambda: 3
        self.assertEqual(93, price())
        self.units[0].IsImmuneToDamage = lambda _: True
        self.assertEqual(73, price())
        self.units[1].stats["eStat_HP"] = 4
        kill = price()
        self.assertGreater(kill, 130)
        self.units[1].stats["eStat_ShieldHP"] = 1
        self.assertAlmostEqual(65, kill - price())
        self.units[1].stats["eStat_ShieldHP"] = 0
        self.c.env["APX_EnemyKnowledge"].TargetThreat = lambda _: 1.5
        self.assertGreater(price(), kill)

    def test_unknown_cost_or_time_and_staging_do_not_create_an_offer(self):
        """No assumed future occupancy, bonus for an old countdown, or advance through concealment."""
        self.f.tpl.AbilityCosts.append(NS(Class="charge"))
        self.verify_direct("unsupported_cost")
        self.setUp()
        self.c.env["APX_ActionEconomy"].ProjectAfterAction.return_value = False
        self.verify_direct("unsupported_cost")
        self.setUp()
        self.c.hp(8, 8)
        self.c.prop.DamagedEvents.append(forecast.event(self.c.delay))
        self.verify_direct("damage_timer")
        self.c.damage(7, 9)
        self.verify_direct("partial_destruction")
        self.c.damage(1, 3)
        self.verify_direct("partial_damage")
        self.c.prop.bDamaged, self.c.state = True, "_Damaged"
        self.verify_direct("already_damaged")
        self.c.radial.GetUnitsInBlastRadius.assert_not_called()
        self.setUp()
        self.f.attacker.IsConcealed = lambda: True
        self.verify_direct("unready")

    def test_ally_and_civilian_even_outside_filtered_query(self):
        """The independent area check sees allies and civilians missing from the radial list."""
        for civilian in (False, True):
            with self.subTest(civilian=civilian):
                self.setUp()
                ally = self.f.victim
                ally.IsCivilian = lambda: civilian
                ally.TileLocation = forecast.tile(3, 5, 3)
                ally.GetVisibilityLocation = lambda out: out.append(ally.TileLocation)
                ally.HasLoot = lambda: False
                self.collections.Unit.append(ally)
                if civilian:
                    original = self.f.attacker.IsEnemyUnit
                    self.f.attacker.IsEnemyUnit = lambda u: u is ally or original(u)
                self.verify_direct("protected_or_loot")
                self.c.radial.GetUnitsInBlastRadius.assert_not_called()
        self.setUp()
        self.c.radial.GetUnitsInBlastRadius.return_value = UCArray([*self.units, self.f.attacker])
        self.verify_direct("unsafe_occupant")

    def test_objective_interactive_and_loot_veto(self):
        """Protect mission footprints, carriers, unopened containers, and drops on the ground."""
        obj = self.nearby(150)
        self.f.objects[150] = obj
        self.collections.ObjectiveInfo.append(NS(bRemoved=False, OwningObjectId=150))
        self.verify_direct("objective")
        self.collections.ObjectiveInfo.clear()
        self.collections.InteractiveObject.append(obj)
        self.verify_direct("interactive")
        obj.GetRequiresObjectiveGlint = lambda: False
        obj.HasLoot = lambda: True
        self.verify_direct("interactive")
        self.collections.InteractiveObject.clear()
        self.collections.LootDrop.append(obj)
        self.verify_direct("loot")
        obj.TileLocation = forecast.tile(32, 30, 0)
        self.units[0].HasLoot = lambda: True
        self.verify_direct("protected_or_loot")
        self.units[0].HasLoot = lambda: False
        self.assertEqual(0, self.select()[1])

    def test_uncertain_chain_and_tile_effect(self):
        """Do not treat the selected prop itself as an extra event. Reject a second risk."""
        self.c.prop.AffectedChildren.append(NS())
        self.verify_direct("uncertain_chain")
        self.c.prop.AffectedChildren.clear()
        self.c.radial.TileEffect = object()
        self.verify_direct("uncertain_chain")
        self.c.radial.TileEffect = None
        self.c.prop.DestroyedEvents.append(forecast.event(NS(RemoteEvent="linked", bEnabled=True)))
        self.verify_direct("uncertain_chain")
        self.c.prop.DestroyedEvents.pop()
        other = copy(self.c.prop)
        other.ObjectID = 91
        self.actors.append(other)
        self.verify_direct("uncertain_chain")
        other.HasRadialDamage = lambda: False
        other.DestroyedEvents = UCArray()
        other.DamagedEvents = UCArray([forecast.event(self.c.delay)])
        self.verify_direct("uncertain_chain")
        other.DamagedEvents.clear()
        self.assertEqual(0, self.select()[1])

    def test_ordinary_objective_keeps_the_existing_score(self):
        """Ordinary environmental ranking cannot take over a mission objective."""
        self.c.gate.IsObjectiveTarget.return_value = True
        order, index, score = self.select()
        self.assertEqual((0, 193), (index, score))
        self.assertTrue(self.submit_gate(order, index))
        self.assertEqual([], self.c.env["Offers"])
        self.assertEqual("", self.api.ChoiceReason())
        self.c.radial.GetUnitsInBlastRadius.assert_not_called()

    def test_recheck_fails_closed_before_submission(self):
        """A stale offer cannot be refreshed by substituting another target or by using the old state."""
        for key, reason in (("slot", "changed_slot"), ("list", "changed_offer"), ("state", "changed_offer"),
                            ("owner", "wrong_ability_owner"), ("nearby", "loot"), ("chain", "uncertain_chain"),
                            ("occupants", "changed_offer"), ("spent", "changed_offer"),
                            ("gone", "changed_action"), ("duplicate", "changed_action"),
                            ("cache", "stale_cache"), ("frame", "stale_cache"), ("history", "stale_cache"),
                            ("order", "changed_order"), ("gate", "submission_gate")):
            with self.subTest(change=key):
                self.setUp()
                self.c.env['MissionRecorder'] = self.api
                order, slot, score = self.select()
                self.assertEqual(0, slot)
                if key == "slot":
                    self.f.targets.reverse()
                elif key == "list":
                    self.f.targets.pop()
                elif key == "state":
                    self.c.hp(2, 2)
                elif key == "owner":
                    self.f.ability.OwnerStateObject = forecast.alt.attacks.ref(7)
                elif key == "nearby":
                    self.collections.LootDrop.append(NS(bRemoved=False, HasLoot=lambda: True,
                                                        TileLocation=forecast.tile()))
                elif key == "chain":
                    self.c.prop.AffectedChildren.append(NS())
                elif key == "occupants":
                    self.units.pop()
                elif key == "spent":
                    self.ammo.CalcAmmoCost.return_value = 2
                elif key == "gone":
                    self.c.cache.AvailableActions.clear()
                elif key == "duplicate":
                    self.c.cache.AvailableActions.append(self.c.action)
                elif key == "cache":
                    self.c.cache.LastUpdateHistoryIndex = 41
                elif key == "frame":
                    self.f.history.GetGameStateFromHistory.return_value = object()
                elif key == "history":
                    self.f.index += 1
                elif key == "order":
                    order.AvailableTargets.reverse()
                elif key == "gate":
                    self.c.env["CanUseAction"].return_value = False
                original = order.AvailableTargets[0].PrimaryTarget.ObjectID
                self.assertFalse(self.submit_gate(order, slot))
                self.assertEqual(original, order.AvailableTargets[0].PrimaryTarget.ObjectID)
                self.assertEqual((43, 0.25), (self.c.env["RejectedEnvironmentFrame"], self.c.env["UntilDecision"]))
                self.c.env["FlushEnvironmentTargets"]()
                self.assertEqual([(1, "environment_choice|history=42|reason=" + reason)], self.c.rows)

    def test_existing_timer_or_spent_slot_cannot_displace_direct_order(self):
        """Check both sources of countdown evidence and the real per-target use gate."""
        self.collections.Effect.append(NS(target_id=90))
        self.verify_direct("pending_or_unknown_timer")
        self.collections.Effect.clear()
        self.c.prop.IsReadyToExplode = lambda: True
        self.verify_direct("pending_or_unknown_timer")
        self.c.prop.IsReadyToExplode = lambda: False
        self.c.case.uses.append(NS(UnitID=1, AbilityID=120, TargetID=90, Count=1))
        self.verify_direct("submission_gate")
        self.c.radial.GetUnitsInBlastRadius.assert_not_called()

    def test_qualified_alternative_is_reported_in_both_directions(self):
        """Execute the actual ranking, recorder preparation and chosen-entry parser."""
        for chance, winner, other, kind, value, alternate in (
                (100, 90, 11, "unit", 109, 65), (40, 11, 90, "object", 65, 44.2)):
            with self.subTest(chance=chance):
                self.setUp()
                self.f.preview[90] = (1, 1, 0, chance, 0)
                self.c.case.choose()
                row = self.c.case.event()
                self.assertEqual(("ranked", winner, other, kind, value), (
                    row["alt_status"], row["target"], row["alt_target"], row["alt_kind"], row["target_score"]))
                self.assertAlmostEqual(alternate, row["alt_score"])
                if kind == "object":
                    self.assertEqual("EnvironmentObject", row["alt_type"])

    def test_budget_and_stale_query_keep_direct_offer(self):
        """A missing safety result, mutated frame or empty native preview must not increase utility."""
        self.c.env["CheckedOffers"] = 16
        self.verify_direct("offer_limit")
        self.c.env["CheckedOffers"] = 0
        self.collections.Unit.extend([self.units[0]] * 256)
        self.verify_direct("safety_limit")
        self.setUp()
        self.c.radial.GetBlastExtents.return_value = forecast.tile(1, 1, 1), forecast.tile(2, 2, 1)
        self.verify_direct("uncertain_chain")
        self.c.radial.GetBlastExtents.return_value = forecast.tile(), forecast.tile(60, 60, 4)
        self.verify_direct("uncertain_chain")
        self.setUp()
        self.c.radial.GetUnitsInBlastRadius.return_value = UCArray(self.units * 22)
        self.verify_direct("unverified_occupants")
        self.setUp()

        def advance():
            """Simulate a committed frame arriving within the native query."""
            self.f.index += 1
            return self.units

        self.c.radial.GetUnitsInBlastRadius.side_effect = advance
        self.verify_direct("changed_history")

    def test_controller_entry_and_replan_without_same_frame_retry(self):
        """Execute the initialization and pre-ownership guard extracted from MakeDecision."""
        make = decision_flow(forecast.alt.CONTROLLER)
        start = make.index("if (bVisibleThreats && RejectedEnvironmentFrame")
        end = make.index("if (bVisibleThreats && DelayedThreatEnemies", start)
        create = make[start:end].replace("new(self) class'APX_EnvironmentTarget'", "Options")
        start = make.index("if (!bArea && ExplosionSnapshot != none && ExplosionSnapshot.Environment != none")
        end = make.index("OwnedAbilityID = BestAction.AbilityObjectRef.ObjectID;", start)
        self.assertLess(end, make.index(".ActivateAbility_ReturnContext("))
        self.assertIn("return;", make[start:end])
        gate = make[start:end] + " Submitted(BestAction, BestTargetIndex);"
        calls = Mock()
        env = self.c.env
        env.update(bVisibleThreats=True, FocusHistoryIndex=42, Options=self.api, bArea=False,
                   Submitted=calls, BestUnit=self.f.attacker, FireOrder=None, bCheckApproach=False)
        for name, body in (("Plan", create), ("Dispatch", gate)):
            exec(compile("def " + name + "():\n" + translate_body(body), name, "exec"), env)
        for changed in (False, True):
            with self.subTest(changed=changed):
                env["ExplosionSnapshot"] = self.f.env["ExplosionSnapshot"] = NS(Environment=None)
                env["Plan"]()
                order, index, _ = self.select()
                env.update(BestAction=order, BestTargetIndex=index)
                self.assertEqual(0, index)
                if changed:
                    self.actors.append(NS(bDeleteMe=True))
                env["Dispatch"]()
                if not changed:
                    calls.assert_called_once_with(order, 0)
                    calls.reset_mock()
                    env["Offers"].clear()
                    continue
                calls.assert_not_called()
                env["ExplosionSnapshot"] = self.f.env["ExplosionSnapshot"] = NS(Environment=None)
                env["Plan"]()
                self.assertIsNone(env["ExplosionSnapshot"].Environment)
                order, index, _ = self.select()
                env.update(BestAction=order, BestTargetIndex=index)
                self.assertEqual(11, order.AvailableTargets[index].PrimaryTarget.ObjectID)
                env["Dispatch"]()
                calls.assert_called_once_with(order, 1)


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativeContracts(unittest.TestCase):
    """Pin only the public SDK signatures and script boundaries that the planner depends on."""

    def source(self, name):
        """Read a class from the local, user-provided WOTC source tree."""
        path = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes" / (name + ".uc")
        return path.read_text(encoding="cp1252")

    def test_radial_query_does_not_invoke_activation(self):
        """The unit query is native. The activation wrapper also appends to the game's cache."""
        radial = self.source("XComDestructibleActor_Action_RadialDamage")
        self.assertIn("native function GetUnitsInBlastRadius(out array<XComGameState_Unit> Units)", radial)
        before = function_body(radial, "PreActivate")
        self.assertLess(before.index("GetUnitsInBlastRadius("), before.index("CachedUnits.AddItem("))
        own = forecast.SOURCE.read_text(encoding="utf-8-sig")
        self.assertIn(".GetUnitsInBlastRadius(Units)", function_body(own, "PriceOccupants"))
        self.assertNotRegex(own, r"\.(?:PreActivate|NativePreActivateResponse|PreActivateResponse)\(")
        self.assertIn("bDestroysSurroundingArea=true", self.source("XComDestructibleActor"))

    def test_loot_and_current_cost_contracts(self):
        """Protect carriers before death, ground items and interactive objects."""
        for name in ("Unit", "InteractiveObject", "LootDrop"):
            self.assertIn("bool HasLoot()", self.source("XComGameState_" + name))
        self.assertIn("HasUnexplodedLoot()", function_body(self.source("XComGameState_Unit"), "HasLoot"))
        ammo = self.source("X2AbilityCost_Ammo")
        self.assertIn("bConsumeAllAmmo", function_body(ammo, "CalcAmmoCost"))
        self.assertIn("GetSourceWeapon()", function_body(ammo, "CanAfford"))
