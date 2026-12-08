"""Entrypoint parity journal lookup."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _find_hashed_operation(_owner, root_path, op_id_clean):
    try:
        hashed_op_rel = _owner.journal._operation_ref(op_id_clean)
        hashed_dir_rel = hashed_op_rel.rsplit("/", 1)[0]
        for primary_rel, kind in (
            (hashed_op_rel, "hashed_b_route_op"),
            (f"{hashed_dir_rel}/public-sync-journal.json", "hashed_public_sync"),
            (f"{hashed_dir_rel}/commit.json", "hashed_commit_intent"),
        ):
            p = _owner.inventory.safe_input(root_path, primary_rel, allow_logs=True)
            if p.is_file():
                doc = _owner._safe_read_json(p)
                commit_doc = _owner._safe_read_json(root_path / f"{hashed_dir_rel}/commit.json")
                pub_sync_doc = _owner._safe_read_json(root_path / f"{hashed_dir_rel}/public-sync-journal.json")
                commit_pending_exists = (root_path / f"{hashed_dir_rel}/commit.pending.json").exists()
                pub_pending_exists = (root_path / f"{hashed_dir_rel}/public-sync.pending.json").exists()
                receipt_exists = (root_path / f"docs/planning/b-route/commits/{op_id_clean}.json").is_file()
                extra_targets: list[dict[str, Any]] = []
                for aux in (doc, commit_doc, pub_sync_doc):
                    if isinstance(aux, dict):
                        frozen = aux.get("frozen") if isinstance(aux.get("frozen"), dict) else {}
                        if isinstance(frozen.get("targets"), list):
                            extra_targets.extend(r for r in frozen["targets"] if isinstance(r, dict))
                        for k in ("targets", "writes", "files", "entries"):
                            if isinstance(aux.get(k), list):
                                extra_targets.extend(r for r in aux[k] if isinstance(r, dict))
                derived_state = ""
                if commit_pending_exists or pub_pending_exists:
                    derived_state = "in_progress"
                elif isinstance(commit_doc, dict) and commit_doc.get("phase") == "complete":
                    derived_state = "completed"
                elif receipt_exists:
                    derived_state = "completed"
                elif isinstance(commit_doc, dict) and commit_doc.get("phase"):
                    derived_state = str(commit_doc["phase"]).strip().lower()
                elif isinstance(doc, dict):
                    derived_state = str(doc.get("state") or doc.get("status") or "").strip().lower()
                if not derived_state:
                    derived_state = "prepared"
                return {
                    "path": p,
                    "doc": doc,
                    "kind": kind,
                    "derived_state": derived_state,
                    "commit_doc": commit_doc,
                    "extra_targets": extra_targets,
                }
    except (_owner.codec.CodecError, ValueError, OSError):
        pass
    return None


def _find_cap_pending_operation(_owner, root_path, op_id_clean):
    try:
        cap_p = _owner.inventory.safe_input(root_path, _owner.op_scope.CAP_PENDING, allow_logs=False)
        if cap_p.is_file():
            cap_doc = _owner._safe_read_json(cap_p)
            if op_id_clean == "capability-apply.pending" or (
                isinstance(cap_doc, dict) and str(cap_doc.get("run_id") or "") == op_id_clean
            ):
                j_rel = cap_doc.get("journal_path") if isinstance(cap_doc, dict) else None
                if isinstance(j_rel, str) and j_rel.strip():
                    jp = _owner.inventory.safe_input(root_path, _owner._norm_rel(j_rel), allow_logs=True)
                    if jp.is_file():
                        jdoc = _owner._safe_read_json(jp)
                        return {
                            "path": jp,
                            "doc": jdoc,
                            "kind": "legacy_planning_journal",
                            "derived_state": "pending",
                            "extra_targets": list((jdoc or {}).get("entries") or []),
                        }
                return {
                    "path": cap_p,
                    "doc": cap_doc,
                    "kind": "cap_pending_marker",
                    "derived_state": "pending",
                    "extra_targets": [],
                }
    except (_owner.codec.CodecError, ValueError, OSError):
        pass
    return None


def _find_explicit_operation(_owner, root_path, op_id_clean):
    candidates = [
        (f"logs/ci/capability-planning/{op_id_clean}/apply-journal.json", "legacy_planning_journal"),
        (f"logs/ci/mvg-planning/{op_id_clean}/apply-journal.json", "legacy_planning_journal"),
        (f"logs/ci/b-route-operations/{op_id_clean}/apply-journal.json", "explicit_journal"),
        (f"logs/ci/b-route-operations/{op_id_clean}/public-sync-journal.json", "explicit_journal"),
        (f"logs/ci/b-route-operations/{op_id_clean}/operation.json", "explicit_journal"),
        (f"logs/ci/b-route-chapter4-binding/{op_id_clean}/public-sync-journal.json", "explicit_journal"),
        (f"logs/ci/b-route-stage5-obligations/{op_id_clean}/public-sync-journal.json", "explicit_journal"),
    ]
    for rel, kind in candidates:
        try:
            path = _owner.inventory.safe_input(root_path, rel, allow_logs=True)
        except (_owner.codec.CodecError, ValueError, OSError):
            continue
        if path.is_file():
            doc = _owner._safe_read_json(path)
            st = str((doc or {}).get("state") or (doc or {}).get("status") or "").strip().lower()
            extra: list[dict[str, Any]] = []
            if isinstance(doc, dict):
                frozen = doc.get("frozen") if isinstance(doc.get("frozen"), dict) else {}
                if isinstance(frozen.get("targets"), list):
                    extra.extend(r for r in frozen["targets"] if isinstance(r, dict))
                for k in ("targets", "writes", "files", "entries"):
                    if isinstance(doc.get(k), list):
                        extra.extend(r for r in doc[k] if isinstance(r, dict))
            return {"path": path, "doc": doc, "kind": kind, "derived_state": st, "extra_targets": extra}
    return None


def _find_operation_journal(_owner, root_path: Path, operation_id: str) -> dict[str, Any]:
    """Locate hashed B-route operations, top-level legacy apply journals, CAP_PENDING, or explicit journals."""
    op_id_clean = str(operation_id or "").strip()
    if not op_id_clean:
        return {"path": None, "doc": None, "kind": None, "extra_targets": []}

    found = _find_hashed_operation(_owner, root_path, op_id_clean)
    if found is not None:
        return found
    found = _find_cap_pending_operation(_owner, root_path, op_id_clean)
    if found is not None:
        return found
    found = _find_explicit_operation(_owner, root_path, op_id_clean)
    if found is not None:
        return found

    return {"path": None, "doc": None, "kind": None, "extra_targets": []}
