"""Segmented requests request measurement."""

from __future__ import annotations


def _measure(_owner, full_request, reserve):
    from _capability_input_integrity import measure_request
    return measure_request(full_request, max_bytes=_owner.MAX_REQUEST_BYTES,
        max_input_tokens=_owner.CONTEXT_TOKEN_LIMIT, reserved_tokens=reserve)


def _measurement(_owner, report, request, reserve):
    if type(report) is not dict:
        _owner._fail("measurement_missing")
    expected = {"request_sha256": _owner._raw_digest(request.encode("utf-8")), "request_chars": len(request),
        "request_bytes": len(request.encode("utf-8")), "max_bytes": _owner.MAX_REQUEST_BYTES,
        "max_input_tokens": _owner.CONTEXT_TOKEN_LIMIT, "reserved_continuation_tokens": reserve,
        "truncation_allowed": False}
    for key, value in expected.items():
        if type(report.get(key)) is not type(value) or report[key] != value:
            _owner._fail("measurement_binding_" + key)
    tokens = report.get("input_token_estimate")
    if type(tokens) is not int or tokens < 0:
        _owner._fail("measurement_tokens")
    if report.get("token_counter") not in ("max(o200k_base,cl100k_base)+10_percent", "utf8_byte_upper_bound"):
        _owner._fail("measurement_counter")
    counts = report.get("token_counts")
    if report["token_counter"] == "utf8_byte_upper_bound":
        if type(counts) is not dict or counts or tokens != len(request.encode("utf-8")):
            _owner._fail("measurement_byte_counter_binding")
    elif (type(counts) is not dict or set(counts) != {"o200k_base", "cl100k_base"}
            or any(type(count) is not int or count < 0 for count in counts.values())
            or tokens != (max(counts.values()) * 11 + 9) // 10):
        _owner._fail("measurement_token_counter_binding")
    if len(request) > _owner.MAX_REQUEST_BYTES or len(request.encode("utf-8")) > _owner.MAX_REQUEST_BYTES:
        _owner._fail("final_wrapper_bytes")
    if tokens > _owner.INPUT_TOKEN_LIMIT:
        _owner._fail("input_over_70000")
    if tokens + reserve > _owner.CONTEXT_TOKEN_LIMIT:
        _owner._fail("input_plus_output_over_96000")
