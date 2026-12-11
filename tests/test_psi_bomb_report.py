"""Exercise witnessed Psi Bomb reports against committed native fixtures and the CLI."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest

import test_recorder_native_damage as native_recorder
from test_live_unit_stats import UCArray, translate_body
from test_mission_log import LOG, TOOL, record
from test_pending_detonation import SOURCE, Tile, field
from test_recorder_terminal_limit_v52 import uc_concat
from test_ui_gating import function_body

PSI = LOG.PSI_BOMB


def recorded_mark(seq, effect=101, history=10, unit=2):
    """Produce one public witness with the own soldier initially in its outline."""
    return record(seq, 'psi_bomb_mark', f'detonation_effect={effect}|detonation_stage2=202|history={history}'
                  f'|detonation_preview_own={unit}:10:20:3:1|psi_observation=witnessed')


def result(seq, effect=101, history=14, extra=''):
    """Produce the marker or one explicit target result for a committed detonation."""
    return record(seq, 'psi_bomb_result', f'detonation_effect={effect}|history={history}|psi_resolution=committed' + extra)


def analyze(lines):
    """Use the production session grouping and report analyzer."""
    return LOG.analyze_logs([('Launch.log', '\n'.join(lines))])['sessions'][0]['psi_bomb']


class PsiReportTests(unittest.TestCase):
    """Verify incomplete history, explicit outcomes and stable mark identities."""

    def test_strict_probe_tile_and_indices_parsing(self):
        """Malformed, out-of-range and conflicting values cannot create a hit."""
        self.assertIsNone(PSI.positive_id(True))
        self.assertIsNone(PSI.integers('1:abc:3', 3))
        self.assertEqual({'tile': [0, -2, 3], 'preview': 1}, PSI.probe_states('2:0:-2:3:1')[2])
        self.assertIsNone(PSI.tile_evidence({'psi_tile': '3'}))
        self.assertEqual(([], ['invalid_damage_indices']), PSI.damage_references({'psi_damage_indices': '0,,'}, {}))
        self.assertEqual(([], ['missing_native_damage']), PSI.damage_references(
            {'psi_damage_indices': 7, 'target': 2, 'history': 14}, {}))

    def test_native_outcome_uses_hit_or_application_and_not_geometry(self):
        """An inside soldier may be unselected, immune, missed, or unverified."""
        row = {'psi_preview': 1, 'psi_target_result': 'selected', 'target': 2, 'history': 14}
        self.assertEqual('unknown', PSI.native_outcome(row, {})[0])
        self.assertEqual('immune', PSI.native_outcome(row | {'psi_apply': 'AA_UnitIsImmune'}, {})[0])
        self.assertEqual('miss', PSI.native_outcome(row | {'psi_hit': 3}, {})[0])
        self.assertEqual('not_selected', PSI.native_outcome(row | {'psi_target_result': 'not_selected'}, {})[0])
        self.assertEqual('unknown', PSI.native_outcome(row | {'psi_target_result': 'not_selected', 'psi_damage_indices': 9}, {})[0])

    def test_missing_history_and_conflicting_repeated_identity_are_explicit(self):
        """An unreadable interval cannot certify a detonation, movement, or a zero result."""
        report = analyze([record(1, 'start', 'history=10'), recorded_mark(2),
                          record(3, 'patrol_history_gap', 'first=11|last=13'), result(4),
                          result(5, extra='|target=2|psi_tile=10:20:3|psi_preview=1|psi_target_result=not_selected'),
                          recorded_mark(6, effect=102, history=14), recorded_mark(7, effect=102, history=15),
                          record(8, 'limit'), record(9, 'end', 'outcome=win|history_pending=2')])
        self.assertEqual(['history_gap', 'record_limit', 'pending_history'], report[0]['reasons'])
        self.assertEqual(('unknown', 'unknown'), (report[0]['units'][0]['movement'], report[0]['units'][0]['outcome']))
        self.assertIn('conflicting_witnesses', report[1]['reasons'])
        self.assertIsNone(report[1]['detonation_history'])

    def test_legacy_record_has_public_mark_but_no_fabricated_link(self):
        """An archived visible unit record can show the outline and preserve uncertainty."""
        report = analyze([record(1, 'start'), record(2, 'unit', 'id=90|scope=visible_enemy'
                     '|pending_detonation=active_center|detonation_stage2=202|detonation_effect=101|detonation_preview_own=2:10:20:3:1'),
                     result(3), record(4, 'end', 'outcome=win')])
        mark, = report
        self.assertEqual(['legacy_observation'], mark['reasons'])
        self.assertNotIn('source', mark)
        self.assertIsNone(mark['detonation_history'])
        self.assertEqual(1, mark['units'][0]['initial']['preview'])

    def test_missing_own_position_cannot_prove_stationary_movement(self):
        """The same start and end tile cannot bridge a lost observation of the soldier."""
        move = record(3, 'psi_bomb_move', 'detonation_effect=101|history=11|target=2|psi_position=unknown')
        mark, = analyze([record(1, 'start', 'history=10'), recorded_mark(2), move, result(4),
                        result(5, extra='|target=2|psi_tile=10:20:3|psi_preview=1|psi_target_result=not_selected'),
                        record(6, 'end', 'outcome=win')])
        unit, = mark['units']
        self.assertEqual(('unknown', 'not_selected'), (unit['movement'], unit['outcome']))
        self.assertIn('position_history_gap', unit['reasons'])


def placed(identity, tile, hp=6, results=()):
    """Supply the ordinary own-soldier APIs used by the native history reader."""
    unit = native_recorder.unit(identity, hp=hp, results=results)
    unit.TileLocation = tile
    unit.GetTeam = lambda: 'XCom'
    unit.bRemoved = unit.bRemovedFromPlay = False
    unit.GetMyTemplate = lambda: NS(bIsCosmetic=False)
    return unit


class PsiRuntimeTests(unittest.TestCase):
    """Execute real UC report methods on an isolated tactical history."""

    def setUp(self):
        """Bind only native fixture boundaries and retain real recorder output."""
        self.recorder = native_recorder.NativeDamageRecorderTests()
        self.recorder.setUp()
        self.history = self.recorder.history
        original_read = self.history.GetGameStateForObjectID
        self.history.GetGameStateForObjectID = lambda identity, return_type='reference', index=None: original_read(
            identity, return_type, self.history.current if index is None else index)
        self.center = Tile(10, 20, 3)
        self.outside = Tile(13, 20, 3)
        self.env = dict(RecordedDetonations=UCArray(), bRecordedWitnessBudget=False, UCArray=UCArray,
                        XCOMHISTORY=self.history, XWORLD=NS(GetTileCoordinatesFromPosition=lambda tile: tile),
                        Min=min, Max=max, string=str, Join=lambda *parts: ''.join(map(str, parts)),
                        INDEX_NONE=-1, eTeam_XCom='XCom', eReturnType_Reference='reference',
                        eInterruptionStatus_Interrupt='eInterruptionStatus_Interrupt',
                        TELT_AbilityMultiTargetEffects='multi', XComGameState_Unit=lambda value: value if
                        hasattr(value, 'DamageResults') else None, XComGameState_Effect=lambda value: value if
                        hasattr(value, 'ApplyEffectParameters') else None,
                        XComGameStateContext_Ability=lambda c: c if c.kind == 'ability' else None,
                        NewWitness=lambda: NS(Probes=UCArray(), bResolved=False, RemovalFrame=None))
        for name, args, setup in (
            ('AddRecordedDetonation', 'PlayerID,Field,OwnProbes', 'Witness = NewWitness(); Details = "";'),
            ('IsRecordedPsiProbe', 'UnitState,PlayerID', ''),
            ('RecordedPsiTile', 'Tile', ''), ('RecordedPsiOutline', 'Field,Tile', ''),
            ('MatchesRecordedPsiStage', 'Field,Context', ''),
            ('HasRecordedPsiLink', 'Witness,History,Frame,BeforeIndex,LastGap', ''),
            ('RemovesRecordedPsiEffect', 'Witness,Frame', ''),
            ('ObserveRecordedDetonationFrame', 'PlayerID,History,Frame,BeforeIndex,LastGap,Moves,Outcomes', 'VerifiedCount = 0;'),
            ('DescribeRecordedPsiMoves', 'PlayerID,History,Frame,BeforeIndex,Witness,Moves', ''),
            ('RecordedPsiTargetResult', 'Context,UnitID', 'TargetCount = 0;'),
            ('RecordedPsiDamageIndices', 'UnitState,Context', 'Indices = "";'),
            ('DescribeRecordedPsiResults', 'PlayerID,History,Frame,BeforeIndex,Context,Witness,Outcomes', ''),
        ):
            self.compile(name, args, setup)
        self.recorder.uc['PsiBombWitness'] = NS(ObserveRecordedDetonationFrame=self.env['ObserveRecordedDetonationFrame'])
        self.recorder.uc['LastPsiGap'] = -1
        self.compile('RecordPsiBombFrame', 'Frame,BeforeIndex', '', recorder=True)

    def compile(self, name, args, setup, recorder=False):
        """Translate bounded UC syntax and preserve the methods' actual field values."""
        body = setup + function_body(native_recorder.recorder.SOURCE if recorder else SOURCE.read_text(), name)
        body = body.replace('local array<string> Moves, Outcomes;', 'local array<string> Moves; local array<string> Outcomes;')
        for condition, loop in (
            ('Index = 0; Index < Min(8, OwnProbes.Length); ++Index', 'range(Min(8,OwnProbes.Length))'),
            ('Index = 0; Index < RecordedDetonations.Length; ++Index', 'range(RecordedDetonations.Length)'),
            ('Index = 0; Index < Context.InputContext.MultiTargets.Length; ++Index', 'range(Context.InputContext.MultiTargets.Length)'),
            ('Index = First; Index < UnitState.DamageResults.Length; ++Index', 'range(First,UnitState.DamageResults.Length)'),
        ):
            body = body.replace(f'for ({condition})', f'for Index in {loop}')
        body = re.sub(r'(foreach (?:Moves|Outcomes)\(Report\))\s*(Emit\([^;]+;)', r'\1 { \2 }', body)
        body = re.sub(r'(\b\w+)\s*\$=\s*([^;]+);', lambda m: f'{m[1]} = {uc_concat(m[1] + " $ " + m[2])};', body)
        body = re.sub(r'(\b(?:Clock|Fields|Details|Position|Shared)\s*=\s*)([^;{}]*\$[^;{}]*);',
                      lambda m: m[1] + uc_concat(m[2]) + ';', body)
        body = re.sub(r'return\s+([^;{}]*\$[^;{}]*);', lambda m: 'return ' + uc_concat(m[1]) + ';', body)
        body = re.sub(r'(Moves\.AddItem|Outcomes\.AddItem|Emit)\((.*?)\);',
                      lambda m: m[1] + '(' + uc_concat(m[2]) + ');' if '$' in m[2] else m[0], body, flags=re.S)
        if recorder:
            body = re.sub(r'Emit\(Join\(("[^"\n]*"),([^;]+)\)\);', r'Emit(\1, Join(\2));', body)
        code = f'def {name}({args}):\n    global bRecordedWitnessBudget\n' + translate_body(body)
        env = self.recorder.uc if recorder else self.env
        exec(compile(code, f'UC:{name}', 'exec'), env)

    def put(self, history, context, changed, effects=(), parent=None):
        """Commit native deltas and expose exact-frame state lookup separately."""
        self.history.put(history, context, changed, objects=effects)
        frame = self.history.frames[history]
        frame.ParentGameState = parent
        frame.GetGameStateForObjectID = lambda identity: next((obj for obj in [*changed, *effects]
                                                               if obj.ObjectID == identity), None)
        return frame

    def effect(self, effect_id, source=90, removed=False):
        """Model the already-known effect and its applied center in one state."""
        return NS(ObjectID=effect_id, bRemoved=removed, iTurnsRemaining=0 if removed else 1,
                  ApplyEffectParameters=NS(SourceStateObjectRef=native_recorder.ref(source),
                  TargetStateObjectRef=native_recorder.ref(source), AbilityInputContext=NS(TargetLocations=UCArray([self.center]))))

    def context(self, kind='other', source=90, stage=202, targets=(), chain=-1):
        """Represent a native delta or exact stock stage with controlled target results."""
        context = native_recorder.NativeContext(kind, source=source, extra=targets)
        context.InputContext.AbilityRef = native_recorder.ref(stage)
        context.InputContext.TargetLocations = UCArray([self.center])
        context.InputContext.AbilityTemplateName = 'StageFixture'
        context.ResultContext.EffectRedirects = UCArray()
        context.ResultContext.MultiTargetEffectResults = UCArray(NS(ApplyResults=UCArray(['AA_Success'])) for _ in targets)
        context.EventChainStartIndex = chain
        return context

    def mark(self, effect, source, stage, probes):
        """Serialize the actual witness for an already public field and real own probes."""
        observation = field()
        observation.Center, observation.SourceID, observation.Stage2ID, observation.EffectID = self.center, source, stage, effect
        observation.PreviewTiles = UCArray([self.center])
        details = self.env['AddRecordedDetonation'](7, observation, UCArray(map(native_recorder.ref, probes)))
        if details:
            self.recorder.uc['Emit']('psi_bomb_mark', f'|history={self.history.current}' + details)
        return details

    def damage(self, context, target):
        """Stamp one actual stage-two multi-target result for the specified soldier."""
        damage = native_recorder.hit(context, 2, source=context.InputContext.SourceObject.ObjectID, target=target)
        source = damage.SourceEffect
        source.AbilityStateObjectRef = context.InputContext.AbilityRef
        source.EffectRef.SourceTemplateName = context.InputContext.AbilityTemplateName
        source.EffectRef.LookupType = 'multi'
        return damage

    def test_three_separate_marks_and_native_damage_through_cli(self):
        """Run recorder, parser and CLI for re-entry, staying and repeated marking."""
        self.put(10, self.context(), [placed(2, self.center), placed(3, self.center)],
                 [self.effect(101), self.effect(102, 91)])
        self.recorder.uc['Emit']('start', '|mission=ChallengeAbductionTrainyard|history=10')
        self.mark(101, 90, 202, [2])
        self.assertEqual('', self.mark(101, 90, 202, [2]))
        self.mark(102, 91, 203, [3])
        self.put(11, self.context(), [placed(2, self.outside)])
        self.put(12, self.context(), [placed(2, self.center)])
        self.put(13, self.context(), [placed(2, self.outside)])
        self.put(14, self.context('ability'), [], [self.effect(101, removed=True)])
        removal = self.put(15, self.context(chain=15), [], [self.effect(102, 91, removed=True)])
        second = self.context('ability', source=91, stage=203, targets=[3], chain=15)
        self.put(16, second, [placed(3, self.center, hp=4, results=[self.damage(second, 3)])], parent=removal)
        self.recorder.drain()
        self.put(17, self.context(), [placed(2, self.center)], [self.effect(103)])
        self.mark(103, 90, 202, [2])
        third = self.context('ability', targets=[2])
        self.put(18, third, [placed(2, self.center, hp=4, results=[self.damage(third, 2)])])
        self.recorder.drain()
        self.recorder.uc['Emit']('end', '|history=18|outcome=win')
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / 'Launch.log'
            output = Path(temporary) / 'report.json'
            log.write_text('\n'.join(self.recorder.logs), encoding='utf-8')
            cli = subprocess.run([sys.executable, str(TOOL), str(log), '--json', str(output)],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(0, cli.returncode, cli.stderr)
            report = json.loads(output.read_text(encoding='utf-8'))
        a, b, c = report['sessions'][0]['psi_bomb']
        self.assertEqual([(101, 14), (102, 16), (103, 18)], [(row['effect'], row['detonation_history']) for row in (a, b, c)])
        self.assertEqual(('moved', 'not_selected', True), tuple(a['units'][0][key] for key in ('movement', 'outcome', 'reentered_preview')))
        self.assertEqual(('stayed', ['16:3:0']), tuple(b['units'][0][key] for key in ('movement', 'damage_keys')))
        self.assertEqual(('stayed', ['18:2:0']), tuple(c['units'][0][key] for key in ('movement', 'damage_keys')))
        outcome_rows = [line for line in self.recorder.logs if '|event=psi_bomb_result|' in line]
        self.assertTrue(all('|source=' not in line and '|detonation_stage2=' not in line for line in outcome_rows))

    def test_matching_stage_requires_same_height_and_proof_after_gap(self):
        """Shared area and template cannot merge two native effect identities."""
        self.put(10, self.context(), [placed(2, self.center)], [self.effect(101), self.effect(104)])
        self.mark(101, 90, 202, [2])
        self.mark(104, 90, 202, [2])
        candidate = self.context('ability')
        candidate.InputContext.TargetLocations = UCArray([Tile(10, 20, 4)])
        witness = self.env['RecordedDetonations'][0]
        self.assertFalse(self.env['MatchesRecordedPsiStage'](witness.Field, candidate))
        actual = self.put(11, self.context('ability'), [])
        self.assertTrue(self.env['HasRecordedPsiLink'](witness, self.history, actual, 10, -1))
        self.assertFalse(self.env['HasRecordedPsiLink'](witness, self.history, actual, 10, 11))
        motions, results = UCArray(), UCArray()
        self.env['ObserveRecordedDetonationFrame'](7, self.history, actual, 10, -1, motions, results)
        self.assertEqual(2, len(results))
        self.assertTrue(all('unverified_effect_link' in entry for entry in results))
        self.assertFalse(any(w.bResolved for w in self.env['RecordedDetonations']))

    def test_record_budget_and_target_outcome_unknown(self):
        """Bound the witness list and avoid claiming unmatched target outcomes."""
        self.put(10, self.context(), [placed(2, self.center)])
        self.env['RecordedDetonations'].extend(NS(Field=NS(EffectID=index)) for index in range(1, 33))
        self.assertIn('witness_budget', self.mark(50, 90, 202, [2]))
        self.assertEqual('', self.mark(51, 90, 202, [2]))
        stage = self.context('ability', targets=[2])
        stage.ResultContext.MultiTargetHitResults = UCArray()
        self.assertEqual('|psi_target_result=unknown', self.env['RecordedPsiTargetResult'](stage, 2))
        self.assertEqual('', self.env['RecordedPsiDamageIndices'](placed(2, self.center), stage))

    def test_removed_source_without_activation_preserves_unknown_result(self):
        """Removing the source and its effect does not establish a detonation or a miss."""
        self.put(10, self.context(), [placed(2, self.center)], [self.effect(101)])
        self.recorder.uc['Emit']('start', '|history=10')
        self.mark(101, 90, 202, [2])
        self.put(11, self.context(), [], [self.effect(101, removed=True)])
        self.recorder.drain()
        self.recorder.uc['Emit']('end', '|history=11|outcome=win')
        mark, = analyze(self.recorder.logs)
        self.assertEqual(['missing_resolution'], mark['reasons'])
        self.assertEqual('unknown', mark['units'][0]['outcome'])


@unittest.skipUnless(os.environ.get('APX_SDK_SOURCE_ROOT'), 'requires installed WOTC SDK')
class PsiRuntimeSDKTests(unittest.TestCase):
    """Check stock identity and target-selection provenance behind the report."""

    def test_stock_stage_rebuilds_targets_at_the_mark_and_commits_indexed_results(self):
        """Verify delayed removal, stage-two targets and effect-array indexing in SDK source."""
        sdk = Path(os.environ['APX_SDK_SOURCE_ROOT']) / 'XComGame' / 'Classes'
        delayed = (sdk / 'X2Effect_DelayedAbilityActivation.uc').read_text(encoding='cp1252')
        self.assertIn('TriggerEvent(DelayedEffect.TriggerEventName, SourceUnit, SourceUnit)', delayed)
        abilities = (sdk / 'XComGameState_Ability.uc').read_text(encoding='cp1252')
        listener = function_body(abilities, 'AbilityTriggerEventListener_ValidAbilityLocation')
        self.assertIn('ValidTile = ValidActivationTiles[0]', listener)
        self.assertIn('GatherAdditionalAbilityTargetsForLocation(ValidActiviationLocation, Targets)', listener)
        self.assertIn('TargetLocations.AddItem(ValidActiviationLocation)', listener)
        template = function_body((sdk / 'X2Ability_Cyberus.uc').read_text(encoding='cp1252'), 'CreatePsiBombStage2Ability')
        self.assertIn('RiftDamageEffect.bIgnoreArmor = true', template)
        self.assertIn('Template.AddMultiTargetEffect(RiftDamageEffect)', template)
        effects = (sdk / 'X2Ability.uc').read_text(encoding='cp1252')
        self.assertIn('AbilityContext.ResultContext.MultiTargetEffectResults[TargetIndex] = MultiTargetEffectResults', effects)
