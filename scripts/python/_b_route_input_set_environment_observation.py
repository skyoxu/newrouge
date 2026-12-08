"""Input set environment observation."""

from __future__ import annotations

from typing import Any


def _collect_environment_items(_owner, items: dict[tuple[str, str], dict[str, Any]]) -> None:
    """Record codec and policy/rules/environment identity items (return_stage='5')."""
    codec_payload = {
        "input_set_schema": _owner.SCHEMA,
        "content_codec": _owner.codec.CODEC_VERSION,
        "projection_codec": _owner.codec.PROJECTION_CODEC,
    }
    codec_raw_dg = _owner.codec.raw_digest(_owner._json_raw_bytes(codec_payload))
    codec_norm_dg = _owner.codec.canonical_digest(codec_payload)
    items[("codec", "b-route:codec")] = _owner._make_item(
        category="codec",
        locator="b-route:codec",
        raw_digest=codec_raw_dg,
        normalization_mode="canonical_json",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=codec_norm_dg,
        return_stage="5",
        details=codec_payload,
    )

    rules_identity, _rule_files = _owner.adoption_review.policy_observations()
    env_payload = {
        "policy_rules_identity": rules_identity,
        "os_name": _owner.os.name,
        "platform": _owner.sys.platform,
        "python_version": _owner.sys.version,
    }
    env_raw_dg = _owner.codec.raw_digest(_owner._json_raw_bytes(env_payload))
    env_norm_dg = _owner.codec.canonical_digest(env_payload)
    items[("environment", "b-route:environment")] = _owner._make_item(
        category="environment",
        locator="b-route:environment",
        raw_digest=env_raw_dg,
        normalization_mode="environment_identity",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=env_norm_dg,
        return_stage="5",
        details={
            "policy_rules_identity": rules_identity,
            "os_name": _owner.os.name,
            "platform": _owner.sys.platform,
        },
    )
