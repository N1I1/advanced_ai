# Offline DQN V2 · 核心实现原文

以下函数来自本次实跑使用的 Git 对象。保留当时的字段、检查及完整函数体；后续 d83bd20 的额外保护属于训练后的核验阶段。

## 历史经验、请求关联与切分

`aa18b44f:src/review_system/offline_dataset.py`

### task_partition（第 46 行）

```python
def task_partition(ids, cfg):
    """Sample whole Train task IDs once; membership never depends on outcomes."""
    ordered = list(ids)
    require(len(set(ordered)) == len(ordered), "Repeated task in chronological split")
    n = round(len(ordered) * cfg["offline_training"]["diagnostic_fraction"])
    require(0 < n < len(ordered), "Empty partition")
    return set(ordered[-n:])
```

### resource_state（第 55 行）

```python
def resource_state(vector, indices, memory, spent, old, new):
    """Only rewrite features with raw sufficient statistics; verify the archival encoder first."""
    result = list(vector)
    previous = resource_features(old, memory, spent)
    for key, value in resource_features(new, memory, spent).items():
        i = indices[key]
        require(math.isclose(vector[i], previous[key], abs_tol=1e-12), f"Historical memory mismatch: {key}")
        result[i] = value
    return result
```

### receipt_flags（第 66 行）

```python
def receipt_flags(calls, valid, error, tools):
    """Distinguish final output-limit failure from earlier truncation followed by another failure."""
    agent = [r for r in calls if r["stage"] == "agent"]
    judge = [r for r in calls if r["stage"] == "evaluation"]
    clipped = [i for i, r in enumerate(agent) if r.get("finish") == "length"]
    last_clipped = bool(clipped and clipped[-1] == len(agent) - 1)
    exhausted = "exhausted its request limit" in (error or "")
    return dict(
        agent_truncated=bool(clipped),
        truncation_count=len(clipped),
        judge_truncated=any(r.get("finish") == "length" for r in judge),
        judge_truncation_count=sum(r.get("finish") == "length" for r in judge),
        retry_count=sum(
            not any(t["call_index"] == r["call_index"] and t["stage"] == "agent" for t in tools)
            for r in agent[:-1]
        ),
        agent_followup_requests=max(0, len(agent) - 1),
        judge_followup_requests=max(0, len(judge) - 1),
        recovered_after_truncation=bool(clipped and valid and not last_clipped),
        failed_due_to_truncation=bool(not valid and last_clipped and exhausted),
        tokens_in_requests_after_first_truncation=sum(
            (r.get("usage") or {}).get("total_tokens", 0) for r in agent[clipped[0] + 1 :]
        )
        if clipped
        else 0,
    )
```

### check_record（第 94 行）

```python
def check_record(s, replay, order, step):
    require(all(s[k] == v for k, v in replay.items()), "Checkpoint and event disagree")
    require(s["step_id"] == step and s["state_feature_names"] == order, "Unexpected step or feature order")
    for prefix in ("", "next_"):
        vector, mask = s[prefix + "state"], s[prefix + "action_mask"]
        require(len(vector) == len(order) and all(map(math.isfinite, vector)), "Invalid state")
        require(len(mask) == 8 and all(type(x) is bool for x in mask), "Invalid mask")
    require(s["action_mask"][s["action"]] and any(s["next_action_mask"]) != s["done"], "Illegal transition")
```

### build（第 104 行）

```python
def build(cfg):
    source, out = paths(cfg)
    out.mkdir(parents=True, exist_ok=True)
    before = out / "source-before.json"
    hashes = fingerprints(source)
    if before.exists():
        require(hashes == read(before), "Historical run changed since initial fingerprint")
    else:
        dump(before, hashes)
    dest = out / "dataset"
    if dest.exists():
        raise FileExistsError(dest)
    snap = read(source / "config_snapshot.json")
    old = snap["config"]
    manifest = read(source / "manifest.json")
    tasks = read(source / "task_order.json")
    root = Path(cfg["dataset"])
    train = {r["task_id"]: r for r in records(root / "tasks/train_tasks.jsonl")}
    heldout = {
        r["task_id"] for split in ("val", "test") for r in records(root / f"tasks/{split}_tasks.jsonl")
    }
    require(
        snap["split"] == "train"
        and set(tasks) == train.keys()
        and len(tasks) == len(train)
        and not heldout.intersection(tasks),
        "Non-Train or duplicate task",
    )
    require(file_hash(root / "dataset_manifest.json") == snap["dataset_version"], "Dataset release changed")
    require(
        old["actions"] == cfg["actions"] and names(old) == names(cfg) and old["ema"] == cfg["ema"],
        "Changed action, feature ordering or memory",
    )
    require(
        cfg["state_normalization"]["input_reference"] == old["reward"]["token_reference"],
        "Archived input features need original scale",
    )
    require(cfg["reward"]["progress"] == old["reward"]["progress"], "Progress definition mismatch")
    cp = torch.load(source / "checkpoint.pt", weights_only=True, map_location="cpu")
    archive = cp["replay"]
    require(
        cp["steps"] == len(archive) and cp["actions"] == cfg["actions"] and cp["features"] == names(cfg),
        "Incomplete replay or schema mismatch",
    )
    shards = sorted((source / "trajectories").glob("episode-*"))
    diagnostics = task_partition([tasks[int(p.name.split("-")[-1])] for p in shards], cfg)
    indices = {k: i for i, k in enumerate(names(cfg))}
    memory = {}
    data = []
    excluded = []
    episodes = []
    seen = set()
    extra = []
    pos = 0
    revisions = {r["after_committed_steps"]: r["current"] for r in manifest["code_revisions"]}
    version = manifest["git_commit"]
    for shard in shards:
        eid = shard.name
        task = tasks[int(eid.split("-")[-1])]
        require(train[task]["token_budget"] is None, "Unexpected historical budget")
        steps = list(records(shard / "steps.jsonl"))
        calls = defaultdict(list)
        tools = defaultdict(list)
        for r in records(shard / "api_calls.jsonl"):
            require(r["episode_id"] == eid, "HTTP episode mismatch")
            calls[r["step_id"]].append(r)
        if (shard / "tool_calls.jsonl").exists():
            for r in records(shard / "tool_calls.jsonl"):
                tools[r["step_id"]].append(r)
        endings = list(records(shard / "episodes.jsonl")) if (shard / "episodes.jsonl").exists() else []
        require(
            len(endings) == sum(s["done"] for s in steps) and len(endings) <= 1, "Terminal count mismatch"
        )
        if endings:
            e = endings[0]
            require(
                steps[-1]["done"]
                and e["dataset_split"] == "train"
                and e["task_id"] == task
                and e["final_quality"] == steps[-1].get("quality"),
                "Terminal identity mismatch",
            )
            episodes.append(e)
        spent = 0
        previous = None
        for i, s in enumerate(steps, 1):
            version = revisions.get(pos, version)
            check_record(s, archive[pos], list(indices), i)
            require(
                s["episode_id"] == eid and cfg["actions"][s["action"]] == s["agent"],
                "Action identity mismatch",
            )
            tid = f"{eid}/{i}"
            require(tid not in seen, "Duplicate experience")
            seen.add(tid)
            pos += 1
            if previous:
                require(
                    previous["next_state"] == s["state"] and previous["next_action_mask"] == s["action_mask"],
                    "Broken historical sequence",
                )
            previous = s
            step_calls = calls.pop(i)
            require(all(r["status"] != 429 for r in step_calls), "Denied request in committed experience")
            actual = usage([r for r in step_calls if r["stage"] == "agent"])["total_tokens"]
            require(actual == s["usage"]["total_tokens"], "Receipt cost mismatch")
            if actual is None:
                # All subsequent raw cumulative costs/EMAs would also be indeterminate.
                raise ValueError(f"Unknown historical usage at {tid}; quarantine dependent history")
            pre = resource_state(s["state"], indices, memory, spent, old, cfg)
            spent += actual
            if "service_error" not in s:
                issues = not s["valid"] or any(s["verification_feedback"].get(k) for k in s["subtask"])
                update_memory(memory, s["agent"], s["valid"], actual, issues, cfg["ema"])
            post = resource_state(s["next_state"], indices, memory, spent, old, cfg)
            mismatch = s["evaluation"]["mismatch"]
            quality = s.get("quality")
            require(mismatch is None or type(mismatch) is bool, "Invalid mismatch flag")
            args = (
                s["before"],
                s["after"],
                actual,
                mismatch,
                s["done"],
                quality,
                s["termination_reason"] == "completed",
            )
            orig = reward(old, *args)
            new = reward(cfg, *args)
            require(
                orig == s["reward_components"] and orig["total_reward"] == s["reward"],
                "Historical reward mismatch",
            )
            if new["total_reward"] is None:
                excluded.append(dict(id=tid, reason="unknown required terminal quality"))
                continue
            require(all(math.isfinite(v) for v in new.values()), "Nonfinite reward")
            flags = receipt_flags(step_calls, s["valid"], s.get("error"), tools[i])
            data.append(
                dict(
                    transition_id=tid,
                    episode_id=eid,
                    task_id=task,
                    step_id=i,
                    runtime_version=version,
                    data_source=source.name,
                    trajectory_reference=f"trajectories/{eid}/steps.jsonl:{i}",
                    dataset_version=cfg["offline_training"]["dataset_version"],
                    original_state_version=old["state_version"],
                    state_version=cfg["state_version"],
                    subset="diagnostic" if task in diagnostics else "train",
                    original_state=s["state"],
                    original_next_state=s["next_state"],
                    state=pre,
                    next_state=post,
                    action=s["action"],
                    action_mask=s["action_mask"],
                    next_action_mask=s["next_action_mask"],
                    done=s["done"],
                    original_reward=s["reward"],
                    new_reward=new["total_reward"],
                    reward_difference=new["total_reward"] - s["reward"],
                    original_reward_components=orig,
                    new_reward_components=new,
                    progress_before=s["before"],
                    progress_after=s["after"],
                    actual_tokens=actual,
                    spent_before=spent - actual,
                    spent_after=spent,
                    mismatch=mismatch,
                    final_quality=quality,
                    failed=s["done"] and not args[-1],
                    termination_reason=s["termination_reason"],
                    **flags,
                    weight_a=1.0,
                    weight_b=cfg["offline_training"]["truncation_failure_weight_b"]
                    if flags["failed_due_to_truncation"]
                    else 1.0,
                )
            )
        extra.extend(
            dict(episode=eid, step=step, statuses=[a["status"] for a in rs]) for step, rs in calls.items()
        )
    require(pos == len(archive) and memory == cp["progress"]["memory"], "History incomplete or memory drift")
    for a, b in zip(data, data[1:]):
        if a["episode_id"] == b["episode_id"] and a["step_id"] + 1 == b["step_id"]:
            require(a["next_state"] == b["state"], "V2 state discontinuity")
    counts = dict(
        original=pos,
        retained=len(data),
        excluded=len(excluded),
        terminal=sum(r["done"] for r in data),
        success=sum(e["success"] for e in episodes),
        failed=sum(not e["success"] for e in episodes),
        versions=Counter(r["runtime_version"] for r in data),
        actions=Counter(cfg["actions"][r["action"]] for r in data),
        agent_truncated_steps=sum(r["agent_truncated"] for r in data),
        agent_truncated_requests=sum(r["truncation_count"] for r in data),
        judge_truncated_steps=sum(r["judge_truncated"] for r in data),
        judge_truncated_requests=sum(r["judge_truncation_count"] for r in data),
        recovered=sum(r["recovered_after_truncation"] for r in data),
        direct_truncation_failures=sum(r["failed_due_to_truncation"] for r in data),
        mismatch=Counter(str(r["mismatch"]) for r in data),
        subsets=Counter(r["subset"] for r in data),
        uncommitted_requests=extra,
        checks="replay identity, full sequence, masks, versions, raw receipts, original rewards, terminal counts, per-step causal memory and final memory verified",
    )
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp) / "dataset"
        stage.mkdir()
        jsonl(stage / "transitions.jsonl", data)
        jsonl(stage / "excluded_transitions.jsonl", excluded)
        torch.save(data, stage / "replay_buffer.pt")
        dump(stage / "data_quality_report.json", counts)
        dump(
            stage / "dataset_manifest.json",
            dict(
                source=str(source),
                source_checkpoint_sha256=hashes["checkpoint.pt"][2],
                source_tree_sha256=digest(hashes),
                dataset_version=cfg["offline_training"]["dataset_version"],
                feature_names=list(indices),
                actions=cfg["actions"],
                git_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                config_hash=digest(cfg),
                revisions=manifest["code_revisions"],
                seed=cfg["seed"],
                diagnostic_task_ids=sorted(diagnostics),
                artifact_sha256={p.name: file_hash(p) for p in stage.iterdir()},
            ),
        )
        stage.rename(dest)
    return counts
```

## Reward 与进度

`ef404d6f:src/review_system/evaluation.py`

### progress（第 82 行）

```python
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
```

### reward（第 99 行）

```python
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

## 资源特征与记忆

`ef404d6f:src/review_system/state.py`

### resource_features（第 25 行）

```python
def resource_features(cfg, memory, spent):
    """Encode raw cumulative usage and causal agent history for live and archived states."""
    ref = cfg["reward"]["token_reference"]

    def cost(n):
        if cfg.get("state_normalization", {}).get("resource_curve") == "smooth":
            return n / (n + ref)
        return min(1.0, n / ref)

    out = {}
    for action in cfg["actions"]:
        success, tokens, issues, count = memory.get(action, [0.0, 0.0, 0.0, 0])
        out.update(
            {
                action + ".success": success,
                action + ".tokens": cost(tokens),
                action + ".issues": issues,
                action + ".invocations": count / (count + 10),
            }
        )
    out["spent"] = cost(spent)
    return out
```

### features（第 49 行）

```python
def features(b, memory):
    f = {}

    def put(name, value):
        f[name] = min(1.0, max(0.0, float(value)))

    for t in TYPES:
        put("type." + t, b.task["instruction_type"] == t)
    put("questions", len(b.task["research_questions"]) / 10)
    for k in ("require_comparison", "require_limitations"):
        put(k, b.task["requirements"][k])
    ref = b.cfg.get("state_normalization", {}).get("input_reference", b.cfg["reward"]["token_reference"])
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
    resources = resource_features(b.cfg, memory, b.tokens)
    spent = resources.pop("spent")
    f.update(resources)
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
        spent,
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
```

### update_memory（第 138 行）

```python
def update_memory(memory, action, accepted, tokens, issues, alpha):
    old = memory.get(action, [0, 0, 0, 0])
    vals = [float(accepted), tokens, float(bool(issues))]
    memory[action] = [
        (old[i] * (1 - alpha) + alpha * x if old[3] else x) if x is not None else old[i]
        for i, x in enumerate(vals)
    ] + [old[3] + 1]
```

## 掩码、TD 和反向传播

`ef404d6f:src/review_system/dqn.py`

### masked_target（第 26 行）

```python
def masked_target(q, mask, done):
    if ((~done) & (~mask.any(dim=1))).any():
        raise ValueError("Empty nonterminal action mask")
    return q.masked_fill(~mask, -torch.inf).amax(dim=1).masked_fill(done, 0.0)
```

### network（第 32 行）

```python
def network(state_dim, hidden, action_dim):
    widths = [state_dim, *hidden, action_dim]
    layers = []
    for i, (a, b) in enumerate(zip(widths, widths[1:])):
        layers.append(nn.Linear(a, b))
        if i < len(widths) - 2:
            layers.append(nn.ReLU())
    return nn.Sequential(*layers)
```

### Policy.td_values（第 93 行）

```python
    def td_values(self, state, action, reward, next_state, next_mask, done):
        """Compute chosen-action Q and the detached legal target shared by both trainers."""
        predicted = self.online(state).gather(1, action[:, None]).squeeze(1)
        with torch.no_grad():
            target = reward + self.cfg["gamma"] * masked_target(self.target(next_state), next_mask, done)
        return predicted, target
```

### Policy.optimize（第 100 行）

```python
    def optimize(self, *batch):
        predicted, target = self.td_values(*batch)
        loss = nn.functional.smooth_l1_loss(predicted, target)
        self.optimizer.zero_grad()
        loss.backward()
        norm = nn.utils.clip_grad_norm_(self.online.parameters(), self.cfg["clip"], error_if_nonfinite=True)
        self.optimizer.step()
        return loss.detach(), predicted.detach(), target, norm
```

## 离线 Trainer 与诊断

`ef404d6f:src/review_system/offline_training.py`

### tensors（第 30 行）

```python
def tensors(rows, policy):
    fields = [
        ("state", torch.float32),
        ("action", torch.long),
        ("new_reward", torch.float32),
        ("next_state", torch.float32),
        ("next_action_mask", torch.bool),
        ("done", torch.bool),
        ("action_mask", torch.bool),
        ("original_state", torch.float32),
    ]
    return [torch.tensor([r[k] for r in rows], dtype=d, device=policy.device) for k, d in fields]
```

### diagnostic（第 44 行）

```python
@torch.no_grad()
def diagnostic(policy, batch, rows, oldnet, group, step):
    predicted, target = policy.td_values(*batch[:6])
    q = policy.online(batch[0])
    mask = batch[6]
    legal = q[mask].cpu().numpy()
    greedy = q.masked_fill(~mask, -torch.inf).argmax(dim=1)
    v1 = oldnet(batch[7]).masked_fill(~mask, -torch.inf).argmax(dim=1)
    td = (target - predicted).abs().cpu().numpy()
    invalid = int((~mask.gather(1, greedy[:, None])).sum().item())
    require(np.isfinite(legal).all() and np.isfinite(td).all() and invalid == 0, "Invalid offline diagnostic")
    metric = dict(
        update=step,
        subset=group,
        states=len(rows),
        huber=F.smooth_l1_loss(predicted, target).item(),
        td_mae=float(td.mean()),
        td_p90=float(np.percentile(td, 90)),
        td_max=float(td.max()),
        q_mean=float(legal.mean()),
        q_min=float(legal.min()),
        q_p90=float(np.percentile(legal, 90)),
        q_max=float(legal.max()),
        invalid_greedy=invalid,
    )
    choices = [
        dict(
            transition_id=r["transition_id"],
            subset=group,
            historical=r["action"],
            v1=int(a),
            v2=int(b),
            legal_mask=r["action_mask"],
            legal_q=[v if on else None for v, on in zip(qs, r["action_mask"])],
        )
        for r, a, b, qs in zip(rows, v1.tolist(), greedy.tolist(), q.tolist(), strict=True)
    ]
    return metric, choices
```

### run（第 84 行）

```python
def run(cfg, guard):
    source, out = paths(cfg)
    opts = cfg["offline_training"]
    folder = out / "dataset"
    dm = read(folder / "dataset_manifest.json")
    identity = read(source / "config_snapshot.json")
    require(
        dm["config_hash"] == digest(cfg)
        and dm["source_checkpoint_sha256"] == file_hash(source / "checkpoint.pt"),
        "Dataset/config identity mismatch",
    )
    for name, sha in dm["artifact_sha256"].items():
        require(file_hash(folder / name) == sha, f"Dataset artifact changed: {name}")
    data = torch.load(folder / "replay_buffer.pt", weights_only=True, map_location="cpu")
    subsets = {g: [r for r in data if r["subset"] == g] for g in ("train", "diagnostic")}
    train = subsets["train"]
    diag = subsets["diagnostic"]
    require(not {r["task_id"] for r in train}.intersection(r["task_id"] for r in diag), "Partition leakage")
    require(0 < cfg["dqn"]["batch"] <= len(train) <= cfg["dqn"]["capacity"], "Batch or capacity mismatch")
    require(
        opts["gradient_updates"] >= 1 and min(opts["diagnostic_interval"], opts["checkpoint_interval"]) > 0,
        "Invalid training intervals",
    )
    cpdir = out / "checkpoints"
    cpdir.mkdir(exist_ok=False)
    logs = out / "logs"
    logs.mkdir(exist_ok=True)
    metrics = out / "metrics"
    metrics.mkdir(exist_ok=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    dump(
        out / "config_snapshot.json",
        dict(
            config=cfg,
            git_commit=commit,
            source=identity["git_commit"],
            prompts=identity["prompts"],
            dataset_version=identity["dataset_version"],
            offline_dataset=digest(dm),
        ),
    )
    # Only the frozen reference reads V1 weights. V2 and Adam are initialized afresh.
    policy = Policy(cfg, identity)
    old = Policy(identity["config"], identity)
    old.load(source / "checkpoint.pt", weights_only=True)
    require(policy.schema != old.schema, "V1/V2 schema collision")
    try:
        policy.load(source / "checkpoint.pt", weights_only=True)
    except ValueError:
        pass
    else:
        raise ValueError("V2 accepted V1 weights")
    batches = {k: tensors(rs, policy) for k, rs in subsets.items()}
    sampler = random.Random(cfg["seed"])
    counts = Counter()
    history = []
    diagnostics = []
    final_choices = []
    checkpoints = []
    total = opts["gradient_updates"]
    start = time.monotonic()
    for step in range(total + 1):
        if step:
            indices = sampler.sample(range(len(train)), cfg["dqn"]["batch"])
            counts.update(indices)
            selection = torch.tensor(indices, device=policy.device)
            loss, pred, target, norm = policy.optimize(
                *(x.index_select(0, selection) for x in batches["train"][:6])
            )
            sync = step % cfg["dqn"]["sync"] == 0
            if sync:
                policy.target.load_state_dict(policy.online.state_dict())
            ids = [train[i]["transition_id"] for i in indices]
            history.append(
                dict(
                    update=step,
                    loss=loss.item(),
                    td_mae=(target - pred).abs().mean().item(),
                    td_mean=(target - pred).mean().item(),
                    td_max=(target - pred).abs().max().item(),
                    chosen_q_mean=pred.mean().item(),
                    chosen_q_max=pred.max().item(),
                    gradient_norm=norm.item(),
                    target_sync=sync,
                    sampled_ids=" ".join(ids),
                    checkpoint="",
                )
            )
        save = step % opts["checkpoint_interval"] == 0 or step == total
        if save:
            path = cpdir / f"update_{step:04d}.pt"
            policy.save(
                path,
                dict(
                    kind="offline_pretraining",
                    gradient_updates=step,
                    new_environment_steps=0,
                    data_manifest_sha256=file_hash(folder / "dataset_manifest.json"),
                    sampling_rng=sampler.getstate(),
                ),
            )
            checkpoints.append(dict(update=step, path=str(path.relative_to(out)), sha256=file_hash(path)))
            if step:
                history[-1]["checkpoint"] = str(path.relative_to(out))
        if step % opts["diagnostic_interval"] == 0 or step == total:
            for group, rs in subsets.items():
                stats, choices = diagnostic(policy, batches[group], rs, old.online, group, step)
                diagnostics.append(stats)
                if step == total:
                    final_choices.extend(choices)
    elapsed = time.monotonic() - start
    require(
        all(
            np.isfinite([r[k] for r in history]).all()
            for k in ("loss", "gradient_norm", "chosen_q_mean", "td_mae")
        ),
        "Nonfinite optimization",
    )
    for cp in checkpoints:
        check = torch.load(out / cp["path"], weights_only=True, map_location="cpu")
        require(
            check["progress"]["gradient_updates"] == cp["update"] and check["steps"] == 0, "Invalid counters"
        )
        if cp["update"]:
            require(
                all(int(v["step"]) == cp["update"] for v in check["optimizer"]["state"].values()),
                "Adam counter mismatch",
            )
    initial = torch.load(out / checkpoints[0]["path"], weights_only=True, map_location="cpu")
    delta = max(
        (v.detach().cpu() - initial["online"][k]).abs().max().item()
        for k, v in policy.online.state_dict().items()
    )
    require(delta > 0, "Online network did not change")
    restored = Policy(cfg, identity)
    restored.load(out / checkpoints[-1]["path"], weights_only=True)
    require(
        all(torch.equal(v, restored.online.state_dict()[k]) for k, v in policy.online.state_dict().items()),
        "Weight transfer failed",
    )
    write_csv(metrics / "training_metrics.csv", history)
    write_csv(metrics / "diagnostics.csv", diagnostics)
    sampled = {train[i]["transition_id"]: n for i, n in counts.items()}
    write_csv(
        metrics / "sampling_counts.csv",
        [
            dict(
                transition_id=r["transition_id"],
                subset=r["subset"],
                sampling_count=sampled.get(r["transition_id"], 0),
            )
            for r in data
        ],
    )
    jsonl(logs / "greedy_choices.jsonl", final_choices)
    distribution = []
    for group in subsets:
        rs = [x for x in final_choices if x["subset"] == group]
        for a, name in enumerate(cfg["actions"]):
            distribution.append(
                dict(
                    subset=group,
                    action=name,
                    allowed=sum(x["legal_mask"][a] for x in rs),
                    historical=sum(x["historical"] == a for x in rs),
                    v1=sum(x["v1"] == a for x in rs),
                    v2=sum(x["v2"] == a for x in rs),
                )
            )
    write_csv(metrics / "action_distribution.csv", distribution)
    require(fingerprints(source) == read(out / "source-before.json"), "Original run modified")
    manifest = dict(
        code_commit=commit,
        branch=subprocess.check_output(["git", "branch", "--show-current"], text=True).strip(),
        seed=cfg["seed"],
        source_sha256=dm["source_checkpoint_sha256"],
        dataset_manifest_sha256=file_hash(folder / "dataset_manifest.json"),
        config_snapshot_sha256=file_hash(out / "config_snapshot.json"),
        dataset_version=dm["dataset_version"],
        state_version=cfg["state_version"],
        device=str(policy.device),
        gradient_updates=total,
        new_environment_steps=0,
        new_episodes=0,
        training_steps=len(train),
        diagnostic_steps=len(diag),
        training_tasks=len({x["task_id"] for x in train}),
        diagnostic_tasks=len({x["task_id"] for x in diag}),
        training_seconds=elapsed,
        external_api_requests=0,
        blocked_network_attempts=guard["blocked"],
        source_files_verified=len(read(out / "source-before.json")),
        max_abs_parameter_change=delta,
        checkpoints=checkpoints,
    )
    dump(out / "manifest.json", manifest)
    return manifest
```
