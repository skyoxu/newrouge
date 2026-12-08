"""Core adapter obligation."""

from __future__ import annotations

from typing import Any


def _inspect_preserved_story55_adapter_obligations(_owner, diagnostics, root, baseline_digests):
    thin_adapter_present = False
    try:
        adapter_target = _owner._safe_path(root, _owner.STORY_55_THIN_ADAPTER_PATH, allow_logs=False)
        if _owner.os.path.lexists(adapter_target):
            raw_adapter = _owner._safe_read_bytes(root, _owner.STORY_55_THIN_ADAPTER_PATH, allow_logs=False)
            adapter_text = raw_adapter.decode("utf-8", errors="strict")
            stripped_adapter = _owner._strip_cs_comments(adapter_text)
            if _owner._THIN_ADAPTER_CLASS_RE.search(stripped_adapter):
                thin_adapter_present = True
            else:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    _owner.STORY_55_THIN_ADAPTER_PATH,
                    "class RewardSceneThinAdapter declaration outside comments",
                    "missing class RewardSceneThinAdapter declaration",
                    _owner.STORY_55_THIN_ADAPTER_PATH,
                ))
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            _owner.STORY_55_THIN_ADAPTER_PATH,
            "absent or readable non-reparse UTF-8 RewardSceneThinAdapter.cs",
            str(exc)[:200],
            _owner.STORY_55_THIN_ADAPTER_PATH,
        ))

    story55_mismatches: list[dict[str, _owner.Any]] = []
    if not thin_adapter_present:
        for rel in _owner.STORY_55_UNTOUCHED_FILES:
            expected_dg = baseline_digests.get(rel)
            if not expected_dg:
                story55_mismatches.append({"path": rel, "error": "missing_in_baseline"})
                continue
            try:
                raw = _owner._safe_read_bytes(root, rel, allow_logs=False)
                actual_dg = _owner._normalized_text_digest(raw)
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                story55_mismatches.append({"path": rel, "error": str(exc)[:160]})
                continue
            if actual_dg != expected_dg:
                story55_mismatches.append({
                    "path": rel,
                    "expected": expected_dg,
                    "actual": actual_dg,
                })

        if story55_mismatches:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "story_5_5_untouched_boundary",
                "Reward.tscn, RewardScene.gd, and Main.gd must remain untouched during Story 5.4",
                story55_mismatches,
                story55_mismatches[0]["path"],
            ))
    else:
        for rel in _owner.STORY_55_UNTOUCHED_FILES:
            try:
                raw = _owner._safe_read_bytes(root, rel, allow_logs=False)
                raw.decode("utf-8", errors="strict")
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                story55_mismatches.append({"path": rel, "error": str(exc)[:160]})

        if story55_mismatches:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "story_5_5_scene_scripts_utf8",
                "Reward.tscn, RewardScene.gd, and Main.gd must remain readable non-reparse UTF-8 in Story 5.5+ mode",
                story55_mismatches,
                story55_mismatches[0]["path"],
            ))
    return thin_adapter_present, story55_mismatches
