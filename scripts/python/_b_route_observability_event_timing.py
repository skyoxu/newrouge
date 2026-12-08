"""Observability event timing."""

from __future__ import annotations

from typing import Any


def _wall_clock_from_payload(_owner, payload: dict[str, Any]) -> float | str:
    explicit = _owner._first_nonneg_float(
        payload.get("paused_or_wall_clock_seconds"),
        payload.get("wall_clock_seconds"),
    )
    if explicit is not None:
        return explicit
    metrics = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else {}
    m_wall = _owner._first_nonneg_float(
        metrics.get("paused_or_wall_clock_seconds"),
        metrics.get("wall_clock_seconds"),
        metrics.get("total_wall_clock_seconds"),
    )
    if m_wall is not None:
        return m_wall
    t0 = _owner._parse_iso_seconds(payload.get("started_at") or payload.get("generated_at") or payload.get("created_at"))
    t1 = _owner._parse_iso_seconds(payload.get("finished_at") or payload.get("completed_at") or payload.get("updated_at"))
    if t0 is not None and t1 is not None and t1 >= t0:
        return round(t1 - t0, 4)
    return "unknown"


def _active_elapsed_from_payload(_owner, payload: dict[str, Any]) -> float | str:
    metrics = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else {}
    val = _owner._first_nonneg_float(
        payload.get("observed_active_elapsed_seconds"),
        payload.get("active_elapsed_seconds"),
        metrics.get("observed_active_elapsed_seconds"),
        metrics.get("active_elapsed_seconds"),
        metrics.get("observed_elapsed_seconds"),
        payload.get("elapsed_seconds"),
    )
    return val if val is not None else "unknown"
