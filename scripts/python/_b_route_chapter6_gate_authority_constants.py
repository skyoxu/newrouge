"""Chapter6 gate constants."""

from __future__ import annotations

import _b_route_input_set as input_set
import re

SCHEMA = "newrouge.b-route-chapter6-execution-gate.v1"
EVENT_SCHEMA = "newrouge.b-route-chapter6-gate-event.v1"
LEASE_RECEIPT_SCHEMA = "newrouge.b-route-chapter6-lease-receipt.v1"
LEASE_DIR = "logs/ci/b-route-chapter6-leases"
DEFAULT_EVENTS_DIR = "logs/ci/b-route-chapter6-gate"

ENV_LEASE_PATH = "NEWROGUE_B_ROUTE_CH6_LEASE_PATH"
ENV_LEASE_SECRET = "NEWROGUE_B_ROUTE_CH6_LEASE_SECRET"

STRICT_TASK_ID_RE = re.compile(r"^[1-9][0-9]*$", re.ASCII)
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$", re.ASCII)

VALID_EVENT_KINDS = frozenset(
    {
        "execution",
        "reuse",
        "rework",
        "blocked_gate",
        "boundary_drift_stopped",
    }
)

INVARIANT_FLAGS = {
    "runtime_verified": False,
    "default_b_enabled": False,
}

STAGE_RANK = input_set.STAGE_RANK
