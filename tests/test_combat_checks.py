"""#582. Follow each actual combat check into a sealed v172 availability batch."""
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import test_bind_release_attack as bind
import test_equipment_identity_v125 as inventory
from test_live_unit_stats import UCArray, translate_body
from test_mission_evidence_v101 import LOG, cli
from test_recorder_native_damage import adapt_uc
from test_recorder_terminal_limit_v52 import SOURCE, uc_concat
from test_ui_gating import function_body


def recorder(env):
    """Run the production slot observer in the same session as the equipment emitter."""
    body = function_body(SOURCE, 'RecordCombatCheck')
    body = re.sub(r'((?:Fields|Header)\s*=(?!=)\s*)([^;{}]*\$[^;{}]*);',
                  lambda m: m[1] + uc_concat(m[2]) + ';', body)
    body = body.replace('++CombatCheckCount;', 'CombatCheckCount += 1;')
    code = ('def RecordCombatCheck(Subject,Ability,HistoryIndex,Slot,Rejection,Value=-10000.0):\n'
            '    global CombatCheckCount\n' + translate_body(adapt_uc(body)))
    env['CombatCheckCount'] = 0
    exec(compile(code, 'RecordCombatCheck', 'exec'), env)
    return NS(RecordCombatCheck=env['RecordCombatCheck'])


class CombatChecks(unittest.TestCase):
    """Exercise emission, frame matching and reporting without manufacturing an order."""

    revision = 172

    def setUp(self):
        """Share a live actor and input instance across the existing cache and combat fixtures."""
        gear = self.gear = inventory.EquipmentIdentity()
        gear.setUp()
        f = self.f = bind.BindReleaseTests()
        f.setUp()
        f.attacker.InventoryItems = gear.actor.InventoryItems
        gear.objects[1] = gear.actor = f.attacker
        gear.objects[120] = f.ability
        gear.actions[:] = f.actions[:1]
        f.actions[0].AvailableTargetCurrIndex = 0
        f.ability.bRemoved = False
        f.ability.SourceWeapon, f.ability.SourceAmmo = bind.ref(50), bind.ref(0)
        f.tpl.bIsPassive = False
        f.tpl.Hostility = 'offensive'
        self.env = gear.env
        self.unit = gear.fx.units[0]
        self.unit.CheckRows = UCArray()
        self.unit.CheckBatch = 0
        self.recorder = recorder(self.env)
        self.lines = gear.fx.lines
        self.env['Emit']('start', f'|revision=mission-report-v{self.revision}|history=40|mission=Test')
        self.env['Emit']('decision', '|turn=4|history=42')
        gear.equipment()
        gear.fx.observe(gear.actor, 0)

    def scan(self):
        """Observe only rows written by this pass and preserve the original ranking."""
        first = len(self.lines)
        action = self.f.choose(HunkerRecorder=self.recorder, ContactHistoryIndex=42)
        return action, [LOG.parse_record(line) for line in self.lines[first:]]

    def report(self, log=None):
        """Replay a possibly altered record stream through the public analysis entry point."""
        data = LOG.analyze_logs([('Launch.log', log or '\n'.join(self.lines))])
        return data['sessions'][0]['equipment_evidence']

    def test_loser_and_winner_to_zip(self):
        """Keep both scores, deduplicate identical passes and distinguish them from orders."""
        plain = self.f.choose(ContactHistoryIndex=42)
        result, rows = self.scan()
        self.assertEqual(plain, result)
        self.assertEqual([0, 1], [r['slot'] for r in rows])
        self.assertEqual(result[3], rows[result[2]]['score'])
        self.assertLess(rows[1-result[2]]['score'], result[3])
        self.assertEqual((plain, []), self.scan())
        log = '\n'.join(self.lines)
        text, output = cli(log, log)
        report = output['sessions'][0]['equipment_evidence']
        self.assertEqual([], report['unlinked'] + report['gaps'])
        offer, = report['offers']
        self.assertEqual('scored', offer['evaluation'])
        self.assertEqual([], offer['candidates'] + offer['orders'])
        self.assertEqual([0, 1], [c['target_index'] for c in offer['checks']])
        self.assertEqual(2, text.count('Combat check unit=1 ability=RenamedShot'))

    def test_veto_and_score_changes_within_batch(self):
        """Separate invisible targets from a failed hit threshold and a later actual score."""
        self.f.visible.pop()
        self.f.defaults.MinimumHitChance = 71
        result, rows = self.scan()
        self.assertFalse(result[0])
        self.assertEqual(['hit_threshold', 'visibility_or_safety'], [r['gate'] for r in rows])
        self.assertTrue(all('score' not in r and 'target' not in r and 'target_ids' not in r for r in rows))
        offer, = self.report()['offers']
        self.assertEqual('target_checked', offer['evaluation'])
        self.f.defaults.MinimumHitChance = 70
        _, (new,) = self.scan()
        self.assertEqual(('qualified', 0), (new['gate'], new['slot']))
        text, output = cli('\n'.join(self.lines))
        self.assertIn('slot=1 decision=1 rejected=visibility_or_safety', text)
        self.assertEqual('scored', output['sessions'][0]['equipment_evidence']['offers'][0]['evaluation'])

    def test_sources_batches_and_cooldowns(self):
        """Require current native items and availability, retaining separate same-template instances."""
        self.scan()
        self.f.ability.SourceWeapon = bind.ref(53)
        self.gear.fx.observe(self.gear.actor, 0)
        self.scan()
        self.gear.actions[0].AvailableCode = 'AA_CoolingDown'
        self.gear.fx.observe(self.gear.actor, 0)
        self.assertEqual([], self.scan()[1])
        self.recorder.RecordCombatCheck(self.f.attacker, self.f.ability, 42, 0, 'attack_value', 80)
        report = self.report()
        self.assertEqual([50, 53, 53], [o['source_weapon_id'] for o in report['offers']])
        self.assertEqual([2, 2, 0], [len(o['checks']) for o in report['offers']])
        self.assertEqual('unavailable', report['offers'][2]['evaluation'])
        self.assertEqual('no_matching_combat_offer', report['unlinked'][0]['reason'])

    def test_limit_history_and_control(self):
        """Reject foreign or stale reads. Signal one cap without using protected record space."""
        emit = self.recorder.RecordCombatCheck
        args = (self.f.attacker, self.f.ability)
        before = len(self.lines)
        emit(*args, 41, 0, 'attack_value', 33)
        with patch.object(self.f.attacker, 'GetAssociatedPlayerID', return_value=2):
            emit(*args, 42, 0, 'attack_value', 33)
        with patch.dict(self.env, Sequence=self.env['DetailLimit']() - 2):
            emit(*args, 42, 0, 'attack_value', 33)
        self.assertEqual(before, len(self.lines))
        self.env['CombatCheckCount'] = 767
        _, rows = self.scan()
        self.assertEqual(['combat_check', 'combat_check_limit'], [r['event'] for r in rows])
        self.assertEqual([], self.scan()[1])
        self.assertFalse(self.env['bLimitReported'])
        self.assertEqual('combat_check_limit', self.report()['gaps'][0]['reason'])

    def test_replay_rejects_wrong_slot_stage_source_and_frame(self):
        """Reject invalid or displaced records and ignore v172 events under older revisions."""
        self.recorder.RecordCombatCheck(self.f.attacker, self.f.ability, 42, 0, 'attack_value', 33)
        log = '\n'.join(self.lines)
        prefix, line = log.rsplit('\n', 1)
        for key, value in (('batch', 1), ('slot', -1), ('slot', 2), ('history', 43), ('sealed', 0),
                           ('source_weapon_id', 53), ('decision', 2), ('score', 'NaN'), ('stage', 'no_targets'),
                           ('gate', 'attack_value'), ('stage', 'hit_threshold'), ('ability_id', 130)):
            with self.subTest(key=key, value=value):
                changed = re.sub(r'\|' + key + r'=[^|]*', f'|{key}={value}', line)
                report = self.report(prefix + '\n' + changed)
                self.assertEqual(1, len(report['unlinked']))
                self.assertFalse(report['offers'][0]['checks'])
        old = self.report(log.replace('mission-report-v172', 'mission-report-v171'))
        self.assertEqual([], old['unlinked'] + old['offers'][0]['checks'])
