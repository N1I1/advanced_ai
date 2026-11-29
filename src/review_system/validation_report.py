"""Summarize immutable V4 receipts, distinguish external acceptance from internal completion."""

import csv
import itertools
import json
import statistics
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.data_processing.common import file_hash, read

from .environment import entries, usage
from .provider import dump, load_config
from .validation_v4 import CONFIG, GROUPS, audit


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        if rows:
            w.writeheader()
            w.writerows(rows)


def desc(values):
    vals = [float(x) for x in values if x is not None]
    return dict(
        n=len(vals),
        mean=statistics.mean(vals) if vals else None,
        median=statistics.median(vals) if vals else None,
        sd=statistics.stdev(vals) if len(vals) > 1 else None,
    )


def extract(root, task, group, cfg):
    tid = task["task_id"]
    path = root / group / tid
    if not (path / "start.json").exists():
        return None, [], []
    res = read(path / "result.json") if (path / "result.json").exists() else {}
    ended = bool(res)
    checks = res.get("checks", {})
    calls = entries(path / "api_calls.jsonl")
    agent = [r for r in calls if r["stage"] == "agent"]
    judge = [r for r in calls if r["stage"] == "evaluation"]
    all_usage = usage(calls)
    actions = []
    if group == "dqn":
        steps = entries(path / "steps.jsonl")
        mismatch = [s["evaluation"].get("mismatch") for s in steps]
        seen = {}
        for s in steps:
            role = s["role"]
            mask = s["action_mask"]
            q = s["decision"]["q_values"]
            ctx = s["input_context"]
            key = (ctx.get("target_id"), ctx.get("target_version"))
            actions.append(
                dict(
                    task_id=tid,
                    step=s["step_id"],
                    action=s["action"],
                    agent=s["agent"],
                    role=role,
                    valid_actions=sum(mask),
                    valid_roles=len({i // 2 for i, on in enumerate(mask) if on}),
                    repeated_retrieval=role == "retrieval" and bool(s["selected_before"]),
                    unchanged_retrieval=role == "retrieval"
                    and s["selected_before"] == s["selected_after"]
                    and bool(s["selected_before"]),
                    repeated_check=role == "verification" and key in seen,
                    repeated_accepted_check=role == "verification" and seen.get(key, False),
                    wrote_before_all_summaries=role == "writing"
                    and len(ctx.get("summaries", {})) < len(s["selected_before"]),
                    wrote_before_all_verified=role == "writing"
                    and len(ctx.get("verified_ids", [])) < len(s["selected_before"]),
                    chosen_q=q[s["action"]],
                    q_upper=cfg["reward"]["final_quality"]
                    + cfg["reward"]["alpha"] * (1 - s["before"])
                    - cfg["reward"]["step"],
                    above_upper=q[s["action"]]
                    > cfg["reward"]["final_quality"]
                    + cfg["reward"]["alpha"] * (1 - s["before"])
                    - cfg["reward"]["step"],
                    valid=s["valid"],
                    reward=s["reward"],
                )
            )
            if role == "verification":
                seen[key] = s["valid"]
        agent_calls = len({r["step_id"] for r in agent} | {s["step_id"] for s in steps})
        logical = len(steps)
        reworks = res.get("rework_count")
    else:
        stages = read(path / "stages.json") if (path / "stages.json").exists() else []
        results = [v for s in stages for v in s["results"]]
        mismatch = [v.get("mismatch") for v in results]
        agent_calls = len(
            {(r["step_id"], r.get("batch", 0)) for r in agent}
            | {(s["step"], v["batch"]) for s in stages for v in s["results"]}
        )
        logical = len(stages)
        reworks = 0
    start = read(path / "start.json")["start"]
    failures = []
    if ended:
        if not checks.get("generated"):
            failures.append("no_review")
        else:
            for k in ("word_count_ok", "citations_ok", "english", "body_only", "structured"):
                if not checks.get(k):
                    failures.append(k)
        if not res.get("judge"):
            failures.append("judge_unavailable")
        if group == "dqn" and not res.get("success"):
            failures.append("internal_" + res["internal_status"])
    else:
        failures.append("interrupted")
    answer = dict(
        task_id=tid,
        group=group,
        topic=task["topic"],
        difficulty=task["difficulty"],
        ended=ended,
        generated=checks.get("generated"),
        compliant=checks.get("compliant"),
        quality=res.get("final_quality"),
        **{dim: (res.get("judge") or {}).get(dim) for dim in cfg["weights"]},
        agent_tokens=usage(agent)["total_tokens"],
        judge_tokens=usage(judge)["total_tokens"],
        total_tokens=all_usage["total_tokens"],
        known_tokens=sum((r.get("usage") or {}).get("total_tokens", 0) for r in calls),
        reasoning_tokens=all_usage["reasoning_tokens"],
        agent_calls=agent_calls,
        agent_http=len(agent),
        judge_http=len(judge),
        http=len(calls),
        logical_steps=logical,
        mismatch=sum(v is True for v in mismatch),
        assessed=sum(v is not None for v in mismatch),
        coverage=sum(v is not None for v in mismatch) / agent_calls if agent_calls else None,
        reworks=reworks,
        truncations=sum(r.get("finish") == "length" for r in calls),
        answers=sum(r.get("status") == 200 for r in calls),
        latency=res["end_time"] - start if ended else None,
        words=checks.get("words"),
        citations=checks.get("citation_count"),
        internal_status=res.get("internal_status"),
        failure_flags="|".join(failures),
        start=start,
        end=res.get("end_time"),
        unreported_usage=sum(r.get("usage") is None for r in calls),
    )
    return answer, actions, calls


def figpath(fig, folder, name):
    fig.tight_layout()
    fig.savefig(folder / (name + ".png"), dpi=140)
    plt.close(fig)


def charts(root, rows, actions, flags):
    folder = root / "plots"
    folder.mkdir(exist_ok=True)
    colors = ["#467b8f", "#b07630", "#694e8d"]
    ended = [r for r in rows if r["ended"]]
    for k, name, title in (
        ("quality", "quality", "Independent judge score"),
        ("agent_tokens", "tokens", "Workflow agent tokens per task"),
        ("compliant", "compliance", "Requirement compliance (fraction)"),
    ):
        fig, ax = plt.subplots(figsize=(6, 3.7))
        for i, g in enumerate(GROUPS):
            vals = [r[k] for r in ended if r["group"] == g and r[k] is not None]
            if vals:
                ax.bar(i, statistics.mean(vals), color=colors[i], alpha=0.55)
                if k != "compliant":
                    ax.scatter(
                        [i + ((j % 5) - 2) * 0.035 for j in range(len(vals))], vals, color=colors[i], s=16
                    )
        ax.set_xticks(range(3), GROUPS)
        ax.set_ylabel(title)
        if k in ("quality", "compliant"):
            ax.set_ylim(0, 1.03)
        figpath(fig, folder, name)
    fig, ax = plt.subplots(figsize=(6, 4))
    for g, color in zip(GROUPS, colors):
        pts = [
            r for r in ended if r["group"] == g and r["quality"] is not None and r["agent_tokens"] is not None
        ]
        ax.scatter([r["agent_tokens"] for r in pts], [r["quality"] for r in pts], label=g, color=color)
    ax.set(xlabel="Workflow agent tokens per task", ylabel="Independent judge score")
    ax.legend()
    figpath(fig, folder, "trade-off")
    fig, ax = plt.subplots(figsize=(7, 3.8))
    labels = list(load_config(CONFIG)["actions"])
    ax.barh(labels, [sum(a["agent"] == label for a in actions) for label in labels])
    ax.set_xlabel("Actual greedy selections")
    figpath(fig, folder, "actions")
    fig, ax = plt.subplots(figsize=(7, 3.6))
    kinds = sorted({k for f in flags.values() for k in f})
    for j, g in enumerate(GROUPS):
        ax.barh(
            [i + j * 0.24 for i in range(len(kinds))],
            [flags[g].get(k, 0) for k in kinds],
            height=0.23,
            label=g,
            color=colors[j],
        )
    ax.set_yticks([i + 0.24 for i in range(len(kinds))], kinds)
    ax.set_xlabel("Tasks, multiple flags possible")
    ax.legend()
    figpath(fig, folder, "failures")


def report():
    cfg = load_config(CONFIG)
    root = Path(cfg["runs"])
    tasks = read(root / "task_selection.json")["tasks"]
    directory = root / "metrics"
    rows = []
    actions = []
    allcalls = []
    incidents = []
    serial_intervals = []
    overlaps = []
    tokens = []
    index = []
    for task in tasks:
        for group in GROUPS:
            r, acts, calls = extract(root, task, group, cfg)
            if not r:
                continue
            rows.append(r)
            actions.extend(acts)
            allcalls += calls
            previous_end = None
            for c in calls:
                begin = c["time"] - c["latency"]
                if previous_end is not None and begin < previous_end:
                    overlaps.append(previous_end - begin)
                    begin = previous_end
                serial_intervals.extend([(begin, 1), (c["time"], -1)])
                previous_end = c["time"]
            incidents.extend(
                dict(
                    group=group,
                    task_id=task["task_id"],
                    step=c["step_id"],
                    role=c["role"],
                    attempt=c["attempt"],
                    status=c["status"],
                    error=c.get("error"),
                    usage_known=c.get("usage") is not None,
                )
                for c in calls
                if c["status"] != 200
            )
            for scope in ("agent", "evaluation"):
                selected = [c for c in calls if c["stage"] == scope]
                tokens.append(dict(task_id=r["task_id"], group=group, stage=scope, **usage(selected)))
            base = root / group / r["task_id"]
            index.append(
                dict(
                    task_id=r["task_id"],
                    group=group,
                    directory=str(base),
                    trace="steps.jsonl" if group == "dqn" else "stages.json",
                    config="../../config_snapshot.json",
                    calls="api_calls.jsonl",
                    outcome="result.json" if r["ended"] else None,
                )
            )
    write(root / "trajectories/index.csv", index)
    write(directory / "paired_results.csv", rows)
    write(directory / "token_statistics.csv", tokens)
    write(directory / "decisions.csv", actions)
    flags = {
        g: Counter(k for r in rows if r["group"] == g for k in r["failure_flags"].split("|") if k)
        for g in GROUPS
    }
    dump(
        directory / "failure_analysis.json",
        dict(flags=flags, incidents=incidents, http_statuses=Counter(str(r["status"]) for r in allcalls)),
    )
    stats = []
    summary = {}
    metrics = [
        "quality",
        *cfg["weights"],
        "compliant",
        "agent_tokens",
        "judge_tokens",
        "total_tokens",
        "reasoning_tokens",
        "agent_calls",
        "http",
        "judge_http",
        "logical_steps",
        "mismatch",
        "coverage",
        "reworks",
        "latency",
    ]
    for g in GROUPS:
        rs = [r for r in rows if r["group"] == g]
        es = [r for r in rs if r["ended"]]
        summary[g] = dict(
            attempted=len(rs),
            ended=len(es),
            generated=sum(r["generated"] for r in es),
            compliant=sum(r["compliant"] for r in es),
            mismatch=sum(r["mismatch"] for r in rs),
            assessed=sum(r["assessed"] for r in rs),
            agent_calls=sum(r["agent_calls"] for r in rs),
            truncations=sum(r["truncations"] for r in rs),
            responses=sum(r["answers"] for r in rs),
            http=sum(r["http"] for r in rs),
            known_tokens=sum(r["known_tokens"] for r in rs),
            unknown_usage=sum(r["unreported_usage"] for r in rs),
        )
        for k in metrics:
            stats.append(dict(group=g, metric=k, **desc([r[k] for r in es])))
    write(directory / "comparison.csv", stats)
    pairs = []
    for a, b in itertools.combinations(GROUPS, 2):
        for k in ("quality", "agent_tokens", "judge_tokens", "total_tokens", "compliant", "latency", "http"):
            count = defaultdict(dict)
            for r in rows:
                if r["ended"] and r[k] is not None:
                    count[r["task_id"]][r["group"]] = r[k]
            pairs.append(
                dict(
                    first=a,
                    second=b,
                    metric=k,
                    **desc([v[a] - v[b] for v in count.values() if a in v and b in v]),
                )
            )
    write(directory / "paired_differences.csv", pairs)
    ac = Counter(a["agent"] for a in actions)
    write(
        directory / "action_statistics.csv",
        [
            dict(action=i, agent=a, count=ac[a], fraction=ac[a] / len(actions) if actions else None)
            for i, a in enumerate(cfg["actions"])
        ],
    )
    charts(root, rows, actions, flags)
    old = read(root / "protected.json")
    current = {
        str(p): file_hash(p)
        for base in ("runs/full-train-epoch-01", "runs/offline-dqn-v2", "runs/real-collection-v3")
        for p in Path(base).rglob("*")
        if p.is_file()
    }
    if current != old:
        raise ValueError("Original archives changed")
    paired = [t for t in tasks if all((root / g / t["task_id"] / "result.json").exists() for g in GROUPS)]
    for task in paired:
        audit(cfg, task["task_id"])
    wall = (max((r["end"] or r["start"]) for r in rows) - min(r["start"] for r in rows)) if rows else 0
    events = sorted((t, v) for r in rows if r["ended"] for t, v in ((r["start"], 1), (r["end"], -1)))
    peak = active = 0
    for t, v in events:
        active += v
        peak = max(peak, active)
    dqn = {
        k: sum(bool(a[k]) for a in actions)
        for k in (
            "repeated_retrieval",
            "unchanged_retrieval",
            "repeated_check",
            "repeated_accepted_check",
            "wrote_before_all_summaries",
            "wrote_before_all_verified",
            "above_upper",
        )
    }
    dqn.update(
        actions=ac,
        valid_counts=Counter(a["valid_actions"] for a in actions),
        multi_role=sum(a["valid_roles"] >= 2 for a in actions),
        strong=sum(a["agent"].endswith(".strong") for a in actions),
        roles=Counter(a["role"] for a in actions),
    )
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    http_active = http_peak = 0
    for timestamp, change in sorted(
        (ts, delta) for c in allcalls for ts, delta in ((c["time"] - c["latency"], 1), (c["time"], -1))
    ):
        http_active += change
        http_peak = max(http_peak, http_active)
    normalized_peak = active = 0
    for _, change in sorted(serial_intervals):
        active += change
        normalized_peak = max(normalized_peak, active)
    manifest = dict(
        commit=commit,
        config=read(root / "config_snapshot.json"),
        summary=summary,
        paired=len(paired),
        http=len(allcalls),
        wall_seconds=wall,
        peak_ended=peak,
        peak_http_receipt_intervals=http_peak,
        peak_http_serial_intervals=normalized_peak,
        max_same_episode_receipt_overlap_seconds=max(overlaps, default=0),
        protected_files=len(old),
        dqn=dqn,
        quota_stop=(root / "tongji-quota.json").exists(),
        new_gradient_updates=0,
        replay_writes=0,
    )
    dump(root / "manifest.json", manifest)

    def fmt(x):
        return "—" if x is None else str(x) if isinstance(x, int) else f"{x:.4f}"

    def line(*v):
        return "| " + " | ".join(str(x) for x in v) + " |"

    table = [line("指标", *GROUPS), line("---", "---:", "---:", "---:")]
    for k in (
        "attempted",
        "ended",
        "generated",
        "compliant",
        "http",
        "mismatch",
        "assessed",
        "truncations",
        "responses",
    ):
        table.append(line(k, *(summary[g][k] for g in GROUPS)))

    def ratio(num, den):
        return f"{num / den:.1%}" if den else "—"

    for title, numerator, denominator in (
        ("生成率", "generated", "ended"),
        ("总体验收合规率", "compliant", "ended"),
        ("HTTP 输出截断率", "truncations", "responses"),
        ("按实际调用加权的错配评价覆盖率", "assessed", "agent_calls"),
    ):
        table.append(line(title, *(ratio(summary[g][numerator], summary[g][denominator]) for g in GROUPS)))
    for k in metrics:
        table.append(
            line(
                k,
                *(
                    fmt(next(s["mean"] for s in stats if s["group"] == g and s["metric"] == k))
                    for g in GROUPS
                ),
            )
        )
    paired_table = [line("任务 / Topic", *GROUPS), line("---", "---:", "---:", "---:")]
    for t in tasks:
        cells = []
        for g in GROUPS:
            r = next((r for r in rows if r["group"] == g and r["task_id"] == t["task_id"]), {})
            cells.append(
                " / ".join(
                    (
                        fmt(r.get("quality")),
                        fmt(r.get("agent_tokens")),
                        ("通过" if r["compliant"] else "未通过") if r.get("ended") else "未结束",
                    )
                )
            )
        paired_table.append(line(t["task_id"] + " / " + t["topic"], *cells))
    sections = [
        f"# V4 固定四阶段与 V3 DQN 真实验证\n\n分支 `experiment/validation-v4`，报告生成时提交 `{commit}`。同一套 10 道 Validation 题已形成 **{len(paired)} 组完整配对**，记录 {len(allcalls)} 次真实 HTTP 尝试。样本包含真实执行失败与不合规稿件。",
        "## 协议与可复现性\n\n正式 val 按种子 42 抽取 3 易、4 中、3 难，优先增加主题和指令类型覆盖，排除以前执行过的 val 题。三个组共享相同候选、证据和独立 Judge。任务难度仅在离线抽样与分析中读取。[任务清单](../runs/validation-v4/task_selection.json) · [冻结配置和 Prompt 哈希](../runs/validation-v4/config_snapshot.json)",
        f"强模型 DeepSeek-V4.1-Flash（high），弱模型 Qwen3.8-27B（thinking off），输出上限分别为 16,000、9,000。Judge 使用相同强模型、原始 30 篇论文和 V3 rubric。DQN 加载 V3 update_0500，使用同一冻结训练 EMA 初始化各题，ε=0，合法动作上取最大 Q，全程无梯度更新及 Replay 写入。原 V1/V2/V3 共 {len(old)} 份文件的 SHA-256 已复核。逻辑 Episode / HTTP 并发均限 3，Judge 共用全局信号量。已结束 Episode 的观测峰值 {peak}；从最早启动到最后一次结束（或未结束题启动）跨度 {wall / 60:.1f} 分钟。",
        "固定组一次检索、每五篇一批总结、一次非阻塞校验、一稿写作。合法可归属总结连同缺失字段、错误引文和核验问题一并保留。解析失败可恢复截断 JSON 中的完整数组成员，服务或校验异常记录后继续撰写。写作者看到原摘要、元数据、缺失和未检查状态。若检索未给出材料，写作者可读任务候选原摘要。两组使用相同控制逻辑；JSON/传输技术重试计费。DQN 保留原有质量门槛和终稿校验。比较反映模型档位、执行协议与策略的综合作用。",
        "## Token 口径\n\n策略成本使用 `agent_tokens`，累加检索、总结、校验、撰写阶段的每条 HTTP 回执（含有用量的重试和工具后续请求）。输入和输出相加，推理 Token 已含在 completion 中。终稿 Verification 属于工作流；独立 Final Judge 仅为实验评分，`judge_tokens` 单列。只有核算整次验证的 API 消耗时才相加为 `total_tokens`。DQN 的成本惩罚为该步四类 Agent 用量除以 200,000，取负；质量分参与终局奖励，Judge 的用量不参与成本惩罚。缺失 Usage 的全成本标为未知，监控中的已知消耗单独累计。主要成本图和质量–成本图均排除 Judge。",
        "## 三组测量\n\n" + "\n".join(table),
        "表头部为原始计数，其余行为已结束任务的均值。HTTP、截断、已评价错配计数包含已落盘的中断尝试。覆盖率为单题已评价/实际调用次数，unknown 保留，服务故障不判错配。截断分母为成功 HTTP 回执。无可读稿的任务计入未生成及不合规，质量未知。质量均值只覆盖实际 Judge 评分；缺失 Usage 的全成本未知，已知成本另列。生成与外部验收分离，验收以合法候选 ID、英文正文、1,350–1,650 词、10–15 篇引用及段落/标题结构共同判定。内部失败可仍有可评分的草稿。各项样本数、均值、中位数及样本标准差见 [统计 CSV](../runs/validation-v4/metrics/comparison.csv)。",
        "## 逐题配对\n\n每格依次为质量、四类 Agent 的 Token、外部合规。\n\n"
        + "\n".join(paired_table)
        + "\n\n[逐题原始数值](../runs/validation-v4/metrics/paired_results.csv) · [同题差值与有效配对数](../runs/validation-v4/metrics/paired_differences.csv) · [Agent 和 Judge 用量](../runs/validation-v4/metrics/token_statistics.csv)",
        "## DQN 调度行为\n\n"
        + f"实际 {len(actions)} 步，强模型 {dqn['strong']} 步。角色计数 {dict(dqn['roles'])}。合法动作数量分布 {dict(dqn['valid_counts'])}，多角色同时合法 {dqn['multi_role']} 步。补检索 {dqn['repeated_retrieval']} 次，其中入选列表未改变 {dqn['unchanged_retrieval']} 次。同一目标及其版本重复校验 {dqn['repeated_check']} 次，此前已生成有效校验的有 {dqn['repeated_accepted_check']} 次。写作时上下文中的可用总结少于所选论文数 {dqn['wrote_before_all_summaries']} 次，已核验通过数不足 {dqn['wrote_before_all_verified']} 次。所选 Q 超过折扣回报保守上界的有 {dqn['above_upper']} 次；这些是诊断线索，缺乏同状态替代动作的反事实结果。八种动作与每步掩码计数见 [动作统计](../runs/validation-v4/metrics/action_statistics.csv) 和 [决策明细](../runs/validation-v4/metrics/decisions.csv)。",
        "## 完整轨迹与案例\n\n[逐题目录索引](../runs/validation-v4/trajectories/index.csv)列出每题 HTTP、工具、失败与重试、产物及 Judge。固定组 stage-*-batch-*.json 保存实际材料与响应；DQN steps.jsonl 还包含 State、掩码、Q、Reward、Next State。",
    ]
    for g in GROUPS:
        es = [r for r in rows if r["group"] == g and r["ended"]]
        for ok in (True, False):
            r = next(
                (
                    r
                    for r in es
                    if bool(r["compliant"] and (g != "dqn" or r["internal_status"] == "completed")) == ok
                ),
                None,
            )
            if r:
                p = f"../runs/validation-v4/{g}/{r['task_id']}"
                sections.append(
                    f"- {g} {'通过样例' if ok else '未通过样例'}：{r['words']} 词、{r['citations']} 篇引用、Judge {fmt(r['quality'])}，内部状态 {r['internal_status']}。[{r['task_id']}]({p}/result.json)"
                )
            else:
                sections.append(f"- {g} 本次没有{'通过' if ok else '未通过'}样例。")
    sections += [
        "## 图表\n\n"
        + "\n\n".join(
            f"![{n}](../runs/validation-v4/plots/{n}.png)"
            for n in ("quality", "tokens", "compliance", "trade-off", "actions", "failures")
        )
    ]
    sections.append("## 配对差异与运行质量")
    for first in ("all_weak", "all_strong"):
        subset = [v for v in pairs if v["first"] == first and v["second"] == "dqn"]
        parts = []
        for metric, title in (
            ("quality", "质量"),
            ("agent_tokens", "Agent Token"),
            ("judge_tokens", "Judge Token"),
            ("total_tokens", "全部 Token"),
            ("compliant", "合规比例"),
        ):
            v = next(v for v in subset if v["metric"] == metric)
            parts.append(f"{title} {fmt(-v['mean'] if v['n'] else None)}（n={v['n']}）")
        sections.append(f"DQN 减去 {first} 的逐题平均差为 " + "，".join(parts) + "。")
    for g in GROUPS:
        ended = [r for r in rows if r["group"] == g and r["ended"]]
        if not ended:
            continue
        longest = max(ended, key=lambda r: r["latency"])
        sections.append(
            f"{g} 最长 Episode 为 {longest['task_id']}，{longest['latency'] / 60:.1f} 分钟、{longest['logical_steps']} 个逻辑步骤。外部与内部失败标记 {dict(flags[g])}。"
        )
    detail = []
    for t in tasks:
        for g in ("all_weak", "all_strong"):
            path = root / g / t["task_id"]
            if not (path / "stage-4-batch-0.json").exists():
                continue
            w = read(path / "stage-4-batch-0.json")["context"]
            v = w["verification_feedback"] or {}
            stages = read(path / "stages.json") if (path / "stages.json").exists() else []
            detail.append(
                dict(
                    task_id=t["task_id"],
                    group=g,
                    summary_batches=len(stages[1]["results"]) if len(stages) > 1 else 0,
                    source_papers=len(w["source_papers"]),
                    summaries_in_writing=len(w["summaries"]),
                    missing_summaries=len(w["missing_summaries"]),
                    verification_pass=v.get("passed"),
                    verification_issues=len(v.get("issues", [])),
                    verify_error=w.get("verification_error"),
                    writing_dispatches=len(stages[3]["results"]) if len(stages) > 3 else 0,
                )
            )
    write(directory / "fixed-stage-audit.csv", detail)
    pilot = read(root / "task_selection.json")["tasks"][0]["task_id"]
    for v in detail:
        if v["task_id"] == pilot:
            sections.append(
                f"先导 {v['group']} 遍历 {v['summary_batches']} 个总结批次；组校验 passed={v['verification_pass']}，带入写作 {v['summaries_in_writing']} 篇总结、{v['source_papers']} 篇原始文献及 {v['verification_issues']} 条校验问题，实际撰写 {v['writing_dispatches']} 次。[写作输入与输出](../{root}/{v['group']}/{pilot}/stage-4-batch-0.json)"
            )
    sections.append(
        f"成功 HTTP 返回的模型名称计数为 {dict(Counter(c.get('actual_model') for c in allcalls if c['status'] == 200))}。全程已知总消耗 {sum(v['known_tokens'] for v in summary.values()):,} Token，{sum(v['unknown_usage'] for v in summary.values())} 次缺失 Usage。时间跨度包含先导审查和调度等待。各组的步骤定义与返工权限不同，累计 Reward 仅用于 DQN 内部诊断。"
    )
    sections.append(
        f"请求受共享信号量限制为 3，单一 Episode 串行。用回执时间戳和单调时钟延迟直接相减得到的区间峰值为 {http_peak}，同一 Episode 相邻回执最多有 {max(overlaps, default=0) * 1000:.3f} 毫秒的表观交叠；按实际串行顺序消除该交叠后峰值为 {normalized_peak}。服务端没有提供独立的并发遥测。可复核的服务异常见 [逐次错误记录](../runs/validation-v4/metrics/failure_analysis.json)。"
    )
    for r in rows:
        if r["ended"] and not r["generated"]:
            source = [
                x
                for x in incidents
                if x["task_id"] == r["task_id"] and x["group"] == r["group"] and x["role"] == "writing"
            ]
            if source:
                sections.append(
                    f"{r['group']} 任务 {r['task_id']} 的写作请求收到 HTTP {', '.join(str(x['status']) for x in source)}。技术重试后仍无有效正文，该题计入未成稿和不合规，Judge 分数未知，服务错误不计为能力错配。"
                )
    reported = [
        r["usage"]
        for r in allcalls
        if r.get("usage")
        and all(
            type(r["usage"].get(k)) is int for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        )
    ]
    inconsistent = sum(u["prompt_tokens"] + u["completion_tokens"] != u["total_tokens"] for u in reported)
    sections.append(
        f"Token 来源为同济 AGI 网关 HTTP 响应的原始 usage。{len(reported)} 条回执同时提供输入、输出和总量，其中 {inconsistent} 条与输入加输出不一致。网关内部 tokenizer、与原厂账单是否逐项一致均未知。项目按阶段累加回执，没有用字数推算真实开销。非推理输出为 completion 减 reasoning，含 JSON 格式和其它生成文本。[接收原始字段](../src/review_system/provider.py) · [按阶段汇总](../src/review_system/environment.py)。"
    )
    sections.append("## 正式 Test 决策与局限")
    if len(paired) < len(tasks):
        sections.append(
            "暂缓进入正式 Test。当前只在三组全部有结果的任务上解释配对差异。未取得的 Judge 评分及中断任务的总成本仍未知。"
        )
    else:
        sections.append(
            "同题配对、权重隔离和协议核对均已完成，可将当前冻结版本提交一次正式 Test 以估计泛化表现。将本次结果用于选定版本后，应锁定 Checkpoint、任务清单规则、验收口径和两组基线。若决定依据验证结果继续修改系统，应先完成修改和新的验证，再使用 Test。"
        )
    sections.append(
        "每个策略每题仅执行一次，10 道题不足以稳定估计各难度的独立效果。Judge 与强 Agent 同模型，证据仅限摘要。验证结论只适用于本次整套系统与执行协议，模型评分没有独立人工事实审计。本次没有执行正式 Test、额外学习或消融。"
    )
    if manifest["quota_stop"]:
        sections.append(
            "账户额度停止标记已写入。各已发起任务的原始请求、已完成阶段及 DQN 待执行动作保留在各自目录，协调器保存 [中断索引](../runs/validation-v4/recovery/quota.json)。没有为被拒请求构造评分或 DQN 失败经验。"
        )
    sections.append(
        "复核入口为 `uv run --offline --locked --no-sync python -m src.review_system.validation_report`。该命令只读取已保存的真实结果；`validation_v4 pilot/remaining` 是实际请求模型的入口。[本地测试结果](../runs/validation-v4/local-tests.log) · [运行批次 Git 版本](../runs/validation-v4/launches.json) · [完整 Manifest](../runs/validation-v4/manifest.json)"
    )
    (Path("reports") / "validation-v4-handoff.md").write_text("\n\n".join(sections) + "\n")
    return manifest


if __name__ == "__main__":
    print(json.dumps(report()["summary"]))
