"""Trace v125 through v141 friendly item and offer evidence without estimating missed opportunities.

Replay one deduplicated session in emission order. Native decision matching
still belongs to mission_evidence. Requiring an instance ID here is stricter
than its compatibility rule for recordings which predate those IDs.
"""
from __future__ import annotations

from collections import Counter
import re
from typing import NamedTuple


class Binding(NamedTuple):
    """Keep the original slot, its grouped state and its pre-action provenance."""

    detail: dict
    offer: dict
    history: int
    equipment_seq: int | None


def number(value, minimum=1):
    """Validate an Unreal integer without accepting a boolean as an object ID."""
    return type(value) is int and minimum <= value <= 2147483647


def inventory(row):
    """Decode a sealed bounded inventory atomically. None cannot establish removal."""
    gear = row.get('gear')
    if (not number(row.get('unit')) or not number(row.get('history'), 0)
            or not number(row.get('sealed')) or row['sealed'] != 1
            or type(row.get('complete')) is not bool or not isinstance(gear, str) or len(gear) > 600):
        return None
    tag, *tokens = gear.split('/')
    if tag != 'g' or len(tokens) > 48:
        return None
    items = {}
    for token in tokens:
        parts = token.split(':')
        if len(parts) != 4:
            return None
        raw, slot, merged, template = parts
        if (not re.fullmatch('[1-9][0-9]{0,9}', raw) or not number(int(raw)) or int(raw) in items
                or not re.fullmatch('eInvSlot_[a-zA-Z0-9_]+', slot, re.I)
                or slot.casefold() in ('einvslot_unknown', 'einvslot_loot', 'einvslot_backpack')
                or merged not in ('0', '1') or not template.strip()):
            return None
        items[int(raw)] = (slot, merged == '1', template)
    return items


def score(value):
    """Allow only finite numeric planner scores."""
    return type(value) in (float, int) and -1e38 < value < 1e38


def target_check(row):
    """Read only instance-specific, single-target diagnostics. A scan total has no recipient."""
    if row.get('kind') not in ('revival_evaluation', 'stasis_evaluation'):
        return None
    values = {}
    for key, value in re.findall(r'(?:^|\s)(\w+)=([^\s]+)', str(row.get('details', ''))):
        if key in ('unit', 'ability_id', 'target', 'target_index', 'gate', 'score'):
            if key in values:
                return None
            values[key] = value
    if not values.get('gate') or values['gate'] == 'truncated':
        return None
    for key in ('unit', 'ability_id', 'target', 'target_index'):
        if key == 'target_index' and key not in values:
            continue
        if not re.fullmatch('[0-9]{1,10}', values.get(key, '')):
            return None
        values[key] = int(values[key])
    if 'score' in values:
        try:
            values['score'] = float(values['score'])
        except ValueError:
            return None
        if not score(values['score']):
            return None
    return dict(values, kind=row['kind'], seq=row['seq'], decision=row.get('decision'))


def state_key(fields, sources):
    """Ignore presentation order and cursor position, preserving target group membership."""
    groups = []
    for group in fields['target_ids'].split('/')[1:]:
        primary, *others = group.split('+')
        groups.append((primary, tuple(sorted(others))))
    values = tuple((k, v) for k, v in fields.items() if k not in ('target_ids', 'target_index'))
    return values, tuple(sorted(groups)), tuple(sources.values())


def compatible(detail, action):
    """Check identity and native target. Free aim may acquire a target during preparation."""
    if (not number(action.get('target'), 0)
            or str(action.get('ability', detail['ability'])).casefold() != detail['ability'].casefold()):
        return False
    if detail['freeaim']:
        return True
    targets = [int(g.split('+')[0]) for g in detail['target_ids'].split('/')[1:]]
    target, slot = action['target'], action.get('target_index')
    if not targets:
        return target == 0
    if slot is None:
        return target in targets
    if not number(slot, 0) or slot >= len(targets):
        return False
    # Revival masks the patient for a failed ownership check.
    return targets[slot] == target or (target == 0 and action.get('gate') == 'invalid_patient')


def outcome(order, audit, records, epochs):
    """Verify the original resolved frame and its contiguous public secondary targets."""
    if not audit or audit.get('seq') != order['seq']:
        return dict(status='unverified_order')
    if audit['status'] != 'matched_result':
        return dict(status=audit['status'], reason=audit.get('reason'))
    result = records.get(audit['result_seq'], {})
    if (result.get('event') != 'result' or result.get('source_scope') != 'friendly'
            or not number(result.get('source')) or result['source'] != order['unit']
            or not number(result.get('ability_id')) or result['ability_id'] != order['ability_id']
            or str(result.get('ability', '')).casefold() != order['ability'].casefold()
            or not number(result.get('target'), 0) or result['target'] != order['target']
            or result.get('turn') != audit['turn'] or result.get('history') != audit['result_history']
            or result['history'] <= audit['history']
            or not isinstance(result.get('hit'), str) or not result['hit']
            or str(result.get('interruption', '')).casefold() == 'einterruptionstatus_interrupt'
            or result['seq'] <= audit.get('decision_seq', 0)
            or epochs.get(result['seq']) != epochs[order['seq']]):
        return dict(status='unverified_result', reason='missing_or_conflicting_identity')
    targets = []
    seq = result['seq'] + 1
    while (child := records.get(seq)) and child['event'] == 'result_target':
        if (epochs.get(seq) != epochs[result['seq']] or not number(child.get('ability_id'))
                or not number(child.get('source')) or not number(child.get('target'))
                or not isinstance(child.get('hit'), str) or not child['hit']
                or any(child.get(k) != result[k] for k in
                       ('ability_id', 'source', 'source_scope', 'history', 'turn', 'ability'))):
            break
        targets.append(dict(seq=seq, target=child['target'], hit=child['hit']))
        seq += 1
    return dict(status='matched_result', seq=result['seq'], history=result['history'],
                hit=result['hit'], targets=targets)


class Replay:
    """Hold only current per-unit bindings and distinct observed states with their evidence."""

    def __init__(self, decisions):
        """Keep separate identities for the observation, order and native result."""
        self.decisions = {d['decision']: d for d in decisions}
        self.early = {d['result_seq']: d for d in decisions
                      if 'result_seq' in d and d['result_seq'] < d['seq']}
        self.gear = {}
        self.active = {}
        self.frozen = {}
        self.items = {}
        self.offers = {}
        self.readings = []
        self.updates = 0
        self.gaps = []
        self.epochs = {}
        self.epoch = 0
        self.orders = []
        self.unlinked = []
        self.last_history = 0

    def gap(self, seq, reason, unit=None):
        """Discard uncertain live bindings without rewriting earlier evidence."""
        if reason != 'start':
            self.gaps.append(dict(seq=seq, reason=reason, unit=unit))
        if unit is None:
            self.active.clear()
            self.frozen.clear()
            self.gear.clear()
            self.epoch += 1
            self.last_history = 0
        else:
            self.active.pop(unit, None)
            self.frozen.pop(unit, None)

    def advance(self, seq, history):
        """A rewound live read cannot borrow data from the future."""
        if history < self.last_history:
            self.gap(seq, 'history_rewound')
        self.last_history = history

    def equipment(self, row):
        """Replace current knowledge, keeping all explicitly observed physical items."""
        unit, seq = row.get('unit'), row['seq']
        items = inventory(row)
        if items is None:
            # A torn final unit ID might be a prefix of another unit.
            actor = unit if number(unit) and 'history' in row else None
            self.gear.pop(actor, None)
            self.gap(seq, 'invalid_equipment', actor)
            return
        self.advance(seq, row['history'])
        self.readings.append(dict(unit=unit, seq=seq, history=row['history'],
                                  complete=row['complete'], item_ids=list(items)))
        if not row['complete']:
            self.gaps.append(dict(seq=seq, unit=unit, reason='partial_equipment'))
        for identity, (slot, merged, template) in items.items():
            entry = self.items.setdefault((unit, identity), dict(unit=unit, item_id=identity,
                                          observations=[], offer_seqs=[]))
            entry['observations'].append(dict(seq=seq, slot=slot, merged=merged, template=template))
        self.gear[unit] = (seq, items)
        # A partial list cannot prove removal, or keep an omitted source live.
        for ability, binding in list(self.active.get(unit, {}).items()):
            if any(self.source(binding.detail, role) != binding.detail.get(role) for role in SOURCES):
                del self.active[unit][ability]

    def source(self, row, role):
        """Return a known item ID, zero for no reference, or -1 for unknown."""
        identity = row.get(role)
        if not number(identity, 0):
            return -1
        if identity:
            item = self.gear.get(row['unit'], (None, {}))[1].get(identity)
            if item is None or item[1]:
                return -1
        return identity

    def offer(self, row):
        """Group the same semantic state across permutations, deltas and full checkpoints."""
        unit = row['unit']
        sources = {role: self.source(row, role) for role in SOURCES}
        fields = {k: row[k] for k in OFFER_FIELDS if k in row}
        key = state_key(fields, sources)
        if key not in self.offers:
            entry = dict(fields, **sources, seq=row['seq'], batch=row['batch'],
                         equipment_seq=self.gear.get(unit, (None,))[0],
                         checks=[], candidates=[], orders=[])
            self.offers[key] = entry
            for identity in set(sources.values()):
                if identity > 0:
                    self.items[unit, identity]['offer_seqs'].append(row['seq'])
        return self.offers[key]

    def update(self, change):
        """Use the availability reader's atomic slots, including verified empty sets."""
        unit, seq = change['unit'], change['seq']
        if change['rows'] is None:
            self.gap(seq, change['reason'], unit)
            return
        self.advance(seq, change['history'])
        self.updates += 1
        previous = self.active.get(unit, {})
        current = {}
        for row in change['rows']:
            identity = row['ability_id']
            if row['batch'] == seq:
                current[identity] = Binding(row, self.offer(row), change['history'],
                                            self.gear.get(unit, (None,))[0])
            elif identity in previous and previous[identity].detail['seq'] == row['seq']:
                # A permutation must never supply missing item evidence retroactively.
                current[identity] = previous[identity]
        self.active[unit] = current

    def binding(self, action, event, audit):
        """Use a pre-dispatch observation, even if a callback publishes the result first."""
        unit, identity = action['unit'], action['ability_id']
        key = (action['decision'], identity, action['target'], action.get('target_index'))
        live = self.active.get(unit, {}).get(identity)
        if event != 'chosen':
            return live
        saved = self.frozen.get(unit, {}).get(key)
        if saved and live and saved.offer is not live.offer and live.history <= audit.get('history', -1):
            return None
        if saved:
            return saved
        if audit.get('result_seq', action['seq']) < action['seq']:
            return self.frozen.get(unit, {}).get(('result', audit['result_seq']))
        return live

    def action(self, row):
        """Freeze only the matching candidate of this decision, before possible consumption."""
        event, seq = row['event'], row['seq']
        if event == 'marker':
            action = target_check(row)
            if action is None:
                return
        else:
            if row.get('kind') in ('move', 'explore'):
                return
            action = row
        unit, identity, decision = (action.get(k) for k in ('unit', 'ability_id', 'decision'))
        if not all(number(v) for v in (unit, identity, decision)):
            self.unlinked.append(dict(seq=seq, reason='missing_identity'))
            return
        audit = self.decisions.get(decision, {})
        binding = self.binding(action, event, audit) if 'target' in action else None
        if (not binding or not compatible(binding.detail, action)
                or (event == 'chosen' and binding.detail['seq'] >= audit.get('result_seq', seq))
                or (event != 'marker' and not action.get('ability'))
                or (audit.get('history', -1) >= 0 and binding.history > audit['history'])
                or (audit.get('decision_seq', 0) >= seq)
                or (event == 'chosen' and audit.get('status') == 'ambiguous')):
            self.unlinked.append(dict(seq=seq, reason='no_matching_offer'))
            return
        detail, offer, _, equipment_seq = binding
        evidence = dict(seq=seq, decision=decision, offer_seq=detail['seq'],
                        equipment_seq=equipment_seq, target=action['target'])
        for field in ('kind', 'reason', 'gate', 'target_index', 'score'):
            if field in action and (field != 'score' or score(action[field])):
                evidence[field] = action[field]
        if event == 'marker':
            offer['checks'].append(evidence)
        elif event == 'candidate':
            key = (decision, identity, action['target'], action.get('target_index'))
            self.frozen.setdefault(unit, {})[key] = binding
            offer['candidates'].append(evidence)
        else:
            evidence['accepted'] = row.get('accepted') if type(row.get('accepted')) is bool else None
            self.orders.append((row, evidence))
            offer['orders'].append(evidence)

    def dispatch(self, row):
        """Observe only actions with instance evidence. Global scan markers stay separate."""
        event = row['event']
        if 'decision' not in row and event != 'equipment' and 'equipment'.startswith(event):
            self.gap(row['seq'], 'incomplete_equipment_identity')
            return
        if event == 'decision':
            self.frozen.clear()
        if row['seq'] in self.early:
            audit = self.early[row['seq']]
            unit = audit['unit']
            live = self.active.get(unit, {}).get(audit.get('ability_id'))
            if live:
                self.frozen.setdefault(unit, {})['result', row['seq']] = live
        if event == 'equipment':
            self.equipment(row)
        elif event in ('marker', 'candidate', 'chosen'):
            self.action(row)
        if event in ('chosen', 'result', 'result_target'):
            self.epochs[row['seq']] = self.epoch

    def summary(self, records):
        """Resolve early and deferred results after replay, counting each receipt once."""
        indexed = {r['seq']: r for r in records}
        for order, evidence in self.orders:
            evidence['outcome'] = outcome(order, self.decisions.get(order['decision']), indexed, self.epochs)
        offers = list(self.offers.values())
        items = list(self.items.values())
        for item in items:
            item['observed_offer'] = bool(item['offer_seqs'])
        for offer in offers:
            offer['evaluation'] = evaluation(offer)
        states = Counter(o['evaluation'] for o in offers)
        totals = dict(inventory_reads=len(self.readings), offer_updates=self.updates,
                      items=len(items), no_observed_offer=sum(not i['observed_offer'] for i in items),
                      offer_states=len(offers), evaluations=dict(sorted(states.items())),
                      unresolved_sources=sum(-1 in (o[k] for k in SOURCES) for o in offers),
                      orders=len(self.orders), accepted=sum(e['accepted'] is True for _, e in self.orders),
                      resolved=sum(e['outcome']['status'] == 'matched_result' for _, e in self.orders))
        return dict(counts=totals, equipment=self.readings, items=items, offers=offers,
                    gaps=self.gaps, unlinked=self.unlinked)


SOURCES = ('source_weapon_id', 'source_ammo_id')
OFFER_FIELDS = ('unit', 'ability_id', 'ability', 'handler', 'code', 'input', 'freeaim',
                'targets', 'target_ids', 'target_index', 'revival_template_gate',
                'stasis_template_gate', 'revival_field', 'revival_observed')


def evaluation(offer):
    """Classify a distinct observation, never infer a legal target from AA_Success."""
    if not offer['input']:
        return 'not_input'
    if offer['code'].casefold() != 'aa_success':
        return 'unavailable'
    if offer['handler'].casefold() == 'unhandled':
        return 'unhandled'
    if any('score' in e and e.get('gate', 'qualified') == 'qualified'
           for stage in ('checks', 'candidates', 'orders') for e in offer[stage]):
        return 'scored'
    if offer['checks']:
        return 'target_checked'
    return 'no_recorded_evaluation'


def summarize(records, decisions, availability, conflicts, broken_after):
    """Stream ordered batches alongside the session, without expanding repeated lists."""
    start = next((r for r in records if r['event'] == 'start'), None)
    if start:
        if start.get('revision') not in ('mission-report-v125', 'mission-report-v126',
                                         'mission-report-v127', 'mission-report-v128',
                                         'mission-report-v129', 'mission-report-v130',
                                         'mission-report-v131', 'mission-report-v132',
                                         'mission-report-v133', 'mission-report-v134',
                                         'mission-report-v135', 'mission-report-v136',
                                         'mission-report-v137', 'mission-report-v138', 'mission-report-v139',
                                         'mission-report-v140', 'mission-report-v141'):
            return None
    elif not any(r['event'] == 'equipment' for r in records):
        return None
    replay = Replay(decisions)
    updates = availability.iter_updates(records, conflicts, broken_after)
    change = next(updates, None)
    for row in records:
        seq = row['seq']
        while change is not None and change['seq'] <= seq:
            replay.update(change)
            change = next(updates, None)
        if row['event'] in ('limit', 'recording_context_lost', 'end'):
            break
        if seq not in conflicts and seq not in broken_after:
            replay.dispatch(row)
    return replay.summary(records)


def summary_lines(report):
    """Show the denominators and missing evidence separately from raw event totals."""
    counts = report['counts']
    states = counts['evaluations']
    return [
        f"  Equipment items={counts['items']}, without observed offer={counts['no_observed_offer']}, "
        f"distinct offer states={counts['offer_states']}, unresolved sources={counts['unresolved_sources']}, "
        f"inventory reads={counts['inventory_reads']}, offer updates={counts['offer_updates']}",
        f"  Offer evidence scored={states.get('scored', 0)}, target checked={states.get('target_checked', 0)}, "
        f"unavailable={states.get('unavailable', 0)}, unhandled={states.get('unhandled', 0)}, "
        f"no recorded evaluation={states.get('no_recorded_evaluation', 0)}, non-input={states.get('not_input', 0)}",
        f"  Linked orders={counts['orders']}, accepted={counts['accepted']}, "
        f"confirmed results={counts['resolved']}, gaps={len(report['gaps'])}, unlinked={len(report['unlinked'])}",
    ]
