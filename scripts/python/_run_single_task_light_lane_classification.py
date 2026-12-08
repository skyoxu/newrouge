"""Classify task and extraction failures."""

from __future__ import annotations

from typing import Any


def _classify_failed_task(m, row: dict[str, Any]) -> str | None:
    steps = row.get("steps")
    if not isinstance(steps, list):
        return None

    for step in steps:
        if isinstance(step, dict) and int(step.get("rc") or 0) == 124:
            return "timeout"

    for step in steps:
        if not isinstance(step, dict):
            continue
        if str(step.get("step") or "").strip() == "preflight_extract_guard" and int(step.get("rc") or 0) != 0:
            return "preflight-gap"

    for step in steps:
        if not isinstance(step, dict):
            continue
        if str(step.get("step") or "").strip() != "coverage" or int(step.get("rc") or 0) == 0:
            continue
        inner_summary = step.get("inner_summary")
        if isinstance(inner_summary, dict):
            uncovered = inner_summary.get("uncovered_subtask_ids") or []
            if isinstance(uncovered, list):
                return "coverage-gap"
        return "coverage-gap"

    for step in steps:
        if not isinstance(step, dict):
            continue
        if str(step.get("step") or "").strip() == "semantic_gate" and int(step.get("rc") or 0) != 0:
            return "semantic-needs-fix"

    for step in steps:
        if not isinstance(step, dict):
            continue
        if int(step.get("rc") or 0) != 0:
            return "model-fail"
    return None


def _classify_extract_fail_bucket(m, step: dict[str, Any]) -> str | None:
    rc = int(step.get("rc") or 0)
    if rc == 0:
        return None
    if rc == 124:
        return "timeout"
    inner_summary = step.get("inner_summary")
    if isinstance(inner_summary, dict):
        if int(inner_summary.get("schema_error_count") or 0) > 0:
            return "schema_error"
        schema_errors = inner_summary.get("schema_errors")
        if isinstance(schema_errors, list) and schema_errors:
            return "schema_error"
        if int(inner_summary.get("hard_uncovered_count") or 0) > 0:
            return "hard_uncovered"
    return "model_fail"


def _normalize_extract_signature_text(m, value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    text = text.replace("\\", "/")
    text = m.re.sub(r"[a-z]:/[^\s'\"]+", "<path>", text)
    text = m.re.sub(r"https?://\S+", "<url>", text)
    text = m.re.sub(r"\b\d+\b", "<num>", text)
    text = m.re.sub(r"\s+", " ", text).strip(" .,:;|/-")
    if len(text) > 96:
        text = text[:96].rstrip()
    return text


def _extract_fail_signature_family(m, signature: str) -> str:
    value = str(signature or "").strip().lower()
    if not value:
        return ""
    if value in {"timeout", "schema_error", "hard_uncovered"}:
        return value
    if value.startswith("error:"):
        return value
    if value.startswith("auto_escalate:"):
        return "auto_escalate"
    if value == "auto_escalate":
        return value
    if value.startswith("rc:"):
        return value
    if value.startswith("stdout:") or value.startswith("stderr:"):
        channel, raw = value.split(":", 1)
        text = str(raw or "").strip()
        text = m.re.sub(r"\bout=<path>\b", "", text).strip()
        text = m.re.sub(r"\btask[-_/]<num>\b", "task", text)
        text = m.re.sub(r"\s+", " ", text).strip(" .,:;|/-")
        if text.startswith("sc_llm_obligations status=fail"):
            return f"{channel}:sc_llm_obligations_status_fail"
        if text.startswith("sc_llm_obligations status=ok"):
            return f"{channel}:sc_llm_obligations_status_ok"
        if "model output invalid" in text:
            return f"{channel}:model_output_invalid"
        if "schema error" in text:
            return f"{channel}:schema_error"
        if "hard uncovered" in text:
            return f"{channel}:hard_uncovered"
        head = text[:48].strip() if text else "unknown"
        return f"{channel}:{head}"
    return value


def _extract_fail_signature(m, step: dict[str, Any]) -> str | None:
    rc = int(step.get("rc") or 0)
    if rc == 0:
        return None
    if rc == 124:
        return "timeout"
    inner_summary = step.get("inner_summary")
    if isinstance(inner_summary, dict):
        error_text = m._normalize_extract_signature_text(inner_summary.get("error"))
        if error_text:
            return f"error:{error_text}"
        if int(inner_summary.get("schema_error_count") or 0) > 0:
            return "schema_error"
        schema_errors = inner_summary.get("schema_errors")
        if isinstance(schema_errors, list) and schema_errors:
            return "schema_error"
        if int(inner_summary.get("hard_uncovered_count") or 0) > 0:
            return "hard_uncovered"
        auto_escalate = inner_summary.get("auto_escalate")
        if isinstance(auto_escalate, dict) and bool(auto_escalate.get("triggered")):
            reasons = [
                item
                for item in (m._normalize_extract_signature_text(part) for part in list(auto_escalate.get("reasons") or []))
                if item
            ]
            if reasons:
                return f"auto_escalate:{'+'.join(sorted(set(reasons))[:2])}"
            return "auto_escalate"
    stderr_tail = m._normalize_extract_signature_text(step.get("stderr_tail"))
    if stderr_tail:
        return f"stderr:{stderr_tail}"
    stdout_tail = m._normalize_extract_signature_text(step.get("stdout_tail"))
    if stdout_tail:
        return f"stdout:{stdout_tail}"
    return f"rc:{rc}"
