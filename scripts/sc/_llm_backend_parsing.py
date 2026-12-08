"""Normalize model responses and paid API flags."""

from __future__ import annotations


def _extract_reasoning_effort(m, codex_configs: list[str] | None) -> str:
    for item in list(codex_configs or []):
        text = str(item or "").strip()
        if not text.startswith("model_reasoning_effort="):
            continue
        _, raw = text.split("=", 1)
        value = raw.strip().strip('"').strip("'").strip().lower()
        if value in {"low", "medium", "high", "none", "minimal"}:
            return value
    return ""


def _resolve_openai_model(m) -> str:
    return (
        str(m.os.environ.get("SC_OPENAI_MODEL") or m.os.environ.get("OPENAI_MODEL") or "auto").strip()
        or "auto"
    )


def _extract_response_output_text(m, response: object) -> str:
    direct = str(getattr(response, "output_text", "") or "").strip()
    if direct:
        return direct
    output_items = getattr(response, "output", None)
    if isinstance(output_items, list):
        chunks: list[str] = []
        for item in output_items:
            content = getattr(item, "content", None)
            if not isinstance(content, list):
                continue
            for part in content:
                text = str(getattr(part, "text", "") or "").strip()
                if text:
                    chunks.append(text)
        if chunks:
            return "\n".join(chunks).strip()
    if isinstance(response, dict):
        direct = str(response.get("output_text") or "").strip()
        if direct:
            return direct
    return ""


def _strip_markdown_fence(m, text: str) -> str:
    stripped = text.strip()
    if stripped.startswith(("```", "~~~")):
        lines = stripped.splitlines()
        if len(lines) >= 2:
            lines = lines[1:]
        if lines and lines[-1].strip().startswith(("```", "~~~")):
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return stripped


def _extract_gemini_cli_text(m, raw_stdout: str) -> str:
    text = (raw_stdout or "").strip()
    if not text:
        return ""
    try:
        parsed = m.codec.strict_json_loads(text)
        if isinstance(parsed, dict):
            if isinstance(parsed.get("response"), str):
                return parsed["response"].strip()
            res_obj = parsed.get("result")
            if isinstance(res_obj, dict) and isinstance(res_obj.get("response"), str):
                return res_obj["response"].strip()
    except m.codec.CodecError:
        pass
    for line in reversed(text.splitlines()):
        candidate = line.strip()
        if not candidate.startswith("{"):
            continue
        try:
            parsed_line = m.codec.strict_json_loads(candidate)
        except m.codec.CodecError:
            continue
        if isinstance(parsed_line, dict):
            if isinstance(parsed_line.get("response"), str):
                return parsed_line["response"].strip()
            res_obj = parsed_line.get("result")
            if isinstance(res_obj, dict):
                if res_obj.get("structured_output") is not None:
                    return m.json.dumps(
                        res_obj["structured_output"],
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                if isinstance(res_obj.get("response"), str):
                    return res_obj["response"].strip()
    return text


def _is_paid_api_allowed(m) -> bool:
    for key in ("NEWROGUE_ALLOW_PAID_API", "SC_ALLOW_PAID_API"):
        if str(m.os.environ.get(key) or "").strip().lower() in {"1", "true", "yes"}:
            return True
    return False
