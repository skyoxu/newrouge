"""Defect routing disguise preserved tests."""

from __future__ import annotations


def _check_live_bound_test_integrity(_owner, root_path, di, obligations, violations, entity_id):
    deleted_paths = {_owner._norm_rel(p) for p in list(di.get("deleted_paths") or []) if str(p).strip()}
    for tpath in obligations.get("implemented_test_files") or []:
        tfile = root_path / tpath
        if tpath in deleted_paths or not tfile.is_file():
            violations.append(
                {
                    "kind": "bound_test_deleted",
                    "owning_stage": "5",
                    "diagnostic": _owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        stage=_owner.codec.Stage.TARGET,
                        entity_id=entity_id,
                        expected={"bound_test_present": True, "path": tpath, "return_stage": "5"},
                        actual={"bound_test_present": False, "deleted": True, "path": tpath, "return_stage": "5"},
                        resume_ref=tpath,
                    ),
                }
            )
            continue
        try:
            text = tfile.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        skip_hits = _owner._scan_text_for_skip(text)
        if skip_hits:
            violations.append(
                {
                    "kind": "bound_test_skipped_or_disabled",
                    "owning_stage": "5",
                    "diagnostic": _owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        stage=_owner.codec.Stage.CONTENT,
                        entity_id=entity_id,
                        expected={"skipped_tests": [], "path": tpath, "return_stage": "5"},
                        actual={"skip_attributes": skip_hits, "path": tpath, "return_stage": "5"},
                        resume_ref=tpath,
                    ),
                }
            )
        gutted_reason = _owner._detect_gutted_test_file(tpath, text)
        if gutted_reason:
            violations.append(
                {
                    "kind": "bound_test_gutted_or_empty",
                    "owning_stage": "5",
                    "diagnostic": _owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        stage=_owner.codec.Stage.CONTENT,
                        entity_id=entity_id,
                        expected={"executable_bound_tests_preserved": True, "path": tpath, "return_stage": "5"},
                        actual={"gutted_reason": gutted_reason, "path": tpath, "return_stage": "5"},
                        resume_ref=tpath,
                    ),
                }
            )


def _check_proposed_bound_test_integrity(_owner, root_path, di, violations, entity_id):
    for tedit in list(di.get("proposed_test_edits") or []):
        if not isinstance(tedit, dict):
            continue
        tpath = _owner._norm_rel(str(tedit.get("path") or ""))
        if tedit.get("deleted") is True:
            violations.append(
                {
                    "kind": "bound_test_deleted",
                    "owning_stage": "5",
                    "diagnostic": _owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        stage=_owner.codec.Stage.TARGET,
                        entity_id=entity_id,
                        expected={"bound_test_deleted": False, "path": tpath, "return_stage": "5"},
                        actual={"bound_test_deleted": True, "path": tpath, "return_stage": "5"},
                        resume_ref=tpath or None,
                    ),
                }
            )
            continue
        content = str(tedit.get("content") or "")
        skip_hits = _owner._scan_text_for_skip(content)
        if tedit.get("skipped_tests"):
            skip_hits.extend(str(x) for x in tedit["skipped_tests"])
        if skip_hits:
            violations.append(
                {
                    "kind": "bound_test_skipped_or_disabled",
                    "owning_stage": "5",
                    "diagnostic": _owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        stage=_owner.codec.Stage.CONTENT,
                        entity_id=entity_id,
                        expected={"skipped_tests": [], "path": tpath, "return_stage": "5"},
                        actual={"skip_attributes": skip_hits, "path": tpath, "return_stage": "5"},
                        resume_ref=tpath or None,
                    ),
                }
            )
        if "content" in tedit:
            prev_text: str | None = None
            if tpath and (root_path / tpath).is_file():
                try:
                    prev_text = (root_path / tpath).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    prev_text = None
            gutted_reason = _owner._detect_gutted_test_file(tpath or "test.cs", content, previous_content=prev_text)
            if gutted_reason:
                violations.append(
                    {
                        "kind": "bound_test_gutted_or_empty",
                        "owning_stage": "5",
                        "diagnostic": _owner._diag(
                            _owner.codec.ReasonCode.CONFLICT,
                            stage=_owner.codec.Stage.CONTENT,
                            entity_id=entity_id,
                            expected={"executable_bound_tests_preserved": True, "path": tpath, "return_stage": "5"},
                            actual={"gutted_reason": gutted_reason, "path": tpath, "return_stage": "5"},
                            resume_ref=tpath or None,
                        ),
                    }
                )
