#!/usr/bin/env python3
"""Summarize APXREC mission observations from a WOTC log or report ZIP.

The report describes recorded observations. It does not replay the game or infer
hidden enemy actions, unobserved damage, or why a mission was lost.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import zipfile

MAX_LOG_BYTES = 128 * 1024 * 1024
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 32
MAX_RECORDS = 100000
KEY = re.compile(r'^[a-z_][a-z0-9_]*$')
INTEGER = re.compile(r'^-?\d+$')
DECIMAL = re.compile(r'^-?\d+(?:\.\d+)?$')
SCORING_SPEC = importlib.util.spec_from_file_location(
    'apx_game_scoring', Path(__file__).with_name('game_scoring.py'))
SCORING = importlib.util.module_from_spec(SCORING_SPEC)
SCORING_SPEC.loader.exec_module(SCORING)
PATROL_SPEC = importlib.util.spec_from_file_location(
    'apx_patrol_overwatch', Path(__file__).with_name('patrol_overwatch.py'))
PATROL = importlib.util.module_from_spec(PATROL_SPEC)
PATROL_SPEC.loader.exec_module(PATROL)
ORDERS_SPEC = importlib.util.spec_from_file_location(
    'apx_overwatch_orders', Path(__file__).with_name('overwatch_orders.py'))
ORDERS = importlib.util.module_from_spec(ORDERS_SPEC)
ORDERS_SPEC.loader.exec_module(ORDERS)
HUNKER_SPEC = importlib.util.spec_from_file_location(
    'apx_hunker_observation', Path(__file__).with_name('hunker_observation.py'))
HUNKER = importlib.util.module_from_spec(HUNKER_SPEC)
HUNKER_SPEC.loader.exec_module(HUNKER)
DAMAGE_SPEC = importlib.util.spec_from_file_location(
    'apx_mission_damage', Path(__file__).with_name('mission_damage.py'))
DAMAGE = importlib.util.module_from_spec(DAMAGE_SPEC)
DAMAGE_SPEC.loader.exec_module(DAMAGE)
PSI_BOMB_SPEC = importlib.util.spec_from_file_location(
    'apx_mission_psi_bomb', Path(__file__).with_name('mission_psi_bomb.py'))
PSI_BOMB = importlib.util.module_from_spec(PSI_BOMB_SPEC)
PSI_BOMB_SPEC.loader.exec_module(PSI_BOMB)
LEGACY_UPGRADES_SPEC = importlib.util.spec_from_file_location(
    'apx_legacy_upgrades', Path(__file__).with_name('legacy_upgrades.py'))
LEGACY_UPGRADES = importlib.util.module_from_spec(LEGACY_UPGRADES_SPEC)
LEGACY_UPGRADES_SPEC.loader.exec_module(LEGACY_UPGRADES)
NATIVE_OUTCOME_SPEC = importlib.util.spec_from_file_location(
    'apx_native_legacy_outcome', Path(__file__).with_name('native_legacy_outcome.py'))
NATIVE_OUTCOME = importlib.util.module_from_spec(NATIVE_OUTCOME_SPEC)
NATIVE_OUTCOME_SPEC.loader.exec_module(NATIVE_OUTCOME)
EVIDENCE_SPEC = importlib.util.spec_from_file_location(
    'apx_mission_evidence', Path(__file__).with_name('mission_evidence.py'))
EVIDENCE = importlib.util.module_from_spec(EVIDENCE_SPEC)
EVIDENCE_SPEC.loader.exec_module(EVIDENCE)
AVAILABILITY_SPEC = importlib.util.spec_from_file_location(
    'apx_mission_availability', Path(__file__).with_name('mission_availability.py'))
AVAILABILITY = importlib.util.module_from_spec(AVAILABILITY_SPEC)
AVAILABILITY_SPEC.loader.exec_module(AVAILABILITY)
EQUIPMENT_SPEC = importlib.util.spec_from_file_location(
    'apx_mission_equipment', Path(__file__).with_name('mission_equipment.py'))
EQUIPMENT = importlib.util.module_from_spec(EQUIPMENT_SPEC)
EQUIPMENT_SPEC.loader.exec_module(EQUIPMENT)


def decode_log(data: bytes) -> str:
    """Decode supported UTF-16 BOM or UTF-8 logs, preserving replacement policy."""
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16', errors='replace')
    return data.decode('utf-8-sig', errors='replace')


def archive_path(name: str) -> PurePosixPath:
    """Apply the same separator and relative-path checks to ZIP names and user selectors."""
    relative = PurePosixPath(name.replace('\\', '/'))
    if relative.is_absolute() or '..' in relative.parts or ':' in str(relative) or '\x00' in name:
        raise ValueError('Unsafe ZIP entry path.')
    return relative


def size_error(subject: str, actual: int, maximum: int, recovery: str) -> ValueError:
    """Show exact uncompressed bytes, including one-byte overruns and small test limits."""
    unit = 1024 * 1024
    mib = f' ({maximum // unit} MiB)' if maximum % unit == 0 else ''
    return ValueError(f'{subject} exceeds the analysis size limit. '
                      f'Uncompressed size {actual} bytes, limit {maximum} bytes{mib}. {recovery}')


def validate_zip_entries(entries: list[zipfile.ZipInfo]) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    """Validate all archive metadata before any content is read.

    Preserve normalized path, case-insensitive uniqueness, symlink rejection
    and the existing per-entry, total uncompressed-size and entry-count limits.
    Return the original entries and normalized paths in archive order.
    """
    if len(entries) > MAX_ARCHIVE_ENTRIES:
        raise ValueError(f'Report ZIP has too many entries. Found {len(entries)} entries, '
                         f'limit {MAX_ARCHIVE_ENTRIES}. Use a smaller ZIP or a standalone .log file.')
    total = 0
    names = set()
    validated = []
    for entry in entries:
        relative = archive_path(entry.filename)
        if stat.S_ISLNK(entry.external_attr >> 16):
            raise ValueError('ZIP symbolic links are not supported.')
        if stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise ValueError('ZIP special files are not supported.')
        key = str(relative).casefold()
        if key in names:
            raise ValueError('Duplicate ZIP entry name.')
        names.add(key)
        total += entry.file_size
        if entry.file_size > MAX_LOG_BYTES:
            raise size_error(f'ZIP entry {str(relative)!r}', entry.file_size, MAX_LOG_BYTES,
                             'Use a smaller entry or a standalone .log file within the limit.')
        validated.append((entry, relative))
    # Include the entire directory, even entries after the one crossing the limit.
    if total > MAX_ARCHIVE_BYTES:
        raise size_error('Report ZIP total (all entries)', total, MAX_ARCHIVE_BYTES,
                         'ZIP selection also checks the whole archive. Pass the desired standalone '
                         '.log file as input without ZIP options or collect fewer backups.')
    return validated


def regular_log(entry: zipfile.ZipInfo, relative: PurePosixPath) -> bool:
    """Only select ordinary .log files, including ZIPs without Unix file-type bits."""
    return (relative.suffix.casefold() == '.log' and '\x00' not in entry.orig_filename
            and not entry.filename.replace('\\', '/').endswith(('/', '/.'))
            and not entry.external_attr & 0x10
            and stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG))


def is_current_launch_log(entry: zipfile.ZipInfo, relative: PurePosixPath) -> bool:
    """Match the collector's exact normalized regular Logs/Launch.log entry.

    ZIP creators may omit Unix file-type bits. Accept those unspecified types,
    but not explicit directories, special files, or DOS directory attributes.
    Never select a backup, a nested copy, or an entry by its timestamp.
    ZipInfo.filename truncates at NUL; check orig_filename before matching
    the normalized key. The default all-log mode keeps its legacy behavior.
    """
    return str(relative).casefold() == 'logs/launch.log' and regular_log(entry, relative)


def choose_logs(logs: list[tuple[zipfile.ZipInfo, PurePosixPath]], launch_only: bool,
                log_entry: str | None) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    """Select one exact normalized path after validation, or all logs in archive order."""
    if launch_only:
        selected = [(entry, path) for entry, path in logs if is_current_launch_log(entry, path)]
        if not selected:
            raise ValueError('Report ZIP contains no regular Logs/Launch.log entry for --launch-only.')
        return selected
    if log_entry is not None:
        wanted = archive_path(log_entry)
        if wanted.suffix.casefold() != '.log' or log_entry.replace('\\', '/').endswith(('/', '/.')):
            raise ValueError('--log-entry requires the full path of a .log file inside the ZIP.')
        names = []
        for entry, path in logs:
            if not regular_log(entry, path):
                continue
            if str(path).casefold() == str(wanted).casefold():
                return [(entry, path)]
            names.append(repr(str(path)))
        available = ', '.join(names) or 'none'
        raise ValueError(f'No regular .log file at {str(wanted)!r}. Available ZIP paths: {available}.')
    if not logs:
        raise ValueError('Report ZIP contains no .log files.')
    return logs


def read_input(path: Path, launch_only: bool = False,
               log_entry: str | None = None) -> tuple[list[tuple[str, str]], dict]:
    """Return decoded logs and their selection scope from a single opening of the ZIP.

    All ZIP metadata is checked even when an entry is not selected. The selected
    log may contain multiple sessions; selection never filters by session/time.
    Preserve normalized entry names for downstream record provenance.
    """
    if launch_only and log_entry is not None:
        raise ValueError('Choose either --launch-only or --log-entry.')
    if not zipfile.is_zipfile(path):
        if launch_only:
            raise ValueError('--launch-only requires a report ZIP containing Logs/Launch.log.')
        if log_entry is not None:
            raise ValueError('--log-entry requires a report ZIP. Pass a standalone log without ZIP options.')
        size = path.stat().st_size
        if size > MAX_LOG_BYTES:
            raise size_error('Log', size, MAX_LOG_BYTES, 'Use a smaller .log file.')
        return [(path.name, decode_log(path.read_bytes()))], dict(mode='standalone', omitted_logs=0)

    with zipfile.ZipFile(path) as archive:
        entries = validate_zip_entries(archive.infolist())
        logs = [(entry, relative) for entry, relative in entries
                if not entry.is_dir() and relative.suffix.casefold() == '.log']
        selected = choose_logs(logs, launch_only, log_entry)
        mode = 'launch_only' if launch_only else ('log_entry' if log_entry is not None else 'all_logs')
        scope = dict(mode=mode, omitted_logs=len(logs) - len(selected))
        return [(str(relative), decode_log(archive.read(entry))) for entry, relative in selected], scope


def read_logs(path: Path, launch_only: bool = False, log_entry: str | None = None) -> list[tuple[str, str]]:
    """Keep the original list interface for callers that supply their own report context."""
    return read_input(path, launch_only, log_entry)[0]


def typed_value(key: str, value: str):
    # IDs and sequence numbers are integers; keep the session identifier literal.
    if key == 'session':
        return value
    if value.casefold() in ('true', 'false'):
        return value.casefold() == 'true'
    if INTEGER.fullmatch(value):
        return int(value)
    if DECIMAL.fullmatch(value):
        return float(value)
    return value


def parse_record(line: str) -> dict | None:
    marker = line.find('APXREC|')
    if marker < 0:
        return None
    fields = {}
    for fragment in line[marker + len('APXREC|'):].strip().split('|'):
        if '=' not in fragment:
            raise ValueError('incomplete key=value record')
        key, value = fragment.split('=', 1)
        if not KEY.fullmatch(key) or key in fields:
            raise ValueError('invalid or duplicate record field')
        fields[key] = typed_value(key, value)
    if fields.get('v') != 1:
        raise ValueError('unsupported recording version')
    if not fields.get('session') or not isinstance(fields.get('seq'), int):
        raise ValueError('missing session or sequence')
    if not isinstance(fields.get('event'), str) or not fields['event']:
        raise ValueError('missing event name')
    return fields


def damaged_record_session(line: str) -> str | None:
    """Recover the session from a malformed APXREC line when present."""
    payload = line.partition('APXREC|')[2]
    session = re.search(r'(?:^|\|)session=([^|\r\n]+)', payload)
    return session[1] if session else None


def action_family(ability: str) -> str:
    """Group an action by its case-insensitive Unreal ability template name."""
    # Unreal FName comparisons are case insensitive; its displayed spelling can
    # be inherited from the first name interned by the engine (e.g. overwatch).
    ability = ability.casefold()
    if ability in PATROL.OVERWATCH_STANCES:
        return 'overwatch'
    if ability == 'hunkerdown':
        return 'hunker'
    if ability in {'throwgrenade', 'launchgrenade'}:
        return 'grenade'
    if ability in {'evac', 'placeevaczone'}:
        return 'evacuation'
    if ability == 'reload':
        return 'reload'
    if ability == 'aidprotocol':
        return 'support'
    return 'other'


def marker_details(record: dict) -> dict[str, str]:
    """Read a marker's inline key/value diagnostics; never treat as a dispatch."""
    return dict(re.findall(r'\b([a-z_]+)=([^\s]+)', str(record.get('details', ''))))


def summarize_stasis(records: list[dict]) -> dict:
    """Count template recognition, target evaluation and actual Stasis orders separately."""
    template_gates = Counter()
    target_gates = Counter()
    orders = Counter()
    for record in records:
        event = record['event']
        if event == 'ability' and record.get('stasis_template_gate'):
            template_gates[record['stasis_template_gate']] += 1
        elif event == 'marker' and record.get('kind') == 'stasis_evaluation':
            target_gates[marker_details(record).get('gate', 'unknown')] += 1
        elif event == 'chosen' and record.get('reason') == 'temporary_single_target_control':
            accepted = record.get('accepted')
            if accepted is True:
                orders['accepted'] += 1
            elif accepted is False:
                orders['native_rejected'] += 1
            else:
                orders['unconfirmed'] += 1
    return {'template_gates': dict(sorted(template_gates.items())),
            'target_gates': dict(sorted(target_gates.items())),
            'orders': dict(sorted(orders.items()))}


def summarize_overwatch(accepted_orders: int, resolved_results: list[dict]) -> dict:
    """Count accepted autoplay orders and independently observed stock arm and shot results.

    The caller excludes interrupt frames before resolution. Only an explicit friendly
    scope certifies which side acted at that moment. Friendly results include manual
    actions and reactions triggered by abilities such as Return Fire. Totals alone
    cannot identify a particular patrol or tell which reservation triggered a shot.
    """
    arm_results = 0
    unknown_scope_results = 0
    shot_outcomes = Counter()
    for result in resolved_results:
        ability = str(result.get('ability', '')).casefold()
        is_shot = ability in PATROL.OVERWATCH_SHOTS
        if not is_shot and action_family(ability) != 'overwatch':
            continue
        scope = result.get('source_scope')
        if scope == 'friendly':
            if is_shot:
                shot_outcomes[str(result.get('hit', 'unknown'))] += 1
            else:
                arm_results += 1
        elif scope not in {'visible_enemy', 'unseen_other'}:
            unknown_scope_results += 1
    return {
        'accepted_autoplay_orders': accepted_orders,
        'observed_friendly_arm_results': arm_results,
        'observed_friendly_shot_results': sum(shot_outcomes.values()),
        'friendly_shot_outcomes': dict(sorted(shot_outcomes.items())),
        'unknown_scope_results': unknown_scope_results,
    }


def summarize_grenade_preparation(records: list[dict]) -> dict:
    """A rejected *preview* is not a chosen/engine-rejected grenade."""
    rejected = [r for r in records
                if (r['event'] == 'marker'
                    and r.get('kind') == 'area_revalidation_rejected')]
    reasons = Counter()
    for record in rejected:
        details = marker_details(record)
        reasons[details.get('reason') or details.get('evaluation_reason') or 'unspecified'] += 1
    return {'preview_rejections': len(rejected),
            'reasons': dict(sorted(reasons.items()))}


def summarize_end_turn(records: list[dict]) -> dict:
    """Match real turn tickets; a native false with later evidence is success.

    An unconfirmed marker represents an expired wait, not proof of a native
    rejection. The same ticket may be confirmed later, so do not count both
    as separate failed end-turn submissions.
    """
    relevant = {'end_turn_requested', 'end_turn_confirmed', 'end_turn_unconfirmed'}
    requests = {}
    totals = Counter()
    evidence = Counter()
    for record in records:
        if record['event'] != 'marker' or record.get('kind') not in relevant:
            continue
        kind = record['kind']
        totals[kind] += 1
        details = marker_details(record)
        key = (details.get('player'), details.get('turn'))
        if not all(k is not None and k.lstrip('-').isdigit() for k in key):
            totals['missing_ticket_identity'] += 1
            continue
        if kind == 'end_turn_requested':
            if key in requests and not requests[key]['confirmed']:
                totals['repeat_requests'] += 1
            requests[key] = {'confirmed': False, 'unconfirmed': False,
                             'native_false': details.get('native_return', '').casefold() == 'false'}
        elif key not in requests:
            totals['orphan_' + kind.removeprefix('end_turn_')] += 1
        elif kind == 'end_turn_unconfirmed':
            requests[key]['unconfirmed'] = True
        else:
            if not requests[key]['confirmed']:
                requests[key]['confirmed'] = True
                if requests[key]['native_false']:
                    totals['native_false_confirmed'] += 1
                if requests[key]['unconfirmed']:
                    totals['confirmed_after_timeout'] += 1
                evidence[details.get('evidence') or 'unspecified'] += 1

    totals['unresolved_after_timeout'] = sum(
        ticket['unconfirmed'] and not ticket['confirmed'] for ticket in requests.values())
    totals['pending_without_confirmation'] = sum(
        not ticket['confirmed'] for ticket in requests.values())
    return {
        'requested': totals['end_turn_requested'],
        'confirmed': totals['end_turn_confirmed'],
        'unconfirmed_markers': totals['end_turn_unconfirmed'],
        'native_false_confirmed': totals['native_false_confirmed'],
        'confirmed_after_timeout': totals['confirmed_after_timeout'],
        'unresolved_after_timeout': totals['unresolved_after_timeout'],
        'pending_without_confirmation': totals['pending_without_confirmation'],
        'repeat_requests': totals['repeat_requests'],
        'orphan_confirmed': totals['orphan_confirmed'],
        'orphan_unconfirmed': totals['orphan_unconfirmed'],
        'missing_ticket_identity': totals['missing_ticket_identity'],
        'evidence': dict(sorted(evidence.items())),
    }


def summarize_recording_context(records: list[dict], conflicting: bool = False) -> dict | None:
    """Expose one coherent v89 diagnosis. Never treat another history's index as unread frames."""
    if conflicting:
        return None
    terminals = [r for r in records if r['event'] in {'end', 'recording_context_lost'}]
    if len(terminals) != 1:
        return None
    row = terminals[0]
    missing = {'history_missing', 'recorded_history_missing', 'battle_data_missing', 'frame_unavailable',
               'tentative_interrupt', 'latent_update', 'notification_receded'}
    invalid = {'history_changed', 'start_index_changed', 'start_frame_changed', 'confirmed_frame_changed',
               'history_rewound', 'recorded_battle_missing',
               'battle_id_changed', 'mission_type_changed'}
    status = row.get('context_status')
    final = row.get('context_final')
    allowed = {'invalid': invalid, 'unavailable': missing, 'recovered': {'same_mission'}}
    first = row.get('context_first')
    if (first not in missing | invalid or final not in allowed.get(status, set())
            or (first in invalid and first != final)
            or (row['event'] == 'end') != (status == 'recovered')):
        return None
    indices = ('context_first_valid', 'context_first_cursor', 'context_first_observed',
               'context_last_valid', 'history', 'context_observed')
    if 'context_first_notification' in row:
        indices += ('context_first_notification',)
    if any(type(row.get(key)) is not int or row[key] < -1 for key in indices):
        return None
    if first == 'notification_receded' and (row['context_first_observed'] < 0
            or row.get('context_first_notification', -1) <= row['context_first_observed']):
        return None
    return {'status': status, 'first': row['context_first'], 'final': final,
            **{key.removeprefix('context_'): row[key] if row[key] >= 0 else None for key in indices}}


def recording_context_line(context: dict) -> str:
    """Render the initial and closing boundaries without subtracting unrelated indices."""
    values = {key: value if value is not None else 'unknown' for key, value in context.items()}
    notice = '' if context.get('first_notification') is None else ', notification={first_notification}'
    return ('  Recording context {status}, first={first} (last valid={first_valid}, cursor={first_cursor}, '
            'observed={first_observed}' + notice + '), final={final} (last valid={last_valid}, cursor={history}, '
            'observed={observed}).').format(**values)


def observed_health(records: list[dict], losses: dict) -> tuple[Counter, set]:
    """Return observed HP loss by scope and distinct deaths in a sequence-ordered recording."""
    observed_losses = Counter()
    deaths = set()
    last_units = {}
    for record in DAMAGE.health_samples(records, losses):
        if record['event'] != 'unit' or 'id' not in record:
            continue
        unit = (str(record.get('scope', 'unknown')), record['id'])
        previous = last_units.get(unit)
        if previous:
            if isinstance(previous.get('hp'), (int, float)) and isinstance(record.get('hp'), (int, float)):
                observed_losses[unit[0]] += max(0, previous['hp'] - record['hp'])
            if previous.get('alive') is True and record.get('alive') is False:
                deaths.add(unit)
        last_units[unit] = record
    terminal = sum(DAMAGE.terminal_enemy_losses(records))
    if terminal:
        observed_losses['visible_enemy'] += terminal
    return observed_losses, deaths


def summarize_squad_deaths(records, deaths, observation, conflicting, invalid):
    """Require the selected counter's own uninterrupted recording to prove the same friendly deaths."""
    friendly = {unit for scope, unit in deaths if scope == 'friendly'}
    if observation and not observation['problem'] and not conflicting:
        # The reader saw every sequence from 1 through this boundary in a single file.
        # Deduplication may have kept the same rows from another copy or appended a later attempt.
        through = observation['through']
        if records[0]['seq'] != 1 or records[-1]['seq'] != through:
            local = [row for row in records if 1 <= row['seq'] <= through]
            # Rebuild losses, too. A contradictory delta in the tail can suppress a local death.
            _, local_deaths = observed_health(local, DAMAGE.committed_losses(local, invalid))
            if friendly != {unit for scope, unit in local_deaths if scope == 'friendly'}:
                observation = dict(problem='death_scope_mismatch')
    return EVIDENCE.squad_deaths(len(friendly), observation, conflicting)


def summarize_session(session: str, records: list[dict], conflicting_records: bool = False,
                      invalid_damage_sequences: set | None = None,
                      native_loss: dict | None = None, console: dict | None = None,
                      squad_count: dict | None = None, periodic_through: int = 0,
                      disputed_gaps: tuple | list = (), rejected_radial: dict | None = None,
                      pinions_through: int = 0, disputed_histories: set | None = None) -> dict:
    """Aggregate one session in emission order and attach evidence scoped to its observed portion."""
    records.sort(key=lambda item: item['seq'])
    events = Counter(record['event'] for record in records)
    chosen = [record for record in records if record['event'] == 'chosen']
    accepted = [record for record in chosen if record.get('accepted') is True]
    abilities = Counter(str(record.get('ability', 'unknown')) for record in accepted
                        if record.get('kind') not in {'move', 'explore'})
    families = Counter(action_family(ability) for ability, count in abilities.items()
                       for _ in range(count))
    result_frames = [record for record in records if record['event'] == 'result']
    interrupted = [record for record in result_frames
                   if str(record.get('interruption', '')).casefold() == 'einterruptionstatus_interrupt']
    # Interrupt contexts precede resolution and can carry a default hit enum.
    # Count the resumed/completed context, not that provisional frame, as a roll.
    results = [record for record in result_frames
               if str(record.get('interruption', '')).casefold() != 'einterruptionstatus_interrupt']
    hit_results = Counter(str(record.get('hit', 'unknown')) for record in results)
    known_friendly_ids = {record['id'] for record in records
                          if record['event'] == 'unit' and record.get('scope') == 'friendly'
                          and 'id' in record}
    losses = DAMAGE.committed_losses(records, invalid_damage_sequences or set())
    known_friendly_ids.update(unit for unit, _ in losses)
    known_enemy_ids = {record['id'] for record in records
                       if record['event'] == 'unit' and record.get('scope') == 'visible_enemy'
                       and 'id' in record}

    def source_scope(record):
        explicit = record.get('source_scope')
        if explicit in {'friendly', 'visible_enemy', 'unseen_other'}:
            return explicit
        # Older recorder revisions lack scope fields. Only classify recorded
        # IDs, never assume that redacted source=0 identifies a hostile unit.
        if record.get('source') in known_friendly_ids:
            return 'friendly'
        if record.get('source') in known_enemy_ids:
            return 'visible_enemy'
        return 'unknown'

    results_by_source = {}
    for result in results:
        results_by_source.setdefault(source_scope(result), Counter())[str(result.get('hit', 'unknown'))] += 1
    confirmed_eliminations = set()
    for result in records:
        if result['event'] not in {'result', 'result_target'}:
            continue
        before, after = result.get('target_hp_before'), result.get('target_hp_after')
        target = result.get('target', 0)
        if (not isinstance(before, (int, float)) or not isinstance(after, (int, float))
                or before <= 0 or after > 0 or not isinstance(target, int) or target <= 0):
            continue
        loss = losses.get((target, DAMAGE.index(result.get('history'))))
        if loss and not loss['dead']:
            continue
        scope = 'unknown'
        if target in known_friendly_ids:
            scope = 'friendly'
        elif target in known_enemy_ids:
            scope = 'visible_enemy'
        confirmed_eliminations.add((scope, target))
    observed_losses, deaths = observed_health(records, losses)
    sequences = [record['seq'] for record in records]
    sequence_gaps = sum(max(0, right - left - 1) for left, right in zip(sequences, sequences[1:]))
    details_truncated = SCORING.has_truncated_details(records)
    start = next((record for record in records if record['event'] == 'start'), {})
    ends = [record for record in records if record['event'] == 'end']
    outcome = ends[-1].get('outcome', 'unknown') if ends else 'unknown'
    context = summarize_recording_context(records, conflicting_records)
    recovered_loss = native_loss if not ends and not conflicting_records else None
    if recovered_loss:
        outcome = 'loss'
    failure_evidence = SCORING.objective_failure_evidence(records)
    critical_failures = failure_evidence['critical_failed_objective_ids']
    weak_shots = [record for record in accepted if isinstance(record.get('chance'), (int, float))
                  and 0 <= record['chance'] < 35]
    unsupported = Counter(str(record.get('ability', 'unknown')) for record in records
                          if record['event'] == 'unsupported'
                          or (record['event'] == 'candidate' and record.get('kind') in {'unsupported', 'unhandled'})
                          or (record['event'] == 'ability' and record.get('handler') == 'unhandled'
                              and str(record.get('code', '')).casefold() == 'aa_success'
                              and record.get('input') is True))
    grenade_scans = [record for record in records if record['event'] == 'marker'
                     and record.get('kind') == 'grenade_scan']
    grenade_totals = Counter()
    grenade_reasons = Counter()
    for scan in grenade_scans:
        fields = dict(re.findall(r'\b([a-z_]+)=([^\s]+)', str(scan.get('details', ''))))
        for key in ('available', 'supported', 'evaluated', 'accepted', 'edge_centers',
                    'range', 'visibility', 'visualizer', 'trajectory', 'blast', 'targets', 'score', 'unsupported',
                    'single_opportunities', 'single_rejected'):
            if fields.get(key, '').isdecimal():
                grenade_totals[key] += int(fields[key])
        for key in ('range_reason', 'blast_reason'):
            reason = fields.get(key)
            if reason and reason != 'none':
                grenade_reasons[reason] += 1
    grenade_preparation = summarize_grenade_preparation(records)
    end_turn = summarize_end_turn(records)
    warnings = []
    if end_turn['unresolved_after_timeout']:
        warnings.append(
            f"{end_turn['unresolved_after_timeout']} end-turn request(s) timed out without later confirmation; "
            "this is not proof of a native rejection.")
    if end_turn['orphan_confirmed'] or end_turn['orphan_unconfirmed']:
        warnings.append('End-turn evidence without a matching recorded request; report may be incomplete.')
    if conflicting_records:
        warnings.append('Objective failure observations cannot be verified because recording records conflict.')
    elif critical_failures:
        warnings.append('A verified native critical objective failed, regardless of mission points.')
    if not conflicting_records and failure_evidence['unclassified_failed_objective_ids']:
        warnings.append('A failed objective was observed, but its criticality is unverified.')
    if not start:
        warnings.append('Recording starts mid-session; the start record is missing.')
    if recovered_loss:
        warnings.append('No end record; the native Legacy log confirms defeat. Recording coverage remains incomplete.')
    elif not ends:
        warnings.append('No end record; mission outcome is unknown and the recording may be incomplete.')
    elif str(outcome).casefold() not in {'win', 'loss'}:
        warnings.append('The recorder ended without a confirmed native mission result; outcome remains unknown.')
    if sequence_gaps:
        warnings.append(f'{sequence_gaps} sequence numbers missing; observations are incomplete.')
    if details_truncated:
        warnings.append('Recorder reached its configured record limit; action and scoring details are incomplete.')
    if events['recording_context_lost']:
        warnings.append('Recording context was lost; recorded actions and score coverage may be incomplete.'
                        if recovered_loss else
                        'Recording context was lost; no later battle result may be attributed to this session.')
    if ends and isinstance(ends[-1].get('history_pending'), int) and ends[-1]['history_pending'] > 0:
        warnings.append(f"{ends[-1]['history_pending']} history frames remain unrecorded; action results are incomplete.")
    patrol_issue = None
    if conflicting_records:
        patrol_issue = 'conflicting_records'
    elif sequence_gaps:
        patrol_issue = 'sequence_gaps'
    elif details_truncated:
        patrol_issue = 'record_limit'
    clocks = EVIDENCE.decision_clocks(records, PATROL)
    invalid = invalid_damage_sequences or set()
    order_issue = 'malformed_record' if invalid and not conflicting_records else patrol_issue
    timed = list(EVIDENCE.order_records(records, clocks))
    # Orders and patrols share one pre-decision clock and the same reserve
    # intervals. Hunker and ordinary actions keep their own turn boundaries.
    reserves = PATROL.collect_evidence(timed, reserves=True)
    overwatch = ORDERS.summarize_orders(timed, PATROL, order_issue, reserves)
    net_hp = EVIDENCE.additional_hp(records, losses, clocks, DAMAGE, invalid)
    psi_coverage = [reason for present, reason in (
        (sequence_gaps, 'sequence_gap'), (details_truncated, 'record_limit'),
        (ends and ends[-1].get('history_pending', 0), 'pending_history'),
        (not ends, 'missing_end'), (events['recording_context_lost'], 'recording_context_lost'),
    ) if present]
    return {
        'session': session,
        'mission': start.get('mission', 'unknown'),
        'difficulty': start.get('difficulty', 'unknown'),
        'outcome': outcome,
        **({'outcome_evidence': recovered_loss} if recovered_loss else {}),
        **({'recording_context': context} if context else {}),
        'details_truncated': details_truncated,
        'critical_objective_failed': None if conflicting_records else bool(critical_failures),
        'objective_failure_evidence_status': 'conflicting_records' if conflicting_records else 'recorded',
        **failure_evidence,
        'events': dict(sorted(events.items())),
        'accepted_actions': len(accepted),
        'rejected_actions': sum(record.get('accepted') is False for record in chosen),
        'abilities': dict(sorted(abilities.items())),
        'action_families': dict(sorted(families.items())),
        'overwatch_observations': summarize_overwatch(families['overwatch'], results),
        'overwatch_orders': overwatch,
        'decision_evidence': EVIDENCE.summarize(records, clocks, console or {}, PATROL, overwatch, invalid, net_hp),
        'hunker_down': HUNKER.summarize_orders(
            records, PATROL, ORDERS, 'malformed_record' if invalid_damage_sequences and not conflicting_records else patrol_issue),
        'patrol_overwatch': PATROL.summarize_windows(records, order_issue, reserves),
        'moves': sum(record.get('kind') in {'move', 'explore'} for record in accepted),
        'hit_results': dict(sorted(hit_results.items())),
        'hit_results_by_source': {scope: dict(sorted(counts.items()))
                                  for scope, counts in sorted(results_by_source.items())},
        'interrupted_result_frames': len(interrupted) + events['interrupted'],
        'recorded_misses': sum(count for hit, count in hit_results.items()
                               if hit.casefold() in {'miss', 'ehit_miss'}),
        'recorded_misses_by_source': {
            scope: sum(count for hit, count in counts.items() if hit.casefold() in {'miss', 'ehit_miss'})
            for scope, counts in sorted(results_by_source.items())},
        'visibility_loss_events': events['visibility_lost'],
        'observed_hp_loss': dict(sorted(observed_losses.items())),
        **({'committed_unit_losses': list(losses.values())} if losses else {}),
        'unattributed_damage': DAMAGE.summarize_damage(
            records, sequence_gaps, details_truncated, invalid_damage_sequences or set(),
            periodic_through, disputed_gaps, rejected_radial, pinions_through, disputed_histories or ()),
        'psi_bomb': PSI_BOMB.summarize_marks(records, DAMAGE.native_damage_frames,
                                             invalid_damage_sequences or set(), psi_coverage),
        'observed_deaths': dict(sorted(Counter(scope for scope, _ in deaths).items())),
        'confirmed_target_eliminations': dict(sorted(Counter(scope for scope, _ in confirmed_eliminations).items())),
        'low_chance_actions': weak_shots,
        'unsupported_abilities': dict(sorted(unsupported.items())),
        'stasis_diagnostics': summarize_stasis(records),
        'grenade_diagnostics': {'scans': len(grenade_scans), 'totals': dict(sorted(grenade_totals.items())),
                                'reason_observations': dict(sorted(grenade_reasons.items()))},
        'grenade_preparation': grenade_preparation,
        'end_turn_diagnostics': end_turn,
        'warnings': warnings,
        'records': records,
        'squad_deaths': summarize_squad_deaths(records, deaths, squad_count, conflicting_records, invalid),
    }


def terminal_boundary(message, ruleset, cursor):
    """Carry one file's continuous prefix only into the closing state of its own tactical ruleset."""
    state = NATIVE_OUTCOME.RULESET_STATE.fullmatch(message)
    if not state:
        return None, None
    if state[2] == 'EndTacticalGame':
        return None, cursor if state[1] == ruleset else None
    return state[1], None


def closes_recording(cursor, row):
    """Check the final sequence before continuous_record clears its cursor on an end event."""
    return bool(cursor and row['event'] == 'end' and cursor[0] == row['session']
                and type(row['v']) is int and type(row['seq']) is int and row['seq'] == cursor[1] + 1
                and (type(row.get('decision')) is int or (not cursor[2] and 'decision' not in row)))


def analyze_logs(logs: list[tuple[str, str]]) -> dict:
    """Parse and deduplicate recordings, then derive each session's evidence and score."""
    sessions = {}
    malformed = []
    seen = {}
    conflicting_sessions = set()
    invalid_damage_sequences = {}
    broken_after = defaultdict(set)
    duplicate_count = 0
    record_count = 0
    native_losses = {}
    console = defaultdict(dict)
    squad_counts = {}
    periodic_through = defaultdict(int)
    pinions_through = defaultdict(int)
    disputed_gaps = defaultdict(list)
    disputed_histories = defaultdict(set)
    rejected_radial = defaultdict(dict)
    complete_ends = {}
    enemy_through = defaultdict(int)
    for filename, content in logs:
        preceding = {}
        cursor = closing = ruleset = None
        loss_reader = NATIVE_OUTCOME.LegacyLossReader(filename)
        trace_reader = EVIDENCE.TraceReader(filename, NATIVE_OUTCOME, console)
        death_reader = EVIDENCE.SquadDeathReader(filename, NATIVE_OUTCOME, squad_counts)
        for number, line in enumerate(content.splitlines(), 1):
            try:
                record = parse_record(line)
            except ValueError as error:
                cursor = closing = None
                loss_reader.discard_attempt()
                trace_reader.reset()
                death_reader.finish('invalid_record')
                malformed.append({'file': filename, 'line': number, 'reason': str(error)})
                session = damaged_record_session(line)
                if session is not None:
                    invalid_damage_sequences.setdefault(session, set()).add(None)
                    if session in preceding:
                        broken_after[session].add(preceding[session])
                continue
            if record is None:
                native = NATIVE_OUTCOME.NATIVE_LINE.fullmatch(line)
                if native and EVIDENCE.attempt_boundary(native[1], NATIVE_OUTCOME):
                    ruleset, closing = terminal_boundary(native[1], ruleset, cursor)
                    cursor = None
                loss_reader.observe_native(line, number)
                trace_reader.observe_native(line, number)
                death_reader.observe_native(line, number)
                continue
            # Only the terminal HP comparison can span EndTacticalGame.
            # Regular evidence readers retain their original attempt boundaries.
            if closes_recording(closing or cursor, record) and complete_ends.get(record['session']) != -1:
                complete_ends[record['session']] = record['seq']
            if closing:
                closing = None if record['event'] == 'start' else EVIDENCE.continuous_record(closing, record)
            # Before deduplication, prove that one physical file spans start through this tick.
            # A matching prefix in a backup cannot extend or shorten a complete copy.
            cursor = EVIDENCE.continuous_record(cursor, record)
            if cursor and enemy_through[cursor[0]] >= 0:
                enemy_through[cursor[0]] = max(enemy_through[cursor[0]], cursor[1])
            if cursor and record['event'] == 'damage_result' and record.get('damage_context') == 'effect_tick':
                session, seq, _ = cursor
                periodic_through[session] = max(periodic_through[session], seq)
            # Require one physical copy from mission start through the later field
            # report. Two matching fragments cannot jointly prove a resolution.
            if cursor and record['event'] == 'pinions_field' and record.get('phase') == 'resolved':
                session, seq, _ = cursor
                if pinions_through[session] >= 0:
                    pinions_through[session] = max(pinions_through[session], seq)
            loss_reader.observe_record(record, number)
            trace_reader.observe_record(record)
            death_reader.observe_record(record)
            record_count += 1
            if record_count > MAX_RECORDS:
                hint = ('Select one log with --log-entry PATH if it fits the limit.'
                        if len(logs) > 1 else 'Use a smaller recording.')
                raise ValueError(f'Recording exceeds the analysis record limit. '
                                 f'Reached {record_count} APXREC records before deduplication, '
                                 f'limit {MAX_RECORDS}. {hint}')
            preceding[record['session']] = record['seq']
            key = (record['session'], record['seq'])
            if key in seen:
                duplicate_count += 1
                # Python equates True, 1 and 1.0. Never let the input order of
                # conflicting typed copies decide whether a field link is valid.
                typed_conflict = seen[key] == record and any(type(value) is not type(seen[key][field])
                                                             for field, value in record.items())
                if typed_conflict:
                    pinions_through[record['session']] = -1
                    complete_ends[record['session']] = -1
                    enemy_through[record['session']] = -1
                # Another sequence can repeat a disputed outcome. Keep only the
                # affected histories as vetoes for optional frame observations.
                if typed_conflict or seen[key] != record:
                    for candidate in (seen[key], record):
                        if history := DAMAGE.index(candidate.get('history')):
                            disputed_histories[record['session']].add(history)
                # Numeric equality alone would let the first file decide whether an ID is an integer.
                if seen[key] != record or (record['event'] == DAMAGE.NATIVE_DAMAGE_EVENT
                                           and record.get('damage_context') == 'area_damage'
                                           and record.get('environment_link') == 'no_unit_event'
                                           and not DAMAGE.same_radial_trace(seen[key], record)):
                    # A late gap may refer to a frame before this conflicting sequence.
                    # Keep both versions solely as possible reasons to withhold an inference.
                    for candidate in (seen[key], record):
                        if candidate['event'] in ('patrol_history_gap', 'damage_history_gap'):
                            disputed_gaps[record['session']].append(candidate)
                        elif candidate['event'] == DAMAGE.NATIVE_DAMAGE_EVENT:
                            DAMAGE.note_rejected_radial(rejected_radial[record['session']], candidate)
                    conflicting_sessions.add(record['session'])
                    invalid_damage_sequences.setdefault(record['session'], set()).add(record['seq'])
                    malformed.append({'file': filename, 'line': number,
                                      'reason': 'conflicting record with same session and sequence'})
                continue
            seen[key] = record.copy()
            record['log_file'] = filename
            record['log_line'] = number
            sessions.setdefault(record['session'], []).append(record)
        trace_reader.finish_interval()
        death_reader.finish()
        for session, evidence in loss_reader.losses.items():
            native_losses.setdefault(session, evidence)
    native_profiles = SCORING.native_rule_snapshots(logs)
    comparison_profile = SCORING.load_profile()
    summaries = []
    upgrade_fragments = {}
    for name, records in sorted(sessions.items()):
        if name.startswith(LEGACY_UPGRADES.SESSION_PREFIX):
            upgrade_fragments[name] = records
            continue
        summary = summarize_session(name, records, name in conflicting_sessions,
                                    invalid_damage_sequences.get(name), native_losses.get(name), console.get(name),
                                    squad_counts.get(name), periodic_through[name], disputed_gaps.get(name, ()),
                                    rejected_radial.get(name), pinions_through[name], disputed_histories.get(name))
        finish = None
        if complete_ends.get(name) == records[-1]['seq']:
            DAMAGE.attach_terminal_health(records, summary)
            if summary['unattributed_damage']['coverage']['status'] == 'recorded_portion':
                finish = DAMAGE.terminal_finish(records, summary.get('recording_context'))
        if not invalid_damage_sequences.get(name):
            DAMAGE.attach_enemy_health(records, summary['unattributed_damage'], enemy_through[name], finish,
                                       summary.get('overwatch_orders', {}).get('orders', ()),
                                       summary['decision_evidence']['decisions'])
        availability = AVAILABILITY.summarize(records, invalid_damage_sequences.get(name, set()),
                                              broken_after.get(name, set()))
        if availability is not None:
            summary['ability_availability'] = availability
        equipment = EQUIPMENT.summarize(records, summary['decision_evidence']['decisions'], AVAILABILITY,
                                        invalid_damage_sequences.get(name, set()), broken_after.get(name, set()))
        if equipment is not None:
            summary['equipment_evidence'] = equipment
        summary['game_scoring'] = SCORING.score_session(
            records, SCORING.native_rules_for_session(records, native_profiles), comparison_profile)
        summary['attempt_verdict'] = SCORING.assess_attempt(
            records, summary['outcome'], summary['game_scoring'], name in conflicting_sessions)
        # Point value is always present per mission, but the status says
        # whether that value is a final score or only a provisional reading.
        verdict = summary['attempt_verdict']
        value = verdict['score'] if verdict['score'] is not None else verdict['observed_score']
        summary['mission_points'] = {
            'value': value, 'confirmed': verdict['score'] is not None,
            'source': verdict['score_source'], 'status': verdict['score_status'],
        }
        summaries.append(summary)
    return {
        'format_version': 1,
        'input_logs': [name for name, _ in logs],
        'record_count': len(seen),
        'duplicate_records': duplicate_count,
        'malformed_records': malformed,
        'sessions': summaries,
        'legacy_upgrades': LEGACY_UPGRADES.summarize_legacy_upgrades(upgrade_fragments, invalid_damage_sequences),
        'native_scoring_profiles': native_profiles,
        'attempt_criterion': SCORING.ATTEMPT_CRITERION,
        'limitations': [
            'Observed HP losses are changes between snapshots, not a complete damage ledger.',
            'Enemy snapshots contain only player-visible contacts; disappearance is not a confirmed kill.',
            'Candidate scores describe planner preferences, not proven reasons for victory or defeat.',
            'Missing logs or end markers do not establish a mission result.',
            'Accepted actions are autoplay submissions; result records include friendly reactions and incoming actions too.',
            'Friendly Overwatch arm and shot results can include manual actions and other stock reaction triggers.',
            'Result hit enums include non-attack abilities; they are not a weapon accuracy percentage.',
            'Comparison points use one game-derived profile with explicit conventions; missing components prevent a final total.',
            'Native score snapshots are authoritative observations; initialization MaxScore is not earned score.',
            'Attempt acceptance uses the recorded terminal mission contribution; later debrief awards are not reconstructed.',
        ],
    }


def human_summary(report: dict) -> str:
    """Render mission, damage and scoring evidence for the command-line report."""
    lines = [f"APXREC records: {report['record_count']}; sessions: {len(report['sessions'])}"]
    if scope := report.get('input_scope'):
        names = ', '.join(repr(name) for name in report['input_logs'])
        lines.append(f"Input logs ({scope['mode']}) {names}")
        if scope['omitted_logs']:
            lines.append(f"Other logs excluded by selection: {scope['omitted_logs']}. "
                         "Only sessions and evidence in the selected log are included.")
    for session in report['sessions']:
        points = session['mission_points']
        if points['value'] is None:
            points_label = 'unknown (not recorded)'
        elif points['confirmed']:
            points_label = f"{points['value']:+d} (confirmed, {points['source']})"
        else:
            points_label = f"{points['value']:+d} (provisional, {points['status']}, {points['source']})"
        lines.append(f"Session {session['session']}: mission={session['mission']}, "
                     f"difficulty={session['difficulty']}, outcome={session['outcome']}, "
                     f"mission points={points_label}")
        if context := session.get('recording_context'):
            lines.append(recording_context_line(context))
        if evidence := session.get('outcome_evidence'):
            lines.append(f"  Native Legacy defeat evidence: {evidence['log_file']}, "
                         f"tactical end line {evidence['tactical_end_line']}, failure line {evidence['failure_line']}.")
        if session['objective_failure_evidence_status'] == 'conflicting_records':
            lines.append('  Objective failure evidence is unverified because recording records conflict.')
        elif session['critical_objective_failed']:
            lines.append('  CRITICAL OBJECTIVE FAILURE: '
                         + ', '.join(session['critical_failed_objective_ids'])
                         + '; any positive or provisional points cannot pass.')
        if (session['objective_failure_evidence_status'] != 'conflicting_records'
                and session['unclassified_failed_objective_ids']):
            lines.append('  Objective failure observed (criticality unverified): '
                         + ', '.join(session['unclassified_failed_objective_ids']))
        lines.append(f"  Accepted actions={session['accepted_actions']}, moves={session['moves']}, "
                     f"recorded misses={session['recorded_misses']}")
        if session['recorded_misses_by_source']:
            lines.append('  Misses by source: ' + ', '.join(
                f'{scope}={count}' for scope, count in session['recorded_misses_by_source'].items()))
        if session.get('committed_unit_losses'):
            lines.append(f"  Observed squad HP loss={session['observed_hp_loss'].get('friendly', 0)}, "
                         f"deaths={session['observed_deaths'].get('friendly', 0)}")
        if squad_deaths := session.get('squad_deaths'):
            lines.append(EVIDENCE.squad_death_line(squad_deaths))
        lines.extend(DAMAGE.damage_summary_lines(session['unattributed_damage']))
        lines.extend(EVIDENCE.summary_lines(session['decision_evidence']))
        lines.extend(PSI_BOMB.summary_lines(session.get('psi_bomb', [])))
        families = session['action_families']
        lines.append('  ' + ', '.join(f'{name}={families.get(name, 0)}'
                                     for name in ['overwatch', 'hunker', 'grenade', 'reload', 'support', 'evacuation']))
        overwatch = session['overwatch_observations']
        if any(overwatch.values()):
            lines.append(
                f"  Observed Overwatch autoplay orders={overwatch['accepted_autoplay_orders']}, "
                f"friendly arm results={overwatch['observed_friendly_arm_results']}, "
                f"friendly shot results={overwatch['observed_friendly_shot_results']}, "
                f"results with unknown source scope={overwatch['unknown_scope_results']}")
            if overwatch['friendly_shot_outcomes']:
                lines.append('  Friendly Overwatch shot outcomes include ' + ', '.join(
                    f'{outcome}={count}' for outcome, count in overwatch['friendly_shot_outcomes'].items()))
        lines.extend(ORDERS.summary_lines(session['overwatch_orders']))
        lines.extend(HUNKER.summary_lines(session['hunker_down']))
        for window in session['patrol_overwatch']['windows']:
            lines.append(f"  Patrol Overwatch group={window['group']}, turn={window['turn']} "
                         f"{window['kind']} {window['outcome']}, shooters observed on patrol="
                         f"{len(window['fired_at_patrol'])}/{len(window['armed'])}")
        if session['unsupported_abilities']:
            lines.append('  Recorded unsupported abilities: ' + ', '.join(session['unsupported_abilities']))
        if 'ability_availability' in session:
            availability = session['ability_availability']
            lines.append(f"  Ability updates complete={availability['complete_updates']}, "
                         f"gaps={sum(availability['gaps'].values())}, "
                         f"units with a confirmed list={len(availability['latest'])}")
        if 'equipment_evidence' in session:
            lines.extend(EQUIPMENT.summary_lines(session['equipment_evidence']))
            start = next((r for r in session['records'] if r['event'] == 'start'), {})
            if start.get('revision') in EQUIPMENT.GRENADE_REVISIONS:
                lines.extend(EQUIPMENT.grenade_lines(session['equipment_evidence']))
        stasis = session['stasis_diagnostics']
        for stage, counts in stasis.items():
            if counts:
                lines.append('  Stasis ' + stage.replace('_', ' ') + ' ' + ', '.join(
                    f'{result}={count}' for result, count in counts.items()))
        if session['grenade_diagnostics']['scans']:
            totals = session['grenade_diagnostics']['totals']
            lines.append('  Grenade scan checks: ' + ', '.join(
                f'{key}={totals.get(key, 0)}' for key in ('supported', 'evaluated', 'accepted', 'range', 'trajectory', 'blast')))
        preparation = session['grenade_preparation']
        if preparation['preview_rejections']:
            lines.append(f"  Grenade preparation rejected before dispatch={preparation['preview_rejections']}; "
                         "reasons=" + ', '.join(f"{reason}:{count}" for reason, count in preparation['reasons'].items()))
        turns = session['end_turn_diagnostics']
        if turns['requested'] or turns['confirmed'] or turns['unconfirmed_markers']:
            lines.append(f"  End turns: requested={turns['requested']}, confirmed={turns['confirmed']}, "
                         f"timeout markers={turns['unconfirmed_markers']}, "
                         f"late confirmations={turns['confirmed_after_timeout']}, "
                         f"unresolved={turns['unresolved_after_timeout']}, "
                         f"native false but confirmed={turns['native_false_confirmed']}.")
        scoring = session['game_scoring']
        official = scoring['official']
        verdict = session['attempt_verdict']
        if official['status'] == 'observed_native':
            lines.append(f"  Observed native cumulative score={official['cumulative_score']}, "
                         f"recording delta={official['recording_delta']}; later end awards may be pending.")
        elif official['status'] == 'observed_native_rollup':
            if verdict['score_complete']:
                lines.append(f"  Confirmed native final mission score="
                             f"{official['terminal_rollup']['mission_points']} (CMPT_TotalScore, drained tactical end).")
            else:
                lines.append('  Native total rollup observed; final mission-score evidence is unconfirmed.')
        elif official['status'] == 'conflicting_native_rollup':
            lines.append('  Conflicting terminal native score rollups; final score unavailable.')
        else:
            lines.append('  Native earned score was not recorded.')
        live_v3 = scoring.get('runtime_observed_v3', {})
        if live_v3.get('status') == 'partial':
            lines.append(
                f"  Runtime observed v3 ({live_v3['profile_id']}): PARTIAL; "
                f"observed subtotal={live_v3['observed_subtotal']}; "
                f"rate_source={live_v3['rate_source']}; "
                f"native_parity_proven={live_v3['native_parity_proven']}; "
                f"event_coverage_proven={live_v3['event_coverage_proven']}; "
                "not an official final mission score.")
            if live_v3['missing_evidence']:
                lines.append('  Runtime v3 uncertified: ' + ', '.join(live_v3['missing_evidence']))
        comparison = scoring['comparison']
        if comparison['observed_subtotal'] is not None:
            lines.append(f"  Comparison ({comparison['profile_id']}): {comparison['status']}, "
                         f"observed subtotal={comparison['observed_subtotal']}, total={comparison['total']}")
        else:
            lines.append(f"  Comparison ({comparison['profile_id']}): {comparison['status']}; "
                         'no award components could be reconstructed, total unavailable.')
        if comparison['missing_components']:
            lines.append('  Comparison incomplete: ' + ', '.join(comparison['missing_components']))
        lines.append(f"  Attempt assessment (autoplay, victory and mission score > 0): {verdict['status'].upper()}; "
                     f"score={verdict['score']}, source={verdict['score_source']}, "
                     f"score status={verdict['score_status']}. {verdict['explanation']}")
        if 'interruption' in verdict:
            stop = verdict['interruption']
            lines.append(f"  Control evidence at turn={stop['turn']}, decision={stop['decision']}, history={stop['history']}, "
                         f"seq={stop['seq']}, details={stop['details']}. "
                         f"Victory and points alone={verdict['score_verdict']['status'].upper()}.")
        if verdict['score'] is None and verdict['observed_score'] is not None:
            lines.append(f"  Provisional observed mission points={verdict['observed_score']}; not a final acceptance score.")
        for warning in session['warnings']:
            lines.append('  Warning: ' + warning)
    lines.extend(LEGACY_UPGRADES.upgrade_summary_lines(report.get('legacy_upgrades', [])))
    if report['malformed_records']:
        lines.append(f"Warning: {len(report['malformed_records'])} malformed/conflicting records.")
    if not report['sessions'] and not report.get('legacy_upgrades'):
        lines.append('No APXREC mission recording found. Enable recording and use a newly compiled mod.')
    lines.append('This is an observation summary, not a replay or proof of tactical correctness.')
    return '\n'.join(lines)


def main() -> int:
    """Parse CLI options, report analysis errors, and preserve the exit contract."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path, help='Standalone .log file or ZIP created by collect-mission-recording.ps1')
    parser.add_argument('--json', type=Path, help='Write detailed JSON report (refuses an existing file)')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--launch-only', action='store_true',
                           help='Analyze only Logs/Launch.log inside a report ZIP (all its sessions)')
    selection.add_argument('--log-entry', action='append', metavar='PATH',
                           help='Analyze all sessions in one exact ZIP path, e.g. Logs/Launch-backup.log. '
                                'All ZIP entries still count toward size limits.')
    args = parser.parse_args()
    if args.log_entry and len(args.log_entry) > 1:
        parser.error('Choose exactly one --log-entry.')
    try:
        logs, scope = read_input(args.input, args.launch_only, args.log_entry[0] if args.log_entry else None)
        report = analyze_logs(logs)
        report['input_scope'] = scope
        if args.json:
            with args.json.open('x', encoding='utf-8') as output:
                json.dump(report, output, ensure_ascii=False, indent=2)
                output.write('\n')
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        parser.error(str(error))
    print(human_summary(report))
    return 0 if report['sessions'] or report['legacy_upgrades'] else 1


if __name__ == '__main__':
    sys.exit(main())
