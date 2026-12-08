#!/usr/bin/env python3
"""Main-only investigation CLI used by the project-health HTTP service."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from _knowledge_catalog_builder import DirectorySnapshot, LocalMainSnapshot, build_layers
from _knowledge_locator_core import locate, tokens
from _project_health_tasks import attach_task_scenes, task_details, task_page, task_summary
from _project_health_navigation import ASSET_SUFFIXES, CONFIG_SUFFIXES, build_navigation
from _godot_scene_graph import build_scene_graph
from _semantic_topology import attach_scene_design_trace, load_topology_from_snapshot
from _project_health_mvg_versions import build_overview
from impact_analysis_index import build_and_publish_index
from impact_analysis_index import ImpactIndexError
from impact_analyzer import ImpactAnalyzer

import _project_health_knowledge_inputs as _inputs
import _project_health_knowledge_scan as _scan
import _project_health_knowledge_state as _state
import _project_health_knowledge_actionable as _actionable
import _project_health_knowledge_query as _query
import _project_health_knowledge_navigation as _navigation
import _project_health_knowledge_cli as _cli
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())

CONFIG = 'scripts/python/project_health_knowledge_config.json'
REF = 'refs/heads/main'
STRUCTURAL_SOURCE_PATHS = ['docs/planning/semantic-topology', 'docs/testing/mvg']
SOURCE_PATHS = ['.taskmaster/tasks', 'docs/prd', 'docs/gdd', 'docs/adr', 'docs/architecture',
                'docs/agents', 'docs/workflows', 'Game.Core', 'Game.Godot',
                'Game.Core.Tests', 'Tests.Godot', 'README.md', 'AGENTS.md',
                'DELIVERY_PROFILE.md', 'workflow.md', 'docs/testing-framework.md']
SOURCE_PATH_BINDINGS = dict(zip(
    ('tasks', 'product_requirements', 'game_design', 'architecture_decisions', 'architecture', 'agent_rules',
     'workflows', 'domain_code', 'engine_code', 'domain_tests', 'engine_tests', 'project_entry',
     'repository_rules', 'delivery_profile', 'root_workflow', 'testing_rules'),
    SOURCE_PATHS,
))
DEFAULT_CONFIG = {
    'source_paths': SOURCE_PATHS,
    'source_path_bindings': SOURCE_PATH_BINDINGS,
    'gdd_paths': ['docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md'],
    'task_scene_bindings': [{
        'task_id': 115, 'scene': 'Game.Godot/Scenes/Reward.tscn', 'node': '.',
        'script': 'Game.Godot/Scripts/RewardScene.gd',
        'witness': 'func _claim_reward(reward_type: String, selected_card_id: String, selected_index: int) -> void:'
    }],
    'query_aliases': {'奖励': ['Reward'], '存档': ['Save'], '战斗': ['Combat']},
}


def base_dir(root: Path) -> Path:
    return _inputs.base_dir(_M, root)


def write_json(path: Path, data) -> None:
    return _inputs.write_json(_M, path, data)


def build_godot_element_index(root: Path, scene_graph: dict, sources: dict, tasks: list[dict], previous: dict | None = None, file_manifest: list[str] | None = None) -> dict:
    """Build a project-level, deterministic index of Godot elements and documentation gaps."""
    return _inputs.build_godot_element_index(_M, root, scene_graph, sources, tasks, previous, file_manifest)


QUERY_EVIDENCE_LIMIT = 200


def prune_query_evidence(root: Path, keep: int = QUERY_EVIDENCE_LIMIT) -> None:
    return _inputs.prune_query_evidence(_M, root, keep)


def read_json(path: Path):
    return _inputs.read_json(_M, path)


def git(root: Path, *args: str) -> str:
    return _inputs.git(_M, root, *args)


def safe_file(root: Path, relative: str) -> Path:
    return _inputs.safe_file(_M, root, relative)


def load_config(root: Path) -> dict:
    return _inputs.load_config(_M, root)


def validate_config(root: Path, config: dict) -> dict:
    return _inputs.validate_config(_M, root, config)


def scan(root: Path) -> dict:
    return _scan.scan(_M, root)


def apply_runtime_eligibility(state: dict) -> None:
    return _state.apply_runtime_eligibility(_M, state)


def apply_runtime_results(root: Path, state: dict) -> None:
    return _state.apply_runtime_results(_M, root, state)


def status(root: Path, state: dict) -> dict:
    return _state.status(_M, root, state)


def b_route_identity(root: Path, task_id: str | None = None) -> dict:
    """Additive read-only B-route identity; never refreshes or publishes Knowledge."""
    return _state.b_route_identity(_M, root, task_id)


ACTION_GROUP_LIMIT = 8
ACTION_NAVIGATION_LIMIT = 4


def _search_terms(text: str) -> set[str]:
    """Return small deterministic search terms with light English normalization."""
    return _actionable._search_terms(_M, text)


def _term_score(text: str, needles: set[str]) -> tuple[int, int]:
    return _actionable._term_score(_M, text, needles)


def _snapshot_freshness(root: Path, revision: str | None) -> dict:
    return _actionable._snapshot_freshness(_M, root, revision)


def _action_item(kind: str, path: str | None, score: int, strength: str,
                 reason: str, task: dict | None = None) -> dict:
    return _actionable._action_item(_M, kind, path, score, strength, reason, task)


def _actionable_results(root: Path, state: dict, queries: list[str]) -> dict:
    return _actionable._actionable_results(_M, root, state, queries)


def query(root: Path, state: dict, request: dict) -> dict:
    return _query.query(_M, root, state, request)


def attach_published_semantics(root: Path, task_id: str, navigation: dict, state: dict) -> None:
    return _navigation.attach_published_semantics(_M, root, task_id, navigation, state)


def attach_semantic_navigation(navigation: dict, semantic: dict, sources: dict | None = None) -> None:
    return _navigation.attach_semantic_navigation(_M, navigation, semantic, sources)


def main(argv=None) -> int:
    return _cli.main(_M, __doc__, argv)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
