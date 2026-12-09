"""Evidence reuse runtime origin proof."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _resolve_verified_origin_run_dir(
    _owner, root_res: Path, prior_run_dir: Path, prior_entry: dict[str, Any],
) -> tuple[Path | None, str]:
    """Return the exact allowed run directory for raw reports and command_record."""
    mvg_logs_root = (root_res / "logs" / "ci" / "mvg-acceptance").resolve()
    prior_run_res = prior_run_dir.resolve()
    if prior_entry.get("reused") is True:
        origin_run_id = str(prior_entry.get("reused_from_run_id") or "").strip()
        if (
            not origin_run_id
            or "/" in origin_run_id
            or "\\" in origin_run_id
            or origin_run_id in {".", ".."}
        ):
            return None, "Chained reused entry has invalid reused_from_run_id"
        origin_dir = mvg_logs_root / origin_run_id
        try:
            _owner._check_ancestors_no_reparse(origin_dir, stop_at=root_res)
            if not origin_dir.is_dir() or origin_dir.is_symlink():
                return None, f"Chained origin run directory missing: {origin_run_id}"
            _owner.inventory.no_reparse(origin_dir)
            origin_res = origin_dir.resolve()
        except (OSError, ValueError) as exc:
            return None, f"Unsafe chained origin run directory: {exc}"
        if origin_res.parent != mvg_logs_root:
            return None, f"Chained origin run directory escapes logs/ci/mvg-acceptance/: {origin_run_id}"
        origin_receipt = origin_res / "coverage-receipt.json"
        if not origin_receipt.is_file() or origin_receipt.is_symlink():
            return None, f"Chained origin run missing sealed coverage-receipt.json: {origin_run_id}"
        try:
            _owner.inventory.no_reparse(origin_receipt)
            origin_doc = _owner.codec.strict_json_loads(origin_receipt.read_bytes())
        except (OSError, ValueError, _owner.codec.CodecError) as exc:
            return None, f"Chained origin coverage-receipt.json unreadable: {exc}"
        if not _owner.verify_receipt_seal(origin_doc):
            return None, f"Chained origin coverage-receipt.json failed seal check: {origin_run_id}"
        return origin_res, "ok"
    return prior_run_res, "ok"


def _reverify_raw_reports(
    _owner, root: Path, prior_run_dir: Path, prior_entry: dict[str, Any], *, kind: str,
    expected: str, min_tests: int,
) -> tuple[bool, dict[str, Any], str]:
    """Re-parse raw .trx / results.xml reports from disk; reject tampered summaries or foreign sibling dirs."""
    root_res = root.resolve()
    mvg_logs_root = (root_res / "logs" / "ci" / "mvg-acceptance").resolve()
    allowed_run_dir, origin_reason = _owner._resolve_verified_origin_run_dir(root_res, prior_run_dir, prior_entry)
    if allowed_run_dir is None:
        return False, {}, origin_reason

    raw_report_paths = list(prior_entry.get("report_paths") or [])
    if not raw_report_paths and isinstance(prior_entry.get("evidence"), dict):
        raw_report_paths = list(prior_entry["evidence"].get("reports") or [])
    if not raw_report_paths:
        return False, {}, "Prior test entry declares no raw report_paths"

    resolved_reports: list[Path] = []
    for raw_rp in raw_report_paths:
        if not isinstance(raw_rp, str) or not raw_rp.strip():
            return False, {}, "Invalid empty report path in prior test entry"
        rp = Path(raw_rp)
        if not rp.is_absolute():
            rp = root_res / rp
        try:
            _owner._check_ancestors_no_reparse(rp, stop_at=root_res)
            if _owner.os.path.lexists(rp):
                _owner.inventory.no_reparse(rp)
            if rp.is_symlink():
                return False, {}, f"Report path is a symlink/reparse point: {raw_rp}"
            rp_res = rp.resolve()
        except (OSError, ValueError) as exc:
            return False, {}, f"Unsafe report path {raw_rp}: {exc}"
        # Raw reports MUST reside inside the verified owning run directory (never an arbitrary sibling run dir!).
        if allowed_run_dir not in rp_res.parents or mvg_logs_root not in rp_res.parents:
            return False, {}, f"Report path escapes owning run directory boundary: {raw_rp}"
        if not rp_res.is_file():
            return False, {}, f"Raw test report missing on disk: {raw_rp}"
        resolved_reports.append(rp_res)

    # Verify reports via read_test_evidence against their common parent inside the step dir.
    common_parent = Path(_owner.os.path.commonpath([str(p.parent) for p in resolved_reports]))
    if common_parent == root_res or common_parent == mvg_logs_root or common_parent == allowed_run_dir:
        return False, {}, "Report paths do not share a bounded step directory"
    if allowed_run_dir not in common_parent.parents:
        return False, {}, "Report common parent escapes owning run directory"
    recheck = _owner.read_test_evidence(common_parent, kind, expected, min_tests)
    if not recheck.get("passed"):
        return False, recheck, f"Raw test report failed re-verification: {recheck.get('reason')}"
    return True, recheck, "verified"


def _extract_original_timestamp(
    _owner, root: Path, prior_entry: dict[str, Any], prior_receipt: dict[str, Any] | None,
    prior_summary: dict[str, Any] | None,
) -> str:
    """Extract the original execution ISO timestamp without refreshing it to now()."""
    for key in ("original_executed_at", "finished_at", "executed_at"):
        val = prior_entry.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    cmd_rec = prior_entry.get("command_record")
    if isinstance(cmd_rec, str) and cmd_rec.strip():
        cp = Path(cmd_rec)
        if not cp.is_absolute():
            cp = root / cp
        try:
            if cp.is_file() and not cp.is_symlink():
                _owner.inventory.no_reparse(cp)
                cdoc = _owner.codec.strict_json_loads(cp.read_bytes())
                if isinstance(cdoc, dict) and isinstance(cdoc.get("finished_at"), str) and cdoc["finished_at"].strip():
                    return cdoc["finished_at"].strip()
        except (OSError, ValueError, _owner.codec.CodecError):
            pass
    for container in (prior_receipt, prior_summary):
        if isinstance(container, dict):
            val = container.get("finished_at")
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ""
