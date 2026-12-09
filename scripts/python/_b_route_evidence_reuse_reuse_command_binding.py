"""Evidence reuse reuse command binding."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_prior_test_command(_owner, root, prior_run_dir, prior_receipt, cand_label, test_id, _reject):
    prior_entries = list(prior_receipt.get("executed_tests") or [])

    matched_entry: dict[str, Any] | None = None
    for entry in prior_entries:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("id") or "") == test_id:
            matched_entry = entry
            break
    if matched_entry is None:
        _reject(cand_label, "test_not_found_in_prior_run", f"Test {test_id} was not executed in prior run")
        return None

    if matched_entry.get("status") != "passed" or int(matched_entry.get("exit_code", 1)) != 0:
        _reject(cand_label, "prior_test_not_passed", f"Prior test {test_id} did not pass cleanly")
        return None
    if int(matched_entry.get("failed_cases") or 0) > 0 or int(matched_entry.get("skipped_cases") or 0) > 0:
        _reject(cand_label, "prior_test_not_passed", f"Prior test {test_id} had failed or skipped cases")
        return None

    # Verify command_record exists, has no reparse points, and resides inside logs/ci/mvg-acceptance/ owning run dir!
    root_res = root.resolve()
    mvg_logs_root = (root_res / "logs" / "ci" / "mvg-acceptance").resolve()
    allowed_origin_dir, origin_err = _owner._resolve_verified_origin_run_dir(root_res, prior_run_dir, matched_entry)
    if allowed_origin_dir is None:
        _reject(cand_label, "corrupt_or_invalid_raw_report", origin_err)
        return None
    cmd_rec_path = matched_entry.get("command_record")
    if not isinstance(cmd_rec_path, str) or not cmd_rec_path.strip():
        _reject(cand_label, "missing_command_record", "Prior entry lacks command_record")
        return None
    cp = Path(cmd_rec_path)
    if not cp.is_absolute():
        cp = root_res / cp
    try:
        _owner._check_ancestors_no_reparse(cp, stop_at=root_res)
        if _owner.os.path.lexists(cp):
            _owner.inventory.no_reparse(cp)
        cp_res = cp.resolve()
    except (OSError, ValueError) as exc:
        _reject(cand_label, "unsafe_command_record", f"Unsafe command_record path: {exc}")
        return None
    if mvg_logs_root not in cp_res.parents or allowed_origin_dir not in cp_res.parents:
        _reject(cand_label, "unsafe_command_record", "Prior command_record escapes logs/ci/mvg-acceptance/ owning run directory")
        return None
    if not cp_res.is_file():
        _reject(cand_label, "missing_command_record", "Prior command_record file is missing")
        return None
    try:
        cdoc = _owner.codec.strict_json_loads(cp_res.read_bytes())
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        _reject(cand_label, "corrupt_command_record", f"Prior command_record is unreadable: {exc}")
        return None
    return (matched_entry, cdoc)
