"""Execute and revalidate each guarded Chapter 6 step."""

from __future__ import annotations

from typing import Any


class GuardedLaneSteps:
    def __init__(self, m, task_id, out_dir, profile_policy, gate_handle, handoff, summary, initial_route,
                 record_residual):
        self.m = m
        self.task_id = task_id
        self.out_dir = out_dir
        self.profile_policy = profile_policy
        self.gate_handle = gate_handle
        self.handoff = handoff
        self.summary = summary
        self.initial_route = initial_route
        self.record_residual = record_residual

        self.post_review_route = {}
        self.final_route = {}

    def required(self, name: str, cmd: list[str]) -> bool:
        route_payload: dict[str, Any] | None = None
        if name in {"check-tdd-plan", "red-first", "green", "refactor", "review-pipeline", "review-pipeline-fork"}:
            route_payload = self.initial_route
        elif name in {"local-hard-checks-preflight", "local-hard-checks"}:
            route_payload = self.final_route if isinstance(self.final_route, dict) and self.final_route else self.post_review_route
        if not self.m._route_execution_allowed(route_payload) or self.m._route_blocked_by(route_payload) == "chapter5_readiness":
            self.summary["status"] = "blocked"
            self.summary["stop_reason"] = "chapter5_readiness"
            self.m._write_json(self.out_dir / "summary.json", self.summary)
            print(f"SINGLE_TASK_CHAPTER6 status=blocked task={self.task_id} stop=chapter5_readiness")
            return False
        if self.m._command_is_forbidden(route_payload, cmd):
            self.summary["status"] = "blocked"
            self.summary["stop_reason"] = f"forbidden-command:{name}"
            self.m._write_json(self.out_dir / "summary.json", self.summary)
            print(f"SINGLE_TASK_CHAPTER6 status=blocked task={self.task_id} stop={self.summary['stop_reason']}")
            return False
        if name in {"review-pipeline", "review-pipeline-fork"} and self.handoff.identity is not None:
            self.summary["status"] = "blocked"
            self.summary["stop_reason"] = "review_context_required"
            self.summary["pending_step"] = name
            self.summary["next_action"] = self.m._review_context_next_action()
            self.m._write_json(self.out_dir / "summary.json", self.summary)
            print(f"SINGLE_TASK_CHAPTER6 status=blocked task={self.task_id} stop=review_context_required")
            print(self.summary["next_action"])
            return False
        # Enforce --skip-project-health on local-hard-checks (forbid implicit global Knowledge refresh in Chapter 6).
        effective_cmd = list(cmd)
        if name == "local-hard-checks" and "--skip-project-health" not in effective_cmd:
            effective_cmd.append("--skip-project-health")

        if not self._revalidate_boundary(name):
            return False
        step = self.m._run_plain_step(self.out_dir, name=name, cmd=effective_cmd)
        self.summary["steps"].append(step)
        if self.gate_handle is not None:
            event_kind = "rework" if name == "needs-fix-fast" else "execution"
            self.m.ch6_gate.record_chapter6_gate_event(
                self.m._repo_root(),
                task_id=self.task_id,
                consumer="run_single_task_chapter6_lane",
                event_kind=event_kind,
                gate_result=self.gate_handle.gate_result,
                out_dir=self.out_dir,
                extra={"step_name": name, "rc": int(step["rc"])},
            )
        if int(step["rc"]) != 0:
            self.summary["status"] = "fail"
            self.summary["stop_reason"] = name
            if self.gate_handle is not None and not self.gate_handle.legacy_a_passthrough:
                import _b_route_defect_routing as _defect_routing

                self.summary["b_route_defect_routing"] = _defect_routing.build_chapter6_handoff_summary(
                    self.m._repo_root(),
                    self.task_id,
                    run_dir=self.out_dir,
                    fix_through=str(self.profile_policy.get("fix_through") or "P1"),
                )
            self.m._write_json(self.out_dir / "summary.json", self.summary)
            print(f"SINGLE_TASK_CHAPTER6 status=fail task={self.task_id} stop={name}")
            return False
        return True

    def _revalidate_boundary(self, name):
        # Revalidate B-route InputSet / pending / readiness boundary BEFORE executing every step.
        if self.gate_handle is not None:
            try:
                refreshed_gate = self.gate_handle.revalidate_boundary(
                    step_name=name,
                    model_invocation=(name in {"red-first", "review-pipeline", "review-pipeline-fork", "needs-fix-fast"}),
                    file_write=(name in {"check-tdd-plan", "red-first", "green", "refactor", "needs-fix-fast"}),
                )
                self.summary["b_route_gate"] = refreshed_gate
            except self.m.ch6_gate.Chapter6GateBlockedError as exc:
                res = exc.gate_result
                reason_code = str(res.get("reason_code") or "input_stale")
                return_stage = str(res.get("return_stage") or "5")
                self.summary["status"] = "blocked"
                self.summary["blocked_by"] = "b_route_chapter6_gate"
                self.summary["stop_reason"] = f"boundary_drift:{reason_code}:return_stage={return_stage}"
                self.summary["reason_code"] = reason_code
                self.summary["return_stage"] = return_stage
                self.summary["b_route_gate"] = res
                self.summary["runtime_verified"] = False
                self.summary["default_b_enabled"] = False
                self.m._write_json(self.out_dir / "summary.json", self.summary)
                print(f"SINGLE_TASK_CHAPTER6 status=blocked task={self.task_id} stop={self.summary['stop_reason']}")
                return False
        return True

    def route(self, name: str) -> dict[str, Any] | None:
        step, payload = self.m._run_json_step(
            self.out_dir,
            name=name,
            cmd=self.m.build_chapter6_route_cmd(self.task_id, record_residual=self.record_residual, fix_through=str(self.profile_policy["fix_through"])),
        )
        self.summary["steps"].append(step)
        self.summary[name.replace("-", "_")] = payload
        if int(step["rc"]) != 0:
            if str(payload.get("blocked_by") or "").strip() == "b_route_defect_routing":
                reason_code = str(payload.get("reason_code") or "conflict")
                return_stage = str(payload.get("return_stage") or "5")
                self.summary["status"] = "blocked"
                self.summary["blocked_by"] = "b_route_defect_routing"
                self.summary["reason_code"] = reason_code
                self.summary["return_stage"] = return_stage
                self.summary["resume_ref"] = payload.get("resume_ref")
                self.summary["stop_reason"] = f"b_route_defect_routing:{reason_code}:return_stage={return_stage}"
                self.m._write_json(self.out_dir / "summary.json", self.summary)
                print(f"SINGLE_TASK_CHAPTER6 status=blocked task={self.task_id} stop={self.summary['stop_reason']}")
                return None
            self.summary["status"] = "fail"
            self.summary["stop_reason"] = name
            self.m._write_json(self.out_dir / "summary.json", self.summary)
            print(f"SINGLE_TASK_CHAPTER6 status=fail task={self.task_id} stop={name}")
            return None
        return payload

    def route_failure_code(self) -> int:
        return 2 if str(self.summary.get("blocked_by") or "").strip() == "b_route_defect_routing" else 1
