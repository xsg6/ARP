"""Prospective prompt-only correction; the original parser/results stay immutable.

The caller supplies the frozen pilot_common module. This module does not load a
model, launch validation, repair old outputs, or read reference fixes/labels.
"""
import hashlib
import json
import re

ARMS = ('legacy_resample', 'schema_resample', 'marked_schema_resample', 'marked_schema_feedback')
_FENCE = re.compile(r'\s*```(?:java|json)?[^\S\n]*\n(.*?)\n?```\s*', re.S)


def expected_keys(item):
    keys = [r['id'] for r in item['regions']]
    if not keys or len(keys) != len(set(keys)) or any(not isinstance(k, str) or not k.isdigit() for k in keys):
        raise ValueError('Expected unique numeric string region IDs')
    return keys


def json_contract(item):
    """Leave the established single nonempty-region Java format unchanged."""
    keys = expected_keys(item)
    if len(keys) == 1 and item['regions'][0]['original']:
        return ''
    template = {key: f'<replace with Java source for key {key}>' for key in keys}
    return (
        '\n\nExact JSON output contract:\n'
        'The complete allowed JSON key list is ' + json.dumps(keys) + '.\n'
        'Use these digit-only strings exactly once each. Do not use source line numbers, '
        'Region labels, or boundary-marker names as keys. Do not add other keys.\n'
        'Return one JSON object only. Every value must be a Java source string. '
        'Replace each placeholder below with the proposed replacement. For a deletion use "". '
        'Encode newlines as \\n inside JSON strings.\n'
        'Output template (placeholders are not Java code):\n' + json.dumps(template) + '\n'
    )


def parse_diagnostic(raw, item, status):
    """Describe only the observed output and expected interface, without repair."""
    detail = {'status': status}
    if status in ('invalid_json', 'invalid_region_map'):
        detail['expected_keys'] = expected_keys(item)
        match = _FENCE.fullmatch(raw)
        try:
            value = json.loads(match[1] if match else raw)
        except json.JSONDecodeError as exc:
            detail.update(json_error=exc.msg, line=exc.lineno, column=exc.colno)
        else:
            detail['actual_type'] = type(value).__name__
            if isinstance(value, dict):
                detail.update(
                    missing_keys=sorted(set(detail['expected_keys']) - set(value)),
                    extra_keys=sorted(set(value) - set(detail['expected_keys'])),
                    non_string_value_keys=sorted(k for k, v in value.items() if not isinstance(v, str)),
                )
    elif status == 'expected_complete_java_fence':
        detail['required_format'] = 'Exactly one complete fenced Java code block with only the replacement; an empty block means deletion.'
    elif status == 'invalid_nul':
        detail['error'] = 'A replacement contains a NUL character, which is not accepted.'
    elif status == 'no_change':
        detail['error'] = 'Every proposed region equals its original after common indentation normalization; no changed candidate was produced.'
    return json.dumps(detail, ensure_ascii=False)


def base_prompt(item, arm, frozen_common):
    if arm not in ARMS:
        raise ValueError(arm)
    if arm == 'legacy_resample':
        return frozen_common.full_suite.repair_prompt(item)
    original = (frozen_common.full_suite.repair_prompt(item) if arm == 'schema_resample'
                else frozen_common.marked_prompt(item))
    return original + json_contract(item)


def build_prompt(item, arm, previous, frozen_common):
    base = base_prompt(item, arm, frozen_common)
    if arm != 'marked_schema_feedback' or previous is None or previous.get('validation_status') == 'passed':
        return base, {'feedback_used': False}
    status = previous.get('validation_status') or previous['parse_status']
    allowed = {'compile_failed', 'tests_failed', 'invalid_json', 'invalid_region_map',
               'expected_complete_java_fence', 'invalid_nul', 'no_change'}
    if status not in allowed:
        return base, {'feedback_used': False, 'reason': 'No completed actionable feedback'}
    raw = previous['raw']
    if previous.get('validation_status') is None:
        diagnostic = parse_diagnostic(raw, item, previous['parse_status'])
        source = 'previous_parser_result'
    else:
        diagnostic = previous.get('diagnostic', '')
        source = 'previous_actual_validation'
    section = (
        '\n\nPrevious proposal, which did not yield an accepted test-passing repair:\n' + raw[:6000]
        + '\nObserved result: ' + status + '\nObserved diagnostic:\n' + diagnostic[:4000]
        + '\nRevise this proposal using the observed error. Keep the same editable regions and output format; '
        'do not modify read-only context. Avoid repeating the identical unsuccessful proposal.\n'
    )
    return base + section, dict(
        feedback_used=True, previous_draw=previous['draw'], previous_status=status,
        previous_candidate_id=previous.get('candidate_id'), diagnostic_source=source,
        raw_feedback_chars=min(len(raw), 6000), diagnostic_chars=min(len(diagnostic), 4000),
        diagnostic_sha256=hashlib.sha256(diagnostic.encode()).hexdigest(),
    )
