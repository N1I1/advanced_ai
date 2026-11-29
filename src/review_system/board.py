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
            if previous and self.cfg.get("prompt_overrides"):
                actual = context["checks"]["words"]
                context["revision_control"] = dict(
                    actual_word_count=actual,
                    target_word_count=self.rules["target_words"],
                    minimum_word_count=self.rules["min_words"],
                    maximum_word_count=self.rules["max_words"],
                    word_count_difference=actual - self.rules["target_words"],
                    relevant_verification_feedback=context["feedback"],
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
            errors = []
            for row in rows:
                i = row["paper_id"]
                for c in row["claims"]:
                    if (
                        c["paper_id"] != i
                        or not c["evidence_quote"]
                        or c["evidence_quote"] not in self.papers[i]["abstract"]
                    ):
                        errors.append(f"Evidence quote differs from abstract for {i} ({c['claim_id']})")
                        if not self.cfg.get("prompt_overrides"):
                            raise ValueError(errors[0])
            if errors:
                raise ValueError("\n".join(errors))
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
