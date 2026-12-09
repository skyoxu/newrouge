"""Source plan coverage."""

from __future__ import annotations

def _verify_reward_plan_source_binding(
    _owner, diagnostics, root, recomputed_manifest_digest, source_manifest_digest, plan_rel, plan_id,
    plan_doc,
):
    src_id = plan_doc.get("source_identity")
    if isinstance(src_id, dict):
        source_manifest_digest = src_id.get("source_manifest_digest")
        expected_m_dg = recomputed_manifest_digest or (
            _owner.EXPECTED_SOURCE_MANIFEST_DIGEST if plan_id == _owner.DEFAULT_PLAN_ID else None
        )
        if expected_m_dg is not None and source_manifest_digest != expected_m_dg:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.CONTENT,
                plan_rel,
                expected_m_dg,
                source_manifest_digest,
                plan_rel,
            ))
        elif plan_id == _owner.DEFAULT_PLAN_ID and source_manifest_digest != _owner.EXPECTED_SOURCE_MANIFEST_DIGEST:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.CONTENT,
                plan_rel,
                _owner.EXPECTED_SOURCE_MANIFEST_DIGEST,
                source_manifest_digest,
                plan_rel,
            ))
        elif type(source_manifest_digest) is not str or not source_manifest_digest.startswith("sha256:"):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                _owner.codec.Stage.CONTENT,
                plan_rel,
                "sha256 source_manifest_digest",
                source_manifest_digest,
                plan_rel,
            ))
        for ref_key in ("manifest_ref", "ledger_ref"):
            ref_obj = src_id.get(ref_key)
            if isinstance(ref_obj, dict):
                for frow in ref_obj.get("files") or []:
                    if isinstance(frow, dict) and type(frow.get("path")) is str:
                        fpath = frow["path"]
                        if fpath.startswith("logs/"):
                            try:
                                raw_f = _owner._safe_read_bytes(root, fpath, allow_logs=True)
                                actual_dg = _owner.codec.raw_digest(raw_f)
                                if actual_dg != frow.get("raw_digest"):
                                    diagnostics.append(_owner._diag(
                                        _owner.codec.ReasonCode.DIGEST_MISMATCH,
                                        _owner.codec.Stage.REFERENCE,
                                        fpath,
                                        frow.get("raw_digest"),
                                        actual_dg,
                                        plan_rel,
                                    ))
                            except FileNotFoundError:
                                pass
                            except (OSError, ValueError) as exc:
                                diagnostics.append(_owner._diag(
                                    _owner._classify_read_exc(exc),
                                    _owner.codec.Stage.PATH,
                                    fpath,
                                    "readable retained source manifest/ledger file",
                                    str(exc)[:200],
                                    plan_rel,
                                ))
    return source_manifest_digest


def _verify_requirements_and_non_task_dispositions(
    _owner, diagnostics, requirement_ids, source_block_ids, non_task_sinks, prior_req_ids, plan_rel,
    plan_doc,
):
    reqs = plan_doc.get("requirements") or []
    if not isinstance(reqs, list) or len(reqs) != 9:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "9 accounted requirements covering all Story 5.1/5.2 source blocks",
            len(reqs) if isinstance(reqs, list) else type(reqs).__name__,
            plan_rel,
        ))
    else:
        for item in reqs:
            if not isinstance(item, dict):
                continue
            rid = item.get("requirement_id")
            sbs = item.get("source_block_ids") or []
            intent = item.get("acceptance_intent")
            sinks = item.get("non_task_sinks") or []
            priors = item.get("prior_requirement_ids") or []
            if type(rid) is str and _owner._REQ_ID_RE.fullmatch(rid):
                requirement_ids.append(rid)
            else:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.INVALID_TYPE,
                    _owner.codec.Stage.CONTENT,
                    plan_rel,
                    "valid RQ-* requirement_id",
                    rid,
                    plan_rel,
                ))
            if not isinstance(sbs, list) or not sbs or not all(
                type(s) is str and _owner._SB_ID_RE.fullmatch(s) for s in sbs
            ):
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                    _owner.codec.Stage.CONTENT,
                    rid or plan_rel,
                    "nonempty SB-* source_block_ids",
                    sbs,
                    plan_rel,
                ))
            else:
                source_block_ids.extend(sbs)
            if type(intent) is not str or not intent.strip():
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                    _owner.codec.Stage.CONTENT,
                    rid or plan_rel,
                    "nonempty acceptance_intent",
                    intent,
                    plan_rel,
                ))
            for sk in sinks:
                if type(sk) is str:
                    non_task_sinks.add(sk)
            for pr in priors:
                if type(pr) is str:
                    prior_req_ids.add(pr)


def _check_source_coverage_denominators(
    _owner, diagnostics, recomputed_block_ids, requirement_ids, source_block_ids, non_task_sinks,
    unresolved_dispositions, plan_rel, plan_doc,
):
    if recomputed_block_ids and not set(source_block_ids).issubset(recomputed_block_ids):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "all requirement source_block_ids present in recomputed 14-block source ledger",
            sorted(set(source_block_ids) - recomputed_block_ids),
            plan_rel,
        ))

    missing_sinks = [sk for sk in _owner.REQUIRED_NON_TASK_SINKS if sk not in non_task_sinks]
    if missing_sinks:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            list(_owner.REQUIRED_NON_TASK_SINKS),
            sorted(non_task_sinks),
            plan_rel,
        ))

    coverage = plan_doc.get("coverage_table") or []
    cov_by_req = {
        row.get("requirement_id"): row for row in coverage if isinstance(row, dict)
    }
    for rid in requirement_ids:
        cov_row = cov_by_req.get(rid)
        if not cov_row or cov_row.get("disposition") not in ("flow", "other_verification"):
            unresolved_dispositions.append(rid)
    if unresolved_dispositions:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "all requirements covered by flow or other_verification without unresolved gaps",
            unresolved_dispositions,
            plan_rel,
        ))
