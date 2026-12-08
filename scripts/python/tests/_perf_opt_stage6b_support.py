"""Shared Stage-6b segmented adoption test fixtures and oversized plan builders."""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
from typing import Any, Iterator
from unittest.mock import patch

from _perf_opt_test_support import NEWROUGE_PYTHON, NEWROUGE_ROOT, NEWROUGE_TESTS
import _b_route_adoption as adoption
import _b_route_codec as codec
from test_b_route_3b_70k_segmented import FAKE_CODEX_SCRIPT
from test_b_route_records import ORIGINS, POLICY, encoded


class Stage6bFakeProviderEnv:
    """Isolated fake Codex CLI environment for deterministic Stage-6b tests."""

    def __init__(self) -> None:
        self.env_temp = tempfile.TemporaryDirectory(prefix="nr-perf-env-")
        env_root = Path(self.env_temp.name)
        self.bin_dir = env_root / "bin"
        self.codex_home = env_root / "codex_home"
        self.boot_dir = env_root / "boot"
        self.state_dir = env_root / "codex_state"
        for d in (self.bin_dir, self.codex_home, self.boot_dir, self.state_dir):
            d.mkdir()
        self.fake_provider_py = self.bin_dir / "fake_provider_cli.py"
        provider_src = _build_fake_provider_source()
        self.fake_provider_py.write_text(provider_src, encoding="utf-8")
        self._write_sitecustomize()
        (self.codex_home / "models_cache.json").write_text(
            json.dumps({"models": [{"slug": "gpt-5.4"}]}), encoding="utf-8"
        )
        if os.name == "nt":
            (self.bin_dir / "codex.cmd").write_text("@echo off\r\n", encoding="utf-8")
        else:
            codex_bin = self.bin_dir / "codex"
            codex_bin.write_text(f"#!{sys.executable} -B\n" + provider_src, encoding="utf-8")
            codex_bin.chmod(codex_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def _write_sitecustomize(self) -> None:
        (self.boot_dir / "sitecustomize.py").write_text(
            "import os, subprocess, sys\n"
            "from pathlib import Path\n"
            "sys.dont_write_bytecode = True\n"
            f"_FAKE_PROVIDER = {str(self.fake_provider_py)!r}\n"
            "_ORIG_POPEN = subprocess.Popen\n"
            "class _CodexRedirectPopen(_ORIG_POPEN):\n"
            "    def __init__(self, args, *a, **kw):\n"
            "        if isinstance(args, (list, tuple)) and args and Path(str(args[0])).stem.lower() == 'codex':\n"
            "            args = [sys.executable, '-B', _FAKE_PROVIDER, *list(args[1:])]\n"
            "        super().__init__(args, *a, **kw)\n"
            "subprocess.Popen = _CodexRedirectPopen\n",
            encoding="utf-8",
        )

    def stage6b_env(self, sleep_sec: float = 0.0, extra_env: dict[str, str] | None = None) -> dict[str, str]:
        env = {
            "PATH": os.pathsep.join([str(self.bin_dir), os.environ.get("PATH", "")]),
            "PYTHONPATH": os.pathsep.join(
                [str(self.boot_dir), str(NEWROUGE_PYTHON), str(NEWROUGE_TESTS), str(NEWROUGE_ROOT)]
            ),
            "PYTHONDONTWRITEBYTECODE": "1",
            "CODEX_HOME": str(self.codex_home),
            "NEWROGUE_CODEX_REASONING_EFFORT": "high",
            "FAKE_CODEX_STATE_DIR": str(self.state_dir),
            "FAKE_NEWROUGE_PYTHON": str(NEWROUGE_PYTHON),
            "FAKE_TURN_SLEEP_SEC": str(sleep_sec),
        }
        if extra_env:
            env.update(extra_env)
        return env

    def cleanup(self) -> None:
        self.env_temp.cleanup()


def _build_fake_provider_source() -> str:
    hook = (
        "def main() -> int:\n"
        "    if '--version' not in sys.argv:\n"
        "        _slp = float(os.environ.get('FAKE_TURN_SLEEP_SEC', '0') or '0')\n"
        "        if _slp > 0:\n"
        "            import time as _t\n"
        "            _t.sleep(_slp)\n"
        "        if os.environ.get('FAKE_TURN_FAIL_EXIT') == '1':\n"
        "            sys.stderr.write('injected_nonzero_provider_exit\\n')\n"
        "            return 7\n"
    )
    return FAKE_CODEX_SCRIPT.replace("def main() -> int:\n", hook, 1)


@contextmanager
def stage6b_adoption_fixture() -> Iterator[Any]:
    """Create and always clean up an AdoptionCompositionTests fixture without temp leaks."""
    fx = __import__("test_b_route_adoption").AdoptionCompositionTests(
        "test_prepare_replay_reserve_freezes_allocations_and_writes_no_formal_target"
    )
    fx.setUp()
    try:
        yield fx
    finally:
        try:
            fx.doCleanups()
        finally:
            shutil.rmtree(fx.root, ignore_errors=True)


def _seed_empty_triplet(comp_root: Path) -> None:
    for rel, val in (
        (".taskmaster/tasks/tasks.json", {"master": {"tasks": []}}),
        (".taskmaster/tasks/tasks_back.json", []),
        (".taskmaster/tasks/tasks_gameplay.json", []),
    ):
        p = comp_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(encoded(val))


def _expand_oversized_flows(cand_content: dict[str, Any], big_req: dict[str, Any]) -> str:
    req_id = cand_content["requirements"][0]["requirement_id"]
    base_flow = deepcopy(cand_content["definitions"]["flows"][0])
    for idx in range(2, 10):
        nf = deepcopy(base_flow)
        fid = f"FLOW-PERF-{idx:02d}"
        nf["id"] = fid
        nf["proposed_owner_key"] = f"owner-perf-{idx:02d}"
        nf["entry_condition"] = " ".join(f"Flow-{idx:02d}-entry-clause-{k:03d}-invariant-{idx * 1000 + k}" for k in range(165))
        nf["observable_result"] = " ".join(f"Flow-{idx:02d}-outcome-clause-{k:03d}-assertion-{idx * 2000 + k}" for k in range(165))
        for node in nf["graph"]["nodes"]:
            node["owner"].update(definition_id=fid, proposed_owner_key=nf["proposed_owner_key"])
        for edge in nf["graph"]["edges"]:
            edge["from"]["flow_id"], edge["to"]["flow_id"] = fid, fid
            edge["owner"].update(definition_id=fid, proposed_owner_key=nf["proposed_owner_key"])
        for bnd in nf["graph"]["boundaries"]:
            bnd["node"]["flow_id"] = fid
        for lp in nf["graph"]["loops"]:
            for anc in lp["anchors"]:
                anc["flow_id"] = fid
        nf["ui"]["owner"].update(definition_id=fid, proposed_owner_key=nf["proposed_owner_key"])
        nf["human_verification"]["owner"].update(definition_id=fid, proposed_owner_key=nf["proposed_owner_key"])
        cand_content["definitions"]["flows"].append(nf)
        cand_content["requirement_route_memberships"].append(
            {"requirement_id": req_id, "flow_id": fid, "observable_role": f"Observe governed outcome {idx:02d}"}
        )
        big_req["material"]["identity_alignment"]["flows"].append(
            {"candidate_id": fid, "mode": "allocate", "rationale": f"Allocate governed flow {fid}"}
        )
    return req_id


def _templatize_plan_value(val: Any, req_id: str, inv_flow_map: dict[str, str], key: str | None = None) -> Any:
    if isinstance(val, dict):
        return {k: _templatize_plan_value(v, req_id, inv_flow_map, k) for k, v in val.items()}
    if isinstance(val, list):
        return [_templatize_plan_value(v, req_id, inv_flow_map, key) for v in val]
    if val == "PLAN-TEMPLATE":
        return {"$allocation": "plan_id"}
    if key in ("revision", "owner_revision") and val == 123:
        return {"$allocation": "plan_revision"}
    if val == "RQ-TEMPLATE":
        return {"$allocation": "requirement:" + req_id}
    if isinstance(val, str) and val in inv_flow_map:
        return {"$allocation": "flow:" + inv_flow_map[val]}
    return val


def _build_oversized_target_templates(
    fixture_one: Any,
    big_req: dict[str, Any],
    handoff_rel: str,
    new_handoff_bytes: bytes,
    projected_big: dict[str, Any],
    req_id: str,
    inv_flow_map: dict[str, str],
) -> list[dict[str, Any]]:
    raw_plan_base = deepcopy(fixture_one.models[next(iter(fixture_one.models))])
    adm_rel = big_req["review_ref"]["path"]
    target_big_plan = {
        **raw_plan_base,
        **projected_big,
        "plan_id": "PLAN-TEMPLATE",
        "revision": 123,
        "adoption_proof_refs": [
            {"owner": "planning_proof", "ref": adm_rel, "files": [{"path": adm_rel, "raw_digest": big_req["review_ref"]["raw_digest"]}]}
        ],
        "native_candidate_ref": {
            "owner": "planning_proof",
            "ref": handoff_rel + "#/proposal/content",
            "files": [{"path": handoff_rel, "raw_digest": codec.raw_digest(new_handoff_bytes)}],
        },
    }
    return [
        {
            "path_template": "docs/planning/b-route/plans/{plan_id}/{plan_revision}.json",
            "schema_version": adoption.PLAN,
            "before_raw_digest": None,
            "after_payload": _templatize_plan_value(target_big_plan, req_id, inv_flow_map),
            "verification_mode": "immutable_bytes",
        },
        {
            "path_template": POLICY,
            "schema_version": fixture_one.policy["schema_version"],
            "before_raw_digest": None,
            "after_payload": deepcopy(fixture_one.policy),
            "verification_mode": "immutable_bytes",
        },
        {
            "path_template": ORIGINS,
            "schema_version": "newrouge.b-route-origins.v1",
            "before_raw_digest": None,
            "after_payload": {
                "schema_version": "newrouge.b-route-origins.v1",
                "origins_id": "task-origins",
                "revision": 1,
                "tasks": [],
                "frozen_legacy_refs": [],
            },
            "verification_mode": "immutable_bytes",
        },
    ]


def prepare_oversized_stage6b_operation(fx_comp: Any, operation_id: str) -> tuple[Path, str, dict[str, Any]]:
    """Build and prepare an oversized multi-segment Stage-6b adoption operation."""
    from _b_route_adoption_projection import project_content

    comp_root = fx_comp.root
    _seed_empty_triplet(comp_root)
    commit_helper = __import__("test_b_route_commit").CommitFixture()
    commit_helper.fx = fx_comp
    commit_helper.root = comp_root
    big_req = commit_helper.relocate_proofs(deepcopy(fx_comp.request))
    big_req["operation_id"] = operation_id

    fixture_one, base_cand_content = fx_comp.cases["one"]
    cand_content = deepcopy(base_cand_content)
    req_id = _expand_oversized_flows(cand_content, big_req)
    flow_map = {f["id"]: f"FLOW-TPL-{i}" for i, f in enumerate(cand_content["definitions"]["flows"], 1)}
    placeholder = {"plan_id": "PLAN-TEMPLATE", "plan_revision": 123, "requirements": {req_id: "RQ-TEMPLATE"}, "flows": flow_map}

    handoff_rel = f"logs/proof/handoff-{operation_id}.json"
    new_handoff_bytes = encoded({"schema_version": "synthetic.handoff.v1", "proposal": {"content": cand_content}})
    (comp_root / handoff_rel).parent.mkdir(parents=True, exist_ok=True)
    (comp_root / handoff_rel).write_bytes(new_handoff_bytes)
    fixture_one.artifacts[handoff_rel] = new_handoff_bytes
    big_req["material"]["handoff_ref"] = {
        "path": handoff_rel,
        "schema_version": "synthetic.handoff.v1",
        "raw_digest": codec.raw_digest(new_handoff_bytes),
    }
    projected_big = project_content(cand_content, placeholder)
    inv_flow_map = {v: k for k, v in flow_map.items()}
    big_req["material"]["target_templates"] = _build_oversized_target_templates(
        fixture_one, big_req, handoff_rel, new_handoff_bytes, projected_big, req_id, inv_flow_map
    )
    req_rel = fx_comp.request_ref(big_req)
    with patch.object(adoption, "capture_completed", fx_comp.synthetic_capture):
        prep = adoption.prepare_review(comp_root, operation_id=operation_id, request_ref=req_rel)
    return comp_root, req_rel, prep
