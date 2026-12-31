"""Reconcile controller traces, receipt identities and native results without replaying orders."""
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
from math import isfinite
from operator import itemgetter
import re


PREFIX = r'(?:\[\d+(?:\.\d+)?\]\s+)?AutoplayXCom2: '
SUFFIX = r' score -?\d+(?:\.\d+)? AP before \d+'
MOVE = re.compile(PREFIX + r'Move unit (\d{1,10}) tiles \d+ to (-?\d{1,10}) (-?\d{1,10}) (-?\d{1,10})' + SUFFIX)
ACTION = re.compile(PREFIX + r'Ability (\w+) unit (\d{1,10}) target (\d{1,10}) target index -?\d+' + SUFFIX)
DEATH = 'Kismet: << Handling death of an XCOM controlled unit >>'


# WOTC prints a running total, sometimes between the detail limit and the final score.
SQUAD_KILLED = re.compile(r'Kismet:[ \t]+(0|[1-9][0-9]{0,9})[ \t]*:[ \t]+XCOM squad units killed[ \t]*')


def attempt_boundary(message, native):
    """Recognize world changes, loads and tactical resets in a decoded native log message."""
    return (message.startswith(native.ATTEMPT_BOUNDARIES + ('LoadGame:', 'LoadSaveGame:'))
            or native.RULESET_STATE.fullmatch(message) is not None)


def continuous_record(cursor, row):
    """Advance a physical recording from start. A break requires a fresh start in this file."""
    session, seq, event = row['session'], row['seq'], row['event']
    if (type(seq) is not int or type(row['v']) is not int
            or ('decision' in row and type(row['decision']) is not int)):
        return None
    if event == 'start':
        return (session, seq, 'decision' in row) if seq == 1 else None
    if (cursor is None or session != cursor[0] or seq != cursor[1] + 1
            or (cursor[2] and 'decision' not in row) or event in ('end', 'recording_context_lost')):
        return None
    return session, seq, cursor[2]


class SquadDeathReader:
    """Track only the Kismet count between consecutive APXREC rows in one physical log."""

    def __init__(self, filename, native, observations):
        """Share completed observations across backups, never the active attempt or its cursor."""
        self.filename = filename
        self.native = native
        self.observations = observations
        self.session = None

    def observe_record(self, row):
        """Require one continuous session. A limit stops decisions but keeps the counter readable."""
        event, session, seq = row['event'], row['session'], row['seq']
        if (type(seq) is not int or type(row['v']) is not int
                or ('decision' in row and type(row['decision']) is not int)):
            self.finish('invalid_record')
            return
        if event == 'start':
            self.finish()
            if seq == 1:
                self.session = session
                self.seq = seq
                self.has_decisions = 'decision' in row
                self.changes = []
                self.interval = None
                self.last = None
            return
        if self.session is None:
            return
        if session != self.session or seq != self.seq + 1:
            self.finish('broken_sequence')
            return
        # In this layout the decision follows the event name. A torn event is not a closing anchor.
        if self.has_decisions and 'decision' not in row:
            self.finish('invalid_record')
            return
        if event == 'recording_context_lost':
            self.finish()
            return
        if self.interval is not None:
            # One signature per confirmed interval bounds memory by APX records, even with noisy logs.
            self.changes.append((self.seq, self.interval.digest()))
            self.interval = None
        self.seq = seq
        if event == 'end':
            self.finish()

    def observe_native(self, line, number):
        """Record a strict nonnegative int32 counter, independently of notices and score events."""
        if self.session is None:
            return
        native = self.native.NATIVE_LINE.fullmatch(line)
        if not native:
            return
        message = native[1]
        if attempt_boundary(message, self.native):
            self.finish()
            return
        # Reject a torn 'killed' suffix without confusing 'in play' or 'extracted' with a count.
        if not message.startswith('Kismet:') or 'XCOM squad units k' not in message:
            return
        match = SQUAD_KILLED.fullmatch(message)
        value = int(match[1]) if match else None
        if value is None or value > 2147483647:
            self.finish('invalid_counter')
            return
        if self.last and value < self.last['value']:
            self.finish('counter_decreased')
            return
        if not self.last or value != self.last['value']:
            if self.interval is None:
                self.interval = sha256()
            self.interval.update(value.to_bytes(4, 'big'))
        self.last = dict(value=value, log_file=self.filename, log_line=number, after_seq=self.seq)

    def finish(self, problem=None):
        """Close the attempt. A later file or a different session cannot confirm a trailing sample."""
        if self.session is None:
            return
        session, self.session = self.session, None
        if not problem and self.last and self.last['after_seq'] == self.seq:
            problem = 'unconfirmed_interval'
        if problem or self.last:
            current = dict(last=self.last, changes=self.changes, through=self.seq, problem=problem)
            self.observations[session] = compare_copies(self.observations.get(session), current)


def compare_copies(previous, current):
    """Keep one physical copy only. Accept an identical prefix but reject differing transitions."""
    if previous is None:
        return current
    if previous['problem'] or current['problem']:
        return previous if previous['problem'] else current
    shorter, longer = sorted((previous, current), key=itemgetter('through'))
    overlap = [change for change in longer['changes'] if change[0] < shorter['through']]
    if shorter['changes'] != overlap:
        return dict(problem='conflicting_copies')
    return previous if previous['through'] >= current['through'] else current


def squad_deaths(identified, observation, conflicting=False):
    """Compare distinct friendly deaths to the last observed total without manufacturing unit data."""
    result = dict(identified=identified, game_count=None, unidentified=None, source=None)
    problem = observation['problem'] if observation else 'no_counter'
    if conflicting:
        problem = 'conflicting_records'
    if problem:
        conflict = problem in ('counter_decreased', 'conflicting_copies', 'conflicting_records')
        return dict(result, status='conflict' if conflict else 'unavailable', reason=problem)
    sample = observation['last']
    count = sample['value']
    source = dict(kind='kismet_squad_killed', log_file=sample['log_file'],
                  log_line=sample['log_line'], after_seq=sample['after_seq'])
    result.update(game_count=count, source=source)
    if count < identified:
        return dict(result, status='conflict', reason='below_identified')
    return dict(result, status='matched' if count == identified else 'unidentified',
                unidentified=count - identified)


def squad_death_line(report):
    """Render a measured count separately from individually observed deaths, including zero."""
    count = report['game_count'] if report['game_count'] is not None else 'unknown'
    extra = report['unidentified'] if report['unidentified'] is not None else 'unknown'
    status = report['status']
    if 'reason' in report:
        status += ', ' + report['reason']
    return (f"  Squad deaths   identified={report['identified']}, last Kismet count={count}, "
            f"unidentified={extra} ({status})")


def controller_trace(line):
    """The controller logs a native call but does not print the returned boolean."""
    if found := MOVE.fullmatch(line):
        return dict(kind='move', unit=int(found[1]), destination=list(map(int, found.groups()[1:])))
    if found := ACTION.fullmatch(line):
        return dict(kind='action', unit=int(found[2]), ability=found[1], target=int(found[3]))
    return None


class TraceReader:
    """Bind console evidence between consecutive records within one physical log and attempt."""

    def __init__(self, filename, native, observations):
        self.filename = filename
        self.native = native
        self.observations = observations
        self.reset()

    def reset(self):
        self.session = self.decision = self.seq = None
        self.pending = []

    def observe_native(self, line, number):
        if self.session is None:
            return
        native = self.native.NATIVE_LINE.fullmatch(line)
        if native and (native[1].startswith(self.native.ATTEMPT_BOUNDARIES)
                       or self.native.RULESET_STATE.fullmatch(native[1])):
            self.reset()
            return
        if native and native[1] == DEATH:
            row = dict(kind='death_notice')
        elif self.decision and (trace := controller_trace(line)):
            row = dict(trace, decision=self.decision)
        else:
            return
        # A normal interval contains one submission and at most a squad of notices.
        if len(self.pending) >= 64:
            self.reset()
            return
        self.pending.append(dict(row, log_line=number, log_file=self.filename, after_seq=self.seq))

    def observe_record(self, row):
        event, session, seq = row['event'], row['session'], row['seq']
        if event == 'start':
            self.reset()
            self.session = session
        elif session != self.session or seq <= self.seq:
            self.reset()
            return
        elif seq != self.seq + 1:
            # Drop this interval. A later explicit decision can start a new one.
            self.pending.clear()
            self.decision = None
        self.finish_interval()
        self.seq = seq
        if event in ('end', 'recording_context_lost', 'limit'):
            self.reset()
        elif event == 'decision':
            self.decision = positive(row.get('decision'))
        elif ((event == 'marker' and row.get('kind') == 'autoplay_stop')
              or (event == 'phase' and row.get('phase') == 'manual')):
            self.decision = None

    def finish_interval(self):
        """Keep a validated interval also at EOF, where no later APXREC row may exist."""
        for offset, entry in enumerate(self.pending):
            # Backup files can repeat the entire interval with different line numbers.
            key = self.seq, offset
            entries = self.observations[self.session]
            prior = entries.setdefault(key, entry)
            if prior and any(prior.get(k) != v for k, v in entry.items() if k not in ('log_file', 'log_line')):
                entries[key] = None
        self.pending.clear()


def positive(value):
    """Reject booleans and sentinel IDs."""
    return value if type(value) is int and value > 0 else None


def detail_fields(row):
    """Read flat marker fields only when keys are unambiguous."""
    fields = {}
    for part in str(row.get('details', '')).split():
        name, sep, value = part.partition('=')
        if sep:
            if name in fields:
                return {}
            fields[name] = value
    return fields


def decision_clocks(records, patrol):
    """Use only the decision's own pre-action measurements, never a later result clock."""
    clocks = {}
    for row in records:
        decision = positive(row.get('decision'))
        if not decision:
            continue
        if row['event'] == 'decision' and ('history' in row or 'turn' in row):
            clocks[decision] = patrol.native_index(row.get('turn')), patrol.native_index(row.get('history'))
        elif row['event'] == 'phase' and row.get('phase') == 'decision':
            clocks.setdefault(decision, (patrol.native_index(row.get('turn')), patrol.native_index(row.get('history'))))
        elif row['event'] == 'marker' and row.get('kind') == 'patrol_ambush_state':
            fields = detail_fields(row)
            if all(re.fullmatch(r'[0-9]{1,10}', fields.get(k, '')) for k in ('turn', 'history')):
                clocks.setdefault(decision, (int(fields['turn']), int(fields['history'])))
    return clocks


def order_records(records, clocks):
    """Pass the original order clock to the reserve reader without mutating the raw session."""
    for row in records:
        if row['event'] == 'chosen' and positive(row.get('decision')) in clocks:
            turn, history = clocks[row['decision']]
            yield dict(turn=turn, history=history) | row
        else:
            yield row


def disagrees(trace, receipt):
    """Different actors, targets or actions make the controller evidence ambiguous."""
    kind = 'move' if receipt.get('kind') in ('move', 'explore') else 'action'
    if trace['unit'] != receipt.get('unit') or kind != trace['kind']:
        return True
    if kind == 'move':
        return any(k in receipt and receipt[k] != v for k, v in zip('xyz', trace['destination']))
    return (trace['ability'].casefold() != str(receipt.get('ability', '')).casefold()
            or ('target' in receipt and receipt['target'] != trace['target']))


def result_key(row, actor):
    """Match only resolved friendly actions with a known native clock."""
    ability = str(row.get('ability', '')).casefold()
    return row.get('turn'), positive(row.get(actor)), ability


def result_index(records, patrol):
    """Group by native time. The decision printed on a result is its emission context."""
    frames = defaultdict(list)
    for row in records:
        if (row['event'] == 'result' and row.get('source_scope') == 'friendly'
                and str(row.get('interruption', '')).casefold() != 'einterruptionstatus_interrupt'
                and patrol.native_index(row.get('history')) >= 0 and patrol.native_index(row.get('turn')) >= 0):
            frames[result_key(row, 'source')].append((row['history'], row['seq'], row))
    for group in frames.values():
        group.sort(key=itemgetter(0, 1))
    return frames


def object_slots(records):
    """Keep distinct environmental offers, actual destruction and actor evidence per decision."""
    slots = defaultdict(list)
    for row in records:
        if row['event'] in ('environment_target', 'terrain_event', 'terrain_destroyed', 'terrain_gap'):
            slots[row.get('decision')].append(row)
    return slots


def destroyed_slot(order, choice, result, events):
    """Recover a missing object target only after a unique native shot destroyed that exact slot."""
    target = positive(order.get('target'))
    slot = choice.get('target_index')
    actor = positive(order.get('unit'))
    ability = positive(order.get('ability_id'))
    history = result.get('history')
    if (not target or not actor or not ability or order.get('ability') != 'StandardShot'
            or type(slot) is not int or slot < 0 or result.get('decision') != order['decision']
            or positive(result.get('ability_id')) != ability or positive(result.get('source')) != actor
            or result.get('hit') not in ('eHit_Success', 'eHit_Crit')
            or type(result.get('target')) is not int or result['target'] != 0
            or any(r['event'] == 'terrain_gap' for r in events)):
        return False
    offers = [r for r in events if r['event'] == 'environment_target'
              and positive(r.get('ability_id')) == ability and positive(r.get('unit')) == actor
              and r.get('history') == order['history'] and type(r.get('target_index')) is int
              and r['target_index'] == slot]
    if (len(offers) != 1 or offers[0].get('eligible') is not True or offers[0].get('object_id') != target
            or not order['decision_seq'] < offers[0]['seq'] < result['seq']):
        return False
    frame = [r for r in events if r.get('history') == history]
    strikes = [r for r in frame if r['event'] == 'terrain_event']
    objects = [positive(r.get('object_id')) for r in frame if r['event'] == 'terrain_destroyed']
    return (objects == [target] and any(positive(r.get('target')) == target for r in strikes)
            and all(offers[0]['seq'] < r['seq'] < result['seq'] for r in frame)
            and all(positive(r.get('source_ref')) == positive(r.get('cause_ref')) == actor
                    and type(r.get('target')) is int and r['target'] in (0, target) for r in strikes))


def observed_team(events, history, team, turn):
    """Require one controlling team in the recorded history drain covering the shot."""
    teams = {event.get('active_team') for event in events
             if event['event'] == 'phase' and event.get('phase') == 'autoplay' and event.get('turn') == turn
             and type(event.get('history_drained')) is int and type(event.get('history')) is int
             and 0 <= event['history_drained'] < history <= event['history']}
    return teams == {team}


def panic_boundary(order, choice, first, later, events):
    """Recognize only a contiguous first shot followed by a separate enemy panic chain.

    A repeated actor/ability/target or a changed hit chance alone cannot split an order.
    Native history orders the attack and forced move, even for delayed observations.
    """
    unit, target = positive(order.get('unit')), positive(order.get('target'))
    ability = positive(order.get('ability_id'))
    if (not unit or not target or not ability or not choice or order.get('ability') != 'StandardShot'
            or choice.get('shot_history') != order['history'] or first['history'] != order['history'] + 1
            or first.get('chance') != choice.get('chance') or type(first.get('chance')) is not int
            or not order['seq'] < first['seq'] < later['seq'] or later['history'] <= first['history']
            or not observed_team(events, first['history'], 'eTeam_XCom', order['turn'])
            or not observed_team(events, later['history'], 'eTeam_Alien', order['turn'])
            or any(r.get('decision') != order['decision'] or r.get('ability_id') != ability
                   or r.get('target') != target for r in (first, later))):
        return False
    if any((r['event'] == 'unit_control' and r.get('unit') == unit)
           or (r['event'] == 'phase' and r.get('phase') == 'manual') for r in events):
        return False
    middle = [r for r in events if r['event'] == 'result'
              and r.get('turn') == order['turn'] and first['seq'] < r['seq'] < later['seq']
              and r.get('interruption') != 'eInterruptionStatus_Interrupt'
              and first['history'] < (positive(r.get('history')) or 0) < later['history']]
    spins = [r for r in middle if r.get('ability') == 'Mindspin' and r.get('target') == unit
             and r.get('source_scope') == 'visible_enemy' and positive(r.get('source'))
             and r.get('hit') == 'eHit_Success']
    if len(spins) != 1:
        return False
    spin = spins[0]
    moves = [r for r in middle if r.get('source') == unit and r.get('ability') == 'StandardMove'
             and r.get('source_scope') == 'friendly' and r.get('hit') == 'eHit_Success'
             and spin['seq'] < r['seq'] and spin['history'] < r['history']]
    return len(moves) == 1 and any(
        r['event'] == 'effect_observation' and r.get('unit') == unit and r.get('sealed') == 1
        and r.get('effect_name') == 'Panicked' and r.get('effect_class') == 'X2Effect_Panicked'
        and r.get('applied_by') == spin['source'] and positive(r.get('via_ability'))
        and later['seq'] < r['seq'] and later['history'] <= (positive(r.get('history')) or 0) for r in events)


def find_result(order, following, frames, patrol, evidence, choice=None, events=(), context=()):
    """Bound a result to this decision's native interval, before any gap or manual control."""
    turn, unit, ability = result_key(order, 'unit')
    start = order['history']
    if not unit or turn < 0 or start < 0 or ability in ('', 'none', 'unknown'):
        return None, 'missing_order_context'
    control = bisect_right(evidence.controls, start, key=itemgetter(0))
    if control and evidence.controls[control - 1][2] == 'manual':
        return None, 'manual_control'
    if following is not None and following <= start:
        return None, 'uncertain_boundary'
    window = dict(order, seq=order.get('decision_seq', order['seq']))
    end, boundary, unlocated = patrol.window_boundary(window, None, evidence)
    if following is not None and (end is None or following < end):
        end, boundary = following, None
    gap = bisect_right(evidence.gaps, start, key=itemgetter(1))
    if gap < len(evidence.gaps) and (end is None or evidence.gaps[gap][0] <= end):
        end, boundary = evidence.gaps[gap][0] - 1, 'missing_history'
    group = frames.get((turn, unit, ability), ())
    first = bisect_right(group, start, key=itemgetter(0))
    last = len(group) if end is None else bisect_right(group, end, key=itemgetter(0))
    if unlocated:
        if last != first + 1:
            return None, 'undated_pause'
        through = max(order['seq'], group[first][2]['seq'])
        if patrol.window_boundary(window, None, evidence, through_seq=through)[2]:
            return None, 'undated_pause'
    if last <= first:
        return None, boundary or 'result_not_observed'
    if last == first + 2 and panic_boundary(order, choice, group[first][2], group[first+1][2], context):
        return group[first][2], ('before_panic', group[first + 1][2]['seq'])
    if last != first + 1:
        return None, 'ambiguous_results'
    result = group[first][2]
    if events and choice and destroyed_slot(order, choice, result, events):
        return result, 'destroyed_slot'
    for key in ('target', 'ability_id'):
        if key in order and (key == 'target' or key in result):
            if type(order[key]) is not int or type(result.get(key)) is not int or result[key] != order[key]:
                return None, 'identity_mismatch'
    if order.get('kind') == 'move' and any(k in result and result[k] != order.get(k) for k in 'xyz'):
        return None, 'destination_mismatch'
    return result, None


STOCK_FIELDS = ('stock', 'miss_damage', 'miss_pierce', 'miss_ignore_armor', 'miss_bypass_shields')


def protected_inputs(data):
    """Validate the explicit v144 stock and shield evidence. Never infer a missing component."""
    for key in ('shield', 'shield_loss'):
        amount = data.get(key)
        if type(amount) not in (int, float) or not 0 <= amount <= 2**24:
            return False
    if data['shield'] != int(data['shield']) or data['shield_loss'] > data['shield']:
        return False
    for key in STOCK_FIELDS[1:]:
        if type(data.get(key)) is not int or not 0 <= data[key] <= 2**24:
            return False
    if data['miss_ignore_armor'] > 1 or data['miss_bypass_shields'] > 1:
        return False
    if data.get('stock') == '-':
        return not any(data[key] for key in STOCK_FIELDS[1:])
    return (isinstance(data.get('stock'), str) and re.fullmatch(r'[^|\r\n]{1,255}', data['stock']) is not None
            and data['miss_damage'] > 0)


def plausible_elimination(data):
    """Only a lethal miss can raise kills above assisted aim. Allow native log rounding."""
    # Both the mean and the fraction can be rounded independently to four decimals.
    if data['loss'] + 0.00005 * (data['hp'] + 1) < data['hp'] * data['kill']:
        return False
    if data['kill'] <= data['hit'] / 100:
        return True
    damage = data['miss_damage']
    if damage <= 0:
        return False
    armor = 0 if data['miss_ignore_armor'] else max(0, data['armor'] - data['pierce'] - data['miss_pierce'])
    shield = 0 if data['miss_bypass_shields'] else data['shield']
    return max(1, damage - armor) >= data['hp'] + shield


def shot_prediction(choice, prefix, protected=False):
    """Read one versioned slot. Keep refused estimates distinct from a measured zero."""
    data = {k.removeprefix(prefix): v for k, v in choice.items() if k.startswith(prefix)}
    gate = data.get('gate')
    if not isinstance(gate, str) or not re.fullmatch('[a-z_]{1,32}', gate):
        return None
    if gate != 'priced':
        blocker = data.get('blocker')
        if (gate in ('source_class', 'target_class') and isinstance(blocker, str)
                and re.fullmatch(r'[A-Za-z0-9_]{1,128}/[A-Za-z0-9_]{1,128}', blocker)):
            return dict(gate=gate, blocker=blocker)
        return {'gate': gate}
    for key, pattern in (('table', r'-?\d{1,10}(?:/\d{1,10}){3}'), ('part', r'\d{1,10}(?:/\d{1,10}){4}')):
        if not isinstance(data.get(key), str) or not re.fullmatch(pattern, data[key]):
            return None
    numeric = ('raw', 'hit', 'hp', 'armor', 'pierce', 'mult', 'kill', 'loss')
    if any(type(data.get(k)) not in (int, float) or abs(data[k]) > 2**31 - 1 or not isfinite(data[k])
           for k in numeric):
        return None
    table = [int(value) for value in data['table'].split('/')]
    if not (type(data['raw']) is int and type(data['hit']) is int
            and sum(table) == 100 and table[-1] == 100 - min(data['raw'], 100)
            and 0 <= data['kill'] <= 1 and 0 <= data['loss'] <= data['hp'] and data['hp'] > 0
            and 0 <= min(data['raw'], 100) <= data['hit'] <= 100 and 0 < data['mult'] <= 1
            and min(data['armor'], data['pierce']) >= 0):
        return None
    fields = ('gate', 'table', 'part', *numeric)
    if protected:
        if not protected_inputs(data) or not plausible_elimination(data):
            return None
        fields += ('shield', 'shield_loss', *STOCK_FIELDS)
    elif data['kill'] > data['hit'] / 100:
        return None
    return {key: data[key] for key in fields}


def bind_shot_fractions(shot, threshold):
    """Recount the disjoint aim and damage weights for one protected v151 shot."""
    normal, crit, graze, _ = map(int, shot['table'].split('/'))
    base, spread, plus, bonus, pierce = map(int, shot['part'].split('/'))
    hit = min(100, shot['raw'])
    if (crit < 0 or not 0 <= graze <= hit or (hit == 100 and graze)
            or spread > 3 or base <= spread or plus > 100 or pierce > 2**24
            or base + spread + int(plus > 0) + bonus > 2**24
            or any(shot[k] != int(shot[k]) for k in ('armor', 'pierce'))):
        return None
    counts = max(0, normal) + shot['hit'] - hit, min(crit, hit - graze), graze
    armor = max(0, shot['armor'] - shot['pierce'])
    miss = bind_damage(shot['miss_damage'], 0 if shot['miss_ignore_armor'] else armor,
                       shot['miss_pierce'], 0 if shot['miss_bypass_shields'] else shot['shield'])
    weight = 100 * (2 * spread + 1)
    outcomes = [(miss, (100 - shot['hit']) * weight)]
    for raw in range(base - spread, base + spread + 1):
        for value, share in ((raw, 100 - plus), (raw + 1, plus)):
            amounts = (value, value + bonus, int(value * shot['mult']))
            outcomes.extend((bind_damage(n, armor, pierce, shot['shield']), count * share)
                            for n, count in zip(amounts, counts))
    reached, kill = (sum(w for n, w in outcomes if n >= limit) / (100 * weight)
                     for limit in (threshold, shot['hp']))
    return reached, kill, 100 - shot['hit'] if miss >= threshold else 0


def bind_shot_prediction(choice, prefix, slot):
    """Validate a slot's optional rescue evidence separately from order acceptance and actual removal."""
    key = prefix + 'shot_bind_'
    data = {k.removeprefix(key): v for k, v in choice.items() if k.startswith(key)}
    if not data:
        return True
    if slot['gate'] != 'priced':
        return False
    if data == {'gate': 'source_unverified'}:
        slot['bind'] = data
        return True
    if (data.get('gate') != 'priced' or not all(positive(data.get(k)) for k in ('victim', 'effect', 'threshold'))
            or data['threshold'] > 2**24 or len({data['effect'], data['victim'], choice['unit'], slot['target']}) != 4
            or any(type(data.get(k)) not in (int, float) or not 0 <= data[k] <= 1 for k in ('release', 'reached'))):
        return False
    fractions = bind_shot_fractions(slot, data['threshold'])
    if fractions is None:
        return False
    reached, kill, miss_pct = fractions
    recorded = choice.get(prefix + 'bind_miss_pct', 0)
    if (type(recorded) is not int or recorded != miss_pct
            or abs(reached - data['reached']) > 0.000051 or abs(kill - slot['kill']) > 0.000051
            or abs(max(kill, reached) - data['release']) > 0.000051):
        return False
    slot['bind'] = dict(gate='priced', effect=data['effect'], victim=data['victim'],
                        threshold=data['threshold'], reached=data['reached'], release=data['release'],
                        miss_pct=miss_pct)
    return True


def shot_comparison(choice, history, protected=False, with_bind=False, stationary=False):
    """Attach the two pre-action predictions only to the same unambiguous receipt."""
    supported = ('standardshot', 'sniperstandardfire', 'pistolstandardshot') if stationary else ('standardshot',)
    if (str(choice.get('ability')).casefold() not in supported or choice.get('kind') != 'action'
            or history < 0 or type(choice.get('shot_history')) is not int or choice['shot_history'] != history
            or not all(positive(choice.get(key)) for key in ('unit', 'ability_id', 'shot_item', 'target'))
            or type(choice.get('target_index')) is not int or choice['target_index'] < 0
            or choice.get('alt_status') not in ('ranked', 'none')):
        return None
    winner = shot_prediction(choice, 'shot_', protected)
    if not winner:
        return None
    result = dict(item=choice['shot_item'], selected=dict(target=choice['target'], **winner))
    if choice['alt_status'] == 'ranked':
        other = shot_prediction(choice, 'alt_shot_', protected)
        if (not other or not positive(choice.get('alt_target')) or choice['alt_target'] == choice['target']
                or type(choice.get('alt_index')) is not int or choice['alt_index'] < 0
                or choice['alt_index'] == choice['target_index']):
            return None
        if (protected and winner['gate'] == other['gate'] == 'priced'
                and any(winner[k] != other[k] for k in (*STOCK_FIELDS, 'part', 'pierce', 'mult'))):
            return None
        result['alternative'] = dict(target=choice['alt_target'], **other)
    if with_bind:
        if not protected or not bind_shot_prediction(choice, '', result['selected']):
            return None
        if 'alternative' in result:
            if not bind_shot_prediction(choice, 'alt_', result['alternative']):
                return None
        elif any(k.startswith('alt_shot_bind_') for k in choice):
            return None
    return result


def cone_comparison(markers, choice, history):
    """Attach one pre-order observation to the exact action or route it describes.

    Preserve the forecast as logged strings. No field proves a hit, collapse or cause of death.
    The optional marker can be flushed after the receipt.
    """
    if len(markers) != 1 or history < 0 or not positive(choice.get('unit')):
        return None
    fields = detail_fields(markers[0])
    if (fields.get('unit') != str(choice['unit']) or fields.get('history') != str(history)
            or fields.get('shot') not in ('StandardShot', 'SniperStandardFire', 'PistolStandardShot')
            or not re.fullmatch(r'[a-z_]{1,64}', fields.get('reason', ''))
            or not all(re.fullmatch(r'[1-9]\d{0,9}', fields.get(k, '')) for k in ('target', 'item', 'ability_id'))
            or not re.fullmatch(r'-?\d{1,10}/-?\d{1,10}/-?\d{1,10}', fields.get('origin', ''))):
        return None
    if fields['reason'] == 'retreat':
        if (choice.get('kind') != 'move' or choice.get('move_planner') != 'cone_retreat'
                or not all(type(choice.get(k)) is int for k in 'xyz')
                or fields.get('destination') != '/'.join(str(choice[k]) for k in 'xyz')
                or fields['destination'] == fields['origin']):
            return None
    elif (choice.get('kind') != 'action' or fields['shot'] != choice.get('ability')
          or any(fields[k] != str(positive(choice.get(k))) for k in ('ability_id', 'target'))):
        return None
    interval = r'(?:unknown|\d{1,10}-\d{1,10}(?:/[1-9]\d{0,9}\.[012]){0,8})'
    if not all(re.fullmatch(interval, fields.get(k, '')) for k in ('on_survival', 'after_move')):
        return None
    if fields['reason'] == 'retreat' and 'unknown' in (fields['on_survival'], fields['after_move']):
        return None
    return dict(marker_seq=markers[0]['seq'], forecast=fields)


def support_policy(value, offers):
    """Decode a forecast against the logged shooter, target and optional partner IDs."""
    parts = value.split('/')
    if len(parts) != 6 or not all(re.fullmatch(r'\d{1,10}', p) for p in parts[:3]):
        return None
    actor, target, partner = map(int, parts[:3])
    if ((actor, target) not in offers or partner == actor
            or bool(partner) != any(unit != actor for unit, _ in offers)
            or (partner and not any(unit == partner for unit, _ in offers))):
        return None
    try:
        exposure, loss, damage = map(float,parts[3:])
    except ValueError:
        return None
    if (not all(isfinite(x) and x >= 0 for x in (exposure, loss)) or exposure > 1.00001
            or not isfinite(damage) or (damage < 0 and damage != -1)):
        return None
    return dict(unit=actor, target=target, partner=partner or None, lethal_exposure=min(1.,exposure),
                ordinary_hp_loss=loss, net_damage=None if damage == -1 else damage)


def support_offers(value):
    """Require one stationary ability and item per shooter, up to four shooters and two targets."""
    links = value.split('/')
    if links[0] or not 2 <= len(links)-1 <= 8:
        return None
    offers = {}
    weapons = {}
    for link in links[1:]:
        if not re.fullmatch(r'(?:[1-9]\d{0,9}\.){4}\d{1,3}', link):
            return None
        unit, ability, item, target, chance = map(int, link.split('.'))
        if chance > 100 or (unit,target) in offers or weapons.setdefault(unit,(ability,item)) != (ability,item):
            return None
        offers[unit,target] = dict(unit=unit,ability_id=ability,item=item,target=target,chance=chance)
    if len(weapons) > 4 or len({target for _,target in offers}) > 2:
        return None
    return offers


def support_forecast(fields, choice, result):
    """Only orders involving the exposed soldier can compete for the actual first shot."""
    offers = support_offers(fields.get('offers',''))
    if not offers or offers.get((choice['unit'],choice['target']),{}).get('ability_id') != choice['ability_id']:
        return None
    reason = result['reason']
    result['offers'] = list(offers.values())
    for key in ('baseline','partner_first','best'):
        if key == 'partner_first' and fields.get(key) == '-' and len({u for u,_ in offers}) == 1:
            continue
        policy = support_policy(fields.get(key,''),offers)
        if policy is None or result['subject'] not in (policy['unit'], policy['partner']):
            return None
        result[key] = policy
    selected = result['baseline' if reason == 'keep' else 'best']
    if (result['baseline']['unit'] != result['subject']
            or selected['unit'] != choice['unit'] or selected['target'] != choice['target']
            or ('partner_first' in result and result['partner_first']['partner'] != result['subject'])
            or (reason == 'fresh_target' and selected['partner'] is not None)
            or (reason == 'support' and selected['partner'] is None)):
        return None
    return result


def support_comparison(markers, choice, history):
    """Match one v146 comparison to the exact opening. Never synthesize a reply or result."""
    if len(markers) != 1 or history < 0 or choice.get('kind') != 'action' or choice.get('ability') not in (
            'StandardShot', 'SniperStandardFire', 'PistolStandardShot'):
        return None
    fields = detail_fields(markers[0])
    if (fields.get('history') != str(history)
            or any(not positive(choice.get(k)) or fields.get(k) != str(choice[k]) for k in ('unit','ability_id','target'))
            or not re.fullmatch(r'[1-9]\d{0,9}', fields.get('subject',''))
            or not re.fullmatch(r'[a-z_]{1,64}', fields.get('route',''))):
        return None
    reason = fields.get('reason')
    result = dict(marker_seq=markers[0]['seq'], subject=int(fields['subject']), reason=reason, route=fields['route'])
    if reason in ('no_partner','incomplete','unavailable','unpriced','missing_winner','inconsistent'):
        return result if choice['unit'] == result['subject'] else None
    if reason not in ('support','keep','fresh_target'):
        return None
    return support_forecast(fields,choice,result)


# Names on the left of the lookup are distinct from a resolved follow-up
# which failed a control or point check. Both can preserve displacement.
PULL_NO_LINK = frozenset("""
    immediate_absent immediate_unknown immediate_name immediate_callback immediate_source
    immediate_target link_absent link_duplicate link_unverified link_self link_unloaded
""".split())
PULL_LINKED = frozenset("""
    declared immediate_hit pull_target control_unreadable control_unknown control_absent
    bound_class bound_name bound_hit bound_callback bound_limit bound_mobility bound_duplicate
    bound_missing sustain_class sustain_hit sustain_name sustain_cleanup sustain_duplicate
    sustain_missing control_target grant_unknown grant_ambiguous grant_missing grant_point
    grant_conditional cost_shape cost_amount cost_point control_aim
""".split())


PULL_LANDINGS = frozenset("""
    bind_possible bind_unknown pull_only outside_bind wall peek high_cover mixed
""".split())
PULL_UNAVAILABLE = frozenset("""
    floor_unknown wrong_floor occupied no_neighbor visible_required condition_unknown
    vacancy_unknown occupancy_unknown no_space
""".split())
PULL_UNCERTAIN = frozenset(('not_visible', 'blocked', 'beyond_sight', 'sight_unknown'))


def pull_sample(fields, position, defense, geometry=False):
    """Read one evaluated lane, distinguishing a link, a control premium and an actual attack."""
    prefix = position + '_'
    keys = ('enemy', 'pull', 'link', 'bind')
    raw = [fields.get(prefix + k, '') for k in keys]
    if not all(re.fullmatch(r'0|[1-9]\d{0,9}', value) for value in raw):
        return None
    enemy, pull, link, bind = map(int, raw)
    gate = fields.get(prefix + 'chain', '').lower()
    landing = fields.get(prefix + 'landing', '').lower()
    if geometry and (landing not in PULL_LANDINGS
                     or (landing in ('bind_possible', 'outside_bind', 'bind_unknown') and gate != 'declared')):
        return None
    priced = gate == 'declared' and (not geometry or landing == 'bind_possible')
    if (not enemy or not pull or enemy == pull or max(enemy, pull, link, bind) > 2147483647
            or link in (enemy, pull) or gate not in (PULL_LINKED if link else PULL_NO_LINK)
            or bind != (link if priced else 0)):
        return None
    try:
        value = float(fields.get(prefix + 'control_value', ''))
    except ValueError:
        return None
    expected = (36 if bind else 12) * min(40, defense) / 100
    if not isfinite(value) or abs(value - expected) > 0.0001:
        return None
    return dict(position=position, enemy=enemy, pull=pull, linked_ability=link or None,
                bind=bind or None, gate=gate, control_value=value, **({'landing': landing} if geometry else {}))


def matches_aid_proposal(fields, choice):
    """Bind the comparison to its cast, redirected recipient or proposed mover."""
    order = fields.get('order')
    if order == '1':
        return (choice.get('kind') == 'move' and choice.get('move_planner') == 'mission'
                and fields.get('route_estimate', '').lower() == 'true'
                and fields.get('recipient') == str(positive(choice.get('unit'))))
    target = 'other' if order == '2' else 'recipient'
    return (order in ('0', '2') and choice.get('kind') == 'action' and choice.get('ability') == 'AidProtocol'
            and fields.get('source') == str(positive(choice.get('unit')))
            and fields.get('pull_cast') == str(positive(choice.get('ability_id')))
            and fields.get(target) == str(positive(choice.get('target'))))


def pull_comparison(markers, choice, history, geometry=False):
    """Recover one v147 or later Aid comparison without borrowing a later Bind or treating it as available."""
    if len(markers) != 1 or history < 0:
        return None
    fields = detail_fields(markers[0])
    if (fields.get('pull_history') != str(history) or fields.get('pull_ready') != 'unverified'
            or fields.get('future_order') != 'unverified' or not matches_aid_proposal(fields, choice)
            or not all(re.fullmatch(r'[1-9]\d{0,9}', fields.get(k, ''))
                       for k in ('defense', 'source', 'recipient', 'pull_cast'))):
        return None
    samples, identities = [], {}
    for position in ('origin', 'end', 'other'):
        if fields.get(position + '_pull') == '0':
            if (fields.get(position + '_bind') != '0'
                    or any(position + suffix in fields for suffix in ('_chain','_link','_enemy','_landing'))
                    or not re.fullmatch(r'0(?:\.0+)?', fields.get(position + '_control_value', ''))):
                return None
            continue
        target = fields.get('other' if position == 'other' else 'recipient', '')
        sample = pull_sample(fields, position, int(fields['defense']), geometry)
        if (sample is None or not re.fullmatch(r'[1-9]\d{0,9}', target)
                or (position == 'end' and fields.get('route_estimate', '').lower() != 'true')):
            return None
        identity = (sample['enemy'], sample['linked_ability'], sample['gate'])
        if identities.setdefault(sample['pull'], identity) != identity:
            return None
        samples.append(dict(sample, recipient=int(target)))
    if samples:
        return dict(marker_seq=markers[0]['seq'], source=int(fields['source']), cast=int(fields['pull_cast']),
                    defense=int(fields['defense']), readiness='unverified', samples=samples)
    return None


def pull_floor(sight, landing, position):
    """Check that the recorded geometric possibility and line are compatible with the sample."""
    if sight in ('excluded', 'too_close', 'too_far'):
        return 0.0 if landing == 'not_checked' else None
    valid = ('current', 'not_visible', 'sight_unknown') if position == 'origin' else (
        'projected', 'blocked', 'beyond_sight', 'sight_unknown')
    if sight not in valid:
        return None
    if landing in PULL_UNAVAILABLE:
        return 0.0
    if landing in PULL_LANDINGS:
        return (36 if landing == 'bind_possible' else 12) * (0.35 if sight in PULL_UNCERTAIN else 1.0)
    return None


def bind_damage(amount, armor, pierce, shield):
    """Replay the SDK's signed piercing and mitigation cap before absorbing shields."""
    reduction = max(0, armor - pierce) if armor else 0
    return max(0, max(1, amount - reduction) - shield) if amount else 0


def bind_impact(token, landing):
    """Validate v149 evidence without interpreting a preview as an enemy order or death."""
    if landing != 'bind_possible':
        return dict(status=token) if token == 'not_applicable' else None
    if token in ('hit_unknown', 'source_unknown', 'actions_unknown', 'defense_unknown', 'preview_unknown'):
        return dict(status=token)
    status, *raw = token.lower().split(',')
    if (status not in ('immune', 'preview') or len(raw) not in (11, 12)
            or not all(re.fullmatch(r'0|-?[1-9][0-9]{0,9}', field) for field in raw)):
        return None
    if len(raw) == 12 and raw[-1] not in ("-1", "1"):
        return None
    support = int(raw.pop()) if len(raw) == 12 else 0
    hp, shield, armor, pierce, low, high, plus, zero, last, inputs, blocked = map(int, raw)
    if last and support:
        return None
    if (not 1 <= hp <= 10000 or not 0 <= shield <= 10000 or not 0 <= armor <= 10000
            or not -10000 <= pierce <= 20000 or not 0 <= plus <= 100 or last not in (0, 1)
            or not 0 <= blocked <= inputs <= 2147483647):
        return None
    if status == 'immune':
        if any((low, high, plus, pierce)):
            return None
    elif not (1 <= low <= high <= 10000 and high == low + (plus > 0)):
        return None
    damage = [bind_damage(n, armor, pierce, shield) for n in (low, high)]
    if zero != sum(weight for n, weight in zip(damage, (100 - plus, plus)) if n >= hp):
        return None
    return dict(status=status, hp=hp, effective_shield=shield, effective_armor=armor, pierce=pierce,
                preview=[low, high], plus_pct=plus, hp_damage=damage, hp_loss=[min(hp, n) for n in damage],
                zero_hp_pct=zero, last_able=bool(last), inputs_now=inputs, excluded=blocked,
                movement='immobilized', future_inputs='unknown', rescue_shot_now=support)


def impact_summary(sample):
    """Separate the conditional immediate result from any later native receipt."""
    impact = sample.get('bind_impact')
    if not impact:
        return ''
    if 'zero_hp_pct' not in impact:
        return f" impact={impact['status']}"
    return (f" if_bound={impact['status']} hp={impact['hp']} damage={impact['hp_damage']}"
            f" hp_loss={impact['hp_loss']} zero_hp={impact['zero_hp_pct']}% last_able={impact['last_able']}"
            f" rescue_shot_now={impact['rescue_shot_now']} immobilized inputs_now={impact['inputs_now']} excluded={impact['excluded']} future_inputs=unknown")


APPROACH_GAPS = frozenset(('tile_unconfirmed', 'path_missing', 'path_unconfirmed', 'move_cost', 'exhausted'))
APPROACH_STOPS = frozenset(('source_unknown', 'budget_unknown', 'insufficient_ap', 'immobile', 'move_unknown',
                            'pull_unknown', 'cooldown', 'cost_unknown', 'source_effect', 'source_condition'))
APPROACH_LINES = PULL_UNAVAILABLE | frozenset(('too_close', 'too_far', 'blocked', 'beyond_sight', 'sight_unknown',
                                               'path_conflict', 'exhausted'))


def read_approach_route(parts, data, target, gate):
    """Check one witnessed path and its ordinary AP price against a conditional budget."""
    if len(parts) != 11 or data['routes'] == 0:
        return None
    if not all(re.fullmatch(r'0|[1-9][0-9]{0,9}', parts[i]) for i in (0, 1, 2, 4, 6, 7, 8, 9)):
        return None
    destination = list(map(int, parts[:3]))
    source = list(map(int, parts[7:10]))
    spent, move, landing = int(parts[4]), int(parts[6]), parts[5]
    try:
        cost, mobility = float(parts[3]), float(parts[10])
    except ValueError:
        return None
    if (max(*source, *destination, move) > 2147483647 or source[2] != destination[2]
            or destination in (source, target) or not move or not 0 < cost <= 32
            or not isfinite(mobility) or mobility <= 0 or spent < 1
            or spent + data['pull_ap'] > data['fresh_ap'] or cost > spent * mobility + 0.001
            or (spent > 1 and cost < (spent - 1) * mobility - 0.001) or landing not in PULL_LANDINGS
            or (landing in ('bind_possible', 'outside_bind', 'bind_unknown') and gate != 'declared')
            or (landing in ('bind_possible', 'outside_bind') and data['bind_wait'] != 0)):
        return None
    return dict(data, source=source, tile=destination, cost=cost, spent=spent, move=move,
                mobility=mobility, landing=landing, ap_after_move=data['fresh_ap'] - spent)


def read_approach(token, target, gate, skip):
    """Preserve unknown paths separately from current cooldowns and supported alternatives."""
    if skip:
        return dict(status=token) if token == 'not_checked' else None
    parts = token.split(',')
    if len(parts) not in (7, 10, 21) or not all(re.fullmatch(r'-1|0|[1-9][0-9]{0,9}', n) for n in parts[1:7]):
        return None
    status = parts[0]
    now, fresh, need, personal, shared, wait = map(int, parts[1:7])
    if (now < 0 or max(now, fresh, need, personal, shared, wait) > 2147483647
            or (gate != 'declared' and wait != -1)):
        return None
    data = dict(status=status, current_ap=now, fresh_ap=fresh, pull_ap=need, local_cooldown=personal,
                global_cooldown=shared, bind_wait=wait)
    if status in APPROACH_STOPS:
        if len(parts) != 7 or (status == 'cooldown' and not (min(personal, shared) >= 0 and max(personal, shared) > 0)):
            return None
        return data
    if (len(parts) < 10 or not 1 <= need < fresh <= 8 or personal != 0 or shared != 0
            or not all(re.fullmatch(r'0|[1-9][0-9]?', n) for n in parts[7:9])):
        return None
    reads, routes = map(int, parts[7:9])
    gap = parts[9]
    if not 0 <= routes <= reads <= 24 or gap not in APPROACH_GAPS | {'none_seen'}:
        return None
    data.update(path_reads=reads, routes=routes, first_gap=gap, exhaustive=False)
    if status == 'possible':
        return read_approach_route(parts[10:], data, target, gate)
    if len(parts) != 10 or (status != 'sample_empty' if not routes else status not in APPROACH_LINES):
        return None
    return data


def movement_floors(direct, landing, approach, impact):
    """Reconstruct two competing floors. Only a verified binding lane can use the impact premium."""
    factor = 1.0
    if 'zero_hp_pct' in impact:
        probability = impact['zero_hp_pct'] / 100
        factor += probability + (1 - probability) * impact['last_able'] / 2
        if impact.get('rescue_shot_now') == -1:
            factor += (1 - probability) / 8
    if landing == 'bind_possible':
        direct *= factor
    future = 0.0
    if approach.get('status') == 'possible':
        future = 0.60 * (36 * factor if approach['landing'] == 'bind_possible' else 12)
    return direct, future


def approach_summary(sample):
    """Label the sampled direction without attributing a choice to the AI."""
    plan = sample.get('approach')
    if not plan:
        return ''
    text = f" approach={plan['status']}"
    if 'current_ap' in plan:
        text += (f" ap_now={plan['current_ap']} conditional_ap={plan['fresh_ap']}"
                 f" cooldowns={plan['local_cooldown']}/{plan['global_cooldown']} bind_wait={plan['bind_wait']}")
    if 'path_reads' in plan:
        text += f" paths={plan['routes']}/{plan['path_reads']} first_gap={plan['first_gap']} exhaustive=False"
    if 'tile' in plan:
        text += (f" potential_source={plan['tile']} cost={plan['cost']:g} ap_left={plan['ap_after_move']}"
                 f" potential_landing={plan['landing']} floors={sample['direct_floor']:g}/{sample['approach_floor']:g}")
    return text


def pull_position(fields, position, observation, with_impact=False, with_approach=False):
    """Validate a movement position, preserving separate raw risk and control floor."""
    prefix = position + '_'
    raw = [fields.get(prefix + key, '') for key in ('x', 'y', 'z', 'enemy', 'pull', 'link')]
    if not all(re.fullmatch(r'0|[1-9]\d{0,9}', token) for token in raw):
        return None
    x, y, z, enemy, ability, link = map(int, raw)
    gate = fields.get(prefix + 'chain', '').lower()
    sight = fields.get(prefix + 'sight', '').lower()
    landing = fields.get(prefix + 'landing', '').lower()
    if (not enemy or not ability or enemy == ability or max(x, y, z, enemy, ability, link) > 2147483647
            or link in (enemy, ability) or gate not in (PULL_LINKED if link else PULL_NO_LINK)
            or (landing in ('bind_possible', 'outside_bind', 'bind_unknown') and gate != 'declared')):
        return None
    expected = pull_floor(sight, landing, position)
    if expected is None:
        return None
    extra, approach = {}, {}
    if with_approach:
        skip = sight == 'excluded' or (landing == 'bind_possible' and sight in ('current', 'projected'))
        approach = read_approach(fields.get(prefix + 'approach', '').lower(), [x,y,z], gate, skip)
        if not approach or approach.get('move') in (enemy, ability, link):
            return None
    if with_impact:
        effective = 'bind_possible' if approach.get('landing') == 'bind_possible' else landing
        impact = bind_impact(fields.get(prefix + 'impact', '').lower(), effective)
        if not impact:
            return None
        extra['bind_impact'] = impact
        direct, future = movement_floors(expected, landing, approach, impact)
        expected = max(direct, future)
        if with_approach:
            extra.update(approach=approach, direct_floor=direct, approach_floor=future)
    try:
        floor = float(fields[prefix + 'floor'])
        base = float(fields[prefix + 'base'])
        pair_cost = marker_number(fields.get(prefix + 'pair_cost', '0'))
        if pair_cost not in (0, 18):
            return None
        if pair_cost:
            extra['pair_cost'] = pair_cost
    except (ValueError, KeyError):
        return None
    if (not isfinite(base) or not isfinite(floor) or abs(expected - floor) > 0.0001
            or (base != -1 if observation else base < 0)):
        return None
    return dict(tile=[x, y, z], enemy=enemy, pull=ability, linked_ability=link or None, gate=gate,
                sight=sight, landing=landing, floor=floor,
                ordinary=None if observation else base, adjusted=None if observation else max(base, floor) + pair_cost, **extra)


def compatible_approaches(origin, end, actor):
    """Check that the two samples agree on the same actor, lane and shared scan."""
    left, right = origin['approach'], end['approach']
    if any(p.get('move') == actor or p.get('tile') == origin['tile'] for p in (left,right)):
        return False
    if origin['enemy'] != end['enemy']:
        return True
    keys = ('source', 'move', 'mobility', 'fresh_ap', 'current_ap', 'routes', 'path_reads', 'first_gap')
    if origin['pull'] == end['pull']:
        keys += ('pull_ap', 'local_cooldown', 'global_cooldown', 'bind_wait')
    return all(left[k] == right[k] for k in keys if k in left and k in right)


def movement_geometry(markers, history, start, choice, with_impact=False, with_approach=False):
    """Attribute each proposal to its mover. A matching chosen endpoint still needs a native receipt."""
    samples, seen = [], set()
    for marker in markers:
        fields = detail_fields(marker)
        scope = fields.get('scope')
        if (history < 0 or marker['seq'] <= start or (choice and marker['seq'] >= choice['seq'])
                or fields.get('history') != str(history) or fields.get('ready') != 'unverified'
                or scope not in ('priced', 'observation', 'risk_veto')
                or not re.fullmatch(r'[1-9]\d{0,9}', fields.get('unit', ''))):
            return []
        actor = int(fields['unit'])
        origin, end = (pull_position(fields, key, scope == 'observation', with_impact, with_approach)
                       for key in ('origin', 'end'))
        if (actor in seen or actor > 2147483647 or not origin or not end or origin['tile'] == end['tile']
                or actor in (origin['enemy'], end['enemy'], origin['pull'], end['pull'])
                or actor in (origin['linked_ability'], end['linked_ability'])
                or (with_approach and not compatible_approaches(origin, end, actor))
                or (with_impact and origin['linked_ability'] and origin['linked_ability'] == end['linked_ability']
                    and (origin['enemy'] != end['enemy'] or (origin['bind_impact']['status'] != 'not_applicable'
                         and end['bind_impact']['status'] != 'not_applicable'
                         and origin['bind_impact'] != end['bind_impact'])))
                or (origin['pull'] == end['pull'] and any(origin[k] != end[k]
                    for k in ('enemy', 'linked_ability', 'gate')))):
            return []
        seen.add(actor)
        matched = (scope != 'risk_veto' and choice.get('kind') == 'move' and choice.get('move_planner') == 'mission'
                   and positive(choice.get('unit')) == actor and [choice.get(k) for k in 'xyz'] == end['tile'])
        samples.append(dict(marker_seq=marker['seq'], unit=actor, scope=scope, matches_choice=matched,
                            readiness='unverified', origin=origin, end=end))
    return samples


def retreat_price(token, position, actor, adjusted):
    """Check a compact v152 endpoint against the existing conditional impact and movement weights."""
    parts = token.lower().split(',', 7)
    if len(parts) != 8 or not all(re.fullmatch(r'[1-9]\d{0,9}', raw) for raw in parts[2:4]):
        return None
    try:
        ordinary, floor = map(float, parts[:2])
    except ValueError:
        return None
    enemy, ability = map(int, parts[2:4])
    sight, landing, future, damage = parts[4:]
    direct = pull_floor(sight, landing, position)
    witnessed = sight in ('current', 'projected') and landing == 'bind_possible'
    if (direct is None or len({actor, enemy, ability}) != 3 or max(enemy, ability) > 2147483647
            or not isfinite(ordinary) or ordinary < 0 or not isfinite(floor) or floor < 0
            or abs(max(ordinary, floor) - adjusted) > 0.0001
            or (future == 'not_checked') != (witnessed or sight == 'excluded')
            or (future not in ('not_checked', 'unconfirmed') and future not in PULL_LANDINGS)):
        return None
    impact = bind_impact(damage, future if future == 'bind_possible' else landing)
    if not impact:
        return None
    plan = dict(status='possible', landing=future) if future in PULL_LANDINGS else {}
    expected = max(movement_floors(direct, landing, plan, impact))
    if abs(expected - floor) > 0.0001:
        return None
    return dict(ordinary=ordinary, floor=floor, adjusted=adjusted, enemy=enemy, pull=ability, sight=sight,
                landing=landing, after_move=future, bind_impact=impact, bind_line=witnessed or future == 'bind_possible')


def retreat_pair(fields, actor, before, after):
    """Validate both positions and retain a separate Bind witness even when a different lane wins."""
    origin = retreat_price(fields.get('price_before', ''), 'origin', actor, before)
    end = retreat_price(fields.get('price_after', ''), 'end', actor, after)
    raw = fields.get('bind_reply', '')
    if not origin or not end or not re.fullmatch(r'0|[1-9]\d{0,9}', raw):
        return None
    reply = int(raw)
    if (reply > 2147483647 or reply in (actor, origin['pull'], end['pull'])
            or (end['bind_line'] and not 0 < reply <= end['enemy'])
            or (origin['pull'] == end['pull'] and origin['enemy'] != end['enemy'])
            or (fields['reason'] == 'bind_remains' and not reply)
            or (reply and fields['prefer_move'].lower() == 'true')):
        return None
    return dict(origin=origin, end=end, bind_source=reply or None)


def last_retreat(markers, history, start):
    """Read a deferred ranged comparison in its original decision, independently of any later order."""
    if len(markers) != 1 or history < 0 or markers[0]['seq'] <= start:
        return None
    fields = detail_fields(markers[0])
    gate = fields.get('pull_gate')
    if (gate not in ('route', 'unavailable', 'incomplete', 'priced') or fields.get('route_history') != str(history)
            or fields.get('enemy_readiness') != 'unknown' or fields.get('route_status') != 'qualified'
            or fields.get('prefer_move', '').lower() not in ('true', 'false') or not fields.get('reason')):
        return None
    try:
        actor, step, source = (int(fields[k]) for k in ('unit', 'stop_step', 'stop_source'))
        before, peak, after = (float(fields['risk_' + k]) for k in ('before', 'peak', 'after'))
    except (KeyError, ValueError):
        return None
    reason = fields['reason']
    prefer = fields['prefer_move'].lower() == 'true'
    if (not 0 < actor <= 2147483647 or not 0 <= source <= 2147483647 or source == actor or not -1 <= step <= 31
            or not all(isfinite(v) and (v >= 0 or v == -1) for v in (before, peak, after))
            or (peak == -1) != (after == -1) or (after < 0 and gate != 'route')
            or (after >= 0 and (step != -1 or before < 0))
            or (source > 0) != (reason == 'new_exposure') or (source and step <= 0)
            or prefer != (reason == 'escape_lethal_reply') or (prefer and gate in ('route', 'incomplete'))
            or (gate == 'incomplete') != (reason == 'unverified_pull')
            or (gate != 'priced' and (reason == 'bind_remains' or 'bind_reply' in fields))):
        return None
    review = dict(unit=actor, gate=gate, reason=reason, marker_seq=markers[0]['seq'],
                  prefer_move=prefer, readiness='unknown',
                  stop_step=None if step < 0 else step, stop_source=source or None,
                  before=None if before < 0 else before, ordinary_peak=None if peak < 0 else peak,
                  after=None if after < 0 else after)
    if gate == 'priced':
        pair = retreat_pair(fields, actor, before, after)
        if not pair:
            return None
        review.update(pair)
    return review


def retreat_summary(review):
    """Describe the proposed route and cause of a veto without turning missing values into zeros."""
    line = (f"last soldier unit={review['unit']} {review['reason']} pull={review['gate']}"
            f" prefer_move={review['prefer_move']} ordinary_peak={review['ordinary_peak']}")
    if review['stop_step'] is not None:
        line += f" step={review['stop_step']} source={review['stop_source']}"
    if review['gate'] != 'priced':
        return line + f" before={review['before']} after={review['after']}"
    for key in ('origin', 'end'):
        sample = review[key]
        line += (f" {key} ordinary={sample['ordinary']:g} floor={sample['floor']:g} adjusted={sample['adjusted']:g}"
                 f" enemy={sample['enemy']} sight={sample['sight']} landing={sample['landing']}"
                 f" after_move={sample['after_move']}")
    return line + f" bind_source={review['bind_source']} readiness=unknown"


def marker_int(token, low=0, high=2147483647):
    """Read one bounded native ID, count or index from a marker."""
    if not re.fullmatch(r'-?(0|[1-9][0-9]{0,9})', token) or not low <= int(token) <= high:
        raise ValueError('invalid integer')
    return int(token)


def marker_number(token):
    """Reject non-finite, malformed and overflowing UnrealScript floats."""
    if not re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', token) or not abs(float(token)) <= 3.403e38:
        raise ValueError('invalid score')
    return float(token)


def aid_gun_price(gun, defense, revision):
    """Match the recorder's integer aim, clamped reduction and lethal/crit coefficients."""
    if revision not in ('mission-report-v207', 'mission-report-v208'):
        return any(abs(gun - amount * min(1, defense / 20)) <= .0001 for amount in (0, 6, 10))
    if gun == 0:
        return True
    rates = (6, 10, 9, 15) if revision == 'mission-report-v208' else (6, 10)
    if not defense or gun < 0 or gun > max(rates) + .0001:
        return False
    # Above 100 aim only the unabsorbed integer defense matters, at most 20.
    weights = (min(20, aim, defense) / 20 * (.5 + aim / 200) for aim in range(1, 101))
    return (any(abs(gun - rate * weight) <= .0001 for weight in weights for rate in rates)
            or any(abs(gun - rate * points / 20) <= .0001
                   for points in range(1, min(20, defense) + 1) for rate in rates))


def aid_recipient(index, token, caster=None, revision=None):
    """Validate a native slot against the v153 risk floor and the single control premium."""
    target, reason, *values = token.split(',')
    row = dict(index=index, target=marker_int(target, 0 if reason == 'missing' else 1), reason=reason)
    if not values and reason in ('missing', 'dead', 'incapacitated', 'not_friendly', 'civilian', 'cosmetic', 'active'):
        return row
    gun = kit = 0
    if len(values) == 12:
        gun, kit = map(marker_number, values[-2:])
        values = values[:-2]
        row.update(gun_value=gun, kit_value=kit)
    hp, maximum, threats, ordinary, risk, bonus, pull, bind, score, defense = values
    hp, maximum, ordinary, risk, bonus, score = map(marker_number, (hp, maximum, ordinary, risk, bonus, score))
    threats, pull, bind, defense = map(marker_int, (threats, pull, bind, defense))
    premium = (36 if bind else 12) * min(40, defense) / 100 if pull else 0
    effective = max(6, ordinary) if premium else ordinary
    # The native decision uses an unrounded float. A value just below six can print as six.
    rejected = reason == 'below_threshold' and effective <= 6 and not premium
    expected = 'no_threat' if not threats else 'below_threshold' if rejected or effective < 6 else 'qualified'
    price = -10000
    if expected == 'qualified':
        price = 16 + min(20, effective * .4) + (1 - min(1, hp / max(1, maximum))) * 24
    if (reason != expected or min(hp, maximum, ordinary) < 0 or (not threats and ordinary)
            or (kit and (kit != 4 or row['target'] != caster or not defense))
            or ((kit or gun) and expected != 'qualified')
            or not aid_gun_price(gun, defense, revision)
            or (bind and (not pull or bind == pull))
            or (pull and (not defense or not threats)) or abs(premium - bonus) > .0001
            or abs(effective - risk) > .0001 or abs(price + premium + gun + kit - score) > .002):
        raise ValueError('inconsistent recipient')
    return dict(row, hp=hp, max_hp=maximum, threats=threats, ordinary=ordinary, risk=risk,
                defense=defense or None, control=bonus, pull=pull or None, bind=bind or None, score=score)


def aid_winner(fields, rows):
    """Keep the original slot, including ties. Only one recipient gets a projected attack."""
    best = marker_int(fields['best'], -1, len(rows) - 1)
    priced = [r for r in rows if r['reason'] == 'qualified']
    if not priced and best == -1 and not fields.keys() & {'retained', 'follow', 'follow_target', 'total'}:
        return None
    if best < 0 or rows[best] not in priced or any(r['score'] > rows[best]['score'] for r in priced):
        raise ValueError('invalid winner')
    winner = rows[best]
    for row in priced:
        row['reason'] = ('selected' if row is winner else
                         'lower_score' if row['score'] < winner['score'] else 'same_displayed_score')
    retained, total = map(marker_number, (fields['retained'], fields['total']))
    ability, target = map(marker_int, (fields['follow'], fields['follow_target']))
    expected = max(winner['score'], retained + min(20, winner['score'] * .5))
    if (retained < 0 or bool(ability) != bool(retained) or bool(target) != bool(ability)
            or abs(total - expected) > .0002):
        raise ValueError('invalid retained attack')
    return dict(index=best, target=winner['target'], retained=retained, follow=ability or None,
                follow_target=target or None, total=total)


def aid_chunks(parts):
    """Require matching headers and unique contiguous groups of up to four slots."""
    header, slots, offsets = None, {}, set()
    for part in parts:
        fixed = {k: v for k, v in part.items() if not k.startswith('slot_') and k != 'offset'}
        if header is not None and fixed != header:
            raise ValueError('different headers')
        header = fixed
        if fixed['gate'] != 'scored':
            if len(parts) != 1 or fixed != part:
                raise ValueError('unexpected slots')
            continue
        count = marker_int(fixed['targets'], 1, 16)
        start = marker_int(part['offset'], 0, count - 1)
        keys = {f'slot_{i}': i for i in range(start, min(start + 4, count))}
        if start % 4 or start in offsets or part.keys() - fixed.keys() != keys.keys() | {'offset'}:
            raise ValueError('invalid chunk')
        offsets.add(start)
        slots.update({index: part[k] for k, index in keys.items()})
    return header, slots


def aid_offer(parts, revision=None):
    """Classify missing, disabled and scored offers without filling in absent prices."""
    fields, slots = aid_chunks(parts)
    unit, ability, player = (marker_int(fields[k], 1) for k in ('unit', 'ability_id', 'player'))
    gate = fields['gate']
    result = dict(unit=unit, ability_id=ability, player=player, gate=gate)
    if unit == ability or (gate != 'scored' and fields.keys() & {
            'uncertain', 'best', 'total', 'retained', 'follow', 'follow_target'}):
        raise ValueError('inconsistent offer')
    if gate in ('interrupted', 'ambiguous', 'cache_missing'):
        if len(fields) != 5:
            raise ValueError('unexpected evidence')
        return result
    local = marker_int(fields['local_id'])
    if not local and fields.keys() & {'local_score', 'local_slot'}:
        raise ValueError('unexpected local choice')
    result['local'] = (dict(ability_id=local, index=marker_int(fields['local_slot'], -1),
                            score=marker_number(fields['local_score'])) if local else None)
    if gate == 'offer_missing':
        if 'code' in fields or 'targets' in fields or local == ability:
            raise ValueError('contradictory offer')
        return result
    code, count = fields['code'], marker_int(fields['targets'])
    flags = {'true': True, 'false': False}
    triggered, free = flags[fields['input'].lower()], flags[fields['free'].lower()]
    result.update(code=code, targets=count, input=triggered, free=free)
    available = code.lower() == 'aa_success' and triggered and not free
    expected = ('unavailable' if not available else 'no_targets' if not count else
                'unexamined' if gate == 'unexamined' else 'limited' if count > 16 else 'scored')
    if not code or gate != expected or (local == ability and gate not in ('scored', 'limited')):
        raise ValueError('inconsistent native status')
    if gate != 'scored':
        return result
    if len(slots) != count:
        return dict(unit=unit, ability_id=ability, player=player, gate='incomplete')
    rows = [aid_recipient(i, slots[i], unit, revision) for i in range(count)]
    winner = aid_winner(fields, rows)
    if ((winner and (not local or result['local']['score'] < winner['total']))
            or (local == ability and (not winner or result['local']['index'] != winner['index']
                                      or result['local']['score'] != winner['total']))):
        raise ValueError('invalid caster selection')
    return dict(result, recipients=rows, uncertain=flags[fields['uncertain'].lower()], winner=winner)


def aid_timing(fields, offers, history):
    """Match the timing comparison to the caster's original positive slot in this frame."""
    cast = marker_int(fields['timing_cast'], 1)
    source = marker_int(fields['source'], 1)
    offer, = [o for o in offers if o['ability_id'] == cast and o['unit'] == source]
    order = marker_int(fields['order'], 0, 2)
    recipient = marker_int(fields['recipient'], 1)
    if (marker_int(fields['timing_history']) != history or not offer.get('winner')
            or fields.get('pull_cast', str(cast)) != str(cast)
            or fields.get('pull_history', str(history)) != str(history)
            or offer['winner']['target'] != recipient or not offer['local'] or offer['local']['ability_id'] != cast
            or not re.fullmatch(r'[a-zA-Z0-9_]+', fields['reason'])):
        raise ValueError('inconsistent timing')
    result = dict(ability_id=cast, unit=source, recipient=recipient, reason=fields['reason'],
                  order=('keep', 'move_first', 'redirect')[order])
    if order == 2:
        other = marker_int(fields['other'], 1)
        if other == recipient or not any(r['target'] == other and r.get('score', 0) > 0 for r in offer['recipients']):
            raise ValueError('invalid redirect')
        result['other'] = other
    return result


def aid_plan(fields, history, choice, offers):
    """Keep the plan distinct from a possibly delayed or rejected dispatch receipt."""
    kind = fields['plan']
    unit, score = marker_int(fields['unit'], 1), marker_number(fields['score'])
    if kind not in ('move', 'action', 'area') or marker_int(fields['history']) != history:
        raise ValueError('invalid plan')
    check = dict(unit=unit, kind=kind, score=score)
    if kind != 'move':
        check['ability_id'] = marker_int(fields['ability_id'], 1)
    if kind == 'action':
        check['target_index'] = marker_int(fields['target_index'], -1)
    for offer in offers:
        if check.get('ability_id') != offer['ability_id']:
            continue
        if unit != offer['unit'] or kind != 'action' or check['target_index'] < 0:
            raise ValueError('invalid Aid plan')
        if choice.get('ability', 'AidProtocol') != 'AidProtocol':
            raise ValueError('conflicting ability')
        if offer['gate'] == 'scored':
            slot = check['target_index']
            if slot >= offer['targets'] or offer['recipients'][slot].get('score', 0) <= 0:
                raise ValueError('invalid planned slot')
            check['target'] = offer['recipients'][slot]['target']
        elif offer['gate'] in ('no_targets', 'offer_missing', 'unavailable'):
            raise ValueError('unavailable plan')
    if any(k in choice and choice[k] != value for k, value in check.items()):
        raise ValueError('conflicting receipt')
    return check


def aid_review(markers, plans, timings, history, start, choice, revision=None):
    """Join deferred v153 records by pre-order decision and frame, never by nearest timestamp."""
    grouped = defaultdict(list)
    try:
        if len(plans) > 1 or len(timings) > 1 or any(m['seq'] <= start for m in markers + plans + timings):
            return None
        for marker in markers:
            fields = detail_fields(marker)
            if marker_int(fields['history']) != history:
                return None
            grouped[fields['unit']].append(fields)
        offers = [aid_offer(parts, revision) for parts in grouped.values()]
        if len({o['player'] for o in offers}) != 1 or len({o['ability_id'] for o in offers}) != len(offers):
            return None
        review = dict(offers=offers)
        if plans:
            review['plan'] = aid_plan(detail_fields(plans[0]), history, choice, offers)
        if timings and all(o['gate'] not in ('limited', 'incomplete', 'ambiguous') for o in offers):
            review['timing'] = aid_timing(detail_fields(timings[0]), offers, history)
        return review
    except (ValueError, KeyError):
        return None


def aid_summary(decision, review):
    """Print the native status and every observed slot before timing, plan and separate receipt."""
    prefix = f"    D{decision} Aid"
    for offer in review['offers']:
        line = f"{prefix} unit={offer['unit']} ability={offer['ability_id']} {offer['gate']}"
        if 'code' in offer:
            line += (f" code={offer['code']} input={offer['input']} free={offer['free']} targets={offer['targets']}")
        if 'uncertain' in offer:
            line += f" uncertain={offer['uncertain']}"
        if local := offer.get('local'):
            line += f" local={local['ability_id']} slot={local['index']} score={local['score']:g}"
        elif 'local' in offer:
            line += ' local=none'
        yield line
        for row in offer.get('recipients', ()):
            line = f"      slot={row['index']} target={row['target']} {row['reason']}"
            if 'score' in row:
                line += (f" HP={row['hp']:g}/{row['max_hp']:g} threats={row['threats']}"
                         f" defense={row['defense'] or 'unknown'}"
                         f" ordinary={row['ordinary']:g} risk={row['risk']:g} control={row['control']:g}"
                         f" pull={row['pull']} bind={row['bind']} protection={row['score']:g}")
            if row['reason'] == 'selected':
                best = offer['winner']
                line += (f" retained={best['retained']:g} follow={best['follow']}/{best['follow_target']}"
                         f" total={best['total']:g}")
            yield line
    for stage in ('timing', 'plan'):
        if stage in review:
            yield f"{prefix} {stage} " + ' '.join(f"{k}={v}" for k, v in review[stage].items())


def wounded_line(fields, after_ap, geometry):
    """Separate AP affordability, observed exclusions and an actual paired projection."""
    coverage = fields['shot_coverage']
    counts = {k: marker_int(fields['shot_' + k], 0, 16)
              for k in ('pairs', 'blocked', 'filtered', 'invalid', 'projected')}
    total = counts.pop('pairs')
    known = sum(counts.values())
    if (known > total or coverage not in ('complete', 'partial', 'limited', 'empty')
            or (coverage == 'complete' and (not total or known != total))
            or (coverage == 'empty' and (total or after_ap))):
        raise ValueError('inconsistent shot coverage')
    pair_keys = {'paired_ability', 'paired_weapon', 'paired_target', 'paired_slot', 'paired_ap'}
    result = dict(coverage=coverage, pairs=total, **counts)
    before = marker_int(fields['paired_chance_now'], 0, 100)
    projected = marker_int(fields['estimated_chance_after'], 0, 95)
    if counts['projected']:
        ability, weapon, target = (marker_int(fields['paired_' + k], 1) for k in ('ability', 'weapon', 'target'))
        value = marker_number(fields['paired_ap'])
        if (len({ability, weapon, target, int(fields['unit'])}) != 4 or not before
                or not 0 < value <= after_ap or geometry <= 0):
            raise ValueError('inconsistent shot pair')
        result['pair'] = dict(ability_id=ability, weapon=weapon, target=target,
                              index=marker_int(fields['paired_slot'], 0, 7), ap_value=value,
                              native_chance=before, projected_chance=projected)
        expected = 'nominal_geometry'
    else:
        if before or projected or pair_keys & fields.keys():
            raise ValueError('unexpected shot pair')
        if after_ap == 0:
            expected = 'no_current_shot_retained_by_ap'
            if total:
                raise ValueError('unaffordable shot pair')
        else:
            expected = 'excluded' if coverage == 'complete' else 'unknown'
        if geometry != (-1 if expected == 'unknown' else 0):
            raise ValueError('inconsistent shot geometry')
    if fields['wounded_compare'] != expected:
        raise ValueError('conflicting shot basis')
    return dict(result, basis=expected, geometry=None if geometry < 0 else geometry)


def wounded_price(fields, revision=None):
    """Validate the v154 opportunity cost, including waived penalties and rounded boundary values."""
    now, ap, geometry, credit, hp, weight, start, end, base, score = (
        marker_number(fields[k]) for k in ('shot_now', 'shot_after_ap', 'shot_after_geometry',
                                          'shot_credit', 'effective_hp', 'standing_threat_weight',
                                          'risk_before', 'risk_after', 'score_before', 'score_after'))
    if not (0 <= ap <= now and now > 0 and hp >= 0 and 0 <= weight <= 1 and min(start, end) >= 0):
        raise ValueError('invalid wounded comparison')
    result = wounded_line(fields, ap, geometry)
    reduction = start - end
    premium = marker_number(fields.get('escape_premium', '0'))
    if premium:
        expected = min(6, max(0, (reduction - 40) * .1 - now * .04))
        if (result['basis'] != 'excluded' or hp <= 0 or credit != -1 or premium < 0
                or fields['standing_threat_coverage'] != 'complete' or abs(expected - premium) > .002
                or marker_number(fields['nominal_incoming_before']) < hp
                or marker_number(fields['nominal_incoming_damage']) != 0):
            raise ValueError('invalid escape premium')
        result['escape_premium'] = premium
    lost = marker_number(fields.get('lost_volley', '0'))
    if lost:
        if (revision != 'mission-report-v208' or hp <= 0 or hp > 2 or ap or weight or credit != -1 or premium
                or fields['standing_threat_coverage'] != 'complete' or marker_number(fields['nominal_incoming_before'])
                or marker_number(fields['nominal_incoming_damage'])
                or not any(abs(lost - min(12, now * .4, heal * 5)) < .002 for heal in (1, 2, 3))):
            raise ValueError('invalid lost volley')
        result['lost_volley'] = lost
    if credit == -1:
        expected = max(min(3, base), base - lost) if lost and base > 2 else base - lost
        if abs(score - expected - premium) > .002 or (hp > 0 and (reduction < 7.9998 or weight > 0)):
            raise ValueError('invalid waiver')
        pricing = 'lost_volley' if lost else 'waived'
    else:
        expected = geometry if geometry >= 0 else ap * .65
        if abs(credit - expected) > .0002 or (reduction > 8.0002 and not weight) or hp <= 0:
            raise ValueError('invalid shot credit')
        loss = max(0, now - credit)
        penalties = [loss] if reduction < 8.0002 else []
        if reduction > 7.9998:
            penalties.append(loss + 16 * weight)
        floor = min(3, base) if base > 2 else float('-inf')
        if not any(abs(max(floor, base - p) - score) < .002 for p in penalties):
            raise ValueError('inconsistent wounded score')
        pricing = 'ap_estimate' if geometry < 0 else 'geometry' if geometry else 'lost'
    return dict(result, now=now, after_ap=ap, pricing=pricing, credit=None if credit < 0 else credit,
                score_before=base, score_after=score)


def wounded_comparisons(markers, history, start, choice, revision=None):
    """Bind each pre-order candidate to its actual frame and tile, even when another action won."""
    seen, entries = set(), []
    try:
        for marker in markers:
            fields = detail_fields(marker)
            if fields.get('wounded_compare') == 'stale':
                continue
            unit = marker_int(fields['unit'], 1)
            tile = [marker_int(fields['shot_' + axis], -2147483648) for axis in 'xyz']
            if (unit in seen or marker_int(fields['shot_history']) != history or marker['seq'] <= start
                    or (choice and marker['seq'] >= choice['seq'])):
                return []
            seen.add(unit)
            match = (choice.get('kind') == 'move' and choice.get('move_planner') == 'mission'
                     and positive(choice.get('unit')) == unit and tile == [choice.get(k) for k in 'xyz'])
            entries.append(dict(wounded_price(fields, revision), unit=unit, history=history, tile=tile,
                                marker_seq=marker['seq'], matches_choice=match))
    except (ValueError, KeyError):
        return []
    return entries


def wounded_summary(row):
    """Show the forecast separately from the reported response to the actual order."""
    geometry = 'unknown' if row['geometry'] is None else f"{row['geometry']:g}"
    credit = 'waived' if row['credit'] is None else f"{row['credit']:g}"
    line = (f"wounded unit={row['unit']} history={row['history']} tile={row['tile']} "
            f"matches_choice={row['matches_choice']} shot_now={row['now']:g} after_ap={row['after_ap']:g} "
            f"geometry={geometry} basis={row['basis']} coverage={row['coverage']} pairs={row['pairs']} "
            f"blocked={row['blocked']} filtered={row['filtered']} invalid={row['invalid']} "
            f"projected={row['projected']} pricing={row['pricing']} credit={credit} "
            f"score={row['score_before']:g}->{row['score_after']:g}")
    if 'lost_volley' in row:
        line += f" lost_volley={row['lost_volley']:g}"
    if 'escape_premium' in row:
        line += f" escape_premium={row['escape_premium']:g}"
    if pair := row.get('pair'):
        line += (f" ability={pair['ability_id']} weapon={pair['weapon']} target={pair['target']} "
                 f"slot={pair['index']} paired_ap={pair['ap_value']:g} "
                 f"chance={pair['native_chance']}->{pair['projected_chance']}")
    return line


def hunker_source(token, defense, dodge):
    """Decode one hostile's stat gates and actual contribution, including mixed rolls."""
    enemy, mode, bypass, unknown, risk, used = token.split(',')
    flags = {'true': True, 'false': False}
    bypass, unknown, used = (flags[x.lower()] for x in (bypass, unknown, used))
    risk = marker_number(risk)
    if (risk < 0 or mode not in ('both', 'defense', 'dodge', 'bypass', 'unknown')
            or (mode == 'bypass' and (not bypass or unknown)) or (mode == 'unknown' and not unknown)
            or used != ((mode in ('both', 'defense') and defense > 0) or (mode in ('both', 'dodge') and dodge > 0))):
        raise ValueError('inconsistent Hunker source')
    return dict(enemy=marker_int(enemy, 1), mode=mode, has_bypass=bypass, uncertain=unknown, risk=risk, used=used)


def hunker_offer(fields, history, owner, choice):
    """Label the recorded pre-order score without inferring activation or re-running combat scoring."""
    flags = {'true': True, 'false': False}
    unit, ability, player = (marker_int(fields[k], 1) for k in ('unit', 'ability_id', 'owner'))
    limited, burning, concealed = (flags[fields[k].lower()] for k in ('limited', 'burning', 'concealed'))
    hp, defense, dodge, risk, score = (marker_number(fields[k]) for k in
                                       ('hp_fraction', 'defense', 'dodge', 'risk', 'score'))
    prefix, *tokens = fields['sources'].split('/')
    if (prefix != 'list' or len(tokens) > 16 or (limited and tokens) or player != owner
            or marker_int(fields['frame']) != history or hp < 0 or risk < 0 or not 1 <= score <= 130):
        raise ValueError('invalid Hunker offer')
    sources = [hunker_source(t, defense, dodge) for t in tokens]
    ids = {s['enemy'] for s in sources}
    if len(ids) != len(sources) or unit in ids or (risk and not any(s['used'] for s in sources)):
        raise ValueError('invalid Hunker contacts')
    basis = ('burning' if burning else 'concealed' if concealed else 'limited' if limited else
             'exposure' if risk else 'no_credit')
    match = (choice.get('kind') == 'action' and choice.get('unit') == unit
             and choice.get('ability_id') == ability and choice.get('target') in (unit, 0, None))
    return dict(unit=unit, ability_id=ability, owner=player, history=history, hp_fraction=hp,
                defense=None if limited else defense, dodge=None if limited else dodge, limited=limited,
                burning=burning, concealed=concealed, melee=None if limited else marker_int(fields['melee']),
                sources=sources, risk=risk, basis=basis, score=score, matches_choice=match)


def hunker_offers(markers, history, start, owner, choice):
    """Accept deferred rows only for a unique ability in the same decision, frame and local turn."""
    offers = []
    seen = set()
    try:
        for marker in markers:
            offer = hunker_offer(detail_fields(marker), history, owner, choice)
            if marker['seq'] <= start or offer['ability_id'] in seen:
                return []
            seen.add(offer['ability_id'])
            offers.append(offer)
    except (KeyError, ValueError):
        return []
    return offers


def hunker_summary(row):
    """Show the candidate separately from the history-based Hunker Down outcome."""
    sources = [f"{s['enemy']}:{s['mode']} risk={s['risk']:g} used={s['used']} "
               f"bypass={s['has_bypass']} uncertain={s['uncertain']}" for s in row['sources']]
    stats = ('defense=? dodge=? melee=?' if row['limited'] else
             f"defense={row['defense']:g} dodge={row['dodge']:g} melee={row['melee']}")
    return (f"HunkerDown offer unit={row['unit']} ability={row['ability_id']} history={row['history']} "
            f"matches_choice={row['matches_choice']} basis={row['basis']} score={row['score']:g} "
            f"hp_fraction={row['hp_fraction']:g} {stats} risk={row['risk']:g} limited={row['limited']} "
            f"burning={row['burning']} concealed={row['concealed']} sources=[{', '.join(sources)}]")


def pair_matches(row, choice):
    """Match the proposed first order by owner, native slot and target or by the full move endpoint."""
    kind = row['initial'] if row['plan'] == 'keep' else row['plan']
    if kind == 'move':
        return (choice.get('kind') == 'move' and choice.get('unit') == row['partner']
                and choice.get('move_planner') == 'mission' and 'tile' in row
                and row['tile'] == [choice.get(axis) for axis in 'xyz'])
    actor = row['medic'] if kind in ('aid', 'medic_shot') else row['partner']
    if choice.get('kind') != 'action' or choice.get('unit') != actor:
        return False
    if kind == 'hunker':
        return (choice.get('ability') == 'HunkerDown' and choice.get('ability_id') == row['hunker_id']
                and choice.get('target') in (actor, 0, None))
    if kind == 'aid':
        ability, target, slot = row['cast'], row['partner'], row['patient_slot']
        if choice.get('ability') != 'AidProtocol':
            return False
    else:
        prefix = 'medic' if kind == 'medic_shot' else 'shot'
        ability, target, slot = row[kind], row[prefix + '_target'], row[prefix + '_slot']
        if choice.get('ability') not in ('StandardShot', 'PistolStandardShot', 'SniperStandardFire'):
            return False
    return (choice.get('ability_id') == ability and choice.get('target') == target
            and choice.get('target_index', slot) == slot)


def pair_prices(fields, row):
    """Decode only completed comparisons. Disabled or unknown alternatives stay explicit."""
    row['tile'] = [marker_int(fields[axis], -2147483648) for axis in 'xyz']
    for key in ('move origin transit end pull_now pull_end self_aid stand_aid transit_aid end_aid '
                'opportunity stand_gain route_gain shot_plan move_plan margin now after_ap geometry '
                'credit relief follow').split():
        row[key] = marker_number(fields[key])
    for key in ('move_ap', 'shot_ap', 'cast_ap', 'follow_ap', 'defense', 'cooldown', 'selected', 'selected_slot'):
        row[key] = marker_int(fields[key], -1 if key in ('shot_ap', 'follow_ap') else 0)
    row['line'], row['reaction'], row['coverage'] = fields['line'], fields['reaction'], fields['coverage']
    row['lanes'] = marker_int(fields['lanes'], 0, 16)
    if (row['line'] not in ('unavailable', 'unknown', 'excluded', 'nominal_geometry', 'no_current_shot_retained_by_ap')
            or row['coverage'] not in ('unavailable', 'partial', 'complete', 'limited', 'empty')
            or row['reaction'] not in ('unknown', 'no_aimed_lane', 'observed_arm')
            or (row['reaction'] == 'no_aimed_lane') != (row['lanes'] == 0)
            or (row['reaction'] == 'observed_arm' and row['lanes'] != 1)
            or row['patient_slot'] < 0 or row['patient_slot'] == row['self_slot']
            or row['defense'] <= 0 or row['cooldown'] <= 0 or row['move'] <= 2 or row['margin'] <= 0
            or bool(row['shot']) != (row['shot_ap'] >= 0)
            or (row['reaction'] != 'observed_arm' and row['transit_aid'] != 0)):
        raise ValueError('inconsistent route or cast')
    expected = {'keep': (0, 0), 'shot': (row['shot'], row['shot_slot']), 'aid': (row['cast'], row['patient_slot'])}
    if (expected[row['plan']] != (row['selected'], row['selected_slot'])
            or (row['plan'] != 'keep' and row['initial'] != 'move')
            or (row['plan'] == 'aid' and row['reaction'] != 'observed_arm')
            or (row['plan'] == 'shot' and (not row['shot'] or row['local_winner'] != row['shot']))):
        raise ValueError('inconsistent first order')


def pair_opening(markers, history, start, owner, choice):
    """Read one deferred v156 forecast, even when the game later refused or superseded the proposal."""
    if len(markers) != 1 or markers[0]['seq'] <= start:
        return None
    fields = detail_fields(markers[0])
    skipped = {'priority', 'contacts', 'cast', 'route', 'shot'}
    complete = {'observe_action_first', 'critical_retreat', 'uncertain_transit', 'keep_move',
                'protectable_position', 'protect_crossing'}
    try:
        row = dict(marker_seq=markers[0]['seq'], history=marker_int(fields['frame']),
                   initial=fields['initial'], gate=fields['gate'], plan=fields['plan'])
        for key in ('owner', 'medic', 'partner', 'cast'):
            row[key] = marker_int(fields[key], 1)
        for key in ('shot', 'shot_target', 'medic_shot', 'medic_target', 'hunker_id', 'local_winner'):
            row[key] = marker_int(fields[key])
        for key in ('initial_value', 'shot_value', 'medic_value', 'medic_hunker', 'hunker'):
            row[key] = marker_number(fields[key])
        for key in ('shot_slot', 'medic_slot', 'patient_slot', 'self_slot'):
            row[key] = marker_int(fields[key], -1, 1) if key in ('patient_slot', 'self_slot') else marker_int(fields[key], 0, 15)
        plan = {'protectable_position': 'shot', 'protect_crossing': 'aid'}.get(row['gate'], 'keep')
        if (row['history'] != history or row['owner'] != owner or row['medic'] == row['partner']
                or row['gate'] not in skipped | complete or row['plan'] != plan
                or row['initial'] not in ('move', 'shot', 'medic_shot', 'hunker')
                or bool(row['shot']) != bool(row['shot_target']) or bool(row['medic_shot']) != bool(row['medic_target'])
                or (row['initial'] != 'move' and not row['hunker_id' if row['initial'] == 'hunker' else row['initial']])):
            return None
        if row['gate'] in complete:
            pair_prices(fields, row)
        elif 'move' in fields or 'selected' in fields:
            return None
        return dict(row, matches_choice=pair_matches(row, choice))
    except (ValueError, KeyError):
        return None


def pair_summary(row):
    """Show the frozen ranking and the independent response without inferring the next command."""
    review = row['pair_opening']
    parts = [f"{key}={value:g}" if isinstance(value, float) else f"{key}={value}"
             for key, value in review.items() if key != 'marker_seq']
    return f"    D{row['decision']} pair opening " + ' '.join(parts) + f" response={row['status']}"


def civilian_probe_counts(fields):
    """Validate legacy shared probes or v207 separate ordinary and rescue budgets."""
    counts = {key: marker_int(fields[key], 0, cap) for key, cap in (
        ('margin', 2147483647), ('reserved_probes', 4), ('ordinary_probes', 24), ('alternate_probes', 4),
        ('probes_left', 28), ('eligible', 24), ('cover_left', 64), ('concealment_left', 6))}
    used = counts['ordinary_probes'] + counts['alternate_probes']
    total = 28 if counts['reserved_probes'] == 4 else 24
    expected = 4 if total == 28 else 1 - counts['margin']
    if counts['margin'] > 1:
        if fields.get('alternate_reason') != 'early_window' or counts['alternate_probes']:
            raise ValueError('invalid early rescue window')
        expected = 0
    if (used + counts['probes_left'] != total or counts['reserved_probes'] != expected
            or counts['ordinary_probes'] + expected > total):
        raise ValueError('inconsistent civilian allowance')
    for key in ('required', 'rescued', 'available', 'approach_target'):
        counts[key] = marker_int(fields[key])
    if (counts['required'] <= counts['rescued']
            or counts['rescued'] + counts['available'] - counts['required'] != counts['margin']):
        raise ValueError('inconsistent civilian counter')
    return counts


def civilian_probes(markers, history, start, owner):
    """Bind the planner's one deferred comparison to its decision, never to a later rescue event."""
    if len(markers) != 1 or markers[0]['seq'] <= start:
        return None
    fields = detail_fields(markers[0])
    try:
        if marker_int(fields['probe_history']) != history or marker_int(fields['probe_player'], 1) != owner:
            return None
        row = civilian_probe_counts(fields)
        reason, choice = fields['alternate_reason'], fields['alternate_choice']
        kind = fields['approach_kind'].lower()
        if (kind not in ('none', 'progress', 'ring') or not re.fullmatch('[a-z0-9_]{1,80}', reason)
                or choice not in ('skipped', 'rejected', 'move', 'kept_plan', 'heal')
                or (choice == 'skipped') != (row['alternate_probes'] == 0)
                or (kind == 'none') != (row['approach_target'] == 0)
                or (choice in ('move', 'heal', 'kept_plan') and (kind == 'none' or reason != kind))
                or (reason == 'ordinary_available' and (choice != 'skipped' or kind == 'none'))):
            return None
        return dict(row, history=history, marker_seq=markers[0]['seq'], approach_kind=kind,
                    alternate_choice=choice, alternate_reason=reason)
    except (ValueError, KeyError):
        return None


def civilian_intervention(fields, prefix):
    """Check one nominal intervention and its own actor's wait, independent of the squad's best wait."""
    keys = ['actor', 'civ', 'source', 'count', 'wait']
    if prefix == 'counter':
        keys.append('ability')
    row = {key: marker_int(fields[f'{prefix}_{key}']) for key in keys}
    row['ap'] = marker_int(fields[f'{prefix}_ap'], -1, 1)
    for key in ('credit', 'value'):
        row[key] = marker_number(fields[f'{prefix}_{key}'])
    active = bool(row['actor'])
    if (any(bool(row[key]) != active for key in keys if key != 'wait') or row['count'] > 16
            or not 0 <= row['credit'] <= min(30, row['value']) or row['value'] and not active
            or not active and (row['wait'] or row['ap']) or active and not row['wait'] and row['ap'] != -1):
        raise ValueError('inconsistent intervention')
    if prefix == 'counter':
        row['kill'] = marker_number(fields['counter_kill'])
        if (not 0 <= row['kill'] <= 1 or not active and row['kill']
                or row['credit'] * row['count'] > 30 * row['kill'] + 0.003):
            raise ValueError('invalid nominal removal credit')
    else:
        row['kind'] = fields['route_kind'].lower()
        if (row['kind'] not in ('none', 'progress', 'ring') or active == (row['kind'] == 'none')
                or row['kind'] == 'progress' and row['ap'] != 0 and row['credit']):
            raise ValueError('invalid approach credit')
    row['lost_credit'] = None if row['ap'] < 0 else (0 if row['ap'] else row['credit'])
    return row if active else None


def civilian_delay(marker):
    """Decode v158 only after the parent has verified the unique frame, actor and native margin."""
    fields = detail_fields(marker)
    try:
        gate, plan = fields['delay_gate'], fields['delay_plan']
        if (gate not in ('no_sources', 'unknown', 'no_markers', 'budget', 'priority', 'no_direct',
                         'compared', 'no_intervention', 'final_target')
                or plan not in ('no_order', 'other', 'counter', 'reload', 'overwatch', 'priority', 'last_hostile',
                                'civilian_rescue', 'civilian_progress')):
            return None
        row = dict(gate=gate, plan=plan, civilian=marker_int(fields['at_risk']),
                   source=marker_int(fields['risk_source']), count=marker_int(fields['risk_count'], 0, 16))
        wait = dict(kind=fields['wait_kind'].lower(), actor=marker_int(fields['wait_actor']),
                    ability=marker_int(fields['wait_ability']), value=marker_number(fields['wait_value']))
        if (wait['kind'] not in ('reload', 'overwatch', 'none') or wait['value'] < 0
                or any(bool(wait[key]) != (wait['kind'] != 'none') for key in ('actor', 'ability', 'value'))):
            return None
        if 'pace' in fields:
            for field, cap in (('pace',4), ('unknown_markers',24), ('unknown_sources',16),
                               ('unknown_pairs',384), ('counter_unknown',16)):
                row[field] = marker_int(fields[field],0,cap)
        row['wait'] = wait if wait['actor'] else None
        row['counter'] = civilian_intervention(fields, 'counter')
        row['route'] = civilian_intervention(fields, 'route')
        if (any(bool(row[key]) != (gate in ('compared', 'no_intervention', 'final_target')) for key in ('civilian', 'source', 'count'))
                or gate != 'final_target' and bool(row['counter'] or row['route']) != (gate == 'compared')
                or gate == 'final_target' and plan != 'last_hostile'
                or plan == 'counter' and not row['counter']
                or plan in ('reload', 'overwatch') and not row['wait']):
            return None
        return row
    except (ValueError, KeyError):
        return None


def civilian_delay_summary(row):
    """Keep the plan, alternative costs and actual native response separately labelled."""
    delay = row['civilian_delay']
    parts = [f"D{row['decision']} civilian delay {delay['gate']} plan={delay['plan']}",
             f"civilian={delay['civilian']} source={delay['source']} count={delay['count']}"]
    if 'pace' in delay:
        parts.extend(f'{key}={delay[key]}' for key in ('pace','unknown_sources','unknown_markers','unknown_pairs','counter_unknown'))
    for name in ('wait', 'counter', 'route'):
        if delay[name]:
            parts.extend(f'{name}_{key}={value}' for key, value in delay[name].items())
    parts.append(f"order={row.get('ability', 'unrecorded')} response={row['status']}")
    return '    ' + ' '.join(parts)


def civilian_summary(row):
    """Keep resource usage and the attempted approach separate from the order's actual response."""
    probe = row['civilian_probes']
    return (f"    D{row['decision']} civilian margin={probe['margin']} ordinary={probe['ordinary_probes']} "
            f"reserved={probe['reserved_probes']} alternate={probe['alternate_probes']} "
            f"left={probe['probes_left']} cover_left={probe['cover_left']} "
            f"concealment_left={probe['concealment_left']} reason={probe['alternate_reason']} "
            f"choice={probe['alternate_choice']} approach={probe['approach_kind']} "
            f"target={probe['approach_target']} response={row['status']}")


def fire_offer(token):
    """Decode one local winner or its first failing slot, never a second command."""
    unit, ability, family, slot, target, reason = token.split('/')
    row = dict(unit=marker_int(unit, 1), ability_id=marker_int(ability), family=family,
               slot=marker_int(slot, -1), target=marker_int(target), reason=reason)
    if not re.fullmatch(r'[A-Za-z0-9_]{1,64}', family) or reason not in {
            'no_offer', 'no_ledger', 'no_ability', 'unsupported_family', 'input', 'slot', 'limit', 'skipped',
            'ledger_limit', 'identity', 'no_value', 'duplicate', 'moving', 'low_value',
            'bind', 'target', 'multiple', 'unavailable', 'repeat', 'qualified',
            'rejected_visibility_or_safety', 'rejected_melee_gate', 'rejected_blast_zone',
            'rejected_multi_gate', 'rejected_attack_gate', 'rejected_objective_gate'}:
        raise ValueError('unknown fire offer')
    if reason == 'no_offer' and (row['ability_id'], family, row['slot'], row['target']) != (0, 'unknown', -1, 0):
        raise ValueError('unexpected action on missing offer')
    if reason == 'qualified' and (not row['ability_id'] or row['slot'] not in (0, 1) or not row['target']
                                  or family.lower() not in ('standardshot', 'pistolstandardshot', 'sniperstandardfire')):
        raise ValueError('invalid qualifying slot')
    return row


def fire_links(chunks):
    """Preserve at most four approved links, distinct from diagnostic offers and policy forecasts."""
    if len(chunks) > 4:
        raise ValueError('too many links')
    rows = []
    for chunk in chunks:
        link, *policies = chunk.split()
        if [part.partition('=')[0] for part in policies] not in ([], ['flexible'], ['focus', 'split', 'flexible']):
            raise ValueError('unexpected fields after shot')
        unit, ability, target, value = link.split('/')
        row = dict(unit=marker_int(unit, 1), ability_id=marker_int(ability, 1),
                   target=marker_int(target, 1), score=marker_number(value))
        if row['score'] < 2 or any(all(r[k] == row[k] for k in ('unit', 'ability_id', 'target')) for r in rows):
            raise ValueError('invalid approved shot')
        rows.append(row)
    return rows


def fire_counts_match(row):
    """Require the advertised observations and each approved winner to agree with its link."""
    actors, winners, count = row['actors'], row['winners'], row['qualified']
    offers = row['offers']
    if (count != len(row['shots']) or winners > min(actors, count, 2)
            or len(offers) != (actors if actors <= 2 else 0)
            or len({o['unit'] for o in offers}) != len(offers)):
        return False
    if offers and sum(o['reason'] == 'qualified' for o in offers) != winners:
        return False
    for offer in offers:
        if offer['reason'] == 'qualified' and not any(
                all(link[key] == offer[key] for key in ('unit', 'ability_id', 'target')) for link in row['shots']):
            return False
    return True


def fire_entry(fields, row):
    """Validate the original scope and first incomplete gate using the recorded counts."""
    actors, winners, count = row['actors'], row['winners'], row['qualified']
    offers, entry, gate = row['offers'], row['entry'], row['gate']
    if not fire_counts_match(row):
        return False
    if row['source'] == 'fresh_reply' and gate in ('scope', 'incomplete', 'priority'):
        return False
    if gate == 'scope':
        return (entry == 'frame' or (entry == 'targets' and row['targets'] != 2)
                or (entry == 'actors' and actors not in (1, 2))
                or (entry == 'no_receipt' and actors == 1 and row['source'] == 'opening'))
    if actors not in (1, 2) or row['targets'] != 2 or (actors == 1 and row['source'] == 'opening'):
        return False
    interrupted = False
    for offer in offers:
        reason = offer['reason']
        if (reason == 'skipped' and not interrupted) or (reason == 'qualified' and interrupted):
            return False
        if reason not in ('no_offer', 'qualified'):
            interrupted = True
    if interrupted:
        return gate == 'incomplete' and entry == 'interrupted'
    if winners != actors:
        return gate == 'incomplete' and entry == 'winner'
    if count < actors + 1:
        return gate == 'incomplete' and entry == 'rows'
    if marker_int(fields['base'], -1, count - 1) == -1:
        return gate == 'incomplete' and entry == 'baseline'
    if row['source'] == 'reply_pending' and gate not in ('priority', 'unpriced'):
        return False
    return entry == 'complete' and gate in {
        'priority', 'unpriced', 'recheck', 'tie', 'unknown', 'already_best', 'focus_priority', 'small_gain', 'change'}


# The five stages describe different evidence. In particular a pair failure
# carries no per-target claim and an unverified receipt has no fresh prices.
FIRE_STOPS = {
    'scan': {'inputs', 'frame', 'player', 'visible_limit', 'spent_actor', 'ruler', 'actor', 'cache',
             'cache_history', 'cache_count', 'ability_list', 'availability', 'ability', 'ability_binding',
             'input', 'target_count', 'activation', 'duplicate_target', 'target', 'target_check'},
    'shot': {'actor_effect', 'aim', 'ap_limit', 'concealed', 'action_perk', 'cost_missing',
             'cost_shape', 'free_cost', 'ap_projection', 'ap_remaining', 'effects', 'ammo', 'weapon_link',
             'weapon_owner', 'weapon_slot', 'weapon_profile', 'upgrade', 'multiple', 'weapon_missing',
             'defense', 'immunity', 'hit_preview', 'damage_preview', 'pierce'},
    'pair': {'frame', 'links', 'risk', 'policies'},
    'reply': {'context', 'frame', 'price'},
    'match': {'row'},
}


def fire_stop_matches(order, stop):
    """Check only known identities. The rescan can legitimately find different actions."""
    stage, reason = stop['stage'], stop['reason']
    actor, ability, weapon, target = (stop[key] for key in ('unit', 'ability_id', 'weapon_id', 'target'))
    actors = {row['unit'] for row in order['offers']}
    if stage in ('pair', 'reply'):
        source = 'opening' if stage == 'pair' else ('reply_pending' if reason == 'context' else 'fresh_reply')
        return order['source'] == source and not any((actor, ability, weapon, target))
    if order['source'] == 'reply_pending':
        return False
    if stage == 'match':
        return any((r['unit'], r['ability_id'], r['target']) == (actor, ability, target) for r in order['shots'])
    if stage == 'shot':
        return actor in actors and bool(ability and target)
    if reason == 'spent_actor':
        return (order['source'] == 'fresh_reply' and actor not in actors and actor > 0
                and not any((ability, weapon, target)))
    if reason in ('inputs', 'frame', 'player', 'visible_limit', 'ruler'):
        return not any((actor, ability, weapon, target))
    if actor not in actors:
        return False
    if reason in ('actor', 'cache', 'cache_history', 'cache_count'):
        return not any((ability, weapon, target))
    if reason in ('ability_list', 'availability', 'ability'):
        return not (weapon or target)
    return bool(ability) and (not target or reason in ('duplicate_target', 'target', 'target_check'))


def cache_difference(token):
    """Preserve two counts and first missing/extra references without inferring which action was legal."""
    if not isinstance(token, str) or len(token) > 60:
        return None
    try:
        owned, cached, missing, extra = token.split('/')
        owned, cached = marker_int(owned, 1, 128), marker_int(cached)
        if owned == cached:
            return None
        if cached > 128 and (missing, extra) == ('unknown', 'unknown'):
            return dict(owned=owned, cached=cached, missing=None, extra=None)
        return dict(owned=owned, cached=cached, missing=marker_int(missing), extra=marker_int(extra))
    except (ValueError, TypeError):
        return None


def fire_price_stop(token, order):
    """Accept one bounded v160 rejection. Malformed detail cannot invalidate an independent order."""
    if order['gate'] != 'unpriced' or not token or len(token) > 112:
        return None
    try:
        stage, reason, unit, ability, weapon, target = token.split('/')
        if reason not in FIRE_STOPS.get(stage, ()):
            return None
        stop = dict(stage=stage, reason=reason, unit=marker_int(unit), ability_id=marker_int(ability),
                    weapon_id=marker_int(weapon), target=marker_int(target))
        return stop if fire_stop_matches(order, stop) else None
    except ValueError:
        return None


def fire_order(markers, history, start, owner, with_price=False):
    """Join one deferred fire order scan to its decision frame and owner, independent of dispatch."""
    if len(markers) != 1 or markers[0]['seq'] <= start:
        return None
    detail = str(markers[0].get('details', ''))
    if len(detail) > 4096:
        return None
    header, *chunks = detail.split(' shot=')
    fields = detail_fields(dict(details=header))
    try:
        row = dict(marker_seq=markers[0]['seq'], history=marker_int(fields['history']),
                   owner=marker_int(fields['owner'], 1), gate=fields['gate'], entry=fields['entry'],
                   source=fields['source'], actors=marker_int(fields['actors']), targets=marker_int(fields['targets']),
                   winners=marker_int(fields['winners'], 0, 2), qualified=marker_int(fields['qualified'], 0, 4),
                   offers=[fire_offer(fields[k]) for k in ('first', 'second') if k in fields],
                   shots=fire_links(chunks))
        if row['history'] != history or row['owner'] != owner or ('second' in fields and 'first' not in fields):
            return None
        if row['source'] in ('fresh_reply', 'reply_pending') and row['actors'] == 1:
            row['after'] = marker_int(fields['after'], 0, history - 1 if row['source'] == 'fresh_reply' else history)
        elif row['source'] != 'opening' or 'after' in fields:
            return None
        if not fire_entry(fields, row):
            return None
        if with_price and (stop := fire_price_stop(fields.get('price_stop'), row)):
            row['price_stop'] = stop
            if stop['reason'] == 'cache_count' and (diff := cache_difference(fields.get('cache_lists'))):
                row['cache_lists'] = diff
        return row
    except (ValueError, KeyError, IndexError):
        return None


def fire_summary(row):
    """Name the observed action and blocked target without treating either as a receipt."""
    order = row['fire_order']
    offers = ' '.join(f"{o['unit']}/{o['ability_id']}/{o['family']} slot={o['slot']} "
                      f"target={o['target']} reason={o['reason']}" for o in order['offers'])
    if stop := order.get('price_stop'):
        offers += (f" price_stop={stop['stage']}/{stop['reason']} unit={stop['unit']} "
                   f"ability={stop['ability_id']} weapon={stop['weapon_id']} target={stop['target']}")
    if diff := order.get('cache_lists'):
        offers += (f" owned={diff['owned']} cached={diff['cached']} "
                   f"first_missing={diff['missing']} first_extra={diff['extra']}")
    return (f"    D{row['decision']} fire_order {order['source']} gate={order['gate']} entry={order['entry']} "
            f"actors={order['actors']} targets={order['targets']} winners={order['winners']} "
            f"qualified={order['qualified']} {offers} response={row['status']}")


def contact_probe(token):
    """Decode an observed exclusion or the one geometry outcome for a partner."""
    unit, arm, weapon, reason = token.split(',')
    if reason not in ('stale_unit', 'unavailable', 'ap', 'reserved', 'hazard', 'cache', 'offer_limit',
                      'offer', 'self_target', 'no_offer', 'cost', 'cost_limit', 'charges', 'repeat',
                      'weapon', 'ammo', 'target', 'range', 'budget', 'blocked', 'unknown', 'ready'):
        raise ValueError('unknown partner status')
    minimum = int(reason in ('budget', 'blocked', 'unknown', 'ready'))
    return dict(unit=marker_int(unit, 1), ability_id=marker_int(arm, minimum),
                weapon_id=marker_int(weapon, minimum), reason=reason)


def contact_counts(row):
    """Require distinct lane witnesses, allowing only explicitly dropped samples."""
    ready = row['support_lanes']
    if (row['eligible'] > row['partners'] or row['used'] > row['budget']
            or ready > row['used'] or row['unknown'] + row['skipped'] + ready > row['eligible']
            or row['used'] + row['skipped'] > row['eligible']
            or row['used'] + row['skipped'] + row['unknown'] < row['eligible']):
        return False
    if row['gate'] == 'roster_limit':
        return not row['used'] and row['skipped'] == row['eligible']
    counts = dict(ready=ready, unknown=row['unknown'], budget=row['skipped'],
                  blocked=row['eligible'] - ready - row['skipped'] - row['unknown'])
    seen = set()
    for probe in row['probes']:
        if probe['unit'] == row['scout']:
            return False
        if probe['reason'] in counts:
            if probe['unit'] in seen:
                return False
            seen.add(probe['unit'])
            counts[probe['reason']] -= 1
            if probe['reason'] == 'ready' and probe['unit'] == row['best'] and (
                    probe['ability_id'] != row['arm'] or probe['weapon_id'] != row['weapon']):
                return False
    return (min(counts.values()) >= 0 and sum(counts.values()) <= row['dropped']
            and (not ready or counts['ready'] or any(p['unit'] == row['best'] and p['reason'] == 'ready'
                                                      for p in row['probes'])))


def contact_gate(row):
    """Check the one-order threshold separately from the independently submitted order."""
    gate = row['gate']
    if row['prepared'] != (gate == 'two_lanes'):
        return False
    if gate in ('spent', 'contact'):
        return row['partners'] == 0
    if gate in ('changed', 'roster_limit'):
        return True
    if not row['contact']:
        return False
    if not row['budget']:
        return gate == 'budget' and not row['partners']
    if not row['partners']:
        return gate == 'no_partners'
    if not row['eligible']:
        return gate == 'no_offer'
    if row['skipped'] and row['used'] != row['budget']:
        return False
    if row['support_lanes'] >= 2:
        return gate == 'two_lanes'
    if row['skipped']:
        return gate == 'budget'
    return gate == ('unknown' if row['unknown'] else 'below_two')


def opening_support(markers, history, start, owner, receipt):
    """Join one v161 forecast by decision, owner and frame. Do not infer a future shot."""
    if len(markers) != 1 or markers[0]['seq'] <= start:
        return None
    detail = str(markers[0].get('details', ''))
    if len(detail) > 2048:
        return None
    header, *probes = detail.split(' probe=')
    fields = detail_fields(dict(details=header))
    try:
        if len(probes) > 12 or fields['prepared'].lower() not in ('true', 'false'):
            return None
        row = dict(marker_seq=markers[0]['seq'], gate=fields['gate'], prepared=fields['prepared'].lower() == 'true',
                   probes=[contact_probe(p) for p in probes], route_score=marker_number(fields['route_score']),
                   nominal_damage_per_ap=marker_number(fields['nominal_damage_per_ap']))
        for key in ('history', 'owner', 'scout', 'contact', 'best', 'arm', 'weapon', 'dropped'):
            row[key] = marker_int(fields[key], int(key in ('owner', 'scout')))
        for key in ('support_lanes', 'budget', 'used', 'partners', 'eligible', 'skipped', 'unknown', 'arm_ap'):
            row[key] = marker_int(fields[key], 0, 12 if key in ('support_lanes', 'budget', 'used') else 99)
        row['destination'] = [marker_int(v, -2147483648) for v in fields['destination'].split(',')]
        if (len(row['destination']) != 3 or row['history'] != history or row['owner'] != owner
                or row['best'] == row['scout']
                or (row['dropped'] and len(probes) != 12) or row['partners'] > 96
                or not contact_gate(row) or not contact_counts(row)):
            return None
        best = [row[k] for k in ('best', 'arm', 'weapon', 'arm_ap', 'nominal_damage_per_ap')]
        if (row['support_lanes'] and min(best) <= 0) or (not row['support_lanes'] and any(best)):
            return None
        row['choice'] = 'overwatch' if row['prepared'] else 'route'
        row['matches_order'] = None
        if row['gate'] == 'changed':
            row['choice'] = 'stale'
        else:
            unit = row['best'] if row['prepared'] else row['scout']
            destination = None if row['prepared'] else row['destination']
            row['matches_order'] = matches_arm_or_move(receipt, unit, row['arm'], destination)
        return row
    except (ValueError, KeyError):
        return None


def opening_summary(row):
    """Show the forecast, native response and limits without certifying reaction damage."""
    view = row['opening_support']
    notes = ' '.join(f"{p['unit']}/{p['ability_id']}/{p['weapon_id']}={p['reason']}" for p in view['probes'])
    response = row['status'] if view['matches_order'] else 'unmatched' if view['matches_order'] is False else 'missing'
    return (f"    D{row['decision']} opening_support scout={view['scout']} contact={view['contact']} "
            f"destination={view['destination']} route_score={view['route_score']} partners={view['partners']} eligible={view['eligible']} "
            f"support_lanes={view['support_lanes']} LOS={view['used']}/{view['budget']} skipped={view['skipped']} "
            f"unknown={view['unknown']} dropped={view['dropped']} best={view['best']}/{view['arm']}/{view['weapon']} "
            f"arm_ap={view['arm_ap']} nominal_damage_per_ap={view['nominal_damage_per_ap']} "
            f"gate={view['gate']} choice={view['choice']} response={response} {notes}")


def marker_tile(token):
    """Decode one complete native tile, including signed coordinates."""
    x, y, z = token.split(',')
    return [marker_int(value, -2147483648) for value in (x, y, z)]


def repeat_step_reason(reason):
    """Recognize only bounded path, exposure, contact, cost and score outcomes."""
    return reason in ('step_lane_not_clear', 'step_lane_unknown', 'path_unavailable', 'risk_budget',
                      'sweep_local_native_path_rejected',
                      'sweep_local_unsafe_step', 'sweep_local_exposure_rejected', 'sweep_local_explosive_or_cover_budget',
                      'step_cost_unavailable', 'step_gain_insufficient', 'qualified') or bool(re.fullmatch(
                          r'sweep_local_(?:contact_rejected_-?[01]|concealment_rejected)_[A-Za-z0-9_]{1,80}', reason))


def repeat_steps(fields, probes):
    """Validate the four-slot sample independently of the later native reply."""
    total = marker_int(fields['steps'], 0, 24)
    checked = marker_int(fields['checked'], 0, min(4, total))
    skipped = marker_int(fields['skipped'], 0, total)
    builds = marker_int(fields['builds'], 0, checked)
    tie = fields['cut_tie'].lower()
    if (len(probes) != checked or checked + skipped != total or tie not in ('true', 'false')
            or ('cutoff' in fields) != (tie == 'true')):
        raise ValueError('inconsistent step sample')
    rows = []
    for token in probes:
        tile, reason = token.rsplit(',', 1)
        destination = marker_tile(tile)
        if not repeat_step_reason(reason) or any(row['tile'] == destination for row in rows):
            raise ValueError('invalid step')
        rows.append(dict(tile=destination, outcome=reason))
    if builds != sum(row['outcome'] not in ('step_lane_not_clear', 'step_lane_unknown') for row in rows):
        raise ValueError('invalid path count')
    result = dict(steps=total, checked=checked, skipped=skipped, builds=builds, cut_tie=tie == 'true', probes=rows)
    if result['cut_tie']:
        tile, score = fields['cutoff'].rsplit(',', 1)
        result['cutoff'] = dict(tile=marker_tile(tile), squad=marker_number(score))
        if total <= 4 or (checked == 4 and result['cutoff']['tile'] != rows[3]['tile']):
            raise ValueError('invalid fourth slot')
    return result


def matches_arm_or_move(receipt, unit, arm, destination):
    """Match the proposed self arm or mission destination, leaving missing receipts unknown."""
    if not receipt:
        return None
    if positive(receipt.get('unit')) != unit:
        return False
    if destination is not None:
        return (receipt.get('kind') == 'move' and receipt.get('move_planner') == 'mission'
                and all(type(receipt.get(k)) is int for k in 'xyz')
                and [receipt[k] for k in 'xyz'] == destination)
    return (receipt.get('kind') == 'action' and positive(receipt.get('ability_id')) == arm
            and type(receipt.get('target')) is int and receipt['target'] in (0, unit))


def sweep_reserve(markers, history, turn, start, owner, receipt):
    """Match one v164 review to its decision and self order, never to a later reaction."""
    if len(markers) != 1 or markers[0]['seq'] <= start:
        return None
    fields = detail_fields(markers[0])
    try:
        if (marker_int(fields['history']) != history or marker_int(fields['turn'], 1) != turn
                or marker_int(fields['owner'], 1) != owner or fields['gate'] not in (
                    'unsafe_route', 'limit', 'priority', 'unproven_route', 'changed', 'unsafe_origin', 'unfunded')):
            return None
        row = dict(marker_seq=markers[0]['seq'], gate=fields['gate'], unit=marker_int(fields['unit'], 1),
                   arm=marker_int(fields['arm'], 1))
        if row['gate'] == 'limit' and fields.get('limit_reason') in (
                'no_board', 'mission', 'owner', 'turn', 'frame', 'replaced', 'rewound',
                'same_frame', 'requires_movement', 'spent_actor', 'missing', 'position_cycle'):
            row['limit_reason'] = fields['limit_reason']
        if row['gate'] == 'unsafe_route':
            row['matches_order'] = matches_arm_or_move(receipt, row['unit'], row['arm'], None)
            if receipt and receipt.get('target') != row['unit']:
                row['matches_order'] = False
        return row
    except (ValueError, KeyError):
        return None


def reserve_summary(row):
    """Show the stop reason or the proposed arm with its independent native reply."""
    view = row['sweep_reserve']
    line = (f"    D{row['decision']} sweep_reserve unit={view['unit']} arm={view['arm']} gate={view['gate']}")
    if 'limit_reason' in view:
        line += f" limit_reason={view['limit_reason']}"
    if 'matches_order' in view:
        match = view['matches_order']
        line += " response=" + (row['status'] if match else 'unmatched' if match is False else 'missing')
    return line


def sweep_trial(marker, history, start):
    """Read one v163 pre-stop attempt. A shared goal never implies a second native query."""
    fields = detail_fields(marker)
    if (marker['seq'] <= start or marker_int(fields['history']) != history
            or fields['first_outcome'] != 'sweep_native_path_unavailable'):
        raise ValueError('unconfirmed primary failure')
    query, outcome = fields['sweep_query'], fields['outcome']
    row = dict(marker_seq=marker['seq'], unit=marker_int(fields['unit'], 1), query=query, outcome=outcome,
               first=[marker_int(fields['first_goal_' + axis], -2147483648) for axis in 'xyz'],
               samples_left=marker_int(fields['sweep_samples_left'], 0, 48),
               probes_left=marker_int(fields['sweep_probes_left'], 0, 6))
    if query == 'not_checked':
        if (outcome not in ('sweep_local_partner_goal_unconfirmed', 'sweep_retry_not_qualified',
                            'sweep_no_authorized_enemy') or 'sweep_end' in fields or 'sweep_local_outcome' in fields
                or any('sweep_goal_' + axis in fields for axis in 'xyz')):
            raise ValueError('inconsistent partner skip')
        return row
    if query not in ('failed', 'shared_goal', 'shared_other'):
        raise ValueError('missing second failure or partner confirmation')
    row['goal'] = [marker_int(fields['sweep_goal_' + axis], -2147483648) for axis in 'xyz']
    row['sampled'] = marker_int(fields['sweep_local_sampled'], 0, 48)
    row['probes'] = marker_int(fields['sweep_local_probes'], 0, min(6, row['sampled']))
    local = fields['sweep_local_outcome']
    row['path_outcome'] = local
    qualified = local in ('sweep_local_clear_progress', 'sweep_step_clear')
    # A deferred step can lose eligibility before the second pass reaches the path check.
    expired = (local == 'sweep_step_held' and fields.get('sweep_step') == 'failed'
               and outcome == 'sweep_retry_not_qualified')
    veto = qualified and outcome == 'sweep_retry_controller_rejected'
    if (row['first'] == row['goal'] or not re.fullmatch(r'sweep_(?:local|step)_[A-Za-z0-9_-]{1,120}', local)
            or (outcome != local and not veto and not expired)
            or qualified != ('sweep_end' in fields) or (qualified and not row['probes'])):
        raise ValueError('inconsistent local path evidence')
    if qualified:
        row['destination'] = marker_tile(fields['sweep_end'])
    return row


def sweep_partners(markers, history, start, receipt):
    """Join one owner's two failures to distinct partners and a separate native receipt."""
    if not 2 <= len(markers) <= 6:
        return None
    samples, probes = 48, 6
    try:
        trials = [sweep_trial(marker, history, start) for marker in markers]
        first = trials[0]
        if first['query'] != 'failed' or len({trial['unit'] for trial in trials}) != len(trials):
            return None
        proposed = None
        for index, trial in enumerate(trials):
            samples -= trial.get('sampled', 0)
            probes -= trial.get('probes', 0)
            if ((index and trial['query'] == 'failed') or trial['first'] != first['first']
                    or trial.get('goal', first['goal']) != first['goal']
                    or (samples, probes) != (trial['samples_left'], trial['probes_left'])):
                return None
            if 'destination' in trial and trial['outcome'] != 'sweep_retry_controller_rejected':
                if proposed is not None:
                    return None
                proposed = trial
        if proposed is not None:
            proposed['matches_order'] = matches_arm_or_move(receipt, proposed['unit'], None, proposed['destination'])
        return trials
    except (ValueError, KeyError):
        return None


def sweep_summary(row):
    """Show preference, local qualification and observed reply separately for each actor."""
    for trial in row['sweep_partners']:
        line = (f"    D{row['decision']} sweep_stop_alternative unit={trial['unit']} "
                f"query={trial['query']} first={trial['first']} outcome={trial['outcome']}")
        if 'goal' in trial:
            line += f" goal={trial['goal']} path={trial['path_outcome']} probes={trial['probes']}"
        if 'destination' in trial:
            line += f" destination={trial['destination']}"
        if 'matches_order' in trial:
            match = trial['matches_order']
            line += " response=" + (row['status'] if match else 'unmatched' if match is False else 'missing')
        yield line


def repeat_choice(row):
    """Require evidence for the selected branch. Native scores can be rounded in the log."""
    reason = row['reason']
    if row['move_preferred'] != (reason in ('sweep_progress', 'covered_lane')):
        return False
    if reason == 'covered_lane':
        return row['origin_lane'] == 0 and row['new_lane'] > 0 and 'steps' not in row
    if reason == 'sweep_progress':
        return (row['origin_lane'] == 0 and row['new_lane'] == 0 and row['step_gain'] >= row['arm_score']
                and any(p['tile'] == row['destination'] and p['outcome'] == 'qualified' for p in row['probes']))
    if 'steps' in row:
        if reason == 'move_revalidation_failed':
            return any(p['outcome'] == 'qualified' for p in row['probes'])
        if any(p['outcome'] == 'qualified' for p in row['probes']):
            return False
        if reason == 'inspection_budget':
            return row['checked'] < min(4, row['steps'])
        return reason == (row['probes'][-1]['outcome'] if row['probes'] else 'no_covered_lane')
    return reason in ('urgent_order_retained', 'not_full_ap', 'move_or_reserve_unavailable',
                      'reaction_unknown', 'current_target', 'origin_lane_unknown', 'origin_lane_present',
                      'cache_unavailable', 'no_covered_lane', 'inspection_budget', 'other_or_unknown_group',
                      'opening_unverified', 'move_revalidation_failed') or repeat_step_reason(reason) and reason != 'qualified'


def repeat_overwatch(markers, history, turn, start, owner, receipt):
    """Read one v162 comparison only for this player, frame and preceding turn."""
    if len(markers) != 1 or markers[0]['seq'] <= start:
        return None
    detail = str(markers[0].get('details', ''))
    if len(detail) > 2048:
        return None
    probes, header = [], []
    for part in detail.split():
        if part.startswith('step='):
            probes.append(part[5:])
        else:
            header.append(part)
    fields = detail_fields(dict(details=' '.join(header)))
    try:
        if (fields['move_preferred'].lower() not in ('true', 'false')
                or marker_int(fields['history']) != history or marker_int(fields['owner'], 1) != owner
                or marker_int(fields['turn'], 2) != turn or marker_int(fields['prior_turn'], 1) != turn - 1):
            return None
        row = dict(marker_seq=markers[0]['seq'], history=history, owner=owner, turn=turn, prior_turn=turn - 1,
                   unit=marker_int(fields['unit'], 1), arm=marker_int(fields['arm'], 1), ap=marker_int(fields['ap']),
                   arm_score=marker_number(fields['arm_score']), origin_lane=marker_int(fields['origin_lane'], -1),
                   new_lane=marker_int(fields['new_lane'], -1), reason=fields['reason'],
                   move_preferred=fields['move_preferred'].lower() == 'true')
        if row['move_preferred'] != ('destination' in fields):
            return None
        if row['move_preferred']:
            row['destination'] = marker_tile(fields['destination'])
        if 'steps' in fields:
            row.update(repeat_steps(fields, probes))
        elif probes or any(k in fields for k in ('cut_tie', 'cutoff', 'checked', 'skipped', 'builds')):
            return None
        for key in ('progress', 'travel_cost', 'origin_risk', 'peak_risk', 'memory_cost', 'step_gain'):
            if key in fields:
                row[key] = marker_number(fields[key])
        if not repeat_choice(row):
            return None
        row['matches_order'] = matches_arm_or_move(receipt, row['unit'], row['arm'], row.get('destination'))
        return row
    except (ValueError, KeyError):
        return None


def repeat_summary(row):
    """Show the bounded comparison and response without treating the arm as a shot."""
    view = row['repeat_overwatch']
    choice = 'move' if view['move_preferred'] else 'overwatch'
    response = row['status'] if view['matches_order'] else 'unmatched' if view['matches_order'] is False else 'missing'
    line = (f"    D{row['decision']} repeat_overwatch unit={view['unit']} prior_turn={view['prior_turn']} "
            f"arm={view['arm']} arm_score={view['arm_score']} reason={view['reason']} choice={choice}")
    if 'steps' in view:
        line += (f" checked={view['checked']}/{view['steps']} skipped={view['skipped']} builds={view['builds']}"
                 f" cut_tie={view['cut_tie']}")
        if cutoff := view.get('cutoff'):
            line += f" cutoff={cutoff['tile']} squad={cutoff['squad']}"
        for probe in view['probes']:
            line += f" {probe['tile']}={probe['outcome']}"
    if 'destination' in view:
        line += f" destination={view['destination']}"
    if 'step_gain' in view:
        line += f" step_gain={view['step_gain']}"
    return line + f" response={response}"


def decision_rows(records, clocks, traces, patrol, overwatch, invalid):
    """Partition distinct decision IDs, with a separate status for each kind of missing evidence."""
    starts, receipts, calls = defaultdict(list), defaultdict(list), defaultdict(list)
    unresolved, end_turns = set(), set()
    revisions = [r.get('revision') for r in records if r['event'] == 'start']
    with_sweep_reserve = revisions in (['mission-report-v164'], ['mission-report-v165'], ['mission-report-v166'], ['mission-report-v167'], ['mission-report-v168'], ['mission-report-v169'], ['mission-report-v170'], ['mission-report-v171'], ['mission-report-v172'], ['mission-report-v173'], ['mission-report-v174'], ['mission-report-v175'], ['mission-report-v176'], ['mission-report-v177'], ['mission-report-v178'], ['mission-report-v179'], ['mission-report-v180'], ['mission-report-v181'], ['mission-report-v182'], ['mission-report-v183'], ['mission-report-v184'], ['mission-report-v185'], ['mission-report-v186'], ['mission-report-v187'], ['mission-report-v188'], ['mission-report-v189'], ['mission-report-v190'], ['mission-report-v191'], ['mission-report-v192'], ['mission-report-v193'], ['mission-report-v194'], ['mission-report-v195'], ['mission-report-v196'], ['mission-report-v197'], ['mission-report-v198'], ['mission-report-v199'], ['mission-report-v200'], ['mission-report-v201'], ['mission-report-v202'], ['mission-report-v203'], ['mission-report-v204'], ['mission-report-v205'], ['mission-report-v206'], ['mission-report-v207'], ['mission-report-v208'])
    with_sweep = with_sweep_reserve or revisions == ['mission-report-v163']
    with_repeat = with_sweep or revisions == ['mission-report-v162']
    with_opening = with_repeat or revisions == ['mission-report-v161']
    with_price = with_opening or revisions == ['mission-report-v160']
    with_fire = with_price or revisions == ['mission-report-v159']
    with_delay = with_fire or revisions == ['mission-report-v158']
    with_reserve = with_delay or revisions == ['mission-report-v157']
    with_pair = with_reserve or revisions == ['mission-report-v156']
    with_hunker = with_pair or revisions == ['mission-report-v155']
    owner = next((positive(r.get('player')) for r in records if r['event'] == 'start'), None) if with_hunker else None
    with_wounded = with_hunker or revisions == ['mission-report-v154']
    with_offers = with_wounded or revisions == ['mission-report-v153']
    with_last = with_offers or revisions == ['mission-report-v152']
    with_bind = with_last or revisions == ['mission-report-v151']
    with_approach = with_bind or revisions == ['mission-report-v150']
    with_impact = with_approach or revisions == ['mission-report-v149']
    geometry = with_impact or revisions == ['mission-report-v148']
    aid = geometry or revisions == ['mission-report-v147']
    paired = aid or revisions == ['mission-report-v146']
    retreat = paired or revisions == ['mission-report-v145']
    protected = retreat or revisions == ['mission-report-v144']
    standard = protected or revisions == ['mission-report-v143']
    cones = defaultdict(list)
    support = defaultdict(list)
    pulls = defaultdict(list)
    offers, plans = defaultdict(list), defaultdict(list)
    movements = defaultdict(list)
    last_routes = defaultdict(list)
    wounded = defaultdict(list)
    hunker = defaultdict(list)
    pairs = defaultdict(list)
    civilian = defaultdict(list)
    fire = defaultdict(list)
    opening = defaultdict(list)
    repeated = defaultdict(list)
    sweep = defaultdict(list)
    reserves = defaultdict(list)
    for row in records:
        decision = positive(row.get('decision'))
        if row['event'] == 'recording_context_lost' and (lost := positive(row.get('unverified_move_decision'))):
            unresolved.add(lost)
        if not decision:
            continue
        if row['event'] == 'decision':
            starts[decision].append(row)
        elif row['event'] == 'chosen':
            receipts[decision].append(row)
        elif row['event'] == 'marker' and row.get('kind') == 'end_turn_requested':
            end_turns.add(decision)
        elif retreat and row['event'] == 'marker' and row.get('kind') == 'cone_retreat':
            cones[decision].append(row)
        elif paired and row['event'] == 'marker' and row.get('kind') == 'cone_support':
            support[decision].append(row)
        elif aid and row['event'] == 'marker' and row.get('kind') == 'aid_timing':
            pulls[decision].append(row)
        elif with_offers and row['event'] == 'marker' and row.get('kind') == 'aid_offer':
            offers[decision].append(row)
        elif with_offers and row['event'] == 'marker' and row.get('kind') == 'aid_plan':
            plans[decision].append(row)
        elif geometry and row['event'] == 'marker' and row.get('kind') == 'pull_geometry':
            movements[decision].append(row)
        elif with_last and row['event'] == 'marker' and row.get('kind') == 'last_soldier':
            last_routes[decision].append(row)
        elif with_wounded and row['event'] == 'marker' and row.get('kind') == 'wounded_move_comparison':
            wounded[decision].append(row)
        elif owner and row['event'] == 'marker' and row.get('kind') == 'hunker_offer':
            hunker[decision].append(row)
        elif with_pair and owner and row['event'] == 'marker' and row.get('kind') == 'pair_opening':
            pairs[decision].append(row)
        elif with_reserve and owner and row['event'] == 'marker' and row.get('kind') == 'civilian_choice':
            civilian[decision].append(row)
        elif with_fire and owner and row['event'] == 'marker' and row.get('kind') == 'fire_order':
            fire[decision].append(row)
        elif with_opening and owner and row['event'] == 'marker' and row.get('kind') == 'revealed_contact_preparation':
            opening[decision].append(row)
        elif with_repeat and owner and row['event'] == 'marker' and row.get('kind') == 'repeat_overwatch':
            repeated[decision].append(row)
        elif with_sweep and owner and row['event'] == 'marker' and row.get('kind') == 'sweep_stop_alternative':
            sweep[decision].append(row)
        elif with_sweep_reserve and owner and row['event'] == 'marker' and row.get('kind') == 'sweep_reserve':
            reserves[decision].append(row)
    for trace in traces:
        calls[trace['decision']].append(trace)
    frames = result_index(records, patrol)
    objects = object_slots(records)
    context = defaultdict(list)
    for event in records:
        if event['event'] in ('result', 'effect_observation', 'unit_control', 'phase'):
            context[event.get('decision')].append(event)
    evidence = patrol.collect_evidence(records)
    arms = {r['seq']: r for r in overwatch['orders']}
    results = {r['seq']: r for r in records if r['event'] == 'result'}
    ids = sorted(starts.keys() | receipts.keys() | calls.keys() | unresolved)
    missing = [b['seq'] for a, b in zip(records, records[1:]) if b['seq'] > a['seq'] + 1]
    used = set()
    for pos, decision in enumerate(ids):
        turn, history = clocks.get(decision, (-1, -1))
        choices = receipts[decision]
        submitted = calls[decision]
        item = dict(decision=decision, turn=turn, history=history)
        if starts[decision]:
            item['decision_seq'] = starts[decision][0]['seq']
        if submitted:
            item['trace'] = submitted[0]
            item['unit'] = submitted[0]['unit']
        if len(choices) > 1 or len(starts[decision]) > 1 or len(submitted) > 1 or (
                choices and (decision in unresolved or (submitted and disagrees(submitted[0], choices[0])))):
            yield dict(item, status='ambiguous', reason='conflicting_evidence')
            continue
        if not invalid and starts[decision] and (decision in repeated or decision in sweep or decision in reserves):
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and patrol.native_index(proposal.get('turn', turn)) == turn):
                if decision in repeated and (review := repeat_overwatch(
                        repeated[decision], history, turn, item['decision_seq'], owner, proposal)):
                    item['repeat_overwatch'] = review
                if decision in sweep and (trials := sweep_partners(sweep[decision], history, item['decision_seq'], proposal)):
                    item['sweep_partners'] = trials
                if decision in reserves and (review := sweep_reserve(
                        reserves[decision], history, turn, item['decision_seq'], owner, proposal)):
                    item['sweep_reserve'] = review
        if not invalid and decision in opening and starts[decision]:
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and (review := opening_support(opening[decision], history, item['decision_seq'], owner, proposal))):
                item['opening_support'] = review
        if not invalid and decision in fire and starts[decision]:
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and (review := fire_order(fire[decision], history, item['decision_seq'], owner, with_price))):
                item['fire_order'] = review
        if not invalid and decision in civilian and starts[decision]:
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and (review := civilian_probes(civilian[decision], history, item['decision_seq'], owner))):
                item['civilian_probes'] = review
                if (with_delay and (review['margin'] == 0 or revisions in (['mission-report-v207'], ['mission-report-v208']))
                        and (delay := civilian_delay(civilian[decision][0]))):
                    item['civilian_delay'] = delay
        if not invalid and decision in pairs and starts[decision]:
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and (review := pair_opening(pairs[decision], history, item['decision_seq'], owner, proposal))):
                item['pair_opening'] = review
        if not invalid and decision in hunker and starts[decision]:
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and (review := hunker_offers(hunker[decision], history, item['decision_seq'], owner, proposal))):
                item['hunker_offers'] = review
        if not invalid and decision in wounded and starts[decision]:
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and (review := wounded_comparisons(wounded[decision], history, item['decision_seq'], proposal, revisions[0]))):
                item['wounded_shots'] = review
        if not invalid and decision in movements and starts[decision]:
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and (review := movement_geometry(movements[decision], history, item['decision_seq'],
                                                    proposal, with_impact, with_approach))):
                item['pull_geometry'] = review
        if not invalid and decision in last_routes and starts[decision]:
            if review := last_retreat(last_routes[decision], history, item['decision_seq']):
                item['last_soldier'] = review
        if not invalid and decision in offers and starts[decision]:
            proposal = choices[0] if choices else {}
            if (patrol.native_index(proposal.get('history_before', proposal.get('history', history))) == history
                    and (review := aid_review(offers[decision], plans[decision], pulls.get(decision, []),
                                              history, item['decision_seq'], proposal, revisions[0]))):
                item['aid_review'] = review
        if not choices:
            if submitted or decision in unresolved:
                status = 'response_unverified'
            else:
                status = 'end_turn_requested' if decision in end_turns else 'no_recorded_order'
            yield dict(item, status=status)
            continue
        choice = choices[0]
        move = choice.get('kind') in ('move', 'explore')
        item.update(seq=choice['seq'], unit=positive(choice.get('unit')), kind='move' if move else 'action',
                    ability='StandardMove' if move else choice.get('ability', ''),
                    turn=patrol.native_index(choice.get('turn', turn)),
                    history=patrol.native_index(choice.get('history_before', choice.get('history', history))))
        for key in ('target', 'ability_id', 'x', 'y', 'z'):
            if key in choice:
                item[key] = choice[key]
        if choice['seq'] in invalid:
            yield dict(item, status='ambiguous', reason='conflicting_receipt')
            continue
        if (standard and item['history'] == history and (comparison := shot_comparison(
                choice, history, protected, with_bind, stationary=revisions in (['mission-report-v203'], ['mission-report-v204'], ['mission-report-v205'], ['mission-report-v206'], ['mission-report-v207'], ['mission-report-v208'])))):
            item['shot_comparison'] = comparison
        if not invalid and decision in cones and item['history'] == history and starts[decision]:
            if (cones[decision][0]['seq'] > item['decision_seq']
                    and (review := cone_comparison(cones[decision], choice, history))):
                item['cone_retreat'] = review
        if not invalid and decision in support and item['history'] == history and starts[decision]:
            if (support[decision][0]['seq'] > item['decision_seq']
                    and (review := support_comparison(support[decision], choice, history))):
                item['cone_support'] = review
        if not invalid and decision in pulls and item['history'] == history and starts[decision]:
            if (pulls[decision][0]['seq'] > item['decision_seq']
                    and (review := pull_comparison(pulls[decision], choice, history, geometry))):
                item['pull_control'] = review
        if choice.get('accepted') is not True:
            yield dict(item, status='rejected' if choice.get('accepted') is False else 'response_unverified')
            continue
        following = None
        if pos + 1 < len(ids):
            following = clocks.get(ids[pos + 1], (-1, -1))[1]
        arm = arms.get(choice['seq'])
        if invalid:
            result, reason = None, 'damaged_recording'
        elif arm:
            result, reason = results.get(arm['arm_seq']), arm['reason']
        else:
            result, reason = find_result(item, following, frames, patrol, evidence, choice, objects.get(decision),
                                         context.get(decision, ()) if not missing else ())
        if result:
            start_seq = item.get('decision_seq', item['seq'])
            gap = bisect_right(missing, start_seq)
            if gap < len(missing) and missing[gap] <= max(item['seq'], result['seq']):
                result, reason = None, 'sequence_gap'
        if not result or result['seq'] in used:
            yield dict(item, status='accepted_no_result', reason=reason or 'ambiguous_results')
            continue
        used.add(result['seq'])
        if isinstance(reason, tuple) and reason[0] == 'before_panic':
            item['result_basis'], item['panic_shot_seq'] = reason
        if reason == 'destroyed_slot':
            item['destroyed_object'] = item['target']
        yield dict(item, status='matched_result', result_seq=result['seq'], result_history=result['history'])


def read_xyz_route(token):
    """Accept only a complete bounded XYZ path. Preserve the recorder's refusal separately."""
    if not isinstance(token, str) or len(token) > 1800 or not token.startswith('p/'):
        return None
    tiles = token[2:].split('/')
    if 2 <= len(tiles) <= 48:
        try:
            return [marker_tile(tile) for tile in tiles]
        except ValueError:
            pass
    return None


def movement_review(choice, actors, fields):
    """Compare the planned and SDK input paths independently of the unit's committed tile."""
    raw = choice['planned_route']
    path = read_xyz_route(raw)
    goal = [choice.get(axis) for axis in 'xyz']
    if path and (path[-1] != goal or len(path) != choice.get('path_tiles')):
        path = None
    review = dict(plan=path, path_comparison='unknown', endpoint_matches=None, forecast=None)
    if not path:
        review['plan_reason'] = raw if raw in ('over_limit', 'missing') else 'invalid'
    else:
        matches = [f for f in fields if f.get('unit') == str(choice['unit'])
                   and f.get('history') == str(choice.get('history_before'))
                   and f.get('tile') == ','.join(map(str, goal)) and f.get('route') == raw]
        if len(matches) == 1:
            key = 'forecast_skipped' if matches[0].get('skipped') == 'true' else 'forecast'
            review[key] = {k: v for k, v in matches[0].items() if k not in ('route', 'skipped')}
    if len(actors) != 1:
        review['context_reason'] = 'ambiguous' if actors else 'missing'
        return review
    actor = actors[0]
    tile = [actor.get(axis) for axis in 'xyz']
    if all(type(axis) is int for axis in tile + goal):
        review.update(committed=tile, endpoint_matches=tile == goal)
    token = actor.get('context_route')
    context = read_xyz_route(token)
    if context:
        review['context'] = context
        if path:
            review['path_comparison'] = 'same' if path == context else 'different'
    else:
        review['context_reason'] = token if token in ('over_limit', 'missing', 'ambiguous') else 'unavailable'
    return review


def alert_window(item, moves, alerts, evidence, patrol, drains):
    """Collect observations through the enemy phase or first subsequent move. Never infer causation."""
    start, finish = item['history'], item['result_history']
    end, reason, undated = patrol.window_boundary(item, None, evidence)
    if end is None:
        return dict(status='open_window', observations=[])
    next_move = bisect_right(moves, finish)
    if next_move < len(moves) and moves[next_move] <= end:
        end, reason = moves[next_move] - 1, 'later_move'
    gap = bisect_right(evidence.gaps, start, key=itemgetter(1))
    if gap < len(evidence.gaps) and evidence.gaps[gap][0] <= end:
        end, reason = evidence.gaps[gap][0] - 1, 'missing_history'
    if undated:
        drained = bisect_right(drains, end - 1, key=itemgetter(0))
        if drained == len(drains) or patrol.window_boundary(
                item, None, evidence, through_seq=drains[drained][1])[2]:
            return dict(status='undated_pause', observations=[])
    events = []
    first = bisect_right(alerts, start, key=itemgetter('history'))
    last = bisect_right(alerts, end, key=itemgetter('history'))
    for alert in alerts[first:last]:
        analyzed = patrol.native_index(alert.get('analyzed_history'))
        if start < analyzed <= alert['history'] and positive(alert.get('observer')):
            events.append(dict(observer=alert['observer'], history=alert['history'], analyzed=analyzed,
                               cause=alert.get('cause'), known_before=alert.get('known_before'),
                               phase='movement' if analyzed <= finish else 'later'))
    return dict(status=reason or 'bounded', through=end, observations=events)


def attach_routes(records, decisions, patrol):
    """Join only a confirmed movement and unique native frame, excluding unchosen alternative paths."""
    orders = {r['seq']: r for r in records if r['event'] == 'chosen' and 'planned_route' in r}
    if not orders:
        return
    results, actors, fields = {}, defaultdict(list), defaultdict(list)
    moves, alerts, positions = defaultdict(list), defaultdict(list), defaultdict(list)
    drains = []
    for row in records:
        event, history = row['event'], patrol.native_index(row.get('history'))
        if event == 'phase' and 0 <= (through := patrol.native_index(row.get('history_drained'))) <= history:
            drains.append((through, row['seq']))
        if event == 'marker' and row.get('kind') in ('tile_contact', 'tile_contact_skip'):
            sample = detail_fields(row)
            if row['kind'] == 'tile_contact_skip':
                sample['skipped'] = 'true'
            fields[row.get('decision')].append((row['seq'], sample))
        elif event == 'result':
            results[row['seq']] = row
        elif history >= 0 and (source := positive(row.get('source'))):
            if event == 'red_alert_evidence':
                alerts[source].append(row)
            elif event == 'move_actor':
                moves[source].append(history)
                if positive(row.get('ability_id')):
                    actors[source, history, row['ability_id']].append(row)
                    if all(type(row.get(axis)) is int for axis in 'xyz'):
                        positions[source, row['ability_id']].append((history, [row[k] for k in 'xyz']))
    drains.sort()
    for rows in alerts.values():
        rows.sort(key=itemgetter('history'))
    for times in (*moves.values(), *positions.values()):
        times.sort()
    evidence = patrol.collect_evidence(records)
    for item in decisions:
        if item.get('kind') != 'move' or item['status'] != 'matched_result' or item['seq'] not in orders:
            continue
        actor, finish = item['unit'], item['result_history']
        key = actor, finish, positive(results[item['result_seq']].get('ability_id'))
        samples = [f for seq, f in fields[item['decision']] if item.get('decision_seq', 0) < seq < item['seq']]
        review = movement_review(orders[item['seq']], actors[key], samples)
        frames = positions[actor, key[2]]
        first = bisect_right(frames, item['history'], key=itemgetter(0))
        last = bisect_right(frames, finish, key=itemgetter(0))
        review['recorded_positions'] = [dict(history=h, tile=t) for h, t in frames[first:last]
                                        if len(actors[actor, h, key[2]]) == 1]
        review['alerts'] = alert_window(item, moves[actor], alerts[actor], evidence, patrol, drains)
        item['movement_review'] = review


def alert_sources(records, invalid):
    """Keep simultaneous observers independent of movement receipts and distinguish earlier samples."""
    units = {}
    for row in records:
        if row.get('seq') in invalid:
            continue
        if row['event'] == 'unit' and positive(row.get('id')):
            units[row['id']] = row
        if row['event'] != 'red_alert_evidence':
            continue
        source, observer, history = (positive(row.get(k)) for k in ('source', 'observer', 'history'))
        analyzed = positive(row.get('analyzed_history'))
        if not source or not observer or not analyzed or not history or analyzed > history:
            continue
        sample = units.get(source, {})
        flags = row.get('source_incapacitated'), row.get('source_unconscious')
        exact = all(type(flag) is bool for flag in flags)
        if not exact:
            flags = sample.get('incapacitated'), sample.get('unconscious')
        if not all(type(flag) is bool for flag in flags):
            continue
        yield dict(observer=observer, source=source, history=history, analyzed_history=analyzed,
                   cause=row.get('cause'), basis='analyzed_frame' if exact else 'previous_record',
                   sample_seq=None if exact else sample.get('seq'), incapacitated=flags[0], unconscious=flags[1])


def summarize(records, clocks, observations, patrol, overwatch, invalid, net_hp):
    """Keep anonymous death notices disjoint from identified casualties and health changes."""
    traces, deaths = [], []
    for entry in observations.values():
        if entry and entry['after_seq'] not in invalid and entry['after_seq'] + 1 not in invalid:
            (deaths if entry['kind'] == 'death_notice' else traces).append(entry)
    decisions = list(decision_rows(records, clocks, traces, patrol, overwatch, invalid))
    attach_routes(records, decisions, patrol)
    paired = {row['result_seq'] for row in decisions if 'result_seq' in row}
    unpaired = [r['seq'] for r in records if r['event'] == 'result' and r.get('source_scope') == 'friendly'
                and str(r.get('interruption', '')).casefold() != 'einterruptionstatus_interrupt'
                and r['seq'] not in paired]
    return dict(decisions=decisions, counts=dict(Counter(row['status'] for row in decisions)),
                controller_traces=len(traces), unpaired_friendly_result_seqs=unpaired,
                death_notices=deaths, unexplained_net_hp=net_hp, alert_sources=list(alert_sources(records, invalid)))


def forecast_text(slot):
    """Describe a decision-time estimate using only fields present in that recording."""
    if slot['gate'] != 'priced':
        return slot['gate'] + (f" effect={slot['blocker']}" if 'blocker' in slot else '')
    detail = f"kill={slot['kill']:.2%} expected HP loss={slot['loss']:.3f}"
    if 'shield_loss' in slot:
        detail += (f" shield loss={slot['shield_loss']:.3f}/{slot['shield']:g} stock={slot['stock']}"
                   f" miss damage={slot['miss_damage']} pierce={slot['miss_pierce']}"
                   f" ignore armor={slot['miss_ignore_armor']} bypass shields={slot['miss_bypass_shields']}")
    if bind := slot.get('bind'):
        if bind['gate'] != 'priced':
            return detail + f" Bind={bind['gate']}"
        detail += (f" Bind victim={bind['victim']} threshold={bind['threshold']} reached={bind['reached']:.2%}"
                   f" release={bind['release']:.2%} qualifying misses={bind['miss_pct']}%")
    return detail


def summary_lines(report):
    """Expose gaps for each mission while keeping positive observations in the detailed JSON."""
    unpaired = len(report['unpaired_friendly_result_seqs'])
    if not any((report['decisions'], report['death_notices'], report['unexplained_net_hp'], unpaired)):
        return []
    counts = ', '.join(f'{key}={value}' for key, value in sorted(report['counts'].items()))
    lines = [f"  Decision evidence   controller traces={report['controller_traces']}, {counts}".rstrip(', ')]
    if unpaired:
        lines.append(f"  Friendly results without a matched order={unpaired} (may include reactions or manual actions)")
    for observation in report.get('alert_sources', ()):
        if observation['incapacitated'] or observation['unconscious']:
            lines.append(f"    Alert H{observation['history']} observer={observation['observer']} "
                         f"source={observation['source']} incapacitated={observation['incapacitated']} "
                         f"unconscious={observation['unconscious']} basis={observation['basis']}")
    for row in report['decisions']:
        if review := row.get('cone_retreat'):
            fields = review['forecast']
            lines.append(f"    D{row['decision']} cone forecast {fields['reason']} unit={row['unit']} "
                         f"{fields['shot']} target={fields['target']} on survival={fields['on_survival']} "
                         f"after move={fields['after_move']}")
        if review := row.get('cone_support'):
            line = (f"    D{row['decision']} support forecast {review['reason']} subject={review['subject']} "
                    f"route={review['route']} opening={row['unit']}/{row['target']}")
            if 'best' in review:
                line += (f" lethal exposure baseline={review['baseline']['lethal_exposure']:.2%}"
                         f" best={review['best']['lethal_exposure']:.2%}")
                if review['best']['net_damage'] is None:
                    line += " post-turn damage unknown"
            lines.append(line)
        for shot in row.get('wounded_shots', []):
            lines.append(f"    D{row['decision']} {wounded_summary(shot)}")
        if 'repeat_overwatch' in row:
            lines.append(repeat_summary(row))
        if 'sweep_partners' in row:
            lines.extend(sweep_summary(row))
        if 'sweep_reserve' in row:
            lines.append(reserve_summary(row))
        if 'opening_support' in row:
            lines.append(opening_summary(row))
        if 'fire_order' in row:
            lines.append(fire_summary(row))
        if 'civilian_probes' in row:
            lines.append(civilian_summary(row))
        if 'civilian_delay' in row:
            lines.append(civilian_delay_summary(row))
        if 'pair_opening' in row:
            lines.append(pair_summary(row))
        for offer in row.get('hunker_offers', []):
            lines.append(f"    D{row['decision']} {hunker_summary(offer)}")
        if review := row.get('aid_review'):
            lines.extend(aid_summary(row['decision'], review))
        if review := row.get('last_soldier'):
            lines.append(f"    D{row['decision']} {retreat_summary(review)}")
        for proposal in row.get('pull_geometry', []):
            for key in ('origin', 'end'):
                sample = proposal[key]
                lines.append(f"    D{row['decision']} pull {key} unit={proposal['unit']} {proposal['scope']} "
                             f"matches_choice={proposal['matches_choice']} tile={sample['tile']} "
                             f"enemy={sample['enemy']} ability={sample['pull']} sight={sample['sight']} "
                             f"landing={sample['landing']} floor={sample['floor']:g} readiness=unverified "
                             f"link={sample['linked_ability'] or '-'} gate={sample['gate']}" + approach_summary(sample) + impact_summary(sample))
        if review := row.get('pull_control'):
            for sample in review['samples']:
                lines.append(f"    D{row['decision']} Aid {sample['position']} recipient={sample['recipient']} "
                             f"enemy={sample['enemy']} pull={sample['pull']} link={sample['linked_ability'] or '-'} "
                             f"gate={sample['gate']} control={sample['control_value']:g} readiness=unverified"
                             + (f" landing={sample['landing']}" if 'landing' in sample else ""))
        if comparison := row.get('shot_comparison'):
            for role in ('selected', 'alternative'):
                if role not in comparison:
                    continue
                slot = comparison[role]
                lines.append(f"    D{row['decision']} {row['ability']} item={comparison['item']} "
                             f"{role} target={slot['target']} forecast {forecast_text(slot)}")
        if row['status'] not in ('matched_result', 'end_turn_requested'):
            unit = row.get('unit') or '?'
            turn = row['turn'] if row['turn'] >= 0 else '?'
            lines.append(f"    D{row['decision']} {row['status']} turn={turn} unit={unit} "
                         f"{row.get('reason', '')}".rstrip())
    for drop in report['unexplained_net_hp']:
        lines.append(f"    D{drop['decision']} unit={drop['unit']} net HP loss={drop['net_loss']:g} "
                     f"({drop['hp_before']:g} to {drop['hp_after']:g}), source unknown, movement assessment only")
    if report['death_notices']:
        lines.append(f"  Anonymous XCOM death notices={len(report['death_notices'])} (may overlap observed deaths)")
    return lines


def contact_hp(row):
    """Read the soldier's current HP from ReadContactSearchRisk, never from a risk score."""
    fields = detail_fields(row)
    if (re.fullmatch(r'[1-9]\d{0,9}', fields.get('unit', ''))
            and re.fullmatch(r'\d{1,10}(?:\.\d{1,8})?', fields.get('hp', ''))):
        return int(fields['unit']), float(fields['hp'])
    return None, None


def loss_times(records, losses, damage):
    """Include delayed committed pairs, which health_samples expands into two ordinary endpoints."""
    changes = defaultdict(list)
    for row in records:
        event = row['event']
        if event == 'unit_loss' and losses.get((row.get('id'), row.get('history'))) is row:
            changes[row['id']].append((row['seq'], row['history']))
        elif (event in damage.RESULT_EVENTS or event == damage.NATIVE_DAMAGE_EVENT) and (
                str(row.get('interruption', '')).casefold() != 'einterruptionstatus_interrupt'):
            hp = damage.health_pair(row.get('target_hp_before'), row.get('target_hp_after'))
            if ((hp and hp[0] > hp[1]) or damage.index(row.get('native_hp_damage'))
                    or row.get('target_alive_after') is False):
                changes[row.get('target')].append((row['seq'], damage.index(row.get('history'))))
    return changes


def additional_hp(records, losses, clocks, damage, invalid):
    """Report extra net observations separately, without changing casualty or scoring totals.

    Keep only intervals not already spanned by a conventional HP drop. An overlapping native
    hit may be emitted later than the sample. In that case withhold the additional claim.
    """
    if invalid or not any(r['event'] == 'marker' and r.get('kind') == 'contact_search_candidate'
                          for r in records):
        return []
    changes = loss_times(records, losses, damage)
    samples = defaultdict(list)
    known = {}
    lower = -1
    for row in damage.health_samples(records, losses):
        event, seq = row['event'], row['seq']
        time = damage.live_history(row)
        if time is not None:
            lower = max(lower, time)
        if event == 'unit':
            unit = positive(row.get('id'))
            if not unit:
                continue
            hp = row.get('hp')
            if row.get('scope') != 'friendly' or not damage.health_pair(hp, hp) or hp < 0:
                known.pop(unit, None)
                continue
            known[unit] = row.get('max_hp')
            samples[unit].append((seq, hp, time if time is not None else lower, None))
            if row.get('alive') is False:
                known.pop(unit, None)
        elif event == 'marker' and row.get('kind') == 'contact_search_candidate':
            unit, hp = contact_hp(row)
            if unit not in known or hp <= 0:
                continue
            if damage.health_pair(known[unit], hp) and hp > known[unit]:
                continue
            _, history = clocks.get(positive(row.get('decision')), (-1, -1))
            if history >= 0 and history < lower:
                continue
            samples[unit].append((seq, hp, history, row))
    extra = []
    for unit, series in samples.items():
        events = changes[unit]
        times = sorted(h for _, h in events if h is not None)
        next_hp = baseline = None
        covered = set()
        for seq, hp, _, marker in reversed(series):
            if marker is None:
                if next_hp is not None and hp > next_hp:
                    covered.add(seq)
                next_hp = hp
        for before, after in zip(series, series[1:]):
            seq, hp, start, marker = before
            if marker is None:
                baseline = seq
            end_seq, current, end, reading = after
            if reading is None or current >= hp or baseline in covered:
                continue
            event = bisect_right(events, seq, key=itemgetter(0))
            if event < len(events) and events[event][0] <= end_seq:
                continue
            index = bisect_right(times, start)
            if index < len(times) and (end < 0 or times[index] <= end):
                continue
            extra.append(dict(unit=unit, seq_before=seq, seq=end_seq, decision=reading.get('decision'),
                              hp_before=hp, hp_after=current, net_loss=hp - current, source=None))
    return sorted(extra, key=itemgetter('seq'))
