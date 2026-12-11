"""Exercise the Legacy observer from native screen callbacks through the CLI."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
import weakref
import zlib

from test_live_unit_stats import UCArray, translate_body
from test_mission_log import LOG, TOOL, record
from test_recorder_terminal_limit_v52 import uc_concat
from test_ui_gating import function_body

SOURCE = Path(__file__).resolve().parents[1] / 'AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_LegacyUpgradeListener.uc'
UPGRADES = LOG.LEGACY_UPGRADES
PRIMARY = 'eInvSlot_PrimaryWeapon'
UTILITY = 'eInvSlot_Utility'


def name_list(*items):
    """Construct the stock dynamic-array shape for progression choices."""
    return UCArray(items)


def ref(identity):
    """Represent a native object reference without using it as cross-map identity."""
    return NS(ObjectID=identity)


def template(name, slot=PRIMARY, parent='', capacity=2, base_class='equipment'):
    """Supply the template attributes read during evidence collection."""
    return NS(DataName=name, InventorySlot=slot, BaseItem=parent, NumUpgradeSlots=capacity, kind=base_class)


def item(subject, upgrades=()):
    """Represent an observed item and its actual primary weapon upgrades."""
    return NS(InventorySlot=subject.InventorySlot, GetMyTemplate=lambda: subject,
              GetMyTemplateName=lambda: subject.DataName, GetMyWeaponUpgradeTemplateNames=lambda: UCArray(upgrades))


def unit(identity, klass, inventory, alive=True):
    """Supply the stable roster slot attributes and exact item lookup fixture."""
    ids = {identity * 100 + idx: val for idx, val in enumerate(inventory)}
    return NS(ObjectID=identity, bMissionProvided=False, GetMyTemplate=lambda: NS(bIsCosmetic=False),
              GetMyTemplateName=lambda: 'Soldier', GetSoldierClassTemplateName=lambda: klass,
              IsAlive=lambda: alive, GetRank=lambda: 3, InventoryItems=UCArray(map(ref, ids)),
              GetItemGameState=lambda address, frame, exact: ids.get(address.ObjectID))


def row(seq, event, fields='', session='legacy-upgrades-demo'):
    """Emit one real APXREC field layout for pure analyzer tests."""
    return LOG.parse_record(record(seq, event, fields, session=session))


def reader(kind):
    """Model an Unreal native cast on the fixture's designated object type."""
    return lambda obj: obj if obj is not None and getattr(obj, 'kind', None) == kind else None


class LegacyUpgradeAnalysisTests(unittest.TestCase):
    """Check evidence deduplication, alternate stock sources and incomplete observations."""

    def setUp(self):
        """Prepare two known slots and a selected primary equipment rule."""
        self.rule = {'item': 'rifle_mg', 'item_slot': PRIMARY, 'item_kind': 'equipment', 'class_filter': 'Ranger'}
        self.before = {'unit_status': 'observed', 'alive': True, 'unit_template': 'Soldier', 'soldier_class': 'Ranger',
                       'inventory_complete': True, 'gear': f'{PRIMARY}:rifle_cv', 'attachments': ''}
        self.after = self.before | {'gear': f'{PRIMARY}:rifle_bm>rifle_mg>rifle_cv,{UTILITY}:Medikit',
                                    'base_known': True, 'base_gear': 'Rifle_CV', 'primary_slots': 2}

    def test_inventory_and_choice_decoders(self):
        """Keep equipment copies, native ancestry and progression order."""
        self.assertEqual(('one', 'one', 'two'), UPGRADES.names('One,One,Two'))
        self.assertEqual('', UPGRADES.as_name('None'))
        self.assertIsNone(UPGRADES.read_gear('unstructured'))
        gear = UPGRADES.read_gear(f'{PRIMARY}:BM>MG>CV,{UTILITY}:Aid,{UTILITY}:Aid')
        self.assertEqual(['bm'], UPGRADES.matching_equipment(gear, 'mg', PRIMARY.casefold()))
        self.assertEqual(['aid', 'aid'], UPGRADES.matching_equipment(gear, 'aid', UTILITY.casefold()))

    def test_observed_gain_requires_confirmation_and_filters_prior_sources(self):
        """An equipped item can match the choice while already belonging to baseline gear."""
        classify = UPGRADES.rule_evidence
        self.assertTrue(UPGRADES.applies_to(self.rule, 'Ranger'))
        self.assertFalse(UPGRADES.applies_to(self.rule, 'Specialist'))
        self.assertEqual('applied', classify(self.rule, self.before, self.after, [], True, True)['status'])
        self.assertEqual('baseline_present', classify(self.rule, self.before,
                           self.after | {'base_gear': 'rifle_bm'}, [], True, True)['status'])
        self.assertEqual('prior_choice_possible', classify(self.rule, self.before, self.after,
                         [self.rule | {'item': 'rifle_cv'}], True, True)['status'])
        self.assertEqual('present_without_comparison', classify(self.rule, self.before, self.after, [], True, False)['status'])
        self.assertEqual('already_present', classify(self.rule, self.after, self.after, [], True, True)['status'])
        self.assertEqual('not_observed', classify(self.rule, self.before, self.before, [], True, True)['status'])
        self.assertEqual('unknown', classify(self.rule, self.before, self.after | {'inventory_complete': False}, [], True, True)['status'])

    def test_slot_replacement_and_weapon_capacity(self):
        """An identity change cannot be counted as a gain and a zero-slot weapon cannot install a mod."""
        replacement = UPGRADES.slot_report(0, self.before | {'alive': False}, self.after, [self.rule], [], True, True)
        self.assertEqual(('replacement', None), (replacement['continuity'], replacement['added']))
        self.assertEqual('present_without_comparison', replacement['expected'][0]['status'])
        attachment = self.rule | {'item': 'scope', 'item_kind': 'attachment'}
        before = self.before | {'attachments': 'AimUpgrade_Bsc'}
        after = self.after | {'attachments': 'scope'}
        self.assertEqual('not_eligible', UPGRADES.rule_evidence(attachment, before, after | {'primary_slots': 0}, [], True, True)['status'])
        observed = UPGRADES.slot_report(0, before, after, [attachment], [], True, True)
        self.assertEqual(['scope'], observed['attachments_added'])
        self.assertEqual(['aimupgrade_bsc'], observed['attachments_removed'])
        self.assertEqual('confirmed', UPGRADES.application_status([observed], True))
        self.assertEqual('partial', UPGRADES.application_status([observed], False))

    def test_distinct_attempts_and_missing_or_conflicting_snapshots(self):
        """Repeated screens deduplicate, and different campaigns or ledger prefixes stay separate."""
        headers = [row(1, 'legacy_upgrade_offers', f'legacy_run={run}|ladder_index=1|rung=2|prior={prior}'
                       '|offer_left=A|offer_right=B|squad_count=0|squad_complete=True', session)
                   for session, run, prior in [('legacy-upgrades-first', 'legacy-1', 'A'),
                                               ('legacy-upgrades-repeat', 'legacy-1', 'A'),
                                               ('legacy-upgrades-other', 'legacy-2', 'A'),
                                               ('legacy-upgrades-retry', 'legacy-1', 'B')]]
        fragments = {entry['session']: [entry] for entry in headers}
        transitions = UPGRADES.summarize_legacy_upgrades(fragments, {})
        self.assertEqual(3, len(transitions))
        self.assertTrue(all('next_mission_unavailable' in step['reasons'] for step in transitions))
        left = UPGRADES.fragment(fragments['legacy-upgrades-first'], set())
        repeat = UPGRADES.fragment(fragments['legacy-upgrades-repeat'], set())
        self.assertEqual(UPGRADES.signature(left), UPGRADES.signature(repeat))
        bad = left | {'header': left['header'] | {'offer_right': 'C'}}
        self.assertIsNone(UPGRADES.unique_observation([left, bad]))
        self.assertIsNone(UPGRADES.fragment(fragments['legacy-upgrades-first'], {1}))

    def test_incomplete_load_cannot_certify_application(self):
        """Missing trailer and mismatched carried choice remain visible in the report."""
        base = 'legacy_run=legacy-1|ladder_index=1|rung=1|prior='
        fragments = {
            'a': [row(1, 'legacy_upgrade_offers', base + '|offer_left=One|offer_right=Two|squad_count=1|squad_complete=True')],
            'b': [row(1, 'legacy_upgrade_choice', base + '|choice_status=committed|choice=One|side=left')],
            'c': [row(1, 'legacy_upgrade_loaded', base + '|carried_choice=Two|loaded_rung=2|squad_count=1|squad_complete=True')],
        }
        step, = UPGRADES.summarize_legacy_upgrades(fragments, {})
        self.assertEqual(('one', 'two', 'unknown'), (step['choice'], step['carried_choice'], step['application_status']))
        self.assertIn('carried_choice_mismatch', step['reasons'])
        self.assertIn('incomplete_upgrade_rules', step['reasons'])
        self.assertIn('incomplete_squad', step['reasons'])


class NativeSnapshot(NS):
    """Provide weak-referenceable doubles for UE3 objects and their reachability."""


class LegacyUpgradeRuntimeTests(unittest.TestCase):
    """Run the production UC reader with SDK state and presentation doubles."""

    def setUp(self):
        """Bind native lookup and logging boundaries while executing actual methods."""
        self.logs = []
        self.templates = {spec.DataName: spec for spec in (template('Rifle_CV'), template('Rifle_MG', parent='Rifle_CV'),
            template('Rifle_BM', parent='Rifle_MG'), template('Stim', UTILITY), template('Grenade', UTILITY),
            template('Scope', base_class='attachment'), template('Laser', base_class='attachment'))}
        self.upgrades = {'ChoiceLeft': NS(Upgrades=UCArray([NS(ClassFilter='Ranger', EquipmentNames=['Rifle_MG']),
            NS(ClassFilter='Specialist', EquipmentNames=['Stim'])])),
            'ChoiceRight': NS(Upgrades=UCArray([NS(ClassFilter='Ranger', EquipmentNames=['Scope']),
                                              NS(ClassFilter='Specialist', EquipmentNames=['Laser'])]))}
        self.native = {}
        self.screen_serial = 0
        self.history_serial = 0
        self.configs = {'SlotA': self.config('Ranger'), 'SlotB': self.config('Specialist')}
        self.start = None
        self.history = NS(GetSingleGameStateObjectForClass=lambda name, *_: self.native.get(name),
                          GetGameStateForObjectID=lambda identity: self.native.get(identity), GetStartState=lambda: self.start)
        self.env = dict(XCOMHISTORY=self.history, OfferScreenKey='', LoadedScreenKey='',
                        OfferLadderPath='', OfferLadderID=0, PathName=lambda native: native.path,
                        OfferRun='', OfferRung=0, OfferLedgerCount=0, OfferPrior='', LeftOffer='', RightOffer='',
                        Observation='', ObservationSerial=0, Sequence=0, Min=min, UCArray=UCArray, Chr=chr, string=str, INDEX_NONE=-1,
                        Join=lambda *parts: ''.join(map(str, parts)), Repl=lambda value, old, new: value.replace(old, new),
                        GetTemplateManager=lambda: NS(FindUpgradeTemplate=self.upgrades.get),
                        GetItemManager=lambda: NS(FindItemTemplate=self.templates.get),
                        ReadConfigurations=lambda _native: UCArray(['SlotA', 'SlotB']), ReadConfig=self.configs.get,
                        ReadProcedural=lambda *_: UCArray(['SlotA', 'SlotB']),
                        CRC=lambda data: zlib.crc32(data.encode()), eInvSlot_PrimaryWeapon=PRIMARY, Log=self.logs.append,
                        UILadderUpgradeScreen=reader('offer'), UILadderSoldierInfo=reader('loaded'),
                        XComGameState_LadderProgress=reader('ladder'), XComGameState_HeadquartersXCom=reader('hq'),
                        XComGameState_CampaignSettings=reader('campaign'), XComGameState_Unit=lambda value: value,
                        X2EquipmentTemplate=reader('equipment'), X2WeaponUpgradeTemplate=reader('attachment'),
                        X2WeaponTemplate=lambda value: value if value and value.InventorySlot == PRIMARY else None)
        for name, args, setup in (
            ('OnInit', 'Screen', ''), ('OnReceiveFocus', 'Screen', ''), ('OnRemoved', 'Screen', ''),
            ('LegacyScreenKey', 'Screen', ''), ('ObserveUpgradeScreen', 'Screen', ''), ('CurrentLadder', '', ''), ('ReadLegacyRun', 'LadderIndex', ''),
            ('LogToken', 'Value', ''), ('ChoicePrefix', 'Upgrades,Count', 'Prefix = "";'),
            ('BeginObservation', 'Run,Rung,Phase', ''), ('WriteUpgradeRecord', 'EventName,Fields', ''),
            ('ObserveOffers', 'ScreenKey', ''), ('ReadCommittedChoice', 'Ladder', 'Side = ""; Chosen = "";'),
            ('ObserveLoadedSquad', 'ScreenKey', 'Prior = ""; Choice = "";'), ('SquadCoverage', 'HQ', ''),
            ('RecordSquad', 'Ladder,HQ,StartState', ''), ('ReadSquadConfigurations', 'Ladder', ''),
            ('BaselineGear', 'Configuration,SoldierClass', 'Items = "";'), ('AppendToken', 'Items,Value', ''),
            ('EquipmentLineage', 'Equipment,Manager', 'Lineage = "";'),
            ('InventoryEvidence', 'UnitState,StartState', 'Gear = ""; Mods = ""; bSawPrimary = false;'),
            ('RecordUpgradeRules', 'Ladder', 'Visited = 0;'), ('DescribeUpgradeItem', 'Manager,ItemName', ''),
        ):
            self.compile(name, args, setup)

    @staticmethod
    def config(klass):
        """Describe the next rung's natural loadout before any manual upgrade."""
        return NS(SoldierClassTemplate=klass, PrimaryWeaponTemplate='Rifle_CV', SecondaryWeaponTemplate='',
                  ArmorTemplate='', HeavyWeaponTemplate='', GrenadeSlotTemplate='', UtilityItem1Template='', UtilityItem2Template='')

    def compile(self, name, args, setup):
        """Translate bounded UC syntax and bind explicit native out-parameter doubles."""
        source = SOURCE.read_text(encoding='utf-8').replace('array<name> ReadSquadConfigurations', 'List ReadSquadConfigurations')
        match = re.search(r'event\s+' + name + r'\(UIScreen Screen\)\s*\{(.*?)\n\}', source, re.S)
        body = setup + (match[1] if match else function_body(source, name))
        body = body.replace("class'XComEngine'.static.GetStringCRC", 'CRC')
        body = re.sub(r'CRC\(([^)]*\$[^)]*)\)', lambda m: f'CRC({uc_concat(m[1])})', body)
        body = body.replace("class'X2LadderUpgradeTemplateManager'.static.GetLadderUpgradeTemplateManager()", 'GetTemplateManager()')
        body = body.replace("class'X2ItemTemplateManager'.static.GetItemTemplateManager()", 'GetItemManager()')
        body = body.replace("class'XComGameState_LadderProgress'.static.GetSquadProgressionMembers", 'ReadProcedural')
        body = body.replace("class'UITacticalQuickLaunch_MapData'.static.GetSqaudMemberNames(Ladder.LadderSquadName, Configurations)",
                            'Configurations = ReadConfigurations(Ladder.LadderSquadName)')
        body = body.replace("if (!class'UITacticalQuickLaunch_MapData'.static.GetConfigurableSoldierSpec(Configuration, Spec)",
                            'Spec = ReadConfig(Configuration); if (Spec == none')
        body = body.replace('GetSystemTime(Year, Month, DayOfWeek, Day, Hour, Minute, Second, Millisecond);',
                            'Year, Month, Day, Hour, Minute, Second, Millisecond = (2026, 12, 11, 12, 30, 0, 0);')
        body = re.sub(r"class'([^']+)'", r"'\1'", body)
        for loop, output in (('Index = 0; Index < Min(Count, Upgrades.Length); ++Index', 'Index in range(Min(Count,Upgrades.Length))'),
                             ('Slot = 0; Slot < Min(24, HQ.Squad.Length); ++Slot', 'Slot in range(Min(24,HQ.Squad.Length))'),
                             ('Index = 0; Index < Min(48, Count); ++Index', 'Index in range(Min(48,Count))')):
            body = body.replace(f'for ({loop})', f'for {output}')
        body = re.sub(r'while \(Equipment != none && Manager != none && Seen.Length < 8\s*'
                      r'&& Seen.Find\(Equipment.DataName\) == INDEX_NONE\)\s*\{',
                      'for _ in range(8) { if (Equipment == none || Manager == none || Seen.Find(Equipment.DataName) != -1) break;', body)
        body = body.replace('if (++Visited > 256)', 'Visited += 1; if (Visited > 256)')
        body = re.sub(r'(\b\w+)\s*\$=\s*([^;]+);', lambda m: f'{m[1]} = {uc_concat(m[1] + " $ " + m[2])};', body)
        body = re.sub(r'(\b(?:Clock|Observation|Fields|Details)\s*=\s*)([^;{}]*\$[^;{}]*);',
                      lambda m: m[1] + uc_concat(m[2]) + ';', body)
        body = re.sub(r'AppendToken\(Gear,\s*([^;]+)\);',
                      lambda m: 'AppendToken(Gear, ' + uc_concat(m[1]) + ');', body)
        body = re.sub(r'return\s+([^;{}]*\$[^;{}]*);', lambda m: 'return ' + uc_concat(m[1]) + ';', body)
        body = re.sub(r'WriteUpgradeRecord\(("[^"\n]*"),\s*(.*?)\);',
                      lambda m: f'WriteUpgradeRecord({m[1]}, {uc_concat(m[2])});' if '$' in m[2] else m[0], body, flags=re.S)
        body = re.sub(r'`log\((.*?), true, \'AutoplayXCom2\'\);',
                      lambda m: 'Log(' + uc_concat(m[1]) + ');', body, flags=re.S)
        state = ('OfferScreenKey, LoadedScreenKey, OfferLadderPath, OfferLadderID, '
                 'OfferRun, OfferPrior, OfferRung, OfferLedgerCount, '
                 'LeftOffer, RightOffer, Observation, Sequence, ObservationSerial')
        code = f'def {name}({args}):\n    global {state}\n' + translate_body(body)
        exec(compile(code, f'UC:{name}', 'exec'), self.env)

    def setup_rung(self, rung, units, ledger=(), time='private-campaign-creation'):
        """Replace history with the native identity preserved and new object IDs."""
        self.native.clear()
        self.history_serial += 1
        ladder = NativeSnapshot(kind='ladder', path=f'Transient.LadderProgress_{self.history_serial}', ObjectID=100 + rung, LadderIndex=1, LadderRung=rung, LadderSize=7,
                    ProgressionChoices1=UCArray(['ChoiceLeft'] * 6), ProgressionChoices2=UCArray(['ChoiceRight'] * 6),
                    ProgressionUpgrades=UCArray(ledger), SquadProgressionName='', LadderSquadName='Squad')
        hq = NS(kind='hq', ObjectID=200 + rung, Squad=UCArray(ref(soldier.ObjectID) for soldier in units))
        campaign = NS(kind='campaign', StartTime=time, GameIndex=3)
        self.native.update({soldier.ObjectID: soldier for soldier in units})
        self.native.update(XComGameState_LadderProgress=ladder, XComGameState_HeadquartersXCom=hq,
                           XComGameState_CampaignSettings=campaign)
        self.native.update({ladder.ObjectID: ladder, hq.ObjectID: hq})
        self.start = NS(GetGameStateForObjectID=self.native.get)
        return ladder

    def screen(self, kind, path=None, world=None):
        """Create a native screen actor with a qualified path and creation time."""
        self.screen_serial += 1
        return NativeSnapshot(kind=kind, path=path or f'Map.PersistentLevel.{kind}_{self.screen_serial}',
                              CreationTime=self.screen_serial, WorldInfo=world)

    def screen_choice(self, ladder, choice):
        """Model the stock player click's append before firing the real removal observer."""
        screen = self.screen('offer')
        self.env['OnInit'](screen)
        self.env['OnReceiveFocus'](screen)
        if choice:
            ladder.ProgressionUpgrades.AddItem(choice)
        self.env['OnRemoved'](screen)

    def soldier(self, identity, klass, gun, extra=(), upgrades=(), alive=True):
        """Create a squad member with specified installed gear in a committed slot."""
        inventory = [item(self.templates[gun], upgrades), *(item(self.templates[name]) for name in extra)]
        return unit(identity, klass, inventory, alive)

    def test_offer_reopen_left_and_right_commits_then_loaded_squad_through_cli(self):
        """Round-trip stock callbacks, two choices, class filters and partial application."""
        initial = [self.soldier(10, 'Ranger', 'Rifle_CV'), self.soldier(11, 'Specialist', 'Rifle_CV')]
        ladder = self.setup_rung(1, initial)
        self.screen_choice(ladder, None)
        self.screen_choice(ladder, 'ChoiceLeft')
        self.assertEqual(['ChoiceLeft'], ladder.ProgressionUpgrades)
        later = [self.soldier(20, 'Ranger', 'Rifle_BM'), self.soldier(21, 'Specialist', 'Rifle_CV', ['Stim'])]
        ladder = self.setup_rung(2, later, ['ChoiceLeft'])
        screen = self.screen('loaded')
        self.env['OnInit'](screen)
        self.env['OnReceiveFocus'](screen)
        self.env['OnRemoved'](screen)
        self.screen_choice(ladder, 'ChoiceRight')
        final = [self.soldier(30, 'Ranger', 'Rifle_BM', upgrades=['Scope']), self.soldier(31, 'Specialist', 'Rifle_CV', ['Stim'])]
        self.setup_rung(3, final, ['ChoiceLeft', 'ChoiceRight'])
        self.env['OnInit'](self.screen('loaded'))
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / 'Launch.log'
            output = Path(temporary) / 'report.json'
            log.write_text('\n'.join(self.logs), encoding='utf-8')
            cli = subprocess.run([sys.executable, str(TOOL), str(log), '--json', str(output)],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(0, cli.returncode, cli.stderr)
            report = json.loads(output.read_text(encoding='utf-8'))
        first, second = report['legacy_upgrades']
        self.assertEqual([], report['sessions'])
        self.assertEqual((1, 'left', 'confirmed'), (first['rung'], first['side'], first['application_status']))
        self.assertEqual((2, 'right', 'partial'), (second['rung'], second['side'], second['application_status']))
        self.assertEqual(['rifle_bm'], first['soldiers'][0]['expected'][0]['observed_items'])
        self.assertEqual(['scope'], second['soldiers'][0]['attachments_added'])
        self.assertEqual(['not_observed'], [effect['status'] for effect in second['soldiers'][1]['expected']])
        self.assertNotIn('private-campaign-creation', '\n'.join(self.logs))
        self.assertEqual(2, sum('|event=legacy_upgrade_loaded|' in line for line in self.logs))

    def test_stock_callbacks_ignore_other_screens_and_replaced_ledger(self):
        """A focus change or history replacement cannot stand in for a manual commit."""
        ladder = self.setup_rung(1, [])
        self.env['OnInit'](NS(kind='tactical'))
        self.assertEqual([], self.logs)
        offer = self.screen('offer')
        self.env['OnInit'](offer)
        self.setup_rung(1, [], ['ChoiceRight'])
        self.env['OnRemoved'](offer)
        self.assertNotIn('|event=legacy_upgrade_choice|', '\n'.join(self.logs))
        self.assertEqual([], ladder.ProgressionUpgrades)


    def test_map_travel_without_removed_does_not_retain_world_or_block_next_opening(self):
        """Release both old screen actors and ladder on travel, then observe the new stage."""
        ladder = self.setup_rung(2, [], ['ChoiceLeft'])
        previous_world = NativeSnapshot()
        loaded = self.screen('loaded', world=previous_world)
        offer = self.screen('offer', world=previous_world)
        self.env['OnInit'](loaded)
        self.env['OnReceiveFocus'](loaded)
        self.env['OnInit'](offer)
        previous = [weakref.ref(value) for value in (previous_world, loaded, offer, ladder)]
        reused_loaded_path = loaded.path
        del previous_world, loaded, offer, ladder
        ladder = self.setup_rung(3, [], ['ChoiceLeft', 'ChoiceRight'])
        self.assertTrue(all(reference() is None for reference in previous))
        loaded = self.screen('loaded', path=reused_loaded_path)
        self.env['OnReceiveFocus'](loaded)
        self.env['OnInit'](loaded)
        self.screen_choice(ladder, 'ChoiceRight')
        lines = '\n'.join(self.logs)
        self.assertEqual(2, lines.count('|event=legacy_upgrade_loaded|'))
        self.assertEqual(2, lines.count('|event=legacy_upgrade_offers|'))
        self.assertEqual(1, lines.count('|choice_status=committed|choice=ChoiceRight|side=right'))

    def test_late_remove_does_not_consume_new_offer_when_screen_path_is_reused(self):
        """A removal for an older screen key must leave the subsequent offer armed."""
        ladder = self.setup_rung(1, [])
        old_screen = self.screen('offer')
        self.env['OnInit'](old_screen)
        new_screen = self.screen('offer', path=old_screen.path)
        self.env['OnInit'](new_screen)
        self.env['OnReceiveFocus'](new_screen)
        ladder.ProgressionUpgrades.AddItem('ChoiceLeft')
        self.env['OnRemoved'](old_screen)
        self.assertFalse(any('|event=legacy_upgrade_choice|' in line for line in self.logs))
        self.env['OnRemoved'](new_screen)
        self.env['OnRemoved'](new_screen)
        self.assertEqual(1, sum('|choice_status=committed|choice=ChoiceLeft|side=left' in line for line in self.logs))

    def test_listener_instance_fields_are_scalar(self):
        """Reject UE3 object references in persistent listener fields."""
        source = SOURCE.read_text(encoding='utf-8')
        declarations = re.findall(r'^var\b[^;]+;', source, re.M)
        self.assertTrue(declarations)
        for declaration in declarations:
            with self.subTest(declaration=declaration):
                self.assertRegex(declaration, r'^var private (?:int|string|name)\s')


@unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'requires installed WOTC SDK')
class LegacyUpgradeSDKTests(unittest.TestCase):
    """Check native provenance for exact ledger append and start-state equipment."""

    def test_stock_manual_commit_and_loader_contract(self):
        """The choice is appended before screen removal and carried before applying equipment."""
        sdk = Path(os.environ['APX_SDK_SOURCE_ROOT']) / 'XComGame' / 'Classes'
        ladder = (sdk / 'XComGameState_LadderProgress.uc').read_text(encoding='cp1252')
        commit = function_body(ladder, 'OnComplete')
        self.assertIn('ProgressionChoices1[ LadderRung - 1 ]', commit)
        self.assertIn('ProgressionChoices2[ LadderRung - 1 ]', commit)
        self.assertLess(commit.index('ProgressionUpgrades.AddItem'), commit.index('UICloseLadderUpgradeScreen'))
        self.assertIn('NextCampaign.SetStartTime( CurrentCampaign.StartTime )', ladder)
        self.assertIn('NextMissionLadder.ProgressionUpgrades = LadderData.ProgressionUpgrades', ladder)
        apply = function_body(ladder, 'UpdateUnitState')
        self.assertIn('WeaponUpgradeTemplate.MutuallyExclusiveUpgrades.Find', apply)
        self.assertIn('WipeUpgradeTemplates', apply)
        self.assertIn('Entry.ClassFilter != string(SoldierConfigData.SoldierClassTemplate)', apply)
