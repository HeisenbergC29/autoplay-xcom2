"""#154: execute the actual native rescue reader and phase diagnostic.

The history and its public mission objective/counter state are controlled
fixtures. No hidden unit, localized text, native timer or game simulation.
"""
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import re
import unittest

from test_live_unit_stats import UCArray, translate_body
from test_ui_gating import function_body

ROOT = Path(__file__).resolve().parents[1]
CLASSES = ROOT / "AutoplayXCom2/Src/AutoplayXCom2/Classes"
SOURCE = CLASSES / "APX_CivilianRescueKnowledge.uc"
RECORDER = CLASSES / "APX_MissionRecorder.uc"

IMAGES = {
    "ObjectivesListCounter_Civilians_Rescued": "img:///UILibrary_Common.objectives_civilian_rescued",
    "ObjectivesListCounter_Civilians_Available": "img:///UILibrary_Common.objectives_civilian_available",
    "ObjectivesListCounter_Civilians_Dead": "img:///UILibrary_Common.objectives_civilian_dead",
}


def objective(name="Rescue", required=True, completed=False):
    """Native mission objective metadata, independent of presentation."""
    return NS(ObjectiveName=name, bIsStrategyObjective=required,
              bIsTacticalObjective=False, bIsTriadObjective=required,
              bCompleted=completed)


def battle(mission_type="ChallengeTerrorPoliceStation", family="ChallengeTerror",
           targets=True, objectives=None, aborted=False):
    """Native BattleData fixture; neither map name nor UI strings infer quota."""
    if objectives is None:
        objectives = [objective("Sweep", False), objective()]
    return NS(bMissionAborted=aborted, MapData=NS(ActiveMission=NS(
        sType=mission_type, MissionFamily=family, CiviliansAreAlienTargets=targets,
        MissionObjectives=UCArray(objectives))))


def counter(mission_type="ChallengeTerrorPoliceStation", required=6, have=2,
            available=8, lost=3, **overrides):
    """Populate the actual public counter fields from the stock saved structure."""
    fields = dict(MissionType=mission_type, DisplayLabel="CounterLabel",
                  HideInTactical=False, GPObjective=False, bIsDarkEvent=False,
                  CounterHaveImage=IMAGES["ObjectivesListCounter_Civilians_Rescued"],
                  CounterAvailableImage=IMAGES["ObjectivesListCounter_Civilians_Available"],
                  CounterLostImage=IMAGES["ObjectivesListCounter_Civilians_Dead"],
                  CounterHaveMin=required, CounterHaveAmount=have,
                  CounterAvailableAmount=available, CounterLostAmount=lost,
                  ShowCompleted=False, ShowFailed=False, Timer=-1)
    fields.update(overrides)
    return NS(**fields)


def objective_list(*rows):
    """Current native ObjectivesList state, not a Scaleform widget."""
    return NS(ObjectiveDisplayInfos=UCArray(rows))


class History:
    """Explicit current-epoch state iterator with read tracking."""
    def __init__(self):
        """Install one native battle and one mission counter."""
        self.index = 42
        self.battles = [battle()]
        self.lists = [objective_list(counter())]
        self.reads = []
        self.after_list = lambda: None

    def GetCurrentHistoryIndex(self):
        """Return the controlled current history index."""
        return self.index

    def iterate(self, cls):
        """Yield only supported native state objects and track every read."""
        self.reads.append(cls)
        if cls == "battle":
            yield from self.battles
        elif cls == "list":
            yield from self.lists
            self.after_list()
        else:
            raise AssertionError("Unexpected history class: " + cls)


def compile_actual(name, args, body, env):
    """Translate only this reader's real UC statements and scalar out boundaries."""
    body = body.replace("for (Index = 0; Index < BattleData.MapData.ActiveMission.MissionObjectives.Length; ++Index)",
                        "for Index in range(BattleData.MapData.ActiveMission.MissionObjectives.Length)")
    body = body.replace("local int Index, Matches, Phase;", "Matches = 0; Phase = 0;")
    body = body.replace("local int Matches;", "Matches = 0;")
    body = body.replace("local XComGameState_BattleData BattleData, CandidateBattle;", "BattleData = none;")
    body = body.replace("local XComGameState_ObjectivesList ObjectiveList, CandidateList;", "ObjectiveList = none;")
    body = body.replace("foreach History.IterateByClassType(class'XComGameState_BattleData', CandidateBattle)",
                        'for CandidateBattle in History.iterate("battle")')
    body = body.replace("foreach History.IterateByClassType(class'XComGameState_ObjectivesList', CandidateList)",
                        'for CandidateList in History.iterate("list")')
    body = body.replace("class'XComGameState_ObjectivesList'.const.CounterDisplayLabel", '"CounterLabel"')
    body = re.sub(r"class'UIUtilities_Image'\.const\.(\w+)", r"IMAGES['\1']", body)
    body = re.sub(r"\+\+(\w+);", r"\1 += 1;", body)
    body = body.replace("class'APX_CivilianRescueKnowledge'.static.DescribeRescuePressure",
                        "DescribeRescuePressure")
    body = re.sub(r"\bbRead = ReadCivilianCounter\((.*?)\);",
                  r"bRead, Required, Rescued, Available, Lost, Remaining, Reason = ReadCivilianCounter(\1);",
                  body, flags=re.S)
    body = re.sub(r"\bPressureStatus = ReadRescuePressure\((.*?)\);",
                  r"PressureStatus, ObjectivePhase, Required, Rescued, Available, Lost, Remaining, Reason = ReadRescuePressure(\1);",
                  body, flags=re.S)
    if name == "DescribeRescuePressure":
        body = "ObjectivePhase = Required = Rescued = Available = Lost = Remaining = -1; Reason = \"\";" + body

    def concat(match):
        """Use actual UC concatenation and preserve diagnostic field ordering."""
        parts = re.split(r"\s*\$\s*", match[2])
        return match[1] + " + ".join("str(" + p + ")" for p in parts) + ";"

    body = re.sub(r"(return\s+)([^;]*\$[^;]*);", concat, body)
    # Native Emit call takes a concatenation as its second argument.
    body = re.sub(r'(Emit\("phase",\s*)(.*?)(\);\s*)',
                  lambda m: m[1] + " + ".join("str(" + p + ")" for p in re.split(r"\s*\$\s*", m[2])) + m[3],
                  body, flags=re.S)
    code = "def " + name + "(" + args + "):\n" + translate_body(body)
    namespace = dict(env, UCArray=UCArray, IMAGES=IMAGES, Max=max)
    exec(compile(code, name, "exec"), namespace)
    return namespace[name]


class CivilianRescuePressureTests(unittest.TestCase):
    """Exercise all native reader methods through production bodies."""
    def setUp(self):
        """Compile real helper methods against one explicit native history."""
        self.history = History()
        self.source = SOURCE.read_text(encoding="utf-8-sig")
        self.helpers = {}
        self.bind("RescueObjectivePhase", "BattleData")
        self.bind("IsCivilianCounter", "Info,MissionType")
        self.bind("RemainingRescues", "Required,Rescued")
        self.bind("ReadCivilianCounter", "ObjectiveList,MissionType,Required,Rescued,Available,Lost,Remaining,Reason",
                  (("return false;", "return (false,Required,Rescued,Available,Lost,Remaining,Reason);"),
                   ("return true;", "return (true,Required,Rescued,Available,Lost,Remaining,Reason);")))
        self.bind("ReadRescuePressure", "History,HistoryIndex,ObjectivePhase,Required,Rescued,Available,Lost,Remaining,Reason",
                  tuple(("return " + str(status) + ";",
                         "return (" + str(status) + ",ObjectivePhase,Required,Rescued,Available,Lost,Remaining,Reason);")
                        for status in (-1, 0, 1)))
        self.bind("DescribeRescuePressure", "History,HistoryIndex")

    def bind(self, name, args, replacements=()):
        """Bind each actual body and adapt only its scalar out parameters."""
        body = function_body(self.source, name)
        for old, new in replacements:
            self.assertIn(old, body)
            body = body.replace(old, new)
        self.helpers[name] = compile_actual(name, args, body,
                                            dict(self.helpers, XCOMHISTORY=self.history))

    def read(self, index=None, history=None):
        """Invoke the normal public entry with deliberately prefilled out fields."""
        return self.helpers["ReadRescuePressure"](
            self.history if history is None else history,
            self.history.index if index is None else index,
            99, 99, 99, 99, 99, 99, "old")

    def test_native_objective_phase(self):
        """Open/completed required objective and unsupported/malformed missions."""
        phase = self.helpers["RescueObjectivePhase"]
        self.assertEqual(1, phase(battle()))
        self.assertEqual(2, phase(battle(objectives=[objective(completed=True)])))
        for item in (None, battle(aborted=True), battle(mission_type=""),
                     battle(targets=False), battle(objectives=[]),
                     battle(objectives=[objective("Sweep")]),
                     battle(objectives=[objective(required=False)]),
                     battle(objectives=[objective(), objective(completed=True)]),
                     battle(objectives=[objective()]*65),
                     battle(family="Terror"), battle(family="ChosenRetaliation"),
                     battle(family="RescueVIP", targets=False)):
            self.assertEqual(-1, phase(item))
        self.assertEqual(0, phase(battle(family="Sabotage", targets=False,
                                       objectives=[objective("PlantBomb")])))

    def test_counter_identity_uses_saved_label_and_all_images(self):
        """Reject timers, evidence, hidden lines, debug rows and stale mission IDs."""
        identify = self.helpers["IsCivilianCounter"]
        mission = "ChallengeTerrorPoliceStation"
        self.assertTrue(identify(counter(), mission))
        for overrides in (dict(DisplayLabel="Save six civilians"),
                          dict(CounterHaveImage="evidence"),
                          dict(CounterAvailableImage="crate"),
                          dict(CounterLostImage="unknown"),
                          dict(HideInTactical=True), dict(GPObjective=True),
                          dict(bIsDarkEvent=True), dict(MissionType=""),
                          dict(MissionType="ChallengeTerrorBar")):
            self.assertFalse(identify(counter(**overrides), mission), overrides)
        self.assertFalse(identify(counter(), ""))

    def test_remaining_is_numeric_not_assumed_threshold(self):
        """Validate missing, reached, exceeded and non-six required values."""
        count = self.helpers["RemainingRescues"]
        for required, have, remaining in ((6, 2, 4), (9, 2, 7), (6, 6, 0),
                                         (6, 8, 0), (1, 0, 1),
                                         (0, 0, -1), (-1, 2, -1), (6, -1, -1)):
            self.assertEqual(remaining, count(required, have))

    def test_read_counter_rejects_ambiguous_or_invalid(self):
        """One current counter required; absent optional quantities stay unknown."""
        read = self.helpers["ReadCivilianCounter"]
        mission = "ChallengeTerrorPoliceStation"
        for state, reason in ((None, "counter_unavailable"),
                              (objective_list(), "counter_unavailable"),
                              (objective_list(counter(), counter()), "counter_ambiguous"),
                              (objective_list(*([counter()]*129)), "counter_unavailable"),
                              (objective_list(counter(ShowFailed=True)), "counter_conflicting_display"),
                              (objective_list(counter(ShowCompleted=True)), "counter_conflicting_display"),
                              (objective_list(counter(required=0)), "counter_invalid_counts"),
                              (objective_list(counter(have=-1)), "counter_invalid_counts")):
            self.assertEqual((False, -1, -1, -1, -1, -1, reason),
                             read(state, mission, 99, 99, 99, 99, 99, "old"))
        state = objective_list(counter(DisplayLabel="Timer", Timer=4),
                               counter(required=9, have=1, available=-1, lost=-2))
        self.assertEqual((True, 9, 1, -1, -1, 8, "native_counter"),
                         read(state, mission, 99, 99, 99, 99, 99, "old"))

    def test_normal_entry_reads_family_not_map_name(self):
        """Police Station, Bar and Coastal Radio use the same loaded mission contract."""
        for mission in ("ChallengeTerrorPoliceStation", "ChallengeTerrorBar",
                        "ChallengeTerrorCoastalRadio", "RenamedChallengeTerror"):
            self.history.battles = [battle(mission_type=mission)]
            self.history.lists = [objective_list(counter(mission, required=7, have=2))]
            self.history.reads.clear()
            self.assertEqual((1, 1, 7, 2, 8, 3, 5, "quota_unmet_native_pending"), self.read())
            self.assertEqual(["battle", "list"], self.history.reads)

    def test_completed_quota_reached_and_ordinary_timer(self):
        """Completion is native; quota met does not forge bCompleted or read a timer."""
        self.history.lists = [objective_list(counter(have=6))]
        self.assertEqual((0, 1, 6, 6, 8, 3, 0, "quota_met_native_pending"), self.read())
        self.assertFalse(self.history.battles[0].MapData.ActiveMission.MissionObjectives[1].bCompleted)
        self.history.battles = [battle(objectives=[objective(completed=True)])]
        self.history.reads.clear()
        self.history.lists = []
        self.assertEqual((0, 2, -1, -1, -1, -1, -1, "native_completed"), self.read())
        self.assertEqual(["battle"], self.history.reads)
        self.history.battles = [battle(mission_type="SabotageCC", family="Sabotage",
                                       targets=False, objectives=[objective("PlantBomb")])]
        self.history.lists = [objective_list(counter(DisplayLabel="Timer", Timer=3))]
        self.history.reads.clear()
        self.assertEqual((0, 0, -1, -1, -1, -1, -1, "no_supported_rescue"), self.read())
        self.assertEqual(["battle"], self.history.reads)

    def test_pending_without_counter_is_unknown(self):
        """Do not convert missing, ambiguous or stale current counter to absence."""
        for lists, reason in (([], "counter_unavailable"),
                              ([objective_list(counter("OldMission"))], "counter_unavailable"),
                              ([objective_list(counter()), objective_list(counter())],
                               "counter_list_ambiguous"),
                              ([objective_list(counter(), counter())], "counter_ambiguous")):
            self.history.lists = lists
            self.assertEqual((-1, 1, -1, -1, -1, -1, -1, reason), self.read())
        self.history.battles = [battle(family="Terror")]
        self.assertEqual((-1, -1, -1, -1, -1, -1, -1, "objective_unknown"), self.read())
        self.history.battles = [battle(), battle()]
        self.assertEqual((-1, -1, -1, -1, -1, -1, -1, "battle_ambiguous"), self.read())
        self.history.battles = []
        self.assertEqual((-1, -1, -1, -1, -1, -1, -1, "battle_unavailable"), self.read())

    def test_current_history_and_no_cache(self):
        """Reject foreign/stale reads, clear outputs on history changes and reread current state."""
        self.assertEqual((-1, -1, -1, -1, -1, -1, -1, "history_unavailable"), self.read(index=41))
        self.assertEqual((-1, -1, -1, -1, -1, -1, -1, "history_unavailable"), self.read(history=History()))
        self.assertEqual([], self.history.reads)
        self.assertEqual(4, self.read()[6])
        self.history.index += 1
        self.history.lists = [objective_list(counter(have=4))]
        self.assertEqual(2, self.read()[6])
        self.history.after_list = lambda: setattr(self.history, "index", self.history.index+1)
        self.assertEqual((-1, -1, -1, -1, -1, -1, -1, "history_changed"), self.read())

    def test_phase_record_uses_real_reader_without_another_event(self):
        """E2E: normal reader, actual existing phase emission, and unchanged cadence."""
        source = RECORDER.read_text(encoding="utf-8-sig")
        observe = function_body(source, "Observe")
        start = observe.index("if (PhaseState != LastPhase)")
        end = observe.index("foreach", start)
        body = observe[start:end] + "return LastPhase;"
        emit = Mock()
        describe = Mock(side_effect=self.helpers["DescribeRescuePressure"])
        run = compile_actual("Phase", "PhaseState,LastPhase,RecordedHistory,HistoryCursor",
                             body, dict(Emit=emit, DescribeRescuePressure=describe))
        phase = "|phase=active|turn=5|active_team=eTeam_XCom"
        result = run(phase, "", self.history, 40)
        self.assertEqual(phase, result)
        expected = phase + "|history=42|history_drained=40|rescue_pressure=1|rescue_phase=1|rescue_required=6|rescue_have=2|rescue_available=8|rescue_lost=3|rescue_remaining=4|rescue_reason=quota_unmet_native_pending"
        emit.assert_called_once_with("phase", expected)
        describe.assert_called_once_with(self.history, 42)
        self.assertEqual(result, run(phase, result, self.history, 40))
        self.assertEqual(1, emit.call_count)
        self.assertEqual(1, describe.call_count)
        self.history.index += 1
        self.history.lists = [objective_list(counter(have=6))]
        next_phase = phase.replace("turn=5", "turn=6")
        self.assertEqual(next_phase, run(next_phase, result, self.history, 42))
        self.assertEqual(2, emit.call_count)
        self.assertIn("|rescue_pressure=0|rescue_phase=1|", emit.call_args.args[1])
        self.assertIn("|rescue_remaining=0|rescue_reason=quota_met_native_pending", emit.call_args.args[1])

    def test_observer_has_no_tactical_consumer_or_state_mutation(self):
        """Guard the read-only scope and exclude unit/timer/activation dependencies."""
        for token in ("XComGameState_Unit", "UITimer", "GetAllVisibleEnemies", "GetNumCiviliansKilled",
                      "ModifyStateObject(", "SubmitGameState(", "DisplayLabelTo", "SetObjectiveDisplay("):
            self.assertNotIn(token, self.source)
        for path in CLASSES.glob("*.uc"):
            if path not in (SOURCE, RECORDER):
                self.assertNotIn("APX_CivilianRescueKnowledge", path.read_text(encoding="utf-8-sig"))
        self.assertEqual(1, RECORDER.read_text(encoding="utf-8-sig").count(
            "class'APX_CivilianRescueKnowledge'.static.DescribeRescuePressure("))


if __name__ == "__main__":
    unittest.main()
