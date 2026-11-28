"""Audit the actual serialized artifacts, independently recomputing duplicate clusters and labels."""

import math
import random
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean, pstdev

from .common import jsonl, read, records, save
from .pool import apportioned, groups
from .relevance import SOURCE, evaluation_rubric, evidence, instruction

PUBLIC = set(
    "task_id topic_id subtopic_id instruction instruction_type focus_points research_questions candidate_paper_ids requirements token_budget budget_level budget_source candidate_input_token_estimate".split()
)
HIDDEN = set(
    "retrieval_difficulty positive_paper_ids hard_negative_ids easy_negative_ids relevance_labels relevance_label_sources reference_key_points annotation_confidence evaluation_rubric evidence rule_version split".split()
)


def fields(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from fields(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from fields(v)


def validate(cfg: dict, topics: list, folder: Path, count: int) -> dict:
    """Accumulate actionable errors; an empty/incomplete build cannot pass."""
    from jsonschema import Draft202012Validator

    schemas = [
        Draft202012Validator(read(Path("schemas") / (name + ".json"))) for name in ("task", "annotation")
    ]
    pool = list(records(folder / "processed/papers.jsonl"))
    papers = {p["paper_id"]: p for p in pool}
    taxonomy = {s["id"]: (t, s) for t in topics for s in t["subtopics"]}
    classifications = {(r["paper_id"], r["subtopic_id"]): r for r in records(folder / "classification.jsonl")}
    errors = []
    warnings = []

    def check(value, reason):
        if not value:
            errors.append(reason)

    check(len(pool) == len(papers), "duplicate pool IDs")
    check(bool(pool), "empty experiment pool")
    group_map = groups(papers, cfg["near_duplicate_jaccard"])
    check(len(set(group_map.values())) == len(pool), "DOI/title/shingle near-duplicate in published pool")
    group_splits = defaultdict(set)
    for p in pool:
        group_splits[p["duplicate_group"]].add(p["split"])
        check(
            p["title"].strip() and p["abstract"].strip() and p["year"] != cfg["temporal_year"],
            f"invalid paper {p['paper_id']}",
        )
        for sid in p["topic_labels"]:
            yr = taxonomy[sid][1]["years"]
            check(yr[0] <= p["year"] <= yr[1] or p["classic_exception_reason"], f"topic year {p['paper_id']}")
    check(all(len(v) == 1 for v in group_splits.values()), "cross-split duplicate group")
    sets = []
    ids = set()
    seen = defaultdict(set)
    samples = defaultdict(list)
    distributions = defaultdict(Counter)
    spreads = defaultdict(list)
    task_bias = []
    types_by_diff = defaultdict(Counter)
    for split in cfg["splits"]:
        tasks = list(records(folder / f"tasks/{split}_tasks.jsonl"))
        annotations = list(records(folder / f"annotations/{split}.jsonl"))
        for schema, items in zip(schemas, [tasks, annotations]):
            for item in items:
                for problem in schema.iter_errors(item):
                    errors.append(
                        f"{item.get('task_id', '?')} schema {list(problem.path)}: {problem.message[:180]}"
                    )
        an = {a["task_id"]: a for a in annotations}
        check(
            len(an) == len(annotations) and set(an) == {t["task_id"] for t in tasks},
            f"{split} annotation alignment",
        )
        distributions["split"][split] = len(tasks)
        for task in tasks:
            tid = task["task_id"]
            check(tid not in ids, f"repeated task {tid}")
            ids.add(tid)
            candidates = task["candidate_paper_ids"]
            listed = set(candidates)
            sets.append((tid, listed))
            seen[split].update(listed)
            check(set(task) == PUBLIC and not HIDDEN.intersection(fields(task)), f"{tid} public field leak")
            check(len(candidates) == len(listed) == 30, f"{tid} candidates not distinct 30")
            check(listed <= papers.keys(), f"{tid} dangling reference")
            if not listed <= papers.keys() or tid not in an:
                continue
            check(all(papers[p]["split"] == split for p in listed), f"{tid} wrong split")
            a = an[tid]
            band = a["retrieval_difficulty"]
            sid = task["subtopic_id"]
            kind = task["instruction_type"]
            t, s = taxonomy[sid]
            check(
                all(
                    s["years"][0] <= papers[p]["year"] <= s["years"][1]
                    or papers[p].get("classic_exception_reason")
                    for p in listed
                ),
                f"{tid} candidate year outside instruction",
            )
            check(
                t["id"] == task["topic_id"] and all(task[k] == v for k, v in instruction(t, s, kind).items()),
                f"{tid} instruction",
            )
            check(a["evaluation_rubric"] == evaluation_rubric(s, kind), f"{tid} evaluation rubric")
            parts = [a[k] for k in ["positive_paper_ids", "hard_negative_ids", "easy_negative_ids"]]
            check(
                list(map(len, parts)) == cfg["difficulty"][band] and set(sum(parts, [])) == listed,
                f"{tid} difficulty or overlap",
            )
            labels = a["relevance_labels"]
            check(set(labels) == listed == set(a["relevance_label_sources"]), f"{tid} missing grade/source")
            check(
                a["annotation_confidence"] == "provisional"
                and set(a["relevance_label_sources"].values()) == {SOURCE},
                f"{tid} unreviewed provenance",
            )
            check(
                all(labels[p] in cfg["positive_grades"] for p in parts[0])
                and all(labels[p] in {0, 1} for p in parts[1] + parts[2]),
                f"{tid} grade partition",
            )
            check(
                all(
                    p in a["evidence"] and a["evidence"][p]["evidence"] in papers[p]["abstract"]
                    for p in listed
                ),
                f"{tid} non-verbatim evidence",
            )
            check(
                {r["paper_id"] for r in a["reference_key_points"]} == set(parts[0])
                and all(
                    r["abstract_quote"] in papers[r["paper_id"]]["abstract"]
                    for r in a["reference_key_points"]
                ),
                f"{tid} unsupported reference",
            )
            check(
                sum(papers[p]["is_survey"] for p in listed) <= math.floor(30 * cfg["survey_fraction"]),
                f"{tid} survey cap",
            )
            distributions["difficulty"][band] += 1
            distributions["instruction"][kind] += 1
            distributions["topic"][t["id"]] += 1
            distributions["subtopic"][sid] += 1
            types_by_diff[kind][band] += 1
            for group, pids in zip(["positive", "hard", "easy"], parts):
                distributions["sample_groups"][group] += len(pids)
                for pid in pids:
                    p = papers[pid]
                    rec = a["evidence"][pid]
                    check(rec["grade"] == labels[pid], f"{tid} evidence grade {pid}")
                    if group == "positive":
                        proof = evidence(p, classifications.get((pid, sid), {"confidence": "uncertain"})).get(
                            kind
                        )
                        check(
                            bool(proof)
                            and proof["evidence"] == rec["evidence"]
                            and proof["focus_evidence"] in p["abstract"],
                            f"{tid} instruction support {pid}",
                        )
                    label = "positive" if group == "positive" else "negative"
                    distributions["grades"][labels[pid]] += 1
                    distributions[f"{label}_years"][p["year"]] += 1
                    distributions[f"{label}_category"][p["primary_category"]] += 1
                    distributions[f"{label}_length_bins"][p["abstract_word_count"] // 50 * 50] += 1
                    spreads[label + "_length"].append(p["abstract_word_count"])
                    spreads[label + "_year"].append(p["year"])
                    samples[sid, group].append(
                        dict(
                            task_id=tid,
                            subtopic_id=sid,
                            instruction_type=kind,
                            instruction=task["instruction"],
                            group=group,
                            paper_id=pid,
                            grade=labels[pid],
                            title=p["title"],
                            abstract=p["abstract"],
                            excerpt=rec["evidence"],
                            provenance=SOURCE,
                            review_grade=None,
                            reviewer=None,
                        )
                    )
            task_bias.append(
                [
                    abs(
                        mean(papers[p][key] for p in parts[0])
                        - mean(papers[p][key] for p in parts[1] + parts[2])
                    )
                    for key in ("year", "abstract_word_count")
                ]
            )
    check(len(ids) == count, "target task count")
    check(dict(distributions["split"]) == apportioned(count, cfg["splits"]), "split sizes")
    check(
        distributions["difficulty"]
        == Counter(apportioned(count, dict(zip(cfg["difficulty"], cfg["difficulty_weights"])))),
        "difficulty margins",
    )
    check(all(not (seen[a] & seen[b]) for a, b in combinations(cfg["splits"], 2)), "candidate ID leakage")
    maximum = max((len(x & y) / len(x | y) for (_, x), (_, y) in combinations(sets, 2) if x | y), default=0)
    check(maximum < cfg.get("max_task_jaccard", 0.85), "excessively repeated candidate combinations")
    missing = sorted(taxonomy.keys() - distributions["subtopic"].keys())
    if missing:
        warnings.append(f"No tasks for {missing}")
    for k in ("year", "length"):
        pos, neg = spreads["positive_" + k], spreads["negative_" + k]
        if pos and neg:
            diff = abs(mean(pos) - mean(neg)) / max(1, (0.5 * (pstdev(pos) ** 2 + pstdev(neg) ** 2)) ** 0.5)
            if diff > cfg.get("bias_warning_smd", 0.25):
                warnings.append(f"standardized {k} difference {diff:.3f}")
    rng = random.Random(cfg["seed"] + 1)
    review = [rng.choice(rows) for key, rows in sorted(samples.items())]
    jsonl(folder / "review/relevance_sample.jsonl", review)
    strata = defaultdict(list)
    for r in classifications.values():
        strata[r["subtopic_id"], r["confidence"]].append(r)
    from .retrieval import load_papers

    picks = [rng.choice(v) for _, v in sorted(strata.items())]
    for (sid, status), v in sorted(strata.items()):
        if status == "uncertain":
            picks.append(max(v, key=lambda r: r.get("embedding_score", 0)))
    missing_ids = {r["paper_id"] for r in picks} - papers.keys()
    extras = load_papers(Path(cfg["output"]), missing_ids) if missing_ids else {}
    reference = papers | extras
    jsonl(
        folder / "review/classification_sample.jsonl",
        (
            r
            | dict(
                title=reference[r["paper_id"]]["title"],
                abstract=reference[r["paper_id"]]["abstract"],
                review_match=None,
            )
            for r in picks
        ),
    )
    from .diagnostics import shortcut_auc

    category_auc = shortcut_auc(folder, papers, cfg["splits"])
    for split, auc in category_auc.items():
        if auc > cfg.get("category_auc_warning", 0.75):
            warnings.append(f"High category-only AUC in {split}: {auc:.3f}")
    report = dict(
        heldout_primary_category_auc=category_auc,
        structural_pass=not errors,
        errors=errors,
        warnings=warnings,
        distributions=dict(distributions),
        instruction_by_difficulty=types_by_diff,
        pool_size=len(pool),
        distinct_tasks=len(ids),
        unique_used_papers=len(set.union(set(), *seen.values())),
        max_task_jaccard=maximum,
        overlapping_pool_groups=sum(len(v) > 1 for v in group_splits.values()),
        cross_split_candidate_ids=sum(len(seen[a] & seen[b]) for a, b in combinations(cfg["splits"], 2)),
        mean_task_abs_year_gap=mean(x[0] for x in task_bias) if task_bias else None,
        mean_task_abs_word_gap=mean(x[1] for x in task_bias) if task_bias else None,
        review_sample_size=len(review),
        label_status="automatic_provisional",
    )
    save(folder / "quality.json", report)
    return report
