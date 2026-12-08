"""Antigravity (agy) replay and live stream inspection helpers."""

from __future__ import annotations

from typing import Any


def validate_agy_stdin(
    m: Any,
    header: dict[str, Any],
    stdin_events: list[dict[str, Any]],
) -> str:
    m._require(len(stdin_events) == 1, "missing_agy_stdin_record")
    stdin_line = stdin_events[0]
    m._require(
        set(stdin_line) == {"event", "message"}
        and stdin_line.get("event") == "user"
        and isinstance(stdin_line.get("message"), dict)
        and set(stdin_line["message"]) == {"content"}
        and isinstance(stdin_line["message"].get("content"), str),
        "invalid_agy_stdin_payload",
    )
    sys_part, sep, observed_prompt = stdin_line["message"]["content"].partition(
        m.AGY_SYSTEM_PROMPT_BOUNDARY
    )
    m._require(bool(sep), "missing_agy_system_boundary")
    m._require(
        m.digest(sys_part.encode("utf-8")) == header["system_md_sha256"],
        "system_md_sha256_mismatch",
    )
    return observed_prompt


def _validate_agy_init(
    m: Any,
    event: dict[str, Any],
    *,
    event_idx: int,
    agy_session_id: str | None,
    expected_model: str,
) -> str:
    m._require(event_idx == 0 and agy_session_id is None, "invalid_or_duplicate_init")
    session_id = m._valid_session_id(event.get("conversation_id"))
    init_meta = event.get("init")
    m._require(isinstance(init_meta, dict), "invalid_agy_init_payload")
    init_model = m._valid_exact_model(init_meta.get("model"))
    m._require(init_model == expected_model, "init_model_mismatch")
    m._require(
        init_meta.get("permission_mode") == "request-review",
        "unsafe_agy_permission_mode",
    )
    return session_id


def _validate_agy_step_update(
    m: Any,
    event: dict[str, Any],
    *,
    agy_session_id: str | None,
    agy_result: dict[str, Any] | None,
    agy_chunks: list[str],
) -> bool:
    m._require(agy_session_id is not None and agy_result is None, "step_outside_turn")
    su = event.get("step_update")
    m._require(isinstance(su, dict), "invalid_agy_step_update")
    m._require(
        su.get("conversation_id") == agy_session_id,
        "step_conversation_id_mismatch",
    )
    step_type = su.get("step_type")
    m._require(
        isinstance(step_type, str) and step_type in m.AGY_ALLOWED_STEP_TYPES,
        "model_tools_observed",
    )
    if step_type == "user_input":
        return True
    if step_type == "agent_response":
        delta = su.get("text_delta")
        if isinstance(delta, str):
            agy_chunks.append(delta)
    return False


def _validate_agy_result(
    m: Any,
    event: dict[str, Any],
    *,
    event_idx: int,
    total_events: int,
    agy_session_id: str | None,
    saw_user_step: bool,
    agy_result: dict[str, Any] | None,
    hdr_schema_sha: str | None,
) -> dict[str, Any]:
    m._require(
        event_idx == total_events - 1
        and agy_result is None
        and agy_session_id is not None
        and saw_user_step,
        "invalid_or_duplicate_result",
    )
    res_obj = event.get("result")
    m._require(isinstance(res_obj, dict), "invalid_agy_result_payload")
    m._require(
        res_obj.get("conversation_id") == agy_session_id,
        "result_conversation_id_mismatch",
    )
    m._require(res_obj.get("status") == "SUCCESS", "result_status_not_success")
    max_agy_turns = 3 if hdr_schema_sha is not None else 1
    m._require(
        type(res_obj.get("num_turns")) is int
        and 1 <= res_obj["num_turns"] <= max_agy_turns,
        "result_num_turns_invalid",
    )
    return res_obj


def replay_agy_events(
    m: Any,
    header: dict[str, Any],
    stdin_events: list[dict[str, Any]],
    stdout_events: list[dict[str, Any]],
    *,
    expected_model: str,
    hdr_schema_sha: str | None,
) -> tuple[str, str, str]:
    observed_prompt = validate_agy_stdin(m, header, stdin_events)
    agy_session_id: str | None = None
    saw_user_step = False
    agy_chunks: list[str] = []
    agy_result: dict[str, Any] | None = None
    for event_idx, event in enumerate(stdout_events):
        ev_name = event.get("event")
        if ev_name == "init":
            agy_session_id = _validate_agy_init(
                m,
                event,
                event_idx=event_idx,
                agy_session_id=agy_session_id,
                expected_model=expected_model,
            )
        elif ev_name == "step_update":
            if _validate_agy_step_update(
                m,
                event,
                agy_session_id=agy_session_id,
                agy_result=agy_result,
                agy_chunks=agy_chunks,
            ):
                saw_user_step = True
        elif ev_name == "error":
            raise ValueError("gemini_cli_protocol_error_event")
        elif ev_name == "result":
            agy_result = _validate_agy_result(
                m,
                event,
                event_idx=event_idx,
                total_events=len(stdout_events),
                agy_session_id=agy_session_id,
                saw_user_step=saw_user_step,
                agy_result=agy_result,
                hdr_schema_sha=hdr_schema_sha,
            )
        else:
            raise ValueError(f"gemini_cli_protocol_unexpected_event:{ev_name}")

    m._require(
        agy_session_id is not None and saw_user_step and agy_result is not None,
        "incomplete_turn_events",
    )
    assert agy_session_id is not None and agy_result is not None
    if hdr_schema_sha is not None and agy_result.get("structured_output") is not None:
        output_text = m._canonical_bytes(agy_result["structured_output"]).decode("utf-8")
    else:
        res_text = agy_result.get("response")
        output_text = (
            res_text
            if isinstance(res_text, str) and res_text.strip()
            else "".join(agy_chunks)
        )
    return agy_session_id, observed_prompt, output_text


def inspect_live_stream_event(
    m: Any,
    payload: dict[str, Any],
    *,
    is_agy: bool,
    exact_model: str,
    attempt_state: dict[str, bool],
) -> None:
    if is_agy:
        agy_ev = payload.get("event")
        if agy_ev == "init":
            init_meta = payload.get("init")
            init_model = init_meta.get("model") if isinstance(init_meta, dict) else None
            if init_model != exact_model:
                raise ValueError("gemini_cli_protocol_init_model_mismatch")
        elif agy_ev == "step_update":
            su = payload.get("step_update")
            st = su.get("step_type") if isinstance(su, dict) else None
            step_state = su.get("state") if isinstance(su, dict) else None
            if (
                st == "agent_response"
                and isinstance(su, dict)
                and isinstance(su.get("text_delta"), str)
                and bool(su.get("text_delta"))
            ):
                attempt_state["saw_assistant_output"] = True
            if st == "error_message" or (st == "agent_response" and step_state == "ERROR"):
                raise ValueError("gemini_cli_protocol_agy_upstream_stream_error")
            if not isinstance(st, str) or st not in m.AGY_ALLOWED_STEP_TYPES:
                raise ValueError("gemini_cli_protocol_model_tools_observed")
        elif agy_ev == "result":
            res_obj = payload.get("result")
            if isinstance(res_obj, dict) and (
                (isinstance(res_obj.get("response"), str) and bool(res_obj.get("response")))
                or res_obj.get("structured_output") not in (None, "", [], {})
            ):
                attempt_state["saw_assistant_output"] = True
        elif agy_ev == "error":
            raise ValueError("gemini_cli_protocol_error_event")
        return

    event_type = payload.get("type")
    if event_type in {"tool_use", "tool_result"}:
        raise ValueError("gemini_cli_protocol_model_tools_observed")
    if event_type == "error" and payload.get("severity") != "warning":
        raise ValueError("gemini_cli_protocol_error_event")
    if (event_type == "message" and payload.get("role") == "assistant") or event_type == "result":
        attempt_state["saw_assistant_output"] = True
