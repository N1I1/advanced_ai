"""Read-only trajectory analysis and durable V3 experiment handoff."""

import argparse
import csv
import json
import subprocess
from collections import Counter
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.data_processing.common import file_hash, read

from .artifacts import OUTPUTS
from .collection import CONFIG
from .environment import entries
from .finetune import validate_step
from .offline_training import write_csv
from .provider import dump, load_config


def avg(values):
    valid = [v for v in values if v is not None]
    return mean(valid) if valid else None


def totals(rows, key):
    return sum((r.get("usage") or {}).get(key) or 0 for r in rows)


def mismatch_reasons(s):
    if s["evaluation"].get("mismatch") is not True:
        return []
    result = []
    error = s.get("error", "")
    if "quote" in error.lower():
        result.append("evidence_quote")
    elif "exhausted its request limit" in error:
        result.append("json_schema_or_tool_budget")
    elif error:
        result.append("invalid_artifact")
    if s["evaluation"].get("citations_ok") is False:
        result.append("citation")
    if s["evaluation"].get("word_count_ok") is False:
        result.append("word_count")
    if s["evaluation"].get("semantic_correctness") is False:
        result.append("confirmed_semantic")
    return result or ["other"]


def analyze(paths, cfg, new=False):
    summaries = []
    dispatch = []
    api = []
    gaps = Counter()
    for path in paths:
        steps = entries(path / "steps.jsonl")
        calls = entries(path / "api_calls.jsonl")
        ends = entries(path / "episodes.jsonl")
        tools = entries(path / "tool_calls.jsonl")
        echelon = path.name
        for r in calls:
            output = (r.get("output") or {}).get("content") or ""
            syntax = None
            schema = None
            if r["status"] == 200:
                try:
                    obj = json.loads(output)
                except ValueError:
                    syntax = False
                else:
                    syntax = True
                    if not isinstance(obj, dict) or "tool" not in obj:
                        try:
                            OUTPUTS[r["role"]].model_validate(obj)
                            schema = True
                        except ValueError:
                            schema = False
            u = r.get("usage") or {}
            api.append(
                dict(
                    episode=echelon,
                    step=r["step_id"],
                    role=r["role"],
                    tier=r["tier"],
                    status=r["status"],
                    stage=r["stage"],
                    finish=r.get("finish"),
                    tokens=u.get("total_tokens"),
                    reasoning=(u.get("completion_tokens_details") or {}).get(
                        "reasoning_tokens", u.get("reasoning_tokens")
                    ),
                    json_valid=syntax,
                    schema_valid=schema,
                    latency=r["latency"],
                )
            )
        for i, s in enumerate(steps):
            if new:
                validate_step(s, steps[i - 1] if i else None, cfg)
                scalls = [r for r in calls if r["step_id"] == s["step_id"] and r["stage"] == "agent"]
                if (
                    totals(scalls, "total_tokens") != s["usage"]["total_tokens"]
                    and s["usage"]["total_tokens"] is not None
                ):
                    raise ValueError("Usage differs from receipts")
                if len({r.get("request_id") for r in scalls if r["status"] == 200}) != sum(
                    r["status"] == 200 for r in scalls
                ):
                    raise ValueError("Duplicate receipt")
                d = s["decision"]
                if (
                    not d["action_probabilities"][s["action"]] == d["behavior_action_probability"]
                    or not abs(sum(d["action_probabilities"]) - 1) < 1e-8
                ):
                    raise ValueError("Behavior propensity mismatch")
            ev = s["evaluation"]
            reasons = mismatch_reasons(s)
            gaps.update(reasons)
            previous = (s.get("input_context", {}).get("previous") or {}) if s["role"] == "writing" else {}
            revision = bool(previous and s["valid"])
            dispatch.append(
                dict(
                    episode=echelon,
                    step=s["step_id"],
                    agent=s["agent"],
                    role=s["role"],
                    valid=s["valid"],
                    mismatch=ev.get("mismatch"),
                    writing_revision=revision,
                    identical_revision=(s["output"]["review"] == previous["review"]) if revision else None,
                    words=ev.get("words"),
                    words_ok=ev.get("word_count_ok"),
                    citations_ok=ev.get("citations_ok"),
                    tokens=s["usage"]["total_tokens"],
                    reward=s["reward"],
                    reason=",".join(reasons),
                    **s["reward_components"],
                )
            )
        if len(ends) > 1:
            raise ValueError("More than one terminal outcome")
        if ends:
            e = ends[0]
            last_write = next(
                (s["evaluation"] for s in reversed(steps) if s["role"] == "writing" and s["valid"]), {}
            )
            summaries.append(
                dict(
                    episode=echelon,
                    task=e["task_id"],
                    success=e["success"],
                    quality=e["final_quality"],
                    agent_tokens=e["workflow"]["total_tokens"],
                    judge_tokens=e["judge"]["total_tokens"],
                    total_tokens=totals(calls, "total_tokens"),
                    reasoning=(
                        e["workflow"]["reasoning_tokens"] + e["judge"]["reasoning_tokens"]
                        if e["workflow"]["reasoning_tokens"] is not None
                        and e["judge"]["reasoning_tokens"] is not None
                        else None
                    ),
                    tools=len(tools),
                    http=len(calls),
                    reworks=e["rework_count"],
                    mismatches=e["mismatch_count"],
                    coverage=e["evaluated_fraction"],
                    steps=len(steps),
                    seconds=e["end_time"] - e["start_time"],
                    final_words=last_write.get("words"),
                    final_words_ok=last_write.get("word_count_ok"),
                    final_cites_ok=last_write.get("citations_ok"),
                    reason=e["termination_reason"],
                    reward=e["total_reward"],
                    start=e["start_time"],
                    end=e["end_time"],
                )
            )
    return summaries, dispatch, api, gaps


def metrics(es, ss, cs):
    data = {
        "Ended episodes": len(es),
        "Committed steps (including partial)": len(ss),
        "HTTP attempts (including partial)": len(cs),
        "Known API tokens (including partial)": sum(r["tokens"] or 0 for r in cs),
        "HTTP missing usage": sum(r["tokens"] is None for r in cs),
        "Output truncated / successful HTTP": avg(
            [r["finish"] == "length" for r in cs if r["status"] == 200]
        ),
        "Confirmed mismatch / committed steps": sum(s["mismatch"] is True for s in ss),
        "Mismatch evaluation coverage by step": avg([s["mismatch"] is not None for s in ss]),
    }
    data.update(
        {
            "Episode mean " + k: avg([r[k] for r in es])
            for k in (
                "success",
                "quality",
                "agent_tokens",
                "judge_tokens",
                "total_tokens",
                "reasoning",
                "tools",
                "http",
                "reworks",
                "steps",
                "seconds",
                "final_words_ok",
                "final_cites_ok",
                "reward",
            )
        }
    )
    data["Writing compliance / measurable writing steps"] = avg([r["words_ok"] for r in ss])
    data["Citation compliance / measurable writing steps"] = avg([r["citations_ok"] for r in ss])
    return data


def plots(groups, dest):
    dest.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(2, 2, figsize=(11, 7))
    for label, (es, ss, cs, _) in groups.items():
        for axis, values, title in [
            (ax[0, 0], [e["agent_tokens"] for e in es], "Workflow tokens per ended episode"),
            (ax[0, 1], [s["words"] for s in ss], "Words per measurable draft"),
        ]:
            values = [v for v in values if v is not None]
            if values:
                axis.hist(values, bins=12, histtype="step", label=label, density=True)
                axis.set_title(title)
        agents = ["retrieval", "summary", "verification", "writing"]
        ax[1, 0].plot(
            agents,
            [avg([r["valid"] for r in ss if r["role"] == role]) for role in agents],
            marker="o",
            label=label,
        )
        ax[1, 1].plot(
            ["weak", "strong", "judge"],
            [
                avg(
                    [
                        r["finish"] == "length"
                        for r in cs
                        if r["status"] == 200
                        and (
                            r["role"] == "judge"
                            if tier == "judge"
                            else r["role"] != "judge" and r["tier"] == tier
                        )
                    ]
                )
                for tier in ("weak", "strong", "judge")
            ],
            marker="o",
            label=label,
        )
    ax[1, 0].set_title("Accepted artifacts / dispatch")
    ax[1, 1].set_title("Truncated / successful HTTP")
    for axis in ax.flat:
        axis.legend()
        axis.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(dest / "collection-comparison.png", dpi=145)
    plt.close(fig)


def diagnosis_figure(root, training, diagnostics):
    """Display minibatch noise and held-out bootstrap behavior on their own axes."""
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))

    def curve(axis, rows, name, label):
        axis.plot([int(r["update"]) for r in rows], [float(r[name]) for r in rows], label=label, linewidth=1)
        axis.set_xlabel("Gradient updates")
        axis.legend()

    curve(axes[0, 0], training, "loss", "Training Huber loss")
    curve(axes[0, 1], diagnostics, "td_mae", "Held-out TD MAE")
    curve(axes[0, 1], diagnostics, "fixed_target_mae", "Frozen-target MAE")
    curve(axes[1, 0], diagnostics, "q_mean", "Mean legal Q")
    curve(axes[1, 0], diagnostics, "q_max", "Max legal Q")
    curve(axes[1, 1], training, "gradient_norm", "Pre-clip gradient norm")
    fig.tight_layout()
    fig.savefig(root / "plots/fine-tuning.png", dpi=145)
    plt.close(fig)


def pilot_audit(cfg):
    root = Path(cfg["runs"])
    tasks = read(root / "task_selection.json")["tasks"][: cfg["collection"]["pilot_size"]]
    paths = [root / "collection" / ("v3-" + t["task_id"]) for t in tasks]
    es, ss, cs, errors = analyze(paths, cfg, True)
    if len(es) != len(tasks):
        raise ValueError("Pilot has pending episodes")
    if any(read(path / "initial_memory.json") != read(paths[0] / "initial_memory.json") for path in paths):
        raise ValueError("Pilot memory snapshots differ")
    critical = []
    for p in paths:
        steps = entries(p / "steps.jsonl")
        if not steps[-1]["done"] or any(s["reward"] is None or s.get("service_error") for s in steps):
            critical.append(str(p))
        if len(steps) > cfg["max_steps"] or len({s["episode_id"] for s in steps}) != 1:
            critical.append("Step cap or episode isolation")
    if any(r["status"] != 200 for r in cs):
        critical.append("Provider errors require manual review")
    if not any(r["words"] for r in ss):
        critical.append("No draft to assess")
    counts = Counter((s["role"], s["valid"]) for s in ss)
    dump(
        root / "pilot-audit.json",
        dict(
            approved=not critical,
            blocking=critical,
            episodes=es,
            steps=len(ss),
            misclassifications=errors,
            stage_counts={str(k): v for k, v in counts.items()},
            writing=[s for s in ss if s["role"] == "writing"],
            http=len(cs),
            tool_calls=sum(e["tools"] for e in es),
            truncated=sum(c["finish"] == "length" for c in cs),
            known_tokens=sum(x["tokens"] or 0 for x in cs),
            config_sha=file_hash(root / "config_snapshot.json"),
        ),
    )
    return not critical


def report(cfg):
    root = Path(cfg["runs"])
    raw = Path(cfg["offline_training"]["source"]) / "trajectories"
    result = root / "metrics"
    result.mkdir(exist_ok=True)
    groups = {
        "V1": analyze(sorted(raw.glob("episode-*")), cfg),
        "V3": analyze(sorted((root / "collection").glob("v3-*")), cfg, True),
    }
    comparisons = {}
    for group, data in groups.items():
        es, ss, cs, errors = data
        for name, rows in zip(("episodes", "steps", "requests"), (es, ss, cs)):
            if rows:
                write_csv(result / (group + "-" + name + ".csv"), rows)
        comparisons[group] = metrics(es, ss, cs)
        stage_stats = []
        for a in cfg["actions"]:
            rows = [s for s in ss if s["agent"] == a]
            stage_stats.append(
                dict(
                    action=a,
                    steps=len(rows),
                    share=len(rows) / len(ss) if ss else None,
                    artifact_acceptance=avg([r["valid"] for r in rows]),
                    mean_step_tokens=avg([r["tokens"] for r in rows]),
                )
            )
        write_csv(result / (group + "-actions.csv"), stage_stats)
        dump(
            result / (group + "-failures.json"),
            dict(
                reasons=errors,
                unmeasured_semantic_correctness=True,
                json_parse_failures=sum(r["json_valid"] is False for r in cs),
                schema_failures=sum(r["schema_valid"] is False for r in cs),
                unknown_usage=sum(r["tokens"] is None for r in cs),
            ),
        )
    rows = [dict(metric=k, V1=v, V3=comparisons["V3"][k]) for k, v in comparisons["V1"].items()]
    write_csv(result / "comparison.csv", rows)
    plots(groups, root / "plots")
    es, ss, cs, _ = groups["V3"]
    protected = read(root / "protected-inventory.json")
    current = {
        str(p)
        for folder in (cfg["offline_training"]["source"], cfg["offline_training"]["output"])
        for p in Path(folder).rglob("*")
        if p.is_file()
    }
    if set(protected) != current or any(file_hash(Path(p)) != h for p, h in protected.items()):
        raise ValueError("Protected archives changed")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    selection = read(root / "task_selection.json")["tasks"]
    probes = [
        r
        for folder in ("provider-probe", "provider-updated")
        for r in entries(root / folder / "api_calls.jsonl")
    ]
    receipt_times = [e["start"] for e in es] + [e["end"] for e in es]
    wall = max(receipt_times) - min(receipt_times) if es else None
    events = sorted((t, v) for e in es for t, v in ((e["start"], 1), (e["end"], -1)))
    active = peak = 0
    for _, change in events:
        active += change
        peak = max(peak, active)
    tune = result / "fine-tuning.json"
    summary = dict(
        code_commit=commit,
        ended=len(es),
        planned=len(selection),
        steps=len(ss),
        protected_files=len(protected),
        historical_http=len(groups["V1"][2]),
        collection_http=len(cs),
        probe_http=len(probes),
        collection_tokens=sum(c["tokens"] or 0 for c in cs),
        probe_tokens=totals(probes, "total_tokens"),
        probes_usage_unknown=sum(r.get("usage") is None for r in probes),
        wall_seconds_between_completed=wall,
        completed_task_peak_concurrency=peak,
        throughput_ended_per_hour=len(es) * 3600 / wall if wall else None,
        quota_stop=(root / "tongji-quota.json").exists(),
        weights="fine_tuned" if tune.exists() else "frozen_v2",
        config_sha=file_hash(root / "config_snapshot.json"),
        dataset=read(root / "dataset/dataset_manifest.json")
        if (root / "dataset/dataset_manifest.json").exists()
        else None,
    )
    dump(root / "manifest.json", summary)

    def fmt(x):
        return "未知" if x is None else f"{x:.4f}" if isinstance(x, float) else str(x)

    table = "\n".join(f"| {r['metric']} | {fmt(r['V1'])} | {fmt(r['V3'])} |" for r in rows)
    markers = [
        f"- {'成功' if e['success'] else '失败'}样例 [{e['episode']}](../{root}/collection/{e['episode']}/{e['episode']}.md)，终止原因 `{e['reason']}`。"
        for e in [next((r for r in es if r["success"] == v), None) for v in (True, False)]
        if e
    ]
    revisions = [s for s in ss if s["writing_revision"]]
    same = sum(s["identical_revision"] for s in revisions)
    fail_reasons = dict(Counter(e["reason"] for e in es if not e["success"]))
    body = f"""# V3 真实经验与调度器交接

分支 `experiment/real-collection-v3`，分析时的代码提交 `{commit}`。20 道新增 Train 题中已有 **{len(es)} 道结束、{sum(e["success"] for e in es)} 道通过、{len(ss)} 条已提交环境步**。账户额度停止标记为 {summary["quota_stop"]}。采集期间使用冻结的 V2 update 2000，ε 为 0.4。观察到的综述、Token 和评分均来自该行为策略。当前尚无 V3 微调后策略的真实测试结果。

## 配置与运行现场

- `configs/real-collection-v3.json` 继承 V2 的 80 维 State、八动作、200,000 成本参考量和完整 Reward。Agent 仅从同一任务读取公开证据；写作和校验使用同一 1,350–1,650 词范围。单题最多 25 步，返工上限 2。
- 强模型和 Judge 请求上限 16,000，弱模型 9,000。更新凭据上的两个探针均返回完整 JSON 和 stop。强探针报告 27 个推理 Token，弱探针报告 0。Judge 与强模型使用相同配置。服务端实际强制上限未知。最初继承的旧凭据返回账户额度错误，已单独归档。探针共 {len(probes)} 次请求，已知 {summary["probe_tokens"]} Token。
- 写作模板按任务章节规划目标篇幅，返工时注入实际字数、上下限、与目标的差额及校验反馈。Python 自动检查词数、引用、结构和逐条证据引文。精确字符串匹配不能确认语义真实性。角色信息查询仍有三轮工具、四次模型请求的预算。
- 任务清单有 {len(set(t["topic"] for t in selection))} 个 Topic，难度 {dict(Counter(t["difficulty"] for t in selection))}，指令类型 {dict(Counter(t["instruction"] for t in selection))}。历史已启动任务也参与去重。私有难度只用于抽样。
- 先导并发 2，通过审查后并发上限 4。同一题的动作串行执行；全体 HTTP 共用信号量和额度标记。每批复制同一 EMA，以任务 ID、步号顺序归并。初始历史统计由 V2 入训的 784 步重放。V3 回执、黑板、随机选择概率和完整产物放在每个 Episode 独立目录，已提交请求可按请求标识恢复。
- 对 V1/V2 原始目录的 {len(protected)} 份文件逐项复核 SHA-256，文件集合和内容均与任务开始时一致。V1 中断现场保留。

## 实际测量

| 指标 | V1 真实训练 | V3 增量采集 |
|---|---:|---:|
{table}

Episode 均值仅覆盖已结束题，每项排除该项未知值。total_tokens 一列合计已知回执，其余完整成本口径在缺失时留空。草稿合规率仅覆盖有可测草稿的题或步骤。V3 已接受的写作返工共 {len(revisions)} 次，其中 {same} 次逐字返回上一版正文；失败终止原因计数为 {fail_reasons}。成功率覆盖所有结束题。HTTP 与环境步总量包含未完成题的已落盘记录。缺失 Usage 的行只计入请求数。V1 与 V3 的任务、策略和环境均有差别。各角色有效率度量产物通过结构检查的比例。

![真实采集分布](../{root}/plots/collection-comparison.png)

已结束任务的首发至末次结束跨度 {fmt(wall)} 秒，实测同时活跃的已结束任务峰值 {peak}，含批次间隔的吞吐为 {fmt(summary["throughput_ended_per_hour"])} 道/小时。

运行目录 `{root}/` 下的 `metrics/` 保留逐次请求、逐步 Reward 分量、每题成本/时长、草稿长度、各动作占比与错误分类。完整请求、输出、校验反馈和草稿在 `collection/v3-<task_id>/`。正式 Validation/Test、全弱全强和消融均未运行。
{chr(10).join(markers)}

## 离线适应与后续评估

仅合并原 Train 的 784 条历史经验与 V3 已提交且可计分的经验，原 165 条诊断经验独立保留。按回执记录完整 Prompt 哈希和模型配置。保留真实历史截断、失败和运行版本。每条 V3 经验核对动作掩码、时序、特征顺序及 Reward。见 `dataset/dataset_manifest.json`。

"""
    ds = summary.get("dataset")
    if ds:
        body += f"实际合并 **{ds['historical']} 条历史 + {ds['new']} 条 V3 = {ds['historical'] + ds['new']} 条训练经验**。排除 {len(ds['excluded'])} 条新增步骤。来源和逐条定位见 [合并清单](../{root}/dataset/dataset_manifest.json)。\n\n"
    if tune.exists():
        info = read(tune)
        diags = list(csv.DictReader((result / "diagnostics.csv").open()))
        first, last = diags[0], diags[-1]
        with (result / "fine-tuning.csv").open() as stream:
            diagnosis_figure(root, list(csv.DictReader(stream)), diags)
        body += f"![V3 本地微调诊断](../{root}/plots/fine-tuning.png)\n\n"
        body += f"""实际本地 {info["updates"]} 次更新，{info["device"]}，{info["wall_seconds"]:.2f} 秒，新 API 请求 0。Adam 重新初始化，学习率 0.0002，batch 64，第 500 步同步 Target。Checkpoint 位于 `checkpoints/update_{{0000,0100,0250,0500}}.pt`。诊断集固定在历史 Train。固定目标 TD MAE {float(first["fixed_target_mae"]):.4f} → {float(last["fixed_target_mae"]):.4f}，移动目标 TD MAE {float(first["td_mae"]):.4f} → {float(last["td_mae"]):.4f}，合法 Q 最大值 {float(first["q_max"]):.4f} → {float(last["q_max"]):.4f}。末次诊断有 {last["over_bound"]}/{last["legal_entries"]} 个合法 Q 超过保守理论上界。对任意剩余步数，折扣进展之和至多 1−P，终局质量奖励至多 3，第一步固定成本 0.02，因此上界为 3.98−P。该诊断不能替代真实策略测试。\n\n"""
        body += f"32,000 次 mini-batch 样本抽取中，来源计数为 {info['sample_counts']}。165 个留出状态中，贪心选择强模型的比例从 {float(first['strong_fraction']):.1%} 变为 {float(last['strong_fraction']):.1%}，非法选择为 {last['invalid']} 次。参见 [每 25 步诊断](../{root}/metrics/diagnostics.csv) 与 [逐步损失、梯度及新旧样本 TD](../{root}/metrics/fine-tuning.csv)。\n\n"
    else:
        body += "本次尚无 V3 微调 Checkpoint 或 TD/Q 诊断。须完成采集前置条件。\n\n"
    body += """后续评估入口为 `uv run --offline --locked --no-sync python -m src.review_system.benchmark --help`。以相同的显式 val/test 任务 ID、冻结性能记忆、模型配置和 Judge 运行，可同时指定多个策略。DQN 评估采用 ε=0，测试经验不回写训练。全弱和全强均固定为检索、分批总结、一次校验、一次撰写四阶段，不返工。摘要每批最多五篇，故阶段数与 HTTP 请求数分别报告；无输入的阶段标记跳过。校验问题供撰写参考。Judge 独立评估。历史全弱全强允许回环，与新对照协议不同。各组同时报告共同的草稿合规率与独立质量分；DQN 工作流成功另要求最终校验通过，不能直接等同于固定组草稿合规。
"""
    if (root / "transport_limits.json").exists():
        cap = read(root / "transport_limits.json")["max_concurrent_http_requests"]
        exclusions = (summary.get("dataset") or {}).get("excluded", [])
        body += f"""
## 服务商并发限制与缺失成本

第 4 批的弱模型写作遇到 HTTP 429。服务端明确报告套餐同时最多允许 3 个请求。该请求没有 Usage，重试的成功回执和输出均保留。调度器恢复自第 6 个已提交步骤，未重做已经完成的写作。随后最多并行 4 道题，全局 HTTP 并发上限调整为 {cap}。权重、Prompt、Reward 和状态编码保持同一版本。见 [事件与回执](../{root}/recovery/http-concurrency-incident.json) 和 [传输配置](../{root}/transport_limits.json)。

受影响任务的第 6 步及后续有累计成本缺口的步骤仅保留在真实轨迹中，训练合并清单共排除 {len(exclusions)} 步。该题的 Episode Reward 和完整 Token 成本无法确定，已知消耗按成功回执汇总。套餐并发限流与账户积分耗尽分别记录。
"""
    checks = root / "metrics/integrity.json"
    if checks.exists():
        checked = read(checks)
        body += f"\n离线复核覆盖 {checked['committed_steps']} 条已落盘环境步、{checked['memory_observations']} 条全局 EMA 观测及 {len(checked['checkpoints'])} 个可加载的微调 Checkpoint。见 [完整性检查](../{checks})。\n"
    test_log = root / "logs/local-tests.log"
    if test_log.exists():
        import re

        tests = re.search(r"Ran (\d+) tests in [^\n]+\s+OK", test_log.read_text())
        if tests:
            body += f"\n本地测试 {tests[1]} 项通过，含固定四阶段、校验失败不返工、并行 DQN 评估不回写、额度停止和断点恢复。见 [测试日志](../{test_log})。\n"
    dest = Path("reports/real-collection-v3-handoff.md")
    dest.write_text(body)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["pilot-audit", "report"])
    args = parser.parse_args()
    cfg = load_config(CONFIG)
    if args.mode == "pilot-audit":
        if not pilot_audit(cfg):
            raise SystemExit("Pilot requires review; inspect pilot-audit.json")
    else:
        print(json.dumps(report(cfg), ensure_ascii=False))
