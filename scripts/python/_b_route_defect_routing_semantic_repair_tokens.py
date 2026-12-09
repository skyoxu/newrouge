"""Defect routing semantic repair tokens."""

from __future__ import annotations


def _meaningful_tokens(_owner, text: str) -> set[str]:
    raw_tokens = _owner.re.findall(r"[a-z0-9]+", str(text or "").lower())
    return {tok for tok in raw_tokens if len(tok) >= 3 and tok not in _owner._REPAIR_STOPWORDS}


def _has_repair_hint(_owner, text: str) -> bool:
    raw_tokens = set(_owner.re.findall(r"[a-z0-9]+", str(text or "").lower()))
    return bool(raw_tokens & _owner._REPAIR_HINT_WORDS)
