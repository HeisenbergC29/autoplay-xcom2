"""Correlate accepted Hunker Down orders with squad attacks on the native timeline.

An attempt is one resolved hostile ability frame. Damage ticks, target rows and
multiple pellets do not create extra attempts. These observations cannot show
whether another action would have been better or why the AI picked a target.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from operator import itemgetter


@dataclass
class Timeline:
    """One session's turn-local indexes and a bounded allowance for overlapping stances."""

    activations: dict = field(default_factory=lambda: defaultdict(list))
    incoming: dict = field(default_factory=lambda: defaultdict(list))
    uncertain: set = field(default_factory=set)
    remaining: int = 400_000


def classify_target(row, patrol):
    """Return one living squad target and its Defense rule, or None for unrelated effects.

    Older logs can identify a local target by its damage join key. They cannot
    certify a hostile hit calculation. A hidden actor remains unclassified.
    """
    target = patrol.native_index(row.get('target'))
    if target <= 0 or row.get('squad_target') is False:
        return None
    if row.get('squad_target') is not True:
        hp = row.get('target_hp_before')
        if type(hp) in (float, int) and hp <= 0:
            return None
        if row.get('damage_group') != f"{row.get('history')}:{target}":
            return None
    rule = row.get('defense_test', 'unknown')
    if row.get('source_scope') != 'visible_enemy' or patrol.native_index(row.get('source')) <= 0:
        rule = 'unclassified'
    if rule in ('not_attack', 'no_roll'):
        return None
    if rule not in ('possible', 'bypass', 'unknown'):
        rule = 'unclassified'
    return dict(target=target, defense=rule, hit=row.get('hit'), seq=row['seq'],
                chance=row.get('chance') if row['event'] == 'result' and rule == 'possible' else None)


def incoming_frame(rows, patrol):
    """Fold a resolved primary and all secondary results into one attempt per history."""
    primary = [r for r in rows if r['event'] == 'result']
    if not primary:
        return dict(roster=None, targets=[], issue='missing_primary')
    row = primary[0]
    if len(primary) > 1:
        return dict(roster=None, targets=[], issue='conflicting_frame')
    if str(row.get('interruption', '')).casefold() == 'einterruptionstatus_interrupt':
        return None
    issue = 'incomplete_targets' if row.get('incomplete_targets') is True else None
    roster = patrol.roster_ids(row.get('hunker_roster'))
    if row.get('hunker_frame') == 'unknown' or ('hunker_roster' in row and roster is None):
        issue = 'missing_snapshot'
    targets = {}
    for part in rows:
        if any(part.get(key) != row.get(key) for key in ('source', 'source_scope', 'ability')):
            issue = 'conflicting_frame'
            continue
        if part.get('hunker_frame') == 'unknown':
            issue = 'missing_snapshot'
        if ('hunker_roster' in row and patrol.native_index(part.get('target')) > 0
                and type(part.get('squad_target')) is not bool):
            issue = 'missing_membership'
        if part.get('squad_target') is True and (patrol.native_index(part.get('target')) <= 0
                                                  or 'defense_test' not in part):
            issue = 'incomplete_target'
        target = classify_target(part, patrol)
        if not target:
            continue
        previous = targets.setdefault(target['target'], target)
        if previous['defense'] != target['defense'] or previous['hit'] != target['hit']:
            issue = 'conflicting_target'
        if target['defense'] == 'unclassified':
            issue = 'unclassified_action'
    return dict(roster=roster, targets=list(targets.values()), issue=issue, seq=row['seq'],
                ability=row.get('ability') if row.get('source_scope') == 'visible_enemy' else None)


def index_timeline(records, patrol):
    """Sort delayed native observations, retaining malformed clocks as uncertainty."""
    timeline = Timeline()
    actions = defaultdict(list)
    for row in records:
        if row['event'] not in ('result', 'result_target'):
            continue
        scope = row.get('source_scope')
        arm = (scope == 'friendly' and row['event'] == 'result'
               and str(row.get('ability', '')).casefold() == 'hunkerdown')
        if scope == 'friendly' and not arm:
            continue
        turn = patrol.native_index(row.get('turn'))
        history = patrol.native_index(row.get('history'))
        if history < 0 or turn < 0:
            timeline.uncertain.add(turn)
            continue
        if arm:
            if str(row.get('interruption', '')).casefold() != 'einterruptionstatus_interrupt':
                timeline.activations[turn, patrol.native_index(row.get('source'))].append((history, row['seq'], row))
        else:
            actions[turn, history].append(row)
    for entries in timeline.activations.values():
        entries.sort(key=itemgetter(0, 1))
    for (turn, history), rows in sorted(actions.items()):
        frame = incoming_frame(rows, patrol)
        if frame is not None:
            timeline.incoming[turn].append((history, frame))
    return timeline


def coverage(records, patrol, issue):
    """Reuse the recorder's drained turn, terminal, missing history and manual boundaries."""
    evidence = patrol.collect_evidence(records)
    if issue == 'record_limit' or any(r['event'] == 'recording_context_lost' for r in records):
        evidence.terminal_cursor = -1
        if issue == 'record_limit':
            issue = None
    if any(r['event'] == 'patrol_history_gap' and not
           0 <= patrol.native_index(r.get('first')) <= patrol.native_index(r.get('last')) for r in records):
        issue = issue or 'invalid_history_gap'
    return evidence, issue


def window(order, following, evidence, patrol):
    """Return the inclusive end of the observation or a reason for incompleteness."""
    end, reason, undated = patrol.window_boundary(order, None, evidence)
    if following is not None and (end is None or following <= end):
        end, reason = following, 'new_order'
    gap = bisect_right(evidence.gaps, order['history'], key=itemgetter(1))
    if gap < len(evidence.gaps) and (end is None or evidence.gaps[gap][0] <= end):
        end, reason = evidence.gaps[gap][0] - 1, 'missing_history'
    if undated:
        return end, 'undated_pause'
    return end, reason or ('turn_not_drained' if end is None else None)


def fire_outcome(activation, requested):
    """Separate observed firefighting from the original reason for giving the order."""
    before, after = activation.get('burning_before'), activation.get('burning_after')
    if before is True and type(after) is bool:
        return 'still_burning' if after else 'extinguished'
    if before is False:
        return 'not_burning'
    return 'intended' if requested else 'unknown'


def observe_attacks(order, timeline, end, issue):
    """Read each resolved action once while its pre-impact roster still contains the defender."""
    frames = timeline.incoming[order['turn']]
    first = bisect_right(frames, order['activation_history'], key=itemgetter(0))
    last = len(frames) if end is None else bisect_right(frames, end, key=itemgetter(0))
    for index in range(first, last):
        history, frame = frames[index]
        timeline.remaining -= 1 + len(frame['targets'])
        if timeline.remaining < 0:
            return issue or 'observation_budget'
        if frame['roster'] is not None and order['unit'] not in frame['roster']:
            order['inactive_before'] = history
            break
        issue = issue or frame['issue']
        if order['stance'] == 'confirmed' and frame['roster'] is None:
            issue = issue or 'missing_snapshot'
        targets = [target for target in frame['targets'] if target['defense'] != 'unclassified']
        if not targets:
            continue
        order['attacks'].append(dict(history=history, seq=frame['seq'], ability=frame['ability'],
                                     targets=targets))
    return issue


def match_order(order, following, timeline, evidence, patrol, reader, issue):
    """Require a single resolved friendly self-cast between this order and any later one."""
    turn, unit, start = order['turn'], order['unit'], order['history']
    if unit <= 0 or turn < 0 or start < 0 or order['manual_phase']:
        return 'missing_order_context'
    end, boundary = window(order, following, evidence, patrol)
    order['end_history'] = end
    frames = reader.order_frames(timeline.activations[turn, unit], start, end)
    if not frames:
        return issue or boundary or 'missing_activation'
    history, _, activation = frames[0]
    if (len(frames) != 1 or activation.get('target') != unit
            or str(activation.get('hit', '')).casefold() not in ('success', 'ehit_success')):
        return 'ambiguous_activation'
    order.update(activation_history=history, activation_seq=activation['seq'],
                 fire=fire_outcome(activation, order['fire'] == 'intended'))
    if activation.get('hunker_after') is False:
        order['stance'] = 'absent'
        return 'stance_not_applied'
    if activation.get('hunker_after') is True:
        order['stance'] = 'confirmed'
    else:
        order['stance'] = 'result_only'
        issue = issue or 'stance_unverified'
    if turn in timeline.uncertain or -1 in timeline.uncertain:
        issue = issue or 'missing_result_clock'
    return observe_attacks(order, timeline, end, issue or boundary)


def annotate(order, issue):
    """Count unique actions, keeping self, partner and overlapping area attacks distinct."""
    self_count = partner_count = 0
    rules, partner_rules = Counter(), Counter()
    partners = Counter()
    for attack in order['attacks']:
        has_partner = False
        for target in attack['targets']:
            if target['target'] == order['unit']:
                self_count += 1
                rules[target['defense']] += 1
            else:
                partners[target['target']] += 1
                partner_rules[target['defense']] += 1
                has_partner = True
        partner_count += int(has_partner)
    status = 'zero' if self_count == 0 else ('one' if self_count == 1 else 'multiple')
    order.update(status='unconfirmed' if issue else status, reason=issue,
                 observed_self=self_count, observed_partner=partner_count,
                 observed_actions=len(order['attacks']), by_partner=dict(sorted(partners.items())),
                 defense_possible=rules['possible'], defense_bypassed=rules['bypass'],
                 defense_unknown=rules['unknown'], partner_target_rules=dict(sorted(partner_rules.items())))


def summarize_orders(records, patrol, reader, issue=None):
    """Partition accepted orders once per session, never assigning the same activation twice."""
    orders = reader.read_orders(records, patrol, {'hunkerdown'})
    if orders:
        timeline = index_timeline(records, patrol)
        evidence, issue = coverage(records, patrol, issue)
        intentions = {row['seq'] for row in records if row.get('reason') == 'extinguish_burning'}
        groups = defaultdict(list)
        for order in orders:
            order.update(stance='unconfirmed', activation_history=None, activation_seq=None, attacks=[],
                         end_history=None, inactive_before=None,
                         fire='intended' if order['seq'] in intentions else 'unknown')
            groups[order['turn'], order['unit']].append(order)
        for group in groups.values():
            overlaps = any(a['history'] >= b['history'] for a, b in zip(group, group[1:]))
            for index, order in enumerate(group):
                following = group[index+1]['history'] if index+1 < len(group) else None
                reason = 'overlapping_orders' if overlaps else match_order(
                    order, following, timeline, evidence, patrol, reader, issue)
                annotate(order, reason)
    counts = Counter(order['status'] for order in orders)
    return dict(accepted=len(orders), zero=counts['zero'], one=counts['one'], multiple=counts['multiple'],
                unconfirmed=counts['unconfirmed'], extinguished=sum(o['fire'] == 'extinguished' for o in orders),
                orders=orders)


def summary_lines(report):
    """Show observed attempts and confidence without grading the tactical decision."""
    if not report['accepted']:
        return []
    lines = [f"  Hunker Down   orders={report['accepted']}, zero={report['zero']}, one={report['one']}, "
             f"multiple={report['multiple']}, unconfirmed={report['unconfirmed']}, "
             f"extinguished={report['extinguished']}"]
    for row in report['orders']:
        partners = ','.join(f'{unit}x{count}' for unit, count in row['by_partner'].items()) or '-'
        lines.append(f"    D{row['decision']} turn={row['turn']} unit={row['unit']} {row['status']} "
                     f"observed self={row['observed_self']} partner actions={row['observed_partner']} "
                     f"partners={partners} partner bypass targets={row['partner_target_rules'].get('bypass', 0)} "
                     f"self possible={row['defense_possible']} bypass={row['defense_bypassed']} "
                     f"unknown={row['defense_unknown']} fire={row['fire']} {row['reason'] or ''}".rstrip())
    return lines
