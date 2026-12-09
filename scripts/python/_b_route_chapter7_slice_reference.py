"""Resolve repository-contained evidence and construct report items."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_ancestors_no_reparse(m, root_resolved: Path, target: Path) -> None:
    rel = target.relative_to(root_resolved)
    cur = root_resolved
    for part in rel.parts:
        cur = cur / part
        if m.os.path.lexists(cur):
            m.inventory.no_reparse(cur)


def _resolve_contained_path(m, root_path: Path, raw_path: str | Path, *, label: str, entity_id: str | None) -> tuple[Path | None, str | None, dict[str, Any] | None]:
    text = str(raw_path or "").strip()
    if not text:
        return None, None, None
    root_resolved = root_path.resolve()
    cand = Path(text)
    try:
        if cand.is_absolute():
            for ancestor in reversed((cand, *cand.parents)):
                if m.os.path.lexists(ancestor):
                    m.inventory.no_reparse(ancestor)
            resolved = cand.resolve()
            rel = resolved.relative_to(root_resolved).as_posix()
            target = m.inventory.safe_input(root_resolved, rel, allow_logs=True)
            m._check_ancestors_no_reparse(root_resolved, target)
        else:
            norm = m._norm_rel(text)
            target = m.inventory.safe_input(root_resolved, norm, allow_logs=True)
            m._check_ancestors_no_reparse(root_resolved, target)
            rel = target.relative_to(root_resolved).as_posix()
        return target, rel, None
    except (m.codec.CodecError, ValueError, OSError) as exc:
        diag = m._diag(
            m.codec.ReasonCode.UNSAFE_PATH,
            stage=m.codec.Stage.PATH,
            entity_id=entity_id,
            expected=f"safe repository-contained path for {label}",
            actual={"path": text, "error": f"{type(exc).__name__}: {exc}"},
            resume_ref=text,
        )
        return None, text, diag


def _safe_load_json_arg(
    m,
    root_path: Path,
    raw_arg: dict[str, Any] | list[Any] | str | Path | None,
    *,
    label: str,
    entity_id: str | None,
) -> tuple[Any, str | None, dict[str, Any] | None]:
    if raw_arg is None:
        return None, None, None
    if isinstance(raw_arg, (dict, list)):
        return m.deepcopy(raw_arg), None, None
    text = str(raw_arg).strip()
    if not text:
        return None, None, None
    target, rel, path_err = m._resolve_contained_path(
        root_path, text, label=label, entity_id=entity_id
    )
    if path_err is not None or target is None:
        return None, rel, path_err
    if not m.os.path.lexists(target):
        return (
            None,
            rel,
            m._diag(
                m.codec.ReasonCode.FILE_NOT_FOUND,
                stage=m.codec.Stage.PATH,
                entity_id=entity_id,
                expected=f"existing JSON file for {label}",
                actual={"path": rel, "exists": False},
                resume_ref=rel,
            ),
        )
    try:
        m.inventory.no_reparse(target)
        if not target.is_file():
            raise ValueError("not a regular file")
        parsed = m.codec.strict_json_loads(target.read_bytes())
        return parsed, rel, None
    except (m.codec.CodecError, OSError, ValueError) as exc:
        rc = (
            exc.diagnostic.reason_code
            if isinstance(exc, m.codec.CodecError)
            else m.codec.ReasonCode.INVALID_JSON
        )
        return (
            None,
            rel,
            m._diag(
                rc,
                stage=m.codec.Stage.DECODE,
                entity_id=entity_id,
                expected=f"valid JSON for {label}",
                actual={"path": rel, "error": f"{type(exc).__name__}: {exc}"},
                resume_ref=rel,
            ),
        )


def _file_raw_digest(m, root_path: Path, rel_path: str) -> str | None:
    norm = m._norm_rel(rel_path)
    if not norm:
        return None
    target, _rel, err = m._resolve_contained_path(root_path, norm, label="digest_ref", entity_id=norm)
    if err is not None or target is None:
        return None
    try:
        if not target.is_file():
            return None
        m.inventory.no_reparse(target)
        return m.codec.raw_digest(target.read_bytes())
    except (m.codec.CodecError, OSError, ValueError):
        return None


def _evidence_ref(m, root_path: Path, rel_path: str | None, *, fallback_digest: str | None) -> dict[str, Any] | None:
    if not rel_path:
        return None
    norm = m._norm_rel(rel_path)
    digest = m._file_raw_digest(root_path, norm) or fallback_digest
    return {"path": norm, "raw_digest": digest}


def _declaring_evidence_ref(m, root_path: Path, candidates: list[str | None], *, fallback_digest: str | None) -> dict[str, Any]:
    """Resolve a guaranteed non-null {path, raw_digest} pointing to the live declaring binding/manifest/plan."""
    first_nonempty: str | None = None
    for cand in candidates:
        if not cand:
            continue
        norm = m._norm_rel(cand)
        if not norm:
            continue
        if first_nonempty is None:
            first_nonempty = norm
        digest = m._file_raw_digest(root_path, norm)
        if digest:
            return {"path": norm, "raw_digest": digest}
    chosen = first_nonempty or m.records.CATALOG_PATH
    return {
        "path": chosen,
        "raw_digest": fallback_digest or m.codec.canonical_digest({"declaring_ref": chosen}),
    }


def _make_item(
    m,
    *,
    item_id: str,
    category: str,
    status: str,
    binding_ref: str | None,
    task_id: int | None,
    flow_id: str | None,
    evidence_ref: dict[str, Any] | None,
    summary: str,
    details: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "item_id": item_id,
        "category": category,
        "status": status,
        "binding_ref": binding_ref,
        "task_id": task_id,
        "flow_id": flow_id,
        "evidence_ref": evidence_ref,
        "summary": summary,
        "details": m.deepcopy(details or {}),
    }
