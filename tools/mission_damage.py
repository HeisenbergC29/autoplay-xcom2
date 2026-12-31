"""Summarize unattributed friendly losses from the recorded tactical evidence."""

import re
from bisect import bisect_right
from collections import defaultdict
from itertools import chain
from math import isfinite


RESULT_EVENTS = {'result', 'result_target'}
NATIVE_DAMAGE_EVENT = 'damage_result'
BLEEDOUT_EVENT = 'bleedout_death'
ENVIRONMENT_PROOF = {'event_ref', 'object_ref', 'target_ref'}
ENVIRONMENT_TRIGGER_FIELDS = ('environment_trigger_history', 'environment_trigger_event',
                              'environment_trigger_ability', 'environment_trigger_ability_id')
RADIAL_TRACE_FIELDS = ('radial_trace', 'radial_event', 'radial_object', 'radial_object_name')
RADIAL_SOURCES = {
    'event_ref': ('unseen_other', 'masked'), 'object_ref': ('unseen_other', 'masked'),
    'target_type': ('unattributed', 'missing'), 'same_frame': ('unattributed', 'missing'),
}
RADIAL_LABELS = {
    'event_ref': 'source references the radial event',
    'object_ref': 'source references the object',
    'target_type': 'target and damage type match',
    'same_frame': 'damage type matches in the same frame only',
    'hidden_object': 'object visibility unverified',
    'history_gap': 'previous frame unavailable',
    'ambiguous': 'no unique event or hit',
    'reference_mismatch': 'inconsistent references or damage type',
    'incomplete': 'incomplete radial evidence',
    'object_missing': 'object identity unavailable',
    'conflicting_copies': 'conflicting copies of the hit',
    'invalid': 'invalid radial evidence',
}
RADIAL_INCOMPATIBLE = (
    'ability', 'ability_id', 'item_id', 'direct_result', 'effect_template', 'effect_lookup',
    'effect_index', 'effect_tick_index', 'environment_event', 'environment_object',
    'environment_object_name', 'environment_cause', 'environment_cause_scope', *ENVIRONMENT_TRIGGER_FIELDS,
)
RADIAL_COMPARISON_FIELDS = (*RADIAL_TRACE_FIELDS, 'target', 'source', 'source_scope', 'source_evidence',
                            *RADIAL_INCOMPATIBLE)
ENVIRONMENT_UNRESOLVED = {
    'no_radial_event': 'missing_radial_event', 'no_unit_event': 'no_unit_affecting_blast',
    'object_missing': 'missing_environment_object', 'reference_mismatch': 'environment_reference_mismatch',
    'ambiguous': 'ambiguous_environment_source', 'candidate': 'unverified_environment_source',
    'hidden_object': 'masked_environment_source', 'entry_budget': 'environment_entry_budget',
    'unmatched': 'unverified_environment_source',
}
PUBLIC_UNIT_SCOPES = {'friendly', 'visible_enemy'}
UNKNOWN_ABILITIES = {'', 'none', 'unknown', 'unseen_attack'}
PUBLIC_TICK_STATUSES = {'poisoned', 'burning', 'acid'}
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


def history_after_gap(records):
    """Return readable boundaries whose previous native frame was unavailable."""
    return {last + 1 for row in records if row['event'] == 'patrol_history_gap'
            and (last := index(row.get('last'))) is not None}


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


def same_radial_trace(previous, row):
    """Compare optional evidence strictly, including scalar types before sequence deduplication."""
    missing = object()
    fields = RADIAL_TRACE_FIELDS
    if 'radial_trace' in previous or 'radial_trace' in row:
        fields = RADIAL_COMPARISON_FIELDS
    for field in fields:
        left, right = previous.get(field, missing), row.get(field, missing)
        if type(left) is not type(right) or left != right:
            return False
    return True


def reconcile_radial_trace(previous, row):
    """Keep optional evidence only when duplicate hits agree on presence, type and value.

    The first disagreement replaces the indexed trace with an identity-free
    marker. Later copies can only retain that marker. Raw records stay intact.
    """
    if same_radial_trace(previous, row):
        return previous
    hit = {k: v for k, v in previous.items() if k not in RADIAL_TRACE_FIELDS}
    hit['radial_trace'] = 'conflicting_copies'
    return hit


def note_rejected_radial(rejected, row):
    """Keep only comparison fields from a disputed sequence, once per session-local hit.

    Two rejected rows can agree with each other but contradict a surviving
    observation. Keep their common trace or the irreversible conflict marker.
    """
    key = row.get('damage_key')
    if (row.get('event') != NATIVE_DAMAGE_EVENT or row.get('target_scope') != 'friendly'
            or row.get('damage_context') != 'area_damage' or row.get('environment_link') != 'no_unit_event'
            or not isinstance(key, str) or not key):
        return
    if key in rejected:
        rejected[key] = reconcile_radial_trace(rejected[key], row)
    else:
        rejected[key] = {field: row[field] for field in RADIAL_COMPARISON_FIELDS if field in row}


def native_damage_frames(records, rejected_radial=None):
    """Index native hits by their exact target/frame and discard conflicting copies.

    Multiple distinct indices at the same target/frame are independent hits.
    Keep the affected frame even when its only native record is unusable.
    A disagreement confined to the optional no_unit_event trace preserves
    the single verified damage result and its measured health transition.
    Rejected sequences can only suppress a surviving trace, never supply a hit.
    """
    frames = defaultdict(dict)
    conflicts = defaultdict(set)
    invalid = 0
    for row in records:
        if row['event'] != NATIVE_DAMAGE_EVENT or row.get('target_scope') != 'friendly':
            continue
        target, history, slot = (index(row.get(field)) for field in ('target', 'history', 'result_index'))
        group = row.get('damage_group')
        key = row.get('damage_key')
        if (not target or history is None or slot is None or group != f'{history}:{target}'
                or key != f'{group}:{slot}' or index(row.get('native_hp_damage')) is None
                or index(row.get('native_shield_absorbed')) is None):
            invalid += 1
            if target and history is not None:
                frames[target, history].pop(key, None)
                conflicts[target, history].add(key)
            continue
        entries = frames[target, history]
        if key in conflicts[target, history]:
            continue
        previous = entries.get(key)
        if previous is None:
            if (rejected_radial and key in rejected_radial and row.get('damage_context') == 'area_damage'
                    and row.get('environment_link') == 'no_unit_event'):
                entries[key] = reconcile_radial_trace(row, rejected_radial[key])
            else:
                entries[key] = row
        elif any(previous.get(field) != row.get(field) for field in (
            'native_hp_damage', 'native_shield_absorbed', 'damage_context', 'source_scope', 'source', 'ability',
            'source_evidence', 'direct_result',
            'tick_status', 'tick_effect_id', 'health_delta_scope', 'target_hp_before', 'target_hp_after',
            'target_shield_before', 'target_shield_after',
            'environment_link', 'environment_event', 'environment_object', 'environment_object_name',
            'environment_cause_scope', 'environment_cause', *ENVIRONMENT_TRIGGER_FIELDS,
        )):
            del entries[key]
            conflicts[target, history].add(key)
            invalid += 1
        elif row.get('damage_context') == 'area_damage' and row.get('environment_link') == 'no_unit_event':
            entries[key] = reconcile_radial_trace(previous, row)
    return frames, {frame for frame, keys in conflicts.items() if keys}, invalid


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


def has_periodic_proof(row):
    """Recognize status evidence recorded for this exact native tick and target."""
    name = row.get('tick_status')
    if row.get('damage_context') != 'effect_tick' or not index(row.get('tick_effect_id')) or not isinstance(name, str):
        return False
    name = name.strip().casefold()
    public_source = row.get('source_scope') in PUBLIC_UNIT_SCOPES and index(row.get('source'))
    return name not in UNKNOWN_ABILITIES and (name in PUBLIC_TICK_STATUSES or bool(public_source))


def environment_trigger(row, start_history, after_gap):
    """Accept only a complete, earlier public action within the recorder's eight-frame bound."""
    history = index(row.get('history'))
    parent = index(row.get('environment_trigger_history'))
    event = index(row.get('environment_trigger_event'))
    ability = row.get('environment_trigger_ability')
    ability_id = index(row.get('environment_trigger_ability_id'))
    if (history is None or parent is None or start_history is None or parent <= start_history
            or not 1 <= history - parent <= 8 or not event or event == row.get('environment_event')
            or not ability_id or not isinstance(ability, str) or ability.strip().casefold() in UNKNOWN_ABILITIES
            or any(frame in after_gap for frame in range(parent, history + 1))):
        return None
    return {field: row[field] for field in ENVIRONMENT_TRIGGER_FIELDS}


def environment_initiator(row, start_history, after_gap):
    """Separate an independently recorded cause from a verified parent action or an unknown actor."""
    scope = row.get('environment_cause_scope')
    cause = index(row.get('environment_cause')) if scope in PUBLIC_UNIT_SCOPES else None
    if not cause:
        reasons = {'unseen_other': 'masked_environment_initiator',
                   'conflicting': 'conflicting_environment_initiator'}
        return {'environment_cause': None, 'environment_cause_scope': scope if scope in reasons else 'unattributed',
                'reasons': [reasons.get(scope, 'missing_environment_initiator')]}
    trigger = {}
    if any(field in row for field in ENVIRONMENT_TRIGGER_FIELDS):
        trigger = environment_trigger(row, start_history, after_gap)
        if not trigger:
            return {'environment_cause': None, 'environment_cause_scope': 'unattributed',
                    'reasons': ['unverified_environment_trigger']}
    return {'environment_cause': cause, 'environment_cause_scope': scope, 'reasons': [], **trigger}


def radial_evidence(row, single_result=True):
    """Describe an indexed unflagged event, disclosing only a coherent possible association."""
    if ('radial_trace' not in row or row.get('damage_context') != 'area_damage'
            or row.get('environment_link') != 'no_unit_event'):
        return {}
    trace = row['radial_trace']
    if not isinstance(trace, str) or trace not in RADIAL_LABELS:
        return {'radial_trace': 'invalid'}
    if trace not in RADIAL_SOURCES:
        return {'radial_trace': trace}
    target, event, obj = (index(row.get(k)) for k in ('target', 'radial_event', 'radial_object'))
    name = row.get('radial_object_name')
    if (not single_result or not target or not event or not obj or len({target, event, obj}) != 3
            or not isinstance(name, str) or name.strip().casefold() in ('', 'none') or not name.isprintable()
            or index(row.get('source')) != 0 or any(k in row for k in RADIAL_INCOMPATIBLE)
            or (row.get('source_scope'), row.get('source_evidence')) != RADIAL_SOURCES[trace]):
        return {'radial_trace': 'invalid'}
    return {'radial_trace': trace, 'possible_environment': {'event': event, 'object': obj, 'object_name': name}}


def environmental_loss(row, start_history=None, after_gap=(), single_result=True):
    """Return guarded, independent object and initiator evidence for an area damage result."""
    link = row.get('environment_link')
    object_id = index(row.get('environment_object'))
    event_id = index(row.get('environment_event'))
    if link not in ENVIRONMENT_PROOF or not object_id or not event_id:
        if link not in ENVIRONMENT_UNRESOLVED:
            link = 'unmatched'
        history = index(row.get('history'))
        eligible = (single_result and history is not None and history > 0 and history not in after_gap
                    and (start_history is None or history > start_history))
        return {'environment_link': link, 'environment_object': None, 'environment_event': None,
                'environment_cause': None, 'environment_cause_scope': 'unresolved',
                'reasons': [ENVIRONMENT_UNRESOLVED[link]],
                'hypotheses': ['environment_explosion'] if link in {'ambiguous', 'candidate'} else [],
                **radial_evidence(row, eligible)}
    name = row.get('environment_object_name')
    return {'environment_link': link, 'environment_object': object_id, 'environment_event': event_id,
            'environment_object_name': name if isinstance(name, str) else None,
            'hypotheses': [], **environment_initiator(row, start_history, after_gap)}


def native_loss(row, transition, start_history=None, after_gap=(), single_result=True):
    """Describe one native loss, keeping original source visibility and measured HP separate."""
    periodic = has_periodic_proof(row)
    source_is_public = row.get('source_scope') in PUBLIC_UNIT_SCOPES
    source = index(row.get('source')) if source_is_public else None
    ability = row.get('ability') if source else None
    reasons = []
    if row.get('source_scope') == 'unseen_other':
        reasons.append('masked_source')
    elif not source:
        reasons.append('missing_source')
    elif not periodic and (not isinstance(ability, str) or ability.strip().casefold() in UNKNOWN_ABILITIES):
        reasons.append('missing_activation')
    if row.get('damage_context') == 'effect_tick' and not periodic:
        reasons.append('unverified_effect_tick')
    result = {key: transition.get(key) if transition else None for key in (
        'hp_before', 'hp_after', 'shield_before', 'shield_after', 'hp_loss', 'shield_loss',
    )}
    result |= {
        'unit': row['target'], 'history': row['history'], 'seq': row['seq'],
        'decision': index(row.get('decision')), 'turn': index(row.get('turn')),
        'damage_key': row['damage_key'], 'damage_group': row['damage_group'],
        'native_hp_damage': row['native_hp_damage'], 'native_shield_absorbed': row['native_shield_absorbed'],
        'tick_status': row['tick_status'] if periodic else None,
        'tick_effect_id': row['tick_effect_id'] if periodic else None,
        'source': source, 'ability': ability, 'reasons': reasons,
    }
    if row.get('damage_context') in ('area_damage', 'falling'):
        # A missing pair is not a measured zero, even when the other stat is present.
        for stat in ('hp', 'shield'):
            if result[f'{stat}_before'] is None or result[f'{stat}_after'] is None:
                result[f'{stat}_loss'] = None
    if row.get('damage_context') == 'area_damage':
        result |= environmental_loss(row, start_history, after_gap, single_result)
        result['source'] = None
        result['ability'] = None
    return result


def bleedout_deaths(records, native_frames, legacy_frames, results):
    """Accept one proven terminal stock bleedout per exact friendly frame and target."""
    grouped = defaultdict(list)
    invalid_frames = set()
    after_gap = history_after_gap(records)
    conflicts = False
    for row in records:
        if row['event'] != BLEEDOUT_EVENT or row.get('target_scope') != 'friendly':
            continue
        target, history, effect = (index(row.get(field)) for field in ('target', 'history', 'bleedout_effect_id'))
        hp = health_pair(row.get('target_hp_before'), row.get('target_hp_after'))
        if not target or history is None or row.get('damage_group') != f'{history}:{target}':
            conflicts = True
            continue
        if (not effect or hp is None or not hp[0] > hp[1] == 0 or row.get('target_alive_after') is not False
                or row.get('target_bleeding_out_after') is not False or (target, history) in native_frames
                or history in after_gap):
            invalid_frames.add((target, history))
            conflicts = True
            continue
        grouped[target, history].append(row)
    deaths = []
    for (target, history), rows in grouped.items():
        if (target, history) in invalid_frames:
            continue
        transition = target_result(rows, target, history)
        if transition is None or len({row['bleedout_effect_id'] for row in rows}) != 1:
            conflicts = True
            continue
        legacy_frames.pop((target, history, None), None)
        transition['reasons'] = []
        transition['damage_group'] = rows[0]['damage_group']
        transition['bleedout_effect_id'] = rows[0]['bleedout_effect_id']
        results[target].append(transition)
        deaths.append(transition)
    return deaths, conflicts


def native_frame_transition(legacy, native, target, history, loss=None):
    """Join adjacent health evidence by exact group without multiplying net HP by hit count."""
    group = f'{history}:{target}'
    measured = [row for row in legacy if row.get('damage_group') == group]
    measured.extend(row for row in native if row.get('health_delta_scope') == 'frame')
    if loss and native:
        # A multi-hit delta has only one exact health pair. Keep it at the
        # first result sequence so the adjacent sample can reconcile it once.
        measured.append(dict(seq=native[0]['seq'], turn=loss.get('turn'), decision=loss.get('decision'),
                             target_hp_before=loss['hp_before'], target_hp_after=loss['hp'],
                             target_shield_before=loss.get('shield_before'), target_shield_after=loss.get('shield')))
    if not measured:
        return None, False
    transition = target_result(sorted(measured, key=lambda row: row['seq']), target, history)
    if transition is not None and transition['shield_before'] is not None and any(
        row['native_shield_absorbed'] > 0 for row in native
    ):
        transition['shield_loss'] = max(0, transition['shield_before'] - transition['shield_after'])
    return transition, transition is None


def committed_losses(records, invalid_sequences=()):
    """Index one consistent pair per friendly delta, excluding damaged or contradictory copies."""
    pairs = {}
    rejected = set()
    for row in records:
        if row['event'] != 'unit_loss' or row.get('scope') != 'friendly':
            continue
        key = index(row.get('id')), index(row.get('history'))
        if not all(key):
            continue
        hp = health_pair(row.get('hp_before'), row.get('hp'))
        alive, dead = row.get('alive'), row.get('dead')
        if (row['seq'] in invalid_sequences or row.get('alive_before') is not True
                or type(alive) is not bool or type(dead) is not bool or (alive and dead)
                or hp is None or (hp[0] <= hp[1] and not dead)):
            rejected.add(key)
            continue
        previous = pairs.setdefault(key, row)
        if any(previous.get(field) != row.get(field) for field in (
                'hp_before', 'hp', 'alive', 'dead', 'shield_before', 'shield')):
            rejected.add(key)
    return {key: row for key, row in pairs.items() if key not in rejected}


def terminal_enemy_losses(records):
    """Recover a missing final visible enemy sample from a corroborated, fatal area target only."""
    last, deaths, hits, results = {}, defaultdict(list), defaultdict(list), defaultdict(list)
    boundary = previous = 0
    for row in records:
        seq = index(row.get('seq'))
        if not seq:
            return
        if seq != previous + 1 or row['event'] in ('patrol_history_gap', 'terrain_gap'):
            boundary = seq
        previous = seq
        if row['event'] == 'unit_control':
            last.pop(index(row.get('unit')), None)
        actor = index(row.get('id'))
        if row['event'] == 'unit' and actor:
            last[actor] = row
        target = index(row.get('target'))
        history = index(row.get('history'))
        if not history:
            continue
        if row['event'] == 'result':
            results[history].append(row)
        elif row['event'] == 'result_target' and target and row.get('target_alive_after') is False:
            deaths[target].append(row)
        elif row['event'] == 'impact_delta' and target:
            hits[history, target].append(row)
    for actor, candidates in deaths.items():
        if len(candidates) != 1 or actor not in last:
            continue
        death, prior = candidates[0], last[actor]
        history = death['history']
        if len(results[history]) != 1 or len(hits[history, actor]) != 1:
            continue
        result, hit = results[history][0], hits[history, actor][0]
        hp = health_pair(death.get('target_hp_before'), death.get('target_hp_after'))
        if (hp and hp[0] > 0 and hp[1] == 0 and hp[0] == prior.get('hp')
                and prior.get('scope') == 'visible_enemy' and prior.get('alive') is True
                and boundary <= prior['seq'] < min(death['seq'], hit['seq'], result['seq'])
                and result.get('interruption') != 'eInterruptionStatus_Interrupt'
                and death.get('decision') == hit.get('decision') == result.get('decision')
                and hit.get('template') == prior.get('template')
                and index(result.get('source')) and index(result.get('ability_id'))
                and result.get('source_scope') == 'friendly' and death.get('source_scope') == 'friendly'
                and all(result.get(k) == death.get(k) for k in ('source', 'ability_id', 'turn', 'ability'))
                and hit.get('local_owner') is False and hit.get('cosmetic') is False
                and hit.get('damage_context') == 'ability' and hit.get('source_ref') == result['source']
                and health_pair(hit.get('hp_before'), hit.get('hp_after')) == hp):
            yield hp[0]


def health_samples(records, losses):
    """Expand only for health accounting. Never fabricate tactical snapshots or score inputs."""
    for row in records:
        if row['event'] != 'unit_loss':
            yield row
            continue
        if losses.get((index(row.get('id')), index(row.get('history')))) is not row:
            continue
        # Both endpoints belong to the same observation. This also accounts
        # for healing between the preceding poll and the terminal action.
        fields = dict(event='unit', scope='friendly', id=row['id'], seq=row['seq'],
                      decision=row.get('decision'), turn=row.get('turn'))
        yield dict(fields, history=row['history'] - 1, hp=row['hp_before'],
                   shield=row.get('shield_before'), alive=True)
        yield dict(fields, history=row['history'], hp=row['hp'], shield=row.get('shield'),
                   alive=False if row['dead'] else row['alive'] or None)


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
        if history is None and row['event'] in RESULT_EVENTS | {'patrol_drain', NATIVE_DAMAGE_EVENT, BLEEDOUT_EVENT}:
            history = index(row.get('history'))
        if history is not None:
            lower = max(lower, history)
        if row['event'] == 'phase':
            turn = index(row.get('turn'))
        if row['seq'] not in ceilings:
            continue
        # Each simultaneous casualty carries its own exact pair. The other
        # unit may already have advanced the shared observation clock.
        exact = index(row.get('history'))
        upper = exact if exact is not None else ceilings[row['seq']]
        snapshots[row['id']].append({
            'seq': row['seq'], 'decision': index(row.get('decision')),
            'turn': index(row.get('turn')) if 'turn' in row else turn,
            'lower': exact if exact is not None else lower, 'upper': upper,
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


def snapshot_losses(snapshots, results, native_frames=()):
    """Keep unexplained intervals and mark native damage that may already be included."""
    observations = []
    native_hp_histories = defaultdict(list)
    for (unit, history), entries in native_frames:
        native_hp_histories[unit].extend(history for row in entries.values() if row['native_hp_damage'])
    for unit, samples in snapshots.items():
        native_hp = sorted(native_hp_histories.get(unit, ()))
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
            observation = {
                'unit': unit, 'seq_before': before['seq'], 'seq': after['seq'],
                'decision': after['decision'], 'turn': after['turn'],
                'history': after['lower'] if after['lower'] == after['upper'] else None,
                'history_after': before['lower'] if before['lower'] >= 0 else None,
                'history_through': after['upper'],
                'hp_before': pair[0], 'hp_after': pair[1], 'hp_loss': pair[0] - pair[1],
                'shield_before': before['shield'], 'shield_after': after['shield'],
                'hypotheses': ['poison'] if before['poisoned'] is True or after['poisoned'] is True else [],
                'reasons': ['no_matching_hp_result'],
            }
            upper = after['upper'] if after['upper'] is not None else after['lower']
            overlap = bisect_right(native_hp, upper) - bisect_right(native_hp, before['lower'])
            if overlap > 0:
                observation['overlapping_native_results'] = overlap
            observations.append(observation)
    return sorted(observations, key=lambda row: row['seq'])


def damage_coverage(records, sequence_gaps, truncated, invalid_records, result_conflicts, incomplete_results,
                    invalid_native=0, unmatched_frames=()):
    """Describe the observed recording boundary and explicit missing evidence."""
    start = next((row for row in records if row['event'] == 'start'), {})
    terminal = next((row for row in reversed(records) if row['event'] in {'end', 'recording_context_lost'}), {})
    end = terminal if terminal.get('event') == 'end' else {}
    limit = next((row for row in records if row['event'] == 'limit'), {})
    pending = index(end.get('history_pending'))
    history_gaps = []
    damage_gaps = []
    drained = index(start.get('history'))
    last_result = None
    for row in records:
        if row['event'] == 'patrol_history_gap':
            history_gaps.append({'first': index(row.get('first')), 'last': index(row.get('last'))})
        if row['event'] == 'damage_history_gap':
            damage_gaps.append({'history': index(row.get('history')), 'unit': index(row.get('target')),
                                'reason': row.get('reason')})
        if row['event'] in RESULT_EVENTS | {NATIVE_DAMAGE_EVENT, BLEEDOUT_EVENT}:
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
        (damage_gaps, 'damage_history_gaps'), (invalid_native, 'invalid_native_damage'),
        (unmatched_frames, 'unmatched_frame_loss'),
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
        'missing_sequence_count': sequence_gaps, 'history_gaps': history_gaps, 'damage_history_gaps': damage_gaps,
        'invalid_native_damage_count': invalid_native, 'unmatched_damage_frames': list(unmatched_frames),
    }


def attack_result_evidence(rows, group):
    """Keep distinct resolved observations for just this friendly target and frame."""
    observations = {}
    for row in rows:
        if row.get('damage_group') != group:
            continue
        signature = tuple(row.get(field) for field in ('source_scope', 'source', 'ability', 'hit', 'chance'))
        observations.setdefault(signature, row)
    return list(observations.values())


def attach_attack_evidence(hit, row, observations, after_gap):
    """Join only an explicit native action match. Never infer an actor from another row."""
    basis = row.get('source_evidence')
    if basis is None or row.get('damage_context') != 'ability':
        return False
    if hit['reasons']:
        hit['source_evidence'] = 'masked' if 'masked_source' in hit['reasons'] else 'missing'
        return False
    if basis != 'visible_before' and row.get('direct_result') is not True:
        return False
    scope = row.get('source_scope')
    valid = (row.get('direct_result') is True and (
        (basis == 'visible_before' and scope == 'visible_enemy' and not after_gap and row['history'] > 0)
        or (basis == 'visible_at_result' and scope == 'visible_enemy')
        or (basis == 'friendly' and scope == 'friendly')))
    expected = (scope, hit['source'], hit['ability'])
    if basis == 'visible_before':
        # The independent result intentionally describes visibility *after* the hit.
        expected = ('unseen_other', 0, 'unseen_attack')
    if not valid or any((entry.get('source_scope'), entry.get('source'), entry.get('ability')) != expected
                        for entry in observations):
        hit.update(source=None, ability=None, source_evidence='unverified',
                   reasons=['conflicting_attribution' if valid else 'unverified_source_evidence'])
        return False
    hit['source_evidence'] = basis
    hit['source_history'] = row['history'] - int(basis == 'visible_before')
    if len(observations) == 1:
        result = observations[0]
        hit.update(result_seq=result['seq'], hit=result.get('hit'), chance=index(result.get('chance')))
    return True


def reconcile_native_damage(records, frames, conflicted_frames, legacy_frames, results, losses):
    """Route each native hit once, and use only measured transitions for snapshot reconciliation."""
    periodic = []
    environment = []
    observed = []
    unknown = []
    unmatched = []
    gaps = {(index(row.get('target')), index(row.get('history'))) for row in records
            if row['event'] == 'damage_history_gap'}
    after_gap = history_after_gap(records)
    start_history = next((index(row.get('history')) for row in records if row['event'] == 'start'), None)
    conflicts = False
    incomplete = False
    for (target, history), entries in frames.items():
        native = list(entries.values())
        legacy = legacy_frames.pop((target, history, None), [])
        transition, conflicting_health = (None, False) if history in after_gap else native_frame_transition(
            legacy, native, target, history, losses.get((target, history)))
        conflicts |= conflicting_health
        complete = (not conflicting_health and (target, history) not in conflicted_frames
                    and (target, history) not in gaps and (None, history) not in gaps)
        if transition:
            results[target].append(transition)
            recorded_hp = sum(row['native_hp_damage'] for row in native)
            recorded_shield = sum(row['native_shield_absorbed'] for row in native)
            if transition['hp_loss'] > recorded_hp or transition['shield_loss'] > recorded_shield:
                unmatched.append({'history': history, 'unit': target, 'frame_hp_loss': transition['hp_loss'],
                                  'frame_shield_loss': transition['shield_loss'],
                                  'recorded_hp_damage': recorded_hp, 'recorded_shield_damage': recorded_shield})
                complete = False
        hits = [row for row in native if row['native_hp_damage'] or row['native_shield_absorbed']]
        observations = attack_result_evidence(legacy, f'{history}:{target}')
        incomplete |= bool(hits and (not transition or transition['hp_before'] is None))
        single_result = complete and len(native) == 1
        for row in hits:
            hit = native_loss(row, transition if single_result else None, start_history, after_gap, single_result)
            if 'environment_link' in hit:
                environment.append(hit)
            elif hit['tick_status'] is not None:
                periodic.append(hit)
            elif attach_attack_evidence(hit, row, observations, history in after_gap):
                observed.append(hit)
            elif hit['reasons']:
                unknown.append(hit)
            elif (target, history) in losses and row.get('damage_context') == 'ability':
                hit.update(source=None, ability=None, reasons=['unverified_source_evidence'])
                unknown.append(hit)
    return periodic, environment, observed, unknown, unmatched, conflicts, incomplete


def periodic_gaps(records, conflicts):
    """Index missing history by target, including late gap notices and overlapping ranges."""
    gaps = defaultdict(list)
    for target, history in conflicts:
        gaps[target].append((history, history))
    for row in records:
        if row['event'] == 'damage_history_gap':
            target = index(row.get('target')) or None
            first = index(row.get('history'))
            last = index(row.get('last', first))
            if row.get('reason') == 'damage_record_limit':
                last = float('inf')
        elif row['event'] == 'patrol_history_gap':
            target = None
            first, last = index(row.get('first')), index(row.get('last'))
        else:
            continue
        if first is None or last is None or first > last:
            first, last = 0, float('inf')
        gaps[target].append((first, last))
    for intervals in gaps.values():
        intervals.sort()
        # Each prefix stores its furthest missing frame, even for nested gaps.
        for i in range(1, len(intervals)):
            first, last = intervals[i]
            intervals[i] = first, max(last, intervals[i - 1][1])
    return gaps


def continuous_history(gaps, target, earlier, later):
    """Require increasing frame indices and no missing frame at or between the two ticks."""
    if earlier >= later:
        return False
    for scope in (None, target):
        ranges = gaps.get(scope, ())
        end = bisect_right(ranges, (later, float('inf')))
        if end and ranges[end - 1][1] >= earlier:
            return False
    return True


def public_tick_source(row):
    """Return only the public actor and activation of this tick, never hidden template fields."""
    scope, source, ability = row.get('source_scope'), index(row.get('source')), row.get('ability')
    expected = {'visible_enemy': 'visible_at_result', 'friendly': 'friendly'}.get(scope)
    if (not expected or row.get('source_evidence', expected) != expected or not source
            or not isinstance(ability, str) or ability.strip().casefold() in UNKNOWN_ABILITIES):
        return None
    return scope, source, ability.strip().casefold()


def periodic_results(records, native, through):
    """Yield canonical ticks in recording order, including results with no HP or shield loss."""
    for row in records:
        if row['event'] != NATIVE_DAMAGE_EVENT or not 1 <= row['seq'] <= through:
            continue
        frame = native.get((row.get('target'), row.get('history')))
        if frame and frame.get(row.get('damage_key')) is row and has_periodic_proof(row):
            yield row


def attach_periodic_origins(periodic, records, native, conflicts, through, disputed_gaps=()):
    """Annotate masked ticks with an earlier public observation, preserving direct attribution.

    Only the uninterrupted prefix of a physical recording is eligible. A contradictory
    identity or a reversed history invalidates this effect instance as a source of proof.
    """
    if through <= 0 or not any('masked_source' in hit['reasons'] for hit in periodic):
        return
    # The recorder initializes LastNativeDamageHistory at start and reads strictly later frames.
    start = next((index(row.get('history')) for row in records if row['event'] == 'start'), None)
    gaps = periodic_gaps(chain(records, disputed_gaps), conflicts)
    # Only existing losses can receive an annotation. Any confirmed tick can supply or refute it.
    masked = {hit['seq']: hit for hit in periodic if 'masked_source' in hit['reasons']}
    previous = {}
    rejected = set()
    for row in periodic_results(records, native, through):
        effect = row['tick_effect_id']
        if effect in rejected:
            continue
        identity = row['target'], row['tick_status'].strip().casefold()
        history = row['history']
        prior_identity, last_history, proof = previous.get(effect, (identity, history, None))
        if (start is not None and history <= start) or identity != prior_identity or history < last_history:
            rejected.add(effect)
            continue
        if row.get('source_scope') == 'unseen_other':
            hit = masked.get(row['seq'])
            if (hit and proof and proof['seq'] < hit['seq'] and row.get('source_evidence', 'masked') == 'masked'
                    and continuous_history(gaps, hit['unit'], proof['history'], history)):
                hit['possible_origin'] = {
                    'basis': 'earlier_public_tick', 'seq': proof['seq'], 'history': proof['history'],
                    'damage_key': proof['damage_key'], 'source_scope': proof['source_scope'],
                    'source': proof['source'], 'ability': proof['ability'],
                }
        else:
            source = public_tick_source(row)
            if not source or (proof and public_tick_source(proof) != source):
                rejected.add(effect)
                continue
            proof = row
        previous[effect] = identity, history, proof


def pinions_centers(row):
    """Return a complete slot-to-position map, allowing visibility to change between observations."""
    size = index(row.get('declared_centers'))
    if (not size or size > 8 or index(row.get('observed_centers')) != size
            or row.get('mechanism') != 'blazing_pinions_world_fx' or type(row.get('source_visible')) is not bool):
        return None
    slots = str(row.get('center_slots')).split(',', size)
    tiles = str(row.get('center_tiles')).split(';', size)
    positions = str(row.get('center_world_xyz')).split(';', size)
    visibility = str(row.get('center_visible')).lower().split(',', size)
    if (set(slots) != {str(i) for i in range(1, size + 1)}
            or any(len(values) != size for values in (slots, tiles, positions, visibility))
            or any(value not in ('true', 'false') for value in visibility)):
        return None
    centers = {}
    for slot, tile, position in zip(slots, tiles, positions):
        if (not re.fullmatch(r'-?[0-9]{1,10}(?:,-?[0-9]{1,10}){2}', tile)
                or not re.fullmatch(r'-?[0-9]{1,10}(?:\.[0-9]{1,8})?(?:,-?[0-9]{1,10}(?:\.[0-9]{1,8})?){2}', position)):
            return None
        centers[slot] = tile, position
    return centers


def pinions_timeline(fields, start, through):
    """Validate one observed cast through a single resolution. Unknown can bridge matching states."""
    if len(fields) < 2:
        return None
    first, last = fields[0], fields[-1]
    cast, result = index(first.get('cast_history')), index(last.get('result_history'))
    centers, source = pinions_centers(first), index(first.get('source'))
    if (not centers or not source or not cast or not result or start is None or start >= cast
            or first.get('phase') != 'pending' or first.get('source_visible') is not True
            or last.get('phase') != 'resolved' or last['seq'] > through):
        return None
    previous = cast
    for field in fields:
        history = index(field.get('history'))
        if (history is None or history < previous or index(field.get('source')) != source
                or index(field.get('cast_history')) != cast or pinions_centers(field) != centers):
            return None
        if field is not last and (field.get('phase') not in ('pending', 'unknown')
                                  or index(field.get('result_history')) != 0 or history >= result):
            return None
        previous = history
    if previous < result:
        return None
    return dict(cast_history=cast, result_history=result, reported_history=previous,
                pending_seq=first['seq'], field_seq=last['seq'])


def pinions_actions(cast, result, first, proof):
    """Require the observed first stage and one non-interrupted masked result in the exact frames."""
    for action, clock in ((cast, 'cast_history'), (result, 'result_history')):
        if (action['event'] != 'result' or index(action.get('history')) != proof[clock]
                or action.get('interruption') not in ('eInterruptionStatus_None', 'eInterruptionStatus_Resume')
                or action.get('hit') != 'eHit_Success' or index(action.get('target')) != 0
                or index(action.get('turn')) is None):
            return False
    return (cast['turn'] <= result['turn'] and cast['seq'] < proof['pending_seq'] < result['seq'] < proof['field_seq']
            and str(cast.get('ability')).casefold() == 'blazingpinionsstage1' and cast.get('source_scope') == 'visible_enemy'
            and index(cast.get('source')) == first['source']
            and result.get('source_scope') == 'unseen_other' and index(result.get('source')) == 0
            and result.get('ability') == 'unseen_attack')


def pinions_resolutions(records, through):
    """Index unambiguous fields once per session. Export clocks and evidence keys only."""
    casts, actions = defaultdict(list), defaultdict(list)
    claims = defaultdict(int)
    start = index(records[0].get('history')) if records and records[0]['event'] == 'start' else None
    boundaries = []
    for row in records:
        if row['event'] in ('result', 'interrupted'):
            actions[index(row.get('history'))].append(row)
        elif row['event'] == 'pinions_field':
            if cast := index(row.get('cast_history')):
                casts[cast].append(row)
            else:
                # The recorder also emits epoch and frame_changed notices without a cast.
                boundaries.append(row['seq'])
            if result := index(row.get('result_history')):
                claims[result] += 1
    resolutions = {}
    for cast, fields in casts.items():
        proof = pinions_timeline(fields, start, through)
        if not proof:
            continue
        result = proof['result_history']
        if claims[result] != 1 or len(actions[cast]) != 1 or len(actions[result]) != 1:
            continue
        opening, outcome = actions[cast][0], actions[result][0]
        if (bisect_right(boundaries, opening['seq']) != bisect_right(boundaries, proof['field_seq'])
                or fields[-2]['seq'] >= outcome['seq'] or not pinions_actions(opening, outcome, fields[0], proof)):
            continue
        resolutions[result] = proof | dict(cast_seq=opening['seq'], result_seq=outcome['seq'], result_turn=outcome['turn'])
    return resolutions


def pinions_target_conflicts(records, proofs):
    """A missing multi-target list is allowed. Contradictory entries veto only the affected unit."""
    blocked = set()
    for row in records:
        if row['event'] != 'result_target':
            continue
        history, target = index(row.get('history')), index(row.get('target'))
        proof = proofs.get(history)
        if proof and (index(row.get('source')) != 0 or row.get('source_scope') != 'unseen_other'
                      or row.get('ability') != 'unseen_attack' or index(row.get('turn')) != proof['result_turn']
                      or str(row.get('hit')).casefold() not in LANDED_HITS
                      or not proof['result_seq'] < row['seq'] < proof['field_seq']):
            blocked.add((target, history))
    return blocked


def matches_pinions_loss(hit, damage, loss, proof):
    """Require the target's own masked ability damage and matching committed HP and shield changes."""
    if (not damage or not loss or hit.get('reasons') != ['masked_source']
            or damage.get('damage_context') != 'ability' or damage.get('source_evidence') != 'masked'
            or index(damage.get('source')) != 0 or damage.get('health_delta_scope') != 'frame'
            or index(damage.get('turn')) != proof['result_turn'] or index(loss.get('turn')) != proof['result_turn']
            or any(key in damage for key in ('ability', 'ability_id', 'item_id', 'effect_template',
                                              'direct_result', 'environment_link', 'tick_effect_id'))
            or not proof['pending_seq'] < hit['seq'] < proof['field_seq']
            or not proof['pending_seq'] < loss['seq'] < proof['field_seq']):
        return False
    for stat in ('hp', 'shield'):
        pair = health_pair(loss.get(stat + '_before'), loss.get(stat))
        if pair is None or pair != health_pair(damage.get('target_' + stat + '_before'),
                                               damage.get('target_' + stat + '_after')):
            return False
    return (hit['native_hp_damage'] > 0 and hit['hp_loss'] == hit['native_hp_damage']
            and hit['shield_loss'] == hit['native_shield_absorbed'])


def attach_pinions_resolutions(hits, records, native, losses, conflicts, through):
    """Annotate already reconciled losses independently. Never infer a source, impact or extra damage."""
    proofs = pinions_resolutions(records, through)
    if not proofs:
        return
    gaps = periodic_gaps(records, conflicts)
    blocked = pinions_target_conflicts(records, proofs)
    for hit in hits:
        proof = proofs.get(hit['history'])
        frame = hit['unit'], hit['history']
        if (not proof or frame in blocked
                or not continuous_history(gaps, hit['unit'], proof['cast_history'], proof['result_history'])):
            continue
        entries = native.get(frame, {})
        if len(entries) == 1 and matches_pinions_loss(hit, entries.get(hit['damage_key']), losses.get(frame), proof):
            hit['pinions_resolution'] = proof.copy()


def explicit_explosion(row):
    """Recognize the public Explosion token in a complete recorder list of up to 16 types."""
    names = row.get('damage_types')
    if (row.get('damage_context') != 'area_damage' or not isinstance(names, str)
            or row.get('damage_types_redacted') is not False or row.get('damage_types_truncated') is not False):
        return False
    tokens = names.casefold().split(',')
    return (len(tokens) <= 16 and 'explosion' in tokens
            and all(re.fullmatch(r'[a-z_][a-z0-9_]*', name) for name in tokens))


def damage_details(rows, hit):
    """Keep a shared context and independently verify the type and the living target's state."""
    context = rows[0].get('damage_context')
    if context not in ('area_damage', 'falling') or any(
            row.get('damage_context') != context or row.get('target_scope') != 'friendly'
            or index(row.get('history')) != hit['history'] or index(row.get('target')) != hit['unit']
            for row in rows):
        return {}
    details = {'damage_context': context}
    if all(explicit_explosion(row) and row['damage_types'] == rows[0]['damage_types'] for row in rows):
        details['damage_type'] = 'Explosion'
    state = rows[0].get('target_incapacitated_after')
    if (type(state) is bool and hit['hp_after'] is not None and hit['hp_after'] > 0
            and all(row.get('health_delta_scope') == 'frame' and row.get('target_alive_after') is True
                    and row.get('target_incapacitated_after') is state
                    and row.get('target_hp_after') == hit['hp_after'] for row in rows)):
        details['incapacitated_after'] = state
    return details


def self_knockout(row):
    """Describe a completed friendly KnockoutSelf with unchanged health and a living, incapacitated target."""
    target = index(row.get('target'))
    history = index(row.get('history'))
    if (row['event'] != 'result' or not target or not history or not index(row.get('ability_id'))
            or index(row.get('source')) != target or row.get('damage_group') != f'{history}:{target}'
            or row.get('source_scope') != 'friendly' or row.get('target_scope') != 'friendly'
            or str(row.get('ability')).casefold() != 'knockoutself' or row.get('hit') != 'eHit_Success'
            or row.get('interruption') not in ('eInterruptionStatus_None', 'eInterruptionStatus_Resume')
            or row.get('target_alive_after') is not True or row.get('target_incapacitated_after') is not True
            or row.get('target_bleeding_out_after') is not False):
        return None
    hp = health_pair(row.get('target_hp_before'), row.get('target_hp_after'))
    shield = health_pair(row.get('target_shield_before'), row.get('target_shield_after'))
    if not hp or hp[0] <= 0 or hp[0] != hp[1] or not shield or shield[0] < 0 or shield[0] != shield[1]:
        return None
    return dict(unit=target, history=history, turn=index(row.get('turn')), ability_id=row['ability_id'],
                ability='KnockoutSelf', hp_before=hp[0], hp_after=hp[1], shield_before=shield[0],
                shield_after=shield[1], alive_after=True, incapacitated_after=True, bleeding_out_after=False)


def frame_copies(records, keyed, histories, disputed_histories):
    """Group copies of requested hits and actions, keeping conflicting damage in status frames as a veto."""
    start = next((index(row.get('history')) for row in records if row['event'] == 'start'), None)
    copies = defaultdict(list)
    actions = defaultdict(list)
    occupied = set()
    for row in records:
        event = row['event']
        if event not in RESULT_EVENTS and event not in (NATIVE_DAMAGE_EVENT, BLEEDOUT_EVENT, 'unit_loss'):
            continue
        history = index(row.get('history'))
        if not history or history in disputed_histories or (start is not None and history <= start):
            continue
        if event == NATIVE_DAMAGE_EVENT and row.get('damage_key') in keyed:
            copies[row['damage_key']].append(row)
        if history not in histories:
            continue
        if event in RESULT_EVENTS:
            actions[history].append(row)
        else:
            occupied.add((index(row.get('id' if event == 'unit_loss' else 'target')), history))
    return copies, actions, occupied


MEDICAL_ABILITIES = {name.casefold(): name for name in (
    'MedikitHeal', 'NanoMedikitHeal', 'GremlinHeal', 'MedikitStabilize', 'GremlinStabilize', 'RevivalProtocol')}
STATUS_ABILITIES = {'knockoutself', *MEDICAL_ABILITIES}


def medical_result(row):
    """Read an explicit friendly medical action and its adjacent target state, without inferring an AP grant."""
    ability = MEDICAL_ABILITIES.get(str(row.get('ability')).casefold())
    target, history, source = (index(row.get(key)) for key in ('target', 'history', 'source'))
    if (not ability or row['event'] not in RESULT_EVENTS or not target or not source or not history
            or not index(row.get('ability_id')) or row.get('damage_group') != f'{history}:{target}'
            or row.get('source_scope') != 'friendly' or row.get('target_scope') != 'friendly'
            or row.get('hit') != 'eHit_Success' or row.get('incomplete_targets', False) is not False
            or row.get('interruption') not in ('eInterruptionStatus_None', 'eInterruptionStatus_Resume')
            or row.get('target_alive_after') is not True or row.get('target_bleeding_out_after') is not False):
        return None
    hp = health_pair(row.get('target_hp_before'), row.get('target_hp_after'))
    shield = health_pair(row.get('target_shield_before'), row.get('target_shield_after'))
    down = row.get('target_incapacitated_after')
    if not hp or not 0 < hp[0] <= hp[1] or not shield or min(shield) < 0 or type(down) is not bool:
        return None
    if not ability.endswith('Heal') and (hp[0] != hp[1] or down != ability.endswith('Stabilize')):
        return None
    return dict(unit=target, history=history, turn=index(row.get('turn')), source=source,
                ability=ability, ability_id=row['ability_id'], hp_before=hp[0], hp_after=hp[1], hp_gain=hp[1]-hp[0],
                shield_before=shield[0], shield_after=shield[1], alive_after=True,
                incapacitated_after=down, bleeding_out_after=False)


def medical_lines(medical):
    """Show observed gains separately from stabilization, post-action state and missing evidence."""
    yield (f"  Recorded medical results (HP gained={medical['hp_gained']}, "
           f"positive gains={medical['positive_gains']}, results={len(medical['results'])}).")
    for row in medical['results']:
        yield (f"    {row['ability']} (history={row['history']}, seq={row['seq']}, source={row['source']}, "
               f"ability ID={row['ability_id']}, target={row['unit']}, HP {row['hp_before']}->{row['hp_after']}, "
               f"shield {row['shield_before']}->{row['shield_after']}, incapacitated after={row['incapacitated_after']}, "
               "alive, not bleeding out).")


def frame_observations(records, hits, conflicts, disputed_gaps, disputed_histories):
    """Annotate existing keyed hits and return independent status receipts, never additional damage.

    Each proof is local to one committed frame. Missing earlier sequences
    cannot supply an actor or a cause. A gap across the adjacent observations
    or a conflicting copy of this history prevents the extra annotation.
    """
    keyed = {hit['damage_key']: hit for hit in hits}
    histories = {history for row in records if row['event'] == 'result'
                 and str(row.get('ability')).casefold() in STATUS_ABILITIES and (history := index(row.get('history')))}
    if not keyed and not histories:
        return []
    gaps = periodic_gaps(chain(records, disputed_gaps), conflicts)
    copies, actions, occupied = frame_copies(records, keyed, histories, disputed_histories)
    for key, rows in copies.items():
        hit = keyed[key]
        history = hit['history']
        if continuous_history(gaps, hit['unit'], history - 1, history):
            hit.update(damage_details(rows, hit))

    return independent_statuses(actions, occupied, gaps)


def independent_statuses(actions, occupied, gaps):
    """Keep one primary receipt per history with agreeing copies and no competing damage for its target."""
    outcomes = []
    for history, rows in actions.items():
        first = next((row for row in rows if row['event'] == 'result'), None)
        if first is None:
            continue
        read = self_knockout if str(first.get('ability')).casefold() == 'knockoutself' else medical_result
        state = read(first)
        if (state and (state['unit'], history) not in occupied
                and continuous_history(gaps, state['unit'], history - 1, history)
                and all(read(row) == state for row in rows if row is not first)):
            outcomes.append(dict(state, seq=first['seq']))
    return sorted(outcomes, key=lambda row: row['seq'])


def summarize_damage(records, sequence_gaps, truncated, invalid_sequences, periodic_through=0, disputed_gaps=(),
                     rejected_radial=None, pinions_through=0, disputed_histories=()):
    """Separate resolved, unattributed friendly loss from an unexplained sample interval."""
    results = defaultdict(list)
    losses = committed_losses(records, invalid_sequences)
    if invalid_sequences:
        records = [row for row in records if row['seq'] not in invalid_sequences]
    friendly_ids = {row['id'] for row in records if row['event'] == 'unit'
                    and row.get('scope') == 'friendly' and index(row.get('id'))}
    friendly_ids.update(unit for unit, _ in losses)
    legacy = resolved_targets(records, friendly_ids)
    native, conflicted_native, invalid = native_damage_frames(records, rejected_radial)
    periodic, environment, observed, unattributed, unmatched, conflicts, incomplete = reconcile_native_damage(
        records, native, conflicted_native, legacy, results, losses)
    if invalid_sequences:
        # A conflicting APX copy can hide an intervening change of source.
        for seq in invalid_sequences:
            if seq is not None:
                periodic_through = min(periodic_through, seq - 1)
    attach_periodic_origins(periodic, records, native, conflicted_native, periodic_through, disputed_gaps)
    if not invalid_sequences and pinions_through > 0 and unattributed:
        attach_pinions_resolutions(unattributed, records, native, losses, conflicted_native, pinions_through)
    statuses = frame_observations(records, chain(environment, unattributed), conflicted_native,
                                  disputed_gaps, disputed_histories)
    knockouts = [row for row in statuses if row['ability'] == 'KnockoutSelf']
    medical = [row for row in statuses if row['ability'] != 'KnockoutSelf']
    bleedout, bleedout_conflicts = bleedout_deaths(records, native, legacy, results)
    conflicts |= bleedout_conflicts
    for (target, history, _), group in legacy.items():
        row = target_result(group, target, history)
        if row is None:
            conflicts = True
            continue
        if history is None or (row['hp_before'] is None and row['shield_before'] is None):
            incomplete = True
        if (target, history) in losses and row['hp_loss'] and not row['reasons']:
            row['reasons'].append('missing_native_damage_source')
        results[target].append(row)
        if (row['hp_loss'] or row['shield_loss']) and row['reasons']:
            unattributed.append(row)
    samples = list(health_samples(records, losses)) if losses else records
    return {
        **({'observed_attack_damage': sorted(observed, key=lambda row: row['seq'])} if observed else {}),
        **({'self_knockouts': knockouts} if knockouts else {}),
        **({'medical_actions': dict(results=medical, hp_gained=sum(row['hp_gain'] for row in medical),
                                   positive_gains=sum(row['hp_gain'] > 0 for row in medical))} if medical else {}),
        'resolved_target_losses': sorted(unattributed, key=lambda row: row['seq']),
        'periodic_damage': sorted(periodic, key=lambda row: row['seq']),
        'environmental_damage': sorted(environment, key=lambda row: row['seq']),
        'bleedout_deaths': sorted(bleedout, key=lambda row: row['seq']),
        'unexplained_hp_drops': snapshot_losses(friendly_snapshots(samples, friendly_ids), results, native.items()),
        'coverage': damage_coverage(records, sequence_gaps, truncated, invalid_sequences, conflicts, incomplete,
                                    invalid, unmatched),
    }


def enemy_sample(row):
    """Return a live, identified visible enemy with a measured HP maximum and shield, or None."""
    hp = health_pair(row.get('hp'), row.get('max_hp'))
    shield = row.get('shield')
    if (row.get('scope') != 'visible_enemy' or row.get('alive') is not True or row.get('removed') is not False
            or row.get('mind_controlled', False) is not False or not index(row.get('id'))
            or not hp or not 0 < hp[0] <= hp[1] or not health_pair(shield, 0) or shield < 0
            or not isinstance(row.get('template'), str) or not row['template']):
        return None
    return row


def enemy_increases(records, *, decreases=False):
    """Compare successive samples, including possible gaps in visibility, without assigning a source or time."""
    previous = {}
    for row in records:
        if row['event'] in ('patrol_history_gap', 'damage_history_gap', 'limit'):
            previous.clear()
        if row['event'] != 'unit':
            continue
        unit = index(row.get('id'))
        before = previous.pop(unit, None)
        if not enemy_sample(row):
            continue
        previous[unit] = row
        if (before and row['template'] == before['template'] and row['max_hp'] == before['max_hp']
                and (row['hp'] < before['hp'] if decreases else row['hp'] > before['hp'])):
            yield dict(unit=unit, template=row['template'], earlier_seq=before['seq'], final_seq=row['seq'],
                       hp_before=before['hp'], hp_after=row['hp'], max_hp=row['max_hp'],
                       shield_before=before['shield'], shield_after=row['shield'], net_gain=row['hp']-before['hp'])


def regeneration_tick(row):
    """Validate the native tick's identity and measured gain. No actor is inferred from the enemy template."""
    target, source, effect, history, nominal = (index(row.get(key)) for key in
                                              ('target', 'source', 'tick_effect_id', 'history', 'nominal_hp'))
    hp = health_pair(row.get('target_hp_before'), row.get('target_hp_after'))
    shield = health_pair(row.get('target_shield_before'), row.get('target_shield_after'))
    maximum = row.get('max_hp')
    if (not all((target, source, effect, history, nominal)) or row.get('target_scope') != 'enemy'
            or row.get('tick_class') != 'X2Effect_Regeneration' or row.get('target_alive_after') is not True
            or not hp or not health_pair(maximum, 0) or not 0 < hp[0] < hp[1] <= maximum
            or hp[1]-hp[0] > nominal or not shield or min(shield) < 0):
        return None
    return dict(unit=target, source=source, tick_effect_id=effect, tick_class=row['tick_class'],
                history=history, turn=index(row.get('turn')), nominal_hp=nominal, max_hp=maximum,
                hp_before=hp[0], hp_after=hp[1], net_gain=hp[1]-hp[0], shield_before=shield[0], shield_after=shield[1])


def regeneration_ticks(records, start):
    """Admit one consistent observation per committed tick in a full-intelligence recording."""
    initial = index(start.get('history'))
    if (initial is None or start.get('full_intel_enabled') is not True
            or start.get('revision') not in ('mission-report-v165', 'mission-report-v166', 'mission-report-v167', 'mission-report-v168', 'mission-report-v169', 'mission-report-v170', 'mission-report-v171', 'mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208')):
        return
    gaps = periodic_gaps(records, ())
    ticks = defaultdict(list)
    for row in records:
        if row['event'] == 'enemy_regeneration' and (history := index(row.get('history'))):
            ticks[history].append(row)
    for history, rows in ticks.items():
        tick = regeneration_tick(rows[0])
        if (tick and history > initial and continuous_history(gaps, tick['unit'], history - 1, history)
                and all(regeneration_tick(row) == tick for row in rows[1:])):
            yield dict(tick, seq=rows[0]['seq'])


def side_changes(records):
    """Report changed observation scopes for the same live template without dating the exchange."""
    previous = {}
    for row in records:
        if row['event'] in ('patrol_history_gap', 'damage_history_gap', 'limit'):
            previous.clear()
        if row['event'] != 'unit' or not (unit := index(row.get('id'))):
            continue
        earlier = previous.pop(unit, None)
        if (row.get('scope') not in ('friendly', 'visible_enemy') or row.get('alive') is not True
                or row.get('removed') is not False or not isinstance(row.get('template'), str) or not row['template']):
            continue
        previous[unit] = row
        if earlier and row['template'] == earlier['template'] and row['scope'] != earlier['scope']:
            yield dict(unit=unit, template=row['template'], earlier_seq=earlier['seq'], final_seq=row['seq'],
                       earlier_scope=earlier['scope'], final_scope=row['scope'])


def ownership_change(row, player):
    """Validate an explicit owner exchange involving this local player, independently of any ability."""
    old, new, unit, history = (index(row.get(key)) for key in ('owner_before', 'owner_after', 'unit', 'history'))
    before, after = row.get('mind_controlled_before'), row.get('mind_controlled_after')
    if (not all((old, new, unit, history, index(player))) or old == new or player not in (old, new)
            or type(before) is not bool or type(after) is not bool):
        return None
    return dict(unit=unit, history=history, turn=index(row.get('turn')), owner_before=old, owner_after=new,
                local_after=new == player, mind_controlled_before=before, mind_controlled_after=after)


def ownership_changes(records, start):
    """Keep distinct owner exchanges in the recorded history, vetoing conflicting copies and adjacent gaps."""
    initial = index(start.get('history'))
    if (initial is None or start.get('full_intel_enabled') is not True
            or start.get('revision') not in ('mission-report-v166', 'mission-report-v167', 'mission-report-v168', 'mission-report-v169', 'mission-report-v170', 'mission-report-v171', 'mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208')):
        return
    gaps = periodic_gaps(records, ())
    groups = defaultdict(list)
    for row in records:
        if row['event'] == 'unit_control':
            groups[row.get('unit'), row.get('history')].append(row)
    for rows in groups.values():
        change = ownership_change(rows[0], start.get('player'))
        if (change and change['history'] > initial
                and continuous_history(gaps, change['unit'], change['history'] - 1, change['history'])
                and all(ownership_change(row, start['player']) == change for row in rows[1:])):
            yield dict(change, seq=rows[0]['seq'])


def attach_control(records, damage):
    """Label existing enemy attacks by units also seen as friendly. Never infer control from Mindspin."""
    if not records:
        return
    if changes := list(side_changes(records)):
        damage['observed_side_changes'] = changes
        switched = {change['unit'] for change in changes}
        for hit in damage.get('observed_attack_damage', ()):
            if (hit['seq'] <= records[-1]['seq'] and hit['source'] in switched
                    and hit['source_evidence'] == 'visible_at_result' and hit['source_history'] == hit['history']):
                hit['enemy_also_seen_friendly'] = True
    if owners := list(ownership_changes(records, records[0])):
        damage['ownership_changes'] = owners


def control_lines(damage):
    """Present observed side intervals separately from owner IDs in adjacent committed states."""
    for row in damage.get('observed_side_changes', ()):
        yield (f"    Observed side change (unit={row['unit']}, {row['earlier_scope']} at seq={row['earlier_seq']} "
               f"-> {row['final_scope']} at seq={row['final_seq']}, exact history and cause unknown).")
    for row in damage.get('ownership_changes', ()):
        yield (f"    Owner change (unit={row['unit']}, history={row['history']}, seq={row['seq']}, "
               f"owner {row['owner_before']}->{row['owner_after']}, local after={row['local_after']}, "
               f"mind controlled {row['mind_controlled_before']}->{row['mind_controlled_after']}).")


def connect_regeneration(records, intervals, ticks):
    """Match one exact transition in one observation cycle, including ticks drained after polling."""
    cycles = {}
    epoch = 0
    for row in records:
        if row['event'] in ('patrol_history_gap', 'damage_history_gap', 'limit'):
            epoch += 1
        cycles[row['seq']] = (epoch, index(row.get('decision')))
    events, samples = defaultdict(list), defaultdict(list)
    for group, rows, key in ((events, ticks, 'seq'), (samples, intervals, 'final_seq')):
        for row in rows:
            cycle = cycles[row[key]]
            if cycle[1] is not None:
                group[cycle, row['unit']].append(row)
    for key, group in samples.items():
        matches = events.get(key, [])
        if len(group) != 1 or len(matches) != 1:
            continue
        sample, tick = group[0], matches[0]
        if (sample['earlier_seq'] < tick['seq'] and all(sample[k] == tick[k] for k in
                ('hp_before', 'hp_after', 'shield_before', 'shield_after', 'max_hp'))):
            sample['matched_tick_seq'] = tick['seq']
            tick['sample_seq'] = sample['final_seq']


def sample_histories(records):
    """Prefer a unit's immediately adjacent stat frame over an older phase notification."""
    stamps = {}
    for row, stats in zip(records, records[1:]):
        if (row['event'] == 'unit' and stats['event'] == 'unit_stats'
                and row['seq'] + 1 == stats['seq'] and index(row.get('id')) == stats.get('unit')
                and row.get('decision') == stats.get('decision') and index(stats.get('history')) is not None):
            stamps[row['seq']] = stats['history']
    return stamps


def hp_transitions(records, ticks):
    """Index per-target HP frames by observation cycle. An impact and its result describe one delta."""
    cycles, events, states = {}, defaultdict(lambda: defaultdict(set)), {}
    stamps, epoch = sample_histories(records), 0
    measured = {tick['seq']: tick for tick in ticks}
    for row in records:
        event, seq = row['event'], row['seq']
        if event in ('patrol_history_gap', 'damage_history_gap', 'limit'):
            epoch += 1
        cycle = epoch, index(row.get('decision'))
        if event == 'unit':
            cycles[seq] = cycle
            states[seq] = index(row.get('history', stamps.get(seq)))
            continue
        target, frame = index(row.get('target')), index(row.get('history'))
        if not target or not frame or cycle[1] is None:
            continue
        if event in RESULT_EVENTS and row.get('interruption') != 'eInterruptionStatus_Interrupt':
            pair = health_pair(row.get('target_hp_before'), row.get('target_hp_after'))
        elif event == 'impact_delta' and row.get('local_owner') is False:
            pair = health_pair(row.get('hp_before'), row.get('hp_after'))
        elif seq in measured:
            pair = measured[seq]['hp_before'], measured[seq]['hp_after']
        else:
            continue
        if pair and min(pair) >= 0 and pair[0] != pair[1]:
            events[cycle, target][frame].add(pair)
    return cycles, states, events


def reconciled_hp(interval, frames, states):
    """Require a unique continuous chain in native time, rejecting forks, gaps and stale frames."""
    current, maximum = interval['hp_before'], interval['max_hp']
    start = states[interval['earlier_seq']]
    end = states[interval['final_seq']]
    used = []
    for frame, pairs in sorted(frames.items()):
        if (start is not None and frame <= start) or (end is not None and frame > end):
            continue
        if len(pairs) != 1:
            return []
        before, after = next(iter(pairs))
        if before != current or max(before, after) > maximum:
            return []
        current = after
        used.append(frame)
    return used if current == interval['hp_after'] else []


def unmatched_enemy_drops(records, ticks=None, resolved=None):
    """Report only uncovered losses. Native hits and observed net changes are never additive."""
    if ticks is None:
        ticks = regeneration_ticks(records, records[0]) if records else ()
    cycles, states, events = hp_transitions(records, ticks)
    for interval in enemy_increases(records, decreases=True):
        key = cycles[interval['final_seq']], interval['unit']
        chain = reconciled_hp(interval, events.get(key, {}), states)
        if chain:
            if len(chain) > 1 and resolved is not None:
                resolved.append(dict(interval, histories=chain))
            continue
        interval['net_loss'] = -interval.pop('net_gain')
        yield interval


def friendly_increases(records, medical):
    """Flag unexplained live HP gains, including the final snapshot. Do not assign a healer by proximity."""
    previous, treatments, stamps = {}, defaultdict(list), sample_histories(records)
    for treatment in medical:
        treatments[treatment['unit']].append(treatment)
    history, phase = None, None
    for row in records:
        if row['event'] in ('patrol_history_gap', 'damage_history_gap', 'limit'):
            previous.clear()
            history, phase = None, None
        if row['event'] == 'phase':
            history, phase = index(row.get('history')), row.get('phase')
        if row['event'] != 'unit' or not (unit := index(row.get('id'))):
            continue
        past = previous.pop(unit, None)
        hp = health_pair(row.get('hp'), row.get('max_hp'))
        if (row.get('scope') != 'friendly' or row.get('alive') is not True or row.get('removed') is not False
                or row.get('mind_controlled', False) is not False or not hp or not 0 < hp[0] <= hp[1]):
            continue
        end = index(row.get('history', stamps.get(row['seq'], history)))
        previous[unit] = row, end
        if not past:
            continue
        before, start = past
        if (before.get('template') != row.get('template') or before['max_hp'] != hp[1]
                or before['hp'] >= hp[0]):
            continue
        matches = [r for r in treatments[unit] if start is not None and end is not None
                   and start < r['history'] <= end and r['hp_before'] == before['hp'] and r['hp_after'] == hp[0]]
        if len(matches) != 1:
            yield dict(unit=unit, template=row.get('template'), earlier_seq=before['seq'], final_seq=row['seq'],
                       hp_before=before['hp'], hp_after=hp[0], net_gain=hp[0]-before['hp'],
                       start_history=start, end_history=end, phase=phase, source=None)


def unmatched_moves(records):
    """Claim each accepted movement at most once. Local ownership alone does not identify a mod order."""
    pending, actors, seen, panic = {}, {}, set(), set()
    for row in records:
        if row['event'] == 'move_actor':
            actors[row.get('history'), row.get('source'), row.get('ability_id')] = row
        if row['event'] == 'effect_observation' and row.get('effect_name') == 'Panicked':
            panic.add((row.get('decision'), row.get('unit')))
    for row in records:
        if row['event'] == 'chosen' and row.get('accepted') is True and row.get('kind') == 'move':
            pending[row.get('decision'), row.get('unit')] = index(row.get('history_before'))
        if (row['event'] != 'result' or row.get('ability') != 'StandardMove'
                or row.get('source_scope') != 'friendly' or not index(row.get('history'))
                or not index(row.get('source')) or row.get('interruption') == 'eInterruptionStatus_Interrupt'):
            continue
        key = row['history'], row['source'], row.get('ability_id')
        if key in seen:
            continue
        seen.add(key)
        before = pending.pop((row.get('decision'), row['source']), None)
        if before is not None and before < row['history']:
            continue
        actor = actors.get(key, {})
        yield dict(history=row['history'], unit=row['source'], decision=row.get('decision'),
                   ability_id=row.get('ability_id'), template=actor.get('template'), cosmetic=actor.get('cosmetic'),
                   panic_observed=(row.get('decision'), row['source']) in panic)


def settlement_health(row):
    """Apply the SDK's positive-HP rounding with the recorded post-BetaStrike minimum."""
    values = [row.get(k) for k in ('lowest_hp', 'highest_hp', 'base_hp', 'entry_missing_hp')]
    if not all(type(v) in (int, float) and isfinite(v) and 0 <= v <= 100000 and int(v) == v for v in values):
        return None
    low, high, base, missing = map(int, values)
    if not 0 < low <= high or base < 2 or missing >= base or (low == high and not missing):
        return None
    rounded = (2 * low * base + high) // (2 * high)
    return min(low, base - missing, max(1, min(base - 1, rounded)))


def accounting_evidence(row, terminal, hp, fallen):
    """Distinguish housekeeping observations from hits. Even an exact HP match is compatibility only."""
    if (row.get('context_class') != 'XComGameStateContext_ChangeContainer'
            or row.get('hits_lower_bound') != 0 or row.get('source_ref') != 0
            or row.get('damage_context') != 'other' or hp[0] == hp[1]):
        return {}
    if row.get('cosmetic') is True and hp[1] == 0:
        owner = index(row.get('cosmetic_owner'))
        return dict(accounting='cosmetic_removal', owner=owner or None,
                    observed_owner_death=fallen.get(owner) if owner else None)
    if (row.get('cosmetic') is False and row['history'] in terminal
            and all(row.get(axis) == -1 for axis in 'xyz') and min(hp) > 0):
        expected = settlement_health(row)
        return dict(accounting='mission_cleanup', expected_hp=expected,
                    matches_settlement=None if expected is None else expected == hp[1])
    return {}


def reaction_receipts(records, windows):
    """Reuse the accepted reserve window even when a teammate acted between arm and shot.

    Only match both receipts in the covered prefix. A manual phase or ownership
    change after arming invalidates the association, as does a replacement arm.
    """
    lookup, active = {}, {}
    candidates = {shot['seq']: order.get('arm_seq') for order in windows
                  if order.get('status') == 'fired' and not order.get('manual_phase')
                  for shot in order.get('shots', ())}
    for row in records:
        if row['event'] == 'phase' and row.get('phase') in ('manual', 'finish'):
            active.clear()
        if row['event'] == 'unit_control':
            active.pop(row.get('unit'), None)
        if row['event'] != 'result' or row.get('source_scope') != 'friendly':
            continue
        actor, seq = row.get('source'), row.get('seq')
        name = str(row.get('ability')).lower()
        if name in ('overwatch', 'pistoloverwatch', 'sniperrifleoverwatch', 'longwatch'):
            active[actor] = row
        arm = active.get(actor)
        if (seq in candidates and arm and index(candidates[seq]) and candidates[seq] == arm.get('seq')
                and arm.get('turn') == row.get('turn') and index(arm.get('history'))
                and arm['history'] < (index(row.get('history')) or 0)):
            lookup[seq] = arm['history']
    return lookup


def friendly_origins(records, windows=None, receipts_by_seq=(), panic_shots=()):
    """Separate offered orders and resulting reactions. Never assume a human issued an unmatched order."""
    receipts = reaction_receipts(records, windows or ())
    orders, panics, armed, seen = set(), set(), {}, set()
    for row in records:
        if row['event'] == 'chosen' and row.get('accepted') is True and row.get('kind') == 'action':
            orders.add((row.get('decision'), row.get('unit'), row.get('ability_id'), row.get('ability')))
        if row['event'] == 'effect_observation' and row.get('effect_name') == 'Panicked':
            panics.add((row.get('history'), row.get('unit')))
    for row in records:
        if row['event'] == 'phase' and row.get('phase') in ('manual', 'finish'):
            armed.clear()
        if row['event'] == 'unit_control':
            armed.pop(row.get('unit'), None)
        history, source = index(row.get('history')), index(row.get('source'))
        ability, ref = row.get('ability'), index(row.get('ability_id'))
        if (row['event'] != 'result' or row.get('source_scope') != 'friendly' or not history or not source
                or not ref or not isinstance(ability, str) or ability == 'StandardMove'
                or row.get('interruption') == 'eInterruptionStatus_Interrupt'
                or (history, source, ref) in seen):
            continue
        seen.add((history, source, ref))
        key = (row.get('decision'), source, ref, ability)
        accepted = key in orders
        orders.discard(key)
        if ability.lower() in ('overwatch', 'pistoloverwatch'):
            armed[source] = (history, accepted, row.get('decision'), ability.lower())
        if accepted or row.get('seq') in receipts_by_seq:
            continue
        origin, arm = 'no_matching_order', None
        if ability in ('OverwatchShot', 'PistolOverwatchShot'):
            origin = 'reaction'
            prior = armed.pop(source, None)
            if row.get('seq') in receipts:
                arm = receipts[row['seq']]
                origin = 'reaction_after_accepted_arm'
            elif (prior and (windows is None or not prior[1]) and prior[0] < history and prior[2] == row.get('decision')
                    and prior[3] + 'shot' == ability.lower()):
                arm = prior[0]
                origin = 'reaction_after_accepted_arm' if prior[1] else 'reaction_after_unmatched_arm'
        elif row.get('seq') in panic_shots:
            origin = 'after_observed_panic'
        elif (history, source) in panics:
            origin = 'panic_observed'
        elif ability == 'KnockoutSelf':
            origin = 'automatic_knockout'
        yield dict(unit=source, history=history, ability=ability, origin=origin, arm_history=arm)


def repeated_blast(events, history, terrain, broken, destroyed):
    """Report one repeated source as a clue only. Never assign a missing parent or actor to a loss."""
    if history in broken or any(e.get('parent_history') != -1 for e in events if e.get('radial') is True):
        return {}
    pairs = {(index(e.get('source_ref')), index(e.get('cause_ref'))) for e in events
             if e.get('radial') is True}
    if len(pairs) != 1:
        return {}
    source, cause = pairs.pop()
    if not source or not cause:
        return {}
    for previous in range(history - 1, max(0, history - 65), -1):
        if previous in broken or previous + 1 in broken:
            return {}
        batch = terrain.get(previous, ())
        if any(e.get('source_ref') == source for e in batch):
            candidates = radial_candidates(batch, previous, broken, destroyed).get('radial_candidates', ())
            if len(candidates) == 1 and (candidates[0]['object_id'], candidates[0]['cause']) == (source, cause):
                return dict(repeated_radial_hint=dict(previous=previous, object_id=source, cause=cause))
            return {}
        if source in destroyed.get(previous, ()):
            break
    return {}


def radial_object_hint(events, history, broken, destroyed):
    """Preserve an unambiguous destroyed object shared by unassigned radial events only as a hint."""
    radial = [e for e in events if e.get('radial') is True]
    if not radial or any(e.get('cause_ref') != 0 or e.get('damages_units') is not False for e in radial):
        return {}
    refs = {(index(e.get('parent_history')), index(e.get('source_ref'))) for e in radial}
    if len(refs) != 1:
        return {}
    parent, source = refs.pop()
    if not parent or not source or not parent < history <= parent + 8:
        return {}
    interval = range(parent, history+1)
    if any(h in broken for h in interval) or not any(source in destroyed.get(h, ()) for h in interval):
        return {}
    return dict(radial_object_hint=dict(parent=parent, object_id=source,
                                        events=sorted({e['terrain_event'] for e in radial})))


def radial_candidates(events, history, broken, destroyed):
    """Group possible radial causes by destroyed object. Never manufacture an event ID."""
    if history in broken:
        return {}
    groups = defaultdict(set)
    for event in events:
        parent = index(event.get('parent_history'))
        source, cause = index(event.get('source_ref')), index(event.get('cause_ref'))
        if (not parent or not source or not cause or not parent < history <= parent + 8
                or event.get('radial') is not True or any(h in broken for h in range(parent, history))):
            continue
        if any(source in destroyed.get(h, ()) for h in range(parent, history + 1)):
            groups[parent, source, cause].add(event['terrain_event'])
    if not groups:
        return radial_object_hint(events, history, broken, destroyed)
    return {'radial_candidates': [dict(parent=h, object_id=obj, cause=actor, events=sorted(ids))
                                  for (h, obj, actor), ids in sorted(groups.items())]}


def terrain_links(records):
    """Bind exact event or source references. Preserve parent candidates and never promote proximity."""
    terrain, broken, falls, destroyed = defaultdict(list), set(), {}, defaultdict(list)
    templates, terminal, fallen = defaultdict(set), set(), {}
    for row in records:
        if row['event'] == 'unit' and index(row.get('id')) and isinstance(row.get('template'), str):
            templates[row['id']].add(row['template'])
        history = index(row.get('history'))
        if not history:
            continue
        if row['event'] == 'phase' and row.get('phase') == 'finish':
            terminal.add(history)
        if row['event'] == 'terrain_gap':
            broken.add(history)
        elif row['event'] == 'terrain_event' and index(row.get('terrain_event')):
            terrain[history].append(row)
        elif row['event'] == 'fall_origin':
            falls[history, row.get('target')] = row
        elif row['event'] == 'terrain_destroyed' and index(row.get('object_id')):
            destroyed[history].append(row['object_id'])
    for row in records:
        if row['event'] != 'impact_delta' or not index(row.get('history')) or not index(row.get('target')):
            continue
        history, target = row['history'], row['target']
        hp = health_pair(row.get('hp_before'), row.get('hp_after'))
        if not hp or min(hp) < 0:
            continue
        accounting = accounting_evidence(row, terminal, hp, fallen)
        if hp[0] > 0 and hp[1] == 0 and row.get('cosmetic') is False:
            fallen[target] = history
        elif hp[1] > 0:
            fallen.pop(target, None)
        fall = falls.get((history, target), {})
        parent = index(fall.get('parent_history'))
        if not parent or parent >= history or history - parent > 8 or parent in broken:
            parent = None
        ref = index(row.get('source_ref')) if row.get('hits_lower_bound') == 1 else None
        matches = [event for event in terrain.get(history, ()) if ref
                   and event.get('damages_units') is True and event.get('target') in (0, target)
                   and ref in (event['terrain_event'], event.get('source_ref'))]
        proof = matches[0] if len(matches) == 1 and history not in broken else {}
        if row.get('damage_context') == 'area_damage' and not proof:
            accounting.update(radial_candidates(terrain.get(history, ()), history, broken, destroyed))
            if 'radial_candidates' not in accounting:
                accounting.update(repeated_blast(terrain.get(history, ()), history, terrain, broken, destroyed))
        names = templates[target]
        template = row.get('template') or (next(iter(names)) if len(names) == 1 else None)
        yield dict(history=history, target=target, context=row.get('damage_context'),
                   template=template, cosmetic=row.get('cosmetic'), context_class=row.get('context_class'),
                   finish_frame=history in terminal, removed=row.get('removed'),
                   off_map=all(row.get(axis) == -1 for axis in 'xyz'),
                   hp_before=hp[0], hp_after=hp[1], hp_loss=max(0, hp[0]-hp[1]), hp_gain=max(0, hp[1]-hp[0]),
                   source_ref=ref or None, event_id=proof.get('terrain_event'),
                   cause_ref=index(proof.get('cause_ref')) or None, fall_parent=parent,
                   parent_events=[e['terrain_event'] for e in terrain.get(parent, ())],
                   destroyed_candidates=destroyed.get(parent, []), **accounting)


def attach_enemy_health(records, damage, through, finish=None, windows=None, decisions=()):
    """Keep intervals and native events separate. Their values may overlap and must never be added together."""
    if through <= 0 or not records or records[0]['event'] != 'start':
        return
    prefix = [row for row in records if row['seq'] <= through]
    # Only HP observations can extend across a validated EndTacticalGame boundary.
    health = records if finish else prefix
    attach_control(prefix, damage)
    intervals = list(enemy_increases(prefix))
    ticks = list(regeneration_ticks(prefix, records[0]))
    connect_regeneration(prefix, intervals, ticks)
    chains = []
    drops = list(unmatched_enemy_drops(prefix, ticks, chains))
    matched = {d['result_seq'] for d in decisions if d.get('status') == 'matched_result'}
    panic_shots = {d['panic_shot_seq'] for d in decisions if d.get('result_basis') == 'before_panic'}
    medical = damage.get('medical_actions', {}).get('results', ())
    for key, values in (('enemy_hp_increases', intervals), ('enemy_regeneration_ticks', ticks),
                        ('unmatched_enemy_drops', drops), ('reconciled_enemy_changes', chains),
                        ('unmatched_friendly_gains', list(friendly_increases(health, medical))),
                        ('unmatched_friendly_moves', list(unmatched_moves(prefix))),
                        ('friendly_origins', list(friendly_origins(prefix, windows, matched, panic_shots))),
                        ('impact_links', list(terrain_links(health)))):
        if values:
            damage[key] = values
    if damage.get('impact_links'):
        explain_impacts(health, damage['impact_links'])
        damage['impact_totals'] = impact_totals(health, damage['impact_links'])
    reserved = reserved_transitions(records, damage)
    if reserved:
        damage['reserved_transitions'] = reserved
    if ticks:
        damage['measured_regeneration_hp'] = sum(tick['net_gain'] for tick in ticks)


def reserved_transitions(records, damage):
    """Report each post-limit friendly delta once, outside the ordinary impact totals."""
    limits = [row['seq'] for row in records if row['event'] == 'limit']
    if len(limits) != 1:
        return []
    covered = {(r['target'], r['history']) for r in damage.get('impact_links', ())}
    hits = defaultdict(list)
    for hit in damage.get('observed_attack_damage', ()):
        if hit['seq'] > limits[0]:
            hits[hit['unit'], hit['history']].append(hit)
    rows = []
    for key, loss in committed_losses(records).items():
        if key in covered or loss['seq'] <= limits[0] or loss['hp_before'] <= loss['hp']:
            continue
        actor, basis = None, 'no_matching_attack'
        candidates = hits.get(key, ())
        if len(candidates) == 1:
            hit = candidates[0]
            if (hit.get('hp_before'), hit.get('hp_after')) == (loss['hp_before'], loss['hp']):
                actor = index(hit.get('source')) or None
                basis = hit.get('source_evidence') or ('matched_attack' if actor else 'source_unknown')
            else:
                basis = 'conflicting_hp'
        elif candidates:
            basis = 'multiple_attacks'
        rows.append(dict(unit=key[0], history=key[1], hp_loss=loss['hp_before']-loss['hp'],
                         source=actor, evidence=basis))
    return rows


def early_reaction_victim(impact, result):
    """Recognize a hostile raised zombie killed by a confirmed player reaction before its first sample."""
    return (impact.get('template') in ('PsiZombie', 'PsiZombieCivilian')
            and impact.get('local_owner') is False and impact.get('cosmetic') is False
            and impact.get('hits_lower_bound') == 1 and impact.get('damage_context') == 'ability'
            and result.get('ability') == 'OverwatchShot' and result.get('source_scope') == 'friendly'
            and result.get('interruption') == 'eInterruptionStatus_None'
            and result.get('hit') in ('eHit_Success', 'eHit_Crit') and index(result.get('target_group'))
            and result.get('target_alive_after') is False and result.get('target_hp_after') == 0
            and index(impact.get('source_ref')) and result.get('source') == impact['source_ref']
            and result.get('target_hp_before') == impact.get('hp_before') and impact.get('hp_after') == 0)


def explain_impacts(records, links):
    """Annotate existing HP transitions only. Never add native amounts to the frame loss."""
    events = defaultdict(lambda: defaultdict(list))
    known = set()
    for row in records:
        if row['event'] == 'unit' and index(row.get('id')):
            known.add(row['id'])
        if (row['event'] in ('impact_delta', 'result', 'damage_result')
                and index(row.get('history')) and index(row.get('target'))):
            events[row['history'], row['target']][row['event']].append(row)
    for link in links:
        frame = events[link['history'], link['target']]
        if (len(frame['impact_delta']) != 1 or link.get('context') != 'ability'
                or not link.get('hp_loss') or link.get('cosmetic') is not False
                or link.get('off_map') or link.get('finish_frame') or link.get('accounting')):
            continue
        impact = frame['impact_delta'][0]
        if (link['target'] not in known and len(frame['result']) == 1
                and early_reaction_victim(impact, frame['result'][0])):
            link.update(inferred_scope='visible_enemy', scope_basis='lethal_hostile_reaction',
                        reaction_seq=frame['result'][0]['seq'])
        if len(frame['damage_result']) != 1:
            continue
        hit = frame['damage_result'][0]
        if (index(hit.get('source')) and hit['source'] == link.get('source_ref')
                and hit.get('effect_lookup') == 'TELT_AbilityMultiTargetEffects'
                and hit.get('direct_result') is True and hit.get('health_delta_scope') == 'frame'
                and hit.get('damage_context') == 'ability' and index(hit.get('ability_id'))
                and isinstance(hit.get('ability'), str) and hit['ability']
                and hit.get('target_hp_before') == link['hp_before'] and hit.get('target_hp_after') == link['hp_after']
                and hit.get('native_hp_damage') == link['hp_loss']):
            link.update(area_ability=hit['ability'], area_ability_id=hit['ability_id'], area_seq=hit['seq'])


def impact_totals(records, links):
    """Sum unique observed transitions by original side. Keep cleanup and conflicts separate."""
    sides, groups = {}, defaultdict(list)
    for row in records:
        if row['event'] == 'unit' and index(row.get('id')) and row.get('scope') in ('friendly', 'visible_enemy'):
            sides.setdefault(row['id'], row['scope'])
    for row in links:
        groups[row['history'], row['target']].append(row)
    totals = {}
    for (_, target), batch in groups.items():
        row = batch[0]
        if len(batch) != 1:
            totals['ambiguous_frames'] = totals.get('ambiguous_frames', 0) + 1
            continue
        if row['cosmetic'] is not False or row['off_map'] or row['finish_frame'] or row.get('accounting'):
            totals['excluded_frames'] = totals.get('excluded_frames', 0) + 1
            continue
        side = totals.setdefault(sides.get(target, row.get('inferred_scope', 'unknown')), dict(loss=0, gain=0))
        side['loss'] += row['hp_loss']
        side['gain'] += row['hp_gain']
        side['net_change'] = side['gain'] - side['loss']
    return totals


def enemy_health_lines(damage):
    """Render source-free interval differences and independently measured effect frames."""
    for row in damage.get('reserved_transitions', ()):
        yield (f"    After detail limit, separate from impact totals, already in committed losses "
               f"unit={row['unit']} history={row['history']} HP loss={row['hp_loss']} "
               f"source={row['source']} evidence={row['evidence']}")
    for row in damage.get('unmatched_friendly_gains', ()):
        yield (f"    Friendly HP gain (unit={row['unit']}, template={row['template']}, "
               f"seq={row['earlier_seq']}..{row['final_seq']}, phase={row['phase']}, "
               f"HP {row['hp_before']}->{row['hp_after']}, source unknown).")
    for row in damage.get('reconciled_enemy_changes', ()):
        yield (f"    Enemy HP interval reconciled (unit={row['unit']}, HP {row['hp_before']}->{row['hp_after']}, "
               f"histories={row['histories']}, already counted).")
    for row in damage.get('unmatched_friendly_moves', ()):
        yield (f"    Friendly movement without a matching order (history={row['history']}, unit={row['unit']}, "
               f"template={row['template'] or 'unknown'}, cosmetic={row['cosmetic']}, "
               f"panic in same decision={row['panic_observed']}).")
    for row in damage.get('unmatched_enemy_drops', ()):
        yield (f"    Enemy HP drop without a matching result (unit={row['unit']}, seq={row['earlier_seq']}.."
               f"{row['final_seq']}, HP {row['hp_before']}->{row['hp_after']}, source unknown).")
    for row in damage.get('friendly_origins', ()):
        yield (f"    Friendly result (history={row['history']}, unit={row['unit']}, ability={row['ability']}, "
               f"origin={row['origin']}, arm history={row['arm_history']}).")
    for row in damage.get('impact_links', ()):
        if 'reaction_seq' in row or 'area_seq' in row:
            reason = row.get('scope_basis') or row.get('area_ability')
            yield (f"    Impact history={row['history']} source={row['source_ref']} target={row['target']}"
                   f" loss={row['hp_loss']:g} evidence={reason} (included once)")
    if 'impact_totals' in damage:
        yield f"    Combat HP changes by first observed side (independent of snapshot totals) {damage['impact_totals']}"
    for row in damage.get('impact_links', ()):
        if 'radial_object_hint' in row:
            yield f"    Radial object at {row['history']} (actor and event unconfirmed) {row['radial_object_hint']}"
        if 'repeated_radial_hint' in row:
            yield f"    Repeated terrain source at {row['history']} (unconfirmed, no parent) {row['repeated_radial_hint']}"
        if 'radial_candidates' in row:
            yield f"    Possible radial chains at {row['history']} for {row['target']} (unconfirmed) {row['radial_candidates']}"
        if 'accounting' in row:
            yield (f"    HP accounting (history={row['history']}, type={row['accounting']}, "
                   f"cosmetic owner={row.get('owner')}, expected HP={row.get('expected_hp')}, "
                   f"matches settlement={row.get('matches_settlement')}).")
        yield (f"    Impact (history={row['history']}, unit={row['target']}, context={row['context']}, "
               f"template={row['template']}, class={row['context_class']}, finish frame={row['finish_frame']}, "
               f"off map={row['off_map']}, HP gain={row['hp_gain']}, "
               f"HP loss={row['hp_loss']}, source ref={row['source_ref']}, terrain event={row['event_id']}, "
               f"cause ref={row['cause_ref']}, fall parent={row['fall_parent']}, "
               f"parent events={row['parent_events']}, destroyed candidates={row['destroyed_candidates']}).")
    for row in damage.get('enemy_hp_increases', ()):
        if 'matched_tick_seq' in row:
            continue
        yield (f"    Enemy HP increase between samples (unit={row['unit']}, seq={row['earlier_seq']}..{row['final_seq']}, "
               f"HP {row['hp_before']}->{row['hp_after']}, shield {row['shield_before']}->{row['shield_after']}, "
               "source unknown, may overlap recorded ticks).")
    for row in damage.get('enemy_regeneration_ticks', ()):
        yield (f"    Enemy regeneration tick (unit={row['unit']}, history={row['history']}, seq={row['seq']}, "
               f"effect={row['tick_effect_id']}, source={row['source']}, nominal HP={row['nominal_hp']}, "
               f"HP {row['hp_before']}->{row['hp_after']}, shield {row['shield_before']}->{row['shield_after']}, "
               f"matching sample={row.get('sample_seq', 'unknown')}).")


def terminal_finish(records, context):
    """Return one drained finish observation at the confirmed tactical end, or None on inconsistent clocks."""
    start, end = records[0], records[-1]
    history = index(end.get('history'))
    initial = index(start.get('history'))
    if (start['event'] != 'start' or end['event'] != 'end' or not history or initial is None or initial >= history
            or end.get('reason') != 'tactical_game_ended' or end.get('outcome') not in ('win', 'loss')
            or index(end.get('history_pending')) != 0 or end.get('details_truncated') is not False
            or end.get('damage_reserve_exhausted') is not False):
        return None
    if any(key.startswith('context_') for key in end) and (
            not context or context['status'] != 'recovered' or context['final'] != 'same_mission'
            or context['last_valid'] != history or context['observed'] != history):
        return None
    finish = None
    clock = initial
    for row in records[1:-1]:
        event = row['event']
        if event in ('start', 'end', 'recording_context_lost'):
            return None
        if event in RESULT_EVENTS or event in (NATIVE_DAMAGE_EVENT, BLEEDOUT_EVENT, 'unit_loss', 'patrol_drain'):
            if (source_history := index(row.get('history'))) is None or source_history > history:
                return None
        stamp = live_history(row)
        if stamp is not None:
            if not clock <= stamp <= history:
                return None
            clock = stamp
        if event == 'phase':
            if finish or stamp is None:
                return None
            if row.get('phase') == 'finish':
                if stamp != history or index(row.get('history_drained')) != history:
                    return None
                finish = row
    return finish


def terminal_samples(records, finish, targets):
    """Index the last earlier and sole finish sample per unit without dating undated snapshots.

    A previous committed loss needs a fresh sample. A change of side,
    a competing result in the final frame or a repeated loss blocks that unit.
    """
    earlier, final, losses = {}, {}, {}
    blocked = set()
    history = finish['history']
    for row in records:
        event = row['event']
        if event in RESULT_EVENTS or event in (NATIVE_DAMAGE_EVENT, BLEEDOUT_EVENT):
            if row.get('history') == history:
                blocked.add(index(row.get('target')))
            continue
        if event not in ('unit', 'unit_loss') or (unit := index(row.get('id'))) not in targets:
            continue
        if row.get('scope') != 'friendly' or row.get('mind_controlled') is True:
            blocked.add(unit)
        if event == 'unit_loss':
            if unit in losses or row['seq'] >= finish['seq']:
                blocked.add(unit)
            if index(row.get('history')) == history:
                losses[unit] = row
            else:
                earlier.pop(unit, None)
        elif row['seq'] < finish['seq']:
            stamp = index(row.get('history'))
            if unit in losses or ('history' in row and (stamp is None or stamp >= history)):
                blocked.add(unit)
            earlier[unit] = row
        else:
            if unit in final or index(row.get('history', history)) != history:
                blocked.add(unit)
            final[unit] = row
    return {unit: (earlier[unit], losses[unit], final[unit])
            for unit in (earlier.keys() & losses.keys() & final.keys()) - blocked}


def terminal_comparison(drop, before, loss, after):
    """Compare two observed maxima with one adjacent HP pair, keeping the cause unknown.

    Require full prior health so the final deficit cannot include an older
    wound. Never promote a maximum comparison into an attack or a heal.
    """
    if (drop['seq_before'] != loss['seq'] or drop['seq'] != loss['seq']
            or drop['hp_before'] != loss.get('hp_before') or drop['hp_after'] != loss.get('hp')
            or drop['history_after'] != loss['history'] - 1 or drop['history_through'] != loss['history']
            or drop.get('overlapping_native_results') or loss.get('alive') is not True or loss.get('dead') is not False
            or before.get('template') != after.get('template')):
        return None
    for sample, hp in ((before, drop['hp_before']), (after, drop['hp_after'])):
        pair = health_pair(sample.get('hp'), sample.get('max_hp'))
        if (not pair or not 0 < pair[0] <= pair[1] or pair[0] != hp or sample.get('alive') is not True
                or sample.get('removed') is not False or sample.get('mind_controlled') is not False):
            return None
    if before['hp'] != before['max_hp'] or before['max_hp'] <= after['max_hp']:
        return None
    return dict(loss_seq=loss['seq'], earlier_seq=before['seq'], final_seq=after['seq'],
                earlier_max_hp=before['max_hp'], final_max_hp=after['max_hp'],
                max_hp_drop=before['max_hp'] - after['max_hp'], final_deficit=after['max_hp'] - after['hp'])


def attach_terminal_health(records, summary):
    """Enrich existing unexplained drops from a continuous recording without changing any totals."""
    damage = summary['unattributed_damage']
    drops = damage['unexplained_hp_drops']
    if not drops or damage['coverage']['status'] != 'recorded_portion':
        return
    finish = terminal_finish(records, summary.get('recording_context'))
    if not finish:
        return
    history = finish['history']
    targets = {unit for row in records if row['event'] == 'unit_loss' and row.get('scope') == 'friendly'
               and row.get('history') == history and (unit := index(row.get('id')))}
    samples = terminal_samples(records, finish, targets)
    compared = []
    for drop in drops:
        if drop['unit'] not in samples or drop['history'] != history:
            continue
        proof = terminal_comparison(drop, *samples[drop['unit']])
        if proof:
            drop['terminal_comparison'] = proof
            compared.append(drop)
    if compared:
        damage['terminal_health'] = terminal_totals(compared, len(targets), finish, records[-1],
                                                    damage.get('observed_attack_damage', ()))


def terminal_totals(compared, count, finish, end, attacks):
    """Sum only compared rows. Report resolved attack HP separately when all those hits have measured losses."""
    details = [row['terminal_comparison'] for row in compared]
    measured = [row['hp_loss'] if health_pair(row['hp_before'], row['hp_after']) else None for row in attacks]
    return dict(history=finish['history'], finish_seq=finish['seq'], end_seq=end['seq'], outcome=end['outcome'],
                compared_units=len(compared), recorded_loss_units=count, hp_drop=sum(row['hp_loss'] for row in compared),
                max_hp_drop=sum(row['max_hp_drop'] for row in details),
                final_deficit=sum(row['final_deficit'] for row in details),
                below_maximum=sum(row['final_deficit'] > 0 for row in details),
                observed_attack_hp_loss=sum(measured) if measured and None not in measured else None)


def terminal_summary_line(total):
    """Label the comparison's denominator and keep the independent attack subtotal outside it."""
    attack = total['observed_attack_hp_loss']
    suffix = f" Separate HP loss from observed attacks={attack}." if attack is not None else ''
    return (f"  Terminal health (history={total['history']}, finish seq={total['finish_seq']}, "
            f"end seq={total['end_seq']}, outcome={total['outcome']}). "
            f"Compared {total['compared_units']}/{total['recorded_loss_units']} units with recorded final losses. "
            f"For compared units only, HP drop={total['hp_drop']}, maximum HP drop={total['max_hp_drop']}, "
            f"final deficit={total['final_deficit']} across {total['below_maximum']} below maximum. "
            f"Cause and time of maximum change unknown.{suffix}")


def damage_summary_lines(damage):
    """Format the per-mission evidence and the observation boundary for the CLI."""
    hits = damage['resolved_target_losses']
    drops = damage['unexplained_hp_drops']
    periodic = damage['periodic_damage']
    environment = damage['environmental_damage']
    coverage = damage['coverage']
    unresolved_sources = sum(bool(hit['reasons']) for hit in periodic)
    unresolved_environment = sum(hit['environment_object'] is None for hit in environment)
    missing_initiators = sum(hit['environment_object'] is not None and hit['environment_cause'] is None
                             for hit in environment)
    unmatched = coverage['unmatched_damage_frames']
    if hits or drops or unresolved_sources or unmatched or unresolved_environment or missing_initiators:
        detail = ''
        if unresolved_sources or unmatched:
            detail = f', periodic with unidentified original source={unresolved_sources}, unmatched frames={len(unmatched)}'
        if unresolved_environment:
            detail += f', unidentified environmental source={unresolved_environment}'
        if missing_initiators:
            detail += f', unidentified explosion initiator={missing_initiators}'
        yield (f'  Damage with unidentified source in the recorded portion '
               f'(resolved target losses={len(hits)}, unexplained HP drops={len(drops)}{detail}).')
    else:
        yield '  No damage with unidentified source was observed in the recorded portion.'
    for row in damage.get('observed_attack_damage', ()):
        yield attack_summary_line(row)
        if row.get('enemy_also_seen_friendly'):
            yield (f"      Enemy attack at resolution ({row['damage_key']}). "
                   "The source was also observed as friendly during this session.")
    yield from control_lines(damage)
    for row in periodic:
        yield (f"    Periodic damage (unit={row['unit']}, key={row['damage_key']}, status={row['tick_status']}, "
               f"effect={row['tick_effect_id']}, {native_amounts(row)}, "
               + (', '.join(row['reasons']) if row['reasons'] else f"source={row['source']}") + ')')
        if origin := row.get('possible_origin'):
            yield (f"      Possible origin for {row['damage_key']} from earlier public tick "
                   f"(seq={origin['seq']}, key={origin['damage_key']}, "
                   f"source={origin['source']}, ability={origin['ability']}).")
    for row in environment:
        yield environment_summary_line(row)
    if 'medical_actions' in damage:
        yield from medical_lines(damage['medical_actions'])
    for row in damage.get('self_knockouts', ()):
        yield (f"    KnockoutSelf (unit={row['unit']}, history={row['history']}, seq={row['seq']}, "
               f"HP {row['hp_before']}->{row['hp_after']}, shield {row['shield_before']}->{row['shield_after']}, "
               "alive, incapacitated, not bleeding out).")
    for row in damage['bleedout_deaths']:
        yield (f"    Bleedout death (unit={row['unit']}, history={row['history']}, "
               f"effect={row['bleedout_effect_id']}, HP {row['hp_before']}->{row['hp_after']}).")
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
            if row.get('overlapping_native_results'):
                detail += f", interval may include {row['overlapping_native_results']} recorded native hit(s)"
            if 'damage_key' in row:
                detail += f", key={row['damage_key']}, {native_amounts(row)}"
            if row.get('damage_context') == 'falling':
                detail += ', context=falling'
            if 'incapacitated_after' in row:
                detail += f", incapacitated after={row['incapacitated_after']}"
            yield detail + ')'
            if comparison := row.get('terminal_comparison'):
                yield (f"      Terminal comparison (unit_loss seq={comparison['loss_seq']}, "
                       f"max HP {comparison['earlier_max_hp']} at unit seq={comparison['earlier_seq']} "
                       f"-> {comparison['final_max_hp']} at unit seq={comparison['final_seq']}, "
                       f"final deficit={comparison['final_deficit']}).")
            if proof := row.get('pinions_resolution'):
                yield (f"      Blazing Pinions resolved in the same frame as {row['damage_key']} "
                       f"(cast history={proof['cast_history']}, result history={proof['result_history']}, "
                       f"reported history={proof['reported_history']}, field seq={proof['field_seq']}). "
                       "Damage source masked, individual impact center unknown.")
    if 'terminal_health' in damage:
        yield terminal_summary_line(damage['terminal_health'])
    yield from enemy_health_lines(damage)
    if coverage['reasons']:
        yield ('  Damage evidence coverage is partial (' + ', '.join(coverage['reasons'])
               + f"). Last seq={coverage['last_seq']}, limit decision={coverage['limit_decision']}, "
               f"history drained={coverage['history_drained']}, last result={coverage['last_result_history']}, "
               f"pending={coverage['history_pending']}, "
               f"missing sequence numbers={coverage['missing_sequence_count']}.")
        for gap in coverage['history_gaps']:
            yield f"    Unreadable native history {gap['first']}..{gap['last']}."
        for gap in coverage['damage_history_gaps']:
            yield f"    Incomplete native damage at history={gap['history']}, unit={gap['unit']} ({gap['reason']})."
        for frame in unmatched:
            yield (f"    Unresolved net frame change (history={frame['history']}, unit={frame['unit']}, "
                   f"HP loss={frame['frame_hp_loss']}, shield loss={frame['frame_shield_loss']}, "
                   f"observed native HP damage={frame['recorded_hp_damage']}, "
                   f"observed native shield absorption={frame['recorded_shield_damage']}).")


def attack_summary_line(row):
    """Show the observation clock and distinguish a per-hit amount from measured HP loss."""
    loss = row['hp_loss']
    health = 'HP loss=?' if loss is None else f"HP {row['hp_before']}->{row['hp_after']}, HP loss={loss}"
    result = f", result seq={row['result_seq']}, hit={row['hit']}" if 'result_seq' in row else ''
    return (f"    Observed attack (unit={row['unit']}, key={row['damage_key']}, source={row['source']}, "
            f"ability={row['ability']}, evidence={row['source_evidence']}@{row['source_history']}{result}, "
            f"{native_amounts(row)}, {health}).")


def native_amounts(row):
    """Render native per-hit amounts, which need not equal a measured loss."""
    return f"native HP damage={row['native_hp_damage']}, native shield absorption={row['native_shield_absorbed']}"


def environment_summary_line(row):
    """Render a blast loss with separate object, initiator and uncertainty fields."""
    parts = [f"unit={row['unit']}", f"key={row['damage_key']}", native_amounts(row)]
    if row.get('damage_type') == 'Explosion':
        parts.append('damage type=Explosion')
    if 'incapacitated_after' in row:
        parts.append(f"incapacitated after={row['incapacitated_after']}")
    if row.get('damage_context') == 'area_damage':
        for stat, label in (('hp', 'HP'), ('shield', 'shield')):
            before, after = row[f'{stat}_before'], row[f'{stat}_after']
            if before is not None and after is not None:
                parts.append(f"{label} {before}->{after}")
    if row.get('hp_loss') is not None:
        parts.append(f"measured HP loss={row['hp_loss']}")
    if row['environment_object'] is not None:
        parts.append(f"object={row['environment_object']}")
        if row['environment_object_name']:
            parts.append(f"object name={row['environment_object_name']}")
        if row['environment_cause'] is not None:
            parts.append(f"initiator={row['environment_cause']}")
        if 'environment_trigger_history' in row:
            parts.append(f"action={row['environment_trigger_ability']}@{row['environment_trigger_history']}")
            parts.append(f"destruction event={row['environment_trigger_event']}")
    elif 'radial_trace' in row:
        parts.append('radial evidence=' + RADIAL_LABELS[row['radial_trace']])
        if possible := row.get('possible_environment'):
            parts.append(f"possible object={possible['object']} ({possible['object_name']})")
            parts.append(f"possible event={possible['event']}")
    if row['hypotheses']:
        parts.append('possible explosion of an object')
    parts.extend(row['reasons'])
    return '    Environmental damage (' + ', '.join(parts) + ').'
