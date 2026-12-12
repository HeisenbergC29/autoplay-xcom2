"""Verify blast and initiating action evidence independently in mission reports."""

import unittest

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
