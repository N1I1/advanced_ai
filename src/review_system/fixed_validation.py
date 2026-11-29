"""Four forward-only stages; partial outputs remain evidence with explicit provenance."""

import json
import re
import time
from collections import defaultdict
from pathlib import Path

from pydantic import ValidationError

from src.data_processing.common import read

from .agents import execute
from .artifacts import Summary
from .benchmark import STAGES
from .board import Blackboard
from .data import check_review, compliant, task_data
from .environment import entries, usage
from .evaluation import Evaluator
from .provider import Client, Journal, QuotaExceeded, dump


def recover_rows(content):
    """Read complete JSON members of a truncated summaries array without guessing its tail."""
    match = re.match(r'\s*\{\s*"summaries"\s*:\s*\[', content)
    if not match:
        return []
    rows = []
    tail = content[match.end() :].lstrip()
    while tail:
        try:
            row, end = json.JSONDecoder().raw_decode(tail)
        except ValueError:
            break
        rows.append(row)
        tail = tail[end:].lstrip()
        if not tail.startswith(","):
            break
        tail = tail[1:].lstrip()
    return rows


def decode_fixed(role, ids, content):
    try:
        obj = json.loads(content)
    except ValueError:
        if role != "summary":
            return None
        obj = {"summaries": recover_rows(content)}
    if isinstance(obj, dict) and "tool" in obj:
        return None
    if role == "summary":
        rows = obj if isinstance(obj, list) else obj.get("summaries", [obj]) if isinstance(obj, dict) else []
        if isinstance(rows, list) and any(isinstance(r, dict) and r.get("paper_id") in ids for r in rows):
            return {"summaries": rows}
    if (
        role == "writing"
        and isinstance(obj, dict)
        and isinstance(obj.get("review"), str)
        and obj["review"].strip()
    ):
        # One readable draft ends writing even if auxiliary metadata are absent or malformed.
        cited = obj.get("cited_paper_ids")
        return {
            **obj,
            "cited_paper_ids": cited
            if isinstance(cited, list) and all(isinstance(i, str) for i in cited)
            else [],
            "citation_list_invalid": not isinstance(cited, list)
            or not all(isinstance(i, str) for i in cited),
        }
    return None


def external_checks(draft, papers, rules):
    if not draft or not isinstance(draft.get("review"), str) or not draft["review"].strip():
        return {"generated": False, "compliant": False}
    body = draft["review"]
    checks = check_review(body, draft.get("cited_paper_ids", []), set(papers), rules)
    # Body structure is measured with substantive paragraph breaks or titled sections.
    blocks = [p for p in re.split(r"\n\s*\n", body) if len(p.split()) >= 25]
    structured = len(blocks) >= 2 or len(re.findall(r"(?m)^#{1,4}\s+\S", body)) >= 2
    return dict(checks, generated=True, structured=structured, compliant=compliant(checks) and structured)


def fixed_episode(cfg, path, tid, tier, gate):
    task, papers = task_data(Path(cfg["dataset"]), "val", tid)
    b = Blackboard(task, papers, cfg)
    journal = Journal(path)
    client = Client(cfg, journal, gate)
    evaluator = Evaluator(Path(cfg["dataset"]), "val", tid)
    stages = []
    problems = defaultdict(list)
    versions = defaultdict(list)
    verdict = None
    verify_error = None
    for b.step, role in enumerate(STAGES, 1):
        size = b.rules["summary_group_size"]
        groups = {
            "retrieval": [["selection"]],
            "summary": [b.selected[i : i + size] for i in range(0, len(b.selected), size)],
            "verification": [list(b.summaries())] if b.summaries() else [],
            "writing": [["review"]],
        }[role]
        results = []
        for batch, ids in enumerate(groups):
            context = b.context(role, ids)
            if role in ("verification", "writing"):
                context.update(all_summary_records=dict(versions), deterministic_findings=dict(problems))
            if role == "writing":
                material = b.selected or list(b.papers)
                context.update(
                    summaries=b.summaries(),
                    source_papers=[papers[i] for i in material],
                    metadata={i: {k: v for k, v in papers[i].items() if k != "abstract"} for i in material},
                    missing_summaries=[i for i in material if i not in versions],
                    verification_feedback=verdict,
                    verification_error=verify_error,
                    verification_status={
                        i: (
                            "not_checked"
                            if i not in b.checks
                            else "group_passed"
                            if b.passed(i)
                            else "group_flagged"
                        )
                        for i in material
                    },
                    evidence_instruction="Write one complete draft. Check all flagged and unverified claims against the supplied abstracts, correct errors, omit unsupported claims and use original abstracts for missing summaries. Report evidence gaps. Use only the supplied source papers.",
                )
            record = dict(ids=ids, batch=batch, mismatch=None)
            ticket = path / f"stage-{b.step}-batch-{batch}.json"
            try:
                if ticket.exists():
                    cached = read(ticket)
                    if cached["context"] != context:
                        raise ValueError("Persisted fixed context changed")
                    if "error" in cached:
                        raise (RuntimeError if cached.get("service_error") else ValueError)(cached["error"])
                    out = cached["output"]
                else:
                    out = execute(
                        client,
                        role,
                        tier,
                        context,
                        b,
                        dict(stage="agent", episode_id=tid, step_id=b.step, batch=batch),
                        decode_artifact=lambda content: decode_fixed(role, ids, content),
                    )
                    dump(ticket, dict(context=context, output=out))
                record["output"] = out
                if role == "retrieval":
                    chosen = list(dict.fromkeys(i for i in out["selected_papers"] if i in papers))
                    b.selected = chosen
                    b.gaps = out["coverage_gaps"]
                    b.put("selection", out, f"retrieval.{tier}", [])
                    if (
                        chosen != out["selected_papers"]
                        or not b.rules["min_citations"] <= len(chosen) <= b.rules["max_citations"]
                    ):
                        record["mismatch"] = True
                elif role == "summary":
                    for row in out["summaries"]:
                        if not isinstance(row, dict) or row.get("paper_id") not in ids:
                            continue
                        i = row["paper_id"]
                        versions[i].append(row)
                        try:
                            Summary.model_validate(row)
                        except ValidationError as err:
                            problems[i].append("Incomplete schema: " + str(err))
                        for claim in row.get("claims", []) if isinstance(row.get("claims"), list) else []:
                            if (
                                not isinstance(claim, dict)
                                or claim.get("paper_id") != i
                                or not isinstance(claim.get("evidence_quote"), str)
                                or not claim["evidence_quote"]
                                or claim["evidence_quote"] not in papers[i]["abstract"]
                            ):
                                problems[i].append(
                                    "Invalid evidence in claim "
                                    + str(claim.get("claim_id") if isinstance(claim, dict) else claim)
                                )
                        b.put(i, row, f"summary.{tier}", ["selection"])
                    record["missing"] = [i for i in ids if i not in versions]
                    if record["missing"] or any(problems.get(i) for i in ids):
                        record["mismatch"] = True
                elif role == "verification":
                    verdict = out
                    b.apply(role, f"{role}.{tier}", ids, out)
                else:
                    b.put("review", out, f"writing.{tier}", list(b.summaries()))
                    check = external_checks(out, papers, b.rules)
                    if not check["compliant"]:
                        record["mismatch"] = True
            except QuotaExceeded:
                raise
            except (ValueError, RuntimeError) as err:
                service = isinstance(err, RuntimeError)
                record.update(error=str(err), service_error=service, mismatch=None if service else True)
                if not ticket.exists():
                    dump(ticket, dict(context=context, error=str(err), service_error=service))
                if role == "verification":
                    verify_error = str(err)
            results.append(record)
        stages.append(
            dict(
                step=b.step,
                role=role,
                tier=tier,
                results=results,
                status="attempted" if results else "no_input",
            )
        )
        dump(path / "stages.json", stages)
        dump(path / "artifacts.json", b.items)
    draft = b.payload("review")
    checks = external_checks(draft, papers, b.rules)
    if draft:
        (path / "review.md").write_text(draft["review"])
    try:
        final, quality = evaluator.judge(client, b, dict(episode_id=tid, step_id=4))
    except QuotaExceeded:
        raise
    except (ValueError, RuntimeError) as err:
        final, quality = None, None
        dump(path / "judge-error.json", dict(error=str(err)))
    rows = entries(path / "api_calls.jsonl")
    result = dict(
        task_id=tid,
        protocol=cfg["validation"]["protocol"],
        tier=tier,
        checks=checks,
        reworks=0,
        judge=final,
        final_quality=quality if final else None,
        internal_status="four_stages_dispatched"
        if all(s["results"] for s in stages)
        else "four_stages_with_missing_input",
        termination_reason="end_of_fixed_workflow",
        workflow=usage([r for r in rows if r["stage"] == "agent"]),
        judge_usage=usage([r for r in rows if r["stage"] == "evaluation"]),
        end_time=time.time(),
    )
    dump(path / "result.json", result)
    return result
