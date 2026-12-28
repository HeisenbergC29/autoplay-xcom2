"""#127: execute real recorder lifecycle branches on explicit SDK test doubles.

The restricted translator is test-only; the history/score APIs are mocked.
ZIP tests run the real analyzer but do not simulate native WOTC gameplay.
"""
from decision_flow import decision_flow
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from test_live_unit_stats import translate_body
from test_mission_score import SOURCE as SCORE_SOURCE, compile_ladder_starting_points
from test_ui_gating import function_body
from test_revealed_shooter_tactics_e2e_v45 import run_synthetic_bundle
from test_game_scoring import SCORING
from test_routine_contact_budget_v55 import compile_fragment

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_MissionRecorder.uc").read_text(
    encoding="utf-8-sig")
STATE = ("Decision,PreparedChoiceFields,PreparedMoveUnitID,PendingMoveDecision,PendingMoveFields,"
         "PendingNotificationIndex,ConfirmedFrame,bStarted,bFinished,bLimitReported,bDamageLimitReached,bRecordingEpochInvalid,Sequence,"
         "RecordedHistory,LastObservedMissionHistory,bEndPending,LastEndHistory,HistoryCursor,"
         "CurrentContextIssue,FirstContextFields,ContextObservedHistory,SessionID,OwnerPlayerID,"
         "RecordingStartHistory,RecordedStartStateIndex,RecordedBattleID,RecordedMissionType,"
         "RecordedStartFrame,RecordedRules,LastNativeDamageHistory,LastPsiGap,"
         "bTerminalScoreWritten,bHasLadderScore,RecordedLadderID,RecordedLadderIndex,RecordedLadderRung,"
         "NativeScoreProbe,LastGameScore,bWaitingForTerminalScore,TerminalScoreElapsed,UntilTerminalScoreProbe")


def uc_concat(expression):
    """Preserve the actual UC field order while converting scalar types to text."""
    return "Join(" + ",".join(expression.split("$")) + ")"


def compile_lifecycle(environment):
    """Run the actual recorder lifecycle and score paths against the supplied native doubles."""
    namespace = dict(Min=min, bDamageLimitReached=False, bRecordingEpochInvalid=False, bTerminalScoreWritten=False,
                     PreparedMoveUnitID=0, PendingMoveDecision=0, PendingMoveFields="", PreparedChoiceFields="",
                     ConfirmedFrame=None, PendingNotificationIndex=-1, RecordedRules=None,
                     RecordedStartFrame=None, eInterruptionStatus_Interrupt="eInterruptionStatus_Interrupt",
                     FirstContextFields="", CurrentContextIssue="", ContextObservedHistory=0,
                     bWaitingForTerminalScore=False, TerminalScoreElapsed=0.0, UntilTerminalScoreProbe=0.0,
                     TerminalScoreWaitSeconds=30.0, TerminalScoreProbeSeconds=0.5, FMax=max, INDEX_NONE=-1)
    namespace.update(environment)
    specs = (
        ("DetailLimit", ""),
        ("ReportDetailLimit", ""),
        ("EmitDamage", "EventName,HistoryIndex,Fields"),
        ("Emit", "EventName,Fields,bTerminal=False,OriginalDecision=0"),
        ("WriteRecord", "EventName,Fields,OriginalDecision=0"),
        ("FlushMoveReceipt", ""),
        ("BeginDecision", ""),
        ("PrepareChosenMove", "UnitState,Path,Score"),
        ("ChosenMove", "UnitState,Path,Score,bAccepted,MovePlanner,ContactEvidence=''"),
        ("EmitTerminalScore", "Fields"),
        ("MatchesRecordedLadder", "Ladder"),
        ("RecordGameScore", "Phase"),
        ("RecordTerminalGameScore", "bNativeTacticalEnd,BattleData,NativeEndIndex"),
        ("Start", "PlayerID"),
        ("RecordingEpochMismatch", "StartStateIndex,CurrentStartStateIndex,"
                                   "MinimumHistory,CurrentHistory,BattleID,CurrentBattleID"),
        ("NoteRecordingIssue", "Cause,ObservedIndex,bInvalid"),
        ("HasRecordingHistory", ""),
        ("RecordingContextFields", ""),
        ("CloseLostRecording", ""),
        ("DeferRecordingClose", "Reason"),
        ("MatchesRecordingFrame", "FrameIndex,Expected,CurrentHistory,Failure"),
        ("StableRecordingHead", "CurrentHistory"),
        ("IsRecordingMission", "bAllowTerminal=False,Notification=None"),
        ("AwaitingTerminalScore", ""),
        ("TerminalScoreProbeDue", "Reason,DeltaTime"),
        ("Finish", "Reason,DeltaTime=0.0"),
    )
    for name, args in specs:
        body = function_body(SOURCE, name)
        if name == "Start":
            body = re.sub(r"GetSystemTime\((.*?)\);", r"\1 = GetSystemTime();", body)
            body = re.sub(r"class'APX_\w+'\.default\.(\w+)", r"Defaults.\1", body)
            body = re.sub(r"SessionID = ([^;]+);", lambda m: "SessionID = " + uc_concat(m[1]) + ";", body)
        body = body.replace("Ceiling / 10", "int(Ceiling / 10)")
        body = re.sub(r'WriteRecord\("(limit|damage_history_gap)",\s*([^;]+)\);',
                      lambda m: 'WriteRecord("' + m[1] + '",' + uc_concat(m[2]) + ');', body)
        body = body.replace("++Sequence", "Sequence += 1")
        body = body.replace("local string ContactFields;", 'ContactFields = "";')
        body = body.replace("local string Unverified;", 'Unverified = "";')
        body = body.replace('PendingMoveFields $= ', 'PendingMoveFields += ')
        body = body.replace("class'XComGameState_BattleData'", "'XComGameState_BattleData'")
        body = body.replace("class'XComGameState_LadderProgress'", "'XComGameState_LadderProgress'")
        body = body.replace("class'APX_MissionScore'.static.", "MissionScore.")
        body = body.replace("new(self) class'APX_MissionScore'", "NewNativeScoreProbe()")
        body = body.replace("local bool bPointsKnown;", "bPointsKnown = false;")
        body = body.replace("local string Fields, ReadStatus, Settlement;", 'Settlement = "";')
        body = body.replace("local int StartingPoints, HistoryIndex;", "StartingPoints = 0;")
        body = body.replace("bPointsKnown = MissionScore.ReadLadderStartingPoints(",
                            "bPointsKnown, StartingPoints = MissionScore.ReadLadderStartingPoints(")
        body = body.replace("bPointsKnown = NativeScoreProbe.ReadNativeMissionPoints(MissionPoints)",
                            "bPointsKnown, MissionPoints = NativeScoreProbe.ReadNativeMissionPoints()")
        body = re.sub(r'(\bFields)\s*\$=\s*([^;]+);',
                      lambda m: m[1]+" = "+uc_concat(m[1]+" $ "+m[2])+";", body)
        body = re.sub(r'(\b(?:Fields|Settlement|FirstContextFields|Unverified|PreparedChoiceFields|ContactFields|PendingMoveFields)\s*=(?!=)\s*)([^;{}]*\$[^;{}]*);',
                      lambda m: m[1]+uc_concat(m[2])+";", body)
        body = re.sub(r'return\s+([^;{}]*\$[^;{}]*);',
                      lambda m: 'return ' + uc_concat(m[1]) + ';', body)
        body = re.sub(r'EmitTerminalScore\(([^;]+)\);',
                      lambda m: 'EmitTerminalScore('+uc_concat(m[1])+');', body)
        body = body.replace('BattleData.bLocalPlayerWon ? "win" : "loss"',
                            '("win" if BattleData.bLocalPlayerWon else "loss")')
        body = re.sub(r"\x60log\((.*?),\s*true,\s*'AutoplayXCom2'\);",
                      lambda m: "Log(" + uc_concat(m[1]) + ");", body, flags=re.S)
        body = re.sub(r'Emit\("([^"]+)",\s*(.*?)(,\s*(?:true|false, PendingMoveDecision))?\);',
                      lambda m: 'Emit("' + m[1] + '",' + uc_concat(m[2])
                      + (m[3] or "") + ");", body, flags=re.S)
        code = f"def {name}({args}):\n    global {STATE}\n" + translate_body(body)
        exec(compile(code, f"APX_MissionRecorder.uc:{name}", "exec"), namespace)
    return namespace


class History:
    """Fixture with mutable native epoch, cursor and winner evidence."""

    def __init__(self):
        """Install one battle with no authoritative winner yet."""
        self.start = 2
        self.start_frame = object()
        self.index = 10
        self.native_end_index = None
        self.end_rule = "TacticalGameEnd"
        self.end_battle = None
        self.battle = SimpleNamespace(
            ObjectID=8, MapData=SimpleNamespace(ActiveMission=SimpleNamespace(sType="Test")),
            VictoriousPlayer=SimpleNamespace(ObjectID=0), bLocalPlayerWon=False)
        self.ladder = SimpleNamespace(ObjectID=20, LadderIndex=1, LadderRung=4, CumulativeScore=55000)
        self.starting_battle = self.battle
        self.starting_ladder = SimpleNamespace(**vars(self.ladder))
        self.ladder_reads = 0
        self.baseline_reads = []
        self.frame_reads = []
        self.frames = {}
        self.settlement_reads = []

    def GetGameStateFromHistory(self, index):
        """Return the original start reference and the mocked submitted end delta."""
        self.frame_reads.append(index)
        if index == self.start:
            return self.start_frame
        if not self.start <= index <= self.index:
            return None
        if index not in self.frames:
            self.frames[index] = SimpleNamespace(HistoryIndex=index)
        frame = self.frames[index]
        battle = self.end_battle if self.end_battle is not None else self.battle
        end = self.native_end_index if self.native_end_index is not None else self.index
        context = SimpleNamespace(GameRuleType=self.end_rule if index == end else None,
                                  PlayerRef=battle.VictoriousPlayer, InterruptionStatus="normal")

        def read_delta(identity):
            """Distinguish settlement object access from a frame identity check."""
            self.settlement_reads.append(index)
            return battle if index == end and identity == battle.ObjectID else None

        frame.GetContext = lambda: context
        frame.GetGameStateForObjectID = read_delta
        return frame

    def FindStartStateIndex(self):
        """Return the fixture's current epoch boundary."""
        return self.start

    def GetCurrentHistoryIndex(self):
        """Return the current history index."""
        return self.index

    def GetSingleGameStateObjectForClass(self, cls, allow_none):
        """Resolve only the battle and ladder objects used by the recorder."""
        if cls == "XComGameState_BattleData" and allow_none:
            return self.battle
        if cls == "XComGameState_LadderProgress" and allow_none:
            self.ladder_reads += 1
            return self.ladder
        raise AssertionError("Unexpected history read")

    def GetGameStateForObjectID(self, identity, return_type, index):
        """Return the supplied tactical-start objects at the requested history index."""
        self.baseline_reads.append((identity, return_type, index))
        if return_type != 'reference' or index != self.start:
            raise AssertionError('The baseline must use the tactical start')
        return {self.battle.ObjectID: self.starting_battle, 20: self.starting_ladder}.get(identity)


class TerminalLifecycleTests(unittest.TestCase):
    """Exercise emission, context checks, pending winner and idempotent close."""

    def setUp(self):
        """Build a live recorder with a deliberately small configured cap."""
        self.history = History()
        self.logs = []
        self.cleanup = 0
        self.safe_to_read = Mock(return_value=True)
        self.ordinary_probe = Mock(return_value=(True, 0))
        self.rules = SimpleNamespace(GetStateName=Mock(return_value="EndTacticalGame"),
                                     BuildingLatentGameState=False, IsDoingLatentSubmission=lambda: False)
        self.settle = compile_fragment("CommittedLegacyEndIndex", "Rules,History,StartFrame,StartIndex,BattleData",
            function_body(SCORE_SOURCE.read_text(), "CommittedLegacyEndIndex"),
            dict(CurrentTacticalScoreRules=lambda: self.rules, XCOMHISTORY=self.history,
                 XComGameStateContext_TacticalGameRule=lambda value: value,
                 XComGameState_BattleData=lambda value: value, INDEX_NONE=-1,
                 eGameRule_TacticalGameEnd="TacticalGameEnd", CanReadScoreNow=self.safe_to_read))
        self.read_settlement = Mock(side_effect=self.read_committed_end)
        score = SimpleNamespace(CanReadScoreNow=self.safe_to_read,
                                CommittedLegacyEndIndex=self.read_settlement,
                                ReadLadderStartingPoints=compile_ladder_starting_points(),
                                MissionPoints=lambda current, start: current - start)
        self.uc = compile_lifecycle(dict(
            bStarted=True, bFinished=False, bLimitReported=False,
            bRecordingEpochInvalid=False, bEndPending=False, LastEndHistory=0,
            bTerminalScoreWritten=False, bHasLadderScore=False, RecordedLadderID=0,
            RecordedLadderIndex=0, RecordedLadderRung=0, NativeScoreProbe=None, LastGameScore='',
            Sequence=0, MaxRecords=111, Decision=1, SessionID="test",
            HistoryCursor=10, RecordingStartHistory=10, LastObservedMissionHistory=10,
            RecordedHistory=self.history, XCOMHISTORY=self.history,
            RecordedStartStateIndex=2, RecordedStartFrame=self.history.start_frame, RecordedRules=self.rules,
            ConfirmedFrame=self.history.GetGameStateFromHistory(10),
            RecordedBattleID=8, RecordedMissionType="Test",
            Clamp=lambda value, lo, hi: max(lo, min(hi, value)), Max=max,
            Safe=lambda value: value, XComGameState_BattleData=lambda x: x,
            Join=lambda *parts: "".join(map(str, parts)), Log=self.logs.append,
            Observe=self.observe, RecordResults=Mock(), UnregisterScoreObservers=self.close,
            XComGameState_LadderProgress=lambda x: x, MissionScore=score,
            NewNativeScoreProbe=lambda: SimpleNamespace(ReadNativeMissionPoints=self.ordinary_probe),
            RecordBaseScoreRules=lambda: None,
        ))

    def read_committed_end(self, rules, history, start_frame, start_index, battle):
        """Refresh only the SDK-owned end index exposed by the rules fixture."""
        self.rules.TacticalGameEndIndex = (self.history.index if self.history.native_end_index is None
                                          else self.history.native_end_index)
        return self.settle(rules, history, start_frame, start_index, battle)

    def observe(self, phase):
        """Mock detail collection; no native frames are fabricated after the cap."""
        if self.uc["IsRecordingMission"]():
            self.uc["RecordGameScore"](phase)
            self.uc["Emit"]("phase", "|phase=" + phase)
            if not self.uc["bLimitReported"]:
                self.uc["HistoryCursor"] = self.history.index

    def close(self):
        """Count native observer cleanup without invoking the engine."""
        self.cleanup += 1

    def cap(self, limit=100):
        """Use ordinary events to hit the real detail cap and trigger its one-time notice."""
        if limit != 100:
            self.uc["MaxRecords"] = limit
        for _ in range(limit + 20):
            self.uc["Emit"]("unit", "|id=1")
        self.assertEqual(self.uc["DetailLimit"]() + 1, len(self.logs))
        self.assertTrue(self.uc["bLimitReported"])
        self.assertEqual(1, sum("|event=limit|" in row for row in self.logs))

    def chosen_move(self):
        """Return the shared UC adapter for the post-submission entry point."""
        return self.uc["ChosenMove"]

    def test_last_detail_slot_preserves_chosen_native_result_and_frozen_evidence(self):
        """Real controller evidence builder + ChosenMove + Emit, accepted or rejected."""
        from test_routine_contact_budget_v55 import compile_fragment, CONTROLLER
        from test_live_unit_stats import UCArray
        source=CONTROLLER.read_text(encoding="utf-8-sig")
        make=decision_flow(source)
        self.assertLess(make.index("DispatchedContactEvidence = BuildDispatchedMissionContact"),
                        make.index("bSuccess = PC.GameStateMoveUnitSingle"))
        self.assertLess(make.index("bSuccess = PC.GameStateMoveUnitSingle"),
                        make.index("MissionRecorder.ChosenMove("))
        self.assertIn("DispatchedContactEvidence);",make)
        for accepted in (True,False):
            with self.subTest(accepted=accepted):
                self.setUp()
                self.uc["Sequence"]=99
                self.uc["PreparedMoveUnitID"]=1
                self.uc["PreparedChoiceFields"]="|kind=move|unit=1|score=40"
                builder=compile_fragment("BuildDispatchedMissionContact",
                    "UnitState,Path,Evidence,RemainingTiles,RemainingPairs,RemainingLOS",
                    function_body(source,"BuildDispatchedMissionContact"),
                    dict(XCOMHISTORY=self.history,Log=lambda *_:None))
                unit=SimpleNamespace(ObjectID=1)
                path=UCArray([SimpleNamespace(X=i,Y=0,Z=0) for i in range(8)])
                frozen=builder(unit,path,"status=0 reason=clear_current_snapshot_only",0,935,511)
                self.assertEqual([],self.logs)
                self.assertEqual("",builder(unit,path,"",0,935,511))
                self.history.index=12 # native submission may advance history
                self.chosen_move()(unit,path,40,accepted,"mission",frozen)
                self.assertEqual(1,len(self.logs))
                self.assertIn("|seq=100|event=chosen|",self.logs[0])
                self.assertIn("|accepted="+str(accepted)+"|route_contact_assessment=",self.logs[0])
                self.assertIn("history=10 steps=7 end_x=7",self.logs[0])
                self.assertIn("status=0 reason=clear_current_snapshot_only",self.logs[0])
                self.uc["Emit"]("unit","|id=1")
                self.assertIn("|seq=101|event=limit|",self.logs[-1])
                self.assertEqual(1,sum("|event=chosen|" in row for row in self.logs))

    def test_contact_evidence_cannot_cross_recording_epoch(self):
        """No frozen choice is attached after a battle change or rewind."""
        for mutation in ("battle","rewind","history"):
            self.setUp()
            self.uc["Sequence"]=99
            self.uc["PreparedMoveUnitID"]=1
            self.uc["PreparedChoiceFields"]="|kind=move|unit=1"
            if mutation=="battle":
                self.history.battle.ObjectID=9
            elif mutation=="rewind":
                self.history.index=9
            else:
                self.uc["XCOMHISTORY"]=History()
            self.chosen_move()(SimpleNamespace(ObjectID=1),[],40,True,"mission","history=10 status=0")
            self.assertEqual([],self.logs)
            self.assertTrue(self.uc["bRecordingEpochInvalid"])

    def test_terminal_score_allowance_can_be_spent_only_once(self):
        """One score can be emitted beyond the cap while the recorder stays open for closing."""
        self.cap()
        self.uc['EmitTerminalScore']('|phase=finish|mission_points_known=False')
        self.uc['EmitTerminalScore']('|phase=finish|mission_points_known=True')
        self.uc['Emit']('unit', '|id=2')
        self.assertEqual(102, len(self.logs))
        self.assertIn('|seq=102|event=game_score|', self.logs[-1])
        self.assertIn('|mission_points_known=False', self.logs[-1])
        self.assertFalse(self.uc['bFinished'])

    def test_limit_reserves_only_terminal_and_close_is_idempotent(self):
        """One reserved native score and the winner survive capped details and repeated Finish calls."""
        self.uc["RecordGameScore"]("start")
        self.cap()
        self.uc["Emit"]("game_score", "|mission_final=True", True)
        self.uc["Emit"]("unit", "|id=2")
        self.history.index = 50
        self.history.ladder.CumulativeScore = 77500
        self.history.battle.VictoriousPlayer.ObjectID = 5
        self.history.battle.bLocalPlayerWon = True
        self.uc["Finish"]("tactical_game_ended")
        self.uc["Finish"]("tactical_game_ended")
        self.uc["Emit"]("end", "", True)
        self.assertEqual(103, len(self.logs))
        self.assertIn("|seq=102|event=game_score|", self.logs[-2])
        self.assertIn("|mission_points=22500|mission_points_known=True|mission_final=True", self.logs[-2])
        self.assertIn("|phase=finish|history=50|terminal_score_status=points_known", self.logs[-2])
        self.assertIn("|seq=103|event=end|", self.logs[-1])
        self.assertIn("|outcome=win|history=10|history_pending=40|details_truncated=True", self.logs[-1])
        self.assertEqual(1, self.cleanup)
        self.ordinary_probe.assert_called_once_with()

    def test_unsafe_or_unavailable_terminal_score_keeps_the_native_outcome_partial(self):
        """An unsafe read skips ladder lookup and mismatched or unavailable state cannot fill the score."""
        for status in ('unsafe', 'baseline_unavailable', 'wrong_ladder', 'wrong_rung', 'missing_ladder',
                       'tactical_end_unverified'):
            with self.subTest(status=status):
                self.setUp()
                self.uc['RecordGameScore']('start')
                self.cap()
                self.history.index = 50
                self.history.battle.VictoriousPlayer.ObjectID = 5
                self.history.battle.bLocalPlayerWon = True
                self.history.ladder.CumulativeScore = 77500
                if status == 'unsafe':
                    self.safe_to_read.return_value = False
                elif status == 'baseline_unavailable':
                    self.history.starting_ladder = None
                elif status == 'wrong_ladder':
                    self.history.ladder.ObjectID += 1
                elif status == 'wrong_rung':
                    self.history.ladder.LadderRung += 1
                elif status == 'missing_ladder':
                    self.history.ladder = None
                reason = 'controller_destroyed' if status == 'tactical_end_unverified' else 'tactical_game_ended'
                reads_before = self.history.ladder_reads
                self.uc['Finish'](reason)
                if status == 'unsafe':
                    self.assertTrue(self.uc['AwaitingTerminalScore']())
                    self.assertEqual(reads_before, self.history.ladder_reads)
                    self.uc['Finish'](reason, 30.0)
                    self.uc['RecordResults'].assert_called_once_with()
                terminal_score = self.logs[-2]
                self.assertIn('|event=game_score|', terminal_score)
                self.assertIn('|ladder_rung=4|', terminal_score)
                self.assertIn('|mission_points_known=False|mission_final=False|', terminal_score)
                self.assertNotIn('|mission_points=', terminal_score)
                self.assertIn('|history_pending=40|details_truncated=True', self.logs[-1])
                recorded_status = ('ladder_unverified' if status in ('wrong_ladder', 'wrong_rung', 'missing_ladder')
                                   else status)
                self.assertIn('|terminal_score_status=' + recorded_status, terminal_score)
                if status in ('unsafe', 'tactical_end_unverified'):
                    self.assertEqual(reads_before, self.history.ladder_reads)
                if status == 'baseline_unavailable':
                    self.assertIn('|cumulative_score=77500|', terminal_score)
                    self.assertEqual(2, len(self.history.baseline_reads))
                else:
                    self.assertNotIn('|cumulative_score=', terminal_score)
                    self.assertEqual([], self.history.baseline_reads)

    def test_safe_drained_finish_records_zero_or_negative_as_known(self):
        """A complete terminal read preserves exact integer points and waits for the winner."""
        for points in (0, -1200):
            with self.subTest(points=points):
                self.setUp()
                self.uc['RecordGameScore']('start')
                self.history.index = 11
                self.uc['Finish']('tactical_game_ended')
                self.assertEqual(0, sum('|phase=finish|' in line for line in self.logs))
                self.safe_to_read.assert_not_called()
                self.history.ladder.CumulativeScore += points
                self.history.battle.VictoriousPlayer.ObjectID = 5
                self.history.battle.bLocalPlayerWon = True
                self.uc['Finish']('tactical_game_ended', 0.5)
                terminal_score = self.logs[-2]
                self.assertIn('|mission_final=True|phase=finish|history=11', terminal_score)
                self.assertIn(f'|mission_points={points}|mission_points_known=True', terminal_score)
                self.assertIn('|history_pending=0|details_truncated=False', self.logs[-1])
                self.assertEqual(1, sum('|event=game_score|' in row and '|phase=finish|' in row for row in self.logs))

    def terminal_report_rows(self):
        """Adapt production recorder lines to the ZIP collector's decision and payload pairs."""
        rows = []
        for row in self.logs:
            event, _, remainder = row.split('|event=', 1)[1].partition('|decision=')
            decision, _, fields = remainder.partition('|')
            rows.append((int(decision), event + ('|' + fields if fields else '')))
        return rows

    def test_e2e_trainyard_sized_cap_followed_by_a_new_ladder_mission(self):
        """Drive native recorder paths through a 20,000-event cap and parse both missions with the CLI."""
        self.uc['Emit']('start', '|mission=Trainyard|revision=mission-report-v66|history=10')
        self.uc['RecordGameScore']('start')
        self.uc['Decision'] = 140
        self.cap(20000)
        self.uc['Decision'] = 155
        self.uc['HistoryCursor'] = 1845
        self.history.index = 2497
        self.history.ladder.CumulativeScore = 77000
        self.history.battle.VictoriousPlayer.ObjectID = 5
        self.history.battle.bLocalPlayerWon = True
        self.uc['Finish']('tactical_game_ended')
        self.assertIn('|seq=19490|event=game_score|', self.logs[-2])
        self.assertIn('|seq=19491|event=end|', self.logs[-1])
        self.assertIn('|history_pending=652|details_truncated=True', self.logs[-1])
        first = self.terminal_report_rows()

        self.setUp()
        self.history.ladder.LadderRung = 5
        self.history.starting_ladder.LadderRung = 5
        self.history.ladder.CumulativeScore = 77500
        self.history.starting_ladder.CumulativeScore = 77500
        self.uc['Emit']('start', '|mission=Next|revision=mission-report-v66|history=10')
        self.uc['RecordGameScore']('start')
        self.history.ladder.CumulativeScore += 1500
        self.history.battle.VictoriousPlayer.ObjectID = 5
        self.history.battle.bLocalPlayerWon = True
        self.uc['Finish']('tactical_game_ended')
        second = self.terminal_report_rows()
        report = run_synthetic_bundle(('trainyard', first), ('next_rung', second))
        self.assertEqual([], report['malformed_records'])
        missions = {item['session']: item for item in report['sessions']}
        verdict = missions['trainyard']['attempt_verdict']
        self.assertEqual('win', missions['trainyard']['outcome'])
        self.assertTrue(missions['trainyard']['details_truncated'])
        self.assertEqual(22000, verdict['score'])
        self.assertEqual(22000, verdict['observed_score'])
        self.assertEqual('final_native_observation', verdict['score_status'])
        self.assertEqual(1500, missions['next_rung']['attempt_verdict']['score'])
        self.assertEqual('pass', missions['next_rung']['attempt_verdict']['status'])
        self.assertFalse(missions['next_rung']['details_truncated'])

    def test_wait_for_committed_winner_even_after_cap(self):
        """No default false winner or repeated ending records at the cap."""
        self.cap()
        self.history.index = 11
        for _ in range(5):
            self.uc["Finish"]("tactical_game_ended")
        self.assertEqual(101, len(self.logs))
        self.assertFalse(self.uc["bFinished"])
        self.assertEqual(0, self.cleanup)
        self.history.battle.VictoriousPlayer.ObjectID = 7
        self.uc["Finish"]("tactical_game_ended")
        self.assertIn("|outcome=loss|", self.logs[-1])
        self.assertEqual(1, self.cleanup)

    def test_changed_epoch_or_rewind_never_borrows_later_winner(self):
        """Validation remains live after cap, even with no detail record."""
        for mutation in ("history", "start", "battle", "mission", "rewind", "missing"):
            with self.subTest(mutation=mutation):
                self.setUp()
                self.cap()
                self.history.index = 30
                self.assertFalse(self.uc["IsRecordingMission"]())
                self.assertTrue(self.uc["IsRecordingMission"](True))
                if mutation == "history":
                    self.uc["XCOMHISTORY"] = History()
                elif mutation == "start":
                    self.history.start += 1
                elif mutation == "battle":
                    self.history.battle.ObjectID += 1
                elif mutation == "mission":
                    self.history.battle.MapData.ActiveMission.sType = "Other"
                elif mutation == "rewind":
                    self.history.index = 29
                else:
                    self.history.battle = None
                if self.history.battle is not None:
                    self.history.battle.VictoriousPlayer.ObjectID = 5
                    self.history.battle.bLocalPlayerWon = True
                self.uc["Finish"]("tactical_game_ended")
                self.uc["Finish"]("controller_destroyed")
                self.assertEqual(102, len(self.logs))
                self.assertIn("|event=recording_context_lost|", self.logs[-1])
                self.assertNotIn("|outcome=", self.logs[-1])
                self.assertEqual(1, self.cleanup)

    def test_native_epoch_predicate(self):
        """The production identity/start/history/battle conditions are unchanged."""
        mismatch = self.uc["RecordingEpochMismatch"]
        self.assertTrue(self.uc["HasRecordingHistory"]())
        self.uc["XCOMHISTORY"] = History()
        self.assertFalse(self.uc["HasRecordingHistory"]())
        self.assertEqual("", mismatch(2, 2, 10, 11, 8, 8))
        for args in ((2, 3, 10, 11, 8, 8), (2, 2, 10, 9, 8, 8), (2, 2, 10, 11, 8, 9)):
            self.assertNotEqual("", mismatch(*args))

    def test_uncapped_end_and_destroyed_unknown(self):
        """An ordinary finish retains details; destroy cannot invent a winner."""
        self.history.index = 12
        self.uc["Finish"]("controller_destroyed")
        self.assertIn("|outcome=unknown|history=12|history_pending=0|details_truncated=False", self.logs[-1])
        self.assertEqual(1, self.cleanup)

    def test_source_cursor_and_score_gates(self):
        """Keep the detail cursor and terminal allowance independent of native score safety."""
        body = function_body(SOURCE, "RecordResults")
        self.assertIn("if (bDamageLimitReached)\n        return;", body)
        self.assertIn("RecordReservedDamage(NotificationHead, Budget);", body)
        self.assertIn("if (bLimitReported)\n        --HistoryCursor;", body)
        score = function_body(SOURCE, "RecordTerminalGameScore")
        self.assertIn("!IsRecordingMission(true)", score)
        self.assertNotIn("bLimitReported", score)
        self.assertNotIn("HistoryCursor", score)
        self.assertLess(score.index('CanReadScoreNow()'), score.index('RecordedHistory.GetSingleGameStateObjectForClass('))
        self.assertNotIn('ReadNativeMissionPoints', score)
        finish = function_body(SOURCE, "Finish")
        self.assertIn("Max(0, ", finish)
        self.assertIn('Emit("end",', finish)
        self.assertIn('details_truncated=', finish)

    def test_committed_end_requires_original_start_rules_and_winner(self):
        """A valid index alone cannot establish that the current battle settled."""
        self.history.index = 50
        self.history.native_end_index = 45
        self.history.battle.VictoriousPlayer.ObjectID = 5
        args = (self.rules, self.history, self.history.start_frame, self.history.start, self.history.battle)
        self.assertEqual(45, self.read_committed_end(*args))
        self.rules.GetStateName.return_value = 'TurnPhase_UnitActions'
        self.assertEqual(-1, self.read_committed_end(*args))
        self.rules.GetStateName.return_value = 'EndTacticalGame'
        self.history.end_rule = 'TacticalGameStart'
        self.assertEqual(-1, self.read_committed_end(*args))
        self.history.end_rule = 'TacticalGameEnd'
        self.history.end_battle = SimpleNamespace(ObjectID=8, VictoriousPlayer=SimpleNamespace(ObjectID=6),
                                                  bLocalPlayerWon=False)
        self.assertEqual(-1, self.read_committed_end(*args))
        self.history.end_battle = None
        self.assertEqual(-1, self.read_committed_end(object(), *args[1:]))
        self.history.start_frame = object()
        self.assertEqual(-1, self.read_committed_end(*args))

    def test_defer_only_an_unfinished_temporary_terminal_read(self):
        """A missing world and a different battle can never extend the retry clock."""
        defer = self.uc["DeferRecordingClose"]
        for reason in ("", "history_changed", "battle_data_missing"):
            self.uc["CurrentContextIssue"] = reason
            self.assertFalse(defer("tactical_game_ended"))
        for reason in ("latent_update", "tentative_interrupt", "frame_unavailable"):
            self.uc["CurrentContextIssue"] = reason
            self.assertFalse(defer("controller_destroyed"))
            self.assertTrue(defer("tactical_game_ended"))
            self.assertEqual(0.5, self.uc["UntilTerminalScoreProbe"])
        self.uc["bRecordingEpochInvalid"] = True
        self.assertFalse(defer("tactical_game_ended"))

    def test_latent_terminal_view_times_out_or_recovers_without_early_settlement(self):
        """Check native score, end record and cleanup across pending and recovered views."""
        for recovers in (True, False):
            with self.subTest(recovers=recovers):
                self.setUp()
                self.uc["RecordGameScore"]("start")
                self.history.battle.VictoriousPlayer.ObjectID = 5
                self.rules.BuildingLatentGameState = True
                self.history.frame_reads.clear()
                finish = self.uc["Finish"]
                finish("tactical_game_ended")
                self.assertTrue(self.uc["AwaitingTerminalScore"]())
                self.assertEqual([], self.history.frame_reads)
                self.read_settlement.assert_not_called()
                self.rules.BuildingLatentGameState = not recovers
                finish("tactical_game_ended", 0.5 if recovers else 30.0)
                finish("controller_destroyed")
                self.assertEqual(1, self.cleanup)
                self.assertIn("context_first=latent_update", self.logs[-1])
                if recovers:
                    self.assertIn("event=end|", self.logs[-1])
                    self.assertIn("context_status=recovered", self.logs[-1])
                    self.read_settlement.assert_called_once()
                else:
                    self.assertIn("event=recording_context_lost", self.logs[-1])
                    self.assertIn("context_status=unavailable", self.logs[-1])
                    self.read_settlement.assert_not_called()

    def test_e2e_waits_for_safe_legacy_settlement_after_unsafe_end(self):
        """One late native value replaces the unsafe sample and survives incomplete details."""
        self.uc['Emit']('start', '|mission=Trainyard|history=10')
        self.uc['RecordGameScore']('start')
        self.cap()
        self.history.index = 25
        self.history.native_end_index = 25
        self.history.battle.VictoriousPlayer.ObjectID = 5
        self.rules.GetStateName.return_value = 'TurnPhase_UnitActions'
        self.safe_to_read.return_value = False
        finish = self.uc['Finish']
        reads = self.history.ladder_reads
        self.history.frame_reads.clear()
        finish('tactical_game_ended')
        self.assertTrue(self.uc['AwaitingTerminalScore']())
        self.assertEqual([], self.history.settlement_reads)
        self.assertEqual([2, 10, self.history.index], self.history.frame_reads)
        finish('tactical_game_ended', 0.05)
        self.read_settlement.assert_called_once()
        self.safe_to_read.return_value = True
        finish('tactical_game_ended', 18.0)
        self.assertTrue(self.uc['AwaitingTerminalScore']())
        self.assertEqual(reads, self.history.ladder_reads)
        self.rules.GetStateName.return_value = 'EndTacticalGame'
        self.history.index = 28
        self.history.ladder.CumulativeScore += 4900
        finish('tactical_game_ended', 0.5)
        finish('tactical_game_ended', 1.0)
        self.assertFalse(self.uc['AwaitingTerminalScore']())
        self.assertEqual(1, self.cleanup)
        self.assertEqual(reads + 1, self.history.ladder_reads)
        self.assertEqual(1, sum('|phase=finish|' in line for line in self.logs))
        match = '|settlement_end_history=25|settlement_read_history=28'
        self.assertIn(match, self.logs[-2])
        self.assertIn(match, self.logs[-1])
        self.assertIn('|history=10|history_pending=18|details_truncated=True', self.logs[-1])
        report = run_synthetic_bundle(('late_trainyard', self.terminal_report_rows()))
        session = report['sessions'][0]
        self.assertEqual('loss', session['outcome'])
        self.assertTrue(session['details_truncated'])
        self.assertEqual(4900, session['attempt_verdict']['score'])

    def test_pending_settlement_rejects_replaced_start_and_new_stage(self):
        """Matching numeric history indices and mission names do not prove the same attempt."""
        for replacement in ('start_frame', 'rung', 'rules', 'epoch'):
            with self.subTest(replacement=replacement):
                self.setUp()
                self.uc['RecordGameScore']('start')
                self.history.battle.VictoriousPlayer.ObjectID = 5
                self.history.index = 11
                self.safe_to_read.return_value = False
                finish = self.uc['Finish']
                finish('tactical_game_ended')
                if replacement == 'start_frame':
                    self.history.start_frame = object()
                elif replacement == 'rung':
                    self.history.ladder.LadderRung += 1
                elif replacement == 'rules':
                    self.settle.__globals__['CurrentTacticalScoreRules'] = lambda: None
                else:
                    self.uc['XCOMHISTORY'] = History()
                self.safe_to_read.return_value = True
                finish('tactical_game_ended', 30.0)
                self.assertTrue(self.uc['bFinished'])
                self.assertEqual([], self.history.baseline_reads)
                self.assertFalse(any('terminal_score_evidence=' in line for line in self.logs))

    def test_native_wait_ends_on_teardown_even_while_reads_are_blocked(self):
        """Keep the original outcome and one unknown terminal score if the HUD is removed."""
        self.uc['RecordGameScore']('start')
        self.history.battle.VictoriousPlayer.ObjectID = 5
        self.history.battle.bLocalPlayerWon = True
        self.safe_to_read.return_value = False
        finish = self.uc['Finish']
        finish('tactical_game_ended')
        finish('controller_destroyed')
        finish('controller_destroyed')
        self.assertFalse(self.uc['AwaitingTerminalScore']())
        self.assertEqual(1, self.cleanup)
        self.assertIn('|mission_points_known=False', self.logs[-2])
        self.assertIn('|outcome=win|', self.logs[-1])

    def test_native_wait_uses_one_safe_teardown_read_in_the_same_attempt(self):
        """A last safe read before teardown may settle the original attempt."""
        self.uc['RecordGameScore']('start')
        self.history.index = 25
        self.history.native_end_index = 25
        self.history.battle.VictoriousPlayer.ObjectID = 5
        self.history.battle.bLocalPlayerWon = True
        self.safe_to_read.return_value = False
        finish = self.uc['Finish']
        finish('tactical_game_ended')
        self.safe_to_read.return_value = True
        self.history.ladder.CumulativeScore += 300
        finish('controller_destroyed')
        finish('controller_destroyed')
        self.assertEqual(1, self.cleanup)
        self.assertIn('|mission_points=300|', self.logs[-2])
        self.assertIn('|reason=tactical_game_ended|outcome=win|', self.logs[-1])


class TerminalReportTests(unittest.TestCase):
    """Exercise the actual ZIP CLI and conservative score source interpretation."""

    def test_limit_and_explicit_truncation_are_independent_evidence(self):
        """Historical limit and new terminal marker both prevent final scoring."""
        for records in ([{"event": "limit"}],
                        [{"event": "end", "details_truncated": True}],
                        [{"event": "recording_context_lost", "details_truncated": True}]):
            self.assertTrue(SCORING.has_truncated_details(records))
        self.assertFalse(SCORING.has_truncated_details(
            [{"event": "end", "details_truncated": False}]))

    def test_zip_mixed_capped_and_complete_sessions(self):
        """Win is recorded, not certified PASS; loss and healthy sessions stay separate."""
        start = (0, "start|mission=Test|revision=mission-report-v52|history=10")
        total = (1, "score_delta|source=game_runtime|scoring_type=CMPT_TotalScore"
                    "|added_points=700|score_id=9|history=11")
        score = (2, "game_score|source=legacy_runtime|ladder_index=1|ladder_rung=1"
                    "|cumulative_score=700|mission_points_known=True|mission_points=700"
                    "|mission_final=True|phase=finish|history=12")
        limit = (3, "limit|max_records=100")
        capped = (4, "end|reason=tactical_game_ended|outcome=win|history=12"
                     "|history_pending=0|details_truncated=True")
        complete = (4, "end|reason=tactical_game_ended|outcome=win|history=12"
                       "|history_pending=0|details_truncated=False")
        loss = (4, "end|reason=tactical_game_ended|outcome=loss|history=12"
                   "|history_pending=20|details_truncated=True")
        stale = (4, "recording_context_lost|reason=history_or_mission_changed"
                    "|history=12|details_truncated=True")
        report = run_synthetic_bundle(
            ("capped_legacy", [start, score, limit, capped]),
            ("capped_rollup", [start, total, limit, capped]),
            ("flag_only", [start, score, capped]),
            ("healthy", [start, score, complete]),
            ("loss", [start, total, limit, loss]),
            ("stale", [start, limit, stale]),
            ("old_truncated", [start, limit]),
        )
        self.assertEqual([], report["malformed_records"])
        sessions = {s["session"]: s for s in report["sessions"]}
        for name in ("capped_legacy", "capped_rollup", "flag_only"):
            session = sessions[name]
            self.assertEqual("win", session["outcome"])
            self.assertTrue(session["details_truncated"])
            self.assertFalse(session["attempt_verdict"]["score_complete"])
            self.assertEqual("unknown", session["attempt_verdict"]["status"])
            self.assertTrue(any("details are incomplete" in w for w in session["warnings"]))
        self.assertEqual("pass", sessions["healthy"]["attempt_verdict"]["status"])
        self.assertFalse(sessions["healthy"]["details_truncated"])
        self.assertEqual("fail", sessions["loss"]["attempt_verdict"]["status"])
        self.assertEqual("unknown", sessions["stale"]["outcome"])
        self.assertEqual("unknown", sessions["old_truncated"]["outcome"])
        self.assertTrue(any("context was lost" in w for w in sessions["stale"]["warnings"]))


if __name__ == "__main__":
    unittest.main()
