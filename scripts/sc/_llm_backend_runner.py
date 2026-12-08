"""Route model invocation to the configured execution mechanism."""

from __future__ import annotations

from pathlib import Path


def run_llm_exec(
    m,
    *,
    backend: str,
    root: Path,
    prompt: str,
    output_last_message: Path,
    timeout_sec: int,
    codex_configs: list[str] | None,
    output_schema: Path | None,
) -> tuple[int, str, list[str]]:
    backend_name = m.resolve_llm_backend(backend, root=root)
    if m.is_plane_b_forbidden_backend(backend_name, root=root) and m._in_plane_b_context():
        return 2, f"{backend_name} backend is forbidden on Plane B\n", [backend_name]


    if backend_name == "openai-api":
        return m._openai_api.run(m, backend_name, root, prompt, output_last_message, timeout_sec,
                               codex_configs, output_schema)
    if backend_name == "gemini-api":
        return m._gemini_api.run(m, backend_name, root, prompt, output_last_message, timeout_sec, output_schema)
    if backend_name == "agy-subagent":
        return m._subagent.run(m, backend_name, root, prompt, output_last_message, timeout_sec, output_schema)
    if backend_name == "gemini-cli":
        return m._gemini_cli.run(m, backend_name, root, prompt, output_last_message, timeout_sec, output_schema)
    if backend_name != "codex-cli":
        return 2, f"unsupported llm backend: {backend_name}\n", [backend_name]
    return m._codex_cli.run(m, root, prompt, output_last_message, timeout_sec, codex_configs, output_schema)
