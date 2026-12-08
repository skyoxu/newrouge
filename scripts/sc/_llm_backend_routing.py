"""Resolve configured Plane A model routing and restrictions."""

from __future__ import annotations

from pathlib import Path


def _default_repo_root(m) -> str:
    return m._MODULE_REPO_ROOT


def _load_plane_a_routing(m, root: Path | str | None) -> dict[str, object]:
    override = str(m.os.environ.get("NEWROGUE_LLM_ROUTING_PATH") or "").strip()
    candidates: list[str] = []
    if override:
        candidates.append(override)
    else:
        if root is not None:
            candidates.append(m.os.path.join(str(root), m.ROUTING_REL_PATH))
        candidates.append(m.os.path.join(m._default_repo_root(), m.ROUTING_REL_PATH))
    for candidate in candidates:
        if not m.os.path.isfile(candidate):
            continue
        try:
            with open(candidate, "r", encoding="utf-8") as handle:
                payload = m.codec.strict_json_loads(handle.read())
        except (OSError, m.codec.CodecError):
            continue
        if isinstance(payload, dict) and payload.get("schema_version") == m.ROUTING_SCHEMA:
            plane_a = payload.get("plane_a")
            if isinstance(plane_a, dict):
                return plane_a
    return {}


def _in_plane_b_context(m) -> bool:
    plane = str(m.os.environ.get("NEWROGUE_EXECUTION_PLANE") or "").strip().lower()
    flag = str(m.os.environ.get("SC_PLANE_B_CONTEXT") or "").strip().lower()
    return plane in {"plane_b", "b"} or flag in {"1", "true", "yes"}


def is_plane_b_forbidden_backend(m, backend: str | None, *, root: Path | str | None) -> bool:
    backend_name = m.resolve_llm_backend(backend, root=root)
    if backend_name == "agy-subagent":
        return True
    plane_a = m._load_plane_a_routing(root)
    backends = plane_a.get("backends")
    if isinstance(backends, dict):
        cfg = backends.get(backend_name)
        if isinstance(cfg, dict) and cfg.get("plane_b_forbidden") is True:
            return True
    return False


def resolve_llm_backend(m, raw: str | None, *, root: Path | str | None) -> str:
    explicit = str(
        raw
        or m.os.environ.get("SC_LLM_BACKEND")
        or m.os.environ.get("NEWROGUE_PLANE_A_BACKEND")
        or ""
    ).strip().lower()
    if explicit:
        return explicit
    plane_a = m._load_plane_a_routing(root)
    governed_default = str(plane_a.get("default_backend") or "").strip().lower()
    if governed_default in m.KNOWN_LLM_BACKENDS:
        return governed_default
    return "codex-cli"
