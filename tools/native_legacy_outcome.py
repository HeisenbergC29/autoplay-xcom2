"""Recover a Legacy defeat from one uninterrupted native tactical log."""

from __future__ import annotations

import re

NATIVE_LINE = re.compile(r'^(?:\[\d+(?:\.\d+)?\]\s+)?(?:Log|DevNet): (.*)$')
RULESET_STATE = re.compile(
    r'(X2TacticalGameRuleset_\d+) (CreateChallengeGame|CreateTacticalGame|EndTacticalGame): BeginState'
)
ATTEMPT_BOUNDARIES = (
    'LoadMap:', 'Browse:', 'Log file open,', 'Log file closed,',
    'XComTacticalGame::StartMatch', 'TacticalGRI::InitBattle:',
)
MAX_TERMINAL_LINES = 256


class LegacyLossReader:
    """Track only the active attempt and a pending loss in one physical log."""

    def __init__(self, filename: str):
        """Start with no attempt or ruleset carried over from other log entries."""
        self.filename = filename
        self.losses = {}
        self.ruleset = None
        self.discard_attempt()

    def discard_attempt(self) -> None:
        """Invalidate the link on travel, a new attempt or a damaged APXREC line."""
        self.start = None
        self.legacy_started = False
        self.objective = None
        self.pending = None
        self.tactical_end = None

    def observe_record(self, record: dict, line: int) -> None:
        """Accept adjacent failure/context records only within the observed Legacy attempt."""
        event = record['event']
        self.pending = None
        self.tactical_end = None
        if event == 'start':
            self.discard_attempt()
            self.start = record, line
        elif self.start and record['session'] == self.start[0]['session']:
            if (event == 'game_score' and record.get('source') == 'legacy_runtime'
                    and record.get('phase') == 'start'
                    and type(record.get('ladder_index')) is int
                    and type(record.get('ladder_rung')) is int and record['ladder_rung'] > 0):
                self.legacy_started = True
            elif event == 'recording_context_lost':
                evidence = self.pending_loss(record, line)
                if evidence:
                    self.pending = record['session'], evidence
                self.start = None
                self.legacy_started = False
            elif event == 'end':
                self.discard_attempt()
        self.objective = (record, line) if event == 'objective_failed' else None

    def pending_loss(self, record: dict, line: int) -> dict | None:
        """Tie the failed UI objective and lost context to this start and ruleset."""
        # A v89 identity veto breaks continuity even without a native map-load
        # line. Missing data alone preserves the existing independent log checks.
        if record.get('context_status', 'unavailable') != 'unavailable':
            return None
        if (not self.ruleset or not self.legacy_started or not self.objective
                or record.get('reason') != 'history_or_mission_changed'):
            return None
        start, start_line = self.start
        objective, objective_line = self.objective
        mission = start.get('mission')
        if (not isinstance(mission, str) or not mission
                or objective['session'] != start['session'] or objective['seq'] + 1 != record['seq']
                or objective.get('source') != 'mission_ui_event'
                or not str(objective.get('objective_id', '')).casefold().startswith(mission.casefold() + ':')):
            return None
        return {'source': 'native_legacy_log', 'log_file': self.filename,
                'ruleset_start_line': self.ruleset[1], 'start_line': start_line,
                'objective_failed_line': objective_line, 'context_lost_line': line}

    def observe_native(self, raw_line: str, line: int) -> None:
        """Require the same ruleset to end and fail before another attempt or travel."""
        if self.pending and line > self.pending[1]['context_lost_line'] + MAX_TERMINAL_LINES:
            self.pending = None
        match = NATIVE_LINE.match(raw_line)
        if not match:
            return
        message = match[1]
        if message.startswith(ATTEMPT_BOUNDARIES):
            self.ruleset = None
            self.discard_attempt()
            return
        state = RULESET_STATE.fullmatch(message)
        if state and state[2] != 'EndTacticalGame':
            self.discard_attempt()
            self.ruleset = (state[1], line) if state[2] == 'CreateChallengeGame' else None
            return
        if not self.pending:
            return
        if state:
            self.tactical_end = line if state[1] == self.ruleset[0] else None
            if self.tactical_end is None:
                self.pending = None
        elif message == 'Failed; returning to Entry':
            if self.tactical_end is not None:
                session, evidence = self.pending
                self.losses[session] = {
                    **evidence, 'tactical_end_line': self.tactical_end, 'failure_line': line,
                }
            self.pending = None
