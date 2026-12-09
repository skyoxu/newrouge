"""Exit closure item evidence."""

from __future__ import annotations

def _verify_exit_closure_evidence(
    _owner, proofs_by_task, proof_digests, any_corrupt, diagnostics, fpath, root, live_dg, item, tid,
    ev_refs,
):
    ev_ok = True
    for ev in ev_refs:
        if not isinstance(ev, dict) or type(ev.get("path")) is not str or type(ev.get("raw_digest")) is not str:
            ev_ok = False
            break
        ev_raw, ev_err = _owner._safe_read_bytes(root, ev["path"])
        if ev_err is not None or ev_raw is None:
            ev_ok = False
            diagnostics.append(ev_err or _owner._diag(
                _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.REFERENCE,
                f"task:{tid}",
                ev["path"],
                "missing historical evidence ref",
                fpath,
            ))
            break
        ev_live_dg = _owner.codec.raw_digest(ev_raw)
        proof_digests.append({
            "path": ev["path"],
            "declared_raw_digest": ev["raw_digest"],
            "live_raw_digest": ev_live_dg,
        })
        if ev_live_dg != ev["raw_digest"]:
            ev_ok = False
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.REFERENCE,
                f"task:{tid}",
                ev["raw_digest"],
                ev_live_dg,
                ev["path"],
            ))
            break
    if not ev_ok:
        any_corrupt = True
        return True, any_corrupt
    if tid in proofs_by_task:
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            f"task:{tid}",
            "unique exit closure proof per task_id",
            "duplicate closure proof",
            fpath,
        ))
        return True, any_corrupt
    proofs_by_task[tid] = {
        **item,
        "proof_path": fpath,
        "proof_raw_digest": live_dg,
    }
    return False, any_corrupt
