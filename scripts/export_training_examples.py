"""Build the standalone, offline HTML reader from the archived training journals."""

import base64
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs/full-train-epoch-01"
REPORT = ROOT / "reports/workflow/training-examples.html"
CASES = [
    ("0054", "强校验 Agent 的截断与重试", 9),
    ("0000", "终局 Judge 的截断与评分", 11),
    ("0062", "弱校验 Agent 连续两次截断", 11),
    ("0010", "三次写作后的字数验收", 13),
]


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def main() -> None:
    """Embed lossless journal data, retaining message order and provider-visible outputs."""
    tasks = {r["task_id"]: r for r in rows(ROOT / "dataset/full/tasks/train_tasks.jsonl")}
    cfg = json.loads((RUN / "config_snapshot.json").read_text())
    cases = []
    for suffix, title, focus in CASES:
        folder = RUN / "trajectories" / f"episode-{suffix}"
        (episode,) = rows(folder / "episodes.jsonl")
        steps = rows(folder / "steps.jsonl")
        assert [s["step_id"] for s in steps] == list(range(1, episode["total_steps"] + 1))
        assert steps[-1]["done"] and focus <= len(steps)
        case = dict(title=title, focus=focus, episode=episode, task=tasks[episode["task_id"]], steps=steps)
        for name in ("api_calls", "tool_calls", "training", "evaluations", "rewards"):
            journal = folder / f"{name}.jsonl"
            case[name] = [] if name == "tool_calls" and not journal.exists() else rows(journal)
            assert all(r["episode_id"] == folder.name and 1 <= r["step_id"] <= len(steps) for r in case[name])
        assert len(case["tool_calls"]) == episode["total_tool_calls"]
        assert all(any(r["step_id"] == s["step_id"] for r in case["api_calls"]) for s in steps)
        cases.append(case)
    payload = json.dumps(
        dict(run=RUN.name, actions=cfg["config"]["actions"], cases=cases), ensure_ascii=False
    )
    packed = base64.b64encode(gzip.compress(payload.encode(), mtime=0)).decode()
    template = Path(__file__).with_name("training_examples_template.html").read_text()
    assert template.count("__JOURNAL_PAYLOAD__") == 1
    REPORT.write_text(template.replace("__JOURNAL_PAYLOAD__", packed), encoding="utf-8")


if __name__ == "__main__":
    main()
