"""Commit record memo entry."""

from __future__ import annotations

import _b_route_commit_memo_contained_paths as _memo_contained_paths
import _b_route_commit_memo_publication_history as _memo_publication_history
import _b_route_commit_memo_reference_and_task_digests as _memo_reference_and_task_digests


def _install_records_memo(_owner):
    if getattr(_owner.records, '_commit_memo_installed', False):
        return
    _memo_contained_paths._install_record_byte_memo(_owner)
    _memo_publication_history._install_record_publication_memo(_owner)
    _memo_reference_and_task_digests._install_record_ref_path_memo(_owner)
    _memo_reference_and_task_digests._install_record_task_digest_memo(_owner)
    _memo_reference_and_task_digests._install_record_schema_memo(_owner)
    _owner.records._commit_memo_installed = True
