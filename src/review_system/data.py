"""Read only same-split runtime inputs. Annotations are opened separately by the evaluator."""

import json
import math
import re
from pathlib import Path

import jsonschema

from src.data_processing.common import records

CITATION = re.compile(r"\[arXiv:([^\]\s]+)\]")
WORDS = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")


def task_data(root: Path, split: str, index: int | str | dict) -> tuple[dict, dict]:
    if split not in ("train", "val", "test"):
        raise ValueError("Invalid split")
    tasks = list(records(root / "tasks" / f"{split}_tasks.jsonl"))
    if isinstance(index, int):
        task = tasks[index]
    else:
        tid = index["task_id"] if isinstance(index, dict) else index
        task = next((t for t in tasks if t["task_id"] == tid), None)
        if task is None or (isinstance(index, dict) and index != task):
            raise ValueError("Task is not a public record in the requested split")
    jsonschema.validate(task, json.loads(Path("schemas/task.json").read_text()))
    ids = set(task["candidate_paper_ids"])
    fields = (
        "paper_id",
        "title",
        "abstract",
        "authors",
        "year",
        "doi",
        "categories",
        "primary_category",
        "first_submit_date",
        "latest_version_date",
    )
    papers = {
        p["paper_id"]: {k: p[k] for k in fields}
        for p in records(root / "catalog" / f"{split}_papers.jsonl")
        if p["paper_id"] in ids
    }
    if papers.keys() != ids:
        raise ValueError("Incomplete candidate catalog")
    return task, {i: papers[i] for i in task["candidate_paper_ids"]}


def limits(task: dict, tolerance: float) -> dict:
    r = task["requirements"]
    n = r["target_length"]
    return dict(
        language=r["language"],
        target_words=n,
        min_words=math.ceil(n * (1 - tolerance) - 1e-7),
        max_words=math.floor(n * (1 + tolerance) + 1e-7),
        min_citations=r["min_citations"],
        max_citations=r["max_selected_papers"],
        summary_group_size=r["summary_group_size"],
    )


def check_review(review: str, ids: list, allowed: set, rules: dict) -> dict:
    citations = set(CITATION.findall(review))
    body = CITATION.sub("", review)
    words = len(WORDS.findall(body))
    # Conservative script check alongside the final verifier's language assessment.
    english = bool(re.search(r"\b(the|and|of|to|with)\b", body, re.I)) and len(
        re.findall(r"[\u4e00-\u9fff]", body)
    ) < max(2, words // 20)
    return dict(
        words=words,
        word_count_ok=rules["min_words"] <= words <= rules["max_words"],
        words_above_max=max(0, words - rules["max_words"]),
        words_below_min=max(0, rules["min_words"] - words),
        listed_but_not_cited=sorted(set(ids) - citations),
        cited_but_not_listed=sorted(citations - set(ids)),
        cited_outside_evidence=sorted(citations - allowed),
        citation_count=len(citations),
        citations_ok=citations == set(ids)
        and citations <= allowed
        and rules["min_citations"] <= len(citations) <= rules["max_citations"],
        english=english,
        body_only=not bool(re.search(r"^\s*#{0,6}\s*(?:references|bibliography)\s*$", review, re.I | re.M)),
    )


def compliant(result: dict) -> bool:
    return all(result[k] for k in ("word_count_ok", "citations_ok", "english", "body_only"))


def configure_task(task: dict, overrides: dict) -> dict:
    """Apply explicit protocol variants to a copy of a released English task and its instruction."""
    import copy

    if not overrides:
        return task
    allowed = {"target_length", "min_citations", "max_selected_papers", "summary_group_size"}
    if set(overrides) - allowed or any(type(v) is not int or v < 1 for v in overrides.values()):
        raise ValueError("Unsupported protocol override")
    out = copy.deepcopy(task)
    old = task["requirements"]
    r = out["requirements"]
    r.update(overrides)
    if not r["min_citations"] <= r["max_selected_papers"] <= len(task["candidate_paper_ids"]):
        raise ValueError("Invalid citation bounds")
    for before, after in [
        (f"{old['target_length']:,} words", f"{r['target_length']:,} words"),
        (
            f"{old['min_citations']} to {old['max_selected_papers']} relevant papers",
            f"{r['min_citations']} to {r['max_selected_papers']} relevant papers",
        ),
    ]:
        if before not in out["instruction"]:
            raise ValueError("Unknown instruction version")
        out["instruction"] = out["instruction"].replace(before, after)
    return out
