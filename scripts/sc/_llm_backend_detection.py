"""Inspect installed executables and configured model backends."""

from __future__ import annotations

from pathlib import Path


def _find_gemini_executable(m) -> str:
    override = str(m.os.environ.get("NEWROGUE_GEMINI_BIN") or "").strip()
    if override:
        if m.os.path.isfile(override):
            return override
        found_override = m.shutil.which(override)
        if found_override:
            return found_override
        return ""
    homes: list[str] = []
    env_home = str(m.os.environ.get("HOME") or "").strip()
    if env_home:
        homes.append(env_home)
    if m.os.name == "nt":
        up = str(m.os.environ.get("USERPROFILE") or "").strip()
        if up and up not in homes:
            homes.append(up)
    else:
        try:
            import pwd

            pw_home = pwd.getpwuid(m.os.getuid()).pw_dir
            if pw_home and pw_home not in homes:
                homes.append(pw_home)
        except (ImportError, KeyError, AttributeError, OSError):
            pass
    prefer_agy = any(
        m.os.path.isfile(m.os.path.join(h, ".gemini", "antigravity-cli", "antigravity-oauth-token"))
        for h in homes
    )
    agy_names = ("agy.exe", "agy.cmd", "agy") if m.os.name == "nt" else ("agy",)
    gemini_names = ("gemini.cmd", "gemini") if m.os.name == "nt" else ("gemini", "gemini.cmd")
    ordered_names = (*agy_names, *gemini_names) if prefer_agy else (*gemini_names, *agy_names)
    for name in ordered_names:
        found = m.shutil.which(name)
        if found:
            return found
    for home in homes:
        agy_cands = (
            (
                m.os.path.join(home, "AppData", "Local", "agy", "bin", "agy.exe"),
                m.os.path.join(home, ".local", "bin", "agy.exe"),
            )
            if m.os.name == "nt"
            else (m.os.path.join(home, ".local", "bin", "agy"),)
        )
        gem_cands = (
            (
                m.os.path.join(home, "AppData", "Roaming", "npm", "gemini.cmd"),
                m.os.path.join(home, ".local", "bin", "gemini.cmd"),
            )
            if m.os.name == "nt"
            else (m.os.path.join(home, ".local", "bin", "gemini"),)
        )
        for cand in ((*agy_cands, *gem_cands) if prefer_agy else (*gem_cands, *agy_cands)):
            if m.os.path.isfile(cand):
                return cand
    return ""


def _resolve_gemini_model(m, root: Path | None) -> str:
    env_model = str(m.os.environ.get("SC_GEMINI_MODEL") or m.os.environ.get("GEMINI_MODEL") or "").strip()
    if env_model:
        return env_model
    plane_a = m._load_plane_a_routing(root)
    backends = plane_a.get("backends")
    if isinstance(backends, dict):
        gemini_cfg = backends.get("gemini-cli")
        if isinstance(gemini_cfg, dict):
            cfg_model = str(gemini_cfg.get("model") or "").strip()
            if cfg_model:
                return cfg_model
    return "gemini-4-carbon-high"


def inspect_llm_backend(m, backend: str | None, *, root: Path | None) -> dict[str, object]:
    backend_name = m.resolve_llm_backend(backend, root=root)
    payload: dict[str, object] = {
        "backend": backend_name,
        "available": False,
        "blocking_errors": [],
    }
    if backend_name == "codex-cli":
        executable = m.shutil.which("codex")
        payload["executable"] = executable or ""
        if not executable:
            payload["blocking_errors"] = ["codex executable not found in PATH"]
            return payload
        payload["available"] = True
        return payload

    if backend_name == "gemini-cli":
        executable = m._find_gemini_executable()
        model = m._resolve_gemini_model(root)
        payload["executable"] = executable or ""
        payload["model"] = model
        if not executable:
            payload["blocking_errors"] = ["gemini executable not found in PATH"]
            return payload
        payload["available"] = True
        return payload

    if backend_name == "agy-subagent":
        blocking_errors: list[str] = []
        bridge_cmd = str(
            m.os.environ.get("SC_AGY_SUBAGENT_CMD")
            or m.os.environ.get("NEWROGUE_AGY_SUBAGENT_CMD")
            or ""
        ).strip()
        payload["isolation_scope"] = "host_subagent_with_read_tools"
        payload["plane_b_forbidden"] = True
        payload["bridge_command_configured"] = bool(bridge_cmd)
        if m._in_plane_b_context():
            blocking_errors.append("agy-subagent backend is forbidden on Plane B")
        if not bridge_cmd:
            blocking_errors.append("SC_AGY_SUBAGENT_CMD is not configured for host subagent dispatch")
        payload["blocking_errors"] = blocking_errors
        payload["available"] = len(blocking_errors) == 0
        return payload

    if backend_name == "openai-api":
        module_spec = m.importlib.util.find_spec("openai")
        api_key = str(m.os.environ.get("OPENAI_API_KEY") or "").strip()
        blocking_errors = []
        payload["python_module"] = "openai"
        payload["python_module_found"] = bool(module_spec)
        payload["api_key_env"] = "OPENAI_API_KEY"
        payload["api_key_present"] = bool(api_key)
        if module_spec is None:
            blocking_errors.append("python package 'openai' is not installed")
        if not api_key:
            blocking_errors.append("OPENAI_API_KEY is not set")
        payload["blocking_errors"] = blocking_errors
        payload["available"] = len(blocking_errors) == 0
        return payload

    if backend_name == "gemini-api":
        api_key = str(
            m.os.environ.get("GEMINI_API_KEY") or m.os.environ.get("GOOGLE_API_KEY") or ""
        ).strip()
        model = m._resolve_gemini_model(root)
        blocking_errors = []
        payload["api_key_env"] = "GEMINI_API_KEY"
        payload["api_key_present"] = bool(api_key)
        payload["model"] = model
        payload["opt_in_only"] = True
        if not api_key:
            blocking_errors.append("GEMINI_API_KEY is not set")
        payload["blocking_errors"] = blocking_errors
        payload["available"] = len(blocking_errors) == 0
        return payload

    payload["blocking_errors"] = [f"unsupported llm backend: {backend_name}"]
    return payload
