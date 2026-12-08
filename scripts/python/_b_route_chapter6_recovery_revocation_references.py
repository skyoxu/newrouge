"""Chapter6 recovery revocation references."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _extract_binding_revisions(_owner, gate_res: dict[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if not isinstance(gate_res, dict):
        return out
    for row in gate_res.get("binding_refs") or []:
        if not isinstance(row, dict):
            continue
        eid = str(row.get("entity_id") or row.get("path") or "").strip()
        if eid:
            out[eid] = {
                "revision": row.get("revision"),
                "digest": row.get("digest"),
                "path": row.get("path"),
            }
    stage5 = gate_res.get("stage5_summary")
    if isinstance(stage5, dict):
        for prow in stage5.get("plans") or []:
            if isinstance(prow, dict) and prow.get("plan_id"):
                pid = str(prow["plan_id"])
                out.setdefault(pid, {})
                out[pid]["binding_revision"] = prow.get("binding_revision")
                out[pid]["stage"] = prow.get("stage")
    return out


def _read_mvg_recovery_registry_readonly(_owner, root_path: Path) -> tuple[bool, dict[str, Any] | None, str | None]:
    store = _owner.mvg_recovery.store_root(root_path)
    reg_file = store / "registry.json"
    if not reg_file.exists():
        return True, {"schema_version": _owner.mvg_recovery.SCHEMA, "epoch": 0, "entries": [], "revoked": []}, None
    try:
        val = _owner.mvg_recovery.registry(root_path)
        return True, val, _owner._repo_rel(root_path, reg_file)
    except Exception as exc:
        return False, {"error": str(exc)}, _owner._repo_rel(root_path, reg_file)


def _extract_proof_paths(_owner, doc: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for key in ("adoption_proof_refs", "proof_refs", "source_run_refs"):
        val = doc.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    paths.append(item.strip().replace("\\", "/"))
                elif isinstance(item, dict):
                    for pk in ("path", "ref", "run_path", "resume_ref"):
                        pv = item.get(pk)
                        if isinstance(pv, str) and pv.strip():
                            paths.append(pv.strip().replace("\\", "/"))
        elif isinstance(val, dict):
            for pv in val.values():
                if isinstance(pv, str) and pv.strip():
                    paths.append(pv.strip().replace("\\", "/"))
    for key in ("source_run_ref", "run_ref", "adoption_proof_ref"):
        pv = doc.get(key)
        if isinstance(pv, str) and pv.strip():
            paths.append(pv.strip().replace("\\", "/"))
    return paths


def _is_doc_revoked_or_reopened(_owner, doc: dict[str, Any]) -> bool:
    status_val = str(doc.get("status") or "").strip().lower()
    return bool(
        doc.get("revoked") is True
        or doc.get("reopened") is True
        or doc.get("superseded") is True
        or doc.get("epoch_revoked") is True
        or status_val in {"revoked", "reopened", "invalidated"}
    )


def _check_proof_ref_revocation(
    _owner, root_path: Path, proof_rel: str, *, entity_id: str, live_epoch: int,
) -> dict[str, Any] | None:
    rel = proof_rel.strip().replace("\\", "/").lstrip("./")
    if not rel:
        return None
    candidates: list[str] = [rel]
    for prefix in ("logs/ci/capability-planning/", "logs/ci/mvg-planning/"):
        if rel.startswith(prefix):
            rest = rel[len(prefix):]
            run_name = rest.split("/", 1)[0].strip()
            if run_name:
                run_json_rel = f"{prefix}{run_name}/run.json"
                if run_json_rel not in candidates:
                    candidates.append(run_json_rel)
    for cand_rel in candidates:
        cand_path = root_path / cand_rel
        if not cand_path.is_file():
            continue
        pdoc = _owner._safe_read_json(cand_path)
        if not isinstance(pdoc, dict):
            continue
        if _owner._is_doc_revoked_or_reopened(pdoc):
            diag = _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected={"adoption_proof_revoked_or_reopened": False, "return_stage": "3B"},
                actual={
                    "proof_path": cand_rel,
                    "status": pdoc.get("status"),
                    "reopened": pdoc.get("reopened"),
                    "revoked": pdoc.get("revoked"),
                    "superseded": pdoc.get("superseded"),
                    "return_stage": "3B",
                },
                resume_ref=cand_rel,
            )
            return {
                "ok": False,
                "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                "reason": f"adoption_proof_revoked_or_reopened:{cand_rel}",
                "return_stage": "3B",
                "resume_ref": cand_rel,
                "live_epoch": live_epoch,
                "diagnostics": [diag],
            }
    return None
