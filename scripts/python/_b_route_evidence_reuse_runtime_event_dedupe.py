"""Evidence reuse runtime event dedupe."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def append_deduplicated_event(_owner, events_path: Path, event_payload: dict[str, Any]) -> bool:
    """Append a JSONL event only if its deterministic canonical event_id is not already recorded.

    Uses a sidecar .lock file with Windows msvcrt.locking so concurrent appends never race.
    Returns True if appended, False if deduplicated (already present).
    """
    if not isinstance(event_payload, dict):
        raise ValueError("event_payload must be a dict")
    target = Path(events_path)
    if not target.name.lower().endswith(".jsonl"):
        raise ValueError(f"Events log path must use .jsonl suffix: {target}")
    _owner._check_ancestors_no_reparse(target)
    if _owner.os.path.lexists(target):
        _owner.inventory.no_reparse(target)

    explicit_id = event_payload.get("event_id")
    if isinstance(explicit_id, str) and explicit_id.strip():
        event_id = explicit_id.strip()
    else:
        canonical_body = {k: v for k, v in event_payload.items() if k not in _owner._VOLATILE_EVENT_FIELDS}
        event_id = _owner.codec.canonical_digest(canonical_body)

    with _owner._events_file_lock(target):
        _owner._check_ancestors_no_reparse(target)
        if _owner.os.path.lexists(target):
            _owner.inventory.no_reparse(target)
        existing_ids: set[str] = set()
        if target.is_file():
            raw_text = target.read_text(encoding="utf-8")
            for line in raw_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    parsed = _owner.codec.strict_json_loads(line)
                except ValueError:
                    continue
                if isinstance(parsed, dict) and isinstance(parsed.get("event_id"), str):
                    existing_ids.add(parsed["event_id"])

        if event_id in existing_ids:
            return False

        record = dict(event_payload)
        record["event_id"] = event_id
        record.setdefault("recorded_at", _owner._now())
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(_owner.json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            fh.flush()
        return True
