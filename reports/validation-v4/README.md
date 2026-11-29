# V4 配对验证结果

同一组 10 道 Validation 题分别由全弱固定流程、全强固定流程和 V3 贪心 DQN 执行。30 个 Episode 均已结束，共生成 29 篇综述。DQN 在 10 题上全部达到外部要求，全强和全弱分别有 5 题和 2 题达到要求。

| 策略 | 成稿 | 合规 | 平均 Judge 评分（0–1） | 每题平均 Agent Token |
|---|---:|---:|---:|---:|
| 全弱固定 | 9/10 | 2/10 | 0.6945 | 71,432 |
| 全强固定 | 10/10 | 5/10 | 0.8353 | 139,091 |
| V3 DQN | 10/10 | 10/10 | 0.8571 | 132,180 |

全弱有一题写作连续收到 HTTP 500、502，未生成综述。此题计入成稿率与合规率的分母。全弱的质量和完整 Agent 用量均值各有 9 个有效样本，其余两组各有 10 个。[逐题结果](metrics/paired_results.csv) · [各指标样本数、均值、中位数及标准差](metrics/comparison.csv) · [服务错误记录](metrics/failure_analysis.json)

**与全强逐题配对**，DQN 在 6 题的评分更高，在 7 题使用了更少的 Agent Token。平均评分差为 +0.0218，平均每题少用 6,911 个 Agent Token，约为全强均值的 5.0%。固定流程按检索、总结、校验、撰写四个阶段前进；DQN 可以补检索、返工及校验终稿。结果支持用当前冻结版本进入正式 Test，但 10 题的小样本仍不足以单独估计学习算法的贡献。正式 Test 尚未执行。后续已完成离线消融，按末步留出误差选出的 50 步同步候选尚无完整 API 评估结果（0/10）。本页的 DQN 分数均来自原 V3 的 500 步同步版本。[消融结果与候选验证进度](../offline-ablation-grid/README.md)[配对差值](metrics/paired_differences.csv) · [固定流程核对](metrics/fixed-stage-audit.csv) · [DQN 动作分布](metrics/action_statistics.csv)

**Token 口径。** 上表的 Agent Token 来自同济 AGI 网关每次 HTTP 响应的 Usage，合计四类 Agent 的输入与输出，包含有用量回执的重试。推理 Token 已包含在输出中。独立 Judge 的 Token 单列，仅在计算整场验证 API 用量时加入。共 264 次请求，262 次提供完整 Usage，合计已知 4,240,361 Token；两次失败请求的用量未知。实际费用需要对应账单或费率。[Agent 与 Judge 分项用量](metrics/token_statistics.csv)

![各验证任务的评分与 Agent Token 用量](plots/trade-off.png)

[任务清单](task_selection.json) · [评分图](plots/quality.png) · [Agent Token 图](plots/tokens.png) · [合规率图](plots/compliance.png) · [动作分布图](plots/actions.png) · [失败原因图](plots/failures.png) · [逐步决策](metrics/decisions.csv)

以上表格和图均随 Git 保存，来源为本地实验目录 `runs/validation-v4/`。原始 HTTP 回执、模型输出和逐题执行轨迹的本地索引见[完整交接报告](../validation-v4-handoff.md)。
