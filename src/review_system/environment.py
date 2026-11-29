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
    def __init__(self, cfg, path, split, episode_id, memory, gate=None):
        self.cfg, self.path, self.split, self.id, self.memory = cfg, Path(path), split, episode_id, memory
        self.journal = Journal(self.path)
        self.client = Client(cfg, self.journal) if gate is None else Client(cfg, self.journal, gate)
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
        if self.cfg.get("prompt_overrides"):
            from .offline_dataset import receipt_flags

            calls = [
                r
                for r in entries(self.path / "api_calls.jsonl")
                if all(r.get(k) == v for k, v in tags.items())
            ]
            tools = [
                r
                for r in entries(self.path / "tool_calls.jsonl")
                if all(r.get(k) == v for k, v in tags.items())
            ]
            e.update(
                task_id=b.task["task_id"],
                runtime_version=self.cfg["version"],
                model_config=self.cfg["models"][e["tier"]],
                prompt_version=next((r.get("prompt_version") for r in calls if r["stage"] == "agent"), None),
                auto_checks=dict(
                    artifact_published=e["valid"], rejection=e.get("error"), metrics=e["evaluation"]
                ),
                **receipt_flags(calls, e["valid"], e.get("error"), tools),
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
