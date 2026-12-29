"""#440. Run the recorder against native inventory, offer and history doubles."""
from copy import copy
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import test_availability_updates_v115 as offers
import test_recorder_native_damage as native
from test_live_unit_stats import UCArray, translate_body
from test_mission_log import LOG
from test_recorder_native_damage import ref, unit
from test_recorder_terminal_limit_v52 import SOURCE, uc_concat
from test_ui_gating import function_body


def bind_recorder(env):
    """Reuse the actual offer emitter and translate UC locals, native calls and strings."""
    env.update(XComGameState_Item=lambda obj: obj if hasattr(obj, "InventorySlot") else None,
               eInvSlot_Unknown="eInvSlot_Unknown", InStr=str.find,
               InventorySlotIsEquipped=lambda slot: slot not in ("eInvSlot_Loot", "eInvSlot_Backpack"),
               IsSupportedPreparation=lambda _: False, DescribeReloadReserve=lambda *_: "",
               RecordAreaTargetPreviews=lambda *_: 0, CountAreaLinks=lambda *_: (0, 0))
    for name, args in (
            ("EquipmentFields", "UnitState,Index"), ("RecordEquipment", "UnitState,Index"),
            ("ActionFields", "UnitState,Kind,Action,TargetIndex,Score,Review=None"),
            ("CandidateAction", "UnitState,Kind,Action,TargetIndex,Score,Review=None"),
            ("PrepareChosenArea", "UnitState,Action,TargetIndex,Score,AimLocation,Locations"),
            ("PrepareChosenAction", "UnitState,Action,TargetIndex,Score,TargetFields='',Review=None"),
            ("ChosenAction", "UnitState,Action,TargetIndex,Score,bAccepted")):
        body = function_body(SOURCE, name)
        body = re.sub(r"class'(?:X2TacticalGameRulesetDataStructures|APX_\w+)'\.static\.", "", body)
        body = body.replace("for (Slot = 0; Slot < Min(48, UnitState.InventoryItems.Length); ++Slot)",
                            "for Slot in range(Min(48,UnitState.InventoryItems.Length))")
        body = re.sub(r"((?:Token|Gear|PreparedChoiceFields)\s*=(?!=)\s*)([^;{}]*\$[^;{}]*);",
                      lambda m: m[1] + uc_concat(m[2]) + ";", body)
        code = f"def {name}({args}):\n    global PreparedChoiceFields\n"
        if name == "ActionFields":
            body = body.replace("CountAreaLinks(UnitState,", "ReleasedAllies, LinkedEnemies = CountAreaLinks(UnitState,")
            code += ("    TargetID = ComboAbilityID = ComboTargetID = ReleasedAllies = LinkedEnemies = 0\n"
                     "    RetainedAttackValue = 0.0\n    bHasAPCombo = False\n"
                     "    MinDamage, MaxDamage = NS(Damage=0), NS(Damage=0)\n")
        env["NS"] = NS
        exec(compile(code + translate_body(native.adapt_uc(body)), f"APX_MissionRecorder.uc:{name}", "exec"), env)


class EquipmentIdentity(unittest.TestCase):
    """Read distinct items, grant identical free-aim offers and consume one."""

    def setUp(self):
        """Start a session with two grenades and armor with no corresponding offer."""
        self.fx = offers.AvailabilityRecording()
        self.fx.setUp()
        self.actor, self.env = self.fx.actor, self.fx.env
        self.objects, self.actions = self.fx.fx.fx.objects, self.fx.actions
        self.actor.InventoryItems = UCArray()
        bind_recorder(self.env)
        self.item(50, "Launcher", "SecondaryWeapon")
        self.item(51, "Frag")
        self.item(52, "Frag")
        self.item(53, "Armor", "Armor")
        self.item(54, "HiddenLoot", "Loot")
        self.item(55, "HiddenPack", "Backpack")
        template = copy(self.fx.fx.fx.tpl)
        template.bUseLaunchedGrenadeEffects = True
        self.actions[:] = [self.fx.additional(201), self.fx.additional(202)]
        for action, ammo in zip(self.actions, (51, 52)):
            action.AvailableTargets.clear()
            action.bFreeAim = True
            ability = self.objects[action.AbilityObjectRef.ObjectID]
            ability.GetMyTemplateName = lambda: "LaunchGrenade"
            ability.GetMyTemplate = lambda: template
            ability.SourceWeapon = ref(50)
            ability.SourceAmmo = ref(ammo)

    def item(self, identity, name, slot="Utility"):
        """Add one inventory reference and its owned item object."""
        self.actor.InventoryItems.append(ref(identity))
        self.objects[identity] = NS(ObjectID=identity, bRemoved=False, bMergedOut=False,
                                    OwnerStateObject=ref(self.actor.ObjectID),
                                    InventorySlot="eInvSlot_" + slot, GetMyTemplate=lambda: True,
                                    GetMyTemplateName=lambda: name)
        return self.objects[identity]

    def equipment(self):
        """Collect only newly published equipment rows."""
        start = len(self.fx.lines)
        self.env["RecordEquipment"](self.actor, 0)
        return [LOG.parse_record(row) for row in self.fx.lines[start:]]

    def test_second_grenade_to_consumed_result(self):
        """Join through the actual APXREC parser after deletion of both item and ability."""
        actor, second = self.actor, self.actions[1]
        gear, = self.equipment()
        self.assertEqual((actor.ObjectID, 42, True, 1),
                         (gear["unit"], gear["history"], gear["complete"], gear["sealed"]))
        self.assertEqual("g/50:eInvSlot_SecondaryWeapon:0:Launcher/51:eInvSlot_Utility:0:Frag"
                         "/52:eInvSlot_Utility:0:Frag/53:eInvSlot_Armor:0:Armor", gear["gear"])
        first, last = self.fx.verify(3)
        self.assertEqual([(201, 50, 51), (202, 50, 52)],
                         [(r["ability_id"], r["source_weapon_id"], r["source_ammo_id"]) for r in (first, last)])
        self.assertTrue(all(r["freeaim"] and r["targets"] == 0 and r["handler"] == "grenade"
                            for r in (first, last)))
        self.env["CandidateAction"](actor, "grenade", second, -1, 32)
        self.env["PrepareChosenArea"](actor, second, -1, 32, NS(X=3, Y=4, Z=5), UCArray())
        del self.objects[52], self.objects[202]
        del actor.InventoryItems[2]
        self.env["ChosenAction"](actor, second, -1, 32, True)
        after, = self.equipment()
        self.assertNotIn("/52:", after["gear"])
        damage = native.NativeDamageRecorderTests()
        damage.setUp()
        damage.uc.update(SessionID=self.env["SessionID"], Sequence=self.env["Sequence"], HistoryCursor=42,
                         LastNativeDamageHistory=42, OwnerPlayerID=actor.GetAssociatedPlayerID())
        source = unit(actor.ObjectID, owner=actor.GetAssociatedPlayerID())
        context = native.NativeContext("ability", actor.ObjectID, extra=[72])
        context.InputContext.AbilityTemplateName = "LaunchGrenade"
        context.InputContext.AbilityRef = ref(202)
        damage.history.put(42, native.NativeContext("other"), (source,))
        damage.history.visibility[42] = [72]
        damage.history.put(43, context, (source,))
        damage.drain()
        session, = offers.analyze(self.fx.lines + damage.logs)["sessions"]
        update, = LOG.AVAILABILITY.iter_updates(session["records"])
        actions = [r for r in session["records"] if r["event"] in ("candidate", "chosen", "result", "result_target")]
        self.assertEqual(["candidate", "chosen", "result", "result_target"], [r["event"] for r in actions])
        self.assertEqual(["LaunchGrenade"]*4, [r["ability"] for r in actions])
        self.assertEqual([202]*4, [r["ability_id"] for r in actions])
        self.assertEqual([52], [r["source_ammo_id"] for r in update["rows"]
                                if r["ability_id"] == actions[1]["ability_id"]])

    def test_reorder_same_offer_rebound_and_gap(self):
        """Changing only the ammo refreshes a row even if the native code stays identical."""
        self.equipment()
        first, second = self.fx.verify(3)
        self.assertEqual([], self.equipment())
        self.fx.verify(0)
        self.actions.reverse()
        self.assertEqual((second, first), tuple(self.fx.verify(1)))
        self.objects[201].SourceAmmo = ref(52)
        self.assertEqual(52, self.fx.verify(2)[1]["source_ammo_id"])
        self.fx.cache.ready = False
        self.fx.observe(self.actor, 0)
        self.fx.cache.ready = True
        self.assertEqual(52, self.fx.verify(3)[1]["source_ammo_id"])
        self.assertEqual(0, LOG.parse_record(self.fx.lines[-3])["base"])

    def test_missing_foreign_loot_and_no_explicit_reference(self):
        """Unknown instances and a non-item ability have different encodings."""
        self.objects[51].OwnerStateObject = ref(2)
        del self.objects[52]
        partial, = self.equipment()
        self.assertFalse(partial["complete"])
        self.assertNotIn("Frag", partial["gear"])
        self.assertEqual([-1, -1], [r["source_ammo_id"] for r in self.fx.verify(3)])
        ability = self.objects[201]
        ability.SourceWeapon = ref(54)
        ability.SourceAmmo = ref(0)
        first = self.fx.verify(2)[0]
        self.assertEqual((-1, -1), (first["source_weapon_id"], first["source_ammo_id"]))
        ability.GetMyTemplate = self.objects[127].GetMyTemplate
        ability.GetMyTemplateName = lambda: "ThrowGrenade"
        ability.SourceWeapon = ref(50)
        first = self.fx.verify(2)[0]
        self.assertEqual((50, 0), (first["source_weapon_id"], first["source_ammo_id"]))
        ability.SourceWeapon = ref(0)
        ability.GetMyTemplateName = lambda: "FreeAction"
        first = self.fx.verify(2)[0]
        self.assertEqual((0, 0), (first["source_weapon_id"], first["source_ammo_id"]))
        ability.OwnerStateObject = ref(99)
        first = self.fx.verify(2)[0]
        self.assertEqual((-1, -1), (first["source_weapon_id"], first["source_ammo_id"]))

    def test_merged_ammo_and_history_refresh(self):
        """Keep the physical duplicate, without treating it as an independent source."""
        self.objects[52].bMergedOut = True
        row, = self.equipment()
        self.assertIn("/52:eInvSlot_Utility:1:Frag", row["gear"])
        self.assertEqual([51, -1], [r["source_ammo_id"] for r in self.fx.verify(3)])
        with patch.object(self.fx.fx.fx.history, "GetCurrentHistoryIndex", return_value=43):
            self.fx.cache.LastUpdateHistoryIndex = 43
            self.assertEqual([-1, -1], [r["source_ammo_id"] for r in self.fx.verify(3)])
            self.assertEqual([], self.equipment())
            self.assertEqual([51, -1], [r["source_ammo_id"] for r in self.fx.verify(3)])
            self.objects[52].bMergedOut = False
            self.assertIn("/52:eInvSlot_Utility:0:Frag", self.equipment()[0]["gear"])
            self.assertEqual(52, self.fx.verify(2)[1]["source_ammo_id"])

    def test_actor_history_and_empty_snapshot(self):
        """Invalidate stale IDs, recover after a missing frame and distinguish an empty inventory."""
        self.equipment()
        self.fx.verify(3)
        with patch.object(self.fx.fx.fx.history, "GetCurrentHistoryIndex", side_effect=[42, 43]):
            gap, = self.equipment()
        self.assertEqual((False, "g", -1), (gap["complete"], gap["gear"], gap["history"]))
        self.assertEqual([-1, -1], [r["source_weapon_id"] for r in self.fx.verify(3)])
        self.assertTrue(self.equipment()[0]["complete"])
        self.assertEqual(50, self.fx.verify(3)[0]["source_weapon_id"])
        with patch.dict(self.env, {"OwnerPlayerID": 3}):
            self.assertEqual([], self.equipment())
        with patch.dict(self.objects, {self.actor.ObjectID: None}):
            self.assertFalse(self.equipment()[0]["complete"])
        self.actor.InventoryItems.clear()
        empty, = self.equipment()
        self.assertEqual((True, "g"), (empty["complete"], empty["gear"]))
        self.assertEqual([], self.equipment())

    def test_bounded_and_sealed(self):
        """Reject ambiguous names and never silently convert truncation to a complete list."""
        self.actor.InventoryItems.clear()
        for i in range(49):
            self.item(300+i, "Loot", "Loot")
        self.objects[348].InventorySlot = "eInvSlot_Armor"
        row, = self.equipment()
        self.assertEqual((False, "g"), (row["complete"], row["gear"]))
        self.actor.InventoryItems.clear()
        for i, bad in enumerate(("A/B", "A:B", "A|injected=1", "A\nB", "A"*620)):
            self.item(400+i, bad)
        self.item(500, "Real")
        for i in range(35):
            self.item(600+i, "B"*13)
        row, = self.equipment()
        self.assertFalse(row["complete"])
        self.assertTrue(row["gear"].startswith("g/500:eInvSlot_Utility:0:Real/"))
        self.assertLessEqual(len(row["gear"]), 600)
        self.assertLess(len(self.fx.lines[-1]), 900)
        self.assertNotIn("injected", row)
        self.assertEqual([], self.equipment())
        self.env.update(MaxRecords=100, Sequence=90)
        self.actor.InventoryItems.clear()
        self.equipment()
        self.assertTrue(self.env["bLimitReported"])
        self.assertEqual(91, self.env["Sequence"])
        self.assertIn("Real", self.fx.units[0].EquipmentSnapshot)

    def test_direct_and_foreign(self):
        """Keep own direct choices and redact missing, foreign and invisible source IDs."""
        self.equipment()
        action = self.fx.fx.overwatch
        self.fx.fx.fx.tpl.AbilityToHitCalc = None
        self.env["CandidateAction"](self.actor, "combat", action, 0, 3)
        self.env["PrepareChosenAction"](self.actor, action, 0, 3)
        self.env["ChosenAction"](self.actor, action, 0, 3, False)
        self.assertEqual([127, 127], [LOG.parse_record(row)["ability_id"] for row in self.fx.lines[-2:]])
        self.objects[127].OwnerStateObject = ref(8)
        self.env["CandidateAction"](self.actor, "combat", action, 0, 3)
        self.assertNotIn("ability_id", LOG.parse_record(self.fx.lines[-1]))
        damage = native.NativeDamageRecorderTests()
        damage.setUp()
        for index, source in enumerate((2, 9, 8, 2), 11):
            context = native.NativeContext("ability", source, 3, [3])
            if index == 14:
                context.InputContext.AbilityRef = ref(0)
            damage.history.visibility[index] = [9]
            damage.history.put(index, context, (unit(3),))
        rows = [r for r in damage.drain() if r["event"] in ("result", "result_target")]
        self.assertEqual([42, 42] + [None]*6, [r.get("ability_id") for r in rows])
