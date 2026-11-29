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


def templates(role, overrides=None):
    def source(name):
        path = Path(overrides) / name if overrides and role != "judge" else PROMPTS / name
        return (path if path.is_file() else PROMPTS / name).read_text()

    return source("common.txt") + "\n" + source(f"{role}.txt")


def render(role, context, tools, overrides=None):
    schema = OUTPUTS[role].model_json_schema()
    system = templates(role, overrides)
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
            (
                c
                for s in b.summaries().values()
                for c in (s.get("claims") or [])
                if isinstance(c, dict) and c.get("claim_id") == args["claim_id"]
            ),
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


def execute(client, role, tier, context, board, tags, *, repair_output=True, decode_artifact=None):
    cfg = client.cfg
    names = cfg["tools"].get(role, [])
    history = []
    version = hashlib.sha256(templates(role, cfg.get("prompt_overrides")).encode()).hexdigest()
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
        messages = render(role, context, names if tools_open else [], cfg.get("prompt_overrides"))
        if not tools_open:
            messages[0]["content"] += (
                "\nTool requests are closed for this turn. Return the final artifact matching output_schema."
            )
        call_tags = dict(tags, call_index=calls)
        msg, _, n = client.request(tier, messages + history, call_tags, allowance=remaining)
        calls += n
        content = msg.get("content") or ""
        try:
            if decode_artifact is not None:
                retained = decode_artifact(content)
                if retained is not None:
                    return retained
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
            if not repair_output:
                raise ValueError(f"Invalid fixed-stage artifact: {e}") from e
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
