"""Read committed catalog references and validate owned proof files."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _load_existing_tasks(m, root_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[int, set[str]]]:
    """Load master tasks plus all three triplet views (tasks.json, tasks_back.json, tasks_gameplay.json)."""
    master_rows: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []
    statuses_by_tid: dict[int, set[str]] = {}

    tasks_file = root_path / ".taskmaster" / "tasks" / "tasks.json"
    if tasks_file.is_file():
        try:
            doc = m.codec.strict_json_loads(tasks_file.read_text(encoding="utf-8"))
            rows = (doc.get("master") or {}).get("tasks") or []
            for r in rows:
                if isinstance(r, dict):
                    master_rows.append(r)
                    all_rows.append(r)
                    if type(r.get("id")) is int:
                        statuses_by_tid.setdefault(r["id"], set()).add(str(r.get("status") or "").strip().lower())
        except Exception:
            pass

    for view_name in ("tasks_back.json", "tasks_gameplay.json"):
        vfile = root_path / ".taskmaster" / "tasks" / view_name
        if not vfile.is_file():
            continue
        try:
            vrows = m.codec.strict_json_loads(vfile.read_text(encoding="utf-8"))
            if isinstance(vrows, list):
                for vr in vrows:
                    if isinstance(vr, dict):
                        all_rows.append(vr)
                        if type(vr.get("taskmaster_id")) is int:
                            statuses_by_tid.setdefault(vr["taskmaster_id"], set()).add(
                                str(vr.get("status") or "").strip().lower()
                            )
        except Exception:
            pass

    return master_rows, all_rows, statuses_by_tid


def _is_synonymous_with_existing(
    m,
    proposed_title: str,
    proposed_flow_ids: set[str],
    proposed_req_ids: set[str],
    *,
    existing_tasks: list[dict[str, Any]],
    covered_flow_req_pairs: set[tuple[str, str]],
) -> dict[str, Any] | None:
    if proposed_flow_ids and proposed_req_ids:
        for fid in proposed_flow_ids:
            for rid in proposed_req_ids:
                if (fid, rid) in covered_flow_req_pairs:
                    return {"reason": "flow_and_requirement_already_covered", "flow_id": fid, "requirement_id": rid}
    ptoks = m._tokens(proposed_title)
    if not ptoks:
        return None
    for row in existing_tasks:
        ttoks = m._tokens(f"{row.get('title', '')} {row.get('description', '')} {row.get('summary', '')}")
        if not ttoks:
            continue
        overlap = len(ptoks & ttoks) / max(1, len(ptoks))
        if overlap >= 0.75:
            return {
                "reason": "synonymous_title_with_existing_task",
                "existing_task_id": row.get("taskmaster_id") or row.get("id"),
                "existing_title": row.get("title"),
                "overlap": round(overlap, 3),
            }
    return None


def _load_committed_b_context(m, root_path: Path) -> dict[str, Any]:
    """Read-only load of committed B-route catalog, plans, bindings, and origins."""
    out: dict[str, Any] = {
        "has_bundle": False,
        "plans": {},
        "bindings": {},
        "origins": None,
        "plan_paths": {},
        "binding_paths": {},
        "errors": [],
    }
    catalog_rel = m.records.CATALOG_PATH
    try:
        catalog_path = m.inventory.safe_input(root_path.resolve(), catalog_rel, allow_logs=False)
    except (m.codec.CodecError, ValueError, OSError) as exc:
        out["errors"].append(
            m._diag(
                m.codec.ReasonCode.UNSAFE_PATH,
                stage=m.codec.Stage.PATH,
                expected="safe repository-contained catalog.v1.json",
                actual=f"{type(exc).__name__}: {exc}",
                resume_ref=catalog_rel,
            )
        )
        return out
    if not catalog_path.is_file():
        return out

    try:
        _read_catalog_bundle(m, root_path, catalog_path, catalog_rel, out)
    except (m.codec.CodecError, OSError, ValueError) as exc:
        if isinstance(exc, m.codec.CodecError):
            out["errors"].append(exc.diagnostic.to_dict())
        else:
            out["errors"].append(
                m._diag(
                    m.codec.ReasonCode.READ_ERROR,
                    stage=m.codec.Stage.BUNDLE,
                    expected="valid published B-route catalog bundle",
                    actual=f"{type(exc).__name__}: {exc}",
                    resume_ref=catalog_rel,
                )
            )
    return out


def _verify_owned_ref_files(m, root_path: Path, ref_list: list[Any], *, label: str) -> tuple[bool, list[str], str | None]:
    """Verify live owned ref files exist, are repository-contained/non-reparse, and match declared raw_digest."""
    verified_paths: list[str] = []
    for ref_obj in ref_list:
        if not isinstance(ref_obj, dict):
            continue
        files = ref_obj.get("files") or []
        for f in files:
            if not isinstance(f, dict) or not f.get("path"):
                continue
            raw_p = str(f["path"])
            target, canon_rel, path_err = m._resolve_contained_path(
                root_path, raw_p, label=label, entity_id=raw_p
            )
            if path_err is not None or target is None or canon_rel is None:
                return False, [], f"unsafe_{label}_path:{raw_p}"
            if not target.is_file():
                return False, [], f"missing_{label}_file:{canon_rel}"
            try:
                m.inventory.no_reparse(target)
                live_digest = m.codec.raw_digest(target.read_bytes())
            except (m.codec.CodecError, OSError, ValueError):
                return False, [], f"unreadable_{label}_file:{canon_rel}"
            expected_digest = str(f.get("raw_digest") or "").strip()
            if expected_digest and live_digest != expected_digest:
                return False, [], f"digest_mismatch_{label}:{canon_rel}"
            verified_paths.append(canon_rel)
    if not verified_paths:
        return False, [], f"missing_live_{label}"
    return True, sorted(set(verified_paths)), None


def _plan_non_ui_proof_valid(
    m,
    root_path: Path,
    *,
    plan_doc: dict[str, Any],
    binding_doc: dict[str, Any],
    flow_doc: dict[str, Any] | None,
    bucket_cfg: dict[str, Any],
    impl_objects: list[dict[str, Any]],
    target_tids: set[int] | None,
) -> tuple[bool, dict[str, Any]]:
    """Determine whether a target slice has legal committed non-UI proof (never auto-skip on missing fields)."""
    ui_impl_objs = [o for o in impl_objects if o.get("kind") in {"scene", "binding", "adapter"}]
    if ui_impl_objs:
        return False, {"reason": "ui_implementation_objects_present", "count": len(ui_impl_objs)}

    if bucket_cfg:
        audience = str(bucket_cfg.get("audience") or "").strip().lower()
        cand_mode = str(bucket_cfg.get("candidate_mode") or "").strip().lower()
        surfaces = [str(s).strip() for s in (bucket_cfg.get("suggested_surfaces") or []) if str(s).strip()]
        if audience == "player-facing" and cand_mode != "audit-only" and surfaces:
            return False, {"reason": "profile_bucket_requires_player_facing_surfaces", "surfaces": surfaces}

    ok_proofs, proof_paths, proof_err = m._verify_owned_ref_files(
        root_path, list(plan_doc.get("adoption_proof_refs") or []), label="adoption_proof_refs"
    )
    if not ok_proofs:
        return False, {"reason": proof_err or "missing_live_adoption_proof_refs"}

    scoped_req_ids = _pure_domain_requirements(m, binding_doc, target_tids)
    if flow_doc is None and (not (plan_doc.get("definitions", {}).get("flows") or []) or scoped_req_ids is not None):
        return _check_non_flow_proof(m, root_path, plan_doc, binding_doc, scoped_req_ids, proof_paths)
    if isinstance(flow_doc, dict):
        return _check_non_ui_flow_proof(m, plan_doc, binding_doc, flow_doc, proof_paths)
    return False, {"reason": "no_committed_non_ui_proof"}


def _read_catalog_bundle(m, root_path: Path, catalog_path: Path, catalog_rel: str, out: dict[str, Any]) -> None:
    m.inventory.no_reparse(catalog_path)
    catalog = m.codec.strict_json_loads(catalog_path.read_bytes())
    if not isinstance(catalog, dict) or catalog.get("schema_version") != "newrouge.b-route-catalog.v1":
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.SCHEMA_MISMATCH,
                m.codec.Stage.SCHEMA,
                "catalog",
                "newrouge.b-route-catalog.v1",
                catalog.get("schema_version") if isinstance(catalog, dict) else type(catalog).__name__,
                catalog_rel,
            )
        )
    origins_ref = catalog.get("origins_ref")
    if isinstance(origins_ref, dict):
        _orel, odoc = _read_verified_ref(m, root_path, origins_ref)
        out["origins"] = odoc

    plan_refs: list[dict[str, Any]] = []
    binding_refs: list[dict[str, Any]] = []
    for head in catalog.get("scope_heads") or []:
        if isinstance(head, dict):
            plan_refs.extend(r for r in (head.get("plan_refs") or []) if isinstance(r, dict))
            binding_refs.extend(r for r in (head.get("binding_refs") or []) if isinstance(r, dict))
    for trow in catalog.get("task_index") or []:
        if isinstance(trow, dict):
            plan_refs.extend(r for r in (trow.get("plan_refs") or []) if isinstance(r, dict))
            binding_refs.extend(r for r in (trow.get("binding_refs") or []) if isinstance(r, dict))

    _load_catalog_refs(m, root_path, plan_refs, out["plans"], out["plan_paths"])
    _load_catalog_refs(m, root_path, binding_refs, out["bindings"], out["binding_paths"])
    out["has_bundle"] = True


def _load_catalog_refs(m, root_path: Path, refs: list[dict[str, Any]], payloads: dict, paths: dict) -> None:
    for ref in refs:
        entity_id = str(ref.get("entity_id") or "").strip()
        if not entity_id or entity_id in payloads:
            continue
        rel, doc = _read_verified_ref(m, root_path, ref)
        if rel and doc is not None:
            paths[entity_id] = rel
            payloads[entity_id] = doc


def _read_verified_ref(m, root_path: Path, ref_obj: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    rel = m._norm_rel(str(ref_obj.get("path") or ""))
    if not rel:
        return None, None
    fpath = m.inventory.safe_input(root_path.resolve(), rel, allow_logs=False)
    m.inventory.no_reparse(fpath)
    if not fpath.is_file():
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.FILE_NOT_FOUND,
                m.codec.Stage.REFERENCE,
                str(ref_obj.get("entity_id") or rel),
                rel,
                "missing",
                rel,
            )
        )
    raw = fpath.read_bytes()
    expected_digest = ref_obj.get("digest")
    if expected_digest and m.codec.raw_digest(raw) != expected_digest:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.DIGEST_MISMATCH,
                m.codec.Stage.REFERENCE,
                str(ref_obj.get("entity_id") or rel),
                expected_digest,
                m.codec.raw_digest(raw),
                rel,
            )
        )
    doc = m.codec.strict_json_loads(raw)
    return rel, doc if isinstance(doc, dict) else None


def _pure_domain_requirements(m, binding_doc, target_tids):
    scoped_req_ids: set[str] | None = None
    if target_tids:
        mapped_reqs: set[str] = set()
        mapped_flows: set[str] = set()
        mapped_parts: set[str] = set()
        for tm in binding_doc.get("task_mappings") or []:
            if int(tm.get("task_id") or 0) in target_tids:
                mapped_reqs.update(str(r) for r in (tm.get("requirement_ids") or []) if str(r).strip())
                mapped_flows.update(str(f) for f in (tm.get("flow_ids") or []) if str(f).strip())
                mapped_parts.update(str(p) for p in (tm.get("part_kinds") or []) if str(p).strip())
        if mapped_reqs and not mapped_flows and not (mapped_parts & {"scene", "binding", "csharp_adapter"}):
            scoped_req_ids = mapped_reqs
    return scoped_req_ids



def _check_non_flow_proof(m, root_path, plan_doc, binding_doc, scoped_req_ids, proof_paths):
    all_verifs = [v for v in (plan_doc.get("requirement_verification") or []) if isinstance(v, dict)]
    verifs = (
        [v for v in all_verifs if v.get("requirement_id") in scoped_req_ids]
        if scoped_req_ids is not None
        else all_verifs
    )
    allowed_non_flow = {"other_verification", "deferred"}
    if not verifs or not all(v.get("disposition") in allowed_non_flow for v in verifs):
        return False, {"reason": "not_pure_other_verification_or_deferred_scope"}
    app_by_req = {
        a.get("requirement_id"): a
        for a in (plan_doc.get("applicability") or [])
        if isinstance(a, dict) and a.get("requirement_id")
    }
    rationales: list[str] = []
    for v in verifs:
        arow = app_by_req.get(v.get("requirement_id")) or {}
        rat = str(arow.get("rationale") or v.get("rationale") or "").strip()
        if len(rat) < 12:
            return False, {"reason": "insufficient_non_ui_rationale"}
        rationales.append(rat)
    has_other = any(v.get("disposition") == "other_verification" for v in verifs)
    other_refs: list[Any] = list(binding_doc.get("other_verification_refs") or [])
    for v in verifs:
        arow = app_by_req.get(v.get("requirement_id")) or {}
        other_refs.extend(arow.get("other_verification_refs") or [])
    other_paths: list[str] = []
    if has_other:
        ok_other, other_paths, other_err = m._verify_owned_ref_files(
            root_path, other_refs, label="other_verification_refs"
        )
        if not ok_other:
            return False, {"reason": other_err or "missing_live_other_verification_refs"}
    elif other_refs:
        ok_other, other_paths, other_err = m._verify_owned_ref_files(
            root_path, other_refs, label="other_verification_refs"
        )
        if not ok_other:
            return False, {"reason": other_err or "invalid_other_verification_refs"}
    mode_name = "non_flow_other_verification" if has_other else "pure_domain_deferred"
    return True, {
        "mode": mode_name,
        "rationales": rationales,
        "adoption_proof_refs": proof_paths,
        "other_verification_refs": other_paths,
    }



def _check_non_ui_flow_proof(m, plan_doc, binding_doc, flow_doc, proof_paths):
    ui_block = flow_doc.get("ui") if isinstance(flow_doc.get("ui"), dict) else None
    if ui_block is None or ui_block.get("applicability") != "not_applicable":
        return False, {"reason": "flow_ui_not_declared_not_applicable"}
    ui_rationale = str(ui_block.get("rationale") or "").strip()
    if len(ui_rationale) < 12:
        return False, {"reason": "missing_substantive_flow_ui_rationale"}
    parts_by_kind = {p.get("kind"): p for p in (binding_doc.get("parts") or []) if isinstance(p, dict)}
    for ui_part in ("binding", "scene"):
        p = parts_by_kind.get(ui_part)
        if not p or p.get("applicability") != "not_applicable" or len(str(p.get("rationale") or "").strip()) < 10:
            return False, {"reason": f"part_{ui_part}_not_proven_not_applicable"}
    req_ids = set(flow_doc.get("requirement_ids") or [])
    for req in plan_doc.get("requirements") or []:
        if req.get("requirement_id") in req_ids:
            if m._UI_KEYWORD_RE.search(str(req.get("acceptance_intent") or "")):
                return False, {"reason": "requirement_demands_player_facing_ui", "requirement_id": req.get("requirement_id")}
    return True, {
        "mode": "flow_explicit_not_applicable",
        "rationales": [ui_rationale],
        "adoption_proof_refs": proof_paths,
        "other_verification_refs": [],
    }
