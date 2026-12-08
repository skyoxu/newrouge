"""Build prototype workflow and authoring commands."""

from __future__ import annotations


def build_run_prototype_tdd_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/run_prototype_tdd.py",
        "--slug",
        args.slug,
        "--stage",
        args.stage,
    ]
    if args.expect:
        cmd += ["--expect", args.expect]
    if args.prototype_dir:
        cmd += ["--prototype-dir", args.prototype_dir]
    if args.record_path:
        cmd += ["--record-path", args.record_path]
    if args.skip_record:
        cmd.append("--skip-record")
    if args.owner:
        cmd += ["--owner", args.owner]
    for item in args.related_task_id:
        cmd += ["--related-task-id", item]
    if args.hypothesis:
        cmd += ["--hypothesis", args.hypothesis]
    if args.core_player_fantasy:
        cmd += ["--core-player-fantasy", args.core_player_fantasy]
    if args.minimum_playable_loop:
        cmd += ["--minimum-playable-loop", args.minimum_playable_loop]
    if args.game_feature:
        cmd += ["--game-feature", args.game_feature]
    if args.core_gameplay_loop:
        cmd += ["--core-gameplay-loop", args.core_gameplay_loop]
    if args.win_fail_conditions:
        cmd += ["--win-fail-conditions", args.win_fail_conditions]
    if args.game_type_specific_game_type:
        cmd += ["--game-type-specific-game-type", args.game_type_specific_game_type]
    if args.game_type_specific_guide_path:
        cmd += ["--game-type-specific-guide-path", args.game_type_specific_guide_path]
    for item in args.game_type_specific_section:
        cmd += ["--game-type-specific-section", item]
    for item in args.scope_in:
        cmd += ["--scope-in", item]
    for item in args.scope_out:
        cmd += ["--scope-out", item]
    for item in args.success_criteria:
        cmd += ["--success-criteria", item]
    for item in args.evidence:
        cmd += ["--evidence", item]
    if args.next_step:
        cmd += ["--next-step", args.next_step]
    if args.create_record_only:
        cmd.append("--create-record-only")
    for item in args.dotnet_target:
        cmd += ["--dotnet-target", item]
    if args.filter:
        cmd += ["--filter", args.filter]
    if args.configuration:
        cmd += ["--configuration", args.configuration]
    if args.godot_bin:
        cmd += ["--godot-bin", args.godot_bin]
    for item in args.gdunit_path:
        cmd += ["--gdunit-path", item]
    if args.timeout_sec:
        cmd += ["--timeout-sec", str(args.timeout_sec)]
    if args.out_dir:
        cmd += ["--out-dir", args.out_dir]
    return cmd


def build_run_prototype_workflow_cmd(args) -> list[str]:
    cmd = ["py", "-3", "scripts/python/run_prototype_workflow.py"]
    if args.prototype_file:
        cmd += ["--prototype-file", args.prototype_file]
    for item in args.set:
        cmd += ["--set", item]
    if getattr(args, "confirm", False):
        cmd.append("--confirm")
    if getattr(args, "godot_bin", ""):
        cmd += ["--godot-bin", args.godot_bin]
    if int(getattr(args, "stop_after_day", 0) or 0):
        cmd += ["--stop-after-day", str(args.stop_after_day)]
    if getattr(args, "resume_active", ""):
        cmd += ["--resume-active", args.resume_active]
    if args.score_engine:
        cmd += ["--score-engine", args.score_engine]
    if args.score_timeout_sec is not None:
        cmd += ["--score-timeout-sec", str(args.score_timeout_sec)]
    if getattr(args, "self_check", False):
        cmd.append("--self-check")
    return cmd


def build_create_prototype_scene_cmd(args) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/create_prototype_scene.py",
        "--slug",
        args.slug,
    ]
    if getattr(args, "scene_root", ""):
        cmd += ["--scene-root", args.scene_root]
    if getattr(args, "prototype_root", ""):
        cmd += ["--prototype-root", args.prototype_root]
    return cmd
