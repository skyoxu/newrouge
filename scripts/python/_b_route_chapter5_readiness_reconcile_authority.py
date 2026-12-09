"""Compare committed authority decisions and resolve acceptance evidence."""

from __future__ import annotations

from typing import Any
from types import SimpleNamespace


def _reconcile_authority_decisions(
    m,
    root_path, validated_tid, master_row, view_rows, loaded_bindings, decisions_doc, state, add_blocking,
):
    authority_scope, authority_scope_errors = m._extract_authority_scope_for_b_task(
        root_path,
        task_id=validated_tid,
        master_row=master_row,
        view_rows=view_rows,
        loaded_bindings=loaded_bindings,
        decisions=decisions_doc,
        planned_ref_paths=state.planned_obj_paths,
        other_verif_paths=state.other_verif_paths,
        extra_contract_refs=state.extra_contract_refs,
    )
    for aerr in authority_scope_errors:
        add_blocking(
            aerr,
            reason_code=m.codec.ReasonCode.UNRESOLVED_REFERENCE,
            rstage=str(aerr.get("return_stage") or "4"),
        )

    auth_by_ref = _index_authority_decisions(m, decisions_doc, add_blocking)
    authority_reconciliation = _review_authority_decisions(m, authority_scope, auth_by_ref, add_blocking)
    return authority_scope, authority_scope_errors, authority_reconciliation


def _index_authority_decisions(m, decisions_doc, add_blocking):
    raw_auth_decisions = decisions_doc.get("authority_decisions")
    auth_by_ref: dict[str, dict[str, Any]] = {}
    if "authority_decisions" in decisions_doc and raw_auth_decisions is not None:
        if type(raw_auth_decisions) is not list:
            add_blocking(
                {
                    "finding_type": "decisions_schema",
                    "status": "invalid_decisions_schema",
                    "priority": "P1",
                    "field": "authority_decisions",
                    "reason": "decisions.authority_decisions must be a list",
                },
                rstage="5",
            )
        else:
            seen_auth_keys: set[str] = set()
            for idx_a, row in enumerate(raw_auth_decisions):
                if type(row) is not dict:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "invalid_decisions_schema",
                            "priority": "P1",
                            "field": "authority_decisions",
                            "reason": f"decisions.authority_decisions[{idx_a}] must be an object",
                        },
                        rstage="5",
                    )
                    continue
                key = str(row.get("authority_ref") or "").strip().replace("\\", "/")
                if not key:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "invalid_decisions_schema",
                            "priority": "P1",
                            "field": "authority_decisions",
                            "reason": f"decisions.authority_decisions[{idx_a}] lacks nonempty authority_ref",
                        },
                        rstage="5",
                    )
                    continue
                canon_key = key.upper() if m._ADR_TOKEN_RE.fullmatch(key) else key
                if canon_key in seen_auth_keys:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "duplicate_decision_key",
                            "priority": "P1",
                            "field": "authority_decisions",
                            "authority_ref": key,
                            "reason": f"duplicate authority_decisions entry for {canon_key}",
                        },
                        rstage="5",
                    )
                    continue
                seen_auth_keys.add(canon_key)
                auth_by_ref[key] = row
                if m._ADR_TOKEN_RE.fullmatch(key):
                    auth_by_ref[key.upper()] = row
    return auth_by_ref



def _review_authority_decisions(m, authority_scope, auth_by_ref, add_blocking):
    authority_reconciliation: list[dict[str, Any]] = []
    authority_items = (
        [("overlay", item) for item in authority_scope["overlays"]]
        + [("adr", item) for item in authority_scope["adrs"]]
        + [("contract", item) for item in authority_scope["contracts"]]
    )
    for atype, item in authority_items:
        aref = str(item["ref"])
        dec = auth_by_ref.get(aref) or auth_by_ref.get(aref.upper()) or {}
        status = str(dec.get("status") or "").strip()
        rationale = str(dec.get("rationale") or "").strip()
        if status not in m.ALLOWED_AUTHORITY_STATUS or not m._is_substantive_text(rationale):
            status = "needs_human_decision"
        authority_reconciliation.append(
            {
                "authority_type": atype,
                "authority_ref": aref,
                "authority_sha256": item.get("sha256"),
                "planned": bool(item.get("planned", False)),
                "status": status,
                "rationale": rationale,
            }
        )
        if status == "conflict":
            add_blocking(
                {
                    "finding_type": "authority",
                    "status": "conflict_with_adr",
                    "authority_type": atype,
                    "authority_ref": aref,
                    "priority": "P1",
                    "reason": rationale,
                },
                rstage="4",
            )
        elif status == "needs_human_decision":
            add_blocking(
                {
                    "finding_type": "authority",
                    "status": "needs_human_decision",
                    "authority_type": atype,
                    "authority_ref": aref,
                    "priority": "P1",
                    "reason": f"authority compatibility not explicitly reviewed for {atype}:{aref}",
                },
                rstage="5",
            )
    return authority_reconciliation


def _authority_and_provenance(
    m,
    root_path, authority_scope, loaded_plans, view_rows, state,
):
    other_verif_paths = state.other_verif_paths
    bound_manifest_test_paths = state.bound_manifest_test_paths
    planned_test_paths = state.planned_test_paths
    planned_obj_paths = state.planned_obj_paths
    allowed_authority_tokens = (
        {str(x["ref"]) for x in authority_scope["overlays"]}
        | {str(x["ref"]) for x in authority_scope["contracts"]}
        | {str(x["ref"]) for x in authority_scope["adrs"]}
        | {str(x["path"]) for x in authority_scope["adrs"] if x.get("path")}
        | other_verif_paths
    )
    decision_referenced_file_digests: dict[str, dict[str, str]] = {}
    def _record_decision_file_digest(rel_candidate: str, rstage: str) -> None:
        try:
            rel_clean = m.preflight.path(rel_candidate.replace("\\", "/"))
            target = m.inventory.safe_input(root_path, rel_clean, allow_logs=False)
        except (m.codec.CodecError, ValueError, OSError):
            return
        if not target.is_file():
            return
        dg = m.codec.raw_digest(target.read_bytes())
        prior = decision_referenced_file_digests.get(rel_clean)
        effective_stage = rstage
        if prior is not None and m.STAGE_RANK.get(prior["return_stage"], 99) < m.STAGE_RANK.get(effective_stage, 99):
            effective_stage = prior["return_stage"]
        decision_referenced_file_digests[rel_clean] = {
            "raw_digest": dg,
            "return_stage": effective_stage,
        }

    def _is_valid_test_verification_ref(tref_raw: str) -> bool:
        try:
            trel = m.preflight.path(tref_raw.replace("\\", "/"))
        except m.codec.CodecError:
            return False
        if trel in bound_manifest_test_paths or trel in planned_test_paths:
            return True
        if trel in other_verif_paths:
            return (root_path / trel).is_file()
        if trel in planned_obj_paths:
            return False
        tfile = root_path / trel
        if not tfile.is_file():
            return False
        low = trel.casefold()
        if low.startswith(("game.core.tests/", "tests.godot/")) and low.endswith((".cs", ".gd")):
            return True
        if low.startswith("scripts/python/tests/") and low.endswith(".py"):
            return True
        parts = low.split("/")
        if any(p in ("tests", "test") for p in parts[:-1]) and low.endswith((".cs", ".gd", ".py")):
            return True
        return False
    provenance_paths, prov_line_re = _collect_committed_provenance(m, root_path, loaded_plans, view_rows)
    return SimpleNamespace(
        allowed_authority_tokens=allowed_authority_tokens,
        decision_referenced_file_digests=decision_referenced_file_digests,
        record_decision_file_digest=_record_decision_file_digest,
        is_valid_test_verification_ref=_is_valid_test_verification_ref,
        resolve_provenance_anchor=lambda raw: _resolve_3c_provenance_anchor(m,
            raw, root_path, provenance_paths, prov_line_re,
        ),
    )


def _collect_committed_provenance(m, root_path, loaded_plans, view_rows):
    committed_3c_provenance_paths: set[str] = {
        m.preflight.path(str(pref["path"]).replace("\\", "/"))
        for (pref, _praw, _pdoc) in loaded_plans.values()
        if type(pref) is dict and pref.get("path")
    }
    src_set_file = root_path / "docs/workflows/chapter3-source-set.json"
    if src_set_file.is_file():
        try:
            src_set_doc = m.codec.strict_json_loads(src_set_file.read_bytes())
            if type(src_set_doc) is dict:
                for sp in src_set_doc.get("active_sources") or []:
                    if type(sp) is str and sp.strip():
                        committed_3c_provenance_paths.add(m.preflight.path(sp.strip().replace("\\", "/")))
        except m.codec.CodecError:
            pass
    _prov_line_re = m.re.compile(r"^(.+):([1-9]\d*)$")
    for vrow in view_rows:
        for sref_raw in vrow.get("source_refs") or []:
            sref_txt = str(sref_raw or "").strip().replace("\\", "/")
            if not sref_txt:
                continue
            m_prov = _prov_line_re.fullmatch(sref_txt)
            sbase = m_prov.group(1) if m_prov else sref_txt
            try:
                sbase_clean = m.preflight.path(sbase)
            except m.codec.CodecError:
                continue
            if sbase_clean.startswith(
                ("docs/gdd/", "docs/prd/", ".taskmaster/docs/", "docs/planning/b-route/plans/")
            ):
                committed_3c_provenance_paths.add(sbase_clean)
    return committed_3c_provenance_paths, _prov_line_re


def _resolve_3c_provenance_anchor(m, tref_raw, root_path, committed_3c_provenance_paths, _prov_line_re):
    txt = tref_raw.strip().replace("\\", "/")
    m_prov = _prov_line_re.fullmatch(txt)
    base_txt = m_prov.group(1) if m_prov else txt
    try:
        base_rel = m.preflight.path(base_txt)
    except m.codec.CodecError:
        return None
    if base_rel in committed_3c_provenance_paths and (root_path / base_rel).is_file():
        return base_rel
    return None



def _record_authority_digests(m, authority_scope, _record_decision_file_digest):
    for item in authority_scope["overlays"]:
        if not item.get("planned") and item.get("ref"):
            _record_decision_file_digest(str(item["ref"]), "4")
    for item in authority_scope["adrs"]:
        if item.get("path"):
            _record_decision_file_digest(str(item["path"]), "4")
    for item in authority_scope["contracts"]:
        if item.get("planned"):
            continue
        if item.get("path"):
            _record_decision_file_digest(str(item["path"]), "4")
        for brow in item.get("bindings") or []:
            if type(brow) is dict and brow.get("path"):
                _record_decision_file_digest(str(brow["path"]), "4")
