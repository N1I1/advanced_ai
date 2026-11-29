# V4 固定四阶段与 V3 DQN 真实验证

分支 `experiment/validation-v4`，报告生成时提交 `e24e74c6ec4f543733ccae5a6094374f20ec3e15`。同一套 10 道 Validation 题已形成 **10 组完整配对**，记录 264 次真实 HTTP 尝试。样本包含真实执行失败与不合规稿件。

## 协议与可复现性

正式 val 按种子 42 抽取 3 易、4 中、3 难，优先增加主题和指令类型覆盖，排除以前执行过的 val 题。三个组共享相同候选、证据和独立 Judge。任务难度仅在离线抽样与分析中读取。[任务清单](../runs/validation-v4/task_selection.json) · [冻结配置和 Prompt 哈希](../runs/validation-v4/config_snapshot.json)

强模型 DeepSeek-V4.1-Flash（high），弱模型 Qwen3.8-27B（thinking off），输出上限分别为 16,000、9,000。Judge 使用相同强模型、原始 30 篇论文和 V3 rubric。DQN 加载 V3 update_0500，使用同一冻结训练 EMA 初始化各题，ε=0，合法动作上取最大 Q，全程无梯度更新及 Replay 写入。原 V1/V2/V3 共 1891 份文件的 SHA-256 已复核。逻辑 Episode / HTTP 并发均限 3，Judge 共用全局信号量。已结束 Episode 的观测峰值 3；从最早启动到最后一次结束（或未结束题启动）跨度 62.0 分钟。

固定组一次检索、每五篇一批总结、一次非阻塞校验、一稿写作。合法可归属总结连同缺失字段、错误引文和核验问题一并保留。解析失败可恢复截断 JSON 中的完整数组成员，服务或校验异常记录后继续撰写。写作者看到原摘要、元数据、缺失和未检查状态。若检索未给出材料，写作者可读任务候选原摘要。两组使用相同控制逻辑；JSON/传输技术重试计费。DQN 保留原有质量门槛和终稿校验。比较反映模型档位、执行协议与策略的综合作用。

## Token 口径

策略成本使用 `agent_tokens`，累加检索、总结、校验、撰写阶段的每条 HTTP 回执（含有用量的重试和工具后续请求）。输入和输出相加，推理 Token 已含在 completion 中。终稿 Verification 属于工作流；独立 Final Judge 仅为实验评分，`judge_tokens` 单列。只有核算整次验证的 API 消耗时才相加为 `total_tokens`。DQN 的成本惩罚为该步四类 Agent 用量除以 200,000，取负；质量分参与终局奖励，Judge 的用量不参与成本惩罚。缺失 Usage 的全成本标为未知，监控中的已知消耗单独累计。主要成本图和质量–成本图均排除 Judge。

## 三组测量

| 指标 | all_weak | all_strong | dqn |
| --- | ---: | ---: | ---: |
| attempted | 10 | 10 | 10 |
| ended | 10 | 10 | 10 |
| generated | 9 | 10 | 10 |
| compliant | 2 | 5 | 10 |
| http | 72 | 80 | 112 |
| mismatch | 11 | 5 | 8 |
| assessed | 11 | 5 | 8 |
| truncations | 1 | 10 | 7 |
| responses | 70 | 80 | 112 |
| 生成率 | 90.0% | 100.0% | 100.0% |
| 总体验收合规率 | 20.0% | 50.0% | 100.0% |
| HTTP 输出截断率 | 1.4% | 12.5% | 6.2% |
| 按实际调用加权的错配评价覆盖率 | 19.0% | 8.3% | 8.7% |
| quality | 0.6945 | 0.8353 | 0.8571 |
| factual_accuracy | 0.7067 | 0.8290 | 0.8410 |
| research_coverage | 0.6978 | 0.8100 | 0.8250 |
| cross_paper_synthesis | 0.6833 | 0.8400 | 0.8550 |
| citation_accuracy | 0.8444 | 0.9360 | 0.9390 |
| instruction_compliance | 0.5278 | 0.8050 | 0.9090 |
| compliant | 0.2000 | 0.5000 | 1.0000 |
| agent_tokens | 71432.2222 | 139091.3000 | 132180.0000 |
| judge_tokens | 22685.1000 | 28455.4000 | 28908.4000 |
| total_tokens | 96637.8889 | 167546.7000 | 161088.4000 |
| reasoning_tokens | 8387.8889 | 55187.4000 | 50405.3000 |
| agent_calls | 5.8000 | 6.0000 | 9.2000 |
| http | 7.2000 | 8.0000 | 11.2000 |
| judge_http | 0.9000 | 1.1000 | 1.1000 |
| logical_steps | 4.0000 | 4.0000 | 9.2000 |
| mismatch | 1.1000 | 0.5000 | 0.8000 |
| coverage | 0.2458 | 0.0833 | 0.0687 |
| reworks | 0.0000 | 0.0000 | 2.2000 |
| latency | 239.2306 | 368.3966 | 419.4770 |

表头部为原始计数，其余行为已结束任务的均值。HTTP、截断、已评价错配计数包含已落盘的中断尝试。覆盖率为单题已评价/实际调用次数，unknown 保留，服务故障不判错配。截断分母为成功 HTTP 回执。无可读稿的任务计入未生成及不合规，质量未知。质量均值只覆盖实际 Judge 评分；缺失 Usage 的全成本未知，已知成本另列。生成与外部验收分离，验收以合法候选 ID、英文正文、1,350–1,650 词、10–15 篇引用及段落/标题结构共同判定。内部失败可仍有可评分的草稿。各项样本数、均值、中位数及样本标准差见 [统计 CSV](../runs/validation-v4/metrics/comparison.csv)。

## 逐题配对

每格依次为质量、四类 Agent 的 Token、外部合规。

| 任务 / Topic | all_weak | all_strong | dqn |
| --- | ---: | ---: | ---: |
| ac2df85326f07843d481 / continual | 0.6945 / 70325 / 未通过 | 0.9080 / 104485 / 通过 | 0.9425 / 98760 / 通过 |
| 92ffee8fa61aaa5ee385 / compression | 0.7970 / 78118 / 未通过 | 0.7600 / 187520 / 未通过 | 0.8760 / 83200 / 通过 |
| 8bfeca4b73bc7598ff12 / reasoning | 0.6400 / 85142 / 未通过 | 0.8305 / 143040 / 未通过 | 0.8870 / 126725 / 通过 |
| bfe45b9e74e709ab22c0 / collaboration | 0.7885 / 76300 / 通过 | 0.8800 / 99207 / 通过 | 0.7700 / 127728 / 通过 |
| 4d65df751d1a8b2ca578 / xai | 0.7005 / 80557 / 未通过 | 0.7710 / 183697 / 未通过 | 0.8995 / 256715 / 通过 |
| 76be5437ed14a6936676 / vlm | — / — / 未通过 | 0.8750 / 143493 / 通过 | 0.8045 / 104108 / 通过 |
| 9ab9293ba98680a8b99b / drl | 0.7530 / 65350 / 未通过 | 0.7770 / 95370 / 通过 | 0.8465 / 81338 / 通过 |
| 910a911ded4de334bd6f / federated | 0.6200 / 75828 / 未通过 | 0.8515 / 140829 / 通过 | 0.8550 / 136887 / 通过 |
| bcac93a0ffe32cddcc7d / rag | 0.6870 / 34048 / 未通过 | 0.8575 / 112112 / 未通过 | 0.8525 / 134596 / 通过 |
| 973f4e06aae87219f56b / peft | 0.5700 / 77222 / 通过 | 0.8425 / 181160 / 未通过 | 0.8375 / 171743 / 通过 |

[逐题原始数值](../runs/validation-v4/metrics/paired_results.csv) · [同题差值与有效配对数](../runs/validation-v4/metrics/paired_differences.csv) · [Agent 和 Judge 用量](../runs/validation-v4/metrics/token_statistics.csv)

## DQN 调度行为

实际 92 步，强模型 61 步。角色计数 {'retrieval': 20, 'summary': 35, 'verification': 22, 'writing': 15}。合法动作数量分布 {2: 15, 4: 27, 6: 39, 8: 11}，多角色同时合法 77 步。补检索 9 次，其中入选列表未改变 6 次。同一目标及其版本重复校验 0 次，此前已生成有效校验的有 0 次。写作时上下文中的可用总结少于所选论文数 1 次，已核验通过数不足 11 次。所选 Q 超过折扣回报保守上界的有 2 次；这些是诊断线索，缺乏同状态替代动作的反事实结果。八种动作与每步掩码计数见 [动作统计](../runs/validation-v4/metrics/action_statistics.csv) 和 [决策明细](../runs/validation-v4/metrics/decisions.csv)。

## 完整轨迹与案例

[逐题目录索引](../runs/validation-v4/trajectories/index.csv)列出每题 HTTP、工具、失败与重试、产物及 Judge。固定组 stage-*-batch-*.json 保存实际材料与响应；DQN steps.jsonl 还包含 State、掩码、Q、Reward、Next State。

- all_weak 通过样例：1350 词、15 篇引用、Judge 0.7885，内部状态 four_stages_dispatched。[bfe45b9e74e709ab22c0](../runs/validation-v4/all_weak/bfe45b9e74e709ab22c0/result.json)

- all_weak 未通过样例：894 词、14 篇引用、Judge 0.6945，内部状态 four_stages_dispatched。[ac2df85326f07843d481](../runs/validation-v4/all_weak/ac2df85326f07843d481/result.json)

- all_strong 通过样例：1506 词、15 篇引用、Judge 0.9080，内部状态 four_stages_dispatched。[ac2df85326f07843d481](../runs/validation-v4/all_strong/ac2df85326f07843d481/result.json)

- all_strong 未通过样例：2021 词、0 篇引用、Judge 0.7600，内部状态 four_stages_dispatched。[92ffee8fa61aaa5ee385](../runs/validation-v4/all_strong/92ffee8fa61aaa5ee385/result.json)

- dqn 通过样例：1460 词、14 篇引用、Judge 0.9425，内部状态 completed。[ac2df85326f07843d481](../runs/validation-v4/dqn/ac2df85326f07843d481/result.json)

- dqn 本次没有未通过样例。

## 图表

![quality](../runs/validation-v4/plots/quality.png)

![tokens](../runs/validation-v4/plots/tokens.png)

![compliance](../runs/validation-v4/plots/compliance.png)

![trade-off](../runs/validation-v4/plots/trade-off.png)

![actions](../runs/validation-v4/plots/actions.png)

![failures](../runs/validation-v4/plots/failures.png)

## 配对差异与运行质量

DQN 减去 all_weak 的逐题平均差为 质量 0.1684（n=9），Agent Token 63866.8889（n=9），Judge Token 6223.3000（n=10），全部 Token 67913.4444（n=9），合规比例 0.8000（n=10）。

DQN 减去 all_strong 的逐题平均差为 质量 0.0218（n=10），Agent Token -6911.3000（n=10），Judge Token 453.0000（n=10），全部 Token -6458.3000（n=10），合规比例 0.5000（n=10）。

all_weak 最长 Episode 为 8bfeca4b73bc7598ff12，5.8 分钟、4 个逻辑步骤。外部与内部失败标记 {'word_count_ok': 7, 'no_review': 1, 'judge_unavailable': 1, 'citations_ok': 1}。

all_strong 最长 Episode 为 973f4e06aae87219f56b，9.3 分钟、4 个逻辑步骤。外部与内部失败标记 {'word_count_ok': 4, 'citations_ok': 2}。

dqn 最长 Episode 为 4d65df751d1a8b2ca578，11.9 分钟、14 个逻辑步骤。外部与内部失败标记 {}。

先导 all_weak 遍历 3 个总结批次；组校验 passed=False，带入写作 14 篇总结、14 篇原始文献及 1 条校验问题，实际撰写 1 次。[写作输入与输出](../runs/validation-v4/all_weak/ac2df85326f07843d481/stage-4-batch-0.json)

先导 all_strong 遍历 3 个总结批次；组校验 passed=True，带入写作 15 篇总结、15 篇原始文献及 2 条校验问题，实际撰写 1 次。[写作输入与输出](../runs/validation-v4/all_strong/ac2df85326f07843d481/stage-4-batch-0.json)

成功 HTTP 返回的模型名称计数为 {'Qwen3.8-27B': 95, 'DeepSeek-V4.1-Flash': 167}。全程已知总消耗 4,240,361 Token，2 次缺失 Usage。时间跨度包含先导审查和调度等待。各组的步骤定义与返工权限不同，累计 Reward 仅用于 DQN 内部诊断。

请求受共享信号量限制为 3，单一 Episode 串行。用回执时间戳和单调时钟延迟直接相减得到的区间峰值为 4，同一 Episode 相邻回执最多有 0.108 毫秒的表观交叠；按实际串行顺序消除该交叠后峰值为 3。服务端没有提供独立的并发遥测。可复核的服务异常见 [逐次错误记录](../runs/validation-v4/metrics/failure_analysis.json)。

all_weak 任务 76be5437ed14a6936676 的写作请求收到 HTTP 500, 502。技术重试后仍无有效正文，该题计入未成稿和不合规，Judge 分数未知，服务错误不计为能力错配。

Token 来源为同济 AGI 网关 HTTP 响应的原始 usage。262 条回执同时提供输入、输出和总量，其中 0 条与输入加输出不一致。网关内部 tokenizer、与原厂账单是否逐项一致均未知。项目按阶段累加回执，没有用字数推算真实开销。非推理输出为 completion 减 reasoning，含 JSON 格式和其它生成文本。[接收原始字段](../src/review_system/provider.py) · [按阶段汇总](../src/review_system/environment.py)。

## 正式 Test 决策与局限

同题配对、权重隔离和协议核对均已完成，可将当前冻结版本提交一次正式 Test 以估计泛化表现。将本次结果用于选定版本后，应锁定 Checkpoint、任务清单规则、验收口径和两组基线。若决定依据验证结果继续修改系统，应先完成修改和新的验证，再使用 Test。

每个策略每题仅执行一次，10 道题不足以稳定估计各难度的独立效果。Judge 与强 Agent 同模型，证据仅限摘要。验证结论只适用于本次整套系统与执行协议，模型评分没有独立人工事实审计。本次没有执行正式 Test、额外学习或消融。

复核入口为 `uv run --offline --locked --no-sync python -m src.review_system.validation_report`。该命令只读取已保存的真实结果；`validation_v4 pilot/remaining` 是实际请求模型的入口。[本地测试结果](../runs/validation-v4/local-tests.log) · [运行批次 Git 版本](../runs/validation-v4/launches.json) · [完整 Manifest](../runs/validation-v4/manifest.json)
