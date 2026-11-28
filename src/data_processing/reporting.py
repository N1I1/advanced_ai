"""Publish bounded Parquet exports, a label-free paper catalog, and measured statistics."""

import os
from collections import Counter, defaultdict
from pathlib import Path

from .common import jsonl, read, records, save, write_lines
from .pool import year_bin
from .relevance import REVIEW_TARGET_WORDS


def exports(folder: Path, cfg: dict) -> list[Path]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    papers = list(records(folder / "processed/papers.jsonl"))
    products = []
    for path, data in [
        (folder / "processed/papers.parquet", papers),
        (folder / "topics/classification.parquet", records(folder / "classification.jsonl")),
    ]:
        path.parent.mkdir(parents=True, exist_ok=True)
        from itertools import islice

        tmp = path.with_suffix(".partial")
        rows = iter(data)
        # Fields may be null throughout the first shard (DOI, exception, or empty lists).
        if path.name == "papers.parquet":
            table = pa.Table.from_pylist(papers)
            pq.write_table(table, tmp, compression="zstd")
        else:
            schema = pa.schema(
                [
                    (k, typ)
                    for k, typ in [
                        ("paper_id", pa.string()),
                        ("topic_id", pa.string()),
                        ("subtopic_id", pa.string()),
                        ("keyword_score", pa.int32()),
                        ("bm25_score", pa.float64()),
                        ("embedding_score", pa.float64()),
                        ("topic_embedding_score", pa.float64()),
                        ("rank_score", pa.float64()),
                        ("confidence", pa.string()),
                        ("classification_method", pa.string()),
                        ("model_version", pa.string()),
                        ("anchor_hits", pa.list_(pa.string())),
                        ("facet_hits", pa.list_(pa.string())),
                        ("recall_sources", pa.list_(pa.string())),
                    ]
                ]
            )
            with pq.ParquetWriter(tmp, schema, compression="zstd") as writer:
                while batch := list(islice(rows, 4096)):
                    writer.write_table(pa.Table.from_pylist(batch, schema=schema))
        os.replace(tmp, path)
        products.append(path)
    for split in cfg["splits"]:
        path = folder / f"catalog/{split}_papers.jsonl"
        keys = (
            "paper_id",
            "title",
            "abstract",
            "authors",
            "categories",
            "primary_category",
            "year",
            "doi",
            "first_submit_date",
            "latest_version_date",
        )
        jsonl(path, ({k: p[k] for k in keys} for p in papers if p["split"] == split))
        products.append(path)
    return products


def distribution(papers, key):
    return Counter(p[key] for p in papers)


def make_report(cfg: dict, topics: list, folder: Path, destination: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    q = read(folder / "quality.json")
    d = q["distributions"]
    start = read(Path(cfg["output"]) / "ingestion.json")
    cl = read(folder / "classification_stats.json")
    pool = list(records(folder / "processed/papers.jsonl"))
    cat = Counter(c for p in pool for c in p["categories"])
    subs = Counter(s for p in pool for s in p["topic_labels"])
    parents = Counter(t for p in pool for t in {s.split(".")[0] for s in p["topic_labels"]})
    hits = defaultdict(set)
    for r in records(folder / "classification.jsonl"):
        hits.setdefault(r["paper_id"], set())
        if r["confidence"] == "proposed":
            hits[r["paper_id"]].add(r["subtopic_id"])
    catalog = [(t["id"], s["id"]) for t in topics for s in t["subtopics"]]
    for tid, sid in catalog:
        parents[tid] += 0
        subs[sid] += 0
    mtopic = sum(len({s.split(".")[0] for s in p["topic_labels"]}) > 1 for p in pool)
    msub = sum(len(p["topic_labels"]) > 1 for p in pool)
    lengths = [p["abstract_word_count"] for p in pool]
    stats = dict(
        raw_lines=start["counts"],
        raw_categories=start["categories"],
        pool_years=distribution(pool, "year"),
        pool_year_bins=Counter(year_bin(p["year"]) for p in pool),
        pool_categories=cat,
        pool_subtopics=subs,
        pool_topics=parents,
        surveys=sum(p["is_survey"] for p in pool),
        multi_topic=mtopic,
        multi_subtopic=msub,
        unclassified=sum(not v for v in hits.values()),
        classified_candidates=len(hits),
        length_percentiles=dict(zip(["p10", "p50", "p90"], np.percentile(lengths, [10, 50, 90]).tolist())),
        paper_splits=distribution(pool, "split"),
        quality=q,
    )
    destination.mkdir(parents=True, exist_ok=True)
    save(destination / "statistics.json", stats)
    plt.rcParams.update(
        {"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 130}
    )
    fig, ax = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")

    def bar(axis, counts, title):
        axis.bar(list(map(str, counts)), list(counts.values()), color="#35748b")
        axis.set_title(title, loc="left")
        axis.tick_params(axis="x", rotation=55)

    bar(ax[0, 0], dict(sorted(stats["pool_years"].items())), "Experiment papers by first submission year")
    bar(ax[0, 1], parents, "Proposed parent topics (multi-label)")
    ax[1, 0].hist(lengths, bins=28, color="#35748b")
    ax[1, 0].set_title("Abstract length (English words)", loc="left")
    bar(ax[1, 1], d["instruction"], "Review instructions")
    fig.savefig(destination / "corpus.png")
    plt.close(fig)
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8), layout="constrained")
    for a, metric, title in zip(
        ax, ["years", "length_bins"], ["First submission year", "Abstract length (50-word bins)"]
    ):
        for group, color in [("positive", "#286c80"), ("negative", "#ba602c")]:
            c = d.get(group + "_" + metric, {})
            x = sorted(map(int, c))
            a.plot(x, [c[str(k)] / sum(c.values()) for k in x], marker=".", label=group, color=color)
        a.legend()
        a.set_title(title, loc="left")
        a.set_ylabel("Fraction of paper occurrences")
    fig.savefig(destination / "sampling.png")
    plt.close(fig)
    fig, axis = plt.subplots(figsize=(12, max(3, len(topics) * 0.35)), layout="constrained")
    matrix = np.array([[subs[s["id"]] for s in t["subtopics"]] for t in topics])
    axis.imshow(matrix, aspect="auto", cmap="Blues")
    axis.set_yticks(range(len(topics)), [t["en"] for t in topics])
    axis.set_xticks(range(4), ["Facet 1", "Facet 2", "Facet 3", "Facet 4"])
    for i, t in enumerate(topics):
        for j, s in enumerate(t["subtopics"]):
            axis.text(
                j,
                i,
                f"{s['id'].split('.')[-1]}  {matrix[i, j]}",
                ha="center",
                va="center",
                fontsize=8,
                color="white" if matrix[i, j] > 0.6 * matrix.max() else "#152938",
            )
    fig.savefig(destination / "subtopics.png")
    plt.close(fig)

    def counts(c):
        return "，".join(f"{k} {v:,}" for k, v in c.items())

    files = [
        destination / name
        for name in ["statistics.json", "corpus.png", "sampling.png", "subtopics.png", "report.md"]
    ]
    rows = [
        f"# {folder.name} 文献综述任务数据统计",
        "",
        f"共有 {len(pool):,} 篇实验论文，生成 {q['distinct_tasks']} 个任务，覆盖 {len(d['topic'])} 个一级主题、{len(d['subtopic'])} 个子主题。每条指令要求撰写约 {REVIEW_TARGET_WORDS:,} 个英文词的综述正文。每个任务的候选表和评估标注分别存储。",
        "",
        "## 数据来源与清洗",
        "",
        f"逐行读取 {start['counts']['lines']:,} 条记录，观测到 {len(start['categories'])} 个分类代码。首次完整扫描耗时 {start['seconds']:.2f} 秒。下表按每条记录第一次触发的规则计数。",
        "",
        "|处理结果|记录数|",
        "|---|---:|",
        *[f"|{k}|{v:,}|" for k, v in start["counts"].items() if k != "lines"],
        "",
        f"快照日期采用压缩包成员的本地时间 {cfg['snapshot_date']}。版本信息和原文件字节位置保存在论文记录中，摘要取自当前快照。",
        "",
        "## 主题、年份与长度",
        "",
        f"检索并编码的候选论文共 {len(hits):,} 篇。{stats['unclassified']:,} 篇没有满足双重词项证据的子主题。全部主题关联共有 {cl['classified_pairs']:,} 行，包含待定关联。",
        f"实验池中有 {mtopic:,} 篇（{mtopic / len(pool):.1%}）具有多个一级主题，{msub:,} 篇（{msub / len(pool):.1%}）具有多个子主题。综述类论文 {stats['surveys']} 篇。",
        f"年份分组为 {counts(stats['pool_year_bins'])}。摘要英文词数的 P10、P50、P90 分别为 "
        + ", ".join(f"{v:.0f}" for v in stats["length_percentiles"].values())
        + "。",
        "",
        "![论文池与指令分布](corpus.png)",
        "",
        "![子主题分布](subtopics.png)",
        "",
        "完整的 176 类原始分布、实验池多标签学科分布和每个主题计数见同目录 statistics.json。",
        "",
        "## 任务和论文隔离",
        "",
        f"论文划分为 {counts(stats['paper_splits'])}。任务划分为 {counts(d['split'])}。任务实际使用 {q['unique_used_papers']:,} 篇不同论文。",
        f"难度计数为 {counts(d['difficulty'])}。候选角色出现次数为 {counts(d['sample_groups'])}，四级弱标注计数为 {counts(d['grades'])}。",
        f"跨划分候选 ID 交集计数为 {q['cross_split_candidate_ids']}，重复组跨划分数为 {q['overlapping_pool_groups']}。最大任务候选集合 Jaccard 为 {q['max_task_jaccard']:.3f}。",
        f"逐任务取正负组均值差的绝对值，再跨任务平均，年份相差 {q['mean_task_abs_year_gap']:.2f} 年，摘要相差 {q['mean_task_abs_word_gap']:.1f} 词。",
        "",
        "![正负候选协变量](sampling.png)",
        "",
        "## 质量与适用范围",
        "",
        f"结构检查{'通过' if q['structural_pass'] else '失败'}。错误 {len(q['errors'])} 项，告警 {len(q['warnings'])} 项。详见数据目录 quality.json。",
        f"按子主题及候选角色抽取 {q['review_sample_size']} 条指令相关性记录，附原始摘要和证据句。细分类抽样另存，覆盖 proposed 和 uncertain。",
        "先导定性抽查共 36 条，33 条与核心／非核心划分一致，3 条存疑并停止用于对应子主题。抽查使用标题和摘要，存疑案例复核完整摘要。该抽查用于校正规则，无法估计最终全量数据的四级准确率。",
        "相关性由版本化摘要规则推断，所有发布标签均为 provisional。正式评价前需要独立复核。不同主题的检索范围、有限的关键词召回、模型输入截断和题材偏好都会影响覆盖率。历史版本的完整摘要及真实模型工作流的 Token 消耗尚待采集。",
    ]
    rows.extend(["", *q["warnings"], *q["errors"]])
    write_lines(destination / "report.md", rows)
    return files
