"""Execute the second-contact and committed-alert paths against independent SDK observations."""
from types import SimpleNamespace as NS
import re
import unittest

from test_melee_additional_contact import CONTACT, ContactFixture, Tile, UnitFixture
from test_routine_contact_budget_v55 import compile_fragment
from test_ui_gating import function_body


class SecondContact(unittest.TestCase):
    """Reuse the reciprocal native group and ray fixtures used for melee."""

    def setUp(self):
        """Reproduce D6 with an unseen mobile detector beyond current sight."""
        fx = self.fx = ContactFixture(UnitFixture(1, "Soldier"), UnitFixture(10, "Target", 9, "Alien"),
                                     [Tile(27, 16, 5), Tile(27, 15, 5), Tile(26, 13, 5)])
        fx.detector.TileLocation = Tile(46, 6, 1)
        fx.detector.GetVisibilityRadius.return_value = 27
        fx.rays[fx.path[-1]] = (True, (21.3073 * 96) ** 2)
        self.stats = {"alert": 0, "mobility": 12}
        fx.detector.GetCurrentStat = self.stats.get
        fx.soldier.GetCurrentStat = lambda key: 5
        env = dict(vars(fx.uc), eStat_HP="hp", eStat_Mobility="mobility", eStat_AlertLevel="alert",
                   ALERT_LEVEL_RED=2, FMax=max)
        env["METERSTOUNITS"] = lambda meters: meters * 64
        source = CONTACT.read_text()
        body = function_body(source, "SecondContactRay").replace(
            "if (!`XWORLD.CanSeeTileToTile(Detector.TileLocation, Tile, Visibility)",
            "Seen, Visibility = XWORLD.CanSeeTileToTile(Detector.TileLocation, Tile); if (!Seen")
        body = re.sub(r"return ([^;]+);", r"return (\1, RemainingLOS);", body)
        self.ray = env["SecondContactRay"] = compile_fragment(
            "SecondContactRay", "Detector,Tile,bAllowApproach,RemainingLOS", body, env)
        body = function_body(source, "ScoreSecondContact").replace(
            "class'APX_FullIntel'.default.", "FullIntel.").replace(
            "for (Step = 1; Step < Path.Length; ++Step)", "for Step in range(1, Path.Length)").replace(
            "CollectNewMeleeDetectors(Soldier,", "RemainingDetectors,RemainingLOS,Evidence = CollectNewMeleeDetectors(Soldier,").replace(
            "Exposure = SecondContactRay", "Exposure, RemainingLOS = SecondContactRay").replace(
            "true, RemainingLOS) > 0", "true, RemainingLOS)[0] > 0")
        body = re.sub(r"return ([^;]+);", r"return (\1, Detail);", body)
        self.score = compile_fragment("ScoreSecondContact",
            "Soldier,Path,Score,bUrgent,KnownUnits,VisibleEnemies,ObservedUnits,HistoryIndex,RemainingDetectors,RemainingTiles,RemainingLOS,Evidence=''",
            body, env)

    def evaluate(self, urgent=False, rays=20):
        """Rank the movement alongside the already legal reaction reserve."""
        f = self.fx
        return self.score(f.soldier, f.path, 24.4917, urgent, f.known, f.visible, f.observed, 37, 64, 32, rays)

    def test_mobile_projection_and_native_sight(self):
        """A potential approach only competes at the endpoint."""
        f = self.fx
        self.assertEqual(self.ray(f.detector, f.path[-1], False, 2), (0, 1))
        self.assertEqual(self.ray(f.detector, f.path[-1], True, 2), (1, 1))
        f.rays[f.path[1]] = (True, 1700 ** 2)
        self.assertEqual(self.ray(f.detector, f.path[1], False, 1), (2, 0))
        self.assertIn("step=1 sight_or_approach=2", self.evaluate()[1])

    def test_d6_priority_and_second_group_arrival(self):
        """Red alert, prior observation, shared exposure and urgency remove this surcharge."""
        score, detail = self.evaluate()
        self.assertLess(score, 5.0)
        self.assertIn("group=42 detector=25 step=2 sight_or_approach=1", detail)
        self.assertEqual(self.evaluate(True), (24.4917, ""))
        self.assertEqual(self.evaluate(rays=2), (24.4917, ""))
        self.fx.rays[self.fx.path[0]] = (True, (20.9762 * 96) ** 2)
        self.assertEqual(self.evaluate(), (24.4917, ""))
        self.fx.rays.pop(self.fx.path[0])
        self.stats["alert"] = 2
        self.assertEqual(self.evaluate(), (24.4917, ""))
        self.stats["alert"] = 0
        self.fx.observed.append(25)
        self.assertEqual(self.evaluate(), (24.4917, ""))

    def test_first_script_and_sight_report_preserve_ambiguity(self):
        """An alert delivered by script may have no source. Suppress unchanged cause."""
        source = CONTACT.with_name("APX_MissionRecorder.uc").read_text()
        body = function_body(source, "RecordAlertFrame").replace(
            "class'APX_FullIntel'.default.", "FullIntel.").replace(
            "foreach Frame.IterateByClassType(class'XComGameState_AIUnitData', Observer)", "foreach Frame.actors(Observer)").replace(
            "for (Index = 0; Index < Min(Observer.GetAlertCount(), 32); ++Index)", "for Index in range(min(Observer.GetAlertCount(), 32))")
        body = re.sub(r'Emit\("red_alert_evidence", (.*?);', r'{ Detail = \1; Emit("red_alert_evidence", Detail); }',
                      body.replace('Frame.HistoryIndex));', 'Frame.HistoryIndex);'), flags=re.S)
        rows = []
        previous = NS(RedAlertCause="none")
        subject = NS(ObjectID=1, IsIncapacitated=lambda: True, IsUnconscious=lambda: True, bRemoved=False)
        history = NS(GetGameStateForObjectID=lambda key, mode, frame: subject if frame == 250 else None)
        fields = compile_fragment("AlertSourceFields", "SourceID,AnalyzedIndex,FrameIndex",
            function_body(source, "AlertSourceFields"), dict(RecordedHistory=history,
                XComGameState_Unit=lambda unit: unit, eReturnType_Reference=0, string=str))
        self.assertEqual("", fields(1, 250, 249))
        self.assertEqual("", fields(3, 250, 251))
        record = compile_fragment("RecordAlertFrame", "Frame,BeforeIndex", body,
            dict(FullIntel=self.fx.full_intel, bLimitReported=False, eAC_None="none", eReturnType_Reference=0,
                 XComGameState_AIUnitData=lambda obj: obj, RecordedHistory=NS(GetGameStateForObjectID=lambda *args: previous),
                 AlertSourceFields=fields, Emit=lambda *row: rows.append(row)))
        entries = [NS(AlertCause=c, AlertSourceUnitID=u, HistoryIndex=h)
                   for c, u, h in [("script", 0, 245), ("seen", 1, 250)]]
        actors = [NS(ObjectID=i, m_iUnitObjectID=i+10, RedAlertCause=c, GetAlertCount=lambda: 2,
                     GetAlertData=entries.__getitem__) for i, c in enumerate(("script", "seen"))]
        frame = NS(HistoryIndex=253, actors=actors)
        record(frame, 252)
        self.assertEqual(len(rows), 4)
        self.assertIn("|observer=10|cause=script", rows[0][1])
        self.assertIn("|source=0|analyzed_history=245", rows[1][1])
        self.assertIn("|source=1|analyzed_history=250", rows[3][1])
        self.assertIn("|source_unconscious=True", rows[3][1])
        self.assertNotIn("source_unconscious", rows[1][1])
        previous.RedAlertCause = "seen"
        record(NS(HistoryIndex=254, actors=actors[1:]), 253)
        self.assertEqual(len(rows), 4)
