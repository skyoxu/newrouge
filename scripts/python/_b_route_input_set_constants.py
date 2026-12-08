"""Input set constants."""

from __future__ import annotations

import re

SCHEMA = "newrouge.b-route-input-set.v1"
STAGE_ORDER = ("3A", "3B", "3C", "4", "5")
STAGE_RANK = {stage: idx for idx, stage in enumerate(STAGE_ORDER)}
LOCK_MODES = frozenset({"none", "scope"})
DEFAULT_MAX_ATTEMPTS = 3
MAX_ATTEMPTS_LIMIT = 5

AUTHORIZATION_FLAGS = {
    "execution_authorized": False,
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}

_ADR_ID_RE = re.compile(r"^ADR-\d{4}$", re.IGNORECASE)
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_POS_INT_STR_RE = re.compile(r"^[1-9][0-9]*$")
_STAGE5_OBL_PREFIX = "stage5:obl:v1|"
