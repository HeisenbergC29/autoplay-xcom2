"""Adapters for fragment tests that follow an order across several controller methods.

The raw function_body reader never changes a function. These fixtures first
follow calls from the real coordinator, then expose the shared Plan fields
as the variable names used by existing UC fragment translators. The raw
coordinator, transfer and rejection paths are tested separately.
"""
from functools import lru_cache
import re
from textwrap import dedent, indent

from test_ui_gating import function_body


def dispatch_stage(source, name, checked):
    """Translate a single stage to its caller's scope, retaining early exits."""
    code = function_body(source, name)
    code = re.sub(r'^\s*local [^;]+;', '', code, flags=re.M)
    code = code.replace('Plan.', '').rstrip()
    if checked:
        if not code.endswith('return true;'):
            raise AssertionError(f'Unexpected success exit in {name}')
        code = code[:-len('return true;')].replace('return false;', 'return;')
    return dedent(code).strip()


def dispatch_path(source):
    """Expand actual gate and step calls in order, preserving the move/ability branch."""
    code = function_body(source, 'DispatchDecision')
    calls = re.compile(r'^([ ]*)(if \(!)?(\w+)\((?:PC, )?Plan\)(?(2)\)\s+return);', re.M)
    pieces = []
    start = 0
    for call in calls.finditer(code):
        pieces.append(code[start:call.start()])
        pieces.append(indent(dispatch_stage(source, call[3], bool(call[2])), call[1]))
        start = call.end()
    pieces.append(code[start:])
    return ''.join(pieces).replace('Plan.bMove', 'bMove')


@lru_cache(maxsize=4)
def decision_flow(source):
    """Join the source scan to its actual dispatch call for cross-stage fragment tests."""
    body = function_body(source, 'MakeDecision')
    call = 'DispatchDecision(PC, Plan);'
    if body.count(call) != 1:
        raise AssertionError('Expected one dispatch of the selected plan')
    # These direct aliases are already bound by the caller in fragment tests.
    # Never erase a transformed assignment or one copied from a different field.
    body = re.sub(r'^    Plan\.(\w+) = \1;\n', '', body, flags=re.M)
    return body.replace(call, dispatch_path(source))
