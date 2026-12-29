"""#442. Exercise the v125 equipment replay, native doubles, ZIP reader and both outputs."""
from types import SimpleNamespace as NS
import unittest

import test_equipment_identity_v125 as equipment
import test_recorder_native_damage as native
from test_live_unit_stats import UCArray
from test_mission_evidence_v101 import LOG, cli, render


START = 'start|revision=mission-report-v125|history=40|mission=Test'
D1 = 'decision|turn=4|history=42'
D2 = 'decision|turn=4|history=47'
GEAR = 'equipment|unit=1|history=42|complete=True|gear=g/50:eInvSlot_SecondaryWeapon:0:Launcher' \
       '/51:eInvSlot_Utility:0:Frag/52:eInvSlot_Utility:0:Frag/53:eInvSlot_Armor:0:Vest' \
       '/54:eInvSlot_Utility:1:Frag|sealed=1'
BATCH = 'ability_set|unit=1|history=42|base=0|slots=s,x|sealed=1'
OFFER = 'ability|unit=1|batch=4|slot=0|ability_id=201|ability=LaunchGrenade|code=AA_Success' \
        '|input=True|freeaim=True|targets=0|target_index=-1|target_ids=t|handler=grenade' \
        '|source_weapon_id=50|source_ammo_id=51|sealed=1'
ACTION = 'unit=1|ability=LaunchGrenade|ability_id=201|target=0|target_index=0|score=38.5'
CANDIDATE = 'candidate|kind=grenade|' + ACTION
ORDER = 'chosen|kind=area|' + ACTION + '|accepted=True'
RESULT = 'result|source=1|source_scope=friendly|turn=4|history=44|ability=LaunchGrenade' \
         '|ability_id=201|target=0|hit=eHit_Miss|interruption=eInterruptionStatus_None'
BASE = [(0, START), (1, D1), (1, GEAR), (1, BATCH), (1, OFFER)]


def session(rows, name='test'):
    """Read one synthetic timeline through the normal summary pipeline."""
    return LOG.analyze_logs([('Launch.log', render(rows, name))])['sessions'][0]


def report(*events):
    """Continue the common single-grenade timeline inside D1."""
    return session(BASE + [(1, e) for e in events])['equipment_evidence']


def grenade_log():
    """Submit the second instance on a native double. The result arrives before the receipt."""
    gear = equipment.EquipmentIdentity()
    gear.setUp()
    actor, env = gear.actor, gear.env
    env['Emit']('start', '|revision=mission-report-v125|history=40|mission=Test')
    env['Emit']('decision', '|turn=4|history=42')
    gear.equipment()
    gear.fx.observe(actor, 0)
    for index, action in enumerate(gear.actions):
        env['CandidateAction'](actor, 'grenade', action, -1, 50+index)
    chosen = gear.actions[1]
    env['PrepareChosenArea'](actor, chosen, -1, 51, NS(X=3, Y=4, Z=5), UCArray())
    del gear.objects[52], gear.objects[202], actor.InventoryItems[2]
    gear.equipment()
    damage = native.NativeDamageRecorderTests()
    damage.setUp()
    damage.uc.update(SessionID=env['SessionID'], Sequence=env['Sequence'], HistoryCursor=42,
                     LastNativeDamageHistory=42, OwnerPlayerID=actor.GetAssociatedPlayerID())
    source = native.unit(actor.ObjectID, owner=actor.GetAssociatedPlayerID())
    context = native.NativeContext('ability', actor.ObjectID, extra=[72, 73])
    context.InputContext.AbilityTemplateName = 'LaunchGrenade'
    context.InputContext.AbilityRef = native.ref(202)
    context.ResultContext.MultiTargetHitResults[1] = 'eHit_Miss'
    damage.history.put(42, native.NativeContext('other'), (source,))
    damage.history.visibility[42] = [72, 73]
    damage.history.put(43, context, (source,))
    damage.drain()
    gear.fx.lines.extend(damage.logs)
    env['Sequence'] = damage.uc['Sequence']
    env['ChosenAction'](actor, chosen, -1, 51, True)
    return '\n'.join(gear.fx.lines)


class EquipmentReportTests(unittest.TestCase):
    """Verify strict instance attribution and conservative interpretation of missing data."""

    def test_team_snapshot_before_receipt(self):
        """Only observations available at decision time supply a role, including AA_NoTargets."""
        unit = 'unit|id=1|scope=friendly|ap=2|alive=True|removed=False|incapacitated=False|mind_controlled=False|panicked=False'
        rows = list(BASE)
        rows[0] = (0,START.replace('v125','v188'))
        rows.extend([(1,unit),(1,unit.replace('id=1','id=2').replace('friendly','visible_enemy')),
                     (2,D2),(2,unit.replace('ap=2','ap=0')),(3,D2.replace('47','49'))])
        for kind, code, targets, role in (('LaunchGrenade','AA_Success',0,'prepare'),
                ('SniperStandardFire','AA_NoTargets',0,'no_confirmed_option'),
                ('SniperStandardFire','AA_Success',1,'direct')):
            line = OFFER.replace('LaunchGrenade',kind).replace('AA_Success',code)
            if code != 'AA_Success':
                line = line.replace('input=True','input=False')
            if targets:
                line = line.replace('targets=0','targets=1').replace('target_ids=t','target_ids=t/21')
            rows[4] = (1,line)
            data = session(rows)
            before, after = data['equipment_evidence']['squad_roles']
            self.assertEqual((role, 'spent'), (before['role'],after['role']))
            self.assertEqual(1,before['unit'])
            if code != 'AA_Success':
                self.assertEqual(code,before['shot_gates'][kind])

    def test_sweep_revisions_preserve_equipment_evidence(self):
        """Check all revisions in one ZIP run with independent sessions sharing the same native IDs."""
        original = grenade_log()
        session_id = LOG.parse_record(original.splitlines()[0])['session']
        versions = {}
        for version in range(125, 145):
            current = original.replace("mission-report-v125", f"mission-report-v{version}")
            versions[str(version)] = current.replace(f"|session={session_id}|", f"|session={version}|")
        _, result = cli(*versions.values())
        sessions = {run['session']: run for run in result['sessions']}
        self.assertEqual(versions.keys(), sessions.keys())
        self.assertEqual(1, sessions['125']['equipment_evidence']['counts']['resolved'])
        for version in range(126, 145):
            with self.subTest(version=version):
                run = sessions[str(version)]
                self.assertEqual(f'mission-report-v{version}', run['records'][0]['revision'])
                self.assertEqual(sessions['125']['equipment_evidence'], run['equipment_evidence'])

    def test_recorded_grenades_through_zip_and_duplicate_backup(self):
        """One selected grenade, two victims and two copies still give one outcome."""
        log = grenade_log()
        text, output = cli(log, log)
        run, = output['sessions']
        self.assertEqual(len(run['records']), output['duplicate_records'])
        data = run['equipment_evidence']
        self.assertIn('Equipment items=4, without observed offer=1, distinct offer states=2', text)
        self.assertIn('Linked orders=1, accepted=1, confirmed results=1', text)
        first, second = data['offers']
        self.assertEqual([201, 202], [o['ability_id'] for o in (first, second)])
        self.assertEqual([51, 52], [o['source_ammo_id'] for o in (first, second)])
        self.assertEqual([50, 50], [o['source_weapon_id'] for o in (first, second)])
        self.assertEqual([50, 51], [o['candidates'][0]['score'] for o in (first, second)])
        self.assertEqual([], first['orders'])
        self.assertNotIn(52, data['equipment'][-1]['item_ids'])
        order, = second['orders']
        self.assertEqual(second['seq'], order['offer_seq'])
        result = order['outcome']
        self.assertLess(result['seq'], order['seq'])
        self.assertEqual([(72, 'eHit_Success'), (73, 'eHit_Miss')],
                         [(r['target'], r['hit']) for r in result['targets']])
        self.assertEqual([], data['unlinked'] + data['gaps'])
        self.assertEqual(1, run['accepted_actions'])

    def test_reorder_checkpoint_changed_source_and_reuse(self):
        """Only a real change in one reference adds an observed state."""
        other = OFFER.replace('201', '202').replace('slot=0', 'slot=1').replace('ammo_id=51', 'ammo_id=52')
        pair = BATCH.replace('slots=s,x', 'slots=s,x,x')
        rows = BASE[:3] + [(1, e) for e in (
            pair, OFFER, other, BATCH.replace('base=0|slots=s,x', 'base=4|slots=s,1,0'),
            pair, OFFER.replace('batch=4', 'batch=8'), other.replace('batch=4', 'batch=8'),
            BATCH.replace('base=0|slots=s,x', 'base=8|slots=s,x,1'),
            OFFER.replace('batch=4', 'batch=11').replace('ammo_id=51', 'ammo_id=52'),
            'marker|kind=grenade_scan|details=unit=1 range=1 blast=2', CANDIDATE, ORDER, RESULT)]
        data = session(rows)['equipment_evidence']
        self.assertEqual(3, data['counts']['offer_states'])
        self.assertEqual([5, 6, 12], [o['seq'] for o in data['offers']])
        self.assertFalse(any(o['checks'] for o in data['offers']))
        current = data['offers'][-1]
        self.assertEqual(52, current['source_ammo_id'])
        self.assertEqual('eHit_Miss', current['orders'][0]['outcome']['hit'])
        self.assertEqual([53, 54], [i['item_id'] for i in data['items'] if not i['observed_offer']])
        self.assertTrue(data['items'][-1]['observations'][0]['merged'])

        # A local rejection under the original ID now belongs only to its
        # current source, even though the same ability used 51 earlier.
        current_rows = [(d, line.replace('v125', 'v141')) for d, line in rows]
        evidence = ('grenade_offer|unit=1|history=42|batch=11|ability_id=201|ability=LaunchGrenade'
                    '|source_weapon_id=50|source_ammo_id=52|tested=2|accepted_points=1|best_point=2'
                    '|best_score=38.5|rejected_point=1|stage=range|reason=outside_weapon_range|sealed=1')
        current_rows.insert(12, (1, evidence))
        observed = session(current_rows)
        first, other, rebound = observed['equipment_evidence']['offers']
        self.assertNotIn('grenade_scans', first)
        self.assertNotIn('grenade_scans', other)
        self.assertEqual(12, rebound['grenade_scans'][0]['offer_seq'])
        self.assertEqual(52, rebound['source_ammo_id'])
        self.assertEqual('eHit_Miss', rebound['orders'][0]['outcome']['hit'])
        self.assertEqual({'range': 1, 'blast': 2}, observed['grenade_diagnostics']['totals'])

    def test_same_offer_used_twice_with_late_result(self):
        """Actual distinct dispatches survive grouping, using native clocks for a late reply."""
        run = session(BASE + [(1, ORDER), (2, D2), (2, RESULT), (2, ORDER),
                              (2, RESULT.replace('history=44', 'history=48'))])
        data = run['equipment_evidence']
        self.assertEqual((1, 2), (data['counts']['offer_states'], data['counts']['resolved']))
        self.assertEqual([44, 48], [o['outcome']['history'] for o in data['offers'][0]['orders']])

    def test_legacy_match_cannot_prove_item_identity(self):
        """The old decision summary may pair a name match without a positive result ID."""
        for replacement in ('', '|ability_id=0', '|ability_id=202', '|ability_id=True'):
            result = RESULT.replace('|ability_id=201', replacement)
            run = session(BASE+[(1, ORDER), (1, result)])
            if not replacement:
                self.assertEqual('matched_result', run['decision_evidence']['decisions'][0]['status'])
            evidence = run['equipment_evidence']
            self.assertEqual(1, evidence['counts']['accepted'])
            self.assertEqual(0, evidence['counts']['resolved'])
            self.assertNotIn('hit', evidence['offers'][0]['orders'][0]['outcome'])
        for bad in (ORDER.replace('201', '202'), ORDER.replace('|ability_id=201', ''),
                    ORDER.replace('LaunchGrenade', 'Other'), ORDER.replace('unit=1', 'unit=2')):
            data = report(bad, RESULT)
            self.assertEqual(0, data['counts']['orders'])
            self.assertEqual(1, len(data['unlinked']))

    def test_no_outcome_on_rejection_interruption_or_manual_action(self):
        """An engine refusal and an accepted order without a resolved frame stay distinct."""
        cases = [(ORDER.replace('True', 'False'), RESULT, 'rejected'),
                 (ORDER, RESULT.replace('result|', 'interrupted|'), 'accepted_no_result'),
                 (ORDER, RESULT.replace('friendly', 'visible_enemy'), 'accepted_no_result'),
                 (ORDER, RESULT.replace('target=0', 'target=8'), 'accepted_no_result')]
        for choice, result, status in cases:
            entry, = report(choice, result)['offers'][0]['orders']
            self.assertEqual(status, entry['outcome']['status'])
        self.assertEqual(0, report(RESULT)['counts']['orders'])
        self.assertEqual(0, report(ORDER, 'marker|kind=autoplay_stop|turn=4|history=43',
                                   RESULT)['counts']['resolved'])

    def test_diagnostic_recipient_and_native_slot(self):
        """A per-patient rejection belongs only to the same ability and primary target."""
        detail = OFFER.replace('LaunchGrenade', 'RevivalProtocol').replace('freeaim=True', 'freeaim=False')
        detail = detail.replace('targets=0', 'targets=1').replace('target_ids=t', 'target_ids=t/23')
        detail = detail.replace('grenade', 'combat').replace('ammo_id=51', 'ammo_id=0')
        check = 'marker|kind=revival_evaluation|details=unit=1 ability_id=201 target_index=0 target=23 gate='
        rows = BASE[:-1] + [(1, e) for e in (detail, check+'no_revival_state', check+'qualified score=42.5',
                check.replace('target=23', 'target=24')+'other_target',
                check.replace('201', '202')+'other_id', check+'bad ability_id=202', check+'bad score=nan')]
        data = session(rows)['equipment_evidence']
        self.assertEqual(2, len(data['unlinked']))
        rejected, accepted = data['offers'][0]['checks']
        self.assertEqual(('no_revival_state', 6, 23), (rejected['gate'], rejected['seq'], rejected['target']))
        self.assertEqual(42.5, accepted['score'])

    def test_unknown_reference_passive_unhandled_and_unavailable(self):
        """Show unresolved, absent, merged and non-input sources without guessing an item."""
        for code, evaluation in (('AA_NoTargets', 'unavailable'), ('AA_Success', 'no_recorded_evaluation')):
            for ammo, expected in ((0, 0), (-1, -1), (54, -1), (70, -1), (51, 51)):
                detail = OFFER.replace('ammo_id=51', f'ammo_id={ammo}').replace('AA_Success', code)
                data = session(BASE[:-1]+[(1, detail)])['equipment_evidence']
                offer, = data['offers']
                self.assertEqual((evaluation, expected, 50),
                                 (offer['evaluation'], offer['source_ammo_id'], offer['source_weapon_id']))
        for changed, expected in ((OFFER.replace('input=True', 'input=False'), 'not_input'),
                                  (OFFER.replace('handler=grenade', 'handler=unhandled'), 'unhandled')):
            detail = changed.replace('weapon_id=50', 'weapon_id=0').replace('ammo_id=51', 'ammo_id=0')
            data = session(BASE[:-1]+[(1, detail)])['equipment_evidence']
            self.assertEqual({expected: 1}, data['counts']['evaluations'])
            self.assertFalse(any(i['observed_offer'] for i in data['items']))

    def test_inventory_and_history_gaps(self):
        """Incomplete reads can prove listed items only. An invalid read breaks the live chain."""
        partial = GEAR.replace('complete=True', 'complete=False').replace('/51:eInvSlot_Utility:0:Frag', '')
        data = session(BASE[:2]+[(1, partial)]+BASE[3:])['equipment_evidence']
        self.assertEqual(['partial_equipment'], [g['reason'] for g in data['gaps']])
        offer, = data['offers']
        self.assertEqual((50, -1), (offer['source_weapon_id'], offer['source_ammo_id']))
        self.assertEqual(0, report(partial, ORDER, RESULT)['counts']['orders'])
        empty = report('equipment|unit=1|history=42|complete=True|gear=g|sealed=1')
        self.assertEqual([], empty['equipment'][-1]['item_ids'])
        for bad in (GEAR.replace('sealed=1', ''), GEAR.replace('history=42', 'history=-1'),
                    GEAR.replace('/51:', '/52:'), GEAR.replace('Frag', 'bad:name'),
                    GEAR.replace('Utility', 'Loot'), GEAR.replace('Frag', 'x'*600),
                    GEAR.replace('history=42', 'history=40'), 'ability_gap|unit=1|reason=cache',
                    'limit|max_records=100', 'recording_context_lost|history=42'):
            data = report(CANDIDATE, bad.rstrip('|'), ORDER, RESULT)
            self.assertTrue(data['gaps'], bad)
            self.assertEqual(0, data['counts']['resolved'], bad)

    def test_missing_and_conflicting_records(self):
        """Interleaved copies do not repair a contradiction in the original sequence."""
        lines = render(BASE+[(1, CANDIDATE), (1, ORDER), (1, RESULT)]).splitlines()
        for content in (lines[:5]+lines[6:], lines[:6]+['APXREC|v=1|session=sample|broken']+lines[6:],
                        lines+[lines[2].replace('Frag', 'Other')], lines+[lines[4].replace('201', '202')]):
            data = LOG.analyze_logs([('Launch.log', '\n'.join(content))])['sessions'][0]['equipment_evidence']
            self.assertTrue(data['gaps'])
            self.assertEqual(0, data['counts']['resolved'])
        torn = lines[:5] + [lines[5].partition('event=')[0]+'event=equip'] + lines[6:]
        data = LOG.analyze_logs([('Launch.log', '\n'.join(torn))])['sessions'][0]['equipment_evidence']
        self.assertEqual('incomplete_equipment_identity', data['gaps'][0]['reason'])
        self.assertEqual(0, data['counts']['orders'])
        split = report(ORDER, 'limit|max_records=100', RESULT)
        self.assertEqual(0, split['counts']['resolved'])

    def test_isolation_and_old_reports(self):
        """Identical IDs across sessions or units cannot establish a shared inventory."""
        old = render([(0, START.replace('v125', 'v111')), (1, 'ability|unit=1|ability=LaunchGrenade')], 'a')
        second = render(BASE, 'b')
        third = render(BASE[:2]+[(1, GEAR.replace('unit=1', 'unit=2'))]+BASE[3:], 'c')
        legacy, complete, unknown = LOG.analyze_logs([('Launch.log', '\n'.join((old,second,third)))])['sessions']
        self.assertNotIn('equipment_evidence', legacy)
        self.assertEqual(51, complete['equipment_evidence']['offers'][0]['source_ammo_id'])
        self.assertEqual(-1, unknown['equipment_evidence']['offers'][0]['source_ammo_id'])
        self.assertFalse(any(i['observed_offer'] for i in unknown['equipment_evidence']['items']))
        self.assertIn('equipment_evidence', session([(0, START)]))

    def test_target_permutation_has_one_state_and_uses_current_slot(self):
        """Do not count UI ordering. The target check still uses the new slot order."""
        detail = OFFER.replace('freeaim=True', 'freeaim=False').replace('targets=0', 'targets=2')
        detail = detail.replace('LaunchGrenade', 'Stasis').replace('target_ids=t', 'target_ids=t/31+3+2/32')
        newer = detail.replace('batch=4', 'batch=7').replace('31+3+2/32', '32/31+2+3')
        action = CANDIDATE.replace('LaunchGrenade', 'Stasis').replace('target=0', 'target=32')
        marker = 'marker|kind=stasis_evaluation|details=unit=1 ability_id=201 target=31 gate=immune score=-10000'
        rows = BASE[:-1]+[(1, e) for e in (detail, marker, BATCH, newer)]
        offer, = session(rows)['equipment_evidence']['offers']
        self.assertEqual('target_checked', offer['evaluation'])
        data = session(rows+[(1, action), (1, action.replace('target=32', 'target=31'))])['equipment_evidence']
        offer, = data['offers']
        self.assertEqual('scored', offer['evaluation'])
        self.assertEqual([8], [r['offer_seq'] for r in offer['candidates']])
        self.assertEqual(1, len(data['unlinked']))

    def test_delayed_inventory_cannot_backfill_a_reference(self):
        """Recovery by reordering an old list cannot introduce an item after the fact."""
        empty = GEAR.partition('gear=')[0]+'gear=g|sealed=1'
        reuse = BATCH.replace('base=0|slots=s,x', 'base=4|slots=s,0')
        data = session(BASE[:2]+[(1, empty), *BASE[3:], (1, GEAR), (1, reuse)])['equipment_evidence']
        unknown, = data['offers']
        self.assertEqual((-1, -1), (unknown['source_ammo_id'], unknown['source_weapon_id']))
        self.assertTrue(all(not item['observed_offer'] for item in data['items']))
        data = report(RESULT, empty, ORDER)
        self.assertEqual(1, data['counts']['resolved'])
        rows = BASE[:2]+[(1, RESULT), (1, GEAR), (1, BATCH), (1, OFFER.replace('batch=4', 'batch=5')), (1, ORDER)]
        self.assertEqual(0, session(rows)['equipment_evidence']['counts']['orders'])

    def test_invalidated_source_and_fresh_observation(self):
        """Separate a pending choice with conflicting sources from a fresh post-gap chain."""
        switched = OFFER.replace('ammo_id=51', 'ammo_id=52').replace('batch=4', 'batch=7')
        data = report(CANDIDATE, BATCH, switched, ORDER, RESULT)
        self.assertEqual(0, data['counts']['orders'])
        data = report('ability_gap|unit=1|reason=cache', BATCH, switched, ORDER, RESULT)
        self.assertEqual(1, data['counts']['resolved'])
        self.assertEqual(52, data['offers'][-1]['source_ammo_id'])
        self.assertEqual(0, len(data['offers'][0]['orders']))
        data = report(GEAR.replace('unit=1','unit=2').replace('|sealed=1',''), ORDER, RESULT)
        self.assertEqual(1, data['counts']['resolved'])

    def test_no_reading_and_positive_empty_reading(self):
        """The summary distinguishes empty observations from missing knowledge."""
        absent = session([(0, START)])['equipment_evidence']
        empty = session([(0, START), (1, GEAR.partition('gear=')[0]+'gear=g|sealed=1'),
                         (1, BATCH.replace('slots=s,x', 'slots=s'))])['equipment_evidence']
        for values, expected in ((absent, 0), (empty, 1)):
            counts = values['counts']
            self.assertEqual((0, 0), (counts['items'], counts['offer_states']))
            self.assertEqual((expected, expected), (counts['inventory_reads'], counts['offer_updates']))
