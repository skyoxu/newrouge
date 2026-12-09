"""Options, execution state, and receipt for one scoped MVG run."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ScopedRunState:
    root: Path
    out: Path
    run_id: str
    verification_scope_arg: str
    manifest_arg: str
    mode: str
    snapshot_mode: str
    revision_arg: str
    base_arg: str
    godot_bin: str
    dotnet_bin: str
    timeout_sec: int
    challenge_input: bool
    execution_strategy: str
    protocol_fixture: bool
    stop_on_deterministic_failure: bool
    reuse_evidence_from: list[str] | None
    reuse_build_from: str | None
    events_log: str | None
    run_started_mono: float = field(init=False)
    observed_elapsed: float = field(init=False)
    missed_build_elapsed: float = field(init=False)
    reserved_dispatches: int = field(init=False)
    observed_dispatches: int = field(init=False)
    reused_dispatches: int = field(init=False)
    build_reuses: int = field(init=False)
    events_path: Path | None = field(init=False)
    events_emitted: int = field(init=False)
    events_deduplicated: int = field(init=False)
    receipt: dict[str, Any] = field(init=False)
    summary: dict[str, Any] = field(init=False)
    exit_code: int = field(init=False)
    scope_path: Path = field(init=False)
    scope_rel: str = field(init=False)
    scope_doc: dict[str, Any] = field(init=False)
    live_manifest_path: Path = field(init=False)
    manifest_rel: str = field(init=False)
    allowed_manifests: dict[str, str] = field(init=False)
    expected_manifest_sha: str = field(init=False)
    live_manifest_doc: dict[str, Any] = field(init=False)
    revision: str = field(init=False)
    deadline: float = field(init=False)
    strategy_used: str = field(init=False)
    is_superset: bool = field(init=False)
    execution_root: Path = field(init=False)
    manifest_doc: dict[str, Any] = field(init=False)
    obligations_by_id: Any = field(init=False)
    obligation_tier_by_test: dict[str, str] = field(init=False)
    manifest_tests_by_id: Any = field(init=False)
    scoped_dotnet_gdunit: Any = field(init=False)
    scoped_other_scripts: Any = field(init=False)
    scoped_test_ids: set[str] = field(init=False)
    selected_flows: set[str] = field(init=False)
    raw_test_specs: Any = field(init=False)
    run_test_specs: Any = field(init=False)
    scene_paths: Any = field(init=False)
    adapter_paths: Any = field(init=False)
    binding_objects: Any = field(init=False)
    has_static_wiring: bool = field(init=False)
    evidence_authenticity: str = field(init=False)
    sw_tier: str = field(init=False)
    in_scope_tasks: list[int] = field(init=False)
    base_env: dict[str, str] = field(init=False)
    deterministic_failed_id: str | None = field(init=False)
    pollution_detected: bool = field(init=False)
    polluted_test_id: str | None = field(init=False)
    pre_snapshot_hashes: Any = field(init=False)
    dotnet_specs: Any = field(init=False)
    gdunit_specs: Any = field(init=False)
    reuse_candidates: list[str] = field(init=False)
    dotnet_build_record: Any = field(init=False)
    godot_prewarm_record: Any = field(init=False)
    godot_prewarm_loaded: bool = field(init=False)
    godot_ready: bool = field(init=False)
    challenge_failed: bool = field(init=False)
