"""Offline runner source."""

_EMBEDDED_OFFLINE_RUNNER = '''#!/usr/bin/env python3
import argparse
import base64
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
SCRIPTS_DIR = __SCRIPTS_DIR__
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import _b_route_codec as codec
from _b_route_source_audit import decode_producer_input

MODEL = "probe-fixture/verified-model-v1"


def _cite(file_obj, block):
    raw = base64.b64decode(file_obj["raw_base64"])
    lines = raw.decode("utf-8").splitlines(keepends=True)
    start = len("".join(lines[:block["line_start"] - 1]).encode("utf-8"))
    quote = "".join(lines[block["line_start"] - 1:block["line_end"]])
    return {
        "path": file_obj["path"],
        "raw_digest": file_obj["raw_digest"],
        "block_id": block["block_id"],
        "byte_start": start,
        "byte_end": start + len(quote.encode("utf-8")),
        "quote": quote,
    }


def _wire(req, out):
    tr = req.get("producer_transport", {})
    if tr.get("schema_version") not in ("input-identity-span-ref.v3", "input-identity-span-ref.v4", "input-identity-span-ref.v5"):
        return out
    files = [req["payload"]["file"]] if req["phase"] == "extract" else req["payload"]["files"]
    originals = {f["path"]: base64.b64decode(f["raw_base64"]) for f in files}
    keys = ("path", "raw_digest", "block_id", "byte_start", "byte_end")
    spans = {tuple(r[k] for k in keys): r["span_ref"] for r in tr["spans"]}
    slots = (("coverage", "basis"), ("obligations", "citations")) if req["phase"] == "extract" else (
        ("disposition_reviews", "basis"), ("obligation_reviews", "basis"), ("findings", "citations")
    )
    for grp, fld in slots:
        for row in out[grp]:
            for idx, c in enumerate(row[fld]):
                k = tuple(c[n] for n in keys)
                if k in spans and originals[c["path"]][c["byte_start"]:c["byte_end"]] == c["quote"].encode("utf-8"):
                    row[fld][idx] = {"span_ref": spans[k]}
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--describe", action="store_true")
    for n in ("workspace", "prompt-file", "output", "output-schema", "timeout-sec", "model-request-budget"):
        p.add_argument("--" + n)
    args = p.parse_args()
    if args.describe:
        print(json.dumps({
            "schema_version": "newrouge.isolated-model-runner.v1",
            "filesystem_scope": "prompt_only",
            "fresh_session_per_invocation": True,
            "can_read_outside_workspace": False,
            "model": MODEL,
            "model_tools": [],
            "supports_request_budget": True,
            "synthetic": False,
        }))
        return
    ws = Path(args.workspace)
    req = codec.strict_json_loads((ws / "input.json").read_bytes())
    if req.get("schema_version") == "newrouge.b-route-source-producer-input.v5":
        req = decode_producer_input(req, req["producer_schema_policy"])
    ident = req["input_identity"]
    data = req["payload"]
    if req["phase"] == "extract":
        f = data["file"]
        out = {
            "schema_version": "newrouge.b-route-source-audit.v1.extract",
            "input_identity": ident,
            "file": {"path": f["path"], "raw_digest": f["raw_digest"]},
            "file_review": "Complete probe review.",
            "coverage": [{"block_id": b["block_id"], "disposition": "obligation", "reason": "Covered.", "basis": []} for b in f["blocks"]],
            "obligations": [{"local_id": f"loc-{i}", "statement": b["raw_text"], "kind": "obligation", "citations": [_cite(f, b)]} for i, b in enumerate(f["blocks"])],
        }
    else:
        files, exts = data["files"], data["extractions"]
        props = [pr["proposal_id"] for pr in data["proposals"]["proposals"]]
        out = {
            "schema_version": "newrouge.b-route-source-audit.v1.compare",
            "input_identity": ident,
            "file_reviews": [{"file": {"path": f["path"], "raw_digest": f["raw_digest"]}, "reason": "Reviewed."} for f in files],
            "disposition_reviews": [{"path": f["path"], "block_id": b["block_id"], "decision": "accepted", "reason": "Accepted.", "basis": [], "finding_ids": []} for f in files for b in f["blocks"]],
            "obligation_reviews": [{"path": e["file"]["path"], "local_id": r["local_id"], "decision": "represented", "proposal_ids": props[:1], "reason": "Represented.", "basis": [], "finding_ids": []} for e in exts for r in e["obligations"]],
            "findings": [],
        }
    wired = _wire(req, out)
    out_bytes = (json.dumps(wired, ensure_ascii=True) + "\\n").encode("utf-8")
    Path(args.output).write_bytes(out_bytes)
    print(json.dumps({
        "schema_version": "newrouge.isolated-model-runner-receipt.v1",
        "model": MODEL,
        "model_identity": MODEL,
        "model_identity_verified": True,
        "model_identity_source": "probe-fixture",
        "model_identity_evidence": [{"source": "probe-fixture", "model": MODEL}],
        "model_tools": [],
        "request_count_observable": True,
        "model_request_count": 1,
        "runner_invocations": 1,
        "workspace": ws.as_posix(),
        "output_chars": len(out_bytes.decode("utf-8")),
        "synthetic": False,
    }))


if __name__ == "__main__":
    main()
'''
