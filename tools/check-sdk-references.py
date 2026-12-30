#!/usr/bin/env python3
"""Check class references, ability names and known compiler restrictions.

This is a source-reference audit, NOT an UnrealScript compiler or game test.
SDK sources stay on the local machine and are never copied to the repository.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys


def without_comments(source: str) -> str:
    """Strip UC comments while retaining class literals and configuration strings."""
    token = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\x27[^\x27\n]*\x27', re.S)
    return token.sub(lambda match: "" if match[0].startswith(("//", "/*")) else match[0], source)


def mask_non_code(source: str) -> str:
    """Blank comments and literals while preserving line numbers and offsets."""
    tokens = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\x27[^\x27\n]*\x27', re.S)
    return tokens.sub(lambda match: re.sub(r'[^\n]', ' ', match[0]), source)


def escaped_macro_prefixes(source: str) -> list[int]:
    """Find backslashes accidentally copied before UC macro backticks.

    Markdown escaping is not UnrealScript syntax. Ignore examples in comments
    and literals while retaining source positions for useful line diagnostics.
    """
    masked = mask_non_code(source)
    return [masked.count("\n", 0, match.start()) + 1
            for match in re.finditer(r'\\`', masked)]


def late_class_fields(source: str) -> list[int]:
    """Return one-based lines of class fields declared after a function or event.

    The WOTC parser closes the field section at the first method declaration,
    including native prototypes. Ignore nested scopes such as struct members.
    """
    masked = mask_non_code(source)
    failures = []
    depth = 0
    methods_started = False
    for token in re.finditer(r'[{}]|\bvar\b|\b(?:function|event)\b(?=\s+\w)', masked, re.I):
        if token[0] == '{':
            depth += 1
        elif token[0] == '}':
            depth -= 1
        elif depth == 0:
            if token[0].casefold() != 'var':
                methods_started = True
            elif methods_started:
                failures.append(masked.count('\n', 0, token.start()) + 1)
    return failures


def forbidden_out_booleans(source: str) -> list[int]:
    """Return lines containing the compiler-prohibited direct out bool type.

    Mask comments and literals without changing positions. Boolean fields in an
    out struct are legal, as are ordinary boolean inputs and function results.
    """
    masked = mask_non_code(source)
    return [masked.count("\n", 0, match.start()) + 1
            for match in re.finditer(r'\bout\s+(?:const\s+)?bool\b', masked, re.I)]


def forbidden_bare_stop_calls(source: str) -> list[int]:
    """Bare Stop(...) is parsed as the state Stop statement, not a call.

    A proper Stop; state statement and qualified SDK calls such as Audio.Stop()
    remain valid. Our controller uses StopAutoplay to avoid the ambiguity.
    """
    masked = mask_non_code(source)
    failures = []
    for match in re.finditer(r'\bstop\s*\(', masked, re.I):
        prefix = masked[:match.start()].rstrip()
        if prefix.endswith('.'):
            continue
        # SDK-native Stop declarations and explicit object.Stop() calls are
        # legal. It is the statement-position call that the compiler rejects.
        if re.search(r'\b(?:function|event|delegate)\s+(?:array\s*<\s*\w+\s*>\s+|\w+\s+)?$',
                     masked[:match.start()], re.I):
            continue
        failures.append(masked.count("\n", 0, match.start()) + 1)
    return failures


def forbidden_state_assignments(source: str) -> list[int]:
    """Report bare State assignments at statement boundaries in WOTC code.

    In #408 the compiler interpreted State at the start of an assignment
    as the state keyword. Reads, qualified fields and state blocks are distinct.
    """
    masked = mask_non_code(source)
    failures = []
    for match in re.finditer(r'\bstate\s*=(?!=)', masked, re.I):
        prefix = masked[:match.start()].rstrip()
        if not prefix or prefix[-1] in '{;:})' or re.search(r'\belse$', prefix, re.I):
            failures.append(masked.count('\n', 0, match.start()) + 1)
    return failures


def call_arguments(masked: str, start: int):
    """Yield offsets and text of top-level arguments after an opening parenthesis.

    Comments and strings have been blanked. Preserve empty argument slots so
    optional values and commas inside nested calls never renumber out slots.
    """
    depth = 0
    for index in range(start, len(masked)):
        char = masked[index]
        if not depth and char in ',)':
            argument = masked[start:index].lstrip()
            yield index - len(argument), argument.rstrip()
            if char == ')':
                return
            start = index + 1
        elif char in '([{':
            depth += 1
        elif char in ')]}':
            depth -= 1


def out_slots(masked: str) -> dict[str, set[int]]:
    """Index one-based out and const out positions of simple UC function declarations."""
    slots = {}
    for match in re.finditer(r'\bfunction\s+(?:\w+\s+)?(\w+)\s*\(', masked, re.I):
        args = call_arguments(masked, match.end())
        positions = {n for n, (_, arg) in enumerate(args, 1) if re.search(r'\bout\b', arg, re.I)}
        if positions:
            slots[match[1].casefold()] = positions
    return slots


def declared_names(masked: str, declaration: str) -> set[str]:
    """Collect comma-separated identifiers following a simple UC declaration pattern."""
    groups = re.findall(r'\b' + declaration + r'\s+([\w,\s]+);', masked, re.I)
    return {name.strip().casefold() for names in groups for name in names.split(',')}


def integer_modulo_casts(masked: str) -> list[int]:
    """Flag int(localInt % integerLiteral) in its own function, preserving float conversions."""
    lines = []
    start = 0
    for body in re.split(r'(?i)(?=\bfunction\b)', masked):
        integers = declared_names(body, r'local\s+int')
        for cast in re.finditer(r'\bint\s*\(\s*(\w+)\s*%\s*\d+\s*\)', body, re.I):
            if cast[1].casefold() in integers:
                lines.append(start + body.count('\n', 0, cast.start()) + 1)
        start += body.count('\n')
    return lines


def reference_bindings(masked: str) -> dict[str, str]:
    """Map simple UC fields, locals and parameters to types in one masked scope.

    Fixed arrays are excluded. Object receivers and AvailableAction rows are
    tracked by declared type so an unrelated method or field name cannot match.
    """
    types = {}
    kind = r'(array\s*<\s*\w+\s*>|\w+)'
    declaration = r'\b(?:var\s+(?:\w+\s+)*?|local\s+)' + kind + r'\s+(\w+(?:\s*,\s*\w+)*)\s*;'
    for match in re.finditer(declaration, masked, re.I):
        for name in match[2].split(','):
            types[name.strip().casefold()] = re.sub(r'\s+', '', match[1]).casefold()
    header = re.search(r'\bfunction\s+(?:[\w.<>]+\s+)?\w+\s*\(', masked, re.I)
    if header:
        for _, param in call_arguments(masked, header.end()):
            match = re.fullmatch(r'(?:(?:optional|const|out|coerce)\s+)*' + kind + r'\s+(\w+)(?:\s*=.*)?',
                                 param, re.I | re.S)
            if match:
                types[match[2].casefold()] = re.sub(r'\s+', '', match[1]).casefold()
    return types


def reference_calls(source: str, masked: str, owner: str, signatures: dict, bindings=None):
    """Resolve direct, explicitly static and known typed instance calls to out slots."""
    calls = re.compile(r"(?:\b(class\s+)\.\s*static\s*\.\s*|(`?\b\w+\s*)?\.\s*)?\b(\w+)\s*\(", re.I)
    for call in calls.finditer(masked):
        target = owner
        if call[1]:
            literal = re.search(r"'(\w+)'", source[call.start(1):call.end(1)])
            if not literal:
                continue
            target = literal[1].casefold()
        elif call[2]:
            receiver = call[2].strip().casefold()
            target = 'xcomworlddata' if receiver == '`xworld' else (bindings or {}).get(receiver)
        elif call[0].startswith('.'):
            continue
        slots = signatures.get(target, {}).get(call[3].casefold())
        if slots:
            yield call.end(), call[3], slots


# Only match fields whose declared SDK type establishes dynamic storage.
SDK_DYNAMIC_ARRAYS = {
    'availableaction': ('availabletargets',),
    'x2ammotemplate': ('damagemodifiers', 'targeteffects', 'allowedweapontech'),
}


def dynamic_out_arguments(source: str, masked: str, owner: str, signatures: dict):
    """Check declared arrays and known SDK array fields within each receiver's scope."""
    fields, *methods = re.split(r'(?i)(?=\bfunction\b)', masked)
    field_types = reference_bindings(fields)
    start = len(fields)
    for body in methods:
        bindings = {**field_types, **reference_bindings(body)}
        arrays = {name for name, kind in bindings.items() if kind.startswith('array<')}
        arrays.update(f'{name}.{field}' for name, kind in bindings.items()
                      for field in SDK_DYNAMIC_ARRAYS.get(kind, ()))
        if arrays:
            original = source[start:start + len(body)]
            for position, name, slots in reference_calls(original, body, owner, signatures, bindings):
                for offset, number in indexed_slots(body, position, slots, arrays):
                    yield masked.count('\n', 0, start + offset) + 1, name, number
        start += len(body)


def indexed_slots(masked: str, start: int, slots: set[int], arrays: set[str]):
    """Locate only direct references into known dynamic arrays at the indicated positions."""
    for number, (offset, argument) in enumerate(call_arguments(masked, start), 1):
        if number not in slots:
            continue
        element = re.fullmatch(r'(\w+(?:\s*\.\s*\w+)*)\s*\[.+\](?:\s*\.\s*\w+)*', argument, re.S)
        if element and re.sub(r'\s+', '', element[1]).casefold() in arrays:
            yield offset, number


def value_restrictions(sources: dict[Path, str]) -> list[str]:
    """Audit v141 restrictions and conservatively require locals for three WOTC world inputs."""
    masked = {file: mask_non_code(text) for file, text in sources.items()}
    signatures = {file.stem.casefold(): out_slots(code) for file, code in masked.items()}
    # XComWorldData declares the first argument of these methods const out.
    signatures['xcomworlddata'] = {'gettilecoordinatesfromposition': {1}, 'areotherunitsontile': {1},
                                   'istileblockedbyunitflag': {1}}
    failures = []
    for file, code in masked.items():
        for line in integer_modulo_casts(code):
            failures.append(f'{file.name}:{line}: redundant int cast of integer modulo.')
        for line, method, slot in dynamic_out_arguments(sources[file], code, file.stem.casefold(), signatures):
            failures.append(f'{file.name}:{line}: {method} argument {slot} binds a dynamic array element '
                            'to an out parameter. Copy the row to a local first.')
    return failures


def invalid_query_inputs(source: str, method: str, positions: set[int]) -> list[tuple[int, int]]:
    """Find expressions passed to known const out positions requiring addressable variables."""
    masked = mask_non_code(source)
    failures = []
    variable = re.compile(r'\w+(?:\s*\.\s*\w+|\s*\[[^\[\]]+\])*\s*$', re.S)
    for call in re.finditer(r'\b' + re.escape(method) + r'\s*\(', masked, re.I):
        if re.search(r'\bfunction\s+(?:\w+\s+)?$', masked[:call.start()], re.I):
            continue
        for number, (_, argument) in enumerate(call_arguments(masked, call.end()), 1):
            if number in positions and not variable.fullmatch(argument):
                failures.append((masked.count('\n', 0, call.start()) + 1, number))
    return failures


def invalid_cover_query_arguments(source: str) -> list[tuple[int, int]]:
    """The native cover query requires two vector variables before its angle output."""
    return invalid_query_inputs(source, 'GetCoverTypeForTarget', {1, 2})


def invalid_squad_visibility_arguments(source: str) -> list[tuple[int, int]]:
    """The second argument of CanSquadSeeLocation binds a const out TTile in WOTC."""
    return invalid_query_inputs(source, 'CanSquadSeeLocation', {2})


def multiline_empty_log_conditions(source: str) -> list[int]:
    """Catch the blank macro condition that WOTC expands into an empty if.

    Omitted conditions on a single line are used throughout stock SDK sources.
    A newline between the two commas instead reaches the hardcoded macro as a
    nonempty argument. Use an explicit true condition when wrapping log calls.
    """
    masked = mask_non_code(source)
    failures = []
    for call in re.finditer(r'`log\s*\(', masked, re.I):
        depth = 0
        commas = []
        for index in range(call.end(), len(masked)):
            char = masked[index]
            if char in '([{':
                depth += 1
            elif char in ')]}':
                if depth == 0:
                    break
                depth -= 1
            elif char == ',' and depth == 0:
                commas.append(index)
                if len(commas) == 2:
                    condition = source[commas[0] + 1:commas[1]]
                    if not condition.strip() and '\n' in condition:
                        failures.append(source.count('\n', 0, call.start()) + 1)
                    break
    return failures


def find_sdk_root(path: Path) -> Path:
    for candidate in (path, path / "Development" / "SrcOrig", path / "Development" / "Src"):
        if (candidate / "XComGame" / "Classes").is_dir():
            return candidate
    raise ValueError("Expected SrcOrig/Src, or an SDK directory containing Development/SrcOrig.")


def declared_config_properties(source: str) -> set[str]:
    properties = set()
    for declaration in re.findall(r'\bvar\b([^;]+);', without_comments(source), re.I):
        if re.search(r'\bconfig\b', declaration, re.I):
            name = re.search(r'(\w+)\s*$', declaration)
            if name:
                properties.add(name[1].casefold())
    return properties


def forbidden_config_defaults(source: str, inherited_properties=()) -> list[tuple[int, str]]:
    """WOTC rejects config assignments in defaultproperties, including arrays."""
    properties = declared_config_properties(source) | {name.casefold() for name in inherited_properties}
    text = without_comments(source)
    block = re.search(r'^\s*defaultproperties\s*\{(.*)\}\s*$', text, re.M | re.S | re.I)
    if not block:
        return []
    return [(text.count('\n', 0, block.start(1) + match.start()) + 1, match[1])
            for match in re.finditer(r'^\s*(\w+)(?:\(\d+\))?\s*=', block[1], re.M)
            if match[1].casefold() in properties]


def read_config_entries(path: Path) -> list[tuple[str, str, str]]:
    """Read repeated Unreal INI array entries without collapsing their values."""
    entries = []
    section = ''
    for raw in path.read_text(encoding='utf-8-sig').splitlines():
        line = raw.strip()
        if not line or line.startswith((';', '#')):
            continue
        if line.startswith('[') and line.endswith(']'):
            section = line[1:-1]
        elif '=' in line:
            name, value = line.split('=', 1)
            entries.append((section, name.strip().lstrip('+.!-'), value.strip().strip('"')))
    return entries


def audit(sdk_root: Path, repo_root: Path) -> list[str]:
    """Return diagnostics for the mod sources, SDK references and configured abilities."""
    sdk_files = list(sdk_root.rglob("*.uc"))
    mod_files = sorted((repo_root / "AutoplayXCom2" / "Src").rglob("*.uc"))
    if not mod_files:
        raise ValueError("No mod source files found in repository.")
    classes = {file.stem.casefold() for file in sdk_files + mod_files}
    class_paths = {file.stem.casefold(): file for file in sdk_files + mod_files}
    raw = {file: file.read_text(encoding="utf-8-sig") for file in mod_files}
    source = {file: without_comments(text) for file, text in raw.items()}
    failures = value_restrictions(raw)
    for file, raw_source in raw.items():
        for line in late_class_fields(raw_source):
            failures.append(f"{file.name}:{line}: declare class fields before the first function or event.")
        for line in escaped_macro_prefixes(raw_source):
            failures.append(f"{file.name}:{line}: backslash before an UnrealScript macro is invalid code; use a bare backtick.")
        for line in forbidden_out_booleans(raw_source):
            failures.append(f"{file.name}:{line}: UnrealScript forbids direct out bool parameters; use a result struct.")
        for line in forbidden_bare_stop_calls(raw_source):
            failures.append(f"{file.name}:{line}: bare Stop(...) conflicts with the state statement; use StopAutoplay.")
        for line in forbidden_state_assignments(raw_source):
            failures.append(f"{file.name}:{line}: bare State assignment conflicts with the state keyword. Rename the variable.")
        for line, argument in invalid_cover_query_arguments(raw_source):
            failures.append(f"{file.name}:{line}: GetCoverTypeForTarget argument {argument} must be a vector variable for const out; assign expressions to locals first.")
        for line, argument in invalid_squad_visibility_arguments(raw_source):
            failures.append(f"{file.name}:{line}: CanSquadSeeLocation argument {argument} must be a TTile variable for const out.")
        for line in multiline_empty_log_conditions(raw_source):
            failures.append(f"{file.name}:{line}: empty log macro condition spans a newline; use an explicit true condition to avoid an empty if.")
        inherited = set()
        parent = re.search(r'\bextends\s+(\w+)', without_comments(raw_source), re.I)
        visited = set()
        while parent and parent[1].casefold() in class_paths and parent[1].casefold() not in visited:
            parent_name = parent[1].casefold()
            visited.add(parent_name)
            parent_source = class_paths[parent_name].read_text(encoding='utf-8-sig', errors='replace')
            inherited.update(declared_config_properties(parent_source))
            parent = re.search(r'\bextends\s+(\w+)', without_comments(parent_source), re.I)
        for line, name in forbidden_config_defaults(raw_source, inherited):
            failures.append(f"{file.name}:{line}: config property {name} must be initialized in INI, not defaultproperties.")
    for file, contents in source.items():
        for name in sorted(set(re.findall(r"\bclass\s*'([A-Za-z_]\w*)'", contents, re.I))):
            if name.casefold() not in classes:
                failures.append(f"{file.name}: SDK/local class not found: {name}")

    # Ability factories use literal template names. This checks literal presence
    # in the SDK's ability source, not whether a soldier has it in a given save.
    literals = set()
    for file in sdk_files:
        if file.stem.startswith("X2Ability"):
            text = without_comments(file.read_text(encoding="utf-8-sig", errors="replace"))
            literals.update(name.casefold() for name in re.findall(r'''["']([A-Za-z_]\w*)["']''', text))
    ability_count = 0
    for file, contents in source.items():
        for name in re.findall(r'\b(?:Attack|Heal|Stabilize|Reload|Overwatch|Hunker|Support)Abilities\(\d+\)\s*=\s*"([A-Za-z_]\w*)"', contents):
            ability_count += 1
            if name.casefold() not in literals:
                failures.append(f"{file.name}: configured ability name absent from SDK factories: {name}")
    config_path = repo_root / 'AutoplayXCom2/Config/XComAutoplayXCom2.ini'
    for section, key, name in read_config_entries(config_path):
        if section.casefold() == 'autoplayxcom2.apx_combatplanner' and re.fullmatch(
                r'(?:Attack|Heal|Stabilize|Reload|Overwatch|Hunker|Support)Abilities', key, re.I):
            ability_count += 1
            if name.casefold() not in literals:
                failures.append(f"{config_path.name}: configured ability name absent from SDK factories: {name}")
    if ability_count == 0:
        failures.append('No configured combat abilities found in source or INI.')
    for name in ("X2Ability_ReaperAbilitySet", "X2Ability_TemplarAbilitySet", "X2Ability_SkirmisherAbilitySet"):
        if name.casefold() not in classes:
            failures.append(f"WOTC source marker missing: {name}")
    if not failures:
        print(f"PASS: {len(mod_files)} mod classes, SDK class references, {ability_count} configured ability names, WOTC markers, field order and known macro/parameter/Stop/State/config/modulo/array restrictions.")
        print("Not checked by this tool: member signatures, compilation, native behavior or in-game mission completion.")
    return failures


def main() -> int:
    """Run the local audit and return a nonzero command status on diagnostics."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True, help="SDK root or extracted SrcOrig directory")
    args = parser.parse_args()
    try:
        failures = audit(find_sdk_root(args.sdk.resolve()), Path(__file__).resolve().parents[1])
    except (ValueError, OSError) as error:
        parser.error(str(error))
    for failure in failures:
        print(f"FAIL: {failure}", file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
