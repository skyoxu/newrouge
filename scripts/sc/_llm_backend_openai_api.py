"""Execute the configured OpenAI Responses API request."""

from __future__ import annotations


def run(m, backend_name, root, prompt, output_last_message, timeout_sec, codex_configs, output_schema):
    info = m.inspect_llm_backend(backend_name, root=root)
    blocking_errors = [
        str(item).strip() for item in list(info.get("blocking_errors") or []) if str(item).strip()
    ]
    if blocking_errors:
        details = "; ".join(blocking_errors)
        return 2, f"openai-api backend is not runnable: {details}\n", [backend_name]
    try:
        openai_module = m.sys.modules.get("openai")
        if openai_module is None:
            import openai as openai_module  # type: ignore
        OpenAI = getattr(openai_module, "OpenAI")
    except Exception as exc:  # noqa: BLE001
        return 1, f"openai-api backend failed to import SDK: {exc}\n", [backend_name]
    if getattr(openai_module, "__spec__", None) is not None and not m._is_paid_api_allowed():
        return (
            2,
            "openai-api is opt-in only; pass --allow-paid-api or set NEWROGUE_ALLOW_PAID_API=1\n",
            [backend_name],
        )

    model = m._resolve_openai_model()
    reasoning_effort = m._extract_reasoning_effort(codex_configs)
    kwargs: dict[str, object] = {
        "model": model,
        "input": prompt,
    }
    if output_schema is not None:
        try:
            schema = m.codec.strict_json_loads(output_schema.read_text(encoding="utf-8"))
        except (OSError, m.codec.CodecError) as exc:
            return 1, f"openai-api output schema could not be loaded: {exc}\n", [backend_name]
        kwargs["text"] = {
            "format": {
                "type": "json_schema",
                "name": "newrouge_mvg_review",
                "strict": True,
                "schema": schema,
            }
        }
    if reasoning_effort:
        kwargs["reasoning"] = {"effort": reasoning_effort}
    try:
        client = OpenAI(timeout=float(timeout_sec))
        response = client.responses.create(**kwargs)
    except Exception as exc:  # noqa: BLE001
        return 1, f"openai-api request failed: {exc}\n", [backend_name]

    output_text = m._extract_response_output_text(response)
    if output_text:
        output_last_message.parent.mkdir(parents=True, exist_ok=True)
        output_last_message.write_text(output_text.rstrip() + "\n", encoding="utf-8")
    trace = {
        "backend": backend_name,
        "model": model,
        "reasoning_effort": reasoning_effort or None,
        "response_id": str(getattr(response, "id", "") or ""),
        "output_chars": len(output_text),
    }
    return (
        (0 if output_text else 1),
        m.json.dumps(trace, ensure_ascii=False, indent=2) + "\n",
        [backend_name, model],
    )
