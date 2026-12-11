"""Join Legacy upgrade offers, human commits, and observed next-mission loadouts."""

from collections import Counter, defaultdict


SESSION_PREFIX = 'legacy-upgrades-'
HEADERS = {'legacy_upgrade_offers', 'legacy_upgrade_choice', 'legacy_upgrade_loaded'}
VARIANT_SLOTS = {'einvslot_primaryweapon', 'einvslot_secondaryweapon'}
PRESENT = {'applied', 'already_present', 'baseline_present', 'prior_choice_possible', 'present_without_comparison'}


def as_name(value):
    """Normalize a serialized Unreal name without treating None as a template."""
    return value.casefold() if isinstance(value, str) and value.casefold() != 'none' else ''


def names(value):
    """Read a bounded list of template identifiers in native order."""
    if not isinstance(value, str) or not value:
        return ()
    return tuple(as_name(part) for part in value.split(','))


def read_gear(value):
    """Decode the occupied inventory slot, actual template and optional ancestors."""
    if not isinstance(value, str) or not value:
        return []
    items = []
    for token in value.split(','):
        slot, separator, lineage = token.partition(':')
        chain = tuple(as_name(part) for part in lineage.split('>'))
        if not separator or not slot or not all(chain):
            return None
        items.append((slot.casefold(), chain))
    return items


def fragment(records, invalid_sequences):
    """Read one independent UI observation and detect missing or inconsistent members."""
    ordered = sorted(records, key=lambda row: row['seq'])
    header = ordered[0]
    if header['seq'] != 1 or header['event'] not in HEADERS or 1 in invalid_sequences:
        return None
    run, ladder, rung = (header.get(key) for key in ('legacy_run', 'ladder_index', 'rung'))
    if not isinstance(run, str) or not run.startswith('legacy-') or type(ladder) is not int or type(rung) is not int or rung < 1:
        return None
    if header['event'] == 'legacy_upgrade_loaded' and header.get('loaded_rung') != rung + 1:
        return None
    crew, rules = {}, []
    conflict = bool(invalid_sequences) or any(row['seq'] != n for n, row in enumerate(ordered, 1))
    rule_gap = False
    for row in ordered[1:]:
        if row['seq'] in invalid_sequences:
            continue
        if row['event'] == 'legacy_upgrade_unit':
            slot = row.get('squad_slot')
            if type(slot) is not int or slot < 0 or slot >= 24 or slot in crew:
                conflict = True
            else:
                crew[slot] = row
        elif row['event'] == 'legacy_upgrade_rule':
            rules.append(row)
        elif row['event'] == 'legacy_upgrade_rules_gap':
            rule_gap = True
    count = header.get('squad_count')
    complete_squad = (not conflict and header.get('squad_complete') is True
                      and type(count) is int and len(crew) == count and set(crew) == set(range(count)))
    complete_rules = not conflict and not rule_gap and ordered[-1]['event'] == 'legacy_upgrade_end'
    return {'key': (run, ladder, rung, names(header.get('prior'))), 'header': header, 'crew': crew,
            'rules': rules, 'complete_rules': complete_rules, 'complete_squad': complete_squad, 'conflict': conflict}


def signature(observation):
    """Identify equivalent focus/reopen snapshots independently of their log fragment IDs."""
    def fields(row):
        """Compare only recorded evidence, excluding each row's transport metadata."""
        return tuple(sorted((key, value) for key, value in row.items()
                            if key not in {'session', 'seq', 'log_file', 'log_line', 'decision', 'v'}))

    return (fields(observation['header']), tuple(fields(row) for _, row in sorted(observation['crew'].items())),
            tuple(sorted(fields(row) for row in observation['rules'])), observation['complete_rules'],
            observation['complete_squad'], observation['conflict'])


def unique_observation(observations):
    """Reject different snapshots rather than mixing retries or incomplete observations."""
    clean = [observation for observation in observations if not observation['conflict']]
    distinct = {signature(observation): observation for observation in clean}
    return next(iter(distinct.values())) if len(distinct) == 1 else None


def applies_to(rule, soldier_class):
    """Use the stock empty-or-exact class filter for an installed rule."""
    return rule.get('class_filter') in ('', None) or as_name(rule['class_filter']) == as_name(soldier_class)


def matching_equipment(items, item, slot):
    """Match exact slots and the native higher-tier variant path for handheld weapons."""
    return [chain[0] for actual_slot, chain in items if actual_slot == slot
            and (chain[0] == item or (slot in VARIANT_SLOTS and item in chain[1:]))]


def rule_evidence(rule, before, after, prior_rules, complete_rules, choice_confirmed):
    """Attribute an observed gain only when matching evidence excludes baseline sources."""
    item, slot, kind = (as_name(rule.get(key)) for key in ('item', 'item_slot', 'item_kind'))
    evidence = {'item': item, 'slot': slot, 'kind': kind, 'status': 'unknown', 'observed_items': []}
    if not item or kind not in {'attachment', 'equipment'} or not after or after.get('inventory_complete') is not True:
        return evidence
    if kind == 'attachment' and type(after.get('primary_slots')) is int and after['primary_slots'] == 0:
        return evidence | {'status': 'not_eligible'}
    after_gear = read_gear(after.get('gear'))
    if after_gear is None:
        return evidence
    if kind == 'attachment':
        present = [name for name in names(after.get('attachments')) if name == item]
    else:
        present = matching_equipment(after_gear, item, slot)
    evidence['observed_items'] = present
    if not present:
        return evidence | {'status': 'not_observed'}
    baseline = names(after.get('base_gear'))
    if kind == 'equipment' and (item in baseline or any(name in baseline for name in present)):
        return evidence | {'status': 'baseline_present'}
    for earlier in prior_rules:
        if (as_name(earlier.get('item_kind')) == kind and as_name(earlier.get('item_slot')) == slot
                and applies_to(earlier, after.get('soldier_class'))
                and (as_name(earlier.get('item')) == item or (kind == 'equipment'
                     and set(present).intersection(matching_equipment(after_gear, as_name(earlier.get('item')), slot))))):
            return evidence | {'status': 'prior_choice_possible'}
    if (not before or before.get('inventory_complete') is not True or not complete_rules or not choice_confirmed
            or (kind == 'equipment' and after.get('base_known') is not True)):
        return evidence | {'status': 'present_without_comparison'}
    prior_gear = read_gear(before.get('gear'))
    if prior_gear is None:
        return evidence | {'status': 'present_without_comparison'}
    prior_count = (names(before.get('attachments')).count(item) if kind == 'attachment'
                   else len(matching_equipment(prior_gear, item, slot)))
    return evidence | {'status': 'applied' if len(present) > prior_count else 'already_present'}


def slot_report(slot, before, after, selected_rules, prior_rules, complete_rules, choice_confirmed):
    """Compare only the native corresponding surviving soldier, detailing replacements separately."""
    before_known = bool(before and before.get('unit_status') == 'observed')
    after_known = bool(after and after.get('unit_status') == 'observed')
    if before and after and before.get('unit_status') == after.get('unit_status') == 'excluded':
        return None
    continuous = (before_known and after_known and before.get('alive') is True
                  and as_name(before.get('unit_template')) == as_name(after.get('unit_template'))
                  and as_name(before.get('soldier_class')) == as_name(after.get('soldier_class')))
    continuity = 'same_slot' if continuous else 'unverified'
    if after_known and before_known and before.get('alive') is False:
        continuity = 'replacement'
    soldier_class = after.get('soldier_class') if after_known else (before.get('soldier_class') if before_known else None)
    entry = {'slot': slot, 'soldier_class': soldier_class, 'continuity': continuity, 'added': None, 'removed': None,
             'attachments_added': None, 'attachments_removed': None, 'expected': []}
    if continuous and before.get('inventory_complete') is True and after.get('inventory_complete') is True:
        before_gear, after_gear = read_gear(before.get('gear')), read_gear(after.get('gear'))
        if before_gear is not None and after_gear is not None:
            old = Counter(f'{loc}:{chain[0]}' for loc, chain in before_gear)
            new = Counter(f'{loc}:{chain[0]}' for loc, chain in after_gear)
            old_mods = Counter(names(before.get('attachments')))
            new_mods = Counter(names(after.get('attachments')))
            entry.update(added=sorted((new - old).elements()), removed=sorted((old - new).elements()),
                         attachments_added=sorted((new_mods - old_mods).elements()),
                         attachments_removed=sorted((old_mods - new_mods).elements()))
    for rule in selected_rules:
        if soldier_class is None or applies_to(rule, soldier_class):
            entry['expected'].append(rule_evidence(rule, before if continuous else None,
                                                  after if after_known else None, prior_rules,
                                                  complete_rules, choice_confirmed))
    return entry


def application_status(soldiers, complete):
    """Summarize confirmed gains, partial evidence and actual absences separately."""
    states = [item['status'] for soldier in soldiers for item in soldier['expected'] if item['status'] != 'not_eligible']
    if states and all(state == 'applied' for state in states) and complete:
        return 'confirmed'
    if any(state == 'applied' for state in states) or (any(state in PRESENT for state in states)
                                                     and any(state not in PRESENT for state in states)):
        return 'partial'
    if states and all(state in PRESENT for state in states):
        return 'equipped_unattributed'
    if states and all(state == 'not_observed' for state in states) and complete:
        return 'not_observed'
    if not states and complete:
        return 'not_eligible'
    return 'unknown'


def summarize_transition(key, group):
    """Join exact ledger prefixes and the immediately following native rung."""
    run, ladder, rung, prior = key
    offer = unique_observation(group.get('legacy_upgrade_offers', ()))
    loaded = unique_observation(group.get('legacy_upgrade_loaded', ()))
    commits = [observation for observation in group.get('legacy_upgrade_choice', ())
               if observation['header'].get('choice_status') == 'committed']
    commit = unique_observation(commits)
    before_crew, after_crew = offer['crew'] if offer else {}, loaded['crew'] if loaded else {}
    offers = [as_name(offer['header'].get(field)) for field in ('offer_left', 'offer_right')] if offer else []
    choice = as_name(commit['header'].get('choice')) if commit else ''
    carried = as_name(loaded['header'].get('carried_choice')) if loaded else ''
    side = commit['header'].get('side') if commit else None
    expected_choice = {'left': offers[0], 'right': offers[1]} if offers else {}
    confirmed_choice = bool(choice and (expected_choice.get(side) == choice
                                        or (side == 'unknown' and offers == [choice, choice])))
    reasons = []
    if not offer:
        reasons.append('offers_unavailable')
    if not confirmed_choice:
        reasons.append('choice_unavailable')
    if not loaded:
        reasons.append('next_mission_unavailable')
    if loaded and (not offer or not offer['complete_squad'] or not loaded['complete_squad']):
        reasons.append('incomplete_squad')
    if loaded and not loaded['complete_rules']:
        reasons.append('incomplete_upgrade_rules')
    confirmed_application = confirmed_choice and carried == choice and loaded is not None
    if loaded and confirmed_choice and carried != choice:
        reasons.append('carried_choice_mismatch')
    rules = loaded['rules'] if loaded else []
    selected = [rule for rule in rules if carried and as_name(rule.get('template')) == carried]
    if carried and not selected:
        reasons.append('selected_rules_unavailable')
    previous = [rule for rule in rules if as_name(rule.get('template')) in prior]
    soldiers = []
    for slot in sorted(set(before_crew) | set(after_crew)):
        soldier = slot_report(slot, before_crew.get(slot), after_crew.get(slot), selected, previous,
                              bool(loaded and loaded['complete_rules']), confirmed_application)
        if soldier is not None:
            soldiers.append(soldier)
    complete = confirmed_application and bool(selected) and not reasons
    return {'run': run, 'ladder_index': ladder, 'rung': rung, 'next_rung': rung + 1,
            'prior_choices': list(prior), 'offers': offers, 'choice': choice if confirmed_choice else None,
            'side': side if confirmed_choice else None, 'carried_choice': carried or None,
            'application_status': application_status(soldiers, complete), 'soldiers': soldiers, 'reasons': reasons}


def summarize_legacy_upgrades(fragments, invalid_by_session):
    """Group observation fragments without treating them as tactical sessions."""
    groups = defaultdict(lambda: defaultdict(list))
    for session, records in fragments.items():
        observation = fragment(records, invalid_by_session.get(session, set()))
        if observation is not None:
            groups[observation['key']][observation['header']['event']].append(observation)
    return [summarize_transition(key, group) for key, group in sorted(groups.items())]


def upgrade_summary_lines(transitions):
    """Show results for each transition and the observed equipment per matching soldier."""
    if transitions:
        yield 'Legacy upgrade observations'
    for step in transitions:
        offers = step['offers'] or ['?', '?']
        yield (f"  Ladder {step['ladder_index']}, run {step['run']}, rung {step['rung']} to {step['next_rung']}. "
               f"Left={offers[0]}, right={offers[1]}, choice={step['choice'] or '?'}, side={step['side'] or '?'}, "
               f"carried={step['carried_choice'] or '?'}, application={step['application_status']}.")
        if step['reasons']:
            yield '    Evidence gaps ' + ', '.join(step['reasons']) + '.'
        for soldier in step['soldiers']:
            changes = [f'{label}={", ".join(soldier[key])}' for label, key in (
                ('added', 'added'), ('removed', 'removed'), ('attachments added', 'attachments_added'),
                ('attachments removed', 'attachments_removed'),
            ) if soldier[key]]
            if soldier['expected']:
                outcomes = ', '.join(f"{item['item']}={item['status']}" for item in soldier['expected'])
                changes.append(outcomes)
            if changes:
                yield f"    Squad slot {soldier['slot'] + 1} ({soldier['soldier_class'] or '?'}) " + '. '.join(changes) + '.'
