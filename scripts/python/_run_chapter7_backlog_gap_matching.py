"""Match story and gap evidence to tasks or verified obligations."""

from __future__ import annotations

from typing import Any


def _extract_gap_signals(m, design_text: str) -> list[str]:
    signals: list[str] = []
    keywords = [
        "partial",
        "partially",
        "still",
        "not fully",
        "need ",
        "needs ",
        "remaining",
        "未",
        "仍",
        "待",
        "缺",
        "不完整",
        "未完全",
        "后续",
    ]
    strong_nouns = {
        "surface",
        "surfaces",
        "panel",
        "panels",
        "dialog",
        "flow",
        "flows",
        "screen",
        "screens",
        "report",
        "reports",
        "readout",
        "readouts",
        "onboarding",
        "tutorial",
        "achievement",
        "achievements",
        "difficulty",
        "reward",
        "rewards",
        "meta",
        "audit",
        "migration",
        "summary",
    }
    for raw in design_text.splitlines():
        line = raw.strip()
        if len(line) < 18 or len(line) > 260:
            continue
        if line.startswith("#") or line.startswith("|") or line.startswith("```"):
            continue
        lowered = line.lower()
        if not (any(keyword in lowered for keyword in keywords) or any(keyword in line for keyword in ["未", "仍", "待", "缺", "不完整", "未完全", "后续"])):
            continue
        token_hits = m._tokenize(line)
        if not (token_hits & strong_nouns):
            continue
        if any(
            phrase in lowered
            for phrase in [
                "当前里程碑的价值",
                "玩法框架仍然",
                "建造决策既是",
                "内容段落类型",
                "如果未来扩展版本",
                "如果后续要补正式视觉",
                "核心信息传达仍应",
                "玩家认为高压来自系统",
                "可在后续版本评估",
                "主要短板在玩家面收口",
            ]
        ):
            continue
        if any(keyword in lowered for keyword in keywords) or any(keyword in line for keyword in ["未", "仍", "待", "缺", "不完整", "未完全", "后续"]):
            signals.append(line)
    return list(dict.fromkeys(signals))


def _top_matches(m, text: str, scored_tasks: list[dict[str, Any]], *, limit: int) -> list[dict[str, Any]]:
    query_tokens = m._tokenize(text)
    matches: list[dict[str, Any]] = []
    for task in scored_tasks:
        score = m._score(query_tokens, task["tokens"], task["title_tokens"])
        if score <= 0:
            continue
        matches.append(
            {
                "task_id": task["task_id"],
                "title": task["title"],
                "status": task["status"],
                "score": score,
            }
        )
    matches.sort(key=lambda item: (-item["score"], item["task_id"]))
    return matches[:limit]


def _bucket_for_match(m, matches: list[dict[str, Any]], *, threshold: float) -> str:
    if not matches:
        return "not-clearly-covered"
    top = matches[0]
    if float(top["score"]) < threshold:
        return "not-clearly-covered"
    task_id = int(top["task_id"])
    if 1 <= task_id <= 40:
        return "covered-by-t1-t40"
    if 41 <= task_id <= 46:
        return "covered-by-t41-t46"
    return "covered-by-existing-post-46"


def _reuse_tokens(m, text: str) -> set[str]:
    return m._tokenize(text) - m._REUSE_GENERIC_STOPWORDS


def _matches_reused_obligation(m, query_text: str, obligation_records: list[dict[str, Any]]) -> bool:
    """Require exact Flow/Obligation/Req anchor match OR >= 0.6 stopword-filtered token coverage against a single obligation."""
    if not obligation_records:
        return False
    q_lower = str(query_text or "").lower()
    q_tokens = m._reuse_tokens(query_text)
    for rec in obligation_records:
        anchors: set[str] = rec["anchors"]
        for anc in anchors:
            if anc and m.re.search(rf"(?<![a-z0-9_-]){m.re.escape(anc)}(?![a-z0-9_-])", q_lower):
                return True
        obl_tokens: set[str] = rec["tokens"]
        if not q_tokens or not obl_tokens:
            continue
        shared = q_tokens & obl_tokens
        if not shared:
            continue
        q_cov = len(shared) / len(q_tokens)
        o_cov = len(shared) / len(obl_tokens)
        if len(shared) >= 2 and (q_cov >= 0.6 or o_cov >= 0.6):
            return True
    return False
