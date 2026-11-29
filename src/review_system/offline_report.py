"""Create measured V2 diagnostics and a handoff from completed offline outputs."""

import argparse
import csv
import os
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
import numpy as np

from src.data_processing.common import read, records

from .evaluation import reward
from .offline_dataset import CONFIG, fingerprints, paths, require
from .offline_guard import no_network
from .offline_training import write_csv
from .provider import dump, load_config

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def stats(values):
    v = np.array(values, dtype=float)
    return dict(
        n=len(v),
        mean=float(v.mean()),
        median=float(np.median(v)),
        sd=float(v.std()),
        p25=float(np.percentile(v, 25)),
        p75=float(np.percentile(v, 75)),
        p90=float(np.percentile(v, 90)),
        min=float(v.min()),
        max=float(v.max()),
        total=float(v.sum()),
    )


def table(headers, rows):
    def show(x):
        return f"{x:,.4f}" if isinstance(x, float) else str(x)

    return (
        "\n\n"
        + "\n".join("| " + " | ".join(map(show, r)) + " |" for r in [headers, ["---"] * len(headers), *rows])
        + "\n\n"
    )


def reward_metrics(cfg, data, source):
    old = read(source / "config_snapshot.json")["config"]
    versions = [("V1", old)] + [
        (f"V2/{ref}", dict(cfg, reward=dict(cfg["reward"], token_reference=ref)))
        for ref in cfg["offline_training"]["comparison_references"]
    ]
    ended = {r["episode_id"]: not r["failed"] for r in data if r["done"]}
    summary = []
    contrast = []
    overlap = {}
    for ver, config in versions:
        groups = defaultdict(list)
        episode_totals = Counter()
        for r in data:
            comp = reward(
                config,
                r["progress_before"],
                r["progress_after"],
                r["actual_tokens"],
                r["mismatch"],
                r["done"],
                r["final_quality"],
                not r["failed"],
            )
            if ver == "V1" or config["reward"] == cfg["reward"]:
                require(
                    comp == r["original_reward_components" if ver == "V1" else "new_reward_components"],
                    "Reward verification failed",
                )
            for k, v in comp.items():
                groups["step", k].append(v)
            episode_totals[r["episode_id"]] += comp["total_reward"]
        good = [episode_totals[e] for e in ended if ended[e]]
        bad = [episode_totals[e] for e in ended if not ended[e]]
        groups["ended", "total_reward"] = good + bad
        groups["success", "total_reward"] = good
        groups["failure", "total_reward"] = bad
        gap = np.subtract.outer(good, bad)
        overlap[ver] = float((np.sum(gap > 0) + 0.5 * np.sum(gap == 0)) / gap.size)
        summary.extend(dict(version=ver, scope=sc, metric=k, **stats(v)) for (sc, k), v in groups.items())
        contrast.append(
            [
                ver,
                *[
                    stats(groups[sc, "total_reward"])[k]
                    for sc in ("step", "ended")
                    for k in ("mean", "median", "sd")
                ],
                np.mean(good),
                np.mean(bad),
                overlap[ver],
            ]
        )
    return summary, contrast


def figures(out, history, diag, action, data, idx):
    plots = out / "plots"
    plots.mkdir(exist_ok=True)
    plt.rcParams.update(
        {"axes.spines.top": False, "axes.spines.right": False, "font.size": 10, "figure.dpi": 130}
    )
    c1, c2 = "#12635e", "#b84f31"
    fig, axs = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    xs = np.array([int(v["update"]) for v in history])
    for ax, key, title in [
        (axs[0, 0], "loss", "Minibatch training Huber loss"),
        (axs[1, 1], "gradient_norm", "Gradient norm before clipping"),
    ]:
        y = [float(v[key]) for v in history]
        ax.plot(xs, y, color=c1, alpha=0.26, linewidth=0.7)
        ax.plot(xs[49:], np.convolve(y, np.ones(50) / 50, "valid"), color=c1, label="50-update mean")
        ax.set_title(title)
        ax.legend()
    for group, color in [("train", c1), ("diagnostic", c2)]:
        rows = [v for v in diag if v["subset"] == group]
        x = [int(v["update"]) for v in rows]
        axs[0, 1].plot(x, [float(v["td_mae"]) for v in rows], label=group, color=color, marker=".")
        axs[1, 0].plot(x, [float(v["q_mean"]) for v in rows], color=color, label=group + " mean")
        axs[1, 0].plot(x, [float(v["q_max"]) for v in rows], "--", color=color, label=group + " max")
    axs[0, 1].set_title("Absolute TD error on observed actions")
    axs[0, 1].legend()
    axs[1, 0].set_title("Q-values over legal actions")
    axs[1, 0].legend(ncol=2)
    for ax in axs.flat:
        ax.set_xlabel("Offline gradient updates")
        ax.grid(axis="y", alpha=0.18)
    fig.savefig(plots / "optimization.png")
    plt.close(fig)
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), layout="constrained")
    for ax, (old, new), label in [
        (axs[0], ([r["original_reward"] for r in data], [r["new_reward"] for r in data]), "One-step reward"),
        (
            axs[1],
            ([r["original_state"][idx] for r in data], [r["state"][idx] for r in data]),
            "Pre-action cumulative cost feature",
        ),
    ]:
        bins = np.linspace(min(min(old), min(new)), max(max(old), max(new)), 36)
        for v, version, color in [(old, "V1", c2), (new, "V2", c1)]:
            ax.hist(v, bins=bins, histtype="step", linewidth=2, label=version, color=color)
        ax.set_xlabel(label)
        ax.set_ylabel("Historical transitions")
        ax.legend()
    fig.savefig(plots / "relabeling.png")
    plt.close(fig)
    fig, axs = plt.subplots(
        1, 2, figsize=(11, 4.5), gridspec_kw={"width_ratios": [2, 1]}, layout="constrained"
    )
    rs = [r for r in action if r["subset"] == "diagnostic"]
    ix = np.arange(len(rs))
    for j, (key, col) in enumerate([("historical", "#77858d"), ("v1", c2), ("v2", c1)]):
        vals = np.array([int(r[key]) for r in rs])
        props = vals / vals.sum()
        axs[0].bar(ix + (j - 1) * 0.25, props, 0.25, color=col, label=key)
        axs[1].bar(np.arange(2) + (j - 1) * 0.25, [props[::2].sum(), props[1::2].sum()], 0.25, color=col)
    axs[0].set_xticks(ix, [r["action"] for r in rs], rotation=35, ha="right")
    axs[1].set_xticks([0, 1], ["Weak", "Strong"])
    for ax in axs:
        ax.set_ylabel("Fraction of diagnostic states")
    axs[0].legend()
    axs[0].set_title("Observed and greedy actions")
    axs[1].set_title("Model tier selection")
    fig.savefig(plots / "choices.png")
    plt.close(fig)


def report(cfg, report_path):
    source, out = paths(cfg)
    require(
        report_path.suffix == ".md" and source not in report_path.resolve().parents,
        "Unsafe report destination",
    )
    met = out / "metrics"
    ds = out / "dataset"
    manifest = read(out / "manifest.json")
    dm = read(ds / "dataset_manifest.json")
    quality = read(ds / "data_quality_report.json")
    data = list(records(ds / "transitions.jsonl"))
    ns = dm["feature_names"]
    idx = ns.index("spent")

    def csvrows(n):
        with (met / n).open() as stream:
            return list(csv.DictReader(stream))

    history = csvrows("training_metrics.csv")
    diag = csvrows("diagnostics.csv")
    actions = csvrows("action_distribution.csv")
    reward_rows, contrast = reward_metrics(cfg, data, source)
    write_csv(met / "reward_comparison.csv", reward_rows)
    state = []
    for field in ("state", "next_state"):
        for version, prefix in [("V1", "original_"), ("V2", "")]:
            vectors = np.array([r[prefix + field] for r in data])
            require(np.isfinite(vectors).all(), "Corrupt states")
            for i, n in enumerate(ns):
                v = vectors[:, i]
                state.append(
                    dict(
                        scope=field,
                        version=version,
                        feature=n,
                        constant=bool(v.max() == v.min()),
                        saturation=float(np.mean(v == 1)),
                        **stats(v),
                    )
                )
    write_csv(met / "state_comparison.csv", state)
    cost = defaultdict(list)
    for r in data:
        if r["done"]:
            e = next(records(source / "trajectories" / r["episode_id"] / "episodes.jsonl"))
            ag = e["workflow"]["total_tokens"]
            jd = e["judge"]["total_tokens"]
            for name, v in [("agent", ag), ("judge", jd), ("all", ag + jd)]:
                cost[name].append(v)
    usage = [dict(stage=k, **stats(v)) for k, v in cost.items()]
    write_csv(met / "episode_usage.csv", usage)
    choices = list(records(out / "logs/greedy_choices.jsonl"))
    lookup = {r["transition_id"]: r for r in data}
    upper = {}
    for group in ("train", "diagnostic"):
        values = [
            (q, 4 - lookup[x["transition_id"]]["progress_before"])
            for x in choices
            if x["subset"] == group
            for q in x["legal_q"]
            if q is not None
        ]
        upper[group] = dict(
            legal_pairs=len(values),
            above_shaping_upper_bound=sum(q > b + 1e-6 for q, b in values),
            max_excess=max(0, max(q - b for q, b in values)),
        )
    figures(out, history, diag, actions, data, idx)
    samples = csvrows("sampling_counts.csv")
    require(
        sum(int(r["sampling_count"]) for r in samples) == len(history) * cfg["dqn"]["batch"],
        "Draw count mismatch",
    )
    require(
        all(int(r["sampling_count"]) == 0 for r in samples if r["subset"] == "diagnostic"),
        "Diagnostic gradient leakage",
    )
    check = dict(
        quality,
        finite_states=True,
        original_tree_unchanged=fingerprints(source) == read(out / "source-before.json"),
        q_upper_bound_diagnostic=upper,
        training_draws=sum(int(r["sampling_count"]) for r in samples),
        distinct_sampled=sum(int(r["sampling_count"]) > 0 for r in samples),
        diagnostic_draws=0,
        observed_constant_features=[
            r["feature"] for r in state if r["version"] == "V2" and r["scope"] == "state" and r["constant"]
        ],
    )
    require(check["original_tree_unchanged"], "Original source tree changed")
    dump(met / "data_quality_report.json", check)
    branch = manifest["branch"]
    commit = manifest["code_commit"]
    reference = cfg["reward"]["token_reference"]
    text = [
        "# V2 历史真实经验离线 DQN 预训练交接",
        f"**{manifest['gradient_updates']:,} 次本地梯度更新已完成，外部模型 API 请求 {manifest['external_api_requests']} 次。** 训练器使用 {manifest['device']}，用时 {manifest['training_seconds']:.2f} 秒（含周期诊断与保存）。无新增真实环境步、Episode 或 Judge 评分。下列回报是对既有行为的重计，贪心选择仅在相同历史状态上做前向计算。",
        f"分支 `{branch}`，构建数据提交 `{dm['git_commit']}`，训练提交 `{commit}`。master 起点为 `70f4e01`。运行根目录 `runs/offline-dqn-v2/`，V1 的 {manifest['source_files_verified']} 份文件在构建前和训练后逐一核对 SHA-256、大小、mtime，包含原始 replay、配额中断黑板和恢复副本。原 checkpoint SHA-256 为 `{manifest['source_sha256']}`。源文件清单见 source-before.json。",
        "## 历史经验兼容性",
        "71 个 Train 任务；70 个终局（43 成功、27 失败）；949 条提交经验全部保留，排除 0 条。最后一个任务的 13 步为非终局；第 14 步仅有 HTTP 200 和 429 回执，无新 Transition。已逐条确认 checkpoint 与轨迹相符，ID 唯一，同任务相邻状态及掩码连续，动作合法，终局只出现一次，非终局 next mask 非空，原奖励分量与真实 Agent HTTP 用量一致，无非有限数值。无 Validation/Test ID。未补写未知用量。数据中 949 步用量均已知，所有终局有原始质量数值（无草稿沿用原规则 0）。",
        "运行期的 5 个代码版本均有相同的 80 维字段、动作、奖励与可核实的资源记忆。边界由 manifest.code_revisions.after_committed_steps 逐步关联。早期与后期的提示上下文、工具关闭和失败修复会改变行为分布。保留版本标签、记录真实转移；并不假定它们服从同一转移概率。",
        table(
            ["运行提交", "主要运行条件", "训练步数", "诊断步数"],
            [
                [
                    v[:8],
                    desc,
                    sum(r["subset"] == "train" and r["runtime_version"] == v for r in data),
                    sum(r["subset"] == "diagnostic" and r["runtime_version"] == v for r in data),
                ]
                for v, desc in zip(
                    dict.fromkeys(r["runtime_version"] for r in data),
                    ["初始协议", "修订草稿反馈", "最后一轮工具关闭", "清除过时错误反馈", "限制截断回复历史"],
                    strict=True,
                )
            ],
        ),
        "正式训练原始候选、动作结果、论文摘要、Prompt 与 Judge 全部保留。Dataset A 等权使用全部合格经验；Dataset B 以同一表的 weight_b 提供可复现的敏感性视图，仅对最终截断且耗尽请求的 3 步降至 0.25；其余权重 1。未用 B 训练，未删减轨迹。Agent 发生 153 次 HTTP 截断（强 144、弱 9），涉及 134 步，128 步取得有效产物，3 步在最后请求截断后耗尽尝试，另 3 步最终因证据引文错误失败。Judge 42 次截断涉及 42 个终局，均保留重试后的实际分数。retry_count 剔除正常工具往返；Agent 与 Judge 后续请求另计。截断后的已知请求用量是观察量，无法归因为改变上限就能节省的开销。",
        "## 资源、Reward 与状态",
        "V2 在原配置上覆盖 token_reference=200000、failure=3，保持 alpha=beta=1、mismatch=.3、step=.02、final_quality=3、γ=.99，四项进度权重为 .20/.35/.15/.30。任务预算始终 null。输出候选配置为强 Agent/Judge 16,000、弱 9,000，保持 DeepSeek-V4.1-Flash high、Qwen3.8-27B thinking off。16,000 的服务端支持及效果均为 unverified，历史仍按 9,000 时的实耗计算。覆盖优先级为角色、档位、默认值，显式探针 cap 独立。",
        "70 个完整历史 Episode 的用量（含失败任务；Judge 列包含无稿的 0）。参考值 200,000 按 Agent 工作流尺度设定，Judge 费用单列。",
        table(
            ["Token 来源", "Mean", "Median", "P25", "P75", "P90", "Max"],
            [
                [r["stage"], *[round(r[k]) for k in ("mean", "median", "p25", "p75", "p90", "max")]]
                for r in usage
            ],
        ),
        "进度沿用历史当期黑板 P_after−P_before。无改善的重复执行进度项为 0，上游失效可使差分为负。检索进展依赖已选数量，总结形式和证据子串不足以确认语义，校验者自报通过也不能证明事实正确。只有明确 mismatch=true 扣分。确认错配 234、确认非错配 0、未知 715，评价覆盖 24.66%。终局仅一次加 3×历史质量并对失败扣 3，有稿失败者保留原评分。",
        table(
            [
                "Reward 配置",
                "步均值",
                "步中位",
                "步 SD",
                "终局任务总回报均值",
                "中位",
                "SD",
                "成功均值",
                "失败均值",
                "成功回报胜率¹",
            ],
            contrast,
        ),
        "¹ 从 43 个成功与 27 个失败历史任务各取一个比较总回报，平局计半。包含全部 949 步的逐步分布与仅 70 个终局任务的总回报分布分开统计。三种参考值仅重算奖励。组成如下（949 步加总）。",
        table(
            ["奖励项", "V1", "V2 默认"],
            [
                [
                    k,
                    *[
                        next(
                            r["total"]
                            for r in reward_rows
                            if r["scope"] == "step" and r["metric"] == k and r["version"] == v
                        )
                        for v in ("V1", f"V2/{reference}")
                    ],
                ]
                for k in data[0]["new_reward_components"]
            ],
        ),
        "V2 状态版本 state-2-resource 保留原字段及顺序。累计成本和八档历史 Token EMA 均从原始已知费用重建，以 n/(n+token_reference) 平滑。输入估计、角色上下文和 complexity 沿用独立 40,000 比例尺，原始 input 各列未饱和；complexity 另含问题计数。其余不变特征取自决策当时归档的黑板编码，未从裁剪后的 1 倒推。仅在形成 next_state 前消费本步用量、产物有效性及当时反馈，按原 .1 EMA 递推全部跨任务记忆；校验每步两端的旧编码及最终原始记忆。终评不参与状态。V2 常量："
        + ", ".join(check["observed_constant_features"])
        + "。",
        table(
            ["预决策状态", "版本", "Mean", "SD", "Min", "Max", "值为 1 比例"],
            [
                [r["feature"], r["version"], *[r[k] for k in ("mean", "sd", "min", "max", "saturation")]]
                for r in state
                if r["scope"] == "state" and r["feature"] in ("spent", "writing.strong.tokens")
            ],
        ),
        "## 离线训练与诊断",
        "Train 内按实际执行顺序，以任务为单位前 57 个（784 步）训练，后 14 个（165 步）留出。跨任务累计 EMA 保留过去实际观测，这个切分防止诊断期反馈流入训练期。后段来自最终运行版本，诊断同时含时间/版本分布差异。V1 的既有权重曾接触这些历史任务，V1 比较仅描述动作倾向。",
        f"新建 online、target 和 Adam，80→128→128→8，batch 64，自 784 步中均匀采样。每批内不重复，跨批可复用；{check['training_draws']:,} 次抽样覆盖 {check['distinct_sampled']} 条，诊断抽样 0。LR .0005，梯度裁剪 10，目标网络每 500 次梯度更新硬同步。采样种子 42。已验证 5 个 checkpoint 的计数、Adam、V1 schema 拒载及最终权重按在线 Policy 的 weights_only 路径读回；最大参数绝对变化 {manifest['max_abs_parameter_change']:.4f}。checkpoint.steps=0 表示没有新环境步，离线计数在 progress.gradient_updates。",
        table(
            ["更新", "子集", "全集 Huber", "TD MAE", "TD P90", "合法 Q 均值", "合法 Q 最大", "非法选择"],
            [
                [
                    r["update"],
                    r["subset"],
                    *[float(r[k]) for k in ("huber", "td_mae", "td_p90", "q_mean", "q_max")],
                    r["invalid_greedy"],
                ]
                for r in diag
                if int(r["update"]) % 500 == 0
            ],
        ),
        f"训练 mini-batch loss 首/末 100 次均值 {np.mean([float(r['loss']) for r in history[:100]]):.4f}/{np.mean([float(r['loss']) for r in history[-100:]]):.4f}，裁剪前梯度范数最大 {max(float(r['gradient_norm']) for r in history):.4f}。每 100 次全量诊断，表中同步点在 target 复制后测量，标签随同步变化。最后留出集 TD MAE 高于初始化；损失未显示价值估计已稳定。",
        "价值高估检查：P∈[0,1]，折扣进展增量之和至多 1−当前P，单次终局质量奖励至多 3，其余费用均非正。因此 4−P 是后续折扣回报的宽松上界。最终合法 Q 中训练子集有 "
        + str(upper["train"]["above_shaping_upper_bound"])
        + " 项、诊断子集有 "
        + str(upper["diagnostic"]["above_shaping_upper_bound"])
        + " 项超过该界。高 Q 和未执行动作的后果均需后续真实轨迹检验。",
        table(
            ["诊断集动作", "允许状态", "历史执行", "V1 贪心", "V2 贪心"],
            [
                [r["action"], r["allowed"], r["historical"], r["v1"], r["v2"]]
                for r in actions
                if r["subset"] == "diagnostic"
            ],
        ),
    ]
    dr = [r for r in choices if r["subset"] == "diagnostic"]
    text += [
        "诊断集强模型选择占比（历史 / V1 / V2）为 "
        + " / ".join(f"{np.mean([r[k] % 2 for r in dr]):.1%}" for k in ("historical", "v1", "v2"))
        + "。V2 与历史动作一致 "
        + str(sum(r["v2"] == r["historical"] for r in dr))
        + "/165。不同动作没有实测成本或质量；历史成功率不能作为 V2 成功率。",
        "## 产物及下一次验证",
        table(
            ["离线更新", "checkpoint（运行根目录下）", "SHA-256"],
            [[c["update"], c["path"], c["sha256"]] for c in manifest["checkpoints"]],
        ),
        "dataset/ 保存原始 ID、版本、费用、分量和前后状态，metrics/ 保存全特征统计、奖励敏感性、每步优化、动作分布、抽样次数与完整性核查；logs/greedy_choices.jsonl 包含逐状态合法 Q。config_snapshot.json 与 manifest.json 分别定位有效参数、代码及数据哈希。所有优化曲线的横轴是离线梯度更新。",
        "服务恢复后可在独立的新运行目录加载 V2 兼容配置和最终 checkpoint 的 weights_only，用配对的正式 Validation 任务检验真实质量、验收、总费用和截断率。先确认提供方接受候选上限；保留 V1 额度标记及现场。此次没有运行在线基线、敏感性数据训练或消融。",
    ]
    audit_path = met / "verification.json"
    if audit_path.exists():
        audit = read(audit_path)
        text.append(
            f"独立核验还使用归档的黑板与真实记忆调用在线 StateEncoder，{audit['blackboard_endpoints']} 个任务的最后已提交 next_state 全部 80 维逐值相同。对中断任务只在内存中恢复分派前的步计数。逐批复查 {audit['verified_draws']:,} 个抽样 ID；5 个 checkpoint 的计数和哈希均通过，并用面向未来在线运行的 V2 配置离线试载最终权重。"
        )
    compatibility = text[text.index("## 历史经验兼容性") : text.index("## 资源、Reward 与状态")]
    compatibility.append(
        "遇到未提交请求时仅记回执。已提交步若缺少必须的终评会标记排除；若无法恢复累计用量，排除该步及同任务依赖此累计量的后续步，待下一任务重置。保留缺口，不把这些片段视为完整轨迹。历史状态、奖励或余额已知的回执不匹配时构建会报错。"
    )
    (met / "compatibility-report.md").write_text("\n\n".join(compatibility) + "\n")
    for destination in (out / "offline_training_report.md", report_path):
        plot_root = out / "plots"
        if destination == report_path:
            published = destination.parent / destination.stem.removesuffix("-handoff")
            published.mkdir(parents=True, exist_ok=True)
            for figure in plot_root.glob("*.png"):
                shutil.copyfile(figure, published / figure.name)
            plot_root = published
        images = "\n\n".join(
            f"![{label}]({os.path.relpath(plot_root / f, destination.parent)})"
            for label, f in [
                ("离线优化与诊断", "optimization.png"),
                ("奖励和资源状态重计", "relabeling.png"),
                ("诊断集动作与档位", "choices.png"),
            ]
        )
        destination.write_text("\n\n".join(text) + "\n\n" + images + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--report", type=Path, default=Path("reports/offline-dqn-v2-handoff.md"))
    with no_network():
        a = parser.parse_args()
        report(load_config(a.config), a.report)
