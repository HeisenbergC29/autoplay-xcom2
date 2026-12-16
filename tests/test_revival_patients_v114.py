"""Exercise #414 from a native action cache to the per-patient marker.

Use real planner and recorder fragments in the #412 harness. Only the game
objects and native abilities are doubles. No game or effect callback runs.
"""
from copy import copy
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import test_revival_target_v113 as trace
from test_live_unit_stats import UCArray
from test_revival_protocol import active_status, empty_recovery, prepare_patient
from test_ui_gating import function_body


class PatientRanking(unittest.TestCase):
    """Compare only genuine native slots of one specialist's offered action."""

    def setUp(self):
        """Use the WOTC-shaped removal declaration and stock AP costs."""
        self.trace = trace.RevivalTraceTests()
        self.trace.setUp()
        self.fx = self.trace.fx
        self.unit = self.fx.patient
        self.objects = self.fx.fx.objects

    def reset(self, points=(), unit=None):
        """Begin a new controlled observation with no impairment."""
        prepare_patient(self.objects, unit or self.unit, points, unconscious=False)

    def panic(self, key="Panicked", unit=None):
        """Install the actual base/subclass relation and a matching current flag."""
        unit = unit or self.unit
        unit.IsPanicked.return_value = True
        return active_status(self.objects, unit, key, "X2Effect_" + key)

    def daze(self, spent=1):
        """Model the simultaneous daze and stun signals of one Dazed effect."""
        self.unit.IsDazed.return_value = True
        self.unit.IsStunned.return_value = True
        self.unit.StunnedThisTurn = spent
        return active_status(self.objects, self.unit, "Dazed", "X2Effect_Dazed", impairing=True)

    def disorient(self, aim=-20.0, mobility=-6.0):
        """Use live applied additive penalties, independent of fixture weapon data."""
        self.unit.IsDisoriented.return_value = True
        return active_status(self.objects, self.unit, "Disoriented", "X2Effect_PersistentStatChange",
                             changes=[("eStat_Offense", aim), ("eStat_Mobility", mobility)],
                             types=["Disorient", "Mental"])

    def checked(self, reason="qualified"):
        """Inspect the only new observation and the actual selected action."""
        chosen, _, events = self.trace.scan()
        self.assertEqual(1, len(events))
        row = events[0]
        self.assertEqual(reason, row["gate"])
        if reason == "qualified":
            self.assertIs(chosen[1], self.fx.revival)
            self.assertAlmostEqual(chosen[3], float(row["score"]))
        else:
            self.assertIs(chosen[1], self.fx.overwatch)
            self.assertNotIn("score", row)
        return row

    def test_panic_variants_and_missing_or_wrong_effect(self):
        """All four panic templates need both the correct flag and a cleansable live effect."""
        for key in ("Panicked", "Obsessed", "Berserk", "Shattered"):
            with self.subTest(key=key):
                self.reset(["standard", "runandgun"])
                effect = self.panic(key)
                row = self.checked()
                self.assertEqual(("True", "1", "1", "2"),
                                 tuple(row[k] for k in ("panicked", "ap_unlocked", "ap_refill", "usable_ap")))
                self.fx.removal.EffectNamesToRemove.remove(key)
                self.checked("effect_not_removed")
                self.fx.removal.EffectNamesToRemove.append(key)
                effect.GetX2Effect().IsA = lambda _: False
                self.checked("effect_state_mismatch")
        self.reset()
        self.unit.IsPanicked.return_value = True
        self.assertEqual([], self.trace.scan()[2])  # Same rejection as the preceding observation.
        self.assertEqual(-10000.0, self.fx.score())
        self.fx.removal.DamageTypesRelevant.assert_not_called()

    def test_daze_return_then_refill_and_separate_stun(self):
        """A returned point reduces the top-up. A second stun disqualifies the unit."""
        self.reset(["special"])
        self.daze(2)
        row = self.checked()
        self.assertEqual(("True", "0", "0", "1", "1", "2"),
                         tuple(row[k] for k in ("dazed", "ap_before", "ap_unlocked",
                                                "ap_dazed", "ap_refill", "usable_ap")))
        self.assertEqual(["special"], self.unit.ActionPoints)
        self.assertEqual(["overwatch"], self.unit.ReserveActionPoints)
        self.assertEqual(2, self.unit.StunnedThisTurn)
        self.unit.StunnedThisTurn = 0
        row = self.checked()
        self.assertEqual(("0", "2", "2"), (row["ap_dazed"], row["ap_refill"], row["usable_ap"]))
        active_status(self.objects, self.unit, "Stunned", "X2Effect_Stunned", impairing=True)
        self.checked("other_incapacitation")
        self.reset()
        self.unit.IsStunned.return_value = True
        self.assertLess(self.fx.score(), 0)
        self.reset()
        self.unit.IsDazed.return_value = True
        active_status(self.objects, self.unit, "Dazed", "X2Effect_Stunned")
        self.assertLess(self.fx.score(), 0)

    def test_disorientation_values_live_modifiers_without_new_ap(self):
        """A full-AP soldier recovers aim and mobility but no new actions."""
        self.reset(["standard", "special", "standard"])
        active = self.disorient()
        row = self.checked()
        self.assertEqual(("True", "2", "0", "0", "0"),
                         tuple(row[k] for k in ("disoriented", "ap_before", "ap_unlocked", "ap_refill", "usable_ap")))
        self.assertAlmostEqual(21.0, float(row["stat_relief"]))
        self.assertAlmostEqual(2.8, float(row["score"]))
        self.assertEqual([], self.trace.scan()[2])
        active.StatChanges[1].StatAmount = -9.0
        self.assertGreater(float(self.checked()["score"]), float(row["score"]))
        active.StatChanges[0].ModOp = "multiply"
        active.StatChanges[1].StatAmount = 1.0
        self.assertEqual("0.0", self.checked("utility_rejected")["stat_relief"])
        self.unit.ActionPoints.remove("standard")
        row = self.checked()
        self.assertEqual(("0", "1", "1"), (row["ap_unlocked"], row["ap_refill"], row["usable_ap"]))

    def test_coverage_by_type_and_no_unrelated_trigger(self):
        """Only the remove-by-type class provides the additional removal rule."""
        self.reset()
        self.disorient()
        self.fx.removal.EffectNamesToRemove.remove("Disoriented")
        self.checked("effect_not_removed")
        self.fx.removal.DamageTypesToRemove.append("Disorient")
        self.checked()
        self.fx.removal.Class = "X2Effect_RemoveEffects"
        self.fx.removal.ApplyChanceFn = None
        self.checked("effect_not_removed")
        self.reset()
        active_status(self.objects, self.unit, "Poisoned", types=["Poison"])
        self.checked("no_revival_state")
        self.fx.removal.DamageTypesRelevant.assert_not_called()

    def test_overlapping_conditions_use_one_pool_and_one_relief(self):
        """A second impairment and duplicate modifier never mint another set of AP."""
        self.unit.ActionPoints = UCArray(["standard", "other"])
        self.unit.NumActionPoints = Mock(side_effect=self.unit.ActionPoints.count)
        initial = self.checked()
        self.panic()
        self.daze()
        self.disorient()
        row = self.checked()
        self.assertEqual(("True",) * 4, tuple(row[k] for k in ("unconscious", "panicked", "dazed", "disoriented")))
        self.assertEqual(("1", "1", "0", "2"),
                         tuple(row[k] for k in ("ap_unlocked", "ap_dazed", "ap_refill", "usable_ap")))
        self.assertEqual(initial["usable_ap"], row["usable_ap"])
        self.disorient()
        self.assertEqual([], self.trace.scan()[2])
        self.fx.removal.EffectNamesToRemove.remove("Panicked")
        self.checked("effect_not_removed")

    def test_reorder_same_offers_and_competing_action(self):
        """Choose the same better patient in either order, then yield to a superior action."""
        self.reset(["standard", "standard"])
        self.disorient()
        other = copy(self.unit)
        other.ObjectID = 75
        other.GetMyTemplate = Mock(return_value=NS(bIsCosmetic=False))
        other.GetCurrentStat = lambda _: 9.0
        self.objects[75] = other
        self.reset(["standard"], other)
        self.panic(unit=other)
        slots = self.fx.revival.AvailableTargets
        original = self.fx.make_action(126, 75).AvailableTargets[0]
        slots.append(original)
        for expected in (1, 0):
            chosen, _, rows = self.trace.scan()
            self.assertEqual((self.fx.revival, expected), chosen[1:3])
            self.assertIs(chosen[1].AvailableTargets[expected], original)
            self.assertEqual("75", rows[expected]["target"])
            self.assertEqual(str(expected), rows[expected]["target_index"])
            self.assertGreater(float(rows[expected]["score"]), float(rows[1-expected]["score"]))
            slots.reverse()
        self.fx.env["ScoreSelfAction"] = lambda *_: (80.0, 0)
        self.assertIs(self.trace.scan()[0][1], self.fx.overwatch)
        self.assertEqual(["standard"], other.ActionPoints)
        self.assertEqual(["standard", "standard"], self.unit.ActionPoints)

    def test_health_and_spend_change_score_and_choice(self):
        """Price HP, declared points and charges independently of the ability name."""
        self.reset(["standard"])
        self.panic()
        first = float(self.checked()["score"])
        self.unit.stats["eStat_HP"] = 9.0
        better = float(self.checked()["score"])
        self.assertGreater(better, first)
        self.fx.points.iNumPoints = 2
        self.assertAlmostEqual(better - 8.0, float(self.checked()["score"]))
        self.fx.charges.NumCharges = 2
        row = self.checked()
        self.assertEqual(("2", "2"), (row["point_cost"], row["charge_cost"]))
        self.assertAlmostEqual(0.9, float(row["hp_fraction"]))
        self.assertAlmostEqual(better - 14.0, float(row["score"]))
        self.fx.ability.CanActivateAbility.return_value = "AA_CannotAfford_Charges"
        self.checked("insufficient_charges")
        self.fx.ability.CanActivateAbility.return_value = "AA_CannotAfford_ActionPoints"
        self.checked("insufficient_ap")

    def test_effect_identity_ownership_and_stale_points(self):
        """No score survives an invalid link, a second blocker or a new history frame."""
        self.reset()
        instance = self.panic()
        self.unit.GetMyTemplate().bCanBeRevived = False
        self.checked("not_revivable")
        self.unit.GetMyTemplate().bCanBeRevived = True
        for obj, attr, value in ((instance, "bRemoved", True), (instance, "ObjectID", -1),
                                 (instance.ApplyEffectParameters.TargetStateObjectRef, "ObjectID", 9),
                                 (instance, "GetX2Effect", lambda: None)):
            with self.subTest(attr=attr), patch.object(obj, attr, value):
                self.assertLess(self.fx.score(), 0)
        self.checked()
        active_status(self.objects, self.unit, "UnrelatedBlocker", impairing=True)
        self.checked("other_incapacitation")
        self.reset()
        self.panic()

        def move_history(_kind):
            """Commit a newer frame during the final AP observation."""
            self.fx.fx.index += 1
            return 1

        self.unit.NumActionPoints = move_history
        row = self.checked("history_changed")
        self.assertEqual("0", row["target"])
        self.assertNotIn("usable_ap", row)
        self.unit.AffectedByEffectNames *= 129
        self.unit.AffectedByEffects *= 129
        self.checked("incomplete_effects")

    def test_blocked_unconscious_and_invalid_parallel_lists(self):
        """Never silently ignore a missing patient link or a separate incapacitation."""
        self.unit.AffectedByEffectNames.clear()
        self.checked("incomplete_effects")
        self.unit.AffectedByEffects.clear()
        self.checked("effect_state_mismatch")
        self.reset()
        self.disorient()
        self.unit.IsIncapacitated.return_value = True
        self.checked("other_incapacitation")
        self.unit.IsIncapacitated.return_value = False
        self.checked()
        active_status(self.objects, self.unit, "Bound")
        self.checked("other_incapacitation")

    def sight_penalty(self):
        """Attach Mountain Mist's observed sight multiplier without applying it again."""
        state = active_status(self.objects, self.unit, "Blinded", "X2Effect_Blind",
                              changes=[("eStat_SightRadius", 0.278)], impairing=True)
        state.StatChanges[0].ModOp = "MODOP_PostMultiplication"
        return state

    def test_sight_penalty_preserves_each_eligible_patient(self):
        """Remaining reduced sight neither vetoes recovery nor earns a bonus for sight."""
        for condition in ("unconscious", "panicked", "dazed", "disoriented"):
            with self.subTest(condition=condition):
                prepare_patient(self.objects, self.unit, unconscious=condition == "unconscious")
                if condition == "panicked":
                    self.panic()
                if condition == "dazed":
                    self.daze()
                if condition == "disoriented":
                    self.disorient()
                expected = self.fx.score()
                self.assertGreater(expected, 2.0)
                state = self.sight_penalty()
                row = self.checked()
                self.assertEqual("True", row[condition])
                self.assertEqual("2", row["usable_ap"])
                self.assertAlmostEqual(expected, float(row["score"]))
                self.assertFalse(state.bRemoved)
                self.assertEqual(0.278, state.StatChanges[0].StatAmount)
                self.unit.AffectedByEffects.reverse()
                self.unit.AffectedByEffectNames.reverse()
                self.assertEqual([], self.trace.scan()[2])
                self.assertAlmostEqual(expected, self.fx.score())

    def test_only_plain_sight_loss_is_nonblocking(self):
        """Keep unknown effects, extra modifiers and callbacks out of the exception."""
        state = self.sight_penalty()
        status = state.GetX2Effect()
        check = self.fx.env["IsRevivalSightPenalty"]
        change = state.StatChanges[0]
        self.assertTrue(check(status, state))
        callback = Mock(side_effect=AssertionError("effect invoked"))
        for obj, field, value in (
                (status, "Class", "ModEffect"), (status, "EffectAddedFn", callback),
                (status, "EffectRemovedFn", callback), (status, "EffectTickedFn", callback),
                (status, "ApplyOnTick", UCArray([callback])), (state, "StatChanges", UCArray()),
                (state, "StatChanges", UCArray([change, change])), (change, "ModOp", "add"),
                (change, "StatType", "eStat_Mobility"), (change, "StatAmount", 0.0),
                (change, "StatAmount", 1.0)):
            with self.subTest(field=field), patch.object(obj, field, value):
                self.assertFalse(check(status, state))
                self.assertLess(self.fx.score(), 0)
        callback.assert_not_called()
        self.assertGreater(self.fx.score(), 0)

    def test_blind_alone_other_blockers_and_native_veto(self):
        """A reduced visual radius cannot grant eligibility or bypass another refusal."""
        self.reset()
        self.sight_penalty()
        self.checked("no_revival_state")
        self.panic()
        self.fx.template.CheckTargetConditions.return_value = "AA_UnitIsImmune"
        self.checked("target_rejected")
        self.fx.template.CheckTargetConditions.return_value = "AA_Success"
        self.checked()
        active_status(self.objects, self.unit, "ModStun", "X2Effect_Stunned", impairing=True)
        self.checked("other_incapacitation")
        self.unit.AffectedByEffects.reverse()
        self.unit.AffectedByEffectNames.reverse()
        self.assertLess(self.fx.score(), 0)

    def test_pure_recovery_arithmetic(self):
        """Compare every split of stored, returned and missing points for multiple limits."""
        estimate = self.fx.env["EstimateRevivalPoints"]
        for limit in (1, 2, 3):
            for stored in range(5):
                for dazed in (False, True):
                    for spent in (0, 1, 2):
                        recovery = empty_recovery()
                        recovery.bDazed = dazed
                        recovery.bDisoriented = True
                        self.unit.StunnedThisTurn = spent
                        self.unit.NumActionPoints = Mock(return_value=stored)
                        estimate(self.unit, limit, recovery)
                        self.unit.NumActionPoints.assert_called_once_with("standard")
                        after = max(limit, stored + int(dazed and spent > 0))
                        self.assertEqual(after - (0 if dazed else stored), recovery.UsableAP)
                        self.assertEqual(stored if dazed else 0, recovery.UnlockedAP)


@unittest.skipUnless(os.getenv("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativeRecoveryContract(unittest.TestCase):
    """Check that the assumptions behind the doubles still match the installed SDK."""

    def source(self, name):
        """Read a stock class from the supplied local SDK directory."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        return (root / (name + ".uc")).read_text(encoding="latin-1")

    def test_conditions_and_panic_family(self):
        """Confirm the native predicate and all standard panic derivatives."""
        gate = function_body(self.source("X2Condition_RevivalProtocol"), "CallMeetsCondition")
        for field in ("bCanBeRevived", "IsBeingCarried()", "IsPanicked()", "IsUnconscious()",
                      "IsDazed()", "IsDisoriented()"):
            self.assertIn(field, gate)
        self.assertNotIn("IsStunned()", gate)
        for kind in ("Berserk", "Obsessed", "Shattered"):
            self.assertIn("extends X2Effect_Panicked", self.source("X2Effect_" + kind))
        self.assertIn("UnitState.bPanicked = false", function_body(self.source("X2Effect_Panicked"), "OnEffectRemoved"))
        changes = function_body(self.source("X2Effect_PersistentStatChange"), "OnEffectAdded")
        self.assertIn("NewEffectState.StatChanges = m_aStatChanges", changes)

    def test_blind_is_a_sight_modifier(self):
        """Verify the SDK class and distinguish the impairment event from an AP cost."""
        source = self.source("X2Effect_Blind")
        self.assertIn("extends X2Effect_PersistentStatChange", source)
        self.assertRegex(source, r"bIsImpairing\s*=\s*true")
        build = function_body(source, "CreateBlindEffect")
        self.assertEqual(1, build.count("AddPersistentStatChange("))
        self.assertIn("eStat_SightRadius, SightRadiusPostMultMod, MODOP_PostMultiplication", build)
        self.assertNotIn("ActionPoints", build)
        self.assertIn("bIsImpairing || bIsImpairingMomentarily", function_body(self.source("X2Effect"), "ApplyEffect"))
        self.assertNotIn("IsImpaired", function_body(self.source("X2Condition_RevivalProtocol"), "CallMeetsCondition"))

    def test_daze_refund_and_standard_top_up(self):
        """Verify the order and units used by the AP model against stock declarations."""
        daze = self.source("X2Effect_Dazed")
        self.assertIn("extends X2Effect_Stunned", daze)
        removed = function_body(daze, "OnEffectRemoved")
        self.assertLess(removed.index("StunnedThisTurn > 0"), removed.index("ActionPoints.AddItem"))
        self.assertEqual(1, removed.count("ActionPoints.AddItem"))
        self.assertIn("default.StandardActionPoint", removed)
        refill = function_body(self.source("X2Effect_RestoreActionPoints"), "OnEffectAdded")
        self.assertIn("while (TargetUnit.NumActionPoints(", refill)
        self.assertIn("default.StandardActionPoint) < class'X2CharacterTemplateManager'.default.StandardActionsPerTurn", refill)
        self.assertIn("InternalNumActionPoints(ActionPoints, Type)",
                      function_body(self.source("XComGameState_Unit"), "NumActionPoints"))
        self.assertIn("Actions[i] == Type", function_body(self.source("XComGameState_Unit"), "InternalNumActionPoints"))
