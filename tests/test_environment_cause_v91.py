"""Verify blast and initiating action evidence independently in mission reports."""

import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_committed_action_v90 as committed
import test_recorder_native_damage as native
import test_recorder_terminal_limit_v52 as lifecycle
from test_revealed_shooter_tactics_e2e_v45 import run_synthetic_bundle
from test_ui_gating import function_body

from test_mission_damage import DAMAGE, LOG, blast


class EnvironmentReportTests(unittest.TestCase):
    """Distinguish a missing event from failed object and reference lookups."""

    def test_unresolved_reasons_remain_distinct(self):
        """Keep the precise failure while discarding any stray identity fields."""
        for link, reason in (("no_radial_event", "missing_radial_event"),
                             ("object_missing", "missing_environment_object"),
                             ("reference_mismatch", "environment_reference_mismatch"),
                             ("ambiguous", "ambiguous_environment_source")):
            with self.subTest(link=link):
                record = LOG.parse_record(blast(1, link=link, extra="|environment_object=41|environment_event=31"))
                loss = DAMAGE.environmental_loss(record)
                self.assertEqual((link, [reason]), (loss["environment_link"], loss["reasons"]))
                self.assertIsNone(loss["environment_object"])
                self.assertIsNone(loss["environment_cause"])

    def test_partial_or_private_action_does_not_supply_an_initiator(self):
        """Reject broken bounds, conflicting revisions and any actor hidden by the recorder."""
        row = LOG.parse_record(blast(2, history=14, extra="|environment_event=31|environment_object=41"
                "|environment_cause_scope=visible_enemy|environment_cause=82|environment_trigger_history=11"
                "|environment_trigger_event=30|environment_trigger_ability=Push|environment_trigger_ability_id=42"))
        self.assertEqual(30, DAMAGE.environment_trigger(row, 10, set())["environment_trigger_event"])
        self.assertEqual(82, DAMAGE.environment_initiator(row, 10, set())["environment_cause"])
        for update in (dict(environment_trigger_history=10), dict(environment_trigger_event=31),
                       dict(environment_trigger_history=14), dict(history=20),
                       dict(environment_trigger_ability_id=0), dict(environment_trigger_ability=True),
                       dict(environment_cause_scope="unseen_other"), dict(environment_cause_scope="conflicting")):
            with self.subTest(update=update):
                hit = DAMAGE.environmental_loss(row | update, 10)
                self.assertEqual(41, hit["environment_object"])
                self.assertIsNone(hit["environment_cause"])
                self.assertNotIn("environment_trigger_ability", hit)
        self.assertIsNone(DAMAGE.environment_trigger(row, 10, {12}))
        self.assertIsNone(DAMAGE.environment_trigger(row, None, set()))
        copies = [row, dict(row, seq=3, environment_trigger_event=32)]
        _, conflicts, invalid = DAMAGE.native_damage_frames(copies)
        self.assertEqual(({(1, 14)}, 1), (conflicts, invalid))


class EnvironmentRecorderTests(unittest.TestCase):
    """Run the actual UC observer and analyzer through an earlier damage action and its child blast."""

    def setUp(self):
        """Use an F8 timeline with one destructible and no new controller decisions."""
        self.fx = committed.CommittedRecorderTests()
        self.fx.setUp()
        self.uc, self.history = self.fx.uc, self.fx.history
        self.fx.logs[0] = self.fx.logs[0].replace("mission-report-v90", "mission-report-v91")
        self.before = native.destructible(51, "Prop", health=5)
        self.after = native.destructible(51, "Prop", health=0)
        self.history.frames[10].OtherObjects = [self.before]
        self.context = native.NativeContext("ability", source=88, primary=3)
        self.context.InputContext.AbilityTemplateName = "TestCone"
        self.event = native.explosion(310, 88, cause=88, radial=False, damages_units=False,
                                      affected=[self.after.ActorId])
        self.history.visibility[11] = [88]
        self.history.visibility[14] = [88]
        self.history.object_viewers[51, 13] = [2]
        self.blast = native.NativeContext("area_damage")
        self.radial = native.explosion(311, 51, target=3)
        self.injury = native.hit(self.blast, 6, source=0, target=3, types=["Explosion"])

    def submit(self, index, context, changed, events=(), objects=(), parent=None):
        """Publish the exact delta with the SDK's submitted parent reference."""
        self.history.put(index, context, changed, events=events, objects=objects)
        frame = self.history.frames[index]
        frame.ParentGameState = parent
        frame.Scores = []
        self.fx.callback(frame)
        return frame

    def destroy(self):
        """Commit a public attack which also destroys a prop three frames before the blast."""
        direct = native.hit(self.context, 2, source=88, target=3)
        direct.SourceEffect.AbilityInputContext.AbilityTemplateName = self.context.InputContext.AbilityTemplateName
        target = committed.squad_unit(3, 2, results=[direct])
        parent = self.submit(11, self.context, [target], events=[self.event], objects=[self.after])
        self.fx.commit(12)
        self.fx.commit(13)
        return parent

    def detonate(self, parent, events=None):
        """Supply the unit damage and native event separately to test the actual resolver."""
        target = committed.squad_unit(3, 1, results=[self.injury])
        return self.submit(14, self.blast, [target], events=[self.radial] if events is None else events,
                           parent=parent)

    def report(self):
        """Pass the recorder output through the ZIP CLI after normal and repeated reads."""
        self.uc["RecordResults"]()
        self.uc["Finish"]("controller_destroyed")
        rows = lifecycle.TerminalLifecycleTests.terminal_report_rows(self.fx)
        report = run_synthetic_bundle(("paired", rows))
        return report["sessions"][0], LOG.human_summary(report)

    def test_linked_action_and_blast_one_damage_entry_each(self):
        """The direct action and a nominal six-point explosion cost only three HP in total."""
        parent = self.destroy()
        frame = self.detonate(parent)
        self.fx.callback(frame)
        run, text = self.report()
        damage = run["unattributed_damage"]
        self.assertEqual({"friendly": 3}, run["observed_hp_loss"])
        self.assertEqual(2, len(run["committed_unit_losses"]))
        direct, = damage["observed_attack_damage"]
        self.assertEqual((11, 2), (direct["history"], direct["hp_loss"]))
        hit, = damage["environmental_damage"]
        self.assertEqual((14, 6, 1, 51, 311, 88, 11, 310, "TestCone", 42),
                         tuple(hit[key] for key in ("history", "native_hp_damage", "hp_loss", "environment_object",
                               "environment_event", "environment_cause", "environment_trigger_history",
                               "environment_trigger_event", "environment_trigger_ability", "environment_trigger_ability_id")))
        self.assertFalse(damage["resolved_target_losses"] or damage["unexplained_hp_drops"])
        self.assertIn("action=TestCone@11, destruction event=310", text)
        self.assertEqual(1, text.count("Environmental damage ("))

    def test_unflagged_blast_keeps_the_parent_out_of_the_loss(self):
        """A committed parent may explain its own damage only, even when the object is public."""
        self.fx.logs[0] = self.fx.logs[0].replace("mission-report-v91", "mission-report-v134")
        self.radial.bDamagesUnits = False
        frame = self.detonate(self.destroy())
        self.fx.callback(frame)
        run, text = self.report()
        self.assertEqual({"friendly": 3}, run["observed_hp_loss"])
        self.assertEqual(2, len(run["committed_unit_losses"]))
        direct, = run["unattributed_damage"]["observed_attack_damage"]
        hit, = run["unattributed_damage"]["environmental_damage"]
        self.assertEqual((2, 1, 6), (direct["hp_loss"], hit["hp_loss"], hit["native_hp_damage"]))
        self.assertEqual("no_unit_event", hit["environment_link"])
        self.assertIsNone(hit["environment_cause"])
        self.assertIsNone(hit["environment_object"])
        self.assertNotIn("action=TestCone@", text)
        raw, = [line for line in self.fx.logs if "damage_context=area_damage" in line]
        self.assertIn("|radial_trace=target_type|radial_event=311|radial_object=51|", raw)
        for secret in ("TestCone", "environment_trigger_", "environment_cause=", "environment_object="):
            self.assertNotIn(secret, raw)

    def test_nearby_action_without_parent_is_not_evidence(self):
        """Even identical timing, action, object and event-chain index cannot substitute for parenthood."""
        self.destroy()
        self.context.EventChainStartIndex = self.blast.EventChainStartIndex = 11
        self.detonate(None)
        run, text = self.report()
        hit, = run["unattributed_damage"]["environmental_damage"]
        self.assertEqual(51, hit["environment_object"])
        self.assertIsNone(hit["environment_cause"])
        self.assertIn("unidentified explosion initiator=1", text)
        self.assertNotIn("action=TestCone@", text)

    def test_hidden_actor_or_object_cannot_reveal_trigger(self):
        """Enforce visibility at both action and explosion, with no full-intel override."""
        for case in ("actor_before", "actor_after", "object"):
            with self.subTest(case=case):
                if case == "object":
                    self.history.object_viewers.clear()
                else:
                    self.history.visibility[11 if case == "actor_before" else 14] = []
                self.detonate(self.destroy())
                run, text = self.report()
                hit, = run["unattributed_damage"]["environmental_damage"]
                self.assertIsNone(hit["environment_cause"])
                self.assertEqual(None if case == "object" else 51, hit["environment_object"])
                self.assertNotIn("environment_trigger_ability", hit)
                self.assertNotIn("action=TestCone@", text)
                raw, = [line for line in self.fx.logs if "damage_context=area_damage" in line]
                for secret in ("TestCone", "environment_trigger_", "environment_cause=88"):
                    self.assertNotIn(secret, raw)
                self.setUp()

    def test_parent_requires_complete_current_history_and_battle(self):
        """Do not cross F8, history holes, incorrect parent identity, changed battle or start reference."""
        parent = self.destroy()
        child = self.detonate(parent)
        resolve = self.uc["EnvironmentParent"]
        self.assertIs(parent, resolve(child))
        child.ParentGameState = NS(HistoryIndex=11)
        self.assertIsNone(resolve(child))
        child.ParentGameState = parent
        self.uc["RecordingStartHistory"] = 11
        self.assertIsNone(resolve(child))
        self.uc["RecordingStartHistory"] = 10
        missing = self.history.frames.pop(12)
        self.assertIsNone(resolve(child))
        self.history.frames[12] = missing
        self.uc["RecordedStartFrame"] = object()
        self.assertIsNone(resolve(child))
        self.uc["RecordedStartFrame"] = self.history.frames[10]
        self.fx.battle.ObjectID = 19
        self.assertIsNone(resolve(child))
        self.assertTrue(self.uc["bRecordingEpochInvalid"])

    def test_changed_world_cannot_supply_a_blast_or_action(self):
        """No current-map object or visibility query is allowed through a replaced history."""
        self.detonate(self.destroy())
        self.uc["XCOMHISTORY"] = Mock(spec=[])
        self.history.transition_reads.clear()
        fields = self.uc["EnvironmentDamageFields"](self.injury, 3, 14, True, native.UCArray())
        self.assertEqual("|environment_link=unmatched", fields)
        self.assertFalse(self.history.transition_reads)

    def test_health_transition_and_full_actor_identity_are_required(self):
        """Names or an affected object alone cannot prove the object's destruction."""
        parent = self.destroy()
        check = self.uc["DestroyedInParent"]
        self.assertTrue(check(parent, self.after))
        self.after.Health = 2
        self.assertFalse(check(parent, self.after))
        self.after.Health = 0
        self.before.Health = 0
        self.assertFalse(check(parent, self.after))
        self.before.Health = 5
        self.before.ActorId.Location = (9, 1, 0)
        self.assertFalse(check(parent, self.after))
        parent.OtherObjects.clear()
        self.assertFalse(check(parent, self.after))

    def test_unique_object_event_and_budget(self):
        """A direct object target or affected-actor match is useful only for one parent event."""
        parent = self.destroy()
        select = self.uc["DestructionEvent"]
        self.assertIs(self.event, select(parent, self.after))
        self.event.DamageTarget = native.ref(52)
        self.assertIsNone(select(parent, self.after))
        self.event.DamageTarget = native.ref(51)
        self.assertIs(self.event, select(parent, self.after))
        parent.EnvironmentEvents.append(native.explosion(313, 88, target=51))
        self.assertIsNone(select(parent, self.after))
        parent.EnvironmentEvents = [self.event] + [native.explosion(320, 88, target=99)] * 64
        self.assertIsNone(select(parent, self.after))

    def test_cause_requires_resolved_action_and_matching_unit(self):
        """A carried effect, interrupted activation or missing source cannot prove an initiator."""
        match = self.uc["MatchesDestructionAction"]
        self.assertTrue(match(self.context, self.event))
        for event in (None, native.explosion(310, 88, cause=87), native.explosion(310, 0, cause=88)):
            self.assertFalse(match(self.context, event))
        self.context.InterruptionStatus = "eInterruptionStatus_Interrupt"
        self.assertFalse(match(self.context, self.event))

    def test_conflict_does_not_override_or_duplicate_the_blast(self):
        """Two different causes cannot turn into a single claimed actor."""
        self.radial.DamageCause = native.ref(77)
        self.detonate(self.destroy())
        run, _ = self.report()
        hit, = run["unattributed_damage"]["environmental_damage"]
        self.assertEqual(51, hit["environment_object"])
        self.assertEqual(["conflicting_environment_initiator"], hit["reasons"])
        self.assertIsNone(hit["environment_cause"])

    def test_removed_object_requires_parent_delta_and_prior_visibility(self):
        """Recover the exact ID discarded at blast time only from verified destruction."""
        original = self.history.GetGameStateForObjectID

        def removed(identity, mode, index):
            """Model one object no longer resolvable in the last frame."""
            return None if identity == 51 and index == 14 else original(identity, mode, index)

        self.history.GetGameStateForObjectID = removed
        parent = self.destroy()
        child = self.detonate(parent)
        run, _ = self.report()
        hit, = run["unattributed_damage"]["environmental_damage"]
        self.assertEqual((51, 88, 11), (hit["environment_object"], hit["environment_cause"],
                                      hit.get("environment_trigger_history")))
        self.assertEqual([(51, 13)], self.history.object_visibility_reads)
        self.assertIsNone(self.uc["EarlierBlastObject"](child, 0))

    def test_missing_intermediate_frame_drops_only_the_link(self):
        """A missing delta must not discard the independently observed blast or invent its cause."""
        parent = self.destroy()
        self.history.frames.pop(12)
        self.detonate(parent)
        run, _ = self.report()
        hit, = run["unattributed_damage"]["environmental_damage"]
        self.assertEqual((51, None), (hit["environment_object"], hit["environment_cause"]))
        self.assertNotIn("environment_trigger_event", hit)

    def test_two_blasts_require_an_exact_reference(self):
        """A proven parent action cannot break a tie between two compatible explosions."""
        other = native.explosion(312, 52, target=3)
        self.history.frames[10].OtherObjects.append(native.destructible(52, "PropTwo"))
        self.detonate(self.destroy(), [self.radial, other])
        run, _ = self.report()
        hit, = run["unattributed_damage"]["environmental_damage"]
        self.assertEqual("ambiguous", hit["environment_link"])
        self.assertIsNone(hit["environment_cause"])
        self.assertIsNone(hit["environment_object"])

    def test_unresolved_blast_paths(self):
        """Exercise all diagnostic categories and prevent weaker evidence replacing a missing exact object."""
        self.detonate(self.destroy())
        fields = self.uc["EnvironmentDamageFields"]
        for events, source, expected in (
                ([], 0, "no_radial_event"),
                ([native.explosion(1, 51, radial=False)], 0, "no_radial_event"),
                ([native.explosion(1, 51, damages_units=False)], 0,
                 "no_unit_event|radial_trace=same_frame|radial_event=1|radial_object=51|radial_object_name=Prop"),
                ([native.explosion(1, 55)], 1, "object_missing"),
                ([native.explosion(1, 55), native.explosion(2, 51, target=3, cause=1)], 1, "object_missing"),
                ([self.radial], 99, "reference_mismatch"),
                ([native.explosion(311, 51, target=8)], 311, "reference_mismatch"),
                ([native.explosion(311, 51)], 0, "candidate")):
            with self.subTest(expected=expected):
                self.blast.AssociatedState.EnvironmentEvents = events
                self.injury.SourceEffect.SourceStateObjectRef = native.ref(source)
                self.assertEqual("|environment_link=" + expected, fields(self.injury, 3, 14, True, native.UCArray()))


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class EnvironmentSDKTests(unittest.TestCase):
    """Check stock contracts for provenance without assuming native callback data is always populated."""

    def test_nested_state_and_object_specific_damage_contracts(self):
        """The original damage event, the object and the nested blast have separate references."""
        sdk = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        rules = function_body((sdk / "X2GameRuleset.uc").read_text(encoding="cp1252"), "SubmitGameStateInternal")
        self.assertIn("NewGameState.SetParentGameState(BuiltGameStateStack", rules)
        game = (sdk / "XComGameState.uc").read_text(encoding="cp1252")
        self.assertIn("privatewrite XComGameState ParentGameState", game)
        damage = (sdk / "XComGameState_EnvironmentDamage.uc").read_text(encoding="cp1252")
        self.assertIn("native function bool IsAffectedDestructibleActor", damage)
        prop = (sdk / "XComGameState_Destructible.uc").read_text(encoding="cp1252")
        self.assertIn("Health = 0", function_body(prop, "ForceDestroyed"))
        cone = (sdk / "X2Effect_ApplyWeaponDamage.uc").read_text(encoding="cp1252")
        self.assertIn("DamageEvent.DamageCause = SourceStateObject.GetReference()", cone)
        self.assertIn("DamageEvent.DamageSource = DamageEvent.DamageCause", cone)
