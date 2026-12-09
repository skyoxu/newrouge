#!/usr/bin/env python3
"""
Internal LLM backend seam for Plane A sc scripts.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

if __package__:
    from . import _llm_backend_routing as _routing
    from . import _llm_backend_detection as _detection
    from . import _llm_backend_parsing as _parsing
    from . import _llm_backend_process as _process
    from . import _llm_backend_runner as _runner
    from . import _llm_backend_openai_api as _openai_api
    from . import _llm_backend_gemini_api as _gemini_api
    from . import _llm_backend_gemini_cli as _gemini_cli
    from . import _llm_backend_subagent as _subagent
    from . import _llm_backend_codex_cli as _codex_cli
else:
    import _llm_backend_routing as _routing
    import _llm_backend_detection as _detection
    import _llm_backend_parsing as _parsing
    import _llm_backend_process as _process
    import _llm_backend_runner as _runner
    import _llm_backend_openai_api as _openai_api
    import _llm_backend_gemini_api as _gemini_api
    import _llm_backend_gemini_cli as _gemini_cli
    import _llm_backend_subagent as _subagent
    import _llm_backend_codex_cli as _codex_cli

_PYTHON_ROOT = str(Path(__file__).resolve().parents[1] / "python")
if _PYTHON_ROOT not in sys.path:
    sys.path.insert(0, _PYTHON_ROOT)

from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())

KNOWN_LLM_BACKENDS = (
    "codex-cli",
    "gemini-cli",
    "agy-subagent",
    "openai-api",
    "gemini-api",
)

ROUTING_SCHEMA = "newrouge.llm-routing.v1"
ROUTING_REL_PATH = "docs/workflows/llm-routing.json"

_SC_SCRUBBED_GEMINI_ENV_KEYS = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GOOGLE_GENAI_USE_GCA",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GEMINI_CLI_SYSTEM_DEFAULTS_PATH",
)


_MODULE_REPO_ROOT = str(Path(__file__).resolve().parents[2])


def _default_repo_root() -> str:
    return _routing._default_repo_root(_M)


def _load_plane_a_routing(root: Path | str | None = None) -> dict[str, object]:
    return _routing._load_plane_a_routing(_M, root)


def _in_plane_b_context() -> bool:
    return _routing._in_plane_b_context(_M)


def is_plane_b_forbidden_backend(
    backend: str | None, *, root: Path | str | None = None
) -> bool:
    return _routing.is_plane_b_forbidden_backend(_M, backend, root=root)


def resolve_llm_backend(raw: str | None, *, root: Path | str | None = None) -> str:
    return _routing.resolve_llm_backend(_M, raw, root=root)


def _find_gemini_executable() -> str:
    return _detection._find_gemini_executable(_M)


def _resolve_gemini_model(root: Path | None = None) -> str:
    return _detection._resolve_gemini_model(_M, root)


def inspect_llm_backend(backend: str | None, *, root: Path | None = None) -> dict[str, object]:
    return _detection.inspect_llm_backend(_M, backend, root=root)


def _extract_reasoning_effort(codex_configs: list[str] | None) -> str:
    return _parsing._extract_reasoning_effort(_M, codex_configs)


def _resolve_openai_model() -> str:
    return _parsing._resolve_openai_model(_M)


def _extract_response_output_text(response: object) -> str:
    return _parsing._extract_response_output_text(_M, response)


def _strip_markdown_fence(text: str) -> str:
    return _parsing._strip_markdown_fence(_M, text)


def _extract_gemini_cli_text(raw_stdout: str) -> str:
    return _parsing._extract_gemini_cli_text(_M, raw_stdout)


def _is_paid_api_allowed() -> bool:
    return _parsing._is_paid_api_allowed(_M)


def _cleanup_sc_temp_dir(temp_dir: tempfile.TemporaryDirectory[str]) -> None:
    return _process._cleanup_sc_temp_dir(_M, temp_dir)


def _kill_timed_out_proc(proc: subprocess.Popen[str]) -> None:
    return _process._kill_timed_out_proc(_M, proc)


def run_llm_exec(
    *,
    backend: str,
    root: Path,
    prompt: str,
    output_last_message: Path,
    timeout_sec: int,
    codex_configs: list[str] | None = None,
    output_schema: Path | None = None,
) -> tuple[int, str, list[str]]:
    return _runner.run_llm_exec(
        _M, backend=backend, root=root, prompt=prompt, output_last_message=output_last_message, timeout_sec=timeout_sec, codex_configs=codex_configs, output_schema=output_schema,
    )
