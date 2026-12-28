"""#576. Trace owned weapons and modifiers from native item states to the CLI."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_equipment_identity_v125 as inventory
from test_live_unit_stats import UCArray, translate_body
from test_mission_log import LOG
from test_mission_evidence_v101 import cli
from test_recorder_native_damage import adapt_uc, ref
from test_recorder_terminal_limit_v52 import SOURCE, uc_concat
from test_ui_gating import function_body, CHECKS

E = LOG.EQUIPMENT


def bind_details(env):
    """Reuse the inventory harness and translate concatenation, nested arrays and native casts."""
    for name, args in [('FactToken', 'Value'), ('ItemDamage', 'Damage'), ('InstalledParts', 'Item'),
                       ('AmmoPredicate', 'Condition'), ('AmmoFields', 'Ammo'), ('ImplantFields', 'Item'),
                       ('EquippedDetails', 'Item,ItemID,OwnerID'), ('RecordItemDetails', 'Subject,Index')]:
        body = function_body(SOURCE, name)
        body = body.replace("class'X2Condition_UnitProperty'", "'UnitProperty'")
        body = body.replace("foreach Units[Index].EquippedIDs(ItemID)", "for ItemID in Units[Index].EquippedIDs")
        body = re.sub(r'for \(Index = 0; Index < ([\w.]+).Length; \+\+Index\)', r'for Index in range(\1.Length)', body)
        body = re.sub(r'((?:Fields|Result|Identity)\s*=(?!=)\s*)([^;{}]*\$[^;{}]*);',
                      lambda m: m[1] + uc_concat(m[2]) + ';', body)
        code = f'def {name}({args}):\n' + translate_body(adapt_uc(body))
        exec(compile(code, f'APX_MissionRecorder.uc:{name}', 'exec'), env)


def damage(value=0, tag='Unset'):
    """Build a signed damage tuple, independent of any hit preview."""
    return NS(Damage=value, Spread=0, PlusOne=0, Crit=0, Pierce=0, Shred=0, Rupture=0,
              DamageType='Electrical', Tag=tag)


class ItemModifierTests(unittest.TestCase):
    """Exercise the inventory verification and real production emission logic together."""

    def setUp(self):
        """Install two identical weapons, an unresolvable part, a PCS and two conditional ammo clauses."""
        self.fx = inventory.EquipmentIdentity()
        self.fx.setUp()
        self.env = self.fx.env
        self.fx.fx.units[0].ItemReadings = UCArray()
        self.actor = self.fx.actor
        self.parts = dict(Scope=NS(DataName='Scope', AimBonus=5, CritBonus=0, ClipSizeBonus=0, FreeFireChance=0,
                                   NumFreeReloads=0, FreeKillChance=0, BonusDamage=damage()))
        self.env.update(X2WeaponUpgradeTemplate=lambda value: value, X2Condition_UnitProperty=lambda value: value,
                        X2WeaponTemplate=lambda value: value if hasattr(value, 'BaseDamage') else None,
                        X2AmmoTemplate=lambda value: value if hasattr(value, 'DamageModifiers') else None,
                        eInvSlot_CombatSim='eInvSlot_CombatSim', ItemTemplateManager=lambda: NS(FindItemTemplate=self.parts.get))
        bind_details(self.env)
        self.weapon = NS(BaseDamage=damage(4), Aim=1, CritChance=0, iClipSize=3)
        self.names = UCArray(['Scope', '', 'Missing'])
        self.first = self.fx.item(70, 'Gun', 'PrimaryWeapon')
        self.second = self.fx.item(71, 'Gun', 'SecondaryWeapon')
        for gun in (self.first, self.second):
            gun.GetMyTemplate = lambda: self.weapon
            gun.Ammo, gun.LoadedAmmo = 2, ref(0)
            gun.GetMyWeaponUpgradeTemplateNames = UCArray
        self.first.LoadedAmmo = ref(72)
        self.first.GetMyWeaponUpgradeTemplateNames = lambda: self.names
        self.ammo = NS(ModClipSize=-1, bBypassShields=True, Abilities=UCArray(['Rounds']),
                       UIStatMarkups=UCArray([NS(StatType='eStat_Offense', StatModifier=5)]), DamageModifiers=UCArray())
        for robot, bonus in ((False, 0), (True, 5)):
            condition = NS(Class='UnitProperty', ExcludeRobotic=not robot, ExcludeOrganic=robot,
                           IncludeWeakAgainstTechLikeRobot=robot, FailOnNonUnits=True)
            self.ammo.DamageModifiers.append(NS(TargetCondition=condition, DamageValue=damage(bonus)))
        self.fx.item(72, 'Special').GetMyTemplate = lambda: self.ammo
        self.implant = self.fx.item(73, 'Implant', 'CombatSim')
        self.implant.StatBoosts = UCArray([NS(StatType='eStat_HP', Boost=2)])
        self.env['Emit']('start', '|mission=Test|history=40|revision=mission-report-v169')
        self.fx.equipment()

    def collect(self):
        """Return the new item facts only, preserving the original session for ZIP replay."""
        lines = self.fx.fx.lines
        offset = len(lines)
        self.env['RecordItemDetails'](self.actor, 0)
        return [LOG.parse_record(line) for line in lines[offset:]]

    def test_equipment_to_zip_and_change(self):
        """An ammo change is recorded once with the correct item and no duplicate effect application."""
        self.assertEqual([70, 71, 72, 73], [r['item'] for r in self.collect()])
        self.assertFalse(self.collect())
        self.first.Ammo = 1
        changed, = self.collect()
        self.assertEqual(70, changed['item'])
        raw = '\n'.join(self.fx.fx.lines)
        text, report = cli(raw, raw)
        data = report['sessions'][0]['equipment_evidence']
        by_id = {i['item_id']: i.get('declarations', ()) for i in data['items']}
        self.assertEqual([2, 1], [r['remaining'] for r in by_id[70]])
        gun = by_id[70][0]
        self.assertEqual(('Special', 4), (gun['loaded_template'], gun['base_damage']['damage']))
        self.assertEqual(5, gun['parts'][0]['declaration']['aim'])
        self.assertEqual(dict(name='Missing', declaration=None), gun['parts'][1])
        self.assertEqual([], by_id[71][0]['parts'])
        ammo = by_id[72][0]
        self.assertTrue(ammo['bypass_shields'])
        self.assertEqual(['Rounds'], ammo['grants'])
        self.assertEqual(5, ammo['markup'][0]['value'])
        self.assertEqual([(True, 0), (False, 5)], [(m['exclude_robotic'], m['values']['damage']) for m in ammo['modifiers']])
        self.assertTrue(ammo['modifiers'][1]['include_weak_like_robot'])
        self.assertEqual([dict(stat='eStat_HP', value=2)], by_id[73][0]['boosts'])
        self.assertIn('PCS base rolls=', text)
        self.assertIn("parts=['Scope', 'Missing'] loaded=72 remaining=1", text)
        self.assertNotIn('declarations', str(LOG.analyze_logs([('Launch.log', raw.replace('v169', 'v168'))])['sessions'][0]['equipment_evidence']))

    def test_token_parts_and_limits(self):
        """Do not treat malformed slots, long lists or unresolved damage tags as known zero bonuses."""
        for value in ('a|b', 'a:b', 'a/b', 'x' * 97, ''):
            self.assertFalse(self.env['FactToken'](value))
        self.assertEqual('-1:0:0:0:0:0:0', self.env['ItemDamage'](damage(-1)))
        self.names[:] = ['Scope'] * 17
        self.assertEqual('?', self.env['InstalledParts'](self.first))
        self.names.pop()
        self.assertTrue(self.env['EquippedDetails'](self.first, 70, self.actor.ObjectID).endswith('|kind=unavailable'))
        self.implant.StatBoosts *= 17
        self.assertEqual('|kind=pcs|boosts=?', self.env['ImplantFields'](self.implant))
        self.ammo.Abilities *= 17
        self.assertEqual('|kind=ammo|modifiers=?', self.env['AmmoFields'](self.ammo))
        self.assertEqual('?', self.env['AmmoPredicate'](NS(Class='Custom')))
        self.assertEqual('any', self.env['AmmoPredicate'](None))

    def test_reject_foreign_stale_and_merged(self):
        """Suppress foreign, merged and removed objects, rewound snapshots and exhausted budgets."""
        self.first.OwnerStateObject = ref(88)
        self.second.bMergedOut = True
        self.implant.bRemoved = True
        for key in ('bLimitReported', 'bRecordingEpochInvalid', 'bTerminalScoreWritten'):
            self.env[key] = True
            self.assertFalse(self.collect())
            self.env[key] = False
        self.assertEqual([72], [r['item'] for r in self.collect()])
        self.env['OwnerPlayerID'] = 9999
        self.second.bMergedOut = False
        self.assertFalse(self.collect())
        self.env['OwnerPlayerID'] = self.actor.GetAssociatedPlayerID()
        self.env['RecordedHistory'].GetCurrentHistoryIndex = Mock(side_effect=[42, 43])
        self.assertFalse(self.collect())

    def test_no_reuse_of_unavailable_facts(self):
        """Do not attach a prior inventory's facts after removal, or a modifier from an earlier history."""
        row = self.collect()[0]
        replay = E.Replay([], False, True)
        gear = next(LOG.parse_record(s) for s in self.fx.fx.lines if '|event=equipment|' in s)
        replay.equipment(gear)
        replay.details(row | dict(history=41))
        item = replay.items[self.actor.ObjectID, 70]
        self.assertNotIn('declarations', item)
        replay.details(row | dict(kind='unavailable'))
        self.assertEqual('unavailable', item['declarations'][0]['kind'])
        self.assertEqual(16, len(list(E.modifier_lines([item] * 19))))
        replay.equipment(gear | dict(seq=10, gear='g'))
        replay.details(row | dict(seq=11))
        self.assertEqual(1, len(item['declarations']))

    def test_incomplete_or_unbound_declarations(self):
        """Reject conflicting sources, invalid encoded values and histories without a verified inventory."""
        row = self.collect()[0]
        items = {70: ('eInvSlot_PrimaryWeapon', False, 'Gun')}
        self.assertNotIn('loaded_template', E.item_declaration(row, items))
        for key, bad in (('item', 99), ('template', 'Other'), ('base_damage', '4:0'), ('sealed', True),
                         ('parts', 'u/name:2'), ('loaded', -1), ('remaining', False)):
            self.assertIsNone(E.item_declaration(row | {key: bad}, items))
        self.assertIsNone(E.item_declaration(row, {70: ('eInvSlot_PrimaryWeapon', True, 'Gun')}))
        self.assertIsNone(E.item_series('?', 's', 16))
        self.assertEqual([], E.item_series('s', 's', 16))
        for bad in ('s/', 's/hp:nan', 's/hp:2147483648', 's/hp:1/a:2', 'a/hp:1'):
            with self.assertRaises(ValueError):
                E.item_series(bad, 's', 1)
        self.assertRaises(ValueError, E.ammo_modifier, ['unit111'] + ['0'] * 8)
        self.assertRaises(ValueError, E.installed_part, ['aim', 'x'])
        replay = E.Replay([], False, True)
        replay.details(row)
        self.assertFalse(replay.items)

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'private SDK required')
    def test_source_contract(self):
        """Ensure no cache or effect callback is used and verify the actual declarations in the SDK."""
        root = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        item = (root / 'XComGameState_Item.uc').read_text(encoding='utf-8-sig', errors='replace')
        self.assertIn('return m_arrWeaponUpgradeNames;', item.split('function array<name> GetMyWeaponUpgradeTemplateNames()')[1].split('}')[0])
        self.assertIn('array<StatBoost>', item)
        self.assertIn('Item.GetMyWeaponUpgradeTemplateNames()', function_body(SOURCE, 'InstalledParts'))
        self.assertNotIn('GetMyWeaponUpgradeTemplates()', function_body(SOURCE, 'InstalledParts'))
        self.assertIn('RecordItemDetails(UnitState, Index)', function_body(SOURCE, 'RecordUnit'))
        self.assertIn('IncludeWeakAgainstTechLikeRobot', (root / 'X2Condition_UnitProperty.uc').read_text(encoding='utf-8-sig'))
