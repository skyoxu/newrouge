"""One ephemeral official Gemini CLI stream-json turn; runtime configuration is not provider attestation."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Mapping

import _b_route_codec as codec
from _gemini_cli_protocol_env import (
    _build_child_env_impl,
    _candidate_user_homes_impl,
    _copy_oauth_credentials_impl,
    _locate_auth_source_dir_impl,
    build_isolated_settings_impl,
    build_system_markdown_impl,
    find_gemini_executable_impl,
    gemini_command_impl,
)
from _gemini_cli_protocol_proc import (
    _cleanup_temp_dir_safely_impl,
    _is_transient_pre_turn_transport_error_impl,
    _posix_descendant_pids_impl,
    _terminate_child_tree_impl,
)
from _gemini_cli_protocol_replay import _replay_impl, replay_impl
from _gemini_cli_protocol_stream import _run_request_once_impl, run_request_impl
from _isolated_runner_registry import load_llm_routing, resolve_reasoning_effort

SOURCE = "gemini-cli-runtime-configuration"
POLICY = "official-gemini-cli-runtime-bound.v1"
MAX_TRANSCRIPT_BYTES = 32 * 1024 * 1024

FORBIDDEN_MODEL_ALIASES = frozenset(
    {
        "auto",
        "automatic",
        "default",
        "environment-default",
        "gemini-cli-default",
        "codex-cli-default",
    }
)

HEADER_KEYS = frozenset(
    {
        "direction",
        "event",
        "executable",
        "command",
        "model",
        "model_provider",
        "requested_reasoning_effort",
        "runtime_reasoning_effort",
        "isolated_settings_sha256",
        "system_settings_sha256",
        "system_md_sha256",
        "prompt_sha256",
        "schema_sha256",
        "model_tools",
    }
)

SCRUBBED_CHILD_ENV_KEYS = (
    "GEMINI_MODEL",
    "GEMINI_SANDBOX",
    "GEMINI_PROMPT",
    "GEMINI_SYSTEM_MD",
    "GEMINI_WRITE_SYSTEM_MD",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "ANTIGRAVITY_API_KEY",
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GOOGLE_GENAI_USE_GCA",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_LOCATION",
    "GEMINI_CLI_SYSTEM_DEFAULTS_PATH",
    "GEMINI_CLI_SYSTEM_SETTINGS_PATH",
    "NODE_OPTIONS",
)

AGY_SYSTEM_PROMPT_BOUNDARY = "\n===== NEWROGUE_SYSTEM_PROMPT_BOUNDARY =====\n"
AGY_ALLOWED_STEP_TYPES = frozenset(
    {
        "user_input",
        "agent_response",
        "finish",
        "thinking",
        "thought",
        "system_message",
    }
)

_TRANSIENT_PRE_TURN_MAX_ATTEMPTS = 4
_TRANSIENT_PRE_TURN_BACKOFF_SECONDS = (2.0, 4.0, 8.0)
_TRANSIENT_PRE_TURN_MIN_REMAINING_SEC = 5.0
_TRANSIENT_PRE_TURN_TRANSPORT_SIGNATURES = (
    "eligibility check failed",
    "googleapis.com/oauth2",
    ": eof",
    "unexpected eof",
    "connection reset",
    "tls handshake timeout",
    "502 bad gateway",
    "503 service unavailable",
    "504 gateway timeout",
)


class _LiveModuleProxy:
    def __init__(self, namespace: dict[str, Any]) -> None:
        self._ns = namespace

    def __getattr__(self, name: str) -> Any:
        try:
            return self._ns[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


_M = _LiveModuleProxy(globals())


def digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def schema_digest(schema: dict[str, Any] | None) -> str | None:
    if schema is None:
        return None
    return digest(_canonical_bytes(schema))


def deterministic_turn_id(session_id: str, prompt_sha256: str) -> str:
    return digest(f"{session_id}:{prompt_sha256}".encode("utf-8"))


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError("gemini_cli_protocol_" + reason)


def _is_sha256_digest(value: object) -> bool:
    return (
        isinstance(value, str)
        and value.startswith("sha256:")
        and len(value) == 71
        and all(ch in "0123456789abcdef" for ch in value[7:])
    )


def _valid_exact_model(value: object) -> str:
    _require(
        isinstance(value, str)
        and bool(value)
        and not any(ch.isspace() for ch in value)
        and value.casefold() not in FORBIDDEN_MODEL_ALIASES,
        "runtime_identity_missing",
    )
    return str(value)


def _valid_session_id(value: object) -> str:
    _require(
        isinstance(value, str)
        and bool(value.strip())
        and not any(ch.isspace() for ch in value)
        and value.casefold() not in {"none", "null", "unknown", "synthetic"},
        "session_id_missing",
    )
    return str(value)


def requested_reasoning_effort(env: Mapping[str, str] | None = None) -> str | None:
    try:
        return resolve_reasoning_effort(env, default=None, allowed=("low", "high"))
    except ValueError as exc:
        raise ValueError("gemini_cli_protocol_" + str(exc)) from exc


def cli_flavor(executable: str) -> str:
    stem = Path(str(executable).replace("\\", "/")).stem.casefold()
    if stem in {"agy", "antigravity-cli"} or stem.startswith("agy_") or "_agy_" in stem:
        return "agy"
    return "gemini"


def gemini_command(executable: str, model: str, *, has_schema: bool = False) -> list[str]:
    return gemini_command_impl(_M, executable, model, has_schema=has_schema)


def find_gemini_executable(env: Mapping[str, str] | None = None) -> str:
    return find_gemini_executable_impl(_M, env)


def _candidate_user_homes(env: Mapping[str, str] | None = None) -> list[Path]:
    return _candidate_user_homes_impl(_M, env)


def _locate_auth_source_dir(env: Mapping[str, str] | None = None) -> Path | None:
    return _locate_auth_source_dir_impl(_M, env)


def build_isolated_settings(runtime_reasoning_effort: str) -> dict[str, Any]:
    return build_isolated_settings_impl(_M, runtime_reasoning_effort)


def build_system_markdown(system_instruction: str, schema: dict[str, Any] | None) -> bytes:
    return build_system_markdown_impl(_M, system_instruction, schema)


def replay(
    raw: bytes,
    *,
    prompt: str | None = None,
    schema: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    return replay_impl(_M, raw, prompt=prompt, schema=schema)


def _replay(
    raw: bytes,
    *,
    prompt: str | None = None,
    schema: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    return _replay_impl(_M, raw, prompt=prompt, schema=schema)


def _posix_descendant_pids(root_pid: int) -> list[int]:
    return _posix_descendant_pids_impl(_M, root_pid)


def _terminate_child_tree(proc: subprocess.Popen[Any], *, own_session: bool) -> None:
    return _terminate_child_tree_impl(_M, proc, own_session=own_session)


def _cleanup_temp_dir_safely(temp_dir: tempfile.TemporaryDirectory[str]) -> None:
    return _cleanup_temp_dir_safely_impl(_M, temp_dir)


def _copy_oauth_credentials(
    gemini_dot_dir: Path,
    *,
    env: Mapping[str, str] | None = None,
    include_agy: bool = False,
) -> None:
    return _copy_oauth_credentials_impl(_M, gemini_dot_dir, env=env, include_agy=include_agy)


def _build_child_env(
    *,
    gemini_home: Path,
    system_settings_path: Path,
    system_md_path: Path,
    executable: str,
    base_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    return _build_child_env_impl(
        _M,
        gemini_home=gemini_home,
        system_settings_path=system_settings_path,
        system_md_path=system_md_path,
        executable=executable,
        base_env=base_env,
    )


def _is_transient_pre_turn_transport_error(
    exc: BaseException,
    *,
    saw_assistant_output: bool,
) -> bool:
    return _is_transient_pre_turn_transport_error_impl(
        _M,
        exc,
        saw_assistant_output=saw_assistant_output,
    )


def _run_request_once(
    executable: str,
    *,
    prompt: str,
    prompt_bytes: bytes,
    schema: dict[str, Any] | None,
    deadline: float,
    exact_model: str,
    is_agy: bool,
    cmd: list[str],
    settings_bytes: bytes,
    system_md_bytes: bytes,
    system_md_text: str,
    header_record: dict[str, Any],
    journal_path: Path | None,
    source_env: Mapping[str, str],
    attempt_state: dict[str, bool],
) -> tuple[str, dict[str, Any]]:
    """Execute one clean isolated Gemini/Antigravity CLI attempt outside workspace."""
    return _run_request_once_impl(
        _M,
        executable,
        prompt=prompt,
        prompt_bytes=prompt_bytes,
        schema=schema,
        deadline=deadline,
        exact_model=exact_model,
        is_agy=is_agy,
        cmd=cmd,
        settings_bytes=settings_bytes,
        system_md_bytes=system_md_bytes,
        system_md_text=system_md_text,
        header_record=header_record,
        journal_path=journal_path,
        source_env=source_env,
        attempt_state=attempt_state,
    )


def run_request(
    executable: str,
    *,
    prompt: str,
    schema: dict[str, Any] | None,
    timeout_sec: int,
    model: str | None = None,
    system_instruction: str | None = None,
    default_reasoning_effort: str = "high",
    journal_path: Path | None = None,
    root: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Execute one physical zero-tools ephemeral Gemini/Antigravity CLI turn outside workspace."""
    return run_request_impl(
        _M,
        executable,
        prompt=prompt,
        schema=schema,
        timeout_sec=timeout_sec,
        model=model,
        system_instruction=system_instruction,
        default_reasoning_effort=default_reasoning_effort,
        journal_path=journal_path,
        root=root,
        env=env,
    )


run = run_request
