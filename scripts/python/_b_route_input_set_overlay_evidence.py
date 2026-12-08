"""Input set overlay evidence."""

from __future__ import annotations


def _observe_task_overlay_refs(_owner, root, observations, overlay_refs, adr_refs, items, entity_id):
    seen_overlays: set[str] = set()
    for ov_raw_ref in sorted(set(overlay_refs)):
        ov_rel = _owner.preflight.path(ov_raw_ref)
        if ov_rel in seen_overlays:
            continue
        seen_overlays.add(ov_rel)
        raw = observations.read(ov_rel)
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_UTF8,
                stage=_owner.codec.Stage.DECODE,
                entity_id=entity_id,
                expected="UTF-8 overlay markdown document",
                actual=ov_rel,
                resume_ref=ov_rel,
            )
        fm = _owner.overlay_exec.parse_front_matter(text)
        fm_adrs = fm.get("ADRs")
        if type(fm_adrs) is list:
            for item in fm_adrs:
                if type(item) is str and item.strip():
                    adr_refs.append(item.strip())
        elif type(fm_adrs) is str and fm_adrs.strip():
            adr_refs.append(fm_adrs.strip())
        # Check concrete backtick paths with contained safe_input observations.
        for bt_ref in _owner.overlay_exec.extract_backtick_paths(text):
            if not _owner.overlay_exec.should_check_path(bt_ref):
                continue
            bt_clean = bt_ref.rstrip("/")
            if not bt_clean:
                continue
            try:
                bt_norm = _owner.preflight.path(bt_clean)
                bt_path = _owner.inventory.safe_input(root, bt_norm, allow_logs=False)
            except (_owner.codec.CodecError, OSError, ValueError):
                _owner._fail(
                    _owner.codec.ReasonCode.UNSAFE_PATH,
                    stage=_owner.codec.Stage.PATH,
                    entity_id=entity_id,
                    expected="safe contained path referenced from overlay",
                    actual=bt_ref,
                    resume_ref=ov_rel,
                )
            if not bt_path.exists():
                _owner._fail(
                    _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=entity_id,
                    expected="existing path referenced by overlay document",
                    actual={"overlay": ov_rel, "missing_ref": bt_ref},
                    resume_ref=ov_rel,
                )
            if bt_path.is_dir():
                observations.scan(bt_norm)
            else:
                observations.read(bt_norm)
        dg = _owner.codec.raw_digest(raw)
        items[("overlay", ov_rel)] = _owner._make_item(
            category="overlay",
            locator=ov_rel,
            raw_digest=dg,
            normalization_mode="raw_bytes",
            codec_version=_owner.codec.CODEC_VERSION,
            normalized_digest=dg,
            return_stage="4",
            details={"path": ov_rel},
        )
