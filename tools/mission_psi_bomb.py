"""Reconcile witnessed Psi Bomb marks with committed moves and native outcomes."""

from collections import defaultdict


MARK, MOVE, RESULT = 'psi_bomb_mark', 'psi_bomb_move', 'psi_bomb_result'
HIT_MISS = {'ehit_miss', 'miss', '3'}


def positive_id(value):
    """Accept only positive integer state references, excluding boolean fields."""
    return value if type(value) is int and value > 0 else None


def integers(value, width):
    """Read an exact-width serialized tile or probe, rejecting incomplete values."""
    if not isinstance(value, str):
        return None
    parts = value.split(':')
    if len(parts) != width or any(len(part) > 11 or not part.removeprefix('-').isdecimal() for part in parts):
        return None
    return tuple(map(int, parts))


def probe_states(value):
    """Decode the public outline estimate and own soldier tiles in a mark."""
    states = {}
    if not isinstance(value, str):
        return states
    for token in value.split(',', 8)[:8]:
        probe = integers(token, 5)
        if probe and probe[0] > 0 and probe[4] in (-1, 0, 1):
            states.setdefault(probe[0], {'tile': list(probe[1:4]), 'preview': probe[4]})
    return states


def damage_references(row, native):
    """Follow only recorder-proved native indices in the exact target and frame."""
    indices = row.get('psi_damage_indices')
    if indices is None:
        return [], []
    tokens = str(indices).split(',', 64)
    if len(tokens) > 64 or any(len(token) > 10 or not token.isdecimal() for token in tokens):
        return [], ['invalid_damage_indices']
    hits = native.get((row['target'], row['history']), {})
    group = f"{row['history']}:{row['target']}"
    keys = [f'{group}:{slot}' for slot in dict.fromkeys(map(int, tokens))]
    return [hits[key] for key in keys if key in hits], ['missing_native_damage'] if any(
        key not in hits for key in keys) else []


def native_outcome(row, native):
    """Interpret the recorded target result without using the preview as hit evidence."""
    if row is None:
        return 'unknown', [], ['missing_target_result']
    hits, reasons = damage_references(row, native)
    keys = [hit['damage_key'] for hit in hits]
    if any(hit['native_hp_damage'] or hit['native_shield_absorbed'] for hit in hits):
        return 'damage_confirmed', keys, reasons
    application = str(row.get('psi_apply', '')).casefold()
    if not reasons:
        if application == 'aa_unitisimmune' or any(hit.get('immune') is True for hit in hits):
            return 'immune', keys, reasons
        if hits:
            return 'zero_damage_recorded', keys, reasons
        if row.get('psi_target_result') == 'not_selected':
            return 'not_selected', keys, reasons
        if row.get('psi_target_result') == 'selected' and str(row.get('psi_hit', '')).casefold() in HIT_MISS:
            return 'miss', keys, reasons
    return 'unknown', keys, reasons or ['damage_outcome_unverified']


def tile_evidence(row):
    """Decode an actual tile and the separate estimate from the observed outline."""
    tile = integers(row.get('psi_tile'), 3) if row else None
    if tile is None:
        return None
    preview = row.get('psi_preview')
    return {'tile': list(tile), 'preview': preview if type(preview) is int and preview in (0, 1) else -1}


def soldier_trace(initial, moves, row, incomplete, native):
    """Report committed positions, with re-entry and result kept independent."""
    path = [evidence | {'history': move['history']} for move in moves if (evidence := tile_evidence(move))]
    final = tile_evidence(row)
    positions = [position for position in [initial, *path, final] if position is not None]
    first_inside = left = reentered = False
    for position in positions:
        if position['preview'] == 1:
            reentered |= left
            first_inside = True
        if position['preview'] == 0:
            left |= first_inside
    movement = 'unknown'
    position_gap = any(move.get('psi_position') == 'unknown' for move in moves)
    if initial and any(position['tile'] != initial['tile'] for position in positions):
        movement = 'moved'
    elif initial and final and not incomplete and not position_gap:
        movement = 'stayed'
    outcome, keys, reasons = native_outcome(row, native)
    if final is None:
        reasons.append('position_unobserved')
    if position_gap:
        reasons.append('position_history_gap')
    return {'initial': initial, 'moves': path, 'before_detonation': final, 'movement': movement,
            'left_preview': left, 'reentered_preview': reentered, 'outcome': outcome,
            'damage_keys': keys, 'reasons': reasons}


def read_marks(records):
    """Prefer explicit witnesses and keep older public snapshots as unresolved evidence."""
    marks, moves, results = defaultdict(list), defaultdict(list), defaultdict(list)
    probe_legacy = defaultdict(dict)
    for row in records:
        effect = positive_id(row.get('detonation_effect'))
        if effect is None:
            continue
        event = row['event']
        if event == MARK:
            marks[effect].append(row)
        elif event == MOVE and type(row.get('history')) is int and positive_id(row.get('target')):
            moves[effect, row['target']].append(row)
        elif event == RESULT:
            results[effect].append(row)
        elif event == 'unit' and row.get('scope') == 'visible_enemy' and row.get('pending_detonation') == 'active_center':
            if not marks[effect]:
                marks[effect].append(row)
            if marks[effect][0]['event'] == 'unit':
                for target, position in probe_states(row.get('detonation_preview_own')).items():
                    probe_legacy[effect].setdefault(target, position)
    return marks, moves, results, probe_legacy


def summarize_marks(records, index_native, invalid_sequences, incomplete_recording):
    """Join staged evidence per known effect and soldier, refusing unresolved matches."""
    clean = [row for row in records if row['seq'] not in invalid_sequences] if invalid_sequences else records
    marks, moves, results, legacy_probes = read_marks(clean)
    if not marks:
        return []
    native = index_native(clean)[0] if results else {}
    gaps = [(row.get('first'), row.get('last')) for row in clean if row['event'] == 'patrol_history_gap']
    reports = []
    for effect, observations in marks.items():
        explicit = [row for row in observations if row['event'] == MARK]
        mark = explicit[0] if explicit else observations[0]
        start = mark.get('history') if explicit else None
        budget = mark.get('psi_observation') == 'witness_budget'
        conflicts = len({tuple(row.get(field) for field in ('history', 'detonation_stage2',
                         'detonation_x', 'detonation_y', 'detonation_z', 'detonation_preview_own'))
                         for row in explicit}) > 1
        witnessed = (bool(explicit) and not budget and not conflicts and type(start) is int
                     and positive_id(mark.get('detonation_stage2')))
        group = [row for row in results.get(effect, ()) if witnessed and type(row.get('history')) is int
                 and row['history'] > start]
        committed = {row['history'] for row in group if row.get('psi_resolution') == 'committed' and 'target' not in row}
        history = next(iter(committed)) if len(committed) == 1 else None
        reasons = []
        if history is None:
            if len(committed) > 1:
                reasons.append('conflicting_detonations')
            elif group:
                reasons.append('unverified_effect_link')
            else:
                reasons.append('missing_resolution' if explicit else 'legacy_observation')
        if budget:
            reasons.append('witness_budget')
        if conflicts:
            reasons.append('conflicting_witnesses')
        in_gap = any(type(first) is int and type(last) is int and (start is None or last > start)
                     and (history is None or first <= history) for first, last in gaps)
        if in_gap:
            reasons.append('history_gap')
            history = None
        if incomplete_recording:
            reasons.extend(incomplete_recording)
        if invalid_sequences:
            reasons.append('conflicting_raw_records')
        target_rows = defaultdict(list)
        if history is not None:
            for row in group:
                if row['history'] == history and row.get('psi_resolution') == 'committed' and positive_id(row.get('target')):
                    target_rows[row['target']].append(row)
        probes = probe_states(mark.get('detonation_preview_own')) if explicit else legacy_probes[effect]
        units = []
        for target, initial in probes.items():
            evidence = target_rows[target]
            row = evidence[0] if len(evidence) == 1 else None
            path = sorted((move for move in moves.get((effect, target), ()) if witnessed
                           and move['history'] > start and (history is None or move['history'] < history)),
                          key=lambda move: (move['history'], move['seq']))
            trace = soldier_trace(initial, path, row, bool(reasons), native)
            if len(evidence) > 1:
                trace['reasons'].append('conflicting_target_results')
            units.append({'unit': target} | trace)
        reports.append({'effect': effect, 'stage2': mark.get('detonation_stage2'), 'observed_history': start,
                        'center': [mark.get(f'detonation_{axis}') for axis in 'xyz'],
                        'detonation_history': history, 'units': units, 'reasons': reasons})
    return reports


def summary_lines(marks):
    """Render independent fields and soldier outcomes with links to native damage keys."""
    for mark in marks:
        yield (f"  Psi Bomb effect={mark['effect']}, center={mark['center']}, "
               f"detonation history={mark['detonation_history']}"
               + (', ' + ', '.join(mark['reasons']) if mark['reasons'] else ''))
        for unit in mark['units']:
            position = unit['before_detonation']
            line = (f"    Soldier={unit['unit']}, movement={unit['movement']}, "
                    f"tile before detonation={position['tile'] if position else '?'}, outcome={unit['outcome']}")
            if unit['reentered_preview']:
                line += ', reentered observed outline'
            if unit['damage_keys']:
                line += ', damage keys=' + ', '.join(unit['damage_keys'])
            if unit['reasons']:
                line += ', ' + ', '.join(unit['reasons'])
            yield line
