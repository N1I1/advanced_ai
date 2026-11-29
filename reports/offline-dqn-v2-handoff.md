# V2 历史真实经验离线 DQN 预训练交接

**2,000 次本地梯度更新已完成，外部模型 API 请求 0 次。** 训练器使用 mps，用时 5.53 秒（含周期诊断与保存）。无新增真实环境步、Episode 或 Judge 评分。下列回报是对既有行为的重计，贪心选择仅在相同历史状态上做前向计算。

分支 `experiment/offline-dqn-v2`，构建数据提交 `aa18b44f94f9b602df912bb4f8b44fcd4bc9be62`，训练提交 `ef404d6f9fa041daf263af1cddc5c6a24444c151`。master 起点为 `70f4e01`。运行根目录 `runs/offline-dqn-v2/`，V1 的 1609 份文件在构建前和训练后逐一核对 SHA-256、大小、mtime，包含原始 replay、配额中断黑板和恢复副本。原 checkpoint SHA-256 为 `97c4483dfe078a233378531f8543d03dfeb30666b6e38074b4917478d8a8b4bf`。源文件清单见 source-before.json。

## 独立分析入口

本次整理基于已保存的 checkpoint、训练 CSV 和数据 Manifest。V2 的参数发生了更新，留出集有 Q 值超过理论上界；策略部署后的综述质量、成功率、实际用量及与 V1 的性能差均为未知。所有“诊断状态”都取自原 Train 的真实轨迹。

| Git 提交 | 已完成的改动 |
|---|---|
| `77134ec` | 新增 V2 配置覆盖与离线网络保护，调整 provider 输出上限分派，抽取共用资源特征，区分状态版本。 |
| `aa18b44` | 离线数据构建、回执关联、原 reward 校核、因果状态重构与整任务切分。 |
| `ef404d6` | 增加独立离线训练器，将 masked TD 标的和梯度更新与在线 DQN 共用。实际训练使用该提交。 |
| `d83bd20` | 强化来源与网络隔离检查，验证 checkpoint 能为后续在线策略初始化。 |
| `d087bb7` | 原实验报告、诊断图及复现说明。 |

| 配置 | V1 实际在线训练 | V2 实际离线训练 |
|---|---|---|
| 输入与网络 | 80 维，8 个动作，两层 128 单元 | 保持维数、特征顺序和动作含义，启用 state-2-resource 并重新初始化网络与 Adam |
| Token 参考 / 失败惩罚 | 40,000 / 2 | 200,000 / 3 |
| 累计 Token 与模型历史 Token EMA | min(1, n/40,000) | n/(n+200,000)；输入长度估计仍按 40,000 缩放 |
| 数据与更新 | 949 个环境步，500 步 warm-up，450 次梯度更新 | 0 个新环境步，直接使用固定训练子集，2,000 次梯度更新 |
| 目标网络硬同步 | 每 500 个环境步 | 每 500 次梯度更新 |
| 输出上限 / 硬预算 | 强、弱、Judge 均 9,000；预算 null | 未来候选 16,000 / 9,000 / 16,000；预算 null；本阶段无推理请求 |

[核心实现原文](offline-dqn-v2/core-implementation.md)按构建与训练时实际 Git 版本摘录，可与 [生效配置](../runs/offline-dqn-v2/config_snapshot.json) 和 [数据清单](../runs/offline-dqn-v2/dataset/dataset_manifest.json) 交叉核对。

## 历史经验兼容性

71 个 Train 任务；70 个终局（43 成功、27 失败）；949 条提交经验全部保留，排除 0 条。最后一个任务的 13 步为非终局；第 14 步仅有 HTTP 200 和 429 回执，无新 Transition。已逐条确认 checkpoint 与轨迹相符，ID 唯一，同任务相邻状态及掩码连续，动作合法，终局只出现一次，非终局 next mask 非空，原奖励分量与真实 Agent HTTP 用量一致，无非有限数值。无 Validation/Test ID。未补写未知用量。数据中 949 步用量均已知，所有终局有原始质量数值（无草稿沿用原规则 0）。

运行期的 5 个代码版本均有相同的 80 维字段、动作、奖励与可核实的资源记忆。边界由 manifest.code_revisions.after_committed_steps 逐步关联。早期与后期的提示上下文、工具关闭和失败修复会改变行为分布。保留版本标签、记录真实转移；并不假定它们服从同一转移概率。

| 运行提交 | 主要运行条件 | 训练步数 | 诊断步数 |
| --- | --- | --- | --- |
| 6e39948b | 初始协议 | 83 | 0 |
| b8a2a169 | 修订草稿反馈 | 83 | 0 |
| 46176a56 | 最后一轮工具关闭 | 165 | 0 |
| 75a1342d | 清除过时错误反馈 | 404 | 0 |
| fba474f8 | 限制截断回复历史 | 49 | 165 |

正式训练原始候选、动作结果、论文摘要、Prompt 与 Judge 全部保留。Dataset A 等权使用全部合格经验；Dataset B 以同一表的 weight_b 提供可复现的敏感性视图，仅对最终截断且耗尽请求的 3 步降至 0.25；其余权重 1。未用 B 训练，未删减轨迹。Agent 发生 153 次 HTTP 截断（强 144、弱 9），涉及 134 步，128 步取得有效产物，3 步在最后请求截断后耗尽尝试，另 3 步最终因证据引文错误失败。Judge 42 次截断涉及 42 个终局，均保留重试后的实际分数。retry_count 剔除正常工具往返；Agent 与 Judge 后续请求另计。截断后的已知请求用量是观察量，无法归因为改变上限就能节省的开销。

## 资源、Reward 与状态

V2 在原配置上覆盖 token_reference=200000、failure=3，保持 alpha=beta=1、mismatch=.3、step=.02、final_quality=3、γ=.99，四项进度权重为 .20/.35/.15/.30。任务预算始终 null。输出候选配置为强 Agent/Judge 16,000、弱 9,000，保持 DeepSeek-V4.1-Flash high、Qwen3.8-27B thinking off。16,000 的服务端支持及效果均为 unverified，历史仍按 9,000 时的实耗计算。覆盖优先级为角色、档位、默认值，显式探针 cap 独立。

70 个完整历史 Episode 的用量（含失败任务；Judge 列包含无稿的 0）。参考值 200,000 按 Agent 工作流尺度设定，Judge 费用单列。

| Token 来源 | Mean | Median | P25 | P75 | P90 | Max |
| --- | --- | --- | --- | --- | --- | --- |
| agent | 223121 | 208826 | 169164 | 267365 | 323663 | 430585 |
| judge | 36678 | 43874 | 23930 | 46811 | 47929 | 49350 |
| all | 259799 | 251149 | 208023 | 303812 | 358978 | 454507 |

每条历史转移按下式重算，T 取该步 Agent 的服务端总用量，含推理和重试，Judge 另计。P 的四项分别对应检索、总结、校验、写作。

```text
V2 r = (P_after − P_before) − T/200000 − 0.3 × I(mismatch=true) − 0.02
       + I(done) × (3 × historical_final_quality − 3 × I(failed))
```

V1 使用同一函数，T 的分母为 40,000，失败项系数为 2。样本 SD 在本文统一使用总体标准差（ddof=0）。

进度沿用历史当期黑板 P_after−P_before。无改善的重复执行进度项为 0，上游失效可使差分为负。检索进展依赖已选数量，总结形式和证据子串不足以确认语义，校验者自报通过也不能证明事实正确。只有明确 mismatch=true 扣分。确认错配 234、确认非错配 0、未知 715，评价覆盖 24.66%。终局仅一次加 3×历史质量并对失败扣 3，有稿失败者保留原评分。

| Reward 配置 | 步均值 | 步中位 | 步 SD | 终局任务总回报均值 | 中位 | SD | 成功均值 | 失败均值 | 成功回报胜率¹ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| V1 | -0.3241 | -0.3607 | 0.6612 | -4.3031 | -4.3018 | 3.0604 | -2.4703 | -7.2220 | 0.9647 |
| V2/100000 | -0.1016 | -0.1450 | 0.6027 | -1.3420 | -0.4094 | 2.5941 | 0.5286 | -4.3211 | 1.0000 |
| V2/200000 | -0.0180 | -0.0772 | 0.5921 | -0.2264 | 0.8551 | 2.3601 | 1.5283 | -3.0208 | 1.0000 |
| V2/300000 | 0.0099 | -0.0566 | 0.5900 | 0.1455 | 1.2414 | 2.2902 | 1.8615 | -2.5874 | 1.0000 |

¹ 从 43 个成功与 27 个失败历史任务各取一个比较总回报，平局计半。包含全部 949 步的逐步分布与仅 70 个终局任务的总回报分布分开统计。三种参考值仅重算奖励。组成如下（949 步加总）。

| 奖励项 | V1 | V2 默认 |
| --- | --- | --- |
| progress_reward | 63.1810 | 63.1810 |
| token_penalty | -396.9033 | -79.3807 |
| mismatch_penalty | -70.2000 | -70.2000 |
| step_penalty | -18.9800 | -18.9800 |
| terminal_quality_reward | 169.3110 | 169.3110 |
| terminal_failure_penalty | -54.0000 | -81.0000 |
| total_reward | -307.5913 | -17.0686 |

V2 状态版本 state-2-resource 保留原字段及顺序。累计成本和八档历史 Token EMA 均从原始已知费用重建，以 n/(n+token_reference) 平滑。输入估计、角色上下文和 complexity 沿用独立 40,000 比例尺，原始 input 各列未饱和；complexity 另含问题计数。其余不变特征取自决策当时归档的黑板编码，未从裁剪后的 1 倒推。仅在形成 next_state 前消费本步用量、产物有效性及当时反馈，按原 .1 EMA 递推全部跨任务记忆；校验每步两端的旧编码及最终原始记忆。终评不参与状态。V2 常量：questions, require_limitations, retrieval.strong.issues, writing.weak.issues, budget_remaining。

| 预决策状态 | 版本 | Mean | SD | Min | Max | 值为 1 比例 |
| --- | --- | --- | --- | --- | --- | --- |
| writing.strong.tokens | V1 | 0.9116 | 0.1126 | 0.0000 | 1.0000 | 0.2540 |
| spent | V1 | 0.8571 | 0.2972 | 0.0000 | 1.0000 | 0.7429 |
| writing.strong.tokens | V2 | 0.1589 | 0.0235 | 0.0000 | 0.2043 | 0.0000 |
| spent | V2 | 0.2924 | 0.1654 | 0.0000 | 0.6799 | 0.0000 |

用于上述 spent 的原始步前累计 Agent 用量（949 个状态）均值 100,314.1、中位数 84,070、SD 78,895.1，范围 0–424,849 Token。已扫描 V1/V2 的 state 与 next_state，全体 80 维均无 null、NaN 或 Inf。硬预算在业务上全部缺失，其特征以 −1 编码；715 个未知 mismatch 属于奖励标注。各维统计见 [state_comparison.csv](../runs/offline-dqn-v2/metrics/state_comparison.csv)。

## 离线训练与诊断

Train 内按实际执行顺序，以任务为单位前 57 个（784 步）训练，后 14 个（165 步）留出。跨任务累计 EMA 保留过去实际观测，这个切分防止诊断期反馈流入训练期。后段来自最终运行版本，诊断同时含时间/版本分布差异。V1 的既有权重曾接触这些历史任务，V1 比较仅描述动作倾向。

新建 online、target 和 Adam，80→128→128→8，batch 64，自 784 步中均匀采样。每批内不重复，跨批可复用；128,000 次抽样覆盖 784 条，诊断抽样 0。LR .0005，梯度裁剪 10，目标网络每 500 次梯度更新硬同步。采样种子 42。已验证 5 个 checkpoint 的计数、Adam、V1 schema 拒载及最终权重按在线 Policy 的 weights_only 路径读回；最大参数绝对变化 0.5478。checkpoint.steps=0 表示没有新环境步，离线计数在 progress.gradient_updates。

| 更新 | 子集 | 全集 Huber | TD MAE | TD P90 | 合法 Q 均值 | 合法 Q 最大 | 非法选择 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | train | 0.1215 | 0.2993 | 0.4421 | -0.0056 | 0.1479 | 0 |
| 0 | diagnostic | 0.1334 | 0.3092 | 0.4094 | -0.0010 | 0.1359 | 0 |
| 500 | train | 0.1343 | 0.3266 | 0.9424 | -0.0053 | 2.6392 | 0 |
| 500 | diagnostic | 0.1907 | 0.4005 | 1.2501 | 0.0312 | 1.8316 | 0 |
| 1000 | train | 0.2061 | 0.4808 | 1.2161 | 0.1641 | 3.4685 | 0 |
| 1000 | diagnostic | 0.2555 | 0.5499 | 1.2768 | 0.2231 | 2.8684 | 0 |
| 1500 | train | 0.1385 | 0.4155 | 0.8663 | 0.5847 | 3.9206 | 0 |
| 1500 | diagnostic | 0.1924 | 0.4955 | 0.9853 | 0.6806 | 3.1503 | 0 |
| 2000 | train | 0.1271 | 0.4129 | 0.8128 | 0.9544 | 4.5788 | 0 |
| 2000 | diagnostic | 0.2128 | 0.5364 | 1.0178 | 1.0975 | 3.5077 | 0 |

### 每 500 次更新与权重文件

单批 loss 和梯度范数在参数更新前测量；同一行的留出集指标在参数更新和 target 同步后测量。第 0 次尚无训练批次。

| 更新 | 单批 Huber | 裁剪前梯度范数 | 留出 TD MAE | 留出合法 Q 最大值 | Target | Checkpoint |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | — | — | 0.3092 | 0.1359 | 初始复制 | [update_0000.pt](../runs/offline-dqn-v2/checkpoints/update_0000.pt) |
| 500 | 0.0596 | 0.3499 | 0.4005 | 1.8316 | 硬同步 | [update_0500.pt](../runs/offline-dqn-v2/checkpoints/update_0500.pt) |
| 1000 | 0.0159 | 0.2966 | 0.5499 | 2.8684 | 硬同步 | [update_1000.pt](../runs/offline-dqn-v2/checkpoints/update_1000.pt) |
| 1500 | 0.0337 | 0.3866 | 0.4955 | 3.1503 | 硬同步 | [update_1500.pt](../runs/offline-dqn-v2/checkpoints/update_1500.pt) |
| 2000 | 0.0390 | 0.4170 | 0.5364 | 3.5077 | 硬同步 | [update_2000.pt](../runs/offline-dqn-v2/checkpoints/update_2000.pt) |

训练 mini-batch loss 首/末 100 次均值 0.1160/0.0327，裁剪前梯度范数最大 1.4364。每 100 次全量诊断，表中同步点在 target 复制后测量，标签随同步变化。最后留出集 TD MAE 高于初始化；损失未显示价值估计已稳定。

价值高估检查：P∈[0,1]，折扣进展增量之和至多 1−当前P，单次终局质量奖励至多 3，其余费用均非正。因此 4−P 是后续折扣回报的宽松上界。最终合法 Q 中训练子集有 11 项、诊断子集有 4 项超过该界。高 Q 和未执行动作的后果均需后续真实轨迹检验。

| 诊断集动作 | 允许状态 | 历史执行 | V1 贪心 | V2 贪心 |
| --- | --- | --- | --- | --- |
| retrieval.weak | 93 | 18 | 18 | 3 |
| retrieval.strong | 93 | 16 | 2 | 14 |
| summary.weak | 92 | 19 | 17 | 31 |
| summary.strong | 92 | 29 | 39 | 40 |
| verification.weak | 118 | 23 | 17 | 18 |
| verification.strong | 118 | 28 | 66 | 15 |
| writing.weak | 72 | 15 | 6 | 16 |
| writing.strong | 72 | 17 | 0 | 28 |

诊断集强模型选择占比（历史 / V1 / V2）为 54.5% / 64.8% / 58.8%。V2 与历史动作一致 48/165。不同动作没有实测成本或质量；历史成功率不能作为 V2 成功率。

### 角色、档位与风险判断

| 角色或档位 | 历史执行 | V1 贪心 | V2 贪心 | V2−V1 次数 |
| --- | --- | --- | --- | --- |
| retrieval | 34/165 (20.6%) | 20/165 (12.1%) | 17/165 (10.3%) | -3 |
| summary | 48/165 (29.1%) | 56/165 (33.9%) | 71/165 (43.0%) | +15 |
| verification | 51/165 (30.9%) | 83/165 (50.3%) | 33/165 (20.0%) | -50 |
| writing | 32/165 (19.4%) | 6/165 (3.6%) | 44/165 (26.7%) | +38 |
| strong | 90/165 (54.5%) | 107/165 (64.8%) | 97/165 (58.8%) | -10 |
| weak | 75/165 (45.5%) | 58/165 (35.2%) | 68/165 (41.2%) | +10 |

角色合计显示，V2 在这些状态上更频繁地选写作和总结，更少选校验。八个动作均有训练样本，但每个具体状态仅有一个动作有真实结果。V2 把强校验从 66 次减至 15 次，把强写作从 0 次增至 28 次；无法据此推算省下多少 Token 或综述有无改善。

| 问题 | 当前证据与结论 |
|---|---|
| Loss 异常或梯度爆炸 | 2,000 条单批 loss 均有限，范围 [0.0117, 0.2587]。最大裁剪前梯度范数 1.4364，未触及阈值 10。target 硬同步后 TD 误差呈跳升，解释 loss 时需考虑移动的训练标的。 |
| 过拟合 | 最终同一 target 下，训练集 TD MAE 为 0.4129，留出集为 0.5364，有泛化间隙。时间划分使留出集集中在最后一个工作流版本，现有实验无法分离过拟合、版本差异与 bootstrap 误差。 |
| Q 值高估 | 训练集和留出集分别出现 11、4 个合法状态–动作对超过 4−P 界限，已观测到局部价值高估。 |
| 策略退化 | 无 V2 新策略的真实执行或配对评审。不能判断策略退化或提升，历史稿件与用量仅是行为数据。 |

## 产物及下一次验证

| 离线更新 | checkpoint（运行根目录下） | SHA-256 |
| --- | --- | --- |
| 0 | checkpoints/update_0000.pt | 36290a97f226371dee0faf9baf8052dcc9a3d4e9a2e0d4c0e36df423dd6322a2 |
| 500 | checkpoints/update_0500.pt | 31571603dd82a341a7f836741ba7455841d4b021b46aca39ba7918bf72095a8f |
| 1000 | checkpoints/update_1000.pt | 5b27076896a4985a7fb5375798bfa8a9566453fbb4e8208cbef705f42ecab88b |
| 1500 | checkpoints/update_1500.pt | f2e611954b70863a341075ebcce34627eb08506a1111421df25eab293ffb1a19 |
| 2000 | checkpoints/update_2000.pt | 51635c4f5256fcedfacd9d8624c34f0e4face92cf1f061e453c99913366be909 |

dataset/ 保存原始 ID、版本、费用、分量和前后状态，metrics/ 保存全特征统计、奖励敏感性、每步优化、动作分布、抽样次数与完整性核查；logs/greedy_choices.jsonl 包含逐状态合法 Q。config_snapshot.json 与 manifest.json 分别定位有效参数、代码及数据哈希。所有优化曲线的横轴是离线梯度更新。

服务恢复后可在独立的新运行目录加载 V2 兼容配置和最终 checkpoint 的 weights_only，用配对的正式 Validation 任务检验真实质量、验收、总费用和截断率。先确认提供方接受候选上限；保留 V1 额度标记及现场。此次没有运行在线基线、敏感性数据训练或消融。

独立核验还使用归档的黑板与真实记忆调用在线 StateEncoder，71 个任务的最后已提交 next_state 全部 80 维逐值相同。对中断任务只在内存中恢复分派前的步计数。逐批复查 128,000 个抽样 ID；5 个 checkpoint 的计数和哈希均通过，并用面向未来在线运行的 V2 配置离线试载最终权重。

### 复核证据

原开发验收记录为 **31 项单元测试通过**。本次只读整理复核了全部 1,609 个原运行文件的 SHA-256、大小与修改时间，全部匹配；5 个 checkpoint 和数据清单所列文件的哈希也相符。本次没有重跑测试、训练或模型推理。

- [metrics/training_metrics.csv](../runs/offline-dqn-v2/metrics/training_metrics.csv) — 2,000 个训练批次、抽样 ID、loss、Q 和梯度范数
- [metrics/diagnostics.csv](../runs/offline-dqn-v2/metrics/diagnostics.csv) — 每 100 次的全训练子集与留出诊断
- [metrics/action_distribution.csv](../runs/offline-dqn-v2/metrics/action_distribution.csv) — 两子集八种动作的合法次数、历史及两种贪心选择
- [logs/greedy_choices.jsonl](../runs/offline-dqn-v2/logs/greedy_choices.jsonl) — 逐状态的实际动作、两个策略的选择、合法 Q
- [metrics/reward_comparison.csv](../runs/offline-dqn-v2/metrics/reward_comparison.csv) — 各参考值及成败分组的回报分布
- [metrics/state_comparison.csv](../runs/offline-dqn-v2/metrics/state_comparison.csv) — 逐维、逐版本、步前步后分布
- [metrics/episode_usage.csv](../runs/offline-dqn-v2/metrics/episode_usage.csv) — 历史终局任务用量
- [dataset/transitions.jsonl](../runs/offline-dqn-v2/dataset/transitions.jsonl) — 949 条逐步原始/重计 reward 和状态、截断标记
- [metrics/data_quality_report.json](../runs/offline-dqn-v2/metrics/data_quality_report.json) — 经验检查、Q 上界和采样覆盖
- [metrics/sampling_counts.csv](../runs/offline-dqn-v2/metrics/sampling_counts.csv) — 逐经验采样次数
- [metrics/verification.json](../runs/offline-dqn-v2/metrics/verification.json) — 真实黑板端点、回放与 checkpoint 核验
- [manifest.json](../runs/offline-dqn-v2/manifest.json) — 训练计数、时长、SHA-256 和 0 API 记录

![离线优化与诊断](offline-dqn-v2/optimization.png)

![奖励和资源状态重计](offline-dqn-v2/relabeling.png)

![诊断集动作与档位](offline-dqn-v2/choices.png)
