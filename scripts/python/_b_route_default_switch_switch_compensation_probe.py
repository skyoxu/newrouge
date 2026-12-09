"""Switch compensation probe."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_post_switch_compensation_probe(_owner, root: Path) -> dict[str, Any]:
    """Verify in an isolated temp copy that a committed default-B policy compensates cleanly preserving post-edits/status/B origins."""
    diagnostics: list[dict[str, _owner.Any]] = []
    with _owner.tempfile.TemporaryDirectory(prefix="nr-b-post-switch-comp-") as td:
        iso = _owner.Path(td) / "workspace"
        iso.mkdir()
        _owner._materialize_isolated_governance_workspace(root, iso)

        # Simulate a post-switch Task status progress + human edit
        m_path = iso / _owner.task_resolver.TRIPLET["master"]
        m_doc = _owner.codec.strict_json_loads(m_path.read_bytes())
        for row in m_doc["master"]["tasks"]:
            if row.get("id") == 84:
                row["status"] = "in-progress"
                break
        m_bytes = _owner.projection.serialized(m_doc)
        m_path.write_bytes(m_bytes)
        m_dg = _owner.codec.raw_digest(m_bytes)

        note = iso / "docs/workflows/post-switch-human-edit.md"
        note_bytes = b"# Human post-edit\n"
        note.write_bytes(note_bytes)
        note_dg = _owner.codec.raw_digest(note_bytes)

        _, cur_pol = _owner._read_json(iso, _owner.POLICY_PATH)
        comp_cand = _owner.build_candidate_policy(iso, current_policy_doc=cur_pol, target_default_route="A", a_write_allowed=True)
        comp_id = "OP-b-route-default-switch-58-comp-verify"
        comp_req = _owner.build_switch_request(
            iso,
            operation_id=comp_id,
            action="compensate_policy_switch",
            candidate_policy=comp_cand,
            compensates=_owner._relation_for_committed(iso, _owner.DEFAULT_OPERATION_ID),
        )
        lc = _owner._execute_commit_lifecycle(iso, comp_id, comp_req)
        _, after_pol = _owner._read_json(iso, _owner.POLICY_PATH)
        _, after_orig = _owner._read_json(iso, _owner.ORIGINS_PATH)
        r134 = _owner.task_resolver.resolve_task_origin(iso, 134)
        r135 = _owner.task_resolver.resolve_task_origin(iso, 135)
        ok = (
            lc["publish"]["published"] is True
            and after_pol["policy_revision"] == cur_pol["policy_revision"] + 1
            and after_pol["switch_boundary"]["default_route"] == "A"
            and after_pol["switch_boundary"]["a_write_allowed"] is True
            and _owner.codec.raw_digest(m_path.read_bytes()) == m_dg
            and _owner.codec.raw_digest(note.read_bytes()) == note_dg
            and sorted(r["task_id"] for r in after_orig["tasks"]) == list(_owner.EXPECTED_B_TASK_IDS)
            and r134.get("ok") is True and r134.get("route") == "B"
            and r135.get("ok") is True and r135.get("route") == "B"
        )
        if not ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                comp_id,
                "post-switch compensation preserves post-edits, Task status, and B-origin tasks 134/135",
                {"policy_revision": after_pol.get("policy_revision"), "r134": r134.get("route"), "r135": r135.get("route")},
                _owner.POLICY_PATH,
            ))
        return {
            "ok": ok,
            "executed": True,
            "compensated_policy_revision": after_pol.get("policy_revision"),
            "post_edit_preserved": _owner.codec.raw_digest(note.read_bytes()) == note_dg,
            "task_status_preserved": _owner.codec.raw_digest(m_path.read_bytes()) == m_dg,
            "b_origins_preserved": r134.get("route") == "B" and r135.get("route") == "B",
            "diagnostics": diagnostics,
        }
