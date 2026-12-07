"""Summarize unattributed friendly losses from the recorded tactical evidence."""

from bisect import bisect_right
from collections import defaultdict
from math import isfinite


RESULT_EVENTS = {'result', 'result_target'}
UNKNOWN_ABILITIES = {'', 'none', 'unknown', 'unseen_attack'}
LANDED_HITS = {'ehit_success', 'ehit_crit', 'ehit_graze', 'success', 'crit', 'graze', '0', '1', '2'}


def index(value):
    """Return a native index or None, rejecting booleans and negative sentinels."""
    return value if type(value) is int and value >= 0 else None


def health_pair(before, after):
    """Return two measured values or None when either value is unavailable."""
    if all(type(value) is int or (type(value) is float and isfinite(value))
           for value in (before, after)):
        return before, after
    return None


def resolved_targets(records, friendly_ids):
    """Group resolved friendly results by target and native frame, irrespective of emission order."""
    grouped = defaultdict(list)
    for row in records:
        if (row['event'] not in RESULT_EVENTS
                or str(row.get('interruption', '')).casefold() == 'einterruptionstatus_interrupt'):
            continue
        target = index(row.get('target'))
        if not target or (target not in friendly_ids and row.get('target_scope') != 'friendly'):
            continue
        history = index(row.get('history'))
        grouped[target, history, row['seq'] if history is None else None].append(row)
    return grouped


def target_result(rows, target, history):
    """Combine duplicate records without double-counting loss or filling in a redacted identity.

    A shield-only change needs a recorded landed hit. Loss of temporary shield
    by itself also occurs on effect expiry. The actual change is measured in HP
    and shield points and attached to the resolved frame.
    """
    pairs = {}
    for stat in ('hp', 'shield'):
        values = {pair for row in rows if (pair := health_pair(
            row.get(f'target_{stat}_before'), row.get(f'target_{stat}_after'))) is not None}
        if len(values) > 1:
            return None
        pairs[stat] = next(iter(values), (None, None))
    reasons = []
    abilities = {value.strip().casefold() for row in rows if isinstance(value := row.get('ability'), str)}
    sources = {source for row in rows if (source := index(row.get('source')))}
    if 'unseen_attack' in abilities or any(row.get('source_scope') == 'unseen_other' for row in rows):
        reasons.append('masked_source')
    else:
        if not sources:
            reasons.append('missing_source')
        if not abilities - UNKNOWN_ABILITIES:
            reasons.append('missing_activation')
        if len(sources) > 1 or len(abilities - UNKNOWN_ABILITIES) > 1:
            reasons.append('conflicting_attribution')
    hp_before, hp_after = pairs['hp']
    shield_before, shield_after = pairs['shield']
    hp_loss = max(0, hp_before - hp_after) if hp_before is not None else 0
    landed = any(str(row.get('hit', '')).casefold() in LANDED_HITS for row in rows)
    shield_loss = max(0, shield_before - shield_after) if shield_before is not None else 0
    return {
        'unit': target, 'history': history, 'seq': rows[0]['seq'],
        'turn': next((turn for row in rows if (turn := index(row.get('turn'))) is not None), None),
        'decision': index(rows[0].get('decision')),
        'hp_before': hp_before, 'hp_after': hp_after, 'hp_loss': hp_loss,
        'shield_before': shield_before, 'shield_after': shield_after,
        'shield_loss': shield_loss if hp_loss or landed else 0,
        'reasons': reasons,
    }


def live_history(row):
    """Read live observation clocks. Delayed result histories are lower bounds only."""
    event = row['event']
    history = index(row.get('history'))
    if history is None:
        return None
    if event in {'start', 'phase', 'unit'} or (event == 'game_score' and row.get('source') == 'legacy_runtime'):
        return history
    if event == 'end' and (pending := index(row.get('history_pending'))) is not None:
        return history + pending
    return None


def friendly_snapshots(records, friendly_ids):
    """Bound HP samples with recorded history without assigning stale phase times to snapshots."""
    snapshots = defaultdict(list)
    next_history = None
    ceilings = {}
    for row in reversed(records):
        history = live_history(row)
        if history is not None:
            next_history = history
        if row['event'] == 'unit' and row.get('scope') == 'friendly' and row.get('id') in friendly_ids:
            ceilings[row['seq']] = next_history

    lower = -1
    turn = None
    for row in records:
        history = live_history(row)
        if history is None and row['event'] in RESULT_EVENTS | {'patrol_drain'}:
            history = index(row.get('history'))
        if history is not None:
            lower = max(lower, history)
        if row['event'] == 'phase':
            turn = index(row.get('turn'))
        if row['seq'] not in ceilings:
            continue
        upper = ceilings[row['seq']]
        snapshots[row['id']].append({
            'seq': row['seq'], 'decision': index(row.get('decision')),
            'turn': index(row.get('turn')) if 'turn' in row else turn,
            'lower': lower, 'upper': upper,
            'hp': row.get('hp'), 'shield': row.get('shield'), 'poisoned': row.get('poisoned'),
        })
    return snapshots


def explain_hp_change(before, after, ordered, next_seq, used):
    """Look for a continuous, unambiguous chain of recorded HP transitions.

    Reconcile every change known to precede the sample, including healing.
    The native window can include results printed after the sample. A change
    with only an upper bound may complete the chain within the same decision
    before the next sample. Each explained result is used once.
    """
    by_history = lambda row: row['history']
    start = bisect_right(ordered, before['lower'], key=by_history)
    upper = after['upper']
    stop = bisect_right(ordered, after['lower'] if upper is None else upper, key=by_history)
    hp = before['hp']
    matched = []
    for position in range(start, stop):
        row = ordered[position]
        seq = row['seq']
        if seq in used or seq <= before['seq']:
            continue
        if seq > after['seq'] and row['history'] > after['lower']:
            if hp == after['hp']:
                break
            if (after['decision'] is None or row['decision'] != after['decision']
                    or (next_seq is not None and seq >= next_seq)):
                continue
        if row['hp_before'] != hp:
            return False
        matched.append(seq)
        hp = row['hp_after']
    if not matched or hp != after['hp']:
        return False
    used.update(matched)
    return True


def snapshot_losses(snapshots, results):
    """Keep unexplained net HP drops as intervals and treat poison as a hypothesis."""
    observations = []
    for unit, samples in snapshots.items():
        dated = sorted((row for row in results.get(unit, ())
                        if (row['history'] is not None and row['hp_before'] is not None
                            and row['hp_before'] != row['hp_after'])),
                       key=lambda row: row['history'])
        used = set()
        for position, (before, after) in enumerate(zip(samples, samples[1:]), 1):
            pair = health_pair(before['hp'], after['hp'])
            if pair is None or pair[0] <= pair[1]:
                continue
            next_seq = samples[position + 1]['seq'] if position + 1 < len(samples) else None
            if explain_hp_change(before, after, dated, next_seq, used):
                continue
            observations.append({
                'unit': unit, 'seq_before': before['seq'], 'seq': after['seq'],
                'decision': after['decision'], 'turn': after['turn'],
                'history': after['lower'] if after['lower'] == after['upper'] else None,
                'history_after': before['lower'] if before['lower'] >= 0 else None,
                'history_through': after['upper'],
                'hp_before': pair[0], 'hp_after': pair[1], 'hp_loss': pair[0] - pair[1],
                'shield_before': before['shield'], 'shield_after': after['shield'],
                'hypotheses': ['poison'] if before['poisoned'] is True or after['poisoned'] is True else [],
                'reasons': ['no_matching_hp_result'],
            })
    return sorted(observations, key=lambda row: row['seq'])


def damage_coverage(records, sequence_gaps, truncated, invalid_records, result_conflicts, incomplete_results):
    """Describe the observed recording boundary and explicit missing evidence."""
    start = next((row for row in records if row['event'] == 'start'), {})
    terminal = next((row for row in reversed(records) if row['event'] in {'end', 'recording_context_lost'}), {})
    end = terminal if terminal.get('event') == 'end' else {}
    limit = next((row for row in records if row['event'] == 'limit'), {})
    pending = index(end.get('history_pending'))
    history_gaps = []
    drained = index(start.get('history'))
    last_result = None
    for row in records:
        if row['event'] == 'patrol_history_gap':
            history_gaps.append({'first': index(row.get('first')), 'last': index(row.get('last'))})
        if row['event'] in RESULT_EVENTS:
            history = index(row.get('history'))
            if history is not None and (last_result is None or history > last_result):
                last_result = history
        if row['event'] == 'patrol_drain':
            history = index(row.get('history'))
        else:
            history = index(row.get('history_drained')) if row['event'] == 'phase' else None
        if history is not None and (drained is None or history > drained):
            drained = history
    terminal_history = index(terminal.get('history'))
    reasons = [reason for present, reason in (
        (not start, 'missing_start'), (not end, 'missing_end'),
        (end and end.get('outcome') not in {'win', 'loss'}, 'unconfirmed_end'),
        (terminal.get('event') == 'recording_context_lost', 'recording_context_lost'),
        (truncated, 'record_limit'), (pending, 'pending_history'),
        (sequence_gaps, 'sequence_gaps'), (history_gaps, 'history_gaps'),
        (invalid_records, 'invalid_records'), (result_conflicts, 'conflicting_target_results'),
        (incomplete_results, 'incomplete_target_results'),
    ) if present]
    return {
        'status': 'partial' if reasons else 'recorded_portion', 'reasons': reasons,
        'first_seq': records[0]['seq'] if records else None,
        'last_seq': records[-1]['seq'] if records else None,
        'last_decision': index(records[-1].get('decision')) if records else None,
        'limit_decision': index(limit.get('decision')), 'limit_seq': limit.get('seq'),
        'history_started': index(start.get('history')),
        'history_drained': terminal_history if terminal_history is not None else drained,
        'last_result_history': last_result, 'history_pending': pending,
        'missing_sequence_count': sequence_gaps, 'history_gaps': history_gaps,
    }


def summarize_damage(records, sequence_gaps, truncated, invalid_sequences):
    """Separate resolved, unattributed friendly loss from an unexplained sample interval."""
    results = defaultdict(list)
    unattributed = []
    conflicts = False
    incomplete = False
    if invalid_sequences:
        records = [row for row in records if row['seq'] not in invalid_sequences]
    friendly_ids = {row['id'] for row in records if row['event'] == 'unit'
                    and row.get('scope') == 'friendly' and index(row.get('id'))}
    for (target, history, _), group in resolved_targets(records, friendly_ids).items():
        row = target_result(group, target, history)
        if row is None:
            conflicts = True
            continue
        if history is None or (row['hp_before'] is None and row['shield_before'] is None):
            incomplete = True
        results[target].append(row)
        if (row['hp_loss'] or row['shield_loss']) and row['reasons']:
            unattributed.append(row)
    return {
        'resolved_target_losses': unattributed,
        'unexplained_hp_drops': snapshot_losses(friendly_snapshots(records, friendly_ids), results),
        'coverage': damage_coverage(records, sequence_gaps, truncated, invalid_sequences, conflicts, incomplete),
    }


def damage_summary_lines(damage):
    """Format the per-mission evidence and the observation boundary for the CLI."""
    hits = damage['resolved_target_losses']
    drops = damage['unexplained_hp_drops']
    coverage = damage['coverage']
    if hits or drops:
        yield (f'  Damage with unidentified source in the recorded portion '
               f'(resolved target losses={len(hits)}, unexplained HP drops={len(drops)}).')
    else:
        yield '  No damage with unidentified source was observed in the recorded portion.'
    for title, entries in (('Resolved target loss', hits), ('Unexplained HP drop between snapshots', drops)):
        for row in entries:
            values = {key: value if value is not None else '?' for key, value in row.items()}
            clock = 'history={history}, seq={seq}'.format_map(values)
            if 'seq_before' in values:
                clock = 'seq={seq_before}..{seq}, history=({history_after}, {history_through}]'.format_map(values)
            detail = (f'    {title} (' + ('unit={unit}, ' + clock
                      + ', decision={decision}, observed turn={turn}, HP {hp_before}->{hp_after}, '
                        'shield {shield_before}->{shield_after}').format_map(values)
                      + ', ' + ', '.join(row['reasons']))
            if row.get('hypotheses'):
                detail += ', possible poisoning'
            yield detail + ')'
    if coverage['reasons']:
        yield ('  Damage evidence coverage is partial (' + ', '.join(coverage['reasons'])
               + f"). Last seq={coverage['last_seq']}, limit decision={coverage['limit_decision']}, "
               f"history drained={coverage['history_drained']}, last result={coverage['last_result_history']}, "
               f"pending={coverage['history_pending']}, "
               f"missing sequence numbers={coverage['missing_sequence_count']}.")
        for gap in coverage['history_gaps']:
            yield f"    Unreadable native history {gap['first']}..{gap['last']}."
