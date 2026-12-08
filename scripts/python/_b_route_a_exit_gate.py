"""Read-only unified A-exit eligibility gate and post-allow drift re-verification service (Story 5.9).

Evaluates whether legacy A-route write compatibility is eligible for retirement
strictly from current repository authorities without mutating any policy,
catalog, origins, Taskmaster triplet, gameplay source, or Knowledge publish
pointer.

Key invariants:
- Strictly read-only (`read_only=True`); never executes revocation, never deletes
  legacy code, and never mutates `policy.v1.json`, `catalog.v1.json`,
  `task-origins.v1.json`, or `.taskmaster/tasks/*.json`.
- Exclusively uses `_b_route_codec.strict_json_loads` (zero private `json.loads`).
- Accurately distinguishes `allowed`, `blocked`, `unknown`, and `stale` (on
  post-allow drift during `--reconsume` / `prior_eligibility` re-verification).
- Anti-bypass: legacy `status == "done"` alone NEVER proves new B obligations or
  clears unmigrated A scopes; deleting tasks or origins relative to
  `policy.frozen_a_refs` snapshots is immediately caught; missing or corrupt
  authority/evidence is NEVER treated as zero active A.
- Designed to be invoked directly by Story 5.10's governed writer at its real
  apply boundary with `prior_eligibility=...` and `require_scope_leases=True`.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from contextlib import nullcontext
from copy import deepcopy
import json
import os
import threading
from pathlib import Path
from typing import Any

import _b_route_codec as codec
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_protection as protection
import _b_route_records as records
import _planning_apply_journal as journal


SCHEMA_VERSION = "newrouge.b-route-a-exit-gate.v1"
CLOSURE_PROOF_SCHEMA = "newrouge.b-route-a-exit-closure-proof.v1"

POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
SWITCH_RECORD_PATH = "docs/planning/b-route/default-switch-record.v1.json"
REWARD_DUAL_PATH_EVIDENCE_PATH = "docs/planning/b-route/reward-dual-path-evidence.v1.json"
ADR_0040_PATH = "docs/adr/ADR-0040-b-route-stages-authority-and-activation.md"
E2E_MATRIX_MODULE_PATH = "scripts/python/_b_route_e2e_fault_matrix.py"
OWNING_DOC_PATH = "docs/workflows/b-route-a-exit-gate.md"

TRIPLET: dict[str, str] = {
    "master": ".taskmaster/tasks/tasks.json",
    "back": ".taskmaster/tasks/tasks_back.json",
    "gameplay": ".taskmaster/tasks/tasks_gameplay.json",
}

PROTECTED_KNOWLEDGE_POINTERS: tuple[str, ...] = (
    "knowledge/indexes/current.json",
    "knowledge/indexes/last-known-good.json",
)

POLICY_TARGET_SCOPE = "policy:default"

STATIC_INVARIANTS: dict[str, bool] = {
    "read_only": True,
    "is_revocation_receipt": False,
    "actual_revocation_executed": False,
    "code_cleanup_proven": False,
    "policy_mutated": False,
    "catalog_mutated": False,
    "origins_mutated": False,
    "tasks_mutated": False,
    "publish_pointer_mutated": False,
    "a_write_compatibility_retired": False,
    "runtime_verified": False,
    "whole_game_accepted": False,
    "out_of_scope_future_flows_forced": False,
    "legacy_done_alone_proves_b_obligations": False,
    "cached_allow_authorized": False,
}


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _safe_read_bytes(root: Path, rel: str, *, optional: bool = False) -> tuple[bytes | None, dict[str, Any] | None]:
    try:
        path = journal._operation_path(root, rel)
    except codec.CodecError as err:
        return None, err.diagnostic.to_dict()
    if optional and not os.path.lexists(path):
        return None, None
    try:
        raw = codec.read_reference_bytes(root, rel)
        return raw, None
    except codec.CodecError as err:
        return None, err.diagnostic.to_dict()
    except OSError as err:
        return None, _diag(
            codec.ReasonCode.READ_ERROR,
            codec.Stage.PATH,
            rel,
            "readable repository file",
            str(err)[:200],
            rel,
        )


def _safe_read_json(root: Path, rel: str, *, optional: bool = False) -> tuple[bytes | None, Any, dict[str, Any] | None]:
    raw, err = _safe_read_bytes(root, rel, optional=optional)
    if err is not None:
        return None, None, err
    if raw is None:
        return None, None, None
    try:
        doc = codec.strict_json_loads(raw)
        return raw, doc, None
    except codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if not d.get("resume_ref"):
            d["resume_ref"] = rel
        if not d.get("entity_id"):
            d["entity_id"] = rel
        return raw, None, d


def _normalize_ref_path(value: str) -> str:
    return value.partition("#")[0]


def _validate_formal_record(
    data: bytes | str | dict[str, Any],
    *,
    path: str,
    expected_schema: str | None = None,
) -> records.RecordValidation:
    checked = records.validate_record(data, path=path)
    if not checked.ok:
        raise codec.CodecError(checked.diagnostic)
    if expected_schema is not None:
        doc = codec.strict_json_loads(data) if isinstance(data, (bytes, str)) else data
        if not isinstance(doc, dict) or doc.get("schema_version") != expected_schema:
            raise codec.CodecError(codec.Diagnostic(
                codec.ReasonCode.SCHEMA_MISMATCH,
                codec.Stage.SCHEMA,
                path,
                expected_schema,
                doc.get("schema_version") if isinstance(doc, dict) else type(doc).__name__,
                path,
            ))
    return checked


def _lease_scopes(root: Path) -> tuple[str, ...]:
    readable_task_ids: set[int] = set()
    head_scopes: set[str] = set()

    _, m_doc, m_err = _safe_read_json(root, TRIPLET["master"], optional=True)
    if m_err is None and isinstance(m_doc, dict) and isinstance((m_doc.get("master") or {}).get("tasks"), list):
        for row in m_doc["master"]["tasks"]:
            if isinstance(row, dict) and type(row.get("id")) is int and row["id"] >= 1:
                readable_task_ids.add(row["id"])

    _, o_doc, o_err = _safe_read_json(root, ORIGINS_PATH, optional=True)
    if o_err is None and isinstance(o_doc, dict) and isinstance(o_doc.get("tasks"), list):
        for row in o_doc["tasks"]:
            if isinstance(row, dict) and type(row.get("task_id")) is int and row["task_id"] >= 1:
                readable_task_ids.add(row["task_id"])

    _, c_doc, c_err = _safe_read_json(root, CATALOG_PATH, optional=True)
    if c_err is None and isinstance(c_doc, dict):
        if isinstance(c_doc.get("task_index"), list):
            for row in c_doc["task_index"]:
                if isinstance(row, dict) and type(row.get("task_id")) is int and row["task_id"] >= 1:
                    readable_task_ids.add(row["task_id"])
        if isinstance(c_doc.get("scope_heads"), list):
            for head in c_doc["scope_heads"]:
                if isinstance(head, dict):
                    sid = head.get("scope_id")
                    if (
                        type(sid) is str
                        and op_scope._SCOPE.fullmatch(sid) is not None
                        and sid != op_scope.WRITER_SCOPE
                    ):
                        head_scopes.add(sid)

    resource_scope_ids = op_scope.resource_scopes(
        target_paths=(POLICY_PATH, CATALOG_PATH, ORIGINS_PATH, *TRIPLET.values()),
        task_ids=tuple(sorted(readable_task_ids)),
    )
    return tuple(sorted({POLICY_TARGET_SCOPE, *resource_scope_ids, *head_scopes}))


def _load_exit_closure_proofs(
    root: Path,
    policy_doc: dict[str, Any],
    policy_live_digest: str | None,
    catalog_receipts_by_op: dict[str, dict[str, Any]],
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]], bool]:
    """Load and verify all policy.switch_boundary.authority_refs and receipt-sealed A-exit closure proofs."""
    proofs_by_task: dict[int, dict[str, Any]] = {}
    proof_digests: list[dict[str, Any]] = []
    any_corrupt = False

    sb = policy_doc.get("switch_boundary") if isinstance(policy_doc, dict) else None
    auth_refs = sb.get("authority_refs") if isinstance(sb, dict) else None
    if not isinstance(auth_refs, list):
        any_corrupt = True
        diagnostics.append(_diag(
            codec.ReasonCode.INVALID_TYPE,
            codec.Stage.SCHEMA,
            "policy.switch_boundary.authority_refs",
            "list of OwnedRef entries",
            type(auth_refs).__name__,
            POLICY_PATH,
        ))
        return proofs_by_task, proof_digests, any_corrupt

    for ref in auth_refs:
        if not isinstance(ref, dict) or not isinstance(ref.get("files"), list) or not ref["files"]:
            any_corrupt = True
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_REFERENCE,
                codec.Stage.REFERENCE,
                "policy.switch_boundary.authority_refs",
                "OwnedRef with nonempty files list",
                ref,
                POLICY_PATH,
            ))
            continue
        owner_kind = ref.get("owner")
        for fentry in ref["files"]:
            if not isinstance(fentry, dict) or type(fentry.get("path")) is not str or type(fentry.get("raw_digest")) is not str:
                any_corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.INVALID_REFERENCE,
                    codec.Stage.REFERENCE,
                    "policy.switch_boundary.authority_refs",
                    "file entry with string path and raw_digest",
                    fentry,
                    POLICY_PATH,
                ))
                continue
            fpath = fentry["path"]
            declared_dg = fentry["raw_digest"]
            raw, err = _safe_read_bytes(root, fpath)
            if err is not None or raw is None:
                any_corrupt = True
                diagnostics.append(err or _diag(
                    codec.ReasonCode.FILE_NOT_FOUND,
                    codec.Stage.REFERENCE,
                    fpath,
                    declared_dg,
                    "missing authority_refs file",
                    POLICY_PATH,
                ))
                proof_digests.append({"path": fpath, "declared_raw_digest": declared_dg, "live_raw_digest": None})
                continue

            live_dg = codec.raw_digest(raw)
            proof_digests.append({"path": fpath, "declared_raw_digest": declared_dg, "live_raw_digest": live_dg})
            if declared_dg != live_dg:
                any_corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.DIGEST_MISMATCH,
                    codec.Stage.REFERENCE,
                    fpath,
                    declared_dg,
                    live_dg,
                    fpath,
                ))
                continue

            # Known non-closure authority refs still undergo full raw-digest verification above.
            if fpath == ADR_0040_PATH or (owner_kind == "adr" and fpath.startswith("docs/adr/") and fpath.endswith(".md")):
                continue

            try:
                doc = codec.strict_json_loads(raw)
            except codec.CodecError as exc:
                any_corrupt = True
                d = exc.diagnostic.to_dict()
                if not d.get("resume_ref"):
                    d["resume_ref"] = fpath
                if not d.get("entity_id"):
                    d["entity_id"] = fpath
                diagnostics.append(d)
                continue

            if not isinstance(doc, dict):
                any_corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.INVALID_TYPE,
                    codec.Stage.SCHEMA,
                    fpath,
                    "JSON object",
                    type(doc).__name__,
                    fpath,
                ))
                continue

            if fpath == REWARD_DUAL_PATH_EVIDENCE_PATH:
                if doc.get("schema_version") != "newrouge.b-route-reward-dual-path-evidence.v1":
                    any_corrupt = True
                    diagnostics.append(_diag(
                        codec.ReasonCode.UNKNOWN_SCHEMA,
                        codec.Stage.SCHEMA,
                        fpath,
                        "newrouge.b-route-reward-dual-path-evidence.v1",
                        doc.get("schema_version"),
                        fpath,
                    ))
                continue

            if doc.get("schema_version") != CLOSURE_PROOF_SCHEMA:
                any_corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.UNKNOWN_SCHEMA,
                    codec.Stage.SCHEMA,
                    fpath,
                    CLOSURE_PROOF_SCHEMA,
                    doc.get("schema_version"),
                    fpath,
                ))
                continue
            if set(doc.keys()) != {"schema_version", "closures"}:
                any_corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.UNKNOWN_FIELD,
                    codec.Stage.SCHEMA,
                    fpath,
                    ["closures", "schema_version"],
                    sorted(doc.keys()),
                    fpath,
                ))
                continue
            closures = doc.get("closures")
            if not isinstance(closures, list):
                any_corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.INVALID_TYPE,
                    codec.Stage.SCHEMA,
                    fpath,
                    "list of governed exit closure entries",
                    type(closures).__name__,
                    fpath,
                ))
                continue
            for item in closures:
                if not isinstance(item, dict):
                    any_corrupt = True
                    diagnostics.append(_diag(
                        codec.ReasonCode.INVALID_TYPE,
                        codec.Stage.SCHEMA,
                        fpath,
                        "closure object",
                        type(item).__name__,
                        fpath,
                    ))
                    continue
                tid = item.get("task_id")
                if type(tid) is not int or tid < 1:
                    any_corrupt = True
                    diagnostics.append(_diag(
                        codec.ReasonCode.INVALID_TYPE,
                        codec.Stage.SCHEMA,
                        fpath,
                        "positive integer task_id",
                        tid,
                        fpath,
                    ))
                    continue
                op_id = item.get("reviewed_by_operation_id")
                ev_refs = item.get("historical_evidence_refs")
                receipt_entry = catalog_receipts_by_op.get(op_id) if type(op_id) is str else None
                receipt_doc = receipt_entry.get("doc") if isinstance(receipt_entry, dict) else None
                seals_policy = bool(
                    isinstance(receipt_doc, dict)
                    and any(
                        isinstance(t, dict)
                        and t.get("path") == POLICY_PATH
                        and t.get("verification_mode") == "immutable_bytes"
                        and (policy_live_digest is None or t.get("after_digest") == policy_live_digest or receipt_entry.get("seals_policy"))
                        for t in (receipt_doc.get("targets") or [])
                    )
                )
                pins_closure_proof = bool(
                    isinstance(receipt_doc, dict)
                    and (
                        any(
                            isinstance(a, dict)
                            and a.get("path") == fpath
                            and a.get("after_digest") == live_dg
                            for a in (receipt_doc.get("authority") or [])
                        )
                        or any(
                            isinstance(t, dict)
                            and t.get("path") == fpath
                            and t.get("after_digest") == live_dg
                            for t in (receipt_doc.get("targets") or [])
                        )
                    )
                )
                if (
                    item.get("zero_active_a_write_obligation") is not True
                    or item.get("zero_active_a_recovery_obligation") is not True
                    or type(item.get("definition_digest")) is not str
                    or item.get("status") not in ("done", "cancelled")
                    or type(op_id) is not str
                    or receipt_entry is None
                    or not seals_policy
                    or not pins_closure_proof
                    or not isinstance(ev_refs, list)
                    or not ev_refs
                ):
                    any_corrupt = True
                    diagnostics.append(_diag(
                        codec.ReasonCode.IDENTITY_UNPROVABLE,
                        codec.Stage.BUNDLE,
                        f"task:{tid}",
                        "complete governed exit closure proof sealed by a committed policy receipt pinning proof_raw_digest",
                        {
                            "reviewed_by_operation_id": op_id,
                            "receipt_found": receipt_entry is not None,
                            "receipt_seals_policy": seals_policy,
                            "receipt_pins_closure_proof": pins_closure_proof,
                        },
                        fpath,
                    ))
                    continue
                ev_ok = True
                for ev in ev_refs:
                    if not isinstance(ev, dict) or type(ev.get("path")) is not str or type(ev.get("raw_digest")) is not str:
                        ev_ok = False
                        break
                    ev_raw, ev_err = _safe_read_bytes(root, ev["path"])
                    if ev_err is not None or ev_raw is None:
                        ev_ok = False
                        diagnostics.append(ev_err or _diag(
                            codec.ReasonCode.FILE_NOT_FOUND,
                            codec.Stage.REFERENCE,
                            f"task:{tid}",
                            ev["path"],
                            "missing historical evidence ref",
                            fpath,
                        ))
                        break
                    ev_live_dg = codec.raw_digest(ev_raw)
                    proof_digests.append({
                        "path": ev["path"],
                        "declared_raw_digest": ev["raw_digest"],
                        "live_raw_digest": ev_live_dg,
                    })
                    if ev_live_dg != ev["raw_digest"]:
                        ev_ok = False
                        diagnostics.append(_diag(
                            codec.ReasonCode.DIGEST_MISMATCH,
                            codec.Stage.REFERENCE,
                            f"task:{tid}",
                            ev["raw_digest"],
                            ev_live_dg,
                            ev["path"],
                        ))
                        break
                if not ev_ok:
                    any_corrupt = True
                    continue
                if tid in proofs_by_task:
                    any_corrupt = True
                    diagnostics.append(_diag(
                        codec.ReasonCode.CONFLICT,
                        codec.Stage.BUNDLE,
                        f"task:{tid}",
                        "unique exit closure proof per task_id",
                        "duplicate closure proof",
                        fpath,
                    ))
                    continue
                proofs_by_task[tid] = {
                    **item,
                    "proof_path": fpath,
                    "proof_raw_digest": live_dg,
                }

    proof_digests.sort(key=lambda row: (row["path"], str(row.get("declared_raw_digest"))))
    return proofs_by_task, proof_digests, any_corrupt


def _index_catalog_publications(
    root: Path,
    catalog_doc: dict[str, Any],
    diagnostics: list[dict[str, Any]],
) -> tuple[
    dict[tuple[str, str], dict[str, Any]],
    dict[tuple[str, str], dict[str, Any]],
    dict[str, dict[str, Any]],
    list[dict[str, Any]],
    bool,
]:
    """Verify every published plan_ref, binding_ref, and receipt_ref in catalog.v1.json."""
    published_plans: dict[tuple[str, str], dict[str, Any]] = {}
    published_bindings: dict[tuple[str, str], dict[str, Any]] = {}
    receipts_by_op: dict[str, dict[str, Any]] = {}
    verified_digests: dict[str, str] = {}
    verified_docs: dict[str, dict[str, Any]] = {}
    corrupt = False

    scope_heads = catalog_doc.get("scope_heads") if isinstance(catalog_doc, dict) else None
    if not isinstance(scope_heads, list):
        return published_plans, published_bindings, receipts_by_op, [], True

    for head in scope_heads:
        if not isinstance(head, dict):
            corrupt = True
            continue
        receipt_ref = head.get("receipt_ref")
        receipt_ok = False
        receipt_op_id = None
        if isinstance(receipt_ref, dict) and type(receipt_ref.get("path")) is str and type(receipt_ref.get("digest")) is str:
            rpath = receipt_ref["path"]
            rdg = receipt_ref["digest"]
            if rpath not in verified_docs:
                raw_r, doc_r, err_r = _safe_read_json(root, rpath)
                if err_r is not None or raw_r is None or not isinstance(doc_r, dict):
                    corrupt = True
                    diagnostics.append(err_r or _diag(
                        codec.ReasonCode.IDENTITY_UNPROVABLE,
                        codec.Stage.REFERENCE,
                        rpath,
                        "valid published commit receipt JSON",
                        "unreadable receipt",
                        CATALOG_PATH,
                    ))
                else:
                    try:
                        _validate_formal_record(raw_r, path=rpath, expected_schema="newrouge.b-route-commit.v1")
                        verified_digests[rpath] = codec.raw_digest(raw_r)
                        verified_docs[rpath] = doc_r
                    except codec.CodecError as exc:
                        corrupt = True
                        diagnostics.append(exc.diagnostic.to_dict())
            if rpath in verified_docs:
                live_rdg = verified_digests[rpath]
                doc_r = verified_docs[rpath]
                if live_rdg != rdg:
                    corrupt = True
                    diagnostics.append(_diag(
                        codec.ReasonCode.DIGEST_MISMATCH,
                        codec.Stage.REFERENCE,
                        rpath,
                        rdg,
                        live_rdg,
                        CATALOG_PATH,
                    ))
                else:
                    receipt_ok = True
                    receipt_op_id = doc_r.get("operation_id")
                    if type(receipt_op_id) is str:
                        seals_pol = any(
                            isinstance(t, dict)
                            and t.get("path") == POLICY_PATH
                            and t.get("verification_mode") == "immutable_bytes"
                            for t in (doc_r.get("targets") or [])
                        )
                        receipts_by_op[receipt_op_id] = {
                            "path": rpath,
                            "digest": live_rdg,
                            "scope_id": head.get("scope_id"),
                            "seals_policy": seals_pol,
                            "doc": doc_r,
                        }
        else:
            corrupt = True

        if not receipt_ok:
            continue

        for pref in head.get("plan_refs") or []:
            if not isinstance(pref, dict) or type(pref.get("path")) is not str or type(pref.get("digest")) is not str:
                corrupt = True
                continue
            ppath, pdg = pref["path"], pref["digest"]
            if ppath not in verified_docs:
                raw_p, doc_p, err_p = _safe_read_json(root, ppath)
                if err_p is not None or raw_p is None or not isinstance(doc_p, dict):
                    corrupt = True
                    diagnostics.append(err_p or _diag(
                        codec.ReasonCode.FILE_NOT_FOUND,
                        codec.Stage.REFERENCE,
                        ppath,
                        pdg,
                        "missing published plan",
                        CATALOG_PATH,
                    ))
                    continue
                try:
                    _validate_formal_record(raw_p, path=ppath, expected_schema="newrouge.b-route-plan.v1")
                    verified_digests[ppath] = codec.raw_digest(raw_p)
                    verified_docs[ppath] = doc_p
                except codec.CodecError as exc:
                    corrupt = True
                    diagnostics.append(exc.diagnostic.to_dict())
                    continue
            if verified_digests[ppath] != pdg:
                corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.DIGEST_MISMATCH,
                    codec.Stage.REFERENCE,
                    ppath,
                    pdg,
                    verified_digests[ppath],
                    CATALOG_PATH,
                ))
                continue
            published_plans[(ppath, pdg)] = {
                "path": ppath,
                "digest": pdg,
                "entity_id": pref.get("entity_id"),
                "revision": pref.get("revision"),
                "receipt_operation_id": receipt_op_id,
                "doc": verified_docs[ppath],
            }

        for bref in head.get("binding_refs") or []:
            if not isinstance(bref, dict) or type(bref.get("path")) is not str or type(bref.get("digest")) is not str:
                corrupt = True
                continue
            bpath, bdg = bref["path"], bref["digest"]
            if bpath not in verified_docs:
                raw_b, doc_b, err_b = _safe_read_json(root, bpath)
                if err_b is not None or raw_b is None or not isinstance(doc_b, dict):
                    corrupt = True
                    diagnostics.append(err_b or _diag(
                        codec.ReasonCode.FILE_NOT_FOUND,
                        codec.Stage.REFERENCE,
                        bpath,
                        bdg,
                        "missing published binding",
                        CATALOG_PATH,
                    ))
                    continue
                try:
                    _validate_formal_record(raw_b, path=bpath, expected_schema="newrouge.b-route-binding.v1")
                    verified_digests[bpath] = codec.raw_digest(raw_b)
                    verified_docs[bpath] = doc_b
                except codec.CodecError as exc:
                    corrupt = True
                    diagnostics.append(exc.diagnostic.to_dict())
                    continue
            if verified_digests[bpath] != bdg:
                corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.DIGEST_MISMATCH,
                    codec.Stage.REFERENCE,
                    bpath,
                    bdg,
                    verified_digests[bpath],
                    CATALOG_PATH,
                ))
                continue
            published_bindings[(bpath, bdg)] = {
                "path": bpath,
                "digest": bdg,
                "entity_id": bref.get("entity_id"),
                "revision": bref.get("revision"),
                "receipt_operation_id": receipt_op_id,
                "doc": verified_docs[bpath],
            }

    digest_rows = [{"path": p, "raw_digest": dg} for p, dg in sorted(verified_digests.items())]
    return published_plans, published_bindings, receipts_by_op, digest_rows, corrupt


def _load_frozen_a_inventory(
    root: Path,
    policy_doc: dict[str, Any],
    origins_doc: dict[str, Any] | None,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify policy.frozen_a_refs and origins.frozen_legacy_refs snapshots without writing anything."""
    frozen_refs = policy_doc.get("frozen_a_refs") if isinstance(policy_doc, dict) else None
    ref_digests: list[dict[str, Any]] = []
    expected_tasks: dict[int, dict[str, Any]] = {}
    expected_candidates: dict[int, dict[str, Any]] = {}
    snapshot_valid = True
    loaded_snapshots = 0

    if not isinstance(frozen_refs, list) or not frozen_refs:
        snapshot_valid = False
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.BUNDLE,
            "frozen_a_refs",
            "nonempty policy.frozen_a_refs proving frozen A baseline",
            frozen_refs,
            POLICY_PATH,
        ))
        return {
            "valid": False,
            "snapshot_count": 0,
            "ref_digests": ref_digests,
            "expected_tasks": expected_tasks,
            "expected_candidates": expected_candidates,
        }

    all_refs: list[tuple[str, dict[str, Any]]] = [("policy.frozen_a_refs", r) for r in frozen_refs]
    if isinstance(origins_doc, dict) and isinstance(origins_doc.get("frozen_legacy_refs"), list):
        for r in origins_doc["frozen_legacy_refs"]:
            all_refs.append(("origins.frozen_legacy_refs", r))

    seen_snapshot_paths: dict[str, str] = {}

    for source_label, ref in all_refs:
        if not isinstance(ref, dict):
            snapshot_valid = False
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_TYPE,
                codec.Stage.REFERENCE,
                source_label,
                "OwnedRef object",
                type(ref).__name__,
                POLICY_PATH,
            ))
            continue
        files = ref.get("files")
        if not isinstance(files, list) or not files:
            snapshot_valid = False
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_REFERENCE,
                codec.Stage.REFERENCE,
                source_label,
                "nonempty files list in frozen_a_refs entry",
                ref,
                POLICY_PATH,
            ))
            continue
        for fentry in files:
            if not isinstance(fentry, dict) or type(fentry.get("path")) is not str or type(fentry.get("raw_digest")) is not str:
                snapshot_valid = False
                diagnostics.append(_diag(
                    codec.ReasonCode.INVALID_REFERENCE,
                    codec.Stage.REFERENCE,
                    source_label,
                    "file entry with path and raw_digest",
                    fentry,
                    POLICY_PATH,
                ))
                continue
            fpath = fentry["path"]
            declared_dg = fentry["raw_digest"]
            raw, doc, err = _safe_read_json(root, fpath)
            if err is not None or raw is None or doc is None:
                snapshot_valid = False
                ref_digests.append({
                    "source": source_label,
                    "path": fpath,
                    "declared_raw_digest": declared_dg,
                    "live_raw_digest": codec.raw_digest(raw) if raw is not None else None,
                })
                diagnostics.append(err or _diag(
                    codec.ReasonCode.FILE_NOT_FOUND,
                    codec.Stage.REFERENCE,
                    fpath,
                    declared_dg,
                    "missing or unreadable frozen-A snapshot",
                    fpath,
                ))
                continue

            live_dg = codec.raw_digest(raw)
            ref_digests.append({
                "source": source_label,
                "path": fpath,
                "declared_raw_digest": declared_dg,
                "live_raw_digest": live_dg,
            })
            if live_dg != declared_dg:
                snapshot_valid = False
                diagnostics.append(_diag(
                    codec.ReasonCode.DIGEST_MISMATCH,
                    codec.Stage.REFERENCE,
                    fpath,
                    declared_dg,
                    live_dg,
                    fpath,
                ))
                continue

            if not isinstance(doc, dict):
                snapshot_valid = False
                diagnostics.append(_diag(
                    codec.ReasonCode.INVALID_TYPE,
                    codec.Stage.SCHEMA,
                    fpath,
                    "frozen-A snapshot JSON object",
                    type(doc).__name__,
                    fpath,
                ))
                continue

            if fpath in seen_snapshot_paths:
                continue
            seen_snapshot_paths[fpath] = live_dg

            if doc.get("schema_version") == protection.SCHEMA:
                if doc.get("capture_complete") is not True:
                    snapshot_valid = False
                    diagnostics.append(_diag(
                        codec.ReasonCode.IDENTITY_UNPROVABLE,
                        codec.Stage.BUNDLE,
                        fpath,
                        {"capture_complete": True},
                        {"capture_complete": doc.get("capture_complete")},
                        fpath,
                    ))
                    continue
                snap_tasks = doc.get("tasks")
                frozen_a = doc.get("frozen_a")
                cands = frozen_a.get("candidates") if isinstance(frozen_a, dict) else None
                if not isinstance(snap_tasks, list) or not isinstance(cands, list):
                    snapshot_valid = False
                    diagnostics.append(_diag(
                        codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                        codec.Stage.SCHEMA,
                        fpath,
                        "snapshot with tasks[] and frozen_a.candidates[] lists",
                        {"tasks_type": type(snap_tasks).__name__, "candidates_type": type(cands).__name__},
                        fpath,
                    ))
                    continue
                loaded_snapshots += 1
                for row in snap_tasks:
                    if not isinstance(row, dict) or type(row.get("task_id")) is not int:
                        snapshot_valid = False
                        continue
                    tid = row["task_id"]
                    if tid in expected_tasks and expected_tasks[tid].get("definition_digest") != row.get("definition_digest"):
                        snapshot_valid = False
                        diagnostics.append(_diag(
                            codec.ReasonCode.CONFLICT,
                            codec.Stage.BUNDLE,
                            f"task:{tid}",
                            expected_tasks[tid].get("definition_digest"),
                            row.get("definition_digest"),
                            fpath,
                        ))
                    expected_tasks[tid] = row
                for crow in cands:
                    if not isinstance(crow, dict) or type(crow.get("task_id")) is not int:
                        snapshot_valid = False
                        continue
                    tid = crow["task_id"]
                    if tid in expected_candidates and expected_candidates[tid].get("definition_digest") != crow.get("definition_digest"):
                        snapshot_valid = False
                        diagnostics.append(_diag(
                            codec.ReasonCode.CONFLICT,
                            codec.Stage.BUNDLE,
                            f"task:{tid}",
                            expected_candidates[tid].get("definition_digest"),
                            crow.get("definition_digest"),
                            fpath,
                        ))
                    expected_candidates[tid] = crow
            else:
                snapshot_valid = False
                diagnostics.append(_diag(
                    codec.ReasonCode.UNKNOWN_SCHEMA,
                    codec.Stage.SCHEMA,
                    fpath,
                    protection.SCHEMA,
                    doc.get("schema_version"),
                    fpath,
                ))

    if loaded_snapshots == 0:
        snapshot_valid = False
        diagnostics.append(_diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            "frozen_a_refs",
            "at least one readable Story 1.5 protection snapshot",
            {"loaded_snapshots": 0},
            POLICY_PATH,
        ))

    ref_digests.sort(key=lambda row: (row["source"], row["path"]))
    return {
        "valid": snapshot_valid,
        "snapshot_count": loaded_snapshots,
        "ref_digests": ref_digests,
        "expected_tasks": expected_tasks,
        "expected_candidates": expected_candidates,
    }


def _verify_b_origin_entry(
    root: Path,
    entry: dict[str, Any],
    published_plans: dict[tuple[str, str], dict[str, Any]],
    published_bindings: dict[tuple[str, str], dict[str, Any]],
    source_ref_digests: dict[str, str | None],
) -> tuple[bool, list[str]]:
    """Verify a task-origins.v1.json entry has valid source_refs and catalog-published plan/binding refs."""
    reasons: list[str] = []
    src_refs = entry.get("source_refs")
    if not isinstance(src_refs, list) or not src_refs:
        reasons.append("missing_source_refs")
    else:
        for sref in src_refs:
            if not isinstance(sref, dict) or not isinstance(sref.get("files"), list) or not sref["files"]:
                reasons.append("invalid_source_ref")
                continue
            for fentry in sref["files"]:
                if not isinstance(fentry, dict) or type(fentry.get("path")) is not str or type(fentry.get("raw_digest")) is not str:
                    reasons.append("invalid_source_ref_file")
                    continue
                fpath = fentry["path"]
                declared_dg = fentry["raw_digest"]
                if fpath not in source_ref_digests:
                    raw_s, err_s = _safe_read_bytes(root, fpath, optional=True)
                    if err_s is not None:
                        source_ref_digests[fpath] = None
                        reasons.append(f"source_ref_read_error:{fpath}")
                    elif raw_s is not None:
                        live_dg = codec.raw_digest(raw_s)
                        source_ref_digests[fpath] = live_dg
                        if live_dg != declared_dg:
                            reasons.append(f"source_ref_digest_mismatch:{fpath}")
                    else:
                        # Clean-clone logs/** source artifacts may be absent; non-log sources MUST exist.
                        if fpath.startswith("logs/"):
                            source_ref_digests[fpath] = f"declared:{declared_dg}"
                        else:
                            source_ref_digests[fpath] = None
                            reasons.append(f"source_ref_missing:{fpath}")
                else:
                    recorded = source_ref_digests[fpath]
                    if recorded is None:
                        reasons.append(f"source_ref_missing_or_unreadable:{fpath}")
                    elif recorded.startswith("declared:"):
                        if recorded != f"declared:{declared_dg}":
                            reasons.append(f"source_ref_digest_mismatch:{fpath}")
                    elif recorded != declared_dg:
                        reasons.append(f"source_ref_digest_mismatch:{fpath}")

    plan_refs = entry.get("plan_refs")
    if not isinstance(plan_refs, list) or not plan_refs:
        reasons.append("missing_plan_refs")
    else:
        for pref in plan_refs:
            if not isinstance(pref, dict) or type(pref.get("path")) is not str or type(pref.get("digest")) is not str:
                reasons.append("invalid_plan_ref")
                continue
            if (pref["path"], pref["digest"]) not in published_plans:
                reasons.append(f"unpublished_or_mismatched_plan:{pref['path']}")

    binding_refs = entry.get("binding_refs")
    if not isinstance(binding_refs, list) or not binding_refs:
        reasons.append("missing_binding_refs")
    else:
        for bref in binding_refs:
            if not isinstance(bref, dict) or type(bref.get("path")) is not str or type(bref.get("digest")) is not str:
                reasons.append("invalid_binding_ref")
                continue
            if (bref["path"], bref["digest"]) not in published_bindings:
                reasons.append(f"unpublished_or_mismatched_binding:{bref['path']}")

    return len(reasons) == 0, reasons


def _load_prior_eligibility(
    root: Path,
    prior: dict[str, Any] | str | Path,
) -> tuple[dict[str, Any] | None, str | None, dict[str, Any] | None]:
    """Load and validate a prior Story 5.9 eligibility payload for AC-4 drift re-consumption."""
    prior_ref: str | None = None
    if isinstance(prior, dict):
        doc = prior
        prior_ref = "in_memory_prior_eligibility"
    else:
        raw_str = str(prior)
        prior_path = Path(raw_str)
        if prior_path.is_absolute():
            if ".." in prior_path.parts or (os.name == "nt" and raw_str.startswith(("\\\\?\\", "\\\\.\\"))):
                return None, raw_str, _diag(
                    codec.ReasonCode.UNSAFE_PATH,
                    codec.Stage.PATH,
                    "reconsume",
                    "plain repository-contained prior eligibility path",
                    raw_str,
                    raw_str,
                )
            try:
                for anc in reversed((prior_path, *prior_path.parents)):
                    if os.path.lexists(anc):
                        inventory.no_reparse(anc)
                rel = prior_path.resolve().relative_to(root.resolve()).as_posix()
            except (OSError, ValueError):
                return None, raw_str, _diag(
                    codec.ReasonCode.UNSAFE_PATH,
                    codec.Stage.PATH,
                    "reconsume",
                    "repository-relative prior eligibility report path without reparse points",
                    raw_str,
                    raw_str,
                )
        else:
            rel = raw_str.replace("\\", "/")
        prior_ref = rel
        _, doc, err = _safe_read_json(root, rel)
        if err is not None:
            return None, prior_ref, err

    if not isinstance(doc, dict):
        return None, prior_ref, _diag(
            codec.ReasonCode.INVALID_TYPE,
            codec.Stage.SCHEMA,
            "prior_a_exit_eligibility",
            "JSON object with schema_version=newrouge.b-route-a-exit-gate.v1",
            type(doc).__name__,
            prior_ref,
        )
    if doc.get("schema_version") != SCHEMA_VERSION:
        return None, prior_ref, _diag(
            codec.ReasonCode.UNKNOWN_SCHEMA,
            codec.Stage.SCHEMA,
            "prior_a_exit_eligibility",
            SCHEMA_VERSION,
            doc.get("schema_version"),
            prior_ref,
        )
    if doc.get("eligibility_status") != "allowed" or doc.get("allowed") is not True:
        return None, prior_ref, _diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "prior_a_exit_eligibility",
            {"eligibility_status": "allowed", "allowed": True},
            {"eligibility_status": doc.get("eligibility_status"), "allowed": doc.get("allowed")},
            prior_ref,
        )
    prior_dg = doc.get("authority_digest")
    prior_map = doc.get("authority_digest_map")
    if type(prior_dg) is not str or not isinstance(prior_map, dict):
        return None, prior_ref, _diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.SCHEMA,
            "prior_a_exit_eligibility",
            "valid authority_digest and authority_digest_map",
            {"authority_digest": prior_dg, "has_map": isinstance(prior_map, dict)},
            prior_ref,
        )
    expected_dg = codec.canonical_digest(prior_map)
    if prior_dg != expected_dg:
        return None, prior_ref, _diag(
            codec.ReasonCode.DIGEST_MISMATCH,
            codec.Stage.CONTENT,
            "prior_a_exit_eligibility",
            expected_dg,
            prior_dg,
            prior_ref,
        )
    return doc, prior_ref, None


def _check_recovery_and_migration_proofs(
    root: Path,
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, str | None]]:
    """Verify recovery, ADR-0040, Story 4.10, Story 5.7, and Story 5.8 counterexample/compensation proofs."""
    digests: dict[str, str | None] = {}
    issues: list[str] = []

    adr_raw, adr_err = _safe_read_bytes(root, ADR_0040_PATH)
    digests[ADR_0040_PATH] = codec.raw_digest(adr_raw) if adr_raw is not None else None
    if adr_err is not None or adr_raw is None:
        issues.append("adr_0040_missing")
        diagnostics.append(adr_err or _diag(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            ADR_0040_PATH,
            "readable ADR-0040 authority document",
            "missing",
            ADR_0040_PATH,
        ))

    e2e_raw, e2e_err = _safe_read_bytes(root, E2E_MATRIX_MODULE_PATH)
    digests[E2E_MATRIX_MODULE_PATH] = codec.raw_digest(e2e_raw) if e2e_raw is not None else None
    if e2e_err is not None or e2e_raw is None:
        issues.append("story_4_10_recovery_module_missing")
        diagnostics.append(e2e_err or _diag(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            E2E_MATRIX_MODULE_PATH,
            "readable Story 4.10 E2E Windows fault/recovery module",
            "missing",
            E2E_MATRIX_MODULE_PATH,
        ))

    ev_raw, ev_doc, ev_err = _safe_read_json(root, REWARD_DUAL_PATH_EVIDENCE_PATH)
    digests[REWARD_DUAL_PATH_EVIDENCE_PATH] = codec.raw_digest(ev_raw) if ev_raw is not None else None
    if ev_err is not None or not isinstance(ev_doc, dict):
        issues.append("story_5_7_evidence_missing_or_corrupt")
        diagnostics.append(ev_err or _diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.SCHEMA,
            REWARD_DUAL_PATH_EVIDENCE_PATH,
            "readable Story 5.7 reward-dual-path-evidence.v1.json",
            "missing_or_invalid",
            REWARD_DUAL_PATH_EVIDENCE_PATH,
        ))
    else:
        env_snap = ev_doc.get("environment_and_snapshot")
        if not isinstance(env_snap, dict) or env_snap.get("protocol_fixture_only") is not False:
            issues.append("story_5_7_protocol_fixture_rejected")
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                REWARD_DUAL_PATH_EVIDENCE_PATH,
                {"protocol_fixture_only": False},
                env_snap,
                REWARD_DUAL_PATH_EVIDENCE_PATH,
            ))

    sw_raw, sw_doc, sw_err = _safe_read_json(root, SWITCH_RECORD_PATH)
    digests[SWITCH_RECORD_PATH] = codec.raw_digest(sw_raw) if sw_raw is not None else None
    if sw_err is not None or not isinstance(sw_doc, dict):
        issues.append("story_5_8_switch_record_missing_or_corrupt")
        diagnostics.append(sw_err or _diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.SCHEMA,
            SWITCH_RECORD_PATH,
            "readable Story 5.8 default-switch-record.v1.json",
            "missing_or_invalid",
            SWITCH_RECORD_PATH,
        ))
    else:
        reh = sw_doc.get("rehearsal")
        if not isinstance(reh, dict) or reh.get("isolated_compensation_verified") is not True:
            issues.append("story_5_8_compensation_rehearsal_unproven")
            diagnostics.append(_diag(
                codec.ReasonCode.IDENTITY_UNPROVABLE,
                codec.Stage.BUNDLE,
                SWITCH_RECORD_PATH,
                {"isolated_compensation_verified": True},
                reh,
                SWITCH_RECORD_PATH,
            ))

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "digests": digests,
    }, digests


_INFLIGHT_STATIC_ALIGN_CACHE: dict[tuple[str, str | None, str | None, str | None], tuple[bool, dict[str, Any], list[dict[str, Any]]]] = {}
_TRIPLET_PROJECTION_CACHE: dict[tuple[str, str, str], tuple[dict[int, str], dict[str, str], str]] = {}
# Guards _INFLIGHT_STATIC_ALIGN_CACHE and _TRIPLET_PROJECTION_CACHE.
_EXIT_GATE_CACHE_LOCK = threading.RLock()


def _evaluate_unlocked(
    root_path: Path,
    *,
    prior_doc: dict[str, Any] | None,
    prior_ref: str | None,
    prior_err: dict[str, Any] | None,
    scope_leases_acquired: bool,
    inflight_before_candidates: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    import _b_route_commit as commit
    with commit.pass_cache_scope():
        return _evaluate_unlocked_inner(
            root_path,
            prior_doc=prior_doc,
            prior_ref=prior_ref,
            prior_err=prior_err,
            scope_leases_acquired=scope_leases_acquired,
            inflight_before_candidates=inflight_before_candidates,
        )


def _evaluate_unlocked_inner(
    root_path: Path,
    *,
    prior_doc: dict[str, Any] | None,
    prior_ref: str | None,
    prior_err: dict[str, Any] | None,
    scope_leases_acquired: bool,
    inflight_before_candidates: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    diagnostics: list[dict[str, Any]] = []
    if prior_err is not None:
        diagnostics.append(prior_err)

    authority_missing_or_corrupt = False

    # 1. Load and formally validate policy.v1.json, catalog.v1.json, task-origins.v1.json.
    if inflight_before_candidates and POLICY_PATH in inflight_before_candidates:
        pol_raw = inflight_before_candidates[POLICY_PATH]
        pol_err = None
        pol_doc = codec.strict_json_loads(pol_raw)
    else:
        pol_raw, pol_doc, pol_err = _safe_read_json(root_path, POLICY_PATH)
    if pol_err is not None or pol_raw is None or not isinstance(pol_doc, dict):
        authority_missing_or_corrupt = True
        diagnostics.append(pol_err or _diag(
            codec.ReasonCode.INVALID_TYPE, codec.Stage.SCHEMA, POLICY_PATH, "policy object", type(pol_doc).__name__, POLICY_PATH,
        ))
        pol_doc = None
    else:
        try:
            _validate_formal_record(pol_raw, path=POLICY_PATH, expected_schema="newrouge.b-route-policy.v1")
        except codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())

    if inflight_before_candidates and CATALOG_PATH in inflight_before_candidates:
        cat_raw = inflight_before_candidates[CATALOG_PATH]
        cat_err = None
        cat_doc = codec.strict_json_loads(cat_raw)
    else:
        cat_raw, cat_doc, cat_err = _safe_read_json(root_path, CATALOG_PATH)
    if cat_err is not None or cat_raw is None or not isinstance(cat_doc, dict):
        authority_missing_or_corrupt = True
        diagnostics.append(cat_err or _diag(
            codec.ReasonCode.INVALID_TYPE, codec.Stage.SCHEMA, CATALOG_PATH, "catalog object", type(cat_doc).__name__, CATALOG_PATH,
        ))
        cat_doc = None
    else:
        try:
            _validate_formal_record(cat_raw, path=CATALOG_PATH, expected_schema="newrouge.b-route-catalog.v1")
        except codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())

    orig_raw, orig_doc, orig_err = _safe_read_json(root_path, ORIGINS_PATH)
    if orig_err is not None or orig_raw is None or not isinstance(orig_doc, dict):
        authority_missing_or_corrupt = True
        diagnostics.append(orig_err or _diag(
            codec.ReasonCode.INVALID_TYPE, codec.Stage.SCHEMA, ORIGINS_PATH, "origins object", type(orig_doc).__name__, ORIGINS_PATH,
        ))
        orig_doc = None
    else:
        try:
            _validate_formal_record(orig_raw, path=ORIGINS_PATH, expected_schema="newrouge.b-route-origins.v1")
        except codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())

    pol_dg = codec.raw_digest(pol_raw) if pol_raw is not None else None
    cat_dg = codec.raw_digest(cat_raw) if cat_raw is not None else None
    orig_dg = codec.raw_digest(orig_raw) if orig_raw is not None else None

    if cat_doc is not None and pol_dg is not None:
        cat_pol_ref = cat_doc.get("policy_ref")
        if not isinstance(cat_pol_ref, dict) or cat_pol_ref.get("digest") != pol_dg:
            authority_missing_or_corrupt = True
            diagnostics.append(_diag(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.REFERENCE,
                "catalog.policy_ref",
                pol_dg,
                cat_pol_ref.get("digest") if isinstance(cat_pol_ref, dict) else None,
                CATALOG_PATH,
            ))
    if cat_doc is not None and orig_dg is not None:
        cat_orig_ref = cat_doc.get("origins_ref")
        if not isinstance(cat_orig_ref, dict) or cat_orig_ref.get("digest") != orig_dg:
            authority_missing_or_corrupt = True
            diagnostics.append(_diag(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.REFERENCE,
                "catalog.origins_ref",
                orig_dg,
                cat_orig_ref.get("digest") if isinstance(cat_orig_ref, dict) else None,
                CATALOG_PATH,
            ))

    # 2. Load Taskmaster triplet (.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json).
    triplet_raw_digests: dict[str, str | None] = {}
    master_by_id: dict[int, dict[str, Any]] = {}
    back_by_id: dict[int, list[dict[str, Any]]] = {}
    gameplay_by_id: dict[int, list[dict[str, Any]]] = {}

    m_raw, m_doc, m_err = _safe_read_json(root_path, TRIPLET["master"])
    triplet_raw_digests[TRIPLET["master"]] = codec.raw_digest(m_raw) if m_raw is not None else None
    if m_err is not None or not isinstance(m_doc, dict) or not isinstance((m_doc.get("master") or {}).get("tasks"), list):
        authority_missing_or_corrupt = True
        diagnostics.append(m_err or _diag(
            codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            codec.Stage.SCHEMA,
            TRIPLET["master"],
            "Taskmaster master.tasks list",
            type(m_doc).__name__,
            TRIPLET["master"],
        ))
    else:
        for row in m_doc["master"]["tasks"]:
            if isinstance(row, dict) and type(row.get("id")) is int and row["id"] >= 1:
                if row["id"] in master_by_id:
                    authority_missing_or_corrupt = True
                    diagnostics.append(_diag(
                        codec.ReasonCode.CONFLICT,
                        codec.Stage.SCHEMA,
                        f"task:{row['id']}",
                        "unique master task id",
                        "duplicate_task_id",
                        TRIPLET["master"],
                    ))
                master_by_id[row["id"]] = row
            else:
                authority_missing_or_corrupt = True
                diagnostics.append(_diag(
                    codec.ReasonCode.INVALID_TYPE,
                    codec.Stage.SCHEMA,
                    TRIPLET["master"],
                    "task object with positive integer id",
                    row.get("id") if isinstance(row, dict) else type(row).__name__,
                    TRIPLET["master"],
                ))

    view_docs: dict[str, list[Any] | None] = {"back": None, "gameplay": None}
    view_raws: dict[str, bytes | None] = {"back": None, "gameplay": None}
    for key, target_map in (("back", back_by_id), ("gameplay", gameplay_by_id)):
        rel = TRIPLET[key]
        v_raw, v_doc, v_err = _safe_read_json(root_path, rel)
        view_raws[key] = v_raw
        triplet_raw_digests[rel] = codec.raw_digest(v_raw) if v_raw is not None else None
        if v_err is not None or not isinstance(v_doc, list):
            authority_missing_or_corrupt = True
            diagnostics.append(v_err or _diag(
                codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                codec.Stage.SCHEMA,
                rel,
                f"Taskmaster {key} view list",
                type(v_doc).__name__,
                rel,
            ))
        else:
            view_docs[key] = v_doc
            for row in v_doc:
                if isinstance(row, dict) and type(row.get("taskmaster_id")) is int and row["taskmaster_id"] >= 1:
                    target_map.setdefault(row["taskmaster_id"], []).append(row)

    task_join: records.TaskJoinContext | None = None
    if (
        m_err is None
        and m_raw is not None
        and isinstance(m_doc, dict)
        and view_raws["back"] is not None
        and view_raws["gameplay"] is not None
        and isinstance(view_docs["back"], list)
        and isinstance(view_docs["gameplay"], list)
    ):
        try:
            import _b_route_fast_cache as fast_cache
            _docs_cached, _mt_cached, _vw_cached, task_join = fast_cache.cached_triplet_join(
                m_raw, view_raws["back"], view_raws["gameplay"], readonly=True
            )
        except codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())
            task_join = None

    if (
        pol_doc is not None
        and cat_doc is not None
        and orig_doc is not None
        and cat_raw is not None
        and task_join is not None
    ):
        try:
            records.published_bundle(
                root_path,
                catalog_raw=cat_raw,
                scope_ids=None,
                task_join=task_join,
                extra_candidates=inflight_before_candidates,
            )
        except codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())
        except (OSError, RuntimeError, ValueError) as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(_diag(
                codec.ReasonCode.IDENTITY_UNPROVABLE,
                codec.Stage.BUNDLE,
                CATALOG_PATH,
                "valid published B-route bundle",
                str(exc)[:200],
                CATALOG_PATH,
            ))

    # Compute exact definition projection digests & live statuses for every master task.
    t_cache_key: tuple[str, str, str] | None = None
    if (
        not authority_missing_or_corrupt
        and triplet_raw_digests.get(TRIPLET["master"]) is not None
        and triplet_raw_digests.get(TRIPLET["back"]) is not None
        and triplet_raw_digests.get(TRIPLET["gameplay"]) is not None
    ):
        t_cache_key = (
            str(triplet_raw_digests[TRIPLET["master"]]),
            str(triplet_raw_digests[TRIPLET["back"]]),
            str(triplet_raw_digests[TRIPLET["gameplay"]]),
        )
    triplet_entry = None
    if t_cache_key is not None:
        with _EXIT_GATE_CACHE_LOCK:
            triplet_entry = _TRIPLET_PROJECTION_CACHE.get(t_cache_key)
    if triplet_entry is not None:
        cached_tp, cached_ts, triplet_projection_digest = triplet_entry
        task_projections = dict(cached_tp)
        task_statuses = dict(cached_ts)
    else:
        task_projections = {}
        task_statuses = {}
        for tid in sorted(master_by_id):
            m_row = master_by_id[tid]
            task_statuses[str(tid)] = str(m_row.get("status", ""))
            b_rows = back_by_id.get(tid, [])
            g_rows = gameplay_by_id.get(tid, [])
            if b_rows or g_rows:
                try:
                    proj_obj = {
                        "master": protection.task_definition_projection(m_row),
                        "back": [protection.task_definition_projection(row) for row in b_rows],
                        "gameplay": [protection.task_definition_projection(row) for row in g_rows],
                    }
                    task_projections[tid] = codec.canonical_digest(proj_obj)
                except codec.CodecError as exc:
                    authority_missing_or_corrupt = True
                    diagnostics.append(exc.diagnostic.to_dict())

        triplet_projection_digest = codec.canonical_digest({
            "projections": {str(k): v for k, v in sorted(task_projections.items())},
            "statuses": task_statuses,
        })
        if t_cache_key is not None and not authority_missing_or_corrupt:
            stored_tp = (
                dict(task_projections),
                dict(task_statuses),
                triplet_projection_digest,
            )
            with _EXIT_GATE_CACHE_LOCK:
                if len(_TRIPLET_PROJECTION_CACHE) >= 16:
                    _TRIPLET_PROJECTION_CACHE.clear()
                _TRIPLET_PROJECTION_CACHE[t_cache_key] = stored_tp

    # 3. Verify catalog publications & optional governed exit-closure proofs.
    if cat_doc is not None:
        pub_plans, pub_bindings, receipts_by_op, committed_pub_digests, cat_pub_corrupt = _index_catalog_publications(
            root_path, cat_doc, diagnostics,
        )
        if cat_pub_corrupt:
            authority_missing_or_corrupt = True
    else:
        pub_plans, pub_bindings, receipts_by_op, committed_pub_digests = {}, {}, {}, []

    if pol_doc is not None:
        closure_proofs, closure_proof_digests, closure_corrupt = _load_exit_closure_proofs(
            root_path, pol_doc, pol_dg, receipts_by_op, diagnostics,
        )
        if closure_corrupt:
            authority_missing_or_corrupt = True
    else:
        closure_proofs, closure_proof_digests = {}, []

    # 4. Inspect active pending operations & unresolved legacy journals.
    pending_state_unknown = False
    active_pending_ops: list[dict[str, Any]] = []
    unresolved_legacy_journals: list[dict[str, Any]] = []
    pending_index_raw, pending_index_err = _safe_read_bytes(
        root_path, f"{op_scope.STORE}/pending.json", optional=True,
    )
    if pending_index_err is not None:
        pending_state_unknown = True
        diagnostics.append(pending_index_err)
    try:
        raw_active = journal.active_operation_inventory(root_path)
        for op in raw_active:
            op_id = op.get("operation_id")
            frozen = op.get("frozen") if isinstance(op.get("frozen"), dict) else {}
            active_pending_ops.append({
                "operation_id": op_id,
                "state": op.get("state"),
                "schema_version": op.get("schema_version"),
                "scope_ids": sorted(frozen.get("scope_ids") or []),
                "frozen_digest": op.get("frozen_digest"),
                "next_governance_entrypoint": "b-route-adoption",
            })
            diagnostics.append(_diag(
                codec.ReasonCode.PENDING,
                codec.Stage.BUNDLE,
                str(op_id),
                "zero unresolved active B-route pending operations",
                {"state": op.get("state"), "scope_ids": sorted(frozen.get("scope_ids") or [])},
                f"{op_scope.STORE}/pending.json",
            ))
    except codec.CodecError as exc:
        pending_state_unknown = True
        diagnostics.append(exc.diagnostic.to_dict())
    except (OSError, ValueError) as exc:
        pending_state_unknown = True
        diagnostics.append(_diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            "active_operation_inventory",
            "readable active operation inventory",
            str(exc)[:200],
            f"{op_scope.STORE}/pending.json",
        ))

    try:
        legacy_routes = op_scope.legacy_recovery_routes(root_path)
        for lr in legacy_routes:
            unresolved_legacy_journals.append(lr)
            diagnostics.append(_diag(
                codec.ReasonCode.PENDING,
                codec.Stage.BUNDLE,
                str(lr.get("run_id")),
                "zero unresolved legacy Capability/MVG apply journals",
                lr,
                lr.get("resume_ref"),
            ))
    except codec.CodecError as exc:
        pending_state_unknown = True
        diagnostics.append(exc.diagnostic.to_dict())
    except (OSError, ValueError) as exc:
        pending_state_unknown = True
        diagnostics.append(_diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            "legacy_recovery_routes",
            "readable legacy apply journals",
            str(exc)[:200],
            op_scope.CAP_PENDING,
        ))

    active_op_state_digest = codec.canonical_digest({
        "pending_index_raw_digest": codec.raw_digest(pending_index_raw) if pending_index_raw is not None else None,
        "pending_state_unknown": bool(pending_state_unknown),
        "active_pending_ops": active_pending_ops,
        "unresolved_legacy_journals": unresolved_legacy_journals,
    })

    # 5. Load & validate policy.frozen_a_refs snapshot(s).
    if pol_doc is not None:
        frozen_inv = _load_frozen_a_inventory(root_path, pol_doc, orig_doc, diagnostics)
    else:
        frozen_inv = {
            "valid": False,
            "snapshot_count": 0,
            "ref_digests": [],
            "expected_tasks": {},
            "expected_candidates": {},
        }
    expected_legacy_tasks: dict[int, dict[str, Any]] = frozen_inv["expected_tasks"]
    expected_legacy_cands: dict[int, dict[str, Any]] = frozen_inv["expected_candidates"]
    expected_legacy_ids: set[int] = set(expected_legacy_tasks) | set(expected_legacy_cands)

    # 6. Enforce unique task_id rows & 3-way reverse consistency (origins <-> catalog.task_index <-> active bindings).
    origins_by_id: dict[int, dict[str, Any]] = {}
    duplicate_origin_ids: set[int] = set()
    if orig_doc is not None and isinstance(orig_doc.get("tasks"), list):
        for row in orig_doc["tasks"]:
            if isinstance(row, dict) and type(row.get("task_id")) is int:
                tid = row["task_id"]
                if tid in origins_by_id:
                    authority_missing_or_corrupt = True
                    duplicate_origin_ids.add(tid)
                    diagnostics.append(_diag(
                        codec.ReasonCode.MAPPING_MISMATCH,
                        codec.Stage.SCHEMA,
                        f"task:{tid}",
                        "unique task_id in task-origins.v1.json",
                        "duplicate_origin_task_id",
                        ORIGINS_PATH,
                    ))
                origins_by_id[tid] = row

    catalog_task_index_by_id: dict[int, dict[str, Any]] = {}
    duplicate_catalog_task_ids: set[int] = set()
    if cat_doc is not None:
        if not isinstance(cat_doc.get("task_index"), list):
            authority_missing_or_corrupt = True
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_TYPE,
                codec.Stage.SCHEMA,
                "catalog.task_index",
                "list of catalog task_index entries",
                type(cat_doc.get("task_index")).__name__,
                CATALOG_PATH,
            ))
        else:
            for row in cat_doc["task_index"]:
                if isinstance(row, dict) and type(row.get("task_id")) is int:
                    tid = row["task_id"]
                    if tid in catalog_task_index_by_id:
                        authority_missing_or_corrupt = True
                        duplicate_catalog_task_ids.add(tid)
                        diagnostics.append(_diag(
                            codec.ReasonCode.MAPPING_MISMATCH,
                            codec.Stage.SCHEMA,
                            f"task:{tid}",
                            "unique task_id in catalog.task_index",
                            "duplicate_catalog_task_index_id",
                            CATALOG_PATH,
                        ))
                    catalog_task_index_by_id[tid] = row

    expected_from_bindings: dict[int, dict[str, Any]] = {}
    for (bpath, bdg), binfo in sorted(pub_bindings.items()):
        bdoc = binfo.get("doc")
        if not isinstance(bdoc, dict):
            continue
        pref = bdoc.get("plan_ref")
        plan_pair = (
            (pref["path"], pref["digest"])
            if isinstance(pref, dict) and type(pref.get("path")) is str and type(pref.get("digest")) is str
            else None
        )
        for mapping in bdoc.get("task_mappings") or []:
            if isinstance(mapping, dict) and type(mapping.get("task_id")) is int:
                tid = mapping["task_id"]
                slot = expected_from_bindings.setdefault(
                    tid,
                    {"plan_pairs": set(), "binding_pairs": set(), "mappings": []},
                )
                if plan_pair is not None:
                    slot["plan_pairs"].add(plan_pair)
                slot["binding_pairs"].add((bpath, bdg))
                slot["mappings"].append((bpath, mapping))

    three_way_mismatch_reasons: dict[int, list[str]] = {}
    if orig_doc is not None and cat_doc is not None:
        for tid in sorted(set(origins_by_id) | set(catalog_task_index_by_id) | set(expected_from_bindings)):
            t_reasons: list[str] = []
            if tid in duplicate_origin_ids:
                t_reasons.append("duplicate_task_id_in_origins")
            if tid in duplicate_catalog_task_ids:
                t_reasons.append("duplicate_task_id_in_catalog_task_index")
            if tid not in origins_by_id:
                t_reasons.append("missing_from_origins_tasks")
            if tid not in catalog_task_index_by_id:
                t_reasons.append("missing_from_catalog_task_index")
            if tid not in expected_from_bindings:
                t_reasons.append("missing_from_active_binding_task_mappings")
            else:
                exp_plans = expected_from_bindings[tid]["plan_pairs"]
                exp_binds = expected_from_bindings[tid]["binding_pairs"]
                if tid in origins_by_id:
                    o_row = origins_by_id[tid]
                    o_plans = {(r.get("path"), r.get("digest")) for r in (o_row.get("plan_refs") or []) if isinstance(r, dict)}
                    o_binds = {(r.get("path"), r.get("digest")) for r in (o_row.get("binding_refs") or []) if isinstance(r, dict)}
                    if o_plans != exp_plans:
                        t_reasons.append("origins_plan_refs_mismatch")
                    if o_binds != exp_binds:
                        t_reasons.append("origins_binding_refs_mismatch")
                if tid in catalog_task_index_by_id:
                    c_row = catalog_task_index_by_id[tid]
                    c_plans = {(r.get("path"), r.get("digest")) for r in (c_row.get("plan_refs") or []) if isinstance(r, dict)}
                    c_binds = {(r.get("path"), r.get("digest")) for r in (c_row.get("binding_refs") or []) if isinstance(r, dict)}
                    if c_plans != exp_plans:
                        t_reasons.append("catalog_task_index_plan_refs_mismatch")
                    if c_binds != exp_binds:
                        t_reasons.append("catalog_task_index_binding_refs_mismatch")
                for bpath, mapping in expected_from_bindings[tid]["mappings"]:
                    vrefs = mapping.get("view_refs")
                    if not isinstance(vrefs, list) or not vrefs:
                        t_reasons.append(f"empty_view_refs:{bpath}")
                    else:
                        seen_views: set[str] = set()
                        for vr in vrefs:
                            vname = vr.get("view") if isinstance(vr, dict) else None
                            bid = vr.get("business_id") if isinstance(vr, dict) else None
                            if vname not in ("back", "gameplay") or type(bid) is not str:
                                t_reasons.append(f"invalid_view_ref:{bpath}")
                                continue
                            if vname in seen_views:
                                t_reasons.append(f"duplicate_view_ref:{bpath}:{vname}")
                            seen_views.add(vname)
                            view_rows = back_by_id.get(tid, []) if vname == "back" else gameplay_by_id.get(tid, [])
                            if not any(r.get("id") == bid and r.get("taskmaster_id") == tid for r in view_rows):
                                t_reasons.append(f"unresolved_view_ref:{bpath}:{vname}:{bid}")
            if t_reasons:
                authority_missing_or_corrupt = True
                three_way_mismatch_reasons[tid] = t_reasons
                diagnostics.append(_diag(
                    codec.ReasonCode.MAPPING_MISMATCH,
                    codec.Stage.BUNDLE,
                    f"task:{tid}",
                    "3-way consistent origins.tasks <-> catalog.task_index <-> active binding.task_mappings with valid view_refs",
                    t_reasons,
                    CATALOG_PATH,
                ))

    source_ref_digests: dict[str, str | None] = {}
    b_origin_tasks: list[dict[str, Any]] = []
    governed_migrated_to_b: list[dict[str, Any]] = []
    completed_with_proven_exit_closure: list[dict[str, Any]] = []
    active_a_blocking_exit: list[dict[str, Any]] = []
    unknown_or_unproven: list[dict[str, Any]] = []

    all_task_ids = sorted(
        set(master_by_id)
        | expected_legacy_ids
        | set(origins_by_id)
        | set(catalog_task_index_by_id)
        | set(expected_from_bindings)
    )

    for tid in all_task_ids:
        in_master = tid in master_by_id
        in_back = tid in back_by_id
        in_gameplay = tid in gameplay_by_id
        in_origins = tid in origins_by_id
        in_frozen_a = tid in expected_legacy_ids
        live_status = master_by_id[tid].get("status") if in_master else None

        # Pure B-origin task (created under B, never in frozen-A snapshot).
        if in_origins and not in_frozen_a:
            if not in_master or (not in_back and not in_gameplay):
                unknown_or_unproven.append({
                    "task_id": tid,
                    "classification": "unknown_or_unproven",
                    "owning_scope": f"task:{tid}",
                    "status": live_status,
                    "reason": "b_origin_task_missing_from_triplet",
                    "reason_code": codec.ReasonCode.MAPPING_MISMATCH.value,
                    "next_governance_entrypoint": "b-route-task-compile",
                })
                diagnostics.append(_diag(
                    codec.ReasonCode.MAPPING_MISMATCH,
                    codec.Stage.BUNDLE,
                    f"task:{tid}",
                    "B-origin task present in tasks.json and at least one business view",
                    {"in_master": in_master, "in_back": in_back, "in_gameplay": in_gameplay},
                    ORIGINS_PATH,
                ))
                continue
            b_ok, b_reasons = _verify_b_origin_entry(
                root_path, origins_by_id[tid], pub_plans, pub_bindings, source_ref_digests,
            )
            if tid in three_way_mismatch_reasons:
                b_reasons = [*b_reasons, *three_way_mismatch_reasons[tid]]
                b_ok = False
            if b_ok:
                b_origin_tasks.append({
                    "task_id": tid,
                    "status": live_status,
                    "owning_scope": f"task:{tid}",
                    "plan_refs": [p["path"] for p in origins_by_id[tid]["plan_refs"]],
                    "binding_refs": [b["path"] for b in origins_by_id[tid]["binding_refs"]],
                })
            else:
                unknown_or_unproven.append({
                    "task_id": tid,
                    "classification": "unknown_or_unproven",
                    "owning_scope": f"task:{tid}",
                    "status": live_status,
                    "reason": "b_origin_provenance_incomplete",
                    "details": b_reasons,
                    "reason_code": codec.ReasonCode.UNPUBLISHED.value,
                    "next_governance_entrypoint": "b-route-task-compile",
                })
                diagnostics.append(_diag(
                    codec.ReasonCode.UNPUBLISHED,
                    codec.Stage.BUNDLE,
                    f"task:{tid}",
                    "valid published B-origin plan/binding/source refs",
                    b_reasons,
                    ORIGINS_PATH,
                ))
            continue

        # Anti-bypass 1: Frozen-A task deleted from Taskmaster tasks.json!
        if in_frozen_a and not in_master:
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": None,
                "reason": "deleted_from_taskmaster",
                "reason_code": codec.ReasonCode.IDENTITY_UNPROVABLE.value,
                "next_governance_entrypoint": "b-route-task-compile",
            })
            diagnostics.append(_diag(
                codec.ReasonCode.IDENTITY_UNPROVABLE,
                codec.Stage.BUNDLE,
                f"task:{tid}",
                "frozen-A task present in .taskmaster/tasks/tasks.json (no trace/task deletion bypass)",
                "deleted_from_taskmaster",
                TRIPLET["master"],
            ))
            continue

        # Anti-bypass 2: Triplet view desync (master task must map to at least one business view).
        if in_master and (not in_back and not in_gameplay):
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "reason": "triplet_view_missing",
                "reason_code": codec.ReasonCode.MAPPING_MISMATCH.value,
                "next_governance_entrypoint": "b-route-task-compile",
            })
            diagnostics.append(_diag(
                codec.ReasonCode.MAPPING_MISMATCH,
                codec.Stage.BUNDLE,
                f"task:{tid}",
                "task mapped to at least one Taskmaster business view (tasks_back.json or tasks_gameplay.json)",
                {"in_back": in_back, "in_gameplay": in_gameplay},
                TRIPLET["master"],
            ))
            continue

        # Anti-bypass 3: Orphan task in Taskmaster missing from both origins and frozen_a_refs.
        if not in_origins and not in_frozen_a:
            reason = "frozen_a_snapshot_unproven" if not frozen_inv["valid"] else "orphan_task_missing_from_origins_and_frozen_a"
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "reason": reason,
                "reason_code": codec.ReasonCode.IDENTITY_UNPROVABLE.value,
                "next_governance_entrypoint": "b-route-sources",
            })
            if frozen_inv["valid"]:
                diagnostics.append(_diag(
                    codec.ReasonCode.IDENTITY_UNPROVABLE,
                    codec.Stage.BUNDLE,
                    f"task:{tid}",
                    "task registered in task-origins.v1.json or policy.frozen_a_refs",
                    reason,
                    ORIGINS_PATH,
                ))
            continue

        # Legacy task IS in frozen-A snapshot AND in Taskmaster triplet.
        # Case 1: Governed migration to B (valid committed plan_refs + binding_refs + receipt in catalog).
        if in_origins:
            mig_ok, mig_reasons = _verify_b_origin_entry(
                root_path, origins_by_id[tid], pub_plans, pub_bindings, source_ref_digests,
            )
            if tid in three_way_mismatch_reasons:
                mig_reasons = [*mig_reasons, *three_way_mismatch_reasons[tid]]
                mig_ok = False
            if mig_ok:
                governed_migrated_to_b.append({
                    "task_id": tid,
                    "classification": "governed_migrated_to_b",
                    "owning_scope": f"task:{tid}",
                    "status": live_status,
                    "plan_refs": [p["path"] for p in origins_by_id[tid]["plan_refs"]],
                    "binding_refs": [b["path"] for b in origins_by_id[tid]["binding_refs"]],
                })
            else:
                unknown_or_unproven.append({
                    "task_id": tid,
                    "classification": "unknown_or_unproven",
                    "owning_scope": f"task:{tid}",
                    "status": live_status,
                    "reason": "incomplete_b_migration_proof",
                    "details": mig_reasons,
                    "reason_code": codec.ReasonCode.UNPUBLISHED.value,
                    "next_governance_entrypoint": "b-route-task-compile",
                })
                diagnostics.append(_diag(
                    codec.ReasonCode.UNPUBLISHED,
                    codec.Stage.BUNDLE,
                    f"task:{tid}",
                    "complete catalog-published B migration proof",
                    mig_reasons,
                    ORIGINS_PATH,
                ))
            continue

        # Legacy task not migrated to B: inspect frozen-A snapshot candidate & definition projection.
        snap_task = expected_legacy_tasks.get(tid)
        snap_cand = expected_legacy_cands.get(tid)
        if snap_task is None or snap_cand is None:
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "reason": "incomplete_frozen_a_snapshot_entry",
                "reason_code": codec.ReasonCode.IDENTITY_UNPROVABLE.value,
                "next_governance_entrypoint": "b-route-sources",
            })
            diagnostics.append(_diag(
                codec.ReasonCode.IDENTITY_UNPROVABLE,
                codec.Stage.BUNDLE,
                f"task:{tid}",
                "both snapshot.tasks and snapshot.frozen_a.candidates entries",
                {"has_task": snap_task is not None, "has_candidate": snap_cand is not None},
                POLICY_PATH,
            ))
            continue

        blocking_reasons = snap_cand.get("blocking_reasons")
        frozen_def_dg = snap_task.get("definition_digest")
        cand_def_dg = snap_cand.get("definition_digest")
        live_def_dg = task_projections.get(tid)

        if not isinstance(blocking_reasons, list) or "historical_evidence_not_proven" in blocking_reasons:
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "reason": "historical_evidence_not_proven",
                "blocking_reasons": list(blocking_reasons) if isinstance(blocking_reasons, list) else None,
                "reason_code": codec.ReasonCode.IDENTITY_UNPROVABLE.value,
                "next_governance_entrypoint": "b-route-sources",
            })
            continue

        if frozen_def_dg != cand_def_dg or (live_def_dg is not None and live_def_dg != frozen_def_dg):
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "reason": "live_definition_drifted_from_frozen_a",
                "reason_code": codec.ReasonCode.INPUT_STALE.value,
                "next_governance_entrypoint": "b-route-sources",
            })
            diagnostics.append(_diag(
                codec.ReasonCode.INPUT_STALE,
                codec.Stage.BUNDLE,
                f"task:{tid}",
                frozen_def_dg,
                live_def_dg,
                TRIPLET["master"],
            ))
            continue

        # Case 2: Explicitly proven exit closure (NEVER satisfied by legacy status == "done" alone!).
        closure = closure_proofs.get(tid)
        if (
            closure is not None
            and live_status in ("done", "cancelled")
            and closure.get("status") == live_status
            and closure.get("definition_digest") == frozen_def_dg
            and live_def_dg == frozen_def_dg
        ):
            completed_with_proven_exit_closure.append({
                "task_id": tid,
                "classification": "completed_with_proven_exit_closure",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "proof_path": closure["proof_path"],
                "reviewed_by_operation_id": closure["reviewed_by_operation_id"],
            })
            continue

        # Case 3: Active A blocking exit (still relies on bounded legacy A operations / unmigrated).
        active_a_blocking_exit.append({
            "task_id": tid,
            "classification": "active_a_blocking_exit",
            "owning_scope": f"task:{tid}",
            "status": live_status,
            "reason": (
                "legacy_done_without_governed_exit_closure_or_b_migration"
                if live_status in ("done", "cancelled")
                else "incomplete_active_a_task"
            ),
            "blocking_reasons": list(blocking_reasons),
            "reason_code": codec.ReasonCode.CONFLICT.value,
            "next_governance_entrypoint": "b-route-task-compile",
        })

    # Add concise summary diagnostics for active-A and historical_evidence_not_proven sets.
    if active_a_blocking_exit:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "active_a_blocking_exit",
            "zero unmigrated active-A tasks without governed exit closure",
            {
                "count": len(active_a_blocking_exit),
                "sample_task_ids": [r["task_id"] for r in active_a_blocking_exit[:10]],
            },
            POLICY_PATH,
        ))
    unproven_hist_ids = [r["task_id"] for r in unknown_or_unproven if r.get("reason") == "historical_evidence_not_proven"]
    if unproven_hist_ids:
        diagnostics.append(_diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            "historical_evidence_not_proven",
            "zero legacy tasks with historical_evidence_not_proven",
            {
                "count": len(unproven_hist_ids),
                "sample_task_ids": unproven_hist_ids[:10],
            },
            POLICY_PATH,
        ))

    # 7. Check Story 5.8 default-B policy state & Story 4.10/5.7/5.8 recovery/migration counterexample proofs.
    switch_boundary = pol_doc.get("switch_boundary") if isinstance(pol_doc, dict) else None
    default_b_enabled = bool(
        not authority_missing_or_corrupt
        and isinstance(pol_doc, dict)
        and type(pol_doc.get("policy_revision")) is int
        and pol_doc["policy_revision"] >= 2
        and isinstance(switch_boundary, dict)
        and switch_boundary.get("default_route") == "B"
    )
    if not default_b_enabled and not authority_missing_or_corrupt:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            POLICY_PATH,
            {"default_route": "B", "policy_revision_min": 2},
            {
                "default_route": switch_boundary.get("default_route") if isinstance(switch_boundary, dict) else None,
                "policy_revision": pol_doc.get("policy_revision") if isinstance(pol_doc, dict) else None,
            },
            POLICY_PATH,
        ))

    recovery_check, recovery_digests = _check_recovery_and_migration_proofs(root_path, diagnostics)

    # 8. Assemble exact authority_digest_map and authority_digest BEFORE any reconsume check.
    authority_digest_map: dict[str, Any] = {
        "policy_raw_digest": pol_dg,
        "catalog_raw_digest": cat_dg,
        "origins_raw_digest": orig_dg,
        "triplet_raw_digests": triplet_raw_digests,
        "triplet_definition_projection_digest": triplet_projection_digest,
        "frozen_a_refs_digests": frozen_inv["ref_digests"],
        "committed_publication_digests": committed_pub_digests,
        "exit_closure_proof_digests": closure_proof_digests,
        "active_operation_state_digest": active_op_state_digest,
        "recovery_and_source_refs_digest": codec.canonical_digest({
            "recovery_digests": recovery_digests,
            "source_ref_digests": {k: source_ref_digests[k] for k in sorted(source_ref_digests)},
        }),
    }
    authority_digest = codec.canonical_digest(authority_digest_map)

    # 9. Early AC-4 drift check on prior_eligibility before spending time on consumer alignment probes.
    reconsume_state: dict[str, Any] = {
        "requested": prior_doc is not None or prior_err is not None,
        "prior_ref": prior_ref,
        "prior_authority_digest": prior_doc.get("authority_digest") if prior_doc is not None else None,
        "live_authority_digest": authority_digest,
        "verdict": "not_requested",
        "drifted_fields": [],
    }
    reconsume_stale = False
    if prior_err is not None:
        reconsume_state["verdict"] = "invalid_prior"
        reconsume_stale = True
    elif prior_doc is not None:
        prior_map = prior_doc["authority_digest_map"]
        drifted_fields = sorted(
            k for k in set(prior_map) | set(authority_digest_map)
            if prior_map.get(k) != authority_digest_map.get(k)
        )
        reconsume_state["drifted_fields"] = drifted_fields
        if prior_doc["authority_digest"] != authority_digest or drifted_fields:
            reconsume_stale = True
            reconsume_state["verdict"] = "stale"
            diagnostics.append(_diag(
                codec.ReasonCode.INPUT_STALE,
                codec.Stage.BUNDLE,
                "prior_a_exit_eligibility",
                prior_doc["authority_digest"],
                {"live_authority_digest": authority_digest, "drifted_fields": drifted_fields},
                prior_ref,
            ))

    # 10. Consumer alignment check via _b_route_consumer_alignment (full live probes on candidate_allow=True).
    candidate_allow = (
        not authority_missing_or_corrupt
        and not reconsume_stale
        and inflight_before_candidates is None
        and frozen_inv["valid"]
        and not pending_state_unknown
        and len(active_a_blocking_exit) == 0
        and len(unknown_or_unproven) == 0
        and (len(active_pending_ops) + len(unresolved_legacy_journals)) == 0
        and default_b_enabled
        and recovery_check["ok"]
    )
    consumer_alignment_summary: dict[str, Any]
    if authority_missing_or_corrupt or reconsume_stale:
        consumer_alignment_summary = {
            "checked": False,
            "ok": False,
            "live_probes_executed": False,
            "reason": "short_circuited_after_authority_corruption_or_stale_reconsume",
        }
        consumer_alignment_ok = False
    else:
        inflight_cache_key = (
            (str(root_path.resolve()), pol_dg, cat_dg, orig_dg)
            if (inflight_before_candidates is not None and not candidate_allow)
            else None
        )
        inflight_entry = None
        if inflight_cache_key is not None:
            with _EXIT_GATE_CACHE_LOCK:
                inflight_entry = _INFLIGHT_STATIC_ALIGN_CACHE.get(inflight_cache_key)
        if inflight_entry is not None:
            consumer_alignment_ok, consumer_alignment_summary, cached_align_diags = deepcopy(inflight_entry)
            diagnostics.extend(cached_align_diags)
        else:
            try:
                align_report = alignment.audit_b_route_consumer_alignment(
                    root_path,
                    probe_temp_contracts=candidate_allow,
                )
                if candidate_allow:
                    real_align_diags = list(align_report.get("diagnostics") or [])
                    consumer_alignment_ok = bool(align_report.get("ok") and len(real_align_diags) == 0)
                else:
                    real_align_diags = [
                        ad
                        for ad in (align_report.get("diagnostics") or [])
                        if not (
                            isinstance(ad, dict)
                            and ad.get("actual") == "skip_live_probes"
                            and ad.get("entity_id") in {"probe:live_probes_skipped", "clean_clone_without_logs"}
                        )
                    ]
                    ac1_ok = bool((align_report.get("consumer_matrix") or {}).get("ok"))
                    ac2_doc_ok = bool(
                        (((align_report.get("five_state_version_contract") or {}).get("migration_doc") or {}).get("ok"))
                    )
                    ac3_ok = bool((align_report.get("docs_skills_adr_alignment") or {}).get("ok"))
                    ac4_rep = align_report.get("git_layout_and_codec_audit") or {}
                    ac4_static_ok = bool(
                        ac4_rep.get("formal_schemas_present")
                        and ac4_rep.get("minimal_governance_files_present")
                        and ac4_rep.get("logs_excluded_from_knowledge_search")
                        and ac4_rep.get("zero_duplicate_codec_verified")
                        and ac4_rep.get("generic_b_route_ready_without_reward_hacks")
                    )
                    consumer_alignment_ok = bool(
                        ac1_ok and ac2_doc_ok and ac3_ok and ac4_static_ok and len(real_align_diags) == 0
                    )
                consumer_alignment_summary = {
                    "checked": True,
                    "ok": consumer_alignment_ok,
                    "live_probes_executed": bool(candidate_allow),
                    "status": "passed" if consumer_alignment_ok else "blocked",
                    "total_consumers": (align_report.get("consumer_matrix") or {}).get("total_consumers"),
                    "default_b_enabled": bool(default_b_enabled and consumer_alignment_ok),
                    "diagnostic_count": len(real_align_diags),
                }
                added_align_diags: list[dict[str, Any]] = []
                if not consumer_alignment_ok:
                    for ad in real_align_diags[:10]:
                        added_align_diags.append(ad)
                    if not real_align_diags:
                        added_align_diags.append(_diag(
                            codec.ReasonCode.CONFLICT,
                            codec.Stage.BUNDLE,
                            "story_4_9_consumer_alignment",
                            "Story 4.9 consumer alignment ok=True",
                            "blocked",
                            "docs/workflows/b-route-consumer-alignment.md",
                        ))
                    diagnostics.extend(added_align_diags)
                if inflight_cache_key is not None:
                    stored_align = deepcopy((
                        consumer_alignment_ok,
                        dict(consumer_alignment_summary),
                        list(added_align_diags),
                    ))
                    with _EXIT_GATE_CACHE_LOCK:
                        if len(_INFLIGHT_STATIC_ALIGN_CACHE) >= 32:
                            _INFLIGHT_STATIC_ALIGN_CACHE.clear()
                        _INFLIGHT_STATIC_ALIGN_CACHE[inflight_cache_key] = stored_align
            except (codec.CodecError, OSError, ValueError) as exc:
                consumer_alignment_ok = False
                consumer_alignment_summary = {
                    "checked": True,
                    "ok": False,
                    "error": str(exc)[:200],
                }
                diagnostics.append(
                    exc.diagnostic.to_dict()
                    if isinstance(exc, codec.CodecError)
                    else _diag(
                        codec.ReasonCode.CONFLICT,
                        codec.Stage.BUNDLE,
                        "story_4_9_consumer_alignment",
                        "readable Story 4.9 consumer alignment audit",
                        str(exc)[:200],
                        "docs/workflows/b-route-consumer-alignment.md",
                    )
                )

    # 11. Determine final eligibility_status: "allowed" | "blocked" | "unknown" | "stale".
    active_a_count = len(active_a_blocking_exit)
    unknown_count = len(unknown_or_unproven)
    migrated_count = len(governed_migrated_to_b)
    closure_count = len(completed_with_proven_exit_closure)
    pending_count = len(active_pending_ops) + len(unresolved_legacy_journals)

    unmet_conditions: list[dict[str, Any]] = []
    if authority_missing_or_corrupt:
        unmet_conditions.append({
            "condition": "authoritative_records_valid_and_consistent",
            "owning_scope": "policy:default",
            "next_governance_entrypoint": "b-route-a-exit-gate",
            "reason_code": codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    if not frozen_inv["valid"]:
        unmet_conditions.append({
            "condition": "frozen_a_refs_snapshot_valid",
            "owning_scope": "policy:default",
            "next_governance_entrypoint": "b-route-sources",
            "reason_code": codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    if active_a_count > 0:
        unmet_conditions.append({
            "condition": "zero_active_a_blocking_exit",
            "count": active_a_count,
            "owning_task_ids": [r["task_id"] for r in active_a_blocking_exit],
            "next_governance_entrypoint": "b-route-task-compile",
            "reason_code": codec.ReasonCode.CONFLICT.value,
        })
    if unknown_count > 0:
        unmet_conditions.append({
            "condition": "zero_unknown_or_unproven_legacy_tasks",
            "count": unknown_count,
            "owning_task_ids": [r["task_id"] for r in unknown_or_unproven],
            "next_governance_entrypoint": "b-route-sources",
            "reason_code": codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    unresolved_legacy_journal_ids = [
        str(lr.get("run_id") or lr.get("journal_path"))
        for lr in unresolved_legacy_journals
    ]
    if pending_count > 0 or pending_state_unknown:
        unmet_conditions.append({
            "condition": "zero_unresolved_pending_operations",
            "count": pending_count,
            "pending_operation_ids": [op["operation_id"] for op in active_pending_ops],
            "unresolved_legacy_journal_ids": unresolved_legacy_journal_ids,
            "next_governance_entrypoint": "b-route-adoption",
            "reason_code": codec.ReasonCode.PENDING.value if not pending_state_unknown else codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    if not default_b_enabled:
        unmet_conditions.append({
            "condition": "default_b_enabled_from_story_5_8",
            "owning_scope": "policy:default",
            "next_governance_entrypoint": "b-route-default-switch",
            "reason_code": codec.ReasonCode.CONFLICT.value,
        })
    if not recovery_check["ok"]:
        unmet_conditions.append({
            "condition": "recovery_and_migration_counterexample_proofs_valid",
            "issues": recovery_check["issues"],
            "next_governance_entrypoint": "b-route-e2e-matrix",
            "reason_code": codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    if consumer_alignment_summary["checked"] and not consumer_alignment_ok:
        unmet_conditions.append({
            "condition": "story_4_9_consumer_and_doc_alignment_ok",
            "owning_scope": "policy:default",
            "next_governance_entrypoint": "b-route-consumer-alignment",
            "reason_code": codec.ReasonCode.CONFLICT.value,
        })

    if reconsume_stale:
        eligibility_status = "stale"
        allowed = False
        reason_code = (
            prior_err["reason_code"]
            if prior_err is not None
            else codec.ReasonCode.INPUT_STALE.value
        )
    elif (
        authority_missing_or_corrupt
        or not frozen_inv["valid"]
        or pending_state_unknown
        or (active_a_count == 0 and unknown_count > 0)
    ):
        eligibility_status = "unknown"
        allowed = False
        reason_code = (
            diagnostics[0]["reason_code"]
            if diagnostics
            else codec.ReasonCode.IDENTITY_UNPROVABLE.value
        )
    elif (
        active_a_count > 0
        or unknown_count > 0
        or pending_count > 0
        or not default_b_enabled
        or not recovery_check["ok"]
        or not consumer_alignment_ok
    ):
        eligibility_status = "blocked"
        allowed = False
        if pending_count > 0 and active_a_count == 0:
            reason_code = codec.ReasonCode.PENDING.value
        else:
            reason_code = (
                diagnostics[0]["reason_code"]
                if diagnostics
                else codec.ReasonCode.CONFLICT.value
            )
    else:
        eligibility_status = "allowed"
        allowed = True
        reason_code = codec.ReasonCode.OK.value
        if prior_doc is not None:
            reconsume_state["verdict"] = "valid_reverified"

    if prior_doc is not None and not reconsume_stale and not allowed:
        eligibility_status = "stale"
        reconsume_state["verdict"] = "stale"
        reason_code = codec.ReasonCode.INPUT_STALE.value
        diagnostics.append(_diag(
            codec.ReasonCode.INPUT_STALE,
            codec.Stage.BUNDLE,
            "prior_a_exit_eligibility",
            "live eligibility remains allowed",
            {"live_status": "blocked_or_unknown", "unmet_count": len(unmet_conditions)},
            prior_ref,
        ))

    bounded_live_a_continuation = {
        "a_write_allowed": bool(switch_boundary.get("a_write_allowed")) if isinstance(switch_boundary, dict) else False,
        "allowed_a_operations": list(switch_boundary.get("allowed_a_operations") or []) if isinstance(switch_boundary, dict) else [],
        "default_route": switch_boundary.get("default_route") if isinstance(switch_boundary, dict) else None,
        "policy_revision": pol_doc.get("policy_revision") if isinstance(pol_doc, dict) else None,
        "bounded_continuation_only": not allowed,
    }

    invariants = {
        **STATIC_INVARIANTS,
        "default_b_enabled": default_b_enabled,
        "scope_leases_acquired": scope_leases_acquired,
    }

    story_5_10_handoff = {
        "story_5_10_recommended_status": "ready_for_governed_revocation_review" if allowed else "blocked",
        "next_governance_entrypoint": (
            "b-route-a-revocation"
            if allowed
            else (
                unmet_conditions[0]["next_governance_entrypoint"]
                if unmet_conditions
                else "b-route-sources"
            )
        ),
        "remaining_active_a_task_ids": [r["task_id"] for r in active_a_blocking_exit],
        "remaining_unknown_or_unproven_task_ids": [r["task_id"] for r in unknown_or_unproven],
        "unresolved_pending_operation_ids": [op["operation_id"] for op in active_pending_ops],
        "unresolved_legacy_journal_ids": unresolved_legacy_journal_ids,
        "requires_live_recheck_at_apply_boundary": True,
        "fixture_result_is_not_live_repo_retirement": True,
        "epic_5_completion_requires_story_5_10": True,
    }

    return {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "eligibility_status": eligibility_status,
        "allowed": allowed,
        "reason_code": reason_code,
        "lock_contended": False,
        "scope_leases_acquired": scope_leases_acquired,
        "authority_digest": authority_digest,
        "authority_digest_map": authority_digest_map,
        "default_b_enabled": default_b_enabled,
        "story_5_10_recommended_status": story_5_10_handoff["story_5_10_recommended_status"],
        "counts": {
            "total_taskmaster_tasks": len(master_by_id),
            "b_origin_task_count": len(b_origin_tasks),
            "total_legacy_a_count": len(governed_migrated_to_b) + len(completed_with_proven_exit_closure) + active_a_count + unknown_count,
            "expected_frozen_a_count": len(expected_legacy_ids),
            "governed_migrated_to_b_count": migrated_count,
            "completed_with_proven_exit_closure_count": closure_count,
            "active_a_count": active_a_count,
            "unknown_count": unknown_count,
            "historical_evidence_not_proven_count": len(unproven_hist_ids),
            "unresolved_pending_count": pending_count,
        },
        "classifications": {
            "b_origin_tasks": b_origin_tasks,
            "governed_migrated_to_b": governed_migrated_to_b,
            "completed_with_proven_exit_closure": completed_with_proven_exit_closure,
            "active_a_blocking_exit": active_a_blocking_exit,
            "unknown_or_unproven": unknown_or_unproven,
        },
        "pending_operations": {
            "active_b_route_operations": active_pending_ops,
            "unresolved_legacy_journals": unresolved_legacy_journals,
            "pending_state_unknown": pending_state_unknown,
        },
        "bounded_live_a_continuation": bounded_live_a_continuation,
        "recovery_and_migration_proofs": recovery_check,
        "consumer_alignment": consumer_alignment_summary,
        "reconsume": reconsume_state,
        "unmet_conditions": unmet_conditions,
        "story_5_10_handoff": story_5_10_handoff,
        "diagnostics": diagnostics,
        **STATIC_INVARIANTS,
        "invariants": invariants,
    }


def evaluate_a_exit_eligibility(
    root: Path | str,
    *,
    prior_eligibility: dict[str, Any] | str | Path | None = None,
    require_scope_leases: bool = False,
    _leases_already_held: bool = False,
    _inflight_before_candidates: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Unified read-only A-exit eligibility gate and Story 5.10 apply-boundary re-check API."""
    root_path = observability._validate_root(root)

    prior_doc: dict[str, Any] | None = None
    prior_ref: str | None = None
    prior_err: dict[str, Any] | None = None
    if prior_eligibility is not None:
        prior_doc, prior_ref, prior_err = _load_prior_eligibility(root_path, prior_eligibility)

    try:
        lease_ctx = (
            op_scope.business_guard(root_path, _lease_scopes(root_path), review_only=True)
            if (require_scope_leases and not _leases_already_held)
            else nullcontext()
        )
        with lease_ctx:
            return _evaluate_unlocked(
                root_path,
                prior_doc=prior_doc,
                prior_ref=prior_ref,
                prior_err=prior_err,
                scope_leases_acquired=bool(require_scope_leases or _leases_already_held),
                inflight_before_candidates=_inflight_before_candidates,
            )
    except (codec.CodecError, OSError, ValueError) as err:
        if isinstance(err, codec.CodecError):
            rc_enum = err.diagnostic.reason_code
            diag = err.diagnostic.to_dict()
            is_busy = (
                rc_enum == codec.ReasonCode.CONFLICT
                and str(err.diagnostic.actual) in ("busy scope", "busy writer", "capability_coordinator_busy")
            )
        elif isinstance(err, ValueError):
            msg = str(err)
            if msg == "capability_coordinator_busy" or "busy" in msg.lower():
                is_busy = True
                rc_enum = codec.ReasonCode.CONFLICT
                diag = _diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.BUNDLE,
                    POLICY_TARGET_SCOPE,
                    "available business lease",
                    "busy scope",
                    op_scope.STORE,
                )
            elif any(tok in msg.lower() for tok in ("reparse", "outside_repo", "path_invalid", "alias")):
                is_busy = False
                rc_enum = codec.ReasonCode.UNSAFE_PATH
                diag = _diag(
                    codec.ReasonCode.UNSAFE_PATH,
                    codec.Stage.PATH,
                    POLICY_TARGET_SCOPE,
                    "safe business lease path without reparse points",
                    msg[:200],
                    op_scope.STORE,
                )
            else:
                is_busy = False
                rc_enum = codec.ReasonCode.IDENTITY_UNPROVABLE
                diag = _diag(
                    codec.ReasonCode.IDENTITY_UNPROVABLE,
                    codec.Stage.BUNDLE,
                    POLICY_TARGET_SCOPE,
                    "valid business scope lease state",
                    msg[:200],
                    op_scope.STORE,
                )
        else:
            winerr = getattr(err, "winerror", None)
            if winerr in (32, 33):
                is_busy = True
                rc_enum = codec.ReasonCode.CONFLICT
                diag = _diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.BUNDLE,
                    POLICY_TARGET_SCOPE,
                    "available business lease",
                    "busy scope",
                    op_scope.STORE,
                )
            else:
                is_busy = False
                rc_enum = codec.ReasonCode.READ_ERROR
                diag = _diag(
                    codec.ReasonCode.READ_ERROR,
                    codec.Stage.PATH,
                    POLICY_TARGET_SCOPE,
                    "readable business scope lease directory",
                    str(err)[:200],
                    op_scope.STORE,
                )

        if is_busy:
            lease_status = "blocked"
            reconsume_verdict = "rejected_locked"
        elif rc_enum == codec.ReasonCode.PENDING:
            lease_status = "stale" if prior_eligibility is not None else "blocked"
            reconsume_verdict = "stale" if prior_eligibility is not None else "rejected_pending"
        else:
            lease_status = "stale" if prior_eligibility is not None else "unknown"
            reconsume_verdict = (
                "invalid_prior"
                if prior_err is not None
                else ("stale" if prior_eligibility is not None else "rejected_lease_error")
            )

        diags = [prior_err, diag] if prior_err is not None else [diag]
        invariants = {
            **STATIC_INVARIANTS,
            "default_b_enabled": False,
            "scope_leases_acquired": False,
        }
        return {
            "schema_version": SCHEMA_VERSION,
            "ok": False,
            "eligibility_status": lease_status,
            "allowed": False,
            "reason_code": rc_enum.value,
            "lock_contended": is_busy,
            "scope_leases_acquired": False,
            "authority_digest": None,
            "authority_digest_map": None,
            "default_b_enabled": False,
            "story_5_10_recommended_status": "blocked",
            "reconsume": {
                "requested": prior_eligibility is not None,
                "prior_ref": prior_ref,
                "verdict": reconsume_verdict,
                "drifted_fields": [],
            },
            "unmet_conditions": [
                {
                    "condition": "shared_business_scope_lease_available",
                    "owning_scope": POLICY_TARGET_SCOPE,
                    "next_governance_entrypoint": "b-route-a-exit-gate",
                    "reason_code": rc_enum.value,
                }
            ],
            "story_5_10_handoff": {
                "story_5_10_recommended_status": "blocked",
                "next_governance_entrypoint": "b-route-a-exit-gate",
                "remaining_active_a_task_ids": [],
                "remaining_unknown_or_unproven_task_ids": [],
                "unresolved_pending_operation_ids": [],
                "unresolved_legacy_journal_ids": [],
                "requires_live_recheck_at_apply_boundary": True,
                "fixture_result_is_not_live_repo_retirement": True,
                "epic_5_completion_requires_story_5_10": True,
            },
            "diagnostics": diags,
            **STATIC_INVARIANTS,
            "invariants": invariants,
        }


GATE_RESERVED_REPORT_PREFIXES: tuple[str, ...] = (
    "logs/b-route",
    "logs/ci/b-route-protection",
    "logs/ci/b-route-source",
    "logs/ci/capability-planning",
    *alignment.ALIGNMENT_RESERVED_REPORT_PREFIXES,
)


def _is_gate_reserved_report_path(cleaned: str) -> bool:
    folded = cleaned.replace("\\", "/").casefold()
    if alignment._is_alignment_reserved_report_path(folded):
        return True
    for prefix in GATE_RESERVED_REPORT_PREFIXES:
        p_folded = prefix.casefold()
        if folded == p_folded or folded.startswith(p_folded + "/"):
            return True
    if folded.startswith("logs/ci/b-route-source") or "/b-route-source" in folded:
        return True
    parts = folded.split("/")
    if len(parts) >= 4 and parts[0] == "logs" and parts[1] == "ci":
        sub = parts[3]
        if sub == "b-route-protection" or sub.startswith("b-route-source"):
            return True
    return False


def validate_gate_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    target, cleaned, root_path = observability.validate_reserved_log_write_path(
        root, report_rel, suffix=".json", field="report",
    )
    if _is_gate_reserved_report_path(cleaned):
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            "report",
            "path outside reserved operational and producer log directories",
            cleaned,
            cleaned,
        ))
    if os.path.lexists(target):
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.CONFLICT,
            codec.Stage.TARGET,
            "report",
            "non-existing report path (no overwrite)",
            cleaned,
            cleaned,
        ))
    return target, cleaned, root_path


def write_gate_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    target, cleaned, root_path = validate_gate_report_path(root, report_rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        observability._check_ancestors_no_reparse(root_path, target)
        inventory.no_reparse(target)
    except ValueError as exc:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            "report",
            "report parent and target without symlink or reparse point",
            str(exc)[:200],
            cleaned,
        )) from exc
    payload["report_path"] = cleaned
    data = (json.dumps(payload, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n").encode("utf-8")
    try:
        with open(target, "xb") as handle:
            handle.write(data)
    except FileExistsError as exc:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.CONFLICT,
            codec.Stage.TARGET,
            "report",
            "non-existing report path (no overwrite)",
            cleaned,
            cleaned,
        )) from exc
    except OSError as exc:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.READ_ERROR,
            codec.Stage.TARGET,
            "report",
            "writable non-reserved report path",
            str(exc)[:200],
            cleaned,
        )) from exc
    return target
