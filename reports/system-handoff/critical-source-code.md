# 核心实现源码

审查 Git 70f4e010a90e693a036df63bb086edbd58f1a5ee。类与方法均取自工作树。provider 中认证变量的引用为源码表达式，未读取其值。

## src/review_system/actions.py

```python
"""Stable logical roles; the configured registry determines their numeric action IDs."""

from enum import StrEnum


class AgentRole(StrEnum):
    RETRIEVAL = "retrieval"
    SUMMARY = "summary"
    VERIFICATION = "verification"
    WRITING = "writing"


class AgentTier(StrEnum):
    WEAK = "weak"
    STRONG = "strong"


def dispatch(name: str) -> tuple[AgentRole, AgentTier]:
    role, tier = name.split(".")
    return AgentRole(role), AgentTier(tier)

```


## src/review_system/artifacts.py

```python
"""Typed model outputs. Blackboard owns identity, provenance and lifecycle."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Score = Annotated[float, Field(ge=0, le=1)]


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Retrieval(Artifact):
    selected_papers: list[str]
    relevance_scores: dict[str, Score]
    ranking: list[str]
    selection_reasons: dict[str, str]
    coverage_gaps: list[str]


class Claim(Artifact):
    claim_id: str
    paper_id: str
    claim_type: str
    claim: str
    evidence_quote: Annotated[str, Field(min_length=1)]


class Summary(Artifact):
    paper_id: str
    research_problem: str | None
    core_method: str | None
    mechanism: str | None
    contributions: list[str]
    reported_results: list[str]
    limitations: list[str]
    claims: Annotated[list[Claim], Field(min_length=1)]


class Summaries(Artifact):
    summaries: list[Summary]


class Issue(Artifact):
    kind: Literal[
        "factual_error",
        "unsupported_claim",
        "missing_information",
        "citation_error",
        "irrelevant_content",
        "invalid_comparison",
        "requirement_violation",
    ]
    severity: Literal["minor", "major", "critical"]
    description: str
    source_evidence: str
    suggested_fix: str


class Verification(Artifact):
    target_id: str
    target_version: int
    target_type: Literal["summary", "review"]
    passed: bool
    issues: list[Issue]


class Review(Artifact):
    review: str
    cited_paper_ids: list[str]
    research_questions_addressed: list[str]
    limitations: list[str]
    unresolved_issues: list[str]


class Judgment(Artifact):
    factual_accuracy: Score
    research_coverage: Score
    cross_paper_synthesis: Score
    citation_accuracy: Score
    instruction_compliance: Score
    major_errors: list[str]
    evaluation_reason: str
    evidence: list[str]


OUTPUTS = {
    "retrieval": Retrieval,
    "summary": Summaries,
    "verification": Verification,
    "writing": Review,
    "judge": Judgment,
}

```


## src/review_system/data.py

```python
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

```


## src/review_system/board.py

```python
"""Episode-local, versioned artifacts and deterministic pre-decision work queues."""

import hashlib
import json
from collections import Counter

from .data import check_review, compliant, limits


class Blackboard:
    def __init__(self, task: dict, papers: dict, cfg: dict):
        self.task, self.papers, self.cfg = task, papers, cfg
        self.rules = limits(task, cfg["word_tolerance"])
        self.items = {}
        self.checks = {}
        self.attempts = Counter()
        self.selected = []
        self.gaps = []
        self.step = 0
        self.tokens = 0
        self.unknown_usage = False
        self.reason = None
        self.history = []
        self.sims = []
        self.validation_errors = {}

    def payload(self, key):
        item = self.items.get(key, {})
        return item.get("payload") if item.get("status") == "current" else None

    def summaries(self):
        return {i: self.payload(i) for i in self.selected if self.payload(i)}

    def put(self, key, value, action, parents):
        prev = self.items.get(key, {})
        self.items[key] = dict(
            artifact_id=key,
            version=prev.get("version", 0) + 1,
            parent_artifact_ids=list(parents),
            parent_versions=[self.items[p]["version"] for p in parents],
            created_by=action,
            created_at_step=self.step,
            status="current",
            payload=value,
        )
        old_check = self.checks.pop(key, None)
        if old_check:
            old_check["status"] = "stale"
            for sibling in old_check["parent_artifact_ids"]:
                if self.checks.get(sibling) is old_check:
                    self.checks.pop(sibling)
        if (
            key in self.papers
            and "review" in self.items
            and key in self.items["review"]["parent_artifact_ids"]
        ):
            self.items["review"]["status"] = "stale"
            self.checks.pop("review", None)

    def feedback(self, key):
        return self.checks.get(key, {}).get("payload", {}).get("issues", [])

    def passed(self, key):
        return bool(self.payload(key) and self.checks.get(key, {}).get("payload", {}).get("passed"))

    def bad(self, key):
        return bool(self.payload(key) and key in self.checks and not self.passed(key))

    def compliance(self):
        draft = self.payload("review")
        return (
            check_review(draft["review"], draft["cited_paper_ids"], set(self.summaries()), self.rules)
            if draft
            else {}
        )

    def work(self):
        """Map each available role to its actual inputs before policy selection."""
        if self.reason:
            return {}
        attempt_limit = 1 + self.cfg["max_rework"]
        result = {}
        if (not self.selected or self.gaps) and self.attempts["selection"] < attempt_limit:
            result["retrieval"] = ["selection"]
        pending = [
            i
            for i in self.selected
            if (not self.payload(i) or self.bad(i)) and self.attempts["summary:" + i] < attempt_limit
        ]
        size = self.rules["summary_group_size"]
        if pending:
            result["summary"] = pending[:size]
        draft = self.payload("review")
        unchecked = [
            i
            for i in self.summaries()
            if i not in self.checks and self.attempts[self.check_key(i)] < attempt_limit
        ]
        if draft and "review" not in self.checks and self.attempts[self.check_key("review")] < attempt_limit:
            result["verification"] = ["review"]
        elif unchecked:
            result["verification"] = unchecked[:size]
        valid = [i for i in self.summaries() if not self.bad(i)]
        if (
            len(valid) >= self.rules["min_citations"]
            and (not draft or self.bad("review") or not compliant(self.compliance()))
            and self.attempts["review"] < attempt_limit
        ):
            result["writing"] = ["review"]
        return result

    def check_key(self, i):
        return f"verify:{i}:{self.items[i]['version']}"

    def target(self, ids):
        if ids == ["review"]:
            return "review", self.items["review"]["version"], "review"
        versions = [(i, self.items[i]["version"]) for i in ids]
        return (
            "group-" + hashlib.sha256(json.dumps(versions).encode()).hexdigest()[:12],
            max(v for _, v in versions),
            "summary",
        )

    def context(self, role, ids):
        context = dict(
            instruction=self.task["instruction"],
            research_questions=self.task["research_questions"],
            focus_points=self.task["focus_points"],
            requirements=self.rules,
        )
        if role == "retrieval":
            context.update(
                candidates=list(self.papers.values()), selected=self.selected, coverage_gaps=self.gaps
            )
        if role == "summary":
            context.update(
                assigned=[self.papers[i] for i in ids],
                previous={i: self.payload(i) for i in ids},
                feedback={i: self.feedback(i) for i in ids},
            )
        if role == "verification":
            tid, ver, kind = self.target(ids)
            sources = self.summaries().keys() if kind == "review" else ids
            if kind == "summary":
                context.pop("requirements")
                context["review_assignment_for_context_only"] = context.pop("instruction")
                context["current_assignment"] = (
                    "Audit each structured paper summary in artifacts against its own abstract. Scope is the accuracy and evidence of these per-paper summaries. Word count, citation count, and review sections apply only to the later review. Pass a faithful summary that marks unreported details as unknown."
                )
            else:
                context["current_assignment"] = (
                    "Audit the full review body against the original source abstracts and the supplied numerical checks."
                )
            context.update(
                target_id=tid,
                target_version=ver,
                target_type=kind,
                artifacts={i: self.payload(i) for i in ids},
                abstracts=[self.papers[i] for i in sources],
                checks=self.compliance() if kind == "review" else {},
            )
        if role == "writing":
            summaries = {i: s for i, s in self.summaries().items() if not self.bad(i)}
            prior = self.items.get("review", {})
            previous = prior.get("payload")
            context.update(
                summaries=summaries,
                verified_ids=[i for i in summaries if self.passed(i)],
                metadata={i: {k: v for k, v in self.papers[i].items() if k != "abstract"} for i in summaries},
                previous=previous,
                feedback=self.feedback("review"),
                checks=check_review(
                    previous["review"], previous["cited_paper_ids"], set(summaries), self.rules
                )
                if previous
                else {},
            )
            if prior.get("status") == "stale":
                context["previous_status"] = "stale: recheck all claims against the current summaries"
        error = getattr(self, "validation_errors", {}).get((role, tuple(ids)))
        if error:
            context["previous_output_validation_error"] = error
        return context

    def count_attempt(self, role, ids):
        keys = {"retrieval": ["selection"], "summary": ["summary:" + i for i in ids], "writing": ["review"]}
        self.attempts.update([self.check_key(i) for i in ids] if role == "verification" else keys[role])

    def apply(self, role, action, ids, value):
        """Validate the complete result before publishing a new artifact version."""
        if role == "retrieval":
            sel = value["selected_papers"]
            if (
                not self.rules["min_citations"] <= len(sel) <= self.rules["max_citations"]
                or len(sel) != len(set(sel))
                or not set(sel) <= self.papers.keys()
                or not set(sel) <= set(value["ranking"]) <= self.papers.keys()
                or any(
                    not set(sel) <= value[k].keys() <= self.papers.keys()
                    for k in ("selection_reasons", "relevance_scores")
                )
            ):
                raise ValueError("Selection IDs, coverage or count invalid")
            if self.selected != sel and "review" in self.items:
                self.items["review"]["status"] = "stale"
                self.checks.pop("review", None)
            self.selected = sel
            self.gaps = value["coverage_gaps"]
            self.put("selection", value, action, [])
        elif role == "summary":
            rows = value["summaries"]
            if sorted(r["paper_id"] for r in rows) != sorted(ids):
                raise ValueError("Assigned summary IDs differ")
            for row in rows:
                i = row["paper_id"]
                for c in row["claims"]:
                    if c["paper_id"] != i or c["evidence_quote"] not in self.papers[i]["abstract"]:
                        raise ValueError("Evidence quote differs from abstract for " + i)
            for row in rows:
                self.put(row["paper_id"], row, action, ["selection"])
        elif role == "verification":
            if self.target(ids) != (value["target_id"], value["target_version"], value["target_type"]):
                raise ValueError("Verifier returned a different target")
            if value["passed"] and any(i["severity"] in ("major", "critical") for i in value["issues"]):
                raise ValueError("Conflicting verifier verdict")
            key = "check:" + value["target_id"]
            self.put(key, value, action, ids)
            for i in ids:
                self.checks[i] = self.items[key]
            if (
                ids != ["review"]
                and not value["passed"]
                and self.payload("review")
                and set(ids) & set(self.items["review"]["parent_artifact_ids"])
            ):
                self.items["review"]["status"] = "stale"
                self.checks.pop("review", None)
        else:
            self.put("review", value, action, [i for i in self.summaries() if not self.bad(i)])
        self.validation_errors.pop((role, tuple(ids)), None)

    def termination(self):
        if (
            self.passed("review")
            and compliant(self.compliance())
            and not any(self.bad(i) for i in self.items["review"]["parent_artifact_ids"])
        ):
            return "completed"
        if self.task["token_budget"] is not None and self.tokens >= self.task["token_budget"]:
            return "resource_limit"
        if self.step >= self.cfg["max_steps"]:
            return "step_limit"
        if not self.work():
            return "no_legal_action"
        return None


def fixed(board, tier):
    """Same phase order for both tiers, including bounded repairs and final review check."""
    work = board.work()
    roles = (
        ("retrieval", "summary", "verification", "writing")
        if not board.selected
        else ("summary", "verification", "writing", "retrieval")
    )
    return board.cfg["actions"].index(next(r for r in roles if r in work) + "." + tier)

```


## src/review_system/agents.py

```python
"""Role-independent prompt rendering, authorized tool execution and bounded model calls."""

import hashlib
import json
from pathlib import Path

from pydantic import ValidationError

from .artifacts import OUTPUTS
from .data import CITATION, WORDS, check_review

PROMPTS = Path("prompts/review")
REPAIR_EXCERPT_CHARS = 1500
ARGS = {
    "search_candidates": ["query", "top_k"],
    "get_papers": ["paper_ids"],
    "get_paper_metadata": ["paper_ids"],
    "get_summary": ["paper_id"],
    "get_claim": ["claim_id"],
    "get_revision_feedback": ["target_id"],
    "check_evidence_quote": ["paper_id", "quote"],
    "validate_citations": ["review"],
    "check_requirements": ["review"],
    "count_words": ["text"],
}


def templates(role):
    return (PROMPTS / "common.txt").read_text() + "\n" + (PROMPTS / f"{role}.txt").read_text()


def render(role, context, tools):
    schema = OUTPUTS[role].model_json_schema()
    system = templates(role)
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": json.dumps(
                {
                    "task": context,
                    "optional_tools": {n: ARGS.get(n, []) for n in tools},
                    "output_schema": schema,
                },
                ensure_ascii=False,
            ),
        },
    ]


def tool_call(role, name, args, b, cfg):
    if name not in cfg["tools"][role]:
        raise ValueError("Tool unavailable for this role")
    if set(args) != set(ARGS.get(name, [])):
        raise ValueError("Invalid tool arguments")
    if name in ("get_papers", "get_paper_metadata"):
        out = [b.papers[i] for i in args["paper_ids"]]
        return out if name == "get_papers" else [{k: v for k, v in p.items() if k != "abstract"} for p in out]
    if name == "search_candidates":
        words = set(WORDS.findall(args["query"].lower()))
        ranked = sorted(
            b.papers,
            key=lambda i: (
                -len(
                    words & set(WORDS.findall((b.papers[i]["title"] + " " + b.papers[i]["abstract"]).lower()))
                )
            ),
        )
        return [b.papers[i] for i in ranked[: max(0, min(len(ranked), int(args["top_k"])))]]
    if name == "get_selected_papers":
        return b.selected
    if name == "get_coverage_gaps":
        return b.gaps
    if name == "get_summary":
        return b.payload(args["paper_id"])
    if name == "get_revision_feedback":
        return b.feedback(args["target_id"])
    if name == "check_evidence_quote":
        return bool(args["quote"]) and args["quote"] in b.papers[args["paper_id"]]["abstract"]
    if name == "get_claim":
        return next(
            (c for s in b.summaries().values() for c in s["claims"] if c["claim_id"] == args["claim_id"]),
            None,
        )
    if name == "get_summaries":
        return b.summaries()
    if name == "get_verified_summaries":
        return {i: s for i, s in b.summaries().items() if b.passed(i)}
    if name == "count_words":
        return len(WORDS.findall(CITATION.sub("", args["text"])))
    if name in ("validate_citations", "check_requirements"):
        review = args["review"]
        return check_review(review, CITATION.findall(review), set(b.summaries()), b.rules)
    raise KeyError(name)


def execute(client, role, tier, context, board, tags):
    cfg = client.cfg
    names = cfg["tools"].get(role, [])
    history = []
    version = hashlib.sha256(templates(role).encode()).hexdigest()
    tags = dict(
        tags,
        role=role,
        tier=tier,
        prompt_template_id=role,
        prompt_version=version,
        output_schema_version=hashlib.sha256(
            json.dumps(OUTPUTS[role].model_json_schema(), sort_keys=True).encode()
        ).hexdigest(),
    )
    calls = rounds = 0
    while calls < cfg["api"]["max_calls"]:
        remaining = cfg["api"]["max_calls"] - calls
        tools_open = remaining > 1 and rounds < cfg["api"]["max_tool_rounds"]
        messages = render(role, context, names if tools_open else [])
        if not tools_open:
            messages[0]["content"] += (
                "\nTool requests are closed for this turn. Return the final artifact matching output_schema."
            )
        call_tags = dict(tags, call_index=calls)
        msg, _, n = client.request(tier, messages + history, call_tags, allowance=remaining)
        calls += n
        content = msg.get("content") or ""
        try:
            data = json.loads(content)
            if isinstance(data, dict) and "tool" in data and names:
                if not tools_open or calls >= cfg["api"]["max_calls"]:
                    raise ValueError("Tool unavailable within remaining request budget")
                rounds += 1
                try:
                    result = tool_call(role, data["tool"], data.get("arguments", {}), board, cfg)
                except (KeyError, TypeError, ValueError) as e:
                    result = {"error": str(e)}
                client.journal.log_tool_once(call_tags, data, result)
                feedback = json.dumps(
                    {"tool_result": result, "remaining_calls": cfg["api"]["max_calls"] - calls}
                )
            else:
                artifact = OUTPUTS[role].model_validate(data)
                return artifact.model_dump()
        except (ValidationError, ValueError, TypeError) as e:
            if isinstance(e, json.JSONDecodeError) and msg.get("finish_reason") == "length" and content:
                content = content[:REPAIR_EXCERPT_CHARS]
                feedback = (
                    "The provider stopped the preceding response at the output limit. "
                    "The preceding message shows its beginning. Generate a complete JSON object from the "
                    "original task and tool results. Meet the task's length requirements and avoid "
                    "repeating items or evidence."
                )
            else:
                feedback = "Please correct your JSON output. " + str(e)[:REPAIR_EXCERPT_CHARS]
        history.extend(
            [
                {"role": "assistant", "content": content},
                {"role": "user", "content": feedback},
            ]
        )
    raise ValueError("Agent exhausted its request limit without a valid artifact")

```


## src/review_system/evaluation.py

```python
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

```


## src/review_system/state.py

```python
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


def features(b, memory):
    f = {}

    def put(name, value):
        f[name] = min(1.0, max(0.0, float(value)))

    for t in TYPES:
        put("type." + t, b.task["instruction_type"] == t)
    put("questions", len(b.task["research_questions"]) / 10)
    for k in ("require_comparison", "require_limitations"):
        put(k, b.task["requirements"][k])
    ref = b.cfg["reward"]["token_reference"]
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
    for a in b.cfg["actions"]:
        h = memory.get(a, [0.0, 0.0, 0.0, 0])
        for n, v in zip(
            ("success", "tokens", "issues", "invocations"), (h[0], h[1] / ref, h[2], h[3] / (h[3] + 10))
        ):
            put(a + "." + n, v)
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
        b.tokens / ref,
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

```


## src/review_system/environment.py

```python
"""Real serial environment. Persist the unfinished step separately from trainer state."""

import copy
import os
import pickle
import time
from pathlib import Path

from src.data_processing.common import records

from .actions import dispatch
from .agents import execute
from .board import Blackboard
from .data import configure_task, task_data
from .evaluation import Evaluator, progress, reward
from .provider import Client, Journal, QuotaExceeded, dump
from .state import features, similarities, update_memory


def save_object(path, value):
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as f:
        pickle.dump(value, f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def entries(path):
    return list(records(path)) if path.exists() else []


def usage(rows):
    """Keep missing provider fields unknown. Completion includes reasoning."""
    totals = {}
    for key in (
        "prompt_tokens",
        "completion_tokens",
        "reasoning_tokens",
        "answer_tokens",
        "total_tokens",
        "cached_tokens",
    ):
        vals = []
        for r in rows:
            u = r.get("usage") or {}
            reasoning = (u.get("completion_tokens_details") or {}).get(
                "reasoning_tokens", u.get("reasoning_tokens")
            )
            if key == "reasoning_tokens":
                v = reasoning
            elif key == "answer_tokens":
                v = (
                    u["completion_tokens"] - reasoning
                    if u.get("completion_tokens") is not None and reasoning is not None
                    else None
                )
            elif key == "cached_tokens":
                v = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
            else:
                v = u.get(key)
            vals.append(v)
        totals[key] = sum(vals) if all(v is not None for v in vals) else None
    totals.update(api_calls=len(rows), latency=sum(r["latency"] for r in rows))
    return totals


class RealEnvironment:
    def __init__(self, cfg, path, split, episode_id, memory):
        self.cfg, self.path, self.split, self.id, self.memory = cfg, Path(path), split, episode_id, memory
        self.journal = Journal(self.path)
        self.client = Client(cfg, self.journal)
        self.active = self.path / "active.pkl"
        self.pending = None

    def reset(self, task: int | str | dict):
        """Start a formal task by split index, task ID or its complete public record."""
        root = Path(self.cfg["dataset"])
        task, papers = task_data(root, self.split, task)
        task = configure_task(task, self.cfg.get("requirement_overrides", {}))
        self.board = Blackboard(task, papers, self.cfg)
        self.board.episode_id = self.id
        self.board.sims = similarities(self.board)
        self.evaluator = Evaluator(root, self.split, task["task_id"])
        self.started = time.time()
        return self.get_state()

    def restore(self, data):
        self.board, self.memory, self.pending, self.started = data
        if not hasattr(self.board, "validation_errors"):
            self.board.validation_errors = {}
        self.evaluator = Evaluator(Path(self.cfg["dataset"]), self.split, self.board.task["task_id"])

    def checkpoint(self):
        save_object(self.active, (self.board, self.memory, self.pending, self.started))

    def get_state(self):
        return list(features(self.board, self.memory).values())

    def get_action_mask(self):
        work = self.board.work()
        return [a.split(".")[0] in work for a in self.cfg["actions"]]

    def log_once(self, stream, event):
        p = self.path / (stream + ".jsonl")
        if not any(
            r.get("episode_id") == self.id and r.get("step_id") == event.get("step_id") for r in entries(p)
        ):
            self.journal.log(stream, **event)

    def step(self, action, decision=None):
        b = self.board
        if not self.pending:
            mask = self.get_action_mask()
            if not 0 <= action < len(mask) or not mask[action]:
                raise ValueError("Illegal action")
            name = self.cfg["actions"][action]
            role, tier = dispatch(name)
            ids = b.work()[role]
            st = features(b, self.memory)
            self.pending = dict(
                episode_id=self.id,
                step_id=b.step + 1,
                state=list(st.values()),
                state_feature_names=list(st),
                action=action,
                action_mask=mask,
                agent=name,
                role=role,
                tier=tier,
                subtask=ids,
                input_context=b.context(role, ids),
                input_versions={i: x["version"] for i, x in b.items.items()},
                prior_status={i: x["status"] for i, x in b.items.items()},
                selected_before=list(b.selected),
                before=progress(b),
                decision=decision or {},
                start=time.time(),
            )
            b.step += 1
            self.checkpoint()
        e = self.pending
        if e["action"] != action:
            raise ValueError("Pending action mismatch")
        role, ids, name = e["role"], e["subtask"], e["agent"]
        tags = dict(episode_id=self.id, step_id=b.step)
        if "valid" not in e:
            try:
                output = execute(
                    self.client, role, e["tier"], e["input_context"], b, dict(tags, stage="agent")
                )
                e["output"] = output
                b.apply(role, name, ids, output)
                e["valid"] = True
            except QuotaExceeded:
                raise
            except ValueError as err:
                e.update(valid=False, error=str(err))
                b.validation_errors[role, tuple(ids)] = str(err)
            except RuntimeError as err:
                e.update(valid=False, service_error=str(err))
                b.reason = "service_error"
            b.count_attempt(role, ids)
            calls = [
                r
                for r in entries(self.path / "api_calls.jsonl")
                if r.get("stage") == "agent" and all(r.get(k) == v for k, v in tags.items())
            ]
            e["usage"] = usage(calls)
            e["tool_calls"] = sum(
                all(r.get(k) == v for k, v in tags.items()) for r in entries(self.path / "tool_calls.jsonl")
            )
            n = e["usage"]["total_tokens"]
            b.tokens += n or 0
            b.unknown_usage |= n is None
            e["evaluation"] = (
                self.evaluator.step(b, role, ids, e["valid"])
                if "service_error" not in e
                else {"mismatch": None}
            )
            if "service_error" not in e:
                update_memory(
                    self.memory,
                    name,
                    e["valid"],
                    n,
                    not e["valid"] or any(b.feedback(i) for i in ids),
                    self.cfg["ema"],
                )
            b.reason = b.reason or b.termination()
            e["after"] = progress(b)
            e["done"] = bool(b.reason)
            self.checkpoint()
        if e["done"] and "quality" not in e:
            try:
                verdict, quality = self.evaluator.judge(self.client, b, tags)
                e.update(judgment=verdict, quality=quality)
            except QuotaExceeded:
                raise
            except (ValueError, RuntimeError) as err:
                e.update(judgment=None, quality=None, judgment_error=str(err))
            self.checkpoint()
        e["reward_components"] = reward(
            self.cfg,
            e["before"],
            e["after"],
            e["usage"]["total_tokens"],
            e["evaluation"]["mismatch"],
            e["done"],
            e.get("quality"),
            b.reason == "completed",
        )
        e.update(
            reward=e["reward_components"]["total_reward"],
            next_state=self.get_state(),
            next_action_mask=self.get_action_mask(),
            termination_reason=b.reason,
            state_changes={
                i: v
                for i, v in b.items.items()
                if v["created_at_step"] == b.step
                or v["status"] != e.get("prior_status", {}).get(i, v["status"])
            },
            selected_after=list(b.selected),
            verification_feedback={i: b.feedback(i) for i in ids},
            latency=time.time() - e["start"],
        )
        self.log_once("steps", e)
        self.log_once("rewards", dict(tags, **e["reward_components"]))
        self.log_once(
            "evaluations",
            dict(tags, process=e["evaluation"], judgment=e.get("judgment"), quality=e.get("quality")),
        )
        if not b.history or b.history[-1]["step_id"] != b.step:
            b.history.append(
                {
                    k: e[k]
                    for k in (
                        "step_id",
                        "agent",
                        "subtask",
                        "usage",
                        "tool_calls",
                        "reward",
                        "evaluation",
                        "valid",
                    )
                }
            )
        if e["done"]:
            self.finish(e)
        result = copy.deepcopy(e)
        self.pending = None
        self.checkpoint()
        return result

    def finish(self, e):
        b = self.board
        calls = [r for r in entries(self.path / "api_calls.jsonl") if r.get("episode_id") == self.id]
        mismatch = [s["evaluation"]["mismatch"] for s in b.history]
        measured = [x for x in mismatch if x is not None]
        episode = dict(
            run_id=self.path.name,
            episode_id=self.id,
            task_id=b.task["task_id"],
            dataset_split=self.split,
            start_time=self.started,
            end_time=time.time(),
            total_steps=b.step,
            workflow=usage([r for r in calls if r["stage"] == "agent"]),
            judge=usage([r for r in calls if r["stage"] == "evaluation"]),
            total_tool_calls=sum(s["tool_calls"] for s in b.history),
            rework_count=sum(max(0, v - 1) for v in b.attempts.values()),
            mismatch_count=sum(measured),
            evaluated_dispatch_count=len(measured),
            evaluated_fraction=len(measured) / b.step,
            total_reward=sum(s["reward"] for s in b.history)
            if all(s["reward"] is not None for s in b.history)
            else None,
            final_quality=e["quality"],
            success=b.reason == "completed",
            termination_reason=b.reason,
        )
        self.log_once("episodes", episode)
        lines = [
            f"# {self.id}",
            f"Task {b.task['task_id']} ({self.split})",
            "",
            "|Step|Agent|Subtask|Tokens|Reward|",
            "|---:|---|---|---:|---:|",
        ]
        for s in b.history:
            lines.append(
                f"|{s['step_id']}|{s['agent']}|{', '.join(s['subtask'])}|{s['usage']['total_tokens']}|{s['reward']}|"
            )
        lines.extend(["", f"Termination: {b.reason}. Judge quality: {e['quality']}."])
        (self.path / (self.id + ".md")).write_text("\n".join(lines) + "\n")
        draft = b.items.get("review", {}).get("payload")
        if draft:
            refs = [
                f"- {b.papers[i]['title']} ({b.papers[i]['year']}). https://arxiv.org/abs/{i}"
                for i in dict.fromkeys(draft["cited_paper_ids"])
                if i in b.papers
            ]
            (self.path / (self.id + "-review.md")).write_text(
                draft["review"] + "\n\n## References\n\n" + "\n".join(refs) + "\n"
            )
        dump(self.path / (self.id + "-artifacts.json"), b.items)

```


## src/review_system/dqn.py

```python
"""Standard masked DQN with FIFO replay. Training data comes only from the real environment."""

import random
import time
from collections import deque
from pathlib import Path

import torch
from torch import nn

from src.data_processing.common import digest

from .state import names


def resolve_device(choice):
    if choice == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")
    return torch.device(choice)


def masked_target(q, mask, done):
    if ((~done) & (~mask.any(dim=1))).any():
        raise ValueError("Empty nonterminal action mask")
    return q.masked_fill(~mask, -torch.inf).amax(dim=1).masked_fill(done, 0.0)


def network(state_dim, hidden, action_dim):
    widths = [state_dim, *hidden, action_dim]
    layers = []
    for i, (a, b) in enumerate(zip(widths, widths[1:])):
        layers.append(nn.Linear(a, b))
        if i < len(widths) - 2:
            layers.append(nn.ReLU())
    return nn.Sequential(*layers)


class Policy:
    def __init__(self, cfg, identity):
        self.cfg = cfg["dqn"]
        self.device = resolve_device(self.cfg["device"])
        self.names = names(cfg)
        self.actions = cfg["actions"]
        self.schema = digest(
            [
                cfg["state_version"],
                self.names,
                self.actions,
                cfg["version"],
                identity["prompts"],
                cfg["models"],
                cfg["reward"],
                identity["dataset_version"],
                cfg["weights"],
                self.cfg["hidden"],
            ]
        )
        self.signature = digest([self.schema, cfg])
        self.seed = cfg["seed"]
        self.rng = random.Random(self.seed)
        torch.manual_seed(cfg["seed"])
        self.online = network(len(self.names), self.cfg["hidden"], len(self.actions)).to(self.device)
        self.target = network(len(self.names), self.cfg["hidden"], len(self.actions)).to(self.device)
        self.target.load_state_dict(self.online.state_dict())
        self.target.eval()
        self.optimizer = torch.optim.Adam(self.online.parameters(), lr=self.cfg["learning_rate"])
        self.replay = deque(maxlen=self.cfg["capacity"])
        self.steps = 0

    def epsilon(self):
        c = self.cfg
        return c["epsilon_start"] + (c["epsilon_end"] - c["epsilon_start"]) * min(1, self.steps / c["decay"])

    def choose(self, state, mask, training):
        legal = [i for i, x in enumerate(mask) if x]
        if not legal:
            raise ValueError("No legal action")
        with torch.no_grad():
            q = self.online(torch.tensor(state, device=self.device, dtype=torch.float32)).tolist()
        eps = self.epsilon() if training else 0.0
        # Derive exploration from committed step count; a resumed pending action consumes no RNG twice.
        rng = random.Random(f"{self.seed}:{self.steps}")
        explore = training and rng.random() < eps
        action = rng.choice(legal) if explore else max(legal, key=q.__getitem__)
        return action, dict(epsilon=eps, q_values=q, selection="exploration" if explore else "exploitation")

    def observe(self, e, step):
        if e["state_feature_names"] != self.names or not e["action_mask"][e["action"]]:
            raise ValueError("Transition identity mismatch")
        self.steps = step
        start = time.perf_counter()
        loss = None
        if e["reward"] is not None:
            self.replay.append(
                {
                    k: e[k]
                    for k in (
                        "episode_id",
                        "step_id",
                        "state",
                        "action_mask",
                        "action",
                        "reward",
                        "next_state",
                        "next_action_mask",
                        "done",
                        "termination_reason",
                    )
                }
            )
        if e["reward"] is not None and step >= self.cfg["warmup"] and len(self.replay) >= self.cfg["batch"]:
            rows = self.rng.sample(list(self.replay), self.cfg["batch"])

            def col(key, dtype):
                return torch.tensor([r[key] for r in rows], device=self.device, dtype=dtype)

            predicted = (
                self.online(col("state", torch.float32))
                .gather(1, col("action", torch.long)[:, None])
                .squeeze(1)
            )
            with torch.no_grad():
                next_q = self.target(col("next_state", torch.float32))
                target = col("reward", torch.float32) + self.cfg["gamma"] * masked_target(
                    next_q, col("next_action_mask", torch.bool), col("done", torch.bool)
                )
            error = nn.functional.smooth_l1_loss(predicted, target)
            self.optimizer.zero_grad()
            error.backward()
            nn.utils.clip_grad_norm_(self.online.parameters(), self.cfg["clip"])
            self.optimizer.step()
            loss = error.item()
        sync = step % self.cfg["sync"] == 0
        if sync:
            self.target.load_state_dict(self.online.state_dict())
        if self.device.type == "mps":
            torch.mps.synchronize()
        if self.device.type == "cuda":
            torch.cuda.synchronize(self.device)
        return dict(
            loss=loss,
            target_sync=sync,
            replay_size=len(self.replay),
            device=str(self.device),
            train_seconds=time.perf_counter() - start,
        )

    def save(self, path: Path, progress: dict):
        temp = path.with_suffix(".tmp")
        torch.save(
            dict(
                online=self.online.state_dict(),
                target=self.target.state_dict(),
                optimizer=self.optimizer.state_dict(),
                replay=list(self.replay),
                epsilon=self.epsilon(),
                steps=self.steps,
                rng=self.rng.getstate(),
                torch_rng=torch.get_rng_state(),
                schema=self.schema,
                actions=self.actions,
                features=self.names,
                signature=self.signature,
                progress=progress,
            ),
            temp,
        )
        temp.replace(path)

    def load(self, path: Path, weights_only=False):
        ck = torch.load(path, weights_only=True, map_location="cpu")
        if ck["schema"] != self.schema or (not weights_only and ck["signature"] != self.signature):
            raise ValueError("Incompatible checkpoint")
        self.online.load_state_dict(ck["online"])
        self.target.load_state_dict(ck["target"])
        if not weights_only:
            self.optimizer.load_state_dict(ck["optimizer"])
            self.replay.extend(ck["replay"])
            self.steps = ck["steps"]
            self.rng.setstate(ck["rng"])
            torch.set_rng_state(ck["torch_rng"])
        return ck["progress"]

```


## src/review_system/runner.py

```python
"""Run isolated experiments and commit environment and policy progress after each step."""

import argparse
import copy
import fcntl
import json
import pickle
import random
import subprocess
from pathlib import Path

from src.data_processing.common import digest, file_hash, records

from .agents import PROMPTS
from .board import fixed
from .environment import RealEnvironment, entries, usage
from .provider import CONFIG, QuotaExceeded, dump, load_config


def split_schedule(tasks, seed):
    """Freeze one seeded pass over distinct task IDs, independent of API completion order."""
    ids = [t["task_id"] for t in tasks]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Empty split or repeated task ID")
    random.Random(seed).shuffle(ids)
    return ids


def run(args):
    cfg = load_config(args.config)
    if args.full_split:
        if args.smoke or args.steps is not None or args.index or args.episodes != 1:
            raise ValueError("--full-split determines its own episode and step limits")
        tasks = list(records(Path(cfg["dataset"]) / "tasks" / f"{args.split}_tasks.jsonl"))
        args.episodes = len(tasks)
        cfg["dqn"]["steps"] = args.episodes * cfg["max_steps"]
    if args.smoke:
        cfg["dqn"].update(cfg["smoke_dqn"])
    if args.steps is not None:
        cfg["dqn"]["steps"] = args.steps
    if args.episodes < 1 or cfg["dqn"]["steps"] < 1 or args.index < 0:
        raise ValueError("Invalid episode count, step limit or starting index")
    root = Path(cfg["runs"]) / args.run
    root.mkdir(parents=True, exist_ok=True)
    with (root / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _run(args, cfg, root)


def same_protocol(previous, requested):
    """A longer sampling horizon can reuse all prior experience and optimizer state."""
    normalized = copy.deepcopy(requested)
    normalized.update(episodes=previous["episodes"], git_commit=previous["git_commit"])
    normalized["config"]["dqn"]["steps"] = previous["config"]["dqn"]["steps"]
    return all(previous[k] == v for k, v in normalized.items())


def _run(args, cfg, root):
    seed = cfg["seed"]
    params = dict(
        config=cfg,
        git_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        dataset_version=file_hash(Path(cfg["dataset"]) / "dataset_manifest.json"),
        prompts={p.name: file_hash(p) for p in PROMPTS.glob("*.txt")},
        scheduler=args.scheduler,
        split=args.split,
        seed=seed,
        initial_task=args.index,
        episodes=args.episodes,
        checkpoint_source=str(args.from_checkpoint) if args.from_checkpoint else None,
    )
    schedule = None
    if args.full_split:
        tasks = list(records(Path(cfg["dataset"]) / "tasks" / f"{args.split}_tasks.jsonl"))
        schedule = split_schedule(tasks, seed)
        params["task_order_sha256"] = digest(schedule)
    signature = digest({k: v for k, v in params.items() if k != "git_commit"})
    manifest = root / "manifest.json"
    if manifest.exists():
        saved = json.loads(manifest.read_text())
        if saved["signature"] != signature:
            if (
                not same_protocol(saved, params)
                or args.episodes < saved["episodes"]
                or cfg["dqn"]["steps"] < saved["config"]["dqn"]["steps"]
            ):
                raise ValueError("Run protocol changed; select a new run directory")
            saved.setdefault("extensions", []).append(
                dict(
                    previous_steps=saved["config"]["dqn"]["steps"],
                    previous_episodes=saved["episodes"],
                    previous_commit=saved["git_commit"],
                )
            )
            saved.update(params, signature=signature)
        if (
            (schedule is None and saved["status"] in ("usage_unknown", "evaluation_unknown"))
            or saved.get("completed_episodes", 0) >= args.episodes
            or (
                args.scheduler == "dqn"
                and args.split == "train"
                and saved.get("completed_steps", 0) >= cfg["dqn"]["steps"]
            )
        ):
            return
    else:
        saved = dict(params, signature=signature, run_id=root.name, status="initialized")
        dump(root / "config_snapshot.json", params)
        if schedule is not None:
            dump(root / "task_order.json", schedule)
    saved["status"] = "running"
    dump(manifest, saved)
    progress_file = root / "progress.json"
    progress = (
        json.loads(progress_file.read_text())
        if progress_file.exists()
        else {"episode": 0, "steps": 0, "last": None, "memory": {}}
    )
    policy = None
    training = args.scheduler == "dqn" and args.split == "train"
    cp = root / "checkpoint.pt"
    if args.scheduler == "dqn":
        from .dqn import Policy

        # The original checkpoint identity includes its initial horizon. The algorithm
        # and replay remain identical when only the requested number of samples grows.
        initial = json.loads((root / "config_snapshot.json").read_text())
        policy = Policy(initial["config"], params)
        if cp.exists():
            progress = policy.load(cp)
        elif args.from_checkpoint:
            policy.load(args.from_checkpoint, weights_only=True)
        elif not training:
            raise ValueError("Evaluation requires --from-checkpoint")
        if not cp.exists():
            policy.save(cp, progress)
        saved["device"] = str(policy.device)
    previous_commit = saved.get("runtime_git_commit", saved["git_commit"])
    if params["git_commit"] != previous_commit:
        saved.setdefault("code_revisions", []).append(
            dict(
                previous=previous_commit,
                current=params["git_commit"],
                after_committed_steps=progress["steps"],
                after_completed_episodes=progress["episode"],
            )
        )
    saved["runtime_git_commit"] = params["git_commit"]
    dump(manifest, saved)
    tasks = list(records(Path(cfg["dataset"]) / "tasks" / f"{args.split}_tasks.jsonl"))
    try:
        while progress["episode"] < args.episodes:
            n = progress["episode"]
            eid = f"episode-{n:04}"
            index = args.index if not n else random.Random(seed + n).randrange(len(tasks))
            episode_root = root
            if schedule is not None:
                index = schedule[n]
                episode_root = root / "trajectories" / eid
            env = RealEnvironment(cfg, episode_root, args.split, eid, progress["memory"])
            if env.active.exists():
                data = pickle.loads(env.active.read_bytes())
                if (
                    getattr(data[0], "episode_id", None) == eid
                    or (
                        data[0].task["task_id"]
                        == (index if isinstance(index, str) else tasks[index]["task_id"])
                        and (progress["last"] or {}).get("episode") == n
                    )
                    or (data[2] and data[2]["episode_id"] == eid)
                ):
                    env.restore(data)
                else:
                    env.reset(index)
                    env.checkpoint()
            else:
                env.reset(index)
                env.checkpoint()
            while True:
                # If the process stopped after journaling but before trainer commit, consume the durable transition.
                last = progress["last"] or {}
                ready = [
                    s
                    for s in entries(episode_root / "steps.jsonl")
                    if s["episode_id"] == eid
                    and s["step_id"] > (last["step"] if last.get("episode") == n else 0)
                ]
                if ready:
                    e = ready[0]
                    if env.pending:
                        e = env.step(env.pending["action"])
                else:
                    if env.pending:
                        a = env.pending["action"]
                        decision = env.pending["decision"]
                    elif policy:
                        a, decision = policy.choose(env.get_state(), env.get_action_mask(), training)
                    else:
                        a = fixed(env.board, args.scheduler)
                        decision = dict(q_values=None, epsilon=None, selection="fixed")
                    e = env.step(a, decision)
                progress["steps"] += 1
                progress.update(last=dict(episode=n, step=e["step_id"]), memory=env.memory)
                if e["done"]:
                    progress["episode"] += 1
                if policy and training:
                    metric = policy.observe(e, progress["steps"])
                    env.log_once("training", dict(episode_id=eid, step_id=e["step_id"], **metric))
                if policy:
                    policy.save(cp, progress)
                dump(progress_file, progress)
                saved.update(completed_steps=progress["steps"], completed_episodes=progress["episode"])
                dump(manifest, saved)
                # A denied call keeps its unknown billing. After quota recovery its
                # resumed step may remain unscored; Policy.observe excludes it from replay.
                stop_unscored = e["reward"] is None and (schedule is None or "service_error" in e)
                reached_limit = (
                    policy
                    and training
                    and progress["steps"] >= cfg["dqn"]["steps"]
                    and progress["episode"] < args.episodes
                )
                if stop_unscored or reached_limit:
                    if e["usage"]["total_tokens"] is None:
                        saved["status"] = "usage_unknown"
                    elif e["reward"] is None:
                        saved["status"] = "evaluation_unknown"
                    else:
                        saved["status"] = "step_budget"
                    dump(manifest, saved)
                    return
                if e["done"]:
                    maintenance = root / "stop-after-episode"
                    if maintenance.exists() and progress["episode"] < args.episodes:
                        saved["status"] = "maintenance_boundary"
                        dump(manifest, saved)
                        maintenance.rename(root / f"maintenance-after-{progress['episode']:04d}.txt")
                        return
                    break
        saved["status"] = "complete"
        dump(manifest, saved)
    except QuotaExceeded as err:
        saved.update(
            status="quota_exhausted", error=str(err), pending_episode=env.id, pending_step=env.board.step
        )
        dump(manifest, saved)
        interrupted = env.pending or {}
        calls = entries(env.path / "api_calls.jsonl")
        report = dict(
            service_error=str(err),
            task_id=env.board.task["task_id"],
            episode=env.id,
            pending_step=env.board.step,
            pending_action=interrupted.get("agent"),
            pending_stage="judge" if interrupted.get("done") else "agent",
            committed_steps=progress["steps"],
            completed_episodes=progress["episode"],
            model_checkpoint=str(cp) if cp.exists() else None,
            environment_checkpoint=str(env.active),
            usage_scope="interrupted_episode" if schedule is not None else "whole_run",
            approved_workflow_usage=usage([r for r in calls if r.get("stage") == "agent" and r.get("usage")]),
            unknown_usage_calls=sum(r.get("usage") is None for r in calls),
        )
        dump(root / "quota_summary.json", report)
        draft = env.board.items.get("review", {}).get("payload")
        if draft:
            dump(root / "interrupted-draft.json", draft)
        raise SystemExit("Tongji quota exhausted; progress and pending action checkpointed.") from None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", type=Path, default=CONFIG)
    p.add_argument("--run", required=True)
    p.add_argument("--scheduler", choices=["weak", "strong", "dqn"], required=True)
    p.add_argument("--split", choices=["train", "val", "test"], default="train")
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--episodes", type=int, default=1)
    p.add_argument("--steps", type=int)
    p.add_argument("--from-checkpoint", type=Path)
    p.add_argument("--smoke", action="store_true")
    p.add_argument(
        "--full-split",
        action="store_true",
        help="Visit every task in the split exactly once in seeded order and shard its trace",
    )
    run(p.parse_args())


if __name__ == "__main__":
    main()

```


## src/review_system/provider.py

```python
"""Tongji transport, service-usage accounting and append-only request audit."""

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from threading import BoundedSemaphore

from .actions import AgentRole, AgentTier

CONFIG = Path("configs/workflow.json")


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    tmp.replace(path)


def load_config(path: Path = CONFIG) -> dict:
    cfg = json.loads(path.read_text())
    expected = {f"{r}.{t}" for r in AgentRole for t in AgentTier}
    if (
        set(cfg["tools"]) != set(AgentRole)
        or not set(AgentTier) <= cfg["models"].keys()
        or len(cfg["actions"]) != len(expected)
        or set(cfg["actions"]) != expected
        or abs(sum(cfg["weights"].values()) - 1) > 1e-8
    ):
        raise ValueError("Invalid action registry or judge weights")
    api = cfg["api"]
    d = cfg["dqn"]
    if (
        not 0 < cfg["word_tolerance"] < 1
        or cfg["max_steps"] < 1
        or cfg["max_rework"] < 0
        or not 0 < cfg["ema"] <= 1
        or len(cfg["reward"]["progress"]) != 4
        or abs(sum(cfg["reward"]["progress"]) - 1) > 1e-8
        or cfg["reward"]["token_reference"] <= 0
        or not 1 <= d["batch"] <= d["capacity"]
        or d["decay"] < 1
        or d["sync"] < 1
        or not 0 <= d["epsilon_end"] <= d["epsilon_start"] <= 1
        or not 0 <= d["gamma"] <= 1
        or not 0 <= api["max_tool_rounds"] < api["max_calls"]
        or min(api["timeout"], api["concurrency"], api["max_tokens"]) <= 0
        or min(cfg["weights"].values()) < 0
        or cfg["judge"] not in cfg["models"]
    ):
        raise ValueError("Invalid workflow limits, reward weights or DQN hyperparameters")
    return cfg


class QuotaExceeded(RuntimeError):
    """Account cannot serve additional completions."""


def is_quota(status: int, message: str) -> bool:
    return status == 402 or bool(
        re.search(
            r"insufficient.quota|insufficient.balance|quota exceeded|exceeded your current quota|credit balance|out of credits|insufficient (?:credits?|points?|funds)|余额不足|(?:积分|余额|额度|配额|可用点数).{0,12}(?:不足|耗尽|用完|用尽|超限)|balance is not enough",
            message,
            re.I,
        )
    )


class Journal:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        for path in root.glob("*.jsonl"):
            self.recover_tail(path)

    @staticmethod
    def recover_tail(path: Path):
        """Retain complete events and archive any uncommitted suffix after an interrupted write."""
        with path.open("rb+") as stream:
            end = stream.seek(0, 2)
            if end == 0:
                return
            stream.seek(end - 1)
            if stream.read() == b"\n":
                return
            pos = end
            while pos:
                start = max(0, pos - 8192)
                stream.seek(start)
                offset = stream.read(pos - start).rfind(b"\n")
                if offset >= 0:
                    pos = start + offset + 1
                    break
                pos = start
            stream.seek(pos)
            tail = stream.read()
            try:
                json.loads(tail)
            except (ValueError, UnicodeDecodeError):
                backup = path.with_name(f"{path.name}.{time.time_ns()}.partial")
                backup.write_bytes(tail)
                stream.truncate(pos)
            else:
                stream.write(b"\n")

    def log_tool_once(self, tags, tool, result):
        path = self.root / "tool_calls.jsonl"
        if path.exists():
            with path.open() as stream:
                if any(all(row.get(k) == v for k, v in tags.items()) for row in map(json.loads, stream)):
                    return
        self.log("tool_calls", **tags, tool=tool, result=result)

    def log(self, stream: str, **event):
        with (self.root / (stream + ".jsonl")).open("a") as f:
            f.write(json.dumps(dict(time=time.time(), **event), ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())


class Client:
    def __init__(self, cfg: dict, journal: Journal):
        self.cfg = cfg
        self.api = cfg["api"]
        self.journal = journal
        self.receipts = None
        self.limit = BoundedSemaphore(self.api["concurrency"])

    def request(
        self, tier: str, messages: list, tags: dict, *, tools=None, cap=None, allowance=None, force_tool=False
    ):
        """Log each HTTP attempt, omit authentication and hidden reasoning text."""
        payload = dict(
            self.cfg["models"][tier],
            messages=messages,
            max_tokens=cap or self.api["max_tokens"],
            response_format={"type": "json_object"},
        )
        if tools:
            payload["tools"] = tools
            if force_tool:
                payload.pop("response_format")
                payload["tool_choice"] = {
                    "type": "function",
                    "function": {"name": tools[0]["function"]["name"]},
                }
        key = os.environ[self.api["key_env"]]
        safe_messages = [
            {k: v for k, v in m.items() if k not in {"reasoning_content", "reasoning"}} for m in messages
        ]
        safe_payload = dict(payload, messages=safe_messages)
        # A completed response is a receipt for this concrete call within this step.
        # Re-entering a pending step after a crash replays its response locally.
        request_id = hashlib.sha256(json.dumps([tags, safe_payload], sort_keys=True).encode()).hexdigest()
        tags = dict(tags, request_id=request_id)
        if self.receipts is None:
            self.receipts = {}
            audit = self.journal.root / "api_calls.jsonl"
            if audit.exists():
                with audit.open() as stream:
                    for line in stream:
                        row = json.loads(line)
                        if row.get("request_id") and row.get("status") == 200:
                            self.receipts[row["request_id"]] = (
                                dict(row["output"], finish_reason=row.get("finish")),
                                row["usage"],
                                row["attempt"],
                            )
        if request_id in self.receipts:
            return self.receipts[request_id]
        for attempt in range(min(self.api["retries"] + 1, allowance or self.api["max_calls"])):
            quota_file = Path(self.cfg["runs"]) / "tongji-quota.json"
            if quota_file.exists():
                raise QuotaExceeded(json.loads(quota_file.read_text())["error"])
            start = time.monotonic()
            try:
                req = urllib.request.Request(
                    self.api["base"] + "/chat/completions",
                    json.dumps(payload).encode(),
                    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                )
                with self.limit, urllib.request.urlopen(req, timeout=self.api["timeout"]) as resp:
                    result = json.load(resp)
                if not result.get("choices"):
                    problem = json.dumps(
                        result.get("error", "Missing completion choices"), ensure_ascii=False
                    )
                    raise ValueError(problem)
            except (OSError, ValueError) as e:
                status = getattr(e, "code", None)
                msg = e.read().decode(errors="replace") if isinstance(e, urllib.error.HTTPError) else str(e)
                msg = msg.replace(key, "[redacted]")
                fields = dict(
                    **tags,
                    attempt=attempt + 1,
                    request=safe_payload,
                    status=status,
                    error=msg,
                    usage=None,
                    latency=time.monotonic() - start,
                )
                self.journal.log("api_calls", **fields)
                if is_quota(status, msg):
                    dump(
                        quota_file,
                        dict(error=msg, status=status, run=str(self.journal.root), time=time.time()),
                    )
                    raise QuotaExceeded(msg) from None
                if (status and status not in (429, 500, 502, 503, 504)) or attempt + 1 >= min(
                    self.api["retries"] + 1, allowance or self.api["max_calls"]
                ):
                    raise RuntimeError(msg) from None
                time.sleep(2**attempt)
                continue
            choice = result["choices"][0]
            message = choice["message"]
            public_output = {k: v for k, v in message.items() if k not in {"reasoning", "reasoning_content"}}
            usage = result.get("usage")
            self.journal.log(
                "api_calls",
                **tags,
                attempt=attempt + 1,
                request=safe_payload,
                status=200,
                output=public_output,
                reasoning_returned=bool(message.get("reasoning_content") or message.get("reasoning")),
                usage=usage,
                actual_model=result.get("model"),
                finish=choice["finish_reason"],
                latency=time.monotonic() - start,
            )
            self.receipts[request_id] = (
                dict(public_output, finish_reason=choice["finish_reason"]),
                usage,
                attempt + 1,
            )
            return dict(message, finish_reason=choice["finish_reason"]), usage, attempt + 1


def probe(cfg: dict, path: Path):
    """Minimal provider calls with durable per-capability checkpoints."""
    journal = Journal(path)
    client = Client(cfg, journal)
    file = path / "checkpoint.json"
    results = json.loads(file.read_text()) if file.exists() else {}
    api = cfg["api"]
    req = urllib.request.Request(
        api["base"] + "/models", headers={"Authorization": "Bearer " + os.environ[api["key_env"]]}
    )
    with urllib.request.urlopen(req, timeout=api["timeout"]) as resp:
        models = json.load(resp)["data"]
    results["model_catalog"] = [m for m in models if m["id"] in {x["model"] for x in cfg["models"].values()}]
    results["context_window"] = "unknown"
    results["maximum_output_limit"] = "unknown"
    results["progress"] = "probing"
    dump(file, results)
    tool = {
        "type": "function",
        "function": {
            "name": "read_value",
            "description": "Read a test value",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    }
    for tier in cfg["models"]:
        for mode in ("json", "tools", "forced_tool"):
            key = tier + "." + mode
            if key in results:
                continue
            instruction = (
                'Return only JSON {"value":7}.'
                if mode == "json"
                else "Call read_value now to acquire the value before giving a JSON answer."
            )
            try:
                msg, usage, _ = client.request(
                    tier,
                    [{"role": "user", "content": instruction}],
                    {"stage": "probe", "tier": tier, "mode": mode},
                    tools=[tool] if mode != "json" else None,
                    force_tool=mode == "forced_tool",
                    cap=512,
                )
                verified = (
                    json.loads(msg["content"]).get("value") == 7
                    if mode == "json"
                    else bool(msg.get("tool_calls"))
                )
                results[key] = dict(
                    verified=verified,
                    usage=usage,
                    reasoning_returned=bool(msg.get("reasoning_content") or msg.get("reasoning")),
                )
            except QuotaExceeded as e:
                results.update(progress="quota_exhausted", service_error=str(e), pending=key)
                dump(file, results)
                raise
            except RuntimeError as err:
                results[key] = dict(verified=False, service_error=str(err))
            dump(file, results)
    results["progress"] = "finished"
    dump(file, results)


if __name__ == "__main__":
    probe(load_config(), Path("runs/capabilities"))

```
