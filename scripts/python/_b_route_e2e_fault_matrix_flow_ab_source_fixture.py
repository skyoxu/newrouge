"""Flow ab source fixture."""

from __future__ import annotations

def _initialize_flow_repo(_owner, source_root, root):
    _owner._copy_repo_schemas_and_adr(source_root, root)
    _owner._git(root, "init", "-q")
    _owner._git(root, "config", "user.email", "e2e@example.invalid")
    _owner._git(root, "config", "user.name", "E2E")


def _write_flow_fixture_sources(
    _owner, root, contract_a, contract_c, contract_b, adapter_a, scene_a, input_test_a, scene_test_c,
    scene_test_b, core_test_a, core_test_c, core_test_b, nonflow_script, nonflow_valid,
):
    _owner._put_bytes(root, ".gitignore", "logs/\n")
    _owner._put_bytes(root, "project.godot", '[application]\nconfig/name="newrouge"\n')
    _owner._put_bytes(root, "Tests.Godot/project.godot", '[application]\nconfig/name="newrouge-tests"\n')
    _owner._put_bytes(root, contract_a, "public sealed class OfferLockSnapshot { public int V = 1; }\n")
    _owner._put_bytes(root, contract_c, "public sealed class MapRouteSnapshot { public int V = 1; }\n")
    _owner._put_bytes(root, contract_b, "public sealed class ShopOfferSnapshot { public int V = 1; }\n")
    _owner._put_bytes(root, adapter_a, (
        "using Godot;\n"
        "public partial class RewardOfferProvider : Control\n"
        "{\n"
        "    public override void _Ready()\n"
        "    {\n"
        "        var claimBtn = GetNode<Button>(\"ClaimButton\");\n"
        "        claimBtn.Pressed += OnClaimPressed;\n"
        "    }\n"
        "    public void OnClaimPressed() {}\n"
        "}\n"
    ))
    _owner._put_bytes(root, scene_a, (
        "[gd_scene load_steps=2 format=3]\n"
        "[ext_resource type=\"Script\" path=\"res://Game.Godot/Scripts/Reward/RewardOfferProvider.cs\" id=\"1_rew\"]\n"
        "[node name=\"RewardRoot\" type=\"Control\"]\n"
        "script = ExtResource(\"1_rew\")\n"
        "[node name=\"ClaimButton\" type=\"Button\" parent=\".\"]\n"
    ))
    _owner._put_bytes(root, input_test_a, 'extends GdUnitTestSuite\nfunc test_reward_input():\n    var ev = InputEventAction.new()\n    get_viewport().push_input(ev)\n')
    _owner._put_bytes(root, scene_test_c, "extends GdUnitTestSuite\nfunc test_map_scene():\n    var ev = InputEventAction.new()\n    get_viewport().push_input(ev)\n")
    _owner._put_bytes(root, scene_test_b, "extends GdUnitTestSuite\nfunc test_shop_scene():\n    var ev = InputEventAction.new()\n    get_viewport().push_input(ev)\n")
    _owner._put_bytes(root, core_test_a, "public class RewardTests { [Fact] public void TestCase() {} }\n")
    _owner._put_bytes(root, core_test_c, "public class MapRouteTests { [Fact] public void TestCase() {} }\n")
    _owner._put_bytes(root, core_test_b, "public class ShopTests { [Fact] public void TestCase() {} }\n")
    if nonflow_valid:
        _owner._put_bytes(root, nonflow_script, "print('nonflow ok')\n")


def _write_flow_fixture_task_views(
    _owner, root, contract_a, contract_c, contract_b, input_test_a, scene_test_c, scene_test_b,
    core_test_a, core_test_c, core_test_b, flow_b_implemented, include_nonflow_plan,
):
    master_rows = [
        {"id": 84, "title": "Offer Core", "status": "done", "dependencies": []},
        {"id": 114, "title": "Reward UI", "status": "done", "dependencies": [84]},
        {"id": 60, "title": "Map Route", "status": "done", "dependencies": []},
        {"id": 70, "title": "Shop Core", "status": "done" if flow_b_implemented else "pending", "dependencies": [84]},
        {"id": 200, "title": "Dedicated Integration Owner", "status": "in-progress", "dependencies": []},
    ]
    if include_nonflow_plan:
        master_rows.append({"id": 95, "title": "Static Budget Check", "status": "done", "dependencies": []})
    _owner._put_json(root, ".taskmaster/tasks/tasks.json", {"master": {"tasks": master_rows}})
    back_rows = [
        {"id": "B-84", "taskmaster_id": 84, "status": "done", "contractRefs": [contract_a], "overlay_refs": [], "test_refs": [core_test_a]},
        {"id": "B-60", "taskmaster_id": 60, "status": "done", "contractRefs": [contract_c], "overlay_refs": [], "test_refs": [core_test_c]},
        {"id": "B-70", "taskmaster_id": 70, "status": "done" if flow_b_implemented else "pending", "contractRefs": [contract_b, contract_a], "overlay_refs": [], "test_refs": [core_test_b]},
    ]
    if include_nonflow_plan:
        back_rows.append({"id": "B-95", "taskmaster_id": 95, "status": "done", "contractRefs": [], "overlay_refs": [], "test_refs": []})
    _owner._put_json(root, ".taskmaster/tasks/tasks_back.json", back_rows)
    _owner._put_json(root, ".taskmaster/tasks/tasks_gameplay.json", [
        {"id": "G-114", "taskmaster_id": 114, "status": "done", "contractRefs": [contract_a], "overlay_refs": [], "test_refs": [input_test_a]},
        {"id": "G-60", "taskmaster_id": 60, "status": "done", "contractRefs": [contract_c], "overlay_refs": [], "test_refs": [scene_test_c]},
        {"id": "G-70", "taskmaster_id": 70, "status": "done" if flow_b_implemented else "pending", "contractRefs": [contract_b], "overlay_refs": [], "test_refs": [scene_test_b]},
        {"id": "G-200", "taskmaster_id": 200, "status": "in-progress", "contractRefs": [], "overlay_refs": [], "test_refs": []},
    ])
    return back_rows
