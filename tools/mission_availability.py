"""Replay v115 native offers without expanding every observation in the JSON report.

All inputs are deduplicated APXREC records ordered by sequence, with the
analyzer's existing session and record bounds. A row is evidence of an offer
only. A dispatch still requires a separate chosen record.
"""
from __future__ import annotations

from collections import Counter

MAX_OFFERS = 128
MAX_REFERENCES = 128


def integer(value, minimum=0):
    """Check a native integer, excluding booleans and out-of-range IDs."""
    return type(value) is int and minimum <= value <= 2147483647


def valid_targets(row):
    """Validate t/primary+additional groups. Zero is valid only for a primary."""
    count = row.get('targets')
    ids = row.get('target_ids')
    if not integer(count) or count > MAX_REFERENCES or not isinstance(ids, str) or len(ids) > 672:
        return False
    tag, *groups = ids.split('/')
    if tag != 't' or len(groups) != count:
        return False
    references = 0
    for group in groups:
        for index, value in enumerate(group.split('+')):
            references += 1
            if (references > MAX_REFERENCES or not 1 <= len(value) <= 10 or not value.isascii()
                    or not value.isdecimal() or not integer(int(value), int(index > 0))):
                return False
    return True


def valid_detail(row, header, slot, seq):
    """Accept only a sealed native slot in this exact contiguous update."""
    return (row['event'] == 'ability' and row['session'] == header['session']
            and integer(row['seq'], 1) and row['seq'] == seq
            and integer(row.get('batch'), 1) and row['batch'] == header['seq']
            and integer(row.get('unit'), 1) and row['unit'] == header['unit']
            and integer(row.get('slot')) and row['slot'] == slot
            and integer(row.get('sealed')) and row['sealed'] == 1
            and integer(row.get('ability_id'), 1)
            and all(isinstance(row.get(k), str) and row[k] for k in ('ability', 'code', 'handler'))
            and all(isinstance(row.get(k), bool) for k in ('input', 'freeaim'))
            and integer(row.get('target_index'), -2147483648) and valid_targets(row))


def read_batch(records, start, previous, conflicts, broken_after):
    """Read one header and all required details atomically, or raise ValueError.

    Numeric slots refer to the preceding complete observation of this actor.
    Return the original evidence rows in current order and the last index read.
    """
    header = records[start]
    base, slots = header.get('base'), header.get('slots')
    if (not integer(header.get('sealed')) or header['sealed'] != 1
            or not integer(header['seq'], 1) or not integer(header.get('unit'), 1)
            or not integer(header.get('history')) or not integer(base)
            or not isinstance(slots, str) or len(slots) > 1 + MAX_OFFERS * 4):
        raise ValueError('invalid_header')
    prefix, *mapping = slots.split(',')
    if prefix != 's' or len(mapping) > MAX_OFFERS:
        raise ValueError('invalid_layout')
    if base and (previous is None or base != previous['seq']):
        raise ValueError('missing_base')
    rows = []
    end = start
    for slot, token in enumerate(mapping):
        if token == 'x':
            end += 1
            seq = header['seq'] + end - start
            if (end >= len(records) or seq in conflicts or seq - 1 in broken_after
                    or not valid_detail(records[end], header, slot, seq)):
                raise ValueError('incomplete_update')
            rows.append(records[end])
        elif (base and 1 <= len(token) <= 3 and token.isascii() and token.isdecimal()
              and int(token) < len(previous['rows'])):
            rows.append(previous['rows'][int(token)])
        else:
            raise ValueError('invalid_slot')
    if len({row['ability_id'] for row in rows}) != len(rows):
        raise ValueError('duplicate_instance')
    return tuple(rows), end


def ambiguous_recipient(row):
    """Recognize torn APXREC fields before using their apparent event or unit.

    The writer always puts decision after event, then history or reason
    after the unit ID in these two records. A final run of digits alone
    may be the prefix of a different actor's ID.
    """
    event = row['event']
    if event == 'ability_set':
        return 'history' not in row
    if event == 'ability_gap':
        return 'reason' not in row
    return 'decision' not in row and any(
        name != event and name.startswith(event)
        for name in ('ability_set', 'ability_gap', 'limit', 'recording_context_lost')
    )


def iter_updates(records, conflicts=(), broken_after=()):
    """Yield every complete ordered observation and explicit invalidation.

    Rows are original read-only evidence. Their position in the yielded tuple
    is the current slot. None means unknown, an empty tuple means confirmed
    empty. A missing unit on an invalidation clears all prior baselines.
    """
    previous = {}
    session = None
    saw_limit = False
    last_seq = last_history = 0
    pos = 0
    while pos < len(records):
        row = records[pos]
        pos += 1
        seq, event = row['seq'], row['event']
        if session != row['session'] or event == 'start':
            previous.clear()
            session, last_seq, last_history = row['session'], 0, 0
            saw_limit = False
            if event == 'start':
                yield dict(seq=seq, unit=None, rows=None, reason='start')
        if last_seq and seq != last_seq + 1:
            previous.clear()
            yield dict(seq=seq, unit=None, rows=None, reason='sequence_gap')
        last_seq = seq
        truncated_end = event == 'end' and row.get('details_truncated') is True
        if seq in conflicts or event in ('limit', 'recording_context_lost') or truncated_end:
            previous.clear()
            reason = 'conflict' if seq in conflicts else ('limit' if truncated_end else event)
            if not truncated_end or reason == 'conflict' or not saw_limit:
                yield dict(seq=seq, unit=None, rows=None, reason=reason)
            if event == 'limit':
                saw_limit = True
        elif ambiguous_recipient(row):
            previous.clear()
            yield dict(seq=seq, unit=None, rows=None, reason='incomplete_identity')
        elif event in ('ability_set', 'ability_gap') or (event == 'ability' and 'batch' in row):
            unit = row.get('unit')
            history = row.get('history')
            if event == 'ability_set' and integer(history):
                if history < last_history:
                    previous.clear()
                    yield dict(seq=seq, unit=None, rows=None, reason='history_rewound')
                last_history = history
            if not integer(unit, 1):
                previous.clear()
                yield dict(seq=seq, unit=None, rows=None, reason='invalid_unit')
            elif event != 'ability_set':
                previous.pop(unit, None)
                reason = 'cache_gap' if event == 'ability_gap' else 'orphan_detail'
                yield dict(seq=seq, unit=unit, rows=None, reason=reason)
            else:
                try:
                    rows, end = read_batch(records, pos - 1, previous.get(unit), conflicts, broken_after)
                except ValueError as exc:
                    previous.pop(unit, None)
                    yield dict(seq=seq, unit=unit, rows=None, reason=str(exc))
                else:
                    pos, last_seq = end + 1, records[end]['seq']
                    previous[unit] = dict(unit=unit, history=history, seq=seq, rows=rows)
                    yield previous[unit]
        if last_seq in broken_after:
            previous.clear()
            yield dict(seq=last_seq, unit=None, rows=None, reason='malformed_record')


def summarize(records, conflicts=(), broken_after=()):
    """Keep the last confirmed row references per actor and count broken chains.

    Old unframed lists lack instance and target identity. Leave their summaries
    untouched. Reused details are never appended to the action stream.
    """
    if not any(r['event'] in ('ability_set', 'ability_gap')
               or (r['event'] == 'ability' and 'batch' in r) for r in records):
        return None
    latest = {}
    gaps = Counter()
    complete = 0
    for update in iter_updates(records, conflicts, broken_after):
        unit = update['unit']
        if update['rows'] is None:
            if unit is None:
                latest.clear()
            else:
                latest.pop(unit, None)
            if update['reason'] != 'start':
                gaps[update['reason']] += 1
            continue
        complete += 1
        latest[unit] = dict(unit=unit, seq=update['seq'], history=update['history'],
                            row_seqs=[row['seq'] for row in update['rows']])
    return dict(complete_updates=complete, gaps=dict(sorted(gaps.items())),
                latest=[latest[unit] for unit in sorted(latest)])
