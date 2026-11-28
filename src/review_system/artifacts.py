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
