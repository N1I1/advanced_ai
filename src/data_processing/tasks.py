"""Build independent public task and private annotation artifacts within preassigned paper pools."""

import math
import random
from collections import Counter, defaultdict
from pathlib import Path

from .common import digest, jsonl, save
from .pool import apportioned
from .relevance import FORMATS, SOURCE, evidence, instruction, negative


def design(cfg: dict, topics: list, count: int) -> list:
    """Balance independent margins, using each facet/type combination at most once."""
    rng = random.Random(cfg["seed"])
    facets = [(t, s) for t in topics for s in t["subtopics"]]
    rng.shuffle(facets)
    kinds = list(FORMATS)
    slots = []
    for round_no in range(len(kinds)):
        for i, (topic, facet) in enumerate(facets):
            slots.append((topic, facet, kinds[(round_no + i) % len(kinds)]))
    if count > len(slots):
        raise ValueError("Requested more distinct instructions than configured designs")
    slots = slots[:count]
    weights = dict(zip(cfg["difficulty"], cfg["difficulty_weights"], strict=True))

    def expanded(weights):
        items = [key for key, n in apportioned(count, weights).items() for _ in range(n)]
        rng.shuffle(items)
        return items

    ds = expanded(weights)
    splits = expanded(cfg["splits"])
    return list(zip(slots, splits, ds))


def feasible_schedule(plans: list, eligible: dict, papers: dict, cfg: dict) -> list:
    """Match distinct instructions to split/difficulty slots without moving any papers."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    rng = random.Random(cfg["seed"])
    costs = np.empty((len(plans), len(plans)))
    counts = {
        key: Counter(papers[p]["split"] for p in labels if not papers[p]["is_survey"])
        for key, labels in eligible.items()
    }
    for i, ((_, facet, kind), original_split, original_diff) in enumerate(plans):
        for j, (_, split, diff) in enumerate(plans):
            available = counts.get((facet["id"], kind), {}).get(split, 0)
            need = cfg["difficulty"][diff][0]
            shortage = max(0, need - available)
            costs[i, j] = (
                10000 * bool(shortage)
                + 100 * shortage
                + (original_split != split)
                + (original_diff != diff)
                + rng.random() * 0.25
            )
    left, right = linear_sum_assignment(costs)
    return [(plans[i][0], *plans[j][1:]) for i, j in zip(left, right, strict=True)]


def create_tasks(cfg: dict, topics: list, pool: list, rows: list, folder: Path, count: int) -> dict:
    papers = {p["paper_id"]: p for p in pool}
    indexed = defaultdict(dict)
    eligible = defaultdict(dict)
    alternatives = defaultdict(list)
    for r in rows:
        pid, sid = r["paper_id"], r["subtopic_id"]
        if pid not in papers:
            continue
        indexed[sid][pid] = r
        labels = evidence(papers[pid], r)
        for kind, label in labels.items():
            eligible[sid, kind][pid] = label
            alternatives[pid, kind].append((sid, label))
    plans = feasible_schedule(design(cfg, topics, count), eligible, papers, cfg)
    output = defaultdict(list)
    anns = defaultdict(list)
    failures = []
    used = defaultdict(int)
    combos = set()
    for (t, s, kind), split, diff in plans:
        sid = s["id"]
        tid = digest([cfg["seed"], sid, kind])[:20]
        rng = random.Random(tid)
        pids = [
            p
            for p in papers
            if papers[p]["split"] == split
            and (
                s["years"][0] <= papers[p]["year"] <= s["years"][1]
                or papers[p].get("classic_exception_reason")
            )
        ]
        positive = {pid: eligible[sid, kind][pid] for pid in pids if pid in eligible[sid, kind]}
        negatives = {"hard": {}, "easy": {}}
        neighbors = set(t["adjacent"])
        # Prefer same-facet neighbors for the hard queue and diverse AI methods for the easy queue.
        # Examine the full split if either queue has not reached its target capacity.
        near = []
        distant = []
        for pid in pids:
            if pid not in positive and alternatives.get((pid, kind)):
                alts = alternatives[pid, kind]
                target_queue = (
                    near if any(a.split(".")[0] in neighbors | {t["id"]} for a, _ in alts) else distant
                )
                target_queue.append(pid)
        rng.shuffle(near)
        rng.shuffle(distant)
        scan = near[:160] + distant[:160] + near[160:] + distant[160:]
        for pid in scan:
            if min(map(len, negatives.values())) >= 64:
                break
            for alt in alternatives[pid, kind]:
                verdict = negative(papers[pid], indexed[sid].get(pid), t, s, kind, alt, neighbors)
                if verdict:
                    bucket, grade, quote = verdict
                    if len(negatives[bucket]) < 160:
                        negatives[bucket][pid] = dict(grade=grade, evidence=quote, alternative=alt[0])
                    break
        needed = cfg["difficulty"][diff]
        capacity = [len(positive), len(negatives["hard"]), len(negatives["easy"])]
        success = False
        for attempt in range(5):
            # Diversify target methods and avoid repeated papers across tasks. Negatives match covariates below.
            strata = defaultdict(list)
            for pid in positive:
                r = indexed[sid][pid]
                strata[(r["facet_hits"] or [sid])[0], papers[pid]["year"] // 2].append(pid)
            for ids in strata.values():
                rng.shuffle(ids)
                ids.sort(key=lambda k: -used[k])
            strata_keys = list(strata)
            rng.shuffle(strata_keys)
            pos = []
            survey_max = math.floor(30 * cfg["survey_fraction"])
            survey_n = 0
            while len(pos) < needed[0] and any(strata.values()):
                for key in strata_keys:
                    if strata[key]:
                        pid = strata[key].pop()
                        if not papers[pid]["is_survey"] or survey_n < survey_max:
                            pos.append(pid)
                            survey_n += int(papers[pid]["is_survey"])
                    if len(pos) == needed[0]:
                        break
            chosen = [pos]
            if len(pos) != needed[0]:
                break
            for bucket, n in zip(["hard", "easy"], needed[1:]):
                available = list(negatives[bucket])
                rng.shuffle(available)
                selected = []
                for j in range(n):
                    ref = papers[rng.choice(pos)]

                    def distance(pid):
                        p = papers[pid]
                        return (
                            abs(p["year"] - ref["year"]) * 0.6
                            + abs(p["abstract_word_count"] - ref["abstract_word_count"]) / 45
                            + 0.65 * (ref["primary_category"] != p["primary_category"])
                            + 0.12 * used[pid]
                        )

                    candidates = [
                        pid for pid in available if not papers[pid]["is_survey"] or survey_n < survey_max
                    ]
                    if not candidates:
                        break
                    pid = min(candidates, key=distance)
                    selected.append(pid)
                    available.remove(pid)
                    survey_n += int(papers[pid]["is_survey"])
                chosen.append(selected)
            if list(map(len, chosen)) != needed:
                break
            candidate = sorted(sum(chosen, []))
            if tuple(candidate) not in combos:
                combos.add(tuple(candidate))
                success = True
                break
        if not success:
            failures.append(
                dict(
                    task_id=tid,
                    subtopic=sid,
                    instruction_type=kind,
                    split=split,
                    difficulty=diff,
                    reason="insufficient distinct eligible papers after survey/combination constraints",
                    available=capacity,
                    required=needed,
                )
            )
            continue
        pos, hard, easy = chosen
        rng.shuffle(candidate)
        for pid in candidate:
            used[pid] += 1
        labels = {p: positive[p] for p in pos}
        labels.update({p: negatives["hard"][p] for p in hard})
        labels.update({p: negatives["easy"][p] for p in easy})
        task = instruction(t, s, kind) | dict(
            task_id=tid,
            candidate_paper_ids=candidate,
            token_budget=cfg["token_budget"],
            budget_level=cfg["budget_level"],
            budget_source=cfg["budget_source"],
            candidate_input_token_estimate=sum(
                (len(papers[p]["title"]) + len(papers[p]["abstract"]) + 3) // 4 for p in candidate
            ),
        )
        ann = dict(
            task_id=tid,
            retrieval_difficulty=diff,
            positive_paper_ids=pos,
            hard_negative_ids=hard,
            easy_negative_ids=easy,
            relevance_labels={p: labels[p]["grade"] for p in candidate},
            relevance_label_sources={p: SOURCE for p in candidate},
            reference_key_points=[dict(paper_id=p, abstract_quote=positive[p]["evidence"]) for p in pos],
            evidence=labels,
            annotation_confidence="provisional",
            rule_version=cfg["relevance_rule_version"],
            evaluation_rubric=dict(
                evidence="事实陈述可追溯到摘要", coverage=s["question"], synthesis=FORMATS[kind]["aim"]
            ),
        )
        output[split].append(task)
        anns[split].append(ann)
    for split in cfg["splits"]:
        jsonl(folder / f"tasks/{split}_tasks.jsonl", output[split])
        jsonl(folder / f"annotations/{split}.jsonl", anns[split])
    save(folder / "sampling_failures.json", failures)
    return dict(requested=count, built=sum(map(len, output.values())), failures=len(failures))
