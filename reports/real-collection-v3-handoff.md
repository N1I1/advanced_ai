# V3 真实经验与调度器交接

分支 `experiment/real-collection-v3`，分析时的代码提交 `c29faddcf06b4cf4f5eaafee20e282305583c213`。20 道新增 Train 题中已有 **20 道结束、16 道通过、209 条已提交环境步**。账户额度停止标记为 False。采集期间使用冻结的 V2 update 2000，ε 为 0.4。观察到的综述、Token 和评分均来自该行为策略。当前尚无 V3 微调后策略的真实测试结果。

## 配置与运行现场

- `configs/real-collection-v3.json` 继承 V2 的 80 维 State、八动作、200,000 成本参考量和完整 Reward。Agent 仅从同一任务读取公开证据；写作和校验使用同一 1,350–1,650 词范围。单题最多 25 步，返工上限 2。
- 强模型和 Judge 请求上限 16,000，弱模型 9,000。更新凭据上的两个探针均返回完整 JSON 和 stop。强探针报告 27 个推理 Token，弱探针报告 0。Judge 与强模型使用相同配置。服务端实际强制上限未知。最初继承的旧凭据返回账户额度错误，已单独归档。探针共 3 次请求，已知 117 Token。
- 写作模板按任务章节规划目标篇幅，返工时注入实际字数、上下限、与目标的差额及校验反馈。Python 自动检查词数、引用、结构和逐条证据引文。精确字符串匹配不能确认语义真实性。角色信息查询仍有三轮工具、四次模型请求的预算。
- 任务清单有 20 个 Topic，难度 {'Hard': 5, 'Easy': 5, 'Medium': 10}，指令类型 {'Problem-oriented': 5, 'Overview': 4, 'Comparison': 4, 'Taxonomy': 4, 'Comprehensive': 3}。历史已启动任务也参与去重。私有难度只用于抽样。
- 先导并发 2，通过审查后并发上限 4。同一题的动作串行执行；全体 HTTP 共用信号量和额度标记。每批复制同一 EMA，以任务 ID、步号顺序归并。初始历史统计由 V2 入训的 784 步重放。V3 回执、黑板、随机选择概率和完整产物放在每个 Episode 独立目录，已提交请求可按请求标识恢复。
- 对 V1/V2 原始目录的 1637 份文件逐项复核 SHA-256，文件集合和内容均与任务开始时一致。V1 中断现场保留。

## 实际测量

| 指标 | V1 真实训练 | V3 增量采集 |
|---|---:|---:|
| Ended episodes | 70 | 20 |
| Committed steps (including partial) | 949 | 209 |
| HTTP attempts (including partial) | 1571 | 246 |
| Known API tokens (including partial) | 18455345 | 3401880 |
| HTTP missing usage | 1 | 1 |
| Output truncated / successful HTTP | 0.1242 | 0.0327 |
| Confirmed mismatch / committed steps | 234 | 28 |
| Mismatch evaluation coverage by step | 0.2466 | 0.1340 |
| Episode mean success | 0.6143 | 0.8000 |
| Episode mean quality | 0.8062 | 0.8306 |
| Episode mean agent_tokens | 223121.2000 | 142694.6842 |
| Episode mean judge_tokens | 36677.8714 | 25900.4000 |
| Episode mean total_tokens | 259799.0714 | 170094 |
| Episode mean reasoning | 50883.2143 | 45736.9474 |
| Episode mean tools | 4.9857 | 0.3500 |
| Episode mean http | 22.1000 | 12.3000 |
| Episode mean reworks | 10.3714 | 4.7000 |
| Episode mean steps | 13.3714 | 10.4500 |
| Episode mean seconds | 458.5425 | 512.4696 |
| Episode mean final_words_ok | 0.6377 | 0.9000 |
| Episode mean final_cites_ok | 0.9855 | 1 |
| Episode mean reward | -4.3031 | 1.6071 |
| Writing compliance / measurable writing steps | 0.3598 | 0.5250 |
| Citation compliance / measurable writing steps | 0.8963 | 0.9250 |

Episode 均值仅覆盖已结束题，每项排除该项未知值。total_tokens 一列合计已知回执，其余完整成本口径在缺失时留空。草稿合规率仅覆盖有可测草稿的题或步骤。V3 已接受的写作返工共 20 次，其中 5 次逐字返回上一版正文；失败终止原因计数为 {'no_legal_action': 4}。成功率覆盖所有结束题。HTTP 与环境步总量包含未完成题的已落盘记录。缺失 Usage 的行只计入请求数。V1 与 V3 的任务、策略和环境均有差别。各角色有效率度量产物通过结构检查的比例。

![真实采集分布](../runs/real-collection-v3/plots/collection-comparison.png)

已结束任务的首发至末次结束跨度 3911.2067 秒，实测同时活跃的已结束任务峰值 4，含批次间隔的吞吐为 18.4086 道/小时。

运行目录 `runs/real-collection-v3/` 下的 `metrics/` 保留逐次请求、逐步 Reward 分量、每题成本/时长、草稿长度、各动作占比与错误分类。完整请求、输出、校验反馈和草稿在 `collection/v3-<task_id>/`。正式 Validation/Test、全弱全强和消融均未运行。
- 成功样例 [v3-2f5f56affa89113d5a27](../runs/real-collection-v3/collection/v3-2f5f56affa89113d5a27/v3-2f5f56affa89113d5a27.md)，终止原因 `completed`。
- 失败样例 [v3-7bfaae8e5a8d5ab675a2](../runs/real-collection-v3/collection/v3-7bfaae8e5a8d5ab675a2/v3-7bfaae8e5a8d5ab675a2.md)，终止原因 `no_legal_action`。

## 离线适应与后续评估

仅合并原 Train 的 784 条历史经验与 V3 已提交且可计分的经验，原 165 条诊断经验独立保留。按回执记录完整 Prompt 哈希和模型配置。保留真实历史截断、失败和运行版本。每条 V3 经验核对动作掩码、时序、特征顺序及 Reward。见 `dataset/dataset_manifest.json`。

实际合并 **784 条历史 + 198 条 V3 = 982 条训练经验**。排除 11 条新增步骤。来源和逐条定位见 [合并清单](../runs/real-collection-v3/dataset/dataset_manifest.json)。

![V3 本地微调诊断](../runs/real-collection-v3/plots/fine-tuning.png)

实际本地 500 次更新，mps，1.26 秒，新 API 请求 0。Adam 重新初始化，学习率 0.0002，batch 64，第 500 步同步 Target。Checkpoint 位于 `checkpoints/update_{0000,0100,0250,0500}.pt`。诊断集固定在历史 Train。固定目标 TD MAE 0.5364 → 0.3342，移动目标 TD MAE 0.5364 → 0.4927，合法 Q 最大值 3.5077 → 3.5770。末次诊断有 3/750 个合法 Q 超过保守理论上界。对任意剩余步数，折扣进展之和至多 1−P，终局质量奖励至多 3，第一步固定成本 0.02，因此上界为 3.98−P。该诊断不能替代真实策略测试。

32,000 次 mini-batch 样本抽取中，来源计数为 {'full-train-epoch-01': 25597, 'real-collection-v3': 6403}。165 个留出状态中，贪心选择强模型的比例从 58.8% 变为 69.1%，非法选择为 0 次。参见 [每 25 步诊断](../runs/real-collection-v3/metrics/diagnostics.csv) 与 [逐步损失、梯度及新旧样本 TD](../runs/real-collection-v3/metrics/fine-tuning.csv)。

后续评估入口为 `uv run --offline --locked --no-sync python -m src.review_system.benchmark --help`。以相同的显式 val/test 任务 ID、冻结性能记忆、模型配置和 Judge 运行，可同时指定多个策略。DQN 评估采用 ε=0，测试经验不回写训练。全弱和全强均固定为检索、分批总结、一次校验、一次撰写四阶段，不返工。摘要每批最多五篇，故阶段数与 HTTP 请求数分别报告；无输入的阶段标记跳过。校验问题供撰写参考。Judge 独立评估。历史全弱全强允许回环，与新对照协议不同。各组同时报告共同的草稿合规率与独立质量分；DQN 工作流成功另要求最终校验通过，不能直接等同于固定组草稿合规。

## 服务商并发限制与缺失成本

第 4 批的弱模型写作遇到 HTTP 429。服务端明确报告套餐同时最多允许 3 个请求。该请求没有 Usage，重试的成功回执和输出均保留。调度器恢复自第 6 个已提交步骤，未重做已经完成的写作。随后最多并行 4 道题，全局 HTTP 并发上限调整为 3。权重、Prompt、Reward 和状态编码保持同一版本。见 [事件与回执](../runs/real-collection-v3/recovery/http-concurrency-incident.json) 和 [传输配置](../runs/real-collection-v3/transport_limits.json)。

受影响任务的第 6 步及后续有累计成本缺口的步骤仅保留在真实轨迹中，训练合并清单共排除 11 步。该题的 Episode Reward 和完整 Token 成本无法确定，已知消耗按成功回执汇总。套餐并发限流与账户积分耗尽分别记录。

离线复核覆盖 209 条已落盘环境步、209 条全局 EMA 观测及 4 个可加载的微调 Checkpoint。见 [完整性检查](../runs/real-collection-v3/metrics/integrity.json)。

本地测试 37 项通过，含固定四阶段、校验失败不返工、并行 DQN 评估不回写、额度停止和断点恢复。见 [测试日志](../runs/real-collection-v3/logs/local-tests.log)。
