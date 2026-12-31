"""Trace v125 through v205 friendly item and offer evidence without estimating missed opportunities.

Replay one deduplicated session in emission order. Native decision matching
still belongs to mission_evidence. Requiring an instance ID here is stricter
than its compatibility rule for recordings which predate those IDs.
"""
from __future__ import annotations

from collections import Counter
import re
from typing import NamedTuple


GRENADE_REVISIONS = ('mission-report-v141', 'mission-report-v142', 'mission-report-v143', 'mission-report-v144', 'mission-report-v145', 'mission-report-v146', 'mission-report-v147', 'mission-report-v148', 'mission-report-v149', 'mission-report-v150', 'mission-report-v151', 'mission-report-v152', 'mission-report-v153', 'mission-report-v154', 'mission-report-v155', 'mission-report-v156', 'mission-report-v157', 'mission-report-v158', 'mission-report-v159', 'mission-report-v160', 'mission-report-v161', 'mission-report-v162', 'mission-report-v163', 'mission-report-v164', 'mission-report-v165', 'mission-report-v166', 'mission-report-v167', 'mission-report-v168', 'mission-report-v169', 'mission-report-v170', 'mission-report-v171', 'mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208')
EQUIPMENT_REVISIONS = tuple(f'mission-report-v{v}' for v in range(125, 141)) + GRENADE_REVISIONS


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


def grenade_points(row):
    """Decode one complete point summary. Ordinals are local to the offer, starting at one."""
    tested, accepted = row.get('tested'), row.get('accepted_points')
    if not number(tested, 0) or not number(accepted, 0) or not accepted <= tested <= 64:
        return None
    result = dict(tested=tested, accepted_points=accepted)
    if accepted:
        best, value = row.get('best_point'), row.get('best_score')
        if not number(best) or best > tested or not score(value) or value <= -1000:
            return None
        result.update(best_point=best, best_score=value)
    elif 'best_point' in row or 'best_score' in row:
        return None
    if accepted < tested:
        point, stage, reason = row.get('rejected_point'), row.get('stage'), row.get('reason')
        # If the best point came before the final rejection, that accepted
        # point takes one of the slots available for earlier rejections.
        if (not number(point) or not tested - accepted <= point <= tested
                or point == result.get('best_point')
                or (accepted and best < point and point == tested - accepted)
                or not isinstance(stage, str) or stage.casefold() not in
                ('range', 'visibility', 'visualizer', 'trajectory', 'blast', 'targets', 'score', 'unsupported')
                or not isinstance(reason, str) or not re.fullmatch('[a-zA-Z0-9_]{1,96}', reason)):
            return None
        result.update(rejected_point=point, stage=stage.casefold(), reason=reason)
    elif any(key in row for key in ('rejected_point', 'stage', 'reason')):
        return None
    return result


def matches_grenade(binding, row, gear):
    """Check both references independently. Never infer a specific round from its template."""
    detail, offer, _, _ = binding
    name = detail['ability'].casefold()
    if (name not in ('launchgrenade', 'throwgrenade') or str(row.get('ability')).casefold() != name
            or not detail['input'] or not detail['freeaim'] or detail['code'].casefold() != 'aa_success'
            or detail['handler'].casefold() != 'grenade' or detail['seq'] >= row['seq']):
        return False
    for role in SOURCES:
        item = row.get(role)
        if (not number(item, -1) or not number(detail.get(role), -1)
                or item != detail[role] or item != offer[role]
                or (item > 0 and (item not in gear or gear[item][1]))):
            return False
    return True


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
            or not number(result.get('target'), 0)
            or (result['target'] != order['target'] and not (result['target'] == 0
                and audit.get('destroyed_object') == order['target'] == audit.get('target')
                and order['ability'] == 'StandardShot' and number(order['target'])))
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


DAMAGE_FIELDS = ('damage', 'spread', 'plus_one', 'crit', 'pierce', 'shred', 'rupture')
PART_FIELDS = ('aim', 'crit_chance', 'clip_delta', 'free_fire_chance', 'free_reloads', 'free_kill_chance')


def declared_values(keys, tokens):
    """Reject malformed integers before decoding a single installed declaration."""
    if len(tokens) != len(keys) or not all(re.fullmatch(r'-?[0-9]{1,10}', t) and number(int(t), -2147483648)
                                            for t in tokens):
        raise ValueError('bad declaration')
    return dict(zip(keys, map(int, tokens)))


def installed_part(parts):
    """An installed name can be known even when its template cannot be resolved."""
    if len(parts) == 2 and parts[1] == '?':
        return dict(name=parts[0], declaration=None)
    if len(parts) != 15:
        raise ValueError('bad part')
    declaration = declared_values(PART_FIELDS, parts[1:7])
    declaration.update(tag=parts[7], bonus=declared_values(DAMAGE_FIELDS, parts[8:]))
    return dict(name=parts[0], declaration=declaration)


def ammo_modifier(parts):
    """Expose selected condition flags without assuming a target satisfies the whole predicate."""
    if len(parts) != 9 or not re.fullmatch(r'any|\?|unit[01]{4}', parts[0]):
        raise ValueError('bad modifier')
    kind = parts[0]
    entry = dict(condition='unit' if kind.startswith('unit') else kind, damage_type=parts[1],
                 values=declared_values(DAMAGE_FIELDS, parts[2:]))
    if kind.startswith('unit'):
        keys = ('exclude_robotic', 'exclude_organic', 'include_weak_like_robot', 'fail_on_non_units')
        entry.update(zip(keys, (c == '1' for c in kind[4:])))
    return entry


def item_series(value, prefix, limit):
    """Decode bounded lists. An unknown list is distinct from a confirmed empty list."""
    if value == '?':
        return None
    if not isinstance(value, str) or len(value) > 560:
        raise ValueError('bad list')
    tag, *rows = value.split('/')
    if tag != prefix or len(rows) > limit:
        raise ValueError('bad list bounds')
    result = []
    for token in rows:
        parts = token.split(':')
        if not all(p.strip() and len(p) <= 96 for p in parts):
            raise ValueError('bad token')
        if tag == 'u':
            result.append(installed_part(parts))
        elif tag == 'm':
            result.append(ammo_modifier(parts))
        elif tag == 'a' and len(parts) == 1:
            result.append(parts[0])
        elif tag == 's' and len(parts) == 2:
            result.append(dict(stat=parts[0], **declared_values(('value',), parts[1:])))
        else:
            raise ValueError('bad item row')
    return result


def item_declaration(row, inventory_items):
    """Decode an owned instance from its current unmerged inventory snapshot, never by name alone."""
    identity = row.get('item')
    if (not number(identity) or identity not in inventory_items or not number(row.get('history'), 0)
            or not number(row.get('sealed')) or row['sealed'] != 1):
        return None
    slot, merged, template = inventory_items[identity]
    if merged or template != row.get('template'):
        return None
    kind = row.get('kind')
    result = dict(seq=row['seq'], history=row['history'], kind=kind, template=template, slot=slot)
    try:
        if kind == 'weapon':
            keys = ('aim', 'crit', 'clip', 'remaining', 'loaded')
            if not all(number(row.get(k), -2147483648) for k in keys) or row['loaded'] < 0:
                return None
            result.update({k: row[k] for k in keys})
            base = row.get('base_damage')
            if not isinstance(base, str):
                return None
            result.update(base_damage=declared_values(DAMAGE_FIELDS, base.split(':')),
                          parts=item_series(row.get('parts'), 'u', 16))
            loaded = inventory_items.get(row['loaded'])
            if row['loaded'] and row['loaded'] != identity and loaded and not loaded[1]:
                result['loaded_template'] = loaded[2]
        elif kind == 'pcs' and slot.casefold() == 'einvslot_combatsim':
            result['boosts'] = item_series(row.get('boosts'), 's', 16)
        elif kind == 'ammo':
            result['modifiers'] = item_series(row.get('modifiers'), 'm', 8)
            if result['modifiers'] is not None:
                if not number(row.get('clip_delta'), -2147483648) or type(row.get('bypass_shields')) is not bool:
                    return None
                result.update(clip_delta=row['clip_delta'], bypass_shields=row['bypass_shields'],
                              grants=item_series(row.get('grants'), 'a', 16),
                              markup=item_series(row.get('markup'), 's', 8))
        elif kind != 'unavailable':
            return None
    except ValueError:
        return None
    return result


def modifier_lines(items):
    """Summarize recent instance facts and keep historical values in the JSON item list."""
    shown = 0
    for item in items:
        if not item.get('declarations'):
            continue
        row = item['declarations'][-1]
        detail = 'details unavailable'
        if row['kind'] == 'weapon':
            names = [p['name'] for p in row['parts']] if row['parts'] is not None else '?'
            detail = f"parts={names} loaded={row['loaded']} remaining={row['remaining']}"
        elif row['kind'] == 'pcs':
            detail = f"PCS base rolls={row['boosts']}"
        elif row['kind'] == 'ammo' and row['modifiers'] is not None:
            detail = f"grants={row['grants']} damage clauses={len(row['modifiers'])} bypass shields={row['bypass_shields']}"
        yield (f"  Installed unit={item['unit']} item={item['item_id']} template={row['template']} "
               f"history={row['history']} {detail}")
        shown += 1
        if shown == 16:
            return


def squad_role(unit, bindings):
    """Describe reported preparation options separately from a confirmed direct target or order."""
    shots, options, limits = [], set(), {}
    for link in bindings.values():
        offer = link.detail
        ability, code = offer.get('ability'), offer.get('code')
        # The game clears bInputTriggered for an unaffordable rifle.
        if offer.get('input') is not True and code == 'AA_Success':
            continue
        if ability in ('StandardShot', 'PistolStandardShot', 'SniperStandardFire'):
            if code == 'AA_Success' and number(offer.get('targets')):
                shots.append(ability)
            else:
                limits[ability] = code
        elif code == 'AA_Success':
            if offer.get('handler') == 'grenade':
                options.add('grenade_scan')
            elif ability in ('Overwatch', 'PistolOverwatch', 'SniperRifleOverwatch'):
                options.add('watch')
            elif ability in ('AidProtocol', 'RevivalProtocol', 'MedikitHeal', 'Stabilize') and number(offer.get('targets')):
                options.add('support')
            elif ability == 'StandardMove':
                options.add('move')
            elif ability in ('Reload', 'HunkerDown'):
                options.add(ability)
    if unit.get('ap') == 0:
        role = 'spent'
    elif shots:
        role = 'direct'
    elif options:
        role = 'prepare'
    else:
        role = 'no_confirmed_option' if bindings else 'no_snapshot'
    return dict(unit=unit['id'], ap=unit.get('ap'), role=role, shots=sorted(shots),
                options=sorted(options), shot_gates=limits, unit_seq=unit['seq'])


def role_lines(roles):
    """Keep the text concise while retaining every role in the structured report."""
    for row in roles[:32]:
        gates = ','.join(f"{key}={value}" for key,value in sorted(row['shot_gates'].items()))
        choices = ','.join(row['shots'] + row['options'])
        yield (f"  D{row['decision']} unit={row['unit']} AP={row['ap']} role={row['role']} "
               f"offers={choices or '-'} shot_gates={gates or '-'}")


class Replay:
    """Hold only current per-unit bindings and distinct observed states with their evidence."""

    def __init__(self, decisions, grenade_records=False, modifier_records=False, combat_records=False):
        """Keep separate identities for the observation, order and native result."""
        self.decisions = {d['decision']: d for d in decisions}
        self.early = {d['result_seq']: d for d in decisions
                      if 'result_seq' in d and d['result_seq'] < d['seq']}
        self.gear = {}
        self.active = {}
        self.frozen = {}
        self.items = {}
        self.offers = {}
        self.first_ready = {}
        self.readings = []
        self.updates = 0
        self.gaps = []
        self.epochs = {}
        self.epoch = 0
        self.orders = []
        self.unlinked = []
        self.last_history = 0
        self.grenade_records = grenade_records
        self.modifier_records = modifier_records
        self.combat_records = combat_records
        self.frame = None
        self.batches = {}
        self.scanned = {}
        self.roster = {}
        self.roles = []

    def gap(self, seq, reason, unit=None):
        """Discard uncertain live bindings without rewriting earlier evidence."""
        if reason != 'start':
            self.gaps.append(dict(seq=seq, reason=reason, unit=unit))
        if unit is None:
            self.active.clear()
            self.roster.clear()
            self.batches.clear()
            self.frame = None
            self.frozen.clear()
            self.gear.clear()
            self.epoch += 1
            self.last_history = 0
        else:
            self.active.pop(unit, None)
            self.batches.pop(unit, None)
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

    def details(self, row):
        """Link an item reading to this unit's current verified inventory, without affecting offers."""
        unit = row.get('unit')
        if not number(unit) or unit not in self.gear or not number(row.get('history'), 0):
            return
        seq, items = self.gear[unit]
        if seq >= row['seq'] or row['history'] < self.last_history:
            return
        if facts := item_declaration(row, items):
            facts['equipment_seq'] = seq
            self.items[unit, row['item']].setdefault('declarations', []).append(facts)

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

    def observe_ready(self, decision, history):
        """Keep the first decision reached with an intact ready offer, without asserting legality."""
        for roster in self.active.values():
            for binding in roster.values():
                offer = binding.offer
                if (offer and binding.history <= history and offer['input']
                        and offer['code'].casefold() == 'aa_success'):
                    self.first_ready.setdefault(offer['seq'], decision)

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
        self.batches[unit] = seq

    def combat_check(self, row):
        """Join a checked slot to this frame's native batch. Never recover a hidden target by its index."""
        seq = row['seq']
        if not self.check_frame(row):
            self.unlinked.append(dict(seq=seq, reason='invalid_combat_frame'))
            return
        if row['event'] == 'combat_check_limit':
            self.gaps.append(dict(seq=seq, unit=row['unit'], decision=row['decision'], reason='combat_check_limit'))
            return
        binding = self.active.get(row['unit'], {}).get(row.get('ability_id'))
        if not binding or not self.matches_check(binding, row):
            self.unlinked.append(dict(seq=seq, reason='no_matching_combat_offer'))
            return
        detail = {k: row[k] for k in ('seq', 'decision', 'history', 'batch', 'stage', 'gate')}
        detail.update(kind='combat_check', target_index=row['slot'], offer_seq=binding.detail['seq'],
                      equipment_seq=self.gear.get(row['unit'], (None,))[0])
        if 'score' in row:
            detail['score'] = row['score']
        binding.offer['checks'].append(detail)

    def matches_check(self, binding, row):
        """Require one current input offer with the same item sources and a supported outcome."""
        offer = binding.detail
        slot, gate, stage = (row.get(k) for k in ('slot', 'gate', 'stage'))
        if (not number(row.get('ability_id')) or not number(slot, -1) or slot >= offer['targets']
                or not offer['input'] or offer['handler'] != 'combat'
                or offer['code'].casefold() != 'aa_success' or binding.history > row['history']
                or any(not number(row.get(role), 0) or row[role] != offer.get(role)
                       or self.source(offer, role) != row[role] for role in SOURCES)):
            return False
        free_stage = {'grapple': 'grapple_landing', 'killzone': 'zone_tiles',
                      'rocketlauncher': 'heavy_tiles', 'shreddergun': 'heavy_tiles'}.get(offer['ability'].casefold())
        if offer['freeaim'] or free_stage:
            return (offer['freeaim'] and free_stage is not None
                    and slot == -1 and offer['targets'] == 0 and stage == free_stage
                    and ((gate == stage and 'score' not in row)
                         or (gate == 'qualified' and score(row.get('score')) and row['score'] > 2)))
        if stage not in ('visibility_or_safety', 'melee_gate', 'blast_zone', 'hit_calculator', 'protected_squadmate',
                         'hit_threshold', 'attack_value', 'objective_gate', 'multi_gate', 'no_targets', 'support_gate',
                         'self_target', 'stale_hunker_cache', 'self_value', 'medical_value', 'unsupported_shape',
                         'skill_input', 'skill_target', 'chain_value', 'suppression_value', 'demolition_value', 'run_lane',
                         'insanity_value', 'door_crossing'):
            return False
        stages = {'chainshot': 'chain_value', 'suppression': 'suppression_value', 'demolition': 'demolition_value',
                  'runandgun': 'run_lane', 'insanity': 'insanity_value', 'interact_opendoor': 'door_crossing'}
        if offer['ability'].casefold() == 'runandgun' and (stage != 'run_lane' or slot != 0 or offer['targets'] != 1):
            return False
        if stage in ('skill_input', 'skill_target') or stage in stages.values():
            expected = stages.get(offer['ability'].casefold())
            if not expected or stage not in ('skill_input', 'skill_target', expected):
                return False
        if stage == 'no_targets':
            return slot == -1 and offer['targets'] == 0 and gate == stage and 'score' not in row
        if stage in ('unsupported_shape', 'self_target', 'skill_input'):
            return slot == -1 and gate == stage and 'score' not in row
        if slot == -1 and not (stage == 'support_gate' or (
                stage in ('self_value', 'stale_hunker_cache') and not offer['targets'])):
            return False
        if gate == 'qualified':
            return (stage in ('attack_value', 'objective_gate', 'multi_gate', 'support_gate', 'self_value', 'medical_value',
                              'chain_value', 'suppression_value', 'demolition_value', 'run_lane', 'insanity_value',
                              'door_crossing')
                    and (slot >= 0 or stage == 'self_value') and score(row.get('score')) and row['score'] > -1000)
        return gate == stage and 'score' not in row

    def check_frame(self, row):
        """A silent unchanged list retains its batch, never its old decision or history stamp."""
        unit, decision, history = row.get('unit'), row.get('decision'), row.get('history')
        return (number(unit) and number(decision) and number(history, 0)
                and self.frame == (decision, history) and history >= self.last_history
                and number(row.get('batch')) and self.batches.get(unit) == row['batch']
                and number(row.get('sealed')) and row['sealed'] == 1)

    def grenade(self, row):
        """Bind once per decision and instance, independently of candidates, orders and results."""
        seq = row['seq']
        if not self.check_frame(row):
            self.unlinked.append(dict(seq=seq, reason='invalid_grenade_frame'))
            return
        unit, identity = row['unit'], row.get('ability_id')
        seen = self.scanned.setdefault(unit, set())
        if row['event'] == 'grenade_limit':
            # A limit is final for this actor in this decision, even if a
            # preceding detail could not be linked to the active inventory.
            seen.add(None)
            self.gaps.append(dict(seq=seq, unit=unit, decision=row['decision'], reason='grenade_offer_limit'))
            return
        binding = self.active.get(unit, {}).get(identity) if number(identity) else None
        equipment_seq, gear = self.gear.get(unit, (None, {}))
        if (not binding or None in seen or identity in seen or len(seen) >= 16
                or not matches_grenade(binding, row, gear)):
            self.unlinked.append(dict(seq=seq, reason='no_matching_grenade_offer'))
            return
        points = grenade_points(row)
        if points is None:
            self.unlinked.append(dict(seq=seq, reason='invalid_grenade_points'))
            return
        seen.add(identity)
        binding.offer.setdefault('grenade_scans', []).append(dict(
            seq=seq, decision=row['decision'], history=row['history'], batch=row['batch'],
            offer_seq=binding.detail['seq'], equipment_seq=equipment_seq, **points))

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

    def read_roles(self, row):
        """Freeze only evidence predating a decision, even if a result precedes its receipt."""
        if row.get('event') == 'unit' and number(row.get('id')):
            unit = row['id']
            if (row.get('scope') == 'friendly' and row.get('alive') is True
                    and row.get('removed') is False and row.get('incapacitated') is False
                    and row.get('mind_controlled') is False and row.get('panicked') is False
                    and number(row.get('ap'), 0)):
                self.roster[unit] = row
            else:
                self.roster.pop(unit, None)
        elif row.get('event') == 'decision' and self.frame and len(self.roster) <= 64:
            for uid, unit in sorted(self.roster.items()):
                role = squad_role(unit, self.active.get(uid, {}))
                self.roles.append(dict(role, decision=self.frame[0], history=self.frame[1],
                                       batch=self.batches.get(uid)))

    def dispatch(self, row):
        """Observe only actions with instance evidence. Global scan markers stay separate."""
        event = row['event']
        if 'decision' not in row and event != 'equipment' and 'equipment'.startswith(event):
            self.gap(row['seq'], 'incomplete_equipment_identity')
            return
        if event == 'decision':
            self.frozen.clear()
            self.scanned.clear()
            decision, history = row.get('decision'), row.get('history')
            self.frame = (decision, history) if number(decision) and number(history, 0) else None
            if self.frame:
                self.observe_ready(decision, history)
        elif event == 'chosen':
            self.frame = None
        if self.combat_records:
            self.read_roles(row)
        if row['seq'] in self.early:
            audit = self.early[row['seq']]
            unit = audit['unit']
            live = self.active.get(unit, {}).get(audit.get('ability_id'))
            if live:
                self.frozen.setdefault(unit, {})['result', row['seq']] = live
        if event == 'equipment':
            self.equipment(row)
        elif self.combat_records and event in ('combat_check', 'combat_check_limit'):
            self.combat_check(row)
        elif self.modifier_records and event == 'item_details':
            self.details(row)
        elif self.grenade_records and event in ('grenade_offer', 'grenade_limit'):
            self.grenade(row)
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
            if offer['evaluation'] == 'no_recorded_evaluation':
                offer['evaluation_context'] = missing_evaluation(offer, self.first_ready.get(offer['seq']))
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
                'stasis_template_gate', 'revival_field', 'revival_observed',
                'revival_fn', 'revival_cdo', 'revival_default')


def missing_evaluation(offer, decision):
    """Distinguish a transient cache from a missing assessment and name the relevant prerequisite."""
    routes = {'StandardMove': 'native_route_candidate',
              'CarryUnit': 'eligible_patient_and_destination',
              'RunAndGun': 'approved_move_and_followup_shot',
              'Grapple': 'approved_grapple_endpoint',
              'StandardShot': 'current_target_and_weapon'}
    return dict(first_decision=decision, prerequisite=routes.get(offer['ability'], 'handler_conditions'),
                evidence='no_linked_assessment' if decision else 'no_observed_decision_with_offer')


def missing_lines(offers):
    """Group gaps without equating a handler prerequisite with a proven veto."""
    counts = Counter((row['ability'], context['prerequisite'], context['evidence'])
                     for row in offers if (context := row.get('evaluation_context')))
    for (name, check, evidence), total in sorted(counts.items()):
        yield f"  Unscored {name} states={total} evidence={evidence} check={check}"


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
    scans = offer.get('grenade_scans', ())
    if any(s['accepted_points'] for s in scans):
        return 'scored'
    if any(s['tested'] for s in scans):
        return 'point_rejected'
    return 'no_recorded_evaluation'


def cone_source(row):
    """Report one ordinary effect, with critical and terrain fields outside the hit range."""
    keys = ('ability', 'base', 'spread', 'plus_one', 'low', 'high', 'pierce', 'crit', 'environment')
    cone = {key: row.get('cone_' + key) for key in keys}
    if (row.get('cone_source') != 'effect' or row.get('weapon_mean_damage') != -1
            or not number(cone['ability']) or not number(cone['base'])
            or not all(number(cone[k], 0) for k in ('spread', 'plus_one', 'pierce', 'low', 'high'))
            or not all(number(cone[k], -2147483648) for k in ('crit', 'environment'))
            or cone['spread'] >= cone['base'] or cone['plus_one'] > 100
            or cone['low'] != cone['base'] - cone['spread'] + int(cone['plus_one'] == 100)
            or cone['high'] != cone['base'] + cone['spread'] + int(cone['plus_one'] > 0)):
        return None
    return dict(cone, mean=cone['base'] + cone['plus_one'] / 100)


def cone_lines(profiles):
    """Separate nominal ordinary damage from critical and environmental increments."""
    shown = 0
    for profile in profiles:
        if cone := profile.get('cone_effect'):
            yield (f"  Melee cone unit={profile['enemy']} ability={cone['ability']} source=effect "
                   f"ordinary={cone['low']}..{cone['high']} mean={cone['mean']:g} "
                   f"crit bonus={cone['crit']} environment={cone['environment']}")
            shown += 1
            if shown == 12:
                return


def enemy_profile(row):
    """Keep the observed direct kill multiplier separate from exposure and from any actual attack."""
    fields = ('aim', 'weapon_mean_damage', 'threat_weight', 'target_threat', 'direct_kill_threat')
    if (row.get('source') != 'visible_template' or not number(row.get('enemy'))
            or not all(score(row.get(key)) for key in fields)
            or not number(row.get('weapon_aim'), -2147483648)
            or not number(row.get('mind_control_nominal_turns'), 0)
            or not number(row.get('capabilities'), 0) or row['capabilities'] > 7
            or not 0.6 <= row['direct_kill_threat'] <= 1.925):
        return None
    flags = row['capabilities']
    if row['mind_control_nominal_turns'] and not flags & 1:
        return None
    profile = {key: row.get(key) for key in (*fields, 'enemy', 'seq', 'primary_weapon', 'weapon_aim',
                                            'mind_control_nominal_turns', 'template')}
    profile.update(control=bool(flags & 1), area=bool(flags & 2), support=bool(flags & 4))
    return profile


STAT_NAMES = ('hp', 'offense', 'defense', 'mobility', 'critchance', 'dodge',
              'will', 'psioffense', 'armormitigation', 'hackdefense', 'detectionradius', 'shieldhp')


def stat_values(encoded, comparison):
    """Decode four distinct scalar sources with an explicit missing difficulty reference."""
    parts = encoded.split(',') if isinstance(encoded, str) else []
    if len(parts) != 4 or (parts[1] == '?') != (comparison in ('unavailable', 'ambiguous')):
        return None
    values = []
    for i, part in enumerate(parts):
        if i == 1 and part == '?':
            values.append(None)
        elif len(part) <= 32 and re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', part) and score(float(part)):
            values.append(float(part))
        else:
            return None
    if comparison == 'shared' and values[0] != values[1]:
        return None
    return dict(zip(('returned_template', 'difficulty_template', 'unit_base', 'current'), values))


def stat_sample(row, difficulty):
    """Read one sealed comparison without substituting values from another session or revision."""
    mode = row.get('comparison')
    if (mode not in ('variant', 'shared', 'unavailable', 'ambiguous') or not number(row.get('unit'))
            or not number(row.get('history'), 0) or not number(row.get('difficulty'), 0)
            or not number(difficulty, 0) or difficulty > 4 or row['difficulty'] != difficulty
            or row.get('scope') not in ('friendly', 'visible_enemy') or not number(row.get('sealed'))
            or row['sealed'] != 1 or not isinstance(row.get('template'), str) or not row['template']):
        return None
    stats = {name: stat_values(row.get('stat_' + name), mode) for name in STAT_NAMES}
    if not all(stats.values()):
        return None
    keys = ('unit', 'scope', 'seq', 'history', 'template', 'comparison', 'difficulty')
    return dict({key: row[key] for key in keys}, stats=stats)


def stat_lines(samples):
    """Keep the text bounded and identify the complete source columns in JSON."""
    if samples:
        yield (f"  Unit stat samples={len(samples)} (template / difficulty / unit base / current, "
               "all values in equipment_evidence.unit_stats)")
    for row in samples[:12]:
        def display(name):
            """Keep signed stats and render a missing comparison as a question mark."""
            return '/'.join('?' if v is None else f'{v:g}' for v in row['stats'][name].values())
        yield (f"    {row['scope']} unit={row['unit']} history={row['history']} {row['comparison']} "
               + ' '.join(f"{key}={display(key)}" for key in ('offense', 'defense', 'dodge', 'critchance', 'will', 'psioffense')))


def observed_changes(value):
    """Distinguish unread changes from a verified empty list and retain signed fractional values."""
    if value == '?':
        return None
    if not isinstance(value, str) or len(value) > 360:
        raise ValueError('malformed changes')
    tag, *tokens = value.split('/')
    if tag != 's' or len(tokens) > 12:
        raise ValueError('invalid changes size')
    changes = []
    for token in tokens:
        stat, amount, op, rule = token.split(':')
        if (not all(re.fullmatch('[a-zA-Z0-9_]+', key) for key in (stat, op, rule))
                or not re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', amount) or not score(float(amount))):
            raise ValueError('invalid modifier')
        changes.append(dict(stat=stat, amount=float(amount), operation=op, application=rule))
    return changes


def roster_ids(value):
    """Require unique positive effect references within the recorder's fixed limit."""
    if not isinstance(value, str) or len(value) > 705:
        return None
    tag, *tokens = value.split('/')
    if tag != 'i' or len(tokens) > 64 or not all(re.fullmatch('[1-9][0-9]{0,9}', key) for key in tokens):
        return None
    ids = list(map(int, tokens))
    return ids if len(set(ids)) == len(ids) and all(number(key) for key in ids) else None


def effect_detail(row):
    """Retain the original application references. Zero means no recorded object reference."""
    refs = ('applied_by', 'via_ability', 'via_item')
    if (not number(row.get('effect')) or not all(number(row.get(k), 0) for k in refs)
            or not number(row.get('ticks_left'), -2147483648) or not number(row.get('stacks'), 0)
            or type(row.get('infinite')) is not bool
            or not all(isinstance(row.get(k), str) and row[k] for k in ('effect_class', 'tick_rule'))):
        return None
    try:
        changes = observed_changes(row.get('changes'))
    except ValueError:
        return None
    keys = ('effect', 'effect_name', 'effect_class', 'ticks_left', 'infinite', 'tick_rule', 'stacks', *refs)
    return dict({key: row.get(key) for key in keys}, changes=changes)


def effect_samples(records, conflicts, broken_after):
    """Match observations to the last roster for the same unit and side, without dating removals."""
    active = {}
    latest = -1
    for row in records:
        event = row['event']
        if event in ('limit', 'recording_context_lost', 'end'):
            break
        if row['seq'] in conflicts or row['seq'] in broken_after or event in ('damage_history_gap', 'patrol_history_gap'):
            active.clear()
            continue
        if event not in ('effect_roster', 'effect_observation'):
            continue
        unit = row.get('unit')
        if not number(unit):
            active.clear()
            continue
        if (not number(row.get('history'), 0) or row.get('scope') not in ('friendly', 'visible_enemy')
                or not number(row.get('sealed')) or row['sealed'] != 1):
            active.pop(unit, None)
            continue
        if row['history'] < latest:
            active.clear()
        latest = row['history']
        sample = {key: row[key] for key in ('seq', 'history', 'unit', 'scope')}
        prior = active.get(unit)
        if prior and (prior['history'] > row['history'] or prior['scope'] != row['scope']):
            active.pop(unit)
            prior = None
        if event == 'effect_roster':
            ids = roster_ids(row.get('instances'))
            if ids is None or type(row.get('complete')) is not bool:
                active.pop(unit, None)
                continue
            sample.update(instances=ids, complete=row['complete'])
            if prior and prior['complete'] and row['complete']:
                sample['no_longer_listed'] = sorted(set(prior['instances']).difference(ids))
            active[unit] = sample
            yield sample
        elif prior and row.get('effect') in prior['instances'] and (detail := effect_detail(row)):
            yield dict(sample, roster_seq=prior['seq'], **detail)


def effect_lines(samples):
    """Bound the preview, retaining all changes and rosters in the machine-readable output."""
    shown = 0
    for sample in samples:
        if 'instances' in sample and not sample.get('no_longer_listed') and sample['complete']:
            continue
        prefix = f"  Effects unit={sample['unit']} history={sample['history']}"
        if 'instances' in sample:
            yield f"{prefix} complete={sample['complete']} no longer listed={sample.get('no_longer_listed', '?')}"
        else:
            yield (f"{prefix} instance={sample['effect']} class={sample['effect_class']} "
                   f"applied by={sample['applied_by']} ability={sample['via_ability']} "
                   f"ticks left={sample['ticks_left']} infinite={sample['infinite']} changes={sample['changes']}")
        shown += 1
        if shown == 16:
            return


def summarize(records, decisions, availability, conflicts, broken_after):
    """Stream ordered batches alongside the session, without expanding repeated lists."""
    start = next((r for r in records if r['event'] == 'start'), None)
    if start:
        if start.get('revision') not in EQUIPMENT_REVISIONS:
            return None
    elif not any(r['event'] == 'equipment' for r in records):
        return None
    replay = Replay(decisions, bool(start and start.get('revision') in GRENADE_REVISIONS),
                    bool(start and start.get('revision') in ('mission-report-v169', 'mission-report-v170', 'mission-report-v171', 'mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208')),
                    bool(start and start.get('revision') in ('mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208')))
    profiles = []
    samples = []
    revision = start.get('revision') if start else None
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
            if (row['event'] == 'enemy_knowledge' and revision in ('mission-report-v167', 'mission-report-v168', 'mission-report-v169', 'mission-report-v170', 'mission-report-v171', 'mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208')
                    and (profile := enemy_profile(row))):
                if (revision in ('mission-report-v170', 'mission-report-v171', 'mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208') and profile['area'] and (cone := cone_source(row))):
                    profile['cone_effect'] = cone
                    # An effect is a distinct weapon source. Keep the missing primary explicit.
                    profile['natural_attack'] = dict(source='ability_effect', ability_id=cone['ability'],
                                                     low=cone['low'], high=cone['high'], mean=cone['mean'],
                                                     critical_bonus=cone['crit'], pierce=cone['pierce'])
                profiles.append(profile)
            if (row['event'] == 'unit_stats' and revision in ('mission-report-v168', 'mission-report-v169', 'mission-report-v170', 'mission-report-v171', 'mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208')
                    and (sample := stat_sample(row, start.get('difficulty')))):
                samples.append(sample)
    report = replay.summary(records)
    if replay.roles:
        report['squad_roles'] = replay.roles
    if revision in ('mission-report-v171', 'mission-report-v172', 'mission-report-v173', 'mission-report-v174', 'mission-report-v175', 'mission-report-v176', 'mission-report-v177', 'mission-report-v178', 'mission-report-v179', 'mission-report-v180', 'mission-report-v181', 'mission-report-v182', 'mission-report-v183', 'mission-report-v184', 'mission-report-v185', 'mission-report-v186', 'mission-report-v187', 'mission-report-v188', 'mission-report-v189', 'mission-report-v190', 'mission-report-v191', 'mission-report-v192', 'mission-report-v193', 'mission-report-v194', 'mission-report-v195', 'mission-report-v196', 'mission-report-v197', 'mission-report-v198', 'mission-report-v199', 'mission-report-v200', 'mission-report-v201', 'mission-report-v202', 'mission-report-v203', 'mission-report-v204', 'mission-report-v205', 'mission-report-v206', 'mission-report-v207', 'mission-report-v208') and start.get('full_intel_enabled') is True:
        if effects := list(effect_samples(records, conflicts, broken_after)):
            report['effect_samples'] = effects
    if profiles:
        report['enemy_profiles'] = profiles
    if samples:
        report['unit_stats'] = samples
    return report


def grenade_line(offer):
    """Distinguish a tested center from an area candidate, order or confirmed result."""
    scans = offer.get('grenade_scans', ())
    identity = {key: {-1: 'unknown', 0: 'no_ref'}.get(offer[key], offer[key]) for key in SOURCES}
    line = (f"  {offer['ability']} unit={offer['unit']} ability_id={offer['ability_id']} "
            f"weapon={identity['source_weapon_id']} ammo={identity['source_ammo_id']} "
            f"evaluation={offer['evaluation']} candidates={len(offer['candidates'])} "
            f"orders={len(offer['orders'])} results="
            f"{sum(o['outcome']['status'] == 'matched_result' for o in offer['orders'])}")
    if not scans:
        return line + ' no recorded point scan'
    last = scans[-1]
    line += (f" scans={len(scans)} latest_decision={last['decision']} "
             f"tested={last['tested']} accepted_points={last['accepted_points']}")
    if 'best_point' in last:
        line += f" best_point={last['best_point']} score={last['best_score']}"
    if 'rejected_point' in last:
        line += (f" last_rejected_point={last['rejected_point']} "
                 f"stage={last['stage']} reason={last['reason']}")
    return line


def grenade_lines(report):
    """Bound the text preview. All distinct observations remain in the JSON offer states."""
    offers = [o for o in report['offers'] if o['ability'].casefold() in ('launchgrenade', 'throwgrenade')]
    merged = [i for i in report['items'] if any(obs['merged'] for obs in i['observations'])]
    limits = sum(g['reason'] == 'grenade_offer_limit' for g in report['gaps'])
    if not (offers or merged or limits):
        return []
    lines = [f"  Grenade offer states={len(offers)}, point rejections without a score="
             f"{report['counts']['evaluations'].get('point_rejected', 0)}, truncated scans={limits}"]
    lines.extend(grenade_line(o) for o in offers[:16])
    if len(offers) > 16:
        lines.append(f"  Additional grenade offer states in JSON={len(offers) - 16}")
    if merged:
        pairs = ', '.join(f"{i['unit']}/{i['item_id']}" for i in merged[:16])
        lines.append(f"  Observed merged stock={len(merged)} (unit/item, up to 16) {pairs}")
    return lines


def combat_lines(offers):
    """Report bounded examples of non-winning scores and vetoes without identifying rejected targets."""
    shown = 0
    for offer in offers:
        for check in offer['checks']:
            if check.get('kind') != 'combat_check':
                continue
            outcome = f"score={check['score']}" if 'score' in check else f"rejected={check['gate']}"
            yield (f"  Combat check unit={offer['unit']} ability={offer['ability']} id={offer['ability_id']} "
                   f"slot={check['target_index']} decision={check['decision']} {outcome}")
            shown += 1
            if shown == 16:
                return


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
        *role_lines(report.get('squad_roles', ())),
        *stat_lines(report.get('unit_stats', ())),
        *combat_lines(report.get('offers', ())),
        *missing_lines(report.get('offers', ())),
        *effect_lines(report.get('effect_samples', ())),
        *cone_lines(report.get('enemy_profiles', ())),
        *modifier_lines(report.get('items', ())),
        *(f"  Enemy potential unit={p['enemy']} seq={p['seq']} weapon={p['primary_weapon']} "
          f"offense={p['aim']} weapon aim={p['weapon_aim']} control={p['control']} "
          f"nominal control ticks={p['mind_control_nominal_turns']} area={p['area']} support={p['support']} "
          f"exposure={p['target_threat']} direct kill weight={p['direct_kill_threat']}"
          for p in report.get('enemy_profiles', ())[:12]),
    ]
