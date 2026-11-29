# arXiv 文献综述任务数据集

本项目为高级人工智能课程的多智能体调度实验准备论文与综述任务。正式数据包括 9,600 篇实验论文、20 个一级主题、80 个子主题和 400 个英文综述任务。训练、验证、测试分别包含 280、60、60 个任务。每个任务有 30 篇候选论文，五种指令各 80 条。

**相关性标注是可追溯的自动弱标签。** 每条判断附有原摘要摘录。小样本复核用于发现规则错误，四级相关性仍待独立人工或模型审核。公开输入目录仅包含任务和对应划分的论文目录。预算默认为空，输入长度估算采用标题和摘要字符数除以四后向上取整。

## 读取数据

**GitHub 协作入口**　最新配对验证使用同一组 10 道 Validation 题，每种策略各跑一次，共 30 个 Episode。正式 Test 尚未运行。离线消融已完成，真实 API 验证的版本与进度见下表。按下表可从实际任务一路查到训练曲线和逐题对照结果。

| 阶段 | 阅读入口 | 可直接检查的数据 |
|---|---|---|
| 数据集 | [数据集交接](reports/dataset-handoff.md) | [400 条正式英文任务，按划分存储](reports/dataset-release/tasks/) · [论文标题与分布样例](reports/examples-and-distributions.md) · [数据集清单](reports/manifests/full.json) |
| V1 真实训练 | [中期系统审查](reports/system-progress-handoff.md) | [训练指标、状态、轨迹与综述样例](reports/system-handoff/) |
| V2 离线预训练 | [Reward 和 State 变更、训练诊断](reports/offline-dqn-v2-handoff.md) | [逐次更新和留出诊断](reports/offline-dqn-v2/metrics/) · [Loss 与 Q 值曲线](reports/offline-dqn-v2/optimization.png) |
| V3 真实采集和微调 | [20 道训练题的结果](reports/real-collection-v3-handoff.md) | [逐题、逐步与微调指标](reports/real-collection-v3/metrics/) · [曲线](reports/real-collection-v3/plots/) |
| V4 三策略配对验证 | [三组结果与统计口径](reports/validation-v4/README.md) | [逐题结果](reports/validation-v4/metrics/paired_results.csv) · [配对差值](reports/validation-v4/metrics/paired_differences.csv) |
| V5 离线消融与后续验证 | [完整网格与结果](reports/offline-ablation-grid/README.md) | 离线末步误差最低的是全量池 / 50 步同步。该候选因 API 额度中断，完整验证任务 0/10；V4 已完成的 10 题使用原 V3（500 步同步）。 |

仓库中的 400 条任务与本地正式集逐字节一致。论文目录、完整运行日志、回放池和模型权重保存在实验机器上，历史报告中的 `dataset/` 和 `runs/` 指向这些本地路径。查看下列统计、样例与图表无需启动模型服务。

|用途|本地路径|
|---|---|
|提供给后续系统的任务|[训练](dataset/full/tasks/train_tasks.jsonl)、[验证](dataset/full/tasks/val_tasks.jsonl)、[测试](dataset/full/tasks/test_tasks.jsonl)|
|按 ID 获取相应划分的标题、摘要和元数据|[论文目录](dataset/full/catalog/)|
|离线评价使用的指令相关性与难度|[独立标注目录](dataset/full/annotations/)|
|带版本、分组和主题标签的实验池|[Parquet](dataset/full/processed/papers.parquet)、[JSONL](dataset/full/processed/papers.jsonl)|
|召回候选的细粒度分类和三个分数|[Parquet](dataset/full/topics/classification.parquet)、[JSONL](dataset/full/classification.jsonl)|
|分层抽查及高相似度待定样本|[审核队列](dataset/full/review/)|
|预留的 2026 年时间泛化数据|[时间留出库](dataset/temporal_holdout/papers.jsonl)|
|先导实验、质量检查及构建身份|[先导数据](dataset/pilot/)、[全量检查](dataset/full/quality.json)、[Manifest](dataset/dataset_manifest.json)|

英文版将篇幅写为 `requirements.target_length = 1500` 和 `target_length_unit = "words"`，语言为 `en`。任务键跨语言版本复用，执行结果请同时记录构建提交和划分。

使用同一划分的任务和目录，通过 `candidate_paper_ids` 关联。每个划分的 annotations 按不透明的 `task_id` 与任务关联，保留原始 0–3 分、逐篇来源、证据句、正负样本集合和评价规则。公开和评估记录均有机器可读的字段约束。[Task Schema](schemas/task.json) · [Annotation Schema](schemas/annotation.json)

数据、模型和缓存保留在本地，由 Git 管理代码、锁文件、配置、测试、轻量报告及发布清单。用全量集开展独立论文实验时，三个划分应来自同一次全量构建。先导集和全量集来自相同快照，两者可能共享论文。

## 用 uv 复现

在本仓库根目录运行，准备 Python 3.12 和含 FTS5 的 SQLite。当前环境已经包含原始 JSONL 和小型英文编码器。下面的模型准备命令校验本地文件，缺失时从固定版本下载约 91 MB 权重。可以在配置中换成本地兼容的 Hugging Face 编码器。所有推理均在本机执行。

```sh
uv sync --locked
uv run python -m src.data_processing.pipeline prepare-model
uv run python -m src.data_processing.pipeline ingest --dry-run
uv run python -m src.data_processing.pipeline ingest --limit 8000
uv run python -m src.data_processing.pipeline ingest
uv run python -m src.data_processing.pipeline benchmark
uv run python -m src.data_processing.pipeline build --mode pilot
uv run python -m src.data_processing.pipeline build --mode full
uv run python -m src.data_processing.pipeline verify --mode pilot
uv run python -m src.data_processing.pipeline verify --mode full
uv run python -m scripts.verify_release
uv run python -m unittest discover -s tests
```

`--limit` 表示累计原始行数，后续 ingest 从已提交的字节偏移继续。单独运行 `classify`、`pool`、`tasks`、`validate`、`report` 可复用已完成的上游阶段。每次复用会验证阶段身份和输出哈希。CLI 返回非零退出码表示有前置条件、完整性或质量检查失败。输入快照或清洗规则变更时使用新的 output 目录。`--config` 指向替代 JSON 配置，`--workers` 可覆盖并行度。复现发布版请保留锁定依赖、模型、配置及随机种子。跨设备浮点运算可能改变非常接近的排序。

## 处理与采样决策

1. 原始层以二进制逐行读取 JSONL。记录、搜索索引、异常和偏移在同一 SQLite 事务中提交。保留原文件，以快照哈希和 `raw_byte_offset` 回读原始行。所有分类标签参与粗筛，年份取 v1，最新修订日期和全部版本另存。明确撤回声明、空文本、少于 50 个英文词的摘要按规则过滤。调查和综述通过标题标记，采样设置上限。
2. 十个 arXiv 领域标签只用于初筛。独立主题配置给出五个 Domain、20 个 Topic 和 80 个 Subtopic，包括双语名称、研究问题、关键词、纳入排除边界和相邻主题。多智能体协作覆盖传统多智能体系统及语言智能体，年份从 2015 起；语言 Agent 专题从 2022 起。常规最早年份为 2013，支持在 `classic_exceptions` 中按论文 ID 配置更早经典工作的保留理由。[主题定义](configs/topics.json)
3. 共享 FTS5 索引合并标题短语命中、带主题上下文的 BM25 和父主题召回。BM25 使用 FTS5 原生参数及可配标题／摘要权重。默认每条召回查询取前 500，四个样本稀少的主题扩至 1,200。排序采用批量归一化向量余弦、词项和 BM25。模型为 all-MiniLM-L6-v2，最多编码 256 个模型 token。长摘要可能在向量阶段截断，指令相关性规则仍检查完整摘要。每个论文可有多条关联，只有待定关联的论文可保持未分类。[检索与采样配置](configs/pipeline.json)
4. 按 DOI、规范化标题、摘要五词 shingle Jaccard ≥ 0.80 对召回全集建立传递重复组。前缀过滤生成候选对，计算集合交并比确认。实验池每组保留一个代表。语义改写、翻译等低字面重叠重复仍可能漏检。实验池按子主题轮转和年份缺口采样，年份目标服从证据充足性。
5. 先对实验论文分组划分，再在划分内分配指令和难度。稀少的指令证据优先集中到训练分层，允许部分子主题在评估划分中缺席。分配算法在固定的划分与难度名额之间匹配能够支撑指令的论文数量。每个子主题的五种任务分别要求概括、分类、可比性分析、问题分析和综合证据矩阵。
6. 正例要求主题证据、子主题证据、贡献句和与指令类型匹配的摘要信号。标签 3 要求标题命中且有直接证据，标签 2 表示可用研究证据。负例要求找到其他研究贡献，可能同时满足目标主题的论文优先弃判。困难负例考虑父主题或相邻主题及召回证据。等级 1 表示可作背景，0 表示缺少当前指令要求的证据。这些是启发式判断，初筛分数不充作真值。[证据规则](configs/evidence.json) · [指令定义](configs/instructions.json)
7. 在论文划分内随机打乱候选，兼顾正例研究信号、论文复用次数、年份、摘要长度和主分类。每条英文指令要求综述正文约 1,500 个英文词，引用 10–15 篇论文。Easy、Medium、Hard 分别有 25／20／15 个弱标注正例。预算接口接受后续先导实验校准的设置。任务的预设检索难度仅用于评估。

## 实测与限制

[全量统计与图表](reports/full/report.md) · [先导统计与图表](reports/pilot/report.md) · [并行性能](reports/performance.md) · [质量与抽查](reports/quality.md)

第一次全量尝试缺 38 个任务，主要涉及 Agent 记忆、规划及工具调用。检查摘要后补充真实用词、扩展相关召回，再依据固定论文池中的稀少证据调整分层，保留全部难度配额。第一轮、扩展轮和定向召回的失败原因均已保存。[初次缺口](reports/initial_full_shortages.json) · [扩展后缺口](reports/expanded_shortages.json) · [定向召回后缺口](reports/targeted_shortages.json)

本次使用本地压缩包成员时间标记快照日期。历史 v1 摘要不可从当前元数据恢复。2026 年论文独立保存，开展严格时间实验还需核对后续修改及跨时间近重复。跨 Topic／Subtopic 的泛化实验也需要另建划分。当前交付的常规实验条件是同主题、未见论文。

## 多智能体综述与 DQN

运行系统读取正式英文任务，支持 All-Weak、All-Strong 和真实环境 DQN。四类 Agent 共用版本化黑板，输出带原摘要依据的中间产物和英文综述。DQN 支持 Apple MPS、CUDA 和 CPU，真实 API 消耗与本地更新耗时单独记录。

[系统架构、uv 命令、配置优先级和断点恢复](reports/workflow-design.md)

[280 个 Train 任务的正式训练、进度查询与 checkpoint 核验](reports/full-training.md)

[真实先导结果与训练曲线](reports/workflow/pilot.md) · [特征蒸馏综述样例](reports/workflow/feature-distillation-review.md)

## V2 历史经验离线预训练

[离线训练交接报告](reports/offline-dqn-v2-handoff.md) 收录 2,000 次梯度更新、任务级留出诊断、资源特征和奖励重计结果。V1 默认工作流保持在 `configs/workflow.json`，V2 从该文件继承动作、模型和 Prompt 设置，覆盖项在 `configs/offline-dqn-v2.json`。以下命令配合现有本地依赖与历史数据运行。

```sh
uv run --offline --locked --no-sync python -m src.review_system.offline_dataset
uv run --offline --locked --no-sync python -m src.review_system.offline_training
uv run --offline --locked --no-sync python -m scripts.verify_offline_v2
uv run --offline --locked --no-sync python -m src.review_system.offline_report
```

前两个命令在已有 dataset 或 checkpoints 时停止，以保留原实验。复现实验可使用新的 V2 配置覆盖文件，令 `extends` 指向原 V2 配置、`offline_training.output` 指向另一空目录，并通过 `--config` 传入各阶段，使用 `--report` 指定单独的报告路径。历史源目录只读。候选输出上限不影响离线费用或结果，正式任务的硬预算仍为空。以后对同一 V2 协议做在线试验时，可在独立运行中使用 runner 的 `--from-checkpoint` 权重初始化接口；先导评估应记录实际服务上限和真实策略的结果。

## V3 真实采集与固定流程对照

V3 的真实采集、先导审查和本地微调分别由 `src.review_system.collection`、`src.review_system.collection_report` 和 `src.review_system.finetune` 提供。每个模块可以通过 `uv run --offline --locked --no-sync python -m <模块> --help` 查看参数。uv 的 `--offline` 仅约束依赖解析。真实采集和未来评估会请求模型，离线微调额外启用程序级网络保护。实验参数在 [V3 配置](configs/real-collection-v3.json)，训练现场在 `runs/real-collection-v3/`。

正式评估入口为 `src.review_system.benchmark`。一次运行可指定 `--scheduler all-weak all-strong dqn`、同一组 `--task-ids`、`--split val` 或 `test`、DQN 的 `--checkpoint`、总 Episode 并发 `--parallel` 和 `--seed`。两组固定策略各自只调度检索、总结、校验、撰写四个阶段。每五篇论文一批总结，一次校验汇总问题，撰写只提交一稿，无补检索、重总结或改稿。Judge 在四阶段之外评分。HTTP 调用、总结批次、调度阶段和 DQN 环境步分别计数。历史 `runner --scheduler weak/strong` 保留的是允许返工的旧协议。

## V4 配对验证

V4 用相同的 10 道正式 Validation 题比较 V3 贪心 DQN、全弱与全强。当前固定流程将可归属到论文的部分总结合并入黑板，校验只提供反馈，写作可访问原始摘要并且只提交一稿。每题的动作、技术重试、Judge 成本和统一外部验收分别记录。V3 的旧先导入口与数据保留用于历史复核。

[验证结果、逐题数据与图表](reports/validation-v4/README.md) · [完整交接报告](reports/validation-v4-handoff.md) · [生效配置入口](configs/validation-v4.json) · [固定流程实现](src/review_system/fixed_validation.py)

`uv run --offline --locked --no-sync python -m src.review_system.validation_report` 从 `runs/validation-v4/` 重新整理现有结果，不请求模型。实际模型调用入口是 `src.review_system.validation_v4 pilot` 和 `remaining`；已结束的题读回原结果，所有组共用三个并发槽，实验期间保持 checkpoint 与训练记忆只读。

## V5 离线消融

五个配对种子比较回放池容量与目标网络同步间隔，共 25 次微调。全量池每 100 步同步组的留出 Bellman 误差比原配置低 32.4%。该实验新增模型 API 调用为 0，新策略的真实错配率和综述质量尚待测量。[对比报告、训练曲线与逐步数据](reports/offline-ablation-v5/README.md)

[扩展消融网格](reports/offline-ablation-grid/README.md)覆盖 5 档回放容量和 7 档同步间隔。全量 982 条、每 50 步同步取得最低末步留出误差；报告附有完整热图、逐种子结果和一次估值失稳的记录。

[从随机初始化开始的两阶段消融](reports/from-scratch-ablation/README.md)独立训练 9 组配置、每组 5 个种子。256 条 / 25 步的末步留出误差最低，全量 / 25 步的全程平均误差最低。报告提供 0–2,500 步曲线、逐种子结果和与此前微调消融的对照。

[完整从头消融（39 组）](reports/from-scratch-full/README.md)已覆盖与上一轮微调相同的 35 格 FIFO 网格和 4 个来源分层对照。末步留出误差最低的是 512 条 / 每步同步，全程平均误差最低的是 512 条 / 每 10 步同步。
