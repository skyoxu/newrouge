"""Observability planning worker receipts."""

from __future__ import annotations

from pathlib import Path


def _observe_run_worker_projections(_owner, agg, rdir, _resolve_or_register_key, worker_proj_by_key):
    def _ingest_worker_file(pfile: Path, fallback_name: str) -> None:
        pdata, _psha, prel = _owner._read_strict_json(agg, pfile)
        if not isinstance(pdata, dict):
            return
        res_ids = pdata.get("reservation_ids")
        if isinstance(res_ids, list) and res_ids:
            for rid_item in res_ids:
                if isinstance(rid_item, str) and rid_item.strip():
                    dkey = _resolve_or_register_key(reservation_id=rid_item.strip())
                    if dkey is not None:
                        worker_proj_by_key.setdefault(dkey, []).append(prel)
            return
        num = _owner._first_nonneg_int(pdata.get("number"), pdata.get("dispatch_number"))
        dkey = _resolve_or_register_key(
            reservation_id=pdata.get("reservation_id"),
            request_identity=pdata.get("request_identity"),
            dispatch_id=pdata.get("dispatch_id"),
            number=num,
            fallback=fallback_name,
        )
        if dkey is not None:
            worker_proj_by_key.setdefault(dkey, []).append(prel)

    for proj_dir_name in ("candidates", "seg"):
        pdir = rdir / proj_dir_name
        for child in _owner._safe_children(pdir, agg, limit=100):
            if child.is_dir():
                for fname in ("lineage-execution.json", "projection.json"):
                    cand_file = child / fname
                    if _owner.os.path.lexists(cand_file):
                        _ingest_worker_file(cand_file, child.name)
                # Bounded 1-level child workspaces inside candidates/<label>/<sub_dir>/lineage-execution.json
                for sub in _owner._safe_children(child, agg, dirs_only=True, limit=20):
                    for rel_leaf in ("lineage-execution.json", "projection.json"):
                        lf = sub / rel_leaf
                        if _owner.os.path.lexists(lf):
                            _ingest_worker_file(lf, sub.name)
            elif child.suffix == ".json":
                _ingest_worker_file(child, child.stem)


def _observe_run_dispatch_receipts(_owner, agg, rdir, _resolve_or_register_key, receipts_by_key):
    dr_dir = rdir / "dispatch-receipts"
    for rfile in _owner._safe_children(dr_dir, agg, files_only=True, limit=200):
        m = _owner._DISPATCH_FILE_RE.fullmatch(rfile.name)
        if not m:
            continue
        rdata, rsha, rrel = _owner._read_strict_json(agg, rfile)
        if rdata is None:
            continue
        num = _owner._first_nonneg_int(rdata.get("number"), rdata.get("dispatch_number"))
        if num is None:
            num = int(m.group(1))
        dkey = _resolve_or_register_key(
            reservation_id=rdata.get("reservation_id"),
            request_identity=rdata.get("request_identity"),
            dispatch_id=rdata.get("dispatch_id"),
            number=num,
        )
        if dkey is not None:
            receipts_by_key[dkey] = (rdata, rsha, rrel)
