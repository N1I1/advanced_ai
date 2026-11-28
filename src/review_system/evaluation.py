"""Private offline evidence, bounded artifact progress and decomposable rewards."""

import math
from pathlib import Path

from src.data_processing.common import records

from .agents import execute
from .data import check_review


class Evaluator:
    def __init__(self, root: Path, split: str, task_id: str):
        self.annotation = next(
            r for r in records(root / "annotations" / f"{split}.jsonl") if r["task_id"] == task_id
        )

    def step(self, b, role, ids, valid):
        metrics = {"artifact_valid": valid, "semantic_correctness": None, "mismatch": None}
        if not valid:
            return dict(metrics, mismatch=True)
        if role == "retrieval":
            labels = self.annotation["relevance_labels"]
            rank = [i for i in b.payload("selection")["ranking"] if i in b.selected]
            grades = [labels[i] for i in dict.fromkeys(rank)]

            def dcg(values):
                return sum((2**g - 1) / math.log2(n + 2) for n, g in enumerate(values))

            metrics.update(
                precision_at_k=sum(g >= 2 for g in grades) / len(grades),
                ndcg=dcg(grades) / max(1, dcg(sorted(labels.values(), reverse=True)[: len(grades)])),
                source="provisional rules",
            )
        elif role == "summary":
            metrics.update(
                assignment_coverage=len(ids),
                evidence_exact_match=True,
                complete_records=sum(bool(b.payload(i)["core_method"]) for i in ids),
            )
        elif role == "verification":
            issues = b.feedback(ids[0])
            sources = [p["abstract"] for p in b.papers.values()]
            metrics.update(
                target_current=True,
                reported_issues=len(issues),
                issue_evidence_exact=sum(
                    any(x["source_evidence"] and x["source_evidence"] in a for a in sources) for x in issues
                ),
            )
        elif role == "writing":
            metrics.update(b.compliance())
            if not all(metrics[k] for k in ("english", "citations_ok", "word_count_ok", "body_only")):
                metrics["mismatch"] = True
        return metrics

    def judge(self, client, b, tags):
        draft = b.items.get("review", {}).get("payload")
        if not draft:
            return None, 0.0
        ctx = dict(
            instruction=b.task["instruction"],
            research_questions=b.task["research_questions"],
            requirements=b.rules,
            papers=list(b.papers.values()),
            review=draft["review"],
            measured_compliance=check_review(
                draft["review"], draft["cited_paper_ids"], set(b.papers), b.rules
            ),
            cited_metadata=[
                {k: v for k, v in b.papers[i].items() if k != "abstract"}
                for i in draft["cited_paper_ids"]
                if i in b.papers
            ],
            rubric=self.annotation["evaluation_rubric"],
            dimensions=b.cfg["weights"],
        )
        verdict = execute(client, "judge", b.cfg["judge"], ctx, None, dict(tags, stage="evaluation"))
        return verdict, sum(verdict[k] * w for k, w in b.cfg["weights"].items())


def progress(b) -> float:
    selected = b.selected
    summaries = b.summaries()
    total = max(1, len(selected))
    draft = b.payload("review")
    check = b.compliance()
    parts = [
        min(1, len(selected) / b.rules["min_citations"]),
        sum(not b.bad(i) for i in summaries) / total,
        (sum(b.passed(i) for i in summaries) / total + int(b.passed("review"))) / 2,
        (1 + sum(check[k] for k in ("english", "citations_ok", "word_count_ok", "body_only"))) / 5
        if draft
        else 0,
    ]
    return sum(w * v for w, v in zip(b.cfg["reward"]["progress"], parts, strict=True))


def reward(cfg, before, after, tokens, mismatch, done, quality, success):
    c = cfg["reward"]
    components = dict(
        progress_reward=c["alpha"] * (after - before),
        token_penalty=-c["beta"] * tokens / c["token_reference"] if tokens is not None else None,
        mismatch_penalty=-c["mismatch"] * int(mismatch is True),
        step_penalty=-c["step"],
        terminal_quality_reward=(None if quality is None else c["final_quality"] * quality) if done else 0.0,
        terminal_failure_penalty=-c["failure"] * int(done and not success),
    )
    components["total_reward"] = sum(components.values()) if None not in components.values() else None
    return components
