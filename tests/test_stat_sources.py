"""#574. Compare template, difficulty, base and live values for the same unit."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray, translate_body
from test_mission_log import LOG
from test_mission_evidence_v101 import cli
from test_recorder_native_damage import adapt_uc
from test_recorder_terminal_limit_v52 import compile_lifecycle
from test_ui_gating import function_body, CHECKS

SOURCE = Path(__file__).resolve().parents[1] / 'AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_MissionRecorder.uc'
EQUIPMENT = LOG.EQUIPMENT
NAMES = ('HP', 'Offense', 'Defense', 'Mobility', 'CritChance', 'Dodge', 'Will', 'PsiOffense',
         'ArmorMitigation', 'HackDefense', 'DetectionRadius', 'ShieldHP')


def template(mask, dodge, name='Test'):
    """Expose the declaration independently of the unit's own base and current values."""
    return NS(DataName=name, bShouldCreateDifficultyVariants=True, TemplateAvailability=mask,
              GetCharacterBaseStat=lambda key: dodge if key == 'Dodge' else 0)


def bind_stats(env):
    """Adapt only out arguments, default locals, constants and the native manager boundary."""
    source = SOURCE.read_text()
    for name, args in [('UniqueDifficultyTemplate', 'CharacterName,Difficulty,Variants'),
                       ('StatComparisonTemplate', 'Character,Difficulty'),
                       ('StatComparison', 'Subject,Character,Variant,Stat'),
                       ('StatFields', 'Subject,Scope,Difficulty'), ('RecordStatChange', 'Subject,Index,Scope')]:
        body = adapt_uc(function_body(source, name))
        body = body.replace("class'X2DataTemplate'.const.", '')
        body = body.replace("class'X2CharacterTemplateManager'.static.GetCharacterTemplateManager()", 'ReadManager()')
        body = body.replace('Variant = StatComparisonTemplate(Character, Difficulty, Status);',
                            'Variant,Status = StatComparisonTemplate(Character, Difficulty);')
        if name == 'UniqueDifficultyTemplate':
            body = 'Selected = none;' + body
        if name in ('UniqueDifficultyTemplate', 'StatComparisonTemplate'):
            body = re.sub(r'return (Selected|Character|none);', r'return (\1,Status);', body)
            body = body.replace('Variants, Status);', 'Variants);')
        code = f'def {name}({args}):\n' + translate_body(body)
        exec(compile(code, f'APX_MissionRecorder.uc:{name}', 'exec'), env)
    return env


class StatSourceTests(unittest.TestCase):
    """Exercise the current recorder with independently adjustable world and unit references."""

    def setUp(self):
        """Use a returned rookie template, tactical commander variant, and a modified combatant."""
        self.logs = []
        self.base, self.variant = template(32, 15), template(128, 33)
        self.variants = [self.base, self.variant]
        self.live = dict(Dodge=25, Defense=-10, HP=4)
        self.unit = NS(ObjectID=99, GetMyTemplate=lambda: self.base,
                       GetBaseStat=lambda k: 31 if k == 'Dodge' else 0,
                       GetCurrentStat=lambda k: self.live.get(k, 0))
        self.manager = NS(FindDataTemplateAllDifficulties=lambda _, rows: rows.extend(self.variants))
        self.history = NS(GetCurrentHistoryIndex=Mock(return_value=10), GetGameStateForObjectID=lambda _: self.unit)
        state = dict(bStarted=True, bFinished=False, bLimitReported=False, Sequence=0, MaxRecords=1000,
                     SessionID='stats', Safe=str, Decision=1, Log=self.logs.append, Join=lambda *xs: ''.join(map(str, xs)),
                     Repl=lambda text, old, new: text.replace(old, new), Chr=chr, string=str, UCArray=UCArray,
                     Clamp=lambda v, lo, hi: max(lo, min(hi, v)), X2CharacterTemplate=lambda entry: entry,
                     MAX_DIFFICULTY_INDEX=4, BITFIELD_GAMEAREA_Rookie=32, BITFIELD_GAMEAREA_ALL_DIFFICULTIES=992,
                     ReadManager=lambda: self.manager, XCOMHISTORY=self.history, RecordedHistory=self.history,
                     Units=UCArray([NS(UnitID=99, StatSnapshot='')]), TacticalDifficultySetting=2)
        state.update({'eStat_' + name: name for name in NAMES})
        self.uc = bind_stats(compile_lifecycle(state))
        self.read = self.uc['RecordStatChange']

    def test_select_by_mask_only(self):
        """Ignore order, foreign objects, multi-bit masks and aliases, reject distinct matches."""
        read = self.uc['UniqueDifficultyTemplate']
        self.variants.extend([None, template(128, 17, 'Other'), template(992, 10), self.variant])
        rows = UCArray(reversed(self.variants))
        self.assertEqual((self.variant, 'variant'), read('Test', 2, rows))
        for index in (-1, 3, 5):
            self.assertEqual((None, 'unavailable'), read('Test', index, rows))
        rows.append(template(128, 34))
        self.assertEqual((None, 'ambiguous'), read('Test', 2, rows))
        self.assertEqual((None, 'unavailable'), read('Test', 0, UCArray([self.base] * 17)))

    def test_shared_missing_and_template_reads(self):
        """A missing manager cannot establish a variant. A shared template requires a valid mask."""
        read = self.uc['StatComparisonTemplate']
        self.manager = None
        self.assertEqual((None, 'unavailable'), read(self.base, 2))
        self.assertEqual('15,?,31,25', self.uc['StatComparison'](self.unit, self.base, None, 'Dodge'))
        self.base.bShouldCreateDifficultyVariants = False
        self.assertEqual((None, 'unavailable'), read(self.base, 2))
        self.base.TemplateAvailability = 992
        self.assertEqual((self.base, 'shared'), read(self.base, 2))
        fields = self.uc['StatFields'](self.unit, 'friendly', 2)
        self.assertIn('|comparison=shared', fields)
        self.assertIn('|stat_dodge=15,15,31,25', fields)

    def test_stale_reference_history_and_limits(self):
        """Do not cache a stale or suppressed sample, so the next valid observation can be emitted."""
        self.read(self.unit, -1, 'friendly')
        self.read(NS(ObjectID=99), 0, 'friendly')
        for key in ('bLimitReported', 'bRecordingEpochInvalid', 'bTerminalScoreWritten'):
            self.uc[key] = True
            self.read(self.unit, 0, 'friendly')
            self.uc[key] = False
        self.history.GetCurrentHistoryIndex.side_effect = [10, 11]
        self.read(self.unit, 0, 'friendly')
        self.assertFalse(self.logs)
        self.assertFalse(self.uc['Units'][0].StatSnapshot)

    def test_four_sources_through_zip(self):
        """Read both sides, a live modifier, and a lost variant without multiplying unchanged readings."""
        self.uc['Emit']('start', '|mission=Test|history=10|difficulty=2|revision=mission-report-v168')
        self.read(self.unit, 0, 'visible_enemy')
        self.read(self.unit, 0, 'visible_enemy')
        self.live['Dodge'] = 0
        self.history.GetCurrentHistoryIndex.return_value = 11
        self.read(self.unit, 0, 'visible_enemy')
        self.variants.clear()
        self.read(self.unit, 0, 'friendly')
        raw = '\n'.join(self.logs)
        text, report = cli(raw, raw)
        first, changed, last = report['sessions'][0]['equipment_evidence']['unit_stats']
        self.assertEqual(dict(returned_template=15, difficulty_template=33, unit_base=31, current=25),
                         first['stats']['dodge'])
        self.assertEqual(-10, first['stats']['defense']['current'])
        self.assertEqual((0, 11), (changed['stats']['dodge']['current'], changed['history']))
        self.assertIsNone(last['stats']['dodge']['difficulty_template'])
        self.assertEqual('friendly', last['scope'])
        self.assertIn('dodge=15/33/31/25', text)
        self.assertIn('dodge=15/?/31/0', text)
        self.assertEqual(13, len(list(EQUIPMENT.stat_lines([first] * 15))))

    def test_validate_seal_and_source_identity(self):
        """Reject truncated, contradictory or malformed evidence without using a previous comparison."""
        self.read(self.unit, 0, 'visible_enemy')
        row = LOG.parse_record(self.logs[0])
        for key, bad in [('difficulty', 1), ('comparison', 'unknown'), ('comparison', 'shared'),
                         ('sealed', True), ('unit', 0), ('stat_dodge', '1,?,3,4'), ('scope', 'other')]:
            self.assertIsNone(EQUIPMENT.stat_sample(row | {key: bad}, 2))
        for value in ('0,0,0', '0,1e99,0,0', '0,0,nan,0', '?,0,1,1', None):
            self.assertIsNone(EQUIPMENT.stat_values(value, 'variant'))
        self.assertIsNone(EQUIPMENT.stat_values('0,0,0,0', 'ambiguous'))
        self.assertEqual(0, EQUIPMENT.stat_values('0,0,0,0', 'shared')['current'])

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'private SDK required')
    def test_sdk_mask_and_unit_contract(self):
        """Pin the bit selection, variant naming and distinct unit readers to the supplied SDK."""
        root = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        template_source = (root / 'X2DataTemplate.uc').read_text(encoding='utf-8-sig')
        self.assertIn('BITFIELD_GAMEAREA_Rookie * (1 << DifficultyIndex)', template_source)
        self.assertIn('NewTemplate.SetDifficulty(DifficultyIndex)', template_source)
        self.assertIn('FindDataTemplateAllDifficulties(name DataName, out array<X2DataTemplate> Templates)',
                      (root / 'X2DataTemplateManager.uc').read_text(encoding='utf-8-sig'))
        unit = (root / 'XComGameState_Unit.uc').read_text(encoding='utf-8-sig', errors='replace')
        for reader in ('GetBaseStat', 'GetCurrentStat'):
            self.assertIn('native function float ' + reader, unit)
        self.assertIn('RecordStatChange(UnitState, Index, Scope)', function_body(SOURCE.read_text(), 'RecordUnit'))
