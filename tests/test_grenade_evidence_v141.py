"""#496. Drive native area planning and equipment recording through the public analyzer."""
from copy import copy
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import test_equipment_report_v125 as reports
import test_flashbang_utility as area
import test_equipment_identity_v125 as equipment
from test_live_unit_stats import UCArray, translate_body
from test_mission_evidence_v101 import LOG, cli, render
from test_recorder_native_damage import adapt_uc
from test_recorder_terminal_limit_v52 import SOURCE, uc_concat
from test_ui_gating import function_body


def wire_body(source, name):
    """Adapt UC string operators without rebuilding either wire format in the fixture."""
    body = function_body(source, name)
    body = re.sub(r'Fields = ([^;]+);', lambda m: 'Fields = ' + uc_concat(m[1]) + ';', body)
    return adapt_uc(body)


def bind_emitter(env):
    """Use the same mutable native history, decision counter and Emit function as availability."""
    name = 'RecordGrenadeOffer'
    code = 'def RecordGrenadeOffer(UnitState,Ability,HistoryIndex,PointFields):\n'
    exec(compile(code + translate_body(wire_body(SOURCE, name)), name, 'exec'), env)
    return NS(RecordGrenadeOffer=env[name])


def empty_offer():
    """Supply zero-initialized local struct values on each new ability."""
    return NS(Tested=0, Accepted=0, BestPoint=0, BestScore=0, BestGeometry='', RejectedPoint=0, Stage='', Reason='')


def bind_points(fx):
    """Share RejectScan's live evaluation fields with the real per-point reader."""
    fx.env.update(NewOffer=empty_offer, Join=lambda *xs: ''.join(map(str, xs)))
    body = function_body(fx.source, 'NoteGrenadePoint')
    body = re.sub(r'\+\+Evidence\.(\w+);', r'Evidence.\1 += 1;', body)
    note = fx.bind('NoteGrenadePoint', 'Evidence,bAccepted,PointScore=0,Geometry=""', body)
    fx.bind('GrenadePointFields', 'Evidence', wire_body(fx.source, 'GrenadePointFields'))
    prefix = function_body(fx.source, 'RejectScan').split('if (!bCollectDiagnostics)')[0]
    code = 'def RejectScan(Stage,Reason):\n    global LastEvaluationStage,LastEvaluationReason\n'
    exec(compile(code + translate_body(prefix), 'RejectScan', 'exec'), note.__globals__)
    for name in ('IsLegalLocation', 'ComputeImpact', 'EvaluateImpact'):
        fx.env[name].__globals__['RejectScan'] = note.__globals__['RejectScan']

    def reject(reason, *args):
        """Propagate the real blast veto reason from the safety method to EvaluateImpact."""
        fx.env['EvaluateImpact'].__globals__['LastBlastReason'] = reason
        return fx.reject_blast(reason, *args)

    fx.env['BlastIsSafe'].__globals__['RejectBlast'] = reject


class Encounter:
    """One actor shared by the existing area and equipment fixtures, with a launcher and two rounds."""

    def __init__(self):
        """Use actual UC qualification, point checks, scoring and emission. Supply native aim lists."""
        self.area = fx = area.FlashbangTests()
        fx.setUp()
        self.gear = gear = equipment.EquipmentIdentity()
        gear.setUp()
        self.emitter = bind_emitter(gear.env)
        self.actor = fx.fx.attacker
        self.actor.InventoryItems = gear.actor.InventoryItems
        gear.objects[1] = gear.actor = self.actor
        fx.template = area.native_template(fx.stock_builder, launch=True)
        fx.bind_radius()
        fx.item.DataName = 'FragGrenade'
        fx.item.LaunchedGrenadeEffects = fx.item.ThrownGrenadeEffects = UCArray([fx.visual])
        fx.visual.GetDamagePreview.side_effect = lambda *_: (area.damage(3), area.damage(3), 1)
        self.centers = {201: [650], 202: [30, 300]}
        fx.env['ReadCenters'] = lambda _, ability, *_args: UCArray(self.centers[ability.ObjectID])
        fx.env['ReadCache'] = lambda _: gear.fx.cache
        for identity in self.centers:
            ability = gear.objects[identity]
            fx.fx.objects[identity] = ability
            ability.GetMyTemplate = fx.ability.GetMyTemplate
            ability.GetValidWeaponRange = fx.ability.GetValidWeaponRange
            ability.GatherAdditionalAbilityTargetsForLocation = fx.gather
            ability.GatherAbilityTargetLocationsForLocation = fx.locations
            ability.GetSourceWeapon = lambda: fx.launcher
            ability.GetSourceAmmo = lambda: fx.weapon
        bind_points(fx)
        gear.env['Emit']('start', '|revision=mission-report-v141|history=40|mission=Test')

    def observe(self, decision=1):
        """Refresh equipment and a possibly unchanged availability batch for the current decision."""
        gear = self.gear
        gear.env['Decision'] = decision
        gear.env['Emit']('decision', '|turn=4|history=42')
        gear.equipment()
        gear.fx.observe(self.actor, 0)

    def scan(self, recording=True):
        """Return the chosen plan and only newly emitted per-instance evidence."""
        lines = self.gear.fx.lines
        start = len(lines)
        result = self.area.choose(self.emitter if recording else None)
        return result, [LOG.parse_record(line) for line in lines[start:]]

    def log(self):
        """Use the exact APXREC lines emitted by the shared recorder."""
        return '\n'.join(self.gear.fx.lines)


class GrenadeScanTests(unittest.TestCase):
    """Separate point evidence, selection and actual activation in both outputs."""

    def test_two_launches(self):
        """Only the second offer has a legal point, even when it is visited first."""
        case = Encounter()
        case.observe()
        plan, rows = case.scan()
        self.assertTrue(plan[0])
        self.assertEqual(202, plan[1].AbilityObjectRef.ObjectID)
        self.assertEqual([201, 202], [r['ability_id'] for r in rows])
        self.assertEqual(['outside_weapon_range', 'protected_unit_near_blast'], [r['reason'] for r in rows])
        self.assertEqual([1, 2], [r['tested'] for r in rows])
        self.assertEqual([0, 1], [r['accepted_points'] for r in rows])
        self.assertEqual((2, plan[5]), (rows[1]['best_point'], rows[1]['best_score']))
        case.gear.actions.reverse()
        case.observe(2)
        again, other = case.scan()
        self.assertEqual([202, 201], [r['ability_id'] for r in other])
        self.assertEqual(plan[3:], again[3:])
        text, output = cli(case.log(), case.log())
        data = output['sessions'][0]['equipment_evidence']
        self.assertFalse(data['unlinked'] + data['gaps'])
        first, second = data['offers']
        self.assertEqual(['point_rejected', 'scored'], [first['evaluation'], second['evaluation']])
        for offer, ammo in ((first, 51), (second, 52)):
            self.assertEqual((50, ammo), (offer['source_weapon_id'], offer['source_ammo_id']))
            self.assertEqual([1, 2], [s['decision'] for s in offer['grenade_scans']])
            self.assertEqual([4, 10], [s['batch'] for s in offer['grenade_scans']])
            self.assertEqual([], offer['candidates'] + offer['orders'])
        self.assertIn('weapon=50 ammo=51 evaluation=point_rejected', text)
        self.assertIn('stage=blast reason=protected_unit_near_blast', text)

    def test_no_winner_then_unchanged_batch(self):
        """Refusals stay separate when every point fails. A new decision may reuse the same batch."""
        case = Encounter()
        case.centers[202] = [30, 60]
        case.observe()
        plan, rejected = case.scan()
        self.assertFalse(plan[0])
        self.assertEqual([0, 0], [r['accepted_points'] for r in rejected])
        self.assertEqual([1, 2], [r['rejected_point'] for r in rejected])
        case.centers[202] = []
        case.observe(2)
        _, empty = case.scan()
        self.assertEqual([4, 4], [r['batch'] for r in empty])
        self.assertNotIn('reason', empty[1])
        self.assertEqual(0, empty[1]['tested'])
        data = LOG.analyze_logs([('Launch.log', case.log())])['sessions'][0]['equipment_evidence']
        self.assertEqual({'point_rejected': 2}, data['counts']['evaluations'])
        self.assertEqual([2, 0], [s['tested'] for s in data['offers'][1]['grenade_scans']])
        self.assertEqual(0, data['counts']['orders'])

    def test_throw_and_recording_off(self):
        """The same hand throw and landing win with and without a recorder, including an equal tie."""
        case = Encounter()
        fx, gear = case.area, case.gear
        gear.actions.pop()
        throw = gear.objects[201]
        throw.GetMyTemplateName = lambda: 'ThrowGrenade'
        throw.SourceWeapon, throw.SourceAmmo = equipment.ref(51), equipment.ref(0)
        throw.GetSourceWeapon, throw.GetSourceAmmo = lambda: fx.weapon, lambda: None
        fx.template.bUseLaunchedGrenadeEffects = False
        fx.template.bUseThrownGrenadeEffects = True
        case.centers[201] = [300, 320, 800]
        case.observe()
        with patch.object(fx.path, 'CalculateTrajectoryToTarget', wraps=fx.calculate) as preview:
            plan, rows = case.scan()
            self.assertEqual(2, preview.call_count)
            plain, none = case.scan(False)
            self.assertEqual(4, preview.call_count)
        self.assertEqual([], none)
        self.assertEqual(plain, plan)
        row, = rows
        self.assertEqual((1, 2, 3), (row['best_point'], row['accepted_points'], row['rejected_point']))
        self.assertEqual(300, plan[4])
        gear.env['CandidateAction'](case.actor, 'grenade', plan[1], plan[2], plan[5])
        text, output = cli(case.log())
        offer, = output['sessions'][0]['equipment_evidence']['offers']
        self.assertEqual(('ThrowGrenade', 51, 0), (offer['ability'], offer['source_weapon_id'], offer['source_ammo_id']))
        self.assertEqual(1, len(offer['candidates']))
        self.assertIn('weapon=51 ammo=no_ref evaluation=scored candidates=1 orders=0 results=0', text)

    def test_decoy_and_limit_leave_last_grenade_eligible(self):
        """A decoy adds no grenade row. Even the eighteenth grenade can win past the record cap."""
        case = Encounter()
        gear, fx = case.gear, case.area
        for identity in range(203, 219):
            action = copy(gear.actions[0])
            action.AbilityObjectRef = equipment.ref(identity)
            gear.actions.append(action)
            ability = copy(gear.objects[201])
            ability.ObjectID = identity
            gear.objects[identity] = fx.fx.objects[identity] = ability
            ability.SourceAmmo = equipment.ref(gear.item(identity + 100, 'Frag').ObjectID)
            case.centers[identity] = [650]
        case.centers[202] = [650]
        case.centers[218] = [300]
        decoy = copy(gear.actions[0])
        decoy.AbilityObjectRef = equipment.ref(200)
        gear.actions.insert(0, decoy)
        beacon = copy(gear.objects[201])
        beacon.ObjectID = 200
        beacon.GetMyTemplateName = lambda: 'MimicBeacon'
        gear.objects[200] = fx.fx.objects[200] = beacon
        fx.env.update(GetSupportedMimicBeacon=lambda *_: (True, beacon, None, 1, 1),
                      CollectMimicShots=lambda *_: (True, UCArray()),
                      BuildMimicCenters=lambda *_: UCArray([650]))
        case.observe()
        plan, rows = case.scan()
        self.assertEqual(218, plan[1].AbilityObjectRef.ObjectID)
        self.assertEqual(plan, case.scan(False)[0])
        self.assertEqual(list(range(201, 217)), [r['ability_id'] for r in rows[:-1]])
        self.assertEqual('grenade_limit', rows[-1]['event'])
        text, result = cli(case.log())
        data = result['sessions'][0]['equipment_evidence']
        self.assertEqual('grenade_offer_limit', data['gaps'][0]['reason'])
        self.assertEqual(16, sum('grenade_scans' in o for o in data['offers']))
        self.assertIn('truncated scans=1', text)
        self.assertIn('Additional grenade offer states in JSON=2', text)

    def test_recorder_guards_and_unknown_round(self):
        """Do not resolve ammo from a loaded template or publish a stale or foreign instance."""
        case = Encounter()
        gear = case.gear
        ability = gear.objects[201]
        ability.SourceAmmo = equipment.ref(0)
        ability.GetSourceAmmo = lambda: None
        gear.objects[52].bMergedOut = True
        gear.actions.pop()
        case.observe()
        record = case.emitter.RecordGrenadeOffer
        fields = '|tested=0|accepted_points=0'
        pos = len(gear.fx.lines)
        unit = gear.fx.units[0]
        record(case.actor, ability, 41, fields)
        record(None, ability, 42, fields)
        record(case.actor, None, 42, fields)
        for obj, attr, value in ((unit, 'AbilityBatch', -1), (unit, 'EquipmentHistory', 41),
                                 (ability, 'bRemoved', True), (ability, 'OwnerStateObject', equipment.ref(7)),
                                 (ability, 'GetMyTemplateName', lambda: 'Other')):
            with self.subTest(attr=attr), patch.object(obj, attr, value):
                record(case.actor, ability, 42, fields)
        for key in ('bLimitReported', 'bRecordingEpochInvalid', 'bFinished'):
            with self.subTest(key=key), patch.dict(gear.env, {key: True}):
                record(case.actor, ability, 42, fields)
        self.assertEqual(pos, len(gear.fx.lines))
        _, rows = case.scan()
        self.assertEqual(-1, rows[0]['source_ammo_id'])
        text, report = cli(case.log())
        data = report['sessions'][0]['equipment_evidence']
        self.assertIn('weapon=50 ammo=unknown evaluation=point_rejected', text)
        self.assertIn('Observed merged stock=1 (unit/item, up to 16) 1/52', text)
        self.assertEqual([50], [i['item_id'] for i in data['items'] if i['observed_offer']])

    def test_local_best_and_last_rejection_are_independent(self):
        """A negative first score is valid. Only strict improvements displace it."""
        case = Encounter()
        note = case.area.env['NoteGrenadePoint']
        evidence = empty_offer()
        for value in (-10, -5, -5, -7):
            note(evidence, True, value)
        note.__globals__.update(LastEvaluationStage='range', LastEvaluationReason='outside_weapon_range')
        note(evidence, False)
        self.assertEqual((5, 4, 2, -5, 5), (evidence.Tested, evidence.Accepted, evidence.BestPoint,
                                           evidence.BestScore, evidence.RejectedPoint))
        self.assertEqual('|tested=0|accepted_points=0', case.area.env['GrenadePointFields'](empty_offer()))


# Reuse the original one-offer timeline for missing, stale and damaged input.
BASE = [(d, line.replace('v125', 'v141')) for d, line in reports.BASE]
SCAN = ('grenade_offer|unit=1|history=42|batch=4|ability_id=201|ability=LaunchGrenade'
        '|source_weapon_id=50|source_ammo_id=51|tested=1|accepted_points=0'
        '|rejected_point=1|stage=range|reason=outside_weapon_range|sealed=1')


class GrenadeReplayTests(unittest.TestCase):
    """Check time, instance, item and per-point boundaries independently of native mechanics."""

    def test_validate_point_payload(self):
        """Malformed counters, impossible examples and partial records cannot certify a point."""
        read = LOG.EQUIPMENT.grenade_points
        good = dict(tested=64, accepted_points=1, best_point=1, best_score=-0.25,
                    rejected_point=64, stage='Range', reason='outside_weapon_range')
        self.assertEqual(dict(good, stage='range'), read(good))
        for key, bad in (('tested', (65, -1, True)), ('accepted_points', (-1, 0, 64, 65, True)),
                         ('best_point', (0, 64, 65)), ('best_score', (True, None, float('nan'), -1000)),
                         ('rejected_point', (0, 2, 63, 65)), ('reason', ('', None, 'a'*97, 'a/b')),
                         ('stage', ('unknown', None))):
            for value in bad:
                with self.subTest(key=key, value=value):
                    self.assertIsNone(read(dict(good, **{key: value})))
        for key in good:
            self.assertIsNone(read({k: v for k, v in good.items() if k != key}))

    def test_mismatch_and_unsealed_record(self):
        """Changing any link or the session clock prevents attribution, even for the same template."""
        for old, new in (('unit=1', 'unit=2'), ('batch=4', 'batch=9'), ('history=42', 'history=43'),
                         ('ability_id=201', 'ability_id=202'), ('LaunchGrenade', 'ThrowGrenade'),
                         ('weapon_id=50', 'weapon_id=51'), ('ammo_id=51', 'ammo_id=52'),
                         ('ammo_id=51', 'ammo_id=54'), ('ammo_id=51', 'ammo_id=-1'),
                         ('|sealed=1', ''), ('stage=range', 'stage=unobserved')):
            with self.subTest(field=new):
                data = reports.session(BASE + [(1, SCAN.replace(old, new))])['equipment_evidence']
                self.assertEqual(1, len(data['unlinked']))
                self.assertNotIn('grenade_scans', data['offers'][0])
        for extra in ([(2, SCAN)], [(1, reports.ORDER), (1, SCAN)],
                      [(1, 'ability_gap|unit=1|reason=cache'), (1, SCAN)],
                      [(1, 'grenade_limit|unit=1|history=42|batch=4|sealed=1'), (1, SCAN)],
                      [(1, reports.GEAR.replace('51:eInvSlot_Utility:0', '51:eInvSlot_Utility:1')), (1, SCAN)],
                      [(1, reports.BATCH.replace('base=0|slots=s,x', 'base=4|slots=s,0')), (1, SCAN)]):
            data = reports.session(BASE + extra)['equipment_evidence']
            self.assertNotIn('grenade_scans', data['offers'][0])
            self.assertTrue(data['unlinked'])

    def test_invalid_offer_and_duplicate_observation(self):
        """A scan cannot create availability, identify merged ammo or count the same offer twice."""
        for old, new in (('AA_Success', 'AA_CannotAfford_ActionPoints'), ('input=True', 'input=False'),
                         ('freeaim=True', 'freeaim=False'), ('handler=grenade', 'handler=decoy'),
                         ('ammo_id=51', 'ammo_id=54')):
            rows = BASE[:-1] + [(1, reports.OFFER.replace(old, new)), (1, SCAN.replace(old, new))]
            offer, = reports.session(rows)['equipment_evidence']['offers']
            self.assertNotIn('grenade_scans', offer)
        result = reports.session(BASE + [(1, SCAN)] * 2)['equipment_evidence']
        self.assertEqual(1, len(result['offers'][0]['grenade_scans']))
        self.assertEqual(1, len(result['unlinked']))

    def test_gap_conflict_or_detail_limit(self):
        """A lost record, conflicting duplicate, or global cap blocks later evidence."""
        rows = BASE + [(1, 'marker|kind=before'), (1, SCAN)]
        lines = render(rows).splitlines()
        for log in (lines[:-2] + lines[-1:], lines + [lines[-1].replace('range', 'blast')],
                    lines[:-2] + ['APXREC|v=1|session=sample|broken', lines[-1]],
                    render(BASE + [(1, 'limit|max_records=100'), (1, SCAN)]).splitlines()):
            data = LOG.analyze_logs([('Launch.log', '\n'.join(log))])['sessions'][0]['equipment_evidence']
            self.assertTrue(data['gaps'])
            self.assertNotIn('grenade_scans', data['offers'][0])

    def test_legacy_and_missing_observation(self):
        """Old sessions never infer a tested offer from a unit scan, even with repeated IDs."""
        aggregate = 'marker|kind=grenade_scan|details=unit=1 evaluated=1 range=1'
        logs = [render([(d, e.replace('v141', version)) for d, e in BASE] + [(1, aggregate)], version)
                for version in ('v111', 'v125', 'v140', 'v141')]
        versions = ('v141', 'v142', 'v143', 'v144', 'v145', 'v146', 'v147', 'v148', 'v149', 'v150', 'v151', 'v152', 'v153', 'v154', 'v155', 'v156', 'v157', 'v158', 'v159', 'v160', 'v161', 'v162', 'v163', 'v164', 'v165', 'v166', 'v167', 'v168', 'v169', 'v170', 'v171', 'v172', 'v173', 'v174', 'v175', 'v176', 'v177', 'v178', 'v179', 'v180', 'v181', 'v182', 'v183', 'v184', 'v185', 'v186', 'v187', 'v188', 'v189', 'v190', 'v191', 'v192', 'v193', 'v194', 'v195', 'v196', 'v197', 'v198', 'v199', 'v200', 'v201', 'v202', 'v203', 'v204', 'v205', 'v206')
        for version in versions:
            rows = [(d, e.replace('v141', version)) for d, e in BASE]
            logs.append(render(rows + [(1, SCAN)], 'observed-' + version))
        data = LOG.analyze_logs([('Launch.log', '\n'.join(logs))])
        sessions = {s['session']: s for s in data['sessions']}
        self.assertNotIn('equipment_evidence', sessions['v111'])
        for version in versions[1:]:
            self.assertEqual(sessions['observed-v141']['equipment_evidence'],
                             sessions['observed-' + version]['equipment_evidence'])
        for version in ('v125', 'v140', 'v141'):
            offer, = sessions[version]['equipment_evidence']['offers']
            self.assertEqual('no_recorded_evaluation', offer['evaluation'])
            self.assertNotIn('grenade_scans', offer)
        text = LOG.human_summary(data)
        self.assertEqual(1, text.count('no recorded point scan'))
        self.assertEqual(len(versions), text.count('last_rejected_point=1'))
        self.assertEqual([], LOG.EQUIPMENT.grenade_lines(dict(offers=[], items=[], gaps=[])))
