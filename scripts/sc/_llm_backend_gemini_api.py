"""Execute the configured Gemini API request."""

from __future__ import annotations


def run(m, backend_name, root, prompt, output_last_message, timeout_sec, output_schema):
    if not m._is_paid_api_allowed():
        return (
            2,
            "gemini-api is opt-in only; pass --allow-paid-api or set NEWROGUE_ALLOW_PAID_API=1\n",
            [backend_name],
        )
    info = m.inspect_llm_backend(backend_name, root=root)
    blocking_errors = [
        str(item).strip() for item in list(info.get("blocking_errors") or []) if str(item).strip()
    ]
    if blocking_errors:
        details = "; ".join(blocking_errors)
        return 2, f"gemini-api backend is not runnable: {details}\n", [backend_name]
    api_key = str(
        m.os.environ.get("GEMINI_API_KEY") or m.os.environ.get("GOOGLE_API_KEY") or ""
    ).strip()
    model = m._resolve_gemini_model(root)
    effective_prompt = prompt
    gen_config: dict[str, object] = {}
    if output_schema is not None:
        try:
            schema = m.codec.strict_json_loads(output_schema.read_text(encoding="utf-8"))
        except (OSError, m.codec.CodecError) as exc:
            return 1, f"gemini-api output schema could not be loaded: {exc}\n", [backend_name]
        gen_config["responseMimeType"] = "application/json"
        effective_prompt = (
            prompt.rstrip()
            + "\n\nReturn ONLY valid JSON conforming to this JSON Schema:\n"
            + m.json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
            + "\n"
        )
    base_url = (
        str(
            m.os.environ.get("SC_GEMINI_API_BASE_URL")
            or "https://generativelanguage.googleapis.com/v1beta"
        )
        .strip()
        .rstrip("/")
    )
    url = f"{base_url}/models/{model}:generateContent"
    req_body: dict[str, object] = {
        "contents": [{"role": "user", "parts": [{"text": effective_prompt}]}],
    }
    if gen_config:
        req_body["generationConfig"] = gen_config
    req = m.urllib.request.Request(
        url,
        data=m.json.dumps(req_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with m.urllib.request.urlopen(req, timeout=float(timeout_sec)) as resp:
            resp_payload = m.codec.strict_json_loads(resp.read().decode("utf-8"))
    except (m.urllib.error.URLError, TimeoutError, OSError, m.codec.CodecError) as exc:
        return 1, f"gemini-api request failed: {exc}\n", [backend_name]
    return _store_response(m, backend_name, model, output_last_message, output_schema, resp_payload)



def _store_response(m, backend_name, model, output_last_message, output_schema, resp_payload):
    parts_text: list[str] = []
    for candidate in list(resp_payload.get("candidates") or []):
        if not isinstance(candidate, dict):
            continue
        content_obj = candidate.get("content")
        if not isinstance(content_obj, dict):
            continue
        for part in list(content_obj.get("parts") or []):
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts_text.append(part["text"])
    output_text = "\n".join(parts_text).strip()
    if output_schema is not None and output_text:
        output_text = m._strip_markdown_fence(output_text)
    if output_text:
        output_last_message.parent.mkdir(parents=True, exist_ok=True)
        output_last_message.write_text(output_text.rstrip() + "\n", encoding="utf-8")
    trace = {
        "backend": backend_name,
        "model": model,
        "output_chars": len(output_text),
    }
    return (
        (0 if output_text else 1),
        m.json.dumps(trace, ensure_ascii=False, indent=2) + "\n",
        [backend_name, model],
    )
