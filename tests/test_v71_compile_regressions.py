"""Guard the UnrealScript expressions rejected by the stock v71 Windows build."""

import re
import unittest

from test_routine_contact_budget_v55 import CLASSES
from test_ui_gating import function_body


class V71CompileRegressionTests(unittest.TestCase):
    """Check stock compiler restrictions that the executable Python fixtures do not enforce."""

    def test_psi_readers_use_addressable_witnesses(self):
        """A const out parameter cannot bind a dynamic array element or its field."""
        body = function_body((CLASSES / "APX_HazardKnowledge.uc").read_text(), "ObserveRecordedDetonationFrame")
        for reader in ("RemovesRecordedPsiEffect", "MatchesRecordedPsiStage", "HasRecordedPsiLink",
                       "DescribeRecordedPsiResults", "DescribeRecordedPsiMoves"):
            with self.subTest(reader=reader):
                arguments, = re.findall(rf"\b{reader}\(([^)]*)\)", body)
                self.assertNotRegex(arguments, r"RecordedDetonations\s*\[")

    def test_damage_reader_uses_addressable_result(self):
        """The damage record passed by reference must be independent of array storage."""
        body = function_body((CLASSES / "APX_MissionRecorder.uc").read_text(), "RecordNativeUnitDamage")
        self.assertRegex(body, r"(\w+)\s*=\s*Target\.DamageResults\[Index\];\s*EmitNativeDamage\(\1,")

    def test_attachment_slot_avoids_standalone_enum_conversion(self):
        """The compiler rejects this literal enum conversion in a string expression."""
        body = function_body((CLASSES / "APX_LegacyUpgradeListener.uc").read_text(), "DescribeUpgradeItem")
        self.assertNotRegex(body, r"(?i)string\s*\(\s*eInvSlot_PrimaryWeapon\s*\)")
