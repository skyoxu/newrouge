"""Read scoped UI evidence and inspect bound test integrity."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _inspect_test_file_integrity(m, root_path: Path, rel_path: str) -> dict[str, Any]:
    target, canon, path_err = m._resolve_contained_path(
        root_path, rel_path, label="test_path", entity_id=rel_path
    )
    if path_err is not None or target is None or canon is None:
        return {"exists": False, "path": str(rel_path), "sha256": None, "status": "unsafe", "reason": "unsafe_test_path"}
    if not target.is_file():
        return {"exists": False, "path": canon, "sha256": None, "status": "missing", "reason": "test_file_missing"}
    raw = target.read_bytes()
    digest = m.codec.raw_digest(raw)
    text = raw.decode("utf-8", errors="replace")
    is_cs = canon.lower().endswith(".cs")
    stripped = m._strip_comments(text, is_cs=is_cs, mask_strings=False)
    if not stripped.strip():
        return {"exists": True, "path": canon, "sha256": digest, "status": "empty", "reason": "empty_test_file"}
    for pat in m._TEST_SKIP_PATTERNS:
        if pat.search(stripped):
            return {"exists": True, "path": canon, "sha256": digest, "status": "skipped", "reason": "skipped_test_attribute"}
    if is_cs and not m._CS_TEST_ATTR_RE.search(stripped):
        return {"exists": True, "path": canon, "sha256": digest, "status": "empty", "reason": "no_test_methods_found"}
    if canon.lower().endswith(".gd") and not m._GD_TEST_FUNC_RE.search(stripped):
        return {"exists": True, "path": canon, "sha256": digest, "status": "empty", "reason": "no_gd_test_functions_found"}
    return {"exists": True, "path": canon, "sha256": digest, "status": "valid", "reason": "ok"}


def _collect_ui_evidence_records(
    m,
    root_path: Path,
    *,
    target_tids: set[int],
    evidence_dir: str | Path | None,
    ui_evidence_arg: dict[str, Any] | list[Any] | str | Path | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read-only collection of Chapter 6 / runtime UI evidence records with strict containment & reparse checks."""
    records_out: list[dict[str, Any]] = []
    diags: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    root_resolved = root_path.resolve()

    if ui_evidence_arg is not None:
        parsed, rel, err = m._safe_load_json_arg(
            root_path, ui_evidence_arg, label="ui_evidence", entity_id="ui_evidence"
        )
        if err is not None:
            diags.append(err)
        else:
            if rel:
                seen_files.add(rel)
            src_digest = m._file_raw_digest(root_path, rel) if rel else m.codec.canonical_digest(parsed)
            _ingest_evidence_payload(m, records_out, parsed, rel or "inline:ui_evidence", src_digest)

    for base in _evidence_scan_dirs(m, root_path, root_resolved, evidence_dir, diags):
        _scan_ui_evidence(m, base, root_resolved, target_tids, seen_files, records_out)
    return records_out, diags


def _ingest_evidence_payload(
    m,
    records_out: list[dict[str, Any]], payload: Any, source_rel: str | None, source_digest: str | None,
) -> None:
    if isinstance(payload, list):
        entries = payload
    elif not isinstance(payload, dict):
        return
    elif isinstance(payload.get("evidence"), list):
        entries = payload["evidence"]
    elif isinstance(payload.get("ui_evidence"), list):
        entries = payload["ui_evidence"]
    elif any(k in payload for k in ("test_path", "evidence_kind", "input_set_digest", "real_engine_input")):
        entries = [payload]
    else:
        return
    for entry in entries:
        if isinstance(entry, dict):
            item = m.deepcopy(entry)
            item.setdefault("_source_path", source_rel)
            item.setdefault("_source_digest", source_digest)
            records_out.append(item)


def _evidence_scan_dirs(
    m,
    root_path: Path, root_resolved: Path, evidence_dir: str | Path | None, diags: list[dict[str, Any]],
) -> list[Path]:
    scan_dirs: list[Path] = []
    if evidence_dir is not None and str(evidence_dir).strip():
        target, rel_dir, err = m._resolve_contained_path(
            root_path, evidence_dir, label="evidence_dir", entity_id="evidence_dir"
        )
        if err is not None:
            diags.append(err)
        elif target is not None:
            if not m.os.path.lexists(target):
                diags.append(
                    m._diag(
                        m.codec.ReasonCode.FILE_NOT_FOUND,
                        stage=m.codec.Stage.PATH,
                        entity_id="evidence_dir",
                        expected="existing repository-contained evidence directory",
                        actual={"path": rel_dir, "exists": False},
                        resume_ref=rel_dir,
                    )
                )
            elif not target.is_dir():
                diags.append(
                    m._diag(
                        m.codec.ReasonCode.INVALID_ARGUMENT,
                        stage=m.codec.Stage.PATH,
                        entity_id="evidence_dir",
                        expected="directory path for --evidence-dir",
                        actual={"path": rel_dir, "is_dir": False},
                        resume_ref=rel_dir,
                    )
                )
            else:
                try:
                    m._check_ancestors_no_reparse(root_resolved, target)
                    scan_dirs.append(target)
                except (m.codec.CodecError, ValueError, OSError) as exc:
                    diags.append(
                        m._diag(
                            m.codec.ReasonCode.UNSAFE_PATH,
                            stage=m.codec.Stage.PATH,
                            entity_id="evidence_dir",
                            expected="non-reparse directory for --evidence-dir",
                            actual={"path": rel_dir, "error": f"{type(exc).__name__}: {exc}"},
                            resume_ref=rel_dir,
                        )
                    )
    else:
        logs_ci = root_resolved / "logs" / "ci"
        if logs_ci.is_dir():
            try:
                m._check_ancestors_no_reparse(root_resolved, logs_ci)
                scan_dirs.append(logs_ci)
            except (m.codec.CodecError, ValueError, OSError):
                pass
    return scan_dirs


def _scan_ui_evidence(
    m,
    base: Path, root_resolved: Path, target_tids: set[int], seen_files: set[str], records_out: list[dict[str, Any]],
) -> None:
    patterns = (
        "**/chapter6-ui-evidence*.json",
        "**/ui-evidence*.json",
        "project-health-knowledge/runtime/task-*.json",
        "*/sc-review-pipeline-task-*/ui-evidence.json",
        "*/sc-review-pipeline-task-*/gdunit-summary.json",
    )
    for pat in patterns:
        for fpath in sorted(base.glob(pat)):
            if not fpath.is_file():
                continue
            try:
                m._check_ancestors_no_reparse(root_resolved, fpath)
                canon_target, rel, cerr = m._resolve_contained_path(
                    root_resolved, fpath, label="scanned_evidence", entity_id="evidence_dir"
                )
                if cerr is not None or canon_target is None or rel is None:
                    continue
            except (m.codec.CodecError, ValueError, OSError):
                continue
            if rel in seen_files:
                continue
            seen_files.add(rel)
            try:
                raw = canon_target.read_bytes()
                parsed = m.codec.strict_json_loads(raw)
            except (m.codec.CodecError, OSError):
                continue
            if isinstance(parsed, dict) and target_tids:
                tid_val = parsed.get("task_id")
                if tid_val is not None and not isinstance(tid_val, bool):
                    try:
                        if int(tid_val) not in target_tids:
                            continue
                    except (TypeError, ValueError):
                        pass
            _ingest_evidence_payload(m, records_out, parsed, rel, m.codec.raw_digest(raw))
