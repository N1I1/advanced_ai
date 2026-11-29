"""Tongji transport, service-usage accounting and append-only request audit."""

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from threading import BoundedSemaphore, Lock

from .actions import AgentRole, AgentTier
from .offline_guard import check_model_access

CONFIG = Path("configs/workflow.json")


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    tmp.replace(path)


def load_config(path: Path = CONFIG) -> dict:
    cfg = json.loads(path.read_text())
    if parent := cfg.pop("extends", None):
        base = load_config(path.parent / parent)
        for k, v in cfg.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                base[k].update(v)
            else:
                base[k] = v
        cfg = base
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
    caps = api.get("output_caps", {})
    if not set(caps) <= set(cfg["tools"]) | set(cfg["models"]) | {"judge"} or any(
        type(v) is not int or v <= 0 for v in caps.values()
    ):
        raise ValueError("Invalid role/tier output cap")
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


def output_limit(api, tier, role):
    """Honor role-specific budgets first, then model tier and the legacy default."""
    caps = api.get("output_caps", {})
    return caps.get(role, caps.get(tier, api["max_tokens"]))


class RequestGate:
    """Share one HTTP limit and one durable quota stop across live episodes."""

    def __init__(self, concurrency):
        self.limit = BoundedSemaphore(concurrency)
        self.lock = Lock()

    def send(self, request, timeout, quota_file, root, key):
        with self.limit:
            with self.lock:
                if quota_file.exists():
                    raise QuotaExceeded(json.loads(quota_file.read_text())["error"])
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    result = json.load(response)
                if not result.get("choices"):
                    raise ValueError(
                        json.dumps(result.get("error", "Missing completion choices"), ensure_ascii=False)
                    )
                return result
            except (OSError, ValueError) as err:
                text = (
                    err.read().decode(errors="replace")
                    if isinstance(err, urllib.error.HTTPError)
                    else str(err)
                )
                err.safe_message = text.replace(key, "[redacted]")
                status = getattr(err, "code", None)
                if is_quota(status, text):
                    with self.lock:
                        if not quota_file.exists():
                            dump(
                                quota_file,
                                dict(error=err.safe_message, status=status, run=str(root), time=time.time()),
                            )
                raise


class Client:
    def __init__(self, cfg: dict, journal: Journal, gate=None):
        self.cfg = cfg
        self.api = cfg["api"]
        self.journal = journal
        self.receipts = None
        self.gate = gate or RequestGate(self.api["concurrency"])

    def request(
        self, tier: str, messages: list, tags: dict, *, tools=None, cap=None, allowance=None, force_tool=False
    ):
        """Log each HTTP attempt, omit authentication and hidden reasoning text."""
        check_model_access(self.cfg)
        payload = dict(
            self.cfg["models"][tier],
            messages=messages,
            max_tokens=cap or output_limit(self.api, tier, tags.get("role")),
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
                result = self.gate.send(req, self.api["timeout"], quota_file, self.journal.root, key)
            except (OSError, ValueError) as e:
                status = getattr(e, "code", None)
                msg = getattr(e, "safe_message", str(e)).replace(key, "[redacted]")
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
    check_model_access(cfg)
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
