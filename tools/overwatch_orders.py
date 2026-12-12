"""Reconcile accepted Overwatch orders with the recording's native player turns.

The CLI passes its already loaded patrol_overwatch module. Both reports use the
same stock names, history cursor, control boundaries and validated reserve roster.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from operator import itemgetter
import re


def read_orders(records, patrol, stances=None):
    """Freeze each accepted order with its last pre-submission clock and friendly AP.

    Unit rows are change-only snapshots. Never carry AP across a new player turn,
    loss of control, or another accepted command for the same actor. A result's
    decision number is its emission context and cannot identify the original order.
    """
    tracked = patrol.OVERWATCH_STANCES if stances is None else stances
    turn = history = -1
    available = {}
    manual = False
    orders = []
    for row in records:
        event = row['event']
        if event == 'phase':
            current = patrol.native_index(row.get('turn'))
            if turn != current:
                available.clear()
            turn, history = current, patrol.native_index(row.get('history'))
            if row.get('phase') in ('autoplay', 'decision'):
                manual = False
        if patrol.is_pause(row):
            available.clear()
            manual = True
        if event == 'unit' and row.get('scope') == 'friendly':
            unit = patrol.native_index(row.get('id'))
            if unit > 0 and not manual and row.get('turn', turn) == turn:
                available[unit] = patrol.native_index(row.get('ap'))
        if event == 'result' and row.get('turn') == turn:
            history = max(history, patrol.native_index(row.get('history')))
        if event != 'chosen' or row.get('accepted') is not True:
            continue
        actor = patrol.native_index(row.get('unit'))
        prior = available.pop(actor, -1)
        ability = str(row.get('ability', '')).casefold()
        if row.get('kind') in ('move', 'explore') or ability not in tracked:
            continue
        order_turn = patrol.native_index(row.get('turn', turn))
        ap = patrol.native_index(row.get('ap_before', prior if order_turn == turn else -1))
        anchor = patrol.native_index(row.get('history', history if order_turn == turn else -1))
        orders.append(dict(seq=row['seq'], decision=row.get('decision'), unit=actor, turn=order_turn,
                           history=anchor, ability=ability, ap_before=ap if ap >= 0 else None,
                           full_ap=ap >= 2 if ap >= 0 else None, manual_phase=manual))
    return orders


def confirmed_waits(records, patrol, evidence):
    """Index complete squad waits by turn. Count distinct turns per patrol.

    The planner caps its counter at three. Also count observed turns so a
    repeated value of three never excuses a fourth wait. An opener, setup
    marker or a different soldier's reserve cannot qualify the current order.
    """
    counts = defaultdict(set)
    windows = defaultdict(list)
    for row in records:
        if row['event'] == 'marker' and row.get('kind') == 'patrol_ambush_wait_confirmed':
            fields = dict(re.findall(r'\b(group|turn|completed)=([0-9]{1,10})(?=\s|$)', str(row.get('details', ''))))
            if len(fields) == 3:
                counts[int(fields['group']), int(fields['turn'])].add(int(fields['completed']))
        if row['event'] == 'patrol_window' and str(row.get('kind', '')).casefold() == 'wait':
            group, turn = patrol.native_index(row.get('group')), patrol.native_index(row.get('turn'))
            if group > 0 and turn >= 0:
                windows[group, turn].append(row)
    result = {}
    elapsed = Counter()
    for (group, turn), rows in sorted(windows.items()):
        elapsed[group] += 1
        completed = counts[group, turn]
        if len(rows) != 1 or len(completed) != 1:
            continue
        window = rows[0]
        number = next(iter(completed))
        # A partial log may start on the third wait. An identical capped
        # counter on a subsequent turn cannot renew that allowance.
        elapsed[group] = max(elapsed[group], number)
        roster = patrol.roster_ids(window.get('armed'))
        history = patrol.native_index(window.get('history'))
        if (window.get('complete') is not True or not roster or history < 0
                or not elapsed[group] <= number <= 3):
            continue
        end, _, _ = patrol.window_boundary(window, None, evidence)
        if (end is not None and history > end) or 0 <= evidence.terminal_cursor < history:
            continue
        for actor in roster:
            key = turn, actor
            result[key] = None if key in result else dict(group=group, number=number, history=history)
    return result


def index_frames(records, patrol):
    """Separate actual friendly results from proposals, interrupts and other sides.

    Keep undated or unattributed results as uncertainty, scoped to whichever
    actor and turn are available. Native order is authoritative for delayed rows.
    """
    frames = defaultdict(list)
    uncertain = set()
    friendly = []
    tracked = patrol.OVERWATCH_SHOTS | patrol.OVERWATCH_STANCES
    for row in records:
        if row['event'] != 'result' or str(row.get('interruption', '')).casefold() == 'einterruptionstatus_interrupt':
            continue
        ability = str(row.get('ability', '')).casefold()
        scope = row.get('source_scope')
        if scope in ('visible_enemy', 'unseen_other') or ability not in tracked:
            continue
        turn = patrol.native_index(row.get('turn'))
        unit = patrol.native_index(row.get('source'))
        history = patrol.native_index(row.get('history'))
        if scope == 'friendly':
            friendly.append(row)
        if history < 0 or turn < 0 or unit <= 0 or scope != 'friendly':
            uncertain.add((turn, unit if unit > 0 else -1))
        else:
            frames[turn, unit].append((history, row['seq'], row))
    for group in frames.values():
        group.sort(key=itemgetter(0, 1))
    return frames, uncertain, friendly


def order_frames(rows, start, end):
    """Select the actor's native results in (start, end], bounded by the next order."""
    first = bisect_right(rows, start, key=itemgetter(0))
    last = len(rows) if end is None else bisect_right(rows, end, key=itemgetter(0))
    return rows[first:last]


def matched_results(order, frames, patrol):
    """Match one completed stance and subsequent shots paid from the same reserve.

    A second activation ends the association. Return Fire does not consume this
    reservation. A shot with unknown payment cannot establish an unused order.
    """
    arm = None
    shots = []
    issue = None
    pistol = order['ability'] == 'pistoloverwatch'
    for history, _, row in frames:
        ability = str(row['ability']).casefold()
        if ability in patrol.OVERWATCH_STANCES:
            if arm is not None:
                issue = 'rearmed'
                break
            if (ability != order['ability'] or row.get('target', order['unit']) != order['unit']
                    or str(row.get('hit', '')).casefold() not in ('ehit_success', 'success')):
                return None, [], 'ambiguous_arm'
            arm = row
            continue
        if row.get('ow_reserve') == 'other':
            continue
        if (ability == 'pistoloverwatchshot') != pistol:
            continue
        if arm is None or history <= arm['history']:
            return None, [], 'shot_before_arm'
        if row.get('ow_reserve') != 'spent':
            issue = 'unknown_reserve'
            continue
        shots.append(dict(seq=row['seq'], history=history, ability=ability, target=row.get('target'),
                          chance=row.get('chance'), hit=row.get('hit', 'unknown'),
                          miss=str(row.get('hit', '')).casefold() in ('ehit_miss', 'miss')))
    return arm, shots, issue


def reconcile(order, next_history, rows, evidence, uncertainty, patrol, issue):
    """Resolve one order against the observed turn, retaining reasons for unknowns.

    A positive shot before a pause or gap stands. Absence needs an uninterrupted
    completed turn or a fully drained tactical end. A new order in the same turn
    cannot retroactively close an earlier one as unused.
    """
    turn, unit, start = order['turn'], order['unit'], order['history']
    if unit <= 0 or turn < 0 or start < 0 or order['manual_phase']:
        return None, [], 'missing_order_context'
    end, boundary, unlocated = patrol.window_boundary(order, None, evidence)
    if next_history is not None and (end is None or next_history <= end):
        end, boundary = next_history, 'new_order'
    gap = bisect_right(evidence.gaps, start, key=itemgetter(1))
    if gap < len(evidence.gaps) and (end is None or evidence.gaps[gap][0] <= end):
        end, boundary = evidence.gaps[gap][0] - 1, 'missing_history'
    arm, shots, reason = matched_results(order, order_frames(rows, start, end), patrol)
    if issue or unlocated:
        return None, [], issue or 'undated_pause'
    if any((t, u) in uncertainty for t in (turn, -1) for u in (unit, -1)):
        return None, [], 'ambiguous_result_context'
    if shots:
        return arm, shots, None
    if reason or boundary:
        return arm, [], reason or boundary
    if arm is None:
        return None, [], 'arm_unconfirmed'
    if end is None:
        return arm, [], 'turn_not_drained'
    return arm, [], None


def unmatched_results(friendly, assigned, evidence, patrol):
    """Expose unpaired friendly events separately, including the last observed control mode."""
    unmatched = {'arms': [], 'shots': []}
    for row in friendly:
        if row['seq'] in assigned:
            continue
        history = patrol.native_index(row.get('history'))
        # At the result frame the player may already have handed control back.
        index = bisect_left(evidence.controls, history, key=itemgetter(0))
        mode = evidence.controls[index - 1][2] if index else 'unknown'
        kind = 'arms' if str(row['ability']).casefold() in patrol.OVERWATCH_STANCES else 'shots'
        unmatched[kind].append({key: row.get(key) for key in
                                ('seq', 'source', 'turn', 'history', 'ability', 'ow_reserve', 'hit')}
                               | {'observed_phase': mode})
    return unmatched


def order_counts(orders):
    """Partition accepted orders and show the two-AP subset outside verified waits."""
    unused = [order for order in orders if order['status'] == 'no_reaction']
    review = [order for order in unused if not order['ambush_wait']]
    counts = Counter(order['status'] for order in orders)
    return dict(accepted=len(orders), fired=counts['fired'], no_reaction=len(unused),
                unconfirmed=counts['unconfirmed'], misses=sum(shot['miss'] for o in orders for shot in o['shots']),
                full_ap_orders=sum(o['full_ap'] is True for o in orders),
                no_reaction_ambush=len(unused) - len(review), review_no_reaction=len(review),
                review_full_ap=sum(o['full_ap'] is True for o in review))


def annotate_order(order, arm, shots, reason, wait):
    """Attach the verified interval and qualify a wait only while this reserve existed."""
    if (not arm or reason or not wait or wait['history'] < arm['history']
            or (shots and wait['history'] >= shots[0]['history'])):
        wait = None
    order.update(arm_history=arm['history'] if arm else None, arm_seq=arm['seq'] if arm else None,
                 shots=shots, reason=reason, ambush_wait=wait,
                 status='unconfirmed' if reason else ('fired' if shots else 'no_reaction'))


def summarize_orders(records, patrol, issue=None):
    """Partition orders by actor and native turn. Never reuse an arm or shot."""
    orders = read_orders(records, patrol)
    frames, uncertain, friendly = index_frames(records, patrol)
    evidence = patrol.collect_evidence(records)
    # A final record after the detail cap is not a drain. Independent earlier
    # completions and positive shots before the cap are still observable.
    if issue == 'record_limit' or any(r['event'] == 'recording_context_lost' for r in records):
        evidence.terminal_cursor = -1
        if issue == 'record_limit':
            issue = None
    if not issue and any(row['event'] == 'patrol_history_gap' and not
                         0 <= patrol.native_index(row.get('first')) <= patrol.native_index(row.get('last'))
                         for row in records):
        issue = 'invalid_history_gap'
    waits = confirmed_waits(records, patrol, evidence)
    assigned = set()
    grouped = defaultdict(list)
    soldiers = defaultdict(list)
    for order in orders:
        grouped[order['turn'], order['unit']].append(order)
        soldiers[order['unit']].append(order)
    for key, group in grouped.items():
        if any(a['history'] >= b['history'] for a, b in zip(group, group[1:])):
            for order in group:
                annotate_order(order, None, [], 'overlapping_orders', None)
            continue
        for index, order in enumerate(group):
            following = group[index + 1]['history'] if index + 1 < len(group) else None
            arm, shots, reason = reconcile(order, following, frames[key], evidence, uncertain, patrol, issue)
            if arm:
                assigned.add(arm['seq'])
            assigned.update(shot['seq'] for shot in shots)
            annotate_order(order, arm, shots, reason, waits.get(key))
    return dict(**order_counts(orders), orders=orders,
                by_unit=[dict(unit=unit, **order_counts(group)) for unit, group in sorted(soldiers.items())],
                unmatched=unmatched_results(friendly, assigned, evidence, patrol))


def summary_lines(report):
    """Render the breakdown by soldier and decision, including unresolved cases."""
    if not report['accepted'] and not any(report['unmatched'].values()):
        return []
    lines = [
        f"  Overwatch by order   accepted={report['accepted']}, fired={report['fired']}, "
        f"missed shots={report['misses']}, no reaction={report['no_reaction']}, "
        f"unconfirmed={report['unconfirmed']}",
        f"  No reaction to review={report['review_no_reaction']} (2+ AP={report['review_full_ap']}), "
        f"confirmed ambush waits={report['no_reaction_ambush']}, "
        f"unmatched friendly arms={len(report['unmatched']['arms'])}, "
        f"unmatched friendly shots={len(report['unmatched']['shots'])}"]
    for stats in report['by_unit']:
        lines.append(f"    Unit {stats['unit']}   orders={stats['accepted']}, fired={stats['fired']}, "
                     f"no reaction={stats['no_reaction']}, unconfirmed={stats['unconfirmed']}, "
                     f"2+ AP to review={stats['review_full_ap']}")
    for row in report['orders']:
        outcome = row['reason'] or ', '.join(str(shot['hit']) for shot in row['shots'])
        wait = row['ambush_wait']
        if wait:
            outcome += f" patrol={wait['group']} wait={wait['number']}/3"
        ap = row['ap_before'] if row['ap_before'] is not None else '?'
        lines.append(f"    D{row['decision']} turn={row['turn']} unit={row['unit']} AP={ap} "
                     f"{row['ability']} {row['status']} {outcome}".rstrip())
    return lines
