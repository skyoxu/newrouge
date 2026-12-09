"""Source authority."""

from __future__ import annotations

def _verify_prior_task_and_committed_authority(
    _owner, diagnostics, root, plan_rel, plan_doc, commit_doc, strict_pre_3c,
):
    pre_created_count, pre_created_hits = _owner._count_pre_created_task_or_readiness(
        root, plan_doc, commit_doc, strict_pre_3c
    )
    if pre_created_count != 0:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "zero pre-created change Task, binding, or Chapter 5 readiness for Reward delta",
            pre_created_hits,
            plan_rel,
        ))

    # Verify committed authority digests on non-log repo files inside commit receipt
    committed_authority_verified = 0
    if isinstance(commit_doc, dict):
        for entry in commit_doc.get("authority") or []:
            if not isinstance(entry, dict):
                continue
            apath = entry.get("path")
            expected_dg = entry.get("after_digest")
            if type(apath) is not str or apath.startswith("logs/") or apath.startswith("docs/planning/b-route/commits/"):
                continue
            try:
                raw_a = _owner._safe_read_bytes(root, apath, allow_logs=False)
                actual_dg = _owner.codec.raw_digest(raw_a)
                if actual_dg != expected_dg:
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.DIGEST_MISMATCH,
                        _owner.codec.Stage.CONTENT,
                        apath,
                        expected_dg,
                        actual_dg,
                        apath,
                    ))
                else:
                    committed_authority_verified += 1
            except (OSError, ValueError) as exc:
                diagnostics.append(_owner._diag(
                    _owner._classify_read_exc(exc),
                    _owner.codec.Stage.PATH,
                    apath,
                    "readable committed authority file matching receipt digest",
                    str(exc)[:200],
                    apath,
                ))
    return pre_created_count, committed_authority_verified
