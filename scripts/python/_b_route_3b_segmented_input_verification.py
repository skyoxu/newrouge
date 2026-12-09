"""Check frozen transport, byte measurements and exact digest evidence."""

from __future__ import annotations

from pathlib import Path

def validate_segmented_frozen(m, frozen: dict) -> dict:
    """Validate segmented prepared envelope and prove lossless input bijection."""
    m.sources.require(
        isinstance(frozen, dict)
        and frozen.get("schema_version") == m.planning.PREPARED
        and frozen.get("input_stage") == "3b"
        and m.is_segmented_frozen(frozen),
        "prepared",
        "complete 3B segmented prepared envelope",
    )
    inputs = frozen["inputs"]
    transport = frozen["transport"]
    identity = m.codec.canonical_digest(inputs)
    m.sources.require(
        frozen.get("input_identity") == identity
        and transport["common_header"]["input_identity"] == identity,
        "input_identity",
        "canonical digest of lossless inputs",
    )
    batches = transport.get("batches")
    m.sources.require(
        isinstance(batches, list)
        and bool(batches)
        and [b.get("ordinal") for b in batches] == list(range(1, len(batches) + 1)),
        "transport.batches",
        "nonempty 1-indexed contiguous segment batches",
    )
    eff_max_bytes = min(m.MAX_WORKSPACE_PAYLOAD_BYTES, int(inputs["contract"]["limits"]["max_bytes"]))
    eff_token_limit = min(m.CONTEXT_TOKEN_LIMIT, int(inputs["contract"]["limits"]["max_input_tokens"]))
    for batch in batches:
        report = batch.get("input_report", {})
        ws_bytes = report.get("workspace_payload_utf8_bytes", eff_max_bytes + 1)
        upper_bytes = report.get("utf8_byte_upper_bound", eff_max_bytes + 1)
        token_bound = report.get("token_plus_reserved_upper_bound", eff_token_limit + 1)
        m.sources.require(
            type(ws_bytes) is int
            and ws_bytes <= eff_max_bytes
            and type(upper_bytes) is int
            and upper_bytes <= eff_max_bytes
            and type(token_bound) is int
            and token_bound <= eff_token_limit,
            f"batch-{batch['ordinal']}",
            "<= effective max workspace_payload and request UTF-8 bytes and <= effective token upper bound",
        )
    reconstructed = m.reconstruct_inputs(
        transport["common_header"], batches, transport["host_frames"]
    )
    m.sources.require(
        reconstructed == inputs and m.codec.canonical_digest(reconstructed) == identity,
        "transport.reconstruction",
        "exact lossless inputs reconstruction",
    )
    return frozen


def _verify_segmented_transport_reports(m, inputs: dict, transport: dict) -> bool:
    common_header, units, host_frames = m.decompose_inputs(inputs)
    norm_common = m.codec.strict_json_loads(m.json.dumps(common_header, ensure_ascii=False))
    norm_host = m.codec.strict_json_loads(m.json.dumps(host_frames, ensure_ascii=False))
    norm_units = m.codec.strict_json_loads(m.json.dumps(units, ensure_ascii=False))
    if (
        norm_common != transport.get("common_header")
        or norm_host != transport.get("host_frames")
        or [p for b in transport.get("batches", []) for p in b.get("parts", [])] != norm_units
    ):
        return False
    recon = transport.get("reconstruction")
    if (
        not isinstance(recon, dict)
        or recon.get("input_identity") != m.codec.canonical_digest(inputs)
        or recon.get("unit_count") != len(norm_units)
        or recon.get("batch_count") != len(transport.get("batches", []))
    ):
        return False
    eff_max_bytes = min(m.MAX_WORKSPACE_PAYLOAD_BYTES, int(inputs["contract"]["limits"]["max_bytes"]))
    eff_token_limit = min(m.CONTEXT_TOKEN_LIMIT, int(inputs["contract"]["limits"]["max_input_tokens"]))
    for batch in transport.get("batches", []):
        rep = batch.get("input_report")
        if not isinstance(rep, dict):
            return False
        if (
            int(rep.get("workspace_payload_utf8_bytes", eff_max_bytes + 1)) > eff_max_bytes
            or int(rep.get("token_plus_reserved_upper_bound", eff_token_limit + 1)) > eff_token_limit
            or int(rep.get("rolling_reserve_bytes", -1)) != m.ROLLING_STATE_RESERVE_BYTES
        ):
            return False
    return True


def _verify_digest_map_streaming(m,
    root: Path,
    digest_map: dict[str, str | None],
    dir_entries_cache: dict[Path, set[str]],
) -> bool:
    open_flags = (
        m.os.O_RDONLY
        | getattr(m.os, "O_BINARY", 0)
        | getattr(m.os, "O_NONBLOCK", 0)
        | getattr(m.os, "O_NOFOLLOW", 0)
    )
    for rel_path, expected_digest in digest_map.items():
        m.inventory.canonical_path(rel_path, allow_logs=True)
        target = m.inventory.safe_input(root, rel_path, allow_logs=True)
        current = root
        parts = rel_path.split("/")
        for part in parts[:-1]:
            entries = dir_entries_cache.get(current)
            if entries is None:
                if not current.is_dir():
                    return False
                m.inventory.no_reparse(current)
                entries = set(m.os.listdir(current))
                dir_entries_cache[current] = entries
            if part not in entries:
                return False
            current = current / part
        leaf = parts[-1]
        entries = dir_entries_cache.get(current)
        if entries is None:
            if current.is_dir():
                m.inventory.no_reparse(current)
                entries = set(m.os.listdir(current))
                dir_entries_cache[current] = entries
            else:
                entries = set()
        if expected_digest is None:
            if leaf in entries or target.exists():
                return False
            continue
        if leaf not in entries:
            return False
        resolved = m.codec.resolve_reference_path(root, rel_path)
        before = resolved.stat()
        if not m.stat.S_ISREG(before.st_mode):
            return False
        with m.os.fdopen(m.os.open(resolved, open_flags), "rb") as fh:
            opened = m.os.fstat(fh.fileno())
            actual_digest = "sha256:" + m.hashlib.file_digest(fh, "sha256").hexdigest()
            after = m.os.fstat(fh.fileno())
        if (
            actual_digest != expected_digest
            or (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            or (before.st_dev, before.st_ino, before.st_size)
            != (opened.st_dev, opened.st_ino, opened.st_size)
        ):
            return False
    return True


def segmented_batch_template(m, inputs: dict, transport: dict, batch: dict) -> dict:
    """Persist deterministic template artifact for each prepared segment."""
    root_req = {
        "schema_version": m.SEGMENTED_REQUEST_SCHEMA,
        "input_identity": m.codec.canonical_digest(inputs),
        "stage": "batch",
        "ordinal": batch["ordinal"],
        "common_header": transport["common_header"],
        "batch_parts": batch["parts"],
        "rolling_state": None,
        "parent_draft_identities": [],
    }
    payload = m.json.dumps(root_req, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return {
        "schema_version": m.planning.REQUEST,
        "input_stage": "3b",
        "transport_schema": m.SEGMENTED_TRANSPORT_SCHEMA,
        "input_identity": m.codec.canonical_digest(inputs),
        "template_only": True,
        "required_previous_drafts": batch["ordinal"] - 1,
        "payload": payload,
        "measurement": batch["input_report"],
        "model_dispatch_count": 0,
        "actual_request_requires_repreflight": True,
    }
