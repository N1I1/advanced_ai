# 英文综述系统运行交接

正式任务从同一划分的公开 tasks 与 catalog 关联。运行时只读取当前任务的候选论文。Judge 与 Step Evaluator 单独持有 annotations。检索的 Precision@K 和 nDCG 依据 provisional 弱标签计算，语义正确性和未确认的错配以 null 保存。Judge 接收指令、原摘要、引文元数据、综述和评分规则。默认 Judge 与 Strong 使用同一模型，可能存在自我偏好。

## 运行

在仓库根目录执行。认证从进程环境 TONGJI_AGI_API_KEY 读取。运行目录包含提示词、公开论文文本、模型可见输出以及独立评估结果，留在本地。环境使用 Python 3.12 和 uv。

```sh
uv sync --locked
uv run python -m unittest discover -s tests
uv run python -m src.review_system.provider
uv run python -m src.review_system.runner --scheduler weak --run weak-example
uv run python -m src.review_system.runner --scheduler strong --run strong-example
uv run python -m src.review_system.runner --scheduler dqn --smoke --steps 25 --run train-example
uv run python -m src.review_system.runner --scheduler dqn --smoke --split val --from-checkpoint runs/train-example/checkpoint.pt --run val-example
uv run python -m scripts.audit_workflows runs/train-example runs/val-example
uv run python -m scripts.benchmark_dqn_device runs/train-example --transitions 2
```

默认读取正式 Train 的第一条任务，--index 可指定从零开始的索引。--episodes 控制任务数，后续任务按种子采样。--steps 是训练环境步数上限，先达到任务数或步数上限即结束。--smoke 将 batch 和 warm-up 调为 2，target 网络每 4 个环境步同步一次，默认 12 步。正式参数由 configs/workflow.json 给出。验证模式只载入权重，使用独立黑板与性能记忆，选择贪心动作，不写训练经验或更新权重。开发阶段保留 Test。

同一实验目录只允许一个写入进程。中断后使用同一命令恢复。达到采样上限后可在同一运行名下提高 --steps 和 --episodes，保留回放、优化器、当前任务与随机状态。Manifest 记录历次扩展。active.pkl 保存黑板与待提交动作，checkpoint.pt 保存在线网络、目标网络、Adam、回放、步数和随机状态。仅载入本机可信实验生成的 checkpoint。API 明确返回积分不足时，记录错误并保留中断位置。新版本同时写 runs/tongji-quota.json，后续请求读取同一个停止标记。确认积分恢复后将该标记归档改名，再执行原命令。支持从执行日志重放已收到的响应。网络中断发生在服务端处理与本地收到回执之间时，服务端实际消耗可能无法确认。若任何已执行调用缺少用量，费用及依赖它的数值奖励记录为未知，该步不加入回放。

## 调度与证据

|模块|职责与约定|
|---|---|
|data.py、artifacts.py|按公开 Schema 校验输入，定义 Pydantic 输出，按 arXiv ID 检查引文。默认使用任务自己的 requirements。显式设置 requirement_overrides 会同时更新本次运行的指令文字和约束。正式发布文件保持可复现。|
|agents.py、prompts/review|同角色共享 Prompt、Schema 和工具。上下文直接附上必需材料，可选工具请求通过 JSON 分派，Python 校验角色权限。最多 3 个工具轮、4 个 HTTP 请求。完整运行最长 25 步。|
|board.py|调度前确定每个角色具体可处理的对象。总结单组最多 5 篇。草稿依赖总结版本，检查依赖目标版本。修改上游材料会使下游校验或草稿失效。基线优先完成所有总结、逐组校验、写作和最终校验。动态调度可以在材料充足时提前写作。|
|evaluation.py|检索响应检查集合、数量和排名。总结检查指定论文、结构和原摘要引文。校验检查目标版本并记录问题证据。写作检查语言、字数与引文；独立 Judge 评估事实、问题覆盖、综合、引文、指令遵循五个维度。|
|state.py|12 个任务特征、24 个候选子任务特征、32 个执行历史特征、12 个工作流特征。相似度取本地 MiniLM 的单位向量点积。子任务复杂度由公开输入长度和已知问题数计算。历史是可观察产物有效率、Token、问题率和调用数。未设置预算时剩余比例编码为 −1。|
|environment.py、runner.py|reset、step、状态及动作掩码。单次 step 覆盖一次 Agent 的所有请求和工具调用。Judge 成本独立记录。由实际草稿生成参考文献列表，正文单独计字。|
|dqn.py|标准 DQN、Adam、Huber、FIFO 回放、定期复制目标网络。探索、贪心选择和非终止状态 Bootstrap 均应用动作掩码。设备 auto 优先 CUDA，其次 MPS，其次 CPU。|
|scripts/audit_workflows.py|复算每步奖励与 Token，核对状态衔接、动作合法性、唯一终止步、分离的 Judge 成本、验证环境隔离和训练曲线。|

配置文件还包括两个模型的请求参数、动作表、分角色工具权限、判分权重、奖励系数、最大步数、返工上限、DQN 超参数和运行目录。可用 --config 指向另一份 JSON。更换设备可设置 dqn.device。每次运行把生效配置、数据 Manifest 身份、Prompt 哈希、调度器和 Git 提交一起保存到 config_snapshot.json。强弱模型比较须控制任务、Prompt 版本和执行协议。

正文词数由正则统计英文词，去掉行内引用，参考文献列表由 Python 另存。默认约 1,500 词，允许 1,350–1,650 词，要求 10–15 篇唯一引文。英文稿沿用原研究问题与候选论文。中文 2,000 字版公开任务及私有标注已按原字节归档在 dataset/versions/zh-2000/{pilot,full}/，各自带 SHA-256 清单。

## 轨迹与奖励

运行目录中，steps.jsonl 的 episode_id 和 step_id 关联 api_calls、tool_calls、rewards、evaluations 及 training 事件。steps 含具体输入、版本、动作掩码、Q 值、输出、状态变化、终止原因；api_calls 含渲染后的提示词和服务端原始 usage。answer_tokens 用 completion 减 reasoning 得到，包含非推理的工具请求文本；字段缺失时保留 null。episodes.jsonl 分开汇总工作流和 Judge，Markdown 文件给出调度过程及带参考文献的综述。无草稿的失败保留轨迹。以每个 Episode 的 success 判断任务验收，manifest 的 complete 仅表示该实验进程已结束。

默认进展量按已选论文、具有原文证据的总结、有效校验覆盖、草稿合规程度加权，权重为 0.20、0.35、0.15、0.30。单步奖励为进展增量减去 Token/40,000、已确认错配的 0.3 和步惩罚 0.02。末步额外加入 Judge 质量的 3 倍，失败扣 2。无草稿时没有 Judge 评分，零代表其最终质量奖励贡献。日志中的 success 指工作流终止条件通过，句子级语义正确性仍需独立研判。

现有功能性错配判断侧重可证实的输出与要求违规。找出语义错误或校验遗漏需要独立审核。估计错配率时需同时报告被评价的调度比例。检查摘要引文是否原文出现只能验证来源，不能判定整条推论成立。摘要快照可能对应后续版本。训练历史、模型选择和质量统计应按独立实验目录隔离。
