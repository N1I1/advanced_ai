"""Fixed-order public features, computed only from task text and online observations."""

import json
from pathlib import Path

import numpy as np

from src.data_processing.embedding import encode

from .actions import AgentRole

TYPES = ["Overview", "Taxonomy", "Comparison", "Problem-oriented", "Comprehensive"]
ROLES = tuple(AgentRole)


def similarities(b):
    cfg = json.loads(Path("configs/pipeline.json").read_text())
    texts = {i: p["title"] + " " + p["abstract"] for i, p in b.papers.items()}
    texts["query:" + b.task["task_id"]] = " ".join(b.task["research_questions"] + b.task["focus_points"])
    vectors, _ = encode(cfg, texts)
    q = vectors.pop("query:" + b.task["task_id"])
    return sorted((float(np.dot(q, v)) for v in vectors.values()), reverse=True)


def resource_features(cfg, memory, spent):
    """Encode raw cumulative usage and causal agent history for live and archived states."""
    ref = cfg["reward"]["token_reference"]

    def cost(n):
        if cfg.get("state_normalization", {}).get("resource_curve") == "smooth":
            return n / (n + ref)
        return min(1.0, n / ref)

    out = {}
    for action in cfg["actions"]:
        success, tokens, issues, count = memory.get(action, [0.0, 0.0, 0.0, 0])
        out.update(
            {
                action + ".success": success,
                action + ".tokens": cost(tokens),
                action + ".issues": issues,
                action + ".invocations": count / (count + 10),
            }
        )
    out["spent"] = cost(spent)
    return out


def features(b, memory):
    f = {}

    def put(name, value):
        f[name] = min(1.0, max(0.0, float(value)))

    for t in TYPES:
        put("type." + t, b.task["instruction_type"] == t)
    put("questions", len(b.task["research_questions"]) / 10)
    for k in ("require_comparison", "require_limitations"):
        put(k, b.task["requirements"][k])
    ref = b.cfg.get("state_normalization", {}).get("input_reference", b.cfg["reward"]["token_reference"])
    put("input_estimate", b.task["candidate_input_token_estimate"] / ref)
    ss = b.sims
    put("cosine_mean", (np.mean(ss) + 1) / 2)
    put("cosine_std", np.std(ss))
    k = b.rules["max_citations"]
    put("cosine_boundary", ss[k - 1] - ss[k] if len(ss) > k else 0)
    work = b.work()
    for role in ROLES:
        ids = work.get(role, [])
        context = b.context(role, ids) if ids else {}
        est = len(json.dumps(context)) / 4 if ids else 0
        if role == "summary":
            tries = max((b.attempts["summary:" + i] for i in ids), default=0)
        elif role == "verification":
            tries = max((b.attempts[b.check_key(i)] for i in ids), default=0)
        else:
            tries = b.attempts["review" if role == "writing" else "selection"]
        pending = len(ids)
        if role == "summary":
            pending = sum(not b.payload(i) or b.bad(i) for i in b.selected)
        if role == "verification":
            pending = sum(i not in b.checks for i in b.summaries()) + int(
                bool(b.payload("review")) and "review" not in b.checks
            )
        values = [
            bool(ids),
            pending / len(b.papers),
            est / ref,
            est / ref + sum(len(b.feedback(i)) for i in ids) / 10,
            tries / max(1, b.cfg["max_rework"]),
            bool(ids and tries),
        ]
        for n, v in zip(("available", "pending", "input", "complexity", "rework", "revision"), values):
            put(role + "." + n, v)
    resources = resource_features(b.cfg, memory, b.tokens)
    spent = resources.pop("spent")
    f.update(resources)
    summaries = b.summaries()
    total = max(1, len(b.selected))
    issues = [issue for key in set(b.selected + ["review"]) for issue in b.feedback(key)]
    values = [
        len(b.selected) / len(b.papers),
        len(summaries) / total,
        sum(b.passed(i) for i in summaries) / total,
        sum(i not in b.checks for i in summaries) / total,
        sum(i["severity"] != "minor" for i in issues) / 10,
        sum(i["severity"] == "minor" for i in issues) / 10,
        sum(max(0, v - 1) for v in b.attempts.values()) / b.cfg["max_steps"],
        bool(b.payload("review")),
        b.items.get("review", {}).get("version", 0) > 1,
        spent,
        max(0, 1 - b.tokens / b.task["token_budget"]) if b.task["token_budget"] else -1,
        1 - b.step / b.cfg["max_steps"],
    ]
    for n, v in zip(
        (
            "selected",
            "summarized",
            "verified",
            "pending_checks",
            "severe",
            "minor",
            "rework_total",
            "draft",
            "revised",
            "spent",
            "budget_remaining",
            "steps_remaining",
        ),
        values,
    ):
        put(n, v)
    if b.task["token_budget"] is None:
        f["budget_remaining"] = -1.0
    return f


def update_memory(memory, action, accepted, tokens, issues, alpha):
    old = memory.get(action, [0, 0, 0, 0])
    vals = [float(accepted), tokens, float(bool(issues))]
    memory[action] = [
        (old[i] * (1 - alpha) + alpha * x if old[3] else x) if x is not None else old[i]
        for i, x in enumerate(vals)
    ] + [old[3] + 1]


def names(cfg):
    return (
        ["type." + t for t in TYPES]
        + [
            "questions",
            "require_comparison",
            "require_limitations",
            "input_estimate",
            "cosine_mean",
            "cosine_std",
            "cosine_boundary",
        ]
        + [
            r + "." + n
            for r in ROLES
            for n in ("available", "pending", "input", "complexity", "rework", "revision")
        ]
        + [a + "." + n for a in cfg["actions"] for n in ("success", "tokens", "issues", "invocations")]
        + [
            "selected",
            "summarized",
            "verified",
            "pending_checks",
            "severe",
            "minor",
            "rework_total",
            "draft",
            "revised",
            "spent",
            "budget_remaining",
            "steps_remaining",
        ]
    )
