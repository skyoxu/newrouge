"""Transcript replay and proof verification for Gemini/Antigravity CLI protocol."""

from __future__ import annotations

import base64
from typing import Any

from _gemini_cli_protocol_agy import replay_agy_events


def _validate_replay_header(
    m: Any,
    header: dict[str, Any],
) -> tuple[str, str | None, bool, str | None, str]:
    m._require(
        set(header) == m.HEADER_KEYS
        and header.get("direction") == "host"
        and header.get("event") == "gemini_cli_launch",
        "invalid_host_header",
    )
    expected_model = m._valid_exact_model(header.get("model"))
    executable_hdr = header.get("executable")
    m._require(
        isinstance(executable_hdr, str) and bool(executable_hdr.strip()),
        "invalid_host_executable",
    )
    hdr_schema_sha = header.get("schema_sha256")
    m._require(hdr_schema_sha is None or m._is_sha256_digest(hdr_schema_sha), "invalid_schema_sha256")
    is_agy = m.cli_flavor(executable_hdr) == "agy"
    cmd_hdr = header.get("command")
    m._require(
        isinstance(cmd_hdr, list)
        and cmd_hdr
        == m.gemini_command(
            executable_hdr,
            expected_model,
            has_schema=(hdr_schema_sha is not None),
        ),
        "invalid_launch_command",
    )
    m._require(header.get("model_provider") == "google", "invalid_model_provider")
    m._require(header.get("model_tools") == [], "header_tools_non_empty")
    req_effort = header.get("requested_reasoning_effort")
    run_effort = header.get("runtime_reasoning_effort")
    m._require(req_effort in (None, "low", "high"), "unsupported_requested_reasoning_effort")
    m._require(run_effort in ("low", "high"), "unsupported_runtime_reasoning_effort")
    if req_effort is not None:
        m._require(run_effort == req_effort, "requested_reasoning_effort_mismatch")
    for digest_key in (
        "isolated_settings_sha256",
        "system_settings_sha256",
        "system_md_sha256",
        "prompt_sha256",
    ):
        m._require(m._is_sha256_digest(header.get(digest_key)), f"invalid_{digest_key}")
    expected_settings_sha = m.digest(m._canonical_bytes(m.build_isolated_settings(run_effort)) + b"\n")
    m._require(
        header["isolated_settings_sha256"] == expected_settings_sha,
        "isolated_settings_sha256_mismatch",
    )
    m._require(
        header["system_settings_sha256"] == expected_settings_sha,
        "system_settings_sha256_mismatch",
    )
    return expected_model, hdr_schema_sha, is_agy, req_effort, run_effort


def _partition_transcript_records(
    m: Any,
    records: list[dict[str, Any]],
    *,
    is_agy: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    stdin_events: list[dict[str, Any]] = []
    stdout_events: list[dict[str, Any]] = []
    exit_records: list[dict[str, Any]] = []
    for idx, record in enumerate(records[1:], start=1):
        direction = record.get("direction")
        if direction == "stdin":
            m._require(
                is_agy and idx == 1 and not stdin_events and not stdout_events and not exit_records,
                "invalid_stdin_position",
            )
            m._require(
                set(record) == {"direction", "line"} and isinstance(record.get("line"), dict),
                "invalid_stdin_record",
            )
            stdin_events.append(record["line"])
        elif direction == "stdout":
            m._require(not exit_records, "stdout_after_exit")
            m._require(
                set(record) == {"direction", "line"} and isinstance(record.get("line"), dict),
                "invalid_stdout_record",
            )
            stdout_events.append(record["line"])
        elif direction == "exit":
            m._require(idx == len(records) - 1 and not exit_records, "invalid_exit_position")
            m._require(
                set(record) == {"direction", "returncode", "stderr_sha256"}
                and type(record.get("returncode")) is int
                and record["returncode"] == 0
                and m._is_sha256_digest(record.get("stderr_sha256")),
                "nonzero_or_invalid_exit_record",
            )
            exit_records.append(record)
        else:
            raise ValueError("gemini_cli_protocol_invalid_direction")

    m._require(len(exit_records) == 1, "missing_exit_record")
    m._require(len(stdout_events) >= 3, "incomplete_stream_events")
    return stdin_events, stdout_events


def _replay_gemini_events(
    m: Any,
    stdin_events: list[dict[str, Any]],
    stdout_events: list[dict[str, Any]],
    *,
    expected_model: str,
) -> tuple[str, str, str]:
    m._require(not stdin_events, "unexpected_stdin_record")
    init_events: list[dict[str, Any]] = []
    user_messages: list[str] = []
    assistant_chunks: list[str] = []
    result_events: list[dict[str, Any]] = []

    for event_idx, event in enumerate(stdout_events):
        event_type = event.get("type")
        if event_type == "init":
            m._require(event_idx == 0 and not init_events, "invalid_or_duplicate_init")
            session_id_val = m._valid_session_id(event.get("session_id"))
            init_model = m._valid_exact_model(event.get("model"))
            m._require(init_model == expected_model, "init_model_mismatch")
            init_events.append({"session_id": session_id_val, "model": init_model})
        elif event_type == "message":
            m._require(bool(init_events) and not result_events, "message_outside_turn")
            role = event.get("role")
            content = event.get("content")
            m._require(isinstance(content, str), "invalid_message_content")
            if role == "user":
                m._require(not user_messages and not assistant_chunks, "duplicate_or_late_user_message")
                user_messages.append(content)
            elif role == "assistant":
                m._require(len(user_messages) == 1, "assistant_before_user_message")
                assistant_chunks.append(content)
            else:
                raise ValueError("gemini_cli_protocol_unexpected_message_role")
        elif event_type in {"tool_use", "tool_result"}:
            raise ValueError("gemini_cli_protocol_model_tools_observed")
        elif event_type == "error":
            severity = event.get("severity")
            if severity == "error" or severity != "warning":
                raise ValueError("gemini_cli_protocol_error_event")
        elif event_type == "result":
            m._require(
                event_idx == len(stdout_events) - 1
                and not result_events
                and len(init_events) == 1
                and len(user_messages) == 1,
                "invalid_or_duplicate_result",
            )
            m._require(event.get("status") == "success", "result_status_not_success")
            stats = event.get("stats")
            m._require(isinstance(stats, dict), "result_stats_missing")
            tool_calls = stats.get("tool_calls", 0)
            m._require(type(tool_calls) is int and tool_calls == 0, "result_tool_calls_observed")
            tools_meta = stats.get("tools")
            if isinstance(tools_meta, dict):
                total_calls = tools_meta.get("totalCalls", 0)
                m._require(type(total_calls) is int and total_calls == 0, "result_tools_total_calls_observed")
            result_events.append(event)
        else:
            raise ValueError(f"gemini_cli_protocol_unexpected_event:{event_type}")

    m._require(
        len(init_events) == 1 and len(user_messages) == 1 and len(result_events) == 1,
        "incomplete_turn_events",
    )
    return init_events[0]["session_id"], user_messages[0], "".join(assistant_chunks)


def _validate_output_and_build_proof(
    m: Any,
    raw: bytes,
    header: dict[str, Any],
    *,
    expected_model: str,
    req_effort: str | None,
    run_effort: str,
    session_id: str,
    observed_prompt: str,
    output_text: str,
    prompt: str | None,
    schema: dict[str, Any] | None,
) -> tuple[str, dict[str, Any]]:
    observed_prompt_sha = m.digest(observed_prompt.encode("utf-8"))
    m._require(observed_prompt_sha == header["prompt_sha256"], "prompt_sha256_mismatch")
    if prompt is not None:
        m._require(observed_prompt == prompt, "user_prompt_mismatch")
        m._require(m.digest(prompt.encode("utf-8")) == header["prompt_sha256"], "expected_prompt_sha256_mismatch")

    stripped = output_text.strip()
    m._require(bool(stripped), "empty_assistant_output")
    m._require(
        not stripped.startswith("```")
        and not stripped.startswith("~~~")
        and not stripped.endswith("```")
        and not stripped.endswith("~~~"),
        "markdown_fence_forbidden",
    )
    try:
        parsed_output = m.codec.strict_json_loads(output_text.encode("utf-8"))
    except ValueError as exc:
        raise ValueError(f"gemini_cli_protocol_invalid_json_output:{exc}") from exc

    if schema is not None:
        expected_schema_sha = m.schema_digest(schema)
        m._require(header["schema_sha256"] == expected_schema_sha, "schema_sha256_mismatch")
        import jsonschema  # type: ignore

        try:
            jsonschema.Draft202012Validator(schema).validate(parsed_output)
        except (jsonschema.ValidationError, jsonschema.SchemaError) as exc:
            raise ValueError(f"gemini_cli_protocol_schema_validation_failed:{exc.message}") from exc

    turn_id = m.deterministic_turn_id(session_id, observed_prompt_sha)
    proof: dict[str, Any] = {
        "source": m.SOURCE,
        "evidence_policy": m.POLICY,
        "model": expected_model,
        "model_provider": "google",
        "session_id": session_id,
        "thread_id": session_id,
        "turn_id": turn_id,
        "runtime_identity_verified": True,
        "model_identity_scope": "runtime_configuration",
        "provider_reported_model": None,
        "provider_identity_verified": False,
        "provider_dispatch_count": "unknown",
        "model_tools": [],
        "requested_reasoning_effort": req_effort,
        "runtime_reasoning_effort": run_effort,
        "isolated_settings_sha256": header["isolated_settings_sha256"],
        "system_settings_sha256": header["system_settings_sha256"],
        "system_md_sha256": header["system_md_sha256"],
        "prompt_sha256": observed_prompt_sha,
        "schema_sha256": header["schema_sha256"],
        "output_sha256": m.digest(output_text.encode("utf-8")),
        "protocol_sha256": m.digest(raw),
        "protocol_jsonl_base64": base64.b64encode(raw).decode("ascii"),
    }
    return output_text, proof


def _replay_impl(
    m: Any,
    raw: bytes,
    *,
    prompt: str | None = None,
    schema: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    m._require(0 < len(raw) <= m.MAX_TRANSCRIPT_BYTES, "invalid_transcript_size")
    lines = [line for line in raw.decode("utf-8").splitlines() if line]
    m._require(len(lines) >= 2, "incomplete_transcript")
    records = [m.codec.strict_json_loads(line.encode("utf-8")) for line in lines]
    m._require(all(isinstance(record, dict) for record in records), "invalid_transcript_record")

    header = records[0]
    expected_model, hdr_schema_sha, is_agy, req_effort, run_effort = _validate_replay_header(m, header)
    stdin_events, stdout_events = _partition_transcript_records(m, records, is_agy=is_agy)
    if is_agy:
        session_id, observed_prompt, output_text = replay_agy_events(
            m,
            header,
            stdin_events,
            stdout_events,
            expected_model=expected_model,
            hdr_schema_sha=hdr_schema_sha,
        )
    else:
        session_id, observed_prompt, output_text = _replay_gemini_events(
            m,
            stdin_events,
            stdout_events,
            expected_model=expected_model,
        )
    return _validate_output_and_build_proof(
        m,
        raw,
        header,
        expected_model=expected_model,
        req_effort=req_effort,
        run_effort=run_effort,
        session_id=session_id,
        observed_prompt=observed_prompt,
        output_text=output_text,
        prompt=prompt,
        schema=schema,
    )


def replay_impl(
    m: Any,
    raw: bytes,
    *,
    prompt: str | None = None,
    schema: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    try:
        return m._replay(raw, prompt=prompt, schema=schema)
    except ValueError:
        raise
    except (KeyError, TypeError, AttributeError, UnicodeError) as error:
        raise ValueError("gemini_cli_protocol_invalid_transcript") from error
