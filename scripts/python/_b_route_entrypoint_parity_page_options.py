"""Entrypoint parity page options."""

from __future__ import annotations

from pathlib import Path


def _page_validation_error(_owner, started, action, mode, preview, recommendation_only, ignored, reason, diag):
    return _owner._blocked_page_payload(
        started=started, action=action, task_id=None, mode=mode, preview=preview,
        recommendation_only=recommendation_only, route="blocked", reason_code=diag["reason_code"],
        reason=reason, return_stage="5", diagnostics=[diag], ignored_cache_fields=ignored,
    )


def _read_page_request_options(_owner, request, started):
    if not isinstance(request, dict):
        diag = _owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.CONTENT,
            expected="JSON object request",
            actual=type(request).__name__,
        )
        return None, _owner._blocked_page_payload(
            started=started,
            action=None,
            task_id=None,
            mode="main",
            preview=True,
            recommendation_only=True,
            route="blocked",
            reason_code=diag["reason_code"],
            reason="invalid_page_request_type",
            return_stage="5",
            diagnostics=[diag],
        )

    action = str(request.get("action") or "").strip().lower()
    mode = str(request.get("mode") or "main").strip().lower()
    ignored_cache_fields = [k for k in _owner.SPOOFED_CLIENT_CACHE_KEYS if k in request]
    forbidden_bypass = [k for k in _owner.FORBIDDEN_BYPASS_KEYS if k in request and request.get(k) is not False]

    if "preview" in request and type(request["preview"]) is not bool:
        d = _owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.CONTENT,
            expected="boolean 'preview'",
            actual={"type": type(request["preview"]).__name__, "value": request["preview"]},
        )
        return None, _page_validation_error(_owner,
            started, action or None, mode if mode in _owner.VALID_PAGE_MODES else "main", True, True, ignored_cache_fields, "invalid_preview_type", d,
        )
    preview = request["preview"] if "preview" in request else False

    rec_only_default = action != "execute"
    if "recommendation_only" in request and type(request["recommendation_only"]) is not bool:
        d = _owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.CONTENT,
            expected="boolean 'recommendation_only'",
            actual={"type": type(request["recommendation_only"]).__name__, "value": request["recommendation_only"]},
        )
        return None, _page_validation_error(_owner,
            started, action or None, mode if mode in _owner.VALID_PAGE_MODES else "main", preview, True, ignored_cache_fields, "invalid_recommendation_only_type", d,
        )
    recommendation_only = request["recommendation_only"] if "recommendation_only" in request else rec_only_default
    if preview:
        recommendation_only = True
    return (action, mode, preview, recommendation_only, ignored_cache_fields, forbidden_bypass), None


def _validate_page_trigger_arguments(
    _owner,
    root,
    request,
    started,
    action,
    mode,
    preview,
    recommendation_only,
    ignored_cache_fields,
    forbidden_bypass,
):
    try:
        root_path = _owner.task_resolver._validate_root(Path(root))
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        return None, _page_validation_error(_owner,
            started, action or None, mode, preview, recommendation_only, ignored_cache_fields, f"invalid_root:{d['reason_code']}", d,
        )
    if action not in _owner.VALID_PAGE_ACTIONS:
        d = _owner._diag(
            _owner.codec.ReasonCode.INVALID_ENUM,
            stage=_owner.codec.Stage.CONTENT,
            expected=sorted(_owner.VALID_PAGE_ACTIONS),
            actual=action,
        )
        return None, _page_validation_error(_owner,
            started, action or None, mode, preview, recommendation_only, ignored_cache_fields, f"invalid_page_action:{action}", d,
        )
    if mode not in _owner.VALID_PAGE_MODES:
        d = _owner._diag(
            _owner.codec.ReasonCode.INVALID_ENUM,
            stage=_owner.codec.Stage.CONTENT,
            expected=sorted(_owner.VALID_PAGE_MODES),
            actual=mode,
        )
        return None, _page_validation_error(_owner,
            started, action, mode, preview, recommendation_only, ignored_cache_fields, f"invalid_page_mode:{mode}", d,
        )
    try:
        tid = _owner.ch6_gate.parse_strict_task_id(request.get("task_id"))
        operation = _owner.task_resolver._validate_operation(request.get("operation"))
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        return None, _page_validation_error(_owner,
            started, action, mode, preview, recommendation_only, ignored_cache_fields, f"invalid_page_arguments:{d['reason_code']}", d,
        )
    if forbidden_bypass:
        d = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(tid),
            expected="live gate authorization without snapshot/cache bypass",
            actual={"forbidden_bypass_keys": forbidden_bypass, "return_stage": "5"},
            resume_ref="docs/workflows/b-route-entrypoint-parity.md",
        )
        return None, _owner._blocked_page_payload(
            started=started,
            action=action,
            task_id=tid,
            mode=mode,
            preview=preview,
            recommendation_only=recommendation_only,
            route="blocked",
            reason_code=_owner.codec.ReasonCode.CONFLICT.value,
            reason="page_cache_or_summary_authorization_forbidden",
            return_stage="5",
            diagnostics=[d],
            ignored_cache_fields=ignored_cache_fields + forbidden_bypass,
        )
    return (root_path, tid, operation), None
