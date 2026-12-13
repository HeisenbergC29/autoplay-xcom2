"""#392. Exercise the UC preparation reader on long lists and controlled native boundaries."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import test_precontact_poison as base
from test_live_unit_stats import UCArray
from test_ui_gating import function_body


class ReactionTests(unittest.TestCase):
    """Keep the geometry and all other actors stable when changing the installed action."""

    def setUp(self):
        """Install one input and a reaction granted by it in the last slot of a long list."""
        self.case = base.PreContactPoisonTests()
        self.case.setUp()
        self.opening, self.sniper, self.ally = self.case.weapon_preparation_proposals()
        self.u = self.sniper.unit
        self.weapon, self.arm, self.shot, self.action = self.case.install_primary(self.u, 2, reaction=True)
        self.case.install_primary(self.ally.unit, 1)
        self.ref, self.armref = self.u.Abilities
        self.reaction = self.case.history.objects[self.ref.ObjectID]
        self.reaction.GetMyTemplateName = lambda: "MyReaction"
        self.u.Abilities = UCArray([self.armref] + [NS(ObjectID=8800+j) for j in range(63)] + [self.ref])
        self.arm.AdditionalAbilities = UCArray(["MyReaction"])
        self.cache = self.case.weapon_caches[self.u.ObjectID]
        self.cache.extend([NS(bInputTriggered=False)] * 64)

    def read(self, budget=16):
        """Run the real read against the same candidate endpoint."""
        return self.case.helpers["ReadPreparationWeaponOptions"](
            self.u, self.sniper.path[-1], self.case.refs, budget)

    def test_controller_rechecks_cost_for_the_same_renamed_reaction(self):
        """A retained reaction permits the usual higher-scored route in a fresh comparison."""
        for cost, mover, result, detail in ((2, self.ally, "lost", "retained"),
                                            (1, self.sniper, "retained", "unchecked")):
            with self.subTest(cost=cost):
                self.weapon.iTypicalActionCost = cost
                pick, _ = self.case.controller([self.opening, self.ally, self.sniper])
                self.assertEqual((mover.unit.ObjectID, mover.path), (pick[0].ObjectID, pick[1]))
                self.assertIn(f"primary_weapon_pair=s12.{result}.refs65.cache65.input1.ready1."
                              f"check1.prefix0.find1.los1/m13.{detail}", pick[4])
                self.assertEqual(["standard", "standard"], self.u.ActionPoints)

    def test_duplicate_grants_and_rows_share_search_and_los(self):
        """Budget one lookup per distinct key across sources and one probe per action and enemy."""
        self.arm.AdditionalAbilities = UCArray(["", "Missing", "Missing"])
        self.weapon.Abilities = UCArray(["Missing", "MyReaction", "MyReaction"])
        self.cache.extend([self.cache[0]] * 3)
        self.case.blocked_weapon_positions.add(self.u.TileLocation)
        self.assertEqual((4, 8, "lost_lane_unconfirmed.refs65.cache68.input4.ready4.check1.prefix0.find2.los8", 1),
                         self.read())
        calls = self.u.FindAbility.call_args_list
        self.assertEqual(["Missing", "MyReaction"], [call.args[0] for call in calls])
        self.assertEqual({self.action.SourceWeapon.ObjectID}, {call.args[1].ObjectID for call in calls})

    def test_input_filter_and_no_targets_before_success(self):
        """Only an available arming input may establish the reaction."""
        enabled = self.cache.pop(0)
        self.cache.extend([NS(**dict(vars(enabled), AvailableCode="AA_NoTargets")),
                           NS(**dict(vars(enabled), AvailableCode="AA_Cooldown")),
                           NS(**dict(vars(enabled), bFreeAim=True))])
        self.assertEqual((0, 16, "no_supported_option.refs65.cache67.input3.ready1.check1.prefix0.find0.los0", 0),
                         self.read())
        self.u.FindAbility.assert_not_called()
        self.cache.append(enabled)
        self.assertEqual((1, 15, "lost.refs65.cache68.input4.ready2.check2.prefix0.find1.los1", 1), self.read())

    def test_native_result_needs_direct_state_owner_source_and_mechanics(self):
        """Even a positive native lookup cannot authorize these mismatched reaction states."""
        self.u.FindAbility.side_effect = None
        self.u.FindAbility.return_value = self.ref
        for obj, key, wrong in ((self.reaction.OwnerStateObject, "ObjectID", 13),
                                (self.reaction.SourceWeapon, "ObjectID", 1310),
                                (self.reaction, "ObjectID", 9901),
                                (self.reaction, "GetMyTemplateName", lambda: "Stale"),
                                (self.reaction, "bRemoved", True),
                                (self.shot.AbilityCosts[0], "iNumPoints", 2),
                                (self.shot.AbilityCosts[0], "AllowedTypes", UCArray(["Other"])),
                                (self.shot.AbilityTriggers[0].ListenerData, "EventID", "OtherEvent"),
                                (self.u, "Abilities", UCArray(self.u.Abilities[:-1] + [NS(ObjectID=9990)]))):
            with self.subTest(key=key, wrong=wrong), patch.object(obj, key, wrong):
                self.assertEqual((-1, 16, "reaction_limit_lost.refs65.cache65.input1.ready1.check1.prefix64.find1.los0", 0),
                                 self.read())
        self.case.weapon_sight.assert_not_called()

    def test_los_exhaustion_and_unknown_destination(self):
        """Do not presume a line at the destination or certify the last probe after exhaustion."""
        self.weapon.iTypicalActionCost = 1
        self.case.blocked_weapon_positions.add(self.sniper.path[-1])
        self.assertEqual((0, 8, "lane_unconfirmed.refs65.cache65.input1.ready1.check1.prefix0.find1.los8", 2),
                         self.read())
        self.assertEqual((-1, 0, "los_budget.refs65.cache65.input1.ready1.check1.prefix0.find1.los1", 2),
                         self.read(1))
        self.case.blocked_weapon_positions.clear()
        self.assertEqual(2, self.read()[0])

    def test_grant_cap_and_fallback_are_bounded(self):
        """Do not extend the query budget for the weapon or drop the ordinary prefix."""
        self.arm.AdditionalAbilities = UCArray([f"Unknown{i}" for i in range(16)] + ["MyReaction"])
        self.weapon.Abilities = UCArray(["MyReaction"])
        self.assertEqual((-1, 16, "reaction_limit_lost.refs65.cache65.input1.ready1.check1.prefix64.find16.los0", 0),
                         self.read())
        self.assertEqual(16, self.u.FindAbility.call_count)
        self.u.Abilities[63], self.u.Abilities[64] = self.u.Abilities[64], self.u.Abilities[63]
        self.assertEqual((1, 15, "lost.refs65.cache65.input1.ready1.check1.prefix64.find16.los1", 1), self.read())

    def test_list_boundaries_keep_passive_rows_separate_from_inputs(self):
        """Stop looking up grants on oversized lists and report unsampled input counts explicitly."""
        self.u.Abilities[64:64] = [NS(ObjectID=9970)] * 447
        self.cache[0:0] = [NS(bInputTriggered=False)] * 447
        self.assertEqual((1, 15, "lost.refs512.cache512.input1.ready1.check1.prefix0.find1.los1", 1), self.read())
        self.u.FindAbility.reset_mock()
        self.u.Abilities.insert(64, NS(ObjectID=9971))
        self.assertEqual((-1, 16, "reaction_limit_lost.refs513.cache512.input1.ready1.check1.prefix64.find0.los0", 0),
                         self.read())
        self.cache.append(NS(bInputTriggered=False))
        self.assertEqual((-1, 16, "cache_limit.refs513.cache513.input_unknown", 0), self.read())
        self.u.FindAbility.assert_not_called()

    def test_cache_identity_and_current_equipment(self):
        """Refuse the wrong unit or history generation before probing metadata or geometry."""
        rules = self.case.env["TACTICALRULES"]
        primary = self.u.GetItemInSlot("primary")
        for field, value in (("LastUpdateHistoryIndex", self.case.history.index - 1),
                             ("UnitObjectRef", NS(ObjectID=13))):
            def stale(ref, out):
                """Keep a valid action but return it from the wrong cache."""
                self.case.read_weapon_cache(ref, out)
                setattr(out, field, value)
                return True

            with self.subTest(field=field), patch.object(rules, "GetGameRulesCache_Unit", stale):
                self.assertEqual((-1, 16, "stale_cache", 0), self.read())
        for obj, key, wrong in ((primary.OwnerStateObject, "ObjectID", 13), (primary, "bRemoved", True),
                                (self.u, "bRemoved", True)):
            with self.subTest(field=key), patch.object(obj, key, wrong):
                self.assertEqual((-1, 16, "stale_equipment_or_frame", 0), self.read())
        self.u.FindAbility.assert_not_called()
        self.case.weapon_sight.assert_not_called()

    def test_replace_frame_or_equipment_during_lookup(self):
        """Reject sampled lanes if the frame, index, current unit or equipped item has changed."""
        history = self.case.history
        lookup = self.u.FindAbility.side_effect
        item = self.u.GetItemInSlot
        frame = history.GetGameStateFromHistory.return_value
        index = history.index
        for change in ("index", "frame", "unit", "weapon"):
            def replace(grant, source):
                """Return the originally correct native result after a change of state."""
                ref = lookup(grant, source)
                if change == "index":
                    history.index += 1
                elif change == "frame":
                    history.GetGameStateFromHistory.return_value = object()
                elif change == "unit":
                    history.objects[self.u.ObjectID] = NS(ObjectID=self.u.ObjectID)
                else:
                    self.u.GetItemInSlot = lambda _: NS(ObjectID=9910)
                return ref

            with self.subTest(change=change):
                self.u.FindAbility.side_effect = replace
                try:
                    self.assertEqual((-1, 15, "stale_equipment_or_frame", 0), self.read())
                finally:
                    self.u.GetItemInSlot = item
                    history.index = index
                    history.GetGameStateFromHistory.return_value = frame
                    history.objects[self.u.ObjectID] = self.u
                    self.u.FindAbility.side_effect = lookup
                self.assertEqual(1, self.read()[0])


@unittest.skipUnless(os.environ.get("APX_SDK_SOURCE_ROOT"), "requires private WOTC SDK")
class NativeContracts(unittest.TestCase):
    """Check assumptions directly in a local WOTC source tree."""

    def sdk(self, name):
        """Read a local SDK class without distributing its source."""
        root = Path(os.environ["APX_SDK_SOURCE_ROOT"]) / "XComGame" / "Classes"
        return (root / (name + ".uc")).read_text(encoding="cp1252")

    def test_native_lookup_and_sources(self):
        """The item and the activation may both install reactions scoped to a source item."""
        unit = self.sdk("XComGameState_Unit")
        self.assertIn("FindAbility(name AbilityTemplateName, optional StateObjectReference MatchSourceWeapon", unit)
        self.assertIn("Data.SourceWeaponRef = InventoryItem.GetReference();",
                      unit.split("foreach EquipmentTemplate.Abilities(AbilityName)", 1)[1][:800])
        self.assertIn("Data.SourceWeaponRef = arrData[i].SourceWeaponRef;",
                      unit.split("foreach arrData[i].Template.AdditionalAbilities(AbilityName)", 1)[1][:800])
        self.assertIn("Template.AdditionalAbilities.AddItem('LongWatchShot')",
                      function_body(self.sdk("X2Ability_SharpshooterAbilitySet"), "LongWatch"))
        self.assertIn("Template.Abilities.AddItem('OverwatchShot')", self.sdk("X2Item_DefaultWeapons"))
        self.assertIn("WeaponTemplate.OverwatchActionPoint",
                      function_body(self.sdk("X2Effect_ReserveOverwatchPoints"), "GetReserveType"))

    def test_cache_is_broader_than_player_input(self):
        """Native insertion of each ability record is independent of its input-triggered flag."""
        rules = function_body(self.sdk("X2TacticalGameRuleset"), "UpdateAndAddUnitAbilities")
        self.assertRegex(rules, r"kAbility\.UpdateAbilityAvailability\(kAction\);\s*"
                                r"kUnitCache\.AvailableActions\.AddItem\(kAction\);")
        update = function_body(self.sdk("XComGameState_Ability"), "UpdateAbilityAvailability")
        self.assertLess(update.index("Action.AvailableCode = GatherAbilityTargets"),
                        update.index("Action.bInputTriggered = IsAbilityInputTriggered()"))
