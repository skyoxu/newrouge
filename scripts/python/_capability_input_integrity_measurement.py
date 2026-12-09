"""Measure the bounded Capability model request payload."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def request_measurement(m, payload: str, *, max_bytes: int, max_input_tokens: int, reserved_tokens: int) -> dict:
    """Measure without admitting context; retain truthful reports on refusal."""
    if max_bytes <= 0 or max_input_tokens <= 0 or reserved_tokens < 0:
        raise ValueError('capability_input_integrity_invalid_budget')
    data = payload.encode('utf-8')
    if len(payload) > max_bytes:
        raise ValueError(f'runner_input_too_large:complete_request_chars={len(payload)};'
                         f'complete_request_bytes={len(data)};limit={max_bytes}')
    if len(data) > max_bytes:
        raise ValueError(f'runner_input_too_large:complete_request_chars={len(payload)};'
                         f'complete_request_bytes={len(data)};limit={max_bytes}')
    try:
        import tiktoken
        counts = {name: len(tiktoken.get_encoding(name).encode(payload, disallowed_special=()))
                  for name in ('o200k_base', 'cl100k_base')}
        # Context policy is conservative, not a claim about an unknown model's tokenizer.
        tokens = (max(counts.values()) * 11 + 9) // 10
        counter = 'max(o200k_base,cl100k_base)+10_percent'
    except ImportError:
        counts, tokens, counter = {}, len(data), 'utf8_byte_upper_bound'
    report = {'request_sha256': 'sha256:' + m.hashlib.sha256(data).hexdigest(),
              'request_chars': len(payload), 'request_bytes': len(data), 'input_token_estimate': tokens, 'token_counts': counts,
              'token_counter': counter, 'max_bytes': max_bytes, 'max_input_tokens': max_input_tokens,
              'reserved_continuation_tokens': reserved_tokens, 'truncation_allowed': False}
    return report


def measure_request(m, payload: str, *, max_bytes: int, max_input_tokens: int, reserved_tokens: int) -> dict:
    """Bound the final serialized request, including wrappers and prompt text."""
    report = m.request_measurement(payload, max_bytes=max_bytes,
        max_input_tokens=max_input_tokens, reserved_tokens=reserved_tokens)
    tokens = report['input_token_estimate']
    if tokens + reserved_tokens > max_input_tokens:
        raise ValueError(f'runner_context_budget_exceeded:estimated_input_tokens={tokens};'
                         f'continuation_reserve={reserved_tokens};limit={max_input_tokens};'
                         f'complete_request_chars={len(payload)};complete_request_bytes={report["request_bytes"]};'
                         f'token_counter={report["token_counter"]}')
    return report


def schema_max_json_chars(m, schema: dict[str, Any]) -> int:
    """Conservative character bound for one JSON value accepted by a bounded schema."""
    kind = schema.get("type")
    if "const" in schema:
        return len(m.json.dumps(schema["const"], ensure_ascii=False, separators=(",", ":")))
    if isinstance(schema.get("enum"), list):
        return max(
            (len(m.json.dumps(value, ensure_ascii=False, separators=(",", ":")))
             for value in schema["enum"]),
            default=2,
        )
    if kind == "string":
        if isinstance(schema.get("maxLength"), int):
            # JSON escaping can expand each character to six ASCII characters.
            return schema["maxLength"] * 6 + 2
        raise ValueError("capability_input_integrity_unbounded_schema_string")
    if kind in {"integer", "number"}:
        if isinstance(schema.get("maximum"), (int, float)) and isinstance(schema.get("minimum"), (int, float)):
            return max(len(str(schema["maximum"])), len(str(schema["minimum"]))) + 2
        raise ValueError("capability_input_integrity_unbounded_schema_number")
    if kind == "boolean":
        return 5
    if kind == "array":
        count = schema.get("maxItems")
        if not isinstance(count, int) or count < 0:
            raise ValueError("capability_input_integrity_unbounded_schema_array")
        item = schema.get("items")
        if not isinstance(item, dict):
            raise ValueError("capability_input_integrity_invalid_schema_array")
        return 2 + count * m.schema_max_json_chars(item) + max(0, count - 1)
    if kind == "object":
        props = schema.get("properties")
        required = schema.get("required")
        if (not isinstance(props, dict) or not isinstance(required, list)
                or schema.get("additionalProperties", False) is not False):
            raise ValueError("capability_input_integrity_invalid_schema_object")
        if set(required) != set(props):
            raise ValueError("capability_input_integrity_optional_schema_fields_unsupported")
        members = []
        for key, child in props.items():
            members.append(len(m.json.dumps(str(key), ensure_ascii=False)) + 1 + m.schema_max_json_chars(child))
        return 2 + sum(members) + max(0, len(members) - 1)
    raise ValueError("capability_input_integrity_unsupported_output_schema")


def check_workspace_request(m, workspace: Path, payload: str, *, max_bytes: int, max_input_tokens: int) -> dict:
    """Persist final input admission without modifying or trimming evidence."""
    try:
        report = m.measure_request(payload, max_bytes=max_bytes, max_input_tokens=max_input_tokens)
    except ValueError as exc:
        m.atomic_json(workspace / m.REPORT_NAME, {'status': 'blocked', 'reason': str(exc),
            'complete_request_bytes': len(payload.encode('utf-8')), 'model_invoked': False,
            'truncation_allowed': False})
        raise
    m.atomic_json(workspace / m.REPORT_NAME, {'status': 'ready', 'complete': True, **report})
    return report
