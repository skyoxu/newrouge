"""Entrypoint parity incomplete targets."""

from __future__ import annotations

from typing import Any


def _check_interrupted_preimages(_owner, root_path, targets):
    conflicts: list[dict[str, Any]] = []
    before_bytes_map: dict[str, bytes | None] = {}
    seen_target_keys: set[tuple[str, str | None, str | None]] = set()

    for tgt in targets:
        if not isinstance(tgt, dict):
            continue
        rel = _owner._norm_rel(str(tgt.get("path") or tgt.get("target_path") or ""))
        if not rel:
            continue
        expected_pre = _owner._normalize_prefixed_digest(
            tgt.get("before_raw_digest")
            or tgt.get("before_digest")
            or tgt.get("before_sha256")
            or tgt.get("preimage_digest")
            or tgt.get("pre_image_sha256")
        )
        expected_post = _owner._normalize_prefixed_digest(
            tgt.get("after_raw_digest")
            or tgt.get("after_digest")
            or tgt.get("after_sha256")
            or tgt.get("postimage_digest")
            or tgt.get("post_image_sha256")
        )
        dedup_k = (rel, expected_pre, expected_post)
        if dedup_k in seen_target_keys:
            continue
        seen_target_keys.add(dedup_k)

        try:
            tfile = _owner.inventory.safe_input(root_path, rel, allow_logs=True)
        except (_owner.codec.CodecError, ValueError, OSError) as exc:
            conflicts.append({"path": rel, "error": str(exc)})
            continue
        raw_now = tfile.read_bytes() if tfile.is_file() else None
        before_bytes_map[rel] = raw_now
        live_digest = _owner.codec.raw_digest(raw_now) if raw_now is not None else None

        has_pre_key = any(
            k in tgt
            for k in (
                "before_raw_digest",
                "before_digest",
                "before_sha256",
                "preimage_digest",
                "pre_image_sha256",
                "before_exists",
            )
        )
        if expected_pre is not None:
            if live_digest != expected_pre and (expected_post is None or live_digest != expected_post):
                conflicts.append(
                    {
                        "path": rel,
                        "expected_preimage": expected_pre,
                        "expected_postimage": expected_post,
                        "actual_digest": live_digest,
                    }
                )
        elif has_pre_key and live_digest is not None:
            # Newly-created target file: preimage was None (did not exist before operation).
            if expected_post is None or live_digest != expected_post:
                conflicts.append(
                    {
                        "path": rel,
                        "expected_preimage": None,
                        "expected_postimage": expected_post,
                        "actual_digest": live_digest,
                    }
                )
    return conflicts, before_bytes_map
