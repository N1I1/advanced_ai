"""Instruction-conditioned weak judgments. Similarity only ranks eligible examples."""

import re
from functools import lru_cache
from pathlib import Path

from .classification import pattern
from .common import read

FORMATS = read(Path("configs/instructions.json"))
RULES = read(Path("configs/evidence.json"))
SOURCE = "automatic_abstract_rule"
REVIEW_TARGET_WORDS = 1_500


def scope_match(rule: str, text: str) -> bool:
    return bool(re.search(rule, text, re.I))


BACKGROUND = re.compile(r"\b(previous|prior|existing|recent) (?:studies|works?|methods?)\b", re.I)
ACTION = re.compile(
    r"\b(we|our|propos\w*|introduc\w*|present\w*|approach|algorithm|framework|method|evaluat\w*|analy[sz]\w*|demonstrat\w*|investigat\w*|study|show\w*|design\w*|develop\w*)\b",
    re.I,
)


def sentences(abstract: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(\\])", abstract) if s.strip()]


def supports(sentence: str, signals: list[str]) -> bool:
    return any(pattern(w).search(sentence) for w in signals)


@lru_cache(maxsize=64)
def cue_patterns(kind: str):
    return re.compile(r"\b(?:" + "|".join(map(re.escape, FORMATS[kind]["cues"])) + r")\w*\b", re.I)


def evidence(paper: dict, row: dict) -> dict:
    """Find verbatim evidence of a facet and the paper's own contribution."""
    if row.get("subtopic_id", "") + "/" + paper.get("paper_id", "") in RULES.get("abstain_pairs", []):
        return {}
    if row["confidence"] != "proposed":
        return {}
    abstract = paper["abstract"]
    parts = sentences(abstract)
    focus = row["facet_hits"]
    anchor = row["anchor_hits"]
    full = paper["title"] + " " + abstract
    context = RULES["topic_context"].get(row["topic_id"])
    if context and not scope_match(r"\b(?:" + context + r")", full):
        return {}
    boundary = RULES["facet_evidence"].get(row.get("subtopic_id"))
    exclude = RULES.get("facet_exclusions", {}).get(row.get("subtopic_id"))
    if exclude and scope_match(exclude, full):
        return {}
    title_hit = supports(paper["title"], focus)
    scoped = [
        s
        for s in parts
        if supports(s, focus) and (not boundary or scope_match(boundary, s + " " + paper["title"]))
    ]
    own = [s for s in parts if ACTION.search(s) and not BACKGROUND.search(s)]
    direct = [s for s in scoped if s in own]
    if not own or not scoped or not (direct or title_hit):
        return {}
    if not any(supports(s, anchor) for s in parts):
        return {}
    excerpt = (direct or scoped)[0]
    labels = {}
    for kind in FORMATS:
        cues = cue_patterns(kind)
        evidence_for_type = next((s for s in own if cues.search(s)), None)
        if evidence_for_type:
            labels[kind] = dict(
                grade=3 if title_hit and direct else 2, evidence=excerpt, focus_evidence=evidence_for_type
            )
    return labels


def negative(
    paper: dict, target, topic, facet, kind: str, alternative: tuple[str, dict], adjacent_topics: set
) -> tuple[str, int, str] | None:
    """Require a competing research contribution and abstain on ambiguous target mentions."""
    alt_id, other = alternative
    if facet["id"] + "/" + paper["paper_id"] in RULES.get("abstain_pairs", []):
        return None
    if target and target.get("facet_hits") and target.get("anchor_hits"):
        return None
    words = paper["title"] + " " + paper["abstract"]
    if supports(words, facet["keywords"] + facet["aliases"]):
        return None
    guard = RULES["ambiguity_guards"].get(facet["id"])
    if guard and scope_match(guard, words):
        return None
    in_topic = supports(words, topic["keywords"] + topic["aliases"])
    alt_parent = alt_id.split(".")[0]
    if in_topic or (alt_parent in adjacent_topics and target and target["recall_sources"]):
        return "hard", 1 if in_topic else 0, other["evidence"]
    return "easy", 0, other["evidence"]


def evaluation_rubric(facet: dict, kind: str) -> dict[str, str]:
    return dict(
        evidence="Each factual claim can be traced to a cited paper's abstract.",
        coverage=facet["question"],
        synthesis=FORMATS[kind]["aim"],
    )


def instruction(topic: dict, facet: dict, kind: str) -> dict:
    spec = FORMATS[kind]
    focus = [facet["en"], spec["aim"]]
    questions = [facet["question"], spec["question"]]
    years = facet["years"]
    text = (
        f"Write a literature review in English on {facet['en']} within {topic['en']}. "
        f"Cover papers first submitted from {years[0]} through {years[1]}. "
        f"{spec['aim']} Address the following questions. {questions[0]} {questions[1]} "
        f"{spec['sections']} Aim for approximately {REVIEW_TARGET_WORDS:,} words in the main text. "
        "Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. "
        "Support factual claims with the abstracts and distinguish the authors' reported findings from "
        "your synthesis across papers. Identify limitations and state when the abstracts do not report "
        "a technical detail, experimental result, or condition needed for comparison."
    )
    return dict(
        topic_id=topic["id"],
        subtopic_id=facet["id"],
        instruction=text,
        instruction_type=kind,
        focus_points=focus,
        research_questions=questions,
        requirements=dict(
            language="en",
            target_length=REVIEW_TARGET_WORDS,
            target_length_unit="words",
            min_citations=10,
            max_selected_papers=15,
            summary_group_size=5,
            require_comparison=kind in {"Comparison", "Comprehensive"},
            require_limitations=True,
            require_evidence=True,
        ),
    )
