"""#580. Record active instances without calling their effect or inferring the cause of an attack."""

import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from test_live_unit_stats import UCArray, translate_body
from test_mission_log import LOG
from test_mission_evidence_v101 import cli
from test_recorder_native_damage import adapt_uc, ref
from test_recorder_terminal_limit_v52 import compile_lifecycle, uc_concat
from test_ui_gating import CHECKS, function_body

SOURCE = Path(__file__).resolve().parents[1] / 'AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_MissionRecorder.uc'
E = LOG.EQUIPMENT


def bind(env):
    """Adapt production array loops and text concatenation without replacing any validation gates."""
    source = SOURCE.read_text()
    for name, args in [('ObservedModifiers', 'Active'), ('EffectObservation', 'TargetID,EffectID'),
                       ('ReadEffectRoster', 'Subject,Rows'), ('RecordActiveEffects', 'Subject,Index,Scope')]:
        body = function_body(source, name)
        body = body.replace('for (Index = 0; Index < Active.StatChanges.Length; ++Index)',
                            'for Index in range(Active.StatChanges.Length)')
        body = body.replace('for (Index = 0; Index < Min(64, Subject.AffectedByEffects.Length); ++Index)',
                            'for Index in range(Min(64,Subject.AffectedByEffects.Length))')
        body = re.sub(r'((?:Fields|Header|Roster)\s*=(?!=)\s*)([^;{}]*\$[^;{}]*);',
                      lambda m: m[1] + uc_concat(m[2]) + ';', body)
        code = f'def {name}({args}):\n' + translate_body(adapt_uc(body))
        exec(compile(code, f'APX_MissionRecorder.uc:{name}', 'exec'), env)
    return env


class EffectInstanceTests(unittest.TestCase):
    """Drive one changing effect on a soldier through the live recorder's text format."""

    def setUp(self):
        """Use a signed, fractional change, a source and ability, and an absent item reference."""
        self.logs = []
        self.subject = NS(ObjectID=77, AffectedByEffects=UCArray([ref(81)]))
        params = NS(TargetStateObjectRef=ref(77), SourceStateObjectRef=ref(92),
                    AbilityStateObjectRef=ref(98), ItemStateObjectRef=ref(0))
        self.definition = NS(Class=NS(Name='TestClass'), EffectName='Effect', WatchRule='PlayerTurnBegin',
                             bInfiniteDuration=False)
        self.mod = NS(StatType='eStat_Mobility', StatAmount=-1.5, ModOp='MODOP_Addition', ApplicationRule='ECSMAR_Additive')
        self.active = NS(ObjectID=81, bRemoved=False, ApplyEffectParameters=params, iStacks=1, iTurnsRemaining=2,
                         StatChanges=UCArray([self.mod]), GetX2Effect=lambda: self.definition)
        self.history = NS(GetGameStateForObjectID={77:self.subject, 81:self.active}.get,
                          GetCurrentHistoryIndex=Mock(return_value=10))
        unit = NS(UnitID=77, EffectRoster='', EffectScope='', EffectRows=UCArray())
        self.uc = bind(compile_lifecycle(dict(
            bStarted=True, bFinished=False, bLimitReported=False, Sequence=0, MaxRecords=1000,
            SessionID='effects', Decision=1, Log=self.logs.append, Join=lambda *xs: ''.join(map(str, xs)),
            string=str, Safe=str, Len=len, UCArray=UCArray, EnableFullIntel=True, INDEX_NONE=-1,
            Clamp=lambda n, lo, hi: max(lo, min(hi, n)), XComGameState_Effect=lambda value: value,
            XCOMHISTORY=self.history, RecordedHistory=self.history, Units=UCArray([unit]))))
        self.uc['Emit']('start', '|mission=Test|history=10|full_intel_enabled=True|revision=mission-report-v171')

    def observe(self, scope='friendly'):
        """Parse only the changed rows since the previous observation."""
        offset = len(self.logs)
        self.uc['RecordActiveEffects'](self.subject, 0, scope)
        return [LOG.parse_record(line) for line in self.logs[offset:]]

    def test_change_and_disappearance_through_zip(self):
        """Distinguish a changed duration, an empty change vector and an absent effect."""
        self.assertEqual(2, len(self.observe()))
        self.assertFalse(self.observe())
        self.history.GetCurrentHistoryIndex.return_value = 11
        self.active.iTurnsRemaining = 1
        self.active.StatChanges.clear()
        self.assertEqual(1, len(self.observe()))
        self.subject.AffectedByEffects.clear()
        self.assertEqual(1, len(self.observe()))
        raw = '\n'.join(self.logs)
        text, output = cli(raw, raw)
        first, active, changed, last = output['sessions'][0]['equipment_evidence']['effect_samples']
        self.assertEqual([81], first['instances'])
        self.assertEqual((92, 98, 0, 2), tuple(active[k] for k in ('applied_by', 'via_ability', 'via_item', 'ticks_left')))
        self.assertEqual(-1.5, active['changes'][0]['amount'])
        self.assertEqual((1, []), (changed['ticks_left'], changed['changes']))
        self.assertEqual(([81], []), (last['no_longer_listed'], last['instances']))
        self.assertIn('no longer listed=[81]', text)
        self.assertIn('applied by=92 ability=98', text)
        for previous in (raw.replace('v171', 'v170'), raw.replace('enabled=True', 'enabled=False')):
            report = LOG.analyze_logs([('Launch.log', previous)])
            self.assertNotIn('effect_samples', report['sessions'][0]['equipment_evidence'])

    def test_ownership_reference_and_stale_clock(self):
        """Reject wrong targets and invalid frames. Never use the extra damage reserve or bypass full intel."""
        for key in ('EnableFullIntel', 'bLimitReported', 'bTerminalScoreWritten', 'bRecordingEpochInvalid'):
            self.uc[key] = not self.uc[key]
            self.assertFalse(self.observe())
            self.uc[key] = not self.uc[key]
        self.history.GetCurrentHistoryIndex.side_effect = [10, 11]
        self.assertFalse(self.observe())
        self.history.GetCurrentHistoryIndex.side_effect = None
        self.assertFalse(self.uc['EffectObservation'](70, 81))
        self.active.bRemoved = True
        roster, = self.observe()
        self.assertFalse(roster['complete'])
        self.assertFalse(self.uc['bDamageLimitReached'])

    def test_scope_and_partial_rosters(self):
        """Neither an unverified list nor a different observation side can prove removal."""
        first, original = self.observe()
        self.assertEqual(2, len(self.observe('visible_enemy')))
        self.subject.AffectedByEffects.append(ref(81))
        incomplete, = self.observe('visible_enemy')
        self.assertFalse(incomplete['complete'])
        self.subject.AffectedByEffects.clear()
        last, = self.observe('visible_enemy')
        samples = list(E.effect_samples([first, original, incomplete, last], (), ()))
        self.assertNotIn('no_longer_listed', samples[-1])
        self.assertFalse(list(E.effect_samples([first, original], (first['seq'],), ())))
        self.assertEqual(1, len(list(E.effect_samples([first, dict(original, history=9)], (), ()))))
        self.assertEqual(1, len(list(E.effect_samples([first, dict(original, scope='visible_enemy')], (), ()))))

    def test_unavailable_modifiers_and_invalid_encodings(self):
        """A missing or too long declaration is distinct from an empty one."""
        self.active.StatChanges *= 13
        self.assertEqual('?', self.uc['ObservedModifiers'](self.active))
        first, row = self.observe()
        self.assertIsNone(E.effect_detail(row)['changes'])
        self.assertEqual([], E.observed_changes('s'))
        for bad in ('s/o:nan:x:r', 's/hp:1:op', 's/', 'x', None):
            self.assertRaises(ValueError, E.observed_changes, bad)
        for bad in ('i/1/1', 'i/0', 'i/2147483648', 'i/77/hi', None):
            self.assertIsNone(E.roster_ids(bad))
        for key, bad in [('ticks_left', True), ('stacks', -1), ('effect', 0), ('changes', 's/a:1'),
                         ('applied_by', None), ('infinite', 1)]:
            self.assertIsNone(E.effect_detail(row | {key: bad}))
        self.assertEqual([81], E.roster_ids(first['instances']))
        self.assertEqual(16, len(list(E.effect_lines([dict(row, changes=None)] * 18))))
        self.assertIn('RecordActiveEffects(UnitState, Index, Scope)', function_body(SOURCE.read_text(), 'RecordUnit'))

    @unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'private SDK required')
    def test_dynamic_state_and_sdk_fields(self):
        """Check dynamic effect fields and the operation slots from the supplied WOTC SDK."""
        root = CHECKS.find_sdk_root(Path(os.environ['APX_SDK_SOURCE_ROOT'])) / 'XComGame/Classes'
        active = (root / 'XComGameState_Effect.uc').read_text(encoding='utf-8-sig', errors='replace')
        for field in ('array<StatChange> StatChanges', 'iTurnsRemaining', 'iStacks', 'X2Effect_Persistent GetX2Effect()'):
            self.assertIn(field, active)
        definitions = (root / 'X2TacticalGameRulesetDataStructures.uc').read_text(encoding='utf-8-sig', errors='replace')
        change = definitions.split('struct native StatChange\n')[1].split('structdefaultproperties')[0]
        for field in ('StatType', 'StatAmount', 'ModOp', 'ApplicationRule'):
            self.assertIn(field, change)
        self.assertIn('NewEffectState.StatChanges', (root / 'X2Effect_PersistentStatChange.uc').read_text(
            encoding='utf-8-sig', errors='replace'))
