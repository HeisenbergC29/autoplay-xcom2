"""Regression checks for restrictions reported by the real WOTC compiler.

These test the preflight scanner, not UnrealScript compilation or gameplay.
"""

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sdk_checks", ROOT / "tools/check-sdk-references.py")
CHECKS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKS)


class EscapedMacroPrefixTests(unittest.TestCase):
    def test_rejects_backslashes_from_relay_diagnostic_code(self):
        source = (
            'function RecordSabotageRelayCandidates(int Turn)\n'
            '{\n'
            '    if (RecordedMissionType != "SabotageTransmitter" || \\`TACTICALRULES == none)\n'
            '        return;\n'
            "    foreach \\`XCOMHISTORY.IterateByClassType(class'XComGameState_Unit', Soldier)\n"
            '    {\n'
            '        Ability = XComGameState_Ability(\\`XCOMHISTORY.GetGameStateForObjectID(Ref.ObjectID));\n'
            '    }\n'
            '}\n'
        )
        self.assertEqual(CHECKS.escaped_macro_prefixes(source), [3, 5, 7])

    def test_ignores_escaped_examples_in_comments_and_literals(self):
        source = (
            '// Example: \\`XCOMHISTORY\n'
            '/* A multiline example:\n \\`TACTICALRULES */\n'
            'var string Example = "\\`XWORLD";\n'
            "var name ExampleName = '\\`XCOMHISTORY';\n"
            'var string Quoted = "\\\"escaped quote\\\" then \\`XWORLD";\n'
            'if (\\`TACTICALRULES == none) return;\n'
        )
        self.assertEqual(CHECKS.escaped_macro_prefixes(source), [7])

    def test_accepts_real_macros_and_normal_string_backslashes(self):
        source = (
            '`log("C:\\\\Logs\\\\Launch.log", true, \'AutoplayXCom2\');\n'
            'if (`XCOMHISTORY != none && `TACTICALRULES != none)\n'
            '    Tile = `XWORLD.GetTileCoordinatesFromPosition(Position);\n'
        )
        self.assertEqual(CHECKS.escaped_macro_prefixes(source), [])

    def test_current_mod_has_no_escaped_macro_prefixes(self):
        # Runs in public CI without private SDK/config inputs.
        for file in (ROOT / 'AutoplayXCom2/Src').rglob('*.uc'):
            with self.subTest(file=file.name):
                self.assertEqual(CHECKS.escaped_macro_prefixes(file.read_text()), [])


class ClassFieldOrderTests(unittest.TestCase):
    """Exercise the declaration order rejected by WOTC in APX_ConeReplies."""

    def test_refusal_methods_before_two_public_counters(self):
        """Report both declarations even though the native parser stopped at the first one."""
        source = ('var private string FirstGate;\n'
                  'private function bool Decline() { return false; }\n'
                  'function string DescribeRefusal() { return "gate=" $ FirstGate; }\n'
                  'var privatewrite int Missing, Outside, Standing, Approaching;\n'
                  'VAR privatewrite int RawLow, RawHigh, LossLow, LossHigh;\n')
        self.assertEqual([4, 5], CHECKS.late_class_fields(source))
        lines = source.splitlines(keepends=True)
        self.assertEqual([], CHECKS.late_class_fields(''.join(lines[:1] + lines[3:] + lines[1:3])))

    def test_native_prototypes_and_masked_scopes(self):
        """Ignore quoted keywords, braces in comments, nested fields and category syntax."""
        source = ('/* function Fake() { \n } */ const Example = "event Fake()";\n'
                  "const Kind = 'function'; struct Row { var int X; };\n"
                  'var(UI) int Count; // function Example()\n'
                  'simulated EVENT\nResume() { if (Count > 0) { Warn("} var"); } }\n'
                  'var(Flags) bool Late;')
        self.assertEqual([7], CHECKS.late_class_fields(source))
        self.assertEqual([1], CHECKS.late_class_fields('native function Read(); var int Later;'))

    def test_all_mod_field_declarations(self):
        """Enforce the rule on all shipped classes even on runners without a local SDK."""
        files = list((ROOT / 'AutoplayXCom2/Src').rglob('*.uc'))
        self.assertTrue(files)
        for file in files:
            with self.subTest(file=file.name):
                self.assertEqual([], CHECKS.late_class_fields(file.read_text(encoding='utf-8-sig')))

    def test_preflight_returns_a_line_diagnostic_then_accepts_reordered_fields(self):
        """Exercise the real CLI with a minimal SDK-shaped tree and change only field placement."""
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            script = repo / 'tools' / 'check-sdk-references.py'
            script.parent.mkdir()
            script.write_bytes(Path(CHECKS.__file__).read_bytes())
            sdk = repo / 'SDK' / 'XComGame' / 'Classes'
            sdk.mkdir(parents=True)
            for name in ('Reaper', 'Templar', 'Skirmisher'):
                (sdk / f'X2Ability_{name}AbilitySet.uc').write_text("const Test = 'FixtureShot';")
            mod = repo / 'AutoplayXCom2'
            (mod / 'Config').mkdir(parents=True)
            (mod / 'Config' / 'XComAutoplayXCom2.ini').write_text(
                '[AutoplayXCom2.APX_CombatPlanner]\n+AttackAbilities=FixtureShot\n')
            probe = mod / 'Src' / 'Probe.uc'
            probe.parent.mkdir()
            field, method = 'var privatewrite int Missing;\n', 'function Observe() {}\n'
            for declarations, expected in ((method + field, 1), (field + method, 0)):
                probe.write_text('class Probe extends Object;\n' + declarations)
                run = subprocess.run([sys.executable, str(script), '--sdk', str(repo / 'SDK')],
                                     capture_output=True, text=True)
                self.assertEqual(expected, run.returncode, run.stderr)
                if expected:
                    self.assertIn('Probe.uc:3: declare class fields', run.stderr)
                else:
                    self.assertIn('PASS: 1 mod classes', run.stdout)


class OutBooleanRestrictionTests(unittest.TestCase):
    def test_rejects_original_mission_parameter_shapes(self):
        original = (
            "static function ConsiderGoal(out TTile Tile,\n"
            "    out bool bCombatGoal, out bool bFoundGoal) {}\n"
            "static function bool FindGoal(out bool bCombatGoal) {}\n"
        )
        self.assertEqual(CHECKS.forbidden_out_booleans(original), [2, 2, 3])

    def test_accepts_boolean_fields_inside_result_struct(self):
        corrected = (
            "struct MissionGoal { var bool bFound; var bool bCombat; };\n"
            "static function bool FindGoal(out MissionGoal Goal, bool bInput) {}\n"
        )
        self.assertEqual(CHECKS.forbidden_out_booleans(corrected), [])

    def test_ignores_comments_and_literals_and_preserves_line_numbers(self):
        source = (
            "/* out bool\n out bool */\n"
            '// out bool\nvar string Label = "out bool";\n'
            "var name LabelName = 'out bool';\n"
            "function Test(OUT\n BOOL bResult);\n"
        )
        self.assertEqual(CHECKS.forbidden_out_booleans(source), [6])

    def test_current_mod_has_no_prohibited_out_booleans(self):
        for file in (ROOT / "AutoplayXCom2/Src").rglob("*.uc"):
            with self.subTest(file=file.name):
                self.assertEqual(CHECKS.forbidden_out_booleans(file.read_text()), [])


class BareStopRestrictionTests(unittest.TestCase):
    def test_rejects_calls_reported_by_compiler(self):
        original = (
            'Stop(Reason);\n'
            'if (bEnabled) Stop("User toggle", true);\n'
            'STOP("Escape", true);\n'
        )
        self.assertEqual(CHECKS.forbidden_bare_stop_calls(original), [1, 2, 3])

    def test_accepts_state_statement_qualified_sdk_call_and_renamed_method(self):
        valid = (
            'state Paused { Begin: Stop; }\n'
            'native function Stop();\n'
            'function bool Stop(string Reason) {}\n'
            'Audio.Stop();\n'
            'Audio. /* qualified SDK call */ Stop();\n'
            'function StopAutoplay(string Reason) {}\n'
            'StopAutoplay("Escape", true);\n'
            'Controller.StopAutoplay("HUD removed");\n'
        )
        self.assertEqual(CHECKS.forbidden_bare_stop_calls(valid), [])

    def test_ignores_comments_and_literals(self):
        source = (
            '// Stop(Reason);\n'
            '/* Stop("Escape"); */\n'
            'var string Text = "Stop(Reason)";\n'
            "var name Key = 'Stop()';\n"
        )
        self.assertEqual(CHECKS.forbidden_bare_stop_calls(source), [])

    def test_controller_and_ui_share_renamed_stop_contract(self):
        classes = ROOT / 'AutoplayXCom2/Src/AutoplayXCom2/Classes'
        controller = (classes / 'APX_Controller.uc').read_text()
        ui = (classes / 'APX_UITacticalControl.uc').read_text()
        self.assertIn('function StopAutoplay(', controller)
        self.assertIn('Controller.StopAutoplay(', ui)
        for file in classes.glob('*.uc'):
            with self.subTest(file=file.name):
                self.assertEqual(CHECKS.forbidden_bare_stop_calls(file.read_text()), [])


class StateAssignmentTests(unittest.TestCase):
    """Catch the v111 compiler error even on public runners without a WOTC SDK."""

    def test_assignment_in_effect_loop(self):
        """Report the assignment line, not the declaration, as in ReadTick."""
        original = (
            'local XComGameState_Effect State;\n'
            'foreach Enemy.AffectedByEffects(Ref)\n'
            '{\n'
            '    Seen.AddItem(Ref.ObjectID);\n'
            '    State = XComGameState_Effect(History.GetGameStateForObjectID(Ref.ObjectID));\n'
            '    if (State == none) return;\n'
            '}\n'
        )
        self.assertEqual(CHECKS.forbidden_state_assignments(original), [5])
        fixed = original.replace(' State', ' EffectState').replace('(State', '(EffectState')
        self.assertEqual(CHECKS.forbidden_state_assignments(fixed), [])

    def test_case_and_statement_boundaries(self):
        """Find mixed case even across comments without moving the reported line."""
        source = (
            'STATE=First;\n'
            'if (Ready) sTaTe /* split\n'
            '*/ = Next; else State = Last;\n'
            '{ State = Start; } State = End;\n'
        )
        self.assertEqual(CHECKS.forbidden_state_assignments(source), [1, 2, 3, 4, 4])

    def test_valid_state_uses_and_examples(self):
        """Preserve native state syntax, the Overwatch reader and qualified writes."""
        source = (
            'state Waiting { Begin: Stop; }\n'
            'function int Read(int State) { if (State == 2) return State; return 0; }\n'
            'Record. /* member */ State = 1; EffectState = Result;\n'
            '/* State = none; */ // State = 0;\n'
            'Message = "ok; State = 1"; Key = \'State=x\';\n'
        )
        self.assertEqual(CHECKS.forbidden_state_assignments(source), [])

    def test_mod_avoids_bare_state_assignments(self):
        """Inspect the mod sources in the public suite without private dependencies."""
        for file in (ROOT / 'AutoplayXCom2/Src').rglob('*.uc'):
            with self.subTest(file=file.name):
                self.assertEqual(CHECKS.forbidden_state_assignments(file.read_text(encoding="utf-8-sig")), [])


class WotcValueTests(unittest.TestCase):
    """Exercise WOTC expression and reference restrictions without private game inputs."""

    def test_argument_offsets_and_out_positions(self):
        """Nested calls and omitted arguments preserve the original one-based positions."""
        body = 'Call(Map(X, Y), ,\n  Rows[Pick(A, B)].Preview)'
        args = list(CHECKS.call_arguments(body, body.index('(') + 1))
        self.assertEqual(['Map(X, Y)', '', 'Rows[Pick(A, B)].Preview'], [arg for _, arg in args])
        self.assertEqual(body.index('Rows'), args[2][0])
        header = 'function bool Call(int A, optional int B, const OUT Preview P, out int Chance);'
        self.assertEqual({'call': {3, 4}}, CHECKS.out_slots(header))
        self.assertEqual([(args[2][0], 3)], list(CHECKS.indexed_slots(body, 5, {3, 4}, {'rows'})))

    def test_modulo_type_is_local_to_each_function(self):
        """Only redundant int conversions of local integer remainders are rejected."""
        decl = 'local int Step, Index;'
        self.assertEqual({'step', 'index'}, CHECKS.declared_names(decl, r'local\s+int'))
        text = ('function A() { local int Step, Index;\n'
                '    Tile.X += int(Index % 3) - 1;\n'
                '    Tile.X += INT( step /*offset*/ % 3 ) - 1;\n'
                '    Tile.X += (Index % 3) - 1;\n'
                '    Tile.Y += int(Step % 3.0) + int(float(Step) * Fraction);\n'
                '    Label = "int(Index % 3)"; /* int(Step % 3) */ }\n'
                'function B() { local float Index; X = int(Index % 3); }')
        self.assertEqual([2, 3], CHECKS.integer_modulo_casts(CHECKS.mask_non_code(text)))

    def test_lookup_and_scoped_array_fields(self):
        """Resolve local and explicit static calls without confusing other receivers or fixed arrays."""
        calls = ("Resolve(Rows[i]); Other.Resolve(Rows[j]);\n"
                 "class'Rules'.static.Resolve(Count, Rows[k].Preview);")
        signatures = {'driver': {'resolve': {1}}, 'rules': {'resolve': {2}}}
        found = CHECKS.reference_calls(calls, CHECKS.mask_non_code(calls), 'driver', signatures)
        self.assertEqual([('Resolve', {1}), ('Resolve', {2})], [(name, slots) for _, name, slots in found])
        source = ('var private array<Row> Rows;\nfunction Test() { local array<Row> Values;\n'
                  + calls + '\nResolve(Values[i]); }\n'
                  'function Next() { local Row Values[4]; Resolve(Values[i]);\n'
                  '    Resolve(Row); Resolve(MakeRow(Rows[i])); // Resolve(Rows[i])\n'
                  '    Label = "Resolve(Rows[i])"; }')
        results = CHECKS.dynamic_out_arguments(source, CHECKS.mask_non_code(source), 'driver', signatures)
        self.assertEqual([(3, 'Resolve', 1), (4, 'Resolve', 2), (5, 'Resolve', 1)], list(results))

    def test_report_all_invalid_slots_and_accept_local_copies(self):
        """Audit a caller and callee together, including both previews and both price calls."""
        rules = 'static function Chances(int A, const out Preview X, int B, const out Preview Y);'
        caller = ('var private array<Row> Offers;\n'
                  'function Price(const out Row Item, int Chance);\n'
                  'function Scan() { local Row X, Y; local int Index;\n'
                  '    Offset = int(Index % 3) - 1;\n'
                  "    class'Rules'.static.Chances(Offers[0].Raw,\n"
                  '        Offers[0].Preview, Offers[1].Raw, Offers[1].Preview);\n'
                  '    Price(Offers[0], 10); Price(Offers[1], 20); }')
        sources = {Path('Caller.uc'): caller, Path('Rules.uc'): rules}
        failures = CHECKS.value_restrictions(sources)
        self.assertEqual(5, len(failures))
        self.assertIn('Caller.uc:4: redundant int', failures[0])
        for error, expected in zip(failures[1:], ('6: Chances argument 2', '6: Chances argument 4',
                                                  '7: Price argument 1', '7: Price argument 1')):
            self.assertIn('Caller.uc:' + expected, error)
        fixed = caller.replace('int(Index % 3)', '(Index % 3)').replace('Offers[0]', 'X').replace('Offers[1]', 'Y')
        sources[Path('Caller.uc')] = fixed.replace('Offset =', 'X = Offers[0]; Y = Offers[1]; Offset =')
        self.assertEqual([], CHECKS.value_restrictions(sources))

    def test_reference_scope_and_array_parameters(self):
        """Track grouped fields, arguments and locals without treating fixed arrays as dynamic."""
        body = ('var private XComWorldData MapData;\n'
                'function bool Use(const out array <Vector> Dest, optional int Slot = 0) {\n'
                '    local AvailableAction Candidate, Fresh; local TTile Fixed[4]; }')
        self.assertEqual({'mapdata': 'xcomworlddata', 'dest': 'array<vector>', 'slot': 'int',
                          'candidate': 'availableaction', 'fresh': 'availableaction'},
                         CHECKS.reference_bindings(body))

    def test_typed_receivers_and_nested_target_rows(self):
        """Resolve the actual receiver and slot even when another class has a same-named method."""
        caller = ('function Choose(const out AvailableAction Order, Other Alternate) {\n'
                  '    local Rules Shots; local AvailableAction Old, Fresh; local AvailableTarget Target;\n'
                  '    Shots.Price(ChooseID(1, 2), Order /* owner */ . AvailableTargets[Slot]);\n'
                  '    Alternate.Price(3, Order.AvailableTargets[Slot]);\n'
                  '    Target = Fresh.AvailableTargets[Slot]; Shots.Price(4, Target);\n'
                  '    Check(Fresh.AvailableTargets[Slot]); }\n'
                  'function Check(const out AvailableTarget Target);\n'
                  'function Next(Other Fresh) { Check(Fresh.AvailableTargets[Slot]); }')
        sources = {Path('Caller.uc'): caller,
                   Path('Rules.uc'): 'function Price(int N, const out AvailableTarget Target);',
                   Path('Other.uc'): 'function Price(int N, AvailableTarget Target);'}
        errors = CHECKS.value_restrictions(sources)
        self.assertEqual(2, len(errors))
        self.assertIn('Caller.uc:3: Price argument 2', errors[0])
        self.assertIn('Caller.uc:6: Check argument 1', errors[1])

    def test_world_query_inputs_and_safe_copies(self):
        """Check macro and object calls, ordinary reads, fixed arrays and validated copies together."""
        caller = ('var XComWorldData MapData;\nvar array<TTile> Path;\n'
                  'function Test(const out array<Vector> Locations) { local TTile Tile; local Vector Center;\n'
                  '    MapData.GetTileCoordinatesFromPosition(Locations[0]);\n'
                  '    `XWORLD.AreOtherUnitsOnTile(Path[Next(X,Y)], Unit);\n'
                  '    `xworld.IsTileBlockedByUnitFlag(Path[Step], Unit);\n'
                  '    Tile = Path[Step]; Center = Locations[0];\n'
                  '    `XWORLD.AreOtherUnitsOnTile(Tile, Unit); MapData.GetTileCoordinatesFromPosition(Center);\n'
                  '    Unknown.IsTileBlockedByUnitFlag(Path[Step], Unit); }\n'
                  'function Next() { local Vector Locations[2]; MapData.GetTileCoordinatesFromPosition(Locations[0]); }')
        errors = CHECKS.value_restrictions({Path('Route.uc'): caller})
        self.assertEqual(3, len(errors))
        for line, method in enumerate(('GetTileCoordinatesFromPosition', 'AreOtherUnitsOnTile',
                                       'IsTileBlockedByUnitFlag'), 4):
            self.assertIn(f'Route.uc:{line}: {method} argument 1', errors[line - 4])

    def test_tracer_damage_requires_an_addressable_copy(self):
        """Catch the v207 const out failure without rejecting value reads or unrelated receivers."""
        caller = ('private static function bool EmptyPart(const out WeaponDamageValue Part);\n'
                  'function bool Scan() { local X2AmmoTemplate Ammo; local WeaponDamageValue Damage;\n'
                  '    Damage = Ammo.DamageModifiers[0].DamageValue;\n'
                  '    return EmptyPart(Ammo.DamageModifiers[0].DamageValue); }\n'
                  'function bool Other(FixedTemplate Ammo) { return EmptyPart(Ammo.DamageModifiers[0].DamageValue); }')
        path = Path('APX_ShotOffers.uc')
        error, = CHECKS.value_restrictions({path: caller})
        self.assertIn('APX_ShotOffers.uc:4: EmptyPart argument 1', error)
        safe = caller.replace('EmptyPart(Ammo.DamageModifiers[0].DamageValue)', 'EmptyPart(Damage)', 1)
        self.assertEqual([], CHECKS.value_restrictions({path: safe}))

    def test_current_mod_passes_value_checks(self):
        """Apply the same checks to every mod class in public CI and the private SDK audit."""
        files = {path: path.read_text(encoding='utf-8-sig') for path in (ROOT / 'AutoplayXCom2/Src').rglob('*.uc')}
        self.assertTrue(files)
        self.assertEqual([], CHECKS.value_restrictions(files))


class CoverQueryOutArgumentTests(unittest.TestCase):
    def test_rejects_nested_vector_return_reported_by_compiler(self):
        source = (
            'Cover = `XWORLD.GetCoverTypeForTarget(\n'
            '    `XWORLD.GetPositionFromTileCoordinates(Ally.TileLocation), EnemyLocation, Angle);'
        )
        self.assertEqual(CHECKS.invalid_cover_query_arguments(source), [(1, 1)])

    def test_rejects_second_vector_expression_too(self):
        self.assertEqual(CHECKS.invalid_cover_query_arguments(
            'World.GetCoverTypeForTarget(Source + Offset, TargetLocation(), Angle);'),
            [(1, 1), (1, 2)])

    def test_accepts_locals_members_and_array_elements(self):
        self.assertEqual(CHECKS.invalid_cover_query_arguments(
            'World.GetCoverTypeForTarget(SourceLocation, EnemyLocation, Angle);\n'
            'World.GetCoverTypeForTarget(Info.Location, Locations[Index + 1], Angle);'), [])

    def test_ignores_comments_strings_and_native_declaration(self):
        self.assertEqual(CHECKS.invalid_cover_query_arguments(
            '// World.GetCoverTypeForTarget(Position(), EnemyLocation, Angle);\n'
            'var string Text = "GetCoverTypeForTarget(Position(), Target, Angle)";\n'
            'static native final function ECoverType GetCoverTypeForTarget('
            'const out Vector ShooterLocation, const out Vector TargetLocation, out float Angle);'), [])

    def test_current_mod_has_no_invalid_cover_query_inputs(self):
        for file in (ROOT / 'AutoplayXCom2/Src').rglob('*.uc'):
            with self.subTest(file=file.name):
                self.assertEqual(CHECKS.invalid_cover_query_arguments(file.read_text()), [])


class VisibilityQueryTests(unittest.TestCase):
    """Reproduce the v182 visibility error and distinguish normal read positions."""

    def test_squad_endpoint_expression(self):
        """A matching return type does not make a conversion call a variable."""
        source = ("class'X2TacticalVisibilityHelpers'.static.CanSquadSeeLocation(\n"
                  "    Soldier.GetAssociatedPlayerID(), `XWORLD.GetTileCoordinatesFromPosition(Endpoint));")
        self.assertEqual([(1, 2)], CHECKS.invalid_squad_visibility_arguments(source))
        fixed = source.replace('`XWORLD.GetTileCoordinatesFromPosition(Endpoint)', 'EndpointTile')
        self.assertEqual([], CHECKS.invalid_squad_visibility_arguments(fixed))

    def test_query_slots_and_scopes(self):
        """Ignore nested commas, other argument positions, comments, literals and declarations."""
        source = ('static function bool CanSquadSeeLocation(int ID, const out TTile Tile);\n'
                  'if (CanSquadSeeLocation(ID(A,B), Impact.Tile, Conditions())) return;\n'
                  'CanSquadSeeLocation(ID, Path[Step]); // CanSquadSeeLocation(ID, MakeTile())\n'
                  'Message = "CanSquadSeeLocation(ID, MakeTile())";\n'
                  'if (cansquadseelocation(ID, MakeTile(A,B))) return;')
        self.assertEqual([(5, 2)], CHECKS.invalid_squad_visibility_arguments(source))
        self.assertEqual([(1, 3)], CHECKS.invalid_query_inputs('Read(F(X,Y), Tile, G());', 'Read', {2, 3}))

    def test_all_mod_visibility_queries(self):
        """Run the scan on every class even without SDK sources on public runners."""
        files = list((ROOT / 'AutoplayXCom2/Src').rglob('*.uc'))
        self.assertTrue(files)
        for file in files:
            with self.subTest(file=file.name):
                self.assertEqual([], CHECKS.invalid_squad_visibility_arguments(file.read_text()))


class LogMacroConditionTests(unittest.TestCase):
    def test_rejects_multiline_empty_conditions_reported_by_compiler(self):
        source = (
            '`log("APXREC|seq=" $ Sequence\n'
            '    $ "|max_records=" $ MaxRecords,\n'
            '    , \'AutoplayXCom2\');\n'
            '`LOG(BuildMessage(A, B),\r\n    , \'AutoplayXCom2\');\n'
        )
        self.assertEqual(CHECKS.multiline_empty_log_conditions(source), [1, 4])

    def test_accepts_explicit_conditions_in_wrapped_macro_calls(self):
        source = (
            '`log("APXREC|value=(,)" $ Value,\n true, \'AutoplayXCom2\');\n'
            '`log(BuildMessage(A, B),\n bEnabled && Check(A, B), \'AutoplayXCom2\');\n'
        )
        self.assertEqual(CHECKS.multiline_empty_log_conditions(source), [])

    def test_accepts_stock_single_line_omitted_conditions(self):
        source = '`log("message",,\'Tag\');\n`log("message", , \'Tag\');\n`log("message");'
        self.assertEqual(CHECKS.multiline_empty_log_conditions(source), [])

    def test_ignores_comments_and_literal_log_examples(self):
        source = ('/* `log(Value,\n , Tag); */\n'
                  'var string Example = "`log(Value, , Tag)";\n'
                  '// `log(Value,\n// , Tag);\n')
        self.assertEqual(CHECKS.multiline_empty_log_conditions(source), [])

    def test_current_mod_has_no_multiline_empty_log_conditions(self):
        for file in (ROOT / 'AutoplayXCom2/Src').rglob('*.uc'):
            with self.subTest(file=file.name):
                self.assertEqual(CHECKS.multiline_empty_log_conditions(file.read_text()), [])


if __name__ == "__main__":
    unittest.main()
