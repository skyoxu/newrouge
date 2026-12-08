"""Evaluate governed slices and reuse validated obligations."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _evaluate_slices(m, slice_api, io, chapter7_profile_path, ui_evidence):
    slice_targets: list[str | None] = list(io.norm_slices) if io.norm_slices else [None]
    slice_evals: list[dict[str, Any]] = []
    try:
        for s_arg in slice_targets:
            slice_evals.append(
                slice_api.evaluate_chapter7_slice(
                    io.repo_root,
                    flow_id=io.norm_flow_id or None,
                    slice_name=s_arg,
                    profile_path=chapter7_profile_path,
                    ui_evidence=ui_evidence or None,
                    delivery_profile=io.delivery_profile,
                )
            )
    except Exception as exc:
        err_msg = f"b_route_slice_evaluation_error:{type(exc).__name__}:{exc}"
        return [], err_msg
    return slice_evals, None



def _build_reuse(m, slice_evals, norm_slices):
    reused_obligation_matchers=[]
    all_slices_ok = all(se.get("ok") is True for se in slice_evals)
    reused_all: list[dict[str, Any]] = []
    seen_reused_keys: set[tuple[Any, ...]] = set()
    if all_slices_ok:
        for se in slice_evals:
            for rev in se.get("reused_ui_obligations") or []:
                rkey = (
                    rev.get("flow_id"),
                    rev.get("task_id"),
                    rev.get("obligation_id"),
                    rev.get("test_path"),
                )
                if rkey in seen_reused_keys:
                    continue
                seen_reused_keys.add(rkey)
                reused_all.append(rev)
                anchors: set[str] = set()
                for anc_raw in (
                    rev.get("flow_id"),
                    rev.get("obligation_id"),
                    *(rev.get("requirement_ids") or []),
                ):
                    anc_s = str(anc_raw or "").strip().lower()
                    if anc_s:
                        anchors.add(anc_s)
                test_stem = Path(str(rev.get("test_path") or "")).stem.replace("_", " ")
                obl_toks = m._reuse_tokens(
                    " ".join(
                        [
                            str(rev.get("flow_id") or "").replace("-", " "),
                            str(rev.get("obligation_id") or "").replace("-", " ").replace("_", " "),
                            test_stem,
                            " ".join(str(r) for r in (rev.get("requirement_ids") or [])),
                        ]
                    )
                )
                reused_obligation_matchers.append({"anchors": anchors, "tokens": obl_toks})
    first_eval = slice_evals[0] if slice_evals else {}
    b_route_reuse_summary = {
        "route": first_eval.get("route") if all_slices_ok else "blocked",
        "slice_ok": all_slices_ok,
        "target_slice": first_eval.get("target_slice"),
        "target_slices": list(norm_slices),
        "target_flow_id": first_eval.get("target_flow_id"),
        "reused_obligation_count": len(reused_all),
        "synonymous_duplicates_prevented": 0,
        "global_knowledge_refresh": "not_performed",
        "runtime_verified": False,
        "default_b_enabled": False,
    }
    return reused_obligation_matchers, b_route_reuse_summary
