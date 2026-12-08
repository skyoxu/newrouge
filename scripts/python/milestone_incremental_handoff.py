#!/usr/bin/env python3
"""Validate reviewed milestone change plans and build task-local Chapter 5/6 handoffs."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from _planning_skill_common import normalized_file_sha

import _milestone_incremental_handoff_inputs as _inputs
import _milestone_incremental_handoff_plan as _plan
import _milestone_incremental_handoff_handoff as _handoff
import _milestone_incremental_handoff_regressions as _regressions
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())

CHANGE_PLAN_SCHEMA = "newrouge.milestone-change-plan.v1"
HANDOFF_SCHEMA = "newrouge.milestone-task-handoff.v1"
ACTIONS = {"new", "extend", "reuse", "replace", "retire", "unresolved"}


def _load(path: Path) -> Any:
    return codec.strict_json_loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _canonical_sha(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _file_sha(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _task_index(root: Path) -> dict[str, dict[str, Any]]:
    return _inputs._task_index(_M, root)


def _task_ids(root: Path) -> set[str]:
    return _inputs._task_ids(_M, root)


def _task_rows(root: Path) -> list[dict[str, Any]]:
    return _inputs._task_rows(_M, root)


def _canonical_task_id(index: dict[str, dict[str, Any]], value: Any) -> str:
    return _inputs._canonical_task_id(_M, index, value)


def _required_old_regressions(manifest_path: Path | None, impacted_tasks: set[str], index: dict[str, dict[str, Any]]) -> set[str]:
    return _inputs._required_old_regressions(_M, manifest_path, impacted_tasks, index)


def _active_requirements(root: Path) -> set[str]:
    return _inputs._active_requirements(_M, root)


def _requirements_by_block(root: Path) -> dict[str, set[str]]:
    return _inputs._requirements_by_block(_M, root)


def validate_change_plan(root: Path, payload: dict[str, Any]) -> list[str]:
    return _plan.validate_change_plan(_M, root, payload)


def build_task_handoff(
    root: Path,
    *,
    plan_path: Path,
    task_id: str,
    readiness_path: Path,
    verification_scope_path: Path | None = None,
) -> dict[str, Any]:
    return _handoff.build_task_handoff(
        _M, root, plan_path=plan_path, task_id=task_id, readiness_path=readiness_path, verification_scope_path=verification_scope_path,
    )


def _attach_verification_scope(root, handoff, verification_scope_path):
    import _b_route_verification_scope as vs
    scope_rel = verification_scope_path.resolve().relative_to(root.resolve()).as_posix()
    val = vs.validate_verification_scope(root, scope_rel)
    if not val.get("ok"):
        raise ValueError(f"invalid B-route VerificationScope: {val.get('reason_code')}")
    reval = vs.revalidate_verification_scope(root, scope_rel)
    if not reval.get("ok") or not reval.get("valid"):
        raise ValueError(f"stale B-route VerificationScope: {reval.get('status')}")
    scope_doc = _load(verification_scope_path)
    obligations = [o for o in (scope_doc.get("obligations") or []) if isinstance(o, dict)]
    handoff["b_route_verification_scope"] = {
        "scope_path": scope_rel,
        "scope_sha256": _file_sha(verification_scope_path),
        "scope_id": scope_doc.get("scope_id"),
        "input_set_digest": scope_doc.get("input_set_digest"),
        "existing_required_obligations": sorted(
            o["obligation_id"] for o in obligations if o.get("tier") == "existing_required"
        ),
        "current_new_obligations": sorted(
            o["obligation_id"] for o in obligations if o.get("tier") == "current_new"
        ),
        "out_of_scope_future_obligations": sorted(
            o["obligation_id"] for o in obligations if o.get("tier") == "out_of_scope_future"
        ),
        "out_of_scope_future_flows": sorted({
            str(fc.get("flow_id"))
            for fc in (scope_doc.get("flow_classifications") or [])
            if isinstance(fc, dict) and fc.get("flow_id") and (
                fc.get("classification") == "out_of_scope_future"
                or (
                    fc.get("has_out_of_scope_future") is True
                    and not fc.get("in_current_delivery_scope")
                    and not fc.get("has_existing_required")
                    and not fc.get("has_current_new")
                )
            )
        }),
        "governed_delta_refs": list((scope_doc.get("authority_refs") or {}).get("governed_delta_refs") or []),
    }



def validate_task_handoff(root: Path, path: Path, task_id: str) -> tuple[bool, str, dict[str, Any]]:
    if not path.is_file():
        return False, "milestone_handoff_missing", {}
    try:
        payload = _load(path)
    except (OSError, UnicodeDecodeError, codec.CodecError):
        return False, "milestone_handoff_invalid_json", {}
    if not isinstance(payload, dict) or payload.get("schema_version") != HANDOFF_SCHEMA:
        return False, "milestone_handoff_invalid_schema", {}
    if str(payload.get("task_id") or "") != str(task_id):
        return False, "milestone_handoff_task_mismatch", {}
    import _b_route_inventory as inventory

    for path_key, sha_key in (
        ("change_plan_path", "change_plan_sha256"),
        ("chapter5_readiness_path", "chapter5_readiness_sha256"),
    ):
        rel = str(payload.get(path_key) or "").strip()
        if not rel:
            return False, f"milestone_handoff_missing_{path_key}", {}
        try:
            target = inventory.safe_input(root.resolve(), rel, allow_logs=True).resolve()
            target.relative_to(root.resolve())
        except ValueError:
            return False, "milestone_handoff_path_escape", {}
        hash_file = normalized_file_sha if path_key == "change_plan_path" else _file_sha
        if not target.is_file() or hash_file(target) != str(payload.get(sha_key) or ""):
            return False, f"milestone_handoff_stale_{path_key}", {}
    plan = _load(root / str(payload["change_plan_path"]))
    readiness = _load(root / str(payload["chapter5_readiness_path"]))
    if not isinstance(plan, dict) or validate_change_plan(root, plan):
        return False, "milestone_handoff_invalid_change_plan", {}
    if not isinstance(readiness, dict) or readiness.get("schema_version") != "newrouge.chapter5-readiness.v1" or str(readiness.get("task_id") or "") != str(task_id):
        return False, "milestone_handoff_invalid_readiness", {}
    if not bool(readiness.get("closure_allowed")):
        return False, "milestone_handoff_readiness_not_closable", {}
    if readiness.get("input_fingerprint") != payload.get("chapter5_input_fingerprint"):
        return False, "milestone_handoff_readiness_fingerprint_drift", {}
    scope_path_obj: Path | None = None
    b_scope_meta = payload.get("b_route_verification_scope")
    if b_scope_meta is not None:
        if not isinstance(b_scope_meta, dict):
            return False, "milestone_handoff_invalid_b_route_scope", {}
        s_rel = str(b_scope_meta.get("scope_path") or "").strip()
        if not s_rel:
            return False, "milestone_handoff_missing_scope_path", {}
        try:
            s_target = inventory.safe_input(root.resolve(), s_rel, allow_logs=True).resolve()
            s_target.relative_to(root.resolve())
        except ValueError:
            return False, "milestone_handoff_path_escape", {}
        if not s_target.is_file() or _file_sha(s_target) != str(b_scope_meta.get("scope_sha256") or ""):
            return False, "milestone_handoff_stale_verification_scope", {}
        try:
            s_doc = _load(s_target)
        except (OSError, UnicodeDecodeError, codec.CodecError):
            return False, "milestone_handoff_invalid_b_route_scope", {}
        if (
            not isinstance(s_doc, dict)
            or not str(b_scope_meta.get("scope_id") or "").strip()
            or s_doc.get("scope_id") != b_scope_meta.get("scope_id")
            or s_doc.get("input_set_digest") != b_scope_meta.get("input_set_digest")
        ):
            return False, "milestone_handoff_scope_identity_drift", {}
        scope_path_obj = s_target
    try:
        expected = build_task_handoff(
            root,
            plan_path=root / str(payload["change_plan_path"]),
            task_id=task_id,
            readiness_path=root / str(payload["chapter5_readiness_path"]),
            verification_scope_path=scope_path_obj,
        )
    except (ValueError, OSError, KeyError, TypeError):
        return False, "milestone_handoff_invalid_projection", {}
    if payload != expected:
        return False, "milestone_handoff_projection_drift", {}
    return True, "ok", payload


def validate_b_route_milestone_completion(
    root: Path,
    *,
    handoff: dict[str, Any] | Path | str | None = None,
    verification_scope_path: Path | str,
    receipt_paths: list[Path | str] | Path | str,
    manifest_path: Path | str | None = None,
    manual_signoff_path: Path | str | None = None,
    chapter7_slice_report: Path | str | None = None,
) -> dict[str, Any]:
    """Merge milestone handoff, Story 4.2 VerificationScope, and Story 4.3/4.4 receipts for AC-4 verdict."""
    import _b_route_completion_verdict as verdict_service
    import _b_route_inventory as inventory

    root_res = Path(root).resolve()

    def _to_rel(raw: Path | str | None, *, allow_logs: bool = True) -> str | None:
        if raw is None:
            return None
        if isinstance(raw, str):
            p = Path(raw)
            if p.is_absolute():
                inventory.no_reparse(p)
                rel = p.resolve().relative_to(root_res).as_posix()
            else:
                rel = raw
        else:
            p = raw
            if p.is_absolute():
                inventory.no_reparse(p)
                rel = p.resolve().relative_to(root_res).as_posix()
            else:
                rel = p.as_posix()
        inventory.safe_input(root_res, rel, allow_logs=allow_logs)
        return rel

    handoff_rel: str | None = None
    inline_handoff: dict[str, Any] | None = None
    if isinstance(handoff, (str, Path)):
        handoff_rel = _to_rel(handoff, allow_logs=True)
    elif isinstance(handoff, dict):
        inline_handoff = handoff

    eff_manifest = manifest_path
    if eff_manifest is None and isinstance(inline_handoff, dict) and inline_handoff.get("baseline_manifest_path"):
        eff_manifest = str(inline_handoff["baseline_manifest_path"])

    raw_receipts = [receipt_paths] if isinstance(receipt_paths, (str, Path)) else list(receipt_paths)
    rel_receipts = [_to_rel(r, allow_logs=True) for r in raw_receipts if r is not None]

    return verdict_service.evaluate_completion_verdict(
        root_res,
        level="milestone",
        manifest_path=_to_rel(eff_manifest, allow_logs=False),
        verification_scope_path=_to_rel(verification_scope_path, allow_logs=True),
        receipt_paths=rel_receipts,
        chapter7_slice_report=_to_rel(chapter7_slice_report, allow_logs=True),
        manual_signoff_path=_to_rel(manual_signoff_path, allow_logs=True),
        milestone_handoff_path=handoff_rel,
        inline_handoff=inline_handoff,
        operation="milestone_handoff_completion",
    )


def validate_milestone_regressions(
    root: Path,
    handoff: dict[str, Any],
    summary_path: Path | None,
    *,
    verification_scope_path: Path | str | None = None,
    receipt_paths: list[Path | str] | Path | str | None = None,
    manifest_path: Path | str | None = None,
    manual_signoff_path: Path | str | None = None,
    chapter7_slice_report: Path | str | None = None,
) -> tuple[bool, str]:
    return _regressions.validate_milestone_regressions(
        _M, root, handoff, summary_path, verification_scope_path=verification_scope_path, receipt_paths=receipt_paths, manifest_path=manifest_path, manual_signoff_path=manual_signoff_path, chapter7_slice_report=chapter7_slice_report,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--change-plan", required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--readiness", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    root = Path(args.repo_root).resolve()
    plan = root / args.change_plan
    readiness = root / args.readiness
    try:
        handoff = build_task_handoff(root, plan_path=plan, task_id=args.task_id, readiness_path=readiness)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"MILESTONE_HANDOFF status=blocked reason={exc}")
        return 2
    out = root / args.out
    _write(out, handoff)
    print(f"MILESTONE_HANDOFF status=ok task={args.task_id} out={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
