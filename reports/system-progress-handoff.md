# 基于 DQN 的多智能体文献综述系统 · 中期审查与运行交接

**统计截点为 2026-11-29 10:15:41（上海）。正式训练因服务商额度耗尽暂停。** 已启动 71 个不同 Train 任务，70 个走到终局，43 个通过工作流验收。已提交 949 个环境步，Apple MPS 上的 Adam 已实际更新 450 次。经验、参数与中断点均可定位；当前证据支持“发生了学习更新”，不足以判断“学到更好的调度策略”。

本文面向独立审查者。以正式运行 `runs/full-train-epoch-01` 的逐次 HTTP 回执、逐步事件和序列化 checkpoint 为准。资源数据包含中断步已知用量；动作、状态和奖励的分母仅为已提交步。先导、探针、冒烟、恢复快照均单列，避免重复累计。使用 uv 从本地只读解析 JSONL、checkpoint 和现有发布数据。本次无网络评审、无 Agent 执行、无梯度更新，未触碰原运行目录。分位数用线性插值，标准差为总体标准差，缺失值保持空。

## 1. 代码版本、目录与完成状态

审查时分支 `master`，HEAD `70f4e010a90e693a036df63bb086edbd58f1a5ee`。审查前已跟踪文件无修改，另有用户未跟踪文件 `高级人工智能-作业4-DQN多智能体文献综述协作系统.md`。本次仅新增报告与可转交压缩包，不创建提交，保留审查对象的 HEAD。正式运行首次版本 `6e39948`，停止时 `fba474f`。两者之间有行为变更，不能用最终源码还原每个早期 prompt；样例保留各步当时的实际请求。本次没有重跑测试；前一轮本地 unittest 记录为 27 项通过，本表优先列真实运行证据。对停止版本至审查 HEAD 的 `src/review_system`、角色模板和 workflow 配置做 Git 差异核对，内容一致。

| 关键提交 | 影响 |
|---|---|
| `886cf03` | 英文 1,500 词版数据构建，正式发布版本见 dataset_manifest |
| `6e39948` | 全划分训练与逐 Episode 日志 |
| `54858a5`、`46176a5` | 返工时恢复草稿数值反馈；最后一次请求关闭工具 |
| `75a1342`、`fba474f` | 清除已解决的校验错误；缩短截断回复的重试历史 |
| `75f6c17`、`70f4e01` | 额度中断核验与已有 HTML 轨迹读本 |

正式运行 Manifest 记录的版本切换点在累计第 83、166、331、735 步之后。首个切换记录为包含修复的 `b8a2a16`。原运行状态文件 `status.json.git_commit` 指首次版本；停止版本取 `manifest.json.runtime_git_commit`。[运行清单](../runs/full-train-epoch-01/manifest.json)

```text
configs/                  数据与 workflow 的默认配置
prompts/review/           公共、四种角色、终评模板
src/data_processing/      论文和任务构建
src/review_system/        黑板、策略、推理客户端、环境、评价、训练
schemas/  tests/          数据 schema 和单元、集成测试
dataset/full/             正式发布：tasks、catalog、annotations、processed、review
dataset/versions/zh-2000/ 旧任务及私有标签，用于版本核对
scripts/                  验证、监控、性能与轨迹导出
runs/                     能力探针、先导基线、验证、正式训练、额度标记
runs/full-train-epoch-01/  checkpoint、任务顺序、状态、trajectories、recovery
reports/                  数据构建与训练报告，本审查附录位于 system-handoff/
```




| Module | Implementation Status | Test Status | Evidence | Known Issues |
| --- | --- | --- | --- | --- |
| 数据流水线 | 完成正式构建 | 有真实全量发布及结构验证 | dataset/full/{dataset_manifest,quality}.json；src/data_processing | 相关性为弱标签 |
| 四类角色与工具 | 已实现 | 四种角色均有有效真实产物；6 种工具实际执行 | agents.py、board.apply；task-and-artifacts.json | 通过格式和发布校验后，事实仍需独立判断 |
| Orchestrator / Blackboard | 已实现 | 949 个提交步，含版本失效、反馈、返工 | board.py；steps.jsonl.state_changes | 组内选择依次取队首 |
| Step Evaluator | 部分完成 | 机械和弱标指标已在各类步骤落盘 | evaluation.py:18；evaluations.jsonl | 语义错配多数未知 |
| Final Evaluator | 已实现独立调用 | 69 篇草稿取得完整评分 | evaluation.py:57；evaluator-prompts.md | 同模型家族，未做人类标定 |
| Reward | 已实现 | 949 步逐项重算，并与 replay 一致 | evaluation.py:82–110；reward-examples.jsonl | 未知错配不扣分 |
| DQN / Mask / MPS | 已实现并部分训练 | 确认梯度与参数变化、target 同步及历史恢复 | dqn.py；first-gradient-audit.json | 正式 checkpoint 的 held-out 策略效果未测 |
| Checkpoint / 额度保护 | 已实现 | HTTP 429 真实触发；已有离线恢复与回执复用核验 | quota-recovery-audit.json；environment.py；runner.py | 续训后的真实网络响应待积分恢复 |
| 固定基线/贪心验证 | 先导已完成 | 两个档位和 DQN 各有真实运行 | baseline-results.csv；reports/workflow/pilot.md | 样本少、版本不齐 |
| 任务级预算 / 难度自适应 | 预算字段与终止分支已实现 | 正式任务预算全空；无真实预算终止 | data.py、board.termination、state.py | 无 tight/normal/relaxed 实验 |
| 完整训练与泛化 | 未完成 | 正式 Train 尚余 210 个；正式 checkpoint 无独立验证或测试 | status.json、task_order.json | 单任务先导验证仅属于先导权重 |



原计划为按 seed 42 继续本轮 Train 遍历，完成后方可在独立论文池上评估。当前第 71 个任务第 14 步暂停，第 13 步是最后一次提交。中断属于账户额度事件，未标记成 Episode 失败。


## 2. 数据版本、论文隔离与真实任务

正式配置加载 `dataset/full`。3,261,651 行经读取，常规粗筛记录 550,603，2026 时间留出 141,684；49,928 篇被召回，102,986 对论文–细主题关联，9,600 篇进入实验池。20 Topic、80 Subtopic、400 Task。构建端质量状态为 `weak_labels_structurally_valid`。已核对全量发布 Manifest 自身 SHA-256 与训练快照一致；核验该清单中 19 个 dataset/full/ 产物的当前文件哈希，全部匹配。训练身份 `dataset_version` 是运行器记录的发布身份，见 effective-config；构建 commit 是另一标识。[发布 Manifest](../dataset/full/dataset_manifest.json) · [数据交接](dataset-handoff.md)




| 划分 | 任务 | 任务中不同候选论文 | 正文要求为英文 1,500 words 的指令 | 与旧版候选顺序不同的任务 | 与旧版四级标签不同的任务 |
| --- | --- | --- | --- | --- | --- |
| train | 280 | 4848 | 280 | 0 | 0 |
| val | 60 | 1059 | 60 | 0 | 0 |
| test | 60 | 1093 | 60 | 0 | 0 |



逐任务核对 30 个不同候选 ID，统一要求 1,500 英文词，运行时允许 1,350–1,650（含端点），引用 10–15 篇；每批总结最多 5 篇，尾批可不足 5。英文版沿用旧候选集合及顺序。按发布池复算，任意两划分的 paper_id 和已检测 duplicate_group 交集均为 0；这些检查无法排除漏检的语义近重复。全量读取 tasks、catalog 和 annotations 分属不同目录；训练仅含 Train。70 个终局任务覆盖 20 个 Topic、49 个 Subtopic、1,736 篇不同候选，计入中断任务后为 1,758。

数据加载器只投影 paper_id、title、abstract、authors、year、doi、categories、primary_category、first_submit_date、latest_version_date。任务私有难度、逐篇等级、负例类型、reference_key_points 等在 `Evaluator` 内按 task_id 查询。Agent 的工具和 StateEncoder 只读公开任务与黑板；Judge 收到 annotation 中的 evaluation_rubric。调度器训练可以得到评价产生的 reward。逐条检查 949 个已提交 input_context 及所有 Agent 请求的首份结构化 user 消息，未发现私有标签字段名。当前未见逐篇答案直接泄漏，过程中的校验反馈属于线上可获得的信息。[数据边界](../src/review_system/data.py) · [StateEncoder](../src/review_system/state.py)

正式版 12,000 个任务–论文位置的四级相关性仍来自 automatic_abstract_rule。与中文归档逐项比对没有等级变化；既有抽查指出 NQMIX 的困难负例有争议，未改标。抽查或 Judge 反馈不会回写标签。[抽查报告](quality.md)

论文、任务与标签记录的逐字段类型/来源见 [数据 Schema 交接](dataset-handoff.md)。附录收录已执行的 `episode-0059` 完整公开 Task、原样公开论文记录、对应完整私有 Annotation，以及同任务的四种有效产物、过程评价及失败样例。[实际 Task、Schema 实例和产物](system-handoff/task-and-artifacts.json)


## 3. 模型、传输与服务端实测

以下统计覆盖 1,570 个 HTTP 200 和 1 个无用量的 HTTP 429。temperature 在请求中省略，服务端默认值 unknown。




| Role/Tier | Requested Model | Actual Model（响应） | Thinking | Reasoning Effort | Temperature | Max Tokens |
| --- | --- | --- | --- | --- | --- | --- |
| Agent / weak | Qwen3.8-27B | Qwen3.8-27B | chat_template_kwargs.enable_thinking=false | 未设 | 未设 | 9000 |
| Agent / strong | DeepSeek-V4.1-Flash | DeepSeek-V4.1-Flash | thinking.type=enabled | high | 未设 | 9000 |
| Judge / strong | DeepSeek-V4.1-Flash | DeepSeek-V4.1-Flash | thinking.type=enabled | high | 未设 | 9000 |



810 次弱模型回执均报告 0 推理 Token，760 次强模型回执均报告正推理 Token，方向与请求一致。未看到模型名称错配。底层权重版本、high 档位是否被原样执行、温度默认值和服务端上下文上限均无独立回显。能力探针中两档显式 forced_tool 返回原生 tool_calls，自由选择的两次探针未返回工具；正式运行使用 json_object 加本地 schema 校验和文本工具协议。HTTP 超时 240 秒，并发 1。可恢复网络异常、429/特定 5xx 至多额外重试一次，按 2^attempt 秒退避且受剩余请求预算限制。单次调度最多 4 个 HTTP 请求，工具最多 3 轮。402 或命中额度文本时立刻登记停止标记并抛出 QuotaExceeded。

服务端返回 HTTP 429「套餐额度已用尽，且钱包积分为 0，无法继续调用；请等待额度刷新」。无用量字段，未计成零用量、无效产物或错配。

一次成功强模型请求的实际非消息参数和完整 Usage 如下；两个 Prompt 附录包含完整 messages。


```json
{
  "episode": "episode-0000",
  "step": 1,
  "parameters": {
    "model": "DeepSeek-V4.1-Flash",
    "thinking": {
      "type": "enabled"
    },
    "reasoning_effort": "high",
    "max_tokens": 9000,
    "response_format": {
      "type": "json_object"
    }
  },
  "actual_model": "DeepSeek-V4.1-Flash",
  "finish": "stop",
  "usage": {
    "prompt_tokens": 11345,
    "total_tokens": 16667,
    "completion_tokens": 5322,
    "prompt_tokens_details": {
      "cached_tokens": 0,
      "created_cache_tokens": 11008,
      "multimodal_tokens": null
    },
    "completion_tokens_details": {
      "reasoning_tokens": 4169
    }
  }
}
```


completion 包含 reasoning；优先取 completion_tokens_details.reasoning_tokens，缺少该结构时查 usage.reasoning_tokens。可见回答数量由 completion−reasoning 推导。cached_tokens 可空，不额外加入 total。强 Agent、弱 Agent、Judge 的 length 次数为 144、9、42；195 次均恰好生成 9,000 Token。[传输与回执](../src/review_system/provider.py) · [服务能力探针](workflow/provider-capabilities.json)


## 4. 四类 Agent 的输入、输出与异常

角色共有输入为英文指令、研究问题、focus_points、运行时要求。分派之前黑板决定具体对象，再按表组装。所有模型输出通过 artifacts.py 的 Pydantic 约束，未知字段禁止。下表列业务字段；输入由字典拼装；各字段在真实步骤中出现的次数和类型见 [输入结构统计](system-handoff/observed-agent-inputs.json)。完整嵌套类型、枚举、必填项与真实请求见 [Agent Prompt 与 Schema](system-handoff/agent-prompts.md)。




| 角色 | 初次输入 / 共享状态 | 输出与实际校验 | 返工时的输入 |
| --- | --- | --- | --- |
| Retrieval | 全部 30 篇公开论文、已有 selection、coverage_gaps | selected_papers / ranking / relevance_scores / selection_reasons / coverage_gaps；检查候选范围、10–15 篇、ID 和映射覆盖 | 存在自报 gaps 且尝试未耗尽时，可重选并替换 |
| Summary | 当批 assigned 论文与原始摘要 | summaries[]：问题、方法、机制、贡献、结果、局限、claims 和 evidence_quote；核对当批 ID 和逐字证据 | 该批各篇 previous、校验 issues、同一任务的失败信息 |
| Verification | 总结校验收当批产物与摘要；终稿校验收草稿、已有总结对应摘要和机械 checks | target_type/id/version、passed、issues（种类/严重度/证据/建议）；校验目标一致，禁止 passed 与重大问题并存 | 被修订的新版本重新进入待校验；无效回复可再试 |
| Writing | 当前未被判坏的 summaries、verified_ids、论文元数据 | review、cited_paper_ids、research_questions_addressed、limitations、unresolved_issues；发布后查字数/引文/语言/正文 | 带上一步草稿、机械差额、反馈；stale 草稿可作修订材料 |



总结校验移除终稿 requirements，把原始综述指令置入 review_assignment_for_context_only。两类校验的 current_assignment 实际文字见 [board.context](../src/review_system/board.py)。没有分别存储四个 initial/revision 模板；强弱共享角色文字、schema 和工具权限。公共规则、角色规则、引用格式从 common.txt 与对应角色文件加载，原文完整保存在附录；运行清单保存文件 SHA，每次请求保存 Prompt/schema 哈希。切换运行代码可能改变组装后的消息。

每次生成上限 9,000 Token，输入没有统一的 1,500 字符裁剪。明确 length、非空正文且 JSON 解码失败时，最终运行版本仅回传每份截断回复开头 1,500 字符，要求根据原任务与工具结果重生完整 JSON。普通解析/schema 错误回传可见答复和至多 1,500 字符错误详情。用尽请求仍无合规产物，记录该步无效；通过 schema 但黑板业务验证失败则结束该动作，后续可获 DQN 再分派。写作长度偏差也需后续重新调度，两档共享最多三次写作。示例 0010 三次正文为 1,292、1,983、1,812 词，第三次超长仍保留。[实际调度代码](../src/review_system/agents.py)


## 5. 工具权限、调用及成本

模型返回 JSON 形式的 tool 和 arguments 后，由同一调度内的 Python tool_call 执行。表中“未执行”指见到工具请求但无对应 tool 事件；包括关闭工具后的请求。错误为工具返回 error 对象，布尔 false 是证据检查的业务结果。紧随调用成本按同一步、同 stage 的下一次真实 HTTP 用量累计，不能解读为没有此工具就一定会省下的 Token。




| 工具 | 参数 | 返回 | 允许角色 | 实际执行 | 错误 | 未执行 | 后续已知 Token |
| --- | --- | --- | --- | --- | --- | --- | --- |
| check_evidence_quote | paper_id,quote | quote 是否是指定摘要子串 | summary/verification | 284 | 0 | 89 | 1577518 |
| check_requirements | review | 综述的实测合规字典 | verification | 4 | 1 | 0 | 51556 |
| count_words | text | 去引用后的词数 | writing | 30 | 0 | 2 | 589427 |
| get_claim | claim_id | 按 ID 找首条 claim 或 null | verification/writing | 0 | 0 | 0 | 0 |
| get_coverage_gaps | 无 | 当前 gaps | retrieval | 0 | 0 | 0 | 0 |
| get_paper_metadata | paper_ids | 去 abstract 的论文记录 | writing | 0 | 0 | 0 | 0 |
| get_papers | paper_ids | 原始公开论文数组 | retrieval/summary/verification/writing | 28 | 0 | 0 | 220406 |
| get_revision_feedback | target_id | 目标 issues[] | summary/writing | 0 | 0 | 0 | 0 |
| get_selected_papers | 无 | 已选 ID | retrieval | 1 | 0 | 0 | 14106 |
| get_summaries | 无 | 当前总结映射 | writing | 0 | 0 | 0 | 0 |
| get_summary | paper_id | 指定 ID 的当期 payload 或 null | summary/verification | 6 | 0 | 2 | 18902 |
| get_verified_summaries | 无 | 已通过的总结映射 | writing | 0 | 0 | 0 | 0 |
| search_candidates | query,top_k | 按 query 与标题摘要词交集取 top_k 篇 | retrieval | 0 | 0 | 0 | 0 |
| validate_citations | review | 同一合规字典 | verification | 0 | 0 | 0 | 0 |



工具白名单和精确参数名均在 Python 校验，读取范围限于当前黑板/论文，不提供写入、私有标签、跨任务或启动其他 Agent 的工具。get_summary 按通用 payload(key) 读取，接口名称比实际允许的黑板键窄；没有私有 Annotation 对象入口。工具参数或 ID 错误会转为 error 反馈。count_words 有一次相同步中完全相同的重复请求。一次 check_evidence_quote 后续请求用量未知。353 个真实工具事件均有后续请求（含一次 429）。逐工具调用数、重复与未知用量见 [统计](system-handoff/tool-statistics.json)，源码见 [agents.tool_call](../src/review_system/agents.py)。


## 6. Orchestrator、黑板、依赖与终止

GlobalState 的运行实体是 Blackboard，加上 RealEnvironment 的跨任务 memory、pending、started。完整实现见 [核心代码](system-handoff/critical-source-code.md)。




| 状态 | 实际存储及生命周期 |
| --- | --- |
| 任务/候选/资源 | task、rules、papers[id]、sims；step、tokens、unknown_usage、reason、history |
| 检索和队列 | selected 有序 ID 列表、gaps；attempts 按 selection、summary:ID、verify:ID:version、review 计数。每次 work() 重算队列 |
| 总结、claims、证据 | items[paper_id].payload，包含逐条 claim 与摘要引文；分组是当前 pending 按 selected 顺序取前 5 |
| 校验/未决问题 | checks 按父对象映射到 check:target 版本化产物；issues 保留严重度；另外保存按角色+分配对象的 validation_errors |
| 草稿和版本 | items.review；每个产物有 artifact_id、version、父 ID 和版本、创建动作和步、current/stale、payload |
| 执行者与资源记忆 | 跨任务 memory[action] 四值；每步 usage、评审 usage 单列；pending 保存预决策状态和未完成工作 |



DQN 选择角色和档位，黑板确定该角色本步具体分配。检索在未选择或仍有 gaps 且未用完次数时合法，可以替换论文。总结在缺失或被否决时合法，新工作与修订按已选顺序混排，未设全局返工优先。校验先检查未核验的 current 草稿，否则从未校验的当期总结取前 5；成功校验的同一版本不会因普通 DQN 决策而重复排队，失败输出可导致同一目标再试。写作要求至少 10 份未被判坏的当期总结；未校验总结可以使用，因此可跳过中间校验、提前写作。最终验收必须通过终稿校验。失败后在预算内可修订，不强制下一动作立即返工。预决策 features 与 mask 均由 work() 导出，执行时重新读取同一黑板。动作 ID 稳定，具体论文、目标版本和修订语义随状态变化。固定顺序仅用于固定基线。

更新某篇总结会撤销旧校验及共享该批校验的关联，将依赖它的草稿标 stale；修改入选顺序/集合或上游总结被判坏，也可能使草稿变 stale。新一版校验替换旧反馈，重大问题通过重新发布与校验关闭；无逐 issue 的独立真值或解决证明。旧版本并非全部保留在 items 内存中，历史版本可从逐步日志重建。未变的当期数目不会重复增加进度。

终止优先级为终稿通过、机械合规且父总结无已知坏项 → completed；任务预算耗尽 → resource_limit；达到 25 步 → step_limit；无合法工作 → no_legal_action。非额度服务错误另可设 service_error。单次无效输出或用尽返工次数本身均无独立终止代码；后者可使工作集合为空。正式运行 completed 43，no_legal_action 27，step_limit、resource_limit、service_error 及其他终局均 0；quota_exhausted 为 1 个开放任务的运行中断。没有把 429 算成任务失败或训练负例。[规则实现](../src/review_system/board.py) · [环境提交](../src/review_system/environment.py)


## 7. Step Evaluator 与独立终评

过程评估先验证完整产物，无效则 mismatch=true。检索对已选且在 ranking 的去重 ID 计算 Precision@K（等级 ≥2），nDCG 用 (2^grade−1)/log2(rank+1)，理想排序取全部候选中相同 K 的最高等级。相关性来自任务弱标，无在线去噪；coverage_gaps 来自 Agent 自报，未独立测研究问题召回率。总结记录批次覆盖、非空 core_method 数和摘要原文子串匹配；该匹配不能识别“原文片段存在，但推断错误”。校验记录当前目标、所报 issue 数、source_evidence 是否命中任一候选摘要，黑板使用模型的 passed 及严重度一致性；缺少独立错误清单，无法计算漏报率/误报率。写作检查基于正则的英文/词数、引文集合与当前可用证据和数量界限、独立参考文献节；逐步阶段不独立测事实或研究问题覆盖。一次有效校验产物可以判目标不通过，两种“成功”不可混算。




| 来源 | 指标 | 适用边界 |
| --- | --- | --- |
| 客观/机械 | 版本匹配、ID 集、字数、引文集合、字面引文匹配 | 可复核；语言启发式不能保证英文质量 |
| 弱监督 | Precision@K、nDCG | 相关性标注争议会传入数值；这两项不直接进入 P(s) |
| Agent 自报 | gaps、passed、issues、research_questions_addressed | 自报内容及其存在可验证，事实正确性未确证 |
| 独立 LLM 调用 | Judge 五维终评 | 同一强模型配置，缺少人类或异模型对照 |
| 未测 | Verify 的召回/精确率、每篇 claim 的语义真实性 | semantic_correctness 在过程记录中为空 |



同一个实际执行过的检索步的完整过程评价如下。四种角色的同源样例见 [task-and-artifacts.json](system-handoff/task-and-artifacts.json)。


```json
{
  "artifact_valid": true,
  "semantic_correctness": null,
  "mismatch": null,
  "precision_at_k": 0.8666666666666667,
  "ndcg": 0.8697049301860722,
  "source": "provisional rules"
}
```


### Final Judge 的证据与盲法

终局一次性提交原任务指令、研究问题、requirements、全部 30 篇原始候选含摘要、整篇最终综述、实测机械检查、稿件列出的已引用论文元数据、私有标签中的任务级 rubric、评分维度权重。未显式发生成模型、档位、DQN 策略、实验组、reward、检索四级标签或轨迹。文本自身可能透露风格。Judge 能对照候选摘要、查遗漏和无证据推断；没有正文、独立答案或人工裁判，不能验证超出摘要的细节。强模型同时承担执行与终评，潜在同源偏差未做盲测量化。common + judge.txt 的所有字句、真实 user payload、生成函数与输出 JSON Schema 均见 [评审附录](system-handoff/evaluator-prompts.md)。

五维各自限定在 [0,1]，加权求和；权重依次为事实准确性 .30、研究覆盖 .25、跨论文综合 .25、引文准确 .10、指令合规 .10。需给 major_errors、evaluation_reason、evidence；没有分档锚点及校准样例。无草稿直接 0，无有效 Judge/运行错误导致 quality=null、终局 total_reward=null 并跳过 replay；额度异常优先暂停。实际 69 篇有稿均得到分数，1 个无稿按规则 0。裁判遇到 length 的 42 个任务都重试取回评分，Judge 额外 Token 不扣到执行者头上。




| Episode / review 版本 | 事实 | 覆盖 | 综合 | 引用 | 合规 | 综合分 | Judge Token | HTTP 累计秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| episode-0059 / v1 | 0.55 | 0.55 | 0.7 | 0.95 | 0.75 | 0.6475 | 49077 | 64.9816 |
| episode-0010 / v3 | 0.78 | 0.85 | 0.82 | 0.9 | 0.65 | 0.8065 | 23922 | 33.6985 |
| episode-0001 / v2 | 0.85 | 0.55 | 0.75 | 0.9 | 0.8 | 0.75 | 48927 | 67.2988 |



上述三条完整理由、具体错误、证据及每次请求耗时均在评审附录。69 篇综合分均值 0.818、SD 0.073、范围 0.6115–0.951、中位数 0.837。引用准确均值 0.951、SD 0.045，分布较集中。43 篇验收通过者平均 0.837，26 篇有稿但未通过者平均 0.786；字数不合规的 25 篇均值 0.784，合规 44 篇均值 0.837。字数/引文与其他质量因素共同变化，不能从分组差推导过度加权；也缺少人工事实错误等级以断言 Judge 普遍宽松。失败综述仍可得到较高质量分，应与验收结果并列阅读。例如 episode-0058 终稿字数达标、工作流未验收，Judge 综合 0.8490，事实维度 0.780。该 Judge 的首条具体意见是「[2408.09240] is incorrectly described as not specifying backbones; its abstract explicitly reports experiments on SD1.5 and SDXL.」。意见属于模型判断，尚无人类复标。


## 8. Reward 与进度

实际每步奖励如下，其中 T 是本步 **Agent** 所有 HTTP 请求的 provider total_tokens，包含输入、可见输出、推理、工具往返及重试。Judge 单独计量。T 或必要的终局质量未知时，total_reward 保持 null，训练器跳过该经验。额度拒绝的当前步尚未提交。

```text
r = (P_after − P_before) − T/40000 − 0.3 × I(mismatch=true) − 0.02
    + I(done) × (3 × final_quality − 2 × I(failed))
```

令 N=max(1,已选篇数)，m=最低引用数 10，A=已选篇数，S=有当期且未被判坏的已选总结数，V=已通过的已选总结数，F=当前终稿通过校验的指示量。令 C 为英语、引用、词数、正文形式四个机械检查中通过的项数。无 current 草稿时 W=0，有稿时 W=(1+C)/5。

```text
P = 0.20 × min(1,A/m) + 0.35 × S/N + 0.15 × ((V/N + F)/2) + 0.30 × W
```

P ∈ [0,1]。合法检索一次最多已满足 10 篇，故检索项倾向于首次有效选择时直接到顶。P 不读私有等级，未通过语义核验的总结也可增加 S。上游失效、稿件变 stale、检查未通过可降低后续 P，返工也可恢复它。相邻差分不重复累计相同状态；无折扣求和时首尾抵消。TD 折扣对闭环奖励的影响尚无直接实验。实际差分没有乘 γ，终局也没有把势设为零；TD 用 γ=.99，因此不满足经典 γΦ(s′)−Φ(s) 的策略不变性条件。运行有步数/次数上限、返工有成本；没有证据证明学出了奖励循环。

本轮 mismatch 仅能确认 234/949（24.66%），其中检索 7、总结 57、校验 61、写作 109；其余 715 全为 null，显式 false 为 0。程序把“未发现可机械确认的错误”表示成 unknown；奖励只罚 true，未产生“匹配成功”标签。EMA success 却按产物 valid 更新，因此可能把合规失败的草稿计作产物成功。没有独立阈值判定强弱能力是否错配。普通服务错误的 mismatch 为 null，与额度暂停另行处理。[Reward 与进度](../src/review_system/evaluation.py) · [环境调用点](../src/review_system/environment.py)

正式运行依次汇总进展、Token、错配、步数、终局质量、终局失败六项，分别为 +63.181、-396.903、-70.200、-18.980、+169.311、-54.000。Token 惩罚在累计量上超过正向质量分；奖励的单位与权重由实验者定义，此现象本身不能证明模型形成了偏好。

强档执行者的截断涉及 129 个已提交步；按 seed 42 和已提交 replay 顺序重放采样索引，其中 128 个至少一次进入梯度批次。遇到截断的 42 个 Judge 终局步全部被采到。该核验只重放索引，没有执行优化。

### 真实步骤的逐项复算

列名单位为 Token 或 reward 分。完整数值、delta 与原始评价见 [reward-examples.jsonl](system-handoff/reward-examples.jsonl)。




| 场景 / Episode:步 | P 前 | P 后 | ΔP = 进展奖 | Token | 成本项 | 错配项 | 步项 | 终局质量项 | 失败项 | 总奖励 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 正常检索 episode-0059:1 | 0 | 0.2 | 0.2 | 35238 | -0.88095 | -0 | -0.02 | 0 | 0 | -0.70095 |
| 高消耗校验 episode-0052:9 | 0.815 | 0.815 | 0 | 125194 | -3.12985 | -0.3 | -0.02 | 0 | 0 | -3.44985 |
| 校验判定未通过 episode-0001:11 | 0.815 | 0.815 | 0 | 11768 | -0.2942 | -0 | -0.02 | 0 | 0 | -0.3142 |
| 草稿返工 episode-0010:13 | 0.815 | 0.815 | 0 | 46935 | -1.17338 | -0.3 | -0.02 | 0 | 0 | -1.49338 |
| 成功终局 episode-0059:7 | 0.733333 | 0.808333 | 0.075 | 46421 | -1.16053 | -0 | -0.02 | 1.9425 | 0 | 0.836975 |
| 失败终局 episode-0010:17 | 0.84 | 0.865 | 0.025 | 5736 | -0.1434 | -0 | -0.02 | 2.4195 | -2 | 0.2811 |



逐项用 before、after、usage、mismatch、quality、termination_reason 复算，949/949 通过绝对误差 1e−9 核验。70 个已结束任务各有且仅有一条 done；非终局的两个终局项恒零，最后一条 Transition 的 reward 和日志一致。无草稿终局质量项为零。


## 9. StateEncoder 的全部输入

下表索引从 0 开始，原始量、归一化与含义取实际 state.py，统计使用全部 949 条已提交动作**之前**的向量。估计输入成本以序列化字符数/4 表示；归一化后各列 clip 至 [0,1]，预算空值专设 −1。算术零和业务上“尚无观测”可能重合。历史跨训练任务保留，首次观测直接赋值，之后 EMA=0.9×旧+0.1×新；缺失用量保留旧值。次数为真实整数再用 n/(n+10) 压缩。线上公开任务、候选文本相似度和当前产物能供部署使用；评估需要固定训练历史初始化及候选 embedding 配置，不能混入未来测试反馈。下表 missing 是数值缺失，budget_remaining 的 −1 哨兵另计；本轮 100% 无业务预算。




| Index | Feature name | Source | Raw range | Normalization | Meaning | Mean | SD | Min | Max | Missing rate | Zero rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | type.Overview | task.instruction_type | 0/1 | one-hot | Overview | 0.164384 | 0.370623 | 0 | 1 | 0 | 0.835616 |
| 1 | type.Taxonomy | task.instruction_type | 0/1 | one-hot | Taxonomy | 0.192835 | 0.394524 | 0 | 1 | 0 | 0.807165 |
| 2 | type.Comparison | task.instruction_type | 0/1 | one-hot | Comparison | 0.143309 | 0.350387 | 0 | 1 | 0 | 0.856691 |
| 3 | type.Problem-oriented | task.instruction_type | 0/1 | one-hot | Problem-oriented | 0.317176 | 0.465377 | 0 | 1 | 0 | 0.682824 |
| 4 | type.Comprehensive | task.instruction_type | 0/1 | one-hot | Comprehensive | 0.182297 | 0.386089 | 0 | 1 | 0 | 0.817703 |
| 5 | questions | task.research_questions | 0…N | n/10 | 研究问题数 | 0.2 | 0 | 0.2 | 0.2 | 0 | 0 |
| 6 | require_comparison | task.requirements | 0/1 | identity | 要求方法对比 | 0.325606 | 0.468601 | 0 | 1 | 0 | 0.674394 |
| 7 | require_limitations | task.requirements | 0/1 | identity | 要求局限 | 1 | 0 | 1 | 1 | 0 | 0 |
| 8 | input_estimate | task.candidate_input_token_estimate | ≥0 | n/40000 | 估计候选输入 | 0.26471 | 0.0164565 | 0.227275 | 0.308475 | 0 | 0 |
| 9 | cosine_mean | board.sims | −1…1 | (mean+1)/2 | 问题和候选文本平均余弦 | 0.636286 | 0.0325093 | 0.568479 | 0.712381 | 0 | 0 |
| 10 | cosine_std | board.sims | 0…1 | population std | 相似度离散度 | 0.0966198 | 0.0198418 | 0.0542822 | 0.14655 | 0 | 0 |
| 11 | cosine_boundary | board.sims | 0…2 | s[14]−s[15]，缺项为0 | 选取边界处分数差 | 0.00958822 | 0.00948653 | 1.1459e-05 | 0.0529766 | 0 | 0 |
| 12 | retrieval.available | board.work/context/attempts | 0/1 | bool(ids) | 有合法子任务 | 0.435195 | 0.495783 | 0 | 1 | 0 | 0.564805 |
| 13 | retrieval.pending | board.work/context/attempts | ≥0 | n/30 | 总结缺失或被拒数、校验未查对象数；其他角色取分配对象数 | 0.0145065 | 0.0165261 | 0 | 0.0333333 | 0 | 0.564805 |
| 14 | retrieval.input | board.work/context/attempts | ≥0 | len(json.dumps(context))/4/40000 | 待执行角色输入估计 | 0.147616 | 0.168569 | 0 | 0.38555 | 0 | 0.564805 |
| 15 | retrieval.complexity | board.work/context/attempts | ≥0 | input+各分配对象反馈条数/10 | 基于长度和问题数的复杂度代理 | 0.147616 | 0.168569 | 0 | 0.38555 | 0 | 0.564805 |
| 16 | retrieval.rework | board.work/context/attempts | ≥0 | tries/2 | 分配对象最大已尝试数；写作/检索按角色计 | 0.828767 | 0.30611 | 0 | 1 | 0 | 0.0748156 |
| 17 | retrieval.revision | board.work/context/attempts | 0/1 | bool(ids and tries) | 当前待办曾尝试 | 0.360379 | 0.48011 | 0 | 1 | 0 | 0.639621 |
| 18 | summary.available | board.work/context/attempts | 0/1 | bool(ids) | 有合法子任务 | 0.576396 | 0.494129 | 0 | 1 | 0 | 0.423604 |
| 19 | summary.pending | board.work/context/attempts | ≥0 | n/30 | 总结缺失或被拒数、校验未查对象数；其他角色取分配对象数 | 0.170952 | 0.179894 | 0 | 0.5 | 0 | 0.416228 |
| 20 | summary.input | board.work/context/attempts | ≥0 | len(json.dumps(context))/4/40000 | 待执行角色输入估计 | 0.037899 | 0.0362184 | 0 | 0.249506 | 0 | 0.423604 |
| 21 | summary.complexity | board.work/context/attempts | ≥0 | input+各分配对象反馈条数/10 | 基于长度和问题数的复杂度代理 | 0.0449071 | 0.0923781 | 0 | 1 | 0 | 0.423604 |
| 22 | summary.rework | board.work/context/attempts | ≥0 | tries/2 | 分配对象最大已尝试数；写作/检索按角色计 | 0.0706006 | 0.202122 | 0 | 1 | 0 | 0.879874 |
| 23 | summary.revision | board.work/context/attempts | 0/1 | bool(ids and tries) | 当前待办曾尝试 | 0.120126 | 0.325109 | 0 | 1 | 0 | 0.879874 |
| 24 | verification.available | board.work/context/attempts | 0/1 | bool(ids) | 有合法子任务 | 0.662803 | 0.472753 | 0 | 1 | 0 | 0.337197 |
| 25 | verification.pending | board.work/context/attempts | ≥0 | n/30 | 总结缺失或被拒数、校验未查对象数；其他角色取分配对象数 | 0.175026 | 0.160953 | 0 | 0.533333 | 0 | 0.334036 |
| 26 | verification.input | board.work/context/attempts | ≥0 | len(json.dumps(context))/4/40000 | 待执行角色输入估计 | 0.112268 | 0.0913823 | 0 | 0.32595 | 0 | 0.337197 |
| 27 | verification.complexity | board.work/context/attempts | ≥0 | input+各分配对象反馈条数/10 | 基于长度和问题数的复杂度代理 | 0.112268 | 0.0913823 | 0 | 0.32595 | 0 | 0.337197 |
| 28 | verification.rework | board.work/context/attempts | ≥0 | tries/2 | 分配对象最大已尝试数；写作/检索按角色计 | 0.0558483 | 0.17643 | 0 | 1 | 0 | 0.900948 |
| 29 | verification.revision | board.work/context/attempts | 0/1 | bool(ids and tries) | 当前待办曾尝试 | 0.0990516 | 0.298731 | 0 | 1 | 0 | 0.900948 |
| 30 | writing.available | board.work/context/attempts | 0/1 | bool(ids) | 有合法子任务 | 0.407798 | 0.491425 | 0 | 1 | 0 | 0.592202 |
| 31 | writing.pending | board.work/context/attempts | ≥0 | n/30 | 总结缺失或被拒数、校验未查对象数；其他角色取分配对象数 | 0.0135933 | 0.0163808 | 0 | 0.0333333 | 0 | 0.592202 |
| 32 | writing.input | board.work/context/attempts | ≥0 | len(json.dumps(context))/4/40000 | 待执行角色输入估计 | 0.110404 | 0.142934 | 0 | 0.464469 | 0 | 0.592202 |
| 33 | writing.complexity | board.work/context/attempts | ≥0 | input+各分配对象反馈条数/10 | 基于长度和问题数的复杂度代理 | 0.143207 | 0.232684 | 0 | 1 | 0 | 0.592202 |
| 34 | writing.rework | board.work/context/attempts | ≥0 | tries/2 | 分配对象最大已尝试数；写作/检索按角色计 | 0.312434 | 0.415852 | 0 | 1 | 0 | 0.603793 |
| 35 | writing.revision | board.work/context/attempts | 0/1 | bool(ids and tries) | 当前待办曾尝试 | 0.224447 | 0.417217 | 0 | 1 | 0 | 0.775553 |
| 36 | retrieval.weak.success | memory.retrieval.weak | 0…1 | EMA | 产物有效率 | 0.935381 | 0.0805936 | 0 | 1 | 0 | 0.00316122 |
| 37 | retrieval.weak.tokens | memory.retrieval.weak | ≥0 | EMA/40000 | 调用成本 | 0.35293 | 0.0239019 | 0 | 0.391782 | 0 | 0.00316122 |
| 38 | retrieval.weak.issues | memory.retrieval.weak | 0…1 | EMA | 无效或存在反馈 | 0.061458 | 0.0610955 | 0 | 0.237061 | 0 | 0.157007 |
| 39 | retrieval.weak.invocations | memory.retrieval.weak | ≥0 | n/(n+10) | 历史调度次数 | 0.77351 | 0.167638 | 0 | 0.91453 | 0 | 0.00316122 |
| 40 | retrieval.strong.success | memory.retrieval.strong | 0…1 | EMA | 产物有效率 | 0.998946 | 0.0324443 | 0 | 1 | 0 | 0.00105374 |
| 41 | retrieval.strong.tokens | memory.retrieval.strong | ≥0 | EMA/40000 | 调用成本 | 0.462438 | 0.0259306 | 0 | 0.507372 | 0 | 0.00105374 |
| 42 | retrieval.strong.issues | memory.retrieval.strong | 0…1 | EMA | 无效或存在反馈 | 0 | 0 | 0 | 0 | 0 | 1 |
| 43 | retrieval.strong.invocations | memory.retrieval.strong | ≥0 | n/(n+10) | 历史调度次数 | 0.760426 | 0.177309 | 0 | 0.901961 | 0 | 0.00105374 |
| 44 | summary.weak.success | memory.summary.weak | 0…1 | EMA | 产物有效率 | 0.586501 | 0.189225 | 0 | 0.83541 | 0 | 0.0305585 |
| 45 | summary.weak.tokens | memory.summary.weak | ≥0 | EMA/40000 | 调用成本 | 0.201729 | 0.0367415 | 0 | 0.280355 | 0 | 0.0052687 |
| 46 | summary.weak.issues | memory.summary.weak | 0…1 | EMA | 无效或存在反馈 | 0.40823 | 0.186726 | 0 | 1 | 0 | 0.0052687 |
| 47 | summary.weak.invocations | memory.summary.weak | ≥0 | n/(n+10) | 历史调度次数 | 0.796277 | 0.170575 | 0 | 0.927007 | 0 | 0.0052687 |
| 48 | summary.strong.success | memory.summary.strong | 0…1 | EMA | 产物有效率 | 0.894243 | 0.157424 | 0 | 0.997058 | 0 | 0.00632244 |
| 49 | summary.strong.tokens | memory.summary.strong | ≥0 | EMA/40000 | 调用成本 | 0.314208 | 0.0288009 | 0 | 0.379022 | 0 | 0.00210748 |
| 50 | summary.strong.issues | memory.summary.strong | 0…1 | EMA | 无效或存在反馈 | 0.10365 | 0.15204 | 0 | 1 | 0 | 0.00210748 |
| 51 | summary.strong.invocations | memory.summary.strong | ≥0 | n/(n+10) | 历史调度次数 | 0.81684 | 0.153377 | 0 | 0.934641 | 0 | 0.00210748 |
| 52 | verification.weak.success | memory.verification.weak | 0…1 | EMA | 产物有效率 | 0.559978 | 0.134761 | 0 | 0.806977 | 0 | 0.0179136 |
| 53 | verification.weak.tokens | memory.verification.weak | ≥0 | EMA/40000 | 调用成本 | 0.427924 | 0.080211 | 0 | 0.651408 | 0 | 0.00737619 |
| 54 | verification.weak.issues | memory.verification.weak | 0…1 | EMA | 无效或存在反馈 | 0.6219 | 0.124429 | 0 | 1 | 0 | 0.00737619 |
| 55 | verification.weak.invocations | memory.verification.weak | ≥0 | n/(n+10) | 历史调度次数 | 0.814167 | 0.186248 | 0 | 0.939759 | 0 | 0.00737619 |
| 56 | verification.strong.success | memory.verification.strong | 0…1 | EMA | 产物有效率 | 0.988409 | 0.107036 | 0 | 1 | 0 | 0.0115911 |
| 57 | verification.strong.tokens | memory.verification.strong | ≥0 | EMA/40000 | 调用成本 | 0.374618 | 0.0649992 | 0 | 0.51088 | 0 | 0.0115911 |
| 58 | verification.strong.issues | memory.verification.strong | 0…1 | EMA | 无效或存在反馈 | 0.707591 | 0.13709 | 0 | 1 | 0 | 0.0115911 |
| 59 | verification.strong.invocations | memory.verification.strong | ≥0 | n/(n+10) | 历史调度次数 | 0.811037 | 0.182631 | 0 | 0.940476 | 0 | 0.0115911 |
| 60 | writing.weak.success | memory.writing.weak | 0…1 | EMA | 产物有效率 | 0.990516 | 0.0969212 | 0 | 1 | 0 | 0.00948367 |
| 61 | writing.weak.tokens | memory.writing.weak | ≥0 | EMA/40000 | 调用成本 | 0.377217 | 0.0588815 | 0 | 0.46452 | 0 | 0.00948367 |
| 62 | writing.weak.issues | memory.writing.weak | 0…1 | EMA | 无效或存在反馈 | 0 | 0 | 0 | 0 | 0 | 1 |
| 63 | writing.weak.invocations | memory.writing.weak | ≥0 | n/(n+10) | 历史调度次数 | 0.719855 | 0.215369 | 0 | 0.895833 | 0 | 0.00948367 |
| 64 | writing.strong.success | memory.writing.strong | 0…1 | EMA | 产物有效率 | 0.967837 | 0.104031 | 0 | 1 | 0 | 0.0105374 |
| 65 | writing.strong.tokens | memory.writing.strong | ≥0 | EMA/40000 | 调用成本 | 0.911584 | 0.112598 | 0 | 1 | 0 | 0.0105374 |
| 66 | writing.strong.issues | memory.writing.strong | 0…1 | EMA | 无效或存在反馈 | 0.0216252 | 0.0291853 | 0 | 0.131381 | 0 | 0.219178 |
| 67 | writing.strong.invocations | memory.writing.strong | ≥0 | n/(n+10) | 历史调度次数 | 0.721256 | 0.189392 | 0 | 0.88764 | 0 | 0.0105374 |
| 68 | selected | selected,papers | 0…30 | n/30 | 已选比例 | 0.449069 | 0.136297 | 0 | 0.5 | 0 | 0.0821918 |
| 69 | summarized | summaries | 0…selected | n/max(1,selected) | 已有当期总结比例 | 0.571648 | 0.391223 | 0 | 1 | 0 | 0.234984 |
| 70 | verified | checks | 0…selected | n/max(1,selected) | 已通过校验比例 | 0.224546 | 0.279651 | 0 | 1 | 0 | 0.536354 |
| 71 | pending_checks | checks | 0…selected | n/max(1,selected) | 未校验的当期总结比例 | 0.343635 | 0.319207 | 0 | 1 | 0 | 0.362487 |
| 72 | severe | feedback | ≥0 | n/10 | 按父项累加非 minor 问题，组内可重复 | 0.0273973 | 0.0865427 | 0 | 1 | 0 | 0.85353 |
| 73 | minor | feedback | ≥0 | n/10 | 按父项累加 minor 问题，组内可重复 | 0.171549 | 0.332839 | 0 | 1 | 0 | 0.763962 |
| 74 | rework_total | attempts | ≥0 | Σmax(0,次数−1)/25 | 按对象计返工，组内多篇可重复计 | 0.189884 | 0.220918 | 0 | 1 | 0 | 0.227608 |
| 75 | draft | items.review | 0/1 | identity | 存在 current 草稿 | 0.346681 | 0.475913 | 0 | 1 | 0 | 0.653319 |
| 76 | revised | items.review.version | ≥0 | version>1 | 曾产生修订版 | 0.224447 | 0.417217 | 0 | 1 | 0 | 0.775553 |
| 77 | spent | board.tokens | ≥0 | n/40000 | 累计执行用量，超过参考值饱和 | 0.857106 | 0.297165 | 0 | 1 | 0 | 0.0748156 |
| 78 | budget_remaining | task.token_budget,board.tokens | ≤1 或缺失 | max(0,1−spent/budget)；空为−1 | 剩余预算比例 | -1 | 0 | -1 | -1 | 0 | 0 |
| 79 | steps_remaining | board.step | 0…25 | 1−n/25 | 剩余步数比例 | 0.735638 | 0.180536 | 0.12 | 1 | 0 | 0 |



共有 80 维、0 个 NaN/Inf。常量为 questions=.2、require_limitations=1、retrieval.strong.issues=0、writing.weak.issues=0、budget_remaining=−1。spent 达到 1 的步占 74.3%，其后不再区分累计开销。缩放后的绝对量级受控，输入饱和与语义压缩值得关注。待执行角色有 available/pending/input/complexity/rework/revision；向量没有直接编码论文身份、完整事实内容或所有问题的描述，无法确保相同观测代表相同子任务。本样本 949 个预决策向量中有 949 个互异，观察到同向量但选中动作或分配对象不同的组数为 0。组级 issues 可能对同一反馈按多篇重复计数。[全特征机器读表](system-handoff/state-feature-schema.json) · [完整 Episode 的连续向量及名称](system-handoff/trajectory-examples.jsonl)


## 10. 动作、掩码与真实调度

ID 稳定。随机探索从合法列表均匀抽取，贪心在合法项上求最大 Q；target 网络对下一状态的非法 Q 填 −∞ 再求 max，终局置零，非终局全空会抛错。环境执行入口再次校验掩码。本轮非法动作 0、非终局 next 全空 0、终局 next 非空 0。[动作枚举](../src/review_system/actions.py) · [策略与 TD](../src/review_system/dqn.py)




| ID | Action | 允许步数 | 选中次数 | 占全部步 | 允许时被选中 |
| --- | --- | --- | --- | --- | --- |
| 0 | retrieval.weak | 413 | 107 | 11.3% | 25.9% |
| 1 | retrieval.strong | 413 | 92 | 9.7% | 22.3% |
| 2 | summary.weak | 547 | 127 | 13.4% | 23.2% |
| 3 | summary.strong | 547 | 143 | 15.1% | 26.1% |
| 4 | verification.weak | 629 | 156 | 16.4% | 24.8% |
| 5 | verification.strong | 629 | 158 | 16.6% | 25.1% |
| 6 | writing.weak | 387 | 86 | 9.1% | 22.2% |
| 7 | writing.strong | 387 | 80 | 8.4% | 20.7% |



检索 199、总结 270、校验 314、写作 166；强 473（49.84%），弱 476（50.16%）。合法动作数 2/4/6/8 的步数分别为 283/381/209/76。仅一个角色合法 283/949（29.82%），至少两个角色同时合法 666/949（70.18%）。例如 episode-0059 第 4 步，掩码 `11111100`，检索、总结、校验均可执行，实际选择 `verification.weak`，选择方式 `exploration`。这证明存在角色选择机会，不能由此推断策略已学会利用全部机会。[动作统计](system-handoff/action-statistics.json)


## 11. DQN 网络与实际训练

MLP 为 Linear(80,128)→ReLU→Linear(128,128)→ReLU→Linear(128,8)。每个 Q 网络 27,912 个参数。online 对真实已选动作 gather；target 在 no_grad 下用下一状态的合法动作最大值，TD 标的为 reward + .99×bootstrap，终局 bootstrap=0。采用 smooth_l1_loss（Huber），Adam 仅接收 online.parameters()，裁剪梯度总范数后 step。硬同步目标网络。标准 DQN；没有 Double DQN 的在线选下一动作或优先回放。




| Hyperparameter / 状态 | 实际值 |
| --- | --- |
| state / action / hidden | 80 / 8 / [128,128] |
| 学习率 / γ / 梯度裁剪 | 0.0005 / 0.99 / norm 10 |
| batch / FIFO 容量 / warm-up | 64 / 10,000 / 第 500 个环境步首次更新 |
| 目标同步 | 每 500 个环境步，已在第 500 步同步 1 次 |
| ε 初值 / 当前 / 末值 | 1 / 0.909845（下次决策） / .05 |
| ε 调度 | 线性按已提交环境步衰减，10,000 步到下限 |
| 有效运行上限 | full-split 为 280 × 25 = 7,000；通用默认 500 不适用于本轮 |
| 实际环境步 / 更新 / 种子 | 949 / 450 / 42 |
| 设备 / 采样 | Apple MPS；每更新批内均匀不放回，跨批允许重复 |



首次更新第 500 步的真实 loss 0.215434626，独立 CPU 前向复算 0.215434611；六个参数张量均变化，最大绝对改变量约 0.00050。最终 Adam 六组 step 均为 450。从第 500 步到 949 步都有真实 loss。全程 912 次探索、37 次利用；从 501 到 949 步仅 25 次利用。450 个 loss 的中位数 0.10995，最早/最晚 50 次中位 0.16479/0.10297。收敛、泛化和优于固定策略均无充分证据。源码含 train loop、保存和恢复全文。[首次梯度核验](../runs/full-train-epoch-01/first-gradient-audit.json) · [DQN 与训练器源码附录](system-handoff/critical-source-code.md)


## 12. Replay、Checkpoint 与可恢复边界

FIFO 容量 10,000，目前 949 条，每一条都逐字段匹配实际环境事件；未淘汰，超过 64 与 500。各动作数量等同第 10 节“选中次数”。70 条 terminal（43 成功、27 失败），879 条非 terminal。按所属 Episode 最终结果拆分经验：成功任务 500 条、失败任务 436 条、开放任务 13 条，占 52.69%、45.94%、1.37%。普通无效模型产物与失败奖励按产生的真实行为保留。已提交过的步骤没有来自 429 的经验、没有验证/测试经验。采样共 28,800 次，覆盖 939 条不同 Transition、71 个任务；保存在 replay 不保证曾参加一次更新。步奖励均值 −0.32412、中位 −0.36065、范围 [−3.44985,2.55170]。[五条原样 Transition](system-handoff/transition-examples.jsonl)

`runs/full-train-epoch-01/checkpoint.pt` SHA-256 用只读方式重新计算为 `97c4483dfe078a233378531f8543d03dfeb30666b6e38074b4917478d8a8b4bf`。


该文件 mtime 为 2026-11-29T10:15:38+08:00。已比对 Step 949、Episode 0070 的已提交第 13 步、Adam 更新 450 次。保存 online、target、optimizer、replay、steps、features/actions、epsilon、Python replay 采样 RNG、torch RNG、schema/signature、progress（含跨任务 memory）。ε 实际据步数计算；探索另用 seed:step 派生。配置/Prompt 哈希、运行版本及种子保存在相邻 manifest/config_snapshot；checkpoint 保存身份摘要。源码未显式保存独立 MPS RNG 或服务端模型随机状态。

当步 `trajectories/episode-0070/active.pkl` 保存 blackboard、memory、pending 和起始时间。第 14 步为 verification.weak，第一次回执 200 可复用，第二次 429 无 usage。未生成该步 reward、next_state 或 done；恢复时执行这个待定动作。已有离线恢复验证 0 次外部请求，恢复出 1,547 词、14 引文的草稿；另有 20 步历史恢复比对，端点参数、优化器、回放、随机状态一致。778 个文件的已验备份在 `recovery/quota-20261129-101541/`。保留原目录、兼容配置与模板并待服务可用后可续。若拒绝请求费用持续未知，续成的单步可能无数值奖励并跳过回放；额度刷新时间、服务端下一回答和未来用量 unknown。本次仅读取现存证据。[恢复核验](../runs/full-train-epoch-01/quota-recovery-audit.json) · [更新后恢复核验](../runs/full-train-epoch-01/post-update-recovery-audit.json)


## 13. 正式训练的执行量与曲线

运行跨度 01:11:26–10:15:41，约 9 小时 4 分 15 秒（含维护间隔）。70 个完整 Episode 的 reset 至 end 墙钟累计 32,097.98 秒；949 个提交步以外还有 1 个已发请求的待定动作，所以 Agent 分派 950 次。API 共 1,571 次，执行者 1,459（1,458 成功回执、1 拒绝），独立评审 112，工具执行 353。HTTP 200 仅表示收到服务响应。执行者已知 Token 15,887,894，Judge 2,567,451，合计 18,455,345；两者已知 reasoning 分别为 3,014,502 和 615,763，合计 3,630,265。429 用量未知，合计是可核对的已知量。MPS 更新路径 450 次累计约 6.26 秒。截点后没有新增训练样本。

逐步与逐任务的原始数值在 [training-metrics.csv](system-handoff/training-metrics.csv)。共 949 行，终局行含 Episode 总奖励、末稿质量、总 Token、验收、错配率与已评价占比、强模型比例；逐步有 epsilon、loss、Q（全 8 项均值、合法项均值、选中 Q）、步 reward、动作和 target 同步。gradient_norm 未落盘，只有裁剪阈值，列保留为空。二值 success、strong 可按所需窗口计算比例；70 个终局验收率 61.43%，其余 210 个 Train 任务仍待完成。先导 val 的分数不计入正式训练曲线。


## 14. 四条完整执行轨迹

下列逐步表可与 [trajectory-examples.jsonl](system-handoff/trajectory-examples.jsonl) 四行逐一连接。每行含完整指令与候选 ID、初始状态与特征名称、每步 state/next_state、mask、8 个 Q、epsilon、探索或利用、实际 Agent 上下文、输出与错误、工具结果、黑板变动、核验反馈、奖励分量、done，以及逐次实际请求/回复。另含最终综述或最后草稿、终评和未完成步的真实 pending。论文 ID 可在首步 candidates 中查标题及摘要。表中 Token 是动作执行成本；Judge 另计。


### episode-0059 · 正常验收

Task `e2b7b432107717b42395` · memory / memory.retrieve · DQN。终局质量 0.647，completed。已提交 reward 合计 -2.18812；已知 API Token（含 Judge）217,035。

**完整用户指令**

Write a literature review in English on Experience retrieval within Agent memory. Cover papers first submitted from 2022 through 2025. Connect each claim to its evidence by analyzing how the methods work, how they were evaluated, and where their conclusions apply. Address the following questions. How do agents select past experiences that apply to the current situation? What conclusions can be drawn by combining the available methods and evaluation evidence, and under what conditions do those conclusions hold? Organize the review into an overview of method families, an evidence matrix, and a discussion of limitations and open questions. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.




| Step | 合法动作 ID | 选择 | 实际子任务 | 结果 | Token | P 前→后 | Reward |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0,1 | retrieval.weak | selection | 入选 15 | 35238 | 0.000 → 0.200 | -0.70095 |
| 2 | 0,1,2,3 | summary.weak | 2505.16067, 2506.06698, 2507.23361, 2512.18746, 2512.11303 | Agent exhausted its request limit without a valid artifact | 13413 | 0.200 → 0.200 | -0.655325 |
| 3 | 0,1,2,3 | summary.strong | 2505.16067, 2506.06698, 2507.23361, 2512.18746, 2512.11303 | 5 篇总结 | 10662 | 0.200 → 0.317 | -0.169883 |
| 4 | 0,1,2,3,4,5 | verification.weak | 2505.16067, 2506.06698, 2507.23361, 2512.18746, 2512.11303 | Agent exhausted its request limit without a valid artifact | 24316 | 0.317 → 0.317 | -0.9279 |
| 5 | 0,1,2,3,4,5 | summary.weak | 2501.19318, 2501.13956, 2507.21953, 2510.06664, 2511.10674 | 5 篇总结 | 5692 | 0.317 → 0.433 | -0.0456333 |
| 6 | 0,1,2,3,4,5,6,7 | writing.strong | review | 1457 词 | 32216 | 0.433 → 0.733 | -0.5254 |
| 7 | 0,1,2,3,4,5 | verification.strong | review | 校验 True | 46421 | 0.733 → 0.808 | 0.836975 |



### episode-0001 · 终稿校验失败并返工后验收

Task `b01493f00465cb1055a2` · compression / compression.lowbit · DQN。终局质量 0.750，completed。已提交 reward 合计 -5.63678；已知 API Token（含 Judge）343,598。

**完整用户指令**

Write a literature review in English on Low-bit quantization within Model compression. Cover papers first submitted from 2015 through 2025. Organize the review around the research questions, explaining the motivation, main approaches, and available evidence. Address the following questions. How does very low precision affect model expressiveness and resource use? Which questions do the abstracts address directly, and which still lack direct evidence? Use sections on the scope of the review, the main findings, and gaps in the evidence. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.




| Step | 合法动作 ID | 选择 | 实际子任务 | 结果 | Token | P 前→后 | Reward |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0,1 | retrieval.weak | selection | 入选 15 | 14930 | 0.000 → 0.200 | -0.19325 |
| 2 | 0,1,2,3 | summary.weak | 2004.03333, 1612.01064, 1705.01462, 1909.10788, 2110.09195 | Agent exhausted its request limit without a valid artifact | 14183 | 0.200 → 0.200 | -0.674575 |
| 3 | 0,1,2,3 | summary.strong | 2004.03333, 1612.01064, 1705.01462, 1909.10788, 2110.09195 | 5 篇总结 | 21022 | 0.200 → 0.317 | -0.428883 |
| 4 | 0,1,2,3,4,5 | retrieval.weak | selection | 入选 15 | 15350 | 0.317 → 0.317 | -0.40375 |
| 5 | 0,1,2,3,4,5 | retrieval.strong | selection | 入选 15 | 18768 | 0.317 → 0.317 | -0.4892 |
| 6 | 2,3,4,5 | verification.weak | 2004.03333, 1909.10788, 1612.01064, 1705.01462, 2110.09195 | 校验 True | 6002 | 0.317 → 0.342 | -0.14505 |
| 7 | 2,3 | summary.strong | 2310.00034, 2512.21651, 2208.08084, 1902.06822, 1804.07802 | 5 篇总结 | 21188 | 0.342 → 0.458 | -0.433033 |
| 8 | 2,3,4,5,6,7 | writing.strong | review | 1707 词 | 31719 | 0.458 → 0.698 | -0.872975 |
| 9 | 2,3,4,5,6,7 | summary.weak | 2305.14152, 2312.07950, 1909.13144, 2108.12074, 1911.01028 | Agent exhausted its request limit without a valid artifact | 14495 | 0.698 → 0.698 | -0.682375 |
| 10 | 2,3,4,5,6,7 | summary.strong | 2305.14152, 2312.07950, 1909.13144, 2108.12074, 1911.01028 | 5 篇总结 | 8196 | 0.698 → 0.815 | -0.108233 |
| 11 | 4,5,6,7 | verification.weak | review | 校验 False | 11768 | 0.815 → 0.815 | -0.3142 |
| 12 | 4,5,6,7 | verification.strong | 2310.00034, 2512.21651, 2208.08084, 1902.06822, 1804.07802 | 校验 True | 9127 | 0.815 → 0.840 | -0.223175 |
| 13 | 4,5,6,7 | verification.weak | 2305.14152, 2312.07950, 1909.13144, 2108.12074, 1911.01028 | Agent exhausted its request limit without a valid artifact | 26012 | 0.840 → 0.840 | -0.9703 |
| 14 | 4,5,6,7 | verification.strong | 2305.14152, 2312.07950, 1909.13144, 2108.12074, 1911.01028 | 校验 True | 23494 | 0.840 → 0.865 | -0.58235 |
| 15 | 6,7 | writing.strong | review | 1621 词 | 41660 | 0.865 → 0.925 | -1.0015 |
| 16 | 4,5 | verification.strong | review | 校验 True | 16757 | 0.925 → 1.000 | 1.88608 |



### episode-0070 · 账户额度中断

Task `9af2124acb5abb6e4aba` · xai / xai.counterfactual · DQN。Pending，第 14 步 429；无终局质量或奖励。已提交 reward 合计 -6.37622；已知 API Token（含 Judge）269,410。

**完整用户指令**

Write a literature review in English on Counterfactual explanations within Explainable AI. Cover papers first submitted from 2015 through 2025. Start with the problem each study addresses. Trace its causes, the intervention, and any remaining difficulties reported in the abstract. Address the following questions. Which changes to the input are sufficient to change a decision? What difficulty do the authors address, what do they do about it, and under what conditions does their approach apply? Structure the review around problem definitions, interventions and supporting evidence, and open problems. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.




| Step | 合法动作 ID | 选择 | 实际子任务 | 结果 | Token | P 前→后 | Reward |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0,1 | retrieval.weak | selection | 入选 14 | 13176 | 0.000 → 0.200 | -0.1494 |
| 2 | 0,1,2,3 | summary.weak | 2103.10226, 2205.10232, 2111.09094, 2212.08733, 2209.13446 | 5 篇总结 | 5544 | 0.200 → 0.325 | -0.0336 |
| 3 | 0,1,2,3,4,5 | summary.strong | 2001.09734, 2010.04050, 2502.07214, 2410.21131, 2504.13899 | 5 篇总结 | 10698 | 0.325 → 0.450 | -0.16245 |
| 4 | 0,1,2,3,4,5,6,7 | writing.strong | review | 1778 词 | 29748 | 0.450 → 0.690 | -0.8237 |
| 5 | 0,1,2,3,4,5,6,7 | summary.strong | 2404.16534, 2105.14452, 2302.04983, 2310.11011 | 4 篇总结 | 18311 | 0.690 → 0.790 | -0.377775 |
| 6 | 0,1,4,5,6,7 | verification.weak | review | 校验 False | 11557 | 0.790 → 0.790 | -0.308925 |
| 7 | 0,1,4,5,6,7 | verification.weak | 2103.10226, 2205.10232, 2111.09094, 2212.08733, 2209.13446 | 校验 True | 5421 | 0.790 → 0.817 | -0.128739 |
| 8 | 0,1,4,5,6,7 | verification.strong | 2001.09734, 2010.04050, 2502.07214, 2410.21131, 2504.13899 | 校验 True | 9228 | 0.817 → 0.844 | -0.223914 |
| 9 | 0,1,4,5,6,7 | retrieval.strong | selection | 入选 14 | 18113 | 0.844 → 0.604 | -0.712825 |
| 10 | 0,1,4,5,6,7 | verification.weak | 2310.11011, 2404.16534, 2105.14452, 2302.04983 | Agent exhausted its request limit without a valid artifact | 18763 | 0.604 → 0.604 | -0.789075 |
| 11 | 0,1,4,5,6,7 | verification.strong | 2310.11011, 2404.16534, 2105.14452, 2302.04983 | 校验 True | 11774 | 0.604 → 0.625 | -0.292921 |
| 12 | 0,1,6,7 | retrieval.weak | selection | 入选 14 | 13936 | 0.625 → 0.625 | -0.3684 |
| 13 | 6,7 | writing.strong | review | 1547 词 | 91380 | 0.625 → 0.925 | -2.0045 |
| 14 | 4,5 | verification.weak | review | 一次回执；第二次被拒 | 11761 已知 + 未知 | 0.9249999999999999 → 未知 | 未提交 |



### episode-0010 · 三次写作后仍超长

Task `a6bed92c61f4730b448f` · offline / offline.online · DQN。终局质量 0.806，no_legal_action。已提交 reward 合计 -11.62012；已知 API Token（含 Judge）454,507。

**完整用户指令**

Write a literature review in English on Offline-to-online learning within Offline reinforcement learning. Cover papers first submitted from 2015 through 2025. Classify the approaches by how they work. Explain the basis for each category and discuss at least one case that could span categories. Address the following questions. How does learning from online interaction build on offline training? Which mechanisms distinguish the approaches, and where might one study fit more than one category? Use sections on classification criteria, method families and representative studies, and boundary cases. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.




| Step | 合法动作 ID | 选择 | 实际子任务 | 结果 | Token | P 前→后 | Reward |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0,1 | retrieval.weak | selection | 入选 15 | 14136 | 0.000 → 0.200 | -0.1734 |
| 2 | 0,1,2,3 | summary.weak | 2303.05479, 2310.05723, 2306.07541, 2511.03695, 2202.05607 | 5 篇总结 | 6625 | 0.200 → 0.317 | -0.0689583 |
| 3 | 0,1,2,3,4,5 | verification.strong | 2303.05479, 2310.05723, 2306.07541, 2511.03695, 2202.05607 | 校验 True | 10562 | 0.317 → 0.342 | -0.25905 |
| 4 | 0,1,2,3 | retrieval.strong | selection | 入选 15 | 20157 | 0.342 → 0.342 | -0.523925 |
| 5 | 0,1,2,3 | retrieval.strong | selection | 入选 15 | 16585 | 0.342 → 0.342 | -0.434625 |
| 6 | 2,3 | summary.strong | 2412.06685, 2110.10905, 2401.03306, 2502.02538, 2506.21427 | 5 篇总结 | 20301 | 0.342 → 0.458 | -0.410858 |
| 7 | 2,3,4,5,6,7 | summary.strong | 2303.14716, 2503.12222, 2202.06239, 2112.02845, 2408.08441 | 5 篇总结 | 11498 | 0.458 → 0.575 | -0.190783 |
| 8 | 4,5,6,7 | writing.weak | review | 1292 词 | 14474 | 0.575 → 0.815 | -0.44185 |
| 9 | 4,5,6,7 | verification.strong | review | 校验 False | 32760 | 0.815 → 0.815 | -0.839 |
| 10 | 4,5,6,7 | verification.weak | 2412.06685, 2110.10905, 2401.03306, 2502.02538, 2506.21427 | Agent exhausted its request limit without a valid artifact | 23692 | 0.815 → 0.815 | -0.9123 |
| 11 | 4,5,6,7 | writing.strong | review | 1983 词 | 73445 | 0.815 → 0.815 | -2.15612 |
| 12 | 4,5,6,7 | verification.weak | review | Agent exhausted its request limit without a valid artifact | 44398 | 0.815 → 0.815 | -1.42995 |
| 13 | 4,5,6,7 | writing.strong | review | 1812 词 | 46935 | 0.815 → 0.815 | -1.49338 |
| 14 | 4,5 | verification.weak | review | Agent exhausted its request limit without a valid artifact | 65123 | 0.815 → 0.815 | -1.94808 |
| 15 | 4,5 | verification.strong | review | 校验 False | 18376 | 0.815 → 0.815 | -0.4794 |
| 16 | 4,5 | verification.weak | 2412.06685, 2110.10905, 2401.03306, 2502.02538, 2506.21427 | 校验 True | 5782 | 0.815 → 0.840 | -0.13955 |
| 17 | 4,5 | verification.weak | 2303.14716, 2503.12222, 2202.06239, 2112.02845, 2408.08441 | 校验 True | 5736 | 0.840 → 0.865 | 0.2811 |



## 15. Token 消耗、时延与外推

表中以有已知用量的 HTTP 回执为单位，并非以 DQN 调度为单位。P50/P90/Max 及 SD（输入、completion、reasoning、total 和延迟分别计算）见 [token-statistics.csv](system-handoff/token-statistics.csv)。




| Agent | Tier | Calls (200) | Mean input | Mean completion | Mean reasoning | Mean total | Mean 秒 | 总 Token | length |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| retrieval | strong | 96 | 11974 | 5937.73 | 4866.94 | 17911.7 | 27.6201 | 1719527 | 4 |
| retrieval | weak | 109 | 12690.2 | 1255.3 | 0 | 13945.5 | 21.8611 | 1520063 | 0 |
| summary | strong | 187 | 3380.65 | 6509.65 | 4480.33 | 9890.3 | 26.2767 | 1849486 | 42 |
| summary | weak | 243 | 3615.07 | 893.588 | 0 | 4508.65 | 13.7387 | 1095603 | 0 |
| verification | strong | 197 | 7130.95 | 5310.39 | 4629.51 | 12441.3 | 22.6806 | 2450943 | 34 |
| verification | weak | 363 | 6963.12 | 342.521 | 0 | 7305.64 | 6.0591 | 2651946 | 9 |
| writing | strong | 168 | 12073.8 | 7111.48 | 4746.68 | 19185.3 | 30.3677 | 3223133 | 64 |
| writing | weak | 95 | 11702.2 | 2794.61 | 0 | 14496.8 | 44.1729 | 1377193 | 0 |
| judge | strong | 112 | 16324.6 | 6599.07 | 5497.88 | 22923.7 | 29.2467 | 2567451 | 42 |



按角色合计，校验用量 5,102,889 最高；单一角色×档位中强写作用量 3,223,133。强 Agent 每次均耗 14,264、弱 Agent 8,203 Token，任务组合不同。正式强档有大量推理 Token，弱档均为 0。Judge 占已知总量 13.9%。检索及 Judge 的每次调用均重新发送该角色的完整任务上下文和候选；总结按组、写作按可用总结取数。每次重试重新发送本次分派的历史，跨分派通过黑板传递，并没有把所有 Episode 对话逐字再发。最终版本仅对明确被截断的失败回复缩短历史。


按临近回执归因，有 150 次 Agent、42 次 Judge 的下一请求紧随不可解析 JSON；另有已解析 JSON 后申请继续（可能为 schema 等其他校验错误），不能一律归为截断。工具往返对应的后续已知 Token 合计 2,471,915，其中有一次拒绝用量未知。校验在相同 Episode/target_id/version 上有 48 次重复尝试，包含失败后的合理重试，其中上一次未形成有效校验产物的有 48 次，上一次产物有效的有 0 次。日志不足以断言全属浪费。69 份最终草稿中 44 份词数达标，68 份引文机械合规；27 个失败任务的末稿为 13 超长、12 过短、1 无草稿、1 长度合规但事实校验未过。

**条件估算**：以 70 个完整 Episode 为样本，每个平均 22.1 次 HTTP、458.54 秒。若后续任务难度、策略、模型、并发 1、服务延迟和返工分布相同，将 210 个待完成任务按完整任务粗估为约 4,641 次请求、26.75 小时；其中一个任务已做 13 步，因此含少量重复估算。完整一轮 280 个任务约 6,188 次请求、35.66 小时。以上不含等待积分及额外维护，不能用于推算钱包金额。


## 16. 已有基线与真实综述

下表为独立先导运行，次数为实际终局任务数。一个任务对应的 success 用 0/1 表示；reasoning 和总 Token 都含 Judge。错配率分母为全部调度步，括号是可判定步数。rework 是按黑板对象累计的重试次数，一次组内多篇可以分别增加计数。




| 运行 | 终局数 | 质量 | 总 Token | 推理 Token | 错配 / 步（已判） | 返工 | 成功 | 步 | 墙钟秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strong-pilot | 1 | 0.905 | 187097 | 65271 | 0.0% (0) | 0 | 1 | 9 | 387.996 |
| weak-pilot | 1 | 无评审 | 193349 | 0 | 27.8% (5) | 32 | 0 | 18 | 302.385 |
| weak-scoped-pilot | 1 | 0.815 | 486695 | 12407 | 47.8% (11) | 39 | 0 | 23 | 702.191 |
| dqn-mps-pilot | 1 | 0.715 | 309182 | 57756 | 11.8% (2) | 22 | 1 | 17 | 525.938 |
| val-mps-pilot | 1 | 0.894 | 196254 | 27762 | 27.3% (3) | 10 | 1 | 11 | 367.613 |
| release-mps-check | 0 | 无评审 | 40121 | 7131 | 0.0% (0) | None | 开放 | 3 | 80.4853 |



两个 All-Weak、All-Strong 及训练 DQN 先导来自同一条 Train 特征蒸馏指令；实现版本不同，弱模型首轮没有形成草稿，修订版保留单列。val-mps-pilot 是另一条 Validation 扩散任务，使用的是先导 checkpoint。release-mps-check 是部分运行，耗时取已提交步累计。正式网络从独立初始化开始，未取得与两条固定基线同权重、同任务组的正式贪心比较。[含代码版本和数据划分的基线 CSV](system-handoff/baseline-results.csv)

两篇独立可读的英文综述见 [review-examples.md](system-handoff/review-examples.md)。成功例为 episode-0059，失败例为 episode-0010；每篇保留原指令、最终正文、正文实际引用的 ID、对应原始摘要、历次总结及校验输出、Judge 分数、理由、错误、字数和 Token。独立评分者可以按引用回到原始摘要，检查结论与证据。


## 17. 设计偏差、实验风险与证据边界




| 级别 | 问题与具体证据 | 对结论的影响 | 位置 |
| --- | --- | --- | --- |
| Critical | 正式实验缺少与当前 checkpoint 配对的 held-out 贪心结果；70/280 终局，912/949 步探索 | 当前不能支持“调度策略优于固定强/弱”或收敛的论断 | runner.py；status.json；baseline-results.csv |
| Critical | 12,000 个任务论文等级为弱标；69 份终评来自同一强档 LLM，人工一致性/异模型复评缺失 | 不能把检索分或 Judge 分当作真实综述质量金标；同源偏好待确认 | evaluation.py；dataset/full/dataset_manifest.json；evaluator-prompts.md |
| High | 715/949 步错配未知；进度主要是计数及形式合规；生成与核验均有自报成分 | 合法产物可能有无依据结论；pass 不等于真实正确，选择性跳过是否降低质量待确认 | evaluation.py:18,82；board.work |
| High | 强档 Agent 144 次、终评 42 次到达 9,000 输出上限；无不同上限配对结果 | 重试提高真实成本，对策略构成配置相关负向信号；不能量化换上限后的质量 | provider.request；token-statistics.csv；full-training.md |
| High | 正式运行穿过四个代码切换点；早期的修订反馈、最后一轮工具、截断历史与后期不同 | 回放混有多个执行环境版本，动作的成本和有效性分布不平稳 | 运行 manifest.code_revisions；agents.py；board.py |
| High | 终局质量可给失败草稿加分；成本比率 1/40000，一次高耗步成本可超过 3；检索进度可一次到顶 | 可能偏好短输出或机械进展。成本是否过强/过弱、是否已被利用，尚缺策略消融 | reward-examples.jsonl；evaluation.reward |
| High | 整批 verification 共用 verdict / issues，反馈可按多篇计数；同一目标版本重复尝试 48 次 | 可能夸大问题严重度，导致返工成本；重复尝试中合理与冗余的比例未知 | board.apply、state.features；training-summary.json |
| Medium | 80 维有 5 个常量；开销饱和、没有论文 ID/细粒度错误语义；相同角色可能针对总结或终稿 | 动作别名和部分可观测性会限制策略区分，但没有独立特征消融 | state.py；state-feature-schema.json |
| Medium | Judge 与工作流验收不同；25 份字数违规稿仍可获终评分；Judge 在有最后 payload 时会读取，即使状态 stale | 研究时应标注所评稿件版本、词数与是否为 current；形式和事实的因果影响未知 | evaluation.judge；board.payload；review-examples.md |
| Medium | 验证/测试 ID 和已发现近重复组无交集；无标签直接进入 state 的证据；检索弱标争议仍在 | 不能排除漏检近重复、模型预训练接触原论文或线上反馈相关性 | data.py；dataset/full/quality.json；quality.md |
| Medium | 额度停止步未提交；429 真实成本未知，恢复时该步可能跳过回放 | 当前 949 条与拒绝请求隔离；不能把未知消耗或未来行为补作零 | runner.py、provider.py；quota-recovery-audit.json |
| Low | 梯度范数和服务端精确配置未落盘；模板、运行代码与 pipeline 配置分处多文件 | 裁剪前范数、模型真实版本和 effort 实效不可重建；审查须携带配置、哈希及请求 | dqn.observe；state.similarities；effective-config.json |



### 与已有材料的口径差异

默认配置的 500 步、先导 warm-up=2/16 次更新和正式快照的 7,000 步上限、warm-up=500/450 次更新属于不同运行。数据交接中“尚需采集真实经验”、先导报告中“本轮未出现积分不足”反映当时阶段，本次正式训练已具备真实经验并遇到 429。运行状态文件中的启动 Git 和停止 Git 已分别列明。先导的 0/9“被确认错配”不能解释成 9 步均经确认匹配；各版本的 evaluated 字段要结合三态含义阅读。草稿质量 0（无草稿）、null（无法给分）和有草稿被判失败分别保留。配置中 40,000 是奖励缩放常数；正式任务的实际 token_budget 均为空。


## 18. 交接索引与待取得的证据

正式大文件留在原项目。训练器以 `runs/full-train-epoch-01/trajectories/episode-NNNN/` 分片，steps 是环境提交，api_calls 是 HTTP 回执，tool_calls 是 Python 工具，evaluations 是过程/终局评价，rewards 是分量，training 是优化事件，episodes 是任务终局；active.pkl 为原运行恢复所需。目录 recovery 下有副本，累计统计须排除。源码附录可离开仓库阅读。


- [effective-config.json](system-handoff/effective-config.json) — 正式运行生效配置、Prompt 哈希、候选身份与变更点


- [agent-prompts.md](system-handoff/agent-prompts.md) — 四种角色完整模板与 Schema、完整渲染的真实请求


- [evaluator-prompts.md](system-handoff/evaluator-prompts.md) — Judge 系统和 user 构造、实际输入及三份逐维评价


- [training-summary.json](system-handoff/training-summary.json) — 正式训练统计、运行时间、质量分布、恢复证据


- [training-metrics.csv](system-handoff/training-metrics.csv) — 949 行原始曲线数值


- [reward-examples.jsonl](system-handoff/reward-examples.jsonl) — 6 条逐项复算


- [episode-state-vectors.csv](system-handoff/episode-state-vectors.csv) — episode-0059 连续 7 步的 80 个具名特征，便于在电子表格中横向比较

- [state-feature-schema.json](system-handoff/state-feature-schema.json) — 80 维定义、统计及常量


- [action-statistics.json](system-handoff/action-statistics.json) — 动作允许、选择和掩码分布


- [trajectory-examples.jsonl](system-handoff/trajectory-examples.jsonl) — 4 个完整事件包，含中断现场


- [transition-examples.jsonl](system-handoff/transition-examples.jsonl) — 5 条 checkpoint 中的真实经验


- [token-statistics.csv](system-handoff/token-statistics.csv) — 各角色与档位用量、耗时分位数


- [tool-statistics.json](system-handoff/tool-statistics.json) — 实际调用、失败、后续请求及已知用量


- [baseline-results.csv](system-handoff/baseline-results.csv) — 单列各先导版本


- [task-and-artifacts.json](system-handoff/task-and-artifacts.json) — 实际用户任务、公开论文、私有标签、四种角色输出


- [review-examples.md](system-handoff/review-examples.md) — 2 篇完整英文综述及相应摘要与评审


- [critical-source-code.md](system-handoff/critical-source-code.md) — 核心实现完整内容


**交接结论。** 当前可复核数据发布、四角色真实执行、动态多角色掩码、终局 Judge、reward、MPS 反传与 checkpoint 恢复。额度耗尽停在第 71 个任务第 14 步，现有训练状态可在服务恢复后承接。尚缺当前权重的 held-out 对照、独立人工事实/相关性标注、换输出上限的配对费用与质量、Reward/State 消融和多随机种子结果。上述证据决定后续能够提出何种性能结论。

