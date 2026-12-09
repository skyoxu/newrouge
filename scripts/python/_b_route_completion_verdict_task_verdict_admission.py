"""Completion verdict task verdict admission."""

from __future__ import annotations


def _validate_task_completion_request(_owner, task_id, payload, master_tasks, scope_doc, loaded_receipts):
    if task_id is None or type(task_id) is bool:
        raise _owner._err(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.PATH,
            None,
            "strict positive integer --task-id for level=task",
            task_id,
            None,
        )
    tid = _owner.ch6_gate.parse_strict_task_id(task_id)
    payload["task_id"] = tid
    payload["verified_scope"] = "task_local"

    if tid not in master_tasks:
        raise _owner._err(
            _owner.codec.ReasonCode.UNKNOWN_ENTITY,
            _owner.codec.Stage.TARGET,
            f"task:{tid}",
            "existing master task id in .taskmaster/tasks/tasks.json",
            tid,
            ".taskmaster/tasks/tasks.json",
        )
    if scope_doc is None:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            f"task:{tid}",
            "sealed VerificationScope (--verification-scope) for level=task",
            None,
            None,
        )
    if not loaded_receipts:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            f"task:{tid}",
            "at least one sealed coverage-receipt.json (--receipt) for level=task",
            [],
            payload.get("verification_scope_path"),
        )
    return tid


def _get_task_associated_flows(_owner, bindings, tid, manifest_doc, scope_doc, payload):
    mapped_flows: set[str] = set()
    for binfo in bindings.values():
        bdoc = binfo.get("doc") or {}
        for tm in bdoc.get("task_mappings") or []:
            if isinstance(tm, dict) and tm.get("task_id") == tid:
                mapped_flows.update(str(f) for f in (tm.get("flow_ids") or []) if isinstance(f, str))
    if isinstance(manifest_doc, dict):
        for f in manifest_doc.get("flows") or []:
            if isinstance(f, dict) and tid in (f.get("task_ids") or []):
                mapped_flows.add(str(f["id"]))
    for obl in scope_doc.get("obligations") or []:
        if isinstance(obl, dict) and tid in (obl.get("task_ids") or []):
            mapped_flows.update(str(f) for f in (obl.get("flow_ids") or []) if isinstance(f, str))

    dedicated_owners = _owner._compute_dedicated_integration_owners(manifest_doc, bindings)
    payload["dedicated_integration_owner_task_ids"] = sorted(dedicated_owners)
    return mapped_flows, dedicated_owners


def _collect_task_evidence_ownership(_owner, manifest_tests, task_test_refs, tid, manifest_doc, dedicated_owners, bindings):
    test_ref_owners: dict[str, set[int]] = {}
    for mt_id, mtest in manifest_tests.items():
        mpath = str(mtest.get("path") or "").strip().replace("\\", "/")
        owners_for_test = {
            t_owner for t_owner, paths in task_test_refs.items()
            if mpath and mpath in paths
        }
        test_ref_owners[mt_id] = owners_for_test

    tid_test_ref_ids = {
        mt_id for mt_id, owners_set in test_ref_owners.items() if tid in owners_set
    }

    # Collect handoff tests explicitly bound to tid
    tid_handoff_test_ids: set[str] = set()
    if isinstance(manifest_doc, dict):
        for mf in manifest_doc.get("flows") or []:
            if not isinstance(mf, dict):
                continue
            for edge in mf.get("handoffs") or []:
                if not isinstance(edge, dict):
                    continue
                if tid in {edge.get("producer_task"), edge.get("consumer_task"), edge.get("owner_task")}:
                    for ht in edge.get("test_ids") or []:
                        if isinstance(ht, str) and ht.strip():
                            ht_owners = test_ref_owners.get(ht, set())
                            # Include handoff test if owned by tid OR not exclusively owned by a different sibling task
                            if not ht_owners or tid in ht_owners or tid in dedicated_owners:
                                tid_handoff_test_ids.add(ht)

    # Collect binding obligation/impl IDs explicitly assigned to tid
    tid_assigned_oids: set[str] = set()
    for binfo in bindings.values():
        bdoc = binfo.get("doc") or {}
        pid = str(bdoc.get("plan_id") or "")
        for tm in bdoc.get("task_mappings") or []:
            if isinstance(tm, dict) and tm.get("task_id") == tid:
                for oid_ref in tm.get("obligation_ids") or []:
                    tid_assigned_oids.add(f"binding_obligation:{pid}:{oid_ref}")
                    tid_assigned_oids.add(str(oid_ref))
        for impl_obj in bdoc.get("implementation_objects") or []:
            if isinstance(impl_obj, dict) and tid in (impl_obj.get("responsible_task_ids") or []):
                if impl_obj.get("id"):
                    tid_assigned_oids.add(f"implementation_object:{pid}:{impl_obj['id']}")
        for bobl in bdoc.get("obligations") or []:
            if isinstance(bobl, dict) and tid in (bobl.get("task_ids") or []):
                if bobl.get("id"):
                    tid_assigned_oids.add(f"binding_obligation:{pid}:{bobl['id']}")
                    tid_assigned_oids.add(str(bobl["id"]))
                for bt in bobl.get("test_ids") or []:
                    if isinstance(bt, str) and bt.strip():
                        tid_assigned_oids.add(f"test:{bt}")
    return test_ref_owners, tid_test_ref_ids, tid_handoff_test_ids, tid_assigned_oids
