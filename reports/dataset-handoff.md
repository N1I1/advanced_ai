# arXiv 综述任务数据集交接报告

本报告供检索、总结、校验、写作 Agent 的实现者、DQN 调度器设计者及离线评估人员使用。英文版核查日期为 2026-11-29。

**交接结论。** 正式版提供 9,600 篇论文、400 条指令、12,000 个任务－论文候选位置。运行时从同一划分的任务和公开论文目录读取数据。评估器通过任务键另外读取四级弱标签与摘要证据。当前数据支持检索排序与证据追溯实验。学习模型选择策略还需要另外采集各 Agent 的真实动作、质量、延迟与 Token 开销。

**版本定位。** 英文 1,500 词版的构建代码为 `886cf03afcf5bbb493a1a6f755666b35292a4ca4`，发布 Manifest 记录了模型、代码、配置与输出哈希。论文池、任务键、候选顺序和证据经逐条比对均与前一版一致。跨版本复用执行结果时应显式记录构建版本。已重新核验原始快照、代码、配置及正式版 30 项产物的哈希。[正式版 Manifest](../dataset/full/dataset_manifest.json)

**阅读导航**　[论文统计](#s1) · [任务分布](#s2) · [字段契约](#s3) · [样例索引](#s4) · [分类与标注](#s5) · [评价数据](#s6) · [质量与局限](#s7) · [读取接口与项目位置](#s8) · [完整原始样例](#appendix)

<a id="s1"></a>

## 1. 论文池与统计口径

正式版统计以 `dataset/full/` 为单位。在论文层按唯一 `paper_id` 计数，在任务层按唯一 `task_id` 计数。候选位置按两者的组合计数。同一论文在同一划分内可被多个任务复用。先导、正式与时间留出三个数据集分别统计。

| 处理阶段 | 数量 | 含义与核对方法 |
|---|---|---|
| 原始 JSONL | 3,261,651 行 | 扫描记录，观测到 176 个不同分类代码 |
| 任一分类命中白名单 | 709,855 篇 | 未命中 2,551,796 条。交集检查使用完整 categories |
| 通过 v1 年份筛选 | 695,006 篇 | 再排除 14,849 条。此步仍包含 2026 年 |
| 通过清洗／ID 去重 | 692,287 篇 | 明确撤回 603 条，摘要过短 2,116 条。异常、空文本和重复 ID 的拒收计数均为 0 |
| 粗筛后的常规库／2026 留出库 | 550,603／141,684 篇 | 两项互斥。已核对 SQLite 的 papers 和 holdout 两张表 |
| 全量检索召回 | 49,928 篇 | 180 个查询的并集，对召回候选编码。另有 100 个 Topic／Subtopic 查询向量 |
| 细分类 | 102,986 对 | 论文－子主题关联。proposed 35,087 对，uncertain 67,899 对 |
| 至少一个 proposed 子主题 | 25,927 篇 | 其余 24,001 篇无建议子主题。uncertain 仍可出现在一个已有其他建议标签的论文上 |
| 召回全集的去重分组 | 49,891 组 | 49,928 篇按 DOI、标题与摘要近重复取传递闭包 |
| 至少一种指令具有规则正例证据 | 17,603 篇／17,593 组 | 本次用发布版 evidence() 对 proposed 关联只读复算，尚未按年份和子主题抽样 |
| 最终实验池 | 9,600 篇 | 每个重复组至多一篇。池内有 131 篇按标题标记为综述 |
| 进入正式任务 | 7,000 篇 | 共 12,000 个候选位置，另有 2,600 篇保留在实验池中 |

先导构建独立输出了 2,400 篇实验论文和 30 个任务，主题为 RAG、多智能体协作、深度强化学习。先导和正式构建使用相同快照，应分别使用各自的划分。全量统计的原始输入哈希为 `0772e291efde0d6fd594583845fee2de7a11dace2a5afa352a82f01a739360c0`。快照标记 2026-11-21 来自本地压缩包成员时间，发布方精确截止时间未知。[清洗计数](../dataset/ingestion.json) · [分类计数](../dataset/full/classification_stats.json) · [先导统计](pilot/report.md)

### 论文年份与任务用量

实验论文 v1 首次提交日期覆盖 **2015-01-28 至 2025-12-31**。常规规则允许从 2013 年开始，实际入池最早年份为 2015。

| v1 年份 | 实验池论文 | 池内占比 | 在任务中使用的不同论文 | 候选位置 |
|---|---|---|---|---|
| 2015 | 13 | 0.14% | 9 | 20 |
| 2016 | 38 | 0.40% | 30 | 48 |
| 2017 | 81 | 0.84% | 70 | 135 |
| 2018 | 174 | 1.81% | 112 | 178 |
| 2019 | 319 | 3.32% | 243 | 435 |
| 2020 | 560 | 5.83% | 396 | 666 |
| 2021 | 784 | 8.17% | 529 | 905 |
| 2022 | 1188 | 12.38% | 852 | 1325 |
| 2023 | 1183 | 12.32% | 967 | 1908 |
| 2024 | 2516 | 26.21% | 1765 | 2839 |
| 2025 | 2744 | 28.58% | 2027 | 3541 |
| 合计 | 9600 | 100% | 7000 | 12000 |

### 摘要长度与 Token 口径

| 度量（9,600 篇，逐篇一次） | Mean | Median | P90 | P95 | Max |
|---|---|---|---|---|---|
| 已存 abstract_word_count，英文词 | 178.57 | 178 | 233 | 247 | 304 |
| 已存 abstract_token_estimate，估算 Token | 325.53 | 325.5 | 424 | 452 | 493 |
| 本次实测 MiniLM WordPiece，完整摘要 | 254.28 | 253 | 337 | 359 | 524 |
| 目标生成模型的实际摘要 Token | 未知 | 未知 | 未知 | 未知 | 未知 |

英文词按清洗器的英文词正则计数，连字符或撇号连接的字母可构成一个词。估算采用清洗后摘要字符数除以四并向上取整。两列均已逐篇复核。MiniLM 一列读取本地锁定的 tokenizer.json，关闭截断和填充，不添加特殊 Token，只对摘要分词。百分位采用 NumPy 线性插值。Embedding 实际输入还含标题、特殊 Token，并截断至 256。9,600 条 `abstract_token_count` 全部为 null，未来强弱模型的 tokenizer 和完整调用消耗尚未确定。

### 五个 Domain、20 个 Topic 和 80 个 Subtopic

论文数来自实验池的自动多标签字段。一级按同一论文的父主题去重，子主题分别计数。任务各指定一个 Topic 和 Subtopic，表内任务数可按行相加。训练／验证／测试均为正式版，下文分别记作 Train／Val／Test。

| Domain | 一级 Topic（稳定 ID） | 池内论文 | 池内占比 | Train 任务 | Val 任务 | Test 任务 | 任务合计 |
|---|---|---|---|---|---|---|---|
| NLP | 检索增强生成 `rag` | 461 | 4.80% | 14 | 2 | 4 | 20 |
| NLP | 大模型幻觉 `hallucination` | 580 | 6.04% | 17 | 1 | 2 | 20 |
| NLP | 大模型推理 `reasoning` | 689 | 7.18% | 9 | 7 | 4 | 20 |
| NLP | 大模型对齐 `alignment` | 542 | 5.65% | 12 | 3 | 5 | 20 |
| NLP | 长上下文建模 `context` | 376 | 3.92% | 18 | 0 | 2 | 20 |
| Agents | Agent 任务规划 `planning` | 488 | 5.08% | 19 | 1 | 0 | 20 |
| Agents | 多智能体协作 `collaboration` | 676 | 7.04% | 11 | 4 | 5 | 20 |
| Agents | Agent 工具调用 `tools` | 382 | 3.98% | 20 | 0 | 0 | 20 |
| Agents | Agent 记忆机制 `memory` | 299 | 3.11% | 19 | 1 | 0 | 20 |
| RL | 深度强化学习 `drl` | 637 | 6.64% | 12 | 4 | 4 | 20 |
| RL | 多智能体强化学习 `marl` | 442 | 4.60% | 14 | 1 | 5 | 20 |
| RL | 离线强化学习 `offline` | 318 | 3.31% | 19 | 0 | 1 | 20 |
| Learning | 知识蒸馏 `distill` | 542 | 5.65% | 14 | 2 | 4 | 20 |
| Learning | 模型压缩与量化 `compression` | 600 | 6.25% | 14 | 3 | 3 | 20 |
| Learning | 参数高效微调 `peft` | 567 | 5.91% | 11 | 5 | 4 | 20 |
| Learning | 联邦学习 `federated` | 590 | 6.15% | 12 | 4 | 4 | 20 |
| Learning | 持续学习 `continual` | 597 | 6.22% | 8 | 7 | 5 | 20 |
| Learning | 可解释人工智能 `xai` | 538 | 5.60% | 13 | 5 | 2 | 20 |
| Vision | 扩散模型 `diffusion` | 584 | 6.08% | 13 | 3 | 4 | 20 |
| Vision | 视觉语言模型 `vlm` | 674 | 7.02% | 11 | 7 | 2 | 20 |

| 父 Topic | Subtopic（中文） | subtopic_id | 池内论文 | Train 任务 | Val 任务 | Test 任务 | 任务合计 |
|---|---|---|---|---|---|---|---|
| 检索增强生成 | 检索策略 | `rag.retrieval` | 222 | 2 | 1 | 2 | 5 |
| 检索增强生成 | 文档重排序 | `rag.rerank` | 158 | 2 | 1 | 2 | 5 |
| 检索增强生成 | 知识融合 | `rag.fusion` | 194 | 5 | 0 | 0 | 5 |
| 检索增强生成 | 迭代检索 | `rag.iterative` | 120 | 5 | 0 | 0 | 5 |
| 大模型幻觉 | 幻觉检测 | `hallucination.detect` | 206 | 4 | 0 | 1 | 5 |
| 大模型幻觉 | 幻觉缓解 | `hallucination.mitigate` | 193 | 5 | 0 | 0 | 5 |
| 大模型幻觉 | 事实一致性 | `hallucination.consistency` | 209 | 3 | 1 | 1 | 5 |
| 大模型幻觉 | 知识溯源 | `hallucination.attribution` | 72 | 5 | 0 | 0 | 5 |
| 大模型推理 | 思维链推理 | `reasoning.cot` | 314 | 3 | 2 | 0 | 5 |
| 大模型推理 | 搜索式推理 | `reasoning.search` | 213 | 1 | 3 | 1 | 5 |
| 大模型推理 | 数学推理 | `reasoning.math` | 221 | 3 | 0 | 2 | 5 |
| 大模型推理 | 推理优化 | `reasoning.optimize` | 165 | 2 | 2 | 1 | 5 |
| 大模型对齐 | 人类反馈强化学习 | `alignment.rlhf` | 359 | 3 | 1 | 1 | 5 |
| 大模型对齐 | 偏好优化 | `alignment.preference` | 273 | 1 | 2 | 2 | 5 |
| 大模型对齐 | 安全对齐 | `alignment.safety` | 73 | 5 | 0 | 0 | 5 |
| 大模型对齐 | 奖励建模 | `alignment.reward` | 303 | 3 | 0 | 2 | 5 |
| 长上下文建模 | 长上下文注意力 | `context.attention` | 162 | 4 | 0 | 1 | 5 |
| 长上下文建模 | 上下文压缩 | `context.compression` | 42 | 5 | 0 | 0 | 5 |
| 长上下文建模 | 位置编码扩展 | `context.position` | 74 | 5 | 0 | 0 | 5 |
| 长上下文建模 | 长文本理解 | `context.understanding` | 141 | 4 | 0 | 1 | 5 |
| Agent 任务规划 | 任务分解 | `planning.decompose` | 167 | 4 | 1 | 0 | 5 |
| Agent 任务规划 | 规划搜索 | `planning.search` | 197 | 5 | 0 | 0 | 5 |
| Agent 任务规划 | 动态重规划 | `planning.replan` | 42 | 5 | 0 | 0 | 5 |
| Agent 任务规划 | 自我反思 | `planning.reflect` | 105 | 5 | 0 | 0 | 5 |
| 多智能体协作 | 任务分配 | `collaboration.allocation` | 140 | 3 | 1 | 1 | 5 |
| 多智能体协作 | 通信机制 | `collaboration.communication` | 287 | 2 | 3 | 0 | 5 |
| 多智能体协作 | 角色分工 | `collaboration.roles` | 192 | 3 | 0 | 2 | 5 |
| 多智能体协作 | 冲突消解 | `collaboration.conflict` | 224 | 3 | 0 | 2 | 5 |
| Agent 工具调用 | 工具选择 | `tools.select` | 84 | 5 | 0 | 0 | 5 |
| Agent 工具调用 | API 调用 | `tools.api` | 142 | 5 | 0 | 0 | 5 |
| Agent 工具调用 | 工具学习 | `tools.learn` | 66 | 5 | 0 | 0 | 5 |
| Agent 工具调用 | 调用可靠性 | `tools.reliability` | 191 | 5 | 0 | 0 | 5 |
| Agent 记忆机制 | 短期记忆 | `memory.short` | 66 | 5 | 0 | 0 | 5 |
| Agent 记忆机制 | 长期记忆 | `memory.long` | 161 | 4 | 1 | 0 | 5 |
| Agent 记忆机制 | 经验检索 | `memory.retrieve` | 76 | 5 | 0 | 0 | 5 |
| Agent 记忆机制 | 记忆更新 | `memory.update` | 87 | 5 | 0 | 0 | 5 |
| 深度强化学习 | 价值函数方法 | `drl.value` | 347 | 1 | 1 | 3 | 5 |
| 深度强化学习 | 策略梯度 | `drl.gradient` | 290 | 3 | 2 | 0 | 5 |
| 深度强化学习 | 探索机制 | `drl.explore` | 200 | 3 | 1 | 1 | 5 |
| 深度强化学习 | 经验回放 | `drl.replay` | 199 | 5 | 0 | 0 | 5 |
| 多智能体强化学习 | 协作学习 | `marl.cooperate` | 229 | 2 | 1 | 2 | 5 |
| 多智能体强化学习 | 信用分配 | `marl.credit` | 131 | 3 | 0 | 2 | 5 |
| 多智能体强化学习 | 通信学习 | `marl.communicate` | 62 | 5 | 0 | 0 | 5 |
| 多智能体强化学习 | 集中式训练 | `marl.central` | 159 | 4 | 0 | 1 | 5 |
| 离线强化学习 | 保守价值估计 | `offline.conservative` | 136 | 4 | 0 | 1 | 5 |
| 离线强化学习 | 分布外动作 | `offline.ood` | 97 | 5 | 0 | 0 | 5 |
| 离线强化学习 | 行为约束 | `offline.behavior` | 124 | 5 | 0 | 0 | 5 |
| 离线强化学习 | 离线到在线学习 | `offline.online` | 60 | 5 | 0 | 0 | 5 |
| 知识蒸馏 | Logit 蒸馏 | `distill.logit` | 178 | 4 | 0 | 1 | 5 |
| 知识蒸馏 | 特征蒸馏 | `distill.feature` | 89 | 5 | 0 | 0 | 5 |
| 知识蒸馏 | 自蒸馏 | `distill.self` | 177 | 2 | 2 | 1 | 5 |
| 知识蒸馏 | 大模型蒸馏 | `distill.llm` | 176 | 3 | 0 | 2 | 5 |
| 模型压缩与量化 | 模型剪枝 | `compression.prune` | 156 | 4 | 0 | 1 | 5 |
| 模型压缩与量化 | 训练后量化 | `compression.ptq` | 223 | 4 | 1 | 0 | 5 |
| 模型压缩与量化 | 量化感知训练 | `compression.qat` | 171 | 4 | 0 | 1 | 5 |
| 模型压缩与量化 | 低比特量化 | `compression.lowbit` | 228 | 2 | 2 | 1 | 5 |
| 参数高效微调 | LoRA | `peft.lora` | 230 | 2 | 2 | 1 | 5 |
| 参数高效微调 | Adapter | `peft.adapter` | 184 | 4 | 0 | 1 | 5 |
| 参数高效微调 | Prefix Tuning | `peft.prefix` | 103 | 2 | 2 | 1 | 5 |
| 参数高效微调 | Prompt Tuning | `peft.prompt` | 196 | 3 | 1 | 1 | 5 |
| 联邦学习 | 非独立同分布 | `federated.heterogeneous` | 219 | 2 | 0 | 3 | 5 |
| 联邦学习 | 隐私保护 | `federated.privacy` | 213 | 3 | 1 | 1 | 5 |
| 联邦学习 | 通信效率 | `federated.communication` | 211 | 3 | 2 | 0 | 5 |
| 联邦学习 | 个性化学习 | `federated.personalize` | 171 | 4 | 1 | 0 | 5 |
| 持续学习 | 灾难性遗忘 | `continual.forget` | 423 | 1 | 2 | 2 | 5 |
| 持续学习 | 经验回放 | `continual.replay` | 216 | 2 | 2 | 1 | 5 |
| 持续学习 | 正则化方法 | `continual.regularize` | 188 | 3 | 2 | 0 | 5 |
| 持续学习 | 增量学习 | `continual.incremental` | 278 | 2 | 1 | 2 | 5 |
| 可解释人工智能 | 特征归因 | `xai.attribution` | 184 | 3 | 2 | 0 | 5 |
| 可解释人工智能 | 反事实解释 | `xai.counterfactual` | 143 | 5 | 0 | 0 | 5 |
| 可解释人工智能 | 可解释模型 | `xai.interpretable` | 162 | 2 | 2 | 1 | 5 |
| 可解释人工智能 | 解释可靠性 | `xai.reliability` | 117 | 3 | 1 | 1 | 5 |
| 扩散模型 | 扩散采样优化 | `diffusion.sampling` | 157 | 4 | 1 | 0 | 5 |
| 扩散模型 | 条件生成 | `diffusion.conditional` | 193 | 2 | 0 | 3 | 5 |
| 扩散模型 | 潜空间扩散 | `diffusion.latent` | 190 | 3 | 2 | 0 | 5 |
| 扩散模型 | 可控生成 | `diffusion.control` | 165 | 4 | 0 | 1 | 5 |
| 视觉语言模型 | 跨模态对齐 | `vlm.align` | 155 | 2 | 3 | 0 | 5 |
| 视觉语言模型 | 视觉问答 | `vlm.vqa` | 229 | 3 | 1 | 1 | 5 |
| 视觉语言模型 | 多模态推理 | `vlm.reason` | 178 | 3 | 1 | 1 | 5 |
| 视觉语言模型 | 视觉语言幻觉 | `vlm.hallucinate` | 236 | 3 | 2 | 0 | 5 |

池内 928 篇具有多个一级主题，3,573 篇具有多个子主题。子主题论文计数含次要关联，一篇论文能否为具体指令提供证据还要查该任务的标注。[双语主题定义与边界](../configs/topics.json) · [子主题分布图](full/subtopics.png)

<a id="s2"></a>

## 2. 综述任务、样本构成与预算

| 划分 | 论文池 | 任务实际使用的不同论文 | 任务 | 候选位置 | 覆盖 Topic／Subtopic |
|---|---|---|---|---|---|
| train | 6699 | 4848 | 280 | 8400 | 20／80 |
| val | 1457 | 1059 | 60 | 1800 | 17／38 |
| test | 1444 | 1093 | 60 | 1800 | 17／42 |
| 正式版合计 | 9600 | 7000 | 400 | 12000 | 20／80 |

所有任务各有 30 篇不同候选。每条英文指令要求综述正文约 1,500 个英文词，引用 10–15 篇，最多选 15 篇，每组总结 5 篇。下表按落盘的任务与评估记录关联计数。

| 指令类型 | Train | Val | Test | Easy | Medium | Hard | 合计 |
|---|---|---|---|---|---|---|---|
| Overview | 54 | 16 | 10 | 25 | 39 | 16 | 80 |
| Taxonomy | 50 | 19 | 11 | 22 | 34 | 24 | 80 |
| Comparison | 52 | 12 | 16 | 21 | 34 | 25 | 80 |
| Problem-oriented | 73 | 3 | 4 | 14 | 44 | 22 | 80 |
| Comprehensive | 51 | 10 | 19 | 18 | 49 | 13 | 80 |

| 预设难度 | Train | Val | Test | 任务数 | 每任务正／难负／普负 | 正例位置 | 困难负例位置 | 普通负例位置 |
|---|---|---|---|---|---|---|---|---|
| Easy | 70 | 19 | 11 | 100 | 25／2／3 | 2500 | 200 | 300 |
| Medium | 139 | 29 | 32 | 200 | 20／6／4 | 4000 | 1200 | 800 |
| Hard | 71 | 12 | 17 | 100 | 15／12／3 | 1500 | 1200 | 300 |

正式任务合计为 8,000 个正例（66.67%）、2,600 个困难负例（21.67%）、1,400 个普通负例（11.67%）。下表按原始四级标签拆分，以免将难负、边缘相关混为一类。

| 任务内角色 | 等级 0 | 等级 1 | 等级 2 | 等级 3 |
|---|---|---|---|---|
| 正例 | 0 | 0 | 5543 | 2457 |
| 困难负例 | 1 | 2599 | 0 | 0 |
| 普通负例 | 1400 | 0 | 0 | 0 |

**预算状态。** 400 条任务的 `token_budget` 与 `budget_level` 均为 null，`budget_source` 均为 `pending_pilot_measurements`。候选输入估算是 30 篇标题与摘要按篇估算后求和，仅覆盖一份候选文本。实际工作流还会产生指令、重复读取、中间消息、工具结果和输出。

| 每任务候选文本估算 | Mean | Median | P90 | P95 | Max |
|---|---|---|---|---|---|
| candidate_input_token_estimate | 10,511.21 | 10,527.5 | 11,421.4 | 11,631.6 | 12,339 |

<a id="s3"></a>

## 3. 实际字段契约与可见性

以下类型以 JSONL 逻辑类型表达。所有列出的顶层键均出现在对应正式记录中，nullable 表示键可取 null。公开论文目录是完整论文记录的十字段投影。离线构建字段用于审计，评估专用字段用于打分，两者都不在推荐的 Agent 输入中。

### 论文记录 · processed/papers.jsonl 与 catalog

| 字段 | 类型 | 运行时目录 | 含义与生成方式 |
|---|---|---|---|
| `paper_id` | string | 可见 | 去掉尾部版本号的 arXiv ID。同一构建内的连接键，保持字符串类型。 |
| `title` | string | 可见 | 原始标题做 Unicode NFC 规范化，清理控制字符和空白。 |
| `abstract` | string | 可见 | 同样清洗的当前快照摘要，保留数学与 LaTeX 文本。 |
| `authors` | string 或 null | 可见 | 原始 authors 文本。本版论文目录按原文呈现作者顺序。 |
| `categories` | string[] | 可见 | 将原始 categories 按空白拆分，保留全部标签与顺序。 |
| `primary_category` | string | 可见 | categories 的第一项。粗筛时检查所有分类。 |
| `year` | integer | 可见 | versions 中 v1 的首次提交年份。 |
| `first_submit_date` | string，YYYY-MM-DD | 可见 | 将 v1.created 解析为日期。 |
| `latest_version_date` | string，YYYY-MM-DD | 可见 | 取所列版本 created 的最晚日期。 |
| `doi` | string 或 null | 可见 | 原始 DOI。去重另行规范化，输出保留来源值。 |
| `versions` | object[] | 仅构建 | 原始版本列表。每项 version 为字符串版本号，created 为原始日期时间字符串。 |
| `abstract_word_count` | integer | 仅构建 | 清洗后英文词正则的匹配次数，用于短摘要过滤和长度匹配。 |
| `abstract_token_count` | integer 或 null | 仅构建 | 预留实际 tokenizer 计数，本版所有记录均为 null。 |
| `abstract_token_estimate` | integer | 仅构建 | ceil(摘要字符数 / 4)，用于粗估输入规模。 |
| `is_survey` | boolean | 仅构建 | 标题匹配 survey、literature review 等综述表达的启发式标记。 |
| `topic_labels` | string[] | 仅构建 | 排序去重后的 proposed 子主题 ID 列表，可上溯父 Topic。 |
| `source_snapshot` | string | 仅构建 | 原始快照文件名，配合 Manifest 中的 SHA-256 确认版本。 |
| `raw_byte_offset` | integer | 仅构建 | 该篇原始 JSON 行在二进制快照中的起始字节。 |
| `classic_exception_reason` | string 或 null | 仅构建 | 配置中按论文 ID 记录的早期例外原因。本版全部为 null。 |
| `duplicate_group` | string | 仅构建 | DOI、规范化标题、摘要相似关系的传递重复组代表 ID。 |
| `sampling_subtopic` | string | 仅构建 | 该篇实际被哪个子主题采样队列选中。与多标签归属分开保存。 |
| `split` | string | 仅构建 | 分组后分配的 train、val 或 test，固化在正式池。 |

已检查所有论文的 versions 项只有 version、created 两个键。完整池中 DOI 缺失 8,926 篇，authors 缺失 0 篇。Parquet 中 year、词数、估算数和字节偏移为 int64。本批全空的 abstract_token_count 与 classic_exception_reason 物理类型均为 null，消费方应容许后续版本填值。

### 公开 Task · tasks/{split}_tasks.jsonl

| 字段 | 类型 | 含义与生成方式 |
|---|---|---|
| `task_id` | string | 由 [seed, subtopic_id, instruction_type] 稳定序列化并取 SHA-256 前 20 个十六进制字符。用于关联本版标签。 |
| `topic_id` | string | 来自主题配置的一级主题 ID。 |
| `subtopic_id` | string | 来自同一父主题的子主题 ID。 |
| `instruction` | string | 按子主题范围、研究问题、指令类型与统一要求生成的完整英文指令。 |
| `instruction_type` | 枚举字符串 | Overview、Taxonomy、Comparison、Problem-oriented、Comprehensive 五类之一。 |
| `focus_points` | string[] | 当前实现写入子主题英文名称和该类型的英文研究重点。 |
| `research_questions` | string[] | 子主题研究问题与指令类型研究问题。 |
| `candidate_paper_ids` | string[30] | 从同一划分抽取 30 个不同 ID，再用任务种子打乱次序。 |
| `requirements` | object | 以下九个公开约束键，贯穿指令执行。 |
| `token_budget` | 正整数或 null | 从预算配置复制，本版均为 null。 |
| `budget_level` | string 或 null | 从预算配置复制，本版均为 null。 |
| `budget_source` | string | 预算来源标识，本版为 pending_pilot_measurements。 |
| `candidate_input_token_estimate` | integer | 逐篇计算 ceil((标题字符数 + 摘要字符数) / 4) 后对 30 篇求和。 |

| requirements 子键 | 类型 | 本版取值 | 来源／含义 |
|---|---|---|---|
| `language` | string | en | 综述输出语言。 |
| `target_length` | integer | 1500 | 综述正文的目标长度。 |
| `target_length_unit` | string | words | 按英文词计数。 |
| `min_citations` | integer | 10 | 至少引用的相关论文数。 |
| `max_selected_papers` | integer | 15 | 最终筛选的论文上限。 |
| `summary_group_size` | integer | 5 | 每组总结的论文数。 |
| `require_comparison` | boolean | 随类型 | Comparison 与 Comprehensive 为 true，其他类型为 false。 |
| `require_limitations` | boolean | true | 要求说明局限。 |
| `require_evidence` | boolean | true | 要求事实以摘要为依据。 |

上述顶层字段与 requirements 均有独立的 JSON Schema，发布版校验禁止在这些对象中添加其他键。[公开任务 Schema](../schemas/task.json)

### 私有 Annotation · annotations/{split}.jsonl

| 字段 | 类型 | 含义与生成方式 |
|---|---|---|
| `task_id` | string | 与一条公开 Task 一一对应。 |
| `retrieval_difficulty` | 枚举字符串 | Easy、Medium、Hard，表示候选构成的预设难度。 |
| `positive_paper_ids` | string[] | 与该指令关联的等级 2、3 论文 ID。 |
| `hard_negative_ids` | string[] | 通过其他贡献信号且有主题或召回邻近证据的干扰论文 ID，可为等级 0 或 1。 |
| `easy_negative_ids` | string[] | 其余满足普通干扰规则的论文 ID，本版均为等级 0。 |
| `relevance_labels` | map<论文ID, integer> | 30 篇候选逐篇的 0、1、2、3 级弱标签。 |
| `relevance_label_sources` | map<论文ID, string> | 逐篇记录判定来源，本版统一为 automatic_abstract_rule。 |
| `reference_key_points` | object[] | 每个正例一项。paper_id（string）标识论文，abstract_quote（string）复制该正例的摘要证据句。 |
| `annotation_confidence` | string | 整条标注状态，本版固定为 provisional。 |
| `evidence` | map<论文ID, object> | 记录全部 30 篇候选的判定依据，正负两类记录结构如下。 |
| `rule_version` | string | 本版为 abstract-evidence-v1，结合配置哈希与构建提交定位实际规则。 |
| `evaluation_rubric` | object | 三个文本维度，取自通用事实要求、子主题问题及指令类型目标。 |

| 嵌套字段 | 类型 | 适用记录 | 含义与生成方式 |
|---|---|---|---|
| evidence[ID].grade | integer 0–3 | 全部 | 与 relevance_labels[ID] 相同。 |
| evidence[ID].evidence | string | 全部 | 正例取子主题支持句，负例取另一子主题的贡献句，均逐字摘自本篇摘要。 |
| evidence[ID].focus_evidence | string | 正例 | 匹配当前指令类型提示词的贡献句，可与 evidence 相同。 |
| evidence[ID].alternative | string | 负例 | 提供替代研究贡献证据的子主题 ID。 |
| evaluation_rubric.evidence | string | 每任务 | 通用的事实陈述可追溯要求。 |
| evaluation_rubric.coverage | string | 每任务 | 应覆盖的子主题研究问题。 |
| evaluation_rubric.synthesis | string | 每任务 | 指令类型要求的综合分析方式。 |

三组 ID 互斥且并集等于公开候选。evidence 的发布 Schema 允许附加子键，上表列出本版实际出现的键。所有标注字段仅供离线评估，包括预设难度和替代子主题。[标注 Schema](../schemas/annotation.json)

<a id="s4"></a>

## 4. 真实样例及其位置

选取三种难度、三个独立划分和三种指令类型，展示实际序列化记录。原始 Task 内保留 arXiv ID，以便直接验证接口。附录另列候选标题，读者可按标题定位。

| 难度／划分 | 任务键 | 指令类型与研究问题 | 示例论文原题 |
|---|---|---|---|
| Easy／train | `4fadb5b01f1ab0d38751` | Taxonomy · How do compression methods decide which information to retain? | In-context Autoencoder for Context Compression in a Large Language Model |
| Medium／test | `0f2fe78836886aae16c3` | Comprehensive · How do output distributions provide supervision for a student model? | Decoupled Knowledge Distillation |
| Hard／val | `c0a71bafac06047f9e18` | Comparison · How do agents learn cooperative policies from a joint objective? | Bridging Training and Execution via Dynamic Directed Graph-Based Communication in Cooperative Multi-Agent Systems |

[附录 A](#papers) 给出 3 条完整实验池论文记录。[附录 B](#examples) 给出三条完整 Task、全部候选标题目录与各自完整 Annotation。[附录 C](#all30) 按原候选顺序展示 Medium 任务全部 30 篇的标题、完整摘要和全部实验池元数据。这是供架构设计人员审阅的带标签文档，运行时输入目录见第 8 节。

<a id="s5"></a>

## 5. 分类、标注与抽查

**召回与主题排序。** 用完整分类和 v1 年份粗筛后，SQLite FTS5 的英文索引执行三路查询：父主题短语召回、父主题与子主题词同时匹配的 BM25、标题含子主题短语的召回。每个查询都按 BM25 排序，标题／摘要权重为 4／1。合并候选后批量编码论文标题与摘要，并编码主题英文名、描述、关键词和别名。4 个只读查询线程与 8 个词项匹配进程是本机实测选定的配置。[检索实现](../src/data_processing/retrieval.py) · [并行实测](performance.md)

**向量与判定。** 本地模型为 `sentence-transformers/all-MiniLM-L6-v2`，固定 revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`。模型配置 hidden_size 为 384，向量缓存中每条向量占 1,536 字节，即 384 个 float32。单个模型在 MPS 批量执行，批大小 48，最大输入长度 256。对带 attention mask 的隐藏表示做均值池化和 L2 归一化，再用点积得到余弦相似度。缓存键覆盖记录 ID、模型指纹和文本哈希。最终构建从缓存读取 50,028 条论文及查询向量。[模型锁定文件](../configs/model.json) · [编码实现](../src/data_processing/embedding.py)

融合排序为 `0.48 × 子主题余弦 + 0.18 × 父主题余弦 + 0.20 × min(1, K/4) + 0.14 × B/(10+B)`。K 为最多三个子主题词项命中数，加上标题命中子主题、摘要或标题命中父主题的两个指示量。B 取上下文 BM25 路的正向相关性分数，未进入该路取 0。父主题与子主题均有词项证据时关联标为 proposed，其余已保留关联标为 uncertain。分类与四级标签均未设置固定余弦阈值。分类文件的 confidence 是状态字符串，未做概率校准。[分类实现](../src/data_processing/classification.py)

**四级指令相关性。** 正例先通过 proposed、上下文、子主题证据与弃判规则。摘要必须出现父主题词项，需要有作者贡献句，并有与该指令类型相配的证据句。有直接子主题贡献句且标题也命中时给 3 分，其余满足条件时给 2 分。等级 1 表示能提供背景的非核心关联，0 表示规则未找到当前研究要求所需的证据。匹配依据来自本篇摘要。[证据边界配置](../configs/evidence.json) · [相关性实现](../src/data_processing/relevance.py)

**困难负例。** 在同一 split 和指令年份内，先找对当前指令类型有另一项研究贡献的论文。若目标父／子主题同时命中，或论文出现目标子主题提示词、歧义排除信号，则弃判。其余候选中，命中当前父主题的进入困难组并给 1 分。另一贡献属于相邻父主题且有当前目标的召回来源时也可进入困难组，给 0 分。其余合格候选进入普通组，给 0 分。采样时匹配正例的年份、摘要长度和主分类，并考虑复用次数、综述比例。现有困难负例的难度来自上述规则与构造配额，尚无真实检索器的逐题实测难度。[任务采样实现](../src/data_processing/tasks.py)

**LLM 与人工参与。** 初始主题及规则由人工定义。发布标签来自本地规则，Manifest 的标注模型和 Prompt 版本均为 null。已有 Codex 的定性抽查，未运行全量独立 LLM 评级，也未发布领域专家逐项确认的金标。

| 抽查对象 | 样本与发现 | 可支持的结论 |
|---|---|---|
| 先导指令相关性 | 12 个子主题分别抽正例、难负、普通负例，共 36 条。33 条支持核心／非核心方向，3 条存疑并已对相应论文－子主题组合弃判。 | 用于规则校正。无法从这组校准样本推算总体四级准确率。 |
| 全量主题分类 | 每个一级主题随机抽一个 proposed 关联。20 条中 14 条直接支持，2 条仅为背景，1 条不符，1 条更接近相邻主题，2 条边界不明。 | 反映词项命中的假阳性风险。未测分类全库召回率。 |
| 全量待审核队列 | 分类 240 条、任务相关性 240 条，保留标题、摘要及复核字段。 | 待审核样本数量与已审核数量分开。 |

例如 `2208.08942` 对 RAG 重排的余弦为 0.683，摘要研究独立搜索的重排。词面和向量相似均不足以确认其能回答 RAG 指令。[主题逐例复核](classification_audit.json) · [先导逐例复核](pilot_review.json)

<a id="s6"></a>

## 6. 评价数据可用性

| 设计问题 | 发布状态 | 可直接使用的证据／限制 |
|---|---|---|
| 有真实相关性标签吗？ | 有弱标签，人工金标未完成 | 12,000 个关联都有等级、来源及证据。可作弱监督检索指标的参考。四级真实准确率和标注者一致性未知。 |
| 单篇论文有参考知识点吗？ | 有任务条件下的摘录 | 每个正例在当前任务中有逐字摘要支持句与指令类型证据。论文主表未建立独立于任务的知识点清单，也没有逐篇人工参考总结。 |
| Task 有参考知识点吗？ | 有 8,000 条正例摘录 | reference_key_points 逐任务组织，每个正例一条。没有跨论文合并的主题大纲、覆盖全貌或标准综述。 |
| 有参考事实及其证据吗？ | 有来源证据，结构化事实金标未完成 | 可以核对摘录是否存在于指定论文摘要。负例摘录解释其替代研究方向。未建立独立的原子事实、反证、跨论文蕴含关系或全文核验结果。 |
| 有质量评价标准吗？ | 有任务级文字 rubric | 包括 evidence、coverage、synthesis 和公开的语言、篇幅、引用等约束。权重、数值评分锚点、评分模型及与人工评价的一致性尚未校准。 |
| 有 Agent 或 DQN 训练观测吗？ | 未完成 | 发布文件未提供强弱模型性能记录、实际输入输出 Token、响应时延、成本、动作轨迹、奖励、状态转移或预算惩罚。 |

检索离线评估可按 2／3 为正例计算 Precision@k、Recall@k，或保留 0–3 等级计算 nDCG，并记录标签来源。写作与校验可测试引用 ID 有效性、论文数、摘要证据对齐。需要测量策略收益时，应在这些任务上另外执行真实流程，独立记录执行质量和资源消耗。以上为建议的消费方式，当前报告没有测得这些 Agent 指标。

<a id="s7"></a>

## 7. 泄漏检查、采样偏差与已知局限

**论文隔离。** DOI 规范化、标题规范化、摘要连续五词片段的 Jaccard ≥ 0.80 用于并组。重复关系取传递闭包，再选代表与分层划分，最后仅在所属划分中生成任务。本次重新取公开目录与实际候选的 ID 交集，并对分组字段逐一比较。

| 划分对 | 目录 paper_id 交集 | 实际任务候选 ID 交集 | 实验池 duplicate_group 交集 |
|---|---|---|---|
| train × val | 0 | 0 | 0 |
| train × test | 0 | 0 | 0 |
| val × test | 0 | 0 | 0 |

**候选组合。** 对 400 个任务的 79,800 个无序任务对复算，76,858 对没有共同候选，2,942 对至少共享一篇，完全相同的组合有 0 对。最相近的一对共享 23 篇，并集 37 篇，最大 Jaccard = 23/37 = 0.622，低于构建失败线 0.85。划分内复用符合设计。字面重叠较低的改写、翻译和元数据缺失的重复仍可能漏检。

**构建范围也需要隔离。** 先导和正式实验池有 1,577 个共同论文 ID，两个版本有 30 个共同 task_id。后续存储和连接建议使用“构建版本、split、task_id”三元组。对 2026 留出库与正式池的语义近重复及版本穿越检查尚未作为独立时间实验完成。正式池有 681 篇最新版本日期晚于 2025 年底，评估历史时点只能使用届时可获得的文本。

**分布与原计划。** 规模、任务总配额和候选角色数量达到设计值。年份为软目标，以下按最终 9,600 篇比较。

| v1 年份段 | 目标比例 | 实际篇数 | 实际比例 | 相对目标篇数差 |
|---|---|---|---|---|
| 2019 及以前 | 10% | 625 | 6.51% | -335 |
| 2020—2022 | 30% | 2532 | 26.38% | -348 |
| 2023—2024 | 35% | 3699 | 38.53% | +339 |
| 2025 | 25% | 2744 | 28.58% | +344 |

计划覆盖 20 个一级主题、约 80 个子主题，全量覆盖数分别为 20 与 80。主题论文数从 Agent 记忆机制的 299 篇到大模型推理的 689 篇，子主题论文数从上下文压缩的 42 篇到灾难性遗忘的 423 篇。这些都是 proposed 论文数，指令类型要求和划分隔离会进一步压缩可采正例。初次全量尝试有 38 个任务缺样，扩展召回后剩 6 个，定向召回后剩 2 个。分层时将部分稀少证据优先分配到训练集，最终缺口为 0。

验证集缺少以下一级任务主题：长上下文建模、Agent 工具调用、离线强化学习。测试集缺少：Agent 任务规划、Agent 工具调用、Agent 记忆机制。覆盖三个划分的子主题仅 24 个。五种指令和三种难度的全量边际配额均衡，交叉分布仍有差异，例如 Comprehensive 中 Medium 为 49 个。跨主题、跨子主题的留出实验尚待另建。

正负组在单任务内的平均年份、摘要长度分别相差 0.36 年和 10.3 词（均为先取绝对差再跨任务平均）。仅用训练集主题与主分类先验，验证／测试的任务宏平均 AUC 为 0.544／0.545。弱标签可能带有词面匹配和难度构造偏差。公开候选顺序已打乱，候选顺序不提供判定依据。

**未完成或未知。** 未构造独立专家金标、标准综述与事实级标注集。发布时间精确边界、历史 v1 摘要和对全库的语义召回率未知。现有近重复检查覆盖规定的 DOI／标题／摘要规则。2026 泛化、强弱模型性能采样、真实执行预算校准和 DQN 调度实验均待后续阶段完成。[质量检查](../dataset/full/quality.json) · [抽查与局限](quality.md) · [发布复验](release_checks.json)

<a id="s8"></a>

## 8. 项目位置、配置与读取接口

路径均相对于本仓库根目录。正式实验固定使用 full。以 uv.lock、配置哈希、原始快照哈希及构建 Git 提交共同定位版本。

~~~text
项目根目录/
├── arxiv-metadata-oai-snapshot.json、arxiv.zip
├── README.md、pyproject.toml、uv.lock
├── configs/、schemas/、src/data_processing/、scripts/、tests/
├── logs/、reports/
└── dataset/
    ├── corpus.sqlite、ingestion.json、dataset_manifest.json
    ├── temporal_holdout/、cache/、models/、logs/、calibration/、smoke/
    ├── benchmark.json、cpu_benchmark.json
    ├── pilot/
    └── full/
        ├── tasks/、catalog/、annotations/
        ├── processed/、topics/、review/、.stages/
        ├── classification.jsonl、classification_stats.json、duplicate_groups.jsonl
        └── sampling_failures.json、quality.json、dataset_manifest.json
~~~

| 项目内位置 | 格式 | 用途／读者 |
|---|---|---|
| arxiv-metadata-oai-snapshot.json · arxiv.zip | 逐行 JSON／ZIP | 原始快照与对应压缩包。按原始字节偏移追溯论文。 |
| dataset/corpus.sqlite · ingestion.json | SQLite FTS5／JSON | 清洗记录、索引、偏移与错误表，另存扫描汇总。 |
| dataset/logs/ingestion_errors.jsonl · logs/ | JSONL／运行日志 | 异常行原因和阶段诊断。 |
| dataset/temporal_holdout/papers.jsonl | JSONL | 2026 年论文，单独保存。 |
| dataset/models/minilm/ · dataset/cache/ | 本地权重与 tokenizer、SQLite／JSON | 批量编码、向量缓存 vectors.sqlite 与召回缓存。 |
| dataset/full/processed/papers.{jsonl,parquet} | JSONL／Parquet | 完整实验池，含构建审计元数据。 |
| dataset/full/duplicate_groups.jsonl | JSONL | 召回全集的 paper_id 到 group_id 映射。 |
| dataset/full/classification.jsonl · topics/classification.parquet（同在 full 下） | JSONL／Parquet | 论文、父子主题、三类匹配分数、rank_score、词项命中、来源和建议状态。 |
| dataset/full/classification_stats.json | JSON | 召回、编码缓存与分类统计。 |
| dataset/full/tasks/{split}_tasks.jsonl | JSONL | 运行时公开任务，每行一条。 |
| dataset/full/catalog/{split}_papers.jsonl | JSONL | 运行时公开论文，每行一篇，同划分按字符串 ID 解析。 |
| dataset/full/annotations/{split}.jsonl | JSONL | 独立离线评分与证据，每行关联一个 task_id。 |
| dataset/full/review/{classification_sample,relevance_sample}.jsonl | JSONL | 待审核样本，含离线标签或分数。 |
| dataset/full/quality.json · sampling_failures.json · .stages/ | JSON | 质量门槛、采样失败原因和阶段检查点。正式版最终失败列表为空。 |
| dataset/dataset_manifest.json · dataset/{full,pilot}/dataset_manifest.json | JSON | 本地产物清单与哈希，发布时的轻量副本在 reports/manifests/。 |
| dataset/pilot/ · dataset/smoke/ · dataset/calibration/ | 独立目录 | 先导产物、真实切片冒烟数据、历史校准样本。 |
| dataset/benchmark.json · dataset/cpu_benchmark.json | JSON | 并发实测数据，解读见 reports/performance.md。 |
| configs/{pipeline,topics,evidence,instructions,model}.json | JSON | 参数、双语分类体系 1.3、证据规则、五类指令、模型来源与指纹。 |
| schemas/{task,annotation}.json | JSON Schema | 公开任务和私有标注的格式校验。论文可从 Parquet schema 和第 3 节获得字段契约。 |
| src/data_processing/ · scripts/ · tests/ | Python | 处理与 CLI、发布复核脚本、单元与小规模集成测试。 |
| reports/{full,pilot}/ · reports/quality.md · reports/classification_audit.json | Markdown／JSON／PNG | 构建实测统计、图表、定性审核与已知问题。 |

**关键配置。** 种子 42，输入批大小 8,000。学科白名单为 cs.AI、cs.LG、cs.CL、cs.MA、cs.CV、cs.NE、cs.IR、stat.ML、cs.RO、cs.GT。常规年份 2013—2025，2026 单独留出，经典例外映射为空。每路查询通常取 500 条，memory、planning、tools、peft 扩至 1,200。模型批大小 48，编码窗口 256。采样综述比例上限 0.15，每任务相当于最多 4 篇。Near-duplicate 阈值 0.80，任务组合 Jaccard 失败线 0.85。配置原文与构建签名可直接核对。[配置](../configs/pipeline.json) · [项目运行说明](../README.md)

### Agent 与 DQN 的数据接口

控制器先选择构建版本和 split，只将对应 tasks 与 catalog 暴露给执行系统。按候选 ID 原顺序联合读取完整标题与摘要，保持键为字符串。Retrieval Agent 从这 30 篇中筛选；Summary、Verification、Writing Agent 根据任务约束消费所选论文和执行阶段实际产物。评估进程在执行结束后用同版本、同划分的 task_id 读取 annotations。弱标签、预设难度、替代子主题、抽样标签与参考摘录不进入调度状态、提示词或在线选择逻辑。

下面是只读消费示例，可用项目的 uv 环境运行。它展示现有文件接口，不需要新增服务。

~~~python
import json
from pathlib import Path

root = Path("dataset/full")
split = "val"
with (root / f"catalog/{split}_papers.jsonl").open(encoding="utf-8") as stream:
    papers = {p["paper_id"]: p for p in map(json.loads, stream)}
with (root / f"tasks/{split}_tasks.jsonl").open(encoding="utf-8") as stream:
    task = json.loads(next(stream))
candidates = [papers[pid] for pid in task["candidate_paper_ids"]]
assert len(candidates) == len({p["paper_id"] for p in candidates}) == 30
~~~

可在开始时提供给调度器的观测包括指令类型、子主题、候选数、估算输入长度和公开 requirements。实际阶段进度、模型可用性、历史成功率、已耗预算、延迟与模型输出须由运行时记录。预算为 null 时应保留“未校准”的状态。用于正式评估的 Test 标注应与训练和模型选择分开，任何未来构造的 transition 都应能追溯到一条真实交互记录。

<a id="appendix"></a>

# 附录 · 可逐字段核对的真实样例

本附录保持 JSON 字段、ID、原始候选顺序与摘要文本。所有样例来自本次已核验的 full 构建。

<a id="papers"></a>

## 附录 A · 三条完整论文记录

### In-context Autoencoder for Context Compression in a Large Language Model

首次提交于 2023 年，划分为 train，论文 ID 为 `2307.06945`。

~~~json
{
  "paper_id": "2307.06945",
  "title": "In-context Autoencoder for Context Compression in a Large Language Model",
  "abstract": "We propose the In-context Autoencoder (ICAE), leveraging the power of a large language model (LLM) to compress a long context into short compact memory slots that can be directly conditioned on by the LLM for various purposes. ICAE is first pretrained using both autoencoding and language modeling objectives on massive text data, enabling it to generate memory slots that accurately and comprehensively represent the original context. Then, it is fine-tuned on instruction data for producing desirable responses to various prompts. Experiments demonstrate that our lightweight ICAE, introducing about 1% additional parameters, effectively achieves $4\\times$ context compression based on Llama, offering advantages in both improved latency and GPU memory cost during inference, and showing an interesting insight in memorization as well as potential for scalability. These promising results imply a novel perspective on the connection between working memory in cognitive science and representation learning in LLMs, revealing ICAE's significant implications in addressing the long context problem and suggesting further research in LLM context management. Our data, code and models are available at https://github.com/getao/icae.",
  "authors": "Tao Ge, Jing Hu, Lei Wang, Xun Wang, Si-Qing Chen, Furu Wei",
  "categories": [
    "cs.CL",
    "cs.AI",
    "cs.LG"
  ],
  "primary_category": "cs.CL",
  "year": 2023,
  "first_submit_date": "2023-07-13",
  "latest_version_date": "2024-05-08",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 13 Jul 2023 17:59:21 GMT"
    },
    {
      "version": "v2",
      "created": "Mon, 2 Oct 2023 22:38:42 GMT"
    },
    {
      "version": "v3",
      "created": "Mon, 18 Mar 2024 00:45:48 GMT"
    },
    {
      "version": "v4",
      "created": "Wed, 8 May 2024 18:16:09 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 175,
  "abstract_token_count": null,
  "abstract_token_estimate": 308,
  "is_survey": false,
  "topic_labels": [
    "context.compression",
    "memory.short"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3249234720,
  "classic_exception_reason": null,
  "duplicate_group": "2307.06945",
  "sampling_subtopic": "context.compression",
  "split": "train"
}
~~~

### Decoupled Knowledge Distillation

首次提交于 2022 年，划分为 test，论文 ID 为 `2203.08679`。

~~~json
{
  "paper_id": "2203.08679",
  "title": "Decoupled Knowledge Distillation",
  "abstract": "State-of-the-art distillation methods are mainly based on distilling deep features from intermediate layers, while the significance of logit distillation is greatly overlooked. To provide a novel viewpoint to study logit distillation, we reformulate the classical KD loss into two parts, i.e., target class knowledge distillation (TCKD) and non-target class knowledge distillation (NCKD). We empirically investigate and prove the effects of the two parts: TCKD transfers knowledge concerning the \"difficulty\" of training samples, while NCKD is the prominent reason why logit distillation works. More importantly, we reveal that the classical KD loss is a coupled formulation, which (1) suppresses the effectiveness of NCKD and (2) limits the flexibility to balance these two parts. To address these issues, we present Decoupled Knowledge Distillation (DKD), enabling TCKD and NCKD to play their roles more efficiently and flexibly. Compared with complex feature-based methods, our DKD achieves comparable or even better results and has better training efficiency on CIFAR-100, ImageNet, and MS-COCO datasets for image classification and object detection tasks. This paper proves the great potential of logit distillation, and we hope it will be helpful for future research. The code is available at https://github.com/megvii-research/mdistiller.",
  "authors": "Borui Zhao, Quan Cui, Renjie Song, Yiyu Qiu, Jiajun Liang",
  "categories": [
    "cs.CV",
    "cs.AI"
  ],
  "primary_category": "cs.CV",
  "year": 2022,
  "first_submit_date": "2022-03-16",
  "latest_version_date": "2022-07-12",
  "versions": [
    {
      "version": "v1",
      "created": "Wed, 16 Mar 2022 15:07:47 GMT"
    },
    {
      "version": "v2",
      "created": "Tue, 12 Jul 2022 07:42:40 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 193,
  "abstract_token_count": null,
  "abstract_token_estimate": 337,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2771412874,
  "classic_exception_reason": null,
  "duplicate_group": "2203.08679",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Bridging Training and Execution via Dynamic Directed Graph-Based Communication in Cooperative Multi-Agent Systems

首次提交于 2024 年，划分为 val，论文 ID 为 `2408.07397`。

~~~json
{
  "paper_id": "2408.07397",
  "title": "Bridging Training and Execution via Dynamic Directed Graph-Based Communication in Cooperative Multi-Agent Systems",
  "abstract": "Multi-agent systems must learn to communicate and understand interactions between agents to achieve cooperative goals in partially observed tasks. However, existing approaches lack a dynamic directed communication mechanism and rely on global states, thus diminishing the role of communication in centralized training. Thus, we propose the Transformer-based graph coarsening network (TGCNet), a novel multi-agent reinforcement learning (MARL) algorithm. TGCNet learns the topological structure of a dynamic directed graph to represent the communication policy and integrates graph coarsening networks to approximate the representation of global state during training. It also utilizes the Transformer decoder for feature extraction during execution. Experiments on multiple cooperative MARL benchmarks demonstrate state-of-the-art performance compared to popular MARL algorithms. Further ablation studies validate the effectiveness of our dynamic directed graph communication mechanism and graph coarsening networks.",
  "authors": "Zhuohui Zhang, Bin He, Bin Cheng, Gang Li",
  "categories": [
    "cs.MA"
  ],
  "primary_category": "cs.MA",
  "year": 2024,
  "first_submit_date": "2024-08-14",
  "latest_version_date": "2025-02-25",
  "versions": [
    {
      "version": "v1",
      "created": "Wed, 14 Aug 2024 09:16:42 GMT"
    },
    {
      "version": "v2",
      "created": "Sun, 22 Dec 2024 06:50:02 GMT"
    },
    {
      "version": "v3",
      "created": "Tue, 25 Feb 2025 23:15:57 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 129,
  "abstract_token_count": null,
  "abstract_token_estimate": 254,
  "is_survey": false,
  "topic_labels": [
    "marl.central",
    "marl.cooperate"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3726264276,
  "classic_exception_reason": null,
  "duplicate_group": "2408.07397",
  "sampling_subtopic": "marl.cooperate",
  "split": "val"
}
~~~

<a id="examples"></a>

## 附录 B · 三种难度的完整 Task 与对应 Annotation

### Easy · context.compression · train

How do compression methods decide which information to retain?

**公开 Task 原记录**

~~~json
{
  "topic_id": "context",
  "subtopic_id": "context.compression",
  "instruction": "Write a literature review in English on Context compression within Long-context modeling. Cover papers first submitted from 2017 through 2025. Classify the approaches by how they work. Explain the basis for each category and discuss at least one case that could span categories. Address the following questions. How do compression methods decide which information to retain? Which mechanisms distinguish the approaches, and where might one study fit more than one category? Use sections on classification criteria, method families and representative studies, and boundary cases. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.",
  "instruction_type": "Taxonomy",
  "focus_points": [
    "Context compression",
    "Classify the approaches by how they work. Explain the basis for each category and discuss at least one case that could span categories."
  ],
  "research_questions": [
    "How do compression methods decide which information to retain?",
    "Which mechanisms distinguish the approaches, and where might one study fit more than one category?"
  ],
  "requirements": {
    "language": "en",
    "target_length": 1500,
    "target_length_unit": "words",
    "min_citations": 10,
    "max_selected_papers": 15,
    "summary_group_size": 5,
    "require_comparison": false,
    "require_limitations": true,
    "require_evidence": true
  },
  "task_id": "4fadb5b01f1ab0d38751",
  "candidate_paper_ids": [
    "2504.08719",
    "2410.19732",
    "2502.14317",
    "2507.16577",
    "2509.19228",
    "2401.03462",
    "2504.08934",
    "2305.16582",
    "2410.11786",
    "2412.17483",
    "2404.07979",
    "2412.10319",
    "2503.13299",
    "2509.15763",
    "2407.01527",
    "2407.02490",
    "2504.16786",
    "2501.12959",
    "2505.00019",
    "2501.16214",
    "2408.10497",
    "2505.18092",
    "2412.20227",
    "2507.11942",
    "2307.06945",
    "2409.19272",
    "2502.15957",
    "2503.01141",
    "2508.17892",
    "2410.19318"
  ],
  "token_budget": null,
  "budget_level": null,
  "budget_source": "pending_pilot_measurements",
  "candidate_input_token_estimate": 10499
}
~~~

**候选标题索引**　保持原任务排序，可用 ID 与下方私有标注逐项连接。

| paper_id | 论文原题 | v1 年份 |
|---|---|---|
| 2504.08719 | SWAN-GPT: An Efficient and Scalable Approach for Long-Context Language Modeling | 2025 |
| 2410.19732 | Rethinking Visual Dependency in Long-Context Reasoning for Large Vision-Language Models | 2024 |
| 2502.14317 | ParallelComp: Parallel Long-Context Compressor for Length Extrapolation | 2025 |
| 2507.16577 | Scaling Linear Attention with Sparse State Expansion | 2025 |
| 2509.19228 | CompLLM: Compression for Long Context Q&A | 2025 |
| 2401.03462 | Long Context Compression with Activation Beacon | 2024 |
| 2504.08934 | Long Context In-Context Compression by Getting to the Gist of Gisting | 2025 |
| 2305.16582 | Beyond Chain-of-Thought, Effective Graph-of-Thought Reasoning in Language Models | 2023 |
| 2410.11786 | Selection-p: Self-Supervised Task-Agnostic Prompt Compression for Faithfulness and Transferability | 2024 |
| 2412.17483 | A Silver Bullet or a Compromise for Full Attention? A Comprehensive Study of Gist Token-based Context Compression | 2024 |
| 2404.07979 | LLoCO: Learning Long Contexts Offline | 2024 |
| 2412.10319 | SCBench: A KV Cache-Centric Analysis of Long-Context Methods | 2024 |
| 2503.13299 | A Survey on Transformer Context Extension: Approaches and Evaluation | 2025 |
| 2509.15763 | UniGist: Towards General and Hardware-aligned Sequence-level Long Context Compression | 2025 |
| 2407.01527 | KV Cache Compression, But What Must We Give in Return? A Comprehensive Benchmark of Long Context Capable Approaches | 2024 |
| 2407.02490 | MInference 1.0: Accelerating Pre-filling for Long-Context LLMs via Dynamic Sparse Attention | 2024 |
| 2504.16786 | MOOSComp: Improving Lightweight Long-Context Compressor via Mitigating Over-Smoothing and Incorporating Outlier Scores | 2025 |
| 2501.12959 | Efficient Prompt Compression with Evaluator Heads for Long-Context Transformer Inference | 2025 |
| 2505.00019 | An Empirical Study on Prompt Compression for Large Language Models | 2025 |
| 2501.16214 | Provence: efficient and robust context pruning for retrieval-augmented generation | 2025 |
| 2408.10497 | QUITO-X: A New Perspective on Context Compression from the Information Bottleneck Theory | 2024 |
| 2505.18092 | QwenLong-CPRS: Towards $\infty$-LLMs with Dynamic Context Optimization | 2025 |
| 2412.20227 | LLM Reasoning Engine: Specialized Training for Enhanced Mathematical Reasoning | 2024 |
| 2507.11942 | DAC: A Dynamic Attention-aware Approach for Task-Agnostic Prompt Compression | 2025 |
| 2307.06945 | In-context Autoencoder for Context Compression in a Large Language Model | 2023 |
| 2409.19272 | Perception Compressor: A Training-Free Prompt Compression Framework in Long Context Scenarios | 2024 |
| 2502.15957 | R$^3$Mem: Bridging Memory Retention and Retrieval via Reversible Compression | 2025 |
| 2503.01141 | How Well do LLMs Compress Their Own Chain-of-Thought? A Token Complexity Approach | 2025 |
| 2508.17892 | ILRe: Intermediate Layer Retrieval for Context Compression in Causal Language Models | 2025 |
| 2410.19318 | Two are better than one: Context window extension with multi-grained self-injection | 2024 |

**私有 Annotation 原记录**

~~~json
{
  "task_id": "4fadb5b01f1ab0d38751",
  "retrieval_difficulty": "Easy",
  "positive_paper_ids": [
    "2307.06945",
    "2410.19732",
    "2504.16786",
    "2407.01527",
    "2501.16214",
    "2412.17483",
    "2412.10319",
    "2509.15763",
    "2409.19272",
    "2505.18092",
    "2501.12959",
    "2408.10497",
    "2507.11942",
    "2508.17892",
    "2410.11786",
    "2502.14317",
    "2505.00019",
    "2410.19318",
    "2504.08934",
    "2502.15957",
    "2503.13299",
    "2401.03462",
    "2507.16577",
    "2509.19228",
    "2404.07979"
  ],
  "hard_negative_ids": [
    "2504.08719",
    "2407.02490"
  ],
  "easy_negative_ids": [
    "2503.01141",
    "2305.16582",
    "2412.20227"
  ],
  "relevance_labels": {
    "2504.08719": 1,
    "2410.19732": 2,
    "2502.14317": 2,
    "2507.16577": 2,
    "2509.19228": 2,
    "2401.03462": 2,
    "2504.08934": 3,
    "2305.16582": 0,
    "2410.11786": 3,
    "2412.17483": 3,
    "2404.07979": 2,
    "2412.10319": 2,
    "2503.13299": 2,
    "2509.15763": 3,
    "2407.01527": 2,
    "2407.02490": 1,
    "2504.16786": 2,
    "2501.12959": 3,
    "2505.00019": 3,
    "2501.16214": 3,
    "2408.10497": 3,
    "2505.18092": 2,
    "2412.20227": 0,
    "2507.11942": 3,
    "2307.06945": 3,
    "2409.19272": 3,
    "2502.15957": 2,
    "2503.01141": 0,
    "2508.17892": 3,
    "2410.19318": 2
  },
  "relevance_label_sources": {
    "2504.08719": "automatic_abstract_rule",
    "2410.19732": "automatic_abstract_rule",
    "2502.14317": "automatic_abstract_rule",
    "2507.16577": "automatic_abstract_rule",
    "2509.19228": "automatic_abstract_rule",
    "2401.03462": "automatic_abstract_rule",
    "2504.08934": "automatic_abstract_rule",
    "2305.16582": "automatic_abstract_rule",
    "2410.11786": "automatic_abstract_rule",
    "2412.17483": "automatic_abstract_rule",
    "2404.07979": "automatic_abstract_rule",
    "2412.10319": "automatic_abstract_rule",
    "2503.13299": "automatic_abstract_rule",
    "2509.15763": "automatic_abstract_rule",
    "2407.01527": "automatic_abstract_rule",
    "2407.02490": "automatic_abstract_rule",
    "2504.16786": "automatic_abstract_rule",
    "2501.12959": "automatic_abstract_rule",
    "2505.00019": "automatic_abstract_rule",
    "2501.16214": "automatic_abstract_rule",
    "2408.10497": "automatic_abstract_rule",
    "2505.18092": "automatic_abstract_rule",
    "2412.20227": "automatic_abstract_rule",
    "2507.11942": "automatic_abstract_rule",
    "2307.06945": "automatic_abstract_rule",
    "2409.19272": "automatic_abstract_rule",
    "2502.15957": "automatic_abstract_rule",
    "2503.01141": "automatic_abstract_rule",
    "2508.17892": "automatic_abstract_rule",
    "2410.19318": "automatic_abstract_rule"
  },
  "reference_key_points": [
    {
      "paper_id": "2307.06945",
      "abstract_quote": "Experiments demonstrate that our lightweight ICAE, introducing about 1% additional parameters, effectively achieves $4\\times$ context compression based on Llama, offering advantages in both improved latency and GPU memory cost during inference, and showing an interesting insight in memorization as well as potential for scalability."
    },
    {
      "paper_id": "2410.19732",
      "abstract_quote": "To address this issue, we propose a novel training-free context pruning method that selectively removes less critical textual information."
    },
    {
      "paper_id": "2504.16786",
      "abstract_quote": "To address these challenges, we propose MOOSComp, a token-classification-based long-context compression method that enhances the performance of a BERT-based compressor by mitigating the over-smoothing problem and incorporating outlier scores."
    },
    {
      "paper_id": "2407.01527",
      "abstract_quote": "However, transformer-based LLMs face significant challenges with long context input due to the growing size of the KV cache and the intrinsic complexity of attending to extended inputs; where multiple schools of efficiency-driven approaches - such as KV cache quantization, token dropping, prompt compression, linear-time sequence models, and hybrid architectures - have been proposed to produce efficient yet long context-capable models."
    },
    {
      "paper_id": "2501.16214",
      "abstract_quote": "Existing context pruning approaches are however limited, and do not provide a universal model that would be both efficient and robust in a wide range of scenarios, e.g., when contexts contain a variable amount of relevant information or vary in length, or when evaluated on various domains."
    },
    {
      "paper_id": "2412.17483",
      "abstract_quote": "In this work, we provide a thorough investigation of gist-based context compression methods to improve long-context processing in large language models."
    },
    {
      "paper_id": "2412.10319",
      "abstract_quote": "With it, we provide an extensive KV cache-centric analysis of eight categories long-context solutions, including Gated Linear RNNs, Mamba-Attention hybrids, and efficient methods such as sparse attention, KV cache dropping, quantization, retrieval, loading, and prompt compression."
    },
    {
      "paper_id": "2509.15763",
      "abstract_quote": "To address this, we introduce UniGist, a sequence-level long-context compression framework that efficiently preserves context information by replacing raw tokens with special compression tokens (gists) in a fine-grained manner."
    },
    {
      "paper_id": "2409.19272",
      "abstract_quote": "To address these challenges, we present Perception Compressor, a training-free prompt compression framework."
    },
    {
      "paper_id": "2505.18092",
      "abstract_quote": "This technical report presents QwenLong-CPRS, a context compression framework designed for explicit long-context optimization, addressing prohibitive computation overhead during the prefill stage and the \"lost in the middle\" performance degradation of large language models (LLMs) during long sequence processing."
    },
    {
      "paper_id": "2501.12959",
      "abstract_quote": "To address this challenge, we propose an efficient, training-free prompt compression method that retains key information within compressed prompts."
    },
    {
      "paper_id": "2408.10497",
      "abstract_quote": "In this study, we introduce information bottleneck theory (IB) to model the problem, offering a novel perspective that thoroughly addresses the essential properties required for context compression."
    },
    {
      "paper_id": "2507.11942",
      "abstract_quote": "Motivated by these challenges, we propose a dynamic attention-aware approach for task-agnostic prompt compression (DAC)."
    },
    {
      "paper_id": "2508.17892",
      "abstract_quote": "To mitigate these issues, we introduce a novel context compression pipeline, called Intermediate Layer Retrieval (ILRe), which determines one intermediate decoder layer offline, encodes context by streaming chunked prefill only up to that layer, and recalls tokens by the attention scores between the input query and full key cache in that specified layer."
    },
    {
      "paper_id": "2410.11786",
      "abstract_quote": "To mitigate the additional computational and financial costs associated with in-context learning, several prompt compression methods have been proposed to compress the in-context learning prompts."
    },
    {
      "paper_id": "2502.14317",
      "abstract_quote": "In this work, we propose ParallelComp, a parallel long-context compression method that effectively overcomes the memory bottleneck, enabling 8B-parameter LLMs to extrapolate from 8K to 128K tokens on a single A100 80GB GPU in a training-free setting."
    },
    {
      "paper_id": "2505.00019",
      "abstract_quote": "To address this issue, we study six prompt compression methods for LLMs, aiming to reduce prompt length while maintaining LLM response quality."
    },
    {
      "paper_id": "2410.19318",
      "abstract_quote": "To alleviate this issue, we propose SharedLLM, a novel approach grounded in the design philosophy of multi-grained context compression and query-aware information retrieval."
    },
    {
      "paper_id": "2504.08934",
      "abstract_quote": "Gisting, an in-context compression method with no architectural modification to the decoder transformer, is a promising approach due to its simplicity and compatibility with existing frameworks."
    },
    {
      "paper_id": "2502.15957",
      "abstract_quote": "In this paper, we propose R$^3$Mem, a memory network that optimizes both information Retention and Retrieval through Reversible context compression."
    },
    {
      "paper_id": "2503.13299",
      "abstract_quote": "Then systematically review the approaches related to long context and propose our taxonomy categorizing them into four main types: positional encoding, context compression, retrieval augmented, and attention pattern."
    },
    {
      "paper_id": "2401.03462",
      "abstract_quote": "Long context compression is a critical research problem due to its significance in reducing the high computational and memory costs associated with LLMs."
    },
    {
      "paper_id": "2507.16577",
      "abstract_quote": "To address this limitation and achieve more effective context compression, we propose two key innovations."
    },
    {
      "paper_id": "2509.19228",
      "abstract_quote": "While soft context compression methods, which map input text to smaller latent representations, have shown promise, their real-world adoption is limited."
    },
    {
      "paper_id": "2404.07979",
      "abstract_quote": "We propose LLoCO, a novel approach to address this problem by learning contexts offline through context compression and in-domain parameter-efficient finetuning with LoRA."
    }
  ],
  "evidence": {
    "2307.06945": {
      "grade": 3,
      "evidence": "Experiments demonstrate that our lightweight ICAE, introducing about 1% additional parameters, effectively achieves $4\\times$ context compression based on Llama, offering advantages in both improved latency and GPU memory cost during inference, and showing an interesting insight in memorization as well as potential for scalability.",
      "focus_evidence": "We propose the In-context Autoencoder (ICAE), leveraging the power of a large language model (LLM) to compress a long context into short compact memory slots that can be directly conditioned on by the LLM for various purposes."
    },
    "2410.19732": {
      "grade": 2,
      "evidence": "To address this issue, we propose a novel training-free context pruning method that selectively removes less critical textual information.",
      "focus_evidence": "To address this issue, we propose a novel training-free context pruning method that selectively removes less critical textual information."
    },
    "2504.16786": {
      "grade": 2,
      "evidence": "To address these challenges, we propose MOOSComp, a token-classification-based long-context compression method that enhances the performance of a BERT-based compressor by mitigating the over-smoothing problem and incorporating outlier scores.",
      "focus_evidence": "To address these challenges, we propose MOOSComp, a token-classification-based long-context compression method that enhances the performance of a BERT-based compressor by mitigating the over-smoothing problem and incorporating outlier scores."
    },
    "2407.01527": {
      "grade": 2,
      "evidence": "However, transformer-based LLMs face significant challenges with long context input due to the growing size of the KV cache and the intrinsic complexity of attending to extended inputs; where multiple schools of efficiency-driven approaches - such as KV cache quantization, token dropping, prompt compression, linear-time sequence models, and hybrid architectures - have been proposed to produce efficient yet long context-capable models.",
      "focus_evidence": "However, transformer-based LLMs face significant challenges with long context input due to the growing size of the KV cache and the intrinsic complexity of attending to extended inputs; where multiple schools of efficiency-driven approaches - such as KV cache quantization, token dropping, prompt compression, linear-time sequence models, and hybrid architectures - have been proposed to produce efficient yet long context-capable models."
    },
    "2501.16214": {
      "grade": 3,
      "evidence": "Existing context pruning approaches are however limited, and do not provide a universal model that would be both efficient and robust in a wide range of scenarios, e.g., when contexts contain a variable amount of relevant information or vary in length, or when evaluated on various domains.",
      "focus_evidence": "Existing context pruning approaches are however limited, and do not provide a universal model that would be both efficient and robust in a wide range of scenarios, e.g., when contexts contain a variable amount of relevant information or vary in length, or when evaluated on various domains."
    },
    "2412.17483": {
      "grade": 3,
      "evidence": "In this work, we provide a thorough investigation of gist-based context compression methods to improve long-context processing in large language models.",
      "focus_evidence": "In this work, we provide a thorough investigation of gist-based context compression methods to improve long-context processing in large language models."
    },
    "2412.10319": {
      "grade": 2,
      "evidence": "With it, we provide an extensive KV cache-centric analysis of eight categories long-context solutions, including Gated Linear RNNs, Mamba-Attention hybrids, and efficient methods such as sparse attention, KV cache dropping, quantization, retrieval, loading, and prompt compression.",
      "focus_evidence": "To address this gap, we introduce SCBench(SharedContextBench), a comprehensive benchmark for evaluating long-context methods from a KV cachecentric perspective: 1) KV cache generation, 2) KV cache compression, 3) KV cache retrieval, 4) KV cache loading."
    },
    "2509.15763": {
      "grade": 3,
      "evidence": "To address this, we introduce UniGist, a sequence-level long-context compression framework that efficiently preserves context information by replacing raw tokens with special compression tokens (gists) in a fine-grained manner.",
      "focus_evidence": "To address this, we introduce UniGist, a sequence-level long-context compression framework that efficiently preserves context information by replacing raw tokens with special compression tokens (gists) in a fine-grained manner."
    },
    "2409.19272": {
      "grade": 3,
      "evidence": "To address these challenges, we present Perception Compressor, a training-free prompt compression framework.",
      "focus_evidence": "Large language models (LLMs) demonstrate exceptional capabilities in various scenarios."
    },
    "2505.18092": {
      "grade": 2,
      "evidence": "This technical report presents QwenLong-CPRS, a context compression framework designed for explicit long-context optimization, addressing prohibitive computation overhead during the prefill stage and the \"lost in the middle\" performance degradation of large language models (LLMs) during long sequence processing.",
      "focus_evidence": "This technical report presents QwenLong-CPRS, a context compression framework designed for explicit long-context optimization, addressing prohibitive computation overhead during the prefill stage and the \"lost in the middle\" performance degradation of large language models (LLMs) during long sequence processing."
    },
    "2501.12959": {
      "grade": 3,
      "evidence": "To address this challenge, we propose an efficient, training-free prompt compression method that retains key information within compressed prompts.",
      "focus_evidence": "To address this challenge, we propose an efficient, training-free prompt compression method that retains key information within compressed prompts."
    },
    "2408.10497": {
      "grade": 3,
      "evidence": "In this study, we introduce information bottleneck theory (IB) to model the problem, offering a novel perspective that thoroughly addresses the essential properties required for context compression.",
      "focus_evidence": "In this study, we introduce information bottleneck theory (IB) to model the problem, offering a novel perspective that thoroughly addresses the essential properties required for context compression."
    },
    "2507.11942": {
      "grade": 3,
      "evidence": "Motivated by these challenges, we propose a dynamic attention-aware approach for task-agnostic prompt compression (DAC).",
      "focus_evidence": "Motivated by these challenges, we propose a dynamic attention-aware approach for task-agnostic prompt compression (DAC)."
    },
    "2508.17892": {
      "grade": 3,
      "evidence": "To mitigate these issues, we introduce a novel context compression pipeline, called Intermediate Layer Retrieval (ILRe), which determines one intermediate decoder layer offline, encodes context by streaming chunked prefill only up to that layer, and recalls tokens by the attention scores between the input query and full key cache in that specified layer.",
      "focus_evidence": "Large Language Models (LLMs) have demonstrated success across many benchmarks."
    },
    "2410.11786": {
      "grade": 3,
      "evidence": "To mitigate the additional computational and financial costs associated with in-context learning, several prompt compression methods have been proposed to compress the in-context learning prompts.",
      "focus_evidence": "Large Language Models (LLMs) have demonstrated impressive capabilities in a wide range of natural language processing tasks when leveraging in-context learning."
    },
    "2502.14317": {
      "grade": 2,
      "evidence": "In this work, we propose ParallelComp, a parallel long-context compression method that effectively overcomes the memory bottleneck, enabling 8B-parameter LLMs to extrapolate from 8K to 128K tokens on a single A100 80GB GPU in a training-free setting.",
      "focus_evidence": "In this work, we propose ParallelComp, a parallel long-context compression method that effectively overcomes the memory bottleneck, enabling 8B-parameter LLMs to extrapolate from 8K to 128K tokens on a single A100 80GB GPU in a training-free setting."
    },
    "2505.00019": {
      "grade": 3,
      "evidence": "To address this issue, we study six prompt compression methods for LLMs, aiming to reduce prompt length while maintaining LLM response quality.",
      "focus_evidence": "To address this issue, we study six prompt compression methods for LLMs, aiming to reduce prompt length while maintaining LLM response quality."
    },
    "2410.19318": {
      "grade": 2,
      "evidence": "To alleviate this issue, we propose SharedLLM, a novel approach grounded in the design philosophy of multi-grained context compression and query-aware information retrieval.",
      "focus_evidence": "To alleviate this issue, we propose SharedLLM, a novel approach grounded in the design philosophy of multi-grained context compression and query-aware information retrieval."
    },
    "2504.08934": {
      "grade": 3,
      "evidence": "Gisting, an in-context compression method with no architectural modification to the decoder transformer, is a promising approach due to its simplicity and compatibility with existing frameworks.",
      "focus_evidence": "Gisting, an in-context compression method with no architectural modification to the decoder transformer, is a promising approach due to its simplicity and compatibility with existing frameworks."
    },
    "2502.15957": {
      "grade": 2,
      "evidence": "In this paper, we propose R$^3$Mem, a memory network that optimizes both information Retention and Retrieval through Reversible context compression.",
      "focus_evidence": "Existing solutions face trade-offs: explicit memory designs based on external storage require complex management and incur storage overhead, while implicit memory designs that store information via parameters struggle with reliable retrieval."
    },
    "2503.13299": {
      "grade": 2,
      "evidence": "Then systematically review the approaches related to long context and propose our taxonomy categorizing them into four main types: positional encoding, context compression, retrieval augmented, and attention pattern.",
      "focus_evidence": "Large language models (LLMs) based on Transformer have been widely applied in the filed of natural language processing (NLP), demonstrating strong performance, particularly in handling short text tasks."
    },
    "2401.03462": {
      "grade": 2,
      "evidence": "Long context compression is a critical research problem due to its significance in reducing the high computational and memory costs associated with LLMs.",
      "focus_evidence": "To achieve this, our method introduces the following technical designs. 1) We directly compress the activations (i.e. keys and values at every layer), rather than leveraging soft prompts to relay information (which constitute a major bottleneck to encapsulate the complex information within long contexts). 2) We tailor the compression workflow, where each fine-grained input unit is progressively compressed, enabling high-quality compression and efficient computation during both training and inference. 3) We train the model through compression-based auto-regression, making full use of plain texts and instructional data to optimize the model's compression performance. 4) During training, we randomly sample a compression ratio at each step, teaching the model to support a wide range of compression configurations."
    },
    "2507.16577": {
      "grade": 2,
      "evidence": "To address this limitation and achieve more effective context compression, we propose two key innovations.",
      "focus_evidence": "Second, we present Sparse State Expansion (SSE) within the sparse framework, which expands the contextual state into multiple partitions, effectively decoupling parameter size from state capacity while maintaining the sparse classification paradigm."
    },
    "2509.19228": {
      "grade": 2,
      "evidence": "While soft context compression methods, which map input text to smaller latent representations, have shown promise, their real-world adoption is limited.",
      "focus_evidence": "While soft context compression methods, which map input text to smaller latent representations, have shown promise, their real-world adoption is limited."
    },
    "2404.07979": {
      "grade": 2,
      "evidence": "We propose LLoCO, a novel approach to address this problem by learning contexts offline through context compression and in-domain parameter-efficient finetuning with LoRA.",
      "focus_evidence": "We propose LLoCO, a novel approach to address this problem by learning contexts offline through context compression and in-domain parameter-efficient finetuning with LoRA."
    },
    "2504.08719": {
      "grade": 1,
      "evidence": "Our model, SWAN-GPT, interleaves layers without positional encodings (NoPE) and sliding-window attention layers equipped with rotary positional encodings (SWA-RoPE).",
      "alternative": "context.attention"
    },
    "2407.02490": {
      "grade": 1,
      "evidence": "With the pattern and sparse indices, we perform efficient sparse attention calculations via our optimized GPU kernels to significantly reduce the latency in the pre-filling stage of long-context LLMs.",
      "alternative": "context.attention"
    },
    "2503.01141": {
      "grade": 0,
      "evidence": "Chain-of-thought prompting has emerged as a powerful technique for enabling large language models (LLMs) to solve complex reasoning tasks.",
      "alternative": "reasoning.cot"
    },
    "2305.16582": {
      "grade": 0,
      "evidence": "With the widespread use of language models (LMs) in NLP tasks, researchers have discovered the potential of Chain-of-thought (CoT) to assist LMs in accomplishing complex reasoning tasks by generating intermediate steps.",
      "alternative": "reasoning.cot"
    },
    "2412.20227": {
      "grade": 0,
      "evidence": "Large Language Models (LLMs) have shown remarkable performance in various natural language processing tasks but face challenges in mathematical reasoning, where complex problem-solving requires both linguistic understanding and mathematical reasoning skills.",
      "alternative": "reasoning.math"
    }
  },
  "annotation_confidence": "provisional",
  "rule_version": "abstract-evidence-v1",
  "evaluation_rubric": {
    "evidence": "Each factual claim can be traced to a cited paper's abstract.",
    "coverage": "How do compression methods decide which information to retain?",
    "synthesis": "Classify the approaches by how they work. Explain the basis for each category and discuss at least one case that could span categories."
  }
}
~~~

### Medium · distill.logit · test

How do output distributions provide supervision for a student model?

**公开 Task 原记录**

~~~json
{
  "topic_id": "distill",
  "subtopic_id": "distill.logit",
  "instruction": "Write a literature review in English on Logit distillation within Knowledge distillation. Cover papers first submitted from 2015 through 2025. Connect each claim to its evidence by analyzing how the methods work, how they were evaluated, and where their conclusions apply. Address the following questions. How do output distributions provide supervision for a student model? What conclusions can be drawn by combining the available methods and evaluation evidence, and under what conditions do those conclusions hold? Organize the review into an overview of method families, an evidence matrix, and a discussion of limitations and open questions. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.",
  "instruction_type": "Comprehensive",
  "focus_points": [
    "Logit distillation",
    "Connect each claim to its evidence by analyzing how the methods work, how they were evaluated, and where their conclusions apply."
  ],
  "research_questions": [
    "How do output distributions provide supervision for a student model?",
    "What conclusions can be drawn by combining the available methods and evaluation evidence, and under what conditions do those conclusions hold?"
  ],
  "requirements": {
    "language": "en",
    "target_length": 1500,
    "target_length_unit": "words",
    "min_citations": 10,
    "max_selected_papers": 15,
    "summary_group_size": 5,
    "require_comparison": true,
    "require_limitations": true,
    "require_evidence": true
  },
  "task_id": "0f2fe78836886aae16c3",
  "candidate_paper_ids": [
    "2106.07734",
    "2502.14226",
    "2203.08679",
    "2505.02242",
    "2512.13855",
    "2512.08247",
    "2409.17823",
    "2402.17110",
    "2108.11798",
    "2501.15370",
    "2510.20011",
    "2204.12322",
    "2503.03144",
    "2112.04840",
    "2502.06189",
    "2210.00788",
    "2112.01528",
    "2305.18830",
    "2210.01213",
    "2306.00393",
    "2409.06443",
    "2201.09169",
    "2209.07080",
    "2203.16172",
    "2503.08038",
    "2506.14130",
    "2211.14773",
    "2307.08500",
    "2503.09030",
    "2206.00902"
  ],
  "token_budget": null,
  "budget_level": null,
  "budget_source": "pending_pilot_measurements",
  "candidate_input_token_estimate": 11210
}
~~~

**候选标题索引**　保持原任务排序，可用 ID 与下方私有标注逐项连接。

| paper_id | 论文原题 | v1 年份 |
|---|---|---|
| 2106.07734 | CoDERT: Distilling Encoder Representations with Co-learning for Transducer-based Speech Recognition | 2021 |
| 2502.14226 | Designing Parameter and Compute Efficient Diffusion Transformers using Distillation | 2025 |
| 2203.08679 | Decoupled Knowledge Distillation | 2022 |
| 2505.02242 | Sampling-Aware Quantization for Diffusion Models | 2025 |
| 2512.13855 | Improvise, Adapt, Overcome -- Telescopic Adapters for Efficient Fine-tuning of Vision Language Models in Medical Imaging | 2025 |
| 2512.08247 | Distilling Future Temporal Knowledge with Masked Feature Reconstruction for 3D Object Detection | 2025 |
| 2409.17823 | Enhancing Logits Distillation with Plug\&Play Kendall's $\tau$ Ranking Loss | 2024 |
| 2402.17110 | Sinkhorn Distance Minimization for Knowledge Distillation | 2024 |
| 2108.11798 | Efficient training of lightweight neural networks using Online Self-Acquired Knowledge Distillation | 2021 |
| 2501.15370 | Scaling Large Vision-Language Models for Enhanced Multimodal Comprehension In Biomedical Image Analysis | 2025 |
| 2510.20011 | Improving Predictive Confidence in Medical Imaging via Online Label Smoothing | 2025 |
| 2204.12322 | RAPQ: Rescuing Accuracy for Power-of-Two Low-bit Post-training Quantization | 2022 |
| 2503.03144 | Temporal Separation with Entropy Regularization for Knowledge Distillation in Spiking Neural Networks | 2025 |
| 2112.04840 | Knowledge Distillation for Object Detection via Rank Mimicking and Prediction-guided Feature Imitation | 2021 |
| 2502.06189 | Multi-Level Decoupled Relational Distillation for Heterogeneous Architectures | 2025 |
| 2210.00788 | Towards a Unified View on Visual Parameter-Efficient Transfer Learning | 2022 |
| 2112.01528 | A Fast Knowledge Distillation Framework for Visual Recognition | 2021 |
| 2305.18830 | Semi-supervised Pathological Image Segmentation via Cross Distillation of Multiple Attentions | 2023 |
| 2210.01213 | Robust Active Distillation | 2022 |
| 2306.00393 | Teacher Agent: A Knowledge Distillation-Free Framework for Rehearsal-based Video Incremental Learning | 2023 |
| 2409.06443 | Knowledge Distillation via Query Selection for Detection Transformer | 2024 |
| 2201.09169 | Rich Action-semantic Consistent Knowledge for Early Action Prediction | 2022 |
| 2209.07080 | Layerwise Bregman Representation Learning with Applications to Knowledge Distillation | 2022 |
| 2203.16172 | Self-Distillation from the Last Mini-Batch for Consistency Regularization | 2022 |
| 2503.08038 | Generalized Kullback-Leibler Divergence Loss | 2025 |
| 2506.14130 | KDMOS:Knowledge Distillation for Motion Segmentation | 2025 |
| 2211.14773 | Class-aware Information for Logit-based Knowledge Distillation | 2022 |
| 2307.08500 | Cumulative Spatial Knowledge Distillation for Vision Transformers | 2023 |
| 2503.09030 | Adaptive Temperature Based on Logits Correlation in Knowledge Distillation | 2025 |
| 2206.00902 | MISSU: 3D Medical Image Segmentation via Self-distilling TransUNet | 2022 |

**私有 Annotation 原记录**

~~~json
{
  "task_id": "0f2fe78836886aae16c3",
  "retrieval_difficulty": "Medium",
  "positive_paper_ids": [
    "2203.08679",
    "2503.03144",
    "2209.07080",
    "2203.16172",
    "2402.17110",
    "2201.09169",
    "2108.11798",
    "2503.08038",
    "2106.07734",
    "2211.14773",
    "2512.08247",
    "2305.18830",
    "2503.09030",
    "2112.01528",
    "2510.20011",
    "2210.01213",
    "2502.06189",
    "2306.00393",
    "2409.17823",
    "2506.14130"
  ],
  "hard_negative_ids": [
    "2502.14226",
    "2307.08500",
    "2206.00902",
    "2409.06443",
    "2112.04840",
    "2501.15370"
  ],
  "easy_negative_ids": [
    "2210.00788",
    "2505.02242",
    "2512.13855",
    "2204.12322"
  ],
  "relevance_labels": {
    "2106.07734": 2,
    "2502.14226": 1,
    "2203.08679": 2,
    "2505.02242": 0,
    "2512.13855": 0,
    "2512.08247": 2,
    "2409.17823": 3,
    "2402.17110": 2,
    "2108.11798": 2,
    "2501.15370": 1,
    "2510.20011": 2,
    "2204.12322": 0,
    "2503.03144": 2,
    "2112.04840": 1,
    "2502.06189": 2,
    "2210.00788": 0,
    "2112.01528": 2,
    "2305.18830": 2,
    "2210.01213": 2,
    "2306.00393": 2,
    "2409.06443": 1,
    "2201.09169": 2,
    "2209.07080": 2,
    "2203.16172": 2,
    "2503.08038": 2,
    "2506.14130": 2,
    "2211.14773": 2,
    "2307.08500": 1,
    "2503.09030": 2,
    "2206.00902": 1
  },
  "relevance_label_sources": {
    "2106.07734": "automatic_abstract_rule",
    "2502.14226": "automatic_abstract_rule",
    "2203.08679": "automatic_abstract_rule",
    "2505.02242": "automatic_abstract_rule",
    "2512.13855": "automatic_abstract_rule",
    "2512.08247": "automatic_abstract_rule",
    "2409.17823": "automatic_abstract_rule",
    "2402.17110": "automatic_abstract_rule",
    "2108.11798": "automatic_abstract_rule",
    "2501.15370": "automatic_abstract_rule",
    "2510.20011": "automatic_abstract_rule",
    "2204.12322": "automatic_abstract_rule",
    "2503.03144": "automatic_abstract_rule",
    "2112.04840": "automatic_abstract_rule",
    "2502.06189": "automatic_abstract_rule",
    "2210.00788": "automatic_abstract_rule",
    "2112.01528": "automatic_abstract_rule",
    "2305.18830": "automatic_abstract_rule",
    "2210.01213": "automatic_abstract_rule",
    "2306.00393": "automatic_abstract_rule",
    "2409.06443": "automatic_abstract_rule",
    "2201.09169": "automatic_abstract_rule",
    "2209.07080": "automatic_abstract_rule",
    "2203.16172": "automatic_abstract_rule",
    "2503.08038": "automatic_abstract_rule",
    "2506.14130": "automatic_abstract_rule",
    "2211.14773": "automatic_abstract_rule",
    "2307.08500": "automatic_abstract_rule",
    "2503.09030": "automatic_abstract_rule",
    "2206.00902": "automatic_abstract_rule"
  },
  "reference_key_points": [
    {
      "paper_id": "2203.08679",
      "abstract_quote": "To provide a novel viewpoint to study logit distillation, we reformulate the classical KD loss into two parts, i.e., target class knowledge distillation (TCKD) and non-target class knowledge distillation (NCKD)."
    },
    {
      "paper_id": "2503.03144",
      "abstract_quote": "To overcome these challenge, we propose a novel logit distillation method characterized by temporal separation and entropy regularization."
    },
    {
      "paper_id": "2209.07080",
      "abstract_quote": "Our empirical findings indicate that our approach is substantially more effective for transferring information between networks than typical teacher-student training using the teacher's penultimate layer representations and soft labels."
    },
    {
      "paper_id": "2203.16172",
      "abstract_quote": "Knowledge distillation (KD) shows a bright promise as a powerful regularization strategy to boost generalization ability by leveraging learned sample-level soft targets."
    },
    {
      "paper_id": "2402.17110",
      "abstract_quote": "In this paper, we show that the aforementioned KL, RKL, and JS divergences respectively suffer from issues of mode-averaging, mode-collapsing, and mode-underestimation, which deteriorates logits-based KD for diverse NLP tasks."
    },
    {
      "paper_id": "2201.09169",
      "abstract_quote": "Finally, we obtain the final prediction by summering the logits of different subnetworks and applying a softmax layer."
    },
    {
      "paper_id": "2108.11798",
      "abstract_quote": "This allows us for directly estimating the posterior class probabilities of the data samples, and we use them as soft labels that encode explicit information about the similarities of the data with the classes, negligibly affecting the computational cost."
    },
    {
      "paper_id": "2503.08038",
      "abstract_quote": "In this paper, we delve deeper into the Kullback-Leibler (KL) Divergence loss and mathematically prove that it is equivalent to the Decoupled Kullback-Leibler (DKL) Divergence loss that consists of (1) a weighted Mean Square Error (wMSE) loss and (2) a Cross-Entropy loss incorporating soft labels."
    },
    {
      "paper_id": "2106.07734",
      "abstract_quote": "Consequently, we introduce an auxiliary loss to distill the encoder logits from a teacher transducer's encoder, and explore training strategies where this encoder distillation works effectively."
    },
    {
      "paper_id": "2211.14773",
      "abstract_quote": "In this work, we revisit the logit-based knowledge distillation, and observe that the existing logit-based distillation methods treat the prediction logits only in the instance level, while many other useful semantic information is overlooked."
    },
    {
      "paper_id": "2512.08247",
      "abstract_quote": "In addition, we further introduce future-guided logit distillation to leverage the teacher's stable foreground and background context."
    },
    {
      "paper_id": "2305.18830",
      "abstract_quote": "Secondly, we introduce Cross Decoder Knowledge Distillation (CDKD) between the three decoder branches, allowing them to learn from each other's soft labels to mitigate the negative impact of incorrect pseudo labels in training."
    },
    {
      "paper_id": "2503.09030",
      "abstract_quote": "Softmax plays a role in comparing logits generated by models with each other by converting probability distributions."
    },
    {
      "paper_id": "2112.01528",
      "abstract_quote": "In this study, we present a Fast Knowledge Distillation (FKD) framework that replicates the distillation training phase and generates soft labels using the multi-crop KD approach, while training faster than ReLabel since no post-processes such as RoI align and softmax operations are used."
    },
    {
      "paper_id": "2510.20011",
      "abstract_quote": "In this study, we explore the use of Online Label Smoothing (OLS), a dynamic approach that adjusts soft labels throughout training based on the model's own prediction patterns."
    },
    {
      "paper_id": "2210.01213",
      "abstract_quote": "In this paper, we present a parameter-free approach with provable guarantees to query the soft-labels of points that are simultaneously informative and correctly labeled by the teacher."
    },
    {
      "paper_id": "2502.06189",
      "abstract_quote": "Then, Multi-Scale Dynamic Fusion (MSDF) module is applied to dynamically fuse the projected logits of multiscale features at different stages in student model, further improving performance of our method in feature level."
    },
    {
      "paper_id": "2306.00393",
      "abstract_quote": "Instead of loading parameter-heavy teacher networks, we introduce an agent generator that is either parameter-free or uses only a few parameters to obtain accurate and reliable soft labels."
    },
    {
      "paper_id": "2409.17823",
      "abstract_quote": "We further show that gradients induced by KL divergence scale with the magnitude of the teacher logits, thereby diminishing updates on low-probability channels."
    },
    {
      "paper_id": "2506.14130",
      "abstract_quote": "To address this, we propose a logits-based knowledge distillation framework for MOS, aiming to improve accuracy while maintaining real-time efficiency."
    }
  ],
  "evidence": {
    "2203.08679": {
      "grade": 2,
      "evidence": "To provide a novel viewpoint to study logit distillation, we reformulate the classical KD loss into two parts, i.e., target class knowledge distillation (TCKD) and non-target class knowledge distillation (NCKD).",
      "focus_evidence": "We empirically investigate and prove the effects of the two parts: TCKD transfers knowledge concerning the \"difficulty\" of training samples, while NCKD is the prominent reason why logit distillation works."
    },
    "2503.03144": {
      "grade": 2,
      "evidence": "To overcome these challenge, we propose a novel logit distillation method characterized by temporal separation and entropy regularization.",
      "focus_evidence": "Extensive experimental results indicate that our method surpasses prior SNN distillation strategies, whether based on logit distillation, feature distillation, or a combination of both."
    },
    "2209.07080": {
      "grade": 2,
      "evidence": "Our empirical findings indicate that our approach is substantially more effective for transferring information between networks than typical teacher-student training using the teacher's penultimate layer representations and soft labels.",
      "focus_evidence": "Our empirical findings indicate that our approach is substantially more effective for transferring information between networks than typical teacher-student training using the teacher's penultimate layer representations and soft labels."
    },
    "2203.16172": {
      "grade": 2,
      "evidence": "Knowledge distillation (KD) shows a bright promise as a powerful regularization strategy to boost generalization ability by leveraging learned sample-level soft targets.",
      "focus_evidence": "Knowledge distillation (KD) shows a bright promise as a powerful regularization strategy to boost generalization ability by leveraging learned sample-level soft targets."
    },
    "2402.17110": {
      "grade": 2,
      "evidence": "In this paper, we show that the aforementioned KL, RKL, and JS divergences respectively suffer from issues of mode-averaging, mode-collapsing, and mode-underestimation, which deteriorates logits-based KD for diverse NLP tasks.",
      "focus_evidence": "In this paper, we show that the aforementioned KL, RKL, and JS divergences respectively suffer from issues of mode-averaging, mode-collapsing, and mode-underestimation, which deteriorates logits-based KD for diverse NLP tasks."
    },
    "2201.09169": {
      "grade": 2,
      "evidence": "Finally, we obtain the final prediction by summering the logits of different subnetworks and applying a softmax layer.",
      "focus_evidence": "Extensive experiments and ablative studies have been conducted, demonstrating the effectiveness of modeling rich ASCK for EAP."
    },
    "2108.11798": {
      "grade": 2,
      "evidence": "This allows us for directly estimating the posterior class probabilities of the data samples, and we use them as soft labels that encode explicit information about the similarities of the data with the classes, negligibly affecting the computational cost.",
      "focus_evidence": "The experimental evaluation on four datasets validates the effectiveness of proposed method."
    },
    "2503.08038": {
      "grade": 2,
      "evidence": "In this paper, we delve deeper into the Kullback-Leibler (KL) Divergence loss and mathematically prove that it is equivalent to the Decoupled Kullback-Leibler (DKL) Divergence loss that consists of (1) a weighted Mean Square Error (wMSE) loss and (2) a Cross-Entropy loss incorporating soft labels.",
      "focus_evidence": "In this paper, we delve deeper into the Kullback-Leibler (KL) Divergence loss and mathematically prove that it is equivalent to the Decoupled Kullback-Leibler (DKL) Divergence loss that consists of (1) a weighted Mean Square Error (wMSE) loss and (2) a Cross-Entropy loss incorporating soft labels."
    },
    "2106.07734": {
      "grade": 2,
      "evidence": "Consequently, we introduce an auxiliary loss to distill the encoder logits from a teacher transducer's encoder, and explore training strategies where this encoder distillation works effectively.",
      "focus_evidence": "We show that the transducer's encoder outputs naturally have a high entropy and contain rich information about acoustically similar word-piece confusions."
    },
    "2211.14773": {
      "grade": 2,
      "evidence": "In this work, we revisit the logit-based knowledge distillation, and observe that the existing logit-based distillation methods treat the prediction logits only in the instance level, while many other useful semantic information is overlooked.",
      "focus_evidence": "Knowledge distillation aims to transfer knowledge to the student model by utilizing the predictions/features of the teacher model, and feature-based distillation has recently shown its superiority over logit-based distillation."
    },
    "2512.08247": {
      "grade": 2,
      "evidence": "In addition, we further introduce future-guided logit distillation to leverage the teacher's stable foreground and background context.",
      "focus_evidence": "Camera-based temporal 3D object detection has shown impressive results in autonomous driving, with offline models improving accuracy by using future frames."
    },
    "2305.18830": {
      "grade": 2,
      "evidence": "Secondly, we introduce Cross Decoder Knowledge Distillation (CDKD) between the three decoder branches, allowing them to learn from each other's soft labels to mitigate the negative impact of incorrect pseudo labels in training.",
      "focus_evidence": "Our proposed CDMA was compared with eight state-of-the-art SSL methods on the public DigestPath dataset, and the experimental results showed that our method outperforms the other approaches under different annotation ratios."
    },
    "2503.09030": {
      "grade": 2,
      "evidence": "Softmax plays a role in comparing logits generated by models with each other by converting probability distributions.",
      "focus_evidence": "Our method shows a promising result in different student and teacher models on a standard benchmark dataset."
    },
    "2112.01528": {
      "grade": 2,
      "evidence": "In this study, we present a Fast Knowledge Distillation (FKD) framework that replicates the distillation training phase and generates soft labels using the multi-crop KD approach, while training faster than ReLabel since no post-processes such as RoI align and softmax operations are used.",
      "focus_evidence": "On the self-supervised learning task, we also show that FKD has an efficiency advantage."
    },
    "2510.20011": {
      "grade": 2,
      "evidence": "In this study, we explore the use of Online Label Smoothing (OLS), a dynamic approach that adjusts soft labels throughout training based on the model's own prediction patterns.",
      "focus_evidence": "We evaluate OLS on the large-scale RadImageNet dataset using three widely used architectures: ResNet-50, MobileNetV2, and VGG-19."
    },
    "2210.01213": {
      "grade": 2,
      "evidence": "In this paper, we present a parameter-free approach with provable guarantees to query the soft-labels of points that are simultaneously informative and correctly labeled by the teacher.",
      "focus_evidence": "We present empirical evaluations on popular benchmarks that demonstrate the improved distillation performance enabled by our work relative to that of state-of-the-art active learning and active distillation methods."
    },
    "2502.06189": {
      "grade": 2,
      "evidence": "Then, Multi-Scale Dynamic Fusion (MSDF) module is applied to dynamically fuse the projected logits of multiscale features at different stages in student model, further improving performance of our method in feature level.",
      "focus_evidence": "Compared with the best available method, our MLDR-KD improves student model performance with gains of up to 4.86% on CIFAR-100 and 2.78% on Tiny-ImageNet datasets respectively, showing robustness and generality in heterogeneous distillation."
    },
    "2306.00393": {
      "grade": 2,
      "evidence": "Instead of loading parameter-heavy teacher networks, we introduce an agent generator that is either parameter-free or uses only a few parameters to obtain accurate and reliable soft labels.",
      "focus_evidence": "Extensive experiments demonstrate the advantages of our method, yielding significant performance improvements while utilizing only half the spatial resolution of video clips as network inputs in the incremental phases."
    },
    "2409.17823": {
      "grade": 3,
      "evidence": "We further show that gradients induced by KL divergence scale with the magnitude of the teacher logits, thereby diminishing updates on low-probability channels.",
      "focus_evidence": "We further show that gradients induced by KL divergence scale with the magnitude of the teacher logits, thereby diminishing updates on low-probability channels."
    },
    "2506.14130": {
      "grade": 2,
      "evidence": "To address this, we propose a logits-based knowledge distillation framework for MOS, aiming to improve accuracy while maintaining real-time efficiency.",
      "focus_evidence": "Our method achieves a notable IoU of 78.8% on the hidden test set of the SemanticKITTI-MOS dataset and delivers competitive results on the Apollo dataset."
    },
    "2502.14226": {
      "grade": 1,
      "evidence": "We also propose two distillation approaches - Teaching Assistant (TA) method and Multi-In-One (MI1) method - to perform feature distillation in the DiT context.",
      "alternative": "distill.feature"
    },
    "2307.08500": {
      "grade": 1,
      "evidence": "It boosts the performance since the image-friendly local-inductive bias of CNN helps ViT learn faster and better, but leading to two problems: (1) Network designs of CNN and ViT are completely different, which leads to different semantic levels of intermediate features, making spatial-wise knowledge transfer methods (e.g., feature mimicking) inefficient.",
      "alternative": "distill.feature"
    },
    "2206.00902": {
      "grade": 1,
      "evidence": "Meanwhile, a local multi-scale fusion block is first proposed to refine fine-grained details from the skipped connections in the encoder by the main CNN stem through self-distillation, only computed during training and removed at inference with minimal overhead.",
      "alternative": "distill.self"
    },
    "2409.06443": {
      "grade": 1,
      "evidence": "Furthermore, we present the Knowledge Distillation via Query Selection for DETR (QSKD) framework, which incorporates Attention-Guided Feature Distillation (AGFD) and Local Alignment Prediction Distillation (LAPD).",
      "alternative": "distill.feature"
    },
    "2112.04840": {
      "grade": 1,
      "evidence": "Based on the two observations, we propose Rank Mimicking (RM) and Prediction-guided Feature Imitation (PFI) for distilling one-stage detectors, respectively.",
      "alternative": "distill.feature"
    },
    "2501.15370": {
      "grade": 1,
      "evidence": "Large language models (LLMs) have demonstrated immense capabilities in understanding textual data and are increasingly being adopted to help researchers accelerate scientific discovery through knowledge extraction (information retrieval), knowledge distillation (summarizing key findings and methodologies into concise forms), and knowledge synthesis (aggregating information from multiple scientific sources to address complex queries, generate hypothesis and formulate experimental plans).",
      "alternative": "distill.llm"
    },
    "2210.00788": {
      "grade": 0,
      "evidence": "Specifically, we analyze the positional importance of trainable parameters and differences between NLP and vision tasks in terms of data structures and pre-training mechanisms while implementing various PETL techniques, especially for the under-explored prefix-tuning technique.",
      "alternative": "peft.prefix"
    },
    "2505.02242": {
      "grade": 0,
      "evidence": "Extensive experiments on sparse-step fast sampling across multiple datasets demonstrate that our approach preserves the rapid convergence characteristics of high-speed samplers while maintaining superior generation quality.",
      "alternative": "diffusion.sampling"
    },
    "2512.13855": {
      "grade": 0,
      "evidence": "We introduce Telescopic Adapters, a novel PEFT framework that employs depth-aware scaling to progressively increase adapter capacity from shallow to deep transformer layers.",
      "alternative": "peft.adapter"
    },
    "2204.12322": {
      "grade": 0,
      "evidence": "We introduce a Power-of-Two low-bit post-training quantization(PTQ) method for deep neural network that meets hardware requirements and does not call for long-time retraining.",
      "alternative": "compression.ptq"
    }
  },
  "annotation_confidence": "provisional",
  "rule_version": "abstract-evidence-v1",
  "evaluation_rubric": {
    "evidence": "Each factual claim can be traced to a cited paper's abstract.",
    "coverage": "How do output distributions provide supervision for a student model?",
    "synthesis": "Connect each claim to its evidence by analyzing how the methods work, how they were evaluated, and where their conclusions apply."
  }
}
~~~

### Hard · marl.cooperate · val

How do agents learn cooperative policies from a joint objective?

**公开 Task 原记录**

~~~json
{
  "topic_id": "marl",
  "subtopic_id": "marl.cooperate",
  "instruction": "Write a literature review in English on Cooperative learning within Multi-agent reinforcement learning. Cover papers first submitted from 2015 through 2025. Compare the task settings, assumptions, and evaluation evidence across studies. Identify conditions that limit direct comparisons. Address the following questions. How do agents learn cooperative policies from a joint objective? Which approaches were studied under comparable conditions, and which differences could reflect the task or evaluation setting? Set out the dimensions of comparison, present an evidence comparison table, and discuss limits on comparability. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.",
  "instruction_type": "Comparison",
  "focus_points": [
    "Cooperative learning",
    "Compare the task settings, assumptions, and evaluation evidence across studies. Identify conditions that limit direct comparisons."
  ],
  "research_questions": [
    "How do agents learn cooperative policies from a joint objective?",
    "Which approaches were studied under comparable conditions, and which differences could reflect the task or evaluation setting?"
  ],
  "requirements": {
    "language": "en",
    "target_length": 1500,
    "target_length_unit": "words",
    "min_citations": 10,
    "max_selected_papers": 15,
    "summary_group_size": 5,
    "require_comparison": true,
    "require_limitations": true,
    "require_evidence": true
  },
  "task_id": "c0a71bafac06047f9e18",
  "candidate_paper_ids": [
    "2011.06175",
    "2003.04371",
    "2407.00741",
    "2309.04615",
    "2508.04652",
    "2507.04140",
    "2308.10284",
    "2011.12354",
    "2303.10733",
    "2408.07098",
    "2006.03553",
    "2311.05846",
    "2512.18309",
    "2206.07505",
    "2501.02221",
    "2103.11883",
    "2110.00304",
    "2501.05366",
    "2205.15023",
    "2101.02034",
    "2307.06175",
    "2511.02762",
    "2502.00345",
    "2309.12696",
    "2104.01939",
    "2504.08417",
    "2112.07859",
    "2408.07397",
    "2506.04251",
    "2303.10665"
  ],
  "token_budget": null,
  "budget_level": null,
  "budget_source": "pending_pilot_measurements",
  "candidate_input_token_estimate": 10398
}
~~~

**候选标题索引**　保持原任务排序，可用 ID 与下方私有标注逐项连接。

| paper_id | 论文原题 | v1 年份 |
|---|---|---|
| 2011.06175 | Optimizing Large-Scale Fleet Management on a Road Network using Multi-Agent Deep Reinforcement Learning with Graph Neural Network | 2020 |
| 2003.04371 | A Multi-Agent Reinforcement Learning Approach For Safe and Efficient Behavior Planning Of Connected Autonomous Vehicles | 2020 |
| 2407.00741 | Diffusion Models for Offline Multi-agent Reinforcement Learning with Safety Constraints | 2024 |
| 2309.04615 | VDFD: Multi-Agent Value Decomposition Framework with Disentangled World Model | 2023 |
| 2508.04652 | LLM Collaboration With Multi-Agent Reinforcement Learning | 2025 |
| 2507.04140 | Learning Humanoid Arm Motion via Centroidal Momentum Regularized Multi-Agent Reinforcement Learning | 2025 |
| 2308.10284 | Towards Few-shot Coordination: Revisiting Ad-hoc Teamplay Challenge In the Game of Hanabi | 2023 |
| 2011.12354 | PowerNet: Multi-agent Deep Reinforcement Learning for Scalable Powergrid Control | 2020 |
| 2303.10733 | Cheap Talk Discovery and Utilization in Multi-Agent Reinforcement Learning | 2023 |
| 2408.07098 | QTypeMix: Enhancing Multi-Agent Cooperative Strategies through Heterogeneous and Homogeneous Value Decomposition | 2024 |
| 2006.03553 | Logical Team Q-learning: An approach towards factored policies in cooperative MARL | 2020 |
| 2311.05846 | Clipped-Objective Policy Gradients for Pessimistic Policy Optimization | 2023 |
| 2512.18309 | Embedded Safety-Aligned Intelligence via Differentiable Internal Alignment Embeddings | 2025 |
| 2206.07505 | Revisiting Some Common Practices in Cooperative Multi-Agent Reinforcement Learning | 2022 |
| 2501.02221 | CORD: Generalizable Cooperation via Role Diversity | 2025 |
| 2103.11883 | Regularized Softmax Deep Multi-Agent $Q$-Learning | 2021 |
| 2110.00304 | Divergence-Regularized Multi-Agent Actor-Critic | 2021 |
| 2501.05366 | Search-o1: Agentic Search-Enhanced Large Reasoning Models | 2025 |
| 2205.15023 | Scalable Multi-Agent Model-Based Reinforcement Learning | 2022 |
| 2101.02034 | Deep Reinforcement Learning with Quantum-inspired Experience Replay | 2021 |
| 2307.06175 | Learning Decentralized Partially Observable Mean Field Control for Artificial Collective Behavior | 2023 |
| 2511.02762 | From Solo to Symphony: Orchestrating Multi-Agent Collaboration with Single-Agent Demos | 2025 |
| 2502.00345 | CTC: The Composite Task Challenge for Cooperative Multi-Agent Reinforcement Learning | 2025 |
| 2309.12696 | Counterfactual Conservative Q Learning for Offline Multi-agent Reinforcement Learning | 2023 |
| 2104.01939 | NQMIX: Non-monotonic Value Function Factorization for Deep Multi-Agent Reinforcement Learning | 2021 |
| 2504.08417 | Belief States for Cooperative Multi-Agent Reinforcement Learning under Partial Observability | 2025 |
| 2112.07859 | Finite-Sample Analysis of Decentralized Q-Learning for Stochastic Games | 2021 |
| 2408.07397 | Bridging Training and Execution via Dynamic Directed Graph-Based Communication in Cooperative Multi-Agent Systems | 2024 |
| 2506.04251 | Language-Driven Coordination and Learning in Multi-Agent Simulation Environments | 2025 |
| 2303.10665 | Major-Minor Mean Field Multi-Agent Reinforcement Learning | 2023 |

**私有 Annotation 原记录**

~~~json
{
  "task_id": "c0a71bafac06047f9e18",
  "retrieval_difficulty": "Hard",
  "positive_paper_ids": [
    "2408.07397",
    "2110.00304",
    "2103.11883",
    "2508.04652",
    "2308.10284",
    "2303.10733",
    "2511.02762",
    "2502.00345",
    "2006.03553",
    "2011.12354",
    "2504.08417",
    "2303.10665",
    "2206.07505",
    "2501.02221",
    "2112.07859"
  ],
  "hard_negative_ids": [
    "2104.01939",
    "2512.18309",
    "2408.07098",
    "2307.06175",
    "2506.04251",
    "2205.15023",
    "2011.06175",
    "2309.04615",
    "2407.00741",
    "2309.12696",
    "2507.04140",
    "2003.04371"
  ],
  "easy_negative_ids": [
    "2501.05366",
    "2101.02034",
    "2311.05846"
  ],
  "relevance_labels": {
    "2011.06175": 1,
    "2003.04371": 1,
    "2407.00741": 1,
    "2309.04615": 1,
    "2508.04652": 2,
    "2507.04140": 1,
    "2308.10284": 2,
    "2011.12354": 2,
    "2303.10733": 2,
    "2408.07098": 1,
    "2006.03553": 3,
    "2311.05846": 0,
    "2512.18309": 1,
    "2206.07505": 3,
    "2501.02221": 2,
    "2103.11883": 2,
    "2110.00304": 2,
    "2501.05366": 0,
    "2205.15023": 1,
    "2101.02034": 0,
    "2307.06175": 1,
    "2511.02762": 2,
    "2502.00345": 3,
    "2309.12696": 1,
    "2104.01939": 1,
    "2504.08417": 3,
    "2112.07859": 2,
    "2408.07397": 3,
    "2506.04251": 1,
    "2303.10665": 2
  },
  "relevance_label_sources": {
    "2011.06175": "automatic_abstract_rule",
    "2003.04371": "automatic_abstract_rule",
    "2407.00741": "automatic_abstract_rule",
    "2309.04615": "automatic_abstract_rule",
    "2508.04652": "automatic_abstract_rule",
    "2507.04140": "automatic_abstract_rule",
    "2308.10284": "automatic_abstract_rule",
    "2011.12354": "automatic_abstract_rule",
    "2303.10733": "automatic_abstract_rule",
    "2408.07098": "automatic_abstract_rule",
    "2006.03553": "automatic_abstract_rule",
    "2311.05846": "automatic_abstract_rule",
    "2512.18309": "automatic_abstract_rule",
    "2206.07505": "automatic_abstract_rule",
    "2501.02221": "automatic_abstract_rule",
    "2103.11883": "automatic_abstract_rule",
    "2110.00304": "automatic_abstract_rule",
    "2501.05366": "automatic_abstract_rule",
    "2205.15023": "automatic_abstract_rule",
    "2101.02034": "automatic_abstract_rule",
    "2307.06175": "automatic_abstract_rule",
    "2511.02762": "automatic_abstract_rule",
    "2502.00345": "automatic_abstract_rule",
    "2309.12696": "automatic_abstract_rule",
    "2104.01939": "automatic_abstract_rule",
    "2504.08417": "automatic_abstract_rule",
    "2112.07859": "automatic_abstract_rule",
    "2408.07397": "automatic_abstract_rule",
    "2506.04251": "automatic_abstract_rule",
    "2303.10665": "automatic_abstract_rule"
  },
  "reference_key_points": [
    {
      "paper_id": "2408.07397",
      "abstract_quote": "Experiments on multiple cooperative MARL benchmarks demonstrate state-of-the-art performance compared to popular MARL algorithms."
    },
    {
      "paper_id": "2110.00304",
      "abstract_quote": "Though divergence regularization has been proposed to settle this problem, it cannot be trivially applied to cooperative multi-agent reinforcement learning (MARL)."
    },
    {
      "paper_id": "2103.11883",
      "abstract_quote": "In this work, we empirically demonstrate that QMIX, a popular $Q$-learning algorithm for cooperative multi-agent reinforcement learning (MARL), suffers from a more severe overestimation in practice than previously acknowledged, and is not mitigated by existing approaches."
    },
    {
      "paper_id": "2508.04652",
      "abstract_quote": "To address these challenges, we model LLM collaboration as a cooperative Multi-Agent Reinforcement Learning (MARL) problem."
    },
    {
      "paper_id": "2308.10284",
      "abstract_quote": "To investigate this issue, we formally defined a framework based on a popular cooperative multi-agent game called Hanabi to evaluate the adaptability of MARL methods."
    },
    {
      "paper_id": "2303.10733",
      "abstract_quote": "By enabling agents to communicate, recent cooperative multi-agent reinforcement learning (MARL) methods have demonstrated better task performance and more coordinated behavior."
    },
    {
      "paper_id": "2511.02762",
      "abstract_quote": "To unlock their potential, we propose Solo-to-Collaborative RL (SoCo), a framework that transfers solo knowledge into cooperative learning."
    },
    {
      "paper_id": "2502.00345",
      "abstract_quote": "However, the lack of benchmark tasks specifically designed to evaluate and promote DOL and cooperation has limited the effective development and deployment of such mechanisms in cooperative MARL."
    },
    {
      "paper_id": "2006.03553",
      "abstract_quote": "We address the challenge of learning factored policies in cooperative MARL scenarios."
    },
    {
      "paper_id": "2011.12354",
      "abstract_quote": "Specifically, we consider the decentralized inverter-based secondary voltage control problem in distributed generators (DGs), which is first formulated as a cooperative multi-agent reinforcement learning (MARL) problem."
    },
    {
      "paper_id": "2504.08417",
      "abstract_quote": "The resulting belief states, which capture both inferred state information as well as uncertainty over this information, are then used in a state-based reinforcement learning algorithm to create an end-to-end model for cooperative multi-agent reinforcement learning under partial observability."
    },
    {
      "paper_id": "2303.10665",
      "abstract_quote": "Recent MARL using Mean Field Control (MFC) provides a tractable and rigorous approach to otherwise difficult cooperative MARL."
    },
    {
      "paper_id": "2206.07505",
      "abstract_quote": "Many advances in cooperative multi-agent reinforcement learning (MARL) are based on two common design principles: value decomposition and parameter sharing."
    },
    {
      "paper_id": "2501.02221",
      "abstract_quote": "Cooperative multi-agent reinforcement learning (MARL) aims to develop agents that can collaborate effectively."
    },
    {
      "paper_id": "2112.07859",
      "abstract_quote": "In particular, we establish the finite-sample complexity of fully decentralized Q-learning algorithms in a significant class of general-sum stochastic games (SGs) - weakly acyclic SGs, which includes the common cooperative MARL setting with an identical reward to all agents (a Markov team problem) as a special case."
    }
  ],
  "evidence": {
    "2408.07397": {
      "grade": 3,
      "evidence": "Experiments on multiple cooperative MARL benchmarks demonstrate state-of-the-art performance compared to popular MARL algorithms.",
      "focus_evidence": "Experiments on multiple cooperative MARL benchmarks demonstrate state-of-the-art performance compared to popular MARL algorithms."
    },
    "2110.00304": {
      "grade": 2,
      "evidence": "Though divergence regularization has been proposed to settle this problem, it cannot be trivially applied to cooperative multi-agent reinforcement learning (MARL).",
      "focus_evidence": "Empirically, we evaluate DMAC in a didactic stochastic game and StarCraft Multi-Agent Challenge and show that DMAC substantially improves the performance of existing MARL algorithms."
    },
    "2103.11883": {
      "grade": 2,
      "evidence": "In this work, we empirically demonstrate that QMIX, a popular $Q$-learning algorithm for cooperative multi-agent reinforcement learning (MARL), suffers from a more severe overestimation in practice than previously acknowledged, and is not mitigated by existing approaches.",
      "focus_evidence": "In this work, we empirically demonstrate that QMIX, a popular $Q$-learning algorithm for cooperative multi-agent reinforcement learning (MARL), suffers from a more severe overestimation in practice than previously acknowledged, and is not mitigated by existing approaches."
    },
    "2508.04652": {
      "grade": 2,
      "evidence": "To address these challenges, we model LLM collaboration as a cooperative Multi-Agent Reinforcement Learning (MARL) problem.",
      "focus_evidence": "Our experiments on LLM writing and coding collaboration demonstrate that fine-tuning MAS with MAGRPO enables agents to generate high-quality responses efficiently through effective cooperation."
    },
    "2308.10284": {
      "grade": 2,
      "evidence": "To investigate this issue, we formally defined a framework based on a popular cooperative multi-agent game called Hanabi to evaluate the adaptability of MARL methods.",
      "focus_evidence": "In this work, we show empirically that state-of-the-art ZSC algorithms have poor performance when paired with agents trained with different learning methods, and they require millions of interaction samples to adapt to these new partners."
    },
    "2303.10733": {
      "grade": 2,
      "evidence": "By enabling agents to communicate, recent cooperative multi-agent reinforcement learning (MARL) methods have demonstrated better task performance and more coordinated behavior.",
      "focus_evidence": "By enabling agents to communicate, recent cooperative multi-agent reinforcement learning (MARL) methods have demonstrated better task performance and more coordinated behavior."
    },
    "2511.02762": {
      "grade": 2,
      "evidence": "To unlock their potential, we propose Solo-to-Collaborative RL (SoCo), a framework that transfers solo knowledge into cooperative learning.",
      "focus_evidence": "Experiments across diverse cooperative tasks show that SoCo significantly boosts the training efficiency and performance of backbone algorithms."
    },
    "2502.00345": {
      "grade": 3,
      "evidence": "However, the lack of benchmark tasks specifically designed to evaluate and promote DOL and cooperation has limited the effective development and deployment of such mechanisms in cooperative MARL.",
      "focus_evidence": "However, the lack of benchmark tasks specifically designed to evaluate and promote DOL and cooperation has limited the effective development and deployment of such mechanisms in cooperative MARL."
    },
    "2006.03553": {
      "grade": 3,
      "evidence": "We address the challenge of learning factored policies in cooperative MARL scenarios.",
      "focus_evidence": "We conclude the paper by providing experiments (both in the tabular and deep settings) that illustrate the claims."
    },
    "2011.12354": {
      "grade": 2,
      "evidence": "Specifically, we consider the decentralized inverter-based secondary voltage control problem in distributed generators (DGs), which is first formulated as a cooperative multi-agent reinforcement learning (MARL) problem.",
      "focus_evidence": "To facilitate training and evaluation, we develop PGSim, an efficient, high-fidelity powergrid simulation platform."
    },
    "2504.08417": {
      "grade": 3,
      "evidence": "The resulting belief states, which capture both inferred state information as well as uncertainty over this information, are then used in a state-based reinforcement learning algorithm to create an end-to-end model for cooperative multi-agent reinforcement learning under partial observability.",
      "focus_evidence": "By separating the belief and reinforcement learning tasks, we are able to significantly simplify the policy and value function learning tasks and improve both the convergence speed and the final performance."
    },
    "2303.10665": {
      "grade": 2,
      "evidence": "Recent MARL using Mean Field Control (MFC) provides a tractable and rigorous approach to otherwise difficult cooperative MARL.",
      "focus_evidence": "Finally, we demonstrate its capabilities experimentally in various scenarios."
    },
    "2206.07505": {
      "grade": 3,
      "evidence": "Many advances in cooperative multi-agent reinforcement learning (MARL) are based on two common design principles: value decomposition and parameter sharing.",
      "focus_evidence": "Inspired by our theoretical analysis, we present practical suggestions on implementing multi-agent PG algorithms for either high rewards or diverse emergent behaviors and empirically validate our findings on a variety of domains, ranging from the simplified matrix and grid-world games to complex benchmarks such as StarCraft Multi-Agent Challenge and Google Research Football."
    },
    "2501.02221": {
      "grade": 2,
      "evidence": "Cooperative multi-agent reinforcement learning (MARL) aims to develop agents that can collaborate effectively.",
      "focus_evidence": "Evaluated on a variety of cooperative multi-agent tasks, CORD achieves better performance than baselines, especially in generalization tests."
    },
    "2112.07859": {
      "grade": 2,
      "evidence": "In particular, we establish the finite-sample complexity of fully decentralized Q-learning algorithms in a significant class of general-sum stochastic games (SGs) - weakly acyclic SGs, which includes the common cooperative MARL setting with an identical reward to all agents (a Markov team problem) as a special case.",
      "focus_evidence": "Numerical experiments are also provided for both settings to demonstrate the results."
    },
    "2104.01939": {
      "grade": 1,
      "evidence": "In this paper, in order to extend the class of joint value functions that can be represented, we propose a novel actor-critic method called NQMIX.",
      "alternative": "drl.gradient"
    },
    "2512.18309": {
      "grade": 1,
      "evidence": "The ESAI framework integrates four mechanisms: differentiable counterfactual alignment penalties computed from soft reference distributions, alignment-weighted perceptual attention, Hebbian associative memory supporting temporal credit assignment, and similarity-weighted graph diffusion with bias mitigation controls.",
      "alternative": "marl.credit"
    },
    "2408.07098": {
      "grade": 1,
      "evidence": "Therefore, we propose QTypeMix, which divides the value decomposition process into homogeneous and heterogeneous stages.",
      "alternative": "marl.credit"
    },
    "2307.06175": {
      "grade": 1,
      "evidence": "Algorithmically, we propose Dec-POMFC-based policy gradient methods for MARL via centralized training and decentralized execution, together with policy gradient approximation guarantees.",
      "alternative": "marl.central"
    },
    "2506.04251": {
      "grade": 1,
      "evidence": "This paper introduces LLM-MARL, a unified framework that incorporates large language models (LLMs) into multi-agent reinforcement learning (MARL) to enhance coordination, communication, and generalization in simulated game environments.",
      "alternative": "collaboration.communication"
    },
    "2205.15023": {
      "grade": 1,
      "evidence": "CTDE has been a dominant approach for both cooperative and mixed environments due to its capability to efficiently train decentralized policies.",
      "alternative": "marl.central"
    },
    "2011.06175": {
      "grade": 1,
      "evidence": "We use stochastic policy update rule over the graph with deep Q-networks (DQN), and achieve superior results over the greedy policy update.",
      "alternative": "drl.value"
    },
    "2309.04615": {
      "grade": 1,
      "evidence": "In this paper, we propose a novel model-based multi-agent reinforcement learning approach named Value Decomposition Framework with Disentangled World Model to address the challenge of achieving a common goal of multiple agents interacting in the same environment with reduced sample complexity.",
      "alternative": "marl.credit"
    },
    "2407.00741": {
      "grade": 1,
      "evidence": "Our framework is grounded in the Centralized Training with Decentralized Execution (CTDE) architecture, augmented by a Diffusion Model for prediction trajectory generation.",
      "alternative": "marl.central"
    },
    "2309.12696": {
      "grade": 1,
      "evidence": "Tomitigate this problem, we propose a novel multi-agent offline RL algorithm, named CounterFactual Conservative Q-Learning (CFCQL) to conduct conservative value estimation.",
      "alternative": "offline.conservative"
    },
    "2507.04140": {
      "grade": 1,
      "evidence": "Our approach employs separate actor-critic structures for the arms and legs, trained with centralized critics but decentralized actors that share only base states and centroidal angular momentum (CAM) observations, allowing each agent to specialize in task-relevant behaviors through modular reward design.",
      "alternative": "marl.central"
    },
    "2003.04371": {
      "grade": 1,
      "evidence": "In this work, we design an information-sharing-based multi-agent reinforcement learning (MARL) framework for CAVs, to take advantage of the extra information when making decisions to improve traffic efficiency and safety.",
      "alternative": "collaboration.communication"
    },
    "2501.05366": {
      "grade": 0,
      "evidence": "Additionally, due to the verbose nature of retrieved documents, we design a separate Reason-in-Documents module to deeply analyze the retrieved information before injecting it into the reasoning chain, minimizing noise and preserving coherent reasoning flow.",
      "alternative": "rag.fusion"
    },
    "2101.02034": {
      "grade": 0,
      "evidence": "In contrast to traditional experience replay mechanism in DRL, the proposed deep reinforcement learning with quantum-inspired experience replay (DRL-QER) adaptively chooses experiences from the replay buffer according to the complexity and the replayed times of each experience (also called transition), to achieve a balance between exploration and exploitation.",
      "alternative": "drl.explore"
    },
    "2311.05846": {
      "grade": 0,
      "evidence": "Additionally, we show that (1) the clipped-objective policy gradient (COPG) objective is on average \"pessimistic\" compared to both the PPO objective and (2) this pessimism promotes enhanced exploration.",
      "alternative": "drl.explore"
    }
  },
  "annotation_confidence": "provisional",
  "rule_version": "abstract-evidence-v1",
  "evaluation_rubric": {
    "evidence": "Each factual claim can be traced to a cited paper's abstract.",
    "coverage": "How do agents learn cooperative policies from a joint objective?",
    "synthesis": "Compare the task settings, assumptions, and evaluation evidence across studies. Identify conditions that limit direct comparisons."
  }
}
~~~

<a id="all30"></a>

## 附录 C · Medium 任务全部 30 篇候选的完整记录

任务 `0f2fe78836886aae16c3` 属于测试集，研究 Logit 蒸馏。以下按 candidate_paper_ids 的原顺序列出。每条记录取自 processed/papers.jsonl，包含公开十字段以及版本、长度、来源、标签、去重和划分信息。实际 Agent 读取时应取 catalog 的公开投影。

### CoDERT: Distilling Encoder Representations with Co-learning for Transducer-based Speech Recognition

~~~json
{
  "paper_id": "2106.07734",
  "title": "CoDERT: Distilling Encoder Representations with Co-learning for Transducer-based Speech Recognition",
  "abstract": "We propose a simple yet effective method to compress an RNN-Transducer (RNN-T) through the well-known knowledge distillation paradigm. We show that the transducer's encoder outputs naturally have a high entropy and contain rich information about acoustically similar word-piece confusions. This rich information is suppressed when combined with the lower entropy decoder outputs to produce the joint network logits. Consequently, we introduce an auxiliary loss to distill the encoder logits from a teacher transducer's encoder, and explore training strategies where this encoder distillation works effectively. We find that tandem training of teacher and student encoders with an inplace encoder distillation outperforms the use of a pre-trained and static teacher transducer. We also report an interesting phenomenon we refer to as implicit distillation, that occurs when the teacher and student encoders share the same decoder. Our experiments show 5.37-8.4% relative word error rate reductions (WERR) on in-house test sets, and 5.05-6.18% relative WERRs on LibriSpeech test sets.",
  "authors": "Rupak Vignesh Swaminathan, Brian King, Grant P. Strimel, Jasha Droppo,\n  Athanasios Mouchtaris",
  "categories": [
    "cs.CL",
    "cs.LG",
    "eess.AS"
  ],
  "primary_category": "cs.CL",
  "year": 2021,
  "first_submit_date": "2021-06-14",
  "latest_version_date": "2021-06-14",
  "versions": [
    {
      "version": "v1",
      "created": "Mon, 14 Jun 2021 20:03:57 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 153,
  "abstract_token_count": null,
  "abstract_token_estimate": 271,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2518568022,
  "classic_exception_reason": null,
  "duplicate_group": "2106.07734",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Designing Parameter and Compute Efficient Diffusion Transformers using Distillation

~~~json
{
  "paper_id": "2502.14226",
  "title": "Designing Parameter and Compute Efficient Diffusion Transformers using Distillation",
  "abstract": "Diffusion Transformers (DiTs) with billions of model parameters form the backbone of popular image and video generation models like DALL.E, Stable-Diffusion and SORA. Though these models are necessary in many low-latency applications like Augmented/Virtual Reality, they cannot be deployed on resource-constrained Edge devices (like Apple Vision Pro or Meta Ray-Ban glasses) due to their huge computational complexity. To overcome this, we turn to knowledge distillation and perform a thorough design-space exploration to achieve the best DiT for a given parameter size. In particular, we provide principles for how to choose design knobs such as depth, width, attention heads and distillation setup for a DiT. During the process, a three-way trade-off emerges between model performance, size and speed that is crucial for Edge implementation of diffusion. We also propose two distillation approaches - Teaching Assistant (TA) method and Multi-In-One (MI1) method - to perform feature distillation in the DiT context. Unlike existing solutions, we demonstrate and benchmark the efficacy of our approaches on practical Edge devices such as NVIDIA Jetson Orin Nano.",
  "authors": "Vignesh Sundaresha",
  "categories": [
    "cs.CV",
    "eess.IV"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-02-20",
  "latest_version_date": "2025-02-20",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 20 Feb 2025 03:40:02 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 171,
  "abstract_token_count": null,
  "abstract_token_estimate": 291,
  "is_survey": false,
  "topic_labels": [
    "distill.feature"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3975979534,
  "classic_exception_reason": null,
  "duplicate_group": "2502.14226",
  "sampling_subtopic": "distill.feature",
  "split": "test"
}
~~~

### Decoupled Knowledge Distillation

~~~json
{
  "paper_id": "2203.08679",
  "title": "Decoupled Knowledge Distillation",
  "abstract": "State-of-the-art distillation methods are mainly based on distilling deep features from intermediate layers, while the significance of logit distillation is greatly overlooked. To provide a novel viewpoint to study logit distillation, we reformulate the classical KD loss into two parts, i.e., target class knowledge distillation (TCKD) and non-target class knowledge distillation (NCKD). We empirically investigate and prove the effects of the two parts: TCKD transfers knowledge concerning the \"difficulty\" of training samples, while NCKD is the prominent reason why logit distillation works. More importantly, we reveal that the classical KD loss is a coupled formulation, which (1) suppresses the effectiveness of NCKD and (2) limits the flexibility to balance these two parts. To address these issues, we present Decoupled Knowledge Distillation (DKD), enabling TCKD and NCKD to play their roles more efficiently and flexibly. Compared with complex feature-based methods, our DKD achieves comparable or even better results and has better training efficiency on CIFAR-100, ImageNet, and MS-COCO datasets for image classification and object detection tasks. This paper proves the great potential of logit distillation, and we hope it will be helpful for future research. The code is available at https://github.com/megvii-research/mdistiller.",
  "authors": "Borui Zhao, Quan Cui, Renjie Song, Yiyu Qiu, Jiajun Liang",
  "categories": [
    "cs.CV",
    "cs.AI"
  ],
  "primary_category": "cs.CV",
  "year": 2022,
  "first_submit_date": "2022-03-16",
  "latest_version_date": "2022-07-12",
  "versions": [
    {
      "version": "v1",
      "created": "Wed, 16 Mar 2022 15:07:47 GMT"
    },
    {
      "version": "v2",
      "created": "Tue, 12 Jul 2022 07:42:40 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 193,
  "abstract_token_count": null,
  "abstract_token_estimate": 337,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2771412874,
  "classic_exception_reason": null,
  "duplicate_group": "2203.08679",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Sampling-Aware Quantization for Diffusion Models

~~~json
{
  "paper_id": "2505.02242",
  "title": "Sampling-Aware Quantization for Diffusion Models",
  "abstract": "Diffusion models have recently emerged as the dominant approach in visual generation tasks. However, the lengthy denoising chains and the computationally intensive noise estimation networks hinder their applicability in low-latency and resource-limited environments. Previous research has endeavored to address these limitations in a decoupled manner, utilizing either advanced samplers or efficient model quantization techniques. In this study, we uncover that quantization-induced noise disrupts directional estimation at each sampling step, further distorting the precise directional estimations of higher-order samplers when solving the sampling equations through discretized numerical methods, thereby altering the optimal sampling trajectory. To attain dual acceleration with high fidelity, we propose a sampling-aware quantization strategy, wherein a Mixed-Order Trajectory Alignment technique is devised to impose a more stringent constraint on the error bounds at each sampling step, facilitating a more linear probability flow. Extensive experiments on sparse-step fast sampling across multiple datasets demonstrate that our approach preserves the rapid convergence characteristics of high-speed samplers while maintaining superior generation quality. Code is publicly available at: https://github.com/TaylorJocelyn/Sampling-aware-Quantization.",
  "authors": "Qian Zeng, Jie Song, Yuanyu Wan, Huiqiong Wang, Mingli Song",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-05-04",
  "latest_version_date": "2026-04-22",
  "versions": [
    {
      "version": "v1",
      "created": "Sun, 04 May 2025 20:50:44 GMT"
    },
    {
      "version": "v2",
      "created": "Wed, 22 Apr 2026 04:07:04 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 170,
  "abstract_token_count": null,
  "abstract_token_estimate": 339,
  "is_survey": false,
  "topic_labels": [
    "diffusion.sampling"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 4085303706,
  "classic_exception_reason": null,
  "duplicate_group": "2505.02242",
  "sampling_subtopic": "diffusion.sampling",
  "split": "test"
}
~~~

### Improvise, Adapt, Overcome -- Telescopic Adapters for Efficient Fine-tuning of Vision Language Models in Medical Imaging

~~~json
{
  "paper_id": "2512.13855",
  "title": "Improvise, Adapt, Overcome -- Telescopic Adapters for Efficient Fine-tuning of Vision Language Models in Medical Imaging",
  "abstract": "Adapting Vision Language Segmentation Models (VLSMs) to medical imaging domains requires significant computational overhead when using conventional fine-tuning approaches. Existing Parameter-Efficient Fine-Tuning (PEFT) methods apply uniform adapter dimensions across all transformer layers, leading to suboptimal parameter allocation and reduced adaptation efficiency. We introduce Telescopic Adapters, a novel PEFT framework that employs depth-aware scaling to progressively increase adapter capacity from shallow to deep transformer layers. Our method integrates lightweight bottleneck modules within CLIPSeg's vision and text encoders, with adapter dimensions dynamically scaled based on layer depth and semantic relevance. Using only 613k trainable parameters--244x fewer than end-to-end fine-tuning, Telescopic Adapters achieve superior performance across five diverse medical datasets spanning polyp segmentation, skin lesion detection, and breast ultrasound imaging. Comprehensive ablation studies demonstrate that deeper layers require substantially more adaptation capacity than shallow layers, validating our telescopic scaling hypothesis. Our approach establishes a new paradigm for efficient medical VLSM fine-tuning, enabling deployment in resource-constrained clinical environments while maintaining competitive segmentation accuracy. Our source code is publicly available at https://github.com/Ujjwal238/Telescopic_adapters",
  "authors": "Ujjwal Mishra, Vinita Shukla, Praful Hambarde, Amit Shukla",
  "categories": [
    "cs.CV",
    "cs.AI"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-12-15",
  "latest_version_date": "2026-04-02",
  "versions": [
    {
      "version": "v1",
      "created": "Mon, 15 Dec 2025 19:40:15 GMT"
    },
    {
      "version": "v2",
      "created": "Thu, 02 Apr 2026 05:20:47 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 173,
  "abstract_token_count": null,
  "abstract_token_estimate": 360,
  "is_survey": false,
  "topic_labels": [
    "peft.adapter"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 4448044633,
  "classic_exception_reason": null,
  "duplicate_group": "2512.13855",
  "sampling_subtopic": "peft.adapter",
  "split": "test"
}
~~~

### Distilling Future Temporal Knowledge with Masked Feature Reconstruction for 3D Object Detection

~~~json
{
  "paper_id": "2512.08247",
  "title": "Distilling Future Temporal Knowledge with Masked Feature Reconstruction for 3D Object Detection",
  "abstract": "Camera-based temporal 3D object detection has shown impressive results in autonomous driving, with offline models improving accuracy by using future frames. Knowledge distillation (KD) can be an appealing framework for transferring rich information from offline models to online models. However, existing KD methods overlook future frames, as they mainly focus on spatial feature distillation under strict frame alignment or on temporal relational distillation, thereby making it challenging for online models to effectively learn future knowledge. To this end, we propose a sparse query-based approach, Future Temporal Knowledge Distillation (FTKD), which effectively transfers future frame knowledge from an offline teacher model to an online student model. Specifically, we present a future-aware feature reconstruction strategy to encourage the student model to capture future features without strict frame alignment. In addition, we further introduce future-guided logit distillation to leverage the teacher's stable foreground and background context. FTKD is applied to two high-performing 3D object detection baselines, achieving up to 1.3 mAP and 1.3 NDS gains on the nuScenes dataset, as well as the most accurate velocity estimation, without increasing inference cost.",
  "authors": "Haowen Zheng, Hu Zhu, Lu Deng, Weihao Gu, Yang Yang, Yanyan Liang",
  "categories": [
    "cs.CV",
    "cs.AI"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-12-09",
  "latest_version_date": "2025-12-09",
  "versions": [
    {
      "version": "v1",
      "created": "Tue, 09 Dec 2025 05:01:29 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 176,
  "abstract_token_count": null,
  "abstract_token_estimate": 320,
  "is_survey": false,
  "topic_labels": [
    "distill.feature",
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 4436917160,
  "classic_exception_reason": null,
  "duplicate_group": "2512.08247",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Enhancing Logits Distillation with Plug\&Play Kendall's $\tau$ Ranking Loss

~~~json
{
  "paper_id": "2409.17823",
  "title": "Enhancing Logits Distillation with Plug\\&Play Kendall's $\\tau$ Ranking Loss",
  "abstract": "Knowledge distillation typically minimizes the Kullback-Leibler (KL) divergence between teacher and student logits. However, optimizing the KL divergence can be challenging for the student and often leads to sub-optimal solutions. We further show that gradients induced by KL divergence scale with the magnitude of the teacher logits, thereby diminishing updates on low-probability channels. This imbalance weakens the transfer of inter-class information and in turn limits the performance improvements achievable by the student. To mitigate this issue, we propose a plug-and-play auxiliary ranking loss based on Kendall's $\\tau$ coefficient that can be seamlessly integrated into any logit-based distillation framework. It supplies inter-class relational information while rebalancing gradients toward low-probability channels. We demonstrate that the proposed ranking loss is largely invariant to channel scaling and optimizes an objective aligned with that of KL divergence, making it a natural complement rather than a replacement. Extensive experiments on CIFAR-100, ImageNet, and COCO datasets, as well as various CNN and ViT teacher-student architecture combinations, demonstrate that our plug-and-play ranking loss consistently boosts the performance of multiple distillation baselines. Code is available at https://github.com/OvernighTea/RankingLoss-KD",
  "authors": "Yuchen Guan, Runxi Cheng, Kang Liu, Chun Yuan",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2024,
  "first_submit_date": "2024-09-26",
  "latest_version_date": "2025-06-16",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 26 Sep 2024 13:21:02 GMT"
    },
    {
      "version": "v2",
      "created": "Mon, 16 Jun 2025 15:47:51 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 182,
  "abstract_token_count": null,
  "abstract_token_estimate": 341,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3779887672,
  "classic_exception_reason": null,
  "duplicate_group": "2409.17823",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Sinkhorn Distance Minimization for Knowledge Distillation

~~~json
{
  "paper_id": "2402.17110",
  "title": "Sinkhorn Distance Minimization for Knowledge Distillation",
  "abstract": "Knowledge distillation (KD) has been widely adopted to compress large language models (LLMs). Existing KD methods investigate various divergence measures including the Kullback-Leibler (KL), reverse Kullback-Leibler (RKL), and Jensen-Shannon (JS) divergences. However, due to limitations inherent in their assumptions and definitions, these measures fail to deliver effective supervision when few distribution overlap exists between the teacher and the student. In this paper, we show that the aforementioned KL, RKL, and JS divergences respectively suffer from issues of mode-averaging, mode-collapsing, and mode-underestimation, which deteriorates logits-based KD for diverse NLP tasks. We propose the Sinkhorn Knowledge Distillation (SinKD) that exploits the Sinkhorn distance to ensure a nuanced and precise assessment of the disparity between teacher and student distributions. Besides, profit by properties of the Sinkhorn metric, we can get rid of sample-wise KD that restricts the perception of divergence in each teacher-student sample pair. Instead, we propose a batch-wise reformulation to capture geometric intricacies of distributions across samples in the high-dimensional space. Comprehensive evaluation on GLUE and SuperGLUE, in terms of comparability, validity, and generalizability, highlights our superiority over state-of-the-art methods on all kinds of LLMs with encoder-only, encoder-decoder, and decoder-only architectures.",
  "authors": "Xiao Cui, Yulei Qin, Yuting Gao, Enwei Zhang, Zihan Xu, Tong Wu, Ke\n  Li, Xing Sun, Wengang Zhou and Houqiang Li",
  "categories": [
    "cs.LG",
    "cs.CL"
  ],
  "primary_category": "cs.LG",
  "year": 2024,
  "first_submit_date": "2024-02-27",
  "latest_version_date": "2024-02-27",
  "versions": [
    {
      "version": "v1",
      "created": "Tue, 27 Feb 2024 01:13:58 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 190,
  "abstract_token_count": null,
  "abstract_token_estimate": 362,
  "is_survey": false,
  "topic_labels": [
    "distill.llm",
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3509056631,
  "classic_exception_reason": null,
  "duplicate_group": "2402.17110",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Efficient training of lightweight neural networks using Online Self-Acquired Knowledge Distillation

~~~json
{
  "paper_id": "2108.11798",
  "title": "Efficient training of lightweight neural networks using Online Self-Acquired Knowledge Distillation",
  "abstract": "Knowledge Distillation has been established as a highly promising approach for training compact and faster models by transferring knowledge from heavyweight and powerful models. However, KD in its conventional version constitutes an enduring, computationally and memory demanding process. In this paper, Online Self-Acquired Knowledge Distillation (OSAKD) is proposed, aiming to improve the performance of any deep neural model in an online manner. We utilize k-nn non-parametric density estimation technique for estimating the unknown probability distributions of the data samples in the output feature space. This allows us for directly estimating the posterior class probabilities of the data samples, and we use them as soft labels that encode explicit information about the similarities of the data with the classes, negligibly affecting the computational cost. The experimental evaluation on four datasets validates the effectiveness of proposed method.",
  "authors": "Maria Tzelepi and Anastasios Tefas",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2021,
  "first_submit_date": "2021-08-26",
  "latest_version_date": "2021-08-26",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 26 Aug 2021 14:01:04 GMT"
    }
  ],
  "doi": "10.1109/ICME51207.2021.9428147",
  "abstract_word_count": 135,
  "abstract_token_count": null,
  "abstract_token_estimate": 240,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2583677910,
  "classic_exception_reason": null,
  "duplicate_group": "2108.11798",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Scaling Large Vision-Language Models for Enhanced Multimodal Comprehension In Biomedical Image Analysis

~~~json
{
  "paper_id": "2501.15370",
  "title": "Scaling Large Vision-Language Models for Enhanced Multimodal Comprehension In Biomedical Image Analysis",
  "abstract": "Large language models (LLMs) have demonstrated immense capabilities in understanding textual data and are increasingly being adopted to help researchers accelerate scientific discovery through knowledge extraction (information retrieval), knowledge distillation (summarizing key findings and methodologies into concise forms), and knowledge synthesis (aggregating information from multiple scientific sources to address complex queries, generate hypothesis and formulate experimental plans). However, scientific data often exists in both visual and textual modalities. Vision language models (VLMs) address this by incorporating a pretrained vision backbone for processing images and a cross-modal projector that adapts image tokens into the LLM dimensional space, thereby providing richer multimodal comprehension. Nevertheless, off-the-shelf VLMs show limited capabilities in handling domain-specific data and are prone to hallucinations. We developed intelligent assistants finetuned from LLaVA models to enhance multimodal understanding in low-dose radiation therapy (LDRT)-a benign approach used in the treatment of cancer-related illnesses. Using multilingual data from 42,673 articles, we devise complex reasoning and detailed description tasks for visual question answering (VQA) benchmarks. Our assistants, trained on 50,882 image-text pairs, demonstrate superior performance over base models as evaluated using LLM-as-a-judge approach, particularly in reducing hallucination and improving domain-specific comprehension.",
  "authors": "Robinson Umeike, Neil Getty, Fangfang Xia, and Rick Stevens",
  "categories": [
    "cs.CV",
    "cs.AI"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-01-26",
  "latest_version_date": "2025-01-26",
  "versions": [
    {
      "version": "v1",
      "created": "Sun, 26 Jan 2025 02:48:01 GMT"
    }
  ],
  "doi": "10.1109/ISBI60581.2025.10981159",
  "abstract_word_count": 187,
  "abstract_token_count": null,
  "abstract_token_estimate": 383,
  "is_survey": false,
  "topic_labels": [
    "distill.llm",
    "vlm.hallucinate",
    "vlm.vqa"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3940696682,
  "classic_exception_reason": null,
  "duplicate_group": "2501.15370",
  "sampling_subtopic": "distill.llm",
  "split": "test"
}
~~~

### Improving Predictive Confidence in Medical Imaging via Online Label Smoothing

~~~json
{
  "paper_id": "2510.20011",
  "title": "Improving Predictive Confidence in Medical Imaging via Online Label Smoothing",
  "abstract": "Deep learning models, especially convolutional neural networks, have achieved impressive results in medical image classification. However, these models often produce overconfident predictions, which can undermine their reliability in critical healthcare settings. While traditional label smoothing offers a simple way to reduce such overconfidence, it fails to consider relationships between classes by treating all non-target classes equally. In this study, we explore the use of Online Label Smoothing (OLS), a dynamic approach that adjusts soft labels throughout training based on the model's own prediction patterns. We evaluate OLS on the large-scale RadImageNet dataset using three widely used architectures: ResNet-50, MobileNetV2, and VGG-19. Our results show that OLS consistently improves both Top-1 and Top-5 classification accuracy compared to standard training methods, including hard labels, conventional label smoothing, and teacher-free knowledge distillation. In addition to accuracy gains, OLS leads to more compact and well-separated feature embeddings, indicating improved representation learning. These findings suggest that OLS not only strengthens predictive performance but also enhances calibration, making it a practical and effective solution for developing trustworthy AI systems in the medical imaging domain.",
  "authors": "Kushan Choudhury, Shubhrodeep Roy, Ankur Chanda, Shubhajit Biswas and Somenath Kuiry",
  "categories": [
    "cs.CV",
    "cs.LG"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-10-22",
  "latest_version_date": "2025-10-22",
  "versions": [
    {
      "version": "v1",
      "created": "Wed, 22 Oct 2025 20:25:14 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 178,
  "abstract_token_count": null,
  "abstract_token_estimate": 335,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 4358759587,
  "classic_exception_reason": null,
  "duplicate_group": "2510.20011",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### RAPQ: Rescuing Accuracy for Power-of-Two Low-bit Post-training Quantization

~~~json
{
  "paper_id": "2204.12322",
  "title": "RAPQ: Rescuing Accuracy for Power-of-Two Low-bit Post-training Quantization",
  "abstract": "We introduce a Power-of-Two low-bit post-training quantization(PTQ) method for deep neural network that meets hardware requirements and does not call for long-time retraining. Power-of-Two quantization can convert the multiplication introduced by quantization and dequantization to bit-shift that is adopted by many efficient accelerators. However, the Power-of-Two scale factors have fewer candidate values, which leads to more rounding or clipping errors. We propose a novel Power-of-Two PTQ framework, dubbed RAPQ, which dynamically adjusts the Power-of-Two scales of the whole network instead of statically determining them layer by layer. It can theoretically trade off the rounding error and clipping error of the whole network. Meanwhile, the reconstruction method in RAPQ is based on the BN information of every unit. Extensive experiments on ImageNet prove the excellent performance of our proposed method. Without bells and whistles, RAPQ can reach accuracy of 65% and 48% on ResNet-18 and MobileNetV2 respectively with weight INT2 activation INT4. We are the first to propose the more constrained but hardware-friendly Power-of-Two quantization scheme for low-bit PTQ specially and prove that it can achieve nearly the same accuracy as SOTA PTQ method. The code was released.",
  "authors": "Hongyi Yao, Pu Li, Jian Cao, Xiangcheng Liu, Chenying Xie and\n  Bingzhang Wang",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2022,
  "first_submit_date": "2022-04-26",
  "latest_version_date": "2022-09-25",
  "versions": [
    {
      "version": "v1",
      "created": "Tue, 26 Apr 2022 14:02:04 GMT"
    },
    {
      "version": "v2",
      "created": "Sun, 25 Sep 2022 15:37:50 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 186,
  "abstract_token_count": null,
  "abstract_token_estimate": 322,
  "is_survey": false,
  "topic_labels": [
    "compression.ptq"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2810026319,
  "classic_exception_reason": null,
  "duplicate_group": "2204.12322",
  "sampling_subtopic": "compression.ptq",
  "split": "test"
}
~~~

### Temporal Separation with Entropy Regularization for Knowledge Distillation in Spiking Neural Networks

~~~json
{
  "paper_id": "2503.03144",
  "title": "Temporal Separation with Entropy Regularization for Knowledge Distillation in Spiking Neural Networks",
  "abstract": "Spiking Neural Networks (SNNs), inspired by the human brain, offer significant computational efficiency through discrete spike-based information transfer. Despite their potential to reduce inference energy consumption, a performance gap persists between SNNs and Artificial Neural Networks (ANNs), primarily due to current training methods and inherent model limitations. While recent research has aimed to enhance SNN learning by employing knowledge distillation (KD) from ANN teacher networks, traditional distillation techniques often overlook the distinctive spatiotemporal properties of SNNs, thus failing to fully leverage their advantages. To overcome these challenge, we propose a novel logit distillation method characterized by temporal separation and entropy regularization. This approach improves existing SNN distillation techniques by performing distillation learning on logits across different time steps, rather than merely on aggregated output features. Furthermore, the integration of entropy regularization stabilizes model optimization and further boosts the performance. Extensive experimental results indicate that our method surpasses prior SNN distillation strategies, whether based on logit distillation, feature distillation, or a combination of both. The code will be available on GitHub.",
  "authors": "Kairong Yu, Chengting Yu, Tianqing Zhang, Xiaochen Zhao, Shu Yang,\n  Hongwei Wang, Qiang Zhang, Qi Xu",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-03-05",
  "latest_version_date": "2025-04-29",
  "versions": [
    {
      "version": "v1",
      "created": "Wed, 5 Mar 2025 03:37:41 GMT"
    },
    {
      "version": "v2",
      "created": "Tue, 29 Apr 2025 05:38:58 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 170,
  "abstract_token_count": null,
  "abstract_token_estimate": 329,
  "is_survey": false,
  "topic_labels": [
    "distill.feature",
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3995844600,
  "classic_exception_reason": null,
  "duplicate_group": "2503.03144",
  "sampling_subtopic": "distill.feature",
  "split": "test"
}
~~~

### Knowledge Distillation for Object Detection via Rank Mimicking and Prediction-guided Feature Imitation

~~~json
{
  "paper_id": "2112.04840",
  "title": "Knowledge Distillation for Object Detection via Rank Mimicking and Prediction-guided Feature Imitation",
  "abstract": "Knowledge Distillation (KD) is a widely-used technology to inherit information from cumbersome teacher models to compact student models, consequently realizing model compression and acceleration. Compared with image classification, object detection is a more complex task, and designing specific KD methods for object detection is non-trivial. In this work, we elaborately study the behaviour difference between the teacher and student detection models, and obtain two intriguing observations: First, the teacher and student rank their detected candidate boxes quite differently, which results in their precision discrepancy. Second, there is a considerable gap between the feature response differences and prediction differences between teacher and student, indicating that equally imitating all the feature maps of the teacher is the sub-optimal choice for improving the student's accuracy. Based on the two observations, we propose Rank Mimicking (RM) and Prediction-guided Feature Imitation (PFI) for distilling one-stage detectors, respectively. RM takes the rank of candidate boxes from teachers as a new form of knowledge to distill, which consistently outperforms the traditional soft label distillation. PFI attempts to correlate feature differences with prediction differences, making feature imitation directly help to improve the student's accuracy. On MS COCO and PASCAL VOC benchmarks, extensive experiments are conducted on various detectors with different backbones to validate the effectiveness of our method. Specifically, RetinaNet with ResNet50 achieves 40.4% mAP in MS COCO, which is 3.5% higher than its baseline, and also outperforms previous KD methods.",
  "authors": "Gang Li, Xiang Li, Yujie Wang, Shanshan Zhang, Yichao Wu, Ding Liang",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2021,
  "first_submit_date": "2021-12-09",
  "latest_version_date": "2021-12-09",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 9 Dec 2021 11:19:15 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 231,
  "abstract_token_count": null,
  "abstract_token_estimate": 420,
  "is_survey": false,
  "topic_labels": [
    "distill.feature"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2684187056,
  "classic_exception_reason": null,
  "duplicate_group": "2112.04840",
  "sampling_subtopic": "distill.feature",
  "split": "test"
}
~~~

### Multi-Level Decoupled Relational Distillation for Heterogeneous Architectures

~~~json
{
  "paper_id": "2502.06189",
  "title": "Multi-Level Decoupled Relational Distillation for Heterogeneous Architectures",
  "abstract": "Heterogeneous distillation is an effective way to transfer knowledge from cross-architecture teacher models to student models. However, existing heterogeneous distillation methods do not take full advantage of the dark knowledge hidden in the teacher's output, limiting their performance.To this end, we propose a novel framework named Multi-Level Decoupled Relational Knowledge Distillation (MLDR-KD) to unleash the potential of relational distillation in heterogeneous distillation. Concretely, we first introduce Decoupled Finegrained Relation Alignment (DFRA) in both logit and feature levels to balance the trade-off between distilled dark knowledge and the confidence in the correct category of the heterogeneous teacher model. Then, Multi-Scale Dynamic Fusion (MSDF) module is applied to dynamically fuse the projected logits of multiscale features at different stages in student model, further improving performance of our method in feature level. We verify our method on four architectures (CNNs, Transformers, MLPs and Mambas), two datasets (CIFAR-100 and Tiny-ImageNet). Compared with the best available method, our MLDR-KD improves student model performance with gains of up to 4.86% on CIFAR-100 and 2.78% on Tiny-ImageNet datasets respectively, showing robustness and generality in heterogeneous distillation. Code will be released soon.",
  "authors": "Yaoxin Yang, Peng Ye, Weihao Lin, Kangcong Li, Yan Wen, Jia Hao, Tao\n  Chen",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-02-10",
  "latest_version_date": "2025-02-10",
  "versions": [
    {
      "version": "v1",
      "created": "Mon, 10 Feb 2025 06:41:20 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 183,
  "abstract_token_count": null,
  "abstract_token_estimate": 338,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3960263697,
  "classic_exception_reason": null,
  "duplicate_group": "2502.06189",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Towards a Unified View on Visual Parameter-Efficient Transfer Learning

~~~json
{
  "paper_id": "2210.00788",
  "title": "Towards a Unified View on Visual Parameter-Efficient Transfer Learning",
  "abstract": "Parameter efficient transfer learning (PETL) aims at making good use of the representation knowledge in the pre-trained large models by fine-tuning a small number of parameters. Recently, taking inspiration from the natural language processing (NLP) domain, popular PETL techniques such as prompt-tuning and Adapter have also been successfully applied to the vision domain. However, prefix-tuning remains under-explored for vision tasks. In this work, we intend to adapt large vision models (LVMs) to downstream tasks with a good parameter-accuracy trade-off. Towards this goal, we propose a framework with a unified view of PETL called visual-PETL (V-PETL) to investigate the effects of different PETL techniques, data scales of downstream domains, positions of trainable parameters, and other aspects affecting the trade-off. Specifically, we analyze the positional importance of trainable parameters and differences between NLP and vision tasks in terms of data structures and pre-training mechanisms while implementing various PETL techniques, especially for the under-explored prefix-tuning technique. Based on a comprehensive understanding of the differences between NLP and vision data, we propose a new variation of the prefix-tuning module called parallel attention (PATT) for vision downstream tasks. An extensive empirical analysis on vision tasks via different frozen LVMs has been carried and the findings show that the proposed PATT can effectively contribute to other PETL techniques. An effective scheme Swin-BAPAT derived from the proposed V-PETL framework achieves significantly better performance than the state-of-the-art AdaptFormer-Swin with slightly more parameters and outperforms full-tuning with far fewer parameters. Code and data are available at: https://github.com/bruceyo/V-PETL.",
  "authors": "Bruce X.B. Yu, Jianlong Chang, Lingbo Liu, Qi Tian, Chang Wen Chen",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2022,
  "first_submit_date": "2022-10-03",
  "latest_version_date": "2023-03-02",
  "versions": [
    {
      "version": "v1",
      "created": "Mon, 3 Oct 2022 09:54:39 GMT"
    },
    {
      "version": "v2",
      "created": "Thu, 2 Mar 2023 03:00:36 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 252,
  "abstract_token_count": null,
  "abstract_token_estimate": 453,
  "is_survey": false,
  "topic_labels": [
    "peft.prefix",
    "peft.prompt"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2957945053,
  "classic_exception_reason": null,
  "duplicate_group": "2210.00788",
  "sampling_subtopic": "peft.prefix",
  "split": "test"
}
~~~

### A Fast Knowledge Distillation Framework for Visual Recognition

~~~json
{
  "paper_id": "2112.01528",
  "title": "A Fast Knowledge Distillation Framework for Visual Recognition",
  "abstract": "While Knowledge Distillation (KD) has been recognized as a useful tool in many visual tasks, such as supervised classification and self-supervised representation learning, the main drawback of a vanilla KD framework is its mechanism, which consumes the majority of the computational overhead on forwarding through the giant teacher networks, making the entire learning procedure inefficient and costly. ReLabel, a recently proposed solution, suggests creating a label map for the entire image. During training, it receives the cropped region-level label by RoI aligning on a pre-generated entire label map, allowing for efficient supervision generation without having to pass through the teachers many times. However, as the KD teachers are from conventional multi-crop training, there are various mismatches between the global label-map and region-level label in this technique, resulting in performance deterioration. In this study, we present a Fast Knowledge Distillation (FKD) framework that replicates the distillation training phase and generates soft labels using the multi-crop KD approach, while training faster than ReLabel since no post-processes such as RoI align and softmax operations are used. When conducting multi-crop in the same image for data loading, our FKD is even more efficient than the traditional image classification framework. On ImageNet-1K, we obtain 79.8% with ResNet-50, outperforming ReLabel by ~1.0% while being faster. On the self-supervised learning task, we also show that FKD has an efficiency advantage. Our project page: http://zhiqiangshen.com/projects/FKD/index.html, source code and models are available at: https://github.com/szq0214/FKD.",
  "authors": "Zhiqiang Shen and Eric Xing",
  "categories": [
    "cs.CV",
    "cs.AI",
    "cs.LG"
  ],
  "primary_category": "cs.CV",
  "year": 2021,
  "first_submit_date": "2021-12-02",
  "latest_version_date": "2021-12-02",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 2 Dec 2021 18:59:58 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 244,
  "abstract_token_count": null,
  "abstract_token_estimate": 421,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2678053584,
  "classic_exception_reason": null,
  "duplicate_group": "2112.01528",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Semi-supervised Pathological Image Segmentation via Cross Distillation of Multiple Attentions

~~~json
{
  "paper_id": "2305.18830",
  "title": "Semi-supervised Pathological Image Segmentation via Cross Distillation of Multiple Attentions",
  "abstract": "Segmentation of pathological images is a crucial step for accurate cancer diagnosis. However, acquiring dense annotations of such images for training is labor-intensive and time-consuming. To address this issue, Semi-Supervised Learning (SSL) has the potential for reducing the annotation cost, but it is challenged by a large number of unlabeled training images. In this paper, we propose a novel SSL method based on Cross Distillation of Multiple Attentions (CDMA) to effectively leverage unlabeled images. Firstly, we propose a Multi-attention Tri-branch Network (MTNet) that consists of an encoder and a three-branch decoder, with each branch using a different attention mechanism that calibrates features in different aspects to generate diverse outputs. Secondly, we introduce Cross Decoder Knowledge Distillation (CDKD) between the three decoder branches, allowing them to learn from each other's soft labels to mitigate the negative impact of incorrect pseudo labels in training. Additionally, uncertainty minimization is applied to the average prediction of the three branches, which further regularizes predictions on unlabeled images and encourages inter-branch consistency. Our proposed CDMA was compared with eight state-of-the-art SSL methods on the public DigestPath dataset, and the experimental results showed that our method outperforms the other approaches under different annotation ratios. The code is available at \\href{https://github.com/HiLab-git/CDMA}{https://github.com/HiLab-git/CDMA.}",
  "authors": "Lanfeng Zhong, Xin Liao, Shaoting Zhang and Guotai Wang",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2023,
  "first_submit_date": "2023-05-30",
  "latest_version_date": "2023-05-30",
  "versions": [
    {
      "version": "v1",
      "created": "Tue, 30 May 2023 08:23:07 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 213,
  "abstract_token_count": null,
  "abstract_token_estimate": 378,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3200284878,
  "classic_exception_reason": null,
  "duplicate_group": "2305.18830",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Robust Active Distillation

~~~json
{
  "paper_id": "2210.01213",
  "title": "Robust Active Distillation",
  "abstract": "Distilling knowledge from a large teacher model to a lightweight one is a widely successful approach for generating compact, powerful models in the semi-supervised learning setting where a limited amount of labeled data is available. In large-scale applications, however, the teacher tends to provide a large number of incorrect soft-labels that impairs student performance. The sheer size of the teacher additionally constrains the number of soft-labels that can be queried due to prohibitive computational and/or financial costs. The difficulty in achieving simultaneous \\emph{efficiency} (i.e., minimizing soft-label queries) and \\emph{robustness} (i.e., avoiding student inaccuracies due to incorrect labels) hurts the widespread application of knowledge distillation to many modern tasks. In this paper, we present a parameter-free approach with provable guarantees to query the soft-labels of points that are simultaneously informative and correctly labeled by the teacher. At the core of our work lies a game-theoretic formulation that explicitly considers the inherent trade-off between the informativeness and correctness of input instances. We establish bounds on the expected performance of our approach that hold even in worst-case distillation instances. We present empirical evaluations on popular benchmarks that demonstrate the improved distillation performance enabled by our work relative to that of state-of-the-art active learning and active distillation methods.",
  "authors": "Cenk Baykal, Khoa Trinh, Fotis Iliopoulos, Gaurav Menghani, Erik Vee",
  "categories": [
    "cs.LG",
    "cs.AI"
  ],
  "primary_category": "cs.LG",
  "year": 2022,
  "first_submit_date": "2022-10-03",
  "latest_version_date": "2023-02-04",
  "versions": [
    {
      "version": "v1",
      "created": "Mon, 3 Oct 2022 20:08:03 GMT"
    },
    {
      "version": "v2",
      "created": "Sat, 4 Feb 2023 19:53:40 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 209,
  "abstract_token_count": null,
  "abstract_token_estimate": 371,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2958735472,
  "classic_exception_reason": null,
  "duplicate_group": "2210.01213",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Teacher Agent: A Knowledge Distillation-Free Framework for Rehearsal-based Video Incremental Learning

~~~json
{
  "paper_id": "2306.00393",
  "title": "Teacher Agent: A Knowledge Distillation-Free Framework for Rehearsal-based Video Incremental Learning",
  "abstract": "Rehearsal-based video incremental learning often employs knowledge distillation to mitigate catastrophic forgetting of previously learned data. However, this method faces two major challenges for video task: substantial computing resources from loading teacher model and limited replay capability from performance-limited teacher model. To address these problems, we first propose a knowledge distillation-free framework for rehearsal-based video incremental learning called \\textit{Teacher Agent}. Instead of loading parameter-heavy teacher networks, we introduce an agent generator that is either parameter-free or uses only a few parameters to obtain accurate and reliable soft labels. This method not only greatly reduces the computing requirement but also circumvents the problem of knowledge misleading caused by inaccurate predictions of the teacher model. Moreover, we put forward a self-correction loss which provides an effective regularization signal for the review of old knowledge, which in turn alleviates the problem of catastrophic forgetting. Further, to ensure that the samples in the memory buffer are memory-efficient and representative, we introduce a unified sampler for rehearsal-based video incremental learning to mine fixed-length key video frames. Interestingly, based on the proposed strategies, the network exhibits a high level of robustness against spatial resolution reduction when compared to the baseline. Extensive experiments demonstrate the advantages of our method, yielding significant performance improvements while utilizing only half the spatial resolution of video clips as network inputs in the incremental phases.",
  "authors": "Shengqin Jiang, Yaoyu Fang, Haokui Zhang, Qingshan Liu, Yuankai Qi,\n  Yang Yang, Peng Wang",
  "categories": [
    "cs.CV",
    "cs.AI"
  ],
  "primary_category": "cs.CV",
  "year": 2023,
  "first_submit_date": "2023-06-01",
  "latest_version_date": "2023-12-11",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 1 Jun 2023 06:54:56 GMT"
    },
    {
      "version": "v2",
      "created": "Fri, 4 Aug 2023 01:28:01 GMT"
    },
    {
      "version": "v3",
      "created": "Mon, 11 Dec 2023 03:11:12 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 224,
  "abstract_token_count": null,
  "abstract_token_estimate": 415,
  "is_survey": false,
  "topic_labels": [
    "continual.forget",
    "continual.incremental",
    "continual.regularize",
    "continual.replay",
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3203407212,
  "classic_exception_reason": null,
  "duplicate_group": "2306.00393",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Knowledge Distillation via Query Selection for Detection Transformer

~~~json
{
  "paper_id": "2409.06443",
  "title": "Knowledge Distillation via Query Selection for Detection Transformer",
  "abstract": "Transformers have revolutionized the object detection landscape by introducing DETRs, acclaimed for their simplicity and efficacy. Despite their advantages, the substantial size of these models poses significant challenges for practical deployment, particularly in resource-constrained environments. This paper addresses the challenge of compressing DETR by leveraging knowledge distillation, a technique that holds promise for maintaining model performance while reducing size. A critical aspect of DETRs' performance is their reliance on queries to interpret object representations accurately. Traditional distillation methods often focus exclusively on positive queries, identified through bipartite matching, neglecting the rich information present in hard-negative queries. Our visual analysis indicates that hard-negative queries, focusing on foreground elements, are crucial for enhancing distillation outcomes. To this end, we introduce a novel Group Query Selection strategy, which diverges from traditional query selection in DETR distillation by segmenting queries based on their Generalized Intersection over Union (GIoU) with ground truth objects, thereby uncovering valuable hard-negative queries for distillation. Furthermore, we present the Knowledge Distillation via Query Selection for DETR (QSKD) framework, which incorporates Attention-Guided Feature Distillation (AGFD) and Local Alignment Prediction Distillation (LAPD). These components optimize the distillation process by focusing on the most informative aspects of the teacher model's intermediate features and output. Our comprehensive experimental evaluation of the MS-COCO dataset demonstrates the effectiveness of our approach, significantly improving average precision (AP) across various DETR architectures without incurring substantial computational costs. Specifically, the AP of Conditional DETR ResNet-18 increased from 35.8 to 39.9.",
  "authors": "Yi Liu, Luting Wang, Zongheng Tang, Yue Liao, Yifan Sun, Lijun Zhang\n  and Si Liu",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2024,
  "first_submit_date": "2024-09-10",
  "latest_version_date": "2024-09-10",
  "versions": [
    {
      "version": "v1",
      "created": "Tue, 10 Sep 2024 11:49:28 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 239,
  "abstract_token_count": null,
  "abstract_token_estimate": 480,
  "is_survey": false,
  "topic_labels": [
    "distill.feature"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3758218514,
  "classic_exception_reason": null,
  "duplicate_group": "2409.06443",
  "sampling_subtopic": "distill.feature",
  "split": "test"
}
~~~

### Rich Action-semantic Consistent Knowledge for Early Action Prediction

~~~json
{
  "paper_id": "2201.09169",
  "title": "Rich Action-semantic Consistent Knowledge for Early Action Prediction",
  "abstract": "Early action prediction (EAP) aims to recognize human actions from a part of action execution in ongoing videos, which is an important task for many practical applications. Most prior works treat partial or full videos as a whole, ignoring rich action knowledge hidden in videos, i.e., semantic consistencies among different partial videos. In contrast, we partition original partial or full videos to form a new series of partial videos and mine the Action-Semantic Consistent Knowledge (ASCK) among these new partial videos evolving in arbitrary progress levels. Moreover, a novel Rich Action-semantic Consistent Knowledge network (RACK) under the teacher-student framework is proposed for EAP. Firstly, we use a two-stream pre-trained model to extract features of videos. Secondly, we treat the RGB or flow features of the partial videos as nodes and their action semantic consistencies as edges. Next, we build a bi-directional semantic graph for the teacher network and a single-directional semantic graph for the student network to model rich ASCK among partial videos. The MSE and MMD losses are incorporated as our distillation loss to enrich the ASCK of partial videos from the teacher to the student network. Finally, we obtain the final prediction by summering the logits of different subnetworks and applying a softmax layer. Extensive experiments and ablative studies have been conducted, demonstrating the effectiveness of modeling rich ASCK for EAP. With the proposed RACK, we have achieved state-of-the-art performance on three benchmarks. The code is available at https://github.com/lily2lab/RACK.git.",
  "authors": "Xiaoli Liu, Jianqin Yin, Di Guo, and Huaping Liu",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2022,
  "first_submit_date": "2022-01-23",
  "latest_version_date": "2023-12-20",
  "versions": [
    {
      "version": "v1",
      "created": "Sun, 23 Jan 2022 03:39:31 GMT"
    },
    {
      "version": "v2",
      "created": "Fri, 20 Jan 2023 02:57:36 GMT"
    },
    {
      "version": "v3",
      "created": "Wed, 20 Dec 2023 08:58:03 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 248,
  "abstract_token_count": null,
  "abstract_token_estimate": 405,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2721030868,
  "classic_exception_reason": null,
  "duplicate_group": "2201.09169",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Layerwise Bregman Representation Learning with Applications to Knowledge Distillation

~~~json
{
  "paper_id": "2209.07080",
  "title": "Layerwise Bregman Representation Learning with Applications to Knowledge Distillation",
  "abstract": "In this work, we propose a novel approach for layerwise representation learning of a trained neural network. In particular, we form a Bregman divergence based on the layer's transfer function and construct an extension of the original Bregman PCA formulation by incorporating a mean vector and normalizing the principal directions with respect to the geometry of the local convex function around the mean. This generalization allows exporting the learned representation as a fixed layer with a non-linearity. As an application to knowledge distillation, we cast the learning problem for the student network as predicting the compression coefficients of the teacher's representations, which are passed as the input to the imported layer. Our empirical findings indicate that our approach is substantially more effective for transferring information between networks than typical teacher-student training using the teacher's penultimate layer representations and soft labels.",
  "authors": "Ehsan Amid, Rohan Anil, Christopher Fifty, Manfred K. Warmuth",
  "categories": [
    "cs.LG"
  ],
  "primary_category": "cs.LG",
  "year": 2022,
  "first_submit_date": "2022-09-15",
  "latest_version_date": "2022-09-15",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 15 Sep 2022 06:38:50 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 140,
  "abstract_token_count": null,
  "abstract_token_estimate": 244,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2940524655,
  "classic_exception_reason": null,
  "duplicate_group": "2209.07080",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Self-Distillation from the Last Mini-Batch for Consistency Regularization

~~~json
{
  "paper_id": "2203.16172",
  "title": "Self-Distillation from the Last Mini-Batch for Consistency Regularization",
  "abstract": "Knowledge distillation (KD) shows a bright promise as a powerful regularization strategy to boost generalization ability by leveraging learned sample-level soft targets. Yet, employing a complex pre-trained teacher network or an ensemble of peer students in existing KD is both time-consuming and computationally costly. Various self KD methods have been proposed to achieve higher distillation efficiency. However, they either require extra network architecture modification or are difficult to parallelize. To cope with these challenges, we propose an efficient and reliable self-distillation framework, named Self-Distillation from Last Mini-Batch (DLB). Specifically, we rearrange the sequential sampling by constraining half of each mini-batch coinciding with the previous iteration. Meanwhile, the rest half will coincide with the upcoming iteration. Afterwards, the former half mini-batch distills on-the-fly soft targets generated in the previous iteration. Our proposed mechanism guides the training stability and consistency, resulting in robustness to label noise. Moreover, our method is easy to implement, without taking up extra run-time memory or requiring model structure modification. Experimental results on three classification benchmarks illustrate that our approach can consistently outperform state-of-the-art self-distillation approaches with different network architectures. Additionally, our method shows strong compatibility with augmentation strategies by gaining additional performance improvement. The code is available at https://github.com/Meta-knowledge-Lab/DLB.",
  "authors": "Yiqing Shen, Liwu Xu, Yuzhe Yang, Yaqian Li, Yandong Guo",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2022,
  "first_submit_date": "2022-03-30",
  "latest_version_date": "2022-03-30",
  "versions": [
    {
      "version": "v1",
      "created": "Wed, 30 Mar 2022 09:50:24 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 206,
  "abstract_token_count": null,
  "abstract_token_estimate": 399,
  "is_survey": false,
  "topic_labels": [
    "distill.logit",
    "distill.self"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2785261933,
  "classic_exception_reason": null,
  "duplicate_group": "2203.16172",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Generalized Kullback-Leibler Divergence Loss

~~~json
{
  "paper_id": "2503.08038",
  "title": "Generalized Kullback-Leibler Divergence Loss",
  "abstract": "In this paper, we delve deeper into the Kullback-Leibler (KL) Divergence loss and mathematically prove that it is equivalent to the Decoupled Kullback-Leibler (DKL) Divergence loss that consists of (1) a weighted Mean Square Error (wMSE) loss and (2) a Cross-Entropy loss incorporating soft labels. Thanks to the decoupled structure of DKL loss, we have identified two areas for improvement. Firstly, we address the limitation of KL loss in scenarios like knowledge distillation by breaking its asymmetric optimization property along with a smoother weight function. This modification effectively alleviates convergence challenges in optimization, particularly for classes with high predicted scores in soft labels. Secondly, we introduce class-wise global information into KL/DKL to reduce bias arising from individual samples. With these two enhancements, we derive the Generalized Kullback-Leibler (GKL) Divergence loss and evaluate its effectiveness by conducting experiments on CIFAR-10/100, ImageNet, and vision-language datasets, focusing on adversarial training, and knowledge distillation tasks. Specifically, we achieve new state-of-the-art adversarial robustness on the public leaderboard -- RobustBench and competitive knowledge distillation performance across CIFAR/ImageNet models and CLIP models, demonstrating the substantial practical merits. Our code is available at https://github.com/jiequancui/DKL.",
  "authors": "Jiequan Cui, Beier Zhu, Qingshan Xu, Zhuotao Tian, Xiaojuan Qi, Bei Yu, Hanwang Zhang, Richang Hong",
  "categories": [
    "cs.LG",
    "cs.AI",
    "cs.CV"
  ],
  "primary_category": "cs.LG",
  "year": 2025,
  "first_submit_date": "2025-03-11",
  "latest_version_date": "2026-06-17",
  "versions": [
    {
      "version": "v1",
      "created": "Tue, 11 Mar 2025 04:43:33 GMT"
    },
    {
      "version": "v2",
      "created": "Wed, 17 Jun 2026 04:01:34 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 189,
  "abstract_token_count": null,
  "abstract_token_estimate": 355,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 4005387183,
  "classic_exception_reason": null,
  "duplicate_group": "2503.08038",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### KDMOS:Knowledge Distillation for Motion Segmentation

~~~json
{
  "paper_id": "2506.14130",
  "title": "KDMOS:Knowledge Distillation for Motion Segmentation",
  "abstract": "Motion Object Segmentation (MOS) is crucial for autonomous driving, as it enhances localization, path planning, map construction, scene flow estimation, and future state prediction. While existing methods achieve strong performance, balancing accuracy and real-time inference remains a challenge. To address this, we propose a logits-based knowledge distillation framework for MOS, aiming to improve accuracy while maintaining real-time efficiency. Specifically, we adopt a Bird's Eye View (BEV) projection-based model as the student and a non-projection model as the teacher. To handle the severe imbalance between moving and non-moving classes, we decouple them and apply tailored distillation strategies, allowing the teacher model to better learn key motion-related features. This approach significantly reduces false positives and false negatives. Additionally, we introduce dynamic upsampling, optimize the network architecture, and achieve a 7.69% reduction in parameter count, mitigating overfitting. Our method achieves a notable IoU of 78.8% on the hidden test set of the SemanticKITTI-MOS dataset and delivers competitive results on the Apollo dataset. The KDMOS implementation is available at https://github.com/SCNU-RISLAB/KDMOS.",
  "authors": "Chunyu Cao, Jintao Cheng, Zeyu Chen, Linfan Zhan, Rui Fan, Zhijian He, Xiaoyu Tang",
  "categories": [
    "cs.CV",
    "cs.AI",
    "cs.RO"
  ],
  "primary_category": "cs.CV",
  "year": 2025,
  "first_submit_date": "2025-06-17",
  "latest_version_date": "2025-06-17",
  "versions": [
    {
      "version": "v1",
      "created": "Tue, 17 Jun 2025 02:47:49 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 168,
  "abstract_token_count": null,
  "abstract_token_estimate": 311,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 4157392293,
  "classic_exception_reason": null,
  "duplicate_group": "2506.14130",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Class-aware Information for Logit-based Knowledge Distillation

~~~json
{
  "paper_id": "2211.14773",
  "title": "Class-aware Information for Logit-based Knowledge Distillation",
  "abstract": "Knowledge distillation aims to transfer knowledge to the student model by utilizing the predictions/features of the teacher model, and feature-based distillation has recently shown its superiority over logit-based distillation. However, due to the cumbersome computation and storage of extra feature transformation, the training overhead of feature-based methods is much higher than that of logit-based distillation. In this work, we revisit the logit-based knowledge distillation, and observe that the existing logit-based distillation methods treat the prediction logits only in the instance level, while many other useful semantic information is overlooked. To address this issue, we propose a Class-aware Logit Knowledge Distillation (CLKD) method, that extents the logit distillation in both instance-level and class-level. CLKD enables the student model mimic higher semantic information from the teacher model, hence improving the distillation performance. We further introduce a novel loss called Class Correlation Loss to force the student learn the inherent class-level correlation of the teacher. Empirical comparisons demonstrate the superiority of the proposed method over several prevailing logit-based methods and feature-based methods, in which CLKD achieves compelling results on various visual classification tasks and outperforms the state-of-the-art baselines.",
  "authors": "Shuoxi Zhang, Hanpeng Liu, John E. Hopcroft, Kun He",
  "categories": [
    "cs.CV",
    "cs.LG"
  ],
  "primary_category": "cs.CV",
  "year": 2022,
  "first_submit_date": "2022-11-27",
  "latest_version_date": "2022-11-27",
  "versions": [
    {
      "version": "v1",
      "created": "Sun, 27 Nov 2022 09:27:50 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 186,
  "abstract_token_count": null,
  "abstract_token_estimate": 345,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3016748547,
  "classic_exception_reason": null,
  "duplicate_group": "2211.14773",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### Cumulative Spatial Knowledge Distillation for Vision Transformers

~~~json
{
  "paper_id": "2307.08500",
  "title": "Cumulative Spatial Knowledge Distillation for Vision Transformers",
  "abstract": "Distilling knowledge from convolutional neural networks (CNNs) is a double-edged sword for vision transformers (ViTs). It boosts the performance since the image-friendly local-inductive bias of CNN helps ViT learn faster and better, but leading to two problems: (1) Network designs of CNN and ViT are completely different, which leads to different semantic levels of intermediate features, making spatial-wise knowledge transfer methods (e.g., feature mimicking) inefficient. (2) Distilling knowledge from CNN limits the network convergence in the later training period since ViT's capability of integrating global information is suppressed by CNN's local-inductive-bias supervision. To this end, we present Cumulative Spatial Knowledge Distillation (CSKD). CSKD distills spatial-wise knowledge to all patch tokens of ViT from the corresponding spatial responses of CNN, without introducing intermediate features. Furthermore, CSKD exploits a Cumulative Knowledge Fusion (CKF) module, which introduces the global response of CNN and increasingly emphasizes its importance during the training. Applying CKF leverages CNN's local inductive bias in the early training period and gives full play to ViT's global capability in the later one. Extensive experiments and analysis on ImageNet-1k and downstream datasets demonstrate the superiority of our CSKD. Code will be publicly available.",
  "authors": "Borui Zhao, Renjie Song and Jiajun Liang",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2023,
  "first_submit_date": "2023-07-17",
  "latest_version_date": "2023-07-17",
  "versions": [
    {
      "version": "v1",
      "created": "Mon, 17 Jul 2023 14:03:45 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 191,
  "abstract_token_count": null,
  "abstract_token_estimate": 346,
  "is_survey": false,
  "topic_labels": [
    "distill.feature"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 3252159390,
  "classic_exception_reason": null,
  "duplicate_group": "2307.08500",
  "sampling_subtopic": "distill.feature",
  "split": "test"
}
~~~

### Adaptive Temperature Based on Logits Correlation in Knowledge Distillation

~~~json
{
  "paper_id": "2503.09030",
  "title": "Adaptive Temperature Based on Logits Correlation in Knowledge Distillation",
  "abstract": "Knowledge distillation is a technique to imitate a performance that a deep learning model has, but reduce the size on another model. It applies the outputs of a model to train another model having comparable accuracy. These two distinct models are similar to the way information is delivered in human society, with one acting as the \"teacher\" and the other as the \"student\". Softmax plays a role in comparing logits generated by models with each other by converting probability distributions. It delivers the logits of a teacher to a student with compression through a parameter named temperature. Tuning this variable reinforces the distillation performance. Although only this parameter helps with the interaction of logits, it is not clear how temperatures promote information transfer. In this paper, we propose a novel approach to calculate the temperature. Our method only refers to the maximum logit generated by a teacher model, which reduces computational time against state-of-the-art methods. Our method shows a promising result in different student and teacher models on a standard benchmark dataset. Algorithms using temperature can obtain the improvement by plugging in this dynamic approach. Furthermore, the approximation of the distillation process converges to a correlation of logits by both models. This reinforces the previous argument that the distillation conveys the relevance of logits. We report that this approximating algorithm yields a higher temperature compared to the commonly used static values in testing.",
  "authors": "Kazuhiro Matsuyama, Usman Anjum, Satoko Matsuyama, Tetsuo Shoda,\n  Justin Zhan",
  "categories": [
    "cs.LG",
    "cs.CV"
  ],
  "primary_category": "cs.LG",
  "year": 2025,
  "first_submit_date": "2025-03-12",
  "latest_version_date": "2025-03-12",
  "versions": [
    {
      "version": "v1",
      "created": "Wed, 12 Mar 2025 03:41:31 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 233,
  "abstract_token_count": null,
  "abstract_token_estimate": 385,
  "is_survey": false,
  "topic_labels": [
    "distill.logit"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 4007325676,
  "classic_exception_reason": null,
  "duplicate_group": "2503.09030",
  "sampling_subtopic": "distill.logit",
  "split": "test"
}
~~~

### MISSU: 3D Medical Image Segmentation via Self-distilling TransUNet

~~~json
{
  "paper_id": "2206.00902",
  "title": "MISSU: 3D Medical Image Segmentation via Self-distilling TransUNet",
  "abstract": "U-Nets have achieved tremendous success in medical image segmentation. Nevertheless, it may suffer limitations in global (long-range) contextual interactions and edge-detail preservation. In contrast, Transformer has an excellent ability to capture long-range dependencies by leveraging the self-attention mechanism into the encoder. Although Transformer was born to model the long-range dependency on the extracted feature maps, it still suffers from extreme computational and spatial complexities in processing high-resolution 3D feature maps. This motivates us to design the efficiently Transformer-based UNet model and study the feasibility of Transformer-based network architectures for medical image segmentation tasks. To this end, we propose to self-distill a Transformer-based UNet for medical image segmentation, which simultaneously learns global semantic information and local spatial-detailed features. Meanwhile, a local multi-scale fusion block is first proposed to refine fine-grained details from the skipped connections in the encoder by the main CNN stem through self-distillation, only computed during training and removed at inference with minimal overhead. Extensive experiments on BraTS 2019 and CHAOS datasets show that our MISSU achieves the best performance over previous state-of-the-art methods. Code and models are available at \\url{https://github.com/wangn123/MISSU.git}",
  "authors": "Nan Wang, Shaohui Lin, Xiaoxiao Li, Ke Li, Yunhang Shen, Yue Gao,\n  Lizhuang Ma",
  "categories": [
    "cs.CV"
  ],
  "primary_category": "cs.CV",
  "year": 2022,
  "first_submit_date": "2022-06-02",
  "latest_version_date": "2022-06-02",
  "versions": [
    {
      "version": "v1",
      "created": "Thu, 2 Jun 2022 07:38:53 GMT"
    }
  ],
  "doi": null,
  "abstract_word_count": 187,
  "abstract_token_count": null,
  "abstract_token_estimate": 350,
  "is_survey": false,
  "topic_labels": [
    "distill.self"
  ],
  "source_snapshot": "arxiv-metadata-oai-snapshot.json",
  "raw_byte_offset": 2844792368,
  "classic_exception_reason": null,
  "duplicate_group": "2206.00902",
  "sampling_subtopic": "distill.self",
  "split": "test"
}
~~~
